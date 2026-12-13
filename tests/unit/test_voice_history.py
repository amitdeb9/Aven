"""Saved voice commands (Settings → My voice) and the quiet login launch.

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src import config  # noqa: E402
from src.core import voice_history  # noqa: E402
from src.macos import login_item  # noqa: E402
from src.ui import bridge  # noqa: E402

AUDIO = b"\x01\x00" * 16000   # one second


class VoiceHistoryTests(unittest.TestCase):
    def setUp(self):
        home = mock.patch.dict(os.environ, {"AVEN_HOME": tempfile.mkdtemp()})
        home.start()
        self.addCleanup(home.stop)

    def test_nothing_is_saved_while_switched_off(self):
        config.save_settings({"save_voice_commands": False})
        self.assertIsNone(voice_history.save(AUDIO, "open safari"))
        self.assertEqual(voice_history.items(), [])
        self.assertEqual(list(voice_history.folder().glob("*.wav")), [])

    def test_save_list_play_and_delete_permanently(self):
        config.save_settings({"save_voice_commands": True})
        first = voice_history.save(AUDIO, "open safari")
        second = voice_history.save(AUDIO * 2, "open brave browser")
        items = voice_history.items()
        self.assertEqual([i["text"] for i in items], ["open brave browser", "open safari"])   # newest first
        self.assertEqual(items[0]["seconds"], 2.0)
        wav = voice_history.path(first["id"])
        self.assertTrue(wav.exists())
        self.assertTrue(voice_history.delete(first["id"]))
        self.assertFalse(wav.exists())                                  # gone from disk, not the Trash
        self.assertEqual([i["id"] for i in voice_history.items()], [second["id"]])
        self.assertEqual(voice_history.delete_all(), 1)
        self.assertEqual(voice_history.items(), [])
        self.assertEqual(list(voice_history.folder().glob("*.wav")), [])

    def test_bad_ids_cannot_reach_other_files(self):
        self.assertIsNone(voice_history.path("../config"))
        self.assertIsNone(voice_history.path(""))

    def test_settings_page_api(self):
        api = bridge.Api(bridge.AvenUI(), start_engine=lambda: None, open_settings=lambda p: None, hide_popover=lambda: None)
        self.assertTrue(api.save_settings({"save_voice_commands": 1})["save_voice_commands"])
        item = voice_history.save(AUDIO, "what time is it")
        played = []
        with mock.patch("subprocess.Popen", lambda args, **k: played.append(args) or mock.Mock(poll=lambda: 0, wait=lambda: 0)):
            self.assertTrue(api.play_voice(item["id"])["ok"])
        self.assertEqual(played[0][0], "afplay")
        self.assertFalse(api.play_voice("missing")["ok"])
        res = api.voice_history()
        self.assertTrue(res["enabled"])
        self.assertEqual(len(res["items"]), 1)
        self.assertEqual(api.delete_all_voice()["items"], [])


class LoginLaunchTests(unittest.TestCase):
    def test_login_item_starts_aven_quietly(self):
        folder = Path(tempfile.mkdtemp())
        login_item.enable(folder)
        import plistlib
        args = plistlib.loads(login_item.plist_path(folder).read_bytes())["ProgramArguments"]
        self.assertEqual(args[-1], "--login")
        self.assertTrue(login_item.started_at_login(["Aven", "--login"]))
        self.assertFalse(login_item.started_at_login(["Aven"]))

    def test_refresh_rewrites_an_old_login_item(self):
        folder = Path(tempfile.mkdtemp())
        import plistlib
        login_item.plist_path(folder).write_bytes(plistlib.dumps({"Label": "x", "ProgramArguments": ["/usr/bin/open", "-a", "/Applications/Aven.app"]}))
        login_item.refresh(folder)
        args = plistlib.loads(login_item.plist_path(folder).read_bytes())["ProgramArguments"]
        self.assertIn("--login", args)
        login_item.disable(folder)
        login_item.refresh(folder)                       # switched off: stays off
        self.assertFalse(login_item.is_enabled(folder))


if __name__ == "__main__":
    unittest.main()
