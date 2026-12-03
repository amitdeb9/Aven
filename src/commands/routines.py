"""Routines: named lists of commands you run with one phrase ("start work mode").

Stored in routines.json in Aven's data folder, so they can be made by voice or edited by hand:
    {"work mode": ["light mode", "set volume to 30", "read my to do list"]}
Every step is an ordinary Aven command, so anything Aven can do can go in a routine.
"""

import json
import re
import threading
from typing import Dict, List

from src import config as app_config
from src.commands import registry
from src.commands.registry import Context, command

CAT = "Routines & Chains"
_lock = threading.Lock()

DEFAULTS: Dict[str, List[str]] = {
    "work mode": ["light mode", "set volume to 30", "read my to do list", "what is on my calendar today"],
    "meeting mode": ["mute", "clean workspace", "keep my mac awake for 1 hour"],
    "movie mode": ["dark mode", "set volume to 70", "keep my mac awake for 3 hours"],
    "focus time": ["clean workspace", "set volume to 20", "pomodoro"],
    "presentation mode": ["clean workspace", "mute", "hide the dock", "keep my mac awake for 2 hours"],
    "break time": ["minimize all windows", "breathing exercise"],
    "bedtime": ["dark mode", "set volume to 15", "allow sleep", "what is on my calendar tomorrow"],
    "leaving": ["stop the music", "lock screen"],
    "end of day": ["read my to do list", "what is on my calendar tomorrow", "clean workspace"],
}


def _path():
    return app_config.user_data_path("routines.json")


def load() -> Dict[str, List[str]]:
    with _lock:
        try:
            data = json.loads(_path().read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k).lower(): [str(s) for s in v] for k, v in data.items() if isinstance(v, list)}
        except (OSError, ValueError):
            pass
    save(dict(DEFAULTS))
    return dict(DEFAULTS)


def save(routines: Dict[str, List[str]]) -> None:
    with _lock:
        _path().write_text(json.dumps(routines, indent=2, ensure_ascii=False), encoding="utf-8")


def _key(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"^(?:the |my )|(?: routine| mode)$", "", name.strip().lower())).strip()


def find(name: str) -> str:
    """The stored routine name that `name` refers to ("" when there is none)."""
    routines = load()
    wanted = name.strip().lower()
    if wanted in routines:
        return wanted
    short = _key(wanted)
    for stored in routines:
        if _key(stored) == short:
            return stored
    return ""


def run_steps(ctx: Context, steps: List[str]) -> List[str]:
    """Run each step as a normal command and collect what each one answered."""
    execute = getattr(ctx.services, "execute", None)
    results = []
    for step in steps:
        if execute:
            results.append(execute(step) or "")
        else:
            results.append(registry.run_text(step, ctx.services) or f"I don't know how to {step}.")
    return results


def _summary(results: List[str]) -> str:
    """Keep the answers that carry information; drop plain confirmations."""
    useful = [r for r in results if r and len(r) > 28 and not re.match(r"^(?:done|ok|opening|volume set|switched)", r.lower())]
    return " ".join(useful[:3])


@command("routine.run", CAT, "Run a routine by name",
         [r"(?:run|start|begin|activate|do|launch|trigger|enable|turn on|switch to|go into|enter)(?: the| my)? (?P<name>[\w ]+?)(?: routine| mode)?",
          r"(?:run|start|do)(?: the| my)? routine(?: called| named)? (?P<name>[\w ]+)", r"(?P<name>[\w ]+ (?:mode|routine|time))", r"(?:i am|im) (?P<name>leaving)",
          r"(?:time for|its) (?P<name>bed ?time|break time)"],
         ["start work mode", "movie mode", "run my bedtime routine"],
         when=lambda m: bool(find(m.group("name").replace("bed time", "bedtime"))))
def _run(ctx: Context, m: "re.Match") -> str:
    name = find(m.group("name").replace("bed time", "bedtime"))
    steps = load()[name]
    results = run_steps(ctx, steps)
    extra = _summary(results)
    return f"{name.capitalize()} is on. I ran {len(steps)} steps." + (f" {extra}" if extra else "")


@command("routine.list", CAT, "List your routines",
         [r"(?:list|show|what are|read|tell me)(?: me)?(?: all)?(?: my| the)? routines", r"what routines (?:do i have|are there|can i run)", r"my routines"],
         ["list my routines"])
def _list(ctx: Context, m: "re.Match") -> str:
    names = sorted(load())
    return f"You have {len(names)} routines: {', '.join(names)}. Say start, then a name." if names else "You have no routines yet."


@command("routine.describe", CAT, "Hear what a routine does",
         [r"what (?:does|is in|is)(?: the| my)? (?P<name>[\w ]+?)(?: routine| mode)? (?:do|does)", r"(?:describe|explain|show)(?: the| my)? (?P<name>[\w ]+?) (?:routine|mode)",
          r"what (?:steps are|is) in(?: the| my)? (?P<name>[\w ]+?)(?: routine| mode)?"],
         ["what does work mode do"], when=lambda m: bool(find(m.group("name"))))
def _describe(ctx: Context, m: "re.Match") -> str:
    name = find(m.group("name"))
    return f"{name.capitalize()} runs: {'; then '.join(load()[name])}."


_SEP = re.compile(r"\s*(?:,\s*(?:and\s+)?(?:then\s+)?|\s+and\s+then\s+|\s+then\s+|\s+after\s+that\s+|;\s*)")


@command("routine.create", CAT, "Create a routine by voice",
         [r"(?:create|make|add|save|new|set up)(?: an?| me an?)?(?: new)? routine(?: called| named)? (?P<name>[\w ]+?) (?:that does|that will|that|to|which|with(?: the)? steps?|:|does|is) (?P<steps>.+)",
          r"when i say (?P<name>[\w ]+?),? (?:you should |please )?(?P<steps>.+)", r"teach (?:yourself|you) (?P<name>[\w ]+?): (?P<steps>.+)"],
         ["create a routine called study time that does set volume to 10 then dark mode then pomodoro",
          "when i say gym time, play workout music then set a timer for 45 minutes"])
def _create(ctx: Context, m: "re.Match") -> str:
    name = re.sub(r"\s+", " ", m.group("name").strip().lower())
    raw = re.sub(r"^(?:will |you |should |please )+", "", m.group("steps").strip())
    steps = [s.strip(" .") for s in _SEP.split(raw) if s and s.strip(" .")]
    if not name or not steps:
        return "Tell me the routine's name and its steps, separated by the word then."
    if name in ("it", "that", "this", "go", "stop", "yes", "no"):
        return "Pick a more distinctive name for the routine."
    routines = load()
    routines[name] = steps
    save(routines)
    return f"Saved the routine {name} with {len(steps)} step{'s' if len(steps) != 1 else ''}. Say start {name} to run it."


@command("routine.add_step", CAT, "Add a step to a routine",
         [r"add (?:the step )?(?P<step>.+?) to(?: the| my)? (?P<name>[\w ]+?) (?:routine|mode)"],
         ["add open spotify to my work mode routine"], when=lambda m: bool(find(m.group("name"))))
def _add_step(ctx: Context, m: "re.Match") -> str:
    name = find(m.group("name"))
    routines = load()
    routines[name].append(m.group("step").strip())
    save(routines)
    return f"Added. {name.capitalize()} now has {len(routines[name])} steps."


@command("routine.delete", CAT, "Delete a routine",
         [r"(?:delete|remove|forget|erase)(?: the| my)? (?P<name>[\w ]+?) (?:routine|mode)", r"(?:delete|remove|forget|erase)(?: the| my)? routine(?: called| named)? (?P<name>[\w ]+)"],
         ["delete the movie mode routine"], when=lambda m: bool(find(m.group("name"))))
def _delete(ctx: Context, m: "re.Match") -> str:
    name = find(m.group("name"))
    routines = load()
    routines.pop(name, None)
    save(routines)
    return f"Deleted the routine {name}."


@command("routine.again", CAT, "Run your last command again",
         [r"(?:do|run|repeat) (?:that|it|the last (?:command|thing|one))(?: again| one more time)?", r"(?:same again|again please|one more time|do it again|redo that)",
          r"repeat (?:the )?(?:last|previous) command"],
         ["do that again"])
def _again(ctx: Context, m: "re.Match") -> str:
    last = ctx.state.get("last_command")
    execute = getattr(ctx.services, "execute", None)
    if not last or not execute:
        return "There's nothing to repeat yet."
    return execute(last) or "Done."
