#!/usr/bin/env python3
"""Wake word ("Hey Aven") detection and stripping. Run: python3 tests/checks/check_wake_word.py"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

from src.core import assistant_engine as engine

core = engine.Jarvis.__new__(engine.Jarvis)
fix = engine.VoiceEngine._fix_common_errors

# Detected
for text in ("hey aven open safari", "Aven, what time is it", "hey avon open chrome",
             "ok aven mute", "what's the weather aven"):
    assert core._has_wake_word(text), text

# Not detected: everyday words that sound close but have no greeting before them
for text in ("open safari", "i want to bake in the oven", "even so",
             "message evan on whatsapp", "seven minutes", "jarvis open safari"):
    assert not core._has_wake_word(text), text

# Common STT mishearings are normalised to "hey aven"
for heard in ("hey evan open safari", "hi haven open safari", "heaven open safari",
              "okay even open safari", "hey a van open safari"):
    fixed = fix(heard)
    assert fixed.startswith("hey aven"), (heard, fixed)
    assert core._strip_wake(fixed) == "open safari", (heard, fixed)

# Stripping keeps the rest of the command intact
assert core._strip_wake("hey aven open safari") == "open safari"
assert core._strip_wake("open youtube aven") == "open youtube"
assert core._strip_wake("hey avon search cats") == "search cats"
assert core._strip_wake("hey aven") == ""

# Rule-based intents still work with the new wake word in front
p = engine.IntentParser.__new__(engine.IntentParser)
assert p._rule_based("hey aven open safari").action == "open_app"
assert p._rule_based("aven").action == "chat"
assert p._rule_based("quit aven").action == "quit"

print("wake word checks passed")
