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

from src.config import BUNDLE_ID, LOGGER_NAME, is_frozen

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


# ── Repair ─────────────────────────────────────────────────

_TCC_SERVICES = {"microphone": "Microphone", "accessibility": "Accessibility", "automation": "AppleEvents"}


def forget(permission: str) -> bool:
    """Drop macOS's saved answer for Aven so it can be asked again.

    After an update signed differently, System Settings can still show Aven as allowed
    while macOS refuses it; the stale entry has to go before a new one can be made.
    Only in the installed app — from source the bundle id belongs to Python.
    """
    service = _TCC_SERVICES.get(permission)
    if not service or not is_frozen():
        return False
    try:
        return subprocess.run(["tccutil", "reset", service, BUNDLE_ID], capture_output=True, timeout=10).returncode == 0
    except Exception:
        log.debug("tccutil reset failed", exc_info=True)
        return False


def request_accessibility() -> bool:
    """Add Aven to the Accessibility list and show macOS's "open System Settings" prompt.

    Returns False when the prompt couldn't be shown (the caller opens Settings instead).
    """
    ax, cf = _load("ApplicationServices"), _load("CoreFoundation")
    if ax is None or cf is None:
        return False
    try:
        key = ctypes.c_void_p.in_dll(ax, "kAXTrustedCheckOptionPrompt")
        true = ctypes.c_void_p.in_dll(cf, "kCFBooleanTrue")
        cf.CFDictionaryCreate.restype = ctypes.c_void_p
        cf.CFDictionaryCreate.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
                                          ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
        options = cf.CFDictionaryCreate(
            None, ctypes.byref(key), ctypes.byref(true), 1,
            ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")),
            ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryValueCallBacks")))
        ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
        ax.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
        ax.AXIsProcessTrustedWithOptions(options)
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        cf.CFRelease(options)
        return True
    except Exception:
        log.debug("Accessibility prompt unavailable", exc_info=True)
        return False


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
