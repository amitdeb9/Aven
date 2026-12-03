#!/usr/bin/env python3
"""Rewrite the generated half of assets/VOICE_COMMANDS.md from the command library.

    python3 scripts/gen_command_docs.py          # update the file
    python3 scripts/gen_command_docs.py --check  # exit 1 if the file is out of date (for CI)

Everything above the marker line is hand-written; everything below it comes from src/commands,
so the guide can't list a command that doesn't exist.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("AVEN_HOME", tempfile.mkdtemp())

from src.commands import registry  # noqa: E402

MARKER = "<!-- command-library -->"
GUIDE = ROOT / "assets" / "VOICE_COMMANDS.md"
# Table-driven families are listed as one row each instead of one row per site / pane
FAMILIES = {
    "site.": ("open <site>", "Opens the site: {names}"),
    "search.": ("search <site> for <anything>", "Searches inside: {names}"),
    "settings.": ("open <pane> settings", "Opens a System Settings pane: {names}"),
    "new.": ("new <thing>", "Creates it in your browser: {names}"),
    "folders.": None,          # few enough to list one by one
}
NEEDS = {"accessibility": " *(needs Mac Control)*", "automation": " *(needs App Automation)*", "internet": " *(online)*"}


def _name(cmd) -> str:
    return cmd.id.split(".", 1)[1].replace("_", " ")


def render() -> str:
    by_category = {}
    for cmd in registry.REGISTRY:
        by_category.setdefault(cmd.category, []).append(cmd)
    out = [MARKER, "",
           f"# 📚 Command library ({len(registry.REGISTRY)} commands)", "",
           "Generated from `src/commands` by `scripts/gen_command_docs.py`. Each row shows example phrases; "
           "most commands accept many more wordings, and \"please\" / \"can you\" are fine.", ""]
    for category, commands in by_category.items():
        out += [f"## {category}", "", "| Voice Command | Action |", "| :--- | :--- |"]
        families = {}
        for cmd in commands:
            prefix = next((p for p, spec in FAMILIES.items() if spec and cmd.id.startswith(p)), None)
            if prefix:
                families.setdefault(prefix, []).append(cmd)
                continue
            phrases = " / ".join(f"`{e}`" for e in cmd.examples[:3])
            out.append(f"| {phrases} | {cmd.help}{NEEDS.get(cmd.needs, '')} |")
        for prefix, members in families.items():
            phrase, action = FAMILIES[prefix]
            sample = f"`{members[0].examples[0]}`"
            names = ", ".join(_name(c) for c in members)
            out.append(f"| `{phrase}` (e.g. {sample}) | {action.format(names=names)} |")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main() -> int:
    current = GUIDE.read_text(encoding="utf-8")
    head = current.split(MARKER)[0].rstrip() + "\n\n"
    updated = head + render()
    if "--check" in sys.argv:
        if updated != current:
            print("assets/VOICE_COMMANDS.md is out of date: run python3 scripts/gen_command_docs.py")
            return 1
        return 0
    GUIDE.write_text(updated, encoding="utf-8")
    print(f"Wrote {GUIDE.relative_to(ROOT)} ({len(registry.REGISTRY)} library commands)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
