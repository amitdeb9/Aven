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

logger = logging.getLogger("aven")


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
    DISCORD_DISCONNECT_OFFSET = (289, 158)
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
    def _find_discord_disconnect_coords(cls, bounds: Tuple[int, int, int, int]) -> Optional[Tuple[int, int]]:
        """
        Scan the Voice Connected panel area (x: wx + 265..310, y: wy + wh - 175..130)
        to pinpoint the exact center of the Disconnect phone icon.
        """
        try:
            wx, wy, ww, wh = bounds
            scan_w = min(ww, 340)
            scan_h = min(wh, 200)
            scan_x = wx
            scan_y = wy + wh - scan_h
            path = "/tmp/aven_discord_voice_panel.png"
            r = subprocess.run(
                ["screencapture", "-x", "-R", f"{scan_x},{scan_y},{scan_w},{scan_h}", path],
                capture_output=True, timeout=2
            )
            if r.returncode != 0 or not os.path.exists(path):
                return None
            im = Image.open(path).convert("RGB")
            iw, ih = im.size
            scale_x = iw / float(scan_w)
            scale_y = ih / float(scan_h)

            img_x1 = int(265 * scale_x)
            img_x2 = int(310 * scale_x)
            img_y1 = int((scan_h - 175) * scale_y)
            img_y2 = int((scan_h - 135) * scale_y)

            fg_xs, fg_ys = [], []
            for y in range(max(0, img_y1), min(ih, img_y2), 2):
                for x in range(max(0, img_x1), min(iw, img_x2), 2):
                    r, g, b = im.getpixel((x, y))
                    if (r > 130 and g > 130 and b > 130) or (r > 180 and g < 100 and b < 100):
                        fg_xs.append(x)
                        fg_ys.append(y)

            if len(fg_xs) >= 8:
                avg_x = sum(fg_xs) / len(fg_xs)
                avg_y = sum(fg_ys) / len(fg_ys)
                cx = int(scan_x + (avg_x / scale_x))
                cy = int(scan_y + (avg_y / scale_y))
                return (cx, cy)
        except Exception as e:
            logger.debug(f"Disconnect scan error: {e}")
        return None

    @classmethod
    def leave_discord_voice(cls) -> Tuple[bool, str]:
        """Leave / disconnect from the active Discord voice channel by clicking the Disconnect button."""
        if not cls._activate_app("Discord", wait_sec=0.2):
            return False, "Could not activate Discord, Boss."

        bounds = cls._get_window_bounds("Discord")
        if not bounds or not pyautogui:
            return False, "Could not find the Discord window to disconnect, Boss."

        wx, wy, ww, wh = bounds

        # 1. Try finding red End Call button (if on call screen)
        if cls._find_red_end_call_button(bounds, "Discord"):
            return True, "Left Discord voice channel, Boss."

        # 2. Try visual detection of the Disconnect icon on the Voice Connected bar
        coords = cls._find_discord_disconnect_coords(bounds)
        if coords:
            click_x, click_y = coords
            pyautogui.click(click_x, click_y)
            logger.info(f"📴 Clicked detected Discord Disconnect button at ({click_x}, {click_y})")
            return True, "Left Discord voice channel, Boss."

        # 3. Fallback to calibrated offset (289, 158)
        dx, dy = cls.DISCORD_DISCONNECT_OFFSET
        click_x = wx + dx
        click_y = wy + wh - dy
        pyautogui.click(click_x, click_y)
        logger.info(f"📴 Clicked Discord Disconnect button at offset ({click_x}, {click_y})")
        return True, "Left Discord voice channel, Boss."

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
            path = "/tmp/aven_discord_mute_check.png"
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
        if mute is not None:
            _, current_muted = cls._get_discord_voice_and_mute_state()
            if current_muted is not None and current_muted == mute:
                state_str = "already muted" if mute else "already unmuted"
                return True, f"Discord mic is {state_str}, Boss."

        if not cls._activate_app("Discord", wait_sec=0.12):
            return False, "Could not activate Discord, Boss."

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
        path = f"/tmp/aven_call_{process_name}.png"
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

        if plat in ("discord", "disc"):
            return cls.leave_discord_voice()

        # If platform not specified, check Discord first if running and in voice/call
        if not plat:
            d_bounds = cls._get_window_bounds("Discord")
            if d_bounds:
                # If Discord is running, check if Voice Connected panel exists
                if cls._find_discord_disconnect_coords(d_bounds) or cls._find_red_end_call_button(d_bounds, "Discord"):
                    logger.info("☎️ Detected active Discord voice connection — disconnecting")
                    return cls.leave_discord_voice()

        # Check which communication apps are running or frontmost
        target_apps = []
        if plat in ("whatsapp", "wa"):
            target_apps = ["WhatsApp"]
        elif plat in ("telegram", "tg"):
            target_apps = ["Telegram"]
        else:
            target_apps = ["WhatsApp", "Telegram", "Discord"]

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

        # 3. If Google Meet is requested or open, click Leave Call in Google Meet
        if plat in ("meet", "google meet") or not plat:
            ok_meet, msg_meet = cls.leave_google_meet()
            if ok_meet:
                return True, msg_meet

        # 4. If no WhatsApp/Telegram/Meet call matched (or Discord is active), disconnect Discord voice
        if not plat and cls._get_window_bounds("Discord"):
            ok, msg = cls.leave_discord_voice()
            if ok:
                return True, msg

        return False, "Couldn't find an active call to end, Boss."

    # ── Fast Window ID Lookup & Background Call Auto-Mute ─────

    _WINID_BIN = "/tmp/aven_winid"

    @classmethod
    def _ensure_winid_helper(cls) -> bool:
        if os.path.exists(cls._WINID_BIN) and os.access(cls._WINID_BIN, os.X_OK):
            return True
        src = """
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
int main(int argc, const char * argv[]) {
    @autoreleasepool {
        NSString *target = argc > 1 ? [NSString stringWithUTF8String:argv[1]] : @"Discord";
        CFArrayRef list = CGWindowListCopyWindowInfo(kCGWindowListOptionAll, kCGNullWindowID);
        for (NSDictionary *info in (__bridge NSArray *)list) {
            NSString *owner = info[(id)kCGWindowOwnerName];
            NSNumber *layer = info[(id)kCGWindowLayer];
            NSDictionary *bounds = info[(id)kCGWindowBounds];
            NSNumber *w = bounds[@"Width"], *h = bounds[@"Height"];
            if ([owner isEqualToString:target] && [layer intValue] == 0 && [w intValue] > 200 && [h intValue] > 200) {
                printf("%d,%d,%d,%d,%d\\n", [info[(id)kCGWindowNumber] intValue],
                       [bounds[@"X"] intValue], [bounds[@"Y"] intValue], [w intValue], [h intValue]);
                CFRelease(list);
                return 0;
            }
        }
        if (list) CFRelease(list);
    }
    return 1;
}
"""
        try:
            src_path = "/tmp/aven_winid.m"
            with open(src_path, "w") as f:
                f.write(src)
            subprocess.run(
                ["clang", "-O2", "-fobjc-arc", "-framework", "Foundation", "-framework", "CoreGraphics",
                 src_path, "-o", cls._WINID_BIN],
                check=True, capture_output=True, timeout=5
            )
            return True
        except Exception as e:
            logger.debug(f"winid helper build error: {e}")
            return False

    @classmethod
    def _get_window_id_and_bounds(cls, app_name: str) -> Optional[Tuple[int, int, int, int, int]]:
        """Return (wid, x, y, w, h) for app_name in <10ms using CoreGraphics."""
        if not cls._ensure_winid_helper():
            return None
        try:
            r = subprocess.run([cls._WINID_BIN, app_name], capture_output=True, text=True, timeout=1.0)
            if r.returncode == 0 and "," in r.stdout:
                parts = [int(x.strip()) for x in r.stdout.strip().split(",")]
                if len(parts) == 5:
                    return (parts[0], parts[1], parts[2], parts[3], parts[4])
        except Exception:
            pass
        return None

    @classmethod
    def _get_discord_voice_and_mute_state(cls) -> Tuple[bool, Optional[bool]]:
        """
        Inspect Discord's window buffer directly via WindowServer (screencapture -x -l <wid>),
        even if Discord is behind other windows!
        Returns (in_voice: bool, is_muted: Optional[bool]).
        """
        info = cls._get_window_id_and_bounds("Discord")
        if not info:
            return False, None
        wid, wx, wy, ww, wh = info
        path = "/tmp/aven_discord_bg.png"
        try:
            r = subprocess.run(["screencapture", "-x", "-l", str(wid), path], capture_output=True, timeout=1.5)
            if r.returncode != 0 or not os.path.exists(path):
                return False, None
            im = Image.open(path).convert("RGB")
            # screencapture -l adds symmetric shadow around the window (2x retina on macOS)
            scale = 2 if im.width > ww * 1.5 else 1
            shadow_x = max(0, (im.width - ww * scale) // 2)
            # Top shadow is 36px in 2x retina (18px in 1x)
            shadow_top = 18 * scale
            w_bottom = shadow_top + wh * scale

            # 1. Check "Voice Connected" green pixels in bottom-left voice panel (dx=35..200, dy=120..165)
            voice_crop = im.crop((
                shadow_x + 35 * scale,
                max(0, w_bottom - 165 * scale),
                min(im.width, shadow_x + 200 * scale),
                min(im.height, w_bottom - 120 * scale),
            ))
            green_count = 0
            for rv, gv, bv in voice_crop.getdata():
                if gv > 125 and (gv - rv) > 32 and (gv - bv) > 18:
                    green_count += 1
            in_voice = green_count >= 25

            # 2. Check red slash on Mute icon at (dx=168, dy=37)
            dx, dy = cls.DISCORD_MUTE_OFFSET
            mx = shadow_x + dx * scale
            my = w_bottom - dy * scale
            rad = 12 * scale
            mute_crop = im.crop((max(0, mx - rad), max(0, my - rad), min(im.width, mx + rad), min(im.height, my + rad)))
            red_count = 0
            for rv, gv, bv in mute_crop.getdata():
                if rv > 165 and gv < 100 and bv < 100:
                    red_count += 1
            is_muted = red_count >= (12 * scale)
            return in_voice, is_muted
        except Exception as e:
            logger.debug(f"Discord bg state check error: {e}")
            return False, None

    # ── Google Meet & Web Calls (Chrome / Brave) ──────────────

    @classmethod
    def set_google_meet_mute(cls, mute: Optional[bool] = True) -> Tuple[bool, str]:
        """
        Mute or unmute Google Meet (and Web WhatsApp / Web Telegram / Web Discord) tabs in Chrome
        without switching windows or accidentally toggling an already-muted mic!
        """
        if mute is True:
            # Click ONLY if microphone is currently ON ("Turn off microphone" / data-is-muted="false")
            js = (
                "(function(){"
                "var sel = '[aria-label*=\"Turn off microphone\" i], [data-tooltip*=\"Turn off microphone\" i], "
                "button[data-is-muted=\"false\"][aria-label*=\"microphone\" i], [aria-label=\"Mute\" i][aria-pressed=\"false\"]';"
                "var btn = document.querySelector(sel);"
                "if(btn){ btn.click(); return 'MUTED'; }"
                "var already = document.querySelector('[aria-label*=\"Turn on microphone\" i], button[data-is-muted=\"true\"][aria-label*=\"microphone\" i]');"
                "if(already){ return 'ALREADY_MUTED'; }"
                "return '';"
                "})()"
            )
        elif mute is False:
            # Click ONLY if microphone is currently OFF ("Turn on microphone" / data-is-muted="true")
            js = (
                "(function(){"
                "var sel = '[aria-label*=\"Turn on microphone\" i], [data-tooltip*=\"Turn on microphone\" i], "
                "button[data-is-muted=\"true\"][aria-label*=\"microphone\" i], [aria-label*=\"Unmute\" i]';"
                "var btn = document.querySelector(sel);"
                "if(btn){ btn.click(); return 'UNMUTED'; }"
                "var already = document.querySelector('[aria-label*=\"Turn off microphone\" i], button[data-is-muted=\"false\"][aria-label*=\"microphone\" i]');"
                "if(already){ return 'ALREADY_UNMUTED'; }"
                "return '';"
                "})()"
            )
        else:
            js = (
                "(function(){"
                "var btn = document.querySelector('[aria-label*=\"microphone\" i], [data-tooltip*=\"microphone\" i]');"
                "if(btn){ btn.click(); return 'TOGGLED'; }"
                "return '';"
                "})()"
            )

        escaped_js = js.replace("\\", "\\\\").replace('"', '\\"')
        script = f'''
        set resOut to ""
        tell application "System Events"
            if exists (process "Google Chrome") then
                tell application "Google Chrome"
                    repeat with w in windows
                        repeat with t in tabs of w
                            try
                                set u to URL of t
                                if (u contains "meet.google.com") or (u contains "discord.com") or (u contains "web.whatsapp.com") or (u contains "web.telegram.org") then
                                    set r to execute t javascript "{escaped_js}"
                                    if r is not "" then set resOut to r
                                end if
                            end try
                        end repeat
                    end repeat
                end tell
            end if
        end tell
        return resOut
        '''
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1.8)
            out = r.stdout.strip()
            if out in ("MUTED", "ALREADY_MUTED"):
                return True, "Muted Google Meet mic, Boss."
            if out in ("UNMUTED", "ALREADY_UNMUTED"):
                return True, "Unmuted Google Meet mic, Boss."
            if out == "TOGGLED":
                return True, "Toggled Google Meet mic, Boss."
        except Exception as e:
            logger.debug(f"set_google_meet_mute error: {e}")
        return False, "No active Google Meet tab found, Boss."

    @classmethod
    def leave_google_meet(cls) -> Tuple[bool, str]:
        """Click the 'Leave call' button in any active Google Meet tab in Chrome."""
        js = (
            "(function(){"
            "var btn = document.querySelector('[aria-label*=\"Leave call\" i], [data-tooltip*=\"Leave call\" i]');"
            "if(btn){ btn.click(); return 'LEFT_MEET'; }"
            "return '';"
            "})()"
        )
        escaped_js = js.replace("\\", "\\\\").replace('"', '\\"')
        script = f'''
        tell application "System Events"
            if exists (process "Google Chrome") then
                tell application "Google Chrome"
                    repeat with w in windows
                        repeat with t in tabs of w
                            try
                                if (URL of t) contains "meet.google.com" then
                                    set r to execute t javascript "{escaped_js}"
                                    if r is "LEFT_MEET" then return "LEFT_MEET"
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
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1.8)
            if "LEFT_MEET" in r.stdout:
                logger.info("📴 Left Google Meet call via DOM")
                return True, "Left Google Meet call, Boss."
        except Exception:
            pass
        return False, "No active Google Meet call found, Boss."

    # ── WhatsApp & Telegram Desktop Call Mute / Unmute ────────

    @classmethod
    def set_whatsapp_or_telegram_mute(cls, app_name: str, mute: bool = True) -> bool:
        """
        Mute or unmute an active call in WhatsApp.app or Telegram.app via System Events.
        Verifies an active call exists in the window ('End'/'Hang'/'Leave' button present)
        and only clicks 'Mute' (when mute=True) or 'Unmute' (when mute=False).
        """
        target_kw = "Unmute" if not mute else "Mute"
        avoid_kw = "________" if not mute else "Unmute"
        script = f'''
        tell application "System Events"
            if exists (process "{app_name}") then
                tell process "{app_name}"
                    repeat with w in windows
                        set hasCall to false
                        repeat with b in (every button of entire contents of w)
                            try
                                set d to (description of b as text) & " " & (name of b as text) & " " & (help of b as text)
                                if d contains "End" or d contains "Hang" or d contains "Leave" or d contains "Disconnect" then
                                    set hasCall to true
                                    exit repeat
                                end if
                            end try
                        end repeat
                        if hasCall then
                            repeat with b in (every button of entire contents of w)
                                try
                                    set d to (description of b as text) & " " & (name of b as text) & " " & (help of b as text)
                                    if (d contains "{target_kw}") and (d does not contain "{avoid_kw}") then
                                        click b
                                        return "DONE"
                                    end if
                                end try
                            end repeat
                        end if
                    end repeat
                end tell
            end if
        end tell
        return ""
        '''
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1.8)
            if "DONE" in r.stdout:
                logger.info(f"🔇 {'Muted' if mute else 'Unmuted'} active {app_name} call")
                return True
        except Exception:
            pass
        return False

    # ── Universal Auto-Mute When User Calls "Jarvis" ──────────

    @staticmethod
    def _screen_capture_allowed() -> bool:
        """Screen Recording already granted? Checks without showing macOS's permission prompt."""
        try:
            import Quartz
            return bool(Quartz.CGPreflightScreenCaptureAccess())
        except Exception:
            return False

    @classmethod
    def auto_mute_all_active_calls(cls) -> list:
        """
        Immediately mute any active, unmuted microphone across:
          1. Discord (only if in a voice channel OR unmuted in Discord)
          2. Google Meet / Web Calls in Chrome
          3. WhatsApp Desktop & Telegram Desktop active calls
        Never unmutes an already-muted mic!
        Returns list of platforms that were muted.
        """
        muted_platforms = []

        # 1. Google Meet / Chrome web calls (runs in background via DOM JS, <50ms)
        try:
            ok_meet, _ = cls.set_google_meet_mute(mute=True)
            if ok_meet:
                muted_platforms.append("Google Meet")
        except Exception:
            pass

        # 2-3 read call windows with screen captures. On every "Hey Aven" that must never make macOS
        # ask for Screen Recording: without the permission already given, skip them quietly.
        if not cls._screen_capture_allowed():
            if muted_platforms:
                logger.info(f"🔇 Auto-muted active call mic(s) on wake: {', '.join(muted_platforms)}")
            return muted_platforms

        # 2. Discord (check window buffer in background first!)
        try:
            in_voice, is_muted = cls._get_discord_voice_and_mute_state()
            if in_voice and is_muted is False:
                # User is in a Discord voice call and their Discord mic is ON -> mute it immediately!
                cls.set_discord_mute(mute=True)
                muted_platforms.append("Discord")
        except Exception as e:
            logger.debug(f"Auto-mute Discord check error: {e}")

        # 3. WhatsApp & Telegram Desktop active calls
        for app in ("WhatsApp", "Telegram"):
            try:
                if cls._get_window_id_and_bounds(app):
                    if cls.set_whatsapp_or_telegram_mute(app, mute=True):
                        muted_platforms.append(app)
            except Exception:
                pass

        if muted_platforms:
            logger.info(f"🔇 Auto-muted active call mic(s) on wake: {', '.join(muted_platforms)}")
        return muted_platforms

    @classmethod
    def set_any_call_mute(cls, mute: bool, platform: str = "") -> Tuple[bool, str]:
        """Explicit voice command handler for 'Hey Aven, mute mic' / 'Hey Aven, unmute mic' across all apps."""
        p = platform.lower().strip()
        if p in ("meet", "google meet"):
            return cls.set_google_meet_mute(mute)
        if p in ("whatsapp", "wa"):
            ok = cls.set_whatsapp_or_telegram_mute("WhatsApp", mute)
            return (True, f"{'Muted' if mute else 'Unmuted'} WhatsApp mic, Boss.") if ok else (False, "No active WhatsApp call found, Boss.")
        if p in ("telegram", "tg"):
            ok = cls.set_whatsapp_or_telegram_mute("Telegram", mute)
            return (True, f"{'Muted' if mute else 'Unmuted'} Telegram mic, Boss.") if ok else (False, "No active Telegram call found, Boss.")
        if p == "discord":
            return cls.set_discord_mute(mute)

        # No specific platform named: try Google Meet, WhatsApp, Telegram, and Discord
        done_any = []
        ok_m, _ = cls.set_google_meet_mute(mute)
        if ok_m:
            done_any.append("Google Meet")
        for app in ("WhatsApp", "Telegram"):
            if cls._get_window_id_and_bounds(app) and cls.set_whatsapp_or_telegram_mute(app, mute):
                done_any.append(app)
        if cls._get_window_id_and_bounds("Discord"):
            ok_d, msg_d = cls.set_discord_mute(mute)
            if ok_d:
                done_any.append("Discord")
        if done_any:
            action_word = "Muted" if mute else "Unmuted"
            return True, f"{action_word} mic on {', '.join(done_any)}, Boss."
        return cls.set_discord_mute(mute)


