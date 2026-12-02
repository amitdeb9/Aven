"""Check GitHub Releases for a newer Aven and install it in place.

Two kinds of update:

* Code update (seconds): most releases only change Aven's own code. The release
  carries Aven-code-<runtime id>.zip (about 1 MB); when the id matches this app's
  libraries it is unpacked into Application Support and launcher.py runs it from
  there. Aven.app is not replaced, so macOS keeps its permissions.
* Full update: latest release -> the .dmg for this Mac's chip -> download (SHA256
  checked against GitHub's digest) -> mount -> copy Aven.app to a staging folder ->
  a small helper script waits for Aven to quit, swaps the app and relaunches it.
"""

import ast
import importlib.util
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
import zipfile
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
    runtime = app_config.runtime_id()
    code = next((a for a in release.get("assets", []) if runtime and a.get("name") == f"Aven-code-{runtime}.zip"), None)
    return {
        "current": app_config.VERSION,
        "latest": latest.lstrip("v"),
        "available": bool(newer and (asset or code)),
        "newer_without_download": bool(newer and not asset and not code),
        # Small update: only Aven's code changed, the libraries in this app still fit
        "code_asset": {"url": code["browser_download_url"], "size": code.get("size", 0),
                       "sha256": (code.get("digest") or "").removeprefix("sha256:")} if code else None,
        "size_mb": round((code or asset or {}).get("size", 0) / 1e6, 1),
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


def download(asset: Dict[str, Any], on_progress: Optional[ProgressCallback] = None,
             name: str = "Aven.dmg") -> Path:
    dest = Path(tempfile.mkdtemp(prefix="aven-update-")) / name
    req = urllib.request.Request(asset["url"], headers={"User-Agent": f"{app_config.APP_NAME}/{app_config.VERSION}"})
    sha = hashlib.sha256()
    total = int(asset.get("size") or 0)
    done, last = 0, 0.0
    with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as f:
        total = total or int(resp.headers.get("Content-Length") or 0)
        while True:
            chunk = resp.read1(256 * 1024)  # what has arrived: progress keeps moving on slow Wi-Fi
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


# ── Code update ────────────────────────────────────────────

def _missing_imports(code_dir: Path) -> list:
    """Modules the new code imports that this app doesn't contain (then it needs the full update)."""
    missing = set()
    for path in (code_dir / "src").rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as e:
            raise UpdateError(f"The update is damaged ({path.name}: {e.msg}).") from e
        # Only module-level imports: ones inside try/except or functions are optional by design
        for node in tree.body:
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for name in names:
                top = name.split(".")[0]
                if top in ("src", "__future__") or top in missing:
                    continue
                try:
                    found = importlib.util.find_spec(top) is not None
                except Exception:
                    found = False
                if not found:
                    missing.add(top)
    return sorted(missing)


def install_code(info: Dict[str, Any], on_progress: Optional[ProgressCallback] = None,
                 updates: Optional[Path] = None) -> Path:
    """Download and unpack a code update; it takes effect the next time Aven starts."""
    asset, version, runtime = info["code_asset"], info["latest"], app_config.runtime_id()
    updates = updates or app_config.updates_dir()
    archive = download(asset, on_progress, name="Aven-code.zip")
    if on_progress:
        on_progress({"state": "installing", "percent": 100})
    final, tmp = updates / version, updates / f"{version}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp.mkdir(parents=True)
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                if member.startswith(("/", "\\")) or ".." in Path(member).parts:
                    raise UpdateError("The update contains an unsafe file path.")
            z.extractall(tmp)
        if (tmp / "runtime_id").read_text().strip() != runtime or (tmp / "version").read_text().strip() != version:
            raise UpdateError("The update doesn't match this copy of Aven.")
        if not (tmp / "src" / "main.py").is_file():
            raise UpdateError("The update is incomplete.")
        missing = _missing_imports(tmp)
        if missing:
            raise UpdateError(f"The update needs parts this app doesn't have ({', '.join(missing)}).")
        shutil.rmtree(final, ignore_errors=True)
        tmp.rename(final)
        (final / ".complete").write_text("ok\n")
        pointer = updates / "current.json.tmp"
        pointer.write_text(json.dumps({"version": version, "runtime": runtime, "dir": version}))
        os.replace(pointer, updates / "current.json")
        (updates / "starting").unlink(missing_ok=True)
    except (OSError, zipfile.BadZipFile) as e:
        shutil.rmtree(tmp, ignore_errors=True)
        raise UpdateError("Couldn't unpack the update.") from e
    except UpdateError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(archive.parent, ignore_errors=True)
    for old in updates.iterdir():  # earlier code updates are no longer needed
        if old.is_dir() and old != final:
            shutil.rmtree(old, ignore_errors=True)
    log.info("Code update %s ready in %s", version, final)
    return final


def relaunch_after_exit(target: Path) -> None:
    """Start a detached helper that reopens Aven once this process has exited."""
    subprocess.Popen(
        ["/bin/bash", "-c", f'while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.2; done; open "{target}"'],
        start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


# ── Full update ────────────────────────────────────────────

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
    if info.get("code_asset"):
        try:
            install_code(info, on_progress)
            relaunch_after_exit(current_app_path() or install_target())
            return install_target()
        except Exception as e:
            # Anything wrong with the small update: fall back to the full one
            log.warning("Code update not possible (%s) — downloading the full update", e)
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
