#!/usr/bin/env python3
"""Intent accuracy corpus — realistic speech + garbled STT forms seen in logs.
Run: python3 tests/checks/check_intent_accuracy.py   (must stay >= 95%)

Each case: (utterance, expected rule-based action). "command" means the phrase is answered by the
command library in src/commands (dates, small talk in basic mode, ...). Internal action names are
canonical; aliases that the dispatcher handles identically are asserted as the
action it actually returns (e.g. 'mute mic' -> discord_mute, 'motivate me' -> quote).
"""

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

from src.core import assistant_engine as jarvis

CASES = [
    # ── Apps & windows ──────────────────────────────────────
    ("open vs code", "open_app"),
    ("open chrome", "open_app"),
    ("launch calculator", "open_app"),
    ("open spotify", "open_app"),
    ("open system settings", "open_app"),
    ("please open safari", "open_app"),
    ("can you open terminal", "open_app"),
    ("open up calculator", "open_app"),
    ("fire up notion", "open_app"),
    ("start docker", "open_app"),
    ("open this app", "open_app"),
    ("open it", "open_app"),
    ("close this window", "close_window"),
    ("close the window", "close_window"),
    ("close chrome", "close_window"),
    ("close the app", "close_window"),
    ("close this app", "close_window"),
    ("quit vs code", "quit_app"),
    ("quit the app", "quit_app"),
    ("quit this app", "quit_app"),
    ("kill chrome", "quit_app"),
    ("shut the window", "close_window"),
    ("open base code", "open_app"),                 # STT: vs code
    ("open versus code", "open_app"),               # STT: vs code

    # ── Websites & search ───────────────────────────────────
    ("open youtube", "open_app"),
    ("open github", "open_app"),
    ("open gmail", "open_app"),
    ("search google for python tutorial", "web_search"),
    ("google machine learning", "web_search"),
    ("search for cats", "web_search"),
    ("look up python decorators", "web_search"),
    ("youtube search lofi music", "youtube_search"),
    ("search cats on youtube", "youtube_search"),
    ("play lofi on youtube", "youtube_search"),
    ("facebook search john", "facebook_search"),
    ("search john on facebook", "facebook_search"),

    # ── Music & volume ──────────────────────────────────────
    ("play despacito", "music"),
    ("play some music", "music"),
    ("pause music", "media_playpause"),
    ("next song", "media_next"),
    ("previous song", "media_prev"),
    ("volume up", "volume_up"),
    ("raise the volume", "volume_up"),
    ("turn it up", "volume_up"),
    ("volume down", "volume_down"),
    ("softer", "volume_down"),
    ("turn it down", "volume_down"),
    ("mute", "volume_mute"),
    ("unmute", "volume_unmute"),
    ("volume unmute", "volume_unmute"),

    # ── Brightness & appearance ─────────────────────────────
    ("brightness up", "brightness_up"),
    ("turn up the brightness", "brightness_up"),
    ("brighter", "brightness_up"),
    ("screen brighter", "brightness_up"),
    ("dim the screen", "brightness_down"),
    ("dimmer", "brightness_down"),
    ("dark mode", "dark_mode"),
    ("switch to night mode", "dark_mode"),
    ("turn on night mode", "dark_mode"),
    ("light mode", "dark_mode"),
    ("day mode", "dark_mode"),
    ("make it dark", "dark_mode"),

    # ── System ──────────────────────────────────────────────
    ("take a screenshot", "screenshot"),
    ("take screenshot", "screenshot"),
    ("battery level", "battery"),
    ("check the battery", "battery"),
    ("what time is it", "time"),
    ("what's the time", "time"),
    ("today's date", "command"),
    ("lock screen", "lock"),
    ("lock my mac", "lock"),
    ("empty trash", "empty_trash"),
    ("empty the trash", "empty_trash"),
    ("show desktop", "show_desktop"),
    ("show me the desktop", "show_desktop"),
    ("minimize window", "minimize_window"),
    ("minimize this window", "minimize_window"),
    ("fullscreen", "fullscreen_window"),
    ("make it fullscreen", "fullscreen_window"),
    ("maximize the window", "fullscreen_window"),

    # ── Weather, timers, reminders, water ───────────────────
    ("weather", "weather"),
    ("weather in delhi", "weather"),
    ("what's the weather in london", "weather"),
    ("set a timer for 5 minutes", "set_timer"),
    ("start a timer for 10 minutes", "set_timer"),
    ("timer for half an hour", "set_timer"),
    ("cancel the timer", "cancel_timer"),
    ("remind me in 10 minutes to stretch", "reminder"),
    ("remind me to drink water", "reminder"),
    ("tell me to go outside in 10 minutes", "reminder"),
    ("tell me to go outside 10 minutes later", "reminder"),
    ("i drank water", "water_done"),
    ("i drink water", "water_done"),

    # ── Notes, todos, memory, calculator ────────────────────
    ("take a note buy milk", "add_note"),
    ("read my notes", "read_notes"),
    ("clear my notes", "clear_notes"),
    ("add call mom to my todo list", "add_todo"),
    ("read my todo list", "read_todos"),
    ("what is 15% of 800", "calculate"),
    ("how much disk space", "disk_space"),
    ("read the clipboard", "clipboard"),
    ("my name is rafi", "set_user_name"),
    ("call me rafi", "set_user_name"),
    ("who am i", "recall_memory"),
    ("what do you know about me", "recall_memory"),
    ("open myself.json", "open_profile"),
    ("open my profile", "open_profile"),
    ("remember that i like tea", "remember_fact"),
    ("forget everything", "clear_memory"),
    ("good morning", "morning_briefing"),
    ("brief me", "morning_briefing"),
    ("system health", "system_health"),
    ("system status", "system_health"),
    ("network diagnostics", "network_diagnostics"),
    ("what is my ip", "network_diagnostics"),
    ("dark mode toggle", "dark_mode"),
    ("clean workspace", "clean_workspace"),
    ("clean up my workspace", "clean_workspace"),
    ("declutter", "clean_workspace"),
    ("snap window left", "snap_window"),
    ("snap this window to the right", "snap_window"),
    ("pomodoro", "pomodoro"),
    ("start pomodoro", "pomodoro"),
    ("focus session", "pomodoro"),

    # ── Chat / help (must NOT be misrouted) ─────────────────
    ("hello", "command"),
    ("how are you", "command"),
    ("tell me a joke", "joke"),
    ("motivate me", "quote"),
    ("what can you do", "command"),
    ("thank you", "command"),
    ("who are you", "command"),

    # ── Mic, tabs, automation ───────────────────────────────
    ("mute mic", "discord_mute"),
    ("unmute mic", "discord_unmute"),
    ("new tab", "new_tab"),
    ("open a new tab", "new_tab"),
    ("next tab", "next_tab"),
    ("refresh the page", "refresh_page"),
    ("switch app", "switch_app"),
    ("scroll down", "scroll_down"),
    ("run git status", "shell"),
    ("list files", "file_op"),
    ("leave discord voice", "discord_leave_voice"),
    ("cut discord call", "cut_call"),
    ("join discord voice", "discord_join_voice"),

    # ── Garbled STT forms from real logs ────────────────────
    ("job is open youtube", "open_app"),
    ("hey aven open vs code", "open_app"),
    ("cut discoard call", "cut_call"),
    ("leaf spot boys", "discord_leave_voice"),
    ("you two search lofi", "youtube_search"),
    ("open bs code", "open_app"),
    ("file spot boys", None),  # placeholder, removed below
]
CASES = [(t, e) for t, e in CASES if e is not None]


def main() -> int:
    parser = jarvis.IntentParser.__new__(jarvis.IntentParser)
    stt_fix = jarvis.VoiceEngine._fix_common_errors   # same normalization as production STT
    failures = []
    for text, expected in CASES:
        got = parser._rule_based(stt_fix(text)).action
        if got != expected:
            failures.append((text, expected, got))

    total = len(CASES)
    passed = total - len(failures)
    pct = 100 * passed / total
    print(f"accuracy: {passed}/{total} ({pct:.1f}%)")
    for text, expected, got in failures:
        print(f"  FAIL {text!r}: expected {expected}, got {got}")
    return 0 if pct >= 95 else 1


if __name__ == "__main__":
    raise SystemExit(main())
