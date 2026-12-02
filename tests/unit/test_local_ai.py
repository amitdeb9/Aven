"""Milestone 1 tests: config storage, hardware tiers, downloader, llama-server lifecycle.

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import hashlib
import http.server
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

_tmp_home = tempfile.TemporaryDirectory()
os.environ["AVEN_HOME"] = _tmp_home.name

from src import config  # noqa: E402
from src.local_ai import downloader, hardware  # noqa: E402
from src.local_ai.server_manager import LlamaServerManager, LocalServerError  # noqa: E402

GIB = 1024 ** 3


class ConfigTests(unittest.TestCase):
    def test_app_support_layout(self):
        home = config.app_support_dir()
        for sub in ("models", "voice_profile", "logs"):
            self.assertTrue((home / sub).is_dir())

    def test_settings_defaults_and_merge(self):
        self.assertEqual(config.load_settings()["auto_unload_minutes"], 5)
        config.save_settings({"routing_mode": config.ROUTING_LOCAL_FIRST})
        self.assertEqual(config.load_settings()["routing_mode"], config.ROUTING_LOCAL_FIRST)
        config.save_settings({"routing_mode": "bogus"})
        self.assertEqual(config.load_settings()["routing_mode"], config.ROUTING_CLOUD_ONLY)

    def test_secrets_private_and_env_import(self):
        env = Path(_tmp_home.name) / "legacy.env"
        env.write_text('GEMINI_API_KEY="abc123"\nGROK_API_KEY=your_key_here\nOTHER=x\n')
        self.assertEqual(config.import_env_file(env), 1)
        self.assertEqual(config.get_secret("GEMINI_API_KEY"), "abc123")
        self.assertEqual(stat.S_IMODE(config.secrets_path().stat().st_mode), 0o600)
        config.set_secret("GEMINI_API_KEY", "")
        self.assertEqual(config.get_secret("GEMINI_API_KEY"), "")

    def test_resource_path_dev(self):
        self.assertTrue(config.resource_path("src/local_ai/catalog.json").exists())


class HardwareTests(unittest.TestCase):
    catalog = hardware.load_catalog()

    def info(self, gb, arch="arm64"):
        return hardware.HardwareInfo(ram_bytes=gb * GIB, arch=arch)

    def test_tier_per_ram(self):
        for gb, tier in [(8, "light"), (16, "balanced"), (18, "balanced"), (24, "pro"),
                         (32, "pro"), (64, "ultra"), (128, "ultra")]:
            self.assertEqual(hardware.recommended_tier_id(self.catalog, gb), tier, gb)

    def test_8gb_recommends_small_model_and_warns_on_big(self):
        info = self.info(8)
        model = hardware.recommended_model(self.catalog, info)
        self.assertLess(model["size_bytes"], 2.5 * 1e9)
        self.assertIsNone(hardware.ram_warning(model, info))
        big = hardware.find_model(self.catalog, "qwen3.5-9b")
        self.assertIn("8 GB", hardware.ram_warning(big, info))

    def test_annotation_and_label(self):
        annotated = hardware.annotate_catalog(self.catalog, self.info(16, "x86_64"))
        self.assertEqual(annotated["hardware"]["label"], "16 GB Intel Mac")
        recommended = [m["id"] for t in annotated["tiers"] for m in t["models"] if m["recommended"]]
        self.assertEqual(recommended, ["qwen3.5-9b"])

    def test_catalog_entries_complete(self):
        for tier in self.catalog["tiers"]:
            for m in tier["models"]:
                self.assertEqual(len(m["sha256"]), 64)
                self.assertTrue(m["file"].endswith(".gguf"))
                self.assertGreaterEqual(m["min_ram_gb"], 8)

    def test_detect_runs(self):
        info = hardware.detect()
        self.assertIn(info.arch, ("arm64", "x86_64"))
        self.assertGreaterEqual(info.ram_gb, 1)


# ── Downloader against a local Range-capable server ──

PAYLOAD = os.urandom(3 * 1024 * 1024 + 123)


class _RangeHandler(http.server.BaseHTTPRequestHandler):
    throttle = 0.0

    def do_GET(self):
        start = 0
        rng = self.headers.get("Range")
        if rng:
            start = int(rng.split("=")[1].split("-")[0])
            if start >= len(PAYLOAD):
                self.send_response(416)
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(PAYLOAD) - 1}/{len(PAYLOAD)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(PAYLOAD) - start))
        self.end_headers()
        try:
            for i in range(start, len(PAYLOAD), 256 * 1024):
                self.wfile.write(PAYLOAD[i:i + 256 * 1024])
                time.sleep(self.throttle)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *a):
        pass


class DownloaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RangeHandler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        _RangeHandler.throttle = 0.0

    def model(self, sha=None):
        return {"id": "test", "repo": "org/repo", "file": "test.gguf", "size_bytes": len(PAYLOAD),
                "sha256": sha or hashlib.sha256(PAYLOAD).hexdigest()}

    def test_full_download_verifies(self):
        events = []
        d = downloader.ModelDownloader(self.model(), self.dir, events.append, base_url=self.base)
        d.start()
        self.assertEqual(d.wait(10), downloader.DONE, d.error)
        self.assertEqual((self.dir / "test.gguf").read_bytes(), PAYLOAD)
        self.assertEqual(events[-1]["percent"], 100.0)
        self.assertTrue(downloader.is_downloaded(self.model(), self.dir))

    def test_pause_and_resume(self):
        _RangeHandler.throttle = 0.05
        d = downloader.ModelDownloader(self.model(), self.dir, base_url=self.base)
        d.start()
        while d.downloaded < 512 * 1024:
            time.sleep(0.01)
        d.pause()
        self.assertEqual(d.wait(10), downloader.PAUSED)
        partial = (self.dir / "test.gguf.part").stat().st_size
        self.assertTrue(0 < partial < len(PAYLOAD))

        _RangeHandler.throttle = 0.0
        d2 = downloader.ModelDownloader(self.model(), self.dir, base_url=self.base)
        self.assertEqual(d2.downloaded, partial)
        d2.start()
        self.assertEqual(d2.wait(10), downloader.DONE, d2.error)
        self.assertEqual((self.dir / "test.gguf").read_bytes(), PAYLOAD)

    def test_double_click_then_pause_really_stops(self):
        """Clicking Download twice while it connects must not start a second, unpausable download."""
        from src.ui import bridge
        _RangeHandler.throttle = 0.05
        model, base, dest = {**self.model(), "min_ram_gb": 1}, self.base, self.dir
        api = bridge.Api(bridge.AvenUI(), start_engine=lambda: None, open_settings=lambda p: None, hide_popover=lambda: None)
        orig_find, orig_cls = bridge.hardware.find_model, bridge.downloader.ModelDownloader
        bridge.hardware.find_model = lambda catalog, mid: model
        bridge.downloader.ModelDownloader = lambda m, on_progress=None: orig_cls(m, dest, on_progress, base_url=base)
        try:
            for _ in range(3):
                api.download_model("test", confirmed=True)
            dl = api._downloads["test"]
            self.assertEqual(dl.state, downloader.DOWNLOADING, "shows downloading straight away")
            self.assertEqual(sum(t.name == "download-test" for t in threading.enumerate()), 1)
            while dl.downloaded < 512 * 1024:
                time.sleep(0.01)
            api.pause_download("test")
            self.assertEqual(dl.state, downloader.PAUSED, "card shows paused the moment you click")
            self.assertEqual(dl.wait(10), downloader.PAUSED)
            part = self.dir / "test.gguf.part"
            size = part.stat().st_size
            time.sleep(0.5)
            self.assertEqual(part.stat().st_size, size, "file must stop growing after Pause")
            self.assertEqual(dl.status()["speed_mb_s"], 0)

            # Pause → Resume → Pause → Resume in quick succession, then it must finish intact
            for _ in range(3):
                api.download_model("test", confirmed=True)
                self.assertEqual(dl.state, downloader.DOWNLOADING)
                time.sleep(0.01)
                api.pause_download("test")
                self.assertEqual(dl.state, downloader.PAUSED)
            _RangeHandler.throttle = 0.0
            api.download_model("test", confirmed=True)
            self.assertIs(api._downloads["test"], dl)
            self.assertEqual(dl.wait(20), downloader.DONE, dl.error)
            self.assertEqual((self.dir / "test.gguf").read_bytes(), PAYLOAD)
            self.assertLessEqual(sum(t.name == "download-test" for t in threading.enumerate()), 1)
        finally:
            bridge.hardware.find_model, bridge.downloader.ModelDownloader = orig_find, orig_cls

    def test_checksum_mismatch_removes_file(self):
        d = downloader.ModelDownloader(self.model(sha="0" * 64), self.dir, base_url=self.base)
        d.start()
        self.assertEqual(d.wait(10), downloader.ERROR)
        self.assertIn("damaged", d.error)
        self.assertFalse((self.dir / "test.gguf").exists())
        self.assertFalse((self.dir / "test.gguf.part").exists())

    def test_insufficient_disk_space(self):
        huge = dict(self.model(), size_bytes=10 ** 15)
        d = downloader.ModelDownloader(huge, self.dir, base_url=self.base)
        d.start()
        self.assertEqual(d.wait(10), downloader.ERROR)
        self.assertIn("Not enough free space", d.error)


# ── llama-server lifecycle (8 GB lazy-load / auto-unload) ──

def _fake_binary(directory: Path) -> Path:
    script = directory / "llama-server"
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{ROOT / "tests" / "unit" / "fake_llama_server.py"}" "$@"\n')
    script.chmod(0o755)
    return script


class ServerManagerTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.model = self.dir / "model.gguf"
        self.model.write_bytes(b"GGUF")
        self.mgr = LlamaServerManager(self.model, context=4096, idle_timeout=1.0,
                                      binary=_fake_binary(self.dir), port=0,
                                      watchdog_interval=0.1, startup_timeout=15)

    def tearDown(self):
        self.mgr.shutdown()

    def test_lazy_not_started_until_needed(self):
        self.assertFalse(self.mgr.is_running())
        self.assertIsNone(self.mgr.pid)

    def test_starts_on_demand_and_reports_status(self):
        statuses = []
        url = self.mgr.ensure_running(statuses.append)
        self.assertTrue(self.mgr.is_running())
        self.assertTrue(url.startswith("http://127.0.0.1:") and url.endswith("/v1"))
        self.assertEqual(statuses, ["Waking up offline brain..."])
        pid = self.mgr.pid
        self.mgr.ensure_running()
        self.assertEqual(self.mgr.pid, pid, "second request must reuse the running server")

    def test_auto_unload_after_idle(self):
        self.mgr.ensure_running()
        pid = self.mgr.pid
        deadline = time.monotonic() + 5
        while self.mgr.is_running() and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertFalse(self.mgr.is_running(), "server should unload after idle timeout")
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        self.mgr.ensure_running()
        self.assertTrue(self.mgr.is_running(), "server should restart lazily after unload")

    def test_no_unload_during_request(self):
        with self.mgr.session():
            time.sleep(1.6)  # longer than idle_timeout
            self.assertTrue(self.mgr.is_running())

    def test_arch_flags(self):
        self.mgr.arch = "arm64"
        self.assertIn("99", self.mgr.build_command())
        self.mgr.arch = "x86_64"
        cmd = self.mgr.build_command()
        self.assertIn("--threads", cmd)
        self.assertEqual(cmd[cmd.index("--host") + 1], "127.0.0.1")
        self.assertEqual(cmd[cmd.index("--reasoning-budget") + 1], "0")

    def test_sharing_listens_on_network_with_key_and_stays_loaded(self):
        self.mgr.set_sharing(True, "aven-secret")
        cmd = self.mgr.build_command()
        self.assertEqual(cmd[cmd.index("--host") + 1], "0.0.0.0")
        key_file = Path(cmd[cmd.index("--api-key-file") + 1])
        self.assertEqual(key_file.read_text().strip(), "aven-secret")
        self.assertEqual(stat.S_IMODE(key_file.stat().st_mode), 0o600)
        self.assertNotIn("aven-secret", " ".join(cmd), "key must never appear on the command line")
        self.mgr.ensure_running()
        time.sleep(1.6)  # longer than idle_timeout
        self.assertTrue(self.mgr.is_running(), "a shared brain must not auto-unload")
        self.mgr.set_sharing(False)
        self.assertFalse(self.mgr.is_running(), "turning sharing off restarts on loopback")
        cmd = self.mgr.build_command()
        self.assertEqual(cmd[cmd.index("--host") + 1], "127.0.0.1")
        self.assertNotIn("--api-key-file", cmd)

    def test_missing_model(self):
        self.model.unlink()
        with self.assertRaises(LocalServerError):
            self.mgr.ensure_running()

    def test_crash_on_start_reports_error(self):
        bad = self.dir / "bad-server"
        bad.write_text("#!/bin/sh\nexit 3\n")
        bad.chmod(0o755)
        self.mgr._binary = bad
        with self.assertRaises(LocalServerError) as ctx:
            self.mgr.ensure_running()
        self.assertIn("exit code 3", str(ctx.exception))
        self.assertFalse(self.mgr.is_running())


if __name__ == "__main__":
    unittest.main()
