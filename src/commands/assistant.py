"""Commands about Aven itself: its AI brain, agent workspace, skills, heartbeat and memory files."""

import re
import subprocess
from datetime import datetime

from src import config as app_config
from src.commands.registry import NUM, Context, command, to_number

CAT = "Agent, Skills & Memory"


def _llm():
    try:
        from src.core.llm_provider import get_llm
        return get_llm()
    except Exception:
        return None


@command("agent.brain", CAT, "Ask which AI brain Aven is using",
         [r"(?:which|what) (?:ai )?(?:brain|model|llm|ai)(?: are you| do you)?(?: using| use| running(?: on)?| on)?", r"(?:is|are) (?:your|the) (?:ai )?brain (?:connected|working|online|ready)",
          r"(?:do you have|is there) an? (?:ai )?brain", r"(?:agent|brain|ai) status", r"are you (?:smart|in basic mode|connected to (?:an )?ai)"],
         ["which brain are you using", "agent status"])
def _brain(ctx: Context, m: "re.Match") -> str:
    llm = _llm()
    if llm is None or not getattr(llm, "is_available", False):
        return ("I'm in basic mode: my built-in commands work, but I have no AI brain for open questions or multi-step tasks. "
                "Add a free key or download an offline brain in Settings, under AI Brain.")
    name = str(llm.active_provider).replace("custom:", "").replace("aven_local", "the offline brain")
    return f"My brain is {name}, running {llm.chat_model}. The agent is ready for multi-step tasks."


@command("agent.skills", CAT, "List the agent's skills",
         [r"(?:list|show|what are|tell me)(?: me)?(?: all)?(?: your| my| the)? skills", r"what skills (?:do you have|are there|can you use)", r"your skills"],
         ["what skills do you have"])
def _skills(ctx: Context, m: "re.Match") -> str:
    from src.agent import skills
    found = skills.load()
    if not found:
        return "I have no skills installed."
    names = ", ".join(name.replace("-", " ") for name in found)
    return f"I have {len(found)} skills: {names}. Add your own as a folder with a SKILL dot M D file in my skills folder."


def _open(path) -> bool:
    return subprocess.run(["open", str(path)], capture_output=True, timeout=5).returncode == 0


@command("agent.open_file", CAT, "Open one of the agent's files to read or edit it",
         [r"(?:open|show|edit)(?: me)?(?: my| your| the)? (?:agent )?(?P<what>memory|soul|personality|persona|heartbeat|user|about me|profile notes)(?: file| notes| list| checklist)?",
          r"(?:open|show|edit)(?: my| your| the)? (?P<what>routines)(?: file)?"],
         ["open your memory file", "edit the heartbeat checklist"])
def _open_file(ctx: Context, m: "re.Match") -> str:
    from src.agent import workspace
    what = m.group("what")
    if what == "routines":
        from src.commands import routines
        routines.load()
        target = app_config.user_data_path("routines.json")
    else:
        name = {"memory": "MEMORY.md", "soul": "SOUL.md", "personality": "SOUL.md", "persona": "SOUL.md",
                "heartbeat": "HEARTBEAT.md"}.get(what, "USER.md")
        target = workspace.ensure() / name
    subprocess.run(["open", "-t", str(target)], capture_output=True, timeout=5)
    return f"Opening my {what} file. Changes apply as soon as you save."


@command("agent.open_workspace", CAT, "Open the agent's workspace or skills folder in Finder",
         [r"(?:open|show)(?: me)?(?: my| your| the)? (?:agent )?(?P<what>workspace|skills folder|skill folder|memory folder|logs? folder|data folder)"],
         ["open your workspace", "open the skills folder"])
def _open_workspace(ctx: Context, m: "re.Match") -> str:
    from src.agent import workspace
    base = workspace.ensure()
    what = m.group("what")
    target = base / "skills" if "skill" in what else base / "memory" if "memory" in what else \
        app_config.logs_dir() if "log" in what else app_config.app_support_dir() if "data" in what else base
    return f"Opening the {what}." if _open(target) else "I couldn't open that folder."


@command("agent.today", CAT, "Recall what you asked Aven today",
         [r"what (?:did|have) (?:i|we) (?:ask(?:ed)?(?: you)?|do|done|talk(?:ed)? about)(?: so far)? today", r"(?:show|read)(?: me)? (?:todays|today s|my) (?:log|history|activity)",
          r"what (?:was|is) (?:my|the) last (?:question|request|thing i asked)"],
         ["what did i ask you today"])
def _today(ctx: Context, m: "re.Match") -> str:
    from src.agent import workspace
    path = workspace.root() / "memory" / f"{datetime.now():%Y-%m-%d}.md"
    try:
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("- ")]
    except OSError:
        lines = []
    if not lines:
        return "Nothing in today's log yet. I log the requests my AI brain handles."
    asks = [re.sub(r"\*\*", "", re.search(r"\*\*You:\*\* (.*?) →", line).group(1)) for line in lines if "**You:**" in line and "→" in line]
    if "last" in m.group(0):
        return f"Your last request was: {asks[-1]}." if asks else "I couldn't find your last request."
    return f"Today you asked me {len(asks)} things. Most recently: {'; '.join(asks[-3:])}."


@command("agent.heartbeat_on", CAT, "Turn the agent's periodic heartbeat on or off",
         [r"(?:turn|switch) (?P<state>on|off)(?: the| your)? heart ?beat", r"(?P<state>enable|disable|start|stop)(?: the| your)? heart ?beat", r"heart ?beat (?P<state>on|off)"],
         ["turn on heartbeat", "disable the heartbeat"])
def _heartbeat_toggle(ctx: Context, m: "re.Match") -> str:
    on = m.group("state") in ("on", "enable", "start")
    app_config.save_settings({"heartbeat_enabled": on})
    if not on:
        return "Heartbeat is off."
    from src.agent import workspace
    minutes = app_config.load_settings().get("heartbeat_minutes", 30)
    tail = "" if workspace.heartbeat_checks() else " Your checklist is empty, so say open the heartbeat file to add checks."
    llm = _llm()
    brain = "" if llm is not None and getattr(llm, "is_available", False) else " It needs an AI brain, which isn't set up yet."
    return f"Heartbeat is on, every {minutes} minutes.{tail}{brain}"


@command("agent.heartbeat_every", CAT, "Change how often the heartbeat runs",
         [rf"(?:set|change|make)(?: the| your)? heart ?beat (?:to |interval to |run )?(?:every )?(?P<n>{NUM}(?: {NUM})?) (?P<unit>minutes?|mins?|hours?|hrs?)",
          rf"heart ?beat every (?P<n>{NUM}(?: {NUM})?) (?P<unit>minutes?|mins?|hours?|hrs?)"],
         ["set heartbeat to every 15 minutes"])
def _heartbeat_every(ctx: Context, m: "re.Match") -> str:
    minutes = int(to_number(m.group("n")) * (60 if m.group("unit").startswith("h") else 1))
    minutes = max(5, min(minutes, 24 * 60))
    app_config.save_settings({"heartbeat_minutes": minutes, "heartbeat_enabled": True})
    return f"Heartbeat is on, every {minutes} minutes."


@command("agent.heartbeat_now", CAT, "Run a heartbeat check right now",
         [r"(?:run|do|trigger)(?: an?| the| your)? heart ?beat(?: now| check)?", r"heart ?beat (?:now|check)", r"check in(?: now)?", r"anything i should know"],
         ["run a heartbeat now"])
def _heartbeat_now(ctx: Context, m: "re.Match") -> str:
    heartbeat = getattr(ctx.services, "heartbeat", None)
    if heartbeat is None or not heartbeat.agent.available:
        return "The heartbeat needs an AI brain. Add one in Settings, under AI Brain."
    from src.agent import workspace
    if not workspace.heartbeat_checks():
        return "Your heartbeat checklist is empty. Say open the heartbeat file to add checks."
    said = _silent_beat(heartbeat)
    return said or "All quiet. Nothing needs your attention."


def _silent_beat(heartbeat) -> str:
    speak, collected = heartbeat.speak, []
    heartbeat.speak = collected.append
    try:
        heartbeat.beat()
    finally:
        heartbeat.speak = speak
    return " ".join(collected)
