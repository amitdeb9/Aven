"""Aven.app starts here.

Most updates only change Aven's own code (src/, about 1 MB), not the 140 MB of
libraries around it. So a small "code update" is unpacked into
~/Library/Application Support/Aven/updates/<version>/ and this launcher runs it in
place of the code built into the app. The app bundle itself is not touched: updates
take seconds, and macOS keeps the permissions it ties to the bundle's signature.

A code update is used only when
  * it was made for exactly this app's libraries (same runtime id),
  * it is newer than the built-in code, and
  * it has not failed to start twice in a row (then it is thrown away).

Keep this file small and stable: changing it changes the runtime id, and that
turns the next update into a full download.
"""

import json
import multiprocessing
import os
import shutil
import sys
from pathlib import Path
from typing import Optional, Tuple

MAX_FAILED_STARTS = 2


def updates_dir() -> Path:
    home = os.environ.get("AVEN_HOME")
    base = Path(home) if home else Path.home() / "Library" / "Application Support" / "Aven"
    return base / "updates"


def parse_version(text: str) -> Tuple[int, ...]:
    out = []
    for part in (text or "").strip().lstrip("v").split(".")[:3]:
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out) or (0,)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def find_code_update(bundle: Path, updates: Optional[Path] = None) -> Optional[Path]:
    """Folder of the code update to run, or None to run the built-in code."""
    updates = updates or updates_dir()
    try:
        current = json.loads((updates / "current.json").read_text(encoding="utf-8"))
        folder = updates / str(current["dir"])
        version, runtime = str(current["version"]), str(current["runtime"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if folder.parent != updates or not (folder / "src" / "main.py").is_file() or not (folder / ".complete").exists():
        return None
    if not runtime or runtime != _read(bundle / "runtime_id"):
        return None  # made for other libraries (the app itself was replaced since)
    if parse_version(version) <= parse_version(_read(bundle / "bundled_version")):
        return None  # the app already contains this version or a newer one
    return folder


def discard_code_update(updates: Optional[Path] = None) -> None:
    updates = updates or updates_dir()
    shutil.rmtree(updates, ignore_errors=True)


def _count_start(updates: Path) -> int:
    """Remember that a start was attempted; src.main clears this once the app is up."""
    counter = updates / "starting"
    attempts = int(_read(counter) or 0) + 1
    try:
        counter.write_text(str(attempts), encoding="utf-8")
    except OSError:
        pass
    return attempts


def main() -> None:
    multiprocessing.freeze_support()  # helper processes re-run this executable and end here
    bundle = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    code = find_code_update(bundle) if getattr(sys, "frozen", False) else None
    if code is not None and _count_start(code.parent) > MAX_FAILED_STARTS:
        discard_code_update(code.parent)
        code = None
    if code is not None:
        sys.path.insert(0, str(code))
        os.environ["AVEN_CODE_DIR"] = str(code)
        try:
            from src.main import main as run
        except Exception:
            # A broken update must never keep Aven from starting: drop it, start clean
            discard_code_update(code.parent)
            os.environ.pop("AVEN_CODE_DIR", None)
            os.execv(sys.executable, [sys.executable] + sys.argv[1:])
    else:
        os.environ.pop("AVEN_CODE_DIR", None)
        from src.main import main as run
    run()


if __name__ == "__main__":
    main()
