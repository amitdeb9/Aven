"""Milestone 2 tests: routing modes and the offline model in the LLM fallback chain.

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src import config  # noqa: E402
from src.core import llm_provider, llm_router  # noqa: E402
from src.local_ai import downloader, hardware  # noqa: E402
from src.local_ai.server_manager import LlamaServerManager  # noqa: E402
from tests.unit.test_local_ai import _fake_binary  # noqa: E402

MODEL_ID = "qwen3.5-2b"


class FakeCloud:
    def __init__(self, text="", error=None):
        self.text, self.error, self.calls = text, error, 0
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls += 1
        if self.error:
            raise RuntimeError(self.error)
        msg = types.SimpleNamespace(content=self.text)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


class RouterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = hardware.find_model(hardware.load_catalog(), MODEL_ID)
        path = downloader.model_path(cls.model)
        with open(path, "wb") as f:      # sparse placeholder with the catalog size
            f.truncate(cls.model["size_bytes"])
        cls.tmp = Path(tempfile.mkdtemp())
        cls.binary = _fake_binary(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        downloader.delete_model(cls.model)

    def setUp(self):
        self.cloud = FakeCloud(text="cloud says hi")
        self._orig_build = llm_provider.LLMProvider._build_candidates
        cloud = self.cloud

        def fake_cloud_chain(provider):
            provider.candidates = [provider._candidate("openrouter", cloud, "free-model", "vision-model")]
        llm_provider.LLMProvider._build_candidates = fake_cloud_chain
        self.manager = LlamaServerManager(downloader.model_path(self.model), binary=self.binary,
                                          port=0, watchdog_interval=0.1, startup_timeout=15)

    def tearDown(self):
        llm_provider.LLMProvider._build_candidates = self._orig_build
        self.manager.shutdown()

    def router(self, mode, model_id=MODEL_ID):
        return llm_router.RoutedLLM({"routing_mode": mode, "active_model": model_id,
                                     "auto_unload_minutes": 5}, manager=self.manager)

    def names(self, llm):
        return [c["name"] for c in llm.candidates]

    def test_cloud_only_ignores_local(self):
        llm = self.router(config.ROUTING_CLOUD_ONLY)
        self.assertEqual(self.names(llm), ["openrouter"])
        self.assertEqual(llm.generate("hi"), "cloud says hi")
        self.assertFalse(self.manager.is_running())

    def test_offline_only_uses_local_lazily(self):
        llm = self.router(config.ROUTING_OFFLINE_ONLY)
        self.assertEqual(self.names(llm), [llm_router.LOCAL_PROVIDER])
        self.assertFalse(self.manager.is_running(), "must not start before the first request")
        statuses = []
        llm.on_status = statuses.append
        self.assertEqual(llm.generate("hi", system_prompt="be brief"), "local says hi (2 msgs)")
        self.assertTrue(self.manager.is_running())
        self.assertEqual(statuses, ["Waking up offline brain..."])
        self.assertEqual(self.cloud.calls, 0, "offline mode must never call the cloud")

    def test_local_first_falls_back_to_cloud_and_keeps_order(self):
        bad = self.tmp / "crashing-server"
        bad.write_text("#!/bin/sh\nexit 1\n")
        bad.chmod(0o755)
        self.manager._binary = bad
        llm = self.router(config.ROUTING_LOCAL_FIRST)
        self.assertEqual(self.names(llm), [llm_router.LOCAL_PROVIDER, "openrouter"])
        self.assertEqual(llm.generate("hi"), "cloud says hi")
        self.assertEqual(self.names(llm)[0], llm_router.LOCAL_PROVIDER, "local stays first next time")

    def test_cloud_first_uses_local_when_offline(self):
        self.cloud.error = "Connection error (no internet)"
        llm = self.router(config.ROUTING_CLOUD_FIRST)
        self.assertEqual(self.names(llm), ["openrouter", llm_router.LOCAL_PROVIDER])
        self.assertEqual(llm.generate("hi"), "local says hi (1 msgs)")
        self.assertEqual(self.names(llm)[0], "openrouter", "cloud is retried first once Wi-Fi is back")
        self.cloud.error = None
        self.assertEqual(llm.generate("hi"), "cloud says hi")

    def test_vision_skips_local(self):
        llm = self.router(config.ROUTING_LOCAL_FIRST)
        self.cloud.text = "a desktop"
        self.assertEqual(llm.generate_vision("describe", b"\x89PNG"), "a desktop")
        self.assertFalse(self.manager.is_running())

    def test_sharing_starts_brain_for_other_devices(self):
        config.set_secret(llm_router.LOCAL_SHARE_KEY, "aven-test-key")
        llm = llm_router.RoutedLLM({"routing_mode": config.ROUTING_CLOUD_ONLY, "active_model": MODEL_ID,
                                    "auto_unload_minutes": 5, "share_local_llm": True}, manager=self.manager)
        deadline = time.monotonic() + 10
        while not self.manager.is_running() and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertTrue(self.manager.is_running(), "a shared brain starts without waiting for a request")
        self.assertEqual((self.manager.share, self.manager.api_key, self.manager.alias), (True, "aven-test-key", MODEL_ID))
        llm.reconfigure({"routing_mode": config.ROUTING_CLOUD_ONLY, "active_model": MODEL_ID, "share_local_llm": False})
        self.assertFalse(self.manager.share)

    def test_offline_without_download_has_no_brain(self):
        llm = self.router(config.ROUTING_OFFLINE_ONLY, model_id="llama-3.3-70b")
        self.assertEqual(llm.candidates, [])
        self.assertFalse(llm.is_available)
        self.assertEqual(llm.generate("hi"), "")

    def test_reconfigure_switches_mode(self):
        llm = self.router(config.ROUTING_CLOUD_ONLY)
        llm.reconfigure({"routing_mode": config.ROUTING_OFFLINE_ONLY, "active_model": MODEL_ID})
        self.assertEqual(self.names(llm), [llm_router.LOCAL_PROVIDER])
        self.assertEqual(llm.active_provider, llm_router.LOCAL_PROVIDER)


if __name__ == "__main__":
    unittest.main()
