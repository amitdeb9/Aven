"""Your saved voice commands: the recording and what Aven understood, so you can listen back.

Only kept while Settings → My voice → "Save my voice commands" is on. Each command is a small
16 kHz WAV in ~/Library/Application Support/Aven/voice_history/ plus one line in index.json.
Deleting removes the file from disk for good (not the Trash).
"""

import json
import logging
import os
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

from src import config as app_config

logger = logging.getLogger("aven")

MAX_ITEMS = 500           # oldest recordings are deleted beyond this (about 30 MB)
SAMPLE_RATE = 16000

_lock = threading.Lock()


def folder() -> Path:
    path = app_config.app_support_dir() / "voice_history"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _index_path() -> Path:
    return folder() / "index.json"


def _read() -> List[Dict[str, Any]]:
    try:
        items = json.loads(_index_path().read_text(encoding="utf-8"))
        return items if isinstance(items, list) else []
    except (OSError, ValueError):
        return []


def _write(items: List[Dict[str, Any]]) -> None:
    tmp = _index_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, _index_path())


def enabled() -> bool:
    return bool(app_config.load_settings().get("save_voice_commands"))


def save(audio: bytes, text: str, sample_rate: int = SAMPLE_RATE) -> Optional[Dict[str, Any]]:
    """Keep one command (16-bit mono PCM) with its text. Does nothing while the switch is off."""
    if not audio or not enabled():
        return None
    item_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    path = folder() / f"{item_id}.wav"
    try:
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sample_rate)
            w.writeframes(audio)
        item = {"id": item_id, "time": time.time(), "text": (text or "").strip(),
                "seconds": round(len(audio) / 2 / sample_rate, 1)}
        with _lock:
            items = _read()
            items.append(item)
            for old in items[:-MAX_ITEMS]:
                _remove_file(old["id"])
            _write(items[-MAX_ITEMS:])
        return item
    except OSError as e:
        logger.warning(f"Couldn't save the voice command: {e}")
        return None


def items() -> List[Dict[str, Any]]:
    """Newest first; entries whose file is gone are dropped."""
    with _lock:
        kept = [i for i in _read() if (folder() / f"{i['id']}.wav").exists()]
    return list(reversed(kept))


def path(item_id: str) -> Optional[Path]:
    if not item_id or "/" in item_id or ".." in item_id:
        return None
    p = folder() / f"{item_id}.wav"
    return p if p.exists() else None


def _remove_file(item_id: str) -> None:
    p = path(item_id)
    if p is not None:
        try:
            p.unlink()
        except OSError:
            pass


def delete(item_id: str) -> bool:
    """Delete one recording permanently."""
    with _lock:
        all_items = _read()
        left = [i for i in all_items if i.get("id") != item_id]
        _remove_file(item_id)
        _write(left)
    return len(left) < len(all_items)


def delete_all() -> int:
    """Delete every recording permanently; returns how many were removed."""
    with _lock:
        count = 0
        for wav in folder().glob("*.wav"):
            try:
                wav.unlink()
                count += 1
            except OSError:
                pass
        _write([])
    return count


def total_bytes() -> int:
    return sum(f.stat().st_size for f in folder().glob("*.wav"))
