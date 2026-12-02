"""Milestone 3 tests: UI bridge logic (no window needed).

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src import config  # noqa: E402
from src.ui import bridge  # noqa: E402


class FakeUI(bridge.AvenUI):
    def __init__(self):
        super().__init__()
        self.events = []

    def emit(self, event_type, **payload):
        self.events.append((event_type, payload))


class EmitTests(unittest.TestCase):
    def test_emit_never_blocks_and_coalesces_orb_frames(self):
        import threading, time
        gate = threading.Event()
        calls = []

        class SlowWindow:  # evaluate_js stuck, like the main thread being busy
            def evaluate_js(self, script):
                gate.wait(5)
                calls.append(script)

        ui = bridge.AvenUI()
        ui._windows = {"popover": SlowWindow()}
        ui._loaded = {"popover": threading.Event()}
        ui._loaded["popover"].set()
        start = time.monotonic()
        ui.emit("transcript", text="hi", source="user")
        for i in range(50):
            ui.emit("orb", state="idle", level=i / 100)
        ui.emit("navigate", view="settings")
        self.assertLess(time.monotonic() - start, 0.2, "emit must not wait for the page")
        gate.set()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not any("navigate" in c for c in calls):
            time.sleep(0.02)
        orb_calls = [c for c in calls if '"orb"' in c]
        self.assertTrue(any("navigate" in c for c in calls))
        self.assertLessEqual(len(orb_calls), 2, "stale orb frames are dropped")
        self.assertIn('"level": 0.49', orb_calls[-1])


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.ui = FakeUI()
        self.api = bridge.Api(self.ui, start_engine=lambda: None, open_settings=lambda page: None, hide_popover=lambda: None)

    def test_commands_parsed_from_bundled_markdown(self):
        cats = self.api.get_commands()
        self.assertGreaterEqual(len(cats), 5)
        apps = cats[0]
        self.assertIn("Applications", apps["category"])
        self.assertIn("open vs code", apps["items"][0]["phrases"])
        self.assertNotIn("`", apps["items"][0]["action"])

    def test_orb_state_mapping(self):
        self.assertEqual(bridge.orb_state("IDLE", False, True), "idle")
        self.assertEqual(bridge.orb_state("THINKING", False, True), "thinking")
        self.assertEqual(bridge.orb_state("RUNNING CMD", False, True), "thinking")
        self.assertEqual(bridge.orb_state("IDLE", True, True), "speaking")
        self.assertEqual(bridge.orb_state("LISTENING", False, False), "muted")

    def test_transcript_sources(self):
        self.ui.log_message("open safari", "USER")
        self.ui.log_message("Opened Safari", "JARVIS")
        self.assertEqual([e[1]["source"] for e in self.ui.events], ["user", "aven"])

    def test_bootstrap_and_brain(self):
        boot = self.api.bootstrap()
        self.assertEqual(boot["app"], "Aven")
        self.assertIn("label", boot["hardware"])
        tiers = boot["brain"]["catalog"]["tiers"]
        self.assertEqual([t["id"] for t in tiers], ["light", "balanced", "pro", "ultra"])
        self.assertEqual(sum(m["recommended"] for t in tiers for m in t["models"]), 1)

    def test_save_settings_filters_and_clamps(self):
        s = self.api.save_settings({"auto_unload_minutes": 999, "routing_mode": "nonsense", "evil": 1})
        self.assertEqual(s["auto_unload_minutes"], 120)
        self.assertNotIn("evil", s)
        self.assertIn(s["routing_mode"], config.ROUTING_MODES)

    def test_big_model_needs_confirmation_on_small_mac(self):
        self.api._hw = bridge.hardware.HardwareInfo(ram_bytes=8 * 1024 ** 3, arch="arm64")
        res = self.api.download_model("llama-3.3-70b")
        self.assertFalse(res["ok"])
        self.assertIn("8 GB", res["confirm"])

    def test_use_model_requires_download(self):
        self.assertFalse(self.api.use_model("qwen3.5-2b")["ok"])

    def test_log_buffer_incremental(self):
        import logging
        buf = bridge.LogBuffer(capacity=3)
        logger = logging.getLogger("aven.test.buffer")
        logger.addHandler(buf)
        logger.setLevel(logging.INFO)
        for i in range(5):
            logger.info("line %d", i)
        lines = buf.since(0)
        self.assertEqual([l["text"][-6:] for l in lines], ["line 2", "line 3", "line 4"])
        self.assertEqual(buf.since(lines[-1]["id"]), [])
        logger.removeHandler(buf)

    def test_api_key_roundtrip(self):
        res = self.api.set_api_key("grok", "test-key-123")
        self.assertTrue(res["brain"]["keys"]["grok"])
        self.assertEqual(config.get_secret("GROK_API_KEY"), "test-key-123")
        self.api.set_api_key("grok", "")
        self.assertEqual(config.get_secret("GROK_API_KEY"), "")
        self.assertFalse(self.api.set_api_key("unknown", "x")["ok"])


if __name__ == "__main__":
    unittest.main()
