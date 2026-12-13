"""Pre-rendered voice clips for Aven's short fixed phrases ("Yes, Boss?", reminder lines, 1-20).

Synthesising speech takes 1-2 s (the online voice) on every call; a clip rendered once and kept
on disk plays the moment it is needed, with no network. Clips are keyed by the voice that made
them, so switching voices in Settings renders a fresh set instead of mixing voices.

Each clip is trimmed to its speech: the online voice pads a short word like "7" with over a second
of silence, which would keep the microphone deaf after "Yes, Boss?" and smear a one-second count.
"""

import hashlib
import logging
import os
import subprocess
import threading
import wave
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple

logger = logging.getLogger("aven")

# A renderer gets (text, path without extension) and returns the file it wrote
Renderer = Callable[[str, str], str]


class PhraseCache:
    def __init__(self, folder: Path, voices: Callable[[], List[Tuple[str, Renderer]]]):
        """`voices()` lists (voice id, renderer) best first, e.g. the online voice, then the Mac's."""
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._voices = voices
        self._lock = threading.Lock()

    def _stem(self, voice_id: str, text: str) -> str:
        digest = hashlib.sha1(f"{voice_id}|{text}".encode("utf-8")).hexdigest()[:20]
        return str(self.folder / digest)

    @staticmethod
    def _existing(stem: str) -> Optional[str]:
        for ext in (".wav", ".mp3", ".aiff"):
            path = stem + ext
            if os.path.exists(path) and os.path.getsize(path) > 0:
                return path
        return None

    def get(self, text: str) -> Optional[str]:
        """The clip for `text` in the best voice that has one, or None (not rendered yet)."""
        text = (text or "").strip()
        if not text:
            return None
        for voice_id, _ in self._voices():
            path = self._existing(self._stem(voice_id, text))
            if path:
                return path
        return None

    def render(self, text: str) -> Optional[str]:
        """Make sure `text` has a clip in the best voice that works now; returns it."""
        text = (text or "").strip()
        if not text:
            return None
        with self._lock:
            for voice_id, renderer in self._voices():
                stem = self._stem(voice_id, text)
                path = self._existing(stem)
                if path:
                    return path
                try:
                    return trim_silence(renderer(text, stem), stem)
                except Exception as e:
                    logger.debug(f"Clip render failed with {voice_id} ({type(e).__name__}); trying the next voice")
        return None

    def warm(self, phrases: Iterable[str]) -> threading.Thread:
        """Render every missing clip in the background (once; later launches find them on disk)."""
        todo = list(dict.fromkeys(p.strip() for p in phrases if p and p.strip()))

        def run():
            # render() upgrades a clip made by the Mac's voice once the online voice works again
            ready = sum(1 for text in todo if self.render(text))
            logger.info(f"🔊 Voice clips ready: {ready}/{len(todo)}")
        thread = threading.Thread(target=run, name="phrase-cache", daemon=True)
        thread.start()
        return thread


def trim_silence(path: str, stem: str, threshold: float = 0.02, lead: float = 0.03, tail: float = 0.08) -> str:
    """Cut the silence around the speech; returns the trimmed .wav (or `path` unchanged if that fails)."""
    wav_path = stem + ".wav"
    try:
        import numpy as np
        raw = stem + ".raw.wav"
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", path, raw],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        with wave.open(raw, "rb") as src:
            rate, channels = src.getframerate(), src.getnchannels()
            samples = np.frombuffer(src.readframes(src.getnframes()), dtype=np.int16).reshape(-1, channels)
        os.remove(raw)
        loud = np.where(np.abs(samples).max(axis=1) > threshold * 32768)[0]
        if loud.size == 0:
            return path
        start = max(0, int(loud[0] - lead * rate))
        end = min(len(samples), int(loud[-1] + tail * rate))
        with wave.open(wav_path, "wb") as out:
            out.setnchannels(channels)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(samples[start:end].tobytes())
        os.remove(path)
        return wav_path
    except Exception as e:
        logger.debug(f"Clip trim skipped ({type(e).__name__}: {e})")
        return path
