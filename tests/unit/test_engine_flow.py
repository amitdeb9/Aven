"""End to end through the command processor: a spoken phrase in, actions and a spoken reply out.

System calls are faked, the voice is a recorder and the AI brain is scripted, so this exercises the
real routing (command library → built-in rules → chains → agent) without touching the Mac.
Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import logging
import os
import sys
import tempfile
import types
import unittest
import urllib.error
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src.agent import AgentLoop  # noqa: E402
from src.agent.tools import build_tools  # noqa: E402
from src.commands import registry, routines  # noqa: E402
from src.core import assistant_engine as engine  # noqa: E402

logging.getLogger("aven").setLevel(logging.CRITICAL)


class FakeVoice:
    def __init__(self):
        self.said, self.asked, self.stopped, self.chimes = [], [], 0, 0
        self._last_spoken = {"text": ""}

    def speak(self, text, force=False):
        self.said.append(text)
        self._last_spoken = {"text": text}
        return True

    def speak_sync(self, text):
        self.asked.append(text)
        return True

    def chime(self):
        self.chimes += 1

    def stop_speaking(self):
        self.stopped += 1
        return True

    def route_to_confirmation(self, enable):
        pass


class FakeGui:
    def __init__(self):
        self.log = []

    def log_message(self, message, source="SYS"):
        self.log.append((source, message))

    def set_status(self, *args, **kwargs):
        pass


class FakeBrain:
    def __init__(self, replies):
        self.replies, self.calls, self.is_available = list(replies), [], True

    def generate(self, prompt="", system_prompt=None, messages=None, **kwargs):
        self.calls.append(prompt)
        return self.replies.pop(0) if self.replies else ""


class FakeScheduler:
    def __init__(self):
        self.reminders, self.tasks = [], []

    def create_reminder(self, message, minutes=0, at_time=""):
        self.reminders.append((message, minutes))

    def create_task(self, **kwargs):
        self.tasks.append(kwargs)

    def list_tasks(self):
        return []

    @property
    def store(self):
        return types.SimpleNamespace(get_all_tasks=lambda: [])


class Flow(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def run(args, **kwargs):
            self.calls.append(list(args) if isinstance(args, (list, tuple)) else [args])
            empty = "" if kwargs.get("text") else b""
            return types.SimpleNamespace(returncode=0, stdout=empty, stderr=empty)

        fake_popen = types.SimpleNamespace(poll=lambda: 0, terminate=lambda: None, wait=lambda timeout=None: 0)
        for patcher in (
            mock.patch.dict(os.environ, {"HOME": tempfile.mkdtemp(), "AVEN_HOME": tempfile.mkdtemp()}),
            mock.patch("subprocess.run", run),
            mock.patch("subprocess.Popen", lambda *a, **k: self.calls.append(list(a[0])) or fake_popen),
            mock.patch("subprocess.check_output", lambda *a, **k: b""),
            mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")),
            mock.patch("webbrowser.open", lambda url: self.calls.append(["webbrowser", url])),
            mock.patch("time.sleep", lambda s: None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        registry.STATE.clear()
        routines.save(dict(routines.DEFAULTS))

        self.voice, self.gui, self.scheduler = FakeVoice(), FakeGui(), FakeScheduler()
        parser = engine.IntentParser.__new__(engine.IntentParser)
        parser._llm = None
        memory = engine.ConversationMemory()
        ai = types.SimpleNamespace(memory=memory, profile=None, generate=lambda prompt, inject_screen=False: engine.AIEngine._fallback(prompt))
        self.cp = engine.CommandProcessor(
            engine.ContactManager(os.path.join(tempfile.mkdtemp(), "contacts.json")), ai, self.voice, self.gui,
            engine.MessageContext(), None, parser, scheduler=self.scheduler,
        )
        self.confirm = False
        self.cp._ask_confirm = lambda question, retries=2: self.voice.asked.append(question) or self.confirm

    # helpers
    def ran(self, *needles):
        """True when some faked system call contains every needle."""
        return any(all(n in " ".join(map(str, call)) for n in needles) for call in self.calls)

    def give_brain(self, replies):
        self.brain = FakeBrain(replies)
        self.cp.agent = AgentLoop(self.brain, build_tools(self.cp))
        return self.brain


class RoutingTests(Flow):
    def parse(self, text):
        return self.cp.intent_parser.rule_parse(text)

    def test_questions_never_trigger_system_actions(self):
        for phrase in ("how many hours should i sleep", "what is a clock", "set an alarm clock", "how do i quit smoking",
                       "help me write an email to my boss", "write my resume", "tell me about the lock down",
                       "what is a lithium battery", "explain how to minimize costs", "i need to maximize my savings",
                       "what is the time complexity of quicksort", "can you respond to this email for me",
                       "restore my backup", "what is the boiling temperature of water"):
            self.assertEqual(self.parse(phrase).action, "chat", phrase)

    def test_real_commands_still_route(self):
        expected = {
            "go to sleep": "sleep", "sleep": "sleep", "put my mac to sleep": "sleep", "lock screen": "lock", "lock my mac": "lock",
            "quit": "quit", "exit aven": "quit", "pause": "media_playpause", "pause the music": "media_playpause",
            "next song": "media_next", "skip": "media_next", "battery": "battery", "how much battery do i have": "battery",
            "minimize": "minimize_window", "minimize this window": "minimize_window", "fullscreen": "fullscreen_window",
            "what time is it": "time", "what's the time": "time", "volume up": "volume_up", "turn the volume down": "volume_down",
            "mute": "volume_mute", "take a screenshot": "screenshot", "weather in delhi": "weather", "latest news": "news",
            "reply saying on my way": "reply", "restore tab": "reopen_tab", "move file notes.txt to documents": "file_op",
        }
        for phrase, action in expected.items():
            self.assertEqual(self.parse(phrase).action, action, phrase)

    def test_message_parsing(self):
        cases = {
            "message rafi on whatsapp saying hi bro": ("rafi", "whatsapp", "hi bro"),
            "text mom i will be late": ("mom", "", "i will be late"),
            "send a message to sara on telegram": ("sara", "telegram", ""),
            "send hello there to rafi on discord": ("rafi", "discord", "hello there"),
            "message rafi hello": ("rafi", "", "hello"),
        }
        for phrase, (contact, platform, body) in cases.items():
            intent = self.parse(phrase)
            self.assertEqual((intent.action, intent.contact, intent.platform, intent.message_body),
                             ("message", contact, platform, body), phrase)

    def test_file_move_and_copy(self):
        intent = self.parse("copy file report.pdf to desktop")
        self.assertEqual((intent.action, intent.sub_action, intent.file_path, intent.query), ("file_op", "copy", "report.pdf", "desktop"))


class ProcessTests(Flow):
    def test_library_command_is_spoken(self):
        self.cp.process("Set the volume to 40%.")
        self.assertEqual(self.voice.said, ["Volume set to 40 percent."])
        self.assertTrue(self.ran("osascript", "set volume output volume 40"))

    def test_built_in_rule_still_works(self):
        self.cp.process("volume up")
        self.assertTrue(self.ran("output volume of (get volume settings) + 10"))

    def test_date_is_a_date_not_the_time(self):
        self.cp.process("what's the date")
        self.assertIn(datetime.now().strftime("%B"), self.voice.said[0])

    def test_then_chain_runs_every_step_in_order(self):
        self.cp.process("open safari and then take a screenshot")
        opened = next(i for i, c in enumerate(self.calls) if c[:2] == ["open", "-a"] and "Safari" in c[-1])
        shot = next(i for i, c in enumerate(self.calls) if c[0] == "screencapture")
        self.assertLess(opened, shot)

    def test_and_chain_borrows_the_verb(self):
        self.cp.process("open safari and notes")
        apps = [c[-1] for c in self.calls if c[:2] == ["open", "-a"]]
        self.assertEqual(apps, ["Safari", "Notes"])

    def test_and_inside_a_search_is_not_split(self):
        self.cp.process("search for salt and pepper")
        searches = [c for c in self.calls if "google.com/search" in " ".join(map(str, c))]
        self.assertEqual(len(searches), 1)
        self.assertIn("salt+and+pepper", " ".join(searches[0]))

    def test_stop_silences_and_cancels(self):
        self.cp.process("never mind")
        self.assertEqual((self.voice.stopped, self.voice.chimes, self.voice.said), (1, 1, []))

    def test_destructive_command_asks_and_respects_no(self):
        self.cp.process("shut down my mac")
        self.assertIn("Shut down your Mac now?", self.voice.asked[0])
        self.assertEqual(self.voice.said, ["Okay, cancelled."])
        self.assertFalse(self.ran("shut down"))

    def test_execute_is_silent_and_returns_the_reply(self):
        reply = self.cp.execute("flip a coin")
        self.assertRegex(reply, r"heads|tails")
        self.assertEqual(self.voice.said, [])
        self.assertEqual(self.cp.execute("zxqv blorp", allow_agent=False), "")

    def test_routine_runs_its_steps(self):
        self.cp.process("start meeting mode")
        self.assertTrue(self.ran("set volume output muted true"))           # "mute"
        self.assertTrue(self.ran("caffeinate"))                             # "keep my mac awake for 1 hour"
        self.assertEqual(len(self.voice.said), 1)                           # one summary, not one sentence per step
        self.assertIn("Meeting mode is on. I ran 3 steps.", self.voice.said[0])

    def test_routine_made_by_voice(self):
        self.cp.process("create a routine called study time that does set volume to 10 then flip a coin")
        self.assertIn("Saved the routine study time with 2 steps", self.voice.said[-1])
        self.assertEqual(routines.load()["study time"], ["set volume to 10", "flip a coin"])
        self.cp.process("study time")
        self.assertTrue(self.ran("set volume output volume 10"))

    def test_do_that_again(self):
        self.cp.process("set volume to 25")
        self.calls.clear()
        self.cp.process("do that again")
        self.assertTrue(self.ran("set volume output volume 25"))

    def test_reminder_wording(self):
        self.cp.process("remind me in 30 seconds to check the oven")
        message, minutes = self.scheduler.reminders[-1]
        self.assertEqual(message, "check the oven")
        self.assertAlmostEqual(minutes, 0.5, places=2)
        self.assertIn("in 30 seconds", self.voice.said[-1])
        self.cp.process("remind me in an hour to call sam")
        self.assertAlmostEqual(self.scheduler.reminders[-1][1], 60, places=1)

    def test_scheduled_command(self):
        self.cp.process("every day at 9 am tell me the weather")
        task = self.scheduler.tasks[-1]
        self.assertEqual((task["action_type"], task["action_data"], task["cron"]), ("command", {"text": "tell me the weather"}, "0 9 * * *"))
        self.cp.process("in 10 minutes turn off wifi")
        self.assertEqual((self.scheduler.tasks[-1]["action_data"], self.scheduler.tasks[-1]["max_runs"]), ({"text": "turn off wifi"}, 1))

    def test_alarm_uses_the_scheduler(self):
        self.cp.process("wake me up in 20 minutes")
        self.assertAlmostEqual(self.scheduler.reminders[-1][1], 20, places=1)

    def test_basic_mode_explains_how_to_get_a_brain(self):
        self.cp.process("write me a poem about tea")
        self.assertIn("AI brain", self.voice.said[0])

    def test_basic_mode_answers_from_wikipedia(self):
        with mock.patch("src.commands.knowledge.wikipedia", lambda topic: "Ada Lovelace was a mathematician."):
            self.cp.process("who is ada lovelace")
        self.assertEqual(self.voice.said, ["Ada Lovelace was a mathematician."])

    def test_fallback_no_longer_greets_everything_containing_hi(self):
        self.assertNotIn("All systems online", engine.AIEngine._fallback("reticulate this thing"))
        self.assertIn("All systems online", engine.AIEngine._fallback("hi"))


class AgentFlowTests(Flow):
    def test_agent_answers_an_open_question(self):
        brain = self.give_brain(['{"say": "Tokyo is the capital of Japan."}'])
        self.cp.process("what is the capital of japan")
        self.assertEqual(self.voice.said, ["Tokyo is the capital of Japan."])
        self.assertEqual(len(brain.calls), 1)

    def test_agent_carries_out_a_multi_step_task_with_aven_commands(self):
        self.give_brain(['{"tool": "run_command", "args": {"phrase": "set volume to 30"}}',
                         '{"tool": "run_command", "args": {"phrase": "open notes"}}',
                         '{"say": "Volume is at 30 and Notes is open."}'])
        self.cp.process("get my mac ready for writing")
        self.assertTrue(self.ran("set volume output volume 30"))
        self.assertTrue(self.ran("open", "-a", "Notes"))
        self.assertEqual(self.voice.said, ["Volume is at 30 and Notes is open."])      # steps are silent; one final answer
        self.assertIn("TOOL RESULT (run_command):\nVolume set to 30 percent.", self.brain.calls[1])

    def test_instant_commands_skip_the_brain(self):
        brain = self.give_brain(['{"say": "should not be asked"}'])
        self.cp.process("set volume to 55")
        self.assertEqual(brain.calls, [])

    def test_small_talk_uses_the_brain_when_there_is_one(self):
        self.give_brain(['{"say": "Feeling sharp today, Boss."}'])
        self.cp.process("how are you")
        self.assertEqual(self.voice.said, ["Feeling sharp today, Boss."])

    def test_matching_skill_is_handed_to_the_brain(self):
        brain = self.give_brain(['{"say": "Sorted."}'])
        self.cp.process("please clean up my downloads")
        self.assertIn("matches your skill 'tidy-downloads'", brain.calls[0])

    def test_conversation_is_remembered_and_logged(self):
        from src.agent import workspace
        self.give_brain(['{"say": "Noted."}'])
        self.cp.process("my flight is on friday")
        self.assertEqual([m["content"] for m in self.cp.ai.memory.get_messages()], ["my flight is on friday", "Noted."])
        self.assertIn("my flight is on friday", workspace.recent_log())

    def test_silent_brain_falls_back_to_the_offline_answer(self):
        self.give_brain([""])
        self.cp.process("write me a poem about tea")
        self.assertIn("AI brain", self.voice.said[0])

    def test_agent_message_tool_goes_through_confirmation(self):
        self.give_brain(['{"tool": "send_message", "args": {"contact": "rafi", "text": "running late", "platform": "whatsapp"}}',
                         '{"say": "I did not send it."}'])
        self.cp._listen_confirm = lambda timeout=None: "no"
        self.cp.process("let rafi know i am running late")
        self.assertIn("Shall I send it", self.voice.asked[0])
        self.assertIn("Message cancelled", self.brain.calls[1])
        self.assertFalse(self.ran("whatsapp://"))


class NewsTests(unittest.TestCase):
    FEED = """<rss><channel>
      <item><title>Old AI story - Wire</title><source>Wire</source><pubDate>{old}</pubDate><link>https://n/0</link></item>
      <item><title>Anthropic to launch applied AI lab in India - Reuters</title><source>Reuters</source><pubDate>{new}</pubDate><link>https://n/1</link></item>
      <item><title>Amazon Releases Ergo, Its First Open-Weight AI Model - AI Insider</title><source>AI Insider</source><pubDate>{mid}</pubDate><link>https://n/2</link></item>
      <item><title>Amazon releases Ergo, its first open-weight AI model - Other</title><source>Other</source><pubDate>{mid}</pubDate><link>https://n/3</link></item>
      <item><title>Prosecutors Want to Revoke Release of Alleged OpenAI Spy - KQED</title><source>KQED</source><pubDate>{mid}</pubDate><link>https://n/4</link></item>
    </channel></rss>"""

    def feed(self):
        from datetime import timedelta, timezone
        from email.utils import format_datetime
        now = datetime.now(timezone.utc)
        body = self.FEED.format(old=format_datetime(now - timedelta(days=5)), new=format_datetime(now - timedelta(hours=1)),
                                mid=format_datetime(now - timedelta(hours=6))).encode("utf-8")
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = body
        return mock.patch("urllib.request.urlopen", return_value=response)

    def test_fresh_deduplicated_and_launches_first(self):
        with self.feed() as urlopen:
            items = engine.SystemControl.get_news_items("AI")
        self.assertEqual([it["source"] for it in items], ["AI Insider", "Reuters", "KQED"])    # old story and the duplicate are gone
        self.assertEqual(items[0]["title"], "Amazon Releases Ergo, Its First Open-Weight AI Model")
        url = urlopen.call_args[0][0].full_url
        self.assertIn("when%3A2d", url)
        self.assertIn("OpenAI", url)

    def test_model_launch_detection(self):
        launch = engine.SystemControl.is_model_launch
        self.assertTrue(launch("OpenAI launches GPT-6 for all users"))
        self.assertTrue(launch("Amazon Releases Ergo, Its First Open-Weight AI Model"))
        self.assertFalse(launch("Anthropic to launch applied AI lab in India"))
        self.assertFalse(launch("Prosecutors Want to Revoke Release of Alleged OpenAI Spy"))
        self.assertFalse(launch("AI stocks fall as investors worry"))

    def test_briefing_reads_headlines_with_sources_and_says_what_is_a_launch(self):
        with self.feed(), mock.patch.object(engine, "get_llm", None):
            text = engine.SystemControl.get_news_briefing("AI")
        self.assertTrue(text.startswith("Here is today's AI news. One headline is a new model launch, and it comes first. "
                                        "Amazon Releases Ergo, Its First Open-Weight AI Model from AI Insider."), text)

    def test_no_fresh_news_is_said_plainly(self):
        empty = mock.MagicMock()
        empty.__enter__.return_value.read.return_value = b"<rss><channel></channel></rss>"
        with mock.patch("urllib.request.urlopen", return_value=empty):
            self.assertEqual(engine.SystemControl.get_news_briefing("AI"), "No new AI news in the last day, Boss.")
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
            self.assertIn("couldn't reach the news", engine.SystemControl.get_news_briefing("AI"))

    def test_topics_from_settings(self):
        self.assertEqual(engine.SystemControl._news_query("technology, cricket and New Delhi"), 'technology OR cricket OR "New Delhi"')
        self.assertEqual(engine.SystemControl._news_query(""), "")


class HelperTests(unittest.TestCase):
    def test_reminder_when(self):
        now = datetime(2026, 12, 3, 15, 0)
        when = engine._reminder_when
        self.assertEqual(when("remind me in 10 minutes to stretch", now), (datetime(2026, 12, 3, 15, 10), "stretch"))
        self.assertEqual(when("remind me in half an hour to stretch", now)[0], datetime(2026, 12, 3, 15, 30))
        self.assertEqual(when("remind me in two hours to stretch", now)[0], datetime(2026, 12, 3, 17, 0))
        self.assertEqual(when("remind me at 9 pm to call mom", now), (datetime(2026, 12, 3, 21, 0), "call mom"))
        self.assertEqual(when("remind me at 7 to eat", now)[0], datetime(2026, 12, 3, 19, 0))            # 7 this evening
        self.assertEqual(when("remind me at 9 am to eat", now)[0], datetime(2026, 12, 4, 9, 0))          # already past today
        self.assertEqual(when("remind me tomorrow to pay rent", now), (datetime(2026, 12, 4, 9, 0), "pay rent"))
        self.assertEqual(when("remind me tomorrow at 8 to pay rent", now)[0], datetime(2026, 12, 4, 8, 0))
        self.assertEqual(when("remind me this evening to water the plants", now), (datetime(2026, 12, 3, 18, 0), "water the plants"))

    def test_strip_wake_keeps_the_wording(self):
        core = engine.Jarvis.__new__(engine.Jarvis)
        self.assertEqual(core._strip_wake("Hey Aven, what's 15% of 800?"), "what's 15% of 800?")
        self.assertEqual(core._strip_wake("Hey Aven type Hello World"), "type Hello World")
        self.assertEqual(core._strip_wake("hey aven"), "")
        self.assertEqual(core._strip_wake("open youtube aven"), "open youtube")

    def test_capture_voice(self):
        real = FakeVoice()
        capture = engine._CaptureVoice(real)
        capture.speak("one")
        capture.speak_sync("question?")
        capture.close()
        capture.speak("late")
        self.assertEqual((capture.text(), real.asked, real.said), ("one", ["question?"], ["late"]))


class ConversationTests(Flow):
    """Wake once, then keep giving commands (Jarvis._handle_text and its helpers)."""

    def setUp(self):
        super().setUp()
        self.core = engine.Jarvis.__new__(engine.Jarvis)
        self.core.processor, self.core.voice, self.core.gui = self.cp, self.voice, self.gui
        self.core.active_mode, self.core.active_since, self.core._mic_on = False, 0.0, True
        self.core.last_activity = 0.0
        self.ran_commands = []
        self.cp.process = self.ran_commands.append
        for name, value in (("CONVERSATION_MODE", True), ("WAKE_WORD_ENABLED", True)):
            patcher = mock.patch.object(engine.Config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_one_wake_word_is_enough_for_the_next_commands(self):
        self.core._handle_text("open safari")                       # asleep: ignored
        self.assertEqual(self.ran_commands, [])
        self.core._handle_text("hey aven open safari")
        self.core._handle_text("take a screenshot")                 # no wake word needed now
        self.core._handle_text("what time is it")
        self.assertEqual(self.ran_commands, ["open safari", "take a screenshot", "what time is it"])
        self.assertTrue(self.core._awake())

    def test_conversation_ends_after_a_quiet_spell(self):
        self.core._handle_text("hey aven open safari")
        self.core.active_since -= engine.Config.FOLLOWUP_SECONDS + 1
        self.assertFalse(self.core._awake())
        self.core._handle_text("take a screenshot")
        self.assertEqual(self.ran_commands, ["open safari"])

    def test_window_restarts_when_aven_stops_talking(self):
        import time
        self.core._handle_text("hey aven tell me a story")
        self.core.active_since -= engine.Config.FOLLOWUP_SECONDS + 1
        self.voice._last_spoken = {"text": "The end.", "end": time.time()}    # a long answer just finished
        self.assertTrue(self.core._awake())

    def test_thats_all_and_farewells_end_the_conversation(self):
        self.core._handle_text("hey aven open safari")
        self.core._handle_text("That's all.")
        self.assertFalse(self.core.active_mode)
        self.assertEqual(self.ran_commands, ["open safari"])
        for farewell in ("lock screen", "go to sleep", "goodbye"):
            self.core._handle_text(f"hey aven {farewell}")
            self.assertFalse(self.core.active_mode, farewell)

    def test_switch_off_needs_the_wake_word_every_time(self):
        with mock.patch.object(engine.Config, "CONVERSATION_MODE", False):
            self.core._handle_text("hey aven open safari")
            self.core._handle_text("take a screenshot")
        self.assertEqual(self.ran_commands, ["open safari"])

    def test_misheard_name_before_a_command_is_the_wake_word(self):
        fix = self.core._fix_leading_wake
        self.assertEqual(fix("even search youtube for lo-fi music"), "hey aven search youtube for lo-fi music")
        self.assertEqual(fix("evan open safari"), "hey aven open safari")
        self.assertEqual(fix("hey ivan take a screenshot"), "hey aven take a screenshot")
        for text in ("even so", "evan is my friend", "heaven knows why", "open safari", "hey aven open safari"):
            self.assertEqual(fix(text), text)

    def test_lone_filler_word_mid_conversation_is_ignored(self):
        self.assertTrue(self.core._is_stray_followup("okay"))
        for text in ("stop", "mute", "open safari", "what is the capital of france"):
            self.assertFalse(self.core._is_stray_followup(text), text)


if __name__ == "__main__":
    unittest.main()
