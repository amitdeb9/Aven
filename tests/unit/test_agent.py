"""The agent engine: reply parsing, the think → act → observe loop, tools, skills, memory, heartbeat.

A scripted fake brain stands in for the AI model, so these run offline and deterministically.
Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import logging
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src import config  # noqa: E402
from src.agent import heartbeat as heartbeat_module  # noqa: E402
from src.agent import skills, tools, workspace  # noqa: E402
from src.agent.loop import AgentLoop, CANCELLED, extract_json, parse_reply  # noqa: E402
from src.agent.tools import Tool  # noqa: E402

logging.getLogger("aven").setLevel(logging.CRITICAL)


class FakeBrain:
    """Replies with the next scripted answer; records every prompt it was given."""

    def __init__(self, replies, available=True):
        self.replies = list(replies)
        self.is_available = available
        self.calls = []

    def generate(self, prompt="", system_prompt=None, messages=None, **kwargs):
        self.calls.append({"prompt": prompt, "system": system_prompt, "messages": list(messages or [])})
        return self.replies.pop(0) if self.replies else ""


def echo_tools(log):
    def record(name):
        def fn(args):
            log.append((name, args))
            return f"{name} ok"
        return fn
    return {n: Tool(n, f"{n} tool", {"x": "a value"}, record(n)) for n in ("run_command", "shell", "web_search")}


class FreshHome(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"AVEN_HOME": tempfile.mkdtemp()})
        patcher.start()
        self.addCleanup(patcher.stop)


class ReplyParsingTests(unittest.TestCase):
    def test_extract_json(self):
        self.assertEqual(extract_json('{"say": "hi"}'), {"say": "hi"})
        self.assertEqual(extract_json('```json\n{"tool": "shell", "args": {"command": "ls"}}\n```')["tool"], "shell")
        self.assertEqual(extract_json('Sure! {"say": "a } brace"} trailing'), {"say": "a } brace"})
        self.assertEqual(extract_json('{broken} then {"say": "ok"}'), {"say": "ok"})
        self.assertIsNone(extract_json("just words"))

    def test_parse_reply_shapes(self):
        self.assertEqual(parse_reply('{"say": "Hello."}'), ("say", "Hello.", {}))
        self.assertEqual(parse_reply("Tokyo is the capital."), ("say", "Tokyo is the capital.", {}))
        self.assertEqual(parse_reply('{"tool": "shell", "args": {"command": "ls"}}'), ("tool", "shell", {"command": "ls"}))
        self.assertEqual(parse_reply('{"name": "shell", "arguments": "{\\"command\\": \\"ls\\"}"}'), ("tool", "shell", {"command": "ls"}))
        self.assertEqual(parse_reply('{"action": "web_search", "action_input": "aven"}'), ("tool", "web_search", {"input": "aven"}))
        self.assertEqual(parse_reply('{"function": {"name": "shell", "arguments": {"command": "pwd"}}}'), ("tool", "shell", {"command": "pwd"}))
        self.assertEqual(parse_reply('{"tool": "final", "args": {"text": "Done."}}'), ("say", "Done.", {}))
        self.assertEqual(parse_reply('{"final": "All set."}'), ("say", "All set.", {}))


class LoopTests(FreshHome):
    def agent(self, replies, log=None, **kwargs):
        self.log = log if log is not None else []
        self.brain = FakeBrain(replies)
        return AgentLoop(self.brain, echo_tools(self.log), **kwargs)

    def test_plain_answer_needs_no_tool(self):
        result = self.agent(['{"say": "Tokyo."}']).run("capital of japan?")
        self.assertEqual((result.text, result.steps, result.ok), ("Tokyo.", [], True))
        self.assertEqual(len(self.brain.calls), 1)

    def test_non_json_reply_is_spoken(self):
        self.assertEqual(self.agent(["It is Tokyo."]).run("capital of japan?").text, "It is Tokyo.")

    def test_tool_result_is_fed_back(self):
        agent = self.agent(['{"tool": "run_command", "args": {"phrase": "set volume to 30"}}', '{"say": "Volume is at 30."}'])
        result = agent.run("turn it down to 30")
        self.assertEqual(result.text, "Volume is at 30.")
        self.assertEqual(self.log, [("run_command", {"phrase": "set volume to 30"})])
        self.assertEqual(result.tools_used, ["run_command"])
        second = self.brain.calls[1]
        self.assertIn("TOOL RESULT (run_command):\nrun_command ok", second["prompt"])
        self.assertEqual(second["messages"][-1]["role"], "assistant")

    def test_multi_step_task(self):
        agent = self.agent(['{"tool": "web_search", "args": {"query": "x"}}', '{"tool": "shell", "args": {"command": "ls"}}',
                            '{"say": "Both done."}'])
        result = agent.run("search then list")
        self.assertEqual(result.tools_used, ["web_search", "shell"])
        self.assertEqual(result.text, "Both done.")

    def test_unknown_tool_is_reported_to_the_brain(self):
        agent = self.agent(['{"tool": "teleport", "args": {}}', '{"say": "I can\'t do that."}'])
        result = agent.run("teleport me")
        self.assertIn("no tool called teleport", result.steps[0]["result"])
        self.assertEqual(result.text, "I can't do that.")

    def test_failing_tool_does_not_break_the_loop(self):
        brain = FakeBrain(['{"tool": "boom", "args": {}}', '{"say": "That failed."}'])
        agent = AgentLoop(brain, {"boom": Tool("boom", "explodes", {}, lambda args: 1 / 0)})
        result = agent.run("go")
        self.assertIn("The tool failed", result.steps[0]["result"])
        self.assertEqual(result.text, "That failed.")

    def test_repeating_the_same_call_is_stopped(self):
        call = '{"tool": "shell", "args": {"command": "ls"}}'
        agent = self.agent([call, call, call, '{"say": "Stuck, sorry."}'])
        result = agent.run("loop")
        self.assertEqual(len(self.log), 2)                       # the third identical call never ran
        self.assertIn("already made this exact call", result.steps[2]["result"])

    def test_step_limit_ends_with_a_summary(self):
        calls = ['{"tool": "shell", "args": {"command": "c%d"}}' % i for i in range(3)]
        agent = self.agent(calls + ['{"say": "I ran three commands."}'])
        result = agent.run("many", max_steps=3)
        self.assertEqual(len(result.steps), 3)
        self.assertEqual(result.text, "I ran three commands.")
        self.assertIn("Stop using tools now", self.brain.calls[-1]["prompt"])

    def test_unreachable_brain(self):
        result = self.agent([""]).run("hello")
        self.assertEqual((result.text, result.ok), ("", False))
        self.assertFalse(AgentLoop(FakeBrain([], available=False), {}).run("hi").ok)

    def test_cancel_between_steps(self):
        log = []
        agent = self.agent(['{"tool": "shell", "args": {}}', '{"say": "never"}'], log)
        agent.tools["shell"].fn = lambda args: (agent._cancel.set(), "ran")[1]
        self.assertEqual(agent.run("go").text, CANCELLED)

    def test_only_one_request_at_a_time(self):
        gate = threading.Event()
        brain = FakeBrain(['{"tool": "wait", "args": {}}', '{"say": "done"}'])
        agent = AgentLoop(brain, {"wait": Tool("wait", "", {}, lambda args: gate.wait(5) and "ok")})
        worker = threading.Thread(target=agent.run, args=("first",))
        worker.start()
        while not agent.busy:
            pass
        second = agent.run("second")
        self.assertFalse(second.ok)
        self.assertIn("still working", second.text)
        self.assertTrue(agent.cancel())
        gate.set()
        worker.join(5)
        self.assertFalse(agent.busy)

    def test_prompt_has_tools_skills_memory_and_history(self):
        workspace.remember("The user's dog is called Biscuit")
        agent = self.agent(['{"say": "ok"}'], profile=lambda: "Name: Amit")
        agent.run("hi", history=[{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "reply"}],
                  preface="Follow the skill.")
        call = self.brain.calls[0]
        for expected in ("run_command(x: a value)", "Biscuit", "Name: Amit", "daily-briefing", "HOW TO RESPOND", "You are Aven"):
            self.assertIn(expected, call["system"])
        self.assertEqual(call["messages"][0]["content"], "earlier")
        self.assertEqual(call["prompt"], "Follow the skill.\n\nUSER REQUEST: hi")


class SkillTests(FreshHome):
    def test_parse(self):
        skill = skills.parse("---\nname: Tea Time\ndescription: Make tea.\ntriggers: [make tea, brew]\n---\n1. Boil water.\n")
        self.assertEqual((skill.name, skill.description, skill.triggers, skill.body), ("tea-time", "Make tea.", ["make tea", "brew"], "1. Boil water."))
        listed = skills.parse("---\nname: a\ndescription: b\ntriggers:\n  - one two\n  - three\n---\nbody")
        self.assertEqual(listed.triggers, ["one two", "three"])
        self.assertIsNone(skills.parse("no front matter"))

    def test_bundled_skills_load(self):
        found = skills.load()
        self.assertGreaterEqual(len(found), 9)
        for name in ("daily-briefing", "research-topic", "tidy-downloads", "git-helper"):
            self.assertIn(name, found)
            self.assertTrue(found[name].body)
        self.assertIn("- daily-briefing:", skills.index())

    def test_triggers(self):
        self.assertEqual(skills.match_trigger("Please clean up my downloads").name, "tidy-downloads")
        self.assertEqual(skills.match_trigger("use the git helper skill").name, "git-helper")
        self.assertIsNone(skills.match_trigger("open safari"))

    def test_user_skill_overrides_bundled(self):
        folder = workspace.root() / "skills" / "daily-briefing"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: daily-briefing\ndescription: Mine.\n---\nmy steps", encoding="utf-8")
        skill = skills.get("daily briefing")
        self.assertEqual((skill.description, skill.source), ("Mine.", "yours"))


class WorkspaceTests(FreshHome):
    def test_starter_files_and_templates_are_not_content(self):
        base = workspace.ensure()
        for name in ("SOUL.md", "USER.md", "MEMORY.md", "HEARTBEAT.md"):
            self.assertTrue((base / name).exists())
        self.assertEqual(workspace.user_notes(), "")
        self.assertEqual(workspace.memory_facts(), "")
        self.assertEqual(workspace.heartbeat_checks(), [])

    def test_memory_and_log_search(self):
        workspace.remember("Prefers tea over coffee")
        workspace.remember("prefers tea over coffee")            # duplicates are ignored
        self.assertEqual(workspace.memory_facts().count("tea"), 1)
        workspace.log_turn("book the dentist", "Booked for Friday.", ["run_command"])
        self.assertTrue(any("tea" in hit for hit in workspace.search("tea coffee")))
        self.assertTrue(any("dentist" in hit for hit in workspace.search("dentist")))
        self.assertIn("dentist", workspace.recent_log())

    def test_heartbeat_checks(self):
        (workspace.ensure() / "HEARTBEAT.md").write_text("# Heartbeat\n# - off\n- Battery below 20?\n- \n", encoding="utf-8")
        self.assertEqual(workspace.heartbeat_checks(), ["Battery below 20?"])


class HeartbeatTests(FreshHome):
    def beat(self, replies, checks="- Is the battery low?\n"):
        (workspace.ensure() / "HEARTBEAT.md").write_text(checks, encoding="utf-8")
        self.brain = FakeBrain(replies)
        self.said = []
        return heartbeat_module.Heartbeat(AgentLoop(self.brain, {}), speak=self.said.append).beat()

    def test_empty_checklist_makes_no_model_call(self):
        self.assertEqual(self.beat(['{"say": "x"}'], checks="# nothing\n"), "")
        self.assertEqual(self.brain.calls, [])

    def test_all_quiet_is_silent(self):
        self.assertEqual(self.beat(['{"say": "HEARTBEAT_OK"}']), "")
        self.assertEqual(self.said, [])
        self.assertIn("Is the battery low?", self.brain.calls[0]["prompt"])

    def test_alert_is_spoken(self):
        self.assertEqual(self.beat(['{"say": "Battery is at 12 percent."}']), "Battery is at 12 percent.")
        self.assertEqual(self.said, ["Battery is at 12 percent."])

    def test_off_by_default(self):
        self.assertEqual(heartbeat_module.Heartbeat.settings(), (False, 30))
        config.save_settings({"heartbeat_enabled": True, "heartbeat_minutes": 2})
        self.assertEqual(heartbeat_module.Heartbeat.settings(), (True, 5))     # never faster than 5 minutes


class ToolTests(FreshHome):
    def services(self, **overrides):
        self.executed = []
        self.asked = []
        base = dict(
            execute=lambda phrase, allow_agent=True: self.executed.append((phrase, allow_agent)) or f"did {phrase}",
            _ask_confirm=lambda q: self.asked.append(q) or False,
            legacy_command_help=lambda words: ['"volume up" — Increases Mac volume'] if "volume" in words else [],
            shell=None, files=None, web=None, screen=None, cua=None, scheduler=None,
        )
        base.update(overrides)
        return types.SimpleNamespace(**base)

    def test_tool_set(self):
        built = tools.build_tools(self.services())
        for name in ("run_command", "find_commands", "shell", "read_file", "write_file", "web_search", "fetch_url",
                     "look_at_screen", "type_text", "press_keys", "remember", "memory_search", "schedule_task",
                     "send_message", "ask_user", "read_skill", "save_skill"):
            self.assertIn(name, built)
            self.assertTrue(built[name].description)

    def test_run_command_uses_the_command_path_without_recursing_into_the_agent(self):
        built = tools.build_tools(self.services())
        self.assertEqual(built["run_command"].fn({"phrase": "set volume to 30"}), "did set volume to 30")
        self.assertEqual(self.executed, [("set volume to 30", False)])
        self.assertEqual(built["run_command"].fn({"command": "mute"}), "did mute")      # renamed argument still works

    def test_find_commands(self):
        found = tools.build_tools(self.services())["find_commands"].fn({"query": "bluetooth"})
        self.assertIn("turn on bluetooth", found)
        self.assertIn('"volume up"', tools.build_tools(self.services())["find_commands"].fn({"query": "volume"}))

    def test_risky_shell_command_needs_a_yes(self):
        ran = []
        shell = types.SimpleNamespace(execute=lambda command, timeout=60, cwd=None: ran.append(command) or types.SimpleNamespace(
            output="hello", success=True, timed_out=False, exit_code=0))
        built = tools.build_tools(self.services(shell=shell))
        self.assertEqual(built["shell"].fn({"command": "sudo rm -rf /"}), tools.DENIED)
        self.assertEqual(ran, [])
        self.assertIn("sudo rm -rf /", self.asked[0])
        self.assertEqual(built["shell"].fn({"command": "echo hello"}), "[ok]\nhello")

    def test_memory_and_skill_tools(self):
        built = tools.build_tools(self.services())
        self.assertEqual(built["remember"].fn({"fact": "Likes jazz"}), "Saved to memory.")
        self.assertIn("jazz", built["memory_search"].fn({"query": "jazz"}))
        self.assertIn("SKILL git-helper", built["read_skill"].fn({"name": "git helper"}))
        self.assertIn("No such skill", built["read_skill"].fn({"name": "nope"}))
        self.assertEqual(built["save_skill"].fn({"name": "Water Plants", "description": "Remind about plants.", "steps": "1. Say so."}),
                         "Saved the skill water-plants.")
        self.assertEqual(skills.get("water-plants").source, "yours")

    def test_schedule_tool(self):
        created = []
        scheduler = types.SimpleNamespace(create_task=lambda **kw: created.append(kw))
        services = self.services(scheduler=scheduler, can_run=lambda task: True)
        reply = tools.build_tools(services)["schedule_task"].fn({"task": "tell me the weather", "when": "every day at 9 am"})
        self.assertIn("every day at 9:00 AM", reply)
        self.assertEqual((created[0]["action_type"], created[0]["action_data"], created[0]["cron"]),
                         ("command", {"text": "tell me the weather"}, "0 9 * * *"))
        services.can_run = lambda task: False                     # not something Aven can do -> a plain reminder
        tools.build_tools(services)["schedule_task"].fn({"task": "take vitamins", "when": "in 5 minutes"})
        self.assertEqual((created[1]["action_type"], created[1]["max_runs"]), ("reminder", 1))

    def test_web_helpers(self):
        self.assertEqual(tools.html_to_text("<html><head><title>x</title></head><body><script>bad()</script><p>Hello <b>world</b></p><p>Two</p></body></html>"),
                         "Hello world\nTwo")
        replies = {
            "api.duckduckgo.com": '{"Heading": "Aven", "AbstractText": "A voice assistant.", "AbstractURL": "https://example.com/aven"}',
            "wikipedia.org": '{"query": {"search": [{"title": "Aven (software)", "snippet": "An <b>assistant</b> for Mac"}]}}',
            "news.google.com": "<rss><channel><item><title>Aven ships agents</title><link>https://news.example/1</link>"
                               "<pubDate>Thu, 03 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>",
        }
        fake = lambda url, **k: next(body for host, body in replies.items() if host in url)  # noqa: E731
        with mock.patch.object(tools, "_get", fake):
            found = tools.web_search("aven")
        self.assertIn("1. Aven\n   https://example.com/aven\n   A voice assistant.", found)
        self.assertIn("2. Aven (software) (Wikipedia)\n   https://en.wikipedia.org/wiki/Aven_%28software%29\n   An assistant for Mac", found)
        self.assertIn("3. Aven ships agents (news, Thu, 03 Dec 2026)\n   https://news.example/1", found)

    def test_web_search_survives_one_source_failing(self):
        def flaky(url, **k):
            if "wikipedia.org" in url:
                return '{"query": {"search": [{"title": "Tea", "snippet": "A drink"}]}}'
            raise OSError("down")
        with mock.patch.object(tools, "_get", flaky):
            self.assertTrue(tools.web_search("tea").startswith("1. Tea (Wikipedia)"))
        with mock.patch.object(tools, "_get", side_effect=OSError("offline")):
            self.assertEqual(tools.web_search("tea"), "")

    def test_search_key_is_used_when_present(self):
        seen = []
        def brave(url, **k):
            seen.append((url, k.get("headers", {}).get("X-Subscription-Token")))
            return '{"web": {"results": [{"title": "T", "url": "https://t.example", "description": "<strong>D</strong>"}]}}'
        with mock.patch.object(tools, "_get", brave), mock.patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": "k123"}):
            self.assertEqual(tools.web_search("x"), "1. T\n   https://t.example\n   D")
        self.assertEqual(seen[0][1], "k123")


if __name__ == "__main__":
    unittest.main()
