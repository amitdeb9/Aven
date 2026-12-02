"""Lifecycle of the bundled llama-server: lazy start, health wait, idle auto-unload.

llama-server never runs at app startup. The first local-AI request starts it and
waits for /health; a watchdog stops it after `idle_timeout` seconds without use so
the model's memory goes back to macOS (critical on 8 GB Macs).

Usage:
    manager = LlamaServerManager(model_file, context=4096)
    with manager.session():              # starts the server if needed
        call_openai_compatible(manager.base_url)
"""

import atexit
import logging
import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator, List, Optional

from src.config import LOGGER_NAME, LOCAL_LLM_HOST, LOCAL_LLM_PORT, logs_dir, resource_path
from src.local_ai.hardware import cpu_arch

log = logging.getLogger(f"{LOGGER_NAME}.llama")

DEFAULT_IDLE_TIMEOUT = 5 * 60
STARTUP_TIMEOUT = 120.0
WATCHDOG_INTERVAL = 5.0

StatusCallback = Callable[[str], None]

# llama-server is on loopback: never route these requests through a system/HTTP proxy
LOOPBACK_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class LocalServerError(Exception):
    pass


def find_server_binary(arch: Optional[str] = None) -> Path:
    """Bundled binary for this Mac's architecture.

    AVEN_LLAMA_SERVER overrides the path; a llama-server on PATH is used as a
    development fallback when the bundled one is missing.
    """
    override = os.environ.get("AVEN_LLAMA_SERVER")
    if override:
        return Path(override)
    bundled = resource_path(f"bin/{arch or cpu_arch()}/llama-server")
    if bundled.exists():
        return bundled
    on_path = shutil.which("llama-server")
    if on_path:
        return Path(on_path)
    raise LocalServerError("The offline brain engine is missing from this copy of Aven.")


def _port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def _any_free_port(host: str) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


class LlamaServerManager:
    def __init__(self, model_path: Path, context: int = 4096,
                 idle_timeout: float = DEFAULT_IDLE_TIMEOUT,
                 binary: Optional[Path] = None, arch: Optional[str] = None,
                 host: str = LOCAL_LLM_HOST, port: int = LOCAL_LLM_PORT,
                 watchdog_interval: float = WATCHDOG_INTERVAL,
                 startup_timeout: float = STARTUP_TIMEOUT,
                 alias: str = ""):
        self.model_path = Path(model_path)
        self.context = context
        self.idle_timeout = idle_timeout
        self.arch = arch or cpu_arch()
        self._binary = binary
        self.host = host
        self.preferred_port = port
        self.port = port
        self.watchdog_interval = watchdog_interval
        self.startup_timeout = startup_timeout
        self.alias = alias           # model name other apps use in requests
        # Share with other devices: listen on the network, require a key, never auto-unload
        self.share = False
        self.api_key = ""

        self._proc: Optional[subprocess.Popen] = None
        self._log_file = None
        self._lock = threading.RLock()
        self._last_used = 0.0
        self._in_flight = 0
        self._watchdog: Optional[threading.Thread] = None
        self._shutdown = threading.Event()
        atexit.register(self.stop)

    # ── Properties ──

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}/v1"

    @property
    def bind_host(self) -> str:
        return "0.0.0.0" if self.share else self.host

    def is_running(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    @property
    def pid(self) -> Optional[int]:
        with self._lock:
            return self._proc.pid if self.is_running() else None

    # ── Configuration ──

    def set_idle_timeout(self, seconds: float) -> None:
        self.idle_timeout = max(30.0, float(seconds))

    def set_model(self, model_path: Path, context: int, alias: str = "") -> None:
        """Switch models; a running server is stopped and restarts lazily."""
        with self._lock:
            if Path(model_path) != self.model_path or context != self.context or alias != self.alias:
                self.stop()
                self.model_path, self.context, self.alias = Path(model_path), context, alias

    def set_sharing(self, share: bool, api_key: str = "") -> None:
        """Serve other devices on the network (restarts the server if this changes)."""
        with self._lock:
            if bool(share) != self.share or (share and api_key != self.api_key):
                self.stop()
            self.share, self.api_key = bool(share), api_key

    # ── Lifecycle ──

    def build_command(self) -> List[str]:
        cmd = [
            str(self._binary or find_server_binary(self.arch)),
            "--model", str(self.model_path),
            "--host", self.bind_host,
            "--port", str(self.port),
            "--ctx-size", str(self.context),
            "--jinja",                       # chat templates with tool calling
            "--reasoning-budget", "0",       # no hidden "thinking": voice answers must be quick
        ]
        if self.alias:
            cmd += ["--alias", self.alias]
        if self.share and self.api_key:
            cmd += ["--api-key-file", str(self._key_file())]  # a file, so the key never shows in logs or `ps`
        if self.arch == "arm64":
            cmd += ["--n-gpu-layers", "99"]  # all layers on the Metal GPU
        else:
            cmd += ["--n-gpu-layers", "0", "--threads", str(max(1, (os.cpu_count() or 4) // 2))]
        return cmd

    def _key_file(self) -> Path:
        path = logs_dir().parent / "local_api_key"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(self.api_key + "\n")
        return path

    def ensure_running(self, on_status: Optional[StatusCallback] = None) -> str:
        """Start llama-server if needed and block until healthy. Returns base_url."""
        with self._lock:
            self._last_used = time.monotonic()
            if self.is_running():
                return self.base_url
            if not self.model_path.exists():
                raise LocalServerError("The offline brain hasn't been downloaded yet.")
            if on_status:
                on_status("Waking up offline brain...")
            self._start()
            self._wait_healthy()
            self._last_used = time.monotonic()
            self._start_watchdog()
            return self.base_url

    @contextmanager
    def session(self, on_status: Optional[StatusCallback] = None) -> Iterator[str]:
        """Keep the server alive for the duration of one request."""
        with self._lock:
            self._in_flight += 1
        try:
            yield self.ensure_running(on_status)
        finally:
            with self._lock:
                self._in_flight -= 1
                self._last_used = time.monotonic()

    def touch(self) -> None:
        self._last_used = time.monotonic()

    def stop(self) -> None:
        with self._lock:
            proc, self._proc = self._proc, None
            log_file, self._log_file = self._log_file, None
        if proc is not None and proc.poll() is None:
            log.info("Stopping llama-server (pid %s)", proc.pid)
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        if log_file:
            log_file.close()

    def shutdown(self) -> None:
        """Stop the server and the watchdog for good (app quit)."""
        self._shutdown.set()
        self.stop()

    def _start(self) -> None:
        if self.preferred_port and _port_free(self.bind_host, self.preferred_port):
            self.port = self.preferred_port
        else:
            self.port = _any_free_port(self.bind_host)  # 8080 taken by another app
        cmd = self.build_command()
        log.info("Starting llama-server: %s", " ".join(cmd))
        self._log_file = open(logs_dir() / "llama-server.log", "ab")
        self._proc = subprocess.Popen(cmd, stdout=self._log_file, stderr=subprocess.STDOUT,
                                      stdin=subprocess.DEVNULL, start_new_session=True)

    def _wait_healthy(self) -> None:
        deadline = time.monotonic() + self.startup_timeout
        url = f"http://{self.host}:{self.port}/health"
        last_error = "no response"
        while time.monotonic() < deadline:
            if self._proc is None or self._proc.poll() is not None:
                code = self._proc.returncode if self._proc else None
                self._log_server_tail(f"exited with code {code}")
                self.stop()
                raise LocalServerError(f"The offline brain stopped while starting (exit code {code}).")
            try:
                with LOOPBACK_OPENER.open(url, timeout=2) as resp:
                    if resp.status == 200:
                        log.info("llama-server healthy on port %s", self.port)
                        return
            except urllib.error.HTTPError as e:
                last_error = f"HTTP {e.code}"
                e.close()  # 503 while the model is still loading
            except (urllib.error.URLError, OSError) as e:
                last_error = repr(e)  # not listening yet
            time.sleep(0.2)
        self._log_server_tail(f"not healthy after {self.startup_timeout:.0f}s (last: {last_error})")
        self.stop()
        raise LocalServerError("The offline brain took too long to start.")

    def _log_server_tail(self, reason: str, lines: int = 20) -> None:
        """Put the end of llama-server.log into Aven's log to explain a failed start."""
        if self._log_file:
            self._log_file.flush()
        try:
            tail = (logs_dir() / "llama-server.log").read_text(errors="replace").splitlines()[-lines:]
        except OSError:
            tail = []
        log.warning("llama-server %s on port %s. Last output:\n%s", reason, self.port, "\n".join(tail))

    # ── Idle watchdog ──

    def _start_watchdog(self) -> None:
        # One long-lived watchdog; it simply idles while the server is stopped.
        if self._watchdog and self._watchdog.is_alive():
            return
        self._watchdog = threading.Thread(target=self._watch, name="llama-idle-watchdog", daemon=True)
        self._watchdog.start()

    def _watch(self) -> None:
        while not self._shutdown.wait(self.watchdog_interval):
            with self._lock:
                if not self.is_running():
                    continue
                idle = time.monotonic() - self._last_used
                if self._in_flight == 0 and idle >= self.idle_timeout and not self.share:
                    log.info("Unloading offline brain after %.0fs idle", idle)
                    self.stop()
