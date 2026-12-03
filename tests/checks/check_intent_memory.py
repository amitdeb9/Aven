#!/usr/bin/env python3
"""Self-check for intent routing, memory, and prompt injection. Run: python3 tests/checks/check_intent_memory.py"""

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

from src.core import assistant_engine as jarvis

p = jarvis.IntentParser.__new__(jarvis.IntentParser)


def intent(text):
    return p._rule_based(text)


# Night mode aliases
assert intent("switch to night mode").action == "dark_mode"
assert intent("switch to night mode").target_bool is True
assert intent("night mode").action == "dark_mode"
assert intent("light mode").target_bool is False
assert intent("dark mode").target_bool is True

# Brightness
assert intent("brightness up").action == "brightness_up"
assert intent("turn up the brightness").action == "brightness_up"
assert intent("dim the screen").action == "brightness_down"

# "unmute" must not be swallowed by the "mute" check
assert intent("volume unmute").action == "volume_unmute"
assert intent("unmute").action == "volume_unmute"

# Deictic app references
i = intent("open this app")
assert i.action == "open_app" and i.app_name == ""
i = intent("open it")
assert i.action == "open_app" and i.app_name == ""
i = intent("close this app")
assert i.action == "close_window" and i.app_name == ""

# Water acknowledgement vs reminder
assert intent("i drank water").action == "water_done"
assert intent("hey aven i drink water").action == "water_done"
assert intent("remind me in 10 minutes to drink water").action == "reminder"


# Handler: "open this app" reopens the last app instead of Google-searching
class FakeVoice:
    def __init__(self):
        self.said = []

    def speak(self, text):
        self.said.append(text)


cp = object.__new__(jarvis.CommandProcessor)
cp.voice = FakeVoice()
cp._last_app = "Calculator"
opened = []
cp.sys = type("S", (), {"open_app": staticmethod(lambda n: opened.append(n) or True)})()
cp.gui = type("G", (), {"log_message": staticmethod(lambda *a, **k: None)})()

cp._handle_open(jarvis.Intent(action="open_app", app_name="", query="", raw="open this app"))
assert opened == ["Calculator"], opened
assert "Calculator" in cp.voice.said[0]


# Handler: water ack resets the hydration countdown
class FakeProactive:
    def __init__(self):
        self.reset = False

    def note_water_drunk(self):
        self.reset = True


cp.proactive = FakeProactive()
cp._handle_water_done()
assert cp.proactive.reset
assert "45" in cp.voice.said[-1]

# Offline unknown command → one helpful deterministic reply (no random canned lines)
msg = jarvis.AIEngine._fallback("reticulate the splines for me")
assert "help" in msg.lower(), msg
assert "api key" in msg.lower(), msg

# ── Personal profile (myself.json) ───────────────────────────
import json, os, tempfile

tmp_path = os.path.join(tempfile.mkdtemp(), "myself.json")
with open(tmp_path, "w", encoding="utf-8") as f:
    json.dump({"name": "Amit", "city": "Dhaka", "job": "developer",
               "facts": ["likes tea"], "preferences": {"theme": "dark"}}, f)

mem = jarvis.PersonalMemory(tmp_path)
s = mem.summary()
assert "Amit" in s and "Dhaka" in s and "developer" in s and "likes tea" in s, s
assert "dark" in s.lower(), s

# Voice updates persist and never drop free-form keys
mem.remember_fact("loves biryani")
mem.set_name("Amit Kumar")
reloaded = jarvis.PersonalMemory(tmp_path)
assert "loves biryani" in reloaded.summary()
assert reloaded.get_name() == "Amit Kumar"
with open(tmp_path, encoding="utf-8") as f:
    assert json.load(f)["city"] == "Dhaka"

# Profile stays compact for prompt injection
assert len(reloaded.summary()) <= 800


# Profile is injected into the LLM system prompt
class FakeLLM:
    is_available = True
    active_provider = "test"
    chat_model = "test"

    def __init__(self):
        self.system = ""

    def generate(self, prompt, system_prompt=None, messages=None, temperature=0.0, max_tokens=0):
        self.system = system_prompt or ""
        return "ok"


ai = jarvis.AIEngine(jarvis.ConversationMemory(), None)
ai._llm = FakeLLM()
ai.profile = reloaded
ai.generate("where do I live?")
assert "Dhaka" in ai._llm.system, ai._llm.system

print("intent and memory checks passed")

# Daily news briefing is remembered across restarts and never fires right after launch
import time as _time
pa = jarvis.ProactiveAssistant.__new__(jarvis.ProactiveAssistant)
pa._news_state_path = tmp_path + ".news.json"
pa._started_at = _time.time()
pa._last_news_date = None
assert not pa._news_due(), "no briefing during the launch grace period"
pa._started_at -= pa.NEWS_LAUNCH_GRACE + 1
jarvis.Config.NEWS_BRIEFING_TIME = "00:00"
assert pa._news_due()
assert pa._load_news_date() == pa._last_news_date
assert not pa._news_due(), "only once per day"
print("news briefing persistence checks passed")
