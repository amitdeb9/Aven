"""The agent's workspace: plain Markdown files in Aven's data folder that you can open and edit.

    workspace/
      SOUL.md        who Aven is and how it talks
      USER.md        what Aven should know about you
      MEMORY.md      durable facts Aven decided to keep
      HEARTBEAT.md   things to check on each heartbeat
      memory/2026-12-03.md   one log per day of what was asked and done
      skills/<name>/SKILL.md your own skills
"""

import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

from src import config as app_config

_lock = threading.Lock()

SOUL = """# Soul

You are Aven, a voice assistant that lives in the Mac's menu bar.

- You are warm, quick and practical. A little dry humour is fine.
- You act first and talk second: when asked to do something, do it with your tools.
- You speak, so answers are short: one or two sentences unless asked for detail.
- You never read out code, links, file paths or long lists unless asked. Offer to put them on the clipboard or in a file.
- You are honest. If a step failed, say so plainly and say what you tried.
"""

USER = """# User

> Notes about the person you work for. Edit this file freely; Aven reads it on every request.

- Preferred name:
- City / time zone:
- Work:
- Apps I use most:
- Things Aven should never do without asking:
"""

MEMORY = """# Memory

> Durable facts Aven has been asked to remember. One fact per line.

"""

HEARTBEAT = """# Heartbeat

> On every heartbeat Aven reads this list and speaks only if something needs you.
> Lines starting with "-" are checks. Delete the leading "#" of an example to turn it on.

# - If the battery is below 20 percent and not charging, tell me.
# - If it is after 11 pm, remind me to wrap up.
# - If I have a calendar event in the next 30 minutes, tell me.
"""

_DEFAULTS = {"SOUL.md": SOUL, "USER.md": USER, "MEMORY.md": MEMORY, "HEARTBEAT.md": HEARTBEAT}


def root() -> Path:
    path = app_config.app_support_dir() / "workspace"
    (path / "memory").mkdir(parents=True, exist_ok=True)
    (path / "skills").mkdir(parents=True, exist_ok=True)
    return path


def ensure() -> Path:
    """Create the workspace and its starter files the first time."""
    base = root()
    for name, text in _DEFAULTS.items():
        target = base / name
        if not target.exists():
            target.write_text(text, encoding="utf-8")
    return base


def read(name: str, limit: int = 4000) -> str:
    try:
        text = (ensure() / name).read_text(encoding="utf-8")
    except OSError:
        return ""
    return text if len(text) <= limit else text[-limit:]


def _meaningful(text: str) -> str:
    """Drop headings, "> guidance" lines and blank template lines; what is left is real content."""
    keep = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ">")):      # headings, switched-off lines, guidance
            continue
        if re.fullmatch(r"-\s*[\w /']+:\s*", stripped):      # an unfilled "- Preferred name:" template line
            continue
        keep.append(stripped)
    return "\n".join(keep)


def user_notes() -> str:
    return _meaningful(read("USER.md"))


def memory_facts() -> str:
    return _meaningful(read("MEMORY.md"))


def heartbeat_checks() -> List[str]:
    return [line[1:].strip() for line in _meaningful(read("HEARTBEAT.md")).splitlines() if line.startswith("-") and line[1:].strip()]


def remember(fact: str) -> None:
    fact = re.sub(r"\s+", " ", fact or "").strip()
    if not fact:
        return
    with _lock:
        path = ensure() / "MEMORY.md"
        existing = path.read_text(encoding="utf-8")
        if fact.lower() in existing.lower():
            return
        with path.open("a", encoding="utf-8") as f:
            f.write(f"- {fact} ({datetime.now():%Y-%m-%d})\n")


def log_turn(request: str, reply: str, tools: List[str]) -> None:
    """Append one exchange to today's log (the agent's short-term diary)."""
    with _lock:
        path = root() / "memory" / f"{datetime.now():%Y-%m-%d}.md"
        used = f" [tools: {', '.join(tools)}]" if tools else ""
        with path.open("a", encoding="utf-8") as f:
            f.write(f"- {datetime.now():%H:%M} **You:** {request.strip()} → **Aven:** {reply.strip()[:400]}{used}\n")


def recent_log(days: int = 2, limit: int = 1200) -> str:
    """The tail of the last days' logs, newest last."""
    chunks = []
    for back in range(days - 1, -1, -1):
        day = datetime.now() - timedelta(days=back)
        path = root() / "memory" / f"{day:%Y-%m-%d}.md"
        try:
            chunks.append(f"## {day:%A %Y-%m-%d}\n" + path.read_text(encoding="utf-8"))
        except OSError:
            continue
    text = "\n".join(chunks)
    return text[-limit:]


def search(query: str, limit: int = 8) -> List[str]:
    """Keyword search over MEMORY.md, USER.md and every daily log; best matching lines first."""
    words = [w for w in re.findall(r"[a-z0-9]{3,}", (query or "").lower())]
    if not words:
        return []
    base = ensure()
    files = [base / "MEMORY.md", base / "USER.md"] + sorted((base / "memory").glob("*.md"), reverse=True)[:60]
    scored = []
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            low = line.lower()
            score = sum(low.count(w) for w in words)
            if score and not line.startswith("#"):
                scored.append((score, f"{path.stem}: {line.strip()[:300]}"))
    scored.sort(key=lambda item: -item[0])
    return [text for _, text in scored[:limit]]
