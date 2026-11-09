#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║   JARVIS MENU BAR — macOS Status Bar App (rumps)            ║
║   Background daemon with mic toggle + notifications          ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import threading
import logging
from datetime import datetime

try:
    import rumps
    RUMPS_AVAILABLE = True
except ImportError:
    RUMPS_AVAILABLE = False

logger = logging.getLogger("jarvis")


class JarvisMenuBar:
    """
    macOS menu bar app for Jarvis.
    Replaces the old tkinter window — runs silently in background.
    """

    # Status icons (emoji used as menu bar title)
    ICONS = {
        "idle":       "🤖",
        "listening":  "🎤",
        "active":     "🎤",
        "processing": "⚙️",
        "speaking":   "💬",
        "thinking":   "🧠",
        "computer_use": "🖥️",
        "mic_off":    "🔇",
        "error":      "⚠️",
    }

    def __init__(self):
        if not RUMPS_AVAILABLE:
            raise RuntimeError("rumps not installed — run: pip install rumps")

        self._status = "IDLE"
        self._mic_on = True
        self._mic_toggle_callback = None
        self._quit_callback = None
        self._last_commands = []

        # Build the app
        self.app = rumps.App(
            "Jarvis",
            title="🤖",
            quit_button=None,  # We'll add our own
        )

        # Menu items
        self._status_item = rumps.MenuItem("Status: IDLE", callback=None)
        self._status_item.set_callback(None)

        self._mic_item = rumps.MenuItem("🎤 Mic: ON", callback=self._on_mic_toggle)

        self._last_cmd_item = rumps.MenuItem("Last: —", callback=None)
        self._last_cmd_item.set_callback(None)

        self._separator1 = rumps.separator

        self._agents_menu = rumps.MenuItem("Agents")
        self._agents_menu["🖥️ Computer Use"] = rumps.MenuItem("🖥️ Computer Use")
        self._agents_menu["🔧 Shell"] = rumps.MenuItem("🔧 Shell")
        self._agents_menu["📁 Files"] = rumps.MenuItem("📁 Files")
        self._agents_menu["🌐 Web"] = rumps.MenuItem("🌐 Web")
        self._agents_menu["⏰ Scheduler"] = rumps.MenuItem("⏰ Scheduler")

        self._separator2 = rumps.separator

        self._quit_item = rumps.MenuItem("Quit Jarvis", callback=self._on_quit)

        self.app.menu = [
            self._status_item,
            self._mic_item,
            self._last_cmd_item,
            self._separator1,
            self._agents_menu,
            self._separator2,
            self._quit_item,
        ]

    # ── Public Interface (same API as old JarvisGUI) ──────────

    def set_status(self, text: str, color: str = ""):
        """Update status in menu bar. Color param kept for compatibility."""
        self._status = text
        key = text.lower().replace(" ", "_")

        # Update menu bar icon
        icon = self.ICONS.get(key, "🤖")
        try:
            self.app.title = icon
            self._status_item.title = f"Status: {text}"
        except Exception:
            pass

    def log_message(self, message: str, source: str = "SYS"):
        """Log a message. Shows as notification for important ones."""
        ts = datetime.now().strftime("%H:%M")
        icon = "👤" if source == "USER" else ("🤖" if source == "JARVIS" else "⚙")
        log_line = f"[{ts}] {icon} {message}"

        logger.info(log_line)

        # Track last commands
        if source == "USER":
            self._last_commands.append(message)
            if len(self._last_commands) > 5:
                self._last_commands = self._last_commands[-5:]
            try:
                short = message[:40] + "..." if len(message) > 40 else message
                self._last_cmd_item.title = f"Last: {short}"
            except Exception:
                pass

        # Show macOS notification for Jarvis responses
        if source == "JARVIS" and len(message) > 10:
            try:
                rumps.notification(
                    title="Jarvis",
                    subtitle="",
                    message=message[:200],
                    sound=False,
                )
            except Exception:
                pass

    def set_mic_callback(self, callback):
        """Set callback for mic toggle. callback(bool) — True=on, False=off."""
        self._mic_toggle_callback = callback

    def set_quit_callback(self, callback):
        """Set callback for quit action."""
        self._quit_callback = callback

    def set_agent_status(self, agent_name: str, online: bool):
        """Update agent status in the Agents submenu."""
        status = "✅" if online else "❌"
        key_map = {
            "computer_use": "🖥️ Computer Use",
            "shell": "🔧 Shell",
            "files": "📁 Files",
            "web": "🌐 Web",
            "scheduler": "⏰ Scheduler",
        }
        key = key_map.get(agent_name)
        if key and key in self._agents_menu:
            try:
                self._agents_menu[key].title = f"{key} {status}"
            except Exception:
                pass

    @property
    def mic_on(self) -> bool:
        return self._mic_on

    # ── Callbacks ─────────────────────────────────────────────

    def _on_mic_toggle(self, sender):
        self._mic_on = not self._mic_on
        if self._mic_on:
            sender.title = "🎤 Mic: ON"
            self.app.title = "🤖"
            logger.info("🎤 Microphone: ON")
        else:
            sender.title = "🔇 Mic: OFF"
            self.app.title = "🔇"
            logger.info("🔇 Microphone: OFF")

        if self._mic_toggle_callback:
            self._mic_toggle_callback(self._mic_on)

    def _on_quit(self, sender):
        logger.info("Quit from menu bar")
        if self._quit_callback:
            self._quit_callback()
        rumps.quit_application()

    # ── Compatibility shims ───────────────────────────────────

    def _on_close(self):
        """Compatibility with old GUI._on_close()."""
        rumps.quit_application()
        os._exit(0)

    def run(self):
        """Start the menu bar app (blocks main thread)."""
        logger.info("🍎 Menu bar app starting")
        self.app.run()

