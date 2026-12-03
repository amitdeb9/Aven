"""The command library: every listed command is reachable by its example phrase and runs without
crashing, with system calls faked and the network cut (so nothing on the Mac is touched).

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import os
import sys
import tempfile
import types
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

import logging  # noqa: E402

from src.commands import clipboard_tools, knowledge, registry, routines, schedule, timekeeping, utility  # noqa: E402

logging.getLogger("aven").setLevel(logging.CRITICAL)

CRASHED = "Sorry, that didn't work."


class FakeProcess:
    def poll(self):
        return 0

    def terminate(self):
        pass

    def wait(self, timeout=None):
        return 0


def fake_run(returncode=0, calls=None):
    def run(args, **kwargs):
        if calls is not None:
            calls.append(list(args) if isinstance(args, (list, tuple)) else args)
        empty = "" if kwargs.get("text") else b""
        return types.SimpleNamespace(returncode=returncode, stdout=empty, stderr=empty)
    return run


class Sandbox(unittest.TestCase):
    """No real subprocesses, no network, and a throwaway home folder."""

    returncode = 0

    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.calls = []
        patches = [
            mock.patch.dict(os.environ, {"HOME": self.home}),
            mock.patch("subprocess.run", fake_run(self.returncode, self.calls)),
            mock.patch("subprocess.Popen", lambda *a, **k: self.calls.append(list(a[0])) or FakeProcess()),
            mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")),
            mock.patch("socket.create_connection", side_effect=OSError("offline")),
            mock.patch("time.sleep", lambda s: None),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        knowledge._cache.clear()
        registry.STATE.clear()
        routines.save(dict(routines.DEFAULTS))


class RegistryTests(Sandbox):
    def test_library_is_large(self):
        self.assertGreaterEqual(len(registry.REGISTRY), 400)

    def test_every_example_reaches_its_own_command(self):
        for cmd in registry.REGISTRY:
            self.assertTrue(cmd.examples, cmd.id)
            for example in cmd.examples:
                hit = registry.match(example)
                self.assertIsNotNone(hit, f"{example!r} matched nothing (expected {cmd.id})")
                self.assertEqual(hit[0].id, cmd.id, f"{example!r} went to {hit[0].id}")

    def test_every_command_runs_when_system_calls_succeed(self):
        for cmd in registry.REGISTRY:
            for example in cmd.examples:
                routines.save(dict(routines.DEFAULTS))       # an earlier example may have deleted one
                reply = registry.run_text(example)
                self.assertIsInstance(reply, str, example)
                self.assertTrue(reply.strip(), example)
                self.assertNotEqual(reply, CRASHED, f"{cmd.id} crashed on {example!r}")

    def test_questions_are_not_mistaken_for_commands(self):
        for phrase in ("how many hours should i sleep", "what is a clock", "help me write an email to my boss",
                       "write my resume", "how do i quit smoking", "who is the president of france",
                       "what is the time complexity of quicksort", "what is machine learning",
                       "summarize this article for me", "what should i cook for dinner tonight",
                       "how do i center a div", "play some music", "who is john", "what is love"):
            self.assertIsNone(registry.match(phrase), phrase)

    def test_polite_and_wake_wrappers(self):
        for phrase in ("Hey Aven, set the volume to 40%.", "Can you set volume to 40?", "please set volume to 40",
                       "could you please set volume to 40 for me"):
            hit = registry.match(phrase)
            self.assertIsNotNone(hit, phrase)
            self.assertEqual(hit[0].id, "system.volume_set", phrase)
        self.assertEqual(registry.match("can you hear me")[0].id, "talk.hello")
        self.assertEqual(registry.match("Would you rather?")[0].id, "fun.would_you_rather")

    def test_normalize(self):
        self.assertEqual(registry.normalize("What's 15% of 800?"), "what is 15 percent of 800")
        self.assertEqual(registry.normalize("Go to google.com."), "go to google.com")
        self.assertEqual(registry.normalize("Wake me at 5 p.m."), "wake me at 5 pm")

    def test_split_steps(self):
        self.assertEqual(registry.split_steps("open safari and then take a screenshot"), ["open safari", "take a screenshot"])
        self.assertEqual(registry.split_steps("mute, then lock screen; after that sleep"), ["mute", "lock screen", "sleep"])
        self.assertEqual(registry.split_steps("search for salt and pepper"), [])


class FailingSystemTests(Sandbox):
    """osascript / tools failing (no permission, app missing) must give a spoken reason, never a crash."""

    returncode = 1

    def test_every_command_survives_failing_system_calls(self):
        for cmd in registry.REGISTRY:
            for example in cmd.examples:
                routines.save(dict(routines.DEFAULTS))
                reply = registry.run_text(example)
                self.assertTrue(isinstance(reply, str) and reply.strip(), example)
                self.assertNotEqual(reply, CRASHED, f"{cmd.id} crashed on {example!r}")


class ConfirmTests(Sandbox):
    def test_destructive_commands_ask_first(self):
        for phrase in ("restart my mac", "shut down", "log out", "quit all apps", "cancel all my reminders"):
            cmd, _ = registry.match(phrase)
            self.assertTrue(cmd.confirm, phrase)
            self.assertEqual(registry.run_text(phrase), "Okay, cancelled.")   # nobody said yes
        self.assertFalse([c for c in self.calls if "restart" in str(c) or "shut down" in str(c)])

    def test_confirmed_command_runs(self):
        services = types.SimpleNamespace(_ask_confirm=lambda question: True)
        self.assertEqual(registry.run_text("restart my mac", services), "Restarting.")
        self.assertTrue(any("restart" in str(c) for c in self.calls))


class OfflineAnswerTests(Sandbox):
    def say(self, phrase):
        reply = registry.run_text(phrase)
        self.assertIsNotNone(reply, phrase)
        return reply

    def test_maths(self):
        self.assertIn("12", self.say("square root of 144"))
        self.assertIn("1,024", self.say("2 to the power of 10"))
        self.assertIn("720", self.say("factorial of 6"))
        self.assertTrue(self.say("is 97 a prime number").startswith("Yes"))
        self.assertIn("divisible by 7", self.say("is 91 a prime number"))
        self.assertIn("25 percent", self.say("what percent is 45 of 180"))
        self.assertIn("25 percent", self.say("percentage change from 80 to 100"))
        self.assertIn("170", self.say("200 minus 15 percent"))
        self.assertIn("64", self.say("20 percent off 80"))
        self.assertIn("15", self.say("average of 12 15 and 18"))
        self.assertIn("108", self.say("sum of 4 8 15 16 23 42"))
        self.assertIn("2", self.say("17 mod 5"))
        self.assertIn("3.14", self.say("round 3.14159 to 2 decimal places"))

    def test_bases_and_roman(self):
        self.assertIn("1 1 1 1 1 1 1 1", self.say("convert 255 to binary"))
        self.assertIn("F F", self.say("255 in hex"))
        self.assertIn("10", self.say("binary 1010 to decimal"))
        self.assertIn("255", self.say("hex ff to decimal"))
        self.assertIn("M M X X V I", self.say("2026 in roman numerals"))
        self.assertIn("14", self.say("roman numeral xiv"))

    def test_units(self):
        self.assertIn("18.93", self.say("convert 5 gallons to liters"))
        self.assertIn("16", self.say("how many ounces in a pound"))
        self.assertIn("96.56", self.say("60 mph in kmh"))
        self.assertIn("86,400", self.say("how many seconds in a day"))
        self.assertIn("26.85", self.say("convert 300 kelvin to celsius"))
        self.assertIsNone(utility.convert(1, "gallons", "miles"))
        # Pairs the engine's own converter handles are left to it
        self.assertIsNone(registry.match("convert 10 miles to km"))
        self.assertIsNone(registry.match("convert 100 usd to inr"))

    def test_money(self):
        self.assertIn("9", self.say("15 percent tip on 60 dollars"))
        self.assertIn("30 each", self.say("split 120 between 4 people"))
        self.assertIn("386.66", self.say("monthly payment on 20000 at 6 percent for 5 years"))
        self.assertIn("22.9", self.say("bmi for 70 kg and 175 cm"))

    def test_words(self):
        self.assertIn("R, H, Y, T, H, M", self.say("spell rhythm"))
        self.assertIn("11 letters", self.say("how many letters in mississippi"))
        self.assertIn("olleh", self.say("say hello backwards"))
        self.assertTrue(self.say("is racecar a palindrome").startswith("Yes"))
        self.assertIn("J", self.say("what is the 10th letter of the alphabet"))

    def test_generators_copy_instead_of_speaking(self):
        reply = self.say("create a 24 character password")
        self.assertIn("24 character", reply)
        copied = [c for c in self.calls if c == ["pbcopy"]]
        self.assertTrue(copied)

    def test_dates(self):
        today = date(2026, 12, 3)
        self.assertEqual(timekeeping.resolve_day("christmas", today), date(2026, 12, 25))
        self.assertEqual(timekeeping.resolve_day("new year", today), date(2027, 1, 1))
        self.assertEqual(timekeeping.resolve_day("friday", today), date(2026, 12, 4))
        self.assertEqual(timekeeping.resolve_day("thursday", today), date(2026, 12, 10))    # today is Thursday -> next week
        self.assertEqual(timekeeping.resolve_day("december 25", today), date(2026, 12, 25))
        self.assertEqual(timekeeping.resolve_day("1st of march", today), date(2027, 3, 1))
        self.assertEqual(timekeeping.resolve_day("easter", today), date(2027, 3, 28))
        self.assertEqual(timekeeping.resolve_day("thanksgiving", date(2026, 1, 1)), date(2026, 11, 26))
        self.assertIsNone(timekeeping.resolve_day("my next meeting", today))
        self.assertIn("Today is", self.say("what day is it"))
        self.assertIn("Christmas is in", self.say("how many days until christmas"))
        self.assertTrue(self.say("is 2028 a leap year").startswith("Yes"))
        self.assertIn("28 days", self.say("how many days in february 2027"))
        self.assertIn("January 1st, 2000 was a Saturday", self.say("what day of the week was 2000-01-01"))

    def test_world_clock(self):
        self.assertRegex(self.say("what time is it in tokyo"), r"^It's \d{1,2}:\d{2} [AP]M.* in Tokyo\.$")
        self.assertIn("ahead of", self.say("time difference between dhaka and new york"))

    def test_stopwatch(self):
        self.assertEqual(self.say("start the stopwatch"), "Stopwatch started.")
        self.assertIn("so far", self.say("check the stopwatch"))
        self.assertIn("Stopped at", self.say("stop the stopwatch"))
        self.assertEqual(self.say("reset the stopwatch"), "Stopwatch reset.")

    def test_chance(self):
        self.assertRegex(self.say("flip a coin"), r"heads|tails")
        self.assertRegex(self.say("roll two dice"), r"total")
        self.assertRegex(self.say("pick a number between 5 and 5"), r"^5\.$")
        self.assertRegex(self.say("choose between pizza or burger"), r"pizza|burger")

    def test_folders_stay_in_the_sandbox(self):
        reply = self.say("create a folder called test projects")
        self.assertIn("Test Projects", reply)
        self.assertTrue(os.path.isdir(os.path.join(self.home, "Desktop", "Test Projects")))


class ClipboardTests(Sandbox):
    def transform(self, phrase, text):
        copied = []
        with mock.patch.object(clipboard_tools, "paste", lambda: text), \
                mock.patch.object(clipboard_tools, "copy", copied.append):
            reply = registry.run_text(phrase)
        self.assertNotEqual(reply, CRASHED, phrase)
        return copied[-1] if copied else reply

    def test_transforms(self):
        self.assertEqual(self.transform("make the clipboard uppercase", "hello"), "HELLO")
        self.assertEqual(self.transform("make the clipboard title case", "hello world"), "Hello World")
        self.assertEqual(self.transform("sort the clipboard", "b\na\nC"), "a\nb\nC")
        self.assertEqual(self.transform("remove duplicates from the clipboard", "a\nb\na"), "a\nb")
        self.assertEqual(self.transform("remove line breaks from the clipboard", "a\n b\nc"), "a b c")
        self.assertEqual(self.transform("base64 encode the clipboard", "hi"), "aGk=")
        self.assertEqual(self.transform("base64 decode the clipboard", "aGk"), "hi")
        self.assertEqual(self.transform("url encode the clipboard", "a b&c"), "a%20b%26c")
        self.assertEqual(self.transform("format the json on my clipboard", '{"a":1}'), '{\n  "a": 1\n}')
        self.assertEqual(self.transform("slugify the clipboard", "Hello, World!"), "hello-world")
        self.assertEqual(self.transform("convert the clipboard to camel case", "hello big world"), "helloBigWorld")
        self.assertEqual(self.transform("extract emails from the clipboard", "a@b.co, x, c@d.io"), "a@b.co\nc@d.io")

    def test_bad_input_is_reported_not_raised(self):
        self.assertIn("couldn't", self.transform("format the json on my clipboard", "not json"))
        self.assertIn("words", self.transform("word count", "one two three"))
        self.assertIn("6.00", self.transform("add up the numbers on my clipboard", "1, 2 and 3"))


class KnowledgeParsingTests(Sandbox):
    """Canned service replies: the parsing must hold even though the tests never go online."""

    WEATHER = {
        "current_condition": [{"humidity": "70", "windspeedKmph": "12", "temp_C": "24", "FeelsLikeC": "26", "uvIndex": "7"}],
        "weather": [
            {"date": "2026-12-03", "maxtempC": "27", "mintempC": "18", "astronomy": [{"sunrise": "06:25 AM", "sunset": "05:12 PM",
             "moon_phase": "Waxing Gibbous", "moon_illumination": "80"}],
             "hourly": [{"chanceofrain": "10", "weatherDesc": [{"value": "Sunny"}]}] * 8},
            {"date": "2026-12-04", "maxtempC": "25", "mintempC": "17", "astronomy": [{}],
             "hourly": [{"chanceofrain": "80", "weatherDesc": [{"value": "Light rain"}]}] * 8},
            {"date": "2026-12-05", "maxtempC": "26", "mintempC": "16", "astronomy": [{}],
             "hourly": [{"chanceofrain": "0", "weatherDesc": [{"value": "Clear"}]}] * 8},
        ],
    }

    def test_weather_details(self):
        with mock.patch.object(knowledge, "fetch_json", lambda *a, **k: self.WEATHER):
            self.assertIn("No rain expected", registry.run_text("will it rain today"))
            self.assertIn("Yes, rain is likely tomorrow", registry.run_text("do i need an umbrella tomorrow"))
            self.assertIn("light rain, high of 25", registry.run_text("what is the weather tomorrow"))
            self.assertIn("Sunset is at 5:12 PM", registry.run_text("when is sunset"))
            self.assertIn("waxing gibbous", registry.run_text("what is the moon phase"))
            self.assertIn("70 percent", registry.run_text("what is the humidity"))
            self.assertIn("UV index is 7, high", registry.run_text("what is the uv index"))
            self.assertIn("in Dhaka", registry.run_text("will it rain tomorrow in dhaka"))

    def test_prices(self):
        with mock.patch.object(knowledge, "fetch_json", lambda *a, **k: {"bitcoin": {"usd": 91234.5, "usd_24h_change": -1.26}}):
            self.assertEqual(registry.run_text("bitcoin price"), "Bitcoin is at 91,234.5 dollars, down 1.3 percent today.")
        with mock.patch.object(knowledge, "fetch_json", lambda *a, **k: {"rates": {"JPY": 150.0, "BDT": 120.0}}):
            self.assertEqual(registry.run_text("convert 250 euros to yen"), "250 EUR is 37,500 JPY at today's rate.")
            self.assertIn("1 USD is 120 BDT", registry.run_text("dollar to taka rate"))
        self.assertEqual(registry.run_text("apple stock price"), "I opened the live quote for Apple.")
        self.assertIn(["open", "https://finance.yahoo.com/quote/AAPL"], self.calls)

    def test_translation_uses_the_best_non_empty_match(self):
        reply = {"responseData": {"translatedText": ""}, "matches": [
            {"segment": "thank you", "translation": "", "quality": 90},
            {"segment": "Thank you for the lovely wish", "translation": "素敵な願いをありがとう", "quality": 99},
            {"segment": "Thank you", "translation": "ありがとう", "quality": 74}]}
        with mock.patch.object(knowledge, "fetch_json", lambda *a, **k: reply):
            self.assertEqual(registry.run_text("how do you say thank you in japanese"), "In Japanese, thank you is: ありがとう")
        only_near = {"responseData": {"translatedText": ""}, "matches": [{"segment": "thank you all", "translation": "x", "quality": 99}]}
        with mock.patch.object(knowledge, "fetch_json", lambda *a, **k: only_near):
            self.assertIn("opened Google Translate", registry.run_text("how do you say thank you in japanese"))

    def test_offline_is_polite(self):
        for phrase in ("will it rain today", "bitcoin price", "define serendipity", "wikipedia alan turing", "is github down"):
            reply = registry.run_text(phrase)
            self.assertNotEqual(reply, CRASHED, phrase)
            self.assertTrue(reply.strip(), phrase)

    def test_wikipedia_answer_for_basic_mode(self):
        with mock.patch.object(knowledge, "wikipedia", lambda topic: f"About {topic}."):
            self.assertEqual(knowledge.answer_question("who is ada lovelace"), "About ada lovelace.")
            self.assertEqual(knowledge.answer_question("what is your name"), "")
            self.assertEqual(knowledge.answer_question("open safari"), "")


class DocsTests(unittest.TestCase):
    def test_command_guide_matches_the_library(self):
        """assets/VOICE_COMMANDS.md is generated: fail when someone adds a command and forgets to regenerate it."""
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        import gen_command_docs
        current = gen_command_docs.GUIDE.read_text(encoding="utf-8")
        self.assertIn(gen_command_docs.MARKER, current)
        self.assertEqual(current.split(gen_command_docs.MARKER, 1)[1], gen_command_docs.render().split(gen_command_docs.MARKER, 1)[1],
                         "run: python3 scripts/gen_command_docs.py")


class ScheduleParsingTests(unittest.TestCase):
    def test_parse_when(self):
        self.assertEqual(schedule.parse_when("every day at 9 am")["cron"], "0 9 * * *")
        self.assertEqual(schedule.parse_when("every evening")["cron"], "0 18 * * *")
        self.assertEqual(schedule.parse_when("every night at 10:30")["cron"], "30 22 * * *")
        self.assertEqual(schedule.parse_when("every 2 hours")["interval_minutes"], 120)
        self.assertEqual(schedule.parse_when("hourly")["interval_minutes"], 60)
        self.assertEqual(schedule.parse_when("every 15 minutes")["interval_minutes"], 15)
        once = schedule.parse_when("in 20 minutes")
        self.assertEqual((once["interval_minutes"], once["cron"], once["label"]), (0, "", "in 20 minutes"))
        self.assertEqual(schedule.parse_when("in 1 minutes")["label"], "in 1 minute")
        self.assertEqual(schedule.parse_when("in 2 hrs")["label"], "in 2 hours")
        self.assertIsNotNone(schedule.parse_when("at 17:30"))
        self.assertIsNotNone(schedule.parse_when("tomorrow at 8 am"))
        self.assertIsNone(schedule.parse_when("when the moon is full"))

    def test_schedule_phrases(self):
        cases = {
            "every day at 9 am tell me the weather": ("schedule.every", "tell me the weather"),
            "check my mail every 2 hours": ("schedule.every", "check my mail"),
            "in 10 minutes turn off wifi": ("schedule.once", "turn off wifi"),
            "at 6 pm start movie mode": ("schedule.once", "start movie mode"),
        }
        for phrase, (command_id, task) in cases.items():
            cmd, m = registry.match(phrase)
            self.assertEqual(cmd.id, command_id, phrase)
            self.assertEqual(m.group("task"), task, phrase)
        # Reminders keep going to the reminder flow
        self.assertIsNone(registry.match("in 10 minutes remind me to stretch"))


if __name__ == "__main__":
    unittest.main()
