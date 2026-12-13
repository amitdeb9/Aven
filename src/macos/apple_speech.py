"""Apple Speech: the Mac's own speech recognizer, set to Indian English (en-IN).

Trained on Indian-accented English, so it hears "Brave", "VS Code" and names the way you say them.
It runs on the Mac (private, no internet) once Apple's on-device pack for the language is
installed; until then Apple's servers do the recognition. Each command is written to a small WAV
and handed to SFSpeechRecognizer; anything that goes wrong returns "" and Aven falls back to Whisper.
"""

import logging
import os
import tempfile
import threading
import time
import wave
from typing import List, Optional

logger = logging.getLogger("aven")

try:
    import Speech
    from Foundation import NSLocale, NSOperationQueue, NSURL
except Exception:  # pyobjc-framework-Speech missing (or not macOS): Aven keeps using Whisper
    Speech = None

LOCALE = "en-IN"
TIMEOUT = 4.0

# SFSpeechRecognizerAuthorizationStatus
_STATUS = {0: "not_determined", 1: "denied", 2: "restricted", 3: "authorized"}

# Words Aven expects: biases recognition toward them
CONTEXT = ["Aven", "Hey Aven", "Brave", "Brave browser", "VS Code", "Chrome", "Safari", "YouTube", "WhatsApp",
           "Telegram", "Discord", "Spotify", "ChatGPT", "OpenJarvis", "Jarvis", "screenshot", "volume", "brightness"]


class AppleSpeech:
    def __init__(self, locale: str = LOCALE):
        self.locale = locale
        self._recognizer = None
        self._queue = None
        self._lock = threading.Lock()

    @staticmethod
    def installed() -> bool:
        return Speech is not None

    def _get(self):
        if Speech is None:
            return None
        if self._recognizer is None:
            rec = Speech.SFSpeechRecognizer.alloc().initWithLocale_(NSLocale.localeWithLocaleIdentifier_(self.locale))
            if rec is None:
                return None
            # Results arrive on this queue, so nothing waits for the app's main thread
            self._queue = NSOperationQueue.alloc().init()
            rec.setQueue_(self._queue)
            self._recognizer = rec
        return self._recognizer

    def status(self) -> str:
        if Speech is None:
            return "unavailable"
        return _STATUS.get(int(Speech.SFSpeechRecognizer.authorizationStatus()), "not_determined")

    def on_device(self) -> bool:
        rec = self._get()
        return bool(rec is not None and rec.supportsOnDeviceRecognition())

    def request_access(self, done=None) -> None:
        """Show macOS's Speech Recognition permission prompt (once)."""
        if Speech is None:
            return

        def answered(status):
            logger.info(f"🗣️ Apple Speech permission: {_STATUS.get(int(status), status)}")
            if done:
                done(_STATUS.get(int(status), "not_determined"))
        Speech.SFSpeechRecognizer.requestAuthorization_(answered)

    def info(self) -> dict:
        rec = self._get()
        return {"installed": Speech is not None, "status": self.status(), "locale": self.locale,
                "available": bool(rec is not None and rec.isAvailable()), "on_device": self.on_device()}

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000, context: Optional[List[str]] = None) -> str:
        """16-bit mono PCM in, text out ("" on any failure, so the caller can fall back)."""
        rec = self._get()
        if rec is None or self.status() != "authorized" or not rec.isAvailable():
            return ""
        fd, path = tempfile.mkstemp(prefix="aven_stt_", suffix=".wav")
        os.close(fd)
        try:
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sample_rate)
                w.writeframes(audio_bytes)
            req = Speech.SFSpeechURLRecognitionRequest.alloc().initWithURL_(NSURL.fileURLWithPath_(path))
            req.setShouldReportPartialResults_(False)
            req.setContextualStrings_(context or CONTEXT)
            if rec.supportsOnDeviceRecognition():
                req.setRequiresOnDeviceRecognition_(True)       # private: never leaves the Mac
            done = threading.Event()
            out = {"text": "", "error": None}

            def handler(result, error):
                if result is not None:
                    out["text"] = str(result.bestTranscription().formattedString())
                    if result.isFinal():
                        done.set()
                if error is not None:
                    out["error"] = error
                    done.set()
            with self._lock:
                t0 = time.time()
                task = rec.recognitionTaskWithRequest_resultHandler_(req, handler)
                if not done.wait(TIMEOUT):
                    task.cancel()
                    logger.warning(f"Apple Speech timed out after {TIMEOUT:.0f}s — using Whisper")
                    return ""
            if out["error"] is not None and not out["text"]:
                logger.debug(f"Apple Speech: {out['error']}")
                return ""
            logger.debug(f"Apple Speech {time.time() - t0:.2f}s ({'on-device' if rec.supportsOnDeviceRecognition() else 'Apple servers'})")
            return out["text"].strip()
        except Exception as e:
            logger.warning(f"Apple Speech failed ({e}) — using Whisper")
            return ""
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


_instance: Optional[AppleSpeech] = None


def get() -> AppleSpeech:
    global _instance
    if _instance is None:
        _instance = AppleSpeech()
    return _instance
