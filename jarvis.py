#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║       JARVIS MAC PRO v5.0 — OpenClaw Voice Agent            ║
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
import tempfile
from datetime import datetime
from collections import deque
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

try:
    from faster_whisper import WhisperModel
except ImportError:
    _MISSING.append("faster-whisper")
    WhisperModel = None

try:
    from llm_provider import get_llm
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
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    _MISSING.append("python-dotenv")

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
        print("pip install numpy pyaudio faster-whisper google-generativeai rapidfuzz pyautogui Pillow python-dotenv colorama")
        sys.exit(1)
    print()

# ══════════════════════════════════════════════════════════════
#                   v5.0 AGENT IMPORTS
# ══════════════════════════════════════════════════════════════

try:
    from agents.computer_use import ComputerUseAgent, TaskResult as CUATaskResult
except ImportError:
    ComputerUseAgent = None
    CUATaskResult = None

try:
    from agents.shell_executor import ShellExecutor, CommandSafety
except ImportError:
    ShellExecutor = None
    CommandSafety = None

try:
    from agents.file_manager import FileManager
except ImportError:
    FileManager = None

try:
    from agents.web_agent import WebAgent
except ImportError:
    WebAgent = None

try:
    from automation.scheduler import HeartbeatScheduler, TaskStore, ScheduledTask
except ImportError:
    HeartbeatScheduler = None
    TaskStore = None
    ScheduledTask = None

try:
    from menubar import JarvisMenuBar, RUMPS_AVAILABLE
except ImportError:
    JarvisMenuBar = None
    RUMPS_AVAILABLE = False


# ══════════════════════════════════════════════════════════════
#                        CONFIGURATION
# ══════════════════════════════════════════════════════════════

class Config:
    # Wake words
    WAKE_PHRASE = "jarvis"
    WAKE_ALTERNATIVES = [
        "jarvish", "jarves", "jarv", "jarbis", "javis",
        "jervis", "harvey", "jarvice", "service", "values",
        "job is", "job ish",
    ]

    # API
    _RAW_KEY = os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if _RAW_KEY.startswith("YAIza"):
        _RAW_KEY = _RAW_KEY[1:]
    GEMINI_API_KEY: str = _RAW_KEY if _RAW_KEY and not _RAW_KEY.lower().startswith("your_key") and len(_RAW_KEY) > 15 else ""

    # Models
    CHAT_MODEL    = "gemini-1.5-flash"       # fast conversation
    INTENT_MODEL  = "gemini-1.5-flash-8b"    # ultra-fast intent parsing
    VISION_MODEL  = "gemini-1.5-flash"       # screen reading (supports vision)

    # Voice
    VOICE_NAME = os.getenv("VOICE_NAME", "Alex")
    VOICE_RATE = int(os.getenv("VOICE_SPEED", "190"))
    STT_MODEL  = os.getenv("STT_MODEL", "small")   # small: accurate and fast on CPU

    # Audio
    SAMPLE_RATE    = 16000
    CHUNK_SIZE     = 1024
    CHANNELS       = 1
    SILENCE_THRESHOLD  = int(os.getenv("SILENCE_THRESHOLD", "140"))
    MAX_SILENCE_CHUNKS = 22     # ~1.4s pause before processing (allows natural speech without cut-off)
    MIN_SPEECH_CHUNKS  = 2      # Fast trigger on speech start
    NOISE_FLOOR_ALPHA  = float(os.getenv("NOISE_FLOOR_ALPHA", "0.95"))
    NOISE_MARGIN       = float(os.getenv("NOISE_MARGIN", "1.35"))
    MIN_UTTERANCE_SECONDS = float(os.getenv("MIN_UTTERANCE_SECONDS", "0.25"))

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
    PROACTIVE_INTERVAL = 30
    WATER_REMINDER_MINUTES = int(os.getenv("WATER_REMINDER_MINUTES", "45"))   # Every 45 minutes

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
        "quit":  ["quit jarvis", "close jarvis", "jarvis bye", "jarvis exit"],
    }


# ══════════════════════════════════════════════════════════════
#                        LOGGING
# ══════════════════════════════════════════════════════════════

def _setup_logging() -> logging.Logger:
    os.makedirs("logs", exist_ok=True)
    log = logging.getLogger("jarvis")
    log.setLevel(logging.INFO)
    if log.handlers:
        log.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s")
    fh  = logging.FileHandler(f"logs/jarvis_{datetime.now():%Y%m%d}.log", encoding="utf-8")
    fh.setFormatter(fmt)
    sh  = logging.StreamHandler()
    sh.setFormatter(fmt)
    sh.setLevel(logging.INFO)
    log.addHandler(fh)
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

    def __init__(self, filepath: str = "contacts.json"):
        self.filepath = filepath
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
            path = "/tmp/jarvis_screen.png"
            subprocess.run(["screencapture", "-x", path], check=True, timeout=5)
            with open(path, "rb") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Screenshot error: {e}")
            return None

    def analyze(self, prompt: str = None) -> str:
        with self._lock:
            if not self._llm or not self._llm.is_available:
                return "Screen reader is not available right now, Boss (no vision model active)."

            now = time.time()
            if not prompt and self._last_analysis and (now - self._last_time) < self._cache_ttl:
                return self._last_analysis

            data = self._take_screenshot()
            if not data:
                return "Could not take screenshot, Boss."

            try:
                question = prompt or (
                    "Describe what is on this screen briefly and naturally, "
                    "like you are explaining to someone what they are working on. "
                    "Keep it under 3 sentences."
                )
                result = self._llm.generate_vision(prompt=question, image_bytes=data, max_tokens=250)
                if not result:
                    return "Could not analyze the screen right now, Boss."

                if not prompt:
                    self._last_analysis = result
                    self._last_time = now
                return result
            except Exception as e:
                logger.error(f"Screen analyze error: {e}")
                return "Screen analysis failed, Boss."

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

    def _rule_based(self, text: str) -> Intent:
        t = text.lower().strip()
        t_clean = re.sub(r'[^\w\s]', ' ', t)
        t_clean = re.sub(r'\s+', ' ', t_clean).strip()

        # Strip wake words from command prefix ("jarvis open vs code" -> "open vs code")
        for wake in ("jarvis", "jarves", "jarvish", "javis", "jervis", "service", "values", "job is"):
            if t_clean.startswith(f"{wake} "):
                t_clean = t_clean[len(wake) + 1:].strip()
            elif t_clean == wake:
                return Intent(action="chat", query="hello", raw=text)

        # ── Quit App (Command + Q) ───────────────────────────
        quit_match = re.search(r'^(?:quit|exit|force\s+close|terminate|kill)\s+(.+)', t_clean)
        if quit_match:
            target = quit_match.group(1).strip()
            if target in ("jarvis", "yourself", "all"):
                return Intent(action="quit", raw=text)
            return Intent(action="quit_app", app_name=target, query=target, raw=text)

        # ── Close Window / Red X Button (Command + W) ────────
        close_match = re.search(r'^(?:close)\s*(.*)', t_clean)
        if close_match:
            target = close_match.group(1).strip()
            if target in ("jarvis", "yourself"):
                return Intent(action="quit", raw=text)
            if target in ("", "window", "this", "this window", "current window", "tab", "this tab", "app"):
                return Intent(action="close_window", app_name="", query=target, raw=text)
            return Intent(action="close_window", app_name=target, query=target, raw=text)

        # ── 1. App & URL Opening ─────────────────────────────
        open_match = re.search(r'^(?:open|launch|start|go\s+to|visit|bring\s+up)\s+(.+)', t_clean)
        if open_match:
            target = open_match.group(1).strip()
            return Intent(action="open_app", app_name=target, query=target, raw=text)

        direct_apps = (
            "youtube", "vscode", "vs code", "visual studio code", "code",
            "chrome", "google chrome", "safari", "terminal", "iterm",
            "finder", "spotify", "discord", "telegram", "whatsapp",
            "calculator", "notes", "calendar", "messages", "settings",
            "github", "gmail", "google", "chatgpt"
        )
        for app in direct_apps:
            if t_clean == app or t_clean == f"open {app}":
                return Intent(action="open_app", app_name=app, query=app, raw=text)

        # ── 2. Web Search ────────────────────────────────────
        search_match = re.search(r'^(?:search(?:\s+for)?|google|look\s+up|find(?:\s+online)?|share(?:\s+it)?\s+on\s+google(?:\s+for)?)\s+(.+)', t_clean)
        if search_match:
            q = search_match.group(1).strip()
            return Intent(action="web_search", query=q, raw=text)

        if "youtube" in t_clean and any(w in t_clean for w in ("search", "find")):
            q = re.sub(r'\b(?:youtube|search|find|play|on|for)\b', '', t_clean).strip()
            if q:
                return Intent(action="web_search", query=f"site:youtube.com {q}", raw=text)

        # ── 3. Media & Playback ──────────────────────────────
        if any(w in t_clean for w in ("pause music", "pause song", "stop music", "resume music", "resume song", "pause", "resume", "play pause", "toggle music")):
            return Intent(action="media_playpause", raw=text)
        if any(w in t_clean for w in ("next song", "next track", "skip song", "skip track")):
            return Intent(action="media_next", raw=text)
        if any(w in t_clean for w in ("previous song", "previous track", "last song", "prev song")):
            return Intent(action="media_prev", raw=text)
        if any(t_clean.startswith(w) for w in ("play ", "put on ", "listen to ")):
            song = re.sub(r'^(?:play|put\s+on|listen\s+to)\s+', '', t_clean).strip()
            return Intent(action="music", query=song, raw=text)

        # ── 4. Volume ────────────────────────────────────────
        if "volume" in t_clean or "sound" in t_clean:
            if any(w in t_clean for w in ("up", "raise", "increase", "louder", "more")):
                return Intent(action="volume_up", raw=text)
            if any(w in t_clean for w in ("down", "lower", "decrease", "softer", "less")):
                return Intent(action="volume_down", raw=text)
            if "mute" in t_clean:
                return Intent(action="volume_mute", raw=text)
            if "unmute" in t_clean:
                return Intent(action="volume_unmute", raw=text)
        if t_clean in ("louder", "turn it up"):
            return Intent(action="volume_up", raw=text)
        if t_clean in ("softer", "turn it down", "quiet"):
            return Intent(action="volume_down", raw=text)
        if t_clean in ("mute", "shut up", "silence"):
            return Intent(action="volume_mute", raw=text)
        if t_clean in ("unmute",):
            return Intent(action="volume_unmute", raw=text)

        # ── 5. Brightness ────────────────────────────────────
        if "brightness" in t_clean or "screen light" in t_clean:
            if any(w in t_clean for w in ("up", "increase", "more", "brighter")):
                return Intent(action="brightness_up", raw=text)
            if any(w in t_clean for w in ("down", "decrease", "less", "dim", "dimmer")):
                return Intent(action="brightness_down", raw=text)
        if t_clean in ("brighter", "increase brightness"):
            return Intent(action="brightness_up", raw=text)
        if t_clean in ("dimmer", "decrease brightness", "dim screen"):
            return Intent(action="brightness_down", raw=text)

        # ── 6. System State ──────────────────────────────────
        if any(w in t_clean for w in ("take a screenshot", "take screenshot", "screenshot", "screen capture", "capture screen", "capture my screen", "snap screen")):
            return Intent(action="screenshot", raw=text)
        if any(w in t_clean for w in ("battery", "battery level", "battery percentage", "check battery", "how much battery", "battery status")):
            return Intent(action="battery", raw=text)
        if any(w in t_clean for w in ("minimize", "minimize window", "hide window", "hide this window", "minimize this")):
            return Intent(action="minimize_window", raw=text)
        if any(w in t_clean for w in ("maximize", "maximize window", "fullscreen", "make fullscreen", "full screen", "toggle fullscreen")):
            return Intent(action="fullscreen_window", raw=text)
        if any(w in t_clean for w in ("show desktop", "go to desktop", "hide all windows", "clear desktop")):
            return Intent(action="show_desktop", raw=text)
        if any(w in t_clean for w in ("empty trash", "clear trash", "clean trash", "dump trash")):
            return Intent(action="empty_trash", raw=text)
        if any(w in t_clean for w in ("what can you do", "help", "commands", "show commands", "list commands", "voice commands", "all commands")):
            return Intent(action="help", raw=text)
        if any(w in t_clean for w in ("lock", "lock screen", "lock mac", "lock laptop")):
            return Intent(action="lock", raw=text)
        if any(w in t_clean for w in ("sleep", "go to sleep", "put laptop to sleep")):
            return Intent(action="sleep", raw=text)
        if any(w in t_clean for w in ("quit", "close jarvis", "exit jarvis", "stop jarvis")):
            return Intent(action="quit", raw=text)
        if any(w in t_clean for w in ("what time", "current time", "tell me the time", "time is it")) or t_clean == "time":
            return Intent(action="time", raw=text)
        if any(w in t_clean for w in ("what date", "today s date", "todays date", "what is the date")):
            return Intent(action="time", raw=text)

        # ── 7. Screen Reading ────────────────────────────────
        if any(w in t_clean for w in ("what's on my screen", "read screen", "describe screen")):
            return Intent(action="screen", raw=text)

        # ── 8. Terminal / Shell ──────────────────────────────
        if any(t_clean.startswith(w) for w in ("run ", "execute ", "terminal ", "command ")):
            cmd = re.sub(r'^(?:run|execute|terminal|command)\s+', '', t).strip()
            return Intent(action="shell", query=cmd, raw=text)

        # ── 9. Computer Use / UI ─────────────────────────────
        if any(t_clean.startswith(w) for w in ("click ", "click on ", "press the ", "double click ", "scroll ")):
            return Intent(action="computer_use", query=text, raw=text)

        # ── 10. Messaging ────────────────────────────────────
        if any(w in t_clean for w in ("reply", "respond")):
            msg = re.sub(r'\b(?:reply|respond)\b', '', t).strip()
            return Intent(action="reply", message_body=msg, raw=text)
        if any(t_clean.startswith(w) for w in ("message ", "send message ", "text ")):
            plat = ""
            for p in ("whatsapp", "telegram", "discord", "imessage"):
                if p in t_clean:
                    plat = p
                    break
            return Intent(action="message", platform=plat, raw=text)

        # ── 11. Files ────────────────────────────────────────
        if any(w in t_clean for w in ("create file", "make file", "new file")):
            return Intent(action="file_op", sub_action="create", query=text, raw=text)
        if any(w in t_clean for w in ("read file", "show file", "cat file")):
            return Intent(action="file_op", sub_action="read", query=text, raw=text)
        if any(w in t_clean for w in ("delete file", "remove file")):
            return Intent(action="file_op", sub_action="delete", query=text, raw=text)
        if any(w in t_clean for w in ("list files", "show files", "list directory")):
            return Intent(action="file_op", sub_action="list", query=text, raw=text)
        if any(w in t_clean for w in ("find file", "search file")):
            return Intent(action="file_op", sub_action="search", query=text, raw=text)

        # ── 12. Reminders & Tasks ────────────────────────────
        if any(w in t_clean for w in ("remind me", "reminder", "set reminder")):
            return Intent(action="reminder", query=text, raw=text)
        if any(w in t_clean for w in ("list tasks", "show tasks", "my tasks")):
            return Intent(action="list_tasks", raw=text)
        if any(w in t_clean for w in ("cancel task", "delete task")):
            return Intent(action="cancel_task", query=text, raw=text)

        return Intent(action="chat", query=text, raw=text)


# ══════════════════════════════════════════════════════════════
#                   AI ENGINE  (Human Personality)
# ══════════════════════════════════════════════════════════════

class AIEngine:
    _HUMAN_SYSTEM = """You are Jarvis — not just a voice assistant, but Boss's most trusted AI companion.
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

NEVER say "I'm just an AI" or "I don't have feelings". You are Jarvis. Act like it.
If Boss says something funny, laugh. If Boss seems stressed, acknowledge it.
Speak as a confident, caring AI with actual personality — like JARVIS from Iron Man, but warmer."""

    def __init__(self, memory: ConversationMemory, screen_reader: Optional['ScreenReader'] = None):
        self.memory  = memory
        self.screen  = screen_reader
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
                    system_prompt=self._HUMAN_SYSTEM,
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
        p = prompt.lower().strip()
        if any(w in p for w in ("hello", "hi", "hey", "what's up", "good morning", "good evening", "good afternoon")):
            return "Hey Boss! All systems online and ready. What can I do for you?"
        if "how are you" in p:
            return "Running smoothly at peak efficiency, Boss. How are you doing?"
        if any(w in p for w in ("who are you", "what is your name")):
            return "I am Jarvis, your personal AI desktop assistant."
        if any(w in p for w in ("what can you do", "help", "commands")):
            return "I can open apps like VS Code and Chrome, open websites like YouTube, search Google, control volume and brightness, run terminal commands, and manage files. Just tell me what you need, Boss."
        if any(w in p for w in ("thank", "thanks")):
            return "Always at your service, Boss."
        if "time" in p:
            return datetime.now().strftime("It's %I:%M %p, Boss.")
        if "date" in p:
            return datetime.now().strftime("Today is %A, %B %d, %Y, Boss.")
        return f"I'm here, Boss. You can ask me to open apps like VS Code, open YouTube, or search for anything."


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

class VoiceEngine:
    def __init__(self):
        if not WhisperModel:
            raise RuntimeError("faster-whisper not installed")

        device, compute = self._best_device()
        self.whisper = WhisperModel(Config.STT_MODEL, device=device, compute_type=compute)
        self.is_listening = False
        self.is_speaking  = threading.Event()
        self._tts_lock    = threading.Lock()
        self._tts_proc: Optional[subprocess.Popen] = None
        self._last_spoken = {"text": "", "time": 0.0}
        self._mute_until  = 0.0
        self._use_confirmation = threading.Event()
        self._main_cb = None
        self._confirmation_cb = None

        logger.info(f"✅ Whisper ready: {Config.STT_MODEL} ({device}/{compute})")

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

    def transcribe(self, audio_bytes: bytes) -> str:
        try:
            audio_np = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            segments, info = self.whisper.transcribe(
                audio_np,
                task="transcribe",
                language="en",
                beam_size=3,
                best_of=3,
                vad_filter=False,  # Mic loop already handles chunk isolation
                condition_on_previous_text=False,
                initial_prompt="Jarvis, open VS Code. Close VS Code. Quit VS Code. Open YouTube. Open Chrome. Open web browser. Open Facebook. Open ChatGPT. Take a screenshot. Check battery. Minimize window. Fullscreen. Show desktop. Pause music. Next track. Mute volume. What time is it? Run git status. Empty trash.",
            )
            text = " ".join(s.text for s in segments).strip().lower()
            if text:
                text = self._fix_common_errors(text)
            # Filter out hallucinations (very short or repetitive)
            if len(text) <= 2:
                return ""
            if text in ("you", "the", "a", "i", "so", "and", "but", "it", "um", "uh"):
                return ""
            return text
        except Exception as e:
            logger.error(f"Transcribe error: {e}")
            return ""

    @staticmethod
    def _fix_common_errors(text: str) -> str:
        # Normalize punctuation and commas first so words aren't glued to commas
        text = re.sub(r'[\s,.:;!?]+', ' ', text).strip()
        fixes = [
            # Quit / Close speech errors
            (r'\b(?:q\s*80|q\s*eighty|q\s*at|quid|quitt)\b', 'quit'),
            (r'\b(?:close\s+close)\b', 'close'),
            (r'\b(?:open\s+open)\b', 'open'),
            (r'\b(?:quit|close)\s+being\b', 'quit vs code'),
            # VS Code variations
            (r'\b(?:base\s*boot|b\s*is\s*good|ps\s*code|please\s*good|piece\s*code|base\s*code|bs\s*code|v\s*s\s*code|we\s*s\s*code|vis\s*code|v\s*code|this\s*code|onb\s*is\s*good)\b', 'vs code'),
            # YouTube
            (r'\b(?:you\s*two|you\s*too|you\s*tube|u\s*tube)\b', 'youtube'),
            # Jarvis
            (r'\b(?:job\s*is|job\s*ish|jar\s*wish|jar\s*vis|values|service|sarvis|charvis|harvey|jervis|zarvis|tarvis|javis|jar\s*bes)\b', 'jarvis'),
            # Common apps & actions
            (r'\b(?:upen|opan|hoppen)\b', 'open'),
            (r'\b(?:crome|google\s*crome|chrom)\b', 'chrome'),
            (r'\b(?:termeenal|tar\s*minal|terminel)\b', 'terminal'),
            (r'\b(?:worship|what\s*sap|watts\s*app|what\'s\s*app)\b', 'whatsapp'),
            (r'\b(?:telecom|intel\s*gam|tele\s*gram)\b', 'telegram'),
            (r'\b(?:in\s*the\s*gram|instant\s*gram)\b', 'instagram'),
            (r'\b(?:volumn|volumne)\b', 'volume'),
            (r'\bbrighteners\b', 'brightness'),
            (r'\bchat\s*(?:g\s*beat|g\s*p\s*t|gpt)\b', 'chatgpt'),
            # Browser & Search
            (r'\b(?:share\s+it\s+on\s+google|share\s+on\s+google)\s+(?:for\s+)?(.+)', r'search google for \1'),
            (r'\b(?:face\s*book|face\s*hook)\b', 'facebook'),
            (r'\b(?:spot\s*a\s*fine|spot\s*if\s*i)\b', 'spotify'),
            (r'\b(?:screen\s*shot|snap\s*shot|screen\s*shut)\b', 'screenshot'),
            (r'\b(?:better\s*e|batter\s*e|betary|batry)\b', 'battery'),
            (r'\b(?:full\s*screen|fool\s*screen)\b', 'fullscreen'),
            (r'\b(?:mini\s*mice|mini\s*maze|mini\s*my)\b', 'minimize'),
        ]
        for pat, rep in fixes:
            text = re.sub(pat, rep, text, flags=re.IGNORECASE)
        return re.sub(r'\s+', ' ', text).strip()

    def speak(self, text: str, force: bool = False) -> bool:
        text = text.strip()
        if not text:
            return False
        now = time.time()
        if not force and text == self._last_spoken["text"] and now - self._last_spoken["time"] < 3.0:
            return False
        self._last_spoken = {"text": text, "time": now}

        # Immediately interrupt any previous speech so voices never overlap
        if self._tts_proc and self._tts_proc.poll() is None:
            try:
                self._tts_proc.terminate()
            except Exception:
                pass

        def _run():
            with self._tts_lock:
                self.is_speaking.set()
                if self._tts_proc and self._tts_proc.poll() is None:
                    self._tts_proc.terminate()
                    self._tts_proc.wait()
                try:
                    self._tts_proc = subprocess.Popen(
                        ["say", "-v", Config.VOICE_NAME, "-r", str(Config.VOICE_RATE), text],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    self._tts_proc.wait()
                except Exception as e:
                    logger.error(f"TTS error: {e}")
                finally:
                    self.is_speaking.clear()
                    self._mute_until = time.time() + 0.25

        threading.Thread(target=_run, daemon=True).start()
        return True

    def speak_sync(self, text: str) -> bool:
        text = text.strip()
        if not text:
            return False
        self.is_speaking.set()
        try:
            now = time.time()
            self._last_spoken = {"text": text, "time": now}
            subprocess.run(
                ["say", "-v", Config.VOICE_NAME, "-r", str(Config.VOICE_RATE), text],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return True
        except Exception as e:
            logger.error(f"TTS sync error: {e}")
            return False
        finally:
            self.is_speaking.clear()
            self._mute_until = time.time() + 0.25

    def should_ignore(self, text: str) -> bool:
        t   = re.sub(r'[^a-z0-9 ]+', '', text.lower()).strip()
        last = re.sub(r'[^a-z0-9 ]+', '', self._last_spoken["text"].lower()).strip()
        dt  = time.time() - self._last_spoken["time"]

        if self.is_speaking.is_set() or time.time() < self._mute_until:
            return True
        if last and dt < 3.0 and (t == last or t in last or last in t):
            return True
        if last and dt < 3.0 and fuzz and fuzz.ratio(t, last) >= 70:
            return True

        _jarvis_lines = (
            "yes sir", "ok sir", "okay sir", "sent sir", "cancelled sir",
            "i am here sir", "task completed", "message sent boss",
            "reply sent boss", "could not send", "opening", "playing",
            "sleeping now", "locking screen", "goodbye",
        )
        if dt < 3.0 and any(t.startswith(p) for p in _jarvis_lines):
            return True

        return False

    def route_to_confirmation(self, enable: bool):
        if enable:
            self._use_confirmation.set()
        else:
            self._use_confirmation.clear()

    def start_listening(self, main_callback, confirmation_callback=None):
        if not pyaudio:
            raise RuntimeError("pyaudio not installed")
        self.is_listening    = True
        self._main_cb        = main_callback
        self._confirmation_cb = confirmation_callback

        def mic_loop():
            pa = stream = None
            while self.is_listening:
                try:
                    pa = pyaudio.PyAudio()
                    stream = pa.open(
                        format=pyaudio.paInt16, channels=Config.CHANNELS,
                        rate=Config.SAMPLE_RATE, input=True,
                        frames_per_buffer=Config.CHUNK_SIZE,
                    )
                    logger.info("🎤 Microphone active")
                    frames = []
                    pre_buffer = deque(maxlen=6)  # ~380ms rolling buffer before speech starts
                    recording = speech_chunks = silence_chunks = 0
                    noise_floor = float(Config.SILENCE_THRESHOLD) * 0.65
                    min_chunks = max(4, int((Config.MIN_UTTERANCE_SECONDS * Config.SAMPLE_RATE) / Config.CHUNK_SIZE))

                    while self.is_listening:
                        data = stream.read(Config.CHUNK_SIZE, exception_on_overflow=False)
                        if self.is_speaking.is_set() or time.time() < self._mute_until:
                            frames = []; pre_buffer.clear(); recording = speech_chunks = silence_chunks = 0
                            continue

                        arr  = np.frombuffer(data, dtype=np.int16)
                        level = np.abs(arr).mean()
                        thresh = max(float(Config.SILENCE_THRESHOLD), noise_floor * Config.NOISE_MARGIN)

                        if not recording and level < thresh:
                            noise_floor = noise_floor * Config.NOISE_FLOOR_ALPHA + level * (1 - Config.NOISE_FLOOR_ALPHA)
                            pre_buffer.append(data)

                        if level > thresh:
                            speech_chunks += 1
                            silence_chunks = 0
                            if not recording and speech_chunks >= Config.MIN_SPEECH_CHUNKS:
                                recording = True
                                # Prepend the pre_buffer so opening syllables are never clipped
                                frames = list(pre_buffer)
                            if recording:
                                frames.append(data)
                        else:
                            if recording:
                                silence_chunks += 1
                                frames.append(data)
                                if silence_chunks >= Config.MAX_SILENCE_CHUNKS:
                                    if len(frames) >= min_chunks:
                                        audio = b"".join(frames)
                                        if self._use_confirmation.is_set() and self._confirmation_cb:
                                            self._confirmation_cb(audio)
                                        else:
                                            self._main_cb(audio)
                                    frames = []; pre_buffer.clear(); recording = speech_chunks = silence_chunks = 0
                            else:
                                speech_chunks = max(0, speech_chunks - 1)

                except Exception as e:
                    logger.error(f"Mic error: {e} — retrying in 2s")
                    time.sleep(2)
                finally:
                    try:
                        if stream: stream.stop_stream(); stream.close()
                        if pa:     pa.terminate()
                    except Exception:
                        pass

        threading.Thread(target=mic_loop, daemon=True, name="mic_loop").start()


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
    _WATER_MSGS = [
        "Sir, don't forget to drink water. Stay hydrated.",
        "Boss, quick reminder to drink some water and stay refreshed.",
        "Sir, it's been 45 minutes. Remember to hydrate.",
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

    def __init__(self, voice: VoiceEngine, get_last_activity, is_mic_on=None):
        self.voice = voice
        self.get_last_activity = get_last_activity
        self.is_mic_on = is_mic_on or (lambda: True)
        self.is_running = False
        self._last_proactive = time.time()
        self._last_water_reminder = time.time()
        self._tip_idx = 0

    def start(self):
        self.is_running = True
        threading.Thread(target=self._loop, daemon=True, name="proactive").start()
        logger.info("🤖 Proactive assistant started")

    def stop(self):
        self.is_running = False

    def _loop(self):
        time.sleep(30)
        while self.is_running:
            try:
                self._check()
            except Exception as e:
                logger.error(f"Proactive error: {e}")
            time.sleep(Config.PROACTIVE_INTERVAL)

    def _check(self):
        # If microphone is MUTED, never speak proactive reminders
        if not self.is_mic_on():
            return

        now = time.time()

        # 1. Water Reminder — strictly every 45 minutes
        water_interval = Config.WATER_REMINDER_MINUTES * 60
        if (now - self._last_water_reminder) >= water_interval:
            self._last_water_reminder = now
            self._say(random.choice(self._WATER_MSGS))
            return

        # Throttle general proactive messages to at least 10 minutes apart
        if now - self._last_proactive < 600:
            return

        # 2. Late night check (after 11 PM)
        hour = datetime.now().hour
        if hour >= Config.PROACTIVE_LATE_NIGHT_HOUR or hour < 5:
            self._say(random.choice(self._LATE_MSGS))
            return

        # 3. Idle check-in (after 20 minutes of no user activity)
        if now - self.get_last_activity() >= Config.PROACTIVE_IDLE_THRESHOLD:
            self._say(random.choice(self._IDLE_MSGS))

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
            subprocess.run(["osascript", "-e", script], check=False, timeout=5)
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
        return cls._osa('tell application "System Events" to key code 113')

    @classmethod
    def brightness_down(cls) -> bool:
        return cls._osa('tell application "System Events" to key code 144')

    @staticmethod
    def lock_screen() -> bool:
        try:
            subprocess.run(
                ["/System/Library/CoreServices/Menu Extras/User.menu/Contents/Resources/CGSession", "-suspend"],
                check=False, timeout=5
            )
            return True
        except Exception as e:
            logger.error(f"Lock error: {e}")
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
    def open_app(name: str) -> bool:
        clean_target = name.strip()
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

    @staticmethod
    def quit_app(name: str) -> bool:
        """Quit the entire application using Command+Q."""
        clean_target = name.strip()
        aliases = {
            "vs code": "Visual Studio Code",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "chrome": "Google Chrome",
            "google chrome": "Google Chrome",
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
            "docker": "Docker",
            "postman": "Postman",
            "figma": "Figma",
            "notion": "Notion",
            "xcode": "Xcode",
            "slack": "Slack",
            "zoom": "zoom.us",
        }
        app_name = aliases.get(clean_target.lower(), clean_target)
        try:
            script = f'''
            tell application "{app_name}" to activate
            delay 0.05
            tell application "System Events" to keystroke "q" using {{command down}}
            '''
            r = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=3)
            if r.returncode == 0:
                logger.info(f"Quit app via Command+Q: {app_name}")
                return True
            r2 = subprocess.run(["osascript", "-e", f'tell application "{app_name}" to quit'], capture_output=True, timeout=2)
            return r2.returncode == 0
        except Exception as e:
            logger.error(f"Quit app error: {e}")
            return False

    @staticmethod
    def close_window(name: str = "") -> bool:
        """Close current window/tab using Command+W (macOS Red X Button)."""
        clean_target = name.strip()
        aliases = {
            "vs code": "Visual Studio Code",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "chrome": "Google Chrome",
            "google chrome": "Google Chrome",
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
        app_name = aliases.get(clean_target.lower(), clean_target) if clean_target else ""
        try:
            if app_name:
                script = f'''
                tell application "{app_name}" to activate
                delay 0.05
                tell application "System Events" to keystroke "w" using {{command down}}
                '''
            else:
                script = 'tell application "System Events" to keystroke "w" using {command down}'
            r = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=3)
            if r.returncode == 0:
                logger.info(f"Closed window via Command+W (Red X Button): {app_name or 'active window'}")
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

    # Backwards compatibility alias
    close_app = quit_app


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
        self.root.title("JARVIS v5.0 — OpenClaw Voice Agent")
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

class CommandProcessor:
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
        self.music           = MusicPlayer()
        self.messenger       = SmartMessenger()
        self.confirm_queue   = queue.Queue()
        # v5.0 agents
        self.cua             = computer_use
        self.shell           = shell_executor
        self.files           = file_manager
        self.web             = web_agent
        self.scheduler       = scheduler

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
        if not raw_text:
            return

        cmd = raw_text.lower().strip()
        # Strip wake word echoes
        cmd = re.sub(r'^(?:yes sir|i am here|ok boss|hello boss)\b[\s,.:]*', '', cmd).strip()
        if not cmd:
            return

        self.gui.log_message(cmd, "USER")
        logger.info(f"💬 Processing: {cmd}")

        # Parse intent via LLM or rule engine
        self.gui.set_status("THINKING", "#FFFF00")
        intent = self.intent_parser.parse(cmd)
        self._dispatch(intent, raw_text)

    # ── Intent Dispatch ──────────────────────────────────────

    def _dispatch(self, intent: Intent, raw: str):
        a = intent.action

        if a == "message":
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
            self.voice.speak("I can open or quit any app, close windows, control volume and brightness, play or skip songs, take screenshots, check battery, browse the web, and run terminal commands, Boss.")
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
            self.sys.brightness_up(); self.voice.speak("Brighter, Boss")
        elif a == "brightness_down":
            self.sys.brightness_down(); self.voice.speak("Dimmed, Boss")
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
        elif a == "reminder":
            self._handle_reminder(intent)
        elif a == "schedule":
            self._handle_schedule(intent)
        elif a == "cancel_task":
            self._handle_cancel_task(intent)
        elif a == "list_tasks":
            self._handle_list_tasks()
        else:
            self._handle_chat(raw, intent)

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
        target = re.sub(r'^(?:open|launch|start|go\s+to|bring\s+up)\s+', '', raw_target).strip()
        if not target:
            self.voice.speak("What would you like me to open, Boss?")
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
            if key in target or target in key:
                self.voice.speak(f"Opening {label}, Boss.")
                self.gui.log_message(f"🌐 Opening {label} ({url})", "JARVIS")
                webbrowser.open(url)
                return

        # Direct web URL or domain
        if any(target.endswith(ext) for ext in (".com", ".org", ".net", ".io", ".dev", ".ai", ".app")) or target.startswith(("http://", "https://")):
            url = target if target.startswith(("http://", "https://")) else f"https://{target}"
            self.voice.speak(f"Opening {target}, Boss.")
            webbrowser.open(url)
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
            self.voice.speak(f"Opening {app_to_open}, Boss.")
        else:
            self.voice.speak(f"Couldn't find app {target}. Searching for it on Google, Boss.")
            webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(target)}")

    def _handle_quit_app(self, intent: Intent):
        target = intent.app_name or intent.query or ""
        if not target:
            self.voice.speak("Which application should I quit, Boss?")
            return
        self.gui.log_message(f"🛑 Quitting {target} (Cmd+Q)", "JARVIS")
        success = self.sys.quit_app(target)
        if success:
            self.voice.speak(f"Quit {target}, Boss.")
        else:
            self.voice.speak(f"Couldn't quit {target}, Boss.")

    def _handle_close_window(self, intent: Intent):
        target = intent.app_name or intent.query or ""
        self.gui.log_message(f"❌ Closing window {target} (Cmd+W)", "JARVIS")
        success = self.sys.close_window(target)
        if success:
            label = f"{target} window" if target else "window"
            self.voice.speak(f"Closed {label}, Boss.")
        else:
            self.voice.speak("Couldn't close window, Boss.")

    # ── Music Handler ─────────────────────────────────────────

    def _handle_music(self, intent: Intent):
        query = intent.query.strip() or "top hits"
        self.voice.speak(f"Playing {query}, Boss.")
        self.music.play(query)

    # ── System Handlers ───────────────────────────────────────

    def _handle_sleep(self):
        if self._ask_confirm("Should I put the laptop to sleep, Boss?"):
            self.voice.speak_sync("Sleeping now, Boss. Goodnight.")
            time.sleep(0.8)
            self.sys.sleep_system()
        else:
            self.voice.speak("Okay Boss, staying awake.")

    def _handle_quit(self):
        if self._ask_confirm("Should I shut down, Boss?"):
            self.voice.speak_sync("Goodbye Boss. It was a pleasure.")
            self.gui._on_close()
        else:
            self.voice.speak("Still here, Boss.")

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

    # ── Computer Use (Vision → Click/Type/Scroll) ─────────────

    def _handle_computer_use(self, intent: Intent):
        if not self.cua:
            self.voice.speak("Computer use agent isn't available, Boss.")
            return

        goal = intent.query.strip()
        if not goal:
            self.voice.speak("What should I do on screen, Boss?")
            return

        self.gui.set_status("COMPUTER USE", "#FF6600")
        self.gui.log_message(f"🖥️ CUA: {goal}", "SYS")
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
        if not any(cmd.startswith(c) for c in ("ls", "cd", "cat", "grep", "find", "git",
                    "pip", "npm", "brew", "python", "node", "echo", "mkdir", "touch",
                    "rm", "mv", "cp", "curl", "wget", "chmod", "open", "kill", "ps",
                    "top", "df", "du", "head", "tail", "wc", "which", "man", "sudo")):
            # Might be natural language — try to convert
            parsed = self.shell.parse_natural_command(cmd)
            if parsed:
                self.voice.speak_sync(f"I'll run: {parsed}. Okay, Boss?")
                if not ConfirmHelper.is_yes(self._listen_confirm()):
                    self.voice.speak("Cancelled, Boss.")
                    return
                cmd = parsed

        # Safety check
        if CommandSafety:
            risk = CommandSafety.classify(cmd)
            risk_desc = CommandSafety.get_risk_description(cmd, risk)

            if risk == "red":
                self.gui.log_message(f"⚠️ DANGEROUS: {cmd}", "SYS")
                if not self._ask_confirm(f"Boss, this is a high-risk command: {cmd}. Are you sure?"):
                    self.voice.speak("Command cancelled, Boss.")
                    return
            elif risk == "yellow":
                if not self._ask_confirm(f"Running {cmd}. Confirm, Boss?"):
                    self.voice.speak("Cancelled, Boss.")
                    return
            else:
                self.voice.speak(f"Running it, Boss.")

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

        if sub == "create":
            if not path:
                self.voice.speak("What should I name the file, Boss?")
                return
            if content:
                result = self.files.create_file(path, content)
            else:
                result = self.files.generate_content(query or "empty file", path)
            self.voice.speak(self.files.summarize_for_voice(result))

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
            self.voice.speak(f"I need source and destination for {sub}, Boss.")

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
        if not self.web:
            self.voice.speak("Web agent isn't available, Boss.")
            return

        query = intent.query.strip()
        if not query:
            self.voice.speak("What should I search for, Boss?")
            return

        self.web.search_web(query)
        self.voice.speak(f"Searching for {query}, Boss.")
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

        # Try to extract time from the query
        minutes = 5  # default
        time_match = re.search(r'(\d+)\s*(?:minute|min|m\b)', message, re.IGNORECASE)
        hour_match = re.search(r'(\d+)\s*(?:hour|hr|h\b)', message, re.IGNORECASE)
        at_match = re.search(r'at\s+(\d{1,2}(?::\d{2})?)\s*(?:am|pm)?', message, re.IGNORECASE)

        if time_match:
            minutes = int(time_match.group(1))
        elif hour_match:
            minutes = int(hour_match.group(1)) * 60
        elif at_match:
            task = self.scheduler.create_reminder(message, at_time=at_match.group(1))
            target_time = datetime.fromtimestamp(task.next_run).strftime("%I:%M %p")
            self.voice.speak(f"Got it, Boss. I'll remind you at {target_time}.")
            self.gui.log_message(f"⏰ Reminder set: {message} at {target_time}", "SYS")
            return

        # Clean the message (remove time references)
        clean_msg = re.sub(r'(?:remind me |in )?\d+\s*(?:minute|min|hour|hr|m|h)\w*\s*(?:to |about )?', '', message, flags=re.IGNORECASE).strip()
        clean_msg = clean_msg or message

        task = self.scheduler.create_reminder(clean_msg, minutes=minutes)
        self.voice.speak(f"Got it, Boss. Reminder set for {minutes} minutes: {clean_msg}")
        self.gui.log_message(f"⏰ Reminder: '{clean_msg}' in {minutes}m", "SYS")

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
    def __init__(self):
        logger.info("=" * 70)
        logger.info("JARVIS v5.0 — OpenClaw Voice Agent — Starting")
        logger.info("=" * 70)

        # ── GUI: Menu Bar (preferred) or tkinter fallback ─────
        if JarvisMenuBar and RUMPS_AVAILABLE:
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
                task_store = TaskStore("tasks.json")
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

        self.main_queue   = queue.Queue()
        self.active_mode  = False
        self.active_since = 0.0

        # ── Menu bar callbacks ────────────────────────────────
        if self._use_menubar:
            self.gui.set_mic_callback(self._on_mic_toggle)
            self.gui.set_quit_callback(self._on_quit_from_menu)
            # Update agent status in menu
            for name, agent in [("computer_use", self.computer_use),
                                ("shell", self.shell_exec),
                                ("files", self.file_mgr),
                                ("web", self.web_agent),
                                ("scheduler", self.scheduler)]:
                self.gui.set_agent_status(name, agent is not None)

        agents_online = sum(1 for a in [self.computer_use, self.shell_exec,
                                         self.file_mgr, self.web_agent, self.scheduler] if a)
        self.gui.log_message(f"Jarvis v5.0 Online — {agents_online} agents active", "JARVIS")
        logger.info(f"✅ Initialization complete — {agents_online}/5 agents online")

    # ── Mic Toggle ────────────────────────────────────────────

    def _on_mic_toggle(self, mic_on: bool):
        """Called when mic is toggled from menu bar."""
        self._mic_on = mic_on
        self.voice.is_listening = mic_on
        if mic_on:
            self.voice.speak("Microphone on, Boss.")
            self.gui.set_status("IDLE")
        else:
            self.voice.speak("Microphone off, Boss.")
            self.gui.set_status("MIC OFF")
        logger.info(f"🎤 Mic toggle: {'ON' if mic_on else 'OFF'}")

    def _on_quit_from_menu(self):
        """Called when Quit is clicked in menu bar."""
        self.voice.speak_sync("Goodbye Boss.")
        logger.info("Shutdown from menu bar")

    def _on_reminder(self, data: dict):
        """Callback when a scheduled reminder fires."""
        msg = data.get("message", "You have a reminder, Boss.")
        logger.info(f"⏰ Reminder fired: {msg}")
        self.voice.speak(f"Boss, reminder: {msg}")
        self.gui.log_message(f"⏰ {msg}", "JARVIS")

    def start(self):
        logger.info("🚀 Jarvis starting")
        greeting = self._time_greeting()
        self.voice.speak(greeting)
        self.gui.log_message(greeting, "JARVIS")

        self.monitor.start()
        self.proactive.start()
        if self.scheduler:
            self.scheduler.start()
        self.voice.start_listening(
            main_callback=self.main_queue.put,
            confirmation_callback=self.processor.on_confirmation_audio,
        )

        self.gui.set_status("IDLE")
        threading.Thread(target=self._main_loop, daemon=True, name="main_loop").start()
        self.gui.run()

    def _main_loop(self):
        while True:
            try:
                try:
                    audio = self.main_queue.get(timeout=1)
                except queue.Empty:
                    if self.active_mode and (time.time() - self.active_since) > Config.SESSION_TIMEOUT:
                        self.active_mode = False
                        self.gui.set_status("IDLE")
                    continue

                # ── Mic off → drop audio silently ─────────────
                if not self._mic_on:
                    continue

                self.gui.set_status("PROCESSING")
                text = self.voice.transcribe(audio)

                if not text:
                    self.gui.set_status("LISTENING" if self.active_mode else "IDLE")
                    continue

                if self.voice.should_ignore(text):
                    self.gui.set_status("LISTENING" if self.active_mode else "IDLE")
                    continue

                self.gui.log_message(text, "USER")
                self.last_activity = time.time()

                has_wake = self._has_wake_word(text)
                cmd = self._strip_wake(text) if has_wake else text

                # If user only said the wake word ("Jarvis")
                if has_wake and not cmd:
                    self.active_mode = True
                    self.active_since = time.time()
                    self.voice.speak_sync("Yes Boss.")
                    self.gui.set_status("LISTENING")
                    continue

                # If already in active conversation or user addressed Jarvis by name
                if self.active_mode or has_wake:
                    self.active_mode = True
                    self.active_since = time.time()
                    self.gui.set_status("ACTIVE")
                    self.processor.process(cmd or text)
                    self.gui.set_status("LISTENING")
                else:
                    # Not in active mode and no wake word: check if it's an actionable command
                    # (e.g. "close vs code", "quit vs code", "open youtube", "mute", "what time is it")
                    intent = self.intent_parser.parse(cmd)
                    if intent.action != "chat":
                        self.active_mode = True
                        self.active_since = time.time()
                        self.gui.set_status("ACTIVE")
                        self.processor.process(cmd)
                        self.gui.set_status("LISTENING")
                    else:
                        # Non-command conversational background chatter without wake word → ignore safely
                        logger.debug(f"Ignoring background conversation: {text}")
                        self.gui.set_status("IDLE")

            except Exception as e:
                logger.error(f"Main loop error: {e}", exc_info=True)
                time.sleep(0.5)

    def _has_wake_word(self, text: str) -> bool:
        t = re.sub(r'[^a-z0-9 ]', ' ', text.lower())
        tokens = [tok for tok in t.split() if tok]

        if Config.WAKE_PHRASE in tokens:
            return True
        aliases = {a.lower() for a in Config.WAKE_ALTERNATIVES}
        if any(tok in aliases for tok in tokens):
            return True
        if fuzz:
            for tok in tokens:
                if 4 <= len(tok) <= 8 and fuzz.ratio(tok, "jarvis") >= 82:
                    return True
        return False

    def _strip_wake(self, text: str) -> str:
        t = re.sub(r'[^a-z0-9 ]', ' ', text.lower())
        aliases = {Config.WAKE_PHRASE, *[a.lower() for a in Config.WAKE_ALTERNATIVES]}
        kept = [tok for tok in t.split() if tok not in aliases]
        return " ".join(kept).strip()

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
    print(f"{Fore.CYAN}     JARVIS v5.0 — OpenClaw Voice Agent")
    print(f"{Fore.CYAN}     Computer Use | Shell | Files | Web | Automation")
    print(f"{Fore.CYAN}     Full Voice-Controlled Computer Agent")
    print(f"{Fore.CYAN}{'═' * 65}{Style.RESET_ALL}\n")

    llm = get_llm() if get_llm else None
    if llm and llm.is_available:
        print(f"{Fore.GREEN}🧠 ACTIVE AI BACKEND: {llm.active_provider.upper()} ({llm.chat_model}){Style.RESET_ALL}\n")
    else:
        print(f"{Fore.YELLOW}💡 AI MODE: Offline Fast Local Mode (instant desktop control & speech){Style.RESET_ALL}")
        print(f"    To connect an LLM, configure AI_PROVIDER in .env (ollama, openrouter, google, huggingface, local)\n")

    print(f"{Fore.GREEN}🤖 AGENTS:{Style.RESET_ALL}")
    print(f"  🖥️  Computer Use  — See screen → Click/Type/Scroll (voice-controlled)")
    print(f"  🔧 Shell Executor — Run terminal commands by voice")
    print(f"  📁 File Manager   — Create/read/delete/search files")
    print(f"  🌐 Web Agent      — Browse, search, navigate web pages")
    print(f"  ⏰ Scheduler      — Reminders, recurring tasks, workflows")
    print()
    print(f"{Fore.YELLOW}📋 contacts.json — add your contacts like this:")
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
    print(f"  'Jarvis, click the settings button'     → Computer Use")
    print(f"  'Jarvis, run git status'                 → Shell Executor")
    print(f"  'Jarvis, create a file called notes.txt' → File Manager")
    print(f"  'Jarvis, search for AI news'             → Web Search")
    print(f"  'Jarvis, remind me in 10 min to stretch' → Scheduler")
    print(f"  'Jarvis, open chrome and go to gmail'    → Computer Use (multi-step)")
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