#!/usr/bin/env python3
"""Self-check for reminder phrasing. Run: ./bin/python3 reminder_check.py"""

import jarvis

parse = jarvis._parse_reminder_message

assert parse("remind me in 10 minutes to go outside") == (10, "go outside", "")
assert parse("tell me to go outside in 10 minutes") == (10, "go outside", "")
assert parse("tell me to go outside 10 minutes later") == (10, "go outside", "")
assert parse("go outside 10 minutes later") == (10, "go outside", "")
assert parse("tell me to drink water in 2 hours") == (120, "drink water", "")
assert parse("remind me at 9:30 to call mom") == (0, "call mom", "9:30")
assert parse("remind me at 9 pm to call mom") == (0, "call mom", "21:00")
assert parse("remind me at 12 am to sleep") == (0, "sleep", "0:00")

parser = jarvis.IntentParser.__new__(jarvis.IntentParser)
assert parser._rule_based("jarvis tell me to go outside 10 minutes later").action == "reminder"
assert parser._rule_based("go outside 10 minutes later").action == "reminder"
assert parser._rule_based("tell me a joke").action != "reminder"

print("reminder checks passed")
