"""Python <-> JavaScript bridge for the Aven window.

Two halves:
  * AvenUI  — the `gui` object the assistant engine talks to (set_status,
              log_message, ...). It forwards everything to the web page.
  * Api     — methods the web page calls through `window.pywebview.api`.

Python pushes events to the page with window.avenEvent({type, ...}).
Attributes that start with "_" are hidden from pywebview's JS API on purpose.
"""

import json
import logging
import logging.handlers
import os
import queue
import re
import secrets
import subprocess
from shlex import quote as shlex_quote
import threading
import time
import urllib.parse
from collections import deque
from typing import Any, Callable, Dict, List, Optional

from src import config as app_config
from src.local_ai import downloader, hardware
from src.macos import login_item, permissions

log = logging.getLogger(f"{app_config.LOGGER_NAME}.ui")

# Voices offered in Settings (Edge neural voices), with plain-English labels
VOICES = [
    ("en-IN-PrabhatNeural", "Prabhat — Indian English, male"),
    ("en-IN-NeerjaNeural", "Neerja — Indian English, female"),
    ("en-US-AndrewNeural", "Andrew — American English, male"),
    ("en-US-AvaNeural", "Ava — American English, female"),
    ("en-GB-RyanNeural", "Ryan — British English, male"),
    ("en-GB-SoniaNeural", "Sonia — British English, female"),
    ("en-AU-WilliamNeural", "William — Australian English, male"),
]

# Cloud providers the onboarding / settings screens accept keys for
CLOUD_KEYS = {
    "gemini": ("GEMINI_API_KEY", "Google Gemini", "https://aistudio.google.com/app/apikey"),
    "openrouter": ("OPENROUTER_API_KEY", "OpenRouter", "https://openrouter.ai/keys"),
    "grok": ("GROK_API_KEY", "xAI Grok", "https://console.x.ai"),
}

# Engine status text -> orb state
_THINKING = {"PROCESSING", "THINKING", "ACTIVE", "SEEING", "RUNNING CMD", "READING PAGE",
             "SENDING", "COMPUTER USE", "WORKING"}


def orb_state(status: str, speaking: bool, mic_on: bool) -> str:
    if speaking:
        return "speaking"
    if not mic_on or status == "MIC OFF":
        return "muted"
    if status == "LISTENING":
        return "listening"
    if status in _THINKING:
        return "thinking"
    return "idle"


class LogBuffer(logging.Handler):
    """Keeps the most recent log lines in memory for the in-app Logs screen."""

    def __init__(self, capacity: int = 1000):
        super().__init__(level=logging.INFO)
        self._lines: deque = deque(maxlen=capacity)
        self._next_id = 1
        self._lock_buf = threading.Lock()
        self.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            text = self.format(record)
        except Exception:
            return
        kind = getattr(record, "aven_kind", "")
        said = getattr(record, "aven_text", None)
        with self._lock_buf:
            if kind == "background" and said is not None:
                # The phrase was logged as "Heard" before Aven decided to ignore it: hide that too
                for line in reversed(list(self._lines)[-6:]):
                    if line.get("said") == said and line["kind"] == "heard":
                        line["kind"] = "background"
                        line["changed"] = self._next_id
                        break
            self._lines.append({"id": self._next_id, "level": record.levelname.lower(), "text": text,
                                "kind": kind or "info", "said": said})
            self._next_id += 1

    def since(self, last_id: int = 0) -> List[Dict[str, Any]]:
        """Lines added (or re-tagged as background) after last_id."""
        with self._lock_buf:
            return [{k: v for k, v in line.items() if k != "said"} for line in self._lines
                    if line["id"] > last_id or line.get("changed", 0) > last_id]

    def clear(self) -> None:
        with self._lock_buf:
            self._lines.clear()


LOG_BUFFER = LogBuffer()


LIBRARY_MARKER = "<!-- command-library -->"   # below this line VOICE_COMMANDS.md is generated from the registry


def library_commands() -> List[Dict[str, Any]]:
    """Command library -> [{category, items: [{phrases, action}]}], in registration order."""
    try:
        from src.commands import registry
    except Exception:
        logger.warning("Command library unavailable", exc_info=True)
        return []
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for cmd in registry.REGISTRY:
        grouped.setdefault(cmd.category, []).append({"phrases": list(cmd.examples), "action": cmd.help})
    return [{"category": name, "items": items} for name, items in grouped.items()]


def parse_commands(markdown: str) -> List[Dict[str, Any]]:
    """VOICE_COMMANDS.md tables -> [{category, items: [{phrases, action}]}]."""
    categories: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    for line in markdown.splitlines():
        heading = re.match(r"^##\s+(.*)$", line)
        if heading:
            title = re.sub(r"^[^\w]*\s*(?:\d+\.\s*)?", "", heading.group(1)).strip()
            current = {"category": title, "items": []}
            categories.append(current)
            continue
        if current is None or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or set(cells[0]) <= set(":- ") or cells[0].lower() == "voice command":
            continue
        phrases = re.findall(r"`([^`]+)`", cells[0]) or [cells[0]]
        action = re.sub(r"[`*]", "", cells[1]).strip()
        current["items"].append({"phrases": phrases, "action": action})
    return [c for c in categories if c["items"]]


class AvenUI:
    """GUI adapter for the assistant engine; renders into the pywebview window."""

    def __init__(self):
        self._windows: Dict[str, Any] = {}          # "popover", "settings"
        self._loaded: Dict[str, threading.Event] = {}
        # evaluate_js blocks until the main thread runs it; calling it *from* the main
        # thread (menu clicks) deadlocks the app. All page updates go through this queue.
        self._outbox: "queue.Queue[str]" = queue.Queue()
        self._latest_orb: Optional[str] = None
        self._outbox_lock = threading.Lock()
        threading.Thread(target=self._drain_outbox, name="ui-emit", daemon=True).start()
        self._status = "STARTING"
        self._mic_on = True
        self._engine = None
        self._mic_callback: Optional[Callable[[bool], None]] = None
        self._quit_callback: Optional[Callable[[], None]] = None
        self._state_thread: Optional[threading.Thread] = None
        self.visible = False                         # any Aven window on screen (drives orb updates)
        self.engine_text = "Starting…"   # shown in the menu bar menu

    # ── Wiring ──

    def attach_window(self, name: str, window) -> None:
        loaded = threading.Event()
        self._windows[name] = window
        self._loaded[name] = loaded
        window.events.loaded += loaded.set

    def attach_engine(self, engine) -> None:
        self._engine = engine
        if self._state_thread is None:
            self._state_thread = threading.Thread(target=self._push_state_loop, name="ui-state", daemon=True)
            self._state_thread.start()

    def emit(self, event_type: str, **payload: Any) -> None:
        """Queue an event for every Aven window. Never blocks, safe from any thread (incl. main)."""
        payload["type"] = event_type
        script = f"window.avenEvent && window.avenEvent({json.dumps(payload)})"
        if event_type == "orb":
            with self._outbox_lock:  # only the newest orb frame matters
                pending, self._latest_orb = self._latest_orb, script
            if pending is None:
                self._outbox.put("orb")
        else:
            self._outbox.put(script)

    def _drain_outbox(self) -> None:
        while True:
            script = self._outbox.get()
            if script == "orb":
                with self._outbox_lock:
                    script, self._latest_orb = self._latest_orb, None
                if script is None:
                    continue
            for name, window in list(self._windows.items()):
                if not self._loaded[name].is_set():
                    continue  # the page fetches current state itself when it loads
                try:
                    window.evaluate_js(script)
                except Exception:
                    log.debug("evaluate_js failed", exc_info=True)

    def _push_state_loop(self) -> None:
        last = None
        while True:
            time.sleep(0.08)
            engine = self._engine
            if not engine or not self.visible:
                continue
            voice = engine.voice
            state = orb_state(self._status, voice.is_speaking.is_set(), self._mic_on)
            level = round(float(getattr(voice, "level", 0.0)), 2)
            if (state, level) != last:
                last = (state, level)
                self.emit("orb", state=state, level=level)

    # ── Interface used by the engine (same as the old menu bar) ──

    def set_status(self, text: str, color: str = "") -> None:
        self._status = text

    def log_message(self, message: str, source: str = "SYS") -> None:
        self.emit("transcript", text=message, source={"USER": "user", "JARVIS": "aven"}.get(source, "system"))

    def set_mic_state(self, on: bool) -> None:
        self._mic_on = on
        self.emit("mic", on=on)

    def set_agent_status(self, agent_name: str, online: bool) -> None:
        pass

    def set_mic_callback(self, callback: Callable[[bool], None]) -> None:
        self._mic_callback = callback

    def set_quit_callback(self, callback: Callable[[], None]) -> None:
        self._quit_callback = callback

    def set_mute_calls_callback(self, callback) -> None:
        pass

    def set_screenshot_callback(self, callback) -> None:
        pass

    def set_dnd_callback(self, callback) -> None:
        pass

    def status_text(self) -> str:
        if self._engine is None:
            return self.engine_text
        if not self._mic_on:
            return "Microphone off"
        if permissions.microphone_status() == permissions.DENIED:
            return "Microphone not allowed — open Settings"
        wake = app_config.load_settings().get("wake_word_enabled", True)
        return {"speaking": "Speaking", "thinking": "Thinking…", "listening": "Listening…"}.get(
            orb_state(self._status, self._engine.voice.is_speaking.is_set(), True),
            "Ready — say “Hey Aven”" if wake else "Ready — press ⌥ Space to talk")

    def mic_on(self) -> bool:
        return self._mic_on

    def toggle_mic(self) -> bool:
        if self._mic_callback:
            self._mic_callback(not self._mic_on)
        else:
            self.set_mic_state(not self._mic_on)
        return self._mic_on

    def run(self) -> None:
        raise RuntimeError("AvenUI is driven by src.main; call engine.start_services() instead")

    def _on_close(self) -> None:
        """Engine-initiated quit (e.g. "Hey Aven, quit yourself")."""
        quit_app(self)


def quit_app(ui: Optional[AvenUI] = None) -> None:
    if ui and ui._quit_callback:
        try:
            ui._quit_callback()
        except Exception:
            log.exception("Quit callback failed")
    try:
        from src.core.llm_provider import get_llm
        llm = get_llm()
        if hasattr(llm, "shutdown"):
            llm.shutdown()
    except Exception:
        pass
    # Anything Aven started that would outlive it (a sentence still playing, the online voice
    # being fetched, an OpenJarvis job) ends with it
    subprocess.run(["pkill", "-TERM", "-P", str(os.getpid())], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os._exit(0)


class Api:
    """Methods callable from JavaScript as window.pywebview.api.<name>(...)."""

    def __init__(self, ui: AvenUI, start_engine: Callable[[], None],
                 open_settings: Callable[[str], None], hide_popover: Callable[[], None],
                 popover_blur: Optional[Callable[[], None]] = None):
        self._ui = ui
        self._start_engine = start_engine
        self._open_settings = open_settings
        self._hide_popover = hide_popover
        self._popover_blur = popover_blur or hide_popover
        self._start_page = "general"
        self._hw = hardware.detect()
        self._catalog = hardware.load_catalog()
        self._downloads: Dict[str, downloader.ModelDownloader] = {}
        self._downloads_lock = threading.Lock()
        self._last_progress = 0.0

    # ── App ──

    def bootstrap(self) -> Dict[str, Any]:
        settings = app_config.load_settings()
        return {
            "app": app_config.APP_NAME,
            "version": app_config.VERSION,
            "settings": settings,
            "hardware": {"label": self._hw.label, "ram_gb": self._hw.ram_gb, "arch": self._hw.arch},
            "voices": [{"id": v, "label": label} for v, label in VOICES],
            "providers": [{"id": k, "label": v[1], "url": v[2]} for k, v in CLOUD_KEYS.items()],
            "engine_ready": self._ui._engine is not None,
            "mic_on": self._ui._mic_on,
            "start_page": self._start_page,
            "brain": self.brain_status(),
        }

    def start_engine(self) -> bool:
        self._start_engine()
        return True

    def open_settings(self, page: str = "general") -> None:
        self._start_page = page
        self._open_settings(page)

    def hide_popover(self) -> None:
        self._hide_popover()

    def popover_blur(self) -> None:
        self._popover_blur()

    def toggle_mic(self) -> bool:
        return self._ui.toggle_mic()

    def quit(self) -> None:
        threading.Timer(0.1, quit_app, args=(self._ui,)).start()

    def open_url(self, url: str) -> None:
        if url.startswith("https://"):
            import subprocess
            subprocess.run(["open", url], check=False)

    # ── Permissions ──

    def get_permissions(self) -> Dict[str, str]:
        return permissions.check_permissions()

    def health(self) -> Dict[str, Any]:
        """What stops Aven from hearing or acting right now (shown in the menu bar panel)."""
        return health_status(self._ui._engine)

    def request_permission(self, name: str) -> Dict[str, str]:
        status = permissions.check_permissions().get(name)
        if status == permissions.GRANTED:
            return permissions.check_permissions()
        # A refused permission is often a stale entry from before an update: clear it so
        # macOS asks again, instead of sending people to a switch that already looks on
        cleared = status == permissions.DENIED and permissions.forget(name)
        log.info("Requesting %s permission (was %s%s)", name, status, ", stale entry cleared" if cleared else "")
        if name == "microphone":
            if status == permissions.NOT_DETERMINED or cleared:
                permissions.request_microphone()
            else:
                permissions.open_settings(name)
        elif name == "automation":
            if permissions.request_automation() == permissions.DENIED:
                permissions.open_settings("automation")
        elif name == "accessibility":
            if not permissions.request_accessibility():
                permissions.open_settings(name)
        else:
            permissions.open_settings(name)
        return permissions.check_permissions()

    # ── Settings ──

    def get_settings(self) -> Dict[str, Any]:
        return app_config.load_settings()

    REMINDER_SWITCHES = ("water_reminder", "break_reminder", "eye_reminder",
                         "mic_off_reminder", "idle_checkin", "late_night_reminder", "news_briefing")
    REMINDER_MINUTES = ("water_minutes", "break_minutes", "eye_minutes", "mic_off_minutes", "idle_minutes")

    def save_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        allowed = {"wake_word_enabled", "conversation_mode", "launch_at_login", "tts_voice", "auto_unload_minutes",
                   "routing_mode", "active_model", "onboarding_complete", "openrouter_model", "news_time",
                   "stt_engine", "news_topics", "mic_sensitivity", "logs_show_background", "openjarvis_enabled",
                   "save_voice_commands",
                   *self.REMINDER_SWITCHES, *self.REMINDER_MINUTES}
        updates = {k: v for k, v in (updates or {}).items() if k in allowed}
        if "auto_unload_minutes" in updates:
            updates["auto_unload_minutes"] = max(1, min(120, int(updates["auto_unload_minutes"])))
        for key in self.REMINDER_MINUTES:
            if key in updates:
                updates[key] = max(1, min(600, int(updates[key])))
        for key in self.REMINDER_SWITCHES:
            if key in updates:
                updates[key] = bool(updates[key])
        if "news_time" in updates and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(updates["news_time"])):
            updates.pop("news_time")
        if updates.get("stt_engine") not in (None, *app_config.STT_ENGINES):
            updates.pop("stt_engine")
        if updates.get("mic_sensitivity") not in (None, "high", "normal", "low"):
            updates.pop("mic_sensitivity")
        for key in ("logs_show_background", "conversation_mode", "openjarvis_enabled", "save_voice_commands"):
            if key in updates:
                updates[key] = bool(updates[key])
        if "news_topics" in updates:
            updates["news_topics"] = str(updates["news_topics"]).strip()[:120]
        if "openrouter_model" in updates:
            updates["openrouter_model"] = str(updates["openrouter_model"]).strip()[:200]
        if updates.get("routing_mode") not in (None, *app_config.ROUTING_MODES):
            updates.pop("routing_mode")
        settings = app_config.save_settings(updates)
        if "launch_at_login" in updates:
            login_item.set_enabled(bool(updates["launch_at_login"]))
        apply_settings(settings)
        if "wake_word_enabled" in updates:
            self._ui.emit("health", **health_status(self._ui._engine))
        if "tts_voice" in updates and self._ui._engine is not None:
            # Render the instant clips ("Yes, Boss?", reminders, the eye-rest count) in the new voice
            engine = self._ui._engine
            engine.voice.warm_phrases(engine._fixed_phrases())
        if updates.get("stt_engine") == "apple":
            from src.macos import apple_speech
            if apple_speech.get().status() == "not_determined":
                # macOS asks once; the Settings page refreshes its hint when you answer
                apple_speech.get().request_access(lambda status: self._ui.emit("apple_speech", **self.apple_speech_status()))
        if "stt_engine" in updates and self._ui._engine is not None:
            # Load (or download, the first time) the new speech model now, not on the next command
            threading.Thread(target=self._ui._engine.voice.ensure_whisper, name="stt-switch", daemon=True).start()
        if {"routing_mode", "active_model", "auto_unload_minutes", "openrouter_model"} & updates.keys():
            self._reconfigure_brain(settings)
        return settings

    # ── My voice (saved voice commands) ──

    def voice_history(self) -> Dict[str, Any]:
        from src.core import voice_history
        return {"enabled": voice_history.enabled(), "items": voice_history.items(),
                "mb": round(voice_history.total_bytes() / 1e6, 1)}

    def play_voice(self, item_id: str) -> Dict[str, Any]:
        """Play one saved command through the Mac's speakers (stops the one already playing)."""
        from src.core import voice_history
        self.stop_voice()
        path = voice_history.path(item_id)
        if path is None:
            return {"ok": False, "error": "That recording is gone."}
        self._voice_player = subprocess.Popen(["afplay", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        player = self._voice_player

        def done() -> None:
            player.wait()
            self._ui.emit("voice_played", id=item_id)
        threading.Thread(target=done, name="voice-play", daemon=True).start()
        return {"ok": True}

    def stop_voice(self) -> None:
        player = getattr(self, "_voice_player", None)
        if player is not None and player.poll() is None:
            player.terminate()

    def delete_voice(self, item_id: str) -> Dict[str, Any]:
        from src.core import voice_history
        self.stop_voice()
        voice_history.delete(item_id)
        return self.voice_history()

    def delete_all_voice(self) -> Dict[str, Any]:
        from src.core import voice_history
        self.stop_voice()
        voice_history.delete_all()
        return self.voice_history()

    def apple_speech_status(self) -> Dict[str, Any]:
        from src.macos import apple_speech
        try:
            return apple_speech.get().info()
        except Exception as e:
            log.warning("Apple Speech status failed: %s", e)
            return {"installed": False, "status": "unavailable", "on_device": False, "available": False}

    def open_dictation_settings(self) -> None:
        """Keyboard settings, where Dictation languages (and their offline packs) are added."""
        subprocess.run(["open", "x-apple.systempreferences:com.apple.Keyboard-Settings.extension"], check=False)

    # ── Logs ──

    def get_logs(self, since_id: int = 0) -> Dict[str, Any]:
        settings = app_config.load_settings()
        return {"lines": LOG_BUFFER.since(int(since_id or 0)), "save_logs": bool(settings.get("save_logs")),
                "show_background": bool(settings.get("logs_show_background")),
                "file": str(app_config.logs_dir() / "aven.log")}

    def clear_logs(self) -> None:
        LOG_BUFFER.clear()

    def set_save_logs(self, enabled: bool) -> bool:
        app_config.save_settings({"save_logs": bool(enabled)})
        logger = logging.getLogger(app_config.LOGGER_NAME)
        if enabled:
            app_config.setup_logging()
        else:
            for h in [h for h in logger.handlers if isinstance(h, logging.handlers.RotatingFileHandler)]:
                logger.removeHandler(h)
                h.close()
        return bool(enabled)

    def reveal_logs(self) -> None:
        path = app_config.logs_dir() / "aven.log"
        subprocess.run(["open", "-R", str(path)] if path.exists() else ["open", str(app_config.logs_dir())], check=False)

    # ── Reminders ──

    def _scheduler(self):
        engine = self._ui._engine
        return getattr(engine, "scheduler", None) if engine else None

    def list_reminders(self) -> Dict[str, Any]:
        sched = self._scheduler()
        if sched is None:
            return {"ready": False, "items": []}
        items = []
        for task in sched.store.get_all_tasks():
            if task.action_type != "reminder" or not task.enabled:
                continue
            items.append({"id": task.id, "message": (task.action_data or {}).get("message") or task.name,
                          "next_run": task.next_run, "every_minutes": task.interval_minutes,
                          "daily": bool(task.cron_expression)})
        items.sort(key=lambda r: r["next_run"] or 0)
        return {"ready": True, "items": items}

    def add_reminder(self, message: str, minutes: int = 0, at_time: str = "") -> Dict[str, Any]:
        sched = self._scheduler()
        message = (message or "").strip()
        if sched is None:
            return {"ok": False, "error": "Aven is still starting — try again in a moment."}
        if not message:
            return {"ok": False, "error": "Type what Aven should remind you about."}
        if at_time and not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", at_time):
            return {"ok": False, "error": "Use a time like 17:30."}
        minutes = int(minutes or 0)
        if not at_time and minutes <= 0:
            return {"ok": False, "error": "Choose when: in how many minutes, or at a time."}
        sched.create_reminder(message, minutes=minutes, at_time=at_time)
        return {"ok": True, **self.list_reminders()}

    def read_news_now(self) -> Dict[str, Any]:
        engine = self._ui._engine
        if engine is None:
            return {"ok": False, "error": "Aven is still starting — try again in a moment."}

        def run() -> None:
            # The same briefing as 9:00 AM: today's calendar and priority emails, then the news
            text = engine.proactive.daily_briefing()
            self._ui.log_message(text, "JARVIS")
            engine.voice.speak(text)
        threading.Thread(target=run, name="news-now", daemon=True).start()
        return {"ok": True}

    def delete_reminder(self, task_id: str) -> Dict[str, Any]:
        sched = self._scheduler()
        if sched is not None:
            sched.cancel_task(task_id)
        return self.list_reminders()

    # ── OpenJarvis ──

    # Commands that talk to you (chat, OAuth in the browser) run in Terminal, not the panel
    OPENJARVIS_INTERACTIVE = ("chat", "connect", "gui", "auth", "init", "host", "dashboard")

    def _openjarvis(self):
        engine = self._ui._engine
        oj = getattr(getattr(engine, "processor", None), "openjarvis", None) if engine else None
        if oj is None:
            from src.agents.openjarvis import OpenJarvis
            from src.core.llm_provider import get_llm
            oj = getattr(self, "_oj_standalone", None) or OpenJarvis(get_llm)
            self._oj_standalone = oj
        return oj

    def openjarvis_status(self) -> Dict[str, Any]:
        from src.agents import google_briefing
        status = self._openjarvis().status()
        status["enabled"] = bool(app_config.load_settings().get("openjarvis_enabled"))
        status["google_connected"] = google_briefing.is_connected()
        return status

    def openjarvis_run(self, line: str) -> Dict[str, Any]:
        """Run a `jarvis …` command; its output streams to the page as "openjarvis" events."""
        from src.agents import openjarvis
        try:
            args = openjarvis.split_command(line)
        except ValueError as e:
            return {"ok": False, "error": f"Couldn't read that command: {e}"}
        if not args or args[0] in self.OPENJARVIS_INTERACTIVE:
            return self.openjarvis_terminal(line)
        oj = self._openjarvis()
        if oj.busy:
            return {"ok": False, "error": "OpenJarvis is still running the last command — stop it first."}

        def run() -> None:
            streamed = []

            def on_line(text: str) -> None:
                streamed.append(text)
                self._ui.emit("openjarvis", line=text)
            res = oj.run(args, on_line=on_line)
            # A run that never started (not installed, busy) has only its message to show
            self._ui.emit("openjarvis", done=True, ok=res.ok, code=res.code, line="" if streamed else res.output)
        threading.Thread(target=run, name="openjarvis-cli", daemon=True).start()
        return {"ok": True, "started": True, "brain": oj.status()["brain"]}

    def openjarvis_cancel(self) -> bool:
        return self._openjarvis().cancel()

    def openjarvis_terminal(self, line: str = "") -> Dict[str, Any]:
        """Open Terminal running `jarvis …` (or the installer when it isn't installed yet)."""
        from src.agents import openjarvis
        cli = openjarvis.find_cli()
        if cli is None:
            command = openjarvis.INSTALL_COMMAND
        else:
            args = openjarvis.split_command(line)
            command = " ".join([shlex_quote(cli), *(shlex_quote(a) for a in args)])
        script = f'tell application "Terminal"\n activate\n do script {json.dumps(command)}\nend tell'
        try:
            subprocess.run(["osascript", "-e", script], check=True, capture_output=True, timeout=10)
        except Exception as e:
            log.warning("Could not open Terminal: %s", e)
            return {"ok": False, "error": "Couldn't open Terminal — allow Aven to control Terminal in System Settings → Privacy → Automation."}
        return {"ok": True, "terminal": True, "command": command}

    # ── Custom AI providers ──

    def add_custom_provider(self, name: str, base_url: str, model: str, key: str = "") -> Dict[str, Any]:
        from src.core.llm_router import custom_key_name
        name, base_url, model = (name or "").strip(), (base_url or "").strip(), (model or "").strip()
        if not name or not model or not re.match(r"^https?://", base_url):
            return {"ok": False, "error": "Fill in a name, a base URL starting with https:// (or http://) and a model."}
        settings = app_config.load_settings()
        providers = list(settings.get("custom_providers") or [])
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "custom"
        pid, n = slug, 2
        while any(p["id"] == pid for p in providers):
            pid, n = f"{slug}-{n}", n + 1
        providers.append({"id": pid, "name": name[:60], "base_url": base_url, "model": model[:200]})
        app_config.set_secret(custom_key_name(pid), key or "")
        settings = app_config.save_settings({"custom_providers": providers})
        self._reconfigure_brain(settings)
        return {"ok": True, "id": pid, "brain": self.brain_status()}

    # ── Local AI apps (Ollama, LM Studio, …) ──

    LOCAL_AI_APPS = (("Ollama", "http://127.0.0.1:11434", "https://ollama.com/download"),
                     ("LM Studio", "http://127.0.0.1:1234", "https://lmstudio.ai"))

    def scan_local_ai(self, url: str = "") -> Dict[str, Any]:
        """Find AI apps running on this Mac (or at `url`, e.g. Ollama on another computer)."""
        url = (url or "").strip()
        if url:
            if not re.match(r"^https?://", url):
                url = "http://" + url
            base = re.sub(r"/(v1|api)/?$", "", url.rstrip("/"))
            if not urllib.parse.urlsplit(base).port and urllib.parse.urlsplit(base).scheme == "http":
                base += ":11434"  # Ollama's port when none is given
            targets = [("Local AI", base, "")]
        else:
            targets = list(self.LOCAL_AI_APPS)
        in_use = {(p["base_url"].rstrip("/"), p["model"]) for p in app_config.load_settings().get("custom_providers") or []}
        servers = []
        for app, base, get_url in targets:
            found = _list_local_models(base)
            if found is not None and app == "Local AI":
                app = found[0]
            servers.append({
                "app": app, "base_url": f"{base}/v1", "get_url": get_url, "running": found is not None,
                "models": [{**m, "in_use": (f"{base}/v1", m["id"]) in in_use} for m in (found[1] if found else [])],
            })
        return {"servers": servers}

    def use_local_ai(self, app: str, base_url: str, model: str) -> Dict[str, Any]:
        """Make a model from a local AI app Aven's brain (replaces an earlier pick from that app)."""
        app, base_url, model = (app or "Local AI").strip()[:30], (base_url or "").strip().rstrip("/"), (model or "").strip()
        if not model or not re.match(r"^https?://", base_url):
            return {"ok": False, "error": "Pick a model first."}
        from src.core.llm_router import custom_key_name
        settings = app_config.load_settings()
        providers = []
        for p in settings.get("custom_providers") or []:
            if p.get("local") and p.get("base_url", "").rstrip("/") == base_url:
                app_config.set_secret(custom_key_name(p["id"]), "")
            else:
                providers.append(p)
        slug = re.sub(r"[^a-z0-9]+", "-", f"{app}-{model}".lower()).strip("-")[:60] or "local-ai"
        pid, n = slug, 2
        while any(p["id"] == pid for p in providers):
            pid, n = f"{slug}-{n}", n + 1
        # First in the list: the brain you just picked is the one Aven tries first
        providers.insert(0, {"id": pid, "name": f"{app} · {model}"[:60], "base_url": base_url, "model": model[:200], "local": True})
        settings = app_config.save_settings({"custom_providers": providers})
        self._reconfigure_brain(settings)
        return {"ok": True, "id": pid, "brain": self.brain_status()}

    def delete_custom_provider(self, provider_id: str) -> Dict[str, Any]:
        from src.core.llm_router import custom_key_name
        settings = app_config.load_settings()
        providers = [p for p in settings.get("custom_providers") or [] if p["id"] != provider_id]
        app_config.set_secret(custom_key_name(provider_id), "")
        settings = app_config.save_settings({"custom_providers": providers})
        self._reconfigure_brain(settings)
        return self.brain_status()

    def test_provider(self, name: str) -> Dict[str, Any]:
        """Send a tiny prompt to one provider so the user knows the key/URL work."""
        llm = self._llm()
        cand = next((c for c in (llm.candidates if llm else []) if c["name"] in (name, f"custom:{name}")), None)
        if cand is None:
            return {"ok": False, "error": "Not connected — save a key first (and pick a mode that uses the cloud)."}
        try:
            text = llm._generate_with(cand, "Reply with just the word OK.", None, None, cand["chat_model"], 0.0, 10)
        except Exception as e:
            return {"ok": False, "error": str(e)[:300]}
        return {"ok": bool(text), "reply": text[:80], "error": "" if text else "Connected, but the reply was empty."}

    # ── Updates ──

    def check_update(self) -> Dict[str, Any]:
        from src.core import updater
        try:
            return {"ok": True, **updater.check()}
        except updater.UpdateError as e:
            return {"ok": False, "error": str(e)}

    def install_update(self) -> Dict[str, Any]:
        from src.core import updater
        try:
            info = updater.check()
        except updater.UpdateError as e:
            return {"ok": False, "error": str(e)}
        if not info["available"]:
            return {"ok": False, "error": "You already have the latest version."}

        def run() -> None:
            try:
                updater.install(info, on_progress=lambda p: self._ui.emit("update", **p))
                self._ui.emit("update", state="restarting", percent=100)
                time.sleep(1.0)
                quit_app(self._ui)
            except Exception as e:
                log.exception("Update failed")
                self._ui.emit("update", state="error", error=str(e))
        threading.Thread(target=run, name="update", daemon=True).start()
        return {"ok": True, "latest": info["latest"]}

    def complete_onboarding(self) -> None:
        app_config.save_settings({"onboarding_complete": True})

    def get_commands(self) -> List[Dict[str, Any]]:
        """The hand-written guide plus every command in the library (straight from the registry,
        so the list in Settings can never drift from what Aven actually understands)."""
        try:
            text = app_config.resource_path("assets/VOICE_COMMANDS.md").read_text(encoding="utf-8")
        except OSError:
            text = ""
        categories = parse_commands(text.split(LIBRARY_MARKER)[0])
        return categories + library_commands()

    def run_command(self, text: str) -> Dict[str, Any]:
        """Run a typed command exactly as if it had been spoken; the reply is returned, not spoken."""
        engine = self._ui._engine
        processor = getattr(engine, "processor", None) if engine else None
        text = (text or "").strip()
        if processor is None:
            return {"ok": False, "error": "Aven is still starting — try again in a moment."}
        if not text:
            return {"ok": False, "error": "Type a command first."}
        self._ui.log_message(text, "USER")
        try:
            reply = processor.execute(text) or "Done."
        except Exception:
            logger.error("Typed command failed: %s", text, exc_info=True)
            return {"ok": False, "error": "That command failed — Settings → Logs has the details."}
        self._ui.log_message(reply, "JARVIS")
        return {"ok": True, "reply": reply}

    # ── AI brain ──

    def brain_status(self) -> Dict[str, Any]:
        from src.core.llm_router import LOCAL_PROVIDER
        settings = app_config.load_settings()
        catalog = hardware.annotate_catalog(self._catalog, self._hw)
        for tier in catalog["tiers"]:
            for model in tier["models"]:
                dl = self._downloads.get(model["id"])
                if downloader.is_downloaded(model):
                    model["download"] = {"state": downloader.DONE, "percent": 100.0}
                elif dl:
                    model["download"] = dl.status()
                else:
                    part = downloader.model_path(model).with_name(model["file"] + ".part")
                    got = part.stat().st_size if part.exists() else 0
                    model["download"] = {"state": downloader.PAUSED if got else downloader.IDLE,
                                         "percent": round(100.0 * got / model["size_bytes"], 1)}
                model["size_gb"] = round(model["size_bytes"] / 1e9, 1)
        llm = self._llm()
        chain = [c["name"] for c in llm.candidates] if llm else []
        keys = {k: bool(app_config.get_secret(v[0]) or os.environ.get(v[0])) for k, v in CLOUD_KEYS.items()}
        active = hardware.find_model(self._catalog, settings["active_model"]) if settings["active_model"] else None
        from src.core.llm_router import CUSTOM_PREFIX, custom_key_name, is_local_url
        custom = [{**p, "has_key": bool(app_config.get_secret(custom_key_name(p["id"]))),
                   "local": bool(p.get("local")) or is_local_url(p.get("base_url", ""))}
                  for p in settings.get("custom_providers") or []]
        first = chain[0] if chain else ""
        first_custom = next((p for p in custom if CUSTOM_PREFIX + p["id"] == first), None)
        if first == LOCAL_PROVIDER or (first_custom and first_custom["local"]):
            pill = "Offline Ready"
        elif chain:
            pill = "Online"
        else:
            pill = "Basic mode"
        if first == LOCAL_PROVIDER:
            first_label = active["name"] if active else "Offline brain"
        else:
            first_label = first_custom["name"] if first_custom else first.capitalize()
        return {"catalog": catalog, "routing_mode": settings["routing_mode"], "first_label": first_label,
                "active_model": settings["active_model"], "active_model_name": active["name"] if active else None,
                "keys": keys, "chain": chain, "pill": pill, "custom": custom,
                "openrouter_model": settings.get("openrouter_model", ""),
                "sharing": bool(settings.get("share_local_llm"))}

    def set_api_key(self, provider: str, key: str) -> Dict[str, Any]:
        if provider not in CLOUD_KEYS:
            return {"ok": False, "error": "Unknown provider"}
        env_name = CLOUD_KEYS[provider][0]
        key = (key or "").strip()
        app_config.set_secret(env_name, key)
        if key:
            os.environ[env_name] = key
        else:
            os.environ.pop(env_name, None)
        from src.core.llm_provider import LLMConfig
        LLMConfig.reload_keys()
        self._reconfigure_brain(app_config.load_settings())
        return {"ok": True, "brain": self.brain_status()}

    def download_model(self, model_id: str, confirmed: bool = False) -> Dict[str, Any]:
        model = hardware.find_model(self._catalog, model_id)
        if not model:
            return {"ok": False, "error": "Unknown model"}
        warning = hardware.ram_warning(model, self._hw)
        if warning and not confirmed:
            return {"ok": False, "confirm": warning}
        with self._downloads_lock:  # UI calls arrive on several threads at once
            dl = self._downloads.get(model_id)
            if dl is None or (not dl.is_active and dl.state in (downloader.ERROR, downloader.IDLE)):
                dl = downloader.ModelDownloader(model, on_progress=self._on_progress)
                self._downloads[model_id] = dl
            dl.start()  # no-op while it's already running
        return {"ok": True}

    def pause_download(self, model_id: str) -> None:
        dl = self._downloads.get(model_id)
        if dl:
            dl.pause()

    def delete_model(self, model_id: str) -> Dict[str, Any]:
        model = hardware.find_model(self._catalog, model_id)
        if not model:
            return self.brain_status()
        dl = self._downloads.pop(model_id, None)
        if dl:
            dl.delete()
        else:
            downloader.delete_model(model)
        settings = app_config.load_settings()
        if settings["active_model"] == model_id:
            settings = app_config.save_settings({"active_model": None, "routing_mode": app_config.ROUTING_CLOUD_ONLY,
                                                 "share_local_llm": False})
            self._reconfigure_brain(settings)
        return self.brain_status()

    def use_model(self, model_id: str) -> Dict[str, Any]:
        """Make a downloaded model the offline brain and switch routing to use it."""
        model = hardware.find_model(self._catalog, model_id)
        if not model or not downloader.is_downloaded(model):
            return {"ok": False, "error": "Download this brain first."}
        settings = app_config.load_settings()
        mode = settings["routing_mode"]
        if mode == app_config.ROUTING_CLOUD_ONLY:
            has_key = any(self.brain_status()["keys"].values())
            mode = app_config.ROUTING_LOCAL_FIRST if has_key else app_config.ROUTING_OFFLINE_ONLY
        settings = app_config.save_settings({"active_model": model_id, "routing_mode": mode})
        self._reconfigure_brain(settings)
        return {"ok": True, "brain": self.brain_status()}

    def model_info(self, model_id: str) -> Dict[str, Any]:
        """Everything about one offline brain, plus how to use it from other devices."""
        from src.core.llm_router import LOCAL_SHARE_KEY
        model = hardware.find_model(self._catalog, model_id)
        if not model:
            return {"ok": False, "error": "Unknown model"}
        path = downloader.model_path(model)
        downloaded = downloader.is_downloaded(model)
        settings = app_config.load_settings()
        active = settings["active_model"] == model_id
        tier = next((t for t in self._catalog["tiers"] if any(m["id"] == model_id for m in t["models"])), {})
        quant = re.search(r"(I?Q\d[\w]*?|F16|BF16|F32)\.gguf$", model["file"], re.I)
        info: Dict[str, Any] = {
            "ok": True, "id": model["id"], "name": model["name"], "tier": tier.get("title", ""),
            "file": model["file"], "path": str(path), "downloaded": downloaded, "active": active,
            "size_gb": round(model["size_bytes"] / 1e9, 2), "quantization": quant.group(1).upper() if quant else "",
            "context": model["context"], "min_ram_gb": model["min_ram_gb"], "sha256": model["sha256"],
            "source": f"https://huggingface.co/{model['repo']}",
            "downloaded_at": time.strftime("%d %b %Y, %H:%M", time.localtime(path.stat().st_mtime)) if downloaded else "",
            "engine": "llama.cpp (llama-server)", "gpu": "Apple Metal GPU" if self._hw.is_apple_silicon else "CPU",
            "running": False, "port": None,
        }
        llm = self._llm()
        manager = getattr(llm, "manager", None) if active else None
        if manager is not None:
            info["running"] = manager.is_running()
            info["port"] = manager.port
        share = bool(settings.get("share_local_llm")) and active
        port = info["port"] or app_config.LOCAL_LLM_PORT
        info["local_url"] = f"http://127.0.0.1:{port}/v1"
        info["sharing"] = share
        if share:
            key = app_config.get_secret(LOCAL_SHARE_KEY)
            ip, host = _lan_ip(), _local_hostname()
            info.update({
                "api_key": key,
                "lan_url": f"http://{ip}:{port}/v1" if ip else "",
                "bonjour_url": f"http://{host}:{port}/v1" if host else "",
                "model_name": model["id"],
            })
        return info

    def set_local_sharing(self, enabled: bool) -> Dict[str, Any]:
        """Let phones, laptops and apps on the same Wi-Fi use the offline brain in use."""
        from src.core.llm_router import LOCAL_SHARE_KEY
        settings = app_config.load_settings()
        if enabled and not settings["active_model"]:
            return {"ok": False, "error": "Choose “Use this brain” first."}
        if enabled and not app_config.get_secret(LOCAL_SHARE_KEY):
            app_config.set_secret(LOCAL_SHARE_KEY, "aven-" + secrets.token_urlsafe(24))
        settings = app_config.save_settings({"share_local_llm": bool(enabled)})
        self._reconfigure_brain(settings)
        return self.model_info(settings["active_model"]) if settings["active_model"] else {"ok": True}

    def new_share_key(self) -> Dict[str, Any]:
        """Replace the sharing key (devices using the old one stop working)."""
        from src.core.llm_router import LOCAL_SHARE_KEY
        app_config.set_secret(LOCAL_SHARE_KEY, "aven-" + secrets.token_urlsafe(24))
        settings = app_config.load_settings()
        self._reconfigure_brain(settings)
        return self.model_info(settings["active_model"]) if settings["active_model"] else {"ok": True}

    def reveal_model(self, model_id: str) -> None:
        model = hardware.find_model(self._catalog, model_id)
        if model and downloader.is_downloaded(model):
            subprocess.run(["open", "-R", str(downloader.model_path(model))], check=False)

    def copy_text(self, text: str) -> None:
        subprocess.run(["pbcopy"], input=str(text).encode("utf-8"), check=False)

    # ── Internals ──

    @staticmethod
    def _llm():
        try:
            from src.core.llm_provider import get_llm
            return get_llm()
        except Exception:
            return None

    def _reconfigure_brain(self, settings: Dict[str, Any]) -> None:
        llm = self._llm()
        if llm is not None and hasattr(llm, "reconfigure"):
            llm.reconfigure(settings)
        self._ui.emit("brain", brain=self.brain_status())

    def _on_progress(self, status: Dict[str, Any]) -> None:
        now = time.monotonic()
        final = status["state"] in (downloader.DONE, downloader.ERROR, downloader.PAUSED)
        if final or now - self._last_progress > 0.3:
            self._last_progress = now
            self._ui.emit("download", **status)
        if status["state"] == downloader.DONE and not app_config.load_settings()["active_model"]:
            self.use_model(status["model_id"])  # first brain becomes active automatically


def _list_local_models(base: str) -> Optional[tuple]:
    """(app name, [{id, detail}]) for an AI server at `base`, or None when nothing answers.

    Ollama's own API gives sizes; any other OpenAI-compatible server (LM Studio,
    llama.cpp, Jan, …) is asked for /v1/models.
    """
    from src.local_ai.server_manager import LOOPBACK_OPENER  # no proxy for local addresses

    def get(path: str) -> Any:
        with LOOPBACK_OPENER.open(f"{base}{path}", timeout=2.5) as resp:
            return json.load(resp)

    try:
        data = get("/api/tags")
        models = []
        for m in data.get("models") or []:
            details = m.get("details") or {}
            bits = [details.get("parameter_size"), details.get("quantization_level"),
                    f"{m['size'] / 1e9:.1f} GB" if m.get("size") else None]
            models.append({"id": m.get("name") or m.get("model"), "detail": " · ".join(b for b in bits if b)})
        return "Ollama", [m for m in models if m["id"]]
    except Exception:
        pass
    try:
        data = get("/v1/models")
        ids = [m.get("id") for m in data.get("data") or [] if m.get("id")]
        return "LM Studio" if ":1234" in base else "Local AI", [{"id": i, "detail": ""} for i in ids]
    except Exception:
        return None


PERMISSION_LABELS = {"microphone": "Microphone", "accessibility": "Mac Control", "automation": "App Automation"}


def health_status(engine=None) -> Dict[str, Any]:
    perms = permissions.check_permissions()
    # Sound is arriving, so the microphone works whatever macOS's status call says
    # (it can lag behind an "Allow" given while the app is running)
    if engine is not None and getattr(engine.voice, "hearing", False):
        perms["microphone"] = permissions.GRANTED
    # "unknown" (e.g. System Events not running yet) is not a problem to report
    missing = [PERMISSION_LABELS[k] for k, v in perms.items()
               if v in (permissions.DENIED, permissions.NOT_DETERMINED)]
    return {"wake": bool(app_config.load_settings().get("wake_word_enabled", True)),
            "permissions": perms, "missing": missing}


def _lan_ip() -> str:
    """This Mac's address on the local network ('' when offline). Sends no packets.

    Wi-Fi/Ethernet (en0, en1, …) wins over the default route, which may be a VPN tunnel.
    """
    import socket
    for i in range(6):
        try:
            ip = subprocess.run(["ipconfig", "getifaddr", f"en{i}"], capture_output=True, text=True, timeout=2).stdout.strip()
        except Exception:
            break
        if ip:
            return ip
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
        return "" if ip.startswith("127.") else ip
    except OSError:
        return ""


def _local_hostname() -> str:
    """Bonjour name, e.g. amits-macbook.local — keeps working when the IP changes."""
    try:
        name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True, timeout=2).stdout.strip()
        return f"{name}.local" if name else ""
    except Exception:
        return ""


def apply_settings(settings: Dict[str, Any]) -> None:
    """Push settings that the engine reads live into its Config."""
    try:
        from src.core.assistant_engine import Config
    except Exception:
        return
    Config.WAKE_WORD_ENABLED = bool(settings.get("wake_word_enabled", True))
    Config.CONVERSATION_MODE = bool(settings.get("conversation_mode", True))
    stt_model, online_first = app_config.STT_ENGINES.get(settings.get("stt_engine"), app_config.STT_ENGINES["whisper"])
    Config.STT_MODEL = stt_model
    Config.STT_ONLINE_FIRST = online_first
    Config.STT_APPLE = settings.get("stt_engine") == "apple"
    Config.MIN_SPEECH_LEVEL = Config.SENSITIVITY_LEVELS.get(settings.get("mic_sensitivity") or "normal", 300)
    Config.NEWS_TOPICS = settings.get("news_topics") or ""
    if settings.get("tts_voice"):
        Config.VOICE_NAME = settings["tts_voice"]
    # Reminders
    Config.OPENJARVIS_ENABLED = bool(settings.get("openjarvis_enabled", False))
    Config.WATER_REMINDER_ENABLED = bool(settings.get("water_reminder", True))
    Config.WATER_REMINDER_MINUTES = int(settings.get("water_minutes", 45))
    Config.BREAK_REMINDER_ENABLED = bool(settings.get("break_reminder", True))
    Config.BREAK_REMINDER_MINUTES = int(settings.get("break_minutes", 60))
    Config.EYE_REMINDER_ENABLED = bool(settings.get("eye_reminder", False))
    Config.EYE_REMINDER_MINUTES = int(settings.get("eye_minutes", 20))
    Config.MIC_OFF_REMINDER_ENABLED = bool(settings.get("mic_off_reminder", True))
    Config.MIC_OFF_REMINDER_MINUTES = int(settings.get("mic_off_minutes", 25))
    Config.IDLE_CHECKIN_ENABLED = bool(settings.get("idle_checkin", True))
    Config.PROACTIVE_IDLE_THRESHOLD = int(settings.get("idle_minutes", 20)) * 60
    Config.LATE_NIGHT_ENABLED = bool(settings.get("late_night_reminder", True))
    Config.NEWS_BRIEFING_ENABLED = bool(settings.get("news_briefing", True))
    Config.NEWS_BRIEFING_TIME = settings.get("news_time") or "09:00"
