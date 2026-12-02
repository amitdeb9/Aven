"""AI brain routing: the cloud fallback chain from llm_provider plus Aven's offline model.

Routing modes (config.json "routing_mode"):
  cloud_only    cloud providers only (default until a model is downloaded)
  offline_only  the downloaded local model only — nothing leaves the Mac
  local_first   local model, then cloud providers when it fails
  cloud_first   cloud providers, then the local model (e.g. when Wi-Fi drops)

The local model runs in llama-server, which LlamaServerManager starts lazily on
the first request and unloads after the idle timeout. With "share_local_llm" on it
also serves other devices on the network (API key required) and stays loaded.
"""

import json
import logging
import re
import threading
import types
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from src import config as app_config
from src.core.llm_provider import LLMConfig, LLMProvider
from src.local_ai import downloader, hardware
from src.local_ai.server_manager import LOOPBACK_OPENER, LlamaServerManager

logger = logging.getLogger("aven")

LOCAL_PROVIDER = "aven_local"
LOCAL_SHARE_KEY = "AVEN_LOCAL_API_KEY"   # secrets.json entry: key other devices use for the shared brain
CUSTOM_PREFIX = "custom:"
_OPENROUTER_DEFAULT_MODEL = LLMConfig.OPENROUTER_CHAT_MODEL


def custom_key_name(provider_id: str) -> str:
    """secrets.json entry that holds a custom provider's API key."""
    return f"CUSTOM_{re.sub(r'[^A-Za-z0-9]', '_', provider_id).upper()}_API_KEY"
LOCAL_REQUEST_TIMEOUT = 180  # first answer on an 8 GB Mac includes model load time


class LocalChatClient:
    """Minimal OpenAI-style client (client.chat.completions.create) for llama-server.

    Every call runs inside a manager session, so the server is started on demand
    and is never unloaded mid-request.
    """

    def __init__(self, manager: LlamaServerManager,
                 on_status: Optional[Callable[[str], None]] = None):
        self.manager = manager
        self.on_status = on_status
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, model: str, messages: List[Dict[str, Any]], **kwargs) -> Any:
        # Thinking models (Qwen 3.5, ...) would spend the whole budget reasoning silently
        body = {"model": model, "messages": messages,
                "chat_template_kwargs": {"enable_thinking": False}}
        for key in ("temperature", "max_tokens"):
            if kwargs.get(key) is not None:
                body[key] = kwargs[key]
        with self.manager.session(self.on_status) as base_url:
            req = urllib.request.Request(
                f"{base_url}/chat/completions",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            if self.manager.share and self.manager.api_key:
                req.add_header("Authorization", f"Bearer {self.manager.api_key}")
            try:
                with LOOPBACK_OPENER.open(req, timeout=LOCAL_REQUEST_TIMEOUT) as resp:
                    data = json.load(resp)
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:200]
                e.close()
                raise RuntimeError(f"local model error {e.code}: {detail}") from e
        content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        msg = types.SimpleNamespace(content=content)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


class RoutedLLM(LLMProvider):
    """LLMProvider whose fallback chain follows the user's routing mode."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None,
                 manager: Optional[LlamaServerManager] = None):
        self.on_status: Optional[Callable[[str], None]] = None
        self.mode = app_config.ROUTING_CLOUD_ONLY
        self.local_model: Optional[Dict[str, Any]] = None
        self.manager = manager
        self._rank: Dict[str, int] = {}
        # Same public state as LLMProvider.__init__; reconfigure() builds the chain once.
        self.active_provider = "offline"
        self.chat_model = ""
        self.vision_model = ""
        self.client = None
        self._native_gemini = False
        self.candidates: List[Dict[str, Any]] = []
        self.reconfigure(settings)

    # ── Configuration ──

    def _build_candidates(self):
        # Base class builds the cloud chain; reconfigure() adds the local model.
        if getattr(self, "mode", None) == app_config.ROUTING_OFFLINE_ONLY:
            self.candidates = []
        else:
            super()._build_candidates()

    def reconfigure(self, settings: Optional[Dict[str, Any]] = None) -> None:
        """Apply routing mode / active model changes (e.g. from the Settings UI)."""
        settings = settings or app_config.load_settings()
        self.mode = settings.get("routing_mode", app_config.ROUTING_CLOUD_ONLY)
        LLMConfig.OPENROUTER_CHAT_MODEL = (settings.get("openrouter_model") or "").strip() or _OPENROUTER_DEFAULT_MODEL
        self._setup_local(settings)
        self._build_candidates()
        cloud = [c for c in self.candidates if c["name"] != LOCAL_PROVIDER]
        if self.mode != app_config.ROUTING_OFFLINE_ONLY:
            cloud = self._custom_candidates(settings) + cloud  # ones you added yourself go first
        local = [self._local_candidate()] if self.local_model and self.mode != app_config.ROUTING_CLOUD_ONLY else []

        if self.mode == app_config.ROUTING_OFFLINE_ONLY:
            chain = local
        elif self.mode == app_config.ROUTING_LOCAL_FIRST:
            chain = local + cloud
        elif self.mode == app_config.ROUTING_CLOUD_FIRST:
            chain = cloud + local
        else:
            chain = cloud
        self._rank = {LOCAL_PROVIDER: 0 if self.mode == app_config.ROUTING_LOCAL_FIRST else 1}
        self.candidates = chain
        self._sync_active()
        logger.info("🧭 AI routing: %s → %s", self.mode, [c["name"] for c in chain] or "rule-based only")
        if self.mode != app_config.ROUTING_CLOUD_ONLY and not self.local_model:
            logger.warning("Routing mode %s needs a downloaded offline brain; none is ready", self.mode)

    def _setup_local(self, settings: Dict[str, Any]) -> None:
        self.local_model = None
        model_id = settings.get("active_model")
        model = hardware.find_model(hardware.load_catalog(), model_id) if model_id else None
        if not model or not downloader.is_downloaded(model):
            if self.manager:
                self.manager.stop()
            return
        self.local_model = model
        idle = float(settings.get("auto_unload_minutes", 5)) * 60
        path = downloader.model_path(model)
        if self.manager is None:
            self.manager = LlamaServerManager(path, context=model["context"], idle_timeout=idle, alias=model["id"])
        else:
            self.manager.set_model(path, model["context"], alias=model["id"])
            self.manager.set_idle_timeout(idle)
        share = bool(settings.get("share_local_llm"))
        self.manager.set_sharing(share, app_config.get_secret(LOCAL_SHARE_KEY) if share else "")
        if share and not self.manager.is_running():
            # Other devices can't wake the brain up themselves, so keep it loaded while shared
            threading.Thread(target=self._start_shared, name="llama-share", daemon=True).start()

    def _start_shared(self) -> None:
        try:
            self.manager.ensure_running()
            logger.info("🌐 Offline brain shared on the network (port %s)", self.manager.port)
        except Exception as e:
            logger.warning("Couldn't start the shared offline brain: %s", e)

    def _custom_candidates(self, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
        """OpenAI-compatible providers added in Settings → AI Brain → Add custom AI."""
        out = []
        for p in settings.get("custom_providers") or []:
            if not p.get("base_url") or not p.get("model"):
                continue
            key = app_config.get_secret(custom_key_name(p["id"])) or "not-needed"
            client = self._openai_client(p["base_url"].rstrip("/"), key)
            if client:
                out.append(self._candidate(CUSTOM_PREFIX + p["id"], client, p["model"], p.get("vision_model") or p["model"]))
        return out

    def _local_candidate(self) -> Dict[str, Any]:
        client = LocalChatClient(self.manager, on_status=self._status)
        cand = self._candidate(LOCAL_PROVIDER, client, self.local_model["id"], "")
        cand["supports_vision"] = False
        return cand

    def _status(self, message: str) -> None:
        if self.on_status:
            try:
                self.on_status(message)
            except Exception:
                logger.debug("on_status callback failed", exc_info=True)

    # ── Keep the mode's order when the chain reshuffles ──

    def _group(self, candidate: Dict[str, Any]) -> int:
        return self._rank.get(candidate["name"], 0 if self.mode != app_config.ROUTING_LOCAL_FIRST else 1)

    def _reorder(self) -> None:
        # Stable sort: cloud providers keep their limit/error shuffling among
        # themselves, but the local model never jumps across the cloud group.
        self.candidates.sort(key=self._group)
        self._sync_active()

    def _promote(self, candidate: Dict[str, Any]):
        super()._promote(candidate)
        self._reorder()

    def _demote(self, candidate: Dict[str, Any]):
        super()._demote(candidate)
        self._reorder()

    def prewarm(self) -> None:
        """Begin loading the offline brain in the background (e.g. on "Hey Aven")."""
        if not self.local_model or not self.manager or self.manager.is_running():
            return
        if not any(c["name"] == LOCAL_PROVIDER for c in self.candidates):
            return

        def warm():
            try:
                self.manager.ensure_running(self._status)
            except Exception as e:
                logger.warning("Offline brain prewarm failed: %s", e)
        threading.Thread(target=warm, name="llama-prewarm", daemon=True).start()

    def shutdown(self) -> None:
        if self.manager:
            self.manager.shutdown()
