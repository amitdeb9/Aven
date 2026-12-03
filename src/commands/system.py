"""System commands: settings panes, Wi-Fi/Bluetooth, volume, power, folders, Mac information."""

import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from src.commands.registry import (
    NUM, Command, Context, add, as_quote, command, fmt_num, osa, permission_hint, sh, to_number,
)

CAT_SETTINGS = "System Settings"
CAT_SYSTEM = "System Controls"
CAT_INFO = "Mac Information"
CAT_FILES = "Folders & Files"

# ── System Settings panes (ids verified against /System/Library/ExtensionKit/Extensions) ──

_PANES: Dict[str, Tuple[str, List[str]]] = {
    # id: (pane identifier, spoken names)
    "wifi": ("com.apple.wifi-settings-extension", ["wi-?fi", "wi fi", "wireless"]),
    "bluetooth": ("com.apple.BluetoothSettings", ["bluetooth"]),
    "network": ("com.apple.Network-Settings.extension", ["network"]),
    "vpn": ("com.apple.NetworkExtensionSettingsUI.NESettingsUIExtension", ["vpn"]),
    "notifications": ("com.apple.Notifications-Settings.extension", ["notifications?"]),
    "sound": ("com.apple.Sound-Settings.extension", ["sound", "audio", "speaker", "volume"]),
    "focus": ("com.apple.Focus-Settings.extension", ["focus", "do not disturb"]),
    "screen_time": ("com.apple.Screen-Time-Settings.extension", ["screen time"]),
    "general": ("com.apple.systempreferences.GeneralSettings", ["general"]),
    "appearance": ("com.apple.Appearance-Settings.extension", ["appearance", "theme"]),
    "accessibility": ("com.apple.Accessibility-Settings.extension", ["accessibility"]),
    "control_center": ("com.apple.ControlCenter-Settings.extension", ["control cent(?:er|re)", "menu bar"]),
    "siri": ("com.apple.Siri-Settings.extension", ["siri"]),
    "spotlight": ("com.apple.Spotlight-Settings.extension", ["spotlight"]),
    "privacy": ("com.apple.settings.PrivacySecurity.extension", ["privacy", "security", "privacy and security"]),
    "desktop_dock": ("com.apple.Desktop-Settings.extension", ["dock", "desktop and dock", "desktop"]),
    "displays": ("com.apple.Displays-Settings.extension", ["displays?", "monitor", "screen", "resolution"]),
    "wallpaper": ("com.apple.Wallpaper-Settings.extension", ["wallpaper", "background", "screen ?saver"]),
    "battery": ("com.apple.Battery-Settings.extension", ["battery", "power", "energy"]),
    "lock_screen": ("com.apple.Lock-Screen-Settings.extension", ["lock screen"]),
    "touch_id": ("com.apple.Touch-ID-Settings.extension", ["touch id", "fingerprint", "password"]),
    "users": ("com.apple.Users-Groups-Settings.extension", ["users?", "users and groups", "accounts?"]),
    "internet_accounts": ("com.apple.Internet-Accounts-Settings.extension", ["internet accounts?", "mail accounts?"]),
    "game_center": ("com.apple.Game-Center-Settings.extension", ["game cent(?:er|re)"]),
    "keyboard": ("com.apple.Keyboard-Settings.extension", ["keyboard", "shortcuts?", "dictation"]),
    "mouse": ("com.apple.Mouse-Settings.extension", ["mouse"]),
    "trackpad": ("com.apple.Trackpad-Settings.extension", ["track ?pad"]),
    "printers": ("com.apple.Print-Scan-Settings.extension", ["printers?", "printers and scanners", "scanners?"]),
    "software_update": ("com.apple.Software-Update-Settings.extension", ["software updates?", "updates?", "mac ?os updates?"]),
    "storage": ("com.apple.settings.Storage", ["storage"]),
    "about": ("com.apple.SystemProfiler.AboutExtension", ["about", "about this mac"]),
    "date_time": ("com.apple.Date-Time-Settings.extension", ["date and time", "time zone", "clock"]),
    "language": ("com.apple.Localization-Settings.extension", ["language", "language and region", "region"]),
    "sharing": ("com.apple.Sharing-Settings.extension", ["sharing", "file sharing", "screen sharing"]),
    "airdrop": ("com.apple.AirDrop-Handoff-Settings.extension", ["airdrop", "handoff", "airplay"]),
    "time_machine": ("com.apple.Time-Machine-Settings.extension", ["time machine", "backup"]),
    "startup_disk": ("com.apple.Startup-Disk-Settings.extension", ["startup disk"]),
    "login_items": ("com.apple.LoginItems-Settings.extension", ["login items?", "startup items?", "startup apps?"]),
    "apple_id": ("com.apple.systempreferences.AppleIDSettings", ["apple id", "apple account", "icloud"]),
    "family": ("com.apple.Family-Settings.extension", ["family", "family sharing"]),
    "wallet": ("com.apple.WalletSettingsExtension", ["wallet", "apple pay"]),
    "transfer_reset": ("com.apple.Transfer-Reset-Settings.extension", ["transfer or reset", "reset"]),
    "headphones": ("com.apple.HeadphoneSettings", ["headphones?", "airpods"]),
    "game_controllers": ("com.apple.Game-Controller-Settings.extension", ["game controllers?", "controllers?"]),
}


def open_settings_pane(pane_id: str) -> bool:
    return subprocess.run(["open", f"x-apple.systempreferences:{pane_id}"],
                          capture_output=True, timeout=5).returncode == 0


_PANE_EXAMPLES = {
    "wifi": "wifi", "desktop_dock": "dock", "date_time": "date and time", "printers": "printer",
    "transfer_reset": "reset", "game_controllers": "game controller", "displays": "display",
    "notifications": "notification", "users": "users", "headphones": "headphones",
    "internet_accounts": "internet accounts", "login_items": "login items",
}


def _register_panes() -> None:
    for key, (pane, names) in _PANES.items():
        alt = "|".join(names)
        label = key.replace("_", " ")
        patterns = [
            rf"(?:open|show|go to|launch|bring up) (?:the |my )?(?:{alt}) (?:settings|preferences|options|setting)",
            rf"(?:open |show |go to )?(?:system )?(?:settings|preferences) (?:for|of) (?:the |my )?(?:{alt})",
            rf"(?:{alt}) (?:settings|preferences)",
        ]

        def handler(ctx: Context, m: "re.Match", pane=pane, label=label) -> str:
            return f"Opening {label} settings." if open_settings_pane(pane) else f"I couldn't open {label} settings."

        example = f"open {_PANE_EXAMPLES.get(key, label)} settings"
        add(Command(f"settings.{key}", CAT_SETTINGS, f"Open {label.title()} in System Settings",
                    [re.compile(p) for p in patterns], handler, [example]))


_register_panes()


# ── Wi-Fi / Bluetooth ──

def _wifi_device() -> str:
    ok, out = sh(["networksetup", "-listallhardwareports"], timeout=4)
    hit = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\nDevice: (\w+)", out)
    return hit.group(1) if hit else "en0"


_ON = r"(?:turn on|switch on|enable|start|activate|connect)"
_OFF = r"(?:turn off|switch off|disable|stop|deactivate|disconnect|kill)"
_WIFI = r"(?:the |my )?(?:wi-?fi|wi fi|wireless)"
_BT = r"(?:the |my )?bluetooth"


@command("system.wifi_on", CAT_SYSTEM, "Turn Wi-Fi on",
         [rf"{_ON} {_WIFI}", rf"turn {_WIFI} on", rf"{_WIFI} on"], ["turn on wifi", "wifi on"])
def _wifi_on(ctx: Context, m: "re.Match") -> str:
    ok, _ = sh(["networksetup", "-setairportpower", _wifi_device(), "on"])
    return "Wi-Fi is on." if ok else "I couldn't turn Wi-Fi on."


@command("system.wifi_off", CAT_SYSTEM, "Turn Wi-Fi off",
         [rf"{_OFF} {_WIFI}", rf"turn {_WIFI} off", rf"{_WIFI} off"], ["turn off wifi", "wifi off"])
def _wifi_off(ctx: Context, m: "re.Match") -> str:
    ok, _ = sh(["networksetup", "-setairportpower", _wifi_device(), "off"])
    return "Wi-Fi is off." if ok else "I couldn't turn Wi-Fi off."


def _blueutil() -> Optional[str]:
    return shutil.which("blueutil") or next(
        (p for p in ("/opt/homebrew/bin/blueutil", "/usr/local/bin/blueutil") if os.path.exists(p)), None)


def _bluetooth(power: bool) -> str:
    tool = _blueutil()
    word = "on" if power else "off"
    if tool:
        ok, _ = sh([tool, "--power", "1" if power else "0"])
        if ok:
            return f"Bluetooth is {word}."
    open_settings_pane(_PANES["bluetooth"][0])
    return f"I opened Bluetooth settings so you can switch it {word}."


@command("system.bluetooth_on", CAT_SYSTEM, "Turn Bluetooth on",
         [rf"{_ON} {_BT}", rf"turn {_BT} on", rf"{_BT} on"], ["turn on bluetooth", "bluetooth on"])
def _bt_on(ctx: Context, m: "re.Match") -> str:
    return _bluetooth(True)


@command("system.bluetooth_off", CAT_SYSTEM, "Turn Bluetooth off",
         [rf"{_OFF} {_BT}", rf"turn {_BT} off", rf"{_BT} off"], ["turn off bluetooth", "bluetooth off"])
def _bt_off(ctx: Context, m: "re.Match") -> str:
    return _bluetooth(False)


def _paired_devices(tool: str) -> Optional[List[dict]]:
    """Paired devices from blueutil; None when it can't answer (macOS hasn't granted it Bluetooth access)."""
    try:
        ok, out = sh([tool, "--paired", "--format", "json"], timeout=4)
        return json.loads(out) if ok else None
    except (subprocess.TimeoutExpired, ValueError):
        return None


@command("system.bluetooth_devices", CAT_SYSTEM, "List paired Bluetooth devices",
         [r"(?:list|show|what are)(?: my| the)? (?:paired |connected )?bluetooth devices",
          r"what(?: is| s)? connected (?:to|via|over) bluetooth"],
         ["list bluetooth devices"])
def _bt_devices(ctx: Context, m: "re.Match") -> str:
    tool = _blueutil()
    if not tool:
        open_settings_pane(_PANES["bluetooth"][0])
        return "I opened Bluetooth settings where your devices are listed."
    devices = _paired_devices(tool)
    if devices is None:
        open_settings_pane(_PANES["bluetooth"][0])
        return "I couldn't read Bluetooth directly, so I opened Bluetooth settings where your devices are listed."
    if not devices:
        return "No paired Bluetooth devices."
    connected = [d.get("name") or "unnamed" for d in devices if d.get("connected")]
    names = [d.get("name") or "unnamed" for d in devices][:6]
    tail = f" Connected now: {', '.join(connected)}." if connected else " None are connected right now."
    return f"Paired devices: {', '.join(names)}.{tail}"


@command("system.bluetooth_connect", CAT_SYSTEM, "Connect or disconnect a paired Bluetooth device by name",
         [r"(?P<verb>connect|disconnect)(?: to| from)?(?: my| the)? (?P<name>.+?)(?: (?:via|on|over|to|from) bluetooth)?"],
         ["connect to my airpods", "disconnect my headphones"],
         when=lambda m: bool(re.search(r"airpods?|headphones?|headset|speaker|earbuds?|buds|beats|keyboard|mouse|trackpad|bluetooth",
                                       m.group(0))) and "discord" not in m.group(0))
def _bt_connect(ctx: Context, m: "re.Match") -> str:
    tool = _blueutil()
    if not tool:
        open_settings_pane(_PANES["bluetooth"][0])
        return "I opened Bluetooth settings so you can pick the device."
    devices = _paired_devices(tool)
    if devices is None:
        open_settings_pane(_PANES["bluetooth"][0])
        return "I couldn't reach Bluetooth directly, so I opened Bluetooth settings for you."
    wanted = m.group("name").lower()
    words = [w for w in re.split(r"\W+", wanted) if len(w) > 2]
    best = next((d for d in devices if any(w in (d.get("name") or "").lower() for w in words)), None)
    if not best:
        return f"I couldn't find a paired device called {wanted}."
    connect = m.group("verb") == "connect"
    ok, _ = sh([tool, "--connect" if connect else "--disconnect", best["address"]], timeout=15)
    if not ok:
        return f"I couldn't {'connect to' if connect else 'disconnect'} {best.get('name')}."
    return f"{'Connected to' if connect else 'Disconnected'} {best.get('name')}."


# ── Volume ──

def _volume_settings() -> Dict[str, str]:
    ok, out = osa("get volume settings")
    return dict(part.split(":", 1) for part in out.replace(" ", "").split(",") if ":" in part) if ok else {}


def set_volume(level: float) -> str:
    level = max(0, min(100, int(round(level))))
    ok, _ = osa(f"set volume output volume {level}\nset volume output muted false")
    return f"Volume set to {level} percent." if ok else "I couldn't change the volume."


@command("system.volume_max", CAT_SYSTEM, "Set the volume to maximum",
         [r"(?:max(?:imum)?|full) volume", r"(?:set |turn )?(?:the )?volume (?:to |at )?(?:max(?:imum)?|full|the max(?:imum)?|all the way up)",
          r"max(?:imize)? (?:the )?volume", r"turn (?:the )?volume all the way up"],
         ["max volume", "volume to maximum"])
def _volume_max(ctx: Context, m: "re.Match") -> str:
    return set_volume(100)


@command("system.volume_half", CAT_SYSTEM, "Set the volume to half",
         [r"(?:set |turn )?(?:the )?volume (?:to |at )?(?:half|halfway|medium|the middle)", r"half volume", r"medium volume"],
         ["volume to half", "medium volume"])
def _volume_half(ctx: Context, m: "re.Match") -> str:
    return set_volume(50)


@command("system.volume_low", CAT_SYSTEM, "Set the volume low",
         [r"(?:set |turn )?(?:the )?volume (?:to |at )?(?:low|minimum|min|the minimum)", r"(?:low|minimum|min) volume"],
         ["low volume", "volume to minimum"])
def _volume_low(ctx: Context, m: "re.Match") -> str:
    return set_volume(10)


@command("system.volume_set", CAT_SYSTEM, "Set the volume to an exact level",
         [rf"(?:set|change|turn|put|make)(?: the| my)? (?:volume|sound)(?: level)? (?:to|at) (?P<n>{NUM}(?: {NUM})?)(?: percent)?",
          rf"(?:volume|sound) (?:to |at )?(?P<n>{NUM}(?: {NUM})?)(?: percent)?"],
         ["set volume to 50", "volume 30 percent"])
def _volume_set(ctx: Context, m: "re.Match") -> str:
    return set_volume(to_number(m.group("n")))


@command("system.volume_by", CAT_SYSTEM, "Raise or lower the volume by an amount",
         [rf"(?P<dir>increase|raise|turn up|decrease|lower|reduce|turn down)(?: the| my)? (?:volume|sound) by (?P<n>{NUM}(?: {NUM})?)(?: percent)?",
          rf"(?:volume|sound) (?P<dir>up|down) (?:by )?(?P<n>{NUM}(?: {NUM})?)(?: percent)?"],
         ["increase volume by 20", "volume down 10"])
def _volume_by(ctx: Context, m: "re.Match") -> str:
    current = int(_volume_settings().get("outputvolume", "50") or 50)
    up = m.group("dir") in ("increase", "raise", "turn up", "up")
    return set_volume(current + (1 if up else -1) * to_number(m.group("n")))


@command("system.volume_get", CAT_SYSTEM, "Tell the current volume",
         [r"what is (?:the |my )?(?:current )?volume(?: level)?(?: at| set to)?", r"how loud is (?:it|the volume|my mac)",
          r"(?:current |check (?:the )?)volume(?: level)?", r"volume level"],
         ["what is the volume", "volume level"])
def _volume_get(ctx: Context, m: "re.Match") -> str:
    settings = _volume_settings()
    if not settings:
        return "I couldn't read the volume."
    if settings.get("outputmuted") == "true":
        return f"The sound is muted. The level is {settings.get('outputvolume', '0')} percent."
    return f"Volume is at {settings.get('outputvolume', '0')} percent."


@command("system.mic_volume", CAT_SYSTEM, "Set the microphone input level",
         [rf"(?:set|change)(?: the| my)? (?:mic|microphone|input) (?:volume|level|gain) (?:to|at) (?P<n>{NUM}(?: {NUM})?)(?: percent)?"],
         ["set microphone volume to 80"])
def _mic_volume(ctx: Context, m: "re.Match") -> str:
    level = max(0, min(100, int(to_number(m.group("n")))))
    ok, _ = osa(f"set volume input volume {level}")
    return f"Microphone level set to {level} percent." if ok else "I couldn't change the microphone level."


# ── Power, display, dock ──

def lock_screen() -> str:
    ok, out = osa('tell application "System Events" to keystroke "q" using {control down, command down}')
    if ok:
        return "Locking the screen."
    # No Mac Control permission: sleeping the display locks when a password is required on wake
    sh(["pmset", "displaysleepnow"])
    return "I turned the display off. " + (permission_hint(out) or "")


@command("system.display_off", CAT_SYSTEM, "Turn the display off",
         [r"(?:turn off|switch off|sleep)(?: the| my)? (?:display|screen|monitor)", r"turn (?:the |my )?(?:display|screen|monitor) off",
          r"(?:display|screen) off"],
         ["turn off the display", "screen off"])
def _display_off(ctx: Context, m: "re.Match") -> str:
    ok, _ = sh(["pmset", "displaysleepnow"])
    return "Display off." if ok else "I couldn't turn the display off."


@command("system.screensaver", CAT_SYSTEM, "Start the screen saver",
         [r"(?:start|show|run|launch|turn on|open|activate)(?: the| my)? screen ?saver", r"screen ?saver"],
         ["start screen saver"])
def _screensaver(ctx: Context, m: "re.Match") -> str:
    ok, _ = sh(["open", "-a", "ScreenSaverEngine"])
    return "Starting the screen saver." if ok else "I couldn't start the screen saver."


_MAC = r"(?:the |my |this )?(?:mac|macbook|computer|laptop|system|pc|machine)"


def _power_event(verb: str) -> str:
    ok, out = osa(f'tell application "System Events" to {verb}')
    return "" if ok else (permission_hint(out) or "macOS didn't let me do that.")


@command("system.restart", CAT_SYSTEM, "Restart the Mac (asks first)",
         [rf"(?:restart|reboot) {_MAC}", r"restart|reboot"], ["restart my mac"],
         confirm="Restart your Mac now? Unsaved work may be lost.", needs="automation")
def _restart(ctx: Context, m: "re.Match") -> str:
    return _power_event("restart") or "Restarting."


@command("system.shutdown", CAT_SYSTEM, "Shut the Mac down (asks first)",
         [rf"(?:shut ?down|power off|turn off|switch off) {_MAC}", r"shut ?down|power off"], ["shut down my mac"],
         confirm="Shut down your Mac now? Unsaved work may be lost.", needs="automation")
def _shutdown(ctx: Context, m: "re.Match") -> str:
    return _power_event("shut down") or "Shutting down."


@command("system.logout", CAT_SYSTEM, "Log out of the Mac (asks first)",
         [r"(?:log|sign) ?(?:out|off)(?: of)?(?: (?:the |my |this )?(?:mac|macbook|computer|laptop|account))?", r"log me out"],
         ["log out"], confirm="Log out now? Unsaved work may be lost.", needs="automation")
def _logout(ctx: Context, m: "re.Match") -> str:
    return _power_event("log out") or "Logging out."


def _stop_caffeinate(state: Dict) -> bool:
    proc = state.pop("caffeinate", None)
    if proc is not None and proc.poll() is None:
        proc.terminate()
        return True
    return False


@command("system.keep_awake", CAT_SYSTEM, "Keep the Mac awake for a while (default one hour)",
         [rf"(?:keep|stay)(?: (?:the|my|this) (?:mac|macbook|computer|laptop|screen|display))? (?:awake|on)(?: for (?P<n>{NUM}(?: {NUM})?) (?P<unit>minutes?|mins?|hours?|hrs?))?",
          rf"(?:dont|do not|never) (?:go to )?sleep(?: for (?P<n>{NUM}(?: {NUM})?) (?P<unit>minutes?|mins?|hours?|hrs?))?",
          rf"(?:caffeinate|no sleep|stay awake)(?: for (?P<n>{NUM}(?: {NUM})?) (?P<unit>minutes?|mins?|hours?|hrs?))?"],
         ["keep my mac awake for 2 hours", "stay awake"])
def _keep_awake(ctx: Context, m: "re.Match") -> str:
    amount = to_number(m.group("n")) if m.group("n") else 1.0
    unit = m.group("unit") or "hour"
    seconds = int(amount * (3600 if unit.startswith("h") else 60))
    seconds = max(60, min(seconds, 24 * 3600))
    _stop_caffeinate(ctx.state)
    ctx.state["caffeinate"] = subprocess.Popen(["caffeinate", "-d", "-i", "-t", str(seconds)])
    label = f"{fmt_num(seconds / 3600)} hour{'s' if seconds != 3600 else ''}" if seconds >= 3600 else f"{seconds // 60} minutes"
    return f"I'll keep your Mac awake for {label}."


@command("system.allow_sleep", CAT_SYSTEM, "Stop keeping the Mac awake",
         [r"(?:stop|cancel|end) (?:keeping (?:the |my |this )?(?:mac|macbook|computer|laptop|screen) awake|staying awake|caffeinate)",
          r"(?:allow|let)(?: (?:the|my|this) (?:mac|macbook|computer|laptop))?(?: to)? sleep(?: again)?", r"you can sleep(?: now)?"],
         ["stop keeping my mac awake", "allow sleep"])
def _allow_sleep(ctx: Context, m: "re.Match") -> str:
    return "Your Mac can sleep again." if _stop_caffeinate(ctx.state) else "I wasn't keeping your Mac awake."


def _dock_autohide(value: str) -> str:
    ok, out = osa(f'tell application "System Events" to set autohide of dock preferences to {value}')
    return "" if ok else (permission_hint(out) or "I couldn't change the Dock.")


@command("system.dock_hide", CAT_SYSTEM, "Hide the Dock automatically",
         [r"hide (?:the |my )?dock", r"(?:turn on|enable) dock (?:auto ?hide|hiding)", r"auto ?hide (?:the )?dock"], ["hide the dock"],
         needs="automation")
def _dock_hide(ctx: Context, m: "re.Match") -> str:
    return _dock_autohide("true") or "The Dock now hides itself."


@command("system.dock_show", CAT_SYSTEM, "Keep the Dock always visible",
         [r"(?:show|unhide|bring back) (?:the |my )?dock", r"(?:turn off|disable) dock (?:auto ?hide|hiding)"], ["show the dock"],
         needs="automation")
def _dock_show(ctx: Context, m: "re.Match") -> str:
    return _dock_autohide("false") or "The Dock stays visible."


@command("system.hidden_files", CAT_FILES, "Show or hide hidden files in Finder",
         [r"(?P<verb>show|hide|toggle)(?: the| my| all)? hidden files", r"(?P<verb>show|hide) dot ?files"],
         ["show hidden files", "hide hidden files"])
def _hidden_files(ctx: Context, m: "re.Match") -> str:
    verb = m.group("verb")
    if verb == "toggle":
        _, current = sh(["defaults", "read", "com.apple.finder", "AppleShowAllFiles"])
        show = current.strip().lower() not in ("1", "true", "yes")
    else:
        show = verb == "show"
    sh(["defaults", "write", "com.apple.finder", "AppleShowAllFiles", "-bool", "true" if show else "false"])
    sh(["killall", "Finder"])
    return "Hidden files are visible in Finder." if show else "Hidden files are hidden again."


@command("system.eject", CAT_FILES, "Eject all external disks",
         [r"eject(?: all)?(?: the| my)?(?: external)? (?:disks?|drives?|usb|volumes?)(?: drives?)?", r"eject (?:everything|all)"],
         ["eject all disks"], needs="automation")
def _eject(ctx: Context, m: "re.Match") -> str:
    ok, out = osa('tell application "Finder" to eject (every disk whose ejectable is true)', timeout=20)
    return "Ejected the external disks." if ok else (permission_hint(out) or "I couldn't eject the disks.")


# ── Screenshots ──

def _shot_path() -> str:
    return os.path.join(os.path.expanduser("~/Desktop"), f"Screenshot_{datetime.now():%Y-%m-%d_%H-%M-%S}.png")


@command("system.screenshot_clipboard", CAT_SYSTEM, "Take a screenshot straight to the clipboard",
         [r"(?:take (?:a )?)?screenshot (?:to|into|in) (?:the |my )?clipboard", r"copy (?:a )?screenshot(?: to (?:the )?clipboard)?",
          r"copy (?:the |my )?screen(?: to (?:the )?clipboard)?"],
         ["screenshot to clipboard"])
def _shot_clipboard(ctx: Context, m: "re.Match") -> str:
    ok, _ = sh(["screencapture", "-c", "-x"], timeout=8)
    return "Screenshot copied to the clipboard." if ok else "I couldn't take a screenshot."


@command("system.screenshot_area", CAT_SYSTEM, "Screenshot an area you drag with the mouse",
         [r"(?:take (?:a )?)?(?:screenshot|capture|snip)(?: of)? (?:an? |the )?(?:area|selection|region|part|portion)(?: of (?:the |my )?screen)?",
          r"(?:area|selection|partial|region) screenshot", r"snip(?:ping tool)?"],
         ["screenshot an area", "area screenshot"])
def _shot_area(ctx: Context, m: "re.Match") -> str:
    path = _shot_path()
    subprocess.Popen(["screencapture", "-i", path])
    return "Drag to select the area. It will be saved to your Desktop."


@command("system.screenshot_window", CAT_SYSTEM, "Screenshot one window you click",
         [r"(?:take (?:a )?)?(?:screenshot|capture)(?: of)? (?:a |the |this )?window", r"window screenshot"],
         ["screenshot this window"])
def _shot_window(ctx: Context, m: "re.Match") -> str:
    path = _shot_path()
    subprocess.Popen(["screencapture", "-i", "-W", path])
    return "Click the window to capture. It will be saved to your Desktop."


@command("system.screenshot_delayed", CAT_SYSTEM, "Take a screenshot after a countdown",
         [rf"(?:take (?:a )?)?screenshot (?:in|after) (?P<n>{NUM}) seconds?", rf"(?:delayed|timed) screenshot"],
         ["screenshot in 5 seconds"])
def _shot_delayed(ctx: Context, m: "re.Match") -> str:
    delay = int(to_number(m.groupdict().get("n") or "5") or 5)
    delay = max(1, min(delay, 60))
    subprocess.Popen(["screencapture", "-x", "-T", str(delay), _shot_path()])
    return f"Taking a screenshot in {delay} seconds."


@command("system.open_last_screenshot", CAT_FILES, "Open the most recent screenshot",
         [r"(?:open|show)(?: me)?(?: the| my)? (?:last|latest|newest|most recent|recent) screenshot"],
         ["open the last screenshot"])
def _open_last_shot(ctx: Context, m: "re.Match") -> str:
    newest = _newest(os.path.expanduser("~/Desktop"), lambda n: n.lower().startswith(("screenshot", "screen shot")))
    if not newest:
        return "I couldn't find a screenshot on your Desktop."
    sh(["open", newest])
    return "Opening your latest screenshot."


# ── Folders ──

def _home() -> str:
    return os.path.expanduser("~")


# name: (path relative to the home folder, or absolute), spoken names
_FOLDERS: Dict[str, Tuple[str, List[str]]] = {
    "downloads": ("Downloads", ["downloads?"]),
    "documents": ("Documents", ["documents?", "docs"]),
    "desktop": ("Desktop", ["desktop"]),
    "home": ("", ["home", "user"]),
    "applications": ("/Applications", ["applications?", "apps"]),
    "pictures": ("Pictures", ["pictures?", "photos", "images"]),
    "movies": ("Movies", ["movies?", "videos?"]),
    "music": ("Music", ["music"]),
    "icloud": ("Library/Mobile Documents/com~apple~CloudDocs", ["icloud(?: drive)?"]),
    "utilities": ("/System/Applications/Utilities", ["utilities"]),
    "library": ("Library", ["library"]),
}


def folder_path(key: str) -> str:
    rel = _FOLDERS[key][0]
    return rel if rel.startswith("/") else os.path.join(_home(), rel) if rel else _home()


def _register_folders() -> None:
    for key, (_, names) in _FOLDERS.items():
        alt = "|".join(names)
        optional_folder = key in ("downloads", "documents", "icloud", "utilities", "library")
        tail = r"(?: folder| directory)?" if optional_folder else r" (?:folder|directory)"
        patterns = [
            rf"(?:open|show|go to|take me to)(?: me)?(?: the| my)? (?:{alt}){tail}(?: in finder)?",
            rf"(?:{alt}) (?:folder|directory)",
        ]

        def handler(ctx: Context, m: "re.Match", key=key) -> str:
            path = folder_path(key)
            if not os.path.isdir(path):
                return f"I couldn't find your {key} folder."
            sh(["open", path])
            return f"Opening {key}."

        add(Command(f"folders.{key}", CAT_FILES, f"Open the {key.title()} folder in Finder",
                    [re.compile(p) for p in patterns], handler, [f"open {key} folder"]))


_register_folders()


@command("folders.trash", CAT_FILES, "Open the Trash", [r"(?:open|show)(?: me)?(?: the| my)? (?:trash|bin|recycle bin)(?: folder)?"],
         ["open the trash"], needs="automation")
def _open_trash(ctx: Context, m: "re.Match") -> str:
    ok, out = osa('tell application "Finder"\nopen trash\nactivate\nend tell')
    return "Opening the Trash." if ok else (permission_hint(out) or "I couldn't open the Trash.")


@command("folders.airdrop", CAT_FILES, "Open AirDrop", [r"(?:open|show|start|launch) airdrop", r"airdrop"], ["open airdrop"])
def _airdrop(ctx: Context, m: "re.Match") -> str:
    ok, _ = sh(["open", "/System/Library/CoreServices/Finder.app/Contents/Applications/AirDrop.app"])
    return "Opening AirDrop." if ok else "I couldn't open AirDrop."


@command("folders.new_finder_window", CAT_FILES, "Open a new Finder window",
         [r"(?:open |make )?(?:a )?new finder window", r"open finder window"], ["new finder window"], needs="automation")
def _new_finder(ctx: Context, m: "re.Match") -> str:
    ok, out = osa('tell application "Finder"\nmake new Finder window\nactivate\nend tell')
    return "New Finder window." if ok else (permission_hint(out) or "I couldn't open a Finder window.")


def _place(word: Optional[str]) -> str:
    word = (word or "desktop").strip()
    for key, (_, names) in _FOLDERS.items():
        if any(re.fullmatch(n, word) for n in names):
            return folder_path(key)
    return os.path.join(_home(), "Desktop")


_PLACE = r"(?: (?:on|in|inside|at|to)(?: the| my)? (?P<place>desktop|documents?|downloads?|home|pictures?|movies?|music)(?: folder)?)?"


@command("folders.create", CAT_FILES, "Create a new folder (on the Desktop unless you say where)",
         [rf"(?:create|make|add)(?: a| me a)?(?: new)? (?:folder|directory)(?: called| named)? (?P<name>.+?){_PLACE}",
          rf"new folder(?: called| named)? (?P<name>.+?){_PLACE}"],
         ["create a folder called projects", "make a new folder named invoices in documents"])
def _create_folder(ctx: Context, m: "re.Match") -> str:
    name = re.sub(r"[/:\\]", "-", m.group("name")).strip().title()
    if not name:
        return "What should I call the folder?"
    base = _place(m.group("place"))
    target = os.path.join(base, name)
    if os.path.exists(target):
        sh(["open", target])
        return f"{name} already exists, so I opened it."
    os.makedirs(target)
    sh(["open", "-R", target])
    return f"Created the folder {name} in {os.path.basename(base) or 'home'}."


def _newest(folder: str, accept=lambda name: True) -> str:
    try:
        entries = [os.path.join(folder, n) for n in os.listdir(folder) if not n.startswith(".") and accept(n)]
    except OSError:
        return ""
    return max(entries, key=os.path.getmtime) if entries else ""


@command("folders.last_download", CAT_FILES, "Show or open the most recent download",
         [r"(?P<verb>open|show|reveal|find)(?: me)?(?: the| my)? (?:last|latest|newest|most recent|recent) download(?:ed file)?",
          r"what did i (?:just |last )?download"],
         ["open my last download", "show the latest download"])
def _last_download(ctx: Context, m: "re.Match") -> str:
    newest = _newest(os.path.join(_home(), "Downloads"))
    if not newest:
        return "Your Downloads folder is empty, or I can't read it."
    verb = m.groupdict().get("verb")
    sh(["open", newest] if verb == "open" else ["open", "-R", newest])
    return f"Your latest download is {os.path.basename(newest)}."


@command("folders.open_named", CAT_FILES, "Open any folder by name (searches Home, Desktop, Documents, Downloads)",
         [r"(?:open|show|go to)(?: the| my)? (?P<name>[\w .\-]+?) (?:folder|directory)"],
         ["open the invoices folder"],
         when=lambda m: not re.fullmatch(r"(?:agent |your |aven s? ?)?(?:skills?|workspace)", m.group("name")))
def _open_named(ctx: Context, m: "re.Match") -> str:
    wanted = re.sub(r"[\s_\-]+", "", m.group("name").lower())
    home = _home()
    roots = [home, os.path.join(home, "Desktop"), os.path.join(home, "Documents"), os.path.join(home, "Downloads")]
    best = ""
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for name in names:
            compact = re.sub(r"[\s_\-]+", "", name.lower())
            full = os.path.join(root, name)
            if name.startswith(".") or not os.path.isdir(full):
                continue
            if compact == wanted:
                best = full
                break
            if not best and wanted in compact:
                best = full
        if best and re.sub(r"[\s_\-]+", "", os.path.basename(best).lower()) == wanted:
            break
    if not best:
        ok, out = sh(["mdfind", "-onlyin", home, f"kMDItemContentType == 'public.folder' && kMDItemFSName == '{m.group('name')}'c"], timeout=5)
        best = out.splitlines()[0] if ok and out else ""
    if not best:
        return f"I couldn't find a folder called {m.group('name')}."
    sh(["open", best])
    return f"Opening {os.path.basename(best)}."


@command("folders.size", CAT_FILES, "Tell how big a standard folder is",
         [r"how (?:big|large|much space) is(?: the| my)? (?P<place>desktop|documents?|downloads?|pictures?|movies?|music)(?: folder)?(?: taking| using)?",
          r"(?:size of|how much space does)(?: the| my)? (?P<place>desktop|documents?|downloads?|pictures?|movies?|music)(?: folder)?(?: take| use)?"],
         ["how big is my downloads folder"])
def _folder_size(ctx: Context, m: "re.Match") -> str:
    path = _place(m.group("place"))
    ok, out = sh(["du", "-sk", path], timeout=40)
    if not out:
        return "I couldn't measure that folder."
    kb = float(out.split()[0])
    gb = kb / 1024 / 1024
    size = f"{gb:.1f} gigabytes" if gb >= 1 else f"{kb / 1024:.0f} megabytes"
    return f"Your {os.path.basename(path)} folder is {size}."


# ── Mac information ──

@command("info.uptime", CAT_INFO, "How long the Mac has been running",
         [r"(?:what is (?:the |my )?)?(?:system |mac )?uptime", r"how long has (?:the |my |this )?(?:mac|computer|laptop|system) been (?:on|running|up|awake)",
          r"when did (?:i|you|my mac|the mac) (?:last )?(?:restart|reboot|boot)"],
         ["uptime", "how long has my mac been on"])
def _uptime(ctx: Context, m: "re.Match") -> str:
    _, out = sh(["sysctl", "-n", "kern.boottime"])
    hit = re.search(r"sec = (\d+)", out)
    if not hit:
        return "I couldn't read the uptime."
    seconds = int(time.time()) - int(hit.group(1))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    parts = ([f"{days} day{'s' if days != 1 else ''}"] if days else []) + \
            ([f"{hours} hour{'s' if hours != 1 else ''}"] if hours else []) + \
            ([f"{rem // 60} minutes"] if not days else [])
    return f"Your Mac has been on for {' and '.join(parts)}."


@command("info.cpu", CAT_INFO, "Current processor usage",
         [r"(?:what is (?:the |my )?)?(?:cpu|processor) (?:usage|load|use)", r"how (?:busy|loaded) is (?:the |my )?(?:cpu|processor|mac)",
          r"check (?:the |my )?(?:cpu|processor)"],
         ["cpu usage"])
def _cpu(ctx: Context, m: "re.Match") -> str:
    _, out = sh(["top", "-l", "1", "-n", "0"], timeout=8)
    hit = re.search(r"CPU usage: ([\d.]+)% user, ([\d.]+)% sys, ([\d.]+)% idle", out)
    if not hit:
        return "I couldn't read the processor usage."
    used = 100 - float(hit.group(3))
    return f"The processor is {used:.0f} percent busy."


def _memory() -> Tuple[float, float]:
    """(used GB, total GB)."""
    _, total_raw = sh(["sysctl", "-n", "hw.memsize"])
    _, vm = sh(["vm_stat"])
    page = int((re.search(r"page size of (\d+)", vm) or [0, "16384"])[1])
    pages = {k: int(v) for k, v in re.findall(r"Pages ([\w ]+?):\s+(\d+)", vm)}
    total = int(total_raw or 0) / 1e9
    used_pages = pages.get("active", 0) + pages.get("wired down", 0) + pages.get("occupied by compressor", 0)
    return used_pages * page / 1e9, total


@command("info.memory", CAT_INFO, "Current memory (RAM) usage",
         [r"(?:what is (?:the |my )?)?(?:memory|ram) (?:usage|use|pressure)", r"how much (?:memory|ram) (?:is|am i) (?:used|free|using|left|available)",
          r"how much (?:free )?(?:memory|ram)(?: do i have(?: left| free)?)?", r"check (?:the |my )?(?:memory|ram)"],
         ["memory usage", "how much ram is free"])
def _memory_cmd(ctx: Context, m: "re.Match") -> str:
    used, total = _memory()
    if not total:
        return "I couldn't read the memory usage."
    return f"You are using {used:.1f} of {total:.0f} gigabytes of memory, {max(total - used, 0):.1f} free."


def _top(sort_flag: str, field_name: str) -> List[Tuple[str, float]]:
    _, out = sh(["ps", "-Aceo", f"{field_name},comm", sort_flag], timeout=6)
    rows = []
    for line in out.splitlines()[1:6]:
        value, _, name = line.strip().partition(" ")
        try:
            rows.append((name.strip(), float(value)))
        except ValueError:
            continue
    return rows


@command("info.top_cpu", CAT_INFO, "Which apps use the most processor",
         [r"what(?: is| s| app is)? (?:using|eating|hogging|taking)(?: up)?(?: all)?(?: the| my)? (?:cpu|processor)",
          r"(?:top|heaviest|busiest) (?:cpu )?(?:apps|processes)", r"what is slowing (?:down )?(?:my |the )?(?:mac|computer|laptop)(?: down)?",
          r"why is my (?:mac|computer|laptop) (?:so )?slow"],
         ["what is using my cpu", "why is my mac slow"])
def _top_cpu(ctx: Context, m: "re.Match") -> str:
    rows = [(n, v) for n, v in _top("-r", "pcpu") if v >= 1][:3]
    if not rows:
        return "Nothing is using much processor right now."
    return "Top processor users: " + ", ".join(f"{n} at {v:.0f} percent" for n, v in rows) + "."


@command("info.top_memory", CAT_INFO, "Which apps use the most memory",
         [r"what(?: is| s| app is)? (?:using|eating|hogging|taking)(?: up)?(?: all)?(?: the| my)? (?:memory|ram)",
          r"(?:top|heaviest) memory (?:apps|processes)"],
         ["what is using my memory"])
def _top_memory(ctx: Context, m: "re.Match") -> str:
    rows = _top("-m", "rss")[:3]
    if not rows:
        return "I couldn't read the memory usage."
    return "Top memory users: " + ", ".join(f"{n} with {v / 1024 / 1024:.1f} gigabytes" if v > 1024 * 1024
                                           else f"{n} with {v / 1024:.0f} megabytes" for n, v in rows) + "."


@command("info.macos_version", CAT_INFO, "The installed macOS version",
         [r"(?:what|which) (?:version of )?mac ?os(?: version)?(?: am i (?:running|on|using)| is (?:this|installed)| do i have)?",
          r"mac ?os version", r"what (?:os|operating system)(?: version)? (?:am i (?:running|on|using)|is this)"],
         ["what macos version am i running"])
def _macos_version(ctx: Context, m: "re.Match") -> str:
    _, version = sh(["sw_vers", "-productVersion"])
    return f"You are running macOS {version}." if version else "I couldn't read the macOS version."


@command("info.mac_model", CAT_INFO, "Mac model, chip and memory",
         [r"(?:what|which) (?:mac|macbook|computer|laptop|model)(?: model)? (?:is this|do i have|am i using)",
          r"(?:what is |tell me )?(?:my |the |this )?(?:mac|computer|laptop) (?:model|specs?|specifications?|info(?:rmation)?)",
          r"(?:what|which) (?:chip|processor|cpu) (?:do i have|is this|does (?:this|my) mac have)", r"about this mac"],
         ["what mac do i have", "mac specs"])
def _mac_model(ctx: Context, m: "re.Match") -> str:
    _, model = sh(["sysctl", "-n", "hw.model"])
    _, chip = sh(["sysctl", "-n", "machdep.cpu.brand_string"])
    _, mem = sh(["sysctl", "-n", "hw.memsize"])
    _, cores = sh(["sysctl", "-n", "hw.ncpu"])
    memory = f"{int(mem) / 1073741824:.0f} gigabytes of memory" if mem.isdigit() else ""
    bits = [b for b in (chip or model, f"{cores} cores" if cores else "", memory) if b]
    return f"This Mac has {', '.join(bits)}." if bits else "I couldn't read the Mac's details."


@command("info.computer_name", CAT_INFO, "The Mac's name and your user name",
         [r"what is (?:the |my |this )?(?:computer|mac|laptop|host) ?name", r"what is my user ?name", r"who am i logged in as"],
         ["what is my computer name"])
def _computer_name(ctx: Context, m: "re.Match") -> str:
    _, name = sh(["scutil", "--get", "ComputerName"])
    user = os.environ.get("USER") or os.path.basename(_home())
    return f"This Mac is called {name or socket.gethostname()}, and you are logged in as {user}."


@command("info.resolution", CAT_INFO, "The screen resolution",
         [r"what is (?:the |my )?(?:screen|display|monitor) (?:resolution|size)", r"(?:screen|display) resolution"],
         ["what is my screen resolution"])
def _resolution(ctx: Context, m: "re.Match") -> str:
    try:
        import Quartz
        main = Quartz.CGMainDisplayID()
        return f"Your screen is {Quartz.CGDisplayPixelsWide(main)} by {Quartz.CGDisplayPixelsHigh(main)}."
    except Exception:
        _, out = sh(["system_profiler", "SPDisplaysDataType"], timeout=10)
        hit = re.search(r"Resolution: (\d+) x (\d+)", out)
        return f"Your screen is {hit.group(1)} by {hit.group(2)}." if hit else "I couldn't read the screen resolution."


@command("info.battery_health", CAT_INFO, "Battery health and charge cycles",
         [r"(?:what is (?:the |my )?)?battery (?:health|condition|cycles?|cycle count)", r"how (?:healthy|good) is (?:the |my )?battery",
          r"how many (?:battery |charge )cycles(?: does my battery have)?"],
         ["battery health"])
def _battery_health(ctx: Context, m: "re.Match") -> str:
    _, out = sh(["system_profiler", "SPPowerDataType"], timeout=12)
    cycles = re.search(r"Cycle Count: (\d+)", out)
    condition = re.search(r"Condition: (.+)", out)
    capacity = re.search(r"Maximum Capacity: (\d+%)", out)
    if not (cycles or condition):
        return "This Mac doesn't report battery health."
    bits = []
    if condition:
        bits.append(f"condition is {condition.group(1).strip().lower()}")
    if capacity:
        bits.append(f"maximum capacity is {capacity.group(1).replace('%', ' percent')}")
    if cycles:
        bits.append(f"{cycles.group(1)} charge cycles")
    return "Battery " + ", ".join(bits) + "."


@command("info.battery_time", CAT_INFO, "Battery time remaining",
         [r"how (?:long|much time)(?: is)?(?: left)? (?:will|does|on|until)(?: the| my)? battery(?: last| have(?: left)?| is (?:full|charged|empty))?",
          r"(?:battery )?time (?:remaining|left)(?: on (?:the |my )?battery)?", r"how long until (?:it is |my mac is )?(?:fully )?charged",
          r"when will (?:the |my )?battery (?:die|run out|be full|be charged)"],
         ["how long will my battery last"])
def _battery_time(ctx: Context, m: "re.Match") -> str:
    _, out = sh(["pmset", "-g", "batt"])
    percent = re.search(r"(\d+)%", out)
    remaining = re.search(r"(\d+):(\d+) remaining", out)
    if not percent:
        return "This Mac has no battery."
    state = "charging" if "charging" in out and "discharging" not in out else "on battery"
    if remaining:
        hours, minutes = int(remaining.group(1)), int(remaining.group(2))
        what = "until full" if state == "charging" else "left"
        return f"Battery is at {percent.group(1)} percent, {state}, about {hours} hours and {minutes} minutes {what}."
    return f"Battery is at {percent.group(1)} percent, {state}. macOS is still estimating the time."


def online(timeout: float = 2.5) -> bool:
    for host in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            socket.create_connection(host, timeout=timeout).close()
            return True
        except OSError:
            continue
    return False


@command("info.online", CAT_INFO, "Check whether the internet works",
         [r"(?:am i|are we|is (?:the |my )?(?:mac|computer|laptop)) (?:online|connected(?: to the internet)?)",
          r"is (?:the |my )?(?:internet|wi-?fi|network|connection) (?:working|up|down|on|ok|okay|connected)",
          r"(?:do i have|is there)(?: an?)? internet(?: connection| access)?", r"check (?:the |my )?(?:internet|connection)(?: connection)?",
          r"internet (?:status|check)"],
         ["is the internet working", "am i online"])
def _online(ctx: Context, m: "re.Match") -> str:
    return "Yes, the internet is working." if online() else "No, you're offline right now."


def _fetch(url: str, timeout: float = 5.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Aven/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


@command("info.public_ip", CAT_INFO, "Your public IP address",
         [r"what is my (?:public|external|internet) ip(?: address)?", r"(?:public|external) ip(?: address)?"],
         ["what is my public ip"], needs="internet")
def _public_ip(ctx: Context, m: "re.Match") -> str:
    try:
        return f"Your public IP address is {_fetch('https://api.ipify.org').strip()}."
    except Exception:
        return "I couldn't reach the internet to check your public IP."


@command("info.speed_test", CAT_INFO, "Measure internet speed (about 15 seconds)",
         [r"(?:run|do|start|take)? ?(?:an? )?(?:internet |network |wi-?fi )?speed ?test",
          r"how fast is (?:the |my )?(?:internet|wi-?fi|connection|network)", r"(?:check|test) (?:the |my )?(?:internet|wi-?fi|network|connection) speed",
          r"what is my (?:internet|download|upload|wi-?fi) speed"],
         ["run a speed test", "how fast is my internet"], needs="internet")
def _speed_test(ctx: Context, m: "re.Match") -> str:
    if not shutil.which("networkQuality"):
        return "The speed test needs macOS 12 or newer."
    voice = getattr(ctx.services, "voice", None)

    def run() -> None:
        try:
            _, out = sh(["networkQuality", "-c"], timeout=60)
            data = json.loads(out)
            down, up = data["dl_throughput"] / 1e6, data["ul_throughput"] / 1e6
            result = f"Speed test done. Download is {down:.0f} megabits per second and upload is {up:.0f}."
        except Exception:
            result = "The speed test failed. Check your connection."
        ctx.state["last_speed_test"] = result
        if voice is not None:
            voice.speak(result, force=True)

    if voice is None:        # no voice to report later (agent / tests): run it now
        run()
        return ctx.state.get("last_speed_test", "The speed test failed.")
    threading.Thread(target=run, name="speedtest", daemon=True).start()
    return "Running a speed test. Give me about fifteen seconds."


@command("info.ping", CAT_INFO, "Ping a website and report the delay",
         [r"ping (?P<host>[a-z0-9.\-]+)"], ["ping google.com"], needs="internet")
def _ping(ctx: Context, m: "re.Match") -> str:
    host = m.group("host")
    host = host if "." in host else f"{host}.com"
    ok, out = sh(["ping", "-c", "3", "-t", "6", host], timeout=10)
    hit = re.search(r"= [\d.]+/([\d.]+)/", out)
    if not hit:
        return f"{host} didn't answer."
    return f"{host} answers in about {float(hit.group(1)):.0f} milliseconds."


@command("info.running_apps", CAT_INFO, "List the apps that are open",
         [r"(?:what|which) (?:apps|applications|programs) (?:are|do i have) (?:running|open|opened)",
          r"(?:list|show)(?: me)?(?: the| my| all)? (?:running|open) (?:apps|applications|programs)", r"what is (?:running|open)",
          r"what do i have open"],
         ["what apps are running"])
def _running_apps(ctx: Context, m: "re.Match") -> str:
    names = running_apps()
    if not names:
        return "I couldn't read the list of open apps."
    return f"You have {len(names)} apps open: {', '.join(names[:12])}."


def running_apps() -> List[str]:
    """Names of regular (Dock) apps that are running."""
    try:
        from AppKit import NSWorkspace
        apps = NSWorkspace.sharedWorkspace().runningApplications()
        return sorted({str(a.localizedName()) for a in apps if a.activationPolicy() == 0 and a.localizedName()})
    except Exception:
        ok, out = osa('tell application "System Events" to get name of every application process whose background only is false')
        return sorted(n.strip() for n in out.split(",") if n.strip()) if ok else []


def frontmost_app() -> str:
    try:
        from AppKit import NSWorkspace
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return str(app.localizedName()) if app else ""
    except Exception:
        ok, out = osa('tell application "System Events" to get name of first application process whose frontmost is true')
        return out if ok else ""


@command("info.frontmost_app", CAT_INFO, "Which app is in front",
         [r"(?:what|which) (?:app|application|program|window) (?:is this|am i (?:in|using|on)|is (?:in front|active|open|focused|frontmost))",
          r"what am i (?:using|looking at)"],
         ["which app am i in"])
def _frontmost(ctx: Context, m: "re.Match") -> str:
    name = frontmost_app()
    return f"You're in {name}." if name else "I couldn't tell which app is in front."


@command("system.quit_all", CAT_SYSTEM, "Quit every open app (asks first)",
         [r"(?:quit|close|exit|kill) (?:all|every)(?: (?:of )?(?:the |my ))?(?: open| running)? (?:apps?|applications?|programs?)",
          r"(?:quit|close|exit|kill) everything"],
         ["quit all apps"], confirm="Quit all open apps? Unsaved work may be lost.")
def _quit_all(ctx: Context, m: "re.Match") -> str:
    try:
        from AppKit import NSWorkspace
    except Exception:
        return "I can't quit apps on this system."
    me = os.getpid()
    count = 0
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        name = str(app.localizedName() or "")
        if app.activationPolicy() != 0 or app.processIdentifier() == me or name in ("Finder", "Aven"):
            continue
        if app.terminate():
            count += 1
    return f"Asked {count} apps to quit." if count else "No other apps are open."


@command("system.restart_app", CAT_SYSTEM, "Quit an app and open it again",
         [r"(?:restart|relaunch|reopen|reload) (?:the )?(?P<app>[\w .+\-]+?)(?: app| application)?"],
         ["restart safari", "relaunch finder"],
         when=lambda m: m.group("app") not in ("my mac", "mac", "the mac", "computer", "my computer", "laptop", "my laptop",
                                              "tab", "closed tab", "last tab", "page", "this page", "the page", "it",
                                              "system", "this song", "song", "the song", "macbook", "my macbook"))
def _restart_app(ctx: Context, m: "re.Match") -> str:
    name = m.group("app").strip()
    if name == "finder":
        sh(["killall", "Finder"])
        return "Finder restarted."
    wanted = re.sub(r"\W+", "", name)
    real = next((n for n in running_apps() if wanted in re.sub(r"\W+", "", n.lower())), None)
    if not real:
        return f"{name} isn't open."
    osa(f'tell application "{as_quote(real)}" to quit', timeout=10)
    for _ in range(20):
        if real not in running_apps():
            break
        time.sleep(0.25)
    ok, _ = sh(["open", "-a", real])
    return f"Restarted {real}." if ok else f"I quit {real} but couldn't open it again."
