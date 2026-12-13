"""Skills: folders with a SKILL.md that teach the agent a workflow (the AgentSkills / OpenClaw format).

    ---
    name: daily-briefing
    description: Morning briefing with weather, calendar, to-dos and news.
    triggers: [brief me on my day, start my day]
    ---
    1. Call run_command with "what is on my calendar today" …

Only each skill's name and description go into the prompt. The agent loads the body with the
`read_skill` tool when a request matches, so many skills cost almost nothing until they are used.
Skills in your workspace (workspace/skills/) override bundled ones with the same name.
With OpenJarvis switched on, skills it installed (`jarvis skill install hermes:arxiv`, same format)
are offered too, read from ~/.openjarvis/skills/ only when the agent looks.
"""

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from src import config as app_config
from src.agent import workspace
from src.agent.bundled_skills import BUNDLED

logger = logging.getLogger("aven")


@dataclass
class Skill:
    name: str
    description: str
    body: str
    triggers: List[str] = field(default_factory=list)
    source: str = "bundled"


def parse(text: str, fallback_name: str = "") -> Optional[Skill]:
    """Parse a SKILL.md (YAML-ish front matter + Markdown body). None when it has no description."""
    meta: Dict[str, object] = {}
    body = text
    hit = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, flags=re.DOTALL)
    if hit:
        body = hit.group(2)
        key = None
        for line in hit.group(1).splitlines():
            item = re.match(r"^\s*-\s+(.*)$", line)
            if item and key:
                meta.setdefault(key, [])
                if isinstance(meta[key], list):
                    meta[key].append(item.group(1).strip().strip("\"'"))
                continue
            pair = re.match(r"^([A-Za-z_][\w\-]*):\s*(.*)$", line)
            if not pair:
                continue
            key, value = pair.group(1).lower(), pair.group(2).strip()
            if value.startswith("[") and value.endswith("]"):
                meta[key] = [v.strip().strip("\"'") for v in value[1:-1].split(",") if v.strip()]
            elif value:
                meta[key] = value.strip("\"'")
            else:
                meta[key] = []
    name = str(meta.get("name") or fallback_name).strip().lower().replace(" ", "-")
    description = meta.get("description")
    if not name or not isinstance(description, str) or not description:
        return None
    triggers = meta.get("triggers") or []
    if isinstance(triggers, str):
        triggers = [triggers]
    return Skill(name, description, body.strip(), [t.lower() for t in triggers])


def _load_dir(folder: Path, source: str) -> Dict[str, Skill]:
    found: Dict[str, Skill] = {}
    if not folder.is_dir():
        return found
    for path in sorted(folder.glob("*/SKILL.md")):
        try:
            skill = parse(path.read_text(encoding="utf-8"), fallback_name=path.parent.name)
        except OSError:
            continue
        if skill is None:
            logger.warning("Skill ignored (needs name and description): %s", path)
            continue
        skill.source = source
        found[skill.name] = skill
    return found


def _bundled() -> Dict[str, Skill]:
    found: Dict[str, Skill] = {}
    for name, text in BUNDLED.items():
        skill = parse(text, fallback_name=name)
        if skill is not None:
            found[skill.name] = skill
    return found


README = """# Your skills

A skill teaches Aven's agent a workflow. Make a folder here with a SKILL.md inside:

    skills/water-plants/SKILL.md

    ---
    name: water-plants
    description: Remind me which plants need water today. Use for "plant check".
    triggers: [plant check, which plants need water]
    ---
    1. Call `read_file` on ~/Documents/plants.md.
    2. Say which plants are due today in one sentence.

- `description` is what the agent reads to decide when to use the skill, so say what it does and when.
- `triggers` are optional phrases that select the skill straight away.
- The steps can use any of Aven's tools: run_command, shell, read_file, write_file, web_search, fetch_url,
  look_at_screen, clipboard_read, clipboard_write, schedule_task, remember, ask_user and more.
- A skill named like a built-in one (for example daily-briefing) replaces it.

You can also just ask: "Hey Aven, save a skill for ...".
"""


def _openjarvis() -> Dict[str, Skill]:
    """Skills installed through OpenJarvis, when its integration is on."""
    if not app_config.load_settings().get("openjarvis_enabled"):
        return {}
    try:
        from src.agents import openjarvis
        return openjarvis.load_skills(parse)
    except Exception as e:
        logger.debug("OpenJarvis skills unavailable: %s", e)
        return {}


def load() -> Dict[str, Skill]:
    """Bundled skills, then OpenJarvis's, overridden by the user's own (read fresh, so edits apply at once)."""
    skills = _bundled()
    skills.update(_openjarvis())
    folder = workspace.root() / "skills"
    readme = folder / "README.md"
    if not readme.exists():
        try:
            readme.write_text(README, encoding="utf-8")
        except OSError:
            pass
    skills.update(_load_dir(folder, "yours"))
    return skills


def index() -> str:
    """One line per skill for the system prompt."""
    return "\n".join(f"- {s.name}: {s.description}" for s in load().values())


def get(name: str) -> Optional[Skill]:
    skills = load()
    key = (name or "").strip().lower().replace(" ", "-")
    if key in skills:
        return skills[key]
    compact = re.sub(r"[^a-z0-9]", "", key)
    return next((s for s in skills.values() if re.sub(r"[^a-z0-9]", "", s.name) == compact), None)


def match_trigger(text: str) -> Optional[Skill]:
    """The skill whose trigger phrase (or "use the <name> skill") appears in what was said."""
    low = re.sub(r"[^a-z0-9 ]", " ", (text or "").lower())
    low = re.sub(r"\s+", " ", low).strip()
    for skill in load().values():
        spoken = skill.name.replace("-", " ")
        if re.search(rf"\b(?:use|run|start|do)(?: the| my)? {re.escape(spoken)}(?: skill)?\b", low) or low == spoken:
            return skill
        if any(trigger and trigger in low for trigger in skill.triggers):
            return skill
    return None
