"""Updates, reminders and custom AI providers.

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src import config  # noqa: E402
from src.automation.scheduler import HeartbeatScheduler, TaskStore  # noqa: E402
from src.core import llm_provider, llm_router, updater  # noqa: E402
from src.ui import bridge  # noqa: E402


def make_api(engine=None):
    ui = bridge.AvenUI()
    ui._engine = engine
    return bridge.Api(ui, start_engine=lambda: None, open_settings=lambda p: None, hide_popover=lambda: None)


class UpdaterTests(unittest.TestCase):
    def test_parse_version(self):
        self.assertGreater(updater.parse_version("v0.10.0"), updater.parse_version("0.9.9"))
        self.assertEqual(updater.parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(updater.parse_version("nightly"), (0,))

    def _release(self, tag, assets):
        return {"tag_name": tag, "html_url": "https://example", "body": "notes",
                "assets": [{"name": n, "browser_download_url": f"https://dl/{n}", "size": 10,
                            "digest": "sha256:" + "a" * 64} for n in assets]}

    def test_newer_release_with_matching_installer(self):
        orig = updater._get_json
        updater._get_json = lambda url: self._release("v99.0.0", ["Aven-AppleSilicon-arm64.dmg"])
        try:
            info = updater.check("arm64")
            self.assertTrue(info["available"])
            self.assertEqual(info["latest"], "99.0.0")
            self.assertEqual(info["asset"]["sha256"], "a" * 64)
            intel = updater.check("x86_64")
            self.assertFalse(intel["available"])
            self.assertTrue(intel["newer_without_download"])
        finally:
            updater._get_json = orig

    def test_same_version_is_up_to_date(self):
        orig = updater._get_json
        updater._get_json = lambda url: self._release(f"v{config.VERSION}", ["Aven-AppleSilicon-arm64.dmg"])
        try:
            self.assertFalse(updater.check("arm64")["available"])
        finally:
            updater._get_json = orig

    def test_install_refuses_from_source(self):
        with self.assertRaises(updater.UpdateError):
            updater.install({"asset": {"url": "x"}})


class ReminderTests(unittest.TestCase):
    def setUp(self):
        store = TaskStore(os.path.join(tempfile.mkdtemp(), "tasks.json"))
        self.api = make_api(types.SimpleNamespace(scheduler=HeartbeatScheduler(store)))

    def test_add_list_delete(self):
        self.assertFalse(self.api.add_reminder("", 10)["ok"])
        self.assertFalse(self.api.add_reminder("stretch", 0)["ok"])
        self.assertFalse(self.api.add_reminder("stretch", 0, "25:99")["ok"])
        r = self.api.add_reminder("call Mom", 10)
        self.assertTrue(r["ok"])
        self.api.add_reminder("drink water", 0, "23:59")
        items = self.api.list_reminders()["items"]
        self.assertEqual([i["message"] for i in items][0], "call Mom")  # soonest first
        left = self.api.delete_reminder(items[0]["id"])["items"]
        self.assertEqual([i["message"] for i in left], ["drink water"])

    def test_not_ready_before_engine(self):
        self.assertFalse(make_api().list_reminders()["ready"])

    def test_reminder_settings_clamped_and_applied(self):
        s = self.api.save_settings({"water_minutes": 0, "break_minutes": 9999, "eye_reminder": 1,
                                    "news_time": "7pm", "reminders_speak": False})
        self.assertEqual((s["water_minutes"], s["break_minutes"], s["eye_reminder"]), (1, 600, True))
        self.assertNotEqual(s["news_time"], "7pm")
        s = self.api.save_settings({"news_time": "07:30"})
        self.assertEqual(s["news_time"], "07:30")


class CustomProviderTests(unittest.TestCase):
    def setUp(self):
        self._orig = llm_provider.LLMProvider._build_candidates
        llm_provider.LLMProvider._build_candidates = lambda self: setattr(self, "candidates", [])
        llm_provider._llm_instance = llm_router.RoutedLLM({"routing_mode": "cloud_only"})
        self.api = make_api()

    def tearDown(self):
        llm_provider.LLMProvider._build_candidates = self._orig
        llm_provider._llm_instance = None

    def test_add_routes_and_remove(self):
        self.assertFalse(self.api.add_custom_provider("X", "ftp://nope", "m")["ok"])
        r = self.api.add_custom_provider("Groq", "https://api.groq.com/openai/v1", "llama-3.3", "gsk_test")
        self.assertTrue(r["ok"])
        self.assertEqual(r["brain"]["custom"][0]["id"], "groq")
        self.assertTrue(r["brain"]["custom"][0]["has_key"])
        self.assertEqual(config.get_secret(llm_router.custom_key_name("groq")), "gsk_test")
        chain = [c["name"] for c in llm_provider._llm_instance.candidates]
        self.assertEqual(chain[0], "custom:groq")
        again = self.api.add_custom_provider("Groq", "https://api.groq.com/openai/v1", "other")
        self.assertEqual(again["id"], "groq-2")
        brain = self.api.delete_custom_provider("groq")
        self.assertEqual([p["id"] for p in brain["custom"]], ["groq-2"])
        self.assertEqual(config.get_secret(llm_router.custom_key_name("groq")), "")
        self.api.delete_custom_provider("groq-2")

    def test_openrouter_model_setting(self):
        self.api.save_settings({"openrouter_model": "openai/gpt-4o-mini"})
        self.assertEqual(llm_provider.LLMConfig.OPENROUTER_CHAT_MODEL, "openai/gpt-4o-mini")
        self.api.save_settings({"openrouter_model": ""})
        self.assertEqual(llm_provider.LLMConfig.OPENROUTER_CHAT_MODEL, llm_router._OPENROUTER_DEFAULT_MODEL)


if __name__ == "__main__":
    unittest.main()


class BackgroundSpeechTests(unittest.TestCase):
    def test_ignored_phrase_hides_its_heard_line(self):
        import logging
        buf = bridge.LogBuffer()
        lg = logging.getLogger("aven.test.bg")
        lg.addHandler(buf)
        lg.setLevel(logging.INFO)
        lg.info("Heard: 'go to the store'", extra={"aven_kind": "heard", "aven_text": "go to the store"})
        first = buf.since(0)
        self.assertEqual(first[-1]["kind"], "heard")
        lg.info("Ignored: 'go to the store'", extra={"aven_kind": "background", "aven_text": "go to the store"})
        update = buf.since(first[-1]["id"])
        self.assertEqual([l["kind"] for l in update], ["background", "background"])  # re-tagged + new line
        self.assertNotIn("said", update[0])
        lg.info("Heard: 'hey aven open safari'", extra={"aven_kind": "heard", "aven_text": "hey aven open safari"})
        self.assertEqual(buf.since(update[-1]["id"])[-1]["kind"], "heard")
        lg.removeHandler(buf)

    def test_speech_level_and_sensitivity_setting(self):
        import numpy as np
        from src.core import assistant_engine as engine
        quiet = (np.random.default_rng(0).normal(0, 80, 16000)).astype(np.int16).tobytes()
        loud = (np.sin(np.linspace(0, 2000, 16000)) * 3000).astype(np.int16).tobytes()
        lq, ll = engine.VoiceEngine.speech_level(quiet), engine.VoiceEngine.speech_level(loud)
        self.assertLess(lq, engine.Config.SENSITIVITY_LEVELS["normal"])
        self.assertGreater(ll, engine.Config.SENSITIVITY_LEVELS["low"])
        api = make_api()
        api.save_settings({"mic_sensitivity": "low"})
        self.assertEqual(engine.Config.MIN_SPEECH_LEVEL, 800)
        api.save_settings({"mic_sensitivity": "loud!"})  # invalid -> ignored
        self.assertEqual(config.load_settings()["mic_sensitivity"], "low")
        api.save_settings({"mic_sensitivity": "normal"})
        self.assertEqual(engine.Config.MIN_SPEECH_LEVEL, 300)

    def test_model_info_and_sharing_needs_active_brain(self):
        api = make_api()
        from src.local_ai import hardware
        model = hardware.load_catalog()["tiers"][0]["models"][0]
        info = api.model_info(model["id"])
        self.assertTrue(info["ok"])
        self.assertEqual((info["file"], info["quantization"], info["sharing"]), (model["file"], "Q4_K_M", False))
        self.assertNotIn("api_key", info)
        self.assertFalse(api.model_info("nope")["ok"])
        config.save_settings({"active_model": None})
        self.assertFalse(api.set_local_sharing(True)["ok"])

    def test_voice_engine_setting(self):
        from src.core import assistant_engine as engine
        api = make_api()
        api.save_settings({"stt_engine": "whisper_small"})
        self.assertEqual((engine.Config.STT_MODEL, engine.Config.STT_ONLINE_FIRST), ("small.en", False))
        api.save_settings({"stt_engine": "google"})
        self.assertEqual((engine.Config.STT_MODEL, engine.Config.STT_ONLINE_FIRST), ("base.en", True))
        api.save_settings({"stt_engine": "siri"})  # invalid -> ignored
        self.assertEqual(config.load_settings()["stt_engine"], "google")
        api.save_settings({"stt_engine": "whisper"})
        self.assertEqual((engine.Config.STT_MODEL, engine.Config.STT_ONLINE_FIRST), ("base.en", False))

    def test_main_loop_skips_quiet_audio_unless_listening(self):
        import threading
        import time
        import numpy as np
        from src.core import assistant_engine as engine
        j = engine.Jarvis.__new__(engine.Jarvis)
        j.main_queue, j._mic_on, j.active_mode, j.active_since = __import__("queue").Queue(), True, False, 0.0
        j._pending_text, j._pending_time, j.gui = "", 0.0, bridge.AvenUI()
        heard = []
        j.voice = types.SimpleNamespace(is_boss=lambda a: True, speech_level=engine.VoiceEngine.speech_level,
                                        transcribe=lambda a: heard.append(1) or "", should_ignore=lambda t: False)
        engine.Config.MIN_SPEECH_LEVEL = 300
        threading.Thread(target=j._main_loop, daemon=True).start()
        quiet = (np.random.default_rng(1).normal(0, 60, 16000)).astype(np.int16).tobytes()
        j.main_queue.put(quiet)
        time.sleep(0.3)
        self.assertEqual(heard, [], "background murmur must not reach speech-to-text")
        j.active_mode, j.active_since = True, time.time()  # just said "Hey Aven" / pressed ⌥ Space
        j.main_queue.put(quiet)
        time.sleep(0.3)
        self.assertEqual(heard, [1], "after the wake word, even quiet speech is transcribed")
