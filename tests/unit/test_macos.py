"""Milestone 2 tests: permissions, global shortcut parsing/registration, launch at login.

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import os
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src.macos import hotkey, login_item, permissions  # noqa: E402

VALID = {permissions.GRANTED, permissions.DENIED, permissions.NOT_DETERMINED, permissions.UNKNOWN}


class PermissionTests(unittest.TestCase):
    def test_check_returns_known_statuses_without_prompting(self):
        status = permissions.check_permissions()
        self.assertEqual(set(status), {"microphone", "accessibility", "automation"})
        self.assertTrue(set(status.values()) <= VALID, status)

    def test_settings_urls(self):
        for name in ("microphone", "accessibility", "automation"):
            self.assertIn("Privacy_", permissions.SETTINGS_URLS[name])
        self.assertFalse(permissions.open_settings("camera"))


class HotkeyTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(hotkey.parse_hotkey("option+space"), (49, 0x0800))
        self.assertEqual(hotkey.parse_hotkey("Cmd + Shift + A"), (0, 0x0300))
        for bad in ("space", "option+banana", "hyper+space", ""):
            with self.assertRaises(hotkey.HotkeyError):
                hotkey.parse_hotkey(bad)

    @unittest.skipIf(os.environ.get("CI"), "needs a logged-in macOS GUI session")
    def test_register_and_conflict(self):
        first = hotkey.GlobalHotkey("control+option+cmd+9", lambda: None)
        first.register()
        try:
            with self.assertRaises(hotkey.HotkeyError):
                hotkey.GlobalHotkey("control+option+cmd+9", lambda: None).register()
        finally:
            first.unregister()
        again = hotkey.GlobalHotkey("control+option+cmd+9", lambda: None)
        again.register()  # free again after unregister
        again.unregister()

    def test_callback_runs_off_main_thread(self):
        import threading
        done = threading.Event()
        names = []
        hk = hotkey.GlobalHotkey("option+space", lambda: (names.append(threading.current_thread().name), done.set()))
        hk._fire()
        self.assertTrue(done.wait(2))
        self.assertEqual(names, ["hotkey"])


class LoginItemTests(unittest.TestCase):
    def test_enable_disable(self):
        d = Path(tempfile.mkdtemp())
        self.assertFalse(login_item.is_enabled(d))
        self.assertTrue(login_item.set_enabled(True, d))
        with open(login_item.plist_path(d), "rb") as f:
            plist = plistlib.load(f)
        self.assertEqual(plist["Label"], "com.amitdeb9.aven")
        self.assertTrue(plist["RunAtLoad"])
        self.assertEqual(plist["ProgramArguments"][1:], ["-m", login_item.DEV_ENTRY_MODULE, login_item.LOGIN_FLAG])
        self.assertFalse(login_item.set_enabled(False, d))
        login_item.disable(d)  # idempotent


if __name__ == "__main__":
    unittest.main()
