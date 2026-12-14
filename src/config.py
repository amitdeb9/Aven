"""Central constants and path resolution for Aven.

Two storage locations:
  * Bundled, read-only resources (code, UI, llama-server) -> resource_path()
  * Writable user data in ~/Library/Application Support/Aven -> app_support_dir()

Set AVEN_HOME to redirect user data (used by tests and development).
"""

import json
import logging
import os
import shutil
import sys
import tempfile
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Dict, Optional

APP_NAME = "Aven"
LOGGER_NAME = "aven"
WAKE_WORD = "hey aven"
BUNDLE_ID = "com.amitdeb9.aven"
VERSION = "0.3.6"
GITHUB_REPO = "amitdeb9/Aven"   # update checks read this repo's latest release

LOCAL_LLM_HOST = "127.0.0.1"
LOCAL_LLM_PORT = 8080

# Routing modes for the AI brain (see llm_router in Milestone 2)
ROUTING_CLOUD_ONLY = "cloud_only"
ROUTING_OFFLINE_ONLY = "offline_only"
ROUTING_LOCAL_FIRST = "local_first"
ROUTING_CLOUD_FIRST = "cloud_first"
ROUTING_MODES = (ROUTING_CLOUD_ONLY, ROUTING_OFFLINE_ONLY, ROUTING_LOCAL_FIRST, ROUTING_CLOUD_FIRST)

# Speech recognition engines: id -> (Whisper model, try Google online first)
STT_ENGINES = {
    "whisper": ("base.en", False),         # Offline · fast (default)
    "whisper_tiny": ("tiny.en", False),    # Offline · fastest, less accurate
    "whisper_small": ("small.en", False),  # Offline · most accurate, slower
    "google": ("base.en", True),           # Online · Google, offline Whisper when there's no internet
    "apple": ("base.en", False),           # Apple Speech, Indian English (on-device once its pack is installed)
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "onboarding_complete": False,
    "wake_word_enabled": True,
    "conversation_mode": True,     # after "Hey Aven", keep listening: follow-up commands need no wake word
    "launch_at_login": False,
    "tts_voice": "en-IN-PrabhatNeural",
    "routing_mode": ROUTING_CLOUD_ONLY,
    "active_model": None,          # catalog model id, e.g. "qwen3.5-2b"
    "auto_unload_minutes": 5,
    "hotkey": "option+space",
    "save_logs": False,            # diagnostic log file is opt-in (it contains what you said)
    # Reminders (Settings → Reminders) — always spoken, never a notification banner
    "water_reminder": True, "water_minutes": 45,
    "break_reminder": True, "break_minutes": 60,
    "eye_reminder": False, "eye_minutes": 20,
    "mic_off_reminder": True, "mic_off_minutes": 25,
    "idle_checkin": True, "idle_minutes": 20,
    "late_night_reminder": True,
    "news_briefing": True, "news_time": "09:00", "news_topics": "",
    "stt_engine": "whisper",       # one of STT_ENGINES (Settings → Speech recognition)
    "mic_sensitivity": "normal",   # high = hears quiet/distant voices; low = only you, close to the Mac
    "logs_show_background": False, # Logs page hides ignored background speech unless switched on
    "save_voice_commands": False,  # Settings → My voice: keep recordings of your commands to listen back
    # AI brain extras
    "openrouter_model": "",        # empty = default model
    "custom_providers": [],        # [{id, name, base_url, model}] — keys live in secrets.json
    "share_local_llm": False,      # serve the offline brain to other devices on the network
    # OpenJarvis (Settings → OpenJarvis): heavy jobs go to the local `jarvis` CLI, on demand only
    "openjarvis_enabled": False,
}

# Keys accepted from a legacy .env file when migrating to secrets.json
SECRET_KEYS = (
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "GROK_API_KEY",
    "OMNIROUTE_API_KEY",
)

_lock = threading.RLock()


# ── Paths ──────────────────────────────────────────────────

def is_frozen() -> bool:
    """True when running inside a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")


def bundle_root() -> Path:
    if is_frozen():
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def code_root() -> Path:
    """Where Aven's own code and its files (web UI, catalog) are running from.

    Normally the app bundle. After a small code update (see launcher.py) it is the
    update's folder in Application Support; libraries and tools stay in the bundle.
    """
    override = os.environ.get("AVEN_CODE_DIR")
    if override and is_frozen() and Path(override, "src").is_dir():
        return Path(override)
    return bundle_root()


def resource_path(rel_path: str) -> Path:
    """Resolve a bundled resource identically in development and PyInstaller builds."""
    updated = code_root() / rel_path
    return updated if updated.exists() else bundle_root() / rel_path


def runtime_id() -> str:
    """Fingerprint of the app's libraries (scripts/runtime_id.py); "" when run from source."""
    try:
        return (bundle_root() / "runtime_id").read_text(encoding="utf-8").strip() if is_frozen() else ""
    except OSError:
        return ""


def updates_dir() -> Path:
    return app_support_dir() / "updates"


def mark_started() -> None:
    """The app is up: a code update that got this far is good (launcher.py counts failed starts)."""
    try:
        (updates_dir() / "starting").unlink()
    except OSError:
        pass


def app_support_dir() -> Path:
    override = os.environ.get("AVEN_HOME")
    base = Path(override) if override else Path.home() / "Library" / "Application Support" / APP_NAME
    for sub in ("models", "voice_profile", "logs"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def models_dir() -> Path:
    return app_support_dir() / "models"


def voice_profile_dir() -> Path:
    return app_support_dir() / "voice_profile"


def logs_dir() -> Path:
    return app_support_dir() / "logs"


def user_data_path(name: str, legacy: Optional[str] = None) -> Path:
    """Writable per-user data file (tasks.json, contacts.json, ...).

    In development, a file of the same name in the project folder (or `legacy`,
    relative to it) is copied over once so existing data carries across.
    """
    path = app_support_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() and not is_frozen():
        old = bundle_root() / (legacy or name)
        if old.is_file():
            shutil.copy2(old, path)
    return path


def settings_path() -> Path:
    return app_support_dir() / "config.json"


def secrets_path() -> Path:
    return app_support_dir() / "secrets.json"


# ── JSON storage ───────────────────────────────────────────

def _read_json(path: Path) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        logging.getLogger(LOGGER_NAME).warning("Could not read %s: %s", path.name, e)
        return {}


def _write_json(path: Path, data: Dict[str, Any], mode: Optional[int] = None) -> None:
    """Atomic write so a crash never leaves a half-written settings file."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_settings() -> Dict[str, Any]:
    with _lock:
        merged = dict(DEFAULT_SETTINGS)
        merged.update(_read_json(settings_path()))
        if merged.get("routing_mode") not in ROUTING_MODES:
            merged["routing_mode"] = DEFAULT_SETTINGS["routing_mode"]
        return merged


def save_settings(updates: Dict[str, Any]) -> Dict[str, Any]:
    """Merge updates into config.json and return the full settings."""
    with _lock:
        current = load_settings()
        current.update(updates)
        _write_json(settings_path(), current)
        return current


def load_secrets() -> Dict[str, str]:
    with _lock:
        return {k: str(v) for k, v in _read_json(secrets_path()).items() if v}


def get_secret(name: str) -> str:
    return load_secrets().get(name, "")


def set_secret(name: str, value: str) -> None:
    with _lock:
        data = load_secrets()
        value = (value or "").strip().strip('"').strip("'")
        if value:
            data[name] = value
        else:
            data.pop(name, None)
        _write_json(secrets_path(), data, mode=0o600)


def import_env_file(env_path: Path) -> int:
    """One-time migration of API keys from a legacy .env into secrets.json.

    Existing secrets are never overwritten. Returns the number of keys imported.
    """
    try:
        lines = Path(env_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0
    with _lock:
        data = load_secrets()
        imported = 0
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip().removeprefix("export ").strip()
            value = value.strip().strip('"').strip("'")
            if key in SECRET_KEYS and value and not value.lower().startswith("your_") and key not in data:
                data[key] = value
                imported += 1
        if imported:
            _write_json(secrets_path(), data, mode=0o600)
        return imported


_env_loaded = False


def load_environment() -> None:
    """Prepare os.environ for the engine and provider code (safe to call repeatedly).

    Development builds still read non-secret tuning from the project's .env.
    """
    global _env_loaded
    if _env_loaded:
        return
    _env_loaded = True
    if not is_frozen():
        try:
            from dotenv import load_dotenv
            load_dotenv(bundle_root() / ".env")
        except ImportError:
            pass
    export_secrets_to_env()


def export_secrets_to_env() -> None:
    """Expose secrets.json keys as environment variables for the provider code.

    In development, keys from the project's .env are imported once first.
    Variables already set in the environment win.
    """
    if not is_frozen():
        import_env_file(bundle_root() / ".env")
    for key, value in load_secrets().items():
        os.environ.setdefault(key, value)


# ── Logging ────────────────────────────────────────────────

def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Attach the rotating aven.log file handler (only call when save_logs is on)."""
    logger = logging.getLogger(LOGGER_NAME)
    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        handler = RotatingFileHandler(logs_dir() / "aven.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger
