# Aven

A voice assistant for macOS. Say **“Hey Aven”** (or press **⌥ Space**) and it opens apps,
sets reminders, controls your Mac, searches the web and answers questions — with cloud AI,
a private offline AI that runs on your Mac, or both.

## Install

Download the `.dmg` for your Mac from Releases:

- **Aven-AppleSilicon-arm64.dmg** — M1, M2, M3, M4 Macs
- **Aven-Intel-x86_64.dmg** — Intel Macs

Open it, drag **Aven** to **Applications**, and launch it. The first launch walks you through
permissions, choosing an AI brain, and a quick microphone test. Requires macOS 13 or later.

## Run from source

```bash
brew install portaudio flac
uv venv -p 3.12 .venv            # or: python3.12 -m venv .venv
CFLAGS="-I$(brew --prefix)/include" LDFLAGS="-L$(brew --prefix)/lib" \
  uv pip install -p .venv/bin/python -r requirements.txt
scripts/fetch_llama_server.sh    # offline brain engine (optional)
.venv/bin/python -m src.main
```

API keys typed into Settings are stored in `~/Library/Application Support/Aven/secrets.json`.
When running from source, keys in a project `.env` are imported there once (see `.env.example`).

## Build the app

```bash
.venv/bin/python -m pip install pyinstaller
scripts/build_app.sh             # → dist/Aven.app and dist/Aven-AppleSilicon-arm64.dmg
```

Without signing credentials the app is ad-hoc signed: it runs on the Mac that built it, but
other Macs show a Gatekeeper warning. To sign and notarize, set:

| Variable | Value |
|---|---|
| `APPLE_SIGN_IDENTITY` | `Developer ID Application: Your Name (TEAMID)` |
| `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD` | Apple ID, team, app-specific password |

`.github/workflows/build-macos.yml` builds both installers on GitHub Actions when you push a
`v*` tag (or run it manually). Add the variables above as repository secrets, plus
`MACOS_CERT_P12` (base64 of your exported certificate) and `MACOS_CERT_PASSWORD`.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests/unit -t .   # unit tests
.venv/bin/python tests/checks/check_intent_accuracy.py     # spoken-command accuracy (≥ 95%)
```

## Layout

| Path | What |
|---|---|
| `src/main.py` | App entry: window, menu bar icon, ⌥ Space |
| `src/core/` | Assistant engine, LLM providers and routing, voice enrollment |
| `src/agents/`, `src/automation/` | Mac control agents and the reminder scheduler |
| `src/local_ai/` | Hardware detection, model catalog, downloader, llama-server manager |
| `src/macos/` | Permissions, global shortcut, launch at login, menu bar icon |
| `src/ui/` | Python ↔ JS bridge and the web UI |
| `assets/` | Icons and `VOICE_COMMANDS.md` |
| `tests/unit`, `tests/checks` | Unit tests and self-check scripts |
