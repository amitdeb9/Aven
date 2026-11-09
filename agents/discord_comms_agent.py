#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║  DISCORD, WHATSAPP & TELEGRAM VOICE / CALL AGENT             ║
║  100% Accurate Voice Channel, Server Group & Call Control    ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import re
import time
import logging
import subprocess
from typing import Optional, Tuple, Dict
from PIL import Image

try:
    import pyautogui
    pyautogui.FAILSAFE = False
except ImportError:
    pyautogui = None

logger = logging.getLogger("jarvis")


class DiscordAndCallAgent:
    """
    Controls Discord (join/leave voice, mute/unmute mic, deafen, open any channel/group)
    and WhatsApp / Telegram (voice/video call anyone by name, cut/end call).
    """

    # Exact channel slugs from the user's Discord server (Project SHIELD) + spoken aliases
    DISCORD_CHANNELS: Dict[str, str] = {
        # Text channels
        "daily report": "daily_report",
        "daily_report": "daily_report",
        "daily reports": "daily_report",
        "annotation team": "annotation_team",
        "annotation_team": "annotation_team",
        "annotation": "annotation_team",
        "nocap devs": "nocap_devs",
        "no cap devs": "nocap_devs",
        "no cap dev": "nocap_devs",
        "nocap_devs": "nocap_devs",
        "spicrawl": "spicrawl",
        "spy crawl": "spicrawl",
        "spider crawl": "spicrawl",
        "spi crawl": "spicrawl",
        "spicrawl deploys": "spicrawl-deploys",
        "spy crawl deploys": "spicrawl-deploys",
        "spicrawl deploy": "spicrawl-deploys",
        "spicrawl-deploys": "spicrawl-deploys",
        "extension": "extension",
        "extensions": "extension",
        "partnership": "partnership",
        "partnerships": "partnership",
        "nocap v2": "nocap-v2",
        "no cap v2": "nocap-v2",
        "nocap version 2": "nocap-v2",
        "nocap-v2": "nocap-v2",
        "browser automation": "browser-automation",
        "browser-automation": "browser-automation",
        "automation": "browser-automation",
        "issues": "issues",
        "issue": "issues",
        "token": "token",
        "tokens": "token",
        "nocap": "nocap",
        "no cap": "nocap",
        "general": "general",
        "sonic": "sonic",
        "research": "research",
        "hcapmodel solution": "hcapmodel-solution",
        "hcap model solution": "hcapmodel-solution",
        "hcap model": "hcapmodel-solution",
        "hcap": "hcapmodel-solution",
        "hcapmodel-solution": "hcapmodel-solution",
        "marketing": "marketing",
        "graphics": "graphics",
        "graphic": "graphics",
        "ocr": "ocr",
        "o c r": "ocr",
        "new captcha": "new-captcha",
        "new-captcha": "new-captcha",
        "captcha": "new-captcha",
        "link storage": "link_storage",
        "links storage": "link_storage",
        "link_storage": "link_storage",
        # Voice text/chat channel
        "voice chat": "voice_chat",
        "voice_chat": "voice_chat",
    }

    VOICE_CHANNELS: Dict[str, str] = {
        "voice": "voice",
        "voice channel": "voice",
        "general voice": "voice",
        "voice chat": "voice_chat",
        "voice_chat": "voice_chat",
    }

    # Bottom-left offsets in Discord window (calibrated against macOS Discord.app)
    # Offset is (dx_from_left, dy_above_bottom)
    DISCORD_DISCONNECT_OFFSET = (281, 140)
    DISCORD_MUTE_OFFSET       = (168, 37)
    DISCORD_DEAFEN_OFFSET     = (225, 37)

    # ── Window Helpers ────────────────────────────────────────

    @staticmethod
    def _activate_app(app_name: str, wait_sec: float = 0.25) -> bool:
        try:
            subprocess.run(["open", "-a", app_name], check=False, timeout=3)
            script = f'tell application "{app_name}" to activate'
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=2)
            time.sleep(wait_sec)
            return True
        except Exception as e:
            logger.error(f"Activate {app_name} failed: {e}")
            return False

    @staticmethod
    def _get_window_bounds(process_name: str) -> Optional[Tuple[int, int, int, int]]:
        """Return (x, y, width, height) of window 1 of process_name."""
        script = f'''
        tell application "System Events"
            if exists (process "{process_name}") then
                tell process "{process_name}"
                    if (count of windows) > 0 then
                        set p to position of window 1
                        set s to size of window 1
                        return (item 1 of p as text) & "," & (item 2 of p as text) & "," & (item 1 of s as text) & "," & (item 2 of s as text)
                    end if
                end tell
            end if
        end tell
        return ""
        '''
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=2)
            out = r.stdout.strip()
            if out and "," in out:
                parts = [int(float(x.strip())) for x in out.split(",")]
                if len(parts) == 4:
                    return (parts[0], parts[1], parts[2], parts[3])
        except Exception as e:
            logger.debug(f"get_window_bounds({process_name}) error: {e}")
        return None

    @staticmethod
    def _paste_text(text: str):
        subprocess.run("pbcopy", input=text.encode("utf-8"), check=False, timeout=2)
        time.sleep(0.05)
        if pyautogui:
            pyautogui.hotkey("command", "v")
        else:
            subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to keystroke "v" using {command down}'],
                check=False, timeout=2
            )

    # ── Discord Actions ───────────────────────────────────────

    @classmethod
    def resolve_discord_channel(cls, raw_name: str) -> str:
        """Normalize a spoken channel/group name to its exact Discord slug."""
        clean = raw_name.lower().strip()
        clean = re.sub(
            r'^(?:the\s+|a\s+)?(?:discord\s+)?(?:channel|group|server|chat|room|text\s+channel)\s+',
            '', clean
        ).strip()
        clean = re.sub(
            r'\s+(?:on\s+discord|in\s+discord|from\s+discord|in\s+the\s+server|of\s+the\s+server|channel|group|server|chat|room)$',
            '', clean
        ).strip()
        if clean in cls.DISCORD_CHANNELS:
            return cls.DISCORD_CHANNELS[clean]
        # Try matching without spaces/underscores/hyphens
        compact = re.sub(r'[\s_\-]+', '', clean)
        for k, slug in cls.DISCORD_CHANNELS.items():
            if re.sub(r'[\s_\-]+', '', k) == compact or re.sub(r'[\s_\-]+', '', slug) == compact:
                return slug
        return clean

    @classmethod
    def open_discord_channel(cls, channel_name: str, is_voice: bool = False) -> Tuple[bool, str]:
        """
        Open any text channel, group, or voice channel in Discord using Quick Switcher (Cmd+K).
        In Discord Quick Switcher:
          - '#' prefix filters to Text Channels
          - '!' prefix filters to Voice Channels
        """
        if not cls._activate_app("Discord", wait_sec=0.25):
            return False, "Could not open Discord, Boss."

        slug = cls.VOICE_CHANNELS.get(channel_name.lower().strip(), "") if is_voice else ""
        if not slug:
            slug = cls.resolve_discord_channel(channel_name)

        prefix = "!" if is_voice else "#"
        search_term = f"{prefix}{slug}" if slug else channel_name.strip()

        try:
            script_open_qs = '''
            tell application "Discord" to activate
            delay 0.1
            tell application "System Events"
                key code 53 -- Escape (close any open popups)
                delay 0.08
                keystroke "k" using {command down}
            end tell
            '''
            subprocess.run(["osascript", "-e", script_open_qs], check=False, timeout=3)
            time.sleep(0.22)
            cls._paste_text(search_term)
            time.sleep(0.32)
            subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to key code 36'],
                check=False, timeout=2
            )
            logger.info(f"🎮 Discord Quick Switcher → '{search_term}'")
            label = f"voice channel {slug}" if is_voice else f"{slug} on Discord"
            return True, f"Opened {label}, Boss."
        except Exception as e:
            logger.error(f"Discord open channel error: {e}")
            return False, f"Couldn't open {channel_name} on Discord, Boss."

    @classmethod
    def join_discord_voice(cls, channel_name: str = "voice") -> Tuple[bool, str]:
        """Join a Discord voice channel (defaults to 'voice')."""
        target = (channel_name or "voice").strip()
        target = re.sub(
            r'^(?:join|connect\s+to|enter|go\s+to)\s+(?:the\s+)?(?:discord\s+)?',
            '', target, flags=re.IGNORECASE
        ).strip()
        target = re.sub(
            r'\s+(?:on\s+discord|in\s+discord|channel|room|call)$',
            '', target, flags=re.IGNORECASE
        ).strip() or "voice"
        ok, _ = cls.open_discord_channel(target, is_voice=True)
        if ok:
            return True, f"Joined Discord {target} channel, Boss."
        return False, "Couldn't join Discord voice channel, Boss."

    @classmethod
    def leave_discord_voice(cls) -> Tuple[bool, str]:
        """Leave / disconnect from the active Discord voice channel by clicking the Disconnect button."""
        if not cls._activate_app("Discord", wait_sec=0.2):
            return False, "Could not activate Discord, Boss."

        bounds = cls._get_window_bounds("Discord")
        if bounds and pyautogui:
            wx, wy, ww, wh = bounds
            dx, dy = cls.DISCORD_DISCONNECT_OFFSET
            click_x = wx + dx
            click_y = wy + wh - dy
            pyautogui.click(click_x, click_y)
            logger.info(f"📴 Clicked Discord Disconnect button at ({click_x}, {click_y})")
            return True, "Left Discord voice channel, Boss."
        return False, "Could not find the Discord window to disconnect, Boss."

    @classmethod
    def _is_discord_mic_muted(cls, bounds: Tuple[int, int, int, int]) -> Optional[bool]:
        """
        Inspect the 20x20 pixel region around the Discord Mute button to see if the
        red mute slash (#F23F43) is present.
        Returns True if muted, False if unmuted, None if uncertain.
        """
        try:
            wx, wy, ww, wh = bounds
            dx, dy = cls.DISCORD_MUTE_OFFSET
            cx = wx + dx
            cy = wy + wh - dy
            path = "/tmp/jarvis_discord_mute_check.png"
            # Capture a tiny 24x24 region around the Mute icon using screencapture -R
            rect = f"{cx - 12},{cy - 12},24,24"
            r = subprocess.run(["screencapture", "-x", "-R", rect, path], capture_output=True, timeout=2)
            if r.returncode != 0 or not os.path.exists(path):
                return None
            im = Image.open(path).convert("RGB")
            red_pixels = 0
            for px in im.getdata():
                r_v, g_v, b_v = px
                if r_v > 175 and g_v < 95 and b_v < 95:
                    red_pixels += 1
            return red_pixels >= 8
        except Exception as e:
            logger.debug(f"Discord mute state check error: {e}")
            return None

    @classmethod
    def set_discord_mute(cls, mute: Optional[bool] = None) -> Tuple[bool, str]:
        """
        Mute or unmute microphone in Discord.
        If mute is True -> ensures mic is muted.
        If mute is False -> ensures mic is unmuted.
        If mute is None -> toggles mute.
        """
        if not cls._activate_app("Discord", wait_sec=0.18):
            return False, "Could not activate Discord, Boss."

        bounds = cls._get_window_bounds("Discord")
        if bounds and mute is not None:
            current_muted = cls._is_discord_mic_muted(bounds)
            if current_muted is not None and current_muted == mute:
                state_str = "already muted" if mute else "already unmuted"
                return True, f"Discord mic is {state_str}, Boss."

        # Toggle via Discord's native macOS shortcut Command + Shift + M
        script = '''
        tell application "Discord" to activate
        delay 0.08
        tell application "System Events"
            keystroke "m" using {command down, shift down}
        end tell
        '''
        subprocess.run(["osascript", "-e", script], check=False, timeout=2)
        label = "Muted Discord mic, Boss." if mute is True else (
            "Unmuted Discord mic, Boss." if mute is False else "Toggled Discord mic, Boss."
        )
        logger.info(f"🎙️ {label}")
        return True, label

    @classmethod
    def set_discord_deafen(cls, deafen: Optional[bool] = None) -> Tuple[bool, str]:
        """Deafen or undeafen audio in Discord via Command + Shift + D."""
        if not cls._activate_app("Discord", wait_sec=0.18):
            return False, "Could not activate Discord, Boss."
        script = '''
        tell application "Discord" to activate
        delay 0.08
        tell application "System Events"
            keystroke "d" using {command down, shift down}
        end tell
        '''
        subprocess.run(["osascript", "-e", script], check=False, timeout=2)
        label = "Deafened on Discord, Boss." if deafen is not False else "Undeafened on Discord, Boss."
        return True, label

    # ── WhatsApp & Telegram Calling Anyone by Name ────────────

    @classmethod
    def call_contact(cls, contact_name: str, platform: str = "whatsapp", video: bool = False) -> Tuple[bool, str]:
        """
        Call any person or group by name on WhatsApp or Telegram.
        Works for ANY name on the user's WhatsApp/Telegram (searches the name directly in the app).
        """
        name = contact_name.strip()
        if not name:
            return False, f"Who should I call on {platform.title()}, Boss?"

        plat = platform.lower().strip()
        if plat in ("telegram", "tg"):
            return cls._call_on_telegram(name, video=video)
        return cls._call_on_whatsapp(name, video=video)

    @classmethod
    def _call_on_whatsapp(cls, name: str, video: bool = False) -> Tuple[bool, str]:
        if not cls._activate_app("WhatsApp", wait_sec=0.45):
            return False, "Could not open WhatsApp, Boss."

        try:
            # 1. Focus WhatsApp search bar (Cmd+F), type contact name, select first result
            script_search = '''
            tell application "WhatsApp" to activate
            delay 0.15
            tell application "System Events"
                key code 53 -- Escape
                delay 0.08
                keystroke "f" using {command down}
                delay 0.12
                keystroke "a" using {command down}
                key code 51 -- Delete
            end tell
            '''
            subprocess.run(["osascript", "-e", script_search], check=False, timeout=3)
            time.sleep(0.15)
            cls._paste_text(name)
            time.sleep(0.65)
            # Press Down arrow + Return to open the top matching conversation
            script_select = '''
            tell application "System Events"
                key code 125 -- Down arrow
                delay 0.15
                key code 36  -- Return
            end tell
            '''
            subprocess.run(["osascript", "-e", script_select], check=False, timeout=3)
            time.sleep(0.55)

            # 2. Try clicking the Voice/Video Call button via System Events Accessibility first
            call_kw = "Video" if video else "Voice"
            ax_script = f'''
            tell application "System Events"
                tell process "WhatsApp"
                    repeat with b in (every button of entire contents of window 1)
                        try
                            set d to (description of b as text) & " " & (name of b as text) & " " & (help of b as text)
                            if d contains "{call_kw}" and d contains "call" then
                                click b
                                return "CLICKED_AX"
                            end if
                        end try
                    end repeat
                    repeat with b in (every button of entire contents of window 1)
                        try
                            set d to (description of b as text) & " " & (name of b as text) & " " & (help of b as text)
                            if d contains "Call" or d contains "call" or d contains "Audio" then
                                click b
                                return "CLICKED_AX"
                            end if
                        end try
                    end repeat
                end tell
            end tell
            return ""
            '''
            r = subprocess.run(["osascript", "-e", ax_script], capture_output=True, text=True, timeout=3.5)
            if "CLICKED_AX" in r.stdout:
                logger.info(f"📞 WhatsApp call started via AX button for '{name}'")
                return True, f"Calling {name} on WhatsApp, Boss."

            # 3. Fallback: click the top-right chat header Call icon in WhatsApp window
            bounds = cls._get_window_bounds("WhatsApp")
            if bounds and pyautogui:
                wx, wy, ww, wh = bounds
                # In WhatsApp macOS top-right chat header: Voice call is ~62px from right, Video call ~102px from right, y ~ 40px from top
                offset_x = 102 if video else 62
                pyautogui.click(wx + ww - offset_x, wy + 40)
                logger.info(f"📞 Clicked WhatsApp top-right call icon for '{name}'")
                return True, f"Calling {name} on WhatsApp, Boss."

            return False, f"Opened {name} on WhatsApp, Boss, but couldn't click the call button."
        except Exception as e:
            logger.error(f"WhatsApp call error: {e}")
            return False, f"Couldn't call {name} on WhatsApp, Boss."

    @classmethod
    def _call_on_telegram(cls, name: str, video: bool = False) -> Tuple[bool, str]:
        if not cls._activate_app("Telegram", wait_sec=0.45):
            return False, "Could not open Telegram, Boss."

        try:
            # 1. Open Telegram Quick Search (Cmd+K), paste contact name, press Return
            script_search = '''
            tell application "Telegram" to activate
            delay 0.15
            tell application "System Events"
                key code 53 -- Escape
                delay 0.1
                keystroke "k" using {command down}
            end tell
            '''
            subprocess.run(["osascript", "-e", script_search], check=False, timeout=3)
            time.sleep(0.2)
            cls._paste_text(name)
            time.sleep(0.6)
            subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to key code 36'],
                check=False, timeout=2
            )
            time.sleep(0.5)

            # 2. Try clicking Telegram's Call button via System Events
            ax_script = '''
            tell application "System Events"
                tell process "Telegram"
                    repeat with b in (every button of entire contents of window 1)
                        try
                            set d to (description of b as text) & " " & (name of b as text) & " " & (help of b as text)
                            if d contains "Call" or d contains "call" then
                                click b
                                return "CLICKED_AX"
                            end if
                        end try
                    end repeat
                end tell
            end tell
            return ""
            '''
            r = subprocess.run(["osascript", "-e", ax_script], capture_output=True, text=True, timeout=3.0)
            if "CLICKED_AX" in r.stdout:
                logger.info(f"📞 Telegram call started via AX button for '{name}'")
                return True, f"Calling {name} on Telegram, Boss."

            # 3. Fallback: click top-right Call icon in Telegram chat header
            bounds = cls._get_window_bounds("Telegram")
            if bounds and pyautogui:
                wx, wy, ww, wh = bounds
                # In Telegram macOS chat header: Call icon is ~92px from right edge, ~38px from top
                pyautogui.click(wx + ww - 92, wy + 38)
                logger.info(f"📞 Clicked Telegram top-right call icon for '{name}'")
                return True, f"Calling {name} on Telegram, Boss."

            return False, f"Opened {name} on Telegram, Boss, but couldn't click the call button."
        except Exception as e:
            logger.error(f"Telegram call error: {e}")
            return False, f"Couldn't call {name} on Telegram, Boss."

    # ── Cut Call / End Call (WhatsApp, Telegram, Discord) ─────

    @classmethod
    def _click_red_end_call_button_in_window(cls, process_name: str) -> bool:
        """
        Scan the bottom half of the active call window of process_name for the circular red
        End Call button (bright red cluster R>200, G<75, B<75) and click its centroid.
        """
        bounds = cls._get_window_bounds(process_name)
        if not bounds or not pyautogui:
            return False
        wx, wy, ww, wh = bounds
        path = f"/tmp/jarvis_call_{process_name}.png"
        try:
            r = subprocess.run(
                ["screencapture", "-x", "-R", f"{wx},{wy},{ww},{wh}", path],
                capture_output=True, timeout=2
            )
            if r.returncode != 0 or not os.path.exists(path):
                return False
            im = Image.open(path).convert("RGB")
            iw, ih = im.size
            scale_x = iw / float(ww)
            scale_y = ih / float(wh)

            # Scan the lower 75% of the window for bright red End Call button pixels
            red_xs = []
            red_ys = []
            step = 4
            for y in range(int(ih * 0.20), ih, step):
                for x in range(int(iw * 0.15), int(iw * 0.85), step):
                    rv, gv, bv = im.getpixel((x, y))
                    if rv > 205 and gv < 75 and bv < 75:
                        red_xs.append(x)
                        red_ys.append(y)

            if len(red_xs) >= 12:
                avg_x = sum(red_xs) / len(red_xs)
                avg_y = sum(red_ys) / len(red_ys)
                click_x = int(wx + (avg_x / scale_x))
                click_y = int(wy + (avg_y / scale_y))
                pyautogui.click(click_x, click_y)
                logger.info(f"☎️ Clicked red End Call button in {process_name} at ({click_x}, {click_y})")
                return True
        except Exception as e:
            logger.debug(f"Red button scan error ({process_name}): {e}")
        return False

    @classmethod
    def cut_call(cls, platform: str = "") -> Tuple[bool, str]:
        """
        Cut / end / hang up an active call on WhatsApp, Telegram, or Discord.
        """
        plat = platform.lower().strip()

        if plat == "discord":
            return cls.leave_discord_voice()

        # Check which communication apps are running or frontmost
        target_apps = []
        if plat in ("whatsapp", "wa"):
            target_apps = ["WhatsApp"]
        elif plat in ("telegram", "tg"):
            target_apps = ["Telegram"]
        else:
            target_apps = ["WhatsApp", "Telegram"]

        for app in target_apps:
            bounds = cls._get_window_bounds(app)
            if not bounds:
                continue
            cls._activate_app(app, wait_sec=0.15)
            # 1. Try AX End Call / Leave / Decline button
            ax_script = f'''
            tell application "System Events"
                if exists (process "{app}") then
                    tell process "{app}"
                        repeat with w in windows
                            repeat with b in (every button of entire contents of w)
                                try
                                    set d to (description of b as text) & " " & (name of b as text) & " " & (help of b as text)
                                    if d contains "End" or d contains "Hang" or d contains "Leave" or d contains "Decline" or d contains "Disconnect" then
                                        click b
                                        return "ENDED_AX"
                                    end if
                                end try
                            end repeat
                        end repeat
                    end tell
                end if
            end tell
            return ""
            '''
            try:
                r = subprocess.run(["osascript", "-e", ax_script], capture_output=True, text=True, timeout=2.5)
                if "ENDED_AX" in r.stdout:
                    return True, f"Ended the {app} call, Boss."
            except Exception:
                pass

            # 2. Scan for the red End Call button in the window
            if cls._click_red_end_call_button_in_window(app):
                return True, f"Ended the {app} call, Boss."

        # 3. If no WhatsApp/Telegram call matched (or Discord is active), disconnect Discord voice
        if not plat and cls._get_window_bounds("Discord"):
            ok, msg = cls.leave_discord_voice()
            if ok:
                return True, msg

        return False, "Couldn't find an active call to end, Boss."
