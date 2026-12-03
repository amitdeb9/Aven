#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║     UNIVERSAL LLM PROVIDER — Multi-Backend Engine            ║
║  OpenRouter | xAI Grok | Google Gemini | OmniRoute           ║
║  Ollama (Local) | Hugging Face | LM Studio / vLLM (Local)    ║
║  Automatic fallback across all configured providers          ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import base64
import threading
import logging
import urllib.request
import urllib.error
from typing import Optional, List, Dict, Any, Tuple

logger = logging.getLogger("aven")

from src import config as app_config
app_config.load_environment()

import warnings
warnings.filterwarnings("ignore")

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OpenAI = None
    OPENAI_AVAILABLE = False

try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    genai = None
    GENAI_AVAILABLE = False


class LLMConfig:
    """Configuration loader for all AI backends."""

    PROVIDER: str = os.getenv("AI_PROVIDER", "auto").lower().strip()

    # 1. Ollama (Local)
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    OLLAMA_CHECK_URL: str = os.getenv("OLLAMA_CHECK_URL", "http://localhost:11434/api/tags")
    OLLAMA_CHAT_MODEL: str = os.getenv("OLLAMA_CHAT_MODEL", "llama3.2")
    OLLAMA_VISION_MODEL: str = os.getenv("OLLAMA_VISION_MODEL", "llava")

    # 2. OpenRouter (Cloud Aggregator: Claude, GPT-4o, DeepSeek, etc.)
    OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "").strip().strip('"').strip("'")
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_CHAT_MODEL: str = os.getenv("OPENROUTER_CHAT_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
    OPENROUTER_VISION_MODEL: str = os.getenv("OPENROUTER_VISION_MODEL", "meta-llama/llama-3.2-11b-vision-instruct:free")

    # 3. Google Gemini
    _RAW_GEMINI: str = os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if _RAW_GEMINI.startswith("YAIza"):
        _RAW_GEMINI = _RAW_GEMINI[1:]
    GEMINI_API_KEY: str = _RAW_GEMINI if _RAW_GEMINI and not _RAW_GEMINI.lower().startswith("your_key") and len(_RAW_GEMINI) > 15 else ""
    GEMINI_CHAT_MODEL: str = os.getenv("GEMINI_CHAT_MODEL", "gemini-flash-latest")
    GEMINI_VISION_MODEL: str = os.getenv("GEMINI_VISION_MODEL", "gemini-flash-latest")

    # 4. Hugging Face Inference API
    HF_TOKEN: str = os.getenv("HF_TOKEN", "").strip().strip('"').strip("'")
    HF_BASE_URL: str = os.getenv("HF_BASE_URL", "https://api-inference.huggingface.co/v1/")
    HF_CHAT_MODEL: str = os.getenv("HF_CHAT_MODEL", "meta-llama/Llama-3.2-3B-Instruct")

    # 5. Local Custom Server (LM Studio, vLLM, Jan, text-gen-webui)
    LOCAL_LLM_BASE_URL: str = os.getenv("LOCAL_LLM_BASE_URL", "http://localhost:1234/v1")
    LOCAL_LLM_CHAT_MODEL: str = os.getenv("LOCAL_LLM_CHAT_MODEL", "local-model")
    LOCAL_LLM_VISION_MODEL: str = os.getenv("LOCAL_LLM_VISION_MODEL", "local-vision-model")

    # 6. xAI Grok (OpenAI-compatible)
    GROK_API_KEY: str = os.getenv("GROK_API_KEY", "").strip().strip('"').strip("'")
    GROK_BASE_URL: str = os.getenv("GROK_BASE_URL", "https://api.x.ai/v1")
    GROK_CHAT_MODEL: str = os.getenv("GROK_CHAT_MODEL", "grok-4")
    GROK_VISION_MODEL: str = os.getenv("GROK_VISION_MODEL", "grok-4")

    # 7. OmniRoute (local gateway, OpenAI-compatible, model "auto")
    OMNIROUTE_API_KEY: str = os.getenv("OMNIROUTE_API_KEY", "").strip().strip('"').strip("'")
    OMNIROUTE_BASE_URL: str = os.getenv("OMNIROUTE_BASE_URL", "http://localhost:20128/v1")
    OMNIROUTE_CHAT_MODEL: str = os.getenv("OMNIROUTE_CHAT_MODEL", "auto")
    OMNIROUTE_VISION_MODEL: str = os.getenv("OMNIROUTE_VISION_MODEL", "auto")

    # Fallback order: first model/provider is tried first; on limit/error the next one takes over.
    PROVIDER_ORDER: List[str] = [
        p.strip().lower()
        for p in os.getenv(
            "LLM_PROVIDER_ORDER",
            "openrouter,grok,gemini,omniroute,ollama,huggingface,local",
        ).split(",")
        if p.strip()
    ]

    @classmethod
    def reload_keys(cls):
        """Re-read API keys from the environment (after they change in Aven settings)."""
        def clean(name: str) -> str:
            return os.getenv(name, "").strip().strip('"').strip("'")
        cls.OPENROUTER_API_KEY = clean("OPENROUTER_API_KEY")
        cls.GROK_API_KEY = clean("GROK_API_KEY")
        cls.OMNIROUTE_API_KEY = clean("OMNIROUTE_API_KEY")
        raw = clean("GEMINI_API_KEY")
        if raw.startswith("YAIza"):
            raw = raw[1:]
        cls.GEMINI_API_KEY = raw if raw and not raw.lower().startswith("your_key") and len(raw) > 15 else ""


class LLMProvider:
    """
    Unified multi-provider client with automatic fallback.
    Can be used everywhere in Aven:
      - Intent Parsing
      - General Conversation (AIEngine)
      - Computer Use & Screen Vision
      - Shell Command Summarization
      - File Content Generation
    """

    def __init__(self):
        self.active_provider: str = "offline"
        self.chat_model: str = ""
        self.vision_model: str = ""
        self.client: Any = None
        self._native_gemini = False
        self.candidates: List[Dict[str, Any]] = []
        self._build_candidates()
        self._sync_active()

    # ── Provider Detection ────────────────────────────────────

    @staticmethod
    def _is_url_alive(url: str, timeout: float = 0.8) -> bool:
        """Check if an HTTP endpoint (Ollama, OmniRoute, LM Studio, etc.) is reachable."""
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _is_ollama_alive(self) -> bool:
        return self._is_url_alive(LLMConfig.OLLAMA_CHECK_URL)

    def _is_local_server_alive(self) -> bool:
        return self._is_url_alive(f"{LLMConfig.LOCAL_LLM_BASE_URL.rstrip('/')}/models")

    @staticmethod
    def _candidate(name: str, client: Any, chat_model: str, vision_model: str,
                   native_gemini: bool = False) -> Dict[str, Any]:
        return {
            "name": name,
            "client": client,
            "chat_model": chat_model,
            "vision_model": vision_model,
            "native_gemini": native_gemini,
        }

    @staticmethod
    def _openai_client(base_url: str, api_key: str,
                       headers: Optional[Dict[str, str]] = None) -> Any:
        if not OPENAI_AVAILABLE:
            return None
        return OpenAI(base_url=base_url, api_key=api_key, default_headers=headers or {})

    def _provider_candidate(self, name: str) -> Optional[Dict[str, Any]]:
        """Build a candidate for one provider, or None when it is not configured/reachable."""
        if name == "openrouter":
            if LLMConfig.OPENROUTER_API_KEY:
                client = self._openai_client(
                    LLMConfig.OPENROUTER_BASE_URL,
                    LLMConfig.OPENROUTER_API_KEY,
                    {"HTTP-Referer": "https://github.com/amitdeb9/Aven", "X-Title": "Aven macOS Assistant"},
                )
                if client:
                    return self._candidate("openrouter", client,
                                           LLMConfig.OPENROUTER_CHAT_MODEL,
                                           LLMConfig.OPENROUTER_VISION_MODEL)

        elif name in ("grok", "xai"):
            if LLMConfig.GROK_API_KEY:
                client = self._openai_client(LLMConfig.GROK_BASE_URL, LLMConfig.GROK_API_KEY)
                if client:
                    return self._candidate("grok", client,
                                           LLMConfig.GROK_CHAT_MODEL,
                                           LLMConfig.GROK_VISION_MODEL)

        elif name in ("google", "gemini"):
            if LLMConfig.GEMINI_API_KEY:
                if OPENAI_AVAILABLE:
                    client = self._openai_client(
                        "https://generativelanguage.googleapis.com/v1beta/openai/",
                        LLMConfig.GEMINI_API_KEY,
                    )
                    if client:
                        return self._candidate("google", client,
                                               LLMConfig.GEMINI_CHAT_MODEL,
                                               LLMConfig.GEMINI_VISION_MODEL)
                elif GENAI_AVAILABLE:
                    genai.configure(api_key=LLMConfig.GEMINI_API_KEY)
                    return self._candidate("google", None,
                                           LLMConfig.GEMINI_CHAT_MODEL,
                                           LLMConfig.GEMINI_VISION_MODEL,
                                           native_gemini=True)

        elif name == "omniroute":
            if self._is_url_alive(f"{LLMConfig.OMNIROUTE_BASE_URL.rstrip('/')}/models", timeout=0.5):
                client = self._openai_client(
                    LLMConfig.OMNIROUTE_BASE_URL,
                    LLMConfig.OMNIROUTE_API_KEY or "omniroute",
                )
                if client:
                    return self._candidate("omniroute", client,
                                           LLMConfig.OMNIROUTE_CHAT_MODEL,
                                           LLMConfig.OMNIROUTE_VISION_MODEL)

        elif name == "ollama":
            if self._is_ollama_alive():
                client = self._openai_client(LLMConfig.OLLAMA_BASE_URL, "ollama")
                if client:
                    return self._candidate("ollama", client,
                                           LLMConfig.OLLAMA_CHAT_MODEL,
                                           LLMConfig.OLLAMA_VISION_MODEL)
            elif LLMConfig.PROVIDER == "ollama":
                logger.warning("Ollama server not reachable at http://localhost:11434. Start it with 'ollama serve'")

        elif name == "huggingface":
            if LLMConfig.HF_TOKEN:
                client = self._openai_client(LLMConfig.HF_BASE_URL, LLMConfig.HF_TOKEN)
                if client:
                    return self._candidate("huggingface", client,
                                           LLMConfig.HF_CHAT_MODEL,
                                           LLMConfig.HF_CHAT_MODEL)

        elif name == "local":
            if self._is_local_server_alive():
                client = self._openai_client(LLMConfig.LOCAL_LLM_BASE_URL, "local-key")
                if client:
                    return self._candidate("local", client,
                                           LLMConfig.LOCAL_LLM_CHAT_MODEL,
                                           LLMConfig.LOCAL_LLM_VISION_MODEL)

        return None

    def _build_candidates(self):
        """Build the ordered fallback chain from env config."""
        target = LLMConfig.PROVIDER
        order = LLMConfig.PROVIDER_ORDER if target == "auto" else [target]
        self.candidates = []
        for name in order:
            cand = self._provider_candidate(name)
            if cand:
                self.candidates.append(cand)
                logger.info(f"🤖 AI fallback #{len(self.candidates)}: {cand['name']} ({cand['chat_model']})")
        if not self.candidates:
            logger.info("💡 AI Provider: Offline Local Rule-Based Mode (Fast & Private)")

    def _sync_active(self):
        """Mirror the head of the fallback chain into the public attributes."""
        if not self.candidates:
            self.active_provider = "offline"
            self.client = None
            self.chat_model = ""
            self.vision_model = ""
            self._native_gemini = False
            return
        head = self.candidates[0]
        self.active_provider = head["name"]
        self.client = head["client"]
        self.chat_model = head["chat_model"]
        self.vision_model = head["vision_model"]
        self._native_gemini = head["native_gemini"]

    def _promote(self, candidate: Dict[str, Any]):
        self.candidates.remove(candidate)
        self.candidates.insert(0, candidate)
        self._sync_active()

    def _demote(self, candidate: Dict[str, Any]):
        # ponytail: failed provider parks at the end for this process; restart to retry it first.
        self.candidates.remove(candidate)
        self.candidates.append(candidate)

    @property
    def is_available(self) -> bool:
        return self.active_provider != "offline"

    # ── Text Generation ───────────────────────────────────────

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        messages: Optional[List[Dict[str, str]]] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 400,
    ) -> str:
        """Generate text, falling back through the provider chain on limit/error."""
        if not self.candidates:
            return ""

        for candidate in list(self.candidates):
            try:
                text = self._generate_with(
                    candidate, prompt, system_prompt, messages,
                    model or candidate["chat_model"], temperature, max_tokens,
                )
            except Exception as e:
                logger.warning(f"⚠️ {candidate['name']} failed ({e}) — trying next provider")
                self._demote(candidate)
                continue
            if text:
                self._promote(candidate)
                return text
            self._demote(candidate)

        self._sync_active()
        return ""

    def _generate_with(self, candidate: Dict[str, Any], prompt: str,
                       system_prompt: Optional[str],
                       messages: Optional[List[Dict[str, str]]],
                       target_model: str, temperature: float, max_tokens: int) -> str:
        if candidate["native_gemini"] and genai:
            g_model = genai.GenerativeModel(
                target_model,
                system_instruction=system_prompt,
                generation_config={"temperature": temperature, "max_output_tokens": max_tokens},
            )
            # This path has no message list: fold earlier turns into the prompt so context isn't lost
            turns = [f"{'Assistant' if m.get('role') == 'assistant' else 'User'}: {m.get('content', '')}" for m in messages or []]
            full_prompt = "\n\n".join(turns + [f"User: {prompt}"]) if turns else prompt
            resp = g_model.generate_content(full_prompt)
            return resp.text.strip() if resp and resp.text else ""

        client = candidate["client"]
        if not client:
            return ""

        msgs = []
        if system_prompt:
            msgs.append({"role": "system", "content": system_prompt})
        if messages:
            msgs.extend(messages)
        if prompt:
            msgs.append({"role": "user", "content": prompt})

        response = client.chat.completions.create(
            model=target_model,
            messages=msgs,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if response.choices and response.choices[0].message:
            return (response.choices[0].message.content or "").strip()
        return ""

    # ── Vision / Image Understanding ──────────────────────────

    def generate_vision(
        self,
        prompt: str,
        image_bytes: bytes,
        system_prompt: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 500,
    ) -> str:
        """Analyze an image, falling back through the provider chain on limit/error."""
        if not self.candidates:
            return ""

        for candidate in list(self.candidates):
            if candidate.get("supports_vision") is False:
                continue
            try:
                text = self._vision_with(
                    candidate, prompt, image_bytes, system_prompt,
                    model or candidate["vision_model"] or candidate["chat_model"],
                    max_tokens,
                )
            except Exception as e:
                logger.warning(f"⚠️ {candidate['name']} vision failed ({e}) — trying next provider")
                self._demote(candidate)
                continue
            if text:
                self._promote(candidate)
                return text
            self._demote(candidate)

        self._sync_active()
        return ""

    def _vision_with(self, candidate: Dict[str, Any], prompt: str, image_bytes: bytes,
                     system_prompt: Optional[str], target_model: str, max_tokens: int) -> str:
        if candidate["native_gemini"] and genai:
            g_model = genai.GenerativeModel(target_model, system_instruction=system_prompt)
            part = {
                "inline_data": {
                    "mime_type": "image/png",
                    "data": base64.b64encode(image_bytes).decode("utf-8"),
                }
            }
            resp = g_model.generate_content([part, prompt])
            return resp.text.strip() if resp and resp.text else ""

        client = candidate["client"]
        if not client:
            return ""

        b64_data = base64.b64encode(image_bytes).decode("utf-8")
        image_url = f"data:image/png;base64,{b64_data}"

        msgs = []
        if system_prompt:
            msgs.append({"role": "system", "content": system_prompt})

        msgs.append({
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        })

        response = client.chat.completions.create(
            model=target_model,
            messages=msgs,
            max_tokens=max_tokens,
        )
        if response.choices and response.choices[0].message:
            return (response.choices[0].message.content or "").strip()
        return ""


# Singleton instance shared across Aven
_llm_instance: Optional[LLMProvider] = None
_llm_lock = threading.Lock()

def get_llm() -> LLMProvider:
    """Shared provider; follows the routing mode and offline model in Aven settings."""
    global _llm_instance
    with _llm_lock:  # both Aven windows ask for it at start-up
        if _llm_instance is None:
            from src.core.llm_router import RoutedLLM
            _llm_instance = RoutedLLM()
        return _llm_instance
