"""OpenJarvis on demand: voice routing, the shared brain, the CLI runner, skills and the Google briefing.

Run from the project root:  python3 -m unittest discover -s tests/unit -t . -v
"""

import json
import logging
import os
import stat
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src import config  # noqa: E402
from src.agent import skills as agent_skills  # noqa: E402
from src.agents import google_briefing, openjarvis  # noqa: E402
from src.core import assistant_engine as engine  # noqa: E402
from src.core.llm_provider import LLMConfig  # noqa: E402
from src.core.llm_router import LOCAL_PROVIDER  # noqa: E402
from src.ui import bridge  # noqa: E402

logging.getLogger("aven").setLevel(logging.CRITICAL)

FAKE_CLI = """#!/bin/sh
if [ "$1" = "ask" ]; then
  echo '{"content": "Batteries got better.", "agent": "deep_research"}'
  echo "ARGS: $*" >&2
  exit 0
fi
echo "line one"
echo "config=$OPENJARVIS_CONFIG"
echo "key=$OPENROUTER_API_KEY"
exit 0
"""


class OjHome(unittest.TestCase):
    """A temporary ~/.openjarvis with a fake `jarvis` in its venv, and no other jarvis on PATH."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        patch = mock.patch.dict(os.environ, {"OPENJARVIS_HOME": str(self.home), "PATH": "/usr/bin:/bin"})
        patch.start()
        self.addCleanup(patch.stop)
        which = mock.patch("shutil.which", lambda name: None)
        which.start()
        self.addCleanup(which.stop)

    def install_cli(self, script=FAKE_CLI):
        cli = self.home / ".venv/bin/jarvis"
        cli.parent.mkdir(parents=True, exist_ok=True)
        cli.write_text(script)
        cli.chmod(cli.stat().st_mode | stat.S_IEXEC)
        return cli


class RouteTests(unittest.TestCase):
    def test_explicit_requests(self):
        r = openjarvis.route("ask jarvis to summarize what's new in rust")
        self.assertEqual((r.kind, r.query, r.agent, r.explicit), ("ask", "summarize what's new in rust", "orchestrator", True))
        r = openjarvis.route("run openjarvis doctor")
        self.assertEqual((r.kind, r.explicit), ("doctor", True))
        r = openjarvis.route("run open jarvis skill install hermes:arxiv")
        self.assertEqual((r.kind, r.args), ("cli", ["skill", "install", "hermes:arxiv"]))
        r = openjarvis.route("ask jarvis to do deep research on solid state batteries")
        self.assertEqual((r.agent, r.query, r.explicit), ("deep_research", "solid state batteries", True))

    def test_heavy_tasks(self):
        self.assertEqual(openjarvis.route("deep research on solid state batteries").agent, "deep_research")
        self.assertEqual(openjarvis.route("analyze these documents in my downloads").agent, "deep_research")
        self.assertEqual(openjarvis.route("write and run a python script that renames my photos").agent, "native_openhands")
        r = openjarvis.route("deep research on batteries")
        self.assertFalse(r.explicit)

    def test_everyday_commands_stay_with_aven(self):
        for said in ("open safari", "what's the weather", "research", "remind me to drink water",
                     "write an email to mom", "jarvis open safari"):
            self.assertIsNone(openjarvis.route(said), said)


class SharedBrainTests(OjHome):
    def test_merge_keeps_your_config_and_swaps_the_engine(self):
        base = ('# mine\n[intelligence]\ndefault_model = "qwen3:8b"\ntemperature = 0.3\n\n'
                '[engine]\ndefault = "ollama"\n\n[engine.ollama]\nhost = "http://localhost:11434"\n')
        out = openjarvis.merge_toml(base, {"intelligence": {"default_model": '"m"'}, "engine": {"default": '"llamacpp"'},
                                           "engine.llamacpp": {"host": '"http://127.0.0.1:8081"'}})
        self.assertIn("# mine", out)
        self.assertIn("temperature = 0.3", out)
        self.assertIn('default_model = "m"', out)
        self.assertNotIn("qwen3:8b", out)
        self.assertIn('default = "llamacpp"', out)
        self.assertNotIn('default = "ollama"', out)
        self.assertIn('[engine.llamacpp]\nhost = "http://127.0.0.1:8081"', out)
        self.assertIn('host = "http://localhost:11434"', out)          # other engines untouched
        self.assertEqual(out.count("[engine]"), 1)

    def test_shared_config_written_next_to_yours(self):
        (self.home / "config.toml").write_text('[agent]\ndefault_agent = "simple"\n')
        brain = openjarvis.Brain("llamacpp", "qwen3.5-2b", "Aven's offline brain")
        path = openjarvis.write_shared_config(brain, "http://127.0.0.1:8080")
        self.assertEqual(path, self.home / "aven-shared.toml")
        text = path.read_text()
        self.assertIn('default_agent = "simple"', text)
        self.assertIn('default_model = "qwen3.5-2b"', text)
        self.assertIn('host = "http://127.0.0.1:8080"', text)
        self.assertEqual((self.home / "config.toml").read_text(), '[agent]\ndefault_agent = "simple"\n')

    def test_brain_follows_avens_routing_order(self):
        manager = types.SimpleNamespace(share=False)
        local = {"name": LOCAL_PROVIDER, "chat_model": "qwen3.5-2b"}
        app = {"name": "custom:ollama", "chat_model": "qwen3:8b", "local": True,
               "client": types.SimpleNamespace(base_url="http://localhost:11434/v1/")}
        router = {"name": "openrouter", "chat_model": "meta-llama/llama-3.3-70b-instruct:free"}
        gemini = {"name": "google", "chat_model": "gemini-flash-latest"}
        llm = types.SimpleNamespace(manager=manager, candidates=[local, app])
        self.assertEqual(openjarvis.shared_brain(llm).manager, manager)
        llm.candidates = [app, local]
        self.assertEqual((openjarvis.shared_brain(llm).engine, openjarvis.shared_brain(llm).host),
                         ("llamacpp", "http://localhost:11434"))
        with mock.patch.object(LLMConfig, "OPENROUTER_API_KEY", "sk-or"), mock.patch.object(LLMConfig, "GEMINI_API_KEY", "g"):
            llm.candidates = [router, gemini]
            brain = openjarvis.shared_brain(llm)
            self.assertEqual((brain.engine, brain.model, brain.env), ("cloud", "openrouter/meta-llama/llama-3.3-70b-instruct:free",
                                                                      {"OPENROUTER_API_KEY": "sk-or"}))
            llm.candidates = [gemini]
            self.assertEqual(openjarvis.shared_brain(llm).env, {"GEMINI_API_KEY": "g"})
        manager.share = True                    # a network-shared server needs a key: skipped
        llm.candidates = [local]
        self.assertIsNone(openjarvis.shared_brain(llm))
        self.assertIsNone(openjarvis.shared_brain(None))


class RunnerTests(OjHome):
    def test_not_installed(self):
        res = openjarvis.OpenJarvis().run(["doctor"])
        self.assertFalse(res.ok)
        self.assertIn("install.sh", res.output)
        self.assertFalse(openjarvis.is_installed())

    def test_streams_output_with_the_shared_brain(self):
        self.install_cli()
        llm = types.SimpleNamespace(candidates=[{"name": "openrouter", "chat_model": "x/y"}])
        oj = openjarvis.OpenJarvis(lambda: llm)
        lines = []
        with mock.patch.object(LLMConfig, "OPENROUTER_API_KEY", "sk-or"):
            res = oj.run(["digest", "--text-only"], on_line=lines.append)
        self.assertTrue(res.ok)
        self.assertEqual(lines[0], "line one")
        self.assertIn(f"config={self.home / 'aven-shared.toml'}", lines)
        self.assertIn("key=sk-or", lines)
        self.assertFalse(oj.busy)

    def test_ask_returns_the_answer_text(self):
        self.install_cli()
        res = openjarvis.OpenJarvis().ask("batteries?", agent="deep_research")
        self.assertTrue(res.ok)
        self.assertEqual(res.output, "Batteries got better.")

    def test_never_starts_always_on_agents(self):
        self.install_cli()
        res = openjarvis.OpenJarvis().run(["ask", "--agent", "monitor_operative", "watch my inbox"])
        self.assertFalse(res.ok)
        self.assertIn("always-on", res.output)

    def test_one_run_at_a_time_and_cancel(self):
        self.install_cli("#!/bin/sh\nsleep 5\n")
        oj = openjarvis.OpenJarvis()
        import threading
        t = threading.Thread(target=oj.run, args=(["bench"],))
        t.start()
        for _ in range(50):
            if oj._proc is not None:
                break
            time.sleep(0.02)
        self.assertIn("still working", oj.run(["doctor"]).output)
        self.assertTrue(oj.cancel())
        t.join(5)
        self.assertFalse(oj.busy)

    def test_answer_text_and_split(self):
        self.assertEqual(openjarvis.answer_text('noise\n{"response": "Hi"}'), "Hi")
        self.assertEqual(openjarvis.answer_text("plain text"), "plain text")
        self.assertEqual(openjarvis.split_command('jarvis ask "hello there"'), ["ask", "hello there"])
        self.assertEqual(openjarvis.clean_output("\x1b[32mok\x1b[0m"), "ok")


class SkillTests(OjHome):
    def test_openjarvis_skills_load_only_when_switched_on(self):
        folder = self.home / "skills/hermes/arxiv"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: arxiv\ndescription: Find papers on arXiv.\n---\n1. Search arxiv.\n")
        config.save_settings({"openjarvis_enabled": False})
        self.assertNotIn("arxiv", agent_skills.load())
        config.save_settings({"openjarvis_enabled": True})
        self.addCleanup(lambda: config.save_settings({"openjarvis_enabled": False}))
        skill = agent_skills.load()["arxiv"]
        self.assertEqual(skill.source, "openjarvis")
        self.assertEqual(len(openjarvis.skill_dirs()), 1)


class IntentAndDispatchTests(OjHome):
    def setUp(self):
        super().setUp()
        saved = engine.Config.OPENJARVIS_ENABLED
        self.addCleanup(lambda: setattr(engine.Config, "OPENJARVIS_ENABLED", saved))
        self.parser = engine.IntentParser.__new__(engine.IntentParser)
        self.parser._llm = None
        self.said = []
        voice = types.SimpleNamespace(speak=lambda text, force=False: self.said.append(text) or True,
                                      speak_sync=lambda text: True, chime=lambda: None, route_to_confirmation=lambda e: None)
        gui = types.SimpleNamespace(log_message=lambda *a, **k: None, set_status=lambda *a, **k: None)
        self.cp = engine.CommandProcessor(engine.ContactManager(os.path.join(tempfile.mkdtemp(), "c.json")),
                                          None, voice, gui, engine.MessageContext(), None, self.parser)

    def test_heavy_tasks_route_only_when_switched_on(self):
        engine.Config.OPENJARVIS_ENABLED = False
        self.assertNotEqual(self.parser.rule_parse("deep research on batteries").action, "openjarvis")
        self.assertEqual(self.parser.rule_parse("hey aven ask jarvis to plan my week").action, "openjarvis")
        engine.Config.OPENJARVIS_ENABLED = True
        intent = self.parser.rule_parse("deep research on batteries")
        self.assertEqual((intent.action, intent.sub_action, intent.query), ("openjarvis", "deep_research", "batteries"))

    def test_switched_off_or_missing_is_said_plainly(self):
        engine.Config.OPENJARVIS_ENABLED = False
        self.cp.process("ask jarvis to plan my week")
        self.assertIn("switched off", self.said[-1])
        engine.Config.OPENJARVIS_ENABLED = True
        self.cp.process("ask jarvis to plan my week")
        self.assertIn("isn't installed", self.said[-1])

    def test_runs_in_the_background_and_speaks_the_answer(self):
        engine.Config.OPENJARVIS_ENABLED = True
        self.install_cli()
        self.cp.process("deep research on batteries")
        self.assertIn("I'll tell you when it's done", self.said[0])
        for _ in range(100):
            if len(self.said) > 1:
                break
            time.sleep(0.05)
        self.assertEqual(self.said[-1], "Batteries got better.")

    def test_code_jobs_ask_first(self):
        engine.Config.OPENJARVIS_ENABLED = True
        self.install_cli()
        asked = []
        self.cp._ask_confirm = lambda q, retries=2: asked.append(q) or False
        self.cp.process("write and run a script that counts my files")
        self.assertTrue(asked)
        self.assertEqual(self.said[-1], "Okay, I won't run it.")

    def test_long_answers_are_shortened_for_speech(self):
        report = "# Report\n" + " ".join(f"Finding number {i} is important." for i in range(60))
        with mock.patch.object(engine, "get_llm", None):
            spoken = engine.CommandProcessor._speakable_summary(report)
        self.assertLess(len(spoken), 500)
        self.assertNotIn("#", spoken)
        self.assertTrue(spoken.endswith("The full answer is in Aven's panel."))


class GoogleBriefingTests(OjHome):
    def test_not_connected_says_nothing(self):
        self.assertEqual(google_briefing.spoken_summary(), "")

    def test_reads_todays_events_and_priority_mail(self):
        connectors = self.home / "connectors"
        connectors.mkdir()
        (connectors / "google.json").write_text(json.dumps({"access_token": "t"}))

        def fake_get(url, params, path):
            if "/events" in url:
                return {"items": [{"summary": "Standup", "start": {"dateTime": "2026-12-14T10:00:00+05:30"}},
                                  {"summary": "Gym", "start": {"date": "2026-12-14"}},
                                  {"summary": "Gone", "status": "cancelled", "start": {}}]}
            if url.endswith("/messages"):
                self.assertEqual(params["q"], google_briefing.PRIORITY_QUERY)
                return {"messages": [{"id": "a"}]}
            self.assertEqual(params["format"], "metadata")      # headers only, never bodies
            return {"payload": {"headers": [{"name": "From", "value": '"Priya S" <p@x.com>'},
                                            {"name": "Subject", "value": "Contract"}]}}
        with mock.patch.object(google_briefing, "_get", fake_get):
            text = google_briefing.spoken_summary()
        self.assertIn("2 events left today: Standup at", text)
        self.assertIn("Gym all day", text)
        self.assertIn("1 priority email: from Priya S about Contract", text)

    def test_refreshes_an_expired_token_once(self):
        connectors = self.home / "connectors"
        connectors.mkdir()
        token = connectors / "gcalendar.json"
        token.write_text(json.dumps({"access_token": "old", "refresh_token": "r", "client_id": "c", "client_secret": "s"}))
        import urllib.error
        calls = []

        class Resp:
            def __init__(self, body): self.body = body
            def read(self): return json.dumps(self.body).encode()
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def urlopen(req, timeout=None):
            calls.append(req.full_url)
            if req.full_url == google_briefing.TOKEN_URL:
                return Resp({"access_token": "new"})
            if req.get_header("Authorization") == "Bearer old":
                raise urllib.error.HTTPError(req.full_url, 401, "expired", {}, None)
            return Resp({"items": []})
        with mock.patch("urllib.request.urlopen", urlopen):
            self.assertEqual(google_briefing.todays_events(), [])
        self.assertEqual(json.loads(token.read_text())["access_token"], "new")
        self.assertEqual(oct(token.stat().st_mode & 0o777), "0o600")
        self.assertEqual(sum(1 for c in calls if c == google_briefing.TOKEN_URL), 1)


class BridgeTests(OjHome):
    def api(self):
        ui = bridge.AvenUI()
        return bridge.Api(ui, start_engine=lambda: None, open_settings=lambda p: None, hide_popover=lambda: None)

    def test_switch_is_saved_and_applied(self):
        saved = engine.Config.OPENJARVIS_ENABLED
        self.addCleanup(lambda: setattr(engine.Config, "OPENJARVIS_ENABLED", saved))
        api = self.api()
        self.assertTrue(api.save_settings({"openjarvis_enabled": 1})["openjarvis_enabled"])
        self.assertTrue(engine.Config.OPENJARVIS_ENABLED)
        status = api.openjarvis_status()
        self.assertTrue(status["enabled"])
        self.assertFalse(status["installed"])
        api.save_settings({"openjarvis_enabled": False})
        self.assertNotIn("reminders_speak", bridge.Api.REMINDER_SWITCHES)

    def test_chat_and_sign_in_open_terminal(self):
        self.install_cli()
        api = self.api()
        ran = []
        with mock.patch("subprocess.run", lambda args, **k: ran.append(args)):
            r = api.openjarvis_run("jarvis connect gdrive")
        self.assertTrue(r["terminal"])
        self.assertIn("connect gdrive", ran[0][-1])

    def test_commands_stream_to_the_page(self):
        self.install_cli()
        api = self.api()
        events = []
        api._ui.emit = lambda kind, **payload: events.append(payload)
        self.assertTrue(api.openjarvis_run("doctor")["started"])
        for _ in range(100):
            if any(e.get("done") for e in events):
                break
            time.sleep(0.05)
        self.assertEqual(events[0]["line"], "line one")
        self.assertTrue(events[-1]["done"] and events[-1]["ok"])


if __name__ == "__main__":
    unittest.main()
