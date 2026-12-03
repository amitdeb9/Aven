"""Aven's built-in command library: instant voice commands that need no AI brain.

Every command is one `Command` in the registry (see registry.py). The same registry
feeds the voice parser, the agent's `run_command` tool, the Commands page in Settings
and the tests, so a command that is listed is a command that works.
"""

from src.commands.registry import REGISTRY, Command, Context, match, normalize, split_steps  # noqa: F401


def load_all() -> None:
    """Import every command module once so they register themselves."""
    # Order matters only where phrases overlap: specific modules first, small talk last.
    from src.commands import system, keys, apps, media, routines  # noqa: F401
    from src.commands import knowledge, timekeeping, utility, clipboard_tools  # noqa: F401
    from src.commands import assistant, schedule  # noqa: F401
    from src.commands import web, fun  # noqa: F401


load_all()
