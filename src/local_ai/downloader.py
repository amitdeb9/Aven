"""Resumable model downloader with free-space check and SHA256 verification.

Downloads stream into `<file>.part` inside the models folder. Pausing keeps the
partial file; starting again resumes with an HTTP Range request. The file is
only renamed to its final name after its SHA256 matches the catalog.
"""

import hashlib
import logging
import os
import shutil
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from src.config import APP_NAME, LOGGER_NAME, VERSION, models_dir

log = logging.getLogger(f"{LOGGER_NAME}.downloader")

HF_BASE_URL = "https://huggingface.co"
CHUNK_SIZE = 1024 * 1024
READ_SIZE = 64 * 1024                   # small reads: Pause and progress stay responsive on slow Wi-Fi
DISK_MARGIN_BYTES = 512 * 1024 * 1024   # keep this much free after the download
PROGRESS_INTERVAL = 0.25                # seconds between progress callbacks

IDLE, DOWNLOADING, PAUSED, VERIFYING, DONE, ERROR = (
    "idle", "downloading", "paused", "verifying", "done", "error")

ProgressCallback = Callable[[Dict[str, Any]], None]


class DownloadError(Exception):
    pass


class _Paused(Exception):
    pass


def model_path(model: Dict[str, Any], dest_dir: Optional[Path] = None) -> Path:
    return Path(dest_dir or models_dir()) / model["file"]


def is_downloaded(model: Dict[str, Any], dest_dir: Optional[Path] = None) -> bool:
    path = model_path(model, dest_dir)
    return path.exists() and path.stat().st_size == model["size_bytes"]


def delete_model(model: Dict[str, Any], dest_dir: Optional[Path] = None) -> None:
    path = model_path(model, dest_dir)
    for p in (path, path.with_name(path.name + ".part")):
        try:
            p.unlink()
        except FileNotFoundError:
            pass


class ModelDownloader:
    """Downloads one catalog model on a background thread."""

    def __init__(self, model: Dict[str, Any], dest_dir: Optional[Path] = None,
                 on_progress: Optional[ProgressCallback] = None, base_url: str = HF_BASE_URL):
        self.model = model
        self.dest = model_path(model, dest_dir)
        self.part = self.dest.with_name(self.dest.name + ".part")
        self.url = f"{base_url}/{model['repo']}/resolve/main/{model['file']}"
        self.total = int(model["size_bytes"])
        self.on_progress = on_progress
        self.state = DONE if is_downloaded(model, dest_dir) else IDLE
        self.error: Optional[str] = None
        self.downloaded = self.part.stat().st_size if self.part.exists() else 0
        # Each run gets its own cancel flag. Pause sets it and shows "paused" at once; a run
        # that is cancelled never touches the state again, and the next run waits for it to
        # let go of the file — so there is only ever one writer.
        self._cancel = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._speed = 0.0

    # ── Public API ──

    @property
    def is_active(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._cancel.is_set())

    def start(self) -> None:
        with self._lock:
            if self.state == DONE or self.is_active:
                return
            previous = self._thread if self._thread and self._thread.is_alive() else None
            cancel = self._cancel = threading.Event()
            self.error = None
            # Show "downloading" at once: while connecting the state used to stay idle, so a
            # second click started a second, unpausable download into the same file
            self.state = DOWNLOADING
            self._thread = threading.Thread(target=self._run, args=(cancel, previous),
                                            name=f"download-{self.model['id']}", daemon=True)
            self._thread.start()
        self._emit()

    def pause(self) -> None:
        with self._lock:
            self._cancel.set()
            if self.state not in (DOWNLOADING, VERIFYING):
                return
            self.state = PAUSED      # at once — the worker may still be inside a slow network read
            self._speed = 0.0
        self._emit()

    def wait(self, timeout: Optional[float] = None) -> str:
        if self._thread:
            self._thread.join(timeout)
        return self.state

    def delete(self) -> None:
        self.pause()
        self.wait(10)
        delete_model(self.model, self.dest.parent)
        self.downloaded = 0
        self.state = IDLE

    def status(self) -> Dict[str, Any]:
        remaining = max(self.total - self.downloaded, 0)
        return {
            "model_id": self.model["id"],
            "state": self.state,
            "downloaded": self.downloaded,
            "total": self.total,
            "percent": round(100.0 * self.downloaded / self.total, 1) if self.total else 0.0,
            "speed_mb_s": round(self._speed / 1e6, 2),
            "eta_seconds": int(remaining / self._speed) if self._speed > 0 else None,
            "error": self.error,
        }

    # ── Worker ──

    def _emit(self, cancel: Optional[threading.Event] = None) -> None:
        if cancel is not None and cancel.is_set():
            return  # a paused run must not make the card look like it's still downloading
        if self.on_progress:
            try:
                self.on_progress(self.status())
            except Exception:
                log.exception("Progress callback failed")

    def _run(self, cancel: threading.Event, previous: Optional[threading.Thread] = None) -> None:
        if previous is not None:
            previous.join()  # the paused run exits at its next read (at most the socket timeout)
        try:
            if cancel.is_set():
                raise _Paused()
            self._download(cancel)
        except _Paused:
            pass             # pause() already set the state and told the UI
        except DownloadError as e:
            if cancel.is_set():
                return
            self.state, self.error = ERROR, str(e)
            log.warning("Download of %s failed: %s", self.model["id"], e)
        except (OSError, urllib.error.URLError) as e:
            if cancel.is_set():
                return
            if isinstance(getattr(e, "reason", e), ssl.SSLError):
                msg = "Couldn't make a secure connection to the download server. Please update Aven and try again."
            else:
                msg = "Download interrupted. Check your internet connection and try again."
            self.state, self.error = ERROR, msg
            log.warning("Download of %s interrupted: %s", self.model["id"], e)
        self._speed = 0.0
        self._emit(cancel)

    def _check_disk_space(self, existing: int) -> None:
        free = shutil.disk_usage(self.dest.parent).free
        needed = self.total - existing + DISK_MARGIN_BYTES
        if free < needed:
            raise DownloadError(
                f"Not enough free space. This needs {needed / 1e9:.1f} GB free, "
                f"but your Mac has {free / 1e9:.1f} GB.")

    def _set_state(self, cancel: threading.Event, state: str) -> None:
        with self._lock:
            if cancel.is_set():
                raise _Paused()
            self.state = state
        self._emit(cancel)

    def _hash_existing(self, hasher: "hashlib._Hash", length: int, cancel: threading.Event) -> None:
        self._set_state(cancel, VERIFYING)
        with open(self.part, "rb") as f:
            remaining = length
            while remaining:
                if cancel.is_set():
                    raise _Paused()
                chunk = f.read(min(CHUNK_SIZE * 8, remaining))
                if not chunk:
                    break
                hasher.update(chunk)
                remaining -= len(chunk)

    def _open(self, start: int):
        headers = {"User-Agent": f"{APP_NAME}/{VERSION}"}
        if start:
            headers["Range"] = f"bytes={start}-"
        req = urllib.request.Request(self.url, headers=headers)
        try:
            return urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as e:
            if e.code == 416 and start == self.total:
                return None  # already have every byte
            raise DownloadError(f"The download server refused the request (HTTP {e.code}).") from e

    def _download(self, cancel: threading.Event) -> None:
        self.dest.parent.mkdir(parents=True, exist_ok=True)
        existing = self.part.stat().st_size if self.part.exists() else 0
        if existing > self.total:
            self.part.unlink()
            existing = 0
        self._check_disk_space(existing)

        hasher = hashlib.sha256()
        if existing:
            self._hash_existing(hasher, existing, cancel)

        if cancel.is_set():
            raise _Paused()
        resp = self._open(existing)
        if resp is not None:
            with resp:
                if existing and resp.status != 206:
                    # Server ignored the Range header: start over from scratch.
                    existing, hasher = 0, hashlib.sha256()
                self.downloaded = existing
                self._set_state(cancel, DOWNLOADING)
                self._stream(resp, hasher, append=existing > 0, cancel=cancel)

        if self.downloaded != self.total:
            raise DownloadError("The download ended early. Press Download to resume.")

        self._set_state(cancel, VERIFYING)
        if hasher.hexdigest() != self.model["sha256"].lower():
            self.part.unlink(missing_ok=True)
            self.downloaded = 0
            raise DownloadError("The downloaded file was damaged and has been removed. Please download again.")
        with self._lock:
            if cancel.is_set():
                raise _Paused()
            os.replace(self.part, self.dest)
            self.state = DONE
        log.info("Downloaded and verified %s", self.dest.name)

    def _stream(self, resp, hasher: "hashlib._Hash", append: bool, cancel: threading.Event) -> None:
        window_start, window_bytes = time.monotonic(), 0
        last_emit = 0.0
        with open(self.part, "ab" if append else "wb") as f:
            while True:
                if cancel.is_set():
                    raise _Paused()
                chunk = resp.read1(READ_SIZE)  # returns what has arrived instead of waiting for a full block
                if not chunk:
                    break
                if cancel.is_set():
                    raise _Paused()  # paused during the read: drop it, Resume re-fetches from the file's end
                if self.downloaded + len(chunk) > self.total:
                    raise DownloadError("The server sent more data than expected. Please try again.")
                f.write(chunk)
                hasher.update(chunk)
                self.downloaded += len(chunk)
                window_bytes += len(chunk)

                now = time.monotonic()
                if now - window_start >= 1.0:
                    self._speed = window_bytes / (now - window_start)
                    window_start, window_bytes = now, 0
                if now - last_emit >= PROGRESS_INTERVAL:
                    last_emit = now
                    self._emit(cancel)
