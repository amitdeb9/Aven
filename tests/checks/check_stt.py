#!/usr/bin/env python3
"""Self-check for voice-engine STT routing. Run: python3 tests/checks/check_stt.py"""

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

import numpy as np
from src.core import assistant_engine as jarvis


class FakeWhisper:
    def __init__(self, text=""):
        self.text = text
        self.calls = 0

    def transcribe(self, *a, **k):
        self.calls += 1
        segs = []
        if self.text:
            seg = type("S", (), {"text": self.text, "no_speech_prob": 0.0,
                                 "avg_logprob": -0.1, "compression_ratio": 1.0})()
            segs = [seg]
        return iter(segs), None


def make_engine(google):
    v = object.__new__(jarvis.VoiceEngine)
    v._sr_recognizer = object()
    v._google_retry_after = 0.0
    v.whisper = FakeWhisper("open chrome")
    v._transcribe_google = google
    return v


audio = np.zeros(16000, dtype=np.int16).tobytes()

# Default: offline Whisper only — Google is never called
calls = []
v = make_engine(lambda b: (calls.append(1), "hey aven open youtube")[1])
assert v.transcribe(audio) == "open chrome"
assert calls == [] and v.whisper.calls == 1

# A real command that matches the start of Whisper's hint must not be dropped
v = make_engine(lambda b: "")
v.whisper = FakeWhisper("Hey Aven, open VS Code.")
assert v.transcribe(audio) == "hey aven open vs code", "short command was mistaken for a prompt echo"
v.whisper = FakeWhisper("Hey Aven, open VS Code, quit VS Code, close window, browser search")
assert v.transcribe(audio) == "", "long prompt echo should still be dropped"

jarvis.Config.STT_ONLINE_FIRST = True  # "Online first" setting

# Google succeeds → Whisper never runs
calls = []
v = make_engine(lambda b: (calls.append(1), "hey aven open youtube")[1])
assert v.transcribe(audio) == "hey aven open youtube"
assert len(calls) == 1 and v.whisper.calls == 0

# Google fails → Whisper fallback + 60s cooldown skips Google next time
calls = []
v = make_engine(lambda b: (calls.append(1), "")[1])
assert v.transcribe(audio) == "open chrome"
assert len(calls) == 1 and v.whisper.calls == 1
v.transcribe(audio)
assert len(calls) == 1 and v.whisper.calls == 2

print("voice checks passed")
