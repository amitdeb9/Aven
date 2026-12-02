#!/usr/bin/env python3
"""TTS command-builder checks (no audio, no network)."""

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

import sys

from src.core import assistant_engine as jarvis


def test_edge_command_builder():
    cmd = jarvis.VoiceEngine._edge_cmd("hello boss", "/tmp/x.mp3", "en-IN-PrabhatNeural", "+0%")
    assert cmd[0] == sys.executable, cmd[0]
    assert cmd[1:3] == ["-m", "edge_tts"], cmd
    assert cmd[cmd.index("--voice") + 1] == "en-IN-PrabhatNeural"
    assert cmd[cmd.index("--rate") + 1] == "+0%"
    assert cmd[cmd.index("--text") + 1] == "hello boss"
    assert cmd[cmd.index("--write-media") + 1] == "/tmp/x.mp3"


def test_say_command_builder():
    cmd = jarvis.VoiceEngine._say_cmd("hello boss", "Daniel", 190)
    assert cmd == ["say", "-v", "Daniel", "-r", "190", "hello boss"], cmd


if __name__ == "__main__":
    test_edge_command_builder()
    test_say_command_builder()
    print("tts checks passed")
