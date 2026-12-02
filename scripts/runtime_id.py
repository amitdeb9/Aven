#!/usr/bin/env python3
"""Print the runtime id: a fingerprint of everything in Aven.app except Aven's own code.

Two builds with the same id have the same libraries, so the newer one's code (src/)
can run inside the older one's app. A release whose id differs from the installed app
needs the full download. The id changes when any of the files below changes.
"""

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_FILES = (
    "requirements.txt",                # libraries
    "Aven.spec",                       # what gets packed into the app
    "launcher.py",                     # the app's entry point
    "entitlements.plist",
    "scripts/fetch_llama_server.sh",   # offline brain engine version
)


def runtime_id(root: Path = ROOT) -> str:
    digest = hashlib.sha256()
    for name in RUNTIME_FILES:
        digest.update(name.encode() + b"\0" + (root / name).read_bytes() + b"\0")
    return digest.hexdigest()[:12]


if __name__ == "__main__":
    sys.stdout.write(runtime_id() + "\n")
