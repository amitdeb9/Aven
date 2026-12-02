"""Launch at Login via a per-user LaunchAgent plist.

The agent only runs at the next login (RunAtLoad); enabling it never starts a
second copy of Aven right now.
"""

import os
import plistlib
import sys
from pathlib import Path
from typing import List, Optional

from src.config import BUNDLE_ID, bundle_root, is_frozen

# Development entry point; Milestone 3 switches this to src.main
DEV_ENTRY_MODULE = "src.core.assistant_engine"


def launch_agents_dir() -> Path:
    return Path.home() / "Library" / "LaunchAgents"


def plist_path(directory: Optional[Path] = None) -> Path:
    return (directory or launch_agents_dir()) / f"{BUNDLE_ID}.plist"


def _app_bundle() -> Optional[Path]:
    """Path to Aven.app when running from a packaged build."""
    for parent in Path(sys.executable).resolve().parents:
        if parent.suffix == ".app":
            return parent
    return None


def program_arguments() -> List[str]:
    app = _app_bundle() if is_frozen() else None
    if app:
        return ["/usr/bin/open", "-a", str(app)]
    return [sys.executable, "-m", DEV_ENTRY_MODULE]


def is_enabled(directory: Optional[Path] = None) -> bool:
    return plist_path(directory).exists()


def enable(directory: Optional[Path] = None) -> Path:
    path = plist_path(directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    plist = {
        "Label": BUNDLE_ID,
        "ProgramArguments": program_arguments(),
        "RunAtLoad": True,
        "KeepAlive": False,
        "ProcessType": "Interactive",
    }
    if not is_frozen():
        plist["WorkingDirectory"] = str(bundle_root())
    tmp = path.with_suffix(".plist.tmp")
    with open(tmp, "wb") as f:
        plistlib.dump(plist, f)
    os.replace(tmp, path)
    return path


def disable(directory: Optional[Path] = None) -> None:
    try:
        plist_path(directory).unlink()
    except FileNotFoundError:
        pass


def set_enabled(enabled: bool, directory: Optional[Path] = None) -> bool:
    if enabled:
        enable(directory)
    else:
        disable(directory)
    return is_enabled(directory)
