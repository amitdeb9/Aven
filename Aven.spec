# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build for Aven.app (onedir, windowed). Build one architecture per run:
#   AVEN_ARCH=arm64 pyinstaller --noconfirm Aven.spec     (or x86_64)
# scripts/build_app.sh wraps this together with signing and the .dmg.

import importlib.util
import os
import platform
import shutil
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(SPECPATH)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from src.config import APP_NAME, BUNDLE_ID, VERSION  # noqa: E402
from runtime_id import runtime_id  # noqa: E402

RUNTIME_ID = runtime_id()
# Read by launcher.py to decide whether a small code update fits this app
STAMPS = os.path.join(ROOT, "build", "stamps")
os.makedirs(STAMPS, exist_ok=True)
for name, value in (("runtime_id", RUNTIME_ID), ("bundled_version", VERSION)):
    with open(os.path.join(STAMPS, name), "w") as f:
        f.write(value + "\n")

ARCH = os.environ.get("AVEN_ARCH") or ("arm64" if platform.machine() == "arm64" else "x86_64")
LLAMA_DIR = os.path.join(ROOT, "bin", ARCH)
if not os.path.exists(os.path.join(LLAMA_DIR, "llama-server")):
    raise SystemExit(f"bin/{ARCH}/llama-server missing - run scripts/fetch_llama_server.sh {ARCH}")

datas = [
    ("src/ui/web", "src/ui/web"),
    ("src/local_ai/catalog.json", "src/local_ai"),
    ("assets/VOICE_COMMANDS.md", "assets"),
    ("assets/menubarTemplate.png", "assets"),
    (os.path.join(STAMPS, "runtime_id"), "."),
    (os.path.join(STAMPS, "bundled_version"), "."),
]
datas += collect_data_files("faster_whisper")       # Silero VAD model
# SpeechRecognition data, minus its bundled flac-* encoders: the macOS one is built
# against a 10.6 SDK and fails notarization. A current flac goes in bin/tools instead.
# Its pocketsphinx-data (38 MB, an offline recognizer Aven doesn't use) stays out too.
datas += [d for d in collect_data_files("speech_recognition")
          if "flac-" not in os.path.basename(d[0]) and "pocketsphinx-data" not in d[0]]
datas += collect_data_files("edge_tts")
datas += collect_data_files("webview")               # pywebview JS bridge

# llama-server and its dylibs stay together; it finds them via @loader_path
binaries = [(os.path.join(LLAMA_DIR, f), f"bin/{ARCH}") for f in os.listdir(LLAMA_DIR)
            if f == "llama-server" or f.endswith(".dylib")]
datas += [(os.path.join(LLAMA_DIR, "LICENSE"), f"bin/{ARCH}")]

FLAC = shutil.which("flac")  # brew install flac (PyInstaller bundles its dylibs too)
if FLAC:
    binaries.append((FLAC, "bin/tools"))
else:
    print("WARNING: flac not found (brew install flac) - Google speech-to-text will be unavailable")

hiddenimports = (
    collect_submodules("src")
    + collect_submodules("webview.platforms.cocoa")
    + ["edge_tts", "speech_recognition", "pyaudio", "AVFoundation", "Quartz", "WebKit", "objc", "AppKit", "Foundation", "Speech"]
)

# Code updates run new Aven code on this app's Python. PyInstaller only packs the standard
# library modules it sees imported today, so pack all of it: tomorrow's code may import more.
_STDLIB_SKIP = {"tkinter", "turtle", "turtledemo", "idlelib", "lib2to3", "ensurepip", "venv", "test",
                "pydoc_data", "antigravity", "this", "distutils", "msilib", "nt", "winreg", "winsound",
                "msvcrt", "ossaudiodev", "spwd", "nis", "crypt"}
for _name in sorted(sys.stdlib_module_names):
    if _name.startswith("_") or _name in _STDLIB_SKIP:
        continue
    try:
        _spec = importlib.util.find_spec(_name)
    except Exception:
        _spec = None
    if _spec is None:
        continue
    if _spec.submodule_search_locations:
        hiddenimports += collect_submodules(_name, filter=lambda n: ".test" not in n and ".idle" not in n)
    else:
        hiddenimports.append(_name)

excludes = ["tkinter", "torch", "resemblyzer", "matplotlib", "scipy", "pandas", "IPython",
            "google.generativeai", "pytest", "rumps"]

a = Analysis(
    ["launcher.py"],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
# The contrib hook re-adds SpeechRecognition's old flac-* binaries; drop them again
a.datas = [d for d in a.datas if not os.path.basename(d[0]).startswith("flac-") and "pocketsphinx-data" not in d[0]]
a.binaries = [b for b in a.binaries if not os.path.basename(b[0]).startswith("flac-")]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    strip=False,
    upx=False,
    console=False,
    target_arch=ARCH,
    # Only a Developer ID is given to PyInstaller (hardened runtime + timestamps); a self-signed
    # certificate signs the finished app in scripts/sign_and_notarize.sh instead
    codesign_identity=(os.environ.get("APPLE_SIGN_IDENTITY") or "").startswith("Developer ID")
    and os.environ["APPLE_SIGN_IDENTITY"] or None,
    entitlements_file=os.path.join(ROOT, "entitlements.plist"),
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=APP_NAME)

app = BUNDLE(
    coll,
    name=f"{APP_NAME}.app",
    icon="assets/aven.icns",
    bundle_identifier=BUNDLE_ID,
    version=VERSION,
    info_plist={
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSUIElement": True,                 # menu bar app, no Dock icon
        "LSMinimumSystemVersion": "13.0",
        "AvenRuntime": RUNTIME_ID,           # scripts/install.sh: does a small code update fit this app?
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription":
            "Aven needs microphone access to listen for voice commands and enroll your voice.",
        "NSSpeechRecognitionUsageDescription":
            "Aven uses Apple Speech (when you choose it) to understand your voice commands in Indian English.",
        "NSAppleEventsUsageDescription":
            "Aven needs automation access to control macOS apps on your behalf.",
        "NSHumanReadableCopyright": "© amitdeb9",
    },
)
