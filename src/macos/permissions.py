"""macOS privacy permissions (TCC): check status and open the right Settings pane.

Statuses: "granted", "denied", "not_determined", or "unknown" when macOS
can't tell us (e.g. the target app for the automation check isn't running).
"""

import ctypes
import ctypes.util
import logging
import struct
import subprocess
from typing import Callable, Dict, Optional

from src.config import LOGGER_NAME

log = logging.getLogger(f"{LOGGER_NAME}.permissions")

GRANTED, DENIED, NOT_DETERMINED, UNKNOWN = "granted", "denied", "not_determined", "unknown"

SETTINGS_URLS = {
    "microphone": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    "automation": "x-apple.systempreferences:com.apple.preference.security?Privacy_Automation",
}

# Automation is checked against System Events, which Aven's AppleScripts drive.
AUTOMATION_TARGET = "com.apple.systemevents"


def _load(framework: str) -> Optional[ctypes.CDLL]:
    path = f"/System/Library/Frameworks/{framework}.framework/{framework}"
    try:
        return ctypes.CDLL(path)
    except OSError:
        return None


def _fourcc(code: str) -> int:
    return struct.unpack(">I", code.encode("ascii"))[0]


# ── Microphone ─────────────────────────────────────────────

_AV_STATUS = {0: NOT_DETERMINED, 1: DENIED, 2: DENIED, 3: GRANTED}  # restricted counts as denied


def microphone_status() -> str:
    try:
        from AVFoundation import AVCaptureDevice, AVMediaTypeAudio
    except ImportError:
        return UNKNOWN
    return _AV_STATUS.get(int(AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio)), UNKNOWN)


def request_microphone(callback: Optional[Callable[[bool], None]] = None) -> bool:
    """Show macOS's Allow / Don't Allow prompt (only appears while not_determined)."""
    try:
        from AVFoundation import AVCaptureDevice, AVMediaTypeAudio
    except ImportError:
        return False
    AVCaptureDevice.requestAccessForMediaType_completionHandler_(
        AVMediaTypeAudio, lambda granted: callback(bool(granted)) if callback else None)
    return True


# ── Accessibility ──────────────────────────────────────────

def accessibility_status() -> str:
    lib = _load("ApplicationServices")
    if lib is None:
        return UNKNOWN
    lib.AXIsProcessTrusted.restype = ctypes.c_bool
    # macOS has no "not asked yet" state for Accessibility; untrusted reads as denied.
    return GRANTED if lib.AXIsProcessTrusted() else DENIED


# ── Automation (Apple Events) ──────────────────────────────

class _AEDesc(ctypes.Structure):
    _fields_ = [("descriptorType", ctypes.c_uint32), ("dataHandle", ctypes.c_void_p)]


_AE_RESULTS = {0: GRANTED, -1743: DENIED, -1744: NOT_DETERMINED}  # errAEEventNotPermitted / WouldRequireUserConsent


def automation_status(bundle_id: str = AUTOMATION_TARGET, ask: bool = False) -> str:
    """Permission to send Apple Events to `bundle_id`; ask=True shows the prompt if needed."""
    lib = _load("CoreServices")
    if lib is None:
        return UNKNOWN
    target = bundle_id.encode("utf-8")
    desc = _AEDesc()
    lib.AECreateDesc.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_long, ctypes.POINTER(_AEDesc)]
    lib.AEDeterminePermissionToAutomateTarget.argtypes = [
        ctypes.POINTER(_AEDesc), ctypes.c_uint32, ctypes.c_uint32, ctypes.c_bool]
    lib.AEDeterminePermissionToAutomateTarget.restype = ctypes.c_int32
    if lib.AECreateDesc(_fourcc("bund"), target, len(target), ctypes.byref(desc)) != 0:
        return UNKNOWN
    try:
        wildcard = _fourcc("****")
        result = lib.AEDeterminePermissionToAutomateTarget(ctypes.byref(desc), wildcard, wildcard, ask)
    finally:
        lib.AEDisposeDesc(ctypes.byref(desc))
    return _AE_RESULTS.get(result, UNKNOWN)  # -600: target app not running


def request_automation() -> str:
    """Make sure System Events is running, then trigger the automation prompt."""
    subprocess.run(["open", "-g", "-b", AUTOMATION_TARGET], capture_output=True, timeout=10)
    return automation_status(ask=True)


# ── Combined ───────────────────────────────────────────────

def check_permissions() -> Dict[str, str]:
    return {
        "microphone": microphone_status(),
        "accessibility": accessibility_status(),
        "automation": automation_status(),
    }


def open_settings(permission: str) -> bool:
    """Open System Settings at the privacy pane for `permission`."""
    url = SETTINGS_URLS.get(permission)
    if not url:
        return False
    return subprocess.run(["open", url], capture_output=True, timeout=10).returncode == 0
