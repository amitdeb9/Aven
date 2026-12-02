"""Check GitHub Releases for a newer Aven and install it in place.

Flow: latest release -> pick the .dmg for this Mac's chip -> download (SHA256
checked against GitHub's digest) -> mount -> copy Aven.app to a staging folder ->
a small helper script waits for Aven to quit, swaps the app and relaunches it.
"""

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from src import config as app_config
from src.local_ai.hardware import cpu_arch

log = logging.getLogger(f"{app_config.LOGGER_NAME}.updater")

API_URL = f"https://api.github.com/repos/{app_config.GITHUB_REPO}/releases/latest"
DMG_NAMES = {"arm64": "Aven-AppleSilicon-arm64.dmg", "x86_64": "Aven-Intel-x86_64.dmg"}

ProgressCallback = Callable[[Dict[str, Any]], None]


class UpdateError(Exception):
    pass


def parse_version(text: str) -> Tuple[int, ...]:
    """'v0.10.2' -> (0, 10, 2); anything unparsable sorts lowest."""
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


def _get_json(url: str) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": f"{app_config.APP_NAME}/{app_config.VERSION}"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def check(arch: Optional[str] = None) -> Dict[str, Any]:
    """Compare this build with the latest GitHub release."""
    arch = arch or cpu_arch()
    try:
        release = _get_json(API_URL)
    except Exception as e:
        raise UpdateError("Couldn't reach GitHub. Check your internet connection and try again.") from e
    latest = release.get("tag_name") or ""
    asset = next((a for a in release.get("assets", []) if a.get("name") == DMG_NAMES.get(arch)), None)
    newer = parse_version(latest) > parse_version(app_config.VERSION)
    return {
        "current": app_config.VERSION,
        "latest": latest.lstrip("v"),
        "available": bool(newer and asset),
        "newer_without_download": bool(newer and not asset),
        "notes": (release.get("body") or "")[:4000],
        "page": release.get("html_url"),
        "asset": {"url": asset["browser_download_url"], "size": asset.get("size", 0),
                  "sha256": (asset.get("digest") or "").removeprefix("sha256:")} if asset else None,
        "can_install": app_config.is_frozen(),
    }


def current_app_path() -> Optional[Path]:
    for parent in Path(sys.executable).resolve().parents:
        if parent.suffix == ".app":
            return parent
    return None


def install_target() -> Path:
    """Where the new Aven.app goes: replace this copy, unless it runs from a
    read-only/translocated place (e.g. straight from the .dmg)."""
    here = current_app_path()
    if here and "AppTranslocation" not in str(here) and not str(here).startswith("/Volumes/") \
            and os.access(here.parent, os.W_OK):
        return here
    return Path("/Applications/Aven.app")


def download(asset: Dict[str, Any], on_progress: Optional[ProgressCallback] = None) -> Path:
    dest = Path(tempfile.mkdtemp(prefix="aven-update-")) / "Aven.dmg"
    req = urllib.request.Request(asset["url"], headers={"User-Agent": f"{app_config.APP_NAME}/{app_config.VERSION}"})
    sha = hashlib.sha256()
    total = int(asset.get("size") or 0)
    done, last = 0, 0.0
    with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as f:
        total = total or int(resp.headers.get("Content-Length") or 0)
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
            sha.update(chunk)
            done += len(chunk)
            if on_progress and time.monotonic() - last > 0.3:
                last = time.monotonic()
                on_progress({"state": "downloading", "percent": round(100 * done / total, 1) if total else 0})
    if asset.get("sha256") and sha.hexdigest() != asset["sha256"]:
        dest.unlink(missing_ok=True)
        raise UpdateError("The update download was damaged. Please try again.")
    return dest


def stage(dmg: Path) -> Path:
    """Copy Aven.app out of the disk image into a staging folder."""
    mount = Path(tempfile.mkdtemp(prefix="aven-mount-"))
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mount), str(dmg)],
                   check=True, capture_output=True, timeout=120)
    try:
        src = mount / "Aven.app"
        if not src.exists():
            raise UpdateError("The update doesn't contain Aven.app.")
        staged = dmg.parent / "Aven.app"
        subprocess.run(["ditto", str(src), str(staged)], check=True, capture_output=True, timeout=300)
        return staged
    finally:
        subprocess.run(["hdiutil", "detach", str(mount), "-quiet", "-force"], capture_output=True, timeout=60)


def launch_swap_and_relaunch(staged: Path, target: Path) -> None:
    """Start a detached helper that replaces Aven.app once this process exits."""
    script = staged.parent / "apply_update.sh"
    script.write_text(f"""#!/bin/bash
while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.3; done
rm -rf "{target}.old"
[ -e "{target}" ] && mv "{target}" "{target}.old"
if ditto "{staged}" "{target}"; then
  rm -rf "{target}.old"
  xattr -dr com.apple.quarantine "{target}" 2>/dev/null
  open "{target}"
else
  rm -rf "{target}"; mv "{target}.old" "{target}"; open "{target}"
fi
""")
    script.chmod(0o755)
    subprocess.Popen(["/bin/bash", str(script)], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


def install(info: Dict[str, Any], on_progress: Optional[ProgressCallback] = None) -> Path:
    """Download + stage the update and arm the swap. The caller must then quit Aven."""
    if not app_config.is_frozen():
        raise UpdateError("You're running Aven from source — update with git pull instead.")
    if not info.get("asset"):
        raise UpdateError("No installer for this Mac in the latest release yet.")
    dmg = download(info["asset"], on_progress)
    if on_progress:
        on_progress({"state": "installing", "percent": 100})
    staged = stage(dmg)
    target = install_target()
    launch_swap_and_relaunch(staged, target)
    log.info("Update %s staged; will replace %s and relaunch", info.get("latest"), target)
    shutil.rmtree(dmg, ignore_errors=True) if dmg.is_dir() else dmg.unlink(missing_ok=True)
    return target
