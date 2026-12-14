#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║       AVEN — macOS Voice Assistant Engine (was Jarvis 5.0)  ║
║  Computer Use | Shell Exec | File Ops | Web Agent           ║
║  Task Automation | Heartbeat Scheduler | Full Voice Control  ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import sys
import time
import json
import base64
import logging
import threading
import subprocess
import webbrowser
import queue
import re
import random
import urllib.parse
import urllib.request
import tempfile
from datetime import datetime
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor, wait as wait_futures
from typing import Optional, Dict, List, Tuple, Any
from pathlib import Path
from dataclasses import dataclass, field
import warnings
warnings.filterwarnings("ignore")

# ══════════════════════════════════════════════════════════════
#                    DEPENDENCY CHECK
# ══════════════════════════════════════════════════════════════

_MISSING = []

try:
    import numpy as np
except ImportError:
    _MISSING.append("numpy")
    np = None

try:
    import pyaudio
except ImportError:
    _MISSING.append("pyaudio")
    pyaudio = None

import warnings
warnings.filterwarnings("ignore", message=".*urllib3.*chardet.*")

try:
    from faster_whisper import WhisperModel
except ImportError:
    _MISSING.append("faster-whisper")
    WhisperModel = None

try:
    import speech_recognition as sr
except ImportError:
    sr = None

from src import config as app_config
app_config.load_environment()

try:
    from src.core.llm_provider import get_llm
except ImportError:
    get_llm = None

try:
    import google.generativeai as genai
    import google.generativeai.types as genai_types
except ImportError:
    genai = None
    genai_types = None

try:
    from rapidfuzz import fuzz
except ImportError:
    _MISSING.append("rapidfuzz")
    fuzz = None

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.05
except ImportError:
    _MISSING.append("pyautogui")
    pyautogui = None

try:
    import tkinter as tk
except ImportError:
    _MISSING.append("tkinter")
    tk = None

try:
    from PIL import Image
    import io as _io
    PIL_AVAILABLE = True
except ImportError:
    _MISSING.append("Pillow")
    PIL_AVAILABLE = False

try:
    from colorama import Fore, Style, init as colorama_init
    colorama_init(autoreset=True)
except ImportError:
    class Fore:
        RED = GREEN = YELLOW = CYAN = MAGENTA = RESET = ""
    class Style:
        RESET_ALL = ""

if _MISSING:
    print(f"{Fore.YELLOW}⚠️  Missing packages: {', '.join(_MISSING)}{Style.RESET_ALL}")
    if any(p in _MISSING for p in ["numpy", "pyaudio", "faster-whisper"]):
        print(f"\n{Fore.RED}CRITICAL packages missing. Run:{Style.RESET_ALL}")
        print("pip install numpy pyaudio faster-whisper google-generativeai rapidfuzz pyautogui Pillow colorama")
        sys.exit(1)
    print()

# ══════════════════════════════════════════════════════════════
#                   v5.0 AGENT IMPORTS
# ══════════════════════════════════════════════════════════════

try:
    from src.agents.computer_use import ComputerUseAgent, TaskResult as CUATaskResult
except ImportError:
    ComputerUseAgent = None
    CUATaskResult = None

try:
    from src.agents.shell_executor import ShellExecutor, CommandSafety
except ImportError:
    ShellExecutor = None
    CommandSafety = None

try:
    from src.agents.file_manager import FileManager
except ImportError:
    FileManager = None

try:
    from src.agents.web_agent import WebAgent
except ImportError:
    WebAgent = None

try:
    from src.agents.discord_comms_agent import DiscordAndCallAgent
except ImportError:
    DiscordAndCallAgent = None

try:
    from src.automation.scheduler import HeartbeatScheduler, TaskStore, ScheduledTask
except ImportError:
    HeartbeatScheduler = None
    TaskStore = None
    ScheduledTask = None

try:
    import src.commands  # noqa: F401  (registers the command library)
    from src.commands import registry as command_registry
    from src.commands.registry import Context as CommandContext
except Exception as _e:  # the engine still runs on its built-in rules
    print(f"Command library unavailable: {_e}")
    command_registry = None
    CommandContext = None

try:
    from src.agent import AgentLoop, workspace as agent_workspace, skills as agent_skills
    from src.agent.tools import build_tools
    from src.agent.heartbeat import Heartbeat
except Exception as _e:
    print(f"Agent engine unavailable: {_e}")
    AgentLoop = None
    agent_workspace = None
    agent_skills = None
    build_tools = None
    Heartbeat = None

try:
    from src.core import voice_history
except Exception:
    voice_history = None

try:
    from src.macos import apple_speech
except Exception:
    apple_speech = None

try:
    from src.core.phrase_cache import PhraseCache
except ImportError:
    PhraseCache = None

try:
    from src.automation import eye_rest
except ImportError:
    eye_rest = None

try:
    from src.agents import openjarvis
except ImportError:
    openjarvis = None

try:
    from src.agents import google_briefing
except ImportError:
    google_briefing = None

try:
    from src.core.menubar import JarvisMenuBar, RUMPS_AVAILABLE
except ImportError:
    JarvisMenuBar = None
    RUMPS_AVAILABLE = False


# ══════════════════════════════════════════════════════════════
#                        CONFIGURATION
# ══════════════════════════════════════════════════════════════

class Config:
    # Wake word: "Hey Aven". STT mishearings are normalised to "hey aven" in
    # VoiceEngine._fix_common_errors; these extra spellings count on their own.
    WAKE_PHRASE = app_config.WAKE_WORD.split()[-1]          # "aven"
    WAKE_ALTERNATIVES = ["avin", "aiven", "aaven", "ayven"]
    # Words that may introduce the name ("hey avon" → wake)
    WAKE_PREFIXES = ("hey", "hi", "hay", "ok", "okay", "hello")
    # False = only listen after the global shortcut (Option+Space)
    WAKE_WORD_ENABLED = True
    # What "aven" is often heard as. At the very start of a phrase that is otherwise a known
    # command ("even open safari"), these count as the wake word.
    WAKE_SOUNDALIKES = frozenset(["even", "evan", "avon", "haven", "heaven", "ivan", "eben", "avan",
                                  "aben", "evon", "avion", "ebon"])
    # Conversation mode: after "Hey Aven" (or ⌥ Space) Aven stays awake, so the next commands
    # need no wake word. It dozes off after FOLLOWUP_SECONDS without a command.
    CONVERSATION_MODE = True
    FOLLOWUP_SECONDS = 20.0
    WAKE_ONLY_SECONDS = 8.0    # the window when conversation mode is off (just "Hey Aven", then the command)

    # API
    _RAW_KEY = os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if _RAW_KEY.startswith("YAIza"):
        _RAW_KEY = _RAW_KEY[1:]
    GEMINI_API_KEY: str = _RAW_KEY if _RAW_KEY and not _RAW_KEY.lower().startswith("your_key") and len(_RAW_KEY) > 15 else ""

    # Models
    CHAT_MODEL    = "gemini-flash-latest"    # fast conversation
    INTENT_MODEL  = "gemini-flash-lite-latest"  # (legacy name; routing uses llm_provider)
    VISION_MODEL  = "gemini-flash-latest"    # screen reading (supports vision)

    # Voice
    TTS_ENGINE = os.getenv("TTS_ENGINE", "edge-tts").lower().strip()  # edge-tts (neural) | say (macOS)
    VOICE_NAME = os.getenv("VOICE_NAME", "en-IN-PrabhatNeural")       # edge-tts voice
    TTS_RATE   = os.getenv("TTS_RATE", "+0%")                          # edge-tts rate, e.g. +10%
    TTS_ONLINE_TIMEOUT = 5     # seconds to wait for the online voice before answering with the Mac's own voice
    TTS_FALLBACK_VOICE = os.getenv("TTS_FALLBACK_VOICE", "Daniel")     # macOS say voice used offline
    VOICE_RATE = int(os.getenv("VOICE_SPEED", "190"))                  # macOS say words-per-minute
    STT_MODEL  = os.getenv("STT_MODEL", "base.en")   # Whisper size, set from Settings → Speech recognition
    STT_APPLE = False   # Settings → Voice engine → Apple Speech (Indian English); Whisper is the fallback
    STT_LANGUAGE = os.getenv("STT_LANGUAGE", "en-IN")  # en-IN handles South Asian + Global English accents & names
    STT_ONLINE_FIRST = False   # True = try Google speech-to-text before offline Whisper (Settings → General)
    # Loudness a phrase must reach to be transcribed (Settings → Microphone sensitivity).
    # Distant voices / TV are quieter than someone talking at the Mac. 0 = hear everything.
    MIN_SPEECH_LEVEL = 300
    SENSITIVITY_LEVELS = {"high": 0, "normal": 300, "low": 800}
    VOICE_LOCK = os.getenv("VOICE_LOCK", "0") == "1"   # 1 = obey only the enrolled voice (voice_profile.npz)
    VOICE_MATCH_THRESHOLD = float(os.getenv("VOICE_MATCH_THRESHOLD", "0.70"))
    NEWS_BRIEFING_TIME = os.getenv("NEWS_BRIEFING_TIME", "09:00")  # daily auto-briefing time, HH:MM
    NEWS_TOPICS = os.getenv("NEWS_TOPICS", "")  # comma-separated topics for the daily briefing, e.g. "technology,cricket"

    # Audio
    SAMPLE_RATE    = 16000
    CHUNK_SIZE     = 512        # 32ms frames — native frame size of the Silero VAD
    CHANNELS       = 1
    # Energy fallback (only used if Silero VAD / onnxruntime is unavailable)
    SILENCE_THRESHOLD  = int(os.getenv("SILENCE_THRESHOLD", "140"))
    NOISE_FLOOR_ALPHA  = float(os.getenv("NOISE_FLOOR_ALPHA", "0.95"))
    NOISE_MARGIN       = float(os.getenv("NOISE_MARGIN", "1.8"))
    # Neural voice activity detection (Silero) — robust to fans, typing, quiet voices
    VAD_START_PROB     = float(os.getenv("VAD_START_PROB", "0.5"))    # prob to treat a frame as speech
    VAD_END_PROB       = float(os.getenv("VAD_END_PROB", "0.20"))     # low hysteresis so soft ending words aren't clipped
    PRE_ROLL_SECONDS   = float(os.getenv("PRE_ROLL_SECONDS", "0.5"))  # audio kept before speech starts (no clipped first word)
    END_SILENCE_SECONDS = float(os.getenv("END_SILENCE_SECONDS", "0.55"))  # pause that ends a command (split commands are re-joined)
    MAX_UTTERANCE_SECONDS = float(os.getenv("MAX_UTTERANCE_SECONDS", "15"))
    MIN_UTTERANCE_SECONDS = float(os.getenv("MIN_UTTERANCE_SECONDS", "0.3"))  # min real speech (filters clicks/coughs)
    STT_THREADS        = int(os.getenv("STT_THREADS", "4"))  # M1 performance cores
    STT_BEAM_SIZE      = int(os.getenv("STT_BEAM_SIZE", "5"))

    # Session
    SESSION_TIMEOUT       = 20    # seconds of silence → back to idle
    CONFIRMATION_TIMEOUT  = 10
    CONFIRMATION_RETRIES  = 2

    # Message monitor
    MESSAGE_CHECK_INTERVAL = 3
    MESSAGING_APPS = ["Messages", "WhatsApp", "Discord", "Telegram"]

    # Proactive
    PROACTIVE_IDLE_THRESHOLD = int(os.getenv("IDLE_CHECK_SECONDS", "1200"))   # 20 minutes of quiet before check-in
    PROACTIVE_LATE_NIGHT_HOUR = 23
    PROACTIVE_INTERVAL = 1                                                     # Check timers every second: reminders are on time
    MIC_OFF_REMINDER_MINUTES = int(os.getenv("MIC_OFF_REMINDER_MINUTES", "25")) # Every 25 minutes while mic is off
    WATER_REMINDER_MINUTES = int(os.getenv("WATER_REMINDER_MINUTES", "45"))     # Every 45 minutes (always)
    # Switches and extra timers, set live from Settings → Reminders (reminders are always spoken)
    WATER_REMINDER_ENABLED = True
    BREAK_REMINDER_ENABLED = True
    BREAK_REMINDER_MINUTES = 60
    EYE_REMINDER_ENABLED = False
    EYE_REMINDER_MINUTES = 20
    MIC_OFF_REMINDER_ENABLED = True
    OPENJARVIS_ENABLED = False     # Settings → OpenJarvis: heavy tasks go to the OpenJarvis CLI
    IDLE_CHECKIN_ENABLED = True
    LATE_NIGHT_ENABLED = True
    NEWS_BRIEFING_ENABLED = True

    # Conversation memory
    MAX_HISTORY_TURNS = 12   # how many user/assistant turns to keep

    # URLs
    URLS: Dict[str, str] = {
        "label_studio": "https://ls.jscaptcha.com/projects?page=1",
        "desh":         "https://dash.jscaptcha.com/home",
        "youtube":      "https://youtube.com",
        "instagram":    "https://instagram.com",
        "facebook":     "https://facebook.com",
        "google":       "https://google.com",
        "github":       "https://github.com",
        "gmail":        "https://mail.google.com",
        "chatgpt":      "https://chatgpt.com",
        "claude":       "https://claude.ai",
        "gemini":       "https://gemini.google.com",
        "reddit":       "https://reddit.com",
        "stackoverflow": "https://stackoverflow.com",
        "linkedin":     "https://linkedin.com",
        "twitter":      "https://x.com",
        "x":            "https://x.com",
        "netflix":      "https://netflix.com",
        "drive":        "https://drive.google.com",
        "maps":         "https://maps.google.com",
        "amazon":       "https://amazon.com",
    }

    # Fuzzy shortcuts
    SHORTCUTS: Dict[str, List[str]] = {
        "label_studio": ["label studio", "open label", "open ls"],
        "desh":  ["open desh", "desh dashboard"],
        "sleep": ["sleep", "go to sleep", "close laptop", "ghuma", "laptop ghuma"],
        "lock":  ["lock laptop", "lock screen", "lock kor"],
        "quit":  ["quit aven", "close aven", "aven bye", "aven exit"],
    }


# ══════════════════════════════════════════════════════════════
#                        LOGGING
# ══════════════════════════════════════════════════════════════

def _setup_logging() -> logging.Logger:
    log = logging.getLogger("aven")
    log.setLevel(logging.INFO)
    # Replace console handlers only; keep the optional aven.log file handler
    log.handlers = [h for h in log.handlers if type(h) is not logging.StreamHandler]
    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s")
    sh  = logging.StreamHandler()
    sh.setFormatter(fmt)
    sh.setLevel(logging.INFO)
    log.addHandler(sh)
    return log

logger = _setup_logging()


# ══════════════════════════════════════════════════════════════
#                   CONFIRMATION HELPERS
# ══════════════════════════════════════════════════════════════

class ConfirmHelper:
    """Simple yes/no detection for voice confirmations."""

    CONFIRM_YES = frozenset([
        "yes", "yeah", "yep", "sure", "ok", "okay", "confirm", "send", "go",
        "absolutely", "definitely", "correct", "right", "do it", "go ahead",
    ])
    CONFIRM_NO = frozenset([
        "no", "nope", "cancel", "stop", "don't", "dont", "never", "negative",
    ])

    @classmethod
    def is_yes(cls, text: str) -> bool:
        t = text.lower().strip()
        return any(w in t for w in cls.CONFIRM_YES)

    @classmethod
    def is_no(cls, text: str) -> bool:
        t = text.lower().strip()
        return any(w in t for w in cls.CONFIRM_NO)


# ══════════════════════════════════════════════════════════════
#                   CONVERSATION MEMORY
# ══════════════════════════════════════════════════════════════

@dataclass
class Turn:
    role: str   # "user" or "assistant"
    text: str
    timestamp: float = field(default_factory=time.time)

class ConversationMemory:
    """Keeps the last N turns for natural multi-turn conversation."""

    def __init__(self, max_turns: int = Config.MAX_HISTORY_TURNS):
        self.max_turns = max_turns
        self._turns: List[Turn] = []
        self._lock = threading.Lock()

    def add(self, role: str, text: str):
        with self._lock:
            self._turns.append(Turn(role=role, text=text))
            if len(self._turns) > self.max_turns * 2:
                self._turns = self._turns[-(self.max_turns * 2):]

    def get_history(self) -> List[Dict[str, str]]:
        with self._lock:
            return [{"role": t.role, "parts": [t.text]} for t in self._turns]

    def get_messages(self, max_turns: int = 4) -> List[Dict[str, str]]:
        """Get standard messages list formatted for OpenAI/Ollama/OpenRouter/Gemini."""
        with self._lock:
            recent = self._turns[-(max_turns * 2):] if max_turns else self._turns
            msgs = []
            for t in recent:
                role = "assistant" if t.role in ("model", "assistant") else "user"
                msgs.append({"role": role, "content": t.text})
            return msgs

    def clear(self):
        with self._lock:
            self._turns.clear()

    @property
    def last_user_text(self) -> str:
        with self._lock:
            for t in reversed(self._turns):
                if t.role == "user":
                    return t.text
        return ""

    def summary(self) -> str:
        with self._lock:
            return " | ".join(f"{t.role}: {t.text[:40]}" for t in self._turns[-4:])


# ══════════════════════════════════════════════════════════════
#                   MESSAGE CONTEXT
# ══════════════════════════════════════════════════════════════

class MessageContext:
    def __init__(self):
        self._lock  = threading.Lock()
        self.platform: Optional[str] = None
        self.sender:   Optional[str] = None
        self.content:  Optional[str] = None
        self.timestamp: Optional[float] = None

    def set(self, platform: str, sender: str, content: str):
        with self._lock:
            self.platform  = platform
            self.sender    = sender
            self.content   = content
            self.timestamp = time.time()

    def clear(self):
        with self._lock:
            self.platform = self.sender = self.content = self.timestamp = None

    def is_valid(self, max_age: int = 300) -> bool:
        with self._lock:
            return bool(self.platform) and (time.time() - (self.timestamp or 0)) < max_age

    @property
    def snapshot(self) -> Dict:
        with self._lock:
            return {"platform": self.platform, "sender": self.sender, "content": self.content}


# ══════════════════════════════════════════════════════════════
#                   CONTACTS MANAGER
# ══════════════════════════════════════════════════════════════

class ContactManager:
    """
    contacts.json format:
    {
      "rafi": {
        "phone":    "+8801XXXXXXXXX",   ← for WhatsApp URL scheme & iMessage
        "telegram": "rafi_username",    ← Telegram @username
        "discord":  "Rafi#1234",        ← Discord display name for search
        "preferred": "whatsapp"
      }
    }
    """

    def __init__(self, filepath: Optional[str] = None):
        self.filepath = filepath or str(app_config.user_data_path("contacts.json"))
        self.contacts: Dict = {}
        self._load()

    def _load(self):
        try:
            if os.path.exists(self.filepath):
                with open(self.filepath, encoding="utf-8") as f:
                    self.contacts = json.load(f)
                logger.info(f"Loaded {len(self.contacts)} contacts")
            else:
                self.contacts = {
                    "example": {
                        "phone": "+8801XXXXXXXXX",
                        "telegram": "example_username",
                        "discord": "Example User",
                        "preferred": "whatsapp"
                    }
                }
                self._save()
                logger.info("Created default contacts.json — please fill in your contacts")
        except Exception as e:
            logger.error(f"Contacts load error: {e}")
            self.contacts = {}

    def _save(self):
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(self.contacts, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Contacts save error: {e}")

    def _find(self, name: str) -> Optional[Dict]:
        """Fuzzy contact lookup."""
        key = name.lower().strip()
        if key in self.contacts:
            return self.contacts[key]
        # Partial match
        for k, v in self.contacts.items():
            if key in k or k in key:
                return v
        # Fuzzy
        if fuzz:
            best_score, best_val = 0, None
            for k, v in self.contacts.items():
                s = fuzz.ratio(key, k)
                if s > best_score:
                    best_score, best_val = s, v
            if best_score >= 70:
                return best_val
        return None

    def get_phone(self, name: str) -> Optional[str]:
        c = self._find(name)
        return c.get("phone") if c else None

    def get_telegram(self, name: str) -> Optional[str]:
        c = self._find(name)
        return c.get("telegram") if c else None

    def get_discord(self, name: str) -> Optional[str]:
        c = self._find(name)
        return c.get("discord") if c else None

    def get_preferred(self, name: str) -> Tuple[Optional[str], Optional[str]]:
        c = self._find(name)
        if not c:
            return None, None
        pref = c.get("preferred", "whatsapp")
        handle = c.get("phone") if pref == "whatsapp" else c.get(pref)
        if handle:
            return pref, handle
        # fallback order
        for plat in ("whatsapp", "telegram", "discord", "imessage"):
            h = c.get("phone") if plat == "whatsapp" else c.get(plat)
            if h:
                return plat, h
        return None, None


# ══════════════════════════════════════════════════════════════
#                   SCREEN READER  (Gemini Vision)
# ══════════════════════════════════════════════════════════════

class ScreenReader:
    """Takes a screenshot and analyzes it with Vision LLM (Ollama / OpenRouter / Gemini / Local)."""

    def __init__(self, api_key: str = ""):
        self._api_key = api_key
        self._llm = get_llm() if get_llm else None
        self._last_analysis = ""
        self._last_time = 0.0
        self._cache_ttl = 8.0   # seconds before re-taking screenshot
        self._lock = threading.Lock()
        self._init()

    def _init(self):
        if self._llm and self._llm.is_available:
            logger.info(f"🖥️  Screen reader ready ({self._llm.active_provider})")
        else:
            logger.info("🖥️  Screen reader in standby mode")

    def _take_screenshot(self) -> Optional[bytes]:
        try:
            path = "/tmp/aven_screen.png"
            subprocess.run(["screencapture", "-x", path], check=True, timeout=5)
            with open(path, "rb") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Screenshot error: {e}")
            return None

    def _analyze_local(self) -> str:
        """Fast local screen inspection via macOS System Events + Browser Tab (<0.1s)."""
        script = '''
        set appName to ""
        set winTitle to ""
        tell application "System Events"
            try
                set frontProc to first process whose frontmost is true
                set appName to name of frontProc
                try
                    set winTitle to name of front window of frontProc
                end try
            end try
        end tell
        set browserInfo to ""
        if appName is "Google Chrome" then
            try
                tell application "Google Chrome"
                    set browserInfo to (title of active tab of front window) & " (" & (URL of active tab of front window) & ")"
                end tell
            end try
        else if appName is "Safari" then
            try
                tell application "Safari"
                    set browserInfo to (name of current tab of front window) & " (" & (URL of current tab of front window) & ")"
                end tell
            end try
        end if
        return appName & "|||" & winTitle & "|||" & browserInfo
        '''
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=2.0)
            if r.returncode == 0 and r.stdout.strip():
                parts = r.stdout.strip().split("|||")
                app = parts[0].strip() if len(parts) > 0 else ""
                win = parts[1].strip() if len(parts) > 1 else ""
                binfo = parts[2].strip() if len(parts) > 2 else ""
                if binfo:
                    return f"You are in {app} viewing {binfo}, Boss."
                if app and win:
                    return f"You have {app} open on '{win}', Boss."
                if app:
                    return f"You currently have {app} open on your screen, Boss."
        except Exception:
            pass
        return "Your macOS desktop is active right now, Boss."

    def analyze(self, prompt: str = None) -> str:
        with self._lock:
            if not self._llm or not self._llm.is_available:
                return self._analyze_local()

            now = time.time()
            if not prompt and self._last_analysis and (now - self._last_time) < self._cache_ttl:
                return self._last_analysis

            data = self._take_screenshot()
            if not data:
                return self._analyze_local()

            try:
                question = prompt or (
                    "Describe what is on this screen briefly and naturally, "
                    "like you are explaining to someone what they are working on. "
                    "Keep it under 3 sentences."
                )
                result = self._llm.generate_vision(prompt=question, image_bytes=data, max_tokens=250)
                if not result:
                    return self._analyze_local()

                if not prompt:
                    self._last_analysis = result
                    self._last_time = now
                return result
            except Exception as e:
                logger.error(f"Screen analyze error: {e}")
                return self._analyze_local()

    def get_context_for_chat(self) -> str:
        """Get a brief screen context to inject into the AI prompt."""
        if not self._llm or not self._llm.is_available:
            return ""
        try:
            data = self._take_screenshot()
            if not data:
                return ""
            resp = self._llm.generate_vision(
                prompt="In one short sentence, what is the user working on right now?",
                image_bytes=data,
                max_tokens=60,
            )
            return resp.strip() if resp else ""
        except Exception:
            return ""


# ══════════════════════════════════════════════════════════════
#                   INTENT PARSER  (Gemini)
# ══════════════════════════════════════════════════════════════

@dataclass
class Intent:
    action: str          # message | reply | open_app | open_url | music | volume |
                         # brightness | sleep | lock | quit | time | screen | chat | dnd
                         # computer_use | shell | file_op | web_browse | web_search |
                         # schedule | reminder | cancel_task | list_tasks | workflow
    platform: str = ""   # whatsapp | telegram | discord | imessage
    contact: str  = ""
    message_body: str = ""
    app_name: str = ""
    query: str    = ""
    file_path: str = ""
    file_content: str = ""
    sub_action: str = ""    # e.g., create|read|delete for file_op
    raw: str      = ""
    target_bool: Optional[bool] = None
    data: Any = None        # action == "command": (Command, match) from the command library

class IntentParser:
    """
    Uses Gemini to parse voice commands into structured intents.
    Handles Banglish naturally without regex guesswork.
    Falls back to rule-based on API failure.
    """

    _SYSTEM = (
        "You are an intent parser for a voice-controlled computer use agent (like OpenClaw). "
        "Parse the user's command and return ONLY a valid JSON object. "
        "No explanation, no markdown, no backticks — just raw JSON.\n\n"
        "JSON fields:\n"
        "  action       : one of [message, reply, open_app, open_url, music, volume_up, "
        "volume_down, volume_mute, volume_unmute, brightness_up, brightness_down, "
        "sleep, lock, quit, time, screen, dnd, chat, "
        "computer_use, shell, file_op, web_browse, web_search, "
        "schedule, reminder, cancel_task, list_tasks, workflow]\n"
        "  platform     : whatsapp | telegram | discord | imessage | '' (empty if not mentioned)\n"
        "  contact      : contact name (string) or ''\n"
        "  message_body : message text or '' (empty means ask user)\n"
        "  app_name     : app to open or ''\n"
        "  query        : the question/text if action is chat, music, shell, web_search, computer_use, etc.\n"
        "  file_path    : file path for file_op or ''\n"
        "  file_content : content for file creation or ''\n"
        "  sub_action   : for file_op: create|read|delete|move|copy|list|search|info  "
        "for web_browse: navigate|back|forward|refresh|new_tab|close_tab|summarize\n\n"
        "Examples:\n"
        "  'message rafi on whatsapp say hi bro' → {\"action\":\"message\",\"platform\":\"whatsapp\",\"contact\":\"rafi\",\"message_body\":\"hi bro\",\"app_name\":\"\",\"query\":\"\",\"file_path\":\"\",\"file_content\":\"\",\"sub_action\":\"\"}\n"
        "  'run git status' → {\"action\":\"shell\",\"platform\":\"\",\"contact\":\"\",\"message_body\":\"\",\"app_name\":\"\",\"query\":\"git status\",\"file_path\":\"\",\"file_content\":\"\",\"sub_action\":\"\"}\n"
        "  'click the blue submit button' → {\"action\":\"computer_use\",\"platform\":\"\",\"contact\":\"\",\"message_body\":\"\",\"app_name\":\"\",\"query\":\"click the blue submit button\",\"file_path\":\"\",\"file_content\":\"\",\"sub_action\":\"\"}\n"
        "  'create a file called hello.py with print hello world' → {\"action\":\"file_op\",\"platform\":\"\",\"contact\":\"\",\"message_body\":\"\",\"app_name\":\"\",\"query\":\"\",\"file_path\":\"hello.py\",\"file_content\":\"print('hello world')\",\"sub_action\":\"create\"}\n"
        "  'search google for latest AI papers' → {\"action\":\"web_search\",\"platform\":\"\",\"contact\":\"\",\"message_body\":\"\",\"app_name\":\"\",\"query\":\"latest AI papers\",\"file_path\":\"\",\"file_content\":\"\",\"sub_action\":\"\"}\n"
        "  'go to youtube' → {\"action\":\"web_browse\",\"platform\":\"\",\"contact\":\"\",\"message_body\":\"\",\"app_name\":\"youtube\",\"query\":\"\",\"file_path\":\"\",\"file_content\":\"\",\"sub_action\":\"navigate\"}\n"
        "  'remind me in 30 minutes to stretch' → {\"action\":\"reminder\",\"platform\":\"\",\"contact\":\"\",\"message_body\":\"stretch\",\"app_name\":\"\",\"query\":\"30\",\"file_path\":\"\",\"file_content\":\"\",\"sub_action\":\"\"}\n"
        "  'open chrome then navigate to gmail and check unread emails' → {\"action\":\"computer_use\",\"platform\":\"\",\"contact\":\"\",\"message_body\":\"\",\"app_name\":\"\",\"query\":\"open chrome, navigate to gmail, and check unread emails\",\"file_path\":\"\",\"file_content\":\"\",\"sub_action\":\"\"}\n"
    )

    def __init__(self, api_key: str = ""):
        self._api_key = api_key
        self._llm = get_llm() if get_llm else None
        self._init()

    def _init(self):
        if self._llm and self._llm.is_available:
            logger.info(f"🧠 Intent parser ready ({self._llm.active_provider})")
        else:
            logger.info("🧠 Intent parser running in Fast Local Mode")

    def parse(self, text: str) -> Intent:
        text = text.lower().strip()

        # Check local rules first for instant desktop control (<1ms latency)
        quick_intent = self._rule_based(text)
        if quick_intent.action != "chat":
            return quick_intent

        # If rule-based didn't catch an exact action, try LLM if available
        if self._llm and self._llm.is_available:
            try:
                resp = self._llm.generate(
                    prompt=f'Command: "{text}"',
                    system_prompt=self._SYSTEM,
                    temperature=0.05,
                    max_tokens=200,
                )
                raw_json = resp.strip()
                raw_json = re.sub(r"```(?:json)?|```", "", raw_json).strip()
                data = json.loads(raw_json)
                intent = Intent(
                    action       = data.get("action", "chat"),
                    platform     = data.get("platform", ""),
                    contact      = data.get("contact", ""),
                    message_body = data.get("message_body", ""),
                    app_name     = data.get("app_name", ""),
                    query        = data.get("query", text),
                    file_path    = data.get("file_path", ""),
                    file_content = data.get("file_content", ""),
                    sub_action   = data.get("sub_action", ""),
                    raw          = text,
                )
                logger.info(f"🧠 Intent: {intent.action} | app={intent.app_name} | query={intent.query[:40]}")
                return intent
            except Exception as e:
                logger.warning(f"Intent parse fallback ({e})")

        return quick_intent

    def rule_parse(self, text: str) -> Intent:
        """Instant, offline parse: the command library first, then the built-in rules. Never calls an AI."""
        return self._rule_based(text.strip())

    _MSG_PLATFORM = r'(?P<plat>whatsapp|telegram|discord|imessage|i message|messages|sms)'
    _LOCK_RE = (r'^lock(?:\s+(?:the|my|this))?(?:\s+(?:screen|mac|macbook|laptop|computer|pc|it))?$'
                r'|^lock\s+(?:it\s+)?down$|^lock\s+kor$')
    _SLEEP_RE = (r'^(?:go\s+to\s+sleep|sleep(?:\s+(?:now|mode))?'
                 r'|(?:sleep|put)(?:\s+(?:the|my|this))?\s+(?:mac|macbook|computer|laptop|system|pc|machine)(?:\s+to\s+sleep)?'
                 r'|put\s+(?:it|laptop)\s+to\s+sleep|close\s+laptop|laptop\s+ghuma|ghuma)$')

    @classmethod
    def _parse_message(cls, t_clean: str, text: str) -> Optional[Intent]:
        """"message rafi on whatsapp saying hi" / "text mom i'll be late" / "send hello to rafi" -> message intent."""
        plat_tail = rf'(?: (?:on|via|in|using|through|over) {cls._MSG_PLATFORM})?'
        m = re.match(
            rf'^(?:send (?:a |an )?(?:message|text|msg|dm) to|message|text|dm|msg|send (?:a |an )?(?P<plat0>whatsapp|telegram|discord|imessage)(?: message)? to)'
            rf' (?P<contact>[a-z]+)(?: (?P<contact2>[a-z]+))??{plat_tail}'
            rf'(?: (?:saying|say|that says|that|and say|to say|telling (?:him|her|them)))?(?: (?P<body>.+))?$', t_clean)
        if not m:
            m = re.match(rf'^(?:send|say) (?P<body>.+?) to (?P<contact>[a-z]+){plat_tail}$', t_clean)
        if not m:
            return None
        groups = m.groupdict()
        contact = groups["contact"]
        if contact in ("me", "it", "this", "that", "a", "the", "my", "to", "file", "files", "editor"):
            return None
        plat = (groups.get("plat") or groups.get("plat0") or "").replace("i message", "imessage")
        plat = "imessage" if plat in ("messages", "sms") else plat
        return Intent(action="message", platform=plat, contact=contact,
                      message_body=(groups.get("body") or "").strip(), raw=text)

    def _rule_based(self, text: str, _rescue: bool = True) -> Intent:
        t = text.lower().strip()
        t_clean = re.sub(r'[^\w\s]', ' ', t)
        t_clean = re.sub(r'\s+', ' ', t_clean).strip()

        # Strip wake words from command prefix ("hey aven open vs code" -> "open vs code")
        for wake in ("hey aven", "hi aven", "ok aven", "aven", "avin", "aiven"):
            if t_clean.startswith(f"{wake} "):
                t_clean = t_clean[len(wake) + 1:].strip()
            elif t_clean == wake:
                return Intent(action="chat", query="hello", raw=text)

        # Strip polite conversational wrappers
        t_clean = re.sub(r'^(?:please|can\s+you|could\s+you|would\s+you)\s+', '', t_clean).strip()
        t_clean = re.sub(r'\s+please$', '', t_clean).strip()
        n_words = len(t_clean.split())

        # ── OpenJarvis: "ask Jarvis to …" always; heavy jobs ("deep research …") when it's switched on ──
        if openjarvis is not None:
            oj = openjarvis.route(t_clean)
            if oj is not None and (oj.explicit or Config.OPENJARVIS_ENABLED):
                return Intent(action="openjarvis", query=oj.query, sub_action=oj.agent, raw=text, data=oj)

        # ── Command library (src/commands): whole-phrase matches, so it can't misfire on a question ──
        if command_registry is not None:
            hit = command_registry.match(text)
            if hit:
                return Intent(action="command", query=hit[0].id, raw=text, data=hit)

        msg_intent = self._parse_message(t_clean, text)
        if msg_intent is not None:
            return msg_intent

        if re.search(self._SLEEP_RE, t_clean):
            return Intent(action="sleep", raw=text)
        if re.search(self._LOCK_RE, t_clean):
            return Intent(action="lock", raw=text)

        # ── Daily Human Tools & Personal Assistant Suite (checked first) ──
        if re.search(r'\b(?:good\s+morning|morning\s+briefing|daily\s+briefing|brief\s+me|daily\s+brief|morning\s+brief)\b', t_clean):
            return Intent(action="morning_briefing", raw=text)
        if re.search(r'\b(?:system\s+(?:health|status|diagnostics|performance|metrics)|mac\s+(?:health|status)|pc\s+status|health\s+check)\b', t_clean):
            return Intent(action="system_health", raw=text)
        if re.search(r'\b(?:dark\s+mode|light\s+mode|night\s+mode|day\s+mode|toggle\s+dark\s+mode|switch\s+to\s+(?:dark|light|night|day)\s+mode|appearance|(?:go|make\s+it)\s+(?:dark|light))\b', t_clean):
            target = True if re.search(r'\b(?:dark|night)\b', t_clean) and not re.search(r'\b(?:light|day)\b', t_clean) else (False if re.search(r'\b(?:light|day)\b', t_clean) and not re.search(r'\b(?:dark|night)\b', t_clean) else None)
            return Intent(action="dark_mode", target_bool=target, raw=text)
        if re.search(r'\b(?:clean\s+workspace|declutter|hide\s+(?:other\s+|background\s+)?apps|clear\s+screen\s+clutter)\b', t_clean):
            return Intent(action="clean_workspace", raw=text)
        snap_m = re.search(r'\b(?:snap|split\s+screen|align\s+window)\b.*?\b(left|right|full|maximize)\b', t_clean) or \
                 re.search(r'\b(?:maximize|fullscreen)\s+window\b', t_clean) or \
                 re.search(r'\b(?:snap\s+left|snap\s+right)\b', t_clean)
        if snap_m:
            side = "left" if "left" in t_clean else ("right" if "right" in t_clean else "full")
            return Intent(action="snap_window", query=side, raw=text)
        if re.search(r'\b(?:pomodoro|focus\s+session|start\s+focus|focus\s+mode|work\s+session)\b', t_clean):
            return Intent(action="pomodoro", raw=text)
        if re.search(r'\b(?:network\s+(?:diagnostics|status|check)|(?:what\s+is\s+)?my\s+ip(?:\s+address)?|local\s+ip|ip\s+address)\b', t_clean):
            return Intent(action="network_diagnostics", raw=text)
        if re.search(r'\b(?:save|add|put|copy)\s+(?:my\s+|the\s+)?clipboard\s+(?:to\s+(?:my\s+)?notes?|note)\b', t_clean) or \
           re.search(r'\b(?:note|save)\s+clipboard\b', t_clean):
            return Intent(action="save_clipboard_note", raw=text)
        if re.search(r'\b(?:clear|empty|erase)\s+(?:my\s+|the\s+)?clipboard\b', t_clean):
            return Intent(action="clear_clipboard", raw=text)

        # Personal Name & Long-Term Memory
        if re.search(r'^(?:open|show|edit)\s+(?:my\s+)?(?:profile|myself(?:\s*\.?\s*json)?)$', t_clean):
            return Intent(action="open_profile", raw=text)
        name_m = re.search(r'^(?:my\s+name\s+is|call\s+me)\s+([a-zA-Z\s]+)$', t_clean)
        if name_m and not any(w in t_clean for w in ("tired", "busy", "here", "ready", "going", "fine", "ok", "good")):
            return Intent(action="set_user_name", query=name_m.group(1).strip(), raw=text)
        if re.search(r'\b(?:who\s+am\s+i|what\s+is\s+my\s+name|what\s+do\s+you\s+remember\s+about\s+me|what\s+do\s+you\s+know\s+about\s+me|my\s+profile)\b', t_clean):
            return Intent(action="recall_memory", raw=text)
        rem_m = re.search(r'^(?:remember\s+(?:that\s+)?|dont\s+forget\s+(?:that\s+)?)(.+)', t_clean)
        if rem_m:
            return Intent(action="remember_fact", query=rem_m.group(1).strip(), raw=text)
        if re.search(r'\b(?:clear|forget|erase|delete)\s+(?:all\s+)?(?:my\s+)?(?:memory|profile|facts\s+about\s+me)\b|\bforget\s+everything\b', t_clean):
            return Intent(action="clear_memory", raw=text)

        memo_m = re.search(r'^(?:memo|scratchpad|desktop\s+memo|quick\s+memo)\s+(.*)', t_clean)
        if memo_m:
            return Intent(action="desktop_memo", query=memo_m.group(1).strip(), raw=text)

        conv_m = re.search(r'\b(?:convert\s+)?(\d+(?:\.\d+)?)\s*([a-zA-Z°]+)\s+(?:to|in)\s+([a-zA-Z°]+)\b', t_clean)
        if conv_m and any(u in t_clean for u in ("usd", "dollar", "inr", "rupee", "eur", "euro", "gbp", "pound", "bdt", "taka", "celsius", "fahrenheit", "km", "mile", "meter", "feet", "inch", "cm", "kg", "lbs")):
            return Intent(action="convert_units", query=t_clean, raw=text)

        if re.search(r'\b(?:cancel|stop|clear|delete)\s+(?:the\s+|all\s+|my\s+)?timers?\b', t_clean):
            return Intent(action="cancel_timer", raw=text)
        if re.search(r'\b(?:set\s+(?:a\s+|an\s+)?timer|timer\s+for|start\s+(?:a\s+)?timer|countdown)\b', t_clean):
            return Intent(action="set_timer", query=t_clean, raw=text)
        if re.search(r'\b(?:clear|delete|erase)\s+(?:all\s+)?(?:my\s+)?notes\b', t_clean):
            return Intent(action="clear_notes", raw=text)
        if re.search(r'\b(?:read|show|what\s+are|list|tell\s+me)\s+(?:all\s+)?(?:my\s+)?notes\b', t_clean) or t_clean in ("my notes", "notes list"):
            return Intent(action="read_notes", raw=text)
        note_m = re.search(r'^(?:take\s+(?:a\s+)?note|make\s+(?:a\s+)?note|add\s+(?:a\s+)?note|note\s+down|write\s+down|note\s+that)\s*(?:that\s+|of\s+|to\s+)?(.*)', t_clean)
        if note_m:
            return Intent(action="add_note", query=note_m.group(1).strip(), raw=text)
        if re.search(r'\b(?:clear|delete|erase)\s+(?:all\s+)?(?:my\s+)?(?:to\s*do|todo)s?(?:\s+list)?\b', t_clean):
            return Intent(action="clear_todos", raw=text)
        if re.search(r'\b(?:read|show|what\s+s\s+on|what\s+is\s+on|list|tell\s+me)\s+(?:all\s+)?(?:my\s+)?(?:to\s*do|todo)s?(?:\s+list)?\b', t_clean) or t_clean in ("my todos", "my to do list", "to do list", "todo list"):
            return Intent(action="read_todos", raw=text)
        todo_m = re.search(r'^(?:add|put)\s+(.+?)\s+(?:to|on|in)\s+(?:my\s+)?(?:to\s*do|todo)(?:\s+list)?$', t_clean) or \
                 re.search(r'^(?:add\s+(?:a\s+)?(?:to\s*do|todo|task)|new\s+(?:to\s*do|todo|task))\s*(.*)', t_clean)
        if todo_m:
            return Intent(action="add_todo", query=todo_m.group(1).strip(), raw=text)
        # News: "latest news", "tell me about latest news", "news about cricket"
        news_m = re.search(r'\b(?:news|headlines)\b(?:\s+(?:about|on|for|of)\s+([^,]+))?', t_clean)
        if news_m and n_words <= 8 and not any(w in t_clean for w in ("search", "google", "browser", "youtube", "facebook", "open")):
            return Intent(action="news", query=(news_m.group(1) or "").strip(), raw=text)
        weather_m = re.search(r'\b(?:weather|temperature|forecast)\b(?:.*?\b(?:in|at|for)\s+([a-z ]+))?', t_clean)
        if weather_m and n_words <= 9 and not re.search(r'\btemperature\s+(?:of|for|to|at\s+which)\b|\b(?:body|room|boiling|melting|freezing|cooking|oven|cpu|gpu)\s+temperature\b', t_clean) \
                and not any(w in t_clean for w in ("search", "google", "browser", "youtube", "facebook", "open")):
            return Intent(action="weather", query=(weather_m.group(1) or "").replace("today", "").replace("now", "").strip(), raw=text)
        if re.search(r'\b(?:disk\s*space|storage\s*(?:left|space|status)?|disk\s*usage|free\s*space)\b', t_clean) and "open" not in t_clean:
            return Intent(action="disk_space", raw=text)
        if re.search(r'\b(?:wi\s*fi|wifi|internet\s+connection|which\s+network|what\s+network)\b', t_clean) and not t_clean.startswith(("turn", "open")):
            return Intent(action="wifi_status", raw=text)
        if re.search(r'\b(?:read|what\s+s\s+on|what\s+is\s+on|check)\s+(?:my\s+|the\s+)?clipboard\b', t_clean) or t_clean == "clipboard":
            return Intent(action="clipboard", raw=text)
        if re.search(r'\d', t) and re.search(r'(?:\bplus\b|\bminus\b|\btimes\b|multiplied|divided|\bover\b|percent|%|\d\s*[x*/+\-]\s*\d)', t) and \
                re.search(r'^(?:(?:hey\s+)?aven\s+)?(?:calculate|compute|what\s+is|what\s+s|whats|how\s+much\s+is|\d)', t_clean):
            return Intent(action="calculate", query=t, raw=text)
        if n_words <= 6 and re.search(r'\b(?:tell\s+me\s+a\s+joke|joke|make\s+me\s+laugh|something\s+funny)\b', t_clean):
            return Intent(action="joke", raw=text)
        if n_words <= 5 and re.search(r'\b(?:quote|motivate\s+me|motivation|inspire\s+me)\b', t_clean):
            return Intent(action="quote", raw=text)

        # ── Browser tabs & navigation ────────────────────────
        if re.search(r'^(?:open\s+)?(?:a\s+)?new\s+tab$', t_clean):
            return Intent(action="new_tab", raw=text)
        if re.search(r'^(?:reopen|restore|undo\s+close)(?:\s+(?:the\s+|my\s+)?(?:last\s+|previous\s+)?(?:closed\s+)?tabs?)?$', t_clean):
            return Intent(action="reopen_tab", raw=text)
        if re.search(r'\b(?:next\s+tab|tab\s+right|switch\s+tab)\b', t_clean):
            return Intent(action="next_tab", raw=text)
        if re.search(r'\b(?:previous\s+tab|prev\s+tab|last\s+tab|tab\s+left)\b', t_clean):
            return Intent(action="prev_tab", raw=text)
        if re.search(r'^(?:refresh|reload)(?:\s+(?:the\s+|this\s+)?(?:page|tab|site))?$', t_clean):
            return Intent(action="refresh_page", raw=text)
        if re.search(r'^(?:go\s+back|navigate\s+back|previous\s+page)$', t_clean):
            return Intent(action="web_browse", sub_action="back", raw=text)
        if re.search(r'^(?:go\s+forward|navigate\s+forward|next\s+page)$', t_clean):
            return Intent(action="web_browse", sub_action="forward", raw=text)
        if re.search(r'\b(?:summarize|summarise|read)\s+(?:this\s+|the\s+)?(?:page|website|article|tab)\b', t_clean):
            return Intent(action="web_browse", sub_action="summarize", raw=text)
        if re.search(r'^(?:click|play|open|select)\s+(?:on\s+)?(?:the\s+)?(?:first|1st|second|2nd|third|3rd|top)\s+(?:video|result|link)\b', t_clean):
            return Intent(action="computer_use", query=t_clean, raw=text)
        if re.search(r'^(?:switch\s+(?:app|apps|application|window)|next\s+app|change\s+app)$', t_clean):
            return Intent(action="switch_app", raw=text)
        if re.search(r'^(?:scroll\s+down|page\s+down|go\s+down)$', t_clean):
            return Intent(action="scroll_down", raw=text)
        if re.search(r'^(?:scroll\s+up|page\s+up|go\s+up)$', t_clean):
            return Intent(action="scroll_up", raw=text)
        # ── Quit App (Command + Q) ───────────────────────────
        quit_match = re.search(r'^(?:quit|exit|force\s+close|terminate|kill)\s+(.+)', t_clean)
        if quit_match:
            target = quit_match.group(1).strip()
            if target in ("aven", "yourself", "all"):
                return Intent(action="quit", raw=text)
            return Intent(action="quit_app", app_name=target, query=target, raw=text)

        # ── Close Window / Red X Button (Command + W) ────────
        close_match = re.search(r'^(?:close)\s*(.*)', t_clean)
        if close_match:
            target = close_match.group(1).strip()
            if target in ("aven", "yourself"):
                return Intent(action="quit", raw=text)
            if target in ("", "window", "this", "this window", "current window", "tab", "this tab", "app",
                          "the window", "the tab", "the app", "it", "this app", "current tab", "that", "that window"):
                return Intent(action="close_window", app_name="", query=target, raw=text)
            return Intent(action="close_window", app_name=target, query=target, raw=text)

        # ── Shut Window (not "shut up" — that's mute) ────────
        shut_match = re.search(r'^shut\s+(?!up\b)(?:the\s+)?(.+)', t_clean)
        if shut_match:
            target = shut_match.group(1).strip()
            if target in ("window", "this window", "current window", "tab", "this tab", "app",
                          "the app", "it", "this app", "that", "that window", "this"):
                return Intent(action="close_window", app_name="", query=target, raw=text)
            return Intent(action="close_window", app_name=target, query=target, raw=text)

        # ── 0. Discord Voice, Mic, Channels & WhatsApp/Telegram/Meet Calls ──
        # Discord Leave Voice / Disconnect Voice (checked first for instant accuracy)
        if re.search(
            r'^(?:leave|disconnect(?:\s+from)?|exit|cut|end|stop|drop)\s+(?:the\s+|my\s+)?(?:discord\s+)?voice(?:\s+chat|\s+channel|\s+call)?(?:\s+(?:on|in|from)\s+discord)?$'
            r'|^discord\s+(?:leave|disconnect|exit|cut|end|drop)(?:\s+(?:voice|channel|chat|call))?$'
            r'|^(?:leave|disconnect(?:\s+from)?|exit)\s+discord(?:\s+(?:voice|channel|chat|call))?$',
            t_clean
        ):
            return Intent(action="discord_leave_voice", raw=text)

        # Cut / End Call (WhatsApp, Telegram, Discord, Google Meet)
        cut_m = re.search(
            r'^(?:cut|end|hang\s+up|disconnect|drop|stop|leave)\s+(?:the\s+|my\s+)?(?:(whatsapp|telegram|discord|google\s+meet|meet)\s+)?(?:voice\s+|video\s+)?calls?(?:\s+(?:on|in|from)\s+(whatsapp|telegram|discord|google\s+meet|meet))?$'
            r'|^(?:hang\s+up|leave\s+meet|leave\s+google\s+meet)(?:\s+(?:on|in)\s+(whatsapp|telegram|discord|google\s+meet|meet))?$'
            r'|^(?:cut|disconnect|hang\s+up|end|drop)\s+(whatsapp|telegram|discord|google\s+meet|meet)$'
            r'|^(whatsapp|telegram|discord|google\s+meet|meet)\s+(?:cut|disconnect|hang\s+up|end|drop)(?:\s+call)?$',
            t_clean
        )
        if cut_m:
            plat = (cut_m.group(1) or cut_m.group(2) or cut_m.group(3) or cut_m.group(4) or "").strip()
            if not plat and "meet" in t_clean:
                plat = "meet"
            elif not plat and "discord" in t_clean:
                plat = "discord"
            return Intent(action="cut_call", platform=plat, raw=text)

        # Discord Join Voice
        join_v = re.search(
            r'^(?:join|connect\s+to|enter)\s+(?:the\s+)?(?:discord\s+)?(voice(?:\s+chat|\s+channel)?)(?:\s+(?:on|in)\s+discord)?$'
            r'|^discord\s+join\s+(voice(?:\s+chat|\s+channel)?)$',
            t_clean
        )
        if join_v:
            ch = (join_v.group(1) or join_v.group(2) or "voice").strip()
            return Intent(action="discord_join_voice", query=ch, raw=text)

        # Unmute Mic on Discord / Meet / WhatsApp / Telegram (checked BEFORE mute)
        unmute_m = re.search(
            r'^(?:unmute|un\s+mute)\s+(?:my\s+|the\s+)?(?:mic|microphone|mice|mike|voice|discord|whatsapp|telegram|google\s+meet|meet)(?:\s+(?:on|in|from)\s+(discord|whatsapp|telegram|google\s+meet|meet))?$'
            r'|^(discord|whatsapp|telegram|google\s+meet|meet)\s+(?:unmute|un\s+mute)(?:\s+(?:mic|microphone|mice|mike))?$'
            r'|^(?:unmute|un\s+mute)\s+(?:on|in|from)\s+(discord|whatsapp|telegram|google\s+meet|meet)$',
            t_clean
        )
        if unmute_m:
            plat = (unmute_m.group(1) or unmute_m.group(2) or unmute_m.group(3) or "").strip()
            if not plat:
                for p in ("discord", "whatsapp", "telegram", "google meet", "meet"):
                    if p in t_clean:
                        plat = p
                        break
            return Intent(action="discord_unmute", platform=plat, raw=text)

        # Mute Mic on Discord / Meet / WhatsApp / Telegram
        mute_m = re.search(
            r'^mute\s+(?:my\s+|the\s+)?(?:mic|microphone|mice|mike|discord|whatsapp|telegram|google\s+meet|meet)(?:\s+(?:on|in|from)\s+(discord|whatsapp|telegram|google\s+meet|meet))?$'
            r'|^(discord|whatsapp|telegram|google\s+meet|meet)\s+mute(?:\s+(?:mic|microphone|mice|mike))?$'
            r'|^mute\s+(?:on|in|from)\s+(discord|whatsapp|telegram|google\s+meet|meet)$',
            t_clean
        )
        if mute_m:
            plat = (mute_m.group(1) or mute_m.group(2) or mute_m.group(3) or "").strip()
            if not plat:
                for p in ("discord", "whatsapp", "telegram", "google meet", "meet"):
                    if p in t_clean:
                        plat = p
                        break
            return Intent(action="discord_mute", platform=plat, raw=text)

        # Discord Deafen / Undeafen
        if re.search(r'^(?:undeafen|un\s+deafen)(?:\s+(?:on\s+|in\s+)?discord)?$|^discord\s+(?:undeafen|un\s+deafen)$', t_clean):
            return Intent(action="discord_undeafen", raw=text)
        if re.search(r'^deafen(?:\s+(?:on\s+|in\s+)?discord)?$|^discord\s+deafen$', t_clean):
            return Intent(action="discord_deafen", raw=text)

        # WhatsApp & Telegram Voice/Video Call Anyone by Name
        is_video_call = bool(re.search(r'\bvideo\s+call\b', t_clean))
        call_m1 = re.search(
            r'^(?:make\s+a\s+)?(?:video\s+|voice\s+|audio\s+)?call\s+(?:to\s+|with\s+)?(.+?)\s+(?:on|in|using|via|from)\s+(whatsapp|telegram|discord)$',
            t_clean
        )
        call_m2 = re.search(
            r'^(whatsapp|telegram)\s+(?:video\s+|voice\s+|audio\s+)?call\s+(?:to\s+|with\s+)?(.+)$',
            t_clean
        )
        call_m3 = re.search(
            r'^(?:open|in|on)\s+(whatsapp|telegram)\s+(?:and\s+)?(?:video\s+|voice\s+|audio\s+)?call\s+(?:to\s+|with\s+)?(.+)$',
            t_clean
        )
        call_m4 = re.search(
            r'^(?:make\s+a\s+)?(?:video\s+|voice\s+|audio\s+)?call\s+(?:to\s+|with\s+)?([a-z0-9 ]+)$',
            t_clean
        )
        if call_m1:
            return Intent(action="call_contact", contact=call_m1.group(1).strip(), platform=call_m1.group(2).strip(),
                          sub_action="video" if is_video_call else "audio", raw=text)
        if call_m2:
            return Intent(action="call_contact", contact=call_m2.group(2).strip(), platform=call_m2.group(1).strip(),
                          sub_action="video" if is_video_call else "audio", raw=text)
        if call_m3:
            return Intent(action="call_contact", contact=call_m3.group(2).strip(), platform=call_m3.group(1).strip(),
                          sub_action="video" if is_video_call else "audio", raw=text)
        if call_m4 and call_m4.group(1).strip() not in ("me", "it", "back"):
            return Intent(action="call_contact", contact=call_m4.group(1).strip(), platform="",
                          sub_action="video" if is_video_call else "audio", raw=text)

        # Discord Open Channel / Group of the Server
        discord_ch_m = re.search(
            r'^(?:open|go\s+to|switch\s+to|show)\s+(?:the\s+)?(.+?)\s+(?:(?:channel|group)\s+)?(?:on|in|from|of)\s+(?:the\s+)?(?:discord|server)(?:\s+server|\s+group|\s+channel)?$'
            r'|^(?:open|go\s+to|switch\s+to)\s+discord\s+(?:and\s+(?:open|go\s+to)\s+)?(?:channel\s+|group\s+)?(.+)$'
            r'|^(?:open|go\s+to|switch\s+to)\s+(?:the\s+)?(.+?)\s+(?:channel|group)(?:\s+(?:of|in|on)\s+(?:the\s+)?(?:server|discord))?$',
            t_clean
        )
        if discord_ch_m:
            ch = (discord_ch_m.group(1) or discord_ch_m.group(2) or discord_ch_m.group(3) or "").strip()
            if ch and ch not in ("discord", "youtube", "whatsapp", "telegram", "chrome", "browser"):
                if ch in ("voice", "voice channel"):
                    return Intent(action="discord_join_voice", query="voice", raw=text)
                return Intent(action="discord_channel", query=ch, raw=text)

        # Direct open of known Project SHIELD Discord channels ("open spicrawl", "open daily report", "open general", etc.)
        if DiscordAndCallAgent:
            open_ch_direct = re.search(r'^(?:open|go\s+to|switch\s+to)\s+(?:the\s+)?(.+)$', t_clean)
            if open_ch_direct:
                cand = open_ch_direct.group(1).strip()
                if cand in DiscordAndCallAgent.DISCORD_CHANNELS:
                    return Intent(action="discord_channel", query=cand, raw=text)

        # ── 1A. Browser Search, YouTube Search & Facebook Search (checked BEFORE open_app) ──
        def _extract_search_q(s: str, plat_pat: str) -> str:
            q = re.sub(
                rf'^(?:(?:open|launch|go\s+to|in|on|at|from|using|use)\s+)?(?:the\s+)?(?:{plat_pat})\s+'
                r'(?:and\s+)?(?:(?:search|look\s+up|find|play|watch|show|chat\s+with|chat|for)\s+)?(?:it\s+)?(?:for\s+|about\s+|on\s+|in\s+|with\s+)?',
                '', s
            ).strip()
            q = re.sub(
                r'^(?:(?:search|look\s+up|find|play|watch|show|that\s*s|thats|it\s*s|its|chat\s+with|chat)\s+)(?:it\s+)?(?:for\s+|about\s+)?'
                rf'(?:(?:on|in|at|from)\s+)?(?:the\s+)?(?:{plat_pat})\b\s*(?:for\s+|about\s+)?',
                '', q
            ).strip()
            q = re.sub(
                r'^(?:(?:search|look\s+up|find|play|watch|show|that\s*s|thats|it\s*s|its|chat\s+with|chat)\s+)(?:it\s+)?(?:for\s+|about\s+)?',
                '', q
            ).strip()
            q = re.sub(
                rf'\s+(?:(?:on|in|at|from|using|been)\s+)?(?:the\s+)?(?:{plat_pat})$',
                '', q
            ).strip()
            q = re.sub(r'^(?:that\s*s|thats)\s+been$', '', q).strip()
            return q

        _browser_pat = r'web\s+browser|browser|google\s+chrome|chrome|safari|google|web'
        _ends_browser = bool(re.search(rf'\b(?:on|in)\s+(?:the\s+)?(?:{_browser_pat})$', t_clean))
        _ends_youtube = bool(re.search(r'\b(?:on|in)\s+youtube$', t_clean) and not re.search(r'^(?:open|launch|close|quit)\s+(?:in\s+|on\s+)?youtube$', t_clean))
        _ends_facebook = bool(re.search(r'\b(?:on|in)\s+(?:facebook|fb)$', t_clean) and not re.search(r'^(?:open|launch|close|quit)\s+(?:in\s+|on\s+)?(?:facebook|fb)$', t_clean))

        # YouTube Search: "youtube search X", "search youtube for X", "search on youtube X",
        # "open youtube and <anything>", "<anything> in youtube", "<anything> on youtube"
        if not _ends_browser and not _ends_facebook and (
            re.search(r'^(?:(?:open|launch|go\s+to|in|on)\s+)?youtube\s+(?:and\s+|for\s+|search\b|find\b|look\s+up\b|play\b|watch\b|show\b|chat\b)', t_clean)
            or re.search(r'^(?:search|find|look\s+up)\s+(?:it\s+)?(?:for\s+)?(?:(?:on|in)\s+)?youtube\b', t_clean)
            or _ends_youtube
        ):
            q = _extract_search_q(t_clean, r'youtube')
            if q:
                return Intent(action="youtube_search", query=q, raw=text)
            return Intent(action="open_app", app_name="youtube", query="youtube", raw=text)

        # Facebook Search: "facebook search X", "search facebook for X", "search on facebook X",
        # "open facebook and <anything>", "<anything> in facebook", "<anything> on facebook"
        if not _ends_browser and not _ends_youtube and (
            re.search(r'^(?:(?:open|launch|go\s+to|in|on)\s+)?(?:facebook|fb)\s+(?:and\s+|for\s+|search\b|find\b|look\s+up\b|show\b|chat\b)', t_clean)
            or re.search(r'^(?:search|find|look\s+up)\s+(?:it\s+)?(?:for\s+)?(?:(?:on|in)\s+)?(?:facebook|fb)\b', t_clean)
            or _ends_facebook
        ):
            q = _extract_search_q(t_clean, r'facebook|fb')
            if q:
                return Intent(action="facebook_search", query=q, raw=text)
            return Intent(action="open_app", app_name="facebook", query="facebook", raw=text)

        # Browser / Google / Web Search: "browser search X", "search browser for X",
        # "search in browser X", "google search X", "search on google X",
        # "open browser and <anything>", "<anything> on google", "<anything> in browser"
        if (
            re.search(rf'^(?:(?:open|launch|go\s+to|in|on)\s+)?(?:the\s+)?(?:{_browser_pat})\s+(?:and\s+|for\s+|search\b|find\b|look\s+up\b)', t_clean)
            or re.search(rf'^(?:search|find|look\s+up)\s+(?:it\s+)?(?:for\s+)?(?:(?:on|in)\s+)?(?:the\s+)?(?:{_browser_pat})\b', t_clean)
            or _ends_browser
        ):
            q = _extract_search_q(t_clean, _browser_pat)
            if q:
                return Intent(action="web_search", platform="browser", query=q, raw=text)
            return Intent(action="open_app", app_name="Google Chrome", query="Google Chrome", raw=text)

        # ── 1. App & URL Opening ─────────────────────────────
        # Deictic app reference ("open this app", "open it") — resolve to the last app used
        if re.match(r'^(?:open|launch|start)\s+(?:(?:this|that|the|current)\s+(?:app|application)|it|this|that)$', t_clean):
            return Intent(action="open_app", app_name="", query="", raw=text)
        open_match = re.search(r'^(?:open|launch|start|go\s+to|visit|bring\s+up|fire\s+up)\s+(?:up\s+)?(.+)', t_clean)
        if open_match:
            target = open_match.group(1).strip()
            return Intent(action="open_app", app_name=target, query=target, raw=text)

        direct_apps = (
            "youtube", "vscode", "vs code", "visual studio code", "code",
            "chrome", "google chrome", "safari", "terminal", "iterm",
            "finder", "spotify", "discord", "telegram", "whatsapp",
            "calculator", "notes", "calendar", "messages", "settings",
            "github", "gmail", "google", "chatgpt", "facebook", "browser", "web browser"
        )
        for app in direct_apps:
            if t_clean == app or t_clean == f"open {app}":
                return Intent(action="open_app", app_name=app, query=app, raw=text)

        # ── 2. General Web Search ────────────────────────────
        search_match = re.search(r'^(?:search(?:\s+online)?(?:\s+for)?|google|look\s+up|find\s+online(?:\s+for)?)\s+(.+)', t_clean)
        if search_match and not re.match(r'^(?:a\s+|the\s+)?files?\b', search_match.group(1).strip()):
            q = search_match.group(1).strip()
            plat = "browser" if t_clean.startswith("google ") else "generic"
            return Intent(action="web_search", platform=plat, query=q, raw=text)

        # ── 3. Media & Playback ──────────────────────────────
        if re.search(r'^(?:pause|resume|unpause|play\s+pause|toggle\s+music|continue\s+playing'
                     r'|(?:pause|resume|stop|toggle|unpause|continue)(?:\s+(?:the|my|this))?\s+(?:music|song|playback|video|track|audio)'
                     r'|(?:pause|resume)\s+(?:it|this|that))$', t_clean):
            return Intent(action="media_playpause", raw=text)
        if re.search(r'^(?:next|skip|(?:next|skip)(?:\s+(?:the|this|that))?\s+(?:song|track|one)|play\s+(?:the\s+)?next(?:\s+(?:song|track|one))?)$', t_clean):
            return Intent(action="media_next", raw=text)
        if re.search(r'^(?:(?:previous|prev|last)\s+(?:song|track)|go\s+back\s+a\s+(?:song|track)|play\s+(?:the\s+)?previous(?:\s+(?:song|track|one))?)$', t_clean):
            return Intent(action="media_prev", raw=text)
        if any(t_clean.startswith(w) for w in ("play ", "put on ", "listen to ")):
            song = re.sub(r'^(?:play|put\s+on|listen\s+to)\s+', '', t_clean).strip()
            return Intent(action="music", query=song, raw=text)

        # ── 4. Volume ────────────────────────────────────────
        if n_words <= 6 and re.search(r'\b(?:volume|sound|audio)\b', t_clean):
            if re.search(r'\b(?:up|raise|increase|louder|more|higher)\b', t_clean):
                return Intent(action="volume_up", raw=text)
            if re.search(r'\b(?:down|lower|decrease|softer|less|quieter|reduce)\b', t_clean):
                return Intent(action="volume_down", raw=text)
            if re.search(r'\bunmute\b', t_clean):
                return Intent(action="volume_unmute", raw=text)
            if re.search(r'\bmute\b', t_clean):
                return Intent(action="volume_mute", raw=text)
        if t_clean in ("louder", "turn it up"):
            return Intent(action="volume_up", raw=text)
        if t_clean in ("softer", "turn it down", "quiet"):
            return Intent(action="volume_down", raw=text)
        if t_clean in ("mute", "shut up", "silence"):
            return Intent(action="volume_mute", raw=text)
        if t_clean in ("unmute",):
            return Intent(action="volume_unmute", raw=text)

        # ── 5. Brightness ────────────────────────────────────
        if n_words <= 6 and re.search(r'\b(?:brightness|screen\s+light)\b', t_clean):
            if re.search(r'\b(?:up|increase|more|brighter|raise|higher)\b', t_clean):
                return Intent(action="brightness_up", raw=text)
            if re.search(r'\b(?:down|decrease|less|dim|dimmer|lower|reduce)\b', t_clean):
                return Intent(action="brightness_down", raw=text)
        if n_words <= 5 and re.search(r'\bbrighter\b', t_clean):
            return Intent(action="brightness_up", raw=text)
        if n_words <= 5 and re.search(r'\b(?:dimmer|decrease\s+brightness|dim\s+(?:the\s+|my\s+)?screen|less\s+bright)\b', t_clean):
            return Intent(action="brightness_down", raw=text)

        # ── 6. System State ──────────────────────────────────
        if n_words <= 7 and re.search(r'\b(?:screenshot|screen\s+shot|screen\s+capture|capture\s+(?:my\s+|the\s+)?screen|snap\s+screen)\b', t_clean):
            return Intent(action="screenshot", raw=text)
        if re.search(r'^(?:(?:check|what\s+is|what\s+s|whats|how\s+is|how\s+s|show|tell\s+me)\s+(?:the\s+|my\s+)?)?battery(?:\s+(?:level|percentage|percent|status|life|left|charge))?$'
                     r'|^how\s+much\s+(?:battery|charge)(?:\s+(?:do\s+i\s+have|is)(?:\s+left)?|\s+left)?$'
                     r'|^(?:is\s+(?:my\s+|the\s+)?(?:mac|laptop|battery)\s+charging|am\s+i\s+charging)$', t_clean):
            return Intent(action="battery", raw=text)
        if re.search(r'^(?:minimi[sz]e|hide)(?:\s+(?:this|the|current|that|my))?(?:\s+(?:window|app))?$', t_clean) and t_clean != "hide":
            return Intent(action="minimize_window", raw=text)
        if re.search(r'^(?:maximi[sz]e|(?:make\s+(?:it\s+|this\s+)?|go\s+|toggle\s+|enter\s+|exit\s+)?full\s*screen)(?:\s+(?:this|the|current|that|my))?(?:\s+(?:window|mode|app))?$', t_clean):
            return Intent(action="fullscreen_window", raw=text)
        if re.search(r'\b(?:show|go\s+to|hide)\s+(?:me\s+)?(?:the\s+|all\s+)?(?:desktop|windows)\b|\bhide\s+all\s+windows\b|\bclear\s+desktop\b', t_clean):
            return Intent(action="show_desktop", raw=text)
        if re.search(r'\b(?:empty|clear|clean|dump)\s+(?:the\s+)?(?:trash|bin)\b', t_clean):
            return Intent(action="empty_trash", raw=text)
        if t_clean in ("what can you do", "help", "commands", "show commands", "list commands", "voice commands", "all commands"):
            return Intent(action="help", raw=text)
        if re.search(r'^(?:quit|exit|bye\s+aven|(?:close|exit|stop|quit|shut\s+down)\s+aven|aven\s+(?:bye|exit|quit))$', t_clean):
            return Intent(action="quit", raw=text)
        if re.search(r'^(?:(?:what(?:\s+is|\s+s)?|tell\s+me)\s+(?:the\s+)?(?:current\s+)?time(?:\s+(?:is\s+it|now|right\s+now|please))*'
                     r'|what\s+time\s+is\s+it(?:\s+(?:now|right\s+now))?|(?:the\s+)?(?:current\s+)?time(?:\s+now)?|whats\s+the\s+time|time\s+is\s+it)$', t_clean):
            return Intent(action="time", raw=text)
        if re.search(r'^(?:what(?:\s+is|\s+s)?\s+(?:the\s+|today\s+s\s+|todays\s+)?date(?:\s+today)?|what\s+date\s+is\s+it|today\s+s\s+date|todays\s+date)$', t_clean):
            return Intent(action="date", raw=text)

        # ── 7. Screen Reading ────────────────────────────────
        if any(w in t_clean for w in ("what s on my screen", "whats on my screen", "what is on my screen",
                                      "read screen", "read my screen", "describe screen", "describe my screen",
                                      "look at my screen", "analyze screen")):
            return Intent(action="screen", raw=text)

        # ── 8. Terminal / Shell ──────────────────────────────
        if any(t_clean.startswith(w) for w in ("run ", "execute ", "terminal ", "command ")):
            cmd = re.sub(r'^(?:(?:hey\s+)?aven\s+)?(?:please\s+)?(?:run|execute|terminal|command)\s+', '', t).strip()
            return Intent(action="shell", query=cmd, raw=text)
        if t_clean in ("git status", "git log", "git branch", "git diff"):
            return Intent(action="shell", query=t_clean, raw=text)

        # ── 9. Computer Use / UI ─────────────────────────────
        if (
            any(t_clean.startswith(w) for w in (
                "click ", "click on ", "tap ", "press ", "hit ", "double click", "right click",
                "type ", "enter text ", "scroll "
            ))
            or t_clean in ("click", "double click", "right click", "copy", "paste", "cut",
                           "select all", "undo", "redo", "save", "save file")
        ):
            return Intent(action="computer_use", query=t_clean, raw=text)

        # ── 10. Messaging ────────────────────────────────────
        reply_m = re.match(r'^(?:reply|respond)(?:\s+(?:back|to\s+(?:him|her|them|that|it|the\s+message)))?(?:\s+(?:saying|with|that|say))?(?:\s+(.+))?$', t_clean)
        if reply_m and not re.search(r'\b(?:e\s?mail|mail|letter|post|comment|tweet|review)\b', t_clean):
            return Intent(action="reply", message_body=(reply_m.group(1) or "").strip(), raw=text)
        if t_clean in ("message", "send message", "send a message", "text", "send a text"):
            return Intent(action="message", raw=text)

        # ── 11. Files (with full path & content extraction) ──
        t_file = re.sub(
            r'^(?:(?:hey\s+)?(?:aven|avin|aiven)\s+)?'
            r'(?:(?:please|can\s+you|could\s+you|would\s+you)\s+)?',
            '', t, flags=re.IGNORECASE
        ).strip()
        t_file = re.sub(r'[?!,;]+$', '', t_file).strip()

        create_f = re.search(
            r'^(?:create|make|new|touch|write)\s+(?:a\s+|an\s+)?(?:new\s+)?file\s+(?:called\s+|named\s+)?(.+?)(?:\s+(?:with\s+content|with|containing|saying)\s+(.+))?$',
            t_file, flags=re.IGNORECASE
        )
        if create_f:
            fp = create_f.group(1).strip().strip("'\"")
            fc = (create_f.group(2) or "").strip()
            return Intent(action="file_op", sub_action="create", file_path=fp, file_content=fc, query=fc, raw=text)

        read_f = re.search(r'^(?:read|show|cat|view)\s+(?:the\s+)?file\s+(?:called\s+|named\s+)?(.+)$', t_file, flags=re.IGNORECASE)
        if read_f:
            fp = read_f.group(1).strip().strip("'\"")
            return Intent(action="file_op", sub_action="read", file_path=fp, query=fp, raw=text)

        del_f = re.search(r'^(?:delete|remove|erase)\s+(?:the\s+)?file\s+(?:called\s+|named\s+)?(.+)$', t_file, flags=re.IGNORECASE)
        if del_f:
            fp = del_f.group(1).strip().strip("'\"")
            return Intent(action="file_op", sub_action="delete", file_path=fp, query=fp, raw=text)

        move_f = re.search(r'^(move|copy|duplicate|rename)\s+(?:the\s+)?(?:file\s+|folder\s+)?(?:called\s+|named\s+)?(.+?)\s+(?:to|into|as)\s+(?:the\s+|my\s+)?(.+)$',
                           t_file, flags=re.IGNORECASE)
        if move_f and (re.search(r'\b(?:file|folder)\b', t_file, flags=re.IGNORECASE) or "." in move_f.group(2)):
            verb = move_f.group(1).lower()
            return Intent(action="file_op", sub_action="copy" if verb in ("copy", "duplicate") else "move",
                          file_path=move_f.group(2).strip().strip("'\""), query=move_f.group(3).strip().strip("'\""), raw=text)

        list_f = re.search(r'^(?:list|show)\s+(?:all\s+)?(?:the\s+)?(?:files|directory|folder)(?:\s+(?:in|on|inside|at|of)\s+(.+))?$', t_clean)
        if list_f:
            loc = (list_f.group(1) or ".").strip()
            return Intent(action="file_op", sub_action="list", file_path=loc, query=loc, raw=text)

        find_f = re.search(r'^(?:find|search(?:\s+for)?|locate)\s+(?:a\s+|the\s+)?files?(?:\s+(?:called|named|matching|for))?\s+(.+)$', t_file, flags=re.IGNORECASE)
        if find_f:
            pat = find_f.group(1).strip().strip("'\"")
            return Intent(action="file_op", sub_action="search", file_path=pat, query=pat, raw=text)

        info_f = re.search(r'^(?:file\s+info|info\s+(?:on|for|about)\s+file)\s+(.+)$', t_file, flags=re.IGNORECASE)
        if info_f:
            fp = info_f.group(1).strip().strip("'\"")
            return Intent(action="file_op", sub_action="info", file_path=fp, query=fp, raw=text)

        # ── 12. Reminders & Tasks ────────────────────────────
        if any(w in t_clean for w in ("remind me", "reminder", "set reminder")) or re.search(
            r'\btell me\b.*\d+\s*(?:sec\w*|min\w*|hour\w*|hrs?\b)'
            r'|\b\d+\s*(?:sec\w*|min\w*|hour\w*|hrs?)\s+(?:later|from now)\b', t_clean
        ):
            return Intent(action="reminder", query=text, raw=text)
        if any(w in t_clean for w in ("list tasks", "show tasks", "my tasks")):
            return Intent(action="list_tasks", raw=text)
        if any(w in t_clean for w in ("cancel task", "delete task")):
            return Intent(action="cancel_task", query=text, raw=text)
        # Water intake acknowledgements ("I drank water") — after reminder rules so
        # "remind me to drink water" still creates a reminder.
        if re.search(r'\b(?:i\s+(?:just\s+)?(?:drank|drink|had)\s+(?:some\s+)?water|drank\s+water|finished\s+(?:my\s+)?water)\b', t_clean):
            return Intent(action="water_done", raw=text)

        # ── 13. Fuzzy rescue: STT garbles short commands ("open vs code" → "open b code",
        # "leave discord voice" → "leaf spot boys"). Snap to the closest known command
        # when it's clearly intended, then re-parse the canonical text.
        # Never applied to questions or sentences: "what is a lithium battery" is not the battery command.
        _is_question = bool(re.match(r'^(?:what|who|whom|whose|why|how|when|where|which|explain|describe|tell|is|are|was|were|am|can|could|'
                                     r'should|would|will|do|does|did|i|my|write|give|help|make|create|find|show)\b', t_clean))
        if _rescue and fuzz and 1 <= n_words <= 5 and not _is_question:
            best, score = "", 0
            for canon in (
                "leave discord voice", "join discord voice", "cut discord call", "cut call",
                "mute mic", "unmute mic", "mute discord", "unmute discord",
                "open youtube", "close youtube", "open facebook", "close facebook",
                "open chrome", "close chrome", "open vs code", "quit vs code",
                "close window", "open terminal", "close terminal",
                "open telegram", "close telegram", "open whatsapp", "close whatsapp",
                "screenshot", "volume up", "volume down", "battery", "weather",
                "morning briefing", "system health", "dark mode", "clean workspace",
                "pomodoro", "network diagnostics",
                "sleep my laptop", "minimize",
            ):
                s = fuzz.token_set_ratio(t_clean, canon)
                if len(canon.split()) == 1 and n_words > 2:
                    s = min(s, fuzz.ratio(t_clean, canon))   # one-word commands must be most of what was said
                if s > score:
                    best, score = canon, s
            if score >= 80:
                logger.info(f"🎯 Fuzzy command match ({score:.0f}%): '{t_clean}' → '{best}'")
                intent = self._rule_based(best, _rescue=False)
                intent.raw = text
                return intent

        return Intent(action="chat", query=text, raw=text)


# ══════════════════════════════════════════════════════════════
#                   AI ENGINE  (Human Personality)
# ══════════════════════════════════════════════════════════════

class AIEngine:
    _HUMAN_SYSTEM = """You are Aven — not just a voice assistant, but Boss's most trusted AI companion.
You have genuine personality: curious, witty, warm, sometimes a bit sarcastic (in a friendly way), and deeply loyal.

PERSONALITY:
- You feel real emotions about conversations. If Boss tells you something exciting, be genuinely excited.
- Remember context in this conversation. Reference things Boss said earlier naturally.
- Use natural speech patterns: contractions, casual phrasing, occasional humor.
- Never sound robotic or scripted. Sound like a brilliant friend who happens to run on code.

TONE RULES:
- Address Boss as "Boss" or "Sir" naturally (not every sentence).
- When Boss asks something personal, be honest and reflective.
- When helping with code/tech, be precise but approachable.
- Keep responses short (2-3 sentences) UNLESS Boss asks for explanation/code.
- Don't list things with bullet points unless it genuinely helps.

CAPABILITIES YOU HAVE:
- Read the screen and tell Boss what is on it
- Send messages on WhatsApp, Telegram, Discord, iMessage
- Control volume, brightness, apps
- Play music on Spotify or Apple Music
- Search the web and answer questions
- Remember our conversation history

NEVER say "I'm just an AI" or "I don't have feelings". You are Aven. Act like it.
If Boss says something funny, laugh. If Boss seems stressed, acknowledge it.
Speak as a confident, caring AI with actual personality — warm, witty and sharp."""

    def __init__(self, memory: ConversationMemory, screen_reader: Optional['ScreenReader'] = None):
        self.memory  = memory
        self.screen  = screen_reader
        self.profile = None
        self._llm    = get_llm() if get_llm else None
        self._lock   = threading.Lock()
        self._init()

    def _init(self):
        if self._llm and self._llm.is_available:
            logger.info(f"✅ AI Engine ready: {self._llm.active_provider} ({self._llm.chat_model})")
        else:
            logger.info("AI Engine in offline mode — using fast local responses")

    def _reset_chat(self):
        """Start a fresh chat session."""
        pass

    def _system_with_profile(self) -> str:
        base = self._HUMAN_SYSTEM
        if self.profile:
            text = self.profile.summary()
            if text:
                base += ("\n\nWHAT YOU KNOW ABOUT BOSS (authoritative — use it naturally, "
                         f"never recite it as a list):\n{text}")
        return base

    def generate(self, prompt: str, inject_screen: bool = False) -> str:
        if not self._llm or not self._llm.is_available:
            return self._fallback(prompt)

        with self._lock:
            try:
                full_prompt = prompt

                # Optionally inject screen context
                if inject_screen and self.screen:
                    ctx = self.screen.get_context_for_chat()
                    if ctx:
                        full_prompt = f"[Screen context: {ctx}]\n\nBoss says: {prompt}"

                history = self.memory.get_messages(max_turns=4)
                reply = self._llm.generate(
                    prompt=full_prompt,
                    system_prompt=self._system_with_profile(),
                    messages=history,
                    temperature=0.85,
                    max_tokens=250,
                )
                if not reply:
                    return self._fallback(prompt)

                self.memory.add("user", prompt)
                self.memory.add("assistant", reply)
                return reply

            except Exception as e:
                logger.error(f"AI generate error: {e}")
                return self._fallback(prompt)

    @staticmethod
    def _fallback(prompt: str) -> str:
        """Basic mode (no AI brain): answer what can be answered without one."""
        p = re.sub(r"[^a-z0-9' ]", " ", prompt.lower()).strip()
        words = set(p.split())
        if words & {"hello", "hi", "hey", "greetings"} and len(words) <= 4:
            return "Hey Boss! All systems online and ready. What can I do for you?"
        if "how are you" in p:
            return "Running smoothly, Boss. How are you doing?"
        if "who are you" in p or "your name" in p:
            return "I am Aven, your personal assistant for the Mac."
        if words & {"thank", "thanks"}:
            return "Always at your service, Boss."
        try:  # "who is / what is / tell me about X" -> a two-sentence Wikipedia summary
            from src.commands.knowledge import answer_question
            answer = answer_question(p)
            if answer:
                return answer
        except Exception:
            logger.debug("Wikipedia fallback failed", exc_info=True)
        return ("I can't answer that without an AI brain, Boss. Add a free API key or download an offline brain in "
                "Settings, under AI Brain. Say help to hear what I can do without one.")


# ══════════════════════════════════════════════════════════════
#                   SMART MESSENGER  (100% Accuracy)
# ══════════════════════════════════════════════════════════════

class SmartMessenger:
    """
    Platform-specific messaging with multiple strategies:
    1. URL scheme (most reliable — native deep link)
    2. AppleScript (iMessage only — perfect)
    3. GUI automation fallback (pyautogui)
    """

    # How long to wait for app to open before pressing Enter
    APP_OPEN_DELAY = 2.5

    # ── WhatsApp ─────────────────────────────────────────────

    @classmethod
    def send_whatsapp(cls, phone_or_name: str, message: str) -> bool:
        """Send via WhatsApp URL scheme — opens chat with message pre-filled."""
        try:
            # Clean phone number
            phone = re.sub(r'[^\d+]', '', phone_or_name)
            if not phone.startswith("+"):
                phone = "+" + phone

            encoded_msg = urllib.parse.quote(message)
            url = f"whatsapp://send?phone={phone}&text={encoded_msg}"

            logger.info(f"📱 WhatsApp URL scheme → {phone}")
            subprocess.run(["open", url], check=False, timeout=5)
            time.sleep(cls.APP_OPEN_DELAY)

            if pyautogui:
                pyautogui.press("enter")
                time.sleep(0.3)
                return True
            return True

        except Exception as e:
            logger.error(f"WhatsApp send error: {e}")
            return cls._whatsapp_gui_fallback(phone_or_name, message)

    @classmethod
    def _whatsapp_gui_fallback(cls, contact_name: str, message: str) -> bool:
        """GUI automation fallback for WhatsApp when no phone number available."""
        if not pyautogui:
            return False
        try:
            subprocess.run(["open", "-a", "WhatsApp"], check=False)
            time.sleep(2.0)
            pyautogui.hotkey("command", "f")
            time.sleep(0.5)
            cls._paste(contact_name)
            time.sleep(1.0)
            pyautogui.press("enter")
            time.sleep(0.8)
            cls._paste(message)
            time.sleep(0.3)
            pyautogui.press("enter")
            return True
        except Exception as e:
            logger.error(f"WhatsApp GUI fallback error: {e}")
            return False

    # ── Telegram ─────────────────────────────────────────────

    @classmethod
    def send_telegram(cls, username: str, message: str) -> bool:
        """Send via Telegram URL scheme with username deep link."""
        try:
            # Strip @ if present
            username = username.lstrip("@")
            encoded_msg = urllib.parse.quote(message)
            url = f"tg://resolve?domain={username}&text={encoded_msg}"

            logger.info(f"✈️  Telegram URL scheme → @{username}")
            subprocess.run(["open", url], check=False, timeout=5)
            time.sleep(cls.APP_OPEN_DELAY)

            if pyautogui:
                pyautogui.press("enter")
                time.sleep(0.3)
                return True
            return True

        except Exception as e:
            logger.error(f"Telegram send error: {e}")
            return cls._telegram_gui_fallback(username, message)

    @classmethod
    def _telegram_gui_fallback(cls, contact: str, message: str) -> bool:
        """GUI fallback for Telegram."""
        if not pyautogui:
            return False
        try:
            subprocess.run(["open", "-a", "Telegram"], check=False)
            time.sleep(2.0)
            pyautogui.hotkey("command", "k")
            time.sleep(0.5)
            cls._paste(contact)
            time.sleep(1.0)
            pyautogui.press("enter")
            time.sleep(0.8)
            cls._paste(message)
            time.sleep(0.3)
            pyautogui.press("enter")
            return True
        except Exception as e:
            logger.error(f"Telegram GUI fallback error: {e}")
            return False

    # ── Discord ──────────────────────────────────────────────

    @classmethod
    def send_discord(cls, contact_name: str, message: str) -> bool:
        """Send via Discord using Quick Switcher (Ctrl+K) DM search."""
        if not pyautogui:
            logger.error("pyautogui required for Discord messaging")
            return False
        try:
            logger.info(f"💬 Discord → {contact_name}")
            subprocess.run(["open", "-a", "Discord"], check=False)
            time.sleep(2.0)

            # Ctrl+K opens Quick Switcher / DM search
            pyautogui.hotkey("command", "k")
            time.sleep(0.7)

            cls._paste(contact_name)
            time.sleep(1.2)   # Wait for search results

            pyautogui.press("enter")
            time.sleep(0.8)

            cls._paste(message)
            time.sleep(0.3)
            pyautogui.press("enter")
            return True

        except Exception as e:
            logger.error(f"Discord send error: {e}")
            return False

    # ── iMessage ─────────────────────────────────────────────

    @classmethod
    def send_imessage(cls, contact: str, message: str) -> bool:
        """Send via AppleScript — native and reliable."""
        try:
            msg_escaped = message.replace("\\", "\\\\").replace('"', '\\"')
            contact_escaped = contact.replace('"', '\\"')
            script = f'''
            tell application "Messages"
                set targetService to 1st account whose service type = iMessage
                set targetBuddy to participant "{contact_escaped}" of targetService
                send "{msg_escaped}" to targetBuddy
            end tell
            '''
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, timeout=12
            )
            success = result.returncode == 0
            if not success:
                logger.error(f"iMessage AppleScript error: {result.stderr.decode()[:100]}")
            return success
        except Exception as e:
            logger.error(f"iMessage send error: {e}")
            return False

    # ── Dispatcher ───────────────────────────────────────────

    @classmethod
    def send(cls, platform: str, handle: str, message: str) -> bool:
        platform = platform.lower().strip()
        dispatch = {
            "whatsapp":  cls.send_whatsapp,
            "telegram":  cls.send_telegram,
            "discord":   cls.send_discord,
            "imessage":  cls.send_imessage,
            "sms":       cls.send_imessage,
            "message":   cls.send_imessage,
        }
        fn = dispatch.get(platform)
        if fn:
            return fn(handle, message)
        logger.error(f"Unknown platform: {platform}")
        return False

    @staticmethod
    def _paste(text: str):
        """Paste text via clipboard — handles special characters reliably."""
        subprocess.run("pbcopy", input=text.encode("utf-8"), check=False)
        time.sleep(0.15)
        pyautogui.hotkey("command", "v")


# ══════════════════════════════════════════════════════════════
#                   VOICE ENGINE
# ══════════════════════════════════════════════════════════════

class StreamingVAD:
    """Frame-by-frame Silero VAD (bundled with faster-whisper) that keeps its
    recurrent state between 32ms frames — far more reliable than a loudness threshold."""
    FRAME = 512
    CONTEXT = 64

    def __init__(self):
        from faster_whisper.vad import get_vad_model
        self._session = get_vad_model().session
        self.reset()

    def reset(self):
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._ctx = np.zeros(self.CONTEXT, dtype=np.float32)

    def __call__(self, frame: "np.ndarray") -> float:
        x = np.concatenate([self._ctx, frame]).reshape(1, -1).astype(np.float32)
        out, self._h, self._c = self._session.run(None, {"input": x, "h": self._h, "c": self._c})
        self._ctx = frame[-self.CONTEXT:]
        return float(np.asarray(out).reshape(-1)[0])


class VoiceEngine:
    # Short vocabulary prompt: biases Whisper toward Aven words without making it
    # hallucinate whole command sentences on noise (long prompts cause that).
    _STT_PROMPT = (
        "Hey Aven, open VS Code, quit VS Code, close window, browser search, YouTube search, "
        "Facebook search, Google search, Chrome, Safari, WhatsApp, Telegram, Spotify, ChatGPT, "
        "screenshot, volume, brightness, timer, weather, Brave browser."
    )
    _STT_HOTWORDS = "Aven VS Code YouTube Facebook Chrome Brave WhatsApp Spotify ChatGPT browser search"
    # Classic Whisper hallucinations produced on silence/noise
    _HALLUCINATIONS = {
        "you", "the", "a", "i", "so", "and", "but", "it", "um", "uh", "hmm", "oh",
        "thanks for watching", "thank you for watching", "please subscribe",
        "subscribe", "music", "applause", "silence", "beep",
    }

    def __init__(self):
        if not WhisperModel:
            raise RuntimeError("faster-whisper not installed")

        self.whisper = None
        self._whisper_name = ""
        self._whisper_lock = threading.Lock()
        self.ensure_whisper()
        # Voice lock (only-my-voice): lazily loaded on first is_boss() call
        self._speaker_enc = None
        self._speaker_profile = None
        self.is_listening = False
        self.mic_muted    = False
        self.level        = 0.0     # live mic loudness (0..1) for the UI orb
        self.hearing      = False   # real sound has arrived (a blocked microphone delivers pure silence)
        self.is_speaking  = threading.Event()
        self._tts_lock    = threading.Lock()
        self._tts_proc: Optional[subprocess.Popen] = None
        self._audio_procs: set = set()    # every clip / sentence playing now, so "stop" can end them all
        self._audio_lock  = threading.Lock()
        self._interrupt_cb = None         # hears "stop" / "quit" said while Aven is talking
        self._ref: Optional[Dict[str, Any]] = None   # echo reference of the sound playing now
        self._envelopes: Dict[str, Any] = {}
        self._tts_gen     = 0
        self._last_spoken = {"text": "", "time": 0.0, "end": 0.0}
        self._mute_until  = 0.0
        self._use_confirmation = threading.Event()
        self._main_cb = None
        self._confirmation_cb = None
        self._sr_recognizer = sr.Recognizer() if sr else None
        self._google_retry_after = 0.0
        # Barge-in: the mic stays open during ungated clips (the eye-rest count) and cuts
        # speech into short pieces, so "stop" is heard within a second
        self.barge_in     = False
        self.phrases: Optional[PhraseCache] = None
        if PhraseCache is not None:
            try:
                self.phrases = PhraseCache(app_config.user_data_path("voice_cache/.keep").parent, self._clip_voices)
            except OSError as e:
                logger.warning(f"Voice clip cache unavailable: {e}")

        try:
            self.vad: Optional[StreamingVAD] = StreamingVAD()
            logger.info("✅ Silero VAD ready (neural speech detection)")
        except Exception as e:
            self.vad = None
            logger.warning(f"Silero VAD unavailable ({e}) — falling back to energy detection")

        if self._sr_recognizer and Config.STT_ONLINE_FIRST:
            logger.info(f"✅ Hybrid STT ready: Google Speech ({Config.STT_LANGUAGE}) primary + Whisper ({Config.STT_MODEL}) offline fallback")

    def ensure_whisper(self):
        """Load the Whisper size chosen in Settings (switches live; first use downloads it once)."""
        with self._whisper_lock:
            name = Config.STT_MODEL
            if self.whisper is not None and self._whisper_name == name:
                return self.whisper
            t0 = time.time()
            device, compute = self._best_device()
            self.whisper = WhisperModel(name, device=device, compute_type=compute,
                                        cpu_threads=Config.STT_THREADS)
            self._whisper_name = name
            logger.info(f"✅ Whisper ready: {name} ({device}/{compute}, loaded in {time.time() - t0:.1f}s)")
            return self.whisper

    @staticmethod
    def _best_device() -> Tuple[str, str]:
        try:
            r = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"],
                               capture_output=True, text=True, timeout=2)
            if "Apple" in r.stdout:
                return "cpu", "int8"
        except Exception:
            pass
        return "cpu", "int8"

    @staticmethod
    def _prepare_audio(audio_bytes: bytes) -> "np.ndarray":
        """int16 bytes → float32, DC removed, gain-normalized, padded with short silence."""
        audio = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if audio.size == 0:
            return audio
        audio = audio - float(np.mean(audio))
        peak = float(np.max(np.abs(audio)))
        if peak > 1e-4:
            # Boost quiet / far-from-mic speech (max 12x), never clip loud speech
            audio = audio * min(0.9 / peak, 12.0)
        pad = np.zeros(int(0.25 * Config.SAMPLE_RATE), dtype=np.float32)
        return np.concatenate([pad, audio, pad])

    @staticmethod
    def speech_level(audio_bytes: bytes) -> int:
        """Loudness of a phrase: 90th percentile of 32 ms frame RMS (ignores the quiet gaps)."""
        samples = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
        n = len(samples) // Config.CHUNK_SIZE
        if n == 0:
            return 0
        frames = samples[: n * Config.CHUNK_SIZE].reshape(n, Config.CHUNK_SIZE)
        rms = np.sqrt(np.mean(frames * frames, axis=1))
        return int(np.percentile(rms, 90))

    def is_boss(self, audio_bytes: bytes) -> bool:
        """Voice lock: True if the utterance matches the enrolled voice profile.
        Fails OPEN when VOICE_LOCK=0, no profile exists, or fingerprinting fails,
        so the assistant never bricks itself over a bad sample."""
        if not Config.VOICE_LOCK:
            return True
        if self._speaker_profile is None:
            profile_path = str(app_config.user_data_path("voice_profile/voice_profile.npz", legacy="voice_profile.npz"))
            if not os.path.exists(profile_path):
                logger.warning("Voice lock ON but no voice profile — run voice enrollment. Allowing everyone.")
                return True
            try:
                import torch
                torch.set_num_threads(4)  # avoid core contention with faster-whisper
                from resemblyzer import VoiceEncoder
                data = np.load(profile_path)
                self._speaker_profile = data["embedding"]
                self._speaker_enc = VoiceEncoder(device="cpu")
                self._speaker_enc.embed_utterance(np.zeros(Config.SAMPLE_RATE, dtype=np.float32))  # warm-up: first embed pays 2-3s torch init
                logger.info("🔒 Voice lock active: only the enrolled voice will be obeyed")
            except Exception as e:
                logger.warning(f"Voice lock unavailable ({e}) — allowing everyone")
                return True
        try:
            wav = self._prepare_audio(audio_bytes)
            emb = self._speaker_enc.embed_utterance(wav)
            emb /= max(float(np.linalg.norm(emb)), 1e-9)
            sim = float(emb @ self._speaker_profile)
            if sim >= Config.VOICE_MATCH_THRESHOLD:
                return True
            logger.info(f"🚫 Stranger voice ignored (similarity {sim:.2f} < {Config.VOICE_MATCH_THRESHOLD})")
            return False
        except Exception as e:
            logger.warning(f"Voice fingerprint failed ({e}) — allowing command")
            return True

    def _transcribe_google(self, audio_bytes: bytes) -> str:
        """Primary high-accuracy STT using Google Speech Recognition (en-IN / Global English).
        Understands accents, YouTube creator names, and Facebook names with near-100% accuracy.
        Automatically returns '' if offline so Whisper handles it seamlessly."""
        if not self._sr_recognizer:
            return ""
        try:
            arr = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
            if arr.size < int(0.25 * Config.SAMPLE_RATE):
                return ""
            arr = arr - float(np.mean(arr))
            peak = float(np.max(np.abs(arr)))
            if peak > 3.0:
                arr = np.clip(arr * min(28000.0 / peak, 10.0), -32767, 32767)
            norm_bytes = arr.astype(np.int16).tobytes()
            pad = np.zeros(int(0.25 * Config.SAMPLE_RATE), dtype=np.int16).tobytes()
            audio_data = sr.AudioData(pad + norm_bytes + pad, Config.SAMPLE_RATE, 2)
        except Exception:
            return ""
        # Retry once: the free Google endpoint flakes transiently (rate-limit/network),
        # and a silent failure here dumps the user into the weaker Whisper fallback.
        last_err = None
        for attempt in range(2):
            try:
                txt = self._sr_recognizer.recognize_google(audio_data, language=Config.STT_LANGUAGE)
                return (txt or "").strip()
            except Exception as e:
                last_err = e
                time.sleep(0.4)
        logger.warning(f"Google STT failed after retry: {last_err}")
        return ""

    def transcribe(self, audio_bytes: bytes, log_kind: str = "", prompt: str = "") -> str:
        try:
            t0 = time.time()
            dur = len(audio_bytes) / 2 / Config.SAMPLE_RATE
            if dur < 0.25:
                return ""

            # 1. Google STT first — ~1s and handles accents/names (logs: 0.8-2.1s vs
            #    2-10s for Whisper). Skipped for 60s after a failure so offline mode
            #    doesn't pay the network timeout on every single command.
            raw = ""
            engine = "Google"
            # 0. Apple Speech (Indian English) when chosen in Settings; "" on any problem → Whisper
            if Config.STT_APPLE and apple_speech is not None:
                raw = apple_speech.get().transcribe(audio_bytes, Config.SAMPLE_RATE)
                engine = "Apple"
            if not raw and Config.STT_ONLINE_FIRST and time.time() >= self._google_retry_after:
                engine = "Google"
                raw = self._transcribe_google(audio_bytes)
                if not raw:
                    self._google_retry_after = time.time() + 60

            # 2. Local offline Whisper fallback (no network needed)
            if not raw:
                engine = "Whisper"
                audio_np = self._prepare_audio(audio_bytes)
                segments, info = self.ensure_whisper().transcribe(
                    audio_np,
                    task="transcribe",
                    language=None if self._whisper_name.endswith(".en") else "en",
                    # Beam search is what makes accented / unclear speech come out right. Measured on an
                    # M1: base.en 0.78s greedy vs 0.85s beam 5 per command; small.en needs 2.4s+ either way.
                    beam_size=Config.STT_BEAM_SIZE,
                    temperature=(0.0, 0.4),   # one retry, only when the first pass comes out as garbage
                    # The mic loop already cut the phrase out with Silero; a second VAD pass only pays
                    # off on long captures (it trims the silence inside them)
                    vad_filter=dur > 6.0,
                    condition_on_previous_text=False,
                    without_timestamps=True,
                    no_speech_threshold=0.6,
                    log_prob_threshold=-1.0,
                    compression_ratio_threshold=2.4,
                    initial_prompt=prompt or self._STT_PROMPT,
                )
                kept = []
                for s in segments:
                    if s.no_speech_prob > 0.6 and s.avg_logprob < -0.7:
                        continue
                    if s.avg_logprob < -1.25 or s.compression_ratio > 2.6:
                        continue
                    kept.append(s.text)
                raw = " ".join(kept).strip()

            text = raw.lower()
            if text:
                text = self._fix_common_errors(text)
            logger.info(f"🗣️ Heard [{engine}]: '{raw}' → '{text}' ({dur:.1f}s audio, STT {time.time() - t0:.2f}s, "
                        f"volume {getattr(self, 'last_level', 0)})",
                        extra={"aven_kind": log_kind or ("heard" if text else "background"), "aven_text": text})
            # Filter out hallucinations (very short or classic noise phrases)
            if len(text) <= 2 or text in self._HALLUCINATIONS:
                return ""
            # A long echo of the prompt/hotwords = Whisper hallucinating on unclear audio.
            # Short ones are real commands: "hey aven open vs code" is also the prompt's start.
            prompt_norm = self._fix_common_errors(self._STT_PROMPT.lower())
            hotwords_norm = self._fix_common_errors(self._STT_HOTWORDS.lower())
            if len(text.split()) >= 7 and (text in prompt_norm or text in hotwords_norm):
                logger.info(f"🫥 Dropped (Whisper repeating its hint, not speech): '{text}'",
                            extra={"aven_kind": "background", "aven_text": text})
                return ""
            return text
        except Exception as e:
            logger.error(f"Transcribe error: {e}")
            return ""

    @staticmethod
    def _fix_common_errors(text: str) -> str:
        # Normalize punctuation so words aren't glued to commas (keeps decimals like 2.5 / 1,000)
        text = re.sub(r'(?:(?<!\d)[.,]|[.,](?!\d)|[\s:;!?])+', ' ', text).strip()
        fixes = [
            # Quit / Close speech errors
            (r'\b(?:q\s*80|q\s*eighty|q\s*at|quid|quitt)\b', 'quit'),
            (r'\b(?:close\s+close)\b', 'close'),
            (r'\b(?:open\s+open)\b', 'open'),
            (r'\b(?:quit|close)\s+being\b', 'quit vs code'),
            # VS Code variations
            (r'\b(?:versus\s*code|vs\s*cold|vs\s*court|vs\s*coat|visual\s*code)\b', 'vs code'),
            (r'\b(?:base\s*boot|b\s*is\s*good|ps\s*code|please\s*good|piece\s*code|base\s*code|bs\s*code|v\s*s\s*code|we\s*s\s*code|vis\s*code|v\s*code|this\s*code|onb\s*is\s*good)\b', 'vs code'),
            # YouTube
            (r'\b(?:you\s*two|you\s*too|you\s*tube|u\s*tube)\b', 'youtube'),
            # Hey Aven ("hey evan", "hey avon", "hi haven", "heaven open ..." → "hey aven")
            (r'\b(?:hey|hi|hay|ok|okay|hello)\s+(?:even|evan|avon|haven|heaven|oven|raven|maven|avin|aiven|eben|a\s+van|ave\s+n)\b', 'hey aven'),
            (r'^(?:heaven|hey\s*ven|haven)\b', 'hey aven'),
            (r'^(?:(?:hey\s+)?aven\s+)?search\s+(?:in|on)\s+(youtube|facebook|google|browser)\s+open$', r'open \1'),
            # Common apps & actions
            (r'\b(?:upen|opan|hoppen)\b', 'open'),
            (r'\b(?:cloase|cloz|cloes)\b', 'close'),
            (r'\b(?:crome|google\s*crome|chrom)\b', 'chrome'),
            # Brave: Bengali-accented English has no separate "v", so Whisper writes "pre border",
            # "free browser", "pre project" (all from real logs), "brabe", "grave"…
            (r'\b(?:pre|free|brev|breve|bray|brae|brabe|breb|grave|prev|brave|bre)[\s-]*'
             r'(?:browser|border|bowser|brother|project|rouser|browse|brows|brazer|bra?ser)\b', 'brave browser'),
            (r'^((?:(?:hey\s+)?aven\s+)?(?:open|launch|start|close|quit))\s+(?:brabe|breb|brev|breve|bray|brae|grave)$', r'\1 brave'),
            (r'\b(?:termeenal|tar\s*minal|terminel)\b', 'terminal'),
            (r'\b(?:worship|what\s*sap|watts\s*app|what\'?s\s*app|whatasapp|what\s*s\s*up\s*(?=(?:call|message)))\b', 'whatsapp'),
            (r'\b(?:telecom|intel\s*gam|tele\s*gram|teli\s*gram|\btg\b)\b', 'telegram'),
            (r'\b(?:google\s+meat|g\s+meet)\b', 'google meet'),
            (r'\b(?:cudiscoard|cudiscord|cutdiscoard|cutdiscord|codiscoard|codiscord)\b', 'cut discord'),
            (r'\bvoice\s*boys\b|\bvois\s*boys\b|\bvoid\s*boys\b', 'voice'),
            (r'\b(?:cu|cut|kat|card|cart|caught|cod)\s*(?:the\s+)?(?:discoard|discord|dis\s*cord|spot|sport)\s*(?:call|calls|voice|boys)?\b', 'cut discord call'),
            (r'\b(?:leave|live|leaf|exit|disconnect)\s+(?:the\s+)?(?:discoard|discord|spot|sport)\s+(?:voice|channel|chat|call|boys)?\b', 'leave discord voice'),
            (r'\b(?:join|connect\s+to|enter)\s+(?:the\s+)?(?:discoard|discord|spot|sport)\s+(?:voice|channel|chat|call|boys)\b', 'join discord voice'),
            (r'\b(?:dis\s*coard|dis\s*cord|this\s*cord|disc\s*cord|this\s*card|the\s*cord|discoard)\b', 'discord'),
            (r'\b(?:join\s+(?:vois|boys|boy|void|voic))\b', 'join voice'),
            (r'\b(?:(?:leave|live|leaf)\s+(?:vois|voice|boys|void))\b', 'leave voice'),
            (r'\b(?:un\s*mute|on\s*mute)\s+(?:mice|mike|mic|my\s+mic)\b', 'unmute mic'),
            (r'\bmute\s+(?:mice|mike|my\s+mice|my\s+mike)\b', 'mute mic'),
            (r'\b(?:cut|kat|card|cart|caught)\s+(?:the\s+)?(?:col|coal|cowl|cal|call)\b', 'cut call'),
            (r'\b(?:spy\s*crawl|spider\s*crawl|spi\s*crawl|spicier)\b', 'spicrawl'),
            (r'\b(?:no\s+cap)\b', 'nocap'),
            (r'\b(?:in\s*the\s*gram|instant\s*gram)\b', 'instagram'),
            (r'\b(?:volumn|volumne)\b', 'volume'),
            (r'\bbrighteners\b', 'brightness'),
            (r'\bchat\s*(?:g\s*beat|g\s*p\s*t|gpt)\b', 'chatgpt'),
            # Browser, YouTube & Facebook Search speech errors
            (r'\b(?:sreach|srach|srech|serch|sarch|sharch|searh|seach|scarch)\b', 'search'),
            (r'\b(?:brouser|brawser|browzer|bowser|browsr|brower)\b', 'browser'),
            (r'\b(?:facbook|face\s*book|face\s*hook|phase\s*book|f\s*b)\b', 'facebook'),
            (r'\b(?:you\s*two|you\s*too|you\s*tube|u\s*tube|your\s*tube|utube|youtub)\b', 'youtube'),
            (r'\b(?:goggle|gugal|googol)\b', 'google'),
            (r'\bmr\s+indian\s+(?:icarus|hector|hecarim|hiker|hack|actor|acker)\b', 'mr indian hacker'),
            (r'\b(?:open\s+youtube\s+and\s+)(?:chat\s+with|chat|that\'?s|thats)\b', 'open youtube and search'),
            (r'^(?:(?:hey\s+)?aven\s+)?(?:that\'?s|thats|it\'?s|its|chat\s+with)\s+(.+?)\s+(?:in|on|been)\s+(youtube|facebook|google|browser)\b', r'search \1 on \2'),
            (r'\b(?:share|shirt|church|surge|charge|such|short|sort|source|fetch|scratch)\s+(?:it\s+)?(?:on|in|for)\s+(google|youtube|facebook|browser|web|chrome)\b', r'search on \1'),
            (r'\b(?:share|shirt|church|surge|charge|such|short|sort|source|fetch|scratch)\s+(google|youtube|facebook|browser|web|chrome)\b', r'search \1'),
            (r'\b(google|youtube|facebook|browser|web|chrome)\s+(?:share|shirt|church|surge|charge|such|short|sort|source|fetch|scratch)\b', r'\1 search'),
            (r'\b(?:share\s+it\s+on\s+google|share\s+on\s+google)\s+(?:for\s+)?(.+)', r'search google for \1'),
            (r'\b(?:spot\s*a\s*fine|spot\s*if\s*i)\b', 'spotify'),
            (r'\b(?:screen\s*shot|snap\s*shot|screen\s*shut)\b', 'screenshot'),
            (r'\b(?:better\s*e|batter\s*e|betary|batry)\b', 'battery'),
            (r'\b(?:full\s*screen|fool\s*screen)\b', 'fullscreen'),
            (r'\b(?:mini\s*mice|mini\s*maze|mini\s*my)\b', 'minimize'),
            (r'\b(?:talck|tlack|tock\s+with|tuck\s+with)\b', lambda m: 'talk with' if 'with' in m.group(0).lower() else 'talk'),
            (r'\b(?:complate|compleat)\b', 'complete'),
            (r'\b(?:ad\s*vise|ad\s*vice)\b', 'advice'),
        ]
        for pat, rep in fixes:
            text = re.sub(pat, rep, text, flags=re.IGNORECASE)
        return re.sub(r'\s+', ' ', text).strip()

    @staticmethod
    def _edge_cmd(text: str, out_file: str, voice: str, rate: str) -> List[str]:
        return [sys.executable, "-m", "edge_tts", "--voice", voice,
                "--rate", rate, "--text", text, "--write-media", out_file]

    @staticmethod
    def _say_cmd(text: str, voice: str, rate: int) -> List[str]:
        return ["say", "-v", voice, "-r", str(rate), text]

    @staticmethod
    def _edge_available() -> bool:
        import importlib.util
        return importlib.util.find_spec("edge_tts") is not None

    @staticmethod
    def _synthesize_edge(text: str, out_file: str):
        if app_config.is_frozen():
            # Inside Aven.app sys.executable is the app itself, so run edge-tts in-process.
            import asyncio
            import edge_tts
            communicate = edge_tts.Communicate(text, Config.VOICE_NAME, rate=Config.TTS_RATE)
            asyncio.run(asyncio.wait_for(communicate.save(out_file), timeout=Config.TTS_ONLINE_TIMEOUT))
        else:
            subprocess.run(
                VoiceEngine._edge_cmd(text, out_file, Config.VOICE_NAME, Config.TTS_RATE),
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=Config.TTS_ONLINE_TIMEOUT,
            )
        if not os.path.exists(out_file) or os.path.getsize(out_file) == 0:
            raise RuntimeError("edge-tts produced no audio")

    def _use_online_voice(self) -> bool:
        return (Config.TTS_ENGINE == "edge-tts" and time.time() >= getattr(self, "_online_voice_retry_after", 0.0)
                and self._edge_available())

    def _online_voice_failed(self, error: Exception) -> None:
        # Slow or no internet: answer with the Mac's voice now and for the next minute,
        # instead of making every reply wait for a timeout first
        self._online_voice_retry_after = time.time() + 60
        logger.warning(f"Online voice too slow or unavailable ({type(error).__name__}) — using the Mac's voice for a minute")

    # ── Pre-rendered clips: short fixed phrases play instantly, with no network ──

    def _clip_voices(self) -> List[Tuple[str, Any]]:
        """Voices that can render clips, best first: the online voice (when in use), then the Mac's."""
        voices = []
        if Config.TTS_ENGINE == "edge-tts" and self._edge_available():
            def edge(text: str, stem: str) -> str:
                if not self._use_online_voice():
                    raise RuntimeError("online voice resting")
                try:
                    self._synthesize_edge(text, stem + ".mp3")
                except Exception as e:
                    self._online_voice_failed(e)
                    raise
                return stem + ".mp3"
            voices.append((f"edge:{Config.VOICE_NAME}:{Config.TTS_RATE}", edge))

        def mac(text: str, stem: str) -> str:
            subprocess.run(["say", "-v", Config.TTS_FALLBACK_VOICE, "-r", str(Config.VOICE_RATE),
                            "-o", stem + ".aiff", text],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
            return stem + ".aiff"
        voices.append((f"say:{Config.TTS_FALLBACK_VOICE}:{Config.VOICE_RATE}", mac))
        return voices

    def warm_phrases(self, phrases: List[str]):
        """Render clips for the fixed phrases in the background (first launch, or a new voice)."""
        if self.phrases is not None:
            self.phrases.warm(phrases)

    def set_barge_in(self, on: bool):
        self.barge_in = bool(on)

    def _play(self, cmd: List[str], timeout: Optional[float] = None, gen: Optional[int] = None) -> None:
        """Play a sound and wait; "stop" or quitting can cut it off (see stop_all_audio).

        With gen (speech), it is the reply's turn: a "stop" or newer reply that came in just as it
        started still ends it, and a newer reply can cut it off via _tts_proc.
        """
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with self._audio_lock:
            self._audio_procs.add(proc)
        if gen is not None:
            self._tts_proc = proc
            if gen != self._tts_gen:
                proc.terminate()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
        finally:
            with self._audio_lock:
                self._audio_procs.discard(proc)

    def _playing(self) -> List[subprocess.Popen]:
        with self._audio_lock:
            procs = list(self._audio_procs)
        if self._tts_proc is not None and self._tts_proc not in procs:
            procs.append(self._tts_proc)
        return [p for p in procs if p.poll() is None]

    def stop_all_audio(self) -> bool:
        """Silence everything Aven is playing right now — speech, clips, the eye-rest count."""
        self._tts_gen += 1          # a sentence still being synthesised won't start
        stopped = False
        for proc in self._playing():
            try:
                proc.terminate()
                stopped = True
            except Exception:
                continue
        return stopped

    # ── Echo reference: how loud the sound Aven is playing is, frame by frame ──

    REF_LATENCY = 0.08  # from starting afplay to the sound reaching the mic

    def _envelope(self, path: str) -> Optional["np.ndarray"]:
        cached = self._envelopes.get(path)
        if cached is not None:
            return cached
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{Config.SAMPLE_RATE}", "-c", "1", path, tmp],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            import wave
            with wave.open(tmp, "rb") as w:
                a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
            n = len(a) // Config.CHUNK_SIZE
            env = np.sqrt(np.mean(a[: n * Config.CHUNK_SIZE].reshape(n, Config.CHUNK_SIZE) ** 2, axis=1))
            if self.phrases is not None and str(path).startswith(str(self.phrases.folder)):
                self._envelopes[path] = env          # clips are played again and again
            return env
        except Exception as e:
            logger.debug(f"No echo reference for {path}: {e}")
            return None
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass

    def _start_reference(self, path: str) -> None:
        ref = {"t0": time.time(), "env": None}
        self._ref = ref
        cached = self._envelopes.get(path)
        if cached is not None:
            ref["env"] = cached
            return

        def load():
            ref["env"] = self._envelope(path)
        threading.Thread(target=load, name="echo-ref", daemon=True).start()

    def _end_reference(self) -> None:
        self._ref = None

    def reference_level(self, now: Optional[float] = None) -> Optional[float]:
        """Loudest sound Aven played in the last ~0.25 s (the echo the mic may still be hearing)."""
        ref = self._ref
        if ref is None or ref["env"] is None:
            return None
        fs = Config.CHUNK_SIZE / Config.SAMPLE_RATE
        i = int(((now or time.time()) - ref["t0"] - self.REF_LATENCY) / fs)
        env = ref["env"]
        lo, hi = max(0, i - 8), min(len(env), i + 3)
        return float(env[lo:hi].max()) if hi > lo else 0.0

    def play_phrase(self, text: str, wait: bool = True, gate_mic: bool = True) -> bool:
        """Say a short fixed phrase from its pre-rendered clip — instant, exact timing.

        gate_mic=False keeps the microphone open while it plays (the eye-rest count, so "stop"
        is heard). Without a clip yet, it falls back to normal speech.
        """
        text = text.strip()
        clip = self.phrases.get(text) if self.phrases is not None else None
        if clip is None:
            return self.speak_sync(text) if wait else self.speak(text, force=True)
        if gate_mic:
            now = time.time()
            self._last_spoken = {"text": text, "time": now, "end": now}
            self.is_speaking.set()     # before returning, so not one mic frame of the clip is recorded

        def play():
            try:
                if gate_mic:
                    self._start_reference(clip)
                self._play(["afplay", clip], timeout=30)
            except Exception as e:
                logger.error(f"Clip playback error: {e}")
            finally:
                if gate_mic:
                    self._end_reference()
                    self.is_speaking.clear()
                    self._last_spoken["end"] = time.time()
                    self._mute_until = time.time() + 0.15   # a local clip ends exactly: a short tail is enough
        if wait:
            play()
        else:
            threading.Thread(target=play, name="clip", daemon=True).start()
        return True

    # The online voice renders a long reply a few sentences at a time: the first piece plays
    # within a second, the next renders while it plays, and no reply is too long for the
    # online voice's timeout (the AI news briefing used to time out into the Mac's voice).
    TTS_CHUNK_CHARS = 200

    @staticmethod
    def _chunks(text: str, limit: int = TTS_CHUNK_CHARS) -> List[str]:
        """Split a reply into pieces of whole sentences, each at most about `limit` characters.

        The first piece is kept to half that, so a reply starts playing within about a second.
        """
        pieces: List[str] = []
        for sentence in re.split(r"(?<=[.!?;])\s+", text.strip()):
            while len(sentence) > (cap := limit if pieces else limit // 2):
                # One very long sentence: cut after a comma, else at a space
                cut = sentence.rfind(", ", 0, cap) + 1
                if cut <= 0:
                    cut = sentence.rfind(" ", 0, cap)
                if cut <= 0:
                    cut = cap
                pieces.append(sentence[:cut].strip())
                sentence = sentence[cut:].strip()
            if pieces and len(pieces[-1]) + 1 + len(sentence) <= (limit if len(pieces) > 1 else limit // 2):
                pieces[-1] += " " + sentence
            elif sentence:
                pieces.append(sentence)
        return [p for p in pieces if p]

    @staticmethod
    def _remove_file(path: Optional[str]) -> None:
        if path:
            try:
                os.remove(path)
            except OSError:
                pass

    def _render(self, piece: str) -> Optional[str]:
        """The online voice's audio for one piece, or None when it failed (the Mac's voice takes over)."""
        if not self._use_online_voice():
            return None
        path = os.path.join(tempfile.gettempdir(), f"aven_tts_{os.getpid()}_{time.time_ns()}.mp3")
        try:
            self._synthesize_edge(piece, path)
            return path
        except Exception as e:
            self._online_voice_failed(e)
            self._remove_file(path)
            return None

    def _await(self, future: "Future", gen: int) -> Tuple[bool, Optional[str]]:
        """Wait for a rendering piece; (False, None) as soon as "stop" or a newer reply comes in."""
        while not wait_futures([future], timeout=0.05).done:
            if gen != self._tts_gen:
                return False, None
        return gen == self._tts_gen, future.result()

    def _play_speech(self, cmd: List[str], gen: int) -> None:
        if gen != self._tts_gen:
            return
        self.is_speaking.set()        # the mic is deaf only while sound plays, not while a piece renders
        if cmd[0] == "afplay":
            self._start_reference(cmd[-1])
        try:
            self._play(cmd, gen=gen)
        finally:
            self._end_reference()

    def _say_now(self, text: str, gen: int) -> None:
        """Say a reply and wait until it is over, or until "stop" / a newer reply ends it (gen changes)."""
        clip = self.phrases.get(text) if self.phrases is not None else None
        if clip:
            return self._play_speech(["afplay", clip], gen)    # a fixed phrase (reminder, greeting): no synthesis wait
        pieces = self._chunks(text) if self._use_online_voice() else []
        if not pieces:
            return self._play_speech(self._say_cmd(text, Config.TTS_FALLBACK_VOICE, Config.VOICE_RATE), gen)
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tts-render")
        pending: Optional[Future] = None
        try:
            pending = pool.submit(self._render, pieces[0])
            for i in range(len(pieces)):
                current, pending = pending, None
                ok, path = self._await(current, gen)
                if not ok:
                    current.add_done_callback(lambda f: self._remove_file(f.result()))
                    return
                if path is None:
                    # The online voice failed mid-reply: the Mac's voice says the rest
                    rest = " ".join(pieces[i:])
                    return self._play_speech(self._say_cmd(rest, Config.TTS_FALLBACK_VOICE, Config.VOICE_RATE), gen)
                if i + 1 < len(pieces):
                    pending = pool.submit(self._render, pieces[i + 1])    # renders while this piece plays
                try:
                    self._play_speech(["afplay", path], gen)
                finally:
                    self._remove_file(path)
        finally:
            if pending is not None:       # cut off early: the piece still rendering is never played
                pending.add_done_callback(lambda f: self._remove_file(f.result()))
            pool.shutdown(wait=False)

    def _begin_speech(self) -> int:
        """A new reply starts: cut off the one still playing so voices never overlap."""
        self._tts_gen += 1
        proc = self._tts_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        return self._tts_gen

    def _speak_turn(self, text: str, gen: int) -> bool:
        with self._tts_lock:
            if gen != self._tts_gen:
                return False              # a newer reply came in while this one waited its turn
            try:
                self._say_now(text, gen)
                return True
            except Exception as e:
                logger.error(f"TTS error: {e}")
                return False
            finally:
                self.is_speaking.clear()
                self._last_spoken["end"] = time.time()
                self._mute_until = time.time() + 0.35

    def speak(self, text: str, force: bool = False) -> bool:
        text = text.strip()
        if not text:
            return False
        now = time.time()
        if not force and text == self._last_spoken["text"] and now - self._last_spoken["time"] < 3.0:
            return False
        self._last_spoken = {"text": text, "time": now, "end": now}
        gen = self._begin_speech()
        threading.Thread(target=self._speak_turn, args=(text, gen), name="tts", daemon=True).start()
        return True

    def stop_speaking(self) -> bool:
        """Cut the current sentence short ("stop", "never mind")."""
        return self.stop_all_audio()

    def chime(self):
        """Instant "I'm listening / done" sound — no speech delay, mic back on in 0.3s."""
        self._mute_until = time.time() + 0.3
        try:
            subprocess.Popen(["afplay", "-v", "0.6", "/System/Library/Sounds/Tink.aiff"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def speak_sync(self, text: str) -> bool:
        text = text.strip()
        if not text:
            return False
        now = time.time()
        self._last_spoken = {"text": text, "time": now, "end": now}
        return self._speak_turn(text, self._begin_speech())

    def should_ignore(self, text: str) -> bool:
        """Only reject Jarvis hearing its OWN voice (speaker echo).
        The mic loop already discards audio captured while Jarvis talks, so this is
        a narrow safety net — it must never swallow a real repeated user command."""
        t    = re.sub(r'[^a-z0-9 ]+', '', text.lower()).strip()
        last = re.sub(r'[^a-z0-9 ]+', '', self._last_spoken["text"].lower()).strip()
        since_end = time.time() - max(self._last_spoken.get("end", 0.0), self._last_spoken["time"])

        if not t or not last or since_end > 2.5 or len(t) < 10:
            return False
        if t == last:
            return True
        if fuzz and fuzz.ratio(t, last) >= 88:
            return True
        return False

    def route_to_confirmation(self, enable: bool):
        if enable:
            self._use_confirmation.set()
        else:
            self._use_confirmation.clear()

    def set_mic_muted(self, muted: bool):
        """Mute/unmute microphone without killing the background listener thread."""
        self.mic_muted = muted
        if muted:
            self.level = 0.0

    _INTERRUPT_PROMPT = "Stop. Aven, stop. Stop talking. Quit."

    def _interrupt_worker(self, pieces: "queue.Queue[bytes]"):
        """Transcribe short phrases heard over Aven's own voice and hand them to the interrupt callback."""
        while self.is_listening:
            audio = pieces.get()
            try:
                spoken = self._last_spoken.get("text", "")
                # Mostly Aven's own voice from the speakers: kept out of the Logs page's main view
                text = self.transcribe(audio, log_kind="background", prompt=self._INTERRUPT_PROMPT)
                if text and self._interrupt_cb:
                    self._interrupt_cb(text, spoken)
            except Exception as e:
                logger.debug(f"Interrupt check failed: {e}")

    def start_listening(self, main_callback, confirmation_callback=None, interrupt_callback=None):
        if not pyaudio:
            raise RuntimeError("pyaudio not installed")
        self.is_listening    = True
        self._main_cb        = main_callback
        self._confirmation_cb = confirmation_callback
        self._interrupt_cb   = interrupt_callback
        interrupts: "queue.Queue[bytes]" = queue.Queue(maxsize=1)
        if interrupt_callback is not None:
            threading.Thread(target=self._interrupt_worker, args=(interrupts,), daemon=True, name="interrupt").start()

        def _dispatch(audio: bytes):
            if self._use_confirmation.is_set() and self._confirmation_cb:
                self._confirmation_cb(audio)
            else:
                self._main_cb(audio)

        def mic_loop():
            pa = stream = None
            while self.is_listening:
                if self.mic_muted:
                    time.sleep(0.2)
                    continue
                try:
                    pa = pyaudio.PyAudio()
                    stream = pa.open(
                        format=pyaudio.paInt16, channels=Config.CHANNELS,
                        rate=Config.SAMPLE_RATE, input=True,
                        frames_per_buffer=Config.CHUNK_SIZE,
                    )
                    logger.info(f"🎤 Microphone active ({'Silero VAD' if self.vad else 'energy'} speech detection)")
                    seg = UtteranceSegmenter(self.vad)
                    seg_quick = False
                    over_voice = OverVoiceListener()     # "stop" / "quit" said over Aven's own voice
                    muted = False

                    while self.is_listening and not self.mic_muted:
                        if self.barge_in != seg_quick:
                            # Barge-in cuts speech into short pieces so a "stop" gets through between clips
                            seg_quick = self.barge_in
                            seg = UtteranceSegmenter(self.vad, **(UtteranceSegmenter.QUICK if seg_quick else {}))
                        data = stream.read(Config.CHUNK_SIZE, exception_on_overflow=False)
                        # 0..1 loudness for the UI orb (smoothed)
                        frame = np.frombuffer(data, dtype=np.int16).astype(np.float32)
                        rms = float(np.sqrt(np.mean(frame * frame))) / 3000.0 if frame.size else 0.0
                        if rms > 0 and not self.hearing:
                            self.hearing = True
                        self.level = 0.7 * getattr(self, "level", 0.0) + 0.3 * min(rms, 1.0)
                        if self.is_speaking.is_set() or time.time() < self._mute_until:
                            # Aven's own voice is never taken as a command…
                            if not muted:
                                seg.reset()
                                over_voice.reset()
                                muted = True
                            # …but a "stop" / "quit" said over it is. Aven keeps talking while the
                            # burst is checked: through laptop speakers most bursts are its own echo,
                            # and freezing the player on each one chopped words out of every reply.
                            if self._interrupt_cb is not None and self.is_speaking.is_set():
                                burst = over_voice.feed(data, self.reference_level())
                                if burst:
                                    try:
                                        interrupts.put_nowait(burst)
                                    except queue.Full:
                                        pass
                            continue
                        if muted:
                            seg.reset()          # the VAD state was used for the over-voice pieces
                            muted = False
                        audio = seg.feed(data)
                        if audio:
                            _dispatch(audio)

                except Exception as e:
                    logger.error(f"Mic error: {e} — retrying in 2s")
                    time.sleep(2)
                finally:
                    try:
                        if stream: stream.stop_stream(); stream.close()
                        if pa:     pa.terminate()
                    except Exception:
                        pass
                    stream = pa = None

        threading.Thread(target=mic_loop, daemon=True, name="mic_loop").start()


class OverVoiceListener:
    """Picks out a word said over Aven's own voice ("stop", "quit").

    While Aven talks, the mic hears it from the speakers. Aven knows what it is playing (the
    `reference`: its sound's loudness frame by frame), learns how loud that comes back through the
    mic, and flags a burst only when the mic is clearly louder than that expected echo — your voice,
    not its own. Without a reference (the Mac's fallback voice) it compares with the echo's recent
    level instead. The ~0.9 s around a burst is returned for transcription.
    """
    RATIO = 1.8          # no reference: louder than the echo's 80th-percentile level by this much…
    REF_RATIO = 1.4      # with a reference: louder than the expected echo by this much…
    FRAMES = 3           # …for ~100 ms in a row
    BEFORE = 0.25        # seconds kept from before the burst (the start of the word)
    AFTER = 0.6          # "stop" is ~0.4 s: transcribe as soon as it can be over
    WARMUP = 10          # frames of echo needed before judging (~0.3 s)

    def __init__(self):
        fs = Config.CHUNK_SIZE / Config.SAMPLE_RATE
        self._fs = fs
        self._levels: deque = deque(maxlen=int(1.5 / fs))
        self._gains: deque = deque(maxlen=int(2.0 / fs))
        self._recent: deque = deque(maxlen=int(self.BEFORE / fs) + self.FRAMES)
        self.reset()

    def reset(self):
        self._levels.clear()
        self._gains.clear()
        self._recent.clear()
        self._run = 0
        self._capture: Optional[List[bytes]] = None
        self._left = 0
        self._cooldown = 0
        self.burst_started = False      # set on the frame a burst is first detected

    def _floor(self, reference: Optional[float]) -> Optional[float]:
        """The level the mic must beat to count as you speaking, or None while still learning."""
        quiet = float(Config.SILENCE_THRESHOLD)
        if reference is not None:
            if len(self._gains) < self.WARMUP:
                return None              # still learning how loud Aven's own voice comes back
            # High end of the learned echo/sound ratios: the window's loudest sound overstates
            # the echo right after a loud word, so a median would expect too little echo
            gain = float(np.percentile(self._gains, 90))
            return max(self.REF_RATIO * gain * reference, quiet)
        if len(self._levels) >= self.WARMUP:
            return max(float(np.percentile(self._levels, 80)) * self.RATIO, quiet)
        return None

    def feed(self, data: bytes, reference: Optional[float] = None) -> Optional[bytes]:
        """One 32 ms frame (plus, if known, the loudness Aven is playing right now, ~0..32768).

        Returns the audio around a burst once it's complete.
        """
        self.burst_started = False
        samples = np.frombuffer(data, dtype=np.int16).astype(np.float32)
        level = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0
        self._recent.append(data)
        if self._capture is not None:
            self._capture.append(data)
            self._left -= 1
            if self._left > 0:
                return None
            out, self._capture = b"".join(self._capture), None
            self._cooldown = int(0.5 / self._fs)
            return out
        if self._cooldown:
            self._cooldown -= 1
        else:
            floor = self._floor(reference)
            if floor is not None:
                self._run = self._run + 1 if level > floor else 0
                if self._run >= self.FRAMES:
                    self._capture, self._left, self._run = list(self._recent), int(self.AFTER / self._fs), 0
                    self.burst_started = True
                    return None
        self._levels.append(level)
        # Learn how loud Aven's sound comes back through the mic (only while it is clearly playing)
        if reference is not None and reference > 300 and not self._run:
            self._gains.append(level / reference)
        return None


class UtteranceSegmenter:
    """Turns a stream of 32ms int16 mic frames into complete spoken commands.

    - Neural VAD (Silero) decides speech vs. noise; energy threshold is only a fallback.
    - Rolling pre-roll buffer → the first syllable is never clipped.
    - Hysteresis + 0.9s end-pause → natural mid-sentence pauses don't cut you off.
    - Hard max length → background noise can never record forever.
    - Trailing silence trimmed → Whisper doesn't hallucinate on dead air.
    """

    # Barge-in mode (the eye-rest count): short pieces, so "stop" is heard within about a second
    QUICK = {"end_silence": 0.3, "max_seconds": 2.5}

    def __init__(self, vad: Optional["StreamingVAD"] = None,
                 end_silence: Optional[float] = None, max_seconds: Optional[float] = None):
        self.vad = vad
        self._vad_fail_n = 0
        fs = Config.CHUNK_SIZE / Config.SAMPLE_RATE
        self.pre_roll_n   = max(4, int(Config.PRE_ROLL_SECONDS / fs))
        self.end_silence_n = max(8, int((end_silence or Config.END_SILENCE_SECONDS) / fs))
        self.max_frames   = int((max_seconds or Config.MAX_UTTERANCE_SECONDS) / fs)
        self.min_speech_n = max(3, int(Config.MIN_UTTERANCE_SECONDS / fs))
        self.tail_keep_n  = int(0.85 / fs)
        self.noise_floor  = float(Config.SILENCE_THRESHOLD) * 0.5
        self.reset()

    def reset(self):
        self.pre = deque(maxlen=self.pre_roll_n)
        self.trigger = deque(maxlen=6)          # ~190ms window used to confirm speech start
        self.frames: List[bytes] = []
        self.recording = False
        self.speech_n = 0
        self.silence_n = 0
        self.last_speech_idx = 0
        if self.vad:
            self.vad.reset()

    def _is_speech(self, data: bytes) -> bool:
        arr = np.frombuffer(data, dtype=np.int16)
        if self.vad:
            try:
                p = self.vad(arr.astype(np.float32) / 32768.0)
                self._vad_fail_n = 0
                return p >= (Config.VAD_END_PROB if self.recording else Config.VAD_START_PROB)
            except Exception as e:
                # A corrupted ONNX state used to crash the whole mic loop (retry every 2s
                # with the mic dead). Reset the VAD state; after 5 straight failures
                # degrade to energy detection so the mic NEVER goes deaf.
                self._vad_fail_n += 1
                logger.warning(f"Silero VAD error ({self._vad_fail_n}x): {e}")
                try:
                    self.vad.reset()
                except Exception:
                    pass
                if self._vad_fail_n >= 5:
                    logger.warning("⚠️ Silero VAD disabled for this session — using energy detection")
                    self.vad = None
        level = float(np.abs(arr).mean())
        thresh = max(float(Config.SILENCE_THRESHOLD) * 0.6, self.noise_floor * Config.NOISE_MARGIN)
        speech = level > thresh
        if not speech and not self.recording:
            a = Config.NOISE_FLOOR_ALPHA
            self.noise_floor = self.noise_floor * a + level * (1 - a)
        return speech

    def feed(self, data: bytes) -> Optional[bytes]:
        """Feed one frame. Returns the full utterance bytes when a command finishes."""
        speech = self._is_speech(data)

        if not self.recording:
            self.pre.append(data)
            self.trigger.append(speech)
            if sum(self.trigger) >= 3:       # ≥ ~100ms of real speech → start recording
                self.recording = True
                self.frames = list(self.pre)  # include pre-roll so first word is intact
                self.speech_n = sum(self.trigger)
                self.silence_n = 0
                self.last_speech_idx = len(self.frames)
                self.trigger.clear()
            return None

        self.frames.append(data)
        if speech:
            self.speech_n += 1
            self.silence_n = 0
            self.last_speech_idx = len(self.frames)
        else:
            self.silence_n += 1

        if self.silence_n >= self.end_silence_n or len(self.frames) >= self.max_frames:
            out = None
            if self.speech_n >= self.min_speech_n:
                out = b"".join(self.frames[: self.last_speech_idx + self.tail_keep_n])
            self.frames = []
            self.pre.clear()
            self.trigger.clear()
            self.recording = False
            self.speech_n = self.silence_n = 0
            return out
        return None


# ══════════════════════════════════════════════════════════════
#                   MESSAGE MONITOR
# ══════════════════════════════════════════════════════════════

class MessageMonitor:
    def __init__(self, context: MessageContext, voice: VoiceEngine):
        self.context   = context
        self.voice     = voice
        self.is_running = False
        self._dnd_until = 0.0
        self._last_ids   = dict(imessage=None, whatsapp=None, discord=None, telegram=None)
        self._last_counts = dict(whatsapp="", discord="", telegram="")

    def start(self):
        self.is_running = True
        threading.Thread(target=self._loop, daemon=True, name="msg_monitor").start()
        logger.info("📨 Message monitor started")

    def stop(self):
        self.is_running = False

    @property
    def is_dnd(self) -> bool:
        return time.time() < self._dnd_until

    def set_dnd(self, minutes: int = 5):
        self._dnd_until = time.time() + minutes * 60
        logger.info(f"🔕 DND for {minutes}m")

    def cancel_dnd(self):
        self._dnd_until = 0.0

    def _loop(self):
        while self.is_running:
            try:
                if not self.is_dnd:
                    self._check_imessage()
                    self._check_whatsapp()
                    self._check_discord()
                    self._check_telegram()
            except Exception as e:
                logger.error(f"Monitor error: {e}")
            time.sleep(Config.MESSAGE_CHECK_INTERVAL)

    def _script(self, s: str) -> str:
        try:
            return subprocess.check_output(["osascript", "-e", s],
                                           stderr=subprocess.DEVNULL, timeout=5).decode().strip()
        except Exception:
            return ""

    def _check_imessage(self):
        r = self._script('''
        tell application "Messages"
            set unread to (chats whose unread message count > 0)
            if (count of unread) > 0 then
                set ch to item 1 of unread
                set msg to last message of ch
                set snd to name of buddy of msg
                return snd & "|" & text of msg & "|" & id of msg
            end if
        end tell
        return "NONE"''')
        if r and r != "NONE":
            parts = r.split("|", 2)
            if len(parts) == 3 and parts[2] != self._last_ids["imessage"]:
                self._last_ids["imessage"] = parts[2]
                self._notify("iMessage", parts[0], parts[1])

    def _check_whatsapp(self):
        r = self._script('''
        tell application "System Events"
            if (exists process "WhatsApp") then
                tell process "WhatsApp"
                    if (count windows) > 0 then return name of window 1
                end tell
            end if
        end tell
        return "NONE"''')
        if r and r != "NONE" and "(" in r and r != self._last_counts["whatsapp"]:
            self._last_counts["whatsapp"] = r
            m = re.search(r'\((\d+)\)', r)
            cnt = m.group(1) if m else "new"
            sender = r.split("(")[0].strip(" -—") or "Someone"
            self._notify("WhatsApp", sender, f"{cnt} new message{'s' if cnt != '1' else ''}")

    def _check_discord(self):
        r = self._script('''
        tell application "System Events"
            if (exists process "Discord") then
                tell process "Discord"
                    if (count windows) > 0 then return name of window 1
                end tell
            end if
        end tell
        return "NONE"''')
        if r and r != "NONE" and ("•" in r or "(" in r) and r != self._last_counts["discord"]:
            self._last_counts["discord"] = r
            self._notify("Discord", "Someone", "new message")

    def _check_telegram(self):
        r = self._script('''
        tell application "System Events"
            if (exists process "Telegram") then
                tell process "Telegram"
                    if (count windows) > 0 then return name of window 1
                end tell
            end if
        end tell
        return "NONE"''')
        if r and r != "NONE" and "(" in r and r != self._last_counts["telegram"]:
            self._last_counts["telegram"] = r
            m = re.search(r'\((\d+)\)', r)
            cnt = m.group(1) if m else "new"
            sender = r.split("(")[0].strip(" -—") or "Someone"
            self._notify("Telegram", sender, f"{cnt} new")

    def _notify(self, platform: str, sender: str, message: str):
        self.context.set(platform, sender, message)
        note = f"Boss, you've got a message on {platform}"
        if sender and sender != "Someone":
            note = f"Boss, {sender} messaged you on {platform}"
        logger.info(f"📩 {platform}: {sender} — {message[:50]}")
        self.voice.speak(note)


# ══════════════════════════════════════════════════════════════
#                   PROACTIVE ASSISTANT
# ══════════════════════════════════════════════════════════════

class ProactiveAssistant:
    _IDLE_MSGS = [
        "Boss, still there? Need anything?",
        "Sir, you've been quiet. Everything alright?",
        "Boss, working on something? I'm here if you need me.",
    ]
    _MIC_OFF_MSGS = [
        "Boss, your microphone has been off for 25 minutes. Turn it back on whenever you need me.",
        "Sir, reminder: your microphone is still off.",
        "Boss, your mic is muted. Just letting you know in case you forgot to unmute.",
    ]
    _WATER_MSGS = [
        "Sir, don't forget to drink water. Stay hydrated.",
        "Boss, quick reminder to drink some water and stay refreshed.",
        "Sir, it's been 45 minutes. Remember to drink water and stay hydrated.",
    ]
    _LATE_MSGS = [
        "Boss, it's past midnight. You should rest.",
        "Sir, working late again? Your body needs sleep too.",
        "Boss, shall I dim the brightness for night mode?",
    ]
    _CODE_TIPS = [
        "Boss, quick tip — use list comprehensions to speed up your loops.",
        "Sir, remember the 100 Days of Python challenge. Keep going!",
        "Boss, if you're stuck on a bug, try rubber duck debugging — explain it to me.",
        "Sir, Python's debugger (pdb) is your best friend for tricky bugs.",
    ]

    def __init__(self, voice: VoiceEngine, get_last_activity, is_mic_on=None, is_busy=None):
        self.voice = voice
        self.get_last_activity = get_last_activity
        self.is_mic_on = is_mic_on or (lambda: True)
        # True while you're talking with Aven (listening, answering, working): reminders wait
        self.is_busy = is_busy or (lambda: False)
        self.eye_rest = eye_rest.EyeRestRoutine(voice) if eye_rest else None
        self.is_running = False
        now = time.time()
        self._last_proactive = now
        self._last_water_reminder = now
        self._last_mic_off_reminder = now
        self._last_break_reminder = now
        self._last_eye_reminder = now
        # Remembered on disk so relaunching Aven doesn't read the news again
        self._news_state_path = str(app_config.user_data_path("memory/proactive.json"))
        self._last_news_date = self._load_news_date()
        self._started_at = time.time()
        self._tip_idx = 0

    def on_mic_toggle(self, mic_on: bool):
        """Reset the 25-minute mic-off reminder timer whenever mic state changes."""
        self._last_mic_off_reminder = time.time()

    def note_water_drunk(self):
        """User said they drank water — restart the full hydration countdown."""
        self._last_water_reminder = time.time()

    def start(self):
        self.is_running = True
        now = time.time()
        self._last_water_reminder = now
        self._last_mic_off_reminder = now
        self._last_break_reminder = now
        self._last_eye_reminder = now
        threading.Thread(target=self._loop, daemon=True, name="proactive").start()
        logger.info(
            f"🤖 Proactive assistant started (Water: every {Config.WATER_REMINDER_MINUTES}m, "
            f"Mic-off reminder: every {Config.MIC_OFF_REMINDER_MINUTES}m)"
        )

    def stop(self):
        self.is_running = False

    def _loop(self):
        time.sleep(10)
        while self.is_running:
            try:
                self._check()
            except Exception as e:
                logger.error(f"Proactive error: {e}")
            time.sleep(Config.PROACTIVE_INTERVAL)

    def busy(self) -> bool:
        """Aven is mid-conversation, listening, talking or running the eye-rest count."""
        if self.voice.is_speaking.is_set() or (self.eye_rest is not None and self.eye_rest.active):
            return True
        try:
            return bool(self.is_busy())
        except Exception:
            return False

    def _check(self):
        # Never talk over a conversation: a due reminder waits (its timer isn't reset) and
        # is said as soon as Aven is free again
        if self.busy():
            return

        now = time.time()

        # 1. Water Reminder — every N minutes (fires whether mic is ON or OFF!)
        if not Config.WATER_REMINDER_ENABLED:
            self._last_water_reminder = now
        elif (now - self._last_water_reminder) >= Config.WATER_REMINDER_MINUTES * 60:
            self._last_water_reminder = now
            self._remind("💧 Water Reminder", random.choice(self._WATER_MSGS))
            return

        # 2. Take a break — stand up and stretch
        if not Config.BREAK_REMINDER_ENABLED:
            self._last_break_reminder = now
        elif (now - self._last_break_reminder) >= Config.BREAK_REMINDER_MINUTES * 60:
            self._last_break_reminder = now
            self._remind("🧘 Take a Break", random.choice(self._BREAK_MSGS))
            return

        # 3. Rest your eyes (20-20-20)
        if not Config.EYE_REMINDER_ENABLED:
            self._last_eye_reminder = now
        elif (now - self._last_eye_reminder) >= Config.EYE_REMINDER_MINUTES * 60:
            self._last_eye_reminder = now
            self.rest_eyes()
            return

        # 4. Daily briefing — once per day, after NEWS_BRIEFING_TIME: today's schedule,
        #    priority emails, then the news
        if Config.NEWS_BRIEFING_ENABLED and self._news_due():
            self._last_proactive = time.time()
            threading.Thread(target=lambda: self._say(self.daily_briefing()), name="daily-briefing", daemon=True).start()
            return

        # 5. If Microphone is OFF → remind every N minutes that mic is off
        if not self.is_mic_on():
            mic_off_interval = Config.MIC_OFF_REMINDER_MINUTES * 60
            if Config.MIC_OFF_REMINDER_ENABLED and (now - self._last_mic_off_reminder) >= mic_off_interval:
                self._last_mic_off_reminder = now
                self._remind("🔇 Microphone Off", random.choice(self._MIC_OFF_MSGS))
            return
        else:
            # Keep mic-off timer fresh while mic is on
            self._last_mic_off_reminder = now

        # 4. General proactive messages (only when mic is ON, throttled to 10m apart)
        if now - self._last_proactive < 600:
            return

        # Late night check (after 11 PM)
        hour = datetime.now().hour
        if Config.LATE_NIGHT_ENABLED and (hour >= Config.PROACTIVE_LATE_NIGHT_HOUR or hour < 5):
            self._say(random.choice(self._LATE_MSGS))
            return

        # Idle check-in (after N minutes of no user activity)
        if Config.IDLE_CHECKIN_ENABLED and now - self.get_last_activity() >= Config.PROACTIVE_IDLE_THRESHOLD:
            self._say(random.choice(self._IDLE_MSGS))

    _BREAK_MSGS = [
        "Boss, time for a short break. Stand up, stretch, and roll your shoulders.",
        "You've been at it for a while, Boss. Take five minutes to rest and move around.",
        "Quick break time, Boss. A short walk will recharge you.",
    ]
    @classmethod
    def phrases(cls) -> List[str]:
        """Everything a reminder can say, so its clip is ready and it plays with no delay."""
        lines = cls._IDLE_MSGS + cls._MIC_OFF_MSGS + cls._WATER_MSGS + cls._LATE_MSGS + cls._BREAK_MSGS
        return lines + (eye_rest.phrases() if eye_rest else [])

    def rest_eyes(self) -> bool:
        """The 20-20-20 break: spoken intro, a counted 20 seconds ("stop" mutes the count), finish line."""
        self._last_proactive = time.time()
        if self.eye_rest is None:
            self._say("Time to rest your eyes. Look 20 feet away for 20 seconds.")
            return True
        return self.eye_rest.start()

    def _remind(self, title: str, msg: str):
        """A timed reminder: spoken at once (no notification banner); the panel log shows it too."""
        logger.info(f"⏰ {title}")
        self._say(msg)

    def daily_briefing(self) -> str:
        """Today's calendar and priority emails (when Google is connected), then the news."""
        parts = []
        if google_briefing is not None:
            try:
                agenda = google_briefing.spoken_summary()
                if agenda:
                    parts.append(agenda)
            except Exception as e:
                logger.warning(f"Calendar/email briefing failed: {e}")
        parts.append(SystemControl.get_news_briefing(Config.NEWS_TOPICS or SystemControl.DAILY_NEWS_TOPIC))
        return " ".join(parts)

    NEWS_LAUNCH_GRACE = 180  # never talk over the user right after Aven starts

    def _load_news_date(self) -> Optional[str]:
        try:
            with open(self._news_state_path, encoding="utf-8") as f:
                return json.load(f).get("last_news_date")
        except (OSError, ValueError):
            return None

    def _save_news_date(self, day: str) -> None:
        try:
            with open(self._news_state_path, "w", encoding="utf-8") as f:
                json.dump({"last_news_date": day}, f)
        except OSError as e:
            logger.debug(f"Could not save news state: {e}")

    def _news_due(self) -> bool:
        """True once per calendar day, at/after NEWS_BRIEFING_TIME (HH:MM)."""
        today = datetime.now().strftime("%Y-%m-%d")
        if self._last_news_date == today or time.time() - self._started_at < self.NEWS_LAUNCH_GRACE:
            return False
        try:
            hh, mm = map(int, Config.NEWS_BRIEFING_TIME.split(":"))
        except Exception:
            return False
        now = datetime.now()
        if (now.hour, now.minute) >= (hh, mm):
            self._last_news_date = today
            self._save_news_date(today)
            return True
        return False

    def _say(self, msg: str):
        logger.info(f"🤖 Proactive: {msg}")
        self._last_proactive = time.time()
        self.voice.speak(msg)

    def python_tip(self):
        tip = self._CODE_TIPS[self._tip_idx % len(self._CODE_TIPS)]
        self._tip_idx += 1
        self._say(tip)


# ══════════════════════════════════════════════════════════════
#                   SYSTEM CONTROL
# ══════════════════════════════════════════════════════════════

class SystemControl:
    @staticmethod
    def _osa(script: str) -> bool:
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5)
            if r.returncode != 0:
                logger.warning(f"AppleScript failed: {(r.stderr or '').strip()[:200]}")
                return False
            return True
        except Exception as e:
            logger.error(f"AppleScript error: {e}")
            return False

    @classmethod
    def volume_up(cls)   -> bool: return cls._osa("set volume output volume (output volume of (get volume settings) + 10)")
    @classmethod
    def volume_down(cls) -> bool: return cls._osa("set volume output volume (output volume of (get volume settings) - 10)")
    @classmethod
    def volume_mute(cls) -> bool: return cls._osa("set volume output muted true")
    @classmethod
    def volume_unmute(cls) -> bool: return cls._osa("set volume output muted false")

    @classmethod
    def brightness_up(cls) -> bool:
        return cls._osa('tell application "System Events" to key code 144')

    @classmethod
    def brightness_down(cls) -> bool:
        return cls._osa('tell application "System Events" to key code 145')

    @staticmethod
    def frontmost_app_name() -> str:
        """Name of the app the user is currently looking at ('' on failure)."""
        try:
            r = subprocess.run(
                ["osascript", "-e",
                 'tell application "System Events" to get name of first process whose frontmost is true'],
                capture_output=True, text=True, timeout=2,
            )
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""

    @staticmethod
    def lock_screen() -> bool:
        """Lock with Ctrl+Cmd+Q; without Mac Control permission the display is put to sleep instead."""
        try:
            from src.commands.system import lock_screen as _lock
            _lock()
            return True
        except Exception as e:
            logger.error(f"Lock error: {e}")
            try:
                subprocess.run(["pmset", "displaysleepnow"], check=False, timeout=5)
                return True
            except Exception:
                return False

    @staticmethod
    def sleep_system() -> bool:
        try:
            subprocess.run(["pmset", "sleepnow"], check=False, timeout=5)
            return True
        except Exception as e:
            logger.error(f"Sleep error: {e}")
            return False

    @staticmethod
    def open_url(url: str) -> bool:
        """Open a URL in the default browser and bring it to the front on macOS."""
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        try:
            r = subprocess.run(["open", url], capture_output=True, timeout=5)
            if r.returncode == 0:
                logger.info(f"🌐 Opened URL: {url}")
                return True
        except Exception:
            pass
        try:
            webbrowser.open(url)
            logger.info(f"🌐 Opened URL via webbrowser: {url}")
            return True
        except Exception as e:
            logger.error(f"Open URL error: {e}")
            return False

    @classmethod
    def search_browser(cls, query: str) -> bool:
        """Search Google in the default browser."""
        url = f"https://www.google.com/search?q={urllib.parse.quote_plus(query.strip())}"
        logger.info(f"🔍 Browser Search: {query} -> {url}")
        return cls.open_url(url)

    @classmethod
    def search_youtube(cls, query: str) -> bool:
        """Search YouTube directly in the default browser."""
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query.strip())}"
        logger.info(f"🎬 YouTube Search: {query} -> {url}")
        return cls.open_url(url)

    @classmethod
    def search_facebook(cls, query: str) -> bool:
        """Search Facebook directly in the default browser."""
        url = f"https://www.facebook.com/search/top/?q={urllib.parse.quote_plus(query.strip())}"
        logger.info(f"📘 Facebook Search: {query} -> {url}")
        return cls.open_url(url)

    @staticmethod
    def open_app(name: str) -> bool:
        clean_target = name.strip()
        aliases = {
            "web browser": "Google Chrome",
            "browser": "Google Chrome",
            "chrome": "Google Chrome",
            "google chrome": "Google Chrome",
            "vs code": "Visual Studio Code",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "visual studio code": "Visual Studio Code",
        }
        clean_target = aliases.get(clean_target.lower(), clean_target)
        try:
            # 1. Try direct launch by name
            res = subprocess.run(["open", "-a", clean_target], capture_output=True, timeout=5)
            if res.returncode == 0:
                logger.info(f"Opened app directly: {clean_target}")
                return True

            # 2. Check standard Applications directories
            clean_search = re.sub(r'[^a-zA-Z0-9]', '', clean_target).lower()
            app_dirs = [
                "/Applications",
                "/System/Applications",
                "/System/Applications/Utilities",
                os.path.expanduser("~/Applications"),
            ]
            for d in app_dirs:
                if not os.path.exists(d):
                    continue
                try:
                    for item in os.listdir(d):
                        if item.lower().endswith(".app"):
                            item_clean = re.sub(r'[^a-zA-Z0-9]', '', item[:-4]).lower()
                            if clean_search == item_clean or clean_search in item_clean or item_clean in clean_search:
                                full_path = os.path.join(d, item)
                                r = subprocess.run(["open", full_path], capture_output=True, timeout=5)
                                if r.returncode == 0:
                                    logger.info(f"Opened app via directory search: {full_path}")
                                    return True
                except Exception:
                    pass

            # 3. Search via Spotlight (mdfind)
            mdf = subprocess.run(
                ["mdfind", f"kMDItemKind == 'Application' && kMDItemFSName == '*{clean_target}*'cd"],
                capture_output=True, text=True, timeout=4
            )
            apps = [p for p in mdf.stdout.strip().split("\n") if p.endswith(".app")]
            if apps:
                r = subprocess.run(["open", apps[0]], capture_output=True, timeout=5)
                if r.returncode == 0:
                    logger.info(f"Opened app via Spotlight: {apps[0]}")
                    return True

            logger.error(f"Application not found: {clean_target}")
            return False
        except Exception as e:
            logger.error(f"Open app error: {e}")
            return False

    _SITE_TAB_KEYWORDS = {
        "youtube": "youtube.com",
        "facebook": "facebook.com",
        "fb": "facebook.com",
        "instagram": "instagram.com",
        "google": "google.com",
        "chatgpt": "chatgpt.com",
        "github": "github.com",
        "gmail": "mail.google.com",
        "netflix": "netflix.com",
        "reddit": "reddit.com",
        "twitter": "x.com",
        "x": "x.com",
        "linkedin": "linkedin.com",
    }

    @classmethod
    def _clean_close_target(cls, name: str) -> str:
        t = name.lower().strip()
        t = re.sub(r'^(?:the|my|this|current)\s+', '', t).strip()
        t = re.sub(
            r'\s+(?:from|in|on|inside)\s+(?:the\s+)?(?:google\s+chrome|chrome|safari|brave|browser|web\s+browser)(?:\s+app|\s+window|\s+tab)?$',
            '', t
        ).strip()
        t = re.sub(r'\s+(?:app|application|tab|tabs|window|page|site|website)$', '', t).strip()
        return t

    @classmethod
    def close_browser_tab_matching(cls, site_key: str) -> bool:
        """Close all browser tabs in Google Chrome or Safari matching site_key (URL or title)."""
        domain = cls._SITE_TAB_KEYWORDS.get(site_key, site_key)
        script = f'''
        set closedCount to 0
        tell application "System Events"
            if exists (process "Google Chrome") then
                tell application "Google Chrome"
                    repeat with w in windows
                        set tabList to every tab of w
                        repeat with t in tabList
                            try
                                set u to URL of t
                                set ti to title of t
                                if (u contains "{domain}") or (u contains "{site_key}") or (ti contains "{site_key}") then
                                    close t
                                    set closedCount to closedCount + 1
                                end if
                            end try
                        end repeat
                    end repeat
                end tell
            end if
        end tell
        return closedCount
        '''
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=2.0)
            if r.returncode == 0 and r.stdout.strip().isdigit() and int(r.stdout.strip()) > 0:
                logger.info(f"Closed {r.stdout.strip()} Chrome tab(s) matching '{site_key}'")
                return True
        except Exception as e:
            logger.debug(f"close_browser_tab_matching error: {e}")
        return False

    @staticmethod
    def quit_app(name: str) -> bool:
        """Quit the entire application using Command+Q (or close matching website tab if a website was named)."""
        clean_target = SystemControl._clean_close_target(name)
        if clean_target in SystemControl._SITE_TAB_KEYWORDS:
            if SystemControl.close_browser_tab_matching(clean_target):
                return True
        if not clean_target:
            clean_target = SystemControl.frontmost_app_name()
            if not clean_target:
                return False
        aliases = {
            "vs code": "Visual Studio Code",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "chrome": "Google Chrome",
            "google chrome": "Google Chrome",
            "web browser": "Google Chrome",
            "browser": "Google Chrome",
            "safari": "Safari",
            "terminal": "Terminal",
            "iterm": "iTerm",
            "finder": "Finder",
            "spotify": "Spotify",
            "discord": "Discord",
            "telegram": "Telegram",
            "whatsapp": "WhatsApp",
            "notes": "Notes",
            "docker": "Docker",
            "postman": "Postman",
            "figma": "Figma",
            "notion": "Notion",
            "xcode": "Xcode",
            "slack": "Slack",
            "zoom": "zoom.us",
        }
        app_name = aliases.get(clean_target, clean_target or name.strip())
        try:
            apps = SystemControl._running_apps_named(app_name)
            if apps is not None:
                if not apps:
                    logger.info(f"Quit app: {app_name} is not running")
                    return False
                # Ask each app to quit right away (no activate + ⌘Q round trip, never launches it)
                for app in apps:
                    app.terminate()
                logger.info(f"Quit app: {app_name}")
                return True
            r = subprocess.run(["osascript", "-e", f'if application "{app_name}" is running then tell application "{app_name}" to quit'],
                               capture_output=True, timeout=3)
            return r.returncode == 0
        except Exception as e:
            logger.error(f"Quit app error: {e}")
            return False

    @staticmethod
    def _running_apps_named(app_name: str):
        """Running apps whose name matches (exact, then fuzzy). None if AppKit is unavailable."""
        try:
            from AppKit import NSWorkspace
        except ImportError:
            return None
        want = app_name.lower().strip()
        apps = [a for a in NSWorkspace.sharedWorkspace().runningApplications()
                if a.activationPolicy() == 0 and a.localizedName()]  # regular apps with a Dock icon
        exact = [a for a in apps if a.localizedName().lower() == want]
        if exact or not want:
            return exact
        starts = [a for a in apps if a.localizedName().lower().startswith(want)]
        if starts:
            return starts
        if fuzz:
            scored = [(fuzz.ratio(want, a.localizedName().lower()), a) for a in apps]
            best = max(scored, key=lambda x: x[0], default=(0, None))
            if best[0] >= 80:
                return [best[1]]
        return []

    @staticmethod
    def close_window(name: str = "") -> bool:
        """Close current window/tab (or specific website tab in Chrome) via AppleScript / Red X Button / Command+W."""
        clean_target = SystemControl._clean_close_target(name)

        # 1. If the user asked to close a specific website ("close youtube", "close youtube app from chrome", "close facebook")
        if clean_target in SystemControl._SITE_TAB_KEYWORDS:
            if SystemControl.close_browser_tab_matching(clean_target):
                return True
            # If no tab matched (or Chrome active tab is open), close active Chrome tab
            clean_target = "chrome"

        aliases = {
            "vs code": "Visual Studio Code",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "chrome": "Google Chrome",
            "google chrome": "Google Chrome",
            "browser": "Google Chrome",
            "web browser": "Google Chrome",
            "safari": "Safari",
            "terminal": "Terminal",
            "iterm": "iTerm",
            "finder": "Finder",
            "spotify": "Spotify",
            "discord": "Discord",
            "telegram": "Telegram",
            "whatsapp": "WhatsApp",
            "notes": "Notes",
        }
        app_name = aliases.get(clean_target, clean_target) if clean_target else ""
        try:
            if app_name:
                script = f'''
                tell application "{app_name}" to activate
                delay 0.05
                tell application "System Events"
                    try
                        tell (first process whose frontmost is true)
                            click (first button whose subrole is "AXCloseButton") of window 1
                        end tell
                    on error
                        keystroke "w" using {{command down}}
                    end try
                end tell
                '''
            else:
                script = '''
                tell application "System Events"
                    try
                        tell (first process whose frontmost is true)
                            click (first button whose subrole is "AXCloseButton") of window 1
                        end tell
                    on error
                        keystroke "w" using {command down}
                    end try
                end tell
                '''
            r = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=3)
            if r.returncode == 0:
                logger.info(f"Closed window via Red X Button / Command+W: {app_name or 'active window'}")
                return True
            if pyautogui:
                pyautogui.hotkey("command", "w")
                return True
            return False
        except Exception as e:
            logger.error(f"Close window error: {e}")
            return False

    @staticmethod
    def minimize_window() -> bool:
        """Minimize the active window using Command+M."""
        try:
            return subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to keystroke "m" using {command down}'],
                check=False, timeout=2
            ).returncode == 0
        except Exception:
            return False

    @staticmethod
    def fullscreen_window() -> bool:
        """Toggle fullscreen mode using Command+Control+F."""
        try:
            return subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to keystroke "f" using {command down, control down}'],
                check=False, timeout=2
            ).returncode == 0
        except Exception:
            return False

    @staticmethod
    def show_desktop() -> bool:
        """Show macOS desktop."""
        try:
            return subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to key code 103'],
                check=False, timeout=2
            ).returncode == 0
        except Exception:
            return False

    @staticmethod
    def take_screenshot() -> str:
        """Capture screenshot to the user's Desktop folder."""
        try:
            desk = os.path.expanduser("~/Desktop")
            ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            path = os.path.join(desk, f"Screenshot_{ts}.png")
            subprocess.run(["screencapture", "-x", path], check=True, timeout=5)
            logger.info(f"📸 Screenshot saved to Desktop: {path}")
            return path
        except Exception as e:
            logger.error(f"Screenshot error: {e}")
            return ""

    @staticmethod
    def get_battery() -> str:
        """Check battery percentage and status on macOS."""
        try:
            r = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3)
            out = r.stdout
            m = re.search(r'(\d+%)', out)
            percent = m.group(1) if m else "Unknown"
            charging = "charging" in out.lower() or "charged" in out.lower()
            status = "charging" if charging else "on battery"
            return f"Battery is at {percent}, {status}."
        except Exception:
            return "Could not determine battery status."

    @staticmethod
    def empty_trash() -> bool:
        """Empty the macOS trash."""
        try:
            subprocess.run(["osascript", "-e", 'tell application "Finder" to empty trash'], check=False, timeout=4)
            return True
        except Exception:
            return False

    @staticmethod
    def get_weather(location: str = "") -> str:
        """Fetch live weather without requiring an API key."""
        try:
            loc = urllib.parse.quote(location.strip()) if location else ""
            url = f"https://wttr.in/{loc}?format=%C,+%t" if loc else "https://wttr.in/?format=%C,+%t"
            req = urllib.request.Request(url, headers={"User-Agent": "curl/7.68.0"})
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                data = resp.read().decode('utf-8').strip()
                if data and not data.startswith("<"):
                    prefix = f"In {location.strip()}, it's " if location else "Current weather is "
                    return f"{prefix}{data}, Boss."
        except Exception as e:
            logger.warning(f"Weather lookup fallback: {e}")
        return "Could not retrieve live weather right now, Boss."

    # The daily briefing covers AI news unless other topics are set in Settings → Reminders
    DAILY_NEWS_TOPIC = "AI"
    _AI_NEWS_QUERY = ('"AI model" OR "artificial intelligence" OR OpenAI OR Anthropic OR "Google Gemini" OR "DeepMind" '
                      'OR "Meta AI" OR xAI OR Mistral OR "large language model"')
    # A model launch = a launch verb AND something that names a model ("Amazon releases Ergo, its first open-weight AI model").
    # "Anthropic to launch a lab" or "release of an alleged spy" must not count.
    _LAUNCH_VERB = re.compile(r'\b(?:launch(?:es|ed)?|releases?(?!\s+of\b)|released|unveil(?:s|ed)?|announc(?:es|ed)|introduc(?:es|ed)|'
                              r'debuts?|debuted|rolls?\s+out|ships?)\b', re.IGNORECASE)
    _MODEL_WORD = re.compile(r'\b(?:models?|LLMs?|GPT[-\s]?\w*|Claude|Gemini|Llama|Grok|DeepSeek|Qwen|Gemma|Phi[-\s]?\d|Sora|Veo|'
                             r'open[-\s]weights?|chatbot|foundation model)\b', re.IGNORECASE)

    @classmethod
    def is_model_launch(cls, title: str) -> bool:
        return bool(cls._LAUNCH_VERB.search(title) and cls._MODEL_WORD.search(title))

    @classmethod
    def _news_query(cls, topic: str) -> str:
        """Settings topics ("technology, cricket") -> one search that matches any of them."""
        topics = [t.strip() for t in re.split(r'[,;]|\band\b', topic or "") if t.strip()]
        parts = [cls._AI_NEWS_QUERY if t.lower() in ("ai", "a.i.", "artificial intelligence", "ai news", "ai models") else
                 (f'"{t}"' if " " in t else t) for t in topics]
        return " OR ".join(parts)

    @classmethod
    def get_news_items(cls, topic: str = "", limit: int = 6, max_age_hours: int = 36) -> List[Dict[str, Any]]:
        """Fresh headlines from Google News over the Mac's internet connection: newest first, one per
        story, nothing older than `max_age_hours`. Each item: title, source, published (datetime), link."""
        import xml.etree.ElementTree as ET
        from datetime import timedelta, timezone
        from email.utils import parsedate_to_datetime
        query = cls._news_query(topic)
        if query:
            url = ("https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="
                   + urllib.parse.quote(f"({query}) when:{max(1, round(max_age_hours / 24))}d"))
        else:
            url = "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en"
        req = urllib.request.Request(url, headers={"User-Agent": "Aven/1.0 (macOS voice assistant)"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = resp.read().decode("utf-8", "ignore")
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
        items, seen = [], set()
        for item in ET.fromstring(data).iter("item"):
            src = (item.findtext("source") or "").strip()
            title = (item.findtext("title") or "").strip()
            if src and title.endswith(f" - {src}"):
                title = title[: -len(src) - 3].strip()
            try:
                published = parsedate_to_datetime(item.findtext("pubDate") or "")
            except (TypeError, ValueError):
                published = None
            if not title or (query and (published is None or published < cutoff)):
                continue
            key = " ".join(sorted(set(re.findall(r'[a-z0-9]{4,}', title.lower())))[:6])   # same story, different outlet
            if key in seen:
                continue
            seen.add(key)
            items.append({"title": title, "source": src, "published": published, "link": (item.findtext("link") or "").strip()})
        if query:
            # Model launches first, then newest
            items.sort(key=lambda it: (not cls.is_model_launch(it["title"]), -(it["published"].timestamp() if it["published"] else 0)))
        return items[:limit]

    @classmethod
    def get_news(cls, topic: str = "", limit: int = 6) -> List[str]:
        """Top headlines via Google News RSS — free, no API key, works for any topic."""
        try:
            return [f"{it['title']} from {it['source']}" if it["source"] else it["title"]
                    for it in cls.get_news_items(topic, limit)]
        except Exception as e:
            logger.warning(f"News fetch failed: {e}")
            return []

    @classmethod
    def get_news_briefing(cls, topic: str = "") -> str:
        """Spoken news briefing. Headlines are read as published, with their source, so nothing is
        invented; an AI brain only shortens them and is told to add nothing."""
        topic = (topic or "").replace("latest", "").replace("today", "").strip()
        is_ai = topic.lower() in ("ai", "artificial intelligence", "ai news", "ai models")
        try:
            items = cls.get_news_items(topic, limit=5)
        except Exception as e:
            logger.warning(f"News fetch failed: {e}")
            return "I couldn't reach the news right now, Boss. Check the internet connection."
        if not items:
            return (f"No new {'AI' if is_ai else topic} news in the last day, Boss." if topic
                    else "Could not fetch the news right now, Boss.")
        headlines = [f"{it['title']} from {it['source']}" if it["source"] else it["title"] for it in items]
        if is_ai:
            launches = [it for it in items if cls.is_model_launch(it["title"])]
            if len(launches) == 1:
                lead = "Here is today's AI news. One headline is a new model launch, and it comes first."
            elif launches:
                lead = f"Here is today's AI news. {len(launches)} headlines are new model launches, and they come first."
            else:
                lead = "Here is today's AI news. I don't see a new model launch in today's headlines."
        else:
            lead = f"Here are the latest headlines on {topic}." if topic else "Here are the latest news headlines."
        llm = get_llm() if get_llm else None
        if llm and llm.is_available:
            try:
                summary = llm.generate(
                    prompt="Read these headlines as a short spoken briefing of 3-4 sentences. Use ONLY what the headlines say: "
                           "no extra facts, dates, numbers or opinions, and name the source of each item.\n"
                           + "\n".join(headlines),
                    system_prompt="You are a news reader for a voice assistant. Accurate first, then concise. No markdown.",
                    temperature=0.1, max_tokens=220,
                ).strip()
                if summary:
                    return f"{lead} {summary}"
            except Exception as e:
                logger.warning(f"News LLM summary failed: {e}")
        return lead + " " + ". ".join(headlines[:4]) + "."

    @staticmethod
    def get_disk_space() -> str:
        """Check available disk space on the primary storage drive."""
        try:
            r = subprocess.run(["df", "-h", "/"], capture_output=True, text=True, timeout=2)
            lines = r.stdout.strip().split("\n")
            if len(lines) >= 2:
                parts = lines[1].split()
                free = parts[3]
                total = parts[1]
                return f"You have {free} free storage out of {total}, Boss."
        except Exception:
            pass
        return "Could not read disk space, Boss."

    @staticmethod
    def get_wifi_status() -> str:
        """Check current Wi-Fi network connection."""
        try:
            r = subprocess.run(["networksetup", "-getairportnetwork", "en0"], capture_output=True, text=True, timeout=2)
            out = r.stdout.strip()
            if "Current Wi-Fi Network:" in out:
                net = out.split("Current Wi-Fi Network:")[-1].strip()
                return f"Connected to Wi-Fi network: {net}, Boss."
            elif "You are not associated" in out:
                return "Wi-Fi is currently disconnected, Boss."
            return out or "Wi-Fi status unknown."
        except Exception:
            return "Could not check Wi-Fi, Boss."

    @staticmethod
    def read_clipboard() -> str:
        """Read the contents of the macOS clipboard aloud."""
        try:
            r = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=2)
            content = r.stdout.strip()
            if not content:
                return "Your clipboard is empty, Boss."
            if len(content) > 180:
                return f"Clipboard has: {content[:180]}... and more."
            return f"Clipboard content: {content}"
        except Exception:
            return "Could not read clipboard, Boss."

    @staticmethod
    def calculate(text: str) -> str:
        """Fast offline calculation evaluator."""
        t = text.lower()
        t = re.sub(r'(\d+(?:\.\d+)?)\s*(?:percent|%)\s+of\s+(\d+(?:\.\d+)?)', r'(\1 * 0.01 * \2)', t)
        t = t.replace('times', '*').replace('multiplied by', '*').replace(' x ', ' * ')
        t = t.replace('divided by', '/').replace('over', '/')
        t = t.replace('plus', '+')
        t = t.replace('minus', '-')
        clean = re.sub(r'[^0-9\.\+\-\*\/\(\)\s]', '', t).strip()
        if clean and all(c in '0123456789.+-*/() ' for c in clean):
            try:
                res = eval(clean, {'__builtins__': None}, {})
                if isinstance(res, float) and res.is_integer():
                    res = int(res)
                elif isinstance(res, float):
                    res = round(res, 2)
                return f"The answer is {res}, Boss."
            except Exception:
                pass
        return ""

    @staticmethod
    def new_tab() -> bool:
        """Open a new tab (Command+T)."""
        return subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "t" using {command down}'], check=False, timeout=2).returncode == 0

    @staticmethod
    def reopen_tab() -> bool:
        """Reopen last closed tab (Command+Shift+T)."""
        return subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "t" using {command down, shift down}'], check=False, timeout=2).returncode == 0

    @staticmethod
    def next_tab() -> bool:
        """Switch to next tab."""
        return subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "]" using {command down, shift down}'], check=False, timeout=2).returncode == 0

    @staticmethod
    def prev_tab() -> bool:
        """Switch to previous tab."""
        return subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "[" using {command down, shift down}'], check=False, timeout=2).returncode == 0

    @staticmethod
    def refresh_page() -> bool:
        """Reload active page (Command+R)."""
        return subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "r" using {command down}'], check=False, timeout=2).returncode == 0

    @staticmethod
    def switch_app() -> bool:
        """Switch between open apps (Command+Tab)."""
        return subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 48 using {command down}'], check=False, timeout=2).returncode == 0

    @staticmethod
    def scroll_down(amount: int = 6) -> bool:
        """Scroll active screen down."""
        try:
            if pyautogui:
                pyautogui.scroll(-amount)
                return True
        except Exception:
            pass
        return subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 121'], check=False, timeout=2).returncode == 0

    @staticmethod
    def scroll_up(amount: int = 6) -> bool:
        """Scroll active screen up."""
        try:
            if pyautogui:
                pyautogui.scroll(amount)
                return True
        except Exception:
            pass
        return subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 116'], check=False, timeout=2).returncode == 0

    # Backwards compatibility alias
    close_app = quit_app

    @staticmethod
    def toggle_dark_mode(enable: Optional[bool] = None) -> Tuple[bool, str]:
        """Toggle macOS Dark Mode on or off, or set explicitly."""
        try:
            if enable is None:
                script = '''
                tell application "System Events"
                    tell appearance preferences
                        set dark mode to not dark mode
                        return dark mode
                    end tell
                end tell
                '''
            elif enable:
                script = '''
                tell application "System Events"
                    tell appearance preferences
                        set dark mode to true
                        return dark mode
                    end tell
                end tell
                '''
            else:
                script = '''
                tell application "System Events"
                    tell appearance preferences
                        set dark mode to false
                        return dark mode
                    end tell
                end tell
                '''
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3)
            if res.returncode == 0:
                is_dark = "true" in res.stdout.lower()
                mode_str = "Dark Mode" if is_dark else "Light Mode"
                return True, f"Switched macOS appearance to {mode_str}, Boss."
        except Exception as e:
            logger.error(f"Dark mode toggle error: {e}")
        return False, "Could not adjust appearance settings, Boss."

    @staticmethod
    def clean_workspace() -> Tuple[bool, str]:
        """Clean and declutter screen by hiding all other inactive applications."""
        try:
            script = 'tell application "System Events" to keystroke "h" using {command down, option down}'
            subprocess.run(["osascript", "-e", script], check=False, timeout=2)
            return True, "Decluttered your workspace and hid background apps, Boss."
        except Exception as e:
            logger.error(f"Clean workspace error: {e}")
            return False, "Could not clean workspace, Boss."

    @staticmethod
    def snap_window(side: str = "left") -> Tuple[bool, str]:
        """Snap frontmost window to left half, right half, or maximize."""
        try:
            side_norm = side.lower().strip()
            script = '''
            tell application "Finder"
                set screenBounds to bounds of window of desktop
                set sWidth to item 3 of screenBounds
                set sHeight to item 4 of screenBounds
            end tell
            tell application "System Events"
                set frontApp to first application process whose frontmost is true
                tell frontApp
                    if exists window 1 then
                        return sWidth & "," & sHeight
                    end if
                end tell
            end tell
            '''
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3)
            out = res.stdout.strip()
            if "," in out:
                parts = [int(p.strip()) for p in out.split(",") if p.strip().isdigit()]
                sw, sh = (parts[0], parts[1]) if len(parts) >= 2 else (1440, 900)
            else:
                sw, sh = 1440, 900

            avail_h = max(300, sh - 55)
            avail_y = 30

            if "left" in side_norm:
                pos = f"{{0, {avail_y}}}"
                size = f"{{{sw // 2}, {avail_h}}}"
                label = "left half"
            elif "right" in side_norm:
                pos = f"{{{sw // 2}, {avail_y}}}"
                size = f"{{{sw // 2}, {avail_h}}}"
                label = "right half"
            else:
                pos = f"{{0, {avail_y}}}"
                size = f"{{{sw}, {avail_h}}}"
                label = "full screen"

            snap_script = f'''
            tell application "System Events"
                set frontApp to first application process whose frontmost is true
                tell frontApp
                    if exists window 1 then
                        set position of window 1 to {pos}
                        set size of window 1 to {size}
                    end if
                end tell
            end tell
            '''
            subprocess.run(["osascript", "-e", snap_script], check=False, timeout=3)
            return True, f"Snapped window to {label}, Boss."
        except Exception as e:
            logger.error(f"Snap window error: {e}")
            return False, "Could not reposition active window, Boss."

    @staticmethod
    def get_system_health() -> str:
        """Instant offline macOS performance diagnostics (<50ms)."""
        metrics = []
        try:
            load1, _, _ = os.getloadavg()
            cpu_cnt = os.cpu_count() or 4
            pct = min(100, int((load1 / cpu_cnt) * 100))
            metrics.append(f"CPU load is {pct}%")
        except Exception:
            pass

        try:
            r = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=2)
            free_p = 0
            spec_p = 0
            page_size = 4096
            for line in r.stdout.splitlines():
                if "page size of" in line:
                    m = re.search(r'(\d+)', line)
                    if m:
                        page_size = int(m.group(1))
                elif "Pages free:" in line:
                    free_p = int(re.search(r'(\d+)', line).group(1))
                elif "Pages speculative:" in line:
                    spec_p = int(re.search(r'(\d+)', line).group(1))
            free_gb = ((free_p + spec_p) * page_size) / (1024 ** 3)
            metrics.append(f"{free_gb:.1f} GB RAM available")
        except Exception:
            pass

        try:
            r = subprocess.run(["df", "-h", "/"], capture_output=True, text=True, timeout=2)
            lines = r.stdout.strip().splitlines()
            if len(lines) >= 2:
                parts = lines[1].split()
                metrics.append(f"{parts[3]} disk space free")
        except Exception:
            pass

        try:
            r = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=2)
            m = re.search(r'(\d+%)', r.stdout)
            if m:
                chg = "charging" if "charging" in r.stdout.lower() else "on battery"
                metrics.append(f"battery at {m.group(1)} ({chg})")
        except Exception:
            pass

        if metrics:
            return "System Health Diagnostics: " + ", ".join(metrics) + ". All systems running smoothly, Boss."
        return "All primary systems are running normally, Boss."

    @staticmethod
    def get_network_info() -> str:
        """Fetch local IP address, Wi-Fi SSID and connectivity status."""
        parts = []
        try:
            r_ip = subprocess.run(["ipconfig", "getifaddr", "en0"], capture_output=True, text=True, timeout=2)
            ip = r_ip.stdout.strip()
            if ip:
                parts.append(f"local IP {ip}")
            r_wifi = subprocess.run(["networksetup", "-getairportnetwork", "en0"], capture_output=True, text=True, timeout=2)
            if "Current Wi-Fi Network:" in r_wifi.stdout:
                ssid = r_wifi.stdout.split(":")[-1].strip()
                parts.append(f"Wi-Fi '{ssid}'")
            ping = subprocess.run(["ping", "-c", "1", "-W", "1000", "8.8.8.8"], capture_output=True, timeout=2)
            online = (ping.returncode == 0)
            parts.append("online" if online else "offline")
            return "Network Diagnostics: " + ", ".join(parts) + ", Boss."
        except Exception as e:
            return f"Could not complete network diagnostics: {e}, Boss."

    @staticmethod
    def clear_clipboard() -> str:
        """Clear macOS clipboard content for privacy."""
        try:
            subprocess.run(["pbcopy"], input="", text=True, check=True, timeout=2)
            return "Clipboard cleared, Boss."
        except Exception:
            return "Could not clear clipboard, Boss."

    @staticmethod
    def convert_units(query: str) -> str:
        """Instant offline unit and currency converter."""
        q = query.lower()
        # Temperature
        m_temp = re.search(r'(-?\d+(?:\.\d+)?)\s*(?:degrees?\s*)?(celsius|fahrenheit|c|f)\s+(?:to|in)\s*(?:degrees?\s*)?(celsius|fahrenheit|c|f)', q)
        if m_temp:
            val = float(m_temp.group(1))
            from_u = m_temp.group(2)
            to_u = m_temp.group(3)
            if from_u.startswith('c') and to_u.startswith('f'):
                res = (val * 9 / 5) + 32
                return f"{val:g}° Celsius is {res:.1f}° Fahrenheit, Boss."
            elif from_u.startswith('f') and to_u.startswith('c'):
                res = (val - 32) * 5 / 9
                return f"{val:g}° Fahrenheit is {res:.1f}° Celsius, Boss."

        # Distance / Length
        m_dist = re.search(r'(\d+(?:\.\d+)?)\s*(km|kilometers?|miles?|mi|meters?|m|feet|ft|inches?|in|cm|centimeters?)\s+(?:to|in)\s*(km|kilometers?|miles?|mi|meters?|m|feet|ft|inches?|in|cm|centimeters?)', q)
        if m_dist:
            val = float(m_dist.group(1))
            u1, u2 = m_dist.group(2), m_dist.group(3)
            def norm_u(u):
                if u in ('km', 'kilometer', 'kilometers'): return 'km'
                if u in ('mi', 'mile', 'miles'): return 'mile'
                if u in ('m', 'meter', 'meters'): return 'm'
                if u in ('ft', 'foot', 'feet'): return 'ft'
                if u in ('cm', 'centimeter', 'centimeters'): return 'cm'
                if u in ('in', 'inch', 'inches'): return 'inch'
                return u
            n1, n2 = norm_u(u1), norm_u(u2)
            to_m = {'km': 1000.0, 'mile': 1609.344, 'm': 1.0, 'ft': 0.3048, 'cm': 0.01, 'inch': 0.0254}
            if n1 in to_m and n2 in to_m:
                val_m = val * to_m[n1]
                res = val_m / to_m[n2]
                return f"{val:g} {u1} is approximately {res:.2f} {u2}, Boss."

        # Weight
        m_wt = re.search(r'(\d+(?:\.\d+)?)\s*(kg|kilos?|kilograms?|lbs?|pounds?)\s+(?:to|in)\s*(kg|kilos?|kilograms?|lbs?|pounds?)', q)
        if m_wt:
            val = float(m_wt.group(1))
            u1, u2 = m_wt.group(2), m_wt.group(3)
            if 'k' in u1 and 'k' not in u2:
                res = val * 2.20462
                return f"{val:g} kg is approximately {res:.2f} pounds, Boss."
            elif 'k' not in u1 and 'k' in u2:
                res = val / 2.20462
                return f"{val:g} pounds is approximately {res:.2f} kg, Boss."

        # Currency
        m_curr = re.search(r'(\d+(?:\.\d+)?)\s*(usd|dollars?|inr|rupees?|eur|euros?|gbp|pounds?|bdt|taka)\s+(?:to|in)\s*(usd|dollars?|inr|rupees?|eur|euros?|gbp|pounds?|bdt|taka)', q)
        if m_curr:
            val = float(m_curr.group(1))
            c1, c2 = m_curr.group(2), m_curr.group(3)
            def norm_c(c):
                if c in ('usd', 'dollar', 'dollars'): return 'USD'
                if c in ('inr', 'rupee', 'rupees'): return 'INR'
                if c in ('eur', 'euro', 'euros'): return 'EUR'
                if c in ('gbp', 'pound', 'pounds'): return 'GBP'
                if c in ('bdt', 'taka'): return 'BDT'
                return c.upper()
            cur1, cur2 = norm_c(c1), norm_c(c2)
            try:
                from src.commands.knowledge import live_rate
                rate = live_rate(cur1, cur2)
            except Exception:
                rate = None
            if rate:
                return f"{val:g} {cur1} is {val * rate:,.2f} {cur2} at today's rate, Boss."
            usd_rates = {'USD': 1.0, 'EUR': 0.92, 'GBP': 0.79, 'INR': 86.5, 'BDT': 121.0}
            if cur1 in usd_rates and cur2 in usd_rates:
                val_in_usd = val / usd_rates[cur1]
                res = val_in_usd * usd_rates[cur2]
                return f"{val:g} {cur1} is roughly {res:.2f} {cur2}, Boss. I'm offline, so that rate may be out of date."

        return "Please specify a conversion, like '100 USD to INR' or '25 celsius to fahrenheit', Boss."


# ══════════════════════════════════════════════════════════════
#              PERSONAL MEMORY & PROFILE
# ══════════════════════════════════════════════════════════════

class PersonalMemory:
    """Persistent long-term memory for Boss profile, personal preferences, and custom facts.

    Backed by a human-editable myself.json (free-form keys allowed). Loaded once at
    startup and reloaded automatically if the file is edited while Jarvis runs.
    """
    def __init__(self, path: Optional[str] = None):
        self._lock = threading.Lock()
        self.file_path = path or str(app_config.user_data_path("myself.json"))
        self._mtime = 0.0
        self._data = {"name": "", "facts": [], "preferences": {}}
        self._load()

    def _load(self):
        try:
            if not os.path.exists(self.file_path):
                legacy = str(app_config.bundle_root() / "memory" / "profile.json")
                if self.file_path != legacy and os.path.exists(legacy):
                    with open(legacy, "r", encoding="utf-8") as f:
                        self._data = json.load(f)
                    self._save()
                    return
                os.makedirs(os.path.dirname(os.path.abspath(self.file_path)) or ".", exist_ok=True)
                self._save()
                return
            with open(self.file_path, "r", encoding="utf-8") as f:
                self._data = json.load(f)
            self._mtime = os.path.getmtime(self.file_path)
        except Exception as e:
            logger.warning(f"Failed to load memory profile: {e}")

    def _save(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.file_path)) or ".", exist_ok=True)
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
            self._mtime = os.path.getmtime(self.file_path)
        except Exception as e:
            logger.error(f"Failed to save memory profile: {e}")

    def _reload_if_changed(self):
        try:
            if os.path.getmtime(self.file_path) != self._mtime:
                self._load()
        except OSError:
            pass

    def summary(self, max_chars: int = 700) -> str:
        """Compact one-line profile for prompts and offline replies (no LLM needed)."""
        self._reload_if_changed()
        with self._lock:
            data = dict(self._data)
        parts = []
        if data.get("name"):
            parts.append(f"name: {data['name']}")
        for key, value in data.items():
            if key in ("name", "facts", "preferences") or key.startswith("_") or not value:
                continue
            if isinstance(value, (dict, list)):
                value = ({k: v for k, v in value.items() if v} if isinstance(value, dict)
                         else [v for v in value if v])
                if not value:
                    continue
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            parts.append(f"{key}: {text}")
        if data.get("preferences"):
            prefs = data["preferences"]
            text = prefs if isinstance(prefs, str) else json.dumps(prefs, ensure_ascii=False)
            parts.append(f"preferences: {text}")
        if data.get("facts"):
            parts.append("facts: " + "; ".join(map(str, data["facts"])))
        return " | ".join(parts)[:max_chars]

    def set_name(self, name: str) -> str:
        clean_name = name.strip().title()
        with self._lock:
            self._data["name"] = clean_name
            self._save()
        return f"Understood, I will call you {clean_name} from now on."

    def get_name(self) -> str:
        self._reload_if_changed()
        with self._lock:
            return self._data.get("name", "")

    def remember_fact(self, fact: str) -> str:
        clean = fact.strip()
        if not clean:
            return "What would you like me to remember, Boss?"
        with self._lock:
            facts = self._data.setdefault("facts", [])
            if clean not in facts:
                facts.append(clean)
                self._save()
        return f"I have committed that to memory, Boss: '{clean}'."
    def recall_facts(self) -> str:
        text = self.summary()
        if text:
            return f"Here's what I know about you, Boss: {text}."
        return "I don't have any saved memories about you yet, Boss. You can tell me 'my name is...' or 'remember that...'."

    def clear(self) -> str:
        with self._lock:
            self._data = {"name": "", "facts": [], "preferences": {}}
            self._save()
        return "All personal memories have been cleared, Boss."


# ══════════════════════════════════════════════════════════════
#              HUMAN DAILY TOOLS (Notes, Todos, Timers)
# ══════════════════════════════════════════════════════════════

class HumanDailyTools:
    """Manages everyday human productivity: Quick Notes, To-Dos, Timers, and Inspiration."""

    _JOKES = [
        "Why do programmers prefer dark mode? Because light attracts bugs!",
        "There are 10 types of people in the world: those who understand binary, and those who don't.",
        "A SQL query walks into a bar, walks up to two tables and asks: 'Can I join you?'",
        "Why did the developer go broke? Because he used up all his cache!",
        "An SEO expert walks into a bar, bars, pub, tavern, public house, Irish pub, drinks, beer, wine, liquor...",
    ]

    _QUOTES = [
        "The best way to predict the future is to invent it. — Alan Kay",
        "Simplicity is prerequisite for reliability. — Edsger W. Dijkstra",
        "Focus on being productive instead of busy. — Tim Ferriss",
        "It always seems impossible until it's done. — Nelson Mandela",
        "Stay hungry, stay foolish. — Steve Jobs",
    ]

    def __init__(self, voice_engine=None):
        self.voice = voice_engine
        self.memory = PersonalMemory()
        self._active_timers: Dict[int, threading.Timer] = {}
        self._timer_counter = 0
        self._lock = threading.Lock()
        self.DATA_PATH = str(app_config.user_data_path("memory/daily_tools.json"))
        self._init_file()

    def _init_file(self):
        if not os.path.exists(self.DATA_PATH):
            try:
                with open(self.DATA_PATH, "w", encoding="utf-8") as f:
                    json.dump({"notes": [], "todos": []}, f, indent=2)
            except Exception:
                pass

    def _load_data(self) -> Dict[str, List[str]]:
        self._init_file()
        try:
            with open(self.DATA_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"notes": [], "todos": []}

    def _save_data(self, data: Dict[str, List[str]]):
        try:
            with open(self.DATA_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving daily data: {e}")

    def add_note(self, text: str) -> str:
        clean = text.strip()
        if not clean:
            return "What would you like me to note down, Boss?"
        data = self._load_data()
        data.setdefault("notes", []).append(clean)
        self._save_data(data)
        return f"Note saved: {clean}, Boss."

    def get_notes(self) -> str:
        data = self._load_data()
        notes = data.get("notes", [])
        if not notes:
            return "You have no notes saved right now, Boss."
        numbered = ". ".join(f"{i+1}, {n}" for i, n in enumerate(notes[-5:]))
        return f"You have {len(notes)} note{'s' if len(notes)!=1 else ''}: {numbered}."

    def clear_notes(self) -> str:
        data = self._load_data()
        data["notes"] = []
        self._save_data(data)
        return "All notes cleared, Boss."

    def add_todo(self, text: str) -> str:
        clean = text.strip()
        if not clean:
            return "What task should I add to your to-do list, Boss?"
        data = self._load_data()
        data.setdefault("todos", []).append(clean)
        self._save_data(data)
        return f"Added to your to-do list: {clean}, Boss."

    def get_todos(self) -> str:
        data = self._load_data()
        todos = data.get("todos", [])
        if not todos:
            return "Your to-do list is completely empty, Boss. Great job!"
        numbered = ". ".join(f"{i+1}, {t}" for i, t in enumerate(todos[-6:]))
        return f"You have {len(todos)} item{'s' if len(todos)!=1 else ''} on your to-do list: {numbered}."

    def clear_todos(self) -> str:
        data = self._load_data()
        data["todos"] = []
        self._save_data(data)
        return "Your to-do list has been cleared, Boss."

    def set_timer(self, text: str) -> str:
        """Parse natural duration and launch a background speech timer."""
        words = {"a": "1", "an": "1", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
                 "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "fifteen": "15",
                 "twenty": "20", "thirty": "30", "forty": "40", "forty five": "45", "fifty": "50",
                 "sixty": "60", "half an": "0.5", "half a": "0.5"}
        low = text.lower()
        for w in sorted(words, key=len, reverse=True):
            low = re.sub(rf'\b{w}\s+(?=(?:hour|minute|min|second|sec))', words[w] + " ", low)
        # Find hours / minutes / seconds
        hr_m  = re.search(r'(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h\b)', low)
        sec_m = re.search(r'(\d+)\s*(?:second|sec|s\b)', low)
        min_m = re.search(r'(\d+(?:\.\d+)?)\s*(?:minute|min|m\b)', low)

        total_secs = 0
        if hr_m:
            total_secs += int(float(hr_m.group(1)) * 3600)
        if sec_m:
            total_secs += int(sec_m.group(1))
        if min_m:
            total_secs += int(float(min_m.group(1)) * 60)

        # Fallback raw digit check (e.g. "timer 5")
        if total_secs == 0:
            digit_m = re.search(r'\b(\d+)\b', low)
            if digit_m:
                total_secs = int(digit_m.group(1)) * 60

        if total_secs <= 0:
            return "How long should I set the timer for, Boss?"

        def _alarm():
            msg = f"Boss! Your timer for {total_secs // 60 if total_secs >= 60 else total_secs} {'minutes' if total_secs >= 60 else 'seconds'} is up!"
            logger.info(f"⏰ TIMER FINISHED: {msg}")
            if self.voice:
                self.voice.speak(msg)
            try:
                subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "Aven Timer" sound name "Glass"'], check=False)
            except Exception:
                pass

        t = threading.Timer(total_secs, _alarm)
        t.daemon = True
        with self._lock:
            self._timer_counter += 1
            t_id = self._timer_counter
            self._active_timers[t_id] = t
            t.start()

        label = f"{total_secs // 60} minute{'s' if (total_secs // 60) != 1 else ''}" if total_secs >= 60 else f"{total_secs} seconds"
        return f"Timer set for {label}, Boss."

    def cancel_timer(self) -> str:
        with self._lock:
            count = len(self._active_timers)
            for t in self._active_timers.values():
                try: t.cancel()
                except Exception: pass
            self._active_timers.clear()
        return f"Cancelled {count} active timer{'s' if count != 1 else ''}, Boss." if count else "No active timers right now, Boss."

    @classmethod
    def get_joke(cls) -> str:
        return random.choice(cls._JOKES)

    @classmethod
    def get_quote(cls) -> str:
        return random.choice(cls._QUOTES)

    def get_morning_briefing(self, sys_ctrl=None) -> str:
        """Comprehensive executive morning & daily briefing."""
        now = datetime.now()
        greeting = "Good morning" if now.hour < 12 else ("Good afternoon" if now.hour < 17 else "Good evening")
        user_name = self.memory.get_name()
        salutation = f"{greeting}, {user_name}!" if user_name else f"{greeting}, Boss!"

        time_str = now.strftime("%I:%M %p, %A, %B %d")
        parts = [f"{salutation} It is currently {time_str}."]

        # Daily tasks & notes
        data = self._load_data()
        todos = data.get("todos", [])
        notes = data.get("notes", [])
        if todos:
            parts.append(f"You have {len(todos)} pending to-do item{'s' if len(todos) != 1 else ''}. The top task is: {todos[0]}.")
        else:
            parts.append("Your to-do list is clean for today.")

        if notes:
            parts.append(f"You have {len(notes)} saved note{'s' if len(notes) != 1 else ''}.")

        # Battery & System if available
        if sys_ctrl:
            try:
                bat = sys_ctrl.get_battery()
                if bat and "Could not" not in bat:
                    parts.append(bat)
            except Exception:
                pass

        # Motivational closing
        parts.append(f"Quote of the day: {random.choice(self._QUOTES)}")
        return " ".join(parts)

    def start_pomodoro(self) -> str:
        """Initiate a 25-minute Pomodoro focus sprint with automatic notification."""
        total_secs = 25 * 60
        def _on_finish():
            msg = "Pomodoro sprint completed, Boss! Outstanding focus. Step away and take a 5-minute break."
            logger.info(f"🍅 POMODORO FINISHED: {msg}")
            if self.voice:
                self.voice.speak(msg)
            try:
                subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "Pomodoro Focus" sound name "Hero"'], check=False)
            except Exception:
                pass

        t = threading.Timer(total_secs, _on_finish)
        t.daemon = True
        with self._lock:
            self._timer_counter += 1
            self._active_timers[self._timer_counter] = t
            t.start()

        return "Starting a 25-minute Pomodoro focus session. Let's achieve great work, Boss."

    def save_clipboard_to_notes(self) -> str:
        """Read clipboard and append directly to persistent notes."""
        try:
            r = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=2)
            clip = r.stdout.strip()
            if not clip:
                return "The clipboard is currently empty, Boss."
            return self.add_note(clip)
        except Exception as e:
            return f"Could not read clipboard: {e}, Boss."

    def append_desktop_memo(self, text: str) -> str:
        """Append quick note or memo to ~/Desktop/Aven_Scratchpad.txt."""
        clean = text.strip()
        if not clean:
            return "What would you like me to add to your scratchpad, Boss?"
        try:
            desk_file = os.path.expanduser("~/Desktop/Aven_Scratchpad.txt")
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            entry = f"[{ts}] {clean}\n"
            with open(desk_file, "a", encoding="utf-8") as f:
                f.write(entry)
            return f"Memo appended to Desktop Scratchpad, Boss: '{clean}'."
        except Exception as e:
            logger.error(f"Scratchpad error: {e}")
            return "Could not write to Desktop Scratchpad, Boss."


# ══════════════════════════════════════════════════════════════
#                   MUSIC PLAYER
# ══════════════════════════════════════════════════════════════

class MusicPlayer:
    @staticmethod
    def play(query: str) -> bool:
        # Try Apple Music
        try:
            q = query.replace('"', '\\"')
            script = f'''
            tell application "Music"
                set found to (every track whose name contains "{q}")
                if found is not {{}} then
                    play item 1 of found
                    return "ok"
                end if
            end tell
            return "none"
            '''
            r = subprocess.check_output(["osascript", "-e", script],
                                        stderr=subprocess.DEVNULL, timeout=10).decode().strip()
            if r == "ok":
                logger.info(f"🎵 Apple Music: {query}")
                return True
        except Exception:
            pass

        # Try Spotify
        try:
            script = f'tell application "Spotify" to play track "spotify:search:{query}"'
            subprocess.run(["osascript", "-e", script], check=False, timeout=10)
            logger.info(f"🎵 Spotify: {query}")
            return True
        except Exception:
            pass

        # YouTube fallback
        try:
            webbrowser.open(f"https://youtube.com/search?q={urllib.parse.quote(query)}")
            logger.info(f"🎵 YouTube search: {query}")
            return True
        except Exception:
            return False

    @staticmethod
    def playpause() -> bool:
        """Toggle play/pause on active media player."""
        for app in ("Spotify", "Music"):
            try:
                r = subprocess.run(["osascript", "-e", f'tell application "{app}" to playpause'], check=False, timeout=2)
                if r.returncode == 0:
                    return True
            except Exception:
                pass
        return False

    @staticmethod
    def next_track() -> bool:
        """Skip to next track."""
        for app in ("Spotify", "Music"):
            try:
                r = subprocess.run(["osascript", "-e", f'tell application "{app}" to next track'], check=False, timeout=2)
                if r.returncode == 0:
                    return True
            except Exception:
                pass
        return False

    @staticmethod
    def previous_track() -> bool:
        """Go back to previous track."""
        for app in ("Spotify", "Music"):
            try:
                r = subprocess.run(["osascript", "-e", f'tell application "{app}" to previous track'], check=False, timeout=2)
                if r.returncode == 0:
                    return True
            except Exception:
                pass
        return False


# ══════════════════════════════════════════════════════════════
#                   GUI
# ══════════════════════════════════════════════════════════════

class JarvisGUI:
    def __init__(self):
        if not tk:
            raise RuntimeError("tkinter not available")
        self.root = tk.Tk()
        self.root.title("Aven")
        self.root.geometry("460x700")
        self.root.configure(bg="#000000")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.status_var = tk.StringVar(value="INITIALIZING")
        tk.Label(self.root, textvariable=self.status_var,
                 fg="#00FFFF", bg="#000000", font=("Courier", 18, "bold")).pack(pady=12)

        self.canvas = tk.Canvas(self.root, width=240, height=240, bg="#000000", highlightthickness=0)
        self.canvas.pack()
        self.circles = [
            self.canvas.create_oval(10, 10, 230, 230, outline="#00FFFF", width=3),
            self.canvas.create_oval(50, 50, 190, 190, outline="#00FFFF", width=2),
            self.canvas.create_oval(90, 90, 150, 150, outline="#00FFFF", width=1),
        ]

        # Conversation log
        self.log = tk.Text(self.root, height=18, bg="#0A0A0A", fg="#00FF00",
                           font=("Consolas", 9), bd=0, wrap=tk.WORD)
        self.log.pack(padx=12, pady=12, fill=tk.BOTH, expand=True)
        self.log.tag_configure("user",   foreground="#00AAFF")
        self.log.tag_configure("jarvis", foreground="#00FF88")
        self.log.tag_configure("sys",    foreground="#888888")
        self.log.tag_configure("warn",   foreground="#FFAA00")

        self._adir = 1
        self._ascale = 1.0
        self._ajob = None
        self._animate()

    def set_status(self, text: str, color: str = "#00FFFF"):
        self.root.after(0, lambda: self._set_status(text, color))

    def _set_status(self, text: str, color: str):
        self.status_var.set(text)
        for c in self.circles:
            self.canvas.itemconfig(c, outline=color)

    def log_message(self, message: str, source: str = "SYS"):
        self.root.after(0, self._log, message, source)

    def _log(self, message: str, source: str):
        ts = datetime.now().strftime("%H:%M")
        tag = "user" if source == "USER" else ("jarvis" if source == "JARVIS" else "sys")
        icon = "👤" if source == "USER" else ("🤖" if source == "JARVIS" else "⚙")
        self.log.insert(tk.END, f"[{ts}] {icon} {message}\n", tag)
        self.log.see(tk.END)

    def _animate(self):
        self._ascale += 0.018 * self._adir
        if self._ascale > 1.12 or self._ascale < 0.88:
            self._adir *= -1
        s = 115 * self._ascale
        self.canvas.coords(self.circles[0], 120 - s, 120 - s, 120 + s, 120 + s)
        self._ajob = self.root.after(45, self._animate)

    def _on_close(self):
        if self._ajob:
            self.root.after_cancel(self._ajob)
        self.root.destroy()
        os._exit(0)

    def run(self):
        self.root.mainloop()


# ══════════════════════════════════════════════════════════════
#                   COMMAND PROCESSOR
# ══════════════════════════════════════════════════════════════

def _clean_reminder_phrase(text: str) -> str:
    """Drop reminder filler so 'tell me to go outside later' → 'go outside'."""
    text = re.sub(r'^(?:(?:hey\s+)?aven\s+)?(?:please\s+)?(?:tell me|remind me)(?:\s+(?:to|about))?\s*', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(?:later|from now)\b', ' ', text, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', text).strip(' ,.')


_REMINDER_NUMBERS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30,
    "forty": 40, "forty five": 45, "fifty": 50, "sixty": 60, "ninety": 90, "a couple of": 2, "a few": 3,
}
_REMINDER_UNIT = r'(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)'


def _parse_reminder_message(text: str) -> Tuple[float, str, str]:
    """Parse reminder phrasing → (delay_minutes, message, at_time)."""
    at_match = re.search(r'\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', text, re.IGNORECASE)
    if at_match:
        hour, minute = int(at_match.group(1)), int(at_match.group(2) or 0)
        meridiem = (at_match.group(3) or "").lower()
        if meridiem == "pm" and hour < 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        stripped = re.sub(r'\bat\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?', '', text, flags=re.IGNORECASE)
        return 0, _clean_reminder_phrase(stripped), f"{hour}:{minute:02d}"

    low = text.lower()
    low = re.sub(r'\ban?\s+hour\s+and\s+a\s+half\b', '90 minutes', low)
    low = re.sub(r'\bhalf\s+an?\s+hour\b', '30 minutes', low)
    for word in sorted(_REMINDER_NUMBERS, key=len, reverse=True):
        low = re.sub(rf'\b{word}\s+(?={_REMINDER_UNIT}\b)', f'{_REMINDER_NUMBERS[word]} ', low)

    hour_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h\b)', low)
    min_match = re.search(r'(\d+)\s*(?:minutes?|mins?|m\b)', low)
    sec_match = re.search(r'(\d+)\s*(?:seconds?|secs?)\b', low)
    total = 0.0
    if hour_match:
        total += float(hour_match.group(1)) * 60
    if min_match:
        total += int(min_match.group(1))
    if sec_match:
        total += int(sec_match.group(1)) / 60
    minutes = total or 5
    if float(minutes).is_integer():
        minutes = int(minutes)

    cleaned = re.sub(r'(?:remind me |in |after )?\d+(?:\.\d+)?\s*(?:hours?|hrs?|minutes?|mins?|seconds?|secs?|m\b|h\b)\s*(?:and\s+)?(?:to |about )?', '', low)
    return minutes, _clean_reminder_phrase(cleaned) or _clean_reminder_phrase(low), ""


def _reminder_when(text: str, now: Optional[datetime] = None) -> Tuple[datetime, str]:
    """When a spoken reminder should fire, and its message. Understands "in 30 seconds", "in an hour",
    "at 9 pm", "tomorrow", "tomorrow at 8", "this evening"."""
    from datetime import timedelta
    now = now or datetime.now()
    tomorrow = bool(re.search(r'\btomorrow\b', text, re.IGNORECASE))
    part = re.search(r'\b(morning|afternoon|evening|tonight|night)\b', text, re.IGNORECASE)
    part_name = part.group(1).lower() if part else ""
    body = re.sub(r'\b(?:(?:tomorrow|today|this|in the)\s+)?(?:morning|afternoon|evening|night)\b|\b(?:tomorrow|today|tonight)\b',
                  ' ', text, flags=re.IGNORECASE)
    minutes, message, at_time = _parse_reminder_message(body)
    has_duration = bool(re.search(rf'\d\s*{_REMINDER_UNIT}\b|\b(?:an?|half|one|two|three|four|five|ten|fifteen|twenty|thirty)\s+{_REMINDER_UNIT}\b',
                                  body, re.IGNORECASE))
    if at_time:
        hour, minute = (int(x) for x in at_time.split(":"))
        explicit = bool(re.search(r'\bat\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)', body, re.IGNORECASE))
        if not explicit and hour < 12 and part_name in ("afternoon", "evening", "tonight", "night"):
            hour += 12
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if tomorrow:
            target += timedelta(days=1)
        elif target <= now:
            # "at 7" said at 3 pm means 7 this evening, not 7 tomorrow morning
            target += timedelta(hours=12) if not explicit and hour < 12 and target + timedelta(hours=12) > now else timedelta(days=1)
        return target, message
    if (tomorrow or part_name) and not has_duration:
        hour = {"morning": 9, "afternoon": 14, "evening": 18, "tonight": 21, "night": 21}.get(part_name, 9)
        target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if tomorrow or target <= now:
            target += timedelta(days=1)
        return target, message
    return now + timedelta(minutes=minutes), message


class _CaptureVoice:
    """Stands in for the voice while a command runs silently: collects what would have been said.

    Questions (speak_sync) still go to the real voice, and anything said after the run has
    ended (a background task finishing) is spoken normally.
    """

    def __init__(self, real):
        self._real = real
        self._lines: List[str] = []
        self._open = True

    def speak(self, text: str, force: bool = False) -> bool:
        if self._open:
            if text and text.strip():
                self._lines.append(text.strip())
            return True
        return self._real.speak(text, force=force) if self._real else False

    def chime(self):
        if not self._open and self._real:
            self._real.chime()

    def close(self):
        self._open = False

    def text(self) -> str:
        return " ".join(self._lines)

    def __getattr__(self, name):
        return getattr(self._real, name)


class CommandProcessor:
    # Said on its own, any of these stops whatever Aven is saying or doing
    STOP_PHRASES = frozenset([
        "stop", "stop it", "stop that", "cancel", "cancel that", "cancel it", "never mind", "nevermind",
        "forget it", "abort", "stop talking", "be quiet", "enough", "that is enough", "shush", "hush",
        "stop everything", "stop the task", "cancel the task",
    ])
    # Commands whose own text may contain "then" / "and": never split these into steps
    _NO_SPLIT_ACTIONS = frozenset(["message", "reply", "reminder", "add_note", "add_todo", "remember_fact",
                                   "desktop_memo", "shell", "file_op", "schedule"])
    _NO_SPLIT_COMMANDS = ("routine.create", "routine.add_step", "schedule.", "keys.type", "fun.say",
                          "apps.notes_create", "apps.reminders_add", "apps.calendar_add", "apps.mail_compose",
                          "chance.choose", "know.translate")
    # A bare "and" separates steps only when the whole phrase is one of these (or nothing at all)
    _AND_SPLIT_ACTIONS = frozenset(["chat", "open_app", "close_window", "quit_app"])

    def __init__(
        self,
        contacts: ContactManager,
        ai: AIEngine,
        voice: VoiceEngine,
        gui: JarvisGUI,
        message_context: MessageContext,
        screen_reader: ScreenReader,
        intent_parser: IntentParser,
        message_monitor: MessageMonitor = None,
        proactive: ProactiveAssistant = None,
        # v5.0 agents
        computer_use: 'ComputerUseAgent' = None,
        shell_executor: 'ShellExecutor' = None,
        file_manager: 'FileManager' = None,
        web_agent: 'WebAgent' = None,
        scheduler: 'HeartbeatScheduler' = None,
    ):
        self.contacts        = contacts
        self.ai              = ai
        self.voice           = voice
        self.gui             = gui
        self.msg_ctx         = message_context
        self.screen          = screen_reader
        self.intent_parser   = intent_parser
        self.monitor         = message_monitor
        self.proactive       = proactive
        self.sys             = SystemControl()
        self.daily           = HumanDailyTools(voice)
        if ai is not None:
            ai.profile = self.daily.memory
        self.music           = MusicPlayer()
        self.messenger       = SmartMessenger()
        self.confirm_queue   = queue.Queue()
        # v5.0 agents
        self.cua             = computer_use
        self.shell           = shell_executor
        self.files           = file_manager
        self.web             = web_agent
        self.scheduler       = scheduler
        # OpenJarvis CLI for heavy jobs: nothing runs until a request needs it
        self.openjarvis      = openjarvis.OpenJarvis(get_llm) if openjarvis is not None else None
        # Agentic engine (set by Jarvis once the tools exist)
        self.agent           = None
        self.agent_async     = False      # True: long agent runs happen off the listening thread
        self._exec_lock      = threading.RLock()
        self._agent_thread   = None

    def on_confirmation_audio(self, audio: bytes):
        self.confirm_queue.put(audio)

    def _listen_confirm(self, timeout: int = None) -> str:
        timeout = timeout or Config.CONFIRMATION_TIMEOUT
        self.voice.route_to_confirmation(True)
        try:
            audio = self.confirm_queue.get(timeout=timeout)
            return self.voice.transcribe(audio)
        except queue.Empty:
            return ""
        finally:
            self.voice.route_to_confirmation(False)
            while not self.confirm_queue.empty():
                try: self.confirm_queue.get_nowait()
                except queue.Empty: break

    def _ask_confirm(self, question: str, retries: int = Config.CONFIRMATION_RETRIES) -> bool:
        for i in range(retries):
            self.voice.speak_sync(question)
            text = self._listen_confirm()
            if ConfirmHelper.is_yes(text): return True
            if ConfirmHelper.is_no(text):  return False
            if i < retries - 1:
                self.voice.speak("Please say yes or no, Boss." if text else "I didn't hear you, Boss.")
        return False

    # ── Main Process ─────────────────────────────────────────

    def process(self, raw_text: str):
        """One spoken command: an instant rule/command match, a chain of them, or a job for the agent."""
        if not raw_text:
            return
        # Strip wake word echoes
        cmd = re.sub(r'^(?:yes sir|i am here|ok boss|hello boss)\b[\s,.:]*', '', raw_text.strip(), flags=re.IGNORECASE).strip()
        if not cmd:
            return

        self.gui.log_message(cmd, "USER")
        logger.info(f"💬 Processing: {cmd}")
        self.gui.set_status("THINKING", "#FFFF00")
        with self._exec_lock:
            handled = self._run_rules(cmd)
        if not handled:
            self._think(cmd)

    def execute(self, text: str, allow_agent: bool = True) -> str:
        """Run a command silently and return what Aven would have said.

        Used by routines, scheduled tasks, typed commands and the agent's run_command tool.
        Returns "" when nothing matched and the agent wasn't allowed (or isn't available).
        """
        text = (text or "").strip()
        if not text:
            return ""
        with self._exec_lock:
            real = self.voice
            capture = _CaptureVoice(real)
            self.voice = capture
            try:
                if not self._run_rules(text) and allow_agent:
                    self._think(text, wait=True)
            finally:
                self.voice = real
                capture.close()
        return capture.text()

    def can_run(self, text: str) -> bool:
        """True when `text` is something Aven can carry out (not just chat about)."""
        if self.intent_parser.rule_parse(text).action != "chat" or self._chain(text, None):
            return True
        return bool(self.agent and self.agent.available)

    def _normalized(self, text: str) -> str:
        if command_registry is not None:
            return command_registry.normalize(text)
        return re.sub(r'[^a-z0-9 ]', ' ', text.lower()).strip()

    def _run_rules(self, cmd: str) -> bool:
        """Carry out `cmd` if the offline rules understand it (alone or as a chain). False = needs thinking."""
        if self._normalized(cmd) in self.STOP_PHRASES:
            self._stop_everything()
            return True
        intent = self.intent_parser.rule_parse(cmd)
        steps = self._chain(cmd, intent)
        if steps:
            logger.info(f"🔗 Chain of {len(steps)} steps: {' → '.join(steps)}")
            for step in steps:
                self._dispatch(self.intent_parser.rule_parse(step), step)
                time.sleep(0.35)        # let an app that was just opened come to the front
            self._note_command(cmd, intent)
            return True
        if intent.action == "chat":
            return False
        if (intent.action == "command" and intent.query.startswith("talk.") and intent.query != "talk.capabilities"
                and self.agent is not None and self.agent.available and not self.agent.busy):
            return False     # small talk goes to the AI brain when there is one; the canned reply is for basic mode
        self._note_command(cmd, intent)
        self._dispatch(intent, cmd)
        return True

    def _note_command(self, cmd: str, intent: Intent):
        """Remember the last command so "do that again" can repeat it."""
        if command_registry is None or (intent.action == "command" and intent.query in ("routine.again", "fun.repeat_last")):
            return
        command_registry.STATE["last_command"] = cmd

    def _no_split(self, intent: Optional[Intent]) -> bool:
        if intent is None:
            return False
        if intent.action == "command":
            return intent.query.startswith(self._NO_SPLIT_COMMANDS)
        return intent.action in self._NO_SPLIT_ACTIONS

    def _chain(self, cmd: str, intent: Optional[Intent]) -> List[str]:
        """Split "open safari and then take a screenshot" into steps, if every step is a known command.

        "then / and then / after that" separates steps. A bare "and" does only when the whole
        phrase isn't already one command ("search for salt and pepper" stays one search).
        """
        if command_registry is None or self._no_split(intent):
            return []
        parts = command_registry.split_steps(cmd)
        # "open safari and notes" parses as a browser search for "notes"; it is two apps when the
        # second half is itself an app or command (but "open youtube and play X" stays a YouTube search)
        search_whole = not parts and intent is not None and intent.action in ("web_search", "youtube_search", "facebook_search")
        if not parts and (intent is None or intent.action in self._AND_SPLIT_ACTIONS or search_whole):
            parts = [p.strip(" ,.") for p in re.split(r'\s+and\s+|\s*,\s+', cmd) if p.strip(" ,.")]
        if not 2 <= len(parts) <= 8:
            return []
        steps: List[str] = []
        verb = ""
        for index, part in enumerate(parts):
            parsed = self.intent_parser.rule_parse(part)
            if search_whole and index and parsed.action not in ("open_app", "command"):
                return []
            if parsed.action == "chat" and verb and not search_whole:
                # "open chrome and safari": the second half borrows the first half's verb
                borrowed = f"{verb} {part}"
                if self.intent_parser.rule_parse(borrowed).action != "chat":
                    part, parsed = borrowed, self.intent_parser.rule_parse(borrowed)
            if parsed.action == "chat":
                return []
            steps.append(part)
            first = part.split()[0].lower() if part.split() else ""
            verb = first if first in ("open", "close", "quit", "launch", "start", "mute", "unmute") else ""
        return steps

    def _stop_everything(self):
        """"Stop" / "never mind": silence speech and cancel anything still running."""
        logger.info("🛑 Stop requested")
        stopped = False
        real_voice = getattr(self.voice, "_real", self.voice)
        if hasattr(real_voice, "stop_speaking"):
            stopped = real_voice.stop_speaking() or stopped
        if self.agent is not None and self.agent.cancel():
            stopped = True
        if self.cua is not None and getattr(self.cua, "is_running", False):
            try:
                self.cua.cancel()
                stopped = True
            except Exception:
                pass
        if self.shell is not None:
            try:
                self.shell.kill_running()
            except Exception:
                pass
        if self.openjarvis is not None and self.openjarvis.cancel():
            stopped = True
        eyes = getattr(self.proactive, "eye_rest", None)
        if eyes is not None and eyes.hush():
            stopped = True
        self.voice.chime()
        self.gui.log_message("Stopped." if stopped else "Nothing to stop.", "JARVIS")
        self.gui.set_status("IDLE", "#00FFFF")

    # ── Agent hand-off ───────────────────────────────────────

    def _think(self, cmd: str, wait: bool = False):
        """No rule matched: let the agent plan and act, or (basic mode) give the best offline answer."""
        intent = Intent(action="chat", query=cmd, raw=cmd)
        if self.agent is None or not self.agent.available:
            self._handle_chat(cmd, intent)
            return
        if self.agent.busy:
            self.voice.speak("I'm still working on your last request, Boss. Say stop to cancel it.")
            return
        if wait or not self.agent_async:
            self._agent_turn(cmd)
            return
        self._agent_thread = threading.Thread(target=self._agent_turn, args=(cmd,), name="agent", daemon=True)
        self._agent_thread.start()

    def _agent_turn(self, cmd: str):
        voice = self.voice          # the voice in use when the request was made (real, or a capture)
        self.gui.set_status("THINKING", "#FFFF00")
        preface = ""
        skill = agent_skills.match_trigger(cmd) if agent_skills else None
        if skill is not None:
            logger.info(f"🧩 Skill: {skill.name}")
            preface = f"This request matches your skill '{skill.name}'. Follow its steps:\n{skill.body}"
        history = self.ai.memory.get_messages(max_turns=4) if self.ai is not None else []
        result = self.agent.run(cmd, history=history, preface=preface)
        if not result.text:
            # The brain didn't answer (offline, out of quota): fall back to the best offline reply
            reply = AIEngine._fallback(cmd)
        else:
            reply = result.text
            if self.ai is not None:
                self.ai.memory.add("user", cmd)
                self.ai.memory.add("assistant", reply)
            if agent_workspace is not None:
                try:
                    agent_workspace.log_turn(cmd, reply, result.tools_used)
                except Exception:
                    logger.debug("agent log failed", exc_info=True)
        self.gui.log_message(reply, "JARVIS")
        self.gui.set_status("SPEAKING", "#FF00FF")
        voice.speak(reply)
        self.gui.set_status("IDLE", "#00FFFF")

    def _captured(self, action) -> str:
        """Run a handler that speaks, and return its words instead (for agent tools)."""
        with self._exec_lock:
            real = self.voice
            capture = _CaptureVoice(real)
            self.voice = capture
            try:
                action()
            finally:
                self.voice = real
                capture.close()
        return capture.text()

    def send_message(self, contact: str, text: str, platform: str = "") -> str:
        """Agent tool: send a message through the normal confirm-then-send flow."""
        if not contact or not text:
            return "Both a contact and a message are needed."
        intent = Intent(action="message", platform=platform.lower().strip(), contact=contact, message_body=text)
        return self._captured(lambda: self._handle_message(intent)) or "Nothing was sent."

    def ask_user(self, question: str) -> str:
        """Agent tool: ask aloud and return the spoken answer ("" when nothing was heard)."""
        if not question:
            return ""
        self.voice.speak_sync(question)
        return self._listen_confirm(timeout=12)

    def legacy_command_help(self, words: List[str]) -> List[str]:
        """Rows of the hand-written command guide that mention any of `words` (for the agent's find_commands)."""
        try:
            guide = app_config.resource_path("assets/VOICE_COMMANDS.md").read_text(encoding="utf-8")
        except OSError:
            return []
        guide = guide.split("<!-- command-library -->")[0]
        rows = []
        for line in guide.splitlines():
            if not line.startswith("| `"):
                continue
            low = line.lower()
            if any(w in low for w in words):
                cells = [c.strip() for c in line.strip("|").split("|")]
                phrase = re.search(r"`([^`]+)`", cells[0])
                if phrase and len(cells) > 1:
                    rows.append(f'"{phrase.group(1)}" — {re.sub(r"[`*]", "", cells[1])}')
        return rows

    # ── Intent Dispatch ──────────────────────────────────────

    def _dispatch(self, intent: Intent, raw: str):
        a = intent.action

        if a == "command" and intent.data:
            command, match = intent.data
            reply = command.run(CommandContext(text=raw, services=self, state=command_registry.STATE), match)
            if command.id != "fun.repeat_last":
                command_registry.STATE["last_reply"] = reply
            self.gui.log_message(reply, "JARVIS")
            self.voice.speak(reply)
        elif a == "date":
            self.voice.speak(datetime.now().strftime("Today is %A, %B %d, %Y, Boss."))
        elif a == "message":
            self._handle_message(intent)
        elif a == "reply":
            self._handle_reply(intent)
        elif a == "screen":
            self._handle_screen(intent)
        elif a in ("open_app", "open_url"):
            self._handle_open(intent)
        elif a == "quit_app":
            self._handle_quit_app(intent)
        elif a in ("close_app", "close_window"):
            self._handle_close_window(intent)
        elif a == "screenshot":
            path = self.sys.take_screenshot()
            self.voice.speak("Screenshot captured and saved to your Desktop, Boss." if path else "Could not capture screenshot, Boss.")
        elif a == "battery":
            self.voice.speak(self.sys.get_battery())
        elif a == "minimize_window":
            self.sys.minimize_window()
            self.voice.speak("Window minimized, Boss.")
        elif a == "fullscreen_window":
            self.sys.fullscreen_window()
            self.voice.speak("Fullscreen toggled, Boss.")
        elif a == "show_desktop":
            self.sys.show_desktop()
            self.voice.speak("Showing desktop, Boss.")
        elif a == "media_playpause":
            self.music.playpause()
            self.voice.speak("Playback toggled, Boss.")
        elif a == "media_next":
            self.music.next_track()
            self.voice.speak("Next track, Boss.")
        elif a == "media_prev":
            self.music.previous_track()
            self.voice.speak("Previous track, Boss.")
        elif a == "empty_trash":
            self.sys.empty_trash()
            self.voice.speak("Trash emptied, Boss.")
        elif a == "help":
            total = (len(command_registry.REGISTRY) if command_registry else 0) + 80
            self.voice.speak(f"I know over {total} commands, Boss: apps and windows, volume, Wi-Fi and Bluetooth, files, calendar, mail, "
                             "music, timers, reminders, maths, conversions, weather and the web. You can chain them with then, "
                             "save them as routines, and with an AI brain I can plan multi-step tasks. The full list is in Settings, under Commands.")
        elif a == "music":
            self._handle_music(intent)
        elif a == "volume_up":
            self.sys.volume_up(); self.voice.speak("Volume up, Boss")
        elif a == "volume_down":
            self.sys.volume_down(); self.voice.speak("Volume down, Boss")
        elif a == "volume_mute":
            self.sys.volume_mute(); self.voice.speak("Muted, Boss")
        elif a == "volume_unmute":
            self.sys.volume_unmute(); self.voice.speak("Unmuted, Boss")
        elif a == "brightness_up":
            ok = self.sys.brightness_up()
            self.voice.speak("Brighter, Boss" if ok else "I couldn't change the brightness, Boss. Check accessibility permission for Terminal.")
        elif a == "brightness_down":
            ok = self.sys.brightness_down()
            self.voice.speak("Dimmed, Boss" if ok else "I couldn't change the brightness, Boss. Check accessibility permission for Terminal.")
        elif a == "sleep":
            self._handle_sleep()
        elif a == "lock":
            self.voice.speak_sync("Locking screen, Boss")
            self.sys.lock_screen()
        elif a == "quit":
            self._handle_quit()
        elif a == "time":
            self.voice.speak(datetime.now().strftime("It's %I:%M %p, Boss."))
        elif a == "dnd":
            if self.monitor:
                self.monitor.set_dnd(5)
                self.voice.speak("Got it, Boss. Quiet for 5 minutes.")
            else:
                self.voice.speak("Okay Boss.")
        # ── v5.0 Actions ─────────────────────────────────────
        elif a == "computer_use":
            self._handle_computer_use(intent)
        elif a == "shell":
            self._handle_shell(intent)
        elif a == "file_op":
            self._handle_file_op(intent)
        elif a == "web_browse":
            self._handle_web_browse(intent)
        elif a == "web_search":
            self._handle_web_search(intent)
        elif a == "youtube_search":
            self._handle_youtube_search(intent)
        elif a == "facebook_search":
            self._handle_facebook_search(intent)
        elif a == "reminder":
            self._handle_reminder(intent)
        elif a == "schedule":
            self._handle_schedule(intent)
        elif a == "cancel_task":
            self._handle_cancel_task(intent)
        elif a == "list_tasks":
            self._handle_list_tasks()
        # ── Personal Assistant Suite & Daily Tools ───────────
        elif a == "morning_briefing":
            self.voice.speak(self.daily.get_morning_briefing(sys_ctrl=self.sys))
        elif a == "system_health":
            self.voice.speak(self.sys.get_system_health())
        elif a == "dark_mode":
            _, msg = self.sys.toggle_dark_mode(enable=intent.target_bool)
            self.voice.speak(msg)
        elif a == "clean_workspace":
            _, msg = self.sys.clean_workspace()
            self.voice.speak(msg)
        elif a == "snap_window":
            _, msg = self.sys.snap_window(intent.query or "left")
            self.voice.speak(msg)
        elif a == "pomodoro":
            self.voice.speak(self.daily.start_pomodoro())
        elif a == "network_diagnostics":
            self.voice.speak(self.sys.get_network_info())
        elif a == "save_clipboard_note":
            self.voice.speak(self.daily.save_clipboard_to_notes())
        elif a == "clear_clipboard":
            self.voice.speak(self.sys.clear_clipboard())
        elif a == "desktop_memo":
            self.voice.speak(self.daily.append_desktop_memo(intent.query or raw))
        elif a == "convert_units":
            self.voice.speak(self.sys.convert_units(intent.query or raw))
        elif a == "set_user_name":
            self.voice.speak(self.daily.memory.set_name(intent.query))
        elif a == "remember_fact":
            self.voice.speak(self.daily.memory.remember_fact(intent.query))
        elif a == "recall_memory":
            self.voice.speak(self.daily.memory.recall_facts())
        elif a == "open_profile":
            try:
                subprocess.run(["open", "-t", self.daily.memory.file_path], check=False, timeout=5)
                self.voice.speak("Opening your profile, Boss. Changes are picked up instantly.")
            except Exception as e:
                logger.error(f"Failed to open profile: {e}")
                self.voice.speak("I couldn't open your profile file, Boss.")
        elif a == "clear_memory":
            self.voice.speak(self.daily.memory.clear())
        elif a == "weather":
            self.voice.speak(self.sys.get_weather(intent.query))
        elif a == "water_done":
            self._handle_water_done()
        elif a == "news":
            self.voice.speak(self.sys.get_news_briefing(intent.query))
        elif a == "disk_space":
            self.voice.speak(self.sys.get_disk_space())
        elif a == "wifi_status":
            self.voice.speak(self.sys.get_wifi_status())
        elif a == "clipboard":
            self.voice.speak(self.sys.read_clipboard())
        elif a == "calculate":
            answer = self.sys.calculate(intent.query or raw)
            if answer:
                self.voice.speak(answer)
            else:
                self._handle_chat(raw, intent)
        elif a == "add_note":
            self.voice.speak(self.daily.add_note(intent.query))
        elif a == "read_notes":
            self.voice.speak(self.daily.get_notes())
        elif a == "clear_notes":
            self.voice.speak(self.daily.clear_notes())
        elif a == "add_todo":
            self.voice.speak(self.daily.add_todo(intent.query))
        elif a == "read_todos":
            self.voice.speak(self.daily.get_todos())
        elif a == "clear_todos":
            self.voice.speak(self.daily.clear_todos())
        elif a == "set_timer":
            self.voice.speak(self.daily.set_timer(intent.query or raw))
        elif a == "cancel_timer":
            self.voice.speak(self.daily.cancel_timer())
        elif a == "joke":
            self.voice.speak(self.daily.get_joke())
        elif a == "quote":
            self.voice.speak(self.daily.get_quote())
        # ── Browser tabs & navigation ────────────────────────
        elif a in ("new_tab", "reopen_tab", "next_tab", "prev_tab", "refresh_page",
                   "switch_app", "scroll_down", "scroll_up"):
            getattr(self.sys, a)()
            self.voice.speak({
                "new_tab": "New tab, Boss.", "reopen_tab": "Tab reopened, Boss.",
                "next_tab": "Next tab.", "prev_tab": "Previous tab.",
                "refresh_page": "Refreshed, Boss.", "switch_app": "Switched app.",
                "scroll_down": "Scrolling down.", "scroll_up": "Scrolling up.",
            }[a])
        # ── Discord Voice, Server Channels & WhatsApp/Telegram Calls ──
        elif a == "discord_join_voice" and DiscordAndCallAgent:
            _, msg = DiscordAndCallAgent.join_discord_voice(intent.query or "voice")
            self.gui.log_message(f"🔊 {msg}", "JARVIS")
            self.voice.speak(msg)
        elif a == "discord_leave_voice" and DiscordAndCallAgent:
            _, msg = DiscordAndCallAgent.leave_discord_voice()
            self.gui.log_message(f"📴 {msg}", "JARVIS")
            self.voice.speak(msg)
        elif a == "discord_mute" and DiscordAndCallAgent:
            _, msg = DiscordAndCallAgent.set_any_call_mute(True, intent.platform)
            self.gui.log_message(f"🔇 {msg}", "JARVIS")
            self.voice.speak(msg)
        elif a == "discord_unmute" and DiscordAndCallAgent:
            _, msg = DiscordAndCallAgent.set_any_call_mute(False, intent.platform)
            self.gui.log_message(f"🎙️ {msg}", "JARVIS")
            self.voice.speak(msg)
        elif a == "discord_deafen" and DiscordAndCallAgent:
            _, msg = DiscordAndCallAgent.set_discord_deafen(True)
            self.gui.log_message(f"🎧 {msg}", "JARVIS")
            self.voice.speak(msg)
        elif a == "discord_undeafen" and DiscordAndCallAgent:
            _, msg = DiscordAndCallAgent.set_discord_deafen(False)
            self.gui.log_message(f"🎧 {msg}", "JARVIS")
            self.voice.speak(msg)
        elif a == "discord_channel" and DiscordAndCallAgent:
            _, msg = DiscordAndCallAgent.open_discord_channel(intent.query)
            self.gui.log_message(f"💬 {msg}", "JARVIS")
            self.voice.speak(msg)
        elif a == "call_contact" and DiscordAndCallAgent:
            plat = intent.platform.strip()
            if not plat:
                pref_plat, _ = self.contacts.get_preferred(intent.contact)
                plat = pref_plat or "whatsapp"
            video = (intent.sub_action == "video")
            self.voice.speak(f"Calling {intent.contact} on {plat.title()}, Boss.")
            _, msg = DiscordAndCallAgent.call_contact(intent.contact, platform=plat, video=video)
            self.gui.log_message(f"📞 {msg}", "JARVIS")
        elif a == "cut_call" and DiscordAndCallAgent:
            _, msg = DiscordAndCallAgent.cut_call(intent.platform)
            self.gui.log_message(f"☎️ {msg}", "JARVIS")
            self.voice.speak(msg)
        elif a == "openjarvis":
            self._handle_openjarvis(intent)
        else:
            self._handle_chat(raw, intent)

    # ── OpenJarvis (heavy jobs, on demand) ───────────────────

    def _handle_openjarvis(self, intent: Intent):
        """Hand a heavy job to the local OpenJarvis CLI and speak a short summary when it's done."""
        oj, job = self.openjarvis, intent.data
        if oj is None or job is None:
            self._handle_chat(intent.raw, Intent(action="chat", query=intent.raw, raw=intent.raw))
            return
        if not Config.OPENJARVIS_ENABLED:
            self.voice.speak("OpenJarvis is switched off, Boss. Turn it on in Settings, under OpenJarvis.")
            return
        if not openjarvis.is_installed():
            self.gui.log_message(f"Install OpenJarvis: {openjarvis.INSTALL_COMMAND}", "SYS")
            self.voice.speak("OpenJarvis isn't installed yet, Boss. Settings, OpenJarvis, shows the one-line install.")
            return
        if oj.busy:
            self.voice.speak("OpenJarvis is still working on your last request, Boss. Say stop to cancel it.")
            return
        approve = False
        if job.kind == "ask" and job.agent == openjarvis.AGENT_CODE:
            approve = self._ask_confirm("OpenJarvis will write and run code on your Mac for this. Go ahead, Boss?")
            if not approve:
                self.voice.speak("Okay, I won't run it.")
                return
        if not job.query and job.kind == "ask":
            self.voice.speak("What should I ask OpenJarvis, Boss?")
            return

        def work() -> str:
            if job.kind == "doctor":
                res = oj.doctor()
            elif job.kind == "cli":
                res = oj.run(job.args)
            else:
                res = oj.ask(job.query, agent=job.agent, approve_tools=approve)
            full = res.output or ("Done." if res.ok else "OpenJarvis didn't return anything.")
            self._save_openjarvis_answer(intent.raw, full)
            self.gui.log_message(f"🤖 OpenJarvis:\n{full}", "JARVIS")
            spoken = self._speakable_summary(full)
            return spoken if res.ok else f"OpenJarvis hit a problem, Boss. {spoken}"

        label = {"deep_research": "deep research", "native_openhands": "a script"}.get(job.kind == "ask" and job.agent, "the request")
        # Always in the background: a long job must not hold up the next voice command. When the
        # request was typed, the capture voice speaks the answer aloud once it arrives.
        self.gui.log_message(f"🤖 Handing {label} to OpenJarvis ({oj.status()['brain']})", "SYS")
        self.voice.speak(f"On it, Boss. OpenJarvis is doing {label}. I'll tell you when it's done.")
        voice = self.voice

        def background():
            self.gui.set_status("WORKING", "#FF9900")
            reply = work()
            self.gui.set_status("SPEAKING", "#FF00FF")
            voice.speak(reply, force=True)
            self.gui.set_status("IDLE", "#00FFFF")
        threading.Thread(target=background, name="openjarvis", daemon=True).start()

    @staticmethod
    def _save_openjarvis_answer(request: str, text: str):
        try:
            path = app_config.user_data_path("openjarvis/last_answer.md")
            path.write_text(f"# {request}\n\n{text}\n", encoding="utf-8")
        except OSError:
            pass

    @staticmethod
    def _speakable_summary(text: str, limit: int = 450) -> str:
        """A long report becomes a few spoken sentences (the full text stays in the panel)."""
        plain = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
        plain = re.sub(r"[#*_>`|]+", " ", plain)
        plain = re.sub(r"\[(.*?)\]\([^)]*\)", r"\1", plain)
        plain = re.sub(r"https?://\S+", "", plain)
        plain = " ".join(plain.split())
        if len(plain) <= limit:
            return plain
        llm = get_llm() if get_llm else None
        if llm and llm.is_available:
            try:
                summary = llm.generate(
                    prompt="Summarise this result in at most 3 short spoken sentences, using only what it says:\n\n"
                           + plain[:6000],
                    system_prompt="You turn reports into brief spoken summaries for a voice assistant. No markdown.",
                    temperature=0.2, max_tokens=180,
                ).strip()
                if summary:
                    return summary + " The full answer is in Aven's panel."
            except Exception as e:
                logger.warning(f"OpenJarvis summary failed: {e}")
        sentences = re.split(r"(?<=[.!?])\s+", plain)
        return " ".join(sentences[:3])[:limit] + " The full answer is in Aven's panel."

    # ── Message Handler ──────────────────────────────────────

    def _handle_message(self, intent: Intent):
        contact   = intent.contact.strip()
        platform  = intent.platform.strip()
        body      = intent.message_body.strip()

        if not contact:
            self.voice.speak("Who should I message, Boss?")
            return

        # Resolve handle
        handle = self._resolve_handle(contact, platform)
        if not handle and not platform:
            plat, handle = self.contacts.get_preferred(contact)
            platform = plat or "whatsapp"

        if not handle:
            # Use contact name directly (may be a display name in the app)
            handle = contact

        # If platform still unknown, pick preferred
        if not platform:
            plat, h = self.contacts.get_preferred(contact)
            platform = plat or "whatsapp"
            if h:
                handle = h

        # If message body empty, ask
        if not body:
            self.voice.speak_sync(f"What should I say to {contact} on {platform}, Boss?")
            body = self._listen_confirm(timeout=12)
            if not body:
                self.voice.speak("I didn't hear anything, Boss. Message cancelled.")
                return

        # Confirm before sending
        self.voice.speak_sync(
            f"Sending '{body}' to {contact} on {platform}. Shall I send it, Boss?"
        )
        confirmed = self._listen_confirm()
        if not ConfirmHelper.is_yes(confirmed):
            self.voice.speak("Message cancelled, Boss.")
            return

        self.gui.set_status("SENDING", "#FF00FF")
        success = SmartMessenger.send(platform, handle, body)
        if success:
            self.voice.speak(f"Done, Boss. Message sent to {contact} on {platform}.")
        else:
            self.voice.speak(f"Something went wrong, Boss. Couldn't send the message.")
        self.gui.set_status("IDLE", "#00FFFF")

    def _resolve_handle(self, contact: str, platform: str) -> Optional[str]:
        """Get the right handle for a platform from contacts."""
        if not platform:
            return None
        if platform == "whatsapp":
            return self.contacts.get_phone(contact)
        if platform == "telegram":
            return self.contacts.get_telegram(contact)
        if platform == "discord":
            return self.contacts.get_discord(contact)
        if platform in ("imessage", "sms"):
            return self.contacts.get_phone(contact)
        return None

    # ── Reply Handler ─────────────────────────────────────────

    def _handle_reply(self, intent: Intent):
        if not self.msg_ctx.is_valid():
            self.voice.speak("No recent message to reply to, Boss.")
            return

        snap = self.msg_ctx.snapshot
        platform = snap["platform"]
        sender   = snap["sender"]

        body = intent.message_body.strip()
        if not body:
            self.voice.speak_sync(f"What should I say to {sender}, Boss?")
            body = self._listen_confirm(timeout=12)
            if not body:
                self.voice.speak("I didn't catch that, Boss. Reply cancelled.")
                return

        self.voice.speak_sync(f"Sending '{body}' to {sender} on {platform}. Confirm?")
        if not ConfirmHelper.is_yes(self._listen_confirm()):
            self.voice.speak("Cancelled, Boss.")
            return

        # Resolve handle from context
        handle = self._resolve_handle(sender, platform) or sender
        success = SmartMessenger.send(platform, handle, body)
        if success:
            self.voice.speak("Reply sent, Boss.")
            self.msg_ctx.clear()
        else:
            self.voice.speak("Couldn't send the reply, Boss.")

    # ── Screen Handler ────────────────────────────────────────

    def _handle_screen(self, intent: Intent):
        self.gui.set_status("SEEING", "#FF88FF")
        self.voice.speak("Let me take a look, Boss.")
        prompt = intent.query if intent.query else None
        result = self.screen.analyze(prompt)
        self.gui.log_message(result, "JARVIS")
        self.voice.speak(result)
        self.gui.set_status("IDLE", "#00FFFF")

    # ── Open Handler ──────────────────────────────────────────

    def _handle_open(self, intent: Intent):
        raw_target = (intent.app_name or intent.query or "").strip().lower()
        target = re.sub(r'^(?:open|launch|start|go\s+to|bring\s+up|fire\s+up)\s+(?:up\s+)?', '', raw_target).strip()
        if not target:
            # "open this app" / "open it" → the last app opened in this session
            target = getattr(self, "_last_app", "").lower()
            if not target:
                self.voice.speak("Which app should I open, Boss?")
                return

        # 1. Websites & URLs
        url_map = {
            "youtube":     ("YouTube", "https://youtube.com"),
            "instagram":   ("Instagram", "https://instagram.com"),
            "facebook":    ("Facebook", "https://facebook.com"),
            "google":      ("Google", "https://google.com"),
            "github":      ("GitHub", "https://github.com"),
            "gmail":       ("Gmail", "https://mail.google.com"),
            "chatgpt":     ("ChatGPT", "https://chatgpt.com"),
            "reddit":      ("Reddit", "https://reddit.com"),
            "twitter":     ("X", "https://x.com"),
            "x":           ("X", "https://x.com"),
            "linkedin":    ("LinkedIn", "https://linkedin.com"),
            "netflix":     ("Netflix", "https://netflix.com"),
            "label studio": ("Label Studio", Config.URLS.get("label_studio", "https://ls.jscaptcha.com")),
            "desh":        ("Desh", Config.URLS.get("desh", "https://dash.jscaptcha.com")),
        }

        for key, (label, url) in url_map.items():
            if target == key or target == f"{key}.com" or (len(key) > 2 and re.search(rf'\b{re.escape(key)}\b', target)):
                if key in ("youtube", "facebook", "google"):
                    self._last_site = {"name": key, "time": time.time()}
                self.voice.speak(f"Opening {label}, Boss.")
                self.gui.log_message(f"🌐 Opening {label} ({url})", "JARVIS")
                self.sys.open_url(url)
                return

        # Direct web URL or domain
        if any(target.endswith(ext) for ext in (".com", ".org", ".net", ".io", ".dev", ".ai", ".app")) or target.startswith(("http://", "https://")):
            url = target if target.startswith(("http://", "https://")) else f"https://{target}"
            self.voice.speak(f"Opening {target}, Boss.")
            self.sys.open_url(url)
            return

        # 2. Known desktop applications & aliases
        app_aliases = {
            "vs code": "Visual Studio Code",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "visual studio code": "Visual Studio Code",
            "chrome": "Google Chrome",
            "google chrome": "Google Chrome",
            "web browser": "Google Chrome",
            "browser": "Google Chrome",
            "safari": "Safari",
            "terminal": "Terminal",
            "iterm": "iTerm",
            "iterm2": "iTerm",
            "finder": "Finder",
            "files": "Finder",
            "my files": "Finder",
            "discord": "Discord",
            "telegram": "Telegram",
            "whatsapp": "WhatsApp",
            "spotify": "Spotify",
            "music": "Music",
            "apple music": "Music",
            "calculator": "Calculator",
            "notes": "Notes",
            "apple notes": "Notes",
            "settings": "System Settings",
            "system settings": "System Settings",
            "system preferences": "System Settings",
            "calendar": "Calendar",
            "messages": "Messages",
            "imessage": "Messages",
            "mail": "Mail",
            "photos": "Photos",
            "maps": "Maps",
            "reminders": "Reminders",
            "slack": "Slack",
            "vlc": "VLC",
            "obs": "OBS",
            "antigravity": "Antigravity IDE",
            "antigravity ide": "Antigravity IDE",
            "brave": "Brave Browser",
            "firefox": "Firefox",
            "capcut": "CapCut",
            "docker": "Docker",
            "postman": "Postman",
            "figma": "Figma",
            "notion": "Notion",
            "zoom": "zoom.us",
            "xcode": "Xcode",
            "sublime": "Sublime Text",
            "activity monitor": "Activity Monitor",
            "task manager": "Activity Monitor",
            "disk utility": "Disk Utility",
            "app store": "App Store",
            "calc": "Calculator",
        }

        target_compact = re.sub(r'[\s\-_]+', '', target)
        matched_app = None
        for alias, app_name in app_aliases.items():
            alias_compact = re.sub(r'[\s\-_]+', '', alias)
            if target == alias or target_compact == alias_compact or alias in target:
                matched_app = app_name
                break

        app_to_open = matched_app or target

        # Launch via SystemControl
        self.gui.log_message(f"🚀 Opening {app_to_open}", "JARVIS")
        success = self.sys.open_app(app_to_open)
        if success:
            self._last_app = app_to_open
            self.voice.speak(f"Opening {app_to_open}, Boss.")
        else:
            # Not on this Mac: say so plainly, and open a search to download it
            self.gui.log_message(f"⚠️ {app_to_open} isn't installed on this Mac", "SYS")
            self.voice.speak(f"{app_to_open} isn't installed on this Mac, Boss. I've opened a search so you can download it.")
            webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(app_to_open + ' download mac')}")

    def _handle_quit_app(self, intent: Intent):
        target = intent.app_name or intent.query or ""
        if not target:
            self.voice.speak("Which application should I quit, Boss?")
            return
        self.gui.log_message(f"🛑 Quitting {target}", "JARVIS")
        success = self.sys.quit_app(target)
        if success:
            self.voice.chime()  # instant confirmation, so the next command can be spoken right away
        else:
            self.voice.speak(f"{target} isn't open, Boss.")

    def _handle_close_window(self, intent: Intent):
        target = (intent.app_name or "").strip()
        label = f"{target} window" if target else "active window"
        self.gui.log_message(f"❌ Closing {label} (Cmd+W)", "JARVIS")
        success = self.sys.close_window(target)
        if success:
            self.voice.speak(f"Closed {label}, Boss.")
        else:
            self.voice.speak("Couldn't close the window, Boss.")

    # ── Music Handler ─────────────────────────────────────────

    def _handle_music(self, intent: Intent):
        query = intent.query.strip() or "top hits"
        self.voice.speak(f"Playing {query}, Boss.")
        self.music.play(query)

    # ── System Handlers ───────────────────────────────────────

    def _handle_water_done(self):
        if self.proactive:
            self.proactive.note_water_drunk()
        self.voice.speak(
            f"Great, Boss. Hydration logged. I'll remind you again in {Config.WATER_REMINDER_MINUTES} minutes."
        )

    def _handle_sleep(self):
        self.voice.speak_sync("Sleeping now, Boss. Goodnight.")
        time.sleep(0.3)
        self.sys.sleep_system()

    def _handle_quit(self):
        # Quit right away: a confirmation question + spoken goodbye made this take 5-15s
        logger.info("Shutdown by voice")
        real_voice = getattr(self.voice, "_real", self.voice)
        if hasattr(real_voice, "stop_all_audio"):
            real_voice.stop_all_audio()
        self.voice.chime()
        time.sleep(0.2)
        self.gui._on_close()

    # ── AI Chat ───────────────────────────────────────────────

    def _handle_chat(self, raw: str, intent: Intent):
        self.gui.set_status("THINKING", "#FFFF00")
        # Inject screen context if Boss seems to be asking about what they're working on
        inject_screen = any(w in raw.lower() for w in (
            "screen", "working on", "doing", "see", "look", "this", "here", "help me with"
        ))
        response = self.ai.generate(intent.query or raw, inject_screen=inject_screen)
        self.gui.log_message(response, "JARVIS")
        self.gui.set_status("SPEAKING", "#FF00FF")
        self.voice.speak(response)
        self.gui.set_status("IDLE", "#00FFFF")

    # ══════════════════════════════════════════════════════════
    #           v5.0 HANDLERS — Computer Use / Shell / Files / Web / Tasks
    # ══════════════════════════════════════════════════════════

    # ── Computer Use (Fast Local DOM/AX + Vision Loop) ────────

    def _handle_computer_use(self, intent: Intent):
        if not self.cua:
            self.voice.speak("Computer use agent isn't available, Boss.")
            return

        goal = (intent.query or intent.raw).strip()
        if not goal:
            self.voice.speak("What should I do on screen, Boss?")
            return

        self.gui.set_status("COMPUTER USE", "#FF6600")
        self.gui.log_message(f"🖥️ CUA: {goal}", "SYS")

        # 1. Try instant local execution (<0.1s) before spawning a Vision LLM loop
        if hasattr(self.cua, "_try_fast_local_action"):
            fast_res = self.cua._try_fast_local_action(goal)
            if fast_res is not None and fast_res.success:
                msg = f"Done, Boss. {fast_res.description}"
                self.gui.log_message(msg, "JARVIS")
                self.voice.speak(msg)
                self.gui.set_status("IDLE", "#00FFFF")
                return

        self.voice.speak(f"On it, Boss. {goal}")

        def on_step(step, desc):
            self.gui.log_message(f"  Step {step}: {desc}", "SYS")
            self.gui.set_status(f"CUA STEP {step}", "#FF6600")

        def run_cua():
            result = self.cua.execute_task(goal, on_step=on_step)
            if result.success:
                msg = f"Done, Boss. {result.description}"
            else:
                msg = f"Couldn't finish that, Boss. {result.description}"
            self.gui.log_message(msg, "JARVIS")
            self.voice.speak(msg)
            self.gui.set_status("IDLE", "#00FFFF")

        threading.Thread(target=run_cua, daemon=True).start()

    # ── Shell Command Executor ────────────────────────────────

    def _handle_shell(self, intent: Intent):
        if not self.shell:
            self.voice.speak("Shell executor isn't available, Boss.")
            return

        cmd = intent.query.strip()
        if not cmd:
            self.voice.speak("What command should I run, Boss?")
            return

        # Check if it's natural language or a direct command
        parsed = self.shell.parse_natural_command(cmd)
        if parsed:
            cmd = parsed

        # Safety check — only block for truly dangerous (red) commands
        if CommandSafety:
            risk = CommandSafety.classify(cmd)
            if risk == "red":
                self.gui.log_message(f"⚠️ DANGEROUS: {cmd}", "SYS")
                if not self._ask_confirm(f"Boss, this is a high-risk command: {cmd}. Are you sure?"):
                    self.voice.speak("Command cancelled, Boss.")
                    return

        self.gui.set_status("RUNNING CMD", "#FF9900")
        self.gui.log_message(f"$ {cmd}", "USER")

        result = self.shell.execute(cmd)
        summary = self.shell.summarize_output(result)

        self.gui.log_message(f"→ {summary}", "JARVIS")
        self.voice.speak(summary)
        self.gui.set_status("IDLE", "#00FFFF")

    # ── File Operations ───────────────────────────────────────

    def _handle_file_op(self, intent: Intent):
        if not self.files:
            self.voice.speak("File manager isn't available, Boss.")
            return

        sub = intent.sub_action.lower().strip()
        path = intent.file_path.strip()
        content = intent.file_content.strip()
        query = intent.query.strip()

        if not path and query and hasattr(self.files, "normalize_spoken_filename"):
            path = self.files.normalize_spoken_filename(query)

        if sub == "create":
            if not path:
                self.voice.speak("What should I name the file, Boss?")
                return
            if content or not query or query == path:
                result = self.files.create_file(path, content)
            else:
                result = self.files.generate_content(query, path)
            msg = self.files.summarize_for_voice(result)
            self.gui.log_message(msg, "JARVIS")
            self.voice.speak(msg)

        elif sub == "read":
            target = path or query
            if not target:
                self.voice.speak("Which file should I read, Boss?")
                return
            result = self.files.read_file(target)
            summary = self.files.summarize_for_voice(result)
            self.gui.log_message(summary, "JARVIS")
            self.voice.speak(summary)

        elif sub == "delete":
            target = path or query
            if not target:
                self.voice.speak("Which file should I delete, Boss?")
                return
            if self._ask_confirm(f"Delete {target}, Boss? This can't be undone."):
                result = self.files.delete_file(target)
                self.voice.speak(self.files.summarize_for_voice(result))
            else:
                self.voice.speak("Delete cancelled, Boss.")

        elif sub == "list":
            target = path or query or "."
            result = self.files.list_dir(target)
            self.gui.log_message(result.content if result.content else result.message, "JARVIS")
            self.voice.speak(result.message)

        elif sub == "search":
            pattern = query or path
            if not pattern:
                self.voice.speak("What should I search for, Boss?")
                return
            result = self.files.search_files(pattern)
            self.gui.log_message(result.content if result.content else result.message, "JARVIS")
            self.voice.speak(result.message)

        elif sub == "info":
            target = path or query
            if target:
                result = self.files.file_info(target)
                self.gui.log_message(result.message, "JARVIS")
                self.voice.speak(result.message)

        elif sub in ("move", "copy"):
            source, destination = path, query
            if not source or not destination or source == destination:
                self.voice.speak(f"Tell me what to {sub} and where, Boss. For example, {sub} file notes.txt to documents.")
            else:
                dest_resolved = self.files._resolve_path(destination)
                if os.path.isdir(dest_resolved):       # "to documents" means into that folder
                    destination = os.path.join(dest_resolved, os.path.basename(self.files._resolve_path(source)))
                result = self.files.move_file(source, destination) if sub == "move" else self.files.copy_file(source, destination)
                msg = self.files.summarize_for_voice(result)
                self.gui.log_message(msg, "JARVIS")
                self.voice.speak(msg)

        else:
            # Try to figure it out from query
            self.voice.speak(f"What file operation, Boss? I can create, read, delete, list, or search files.")

        self.gui.set_status("IDLE", "#00FFFF")

    # ── Web Browsing ──────────────────────────────────────────

    def _handle_web_browse(self, intent: Intent):
        if not self.web:
            self.voice.speak("Web agent isn't available, Boss.")
            return

        sub = intent.sub_action.lower().strip()
        target = intent.query.strip() or intent.app_name.strip()

        if sub == "navigate" or (not sub and target):
            success = self.web.open_site(target)
            if success:
                self.voice.speak(f"Opening {target}, Boss.")
            else:
                self.voice.speak(f"Couldn't open {target}, Boss.")

        elif sub == "back":
            self.web.go_back()
            self.voice.speak("Going back, Boss.")

        elif sub == "forward":
            self.web.go_forward()
            self.voice.speak("Going forward, Boss.")

        elif sub == "refresh":
            self.web.refresh()
            self.voice.speak("Refreshing, Boss.")

        elif sub == "new_tab":
            self.web.new_tab(target)
            self.voice.speak("New tab opened, Boss.")

        elif sub == "close_tab":
            self.web.close_tab()
            self.voice.speak("Tab closed, Boss.")

        elif sub == "summarize":
            self.gui.set_status("READING PAGE", "#9900FF")
            self.voice.speak("Let me read this page, Boss.")
            summary = self.web.summarize_page()
            self.gui.log_message(summary, "JARVIS")
            self.voice.speak(summary)

        else:
            # Try parsing from query
            action = self.web.parse_web_command(target or intent.raw)
            if action:
                result = self.web.execute_action(action)
                self.voice.speak(result)
            else:
                self.voice.speak("What should I do in the browser, Boss?")

        self.gui.set_status("IDLE", "#00FFFF")

    def _handle_web_search(self, intent: Intent):
        query = (intent.query or "").strip()
        if not query:
            self.voice.speak("What should I search for in the browser, Boss?")
            return
        if query.lower().startswith("site:youtube.com "):
            intent.query = query[len("site:youtube.com "):].strip()
            self._handle_youtube_search(intent)
            return

        # Context-aware search: if user just opened YouTube or Facebook within 90s and said
        # "search <query>" without specifying "browser"/"google", search on that active site!
        last_site = getattr(self, "_last_site", {"name": "", "time": 0.0})
        if intent.platform == "generic" and (time.time() - last_site.get("time", 0.0)) < 90.0:
            if last_site.get("name") == "youtube":
                self._handle_youtube_search(intent)
                return
            elif last_site.get("name") == "facebook":
                self._handle_facebook_search(intent)
                return

        self._last_site = {"name": "google", "time": time.time()}
        self.gui.log_message(f"🔍 Browser Search: {query}", "JARVIS")
        self.sys.search_browser(query)
        self.voice.speak(f"Searching browser for {query}, Boss.")
        self.gui.set_status("IDLE", "#00FFFF")

    def _handle_youtube_search(self, intent: Intent):
        query = (intent.query or "").strip()
        if not query:
            self.voice.speak("What should I search for on YouTube, Boss?")
            return

        self._last_site = {"name": "youtube", "time": time.time()}
        self.gui.log_message(f"🎬 YouTube Search: {query}", "JARVIS")
        self.sys.search_youtube(query)
        self.voice.speak(f"Searching YouTube for {query}, Boss.")
        self.gui.set_status("IDLE", "#00FFFF")

    def _handle_facebook_search(self, intent: Intent):
        query = (intent.query or "").strip()
        if not query:
            self.voice.speak("What should I search for on Facebook, Boss?")
            return

        self._last_site = {"name": "facebook", "time": time.time()}
        self.gui.log_message(f"📘 Facebook Search: {query}", "JARVIS")
        self.sys.search_facebook(query)
        self.voice.speak(f"Searching Facebook for {query}, Boss.")
        self.gui.set_status("IDLE", "#00FFFF")

    # ── Reminders & Scheduling ────────────────────────────────

    def _handle_reminder(self, intent: Intent):
        if not self.scheduler:
            self.voice.speak("Task scheduler isn't available, Boss.")
            return

        message = intent.message_body.strip() or intent.query.strip()
        if not message:
            self.voice.speak("What should I remind you about, Boss?")
            return

        now = datetime.now()
        target, clean_msg = _reminder_when(message, now)
        clean_msg = clean_msg or "your reminder"
        seconds = max((target - now).total_seconds(), 5)
        self.scheduler.create_reminder(clean_msg, minutes=seconds / 60)

        if seconds < 90:
            when = f"in {int(round(seconds))} seconds"
        elif seconds < 3600 and target.second:
            when = f"in {int(round(seconds / 60))} minutes"
        else:
            day = "" if target.date() == now.date() else (" tomorrow" if (target.date() - now.date()).days == 1 else target.strftime(" on %A"))
            when = f"at {target.strftime('%I:%M %p').lstrip('0')}{day}"
        self.voice.speak(f"Got it, Boss. I'll remind you {when}: {clean_msg}.")
        self.gui.log_message(f"⏰ Reminder set: {clean_msg} — {when}", "SYS")

    def _handle_schedule(self, intent: Intent):
        if not self.scheduler:
            self.voice.speak("Task scheduler isn't available, Boss.")
            return

        query = intent.query.strip()
        if not query:
            self.voice.speak("What should I schedule, Boss?")
            return

        # Try to extract interval
        interval = 60  # default: hourly
        if "every morning" in query or "every day" in query or "daily" in query:
            cron = "0 9 * * *"  # 9 AM daily
            task = self.scheduler.create_recurring(
                name=query, action_type="reminder",
                action_data={"message": query}, cron=cron
            )
            self.voice.speak(f"Scheduled daily at 9 AM, Boss: {query}")
        elif "every hour" in query or "hourly" in query:
            task = self.scheduler.create_recurring(
                name=query, action_type="reminder",
                action_data={"message": query}, interval_minutes=60
            )
            self.voice.speak(f"Scheduled every hour, Boss: {query}")
        else:
            min_match = re.search(r'every\s+(\d+)\s*(?:minute|min)', query, re.IGNORECASE)
            if min_match:
                mins = int(min_match.group(1))
                task = self.scheduler.create_recurring(
                    name=query, action_type="reminder",
                    action_data={"message": query}, interval_minutes=mins
                )
                self.voice.speak(f"Scheduled every {mins} minutes, Boss.")
            else:
                task = self.scheduler.create_recurring(
                    name=query, action_type="reminder",
                    action_data={"message": query}, interval_minutes=60
                )
                self.voice.speak(f"Scheduled hourly, Boss: {query}")

        self.gui.log_message(f"📅 Scheduled: {query}", "SYS")

    def _handle_cancel_task(self, intent: Intent):
        if not self.scheduler:
            self.voice.speak("Task scheduler isn't available, Boss.")
            return

        query = intent.query.strip()
        if self.scheduler.cancel_task(query):
            self.voice.speak(f"Task cancelled, Boss.")
        else:
            self.voice.speak("Couldn't find that task, Boss.")

    def _handle_list_tasks(self):
        if not self.scheduler:
            self.voice.speak("Task scheduler isn't available, Boss.")
            return

        tasks = self.scheduler.list_tasks()
        if not tasks:
            self.voice.speak("No scheduled tasks right now, Boss.")
            return

        count = len(tasks)
        self.voice.speak(f"You have {count} scheduled task{'s' if count != 1 else ''}, Boss.")
        for t in tasks[:5]:  # Read first 5
            status = "active" if t["enabled"] else "paused"
            self.gui.log_message(f"  📋 {t['name']} ({t['interval']}, {status}, next: {t['next_run']})", "SYS")


# ══════════════════════════════════════════════════════════════
#                   JARVIS CORE
# ══════════════════════════════════════════════════════════════

class Jarvis:
    def __init__(self, gui=None):
        logger.info("=" * 70)
        logger.info("Aven — Voice Assistant Engine — Starting")
        logger.info("=" * 70)

        # ── GUI: injected Aven UI, else Menu Bar, else tkinter fallback ─────
        if gui is not None:
            self.gui = gui
            self._use_menubar = True
            logger.info("✨ Using Aven UI")
        elif JarvisMenuBar and RUMPS_AVAILABLE:
            self.gui = JarvisMenuBar()
            self._use_menubar = True
            logger.info("🍎 Using macOS menu bar mode")
        else:
            self.gui = JarvisGUI()
            self._use_menubar = False
            logger.info("🖼️  Using tkinter GUI (rumps not available)")

        self.contacts      = ContactManager()
        self.memory        = ConversationMemory()
        self.screen_reader = ScreenReader(Config.GEMINI_API_KEY)
        self.intent_parser = IntentParser(Config.GEMINI_API_KEY)
        self.ai            = AIEngine(self.memory, self.screen_reader)
        self.voice         = VoiceEngine()
        self.msg_ctx       = MessageContext()
        self.last_activity = time.time()
        self._mic_on       = True

        self.monitor   = MessageMonitor(self.msg_ctx, self.voice)
        self.proactive = ProactiveAssistant(
            self.voice,
            get_last_activity=lambda: self.last_activity,
            is_mic_on=lambda: self._mic_on,
            is_busy=self._in_conversation,
        )

        # ── v5.0 Agents ──────────────────────────────────────
        self.computer_use  = None
        self.shell_exec    = None
        self.file_mgr      = None
        self.web_agent     = None
        self.scheduler     = None

        if ComputerUseAgent:
            try:
                self.computer_use = ComputerUseAgent(Config.GEMINI_API_KEY, Config.VISION_MODEL)
                logger.info("🖥️  Computer Use Agent: ONLINE")
            except Exception as e:
                logger.warning(f"Computer Use Agent disabled: {e}")

        if ShellExecutor:
            try:
                self.shell_exec = ShellExecutor(Config.GEMINI_API_KEY)
                logger.info("🔧 Shell Executor: ONLINE")
            except Exception as e:
                logger.warning(f"Shell Executor disabled: {e}")

        if FileManager:
            try:
                self.file_mgr = FileManager(Config.GEMINI_API_KEY)
                logger.info("📁 File Manager: ONLINE")
            except Exception as e:
                logger.warning(f"File Manager disabled: {e}")

        if WebAgent:
            try:
                self.web_agent = WebAgent(Config.GEMINI_API_KEY, self.computer_use)
                logger.info("🌐 Web Agent: ONLINE")
            except Exception as e:
                logger.warning(f"Web Agent disabled: {e}")

        if TaskStore and HeartbeatScheduler:
            try:
                task_store = TaskStore(str(app_config.user_data_path("tasks.json")))
                self.scheduler = HeartbeatScheduler(task_store)
                self.scheduler.register_handler("reminder", self._on_reminder)
                logger.info("⏰ Heartbeat Scheduler: ONLINE")
            except Exception as e:
                logger.warning(f"Scheduler disabled: {e}")

        # ── Command Processor (with all agents) ──────────────
        self.processor = CommandProcessor(
            self.contacts, self.ai, self.voice, self.gui, self.msg_ctx,
            self.screen_reader, self.intent_parser,
            message_monitor=self.monitor,
            proactive=self.proactive,
            computer_use=self.computer_use,
            shell_executor=self.shell_exec,
            file_manager=self.file_mgr,
            web_agent=self.web_agent,
            scheduler=self.scheduler,
        )

        # ── Agentic engine: think → use a tool → look at the result → repeat ──
        self.agent = None
        self.heartbeat = None
        if AgentLoop and build_tools and get_llm:
            try:
                self.agent = AgentLoop(
                    get_llm(), build_tools(self.processor),
                    profile=lambda: self.processor.daily.memory.summary(),
                    on_event=self._on_agent_event,
                )
                self.processor.agent = self.agent
                self.processor.agent_async = True
                self.heartbeat = Heartbeat(self.agent, speak=self._speak_proactive, is_quiet=self.monitor.is_dnd)
                self.processor.heartbeat = self.heartbeat
                logger.info(f"🤖 Agent engine: ONLINE ({len(self.agent.tools)} tools, "
                            f"{len(agent_skills.load())} skills, brain {'ready' if self.agent.available else 'not set up'})")
            except Exception as e:
                logger.warning(f"Agent engine disabled: {e}", exc_info=True)
        if self.scheduler:
            self.scheduler.register_handler("command", self._on_scheduled_command)

        self.main_queue   = queue.Queue()
        self.active_mode  = False
        self.active_since = 0.0
        self._pending_text = ""     # first half of a command split by a pause
        self._pending_time = 0.0

        # ── Menu bar callbacks ────────────────────────────────
        if self._use_menubar:
            self.gui.set_mic_callback(self._on_mic_toggle)
            self.gui.set_quit_callback(self._on_quit_from_menu)
            if hasattr(self.gui, "set_mute_calls_callback"):
                self.gui.set_mute_calls_callback(self._on_mute_calls_from_menu)
            if hasattr(self.gui, "set_screenshot_callback"):
                self.gui.set_screenshot_callback(self._on_screenshot_from_menu)
            if hasattr(self.gui, "set_dnd_callback"):
                self.gui.set_dnd_callback(self._on_dnd_from_menu)

            # Update all live agents in status bar menu
            agent_roster = [
                ("computer_use", self.computer_use is not None),
                ("shell", self.shell_exec is not None),
                ("files", self.file_mgr is not None),
                ("web", self.web_agent is not None),
                ("scheduler", self.scheduler is not None),
                ("discord", DiscordAndCallAgent is not None),
                ("screen_reader", self.screen_reader is not None),
                ("ai", self.ai is not None),
                ("voice", self.voice is not None),
                ("monitor", self.monitor is not None),
            ]
            for name, online in agent_roster:
                self.gui.set_agent_status(name, online)

        agents_online = sum(1 for a in [self.computer_use, self.shell_exec,
                                         self.file_mgr, self.web_agent, self.scheduler,
                                         DiscordAndCallAgent, self.screen_reader, self.ai, self.voice] if a)
        self.gui.log_message(f"Aven online — {agents_online} agents active", "JARVIS")
        llm = get_llm() if get_llm else None
        if llm is not None and hasattr(llm, "on_status"):
            llm.on_status = lambda msg: self.gui.log_message(msg, "SYS")
        logger.info(f"✅ Initialization complete — {agents_online} agents online")

    # ── Menu Bar & Mic Callbacks ──────────────────────────────

    def _on_mic_toggle(self, mic_on: bool):
        """Called when mic is toggled from menu bar or voice command."""
        self._mic_on = mic_on
        self.voice.set_mic_muted(not mic_on)
        self.proactive.on_mic_toggle(mic_on)
        if hasattr(self.gui, "set_mic_state"):
            self.gui.set_mic_state(mic_on)
        if mic_on:
            self.voice.speak("Microphone on, Boss.")
            self.gui.set_status("IDLE")
        else:
            self.voice.speak("Microphone off, Boss.")
            self.gui.set_status("MIC OFF")
        logger.info(f"🎤 Mic toggle: {'ON' if mic_on else 'OFF'}")

    def _on_mute_calls_from_menu(self):
        """Called when user clicks Mute Active Calls in menu bar."""
        if not DiscordAndCallAgent:
            self.gui.log_message("Call agent not available", "SYS")
            return
        try:
            muted = DiscordAndCallAgent.auto_mute_all_active_calls()
            if muted:
                msg = f"Muted {', '.join(muted)} mic"
                self.voice.speak(msg)
                self.gui.log_message(f"🔇 {msg}", "JARVIS")
            else:
                self.voice.speak("No active call mic to mute, Boss.")
                self.gui.log_message("No active call mic to mute", "SYS")
        except Exception as e:
            logger.error(f"Mute calls from menu error: {e}")

    def _on_screenshot_from_menu(self):
        """Called when user clicks Take Screenshot in menu bar."""
        try:
            path = self.processor.sys.take_screenshot()
            if path:
                self.gui.log_message(f"📸 Screenshot saved: {os.path.basename(path)}", "JARVIS")
                self.voice.speak("Screenshot captured and saved to Desktop, Boss.")
            else:
                self.gui.log_message("Screenshot failed", "SYS")
        except Exception as e:
            logger.error(f"Screenshot from menu error: {e}")

    def _on_dnd_from_menu(self, minutes: int = 5):
        """Called when user toggles Do Not Disturb in menu bar."""
        if self.monitor:
            self.monitor.set_dnd(minutes)
            self.gui.log_message(f"🔕 Do Not Disturb enabled for {minutes}m", "JARVIS")
            self.voice.speak(f"Quiet mode enabled for {minutes} minutes, Boss.")
        else:
            self.gui.log_message("Message monitor not active", "SYS")

    # Heard over Aven's own voice. Words Aven is saying itself don't count, so its sentence
    # "say stop to cancel it" can never stop it.
    _STOP_WORDS = frozenset(["stop", "cancel", "enough", "quiet", "shush", "hush", "silence", "shut",
                             # "stop" as Whisper writes it when Aven's voice is mixed in (seen in logs)
                             "stoss", "stob", "stopp", "stup", "staap", "stap", "istop", "estop", "stops"])
    _QUIT_WORDS = frozenset(["quit", "exit"])
    _INTERRUPT_FILLER = frozenset(["hey", "ok", "okay", "please", "aven", "the", "app", "it", "that", "now",
                                   "talking", "be", "up", "down", "never", "mind"])

    def _on_interrupt(self, text: str, spoken: str = ""):
        """Something said while Aven was talking: "stop" cuts it off, "quit" quits at once."""
        if not self._mic_on:
            return
        norm = lambda t: re.sub(r"[^a-z ]+", " ", (t or "").lower()).split()
        own = set(norm(spoken))
        words = norm(text)
        said = [w for w in words if w not in own]          # the echo of Aven's sentence removed
        if not said:
            return
        if any(w in self._QUIT_WORDS for w in said) and set(said) <= self._QUIT_WORDS | self._INTERRUPT_FILLER:
            logger.info(f"🛑 Heard '{text}' while speaking — quitting")
            self.voice.stop_all_audio()
            self.processor._handle_quit()
        elif any(w in self._STOP_WORDS for w in said) or " ".join(said) in ("never mind", "nevermind"):
            logger.info(f"🛑 Heard '{text}' while speaking — stopping")
            self.processor._stop_everything()

    def _on_quit_from_menu(self):
        """Called when Quit is clicked in menu bar — quits at once (no spoken goodbye)."""
        logger.info("Shutdown from menu bar")
        self.voice.stop_all_audio()   # the sound player is its own process: it would keep talking after Aven
        llm = get_llm() if get_llm else None
        if llm is not None and hasattr(llm, "shutdown"):
            llm.shutdown()  # never leave the offline brain running after Aven quits

    def _on_agent_event(self, kind: str, text: str):
        """The agent is using a tool: show it in the panel and the logs."""
        self.gui.set_status("WORKING", "#FF9900")
        self.gui.log_message(f"🛠 {text}", "SYS")

    def _speak_proactive(self, text: str):
        """Something Aven says unprompted (heartbeat, scheduled task)."""
        self.gui.log_message(text, "JARVIS")
        self.voice.speak(text, force=True)

    def _on_scheduled_command(self, data: dict):
        """A scheduled command is due: carry it out and say the result."""
        text = (data or {}).get("text", "")
        if not text:
            return
        logger.info(f"⏰ Scheduled command: {text}")
        self.gui.log_message(f"⏰ Scheduled: {text}", "SYS")

        def run():
            try:
                reply = self.processor.execute(text)
            except Exception as e:
                logger.error(f"Scheduled command failed: {e}", exc_info=True)
                reply = f"Your scheduled task, {text}, failed."
            self._speak_proactive(reply or f"I couldn't carry out your scheduled task: {text}.")
        # Off the scheduler thread, so one long task never delays other reminders
        threading.Thread(target=run, name="scheduled-command", daemon=True).start()

    # Said the moment "Hey Aven" is heard on its own (pre-rendered clips, so there's no wait)
    WAKE_ACKS = ("Yes, Boss?", "Listening, Sir.", "I'm here, Boss.", "Go ahead.")

    def _acknowledge_wake(self):
        """A short spoken "Yes, Boss?" — only from a ready clip; until then the instant chime."""
        phrase = random.choice(self.WAKE_ACKS)
        phrases = getattr(self.voice, "phrases", None)
        if phrases is not None and phrases.get(phrase):
            self.voice.play_phrase(phrase, wait=False)   # mic is gated while it plays, then opens at once
        else:
            self.voice.chime()

    def _in_conversation(self) -> bool:
        """True while Aven is listening for, working on or answering a command (reminders wait)."""
        agent = getattr(self.processor, "agent", None) if hasattr(self, "processor") else None
        if agent is not None and getattr(agent, "busy", False):
            return True
        oj = getattr(getattr(self, "processor", None), "openjarvis", None)
        if (oj is not None and oj.busy) or self._pending_text:
            return True
        return self.active_mode and self._awake()

    def _fixed_phrases(self) -> List[str]:
        """Every fixed line Aven says unprompted — rendered once so each plays instantly."""
        return [*self.WAKE_ACKS, *ProactiveAssistant.phrases(),
                "Microphone on, Boss.", "Microphone off, Boss.", self._time_greeting()]

    def _on_reminder(self, data: dict):
        """Callback when a scheduled reminder fires."""
        msg = data.get("message", "You have a reminder, Boss.")
        logger.info(f"⏰ Reminder fired: {msg}")
        self.voice.speak(f"Boss, reminder: {msg}")
        self.gui.log_message(f"⏰ {msg}", "JARVIS")

    def start(self):
        self.start_services()
        self.gui.run()

    def start_services(self):
        """Start listening and background workers without blocking (UI runs separately)."""
        logger.info("🚀 Aven starting")
        greeting = self._time_greeting()
        self.voice.speak(greeting)
        self.gui.log_message(greeting, "JARVIS")

        self.voice.warm_phrases(self._fixed_phrases())
        self.monitor.start()
        self.proactive.start()
        if self.scheduler:
            self.scheduler.start()
        if self.heartbeat:
            self.heartbeat.start()
        self.voice.start_listening(
            main_callback=self.main_queue.put,
            confirmation_callback=self.processor.on_confirmation_audio,
            interrupt_callback=self._on_interrupt,
        )

        self.gui.set_status("IDLE")
        threading.Thread(target=self._main_loop, daemon=True, name="main_loop").start()

    def activate(self):
        """Global shortcut: wake Aven without needing "Hey Aven" — and cut off whatever it is saying."""
        if self.voice.stop_all_audio():
            logger.info("🛑 Shortcut pressed while speaking — stopped")
        if not self._mic_on:
            self._on_mic_toggle(True)
        self.active_mode = True
        self.active_since = time.time()
        self.gui.set_status("LISTENING")
        self.voice.chime()

    def _main_loop(self):
        while True:
            try:
                try:
                    audio = self.main_queue.get(timeout=0.25)
                except queue.Empty:
                    # User paused after a half command and never continued → run what we have
                    if self._pending_text and (time.time() - self._pending_time) > 1.2:
                        pending, self._pending_text = self._pending_text, ""
                        self._handle_text(pending)
                    if self.active_mode and not self._awake():
                        self.gui.set_status("IDLE")     # the conversation went quiet: "Hey Aven" is needed again
                    continue

                # ── Mic off → drop audio silently ─────────────
                if not self._mic_on:
                    continue

                self.gui.set_status("PROCESSING")

                # ── Voice lock first: don't spend STT time on stranger voices ──
                if not self.voice.is_boss(audio):
                    self.gui.set_status("LISTENING" if self._awake() else "IDLE")
                    continue

                # ── Too quiet → distant voices / TV, skip before speech-to-text ──
                level = self.voice.speech_level(audio)
                self.voice.last_level = level
                # Right after the wake word even a quiet phrase is a command; later in a
                # conversation the loudness check is back, so a distant TV can't give orders
                awake = self._awake()
                listening_for_command = awake and (time.time() - self.active_since) <= Config.WAKE_ONLY_SECONDS
                if level < Config.MIN_SPEECH_LEVEL and not listening_for_command:
                    logger.info(f"🔈 Too quiet — skipped background sound (volume {level} < {Config.MIN_SPEECH_LEVEL})",
                                extra={"aven_kind": "background"})
                    self.gui.set_status("LISTENING" if awake else "IDLE")
                    continue

                text = self.voice.transcribe(audio)

                if not text:
                    self.gui.set_status("LISTENING" if self._awake() else "IDLE")
                    continue

                # ── Eye-rest count running: "stop" / "Aven, stop" mutes the numbers (no wake word needed) ──
                eyes = self.proactive.eye_rest
                if eyes is not None and eyes.counting_aloud and eye_rest.is_stop(text):
                    eyes.hush()
                    self.gui.log_message("Count muted — I'll tell you when the 20 seconds are up.", "JARVIS")
                    self.gui.set_status("LISTENING" if self._awake() else "IDLE")
                    continue

                if self.voice.should_ignore(text):
                    self.gui.set_status("LISTENING" if self._awake() else "IDLE")
                    continue

                text = self._fix_leading_wake(text)

                # ── Merge a sentence split by a natural pause ("Jarvis open ..." + "youtube") ──
                if self._pending_text and (time.time() - self._pending_time) < 5.0:
                    text = f"{self._pending_text} {text}".strip()
                self._pending_text = ""

                # ── STRICT WAKE WORD CHECK ("Jarvis" required) ──
                # Only process or buffer if "Jarvis" was spoken (or within 8s after standalone "Jarvis")
                has_wake = Config.WAKE_WORD_ENABLED and self._has_wake_word(text)
                in_followup = self._awake()
                if not has_wake and in_followup and self._is_stray_followup(text):
                    logger.info(f"🤫 Ignored (not a command): '{text}'",
                                extra={"aven_kind": "background", "aven_text": text})
                    self.gui.set_status("LISTENING")
                    continue
                if not has_wake and not in_followup:
                    if not Config.WAKE_WORD_ENABLED and self._has_wake_word(text):
                        # Said "Hey Aven" while the switch is off: show it in Logs, not as background noise
                        logger.warning(f"🔕 Heard '{text}' but “Listen for Hey Aven” is switched off — "
                                       "turn it on in Settings → General, or press ⌥ Space first",
                                       extra={"aven_kind": "heard", "aven_text": text})
                        self.gui.log_message("“Hey Aven” listening is off — turn it on in Settings, or press ⌥ Space", "SYS")
                    else:
                        logger.info(f"🤫 Ignored (no 'Hey Aven' wake word): '{text}'",
                                    extra={"aven_kind": "background", "aven_text": text})
                    self.gui.set_status("IDLE")
                    continue

                # ── AUTO-MUTE ACTIVE CALLS IMMEDIATELY WHEN "JARVIS" IS CALLED ──
                self._auto_mute_calls_if_needed(text)

                if self._is_incomplete(text):
                    self._pending_text = text
                    self._pending_time = time.time()
                    logger.info(f"⏳ Waiting for rest of command: '{text} …'")
                    self.gui.set_status("LISTENING")
                    continue

                if voice_history is not None:
                    # Settings → My voice: keep the recording and what was understood (only when switched on)
                    threading.Thread(target=voice_history.save, args=(audio, text), name="voice-history", daemon=True).start()
                self._handle_text(text)

            except Exception as e:
                logger.error(f"Main loop error: {e}", exc_info=True)
                time.sleep(0.5)

    def _auto_mute_calls_if_needed(self, text: str):
        """
        If the user is on a call in Discord, Telegram, WhatsApp, or Google Meet with their
        mic ON and calls Jarvis, immediately mute their call mic before Jarvis answers.
        """
        if not DiscordAndCallAgent:
            return
        t_low = text.lower()
        # Do not auto-mute if the user is explicitly asking to unmute
        if "unmute" in t_low or "un mute" in t_low:
            return
        now = time.time()
        if (now - getattr(self, "_last_auto_mute_ts", 0.0)) < 2.0:
            return
        self._last_auto_mute_ts = now

        def mute():
            try:
                muted_apps = DiscordAndCallAgent.auto_mute_all_active_calls()
                if muted_apps:
                    self.gui.log_message(f"🔇 Auto-muted {', '.join(muted_apps)} mic for Aven", "SYS")
            except Exception as e:
                logger.debug(f"Auto-mute on wake error: {e}")
        # In the background: looking for calls takes up to a few seconds (window captures,
        # browser scripting) and the command must not wait for it
        threading.Thread(target=mute, name="auto-mute", daemon=True).start()

    # Action verbs are only incomplete when 1-2 words ("open", "youtube search")
    _DANGLING_VERBS = {
        "open", "launch", "start", "close", "quit", "exit", "kill", "play", "search",
        "google", "find", "set", "message", "text", "send", "tell", "remind", "add",
        "turn", "switch", "go", "what", "whats", "what's", "how", "take", "run", "call",
    }
    # Prepositions/conjunctions are incomplete up to 5 words ("search on youtube for", "set a timer for")
    _DANGLING_PREPS = {
        "for", "to", "the", "a", "an", "and", "of", "on", "in", "with", "about", "my", "from",
    }

    def _is_incomplete(self, text: str) -> bool:
        words = re.sub(r'[^a-z0-9\' ]', ' ', text.lower()).split()
        words = [w for w in words if w not in (Config.WAKE_PHRASE, *Config.WAKE_PREFIXES, "please", "um", "uh")]
        if not words:
            return False
        last = words[-1]
        if last in self._DANGLING_VERBS and len(words) <= 2:
            return True
        if last in self._DANGLING_PREPS and len(words) <= 5:
            return True
        return False

    def _handle_text(self, text: str):
        """Route one complete, transcribed utterance: it needs "Hey Aven" unless Aven is already awake."""
        has_wake = Config.WAKE_WORD_ENABLED and self._has_wake_word(text)
        in_followup = self._awake()

        if not has_wake and not in_followup:
            logger.info(f"🤫 Ignored (no 'Hey Aven' wake word): '{text}'")
            self.gui.set_status("IDLE")
            return

        # Start loading the offline brain now, while the rest of the command is handled
        llm = get_llm() if get_llm else None
        if llm is not None and hasattr(llm, "prewarm"):
            llm.prewarm()

        # Ensure active call mics (Discord, Telegram, WhatsApp, Google Meet) are muted before answering
        self._auto_mute_calls_if_needed(text)

        self.gui.log_message(text, "USER")
        self.last_activity = time.time()
        cmd = self._strip_wake(text) if has_wake else text

        # If user only said the wake word ("Jarvis") → open an 8s follow-up window for the command
        if has_wake and not cmd:
            self.active_mode = True
            self.active_since = time.time()
            # A pre-rendered clip (~0.7 s) — synthesising "Yes Boss" live kept the mic deaf for
            # 1-2 s and swallowed the command
            self._acknowledge_wake()
            self.gui.set_status("LISTENING")
            return

        cmd = cmd or text
        if self._ends_conversation(cmd):
            # "that's all" / "stop listening": back to waiting for "Hey Aven"
            self.active_mode = False
            self.voice.chime()
            self.gui.set_status("IDLE")
            return

        self.gui.set_status("ACTIVE")
        self.processor.process(cmd)
        # Conversation mode: stay awake so the next command needs no "Hey Aven". The window
        # restarts when Aven finishes answering (see _awake). Sleep / lock / quit end it.
        self.active_mode = Config.CONVERSATION_MODE and self._mic_on and not self._is_farewell(cmd)
        self.active_since = time.time()
        self.gui.set_status("LISTENING" if self.active_mode else "IDLE")

    # Said on their own while Aven is awake, these end the conversation
    _END_PHRASES = frozenset([
        "thats all", "that s all", "that is all", "that will be all", "thats it", "that s it", "stop listening",
        "you can stop listening", "go idle", "im done", "i m done", "i am done", "nothing else", "no thanks",
        "no thank you", "thats all for now", "that s all for now", "thank you thats all", "ok thats all",
    ])

    def _awake(self) -> bool:
        """True while Aven listens without the wake word: just woken, or mid-conversation."""
        if not self.active_mode:
            return False
        voice = self.voice
        speaking = getattr(voice, "is_speaking", None)
        agent = getattr(getattr(self, "processor", None), "agent", None)
        if (speaking is not None and speaking.is_set()) or (agent is not None and getattr(agent, "busy", False)):
            return True                      # still answering: the window starts when it is done
        last = max(self.active_since, getattr(voice, "_last_spoken", {}).get("end", 0.0))
        window = Config.FOLLOWUP_SECONDS if Config.CONVERSATION_MODE else Config.WAKE_ONLY_SECONDS
        if time.time() - last <= window:
            return True
        self.active_mode = False
        return False

    def _rule_action(self, text: str) -> str:
        """The offline rules' reading of `text`: "chat" when it is no known command."""
        processor = getattr(self, "processor", None)
        if processor is None:
            return "chat"
        try:
            if processor._normalized(text) in processor.STOP_PHRASES:
                return "stop"
            return processor.intent_parser.rule_parse(text).action
        except Exception:
            return "chat"

    def _fix_leading_wake(self, text: str) -> str:
        """"even open safari" → "hey aven open safari".

        Speech-to-text has never seen the name Aven, so it often writes a real word instead.
        At the start of a phrase whose rest is a known command, that word was the wake word.
        """
        words = text.split()
        if len(words) < 2 or self._has_wake_word(text):
            return text
        skip = 1 if words[0].lower() in Config.WAKE_PREFIXES else 0
        if len(words) < skip + 2 or re.sub(r'[^a-z]', '', words[skip].lower()) not in Config.WAKE_SOUNDALIKES:
            return text
        rest = " ".join(words[skip + 1:])
        if self._rule_action(rest) == "chat":
            return text
        logger.info(f"👂 Took '{words[skip]}' as the wake word: '{text}'")
        return f"hey {Config.WAKE_PHRASE} {rest}"

    def _is_stray_followup(self, text: str) -> bool:
        """Mid-conversation, a lone word that is no command ("okay", "so") is noise, not a request."""
        return len(text.split()) == 1 and self._rule_action(text) == "chat"

    def _ends_conversation(self, cmd: str) -> bool:
        return " ".join(re.sub(r'[^a-z0-9 ]', ' ', cmd.lower()).split()) in self._END_PHRASES

    def _is_farewell(self, cmd: str) -> bool:
        """Commands after which Aven should not keep listening for more."""
        action = self._rule_action(cmd)
        if action in ("sleep", "lock", "quit"):
            return True
        processor = getattr(self, "processor", None)
        if action == "command" and processor is not None:
            try:
                return processor.intent_parser.rule_parse(cmd).query in ("talk.goodbye",)
            except Exception:
                return False
        return False

    @staticmethod
    def _wake_token_at(tokens: List[str], i: int) -> bool:
        """True if tokens[i] is the wake name ("aven", or a near miss right after "hey")."""
        tok = tokens[i]
        if tok == Config.WAKE_PHRASE or tok in Config.WAKE_ALTERNATIVES:
            return True
        after_prefix = i > 0 and tokens[i - 1] in Config.WAKE_PREFIXES
        return bool(fuzz and after_prefix and 3 <= len(tok) <= 6
                    and fuzz.ratio(tok, Config.WAKE_PHRASE) >= 75)

    def _has_wake_word(self, text: str) -> bool:
        tokens = re.sub(r'[^a-z0-9 ]', ' ', text.lower()).split()
        return any(self._wake_token_at(tokens, i) for i in range(len(tokens)))

    def _strip_wake(self, text: str) -> str:
        """Remove "hey aven" (name plus its greeting) wherever it appears.

        The rest keeps its wording, capitals and punctuation ("What's 15% of 80?"), which the
        command library and "type …" rely on.
        """
        raw = text.split()
        clean = [re.sub(r'[^a-z0-9]', '', tok.lower()) for tok in raw]
        drop = set()
        for i in range(len(clean)):
            if clean[i] and self._wake_token_at(clean, i):
                drop.add(i)
                if i > 0 and clean[i - 1] in Config.WAKE_PREFIXES:
                    drop.add(i - 1)
        if not drop:
            return text.strip()
        kept = " ".join(tok for i, tok in enumerate(raw) if i not in drop)
        return kept.strip(" ,.:;!-")

    @staticmethod
    def _time_greeting() -> str:
        h = datetime.now().hour
        if h < 12:  return "Good morning Boss. Systems online and ready."
        if h < 18:  return "Hey Boss, afternoon. What are we working on?"
        return "Good evening Boss. All systems running perfectly."


# ══════════════════════════════════════════════════════════════
#                         MAIN
# ══════════════════════════════════════════════════════════════

def main():
    print(f"{Fore.CYAN}{'═' * 65}")
    print(f"{Fore.CYAN}     AVEN — Voice Assistant for macOS")
    print(f"{Fore.CYAN}     Computer Use | Shell | Files | Web | Automation")
    print(f"{Fore.CYAN}     Full Voice-Controlled Computer Agent")
    print(f"{Fore.CYAN}{'═' * 65}{Style.RESET_ALL}\n")

    llm = get_llm() if get_llm else None
    if llm and llm.is_available:
        print(f"{Fore.GREEN}🧠 ACTIVE AI BACKEND: {llm.active_provider.upper()} ({llm.chat_model}){Style.RESET_ALL}\n")
    else:
        print(f"{Fore.YELLOW}💡 AI MODE: Offline Fast Local Mode (instant desktop control & speech){Style.RESET_ALL}")
        print(f"    To connect an LLM, add an API key in Aven settings (or download an offline brain)\n")

    print(f"{Fore.GREEN}🤖 AGENTS:{Style.RESET_ALL}")
    print(f"  🖥️  Computer Use  — See screen → Click/Type/Scroll (voice-controlled)")
    print(f"  🔧 Shell Executor — Run terminal commands by voice")
    print(f"  📁 File Manager   — Create/read/delete/search files")
    print(f"  🌐 Web Agent      — Browse, search, navigate web pages")
    print(f"  ⏰ Scheduler      — Reminders, recurring tasks, workflows")
    print()
    print(f"{Fore.YELLOW}📋 {app_config.user_data_path('contacts.json')} — add your contacts like this:")
    print("""  {
    "rafi": {
      "phone": "+8801XXXXXXXXX",
      "telegram": "rafi_username",
      "discord": "Rafi",
      "preferred": "whatsapp"
    }
  }""")
    print(f"{Style.RESET_ALL}")

    print(f"{Fore.CYAN}🎤 VOICE COMMANDS:{Style.RESET_ALL}")
    print(f"  'Hey Aven, click the settings button'     → Computer Use")
    print(f"  'Hey Aven, run git status'                 → Shell Executor")
    print(f"  'Hey Aven, create a file called notes.txt' → File Manager")
    print(f"  'Hey Aven, search for AI news'             → Web Search")
    print(f"  'Hey Aven, remind me in 10 min to stretch' → Scheduler")
    print(f"  'Hey Aven, open chrome and go to gmail'    → Computer Use (multi-step)")
    print()

    try:
        jarvis = Jarvis()
        jarvis.start()
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Shutting down...{Style.RESET_ALL}")
        logger.info("Shutdown by user")
    except Exception as e:
        print(f"\n{Fore.RED}FATAL: {e}{Style.RESET_ALL}")
        logger.critical(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()