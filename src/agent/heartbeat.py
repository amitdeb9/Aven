"""Heartbeat: every so often the agent reads HEARTBEAT.md and speaks only if something needs you.

Off by default (it uses your AI brain each time). Turn it on by voice ("turn on heartbeat") or with
"heartbeat_enabled": true in config.json; "heartbeat_minutes" sets the pace (default 30).
With no active checks in HEARTBEAT.md the heartbeat costs nothing: no model call is made.
"""

import logging
import threading
import time
from datetime import datetime
from typing import Callable, Optional

from src import config as app_config
from src.agent import workspace
from src.agent.loop import AgentLoop

logger = logging.getLogger("aven")

OK_TOKEN = "HEARTBEAT_OK"
DEFAULT_MINUTES = 30


class Heartbeat:
    def __init__(self, agent: AgentLoop, speak: Callable[[str], None], is_quiet: Optional[Callable[[], bool]] = None):
        self.agent = agent
        self.speak = speak
        self.is_quiet = is_quiet            # True while the user shouldn't be interrupted (do not disturb)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.last_beat = 0.0

    @staticmethod
    def settings() -> tuple:
        cfg = app_config.load_settings()
        try:
            minutes = max(5, int(cfg.get("heartbeat_minutes", DEFAULT_MINUTES)))
        except (TypeError, ValueError):
            minutes = DEFAULT_MINUTES
        return bool(cfg.get("heartbeat_enabled", False)), minutes

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="agent-heartbeat", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        self.last_beat = time.time()
        while not self._stop.wait(30):
            try:
                enabled, minutes = self.settings()
                if enabled and time.time() - self.last_beat >= minutes * 60:
                    self.last_beat = time.time()
                    self.beat()
            except Exception:
                logger.warning("Heartbeat failed", exc_info=True)

    def beat(self) -> str:
        """One heartbeat turn. Returns what was said ("" when all is well or nothing to check)."""
        checks = workspace.heartbeat_checks()
        if not checks or not self.agent.available or self.agent.busy:
            return ""
        if self.is_quiet and self.is_quiet():
            return ""
        preface = ("This is a scheduled heartbeat, not a request from the user. Go through this checklist using your tools:\n"
                   + "\n".join(f"- {c}" for c in checks)
                   + f'\nIf nothing on it needs the user\'s attention right now, reply exactly {{"say": "{OK_TOKEN}"}}. '
                   "Otherwise say the one or two things they should know, briefly.")
        result = self.agent.run(f"Heartbeat at {datetime.now():%H:%M}.", preface=preface, max_steps=6)
        text = (result.text or "").strip()
        if not result.ok or not text or OK_TOKEN in text.upper().replace(" ", "_"):
            logger.info("💓 Heartbeat: all quiet")
            return ""
        logger.info("💓 Heartbeat: %s", text)
        self.speak(text)
        return text
