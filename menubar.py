#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║   JARVIS MENU BAR — macOS Status Bar App (rumps)            ║
║   Thread-safe background daemon with mic toggle, call mute,  ║
║   live agent status, recent conversation, & system actions.  ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import sys
import time
import subprocess
import threading
import logging
from datetime import datetime
from typing import Optional, Callable, Dict, List

try:
    import rumps
    RUMPS_AVAILABLE = True
except ImportError:
    RUMPS_AVAILABLE = False

try:
    from PyObjCTools import AppHelper
    PYOBJC_AVAILABLE = True
except ImportError:
    PYOBJC_AVAILABLE = False

logger = logging.getLogger("jarvis")


def _run_on_main(func: Callable, *args, **kwargs):
    """
    Ensure Cocoa / PyObjC / rumps UI updates run safely on the macOS main runloop thread.
    Prevents race conditions, dropped updates, beachballs, and NSInternalInconsistencyException.
    """
    if threading.current_thread() is threading.main_thread():
        try:
            func(*args, **kwargs)
        except Exception as e:
            logger.debug(f"Main thread UI error: {e}")
    elif PYOBJC_AVAILABLE:
        try:
            AppHelper.callAfter(func, *args, **kwargs)
        except Exception:
            try:
                func(*args, **kwargs)
            except Exception:
                pass
    else:
        try:
            func(*args, **kwargs)
        except Exception:
            pass


class JarvisMenuBar:
    """
    macOS status bar application for Jarvis.
    Provides a persistent, thread-safe interface in the macOS menu bar.
    """

    # Comprehensive icon mappings for all Jarvis states
    ICONS = {
        "idle":         ("🤖", "🟢"),
        "listening":    ("🎤", "🔵"),
        "active":       ("🎤", "🔵"),
        "processing":   ("⚙️", "🟡"),
        "thinking":     ("🧠", "🟡"),
        "speaking":     ("💬", "🟣"),
        "computer_use": ("🖥️", "🟠"),
        "cua":          ("🖥️", "🟠"),
        "shell":        ("🔧", "🟠"),
        "running_cmd":  ("🔧", "🟠"),
        "running":      ("🔧", "🟠"),
        "seeing":       ("👁️", "🟠"),
        "screen":       ("👁️", "🟠"),
        "sending":      ("📤", "🟠"),
        "message":      ("📤", "🟠"),
        "reading_page": ("🌐", "🟠"),
        "web":          ("🌐", "🟠"),
        "mic_off":      ("🔇", "🔴"),
        "dnd":          ("🔕", "⚪"),
        "error":        ("⚠️", "🔴"),
        "calling":      ("📞", "🔵"),
        "initializing": ("⏳", "🟡"),
    }

    # Agent descriptions for click info
    AGENT_INFO = {
        "computer_use":  ("🖥️ Computer Use", "Fast DOM/AX macOS automation and visual UI control."),
        "shell":         ("🔧 Shell Executor", "High-speed terminal command execution with safety checks."),
        "files":         ("📁 File Manager", "Creates, reads, searches, and manages project files."),
        "web":           ("🌐 Web Browser", "Chrome & Safari search, tab control, and web interaction."),
        "scheduler":     ("⏰ Heartbeat Scheduler", "Persistent background cron jobs and reminder timers."),
        "discord":       ("📞 Discord & Calls", "Discord voice channels, call muting, and WhatsApp/TG/Meet calls."),
        "screen_reader": ("👁️ Screen Reader", "Active window, app name, and on-screen visual inspection."),
        "ai":            ("🧠 AI Conversation Brain", "Context-aware conversational companion and advice engine."),
        "voice":         ("🎙️ Voice STT Engine", "Hybrid Google Speech Recognition & Offline Whisper STT."),
        "monitor":       ("📨 Message Monitor", "Unread message detection for WhatsApp, Discord, TG, iMessage."),
    }

    def __init__(self):
        if not RUMPS_AVAILABLE:
            raise RuntimeError("rumps not installed — run: pip install rumps")

        self._status = "IDLE"
        self._mic_on = True
        self._notifications_enabled = True
        self._last_user_text = ""
        self._last_jarvis_text = ""
        self._history: List[tuple] = []  # [(source, text, time_str)]
        self._lock = threading.Lock()

        # External callbacks from Jarvis core
        self._mic_toggle_callback: Optional[Callable[[bool], None]] = None
        self._quit_callback: Optional[Callable[[], None]] = None
        self._mute_calls_callback: Optional[Callable[[], None]] = None
        self._screenshot_callback: Optional[Callable[[], None]] = None
        self._dnd_callback: Optional[Callable[[int], None]] = None

        # Build AppKit status bar application
        self.app = rumps.App(
            "Jarvis",
            title="🤖",
            quit_button=None,  # Custom clean quit handler
        )

        # ── Primary Menu Items ────────────────────────────────
        self._status_item = rumps.MenuItem("🟢 Status: IDLE", callback=self._on_status_clicked)
        self._mic_item = rumps.MenuItem("🎤 Mic: ON (Click to Mute)", callback=self._on_mic_toggle)
        self._mute_calls_item = rumps.MenuItem("🔇 Mute Active Calls", callback=self._on_mute_calls)

        # ── Recent Activity Submenu ───────────────────────────
        self._recent_menu = rumps.MenuItem("💬 Recent Activity")
        self._recent_placeholder = rumps.MenuItem("No activity yet", callback=None)
        self._recent_menu.add(self._recent_placeholder)

        # ── Quick Actions Submenu ─────────────────────────────
        self._quick_menu = rumps.MenuItem("⚡ Quick Actions")
        self._quick_screenshot = rumps.MenuItem("📸 Take Screenshot", callback=self._on_quick_screenshot)
        self._quick_dnd = rumps.MenuItem("🔕 Do Not Disturb (5 min)", callback=self._on_quick_dnd)
        self._quick_trash = rumps.MenuItem("🧹 Empty Trash", callback=self._on_quick_trash)
        self._quick_volume_mute = rumps.MenuItem("🔇 Mute System Sound", callback=self._on_quick_volume_mute)
        self._quick_volume_unmute = rumps.MenuItem("🔊 Unmute System Sound", callback=self._on_quick_volume_unmute)

        self._quick_menu.add(self._quick_screenshot)
        self._quick_menu.add(self._quick_dnd)
        self._quick_menu.add(rumps.separator)
        self._quick_menu.add(self._quick_volume_mute)
        self._quick_menu.add(self._quick_volume_unmute)
        self._quick_menu.add(self._quick_trash)

        # ── Agents Submenu ────────────────────────────────────
        self._agents_menu = rumps.MenuItem("🤖 Active Agents")
        self._agent_items: Dict[str, rumps.MenuItem] = {}

        for key, (label, _) in self.AGENT_INFO.items():
            item = rumps.MenuItem(f"{label}: ⏳ Starting...", callback=self._make_agent_click_handler(key))
            self._agent_items[key] = item
            self._agents_menu.add(item)

        # ── Settings Submenu ──────────────────────────────────
        self._settings_menu = rumps.MenuItem("⚙️ Settings")
        self._notif_toggle_item = rumps.MenuItem("🔔 Notifications: ON", callback=self._on_toggle_notifications)
        self._open_project_item = rumps.MenuItem("📂 Open Project Folder", callback=self._on_open_project)
        self._view_logs_item = rumps.MenuItem("📄 View Today's Log File", callback=self._on_view_logs)
        self._about_item = rumps.MenuItem("ℹ️ About Jarvis", callback=self._on_about)

        self._settings_menu.add(self._notif_toggle_item)
        self._settings_menu.add(rumps.separator)
        self._settings_menu.add(self._open_project_item)
        self._settings_menu.add(self._view_logs_item)
        self._settings_menu.add(self._about_item)

        # ── Quit Item ─────────────────────────────────────────
        self._quit_item = rumps.MenuItem("🛑 Quit Jarvis", callback=self._on_quit)

        # Assemble menu
        self.app.menu = [
            self._status_item,
            self._mic_item,
            self._mute_calls_item,
            rumps.separator,
            self._recent_menu,
            self._quick_menu,
            self._agents_menu,
            rumps.separator,
            self._settings_menu,
            rumps.separator,
            self._quit_item,
        ]

    # ── Thread-Safe Public Interface ──────────────────────────

    def set_status(self, text: str, color: str = ""):
        """Update status icon and menu item text safely on the main thread."""
        def _apply():
            self._status = text
            key = text.lower().strip().replace(" ", "_").replace("-", "_")

            # Find matching icon
            icon, dot = ("🤖", "🟢")
            for k, (ic, dt) in self.ICONS.items():
                if k in key or key.startswith(k):
                    icon, dot = (ic, dt)
                    break

            # If mic is off, override icon
            if not self._mic_on:
                icon, dot = ("🔇", "🔴")

            try:
                self.app.title = icon
                self._status_item.title = f"{dot} Status: {text.upper()}"
            except Exception as e:
                logger.debug(f"Error setting menu bar status: {e}")

        _run_on_main(_apply)

    def set_mic_state(self, on: bool):
        """
        Explicitly synchronize microphone state with Jarvis core.
        Keeps voice commands, call auto-mute, and menu bar in 100% sync.
        """
        def _apply():
            self._mic_on = on
            if on:
                self._mic_item.title = "🎤 Mic: ON (Click to Mute)"
                self.app.title = "🤖"
                self._status_item.title = f"🟢 Status: {self._status.upper()}"
            else:
                self._mic_item.title = "🔇 Mic: OFF (Click to Unmute)"
                self.app.title = "🔇"
                self._status_item.title = "🔴 Status: MIC MUTED"

        _run_on_main(_apply)

    def log_message(self, message: str, source: str = "SYS"):
        """Log message, record conversation history, and dispatch notifications."""
        ts = datetime.now().strftime("%H:%M")
        src = source.upper().strip()
        icon = "👤" if src == "USER" else ("🤖" if src == "JARVIS" else "⚙️")
        log_line = f"[{ts}] {icon} {message}"
        logger.info(log_line)

        # Track history
        with self._lock:
            self._history.append((src, message, ts))
            if len(self._history) > 12:
                self._history.pop(0)

            if src == "USER":
                self._last_user_text = message
            elif src == "JARVIS":
                self._last_jarvis_text = message

        # Update submenu on main thread
        def _update_recent():
            try:
                self._recent_menu.clear()
                with self._lock:
                    if not self._history:
                        self._recent_menu.add(rumps.MenuItem("No activity yet", callback=None))
                        return

                    # Show most recent entries at the top
                    for entry_src, entry_msg, entry_ts in reversed(self._history[-8:]):
                        prefix = "👤 Boss: " if entry_src == "USER" else ("🤖 Jarvis: " if entry_src == "JARVIS" else "⚙️ ")
                        clean_msg = " ".join(entry_msg.split())
                        short_text = clean_msg[:48] + "…" if len(clean_msg) > 48 else clean_msg
                        item_title = f"[{entry_ts}] {prefix}{short_text}"

                        # Closure for copying full message on click
                        def _make_copy_cb(full_text):
                            def _cb(_):
                                self._copy_to_clipboard(full_text)
                                self._notify("Copied to Clipboard", full_text[:120])
                            return _cb

                        self._recent_menu.add(rumps.MenuItem(item_title, callback=_make_copy_cb(entry_msg)))

                    self._recent_menu.add(rumps.separator)
                    self._recent_menu.add(rumps.MenuItem("📋 Copy Last Response", callback=self._on_copy_last_response))
                    self._recent_menu.add(rumps.MenuItem("🗑️ Clear History", callback=self._on_clear_history))
            except Exception as e:
                logger.debug(f"Error updating recent menu: {e}")

        _run_on_main(_update_recent)

        # Native macOS notification for notable Jarvis speech responses
        if src == "JARVIS" and self._notifications_enabled and len(message) > 8:
            # Don't pop notifications for internal initialization or mic notifications
            if not message.startswith("Microphone ") and not message.startswith("Jarvis v5.0"):
                self._notify("Jarvis", message)

    def set_agent_status(self, agent_name: str, online: bool):
        """Update live status of any registered Jarvis agent in the Agents submenu."""
        def _apply():
            name_key = agent_name.lower().strip()
            # Canonicalize name
            alias_map = {
                "computer_use": "computer_use", "cua": "computer_use",
                "shell": "shell", "shell_exec": "shell", "terminal": "shell",
                "files": "files", "file_mgr": "files",
                "web": "web", "web_agent": "web",
                "scheduler": "scheduler", "heartbeat": "scheduler",
                "discord": "discord", "discord_comms": "discord", "calls": "discord",
                "screen": "screen_reader", "screen_reader": "screen_reader",
                "ai": "ai", "ai_engine": "ai", "llm": "ai",
                "voice": "voice", "voice_engine": "voice", "stt": "voice",
                "monitor": "monitor", "msg_monitor": "monitor",
            }
            canonical = alias_map.get(name_key, name_key)
            if canonical in self._agent_items and canonical in self.AGENT_INFO:
                label, _ = self.AGENT_INFO[canonical]
                status_str = "✅ Online" if online else "❌ Offline"
                try:
                    self._agent_items[canonical].title = f"{label}: {status_str}"
                except Exception as e:
                    logger.debug(f"Error updating agent menu item {canonical}: {e}")

            # Update header counter
            try:
                online_count = sum(1 for it in self._agent_items.values() if "✅" in getattr(it, "title", ""))
                total_count = len(self._agent_items)
                self._agents_menu.title = f"🤖 Active Agents ({online_count}/{total_count})"
            except Exception:
                pass

        _run_on_main(_apply)

    # ── Callbacks Setters ─────────────────────────────────────

    def set_mic_callback(self, callback: Callable[[bool], None]):
        """Set callback for mic toggle. callback(bool) — True=on, False=off."""
        self._mic_toggle_callback = callback

    def set_quit_callback(self, callback: Callable[[], None]):
        """Set callback for clean application quit."""
        self._quit_callback = callback

    def set_mute_calls_callback(self, callback: Callable[[], None]):
        """Set callback for muting active calls (Discord, WhatsApp, TG, Meet)."""
        self._mute_calls_callback = callback

    def set_screenshot_callback(self, callback: Callable[[], None]):
        """Set callback for instant screenshot."""
        self._screenshot_callback = callback

    def set_dnd_callback(self, callback: Callable[[int], None]):
        """Set callback for Do Not Disturb."""
        self._dnd_callback = callback

    @property
    def mic_on(self) -> bool:
        return self._mic_on

    # ── Menu Action Handlers ──────────────────────────────────

    def _on_mic_toggle(self, sender):
        """User clicked mic item in menu bar."""
        new_state = not self._mic_on
        self.set_mic_state(new_state)
        logger.info(f"🎤 Menu bar mic toggled: {'ON' if new_state else 'OFF'}")

        if self._mic_toggle_callback:
            try:
                self._mic_toggle_callback(new_state)
            except Exception as e:
                logger.error(f"Mic toggle callback error: {e}")

    def _on_mute_calls(self, sender):
        """User clicked Mute Active Calls."""
        if self._mute_calls_callback:
            try:
                self._mute_calls_callback()
            except Exception as e:
                logger.error(f"Mute calls callback error: {e}")
        else:
            self._notify("Jarvis", "Call muting is ready when Discord or calls are active.")

    def _on_status_clicked(self, sender):
        """Show quick status summary alert."""
        mic_status = "Active 🎤" if self._mic_on else "Muted 🔇"
        info = (
            f"Current State: {self._status.upper()}\n"
            f"Microphone: {mic_status}\n"
            f"Last User Input: '{self._last_user_text or 'None'}'\n"
            f"Time: {datetime.now().strftime('%I:%M:%S %p')}"
        )
        try:
            rumps.alert(title="🤖 Jarvis Status", message=info)
        except Exception:
            self._notify("Jarvis Status", info)

    def _on_quick_screenshot(self, sender):
        """Take screenshot action."""
        if self._screenshot_callback:
            try:
                self._screenshot_callback()
            except Exception as e:
                logger.error(f"Screenshot callback error: {e}")
        else:
            try:
                desktop = os.path.expanduser("~/Desktop")
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                path = os.path.join(desktop, f"screenshot_{ts}.png")
                subprocess.run(["screencapture", "-x", path], check=False)
                self._notify("Screenshot Captured", f"Saved to {os.path.basename(path)}")
            except Exception as e:
                logger.error(f"Screenshot error: {e}")

    def _on_quick_dnd(self, sender):
        """Toggle 5-minute Do Not Disturb."""
        if self._dnd_callback:
            try:
                self._dnd_callback(5)
                self._notify("Do Not Disturb", "Jarvis message notifications quiet for 5 minutes.")
            except Exception as e:
                logger.error(f"DND callback error: {e}")
        else:
            self._notify("Do Not Disturb", "Quiet mode enabled for 5 minutes.")

    def _on_quick_trash(self, sender):
        """Empty macOS trash."""
        try:
            subprocess.run(["osascript", "-e", 'tell application "Finder" to empty trash'], check=False)
            self._notify("Trash Emptied", "macOS trash cleared successfully.")
        except Exception as e:
            logger.error(f"Empty trash error: {e}")

    def _on_quick_volume_mute(self, sender):
        """Mute system sound."""
        try:
            subprocess.run(["osascript", "-e", "set volume output muted true"], check=False)
            self.set_status("MUTED")
        except Exception:
            pass

    def _on_quick_volume_unmute(self, sender):
        """Unmute system sound."""
        try:
            subprocess.run(["osascript", "-e", "set volume output muted false"], check=False)
            self.set_status("IDLE")
        except Exception:
            pass

    def _make_agent_click_handler(self, key: str):
        """Return an alert callback detailing the clicked agent."""
        def _handler(sender):
            label, desc = self.AGENT_INFO.get(key, (key, "Jarvis component"))
            status_text = "Online ✅" if "✅" in getattr(sender, "title", "") else "Offline ❌"
            msg = f"{label}\n\nStatus: {status_text}\n\nPurpose:\n{desc}"
            try:
                rumps.alert(title="Agent Information", message=msg)
            except Exception:
                self._notify(label, f"Status: {status_text} — {desc[:100]}")
        return _handler

    def _on_copy_last_response(self, sender):
        """Copy last assistant response to macOS clipboard."""
        if self._last_jarvis_text:
            self._copy_to_clipboard(self._last_jarvis_text)
            self._notify("Copied to Clipboard", self._last_jarvis_text[:120])
        else:
            self._notify("Clipboard", "No recent response to copy.")

    def _on_clear_history(self, sender):
        """Clear recent history submenu."""
        with self._lock:
            self._history.clear()
        self._recent_menu.clear()
        self._recent_menu.add(rumps.MenuItem("No activity yet", callback=None))

    def _on_toggle_notifications(self, sender):
        """Toggle macOS notification banners."""
        self._notifications_enabled = not self._notifications_enabled
        state_str = "ON" if self._notifications_enabled else "OFF"
        sender.title = f"🔔 Notifications: {state_str}"
        self._notify("Notifications", f"Jarvis macOS notifications are now {state_str}.")

    def _on_open_project(self, sender):
        """Open Jarvis project folder in Finder."""
        proj_dir = os.path.dirname(os.path.abspath(__file__))
        subprocess.run(["open", proj_dir], check=False)

    def _on_view_logs(self, sender):
        """Open today's log file in Console or TextEdit."""
        log_name = f"jarvis_{datetime.now():%Y%m%d}.log"
        log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", log_name)
        if os.path.exists(log_path):
            subprocess.run(["open", "-a", "Console", log_path], check=False)
        else:
            self._notify("Logs", "No log file found for today yet.")

    def _on_about(self, sender):
        """Show about dialog."""
        msg = (
            "JARVIS v5.0 — Autonomous Desktop Voice AI\n\n"
            "Features:\n"
            "• Natural Conversational Brain with Active Session Memory\n"
            "• Discord Voice, Channels & WhatsApp/TG/Meet Calls\n"
            "• Instant Offline Execution (<100ms response)\n"
            "• Computer Use, Shell, File Management, and Web Browsing\n"
            "• macOS Status Bar Companion"
        )
        try:
            rumps.alert(title="About Jarvis", message=msg)
        except Exception:
            self._notify("About Jarvis", "Jarvis v5.0 — Autonomous Desktop Voice AI")

    def _on_quit(self, sender=None):
        """Cleanly stop application and guarantee complete process termination."""
        logger.info("🛑 Quit requested from menu bar")
        try:
            if self._quit_callback:
                self._quit_callback()
        except Exception as e:
            logger.error(f"Quit callback error: {e}")

        # Stop rumps runloop
        try:
            rumps.quit_application()
        except Exception:
            pass

        # Force terminate any lingering background threads
        time.sleep(0.15)
        os._exit(0)

    # ── Compatibility Shims ───────────────────────────────────

    def _on_close(self):
        """Compatibility with JarvisGUI._on_close()."""
        self._on_quit()

    def run(self):
        """Start the macOS status bar application (blocks main thread)."""
        logger.info("🍎 macOS Menu Bar App active")
        self.app.run()

    # ── Helper Utilities ──────────────────────────────────────

    @staticmethod
    def _copy_to_clipboard(text: str):
        """Copy text to macOS clipboard using pbcopy."""
        try:
            proc = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
            proc.communicate(text.encode("utf-8"), timeout=2)
        except Exception as e:
            logger.debug(f"pbcopy error: {e}")

    @staticmethod
    def _notify(title: str, message: str):
        """
        Send a reliable, sanitized macOS Notification Center banner.
        Works across all macOS versions without deprecation failures.
        """
        try:
            t_clean = title.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
            m_clean = message.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")[:200]
            script = f'display notification "{m_clean}" with title "{t_clean}"'
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=3, check=False)
        except Exception as e:
            logger.debug(f"Notification error: {e}")
