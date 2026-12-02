"""Global keyboard shortcut (default Option + Space) via Carbon RegisterEventHotKey.

Carbon hot keys are delivered by the app's main run loop (rumps / AppKit), need
no Accessibility permission, and swallow the key press so the front app never
receives it. The callback runs on a worker thread so the UI never blocks.
"""

import ctypes
import logging
import struct
import threading
from typing import Callable, Dict, Optional, Tuple

from src.config import LOGGER_NAME

log = logging.getLogger(f"{LOGGER_NAME}.hotkey")

MODIFIERS = {"cmd": 0x0100, "command": 0x0100, "shift": 0x0200,
             "option": 0x0800, "alt": 0x0800, "control": 0x1000, "ctrl": 0x1000}

KEY_CODES = {
    "space": 49, "return": 36, "tab": 48, "escape": 53,
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "o": 31, "u": 32,
    "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29,
}

_SIGNATURE = struct.unpack(">I", b"AVEN")[0]
_K_EVENT_CLASS_KEYBOARD = struct.unpack(">I", b"keyb")[0]
_K_EVENT_HOTKEY_PRESSED = 5
_K_EVENT_PARAM_DIRECT_OBJECT = struct.unpack(">I", b"----")[0]
_TYPE_EVENT_HOTKEY_ID = struct.unpack(">I", b"hkid")[0]


class HotkeyError(Exception):
    pass


def parse_hotkey(spec: str) -> Tuple[int, int]:
    """'option+space' -> (key_code, carbon_modifiers)."""
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    if not parts or parts[-1] not in KEY_CODES:
        raise HotkeyError(f"Unknown shortcut key in {spec!r}")
    mods = 0
    for p in parts[:-1]:
        if p not in MODIFIERS:
            raise HotkeyError(f"Unknown modifier {p!r} in {spec!r}")
        mods |= MODIFIERS[p]
    if not mods:
        raise HotkeyError("A shortcut needs at least one modifier (Option, Command, Control or Shift)")
    return KEY_CODES[parts[-1]], mods


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


_HANDLER_PROC = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


class GlobalHotkey:
    """Register/unregister one global shortcut. Call from the main thread."""

    _carbon: Optional[ctypes.CDLL] = None
    _handler_installed = False
    _handler_ref = None                      # keeps the ctypes callback alive
    _registry: Dict[int, "GlobalHotkey"] = {}
    _next_id = 1

    def __init__(self, spec: str, callback: Callable[[], None]):
        self.spec = spec
        self.callback = callback
        self._ref = ctypes.c_void_p()
        self._id = 0

    @classmethod
    def _lib(cls) -> ctypes.CDLL:
        if cls._carbon is None:
            try:
                lib = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
            except OSError as e:
                raise HotkeyError("Carbon framework unavailable") from e
            lib.GetApplicationEventTarget.restype = ctypes.c_void_p
            lib.InstallEventHandler.argtypes = [ctypes.c_void_p, _HANDLER_PROC, ctypes.c_uint32,
                                                ctypes.POINTER(_EventTypeSpec), ctypes.c_void_p, ctypes.c_void_p]
            lib.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, _EventHotKeyID,
                                                ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
            lib.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
            lib.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                              ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
            cls._carbon = lib
        return cls._carbon

    @classmethod
    def _install_handler(cls) -> None:
        if cls._handler_installed:
            return
        lib = cls._lib()

        def on_event(_call_ref, event, _user_data):
            hk_id = _EventHotKeyID()
            lib.GetEventParameter(event, _K_EVENT_PARAM_DIRECT_OBJECT, _TYPE_EVENT_HOTKEY_ID, None,
                                  ctypes.sizeof(hk_id), None, ctypes.byref(hk_id))
            hotkey = cls._registry.get(hk_id.id)
            if hotkey:
                hotkey._fire()
            return 0

        cls._handler_ref = _HANDLER_PROC(on_event)
        spec = _EventTypeSpec(_K_EVENT_CLASS_KEYBOARD, _K_EVENT_HOTKEY_PRESSED)
        status = lib.InstallEventHandler(lib.GetApplicationEventTarget(), cls._handler_ref, 1,
                                         ctypes.byref(spec), None, None)
        if status != 0:
            raise HotkeyError(f"InstallEventHandler failed ({status})")
        cls._handler_installed = True

    def register(self) -> None:
        key_code, mods = parse_hotkey(self.spec)
        self._install_handler()
        lib = self._lib()
        cls = type(self)
        self._id = cls._next_id
        cls._next_id += 1
        status = lib.RegisterEventHotKey(key_code, mods, _EventHotKeyID(_SIGNATURE, self._id),
                                         lib.GetApplicationEventTarget(), 0, ctypes.byref(self._ref))
        if status != 0:
            raise HotkeyError(f"{self.spec} is already used by another app ({status})")
        cls._registry[self._id] = self
        log.info("Global shortcut registered: %s", self.spec)

    def unregister(self) -> None:
        if self._ref.value:
            self._lib().UnregisterEventHotKey(self._ref)
            self._ref = ctypes.c_void_p()
        type(self)._registry.pop(self._id, None)

    def _fire(self) -> None:
        threading.Thread(target=self._run_callback, name="hotkey", daemon=True).start()

    def _run_callback(self) -> None:
        try:
            self.callback()
        except Exception:
            log.exception("Hotkey callback failed")
