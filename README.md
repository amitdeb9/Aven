<div align="center">

<img src="assets/aven.png" width="120" alt="Aven icon">

# Aven

**A voice assistant for your Mac — private, fast, and beginner-friendly.**

Say **“Hey Aven”** or press <kbd>⌥ Option</kbd> + <kbd>Space</kbd>, then ask it to open apps, set reminders,
control your Mac, search the web, or just answer a question.

[![Download](https://img.shields.io/github/v/release/amitdeb9/Aven?label=download&color=00b8c4)](https://github.com/amitdeb9/Aven/releases/latest)
[![Build](https://img.shields.io/github/actions/workflow/status/amitdeb9/Aven/build-macos.yml?label=build)](https://github.com/amitdeb9/Aven/actions/workflows/build-macos.yml)
![macOS 13+](https://img.shields.io/badge/macOS-13%2B-000?logo=apple)
![Apple Silicon & Intel](https://img.shields.io/badge/Apple%20Silicon%20%26%20Intel-supported-444)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

<img src="docs/images/hero.png" alt="Aven: command panel, onboarding, AI brain settings and command list">

</div>

---

## ✨ Features

| | |
|---|---|
| 🎙️ **Hands-free** | Always listening for “Hey Aven” with neural voice detection — or press ⌥ Space. |
| 🖥️ **Full Mac control** | Open and quit apps, manage windows, volume, brightness, dark mode, screenshots, files and shell commands. |
| 📚 **590+ commands, no AI needed** | Wi-Fi and Bluetooth, System Settings panes, keyboard shortcuts, calendar, mail, music, world clock, date maths, unit and currency conversion, clipboard tools, 90 web sites and 40 site searches — all instant and offline-first. |
| 🔗 **Chains & routines** | “Open Safari and then take a screenshot.” Save your own with “create a routine called study time that does …”, schedule anything with “every day at 9 am …”. |
| 🤖 **An agent, not just a chatbot** | With an AI brain, Aven plans multi-step tasks and carries them out with tools: its own commands, the shell, files, the web, your screen, memory and skills. |
| ⏰ **Reminders that understand you** | “Remind me in 10 minutes to stretch”, “tell me to call mom at 9 pm”. |
| 🧠 **Your choice of AI brain** | Cloud (Gemini, OpenRouter, Grok) with automatic fallback, a private offline model, or both. |
| 🔒 **Offline & private** | One-click download of a local model matched to your Mac’s memory. Nothing leaves your Mac. |
| 🪶 **Light on memory** | The offline brain loads only when needed and unloads after 5 idle minutes — smooth even on 8 GB Macs. |
| 🌗 **Beautiful & simple** | A menu bar panel with a living orb, a proper Settings window with a sidebar, three-step setup, no jargon. |
| 🧾 **Built-in logs** | See exactly what Aven heard and did in **Settings → Logs** — copy them into a bug report in one click. |

## 📥 Download

**Quickest — one Terminal command.** Downloads only the newest version for your Mac's chip:

```bash
# Install
curl -fsSL https://raw.githubusercontent.com/amitdeb9/Aven/main/scripts/install.sh | bash

# Update to the latest version (does nothing if you're already up to date)
curl -fsSL https://raw.githubusercontent.com/amitdeb9/Aven/main/scripts/install.sh | bash -s update
```

This installs Aven into `/Applications` and opens it for you — no `.dmg` to open by hand. Then just follow
steps 2 and 3 below.

**Updates take seconds.** Most releases only change Aven's own code, so the update is a download of
under 1 MB instead of the whole app — from the Terminal command above or **Settings → About → Check for
updates**. Because the app itself isn't replaced, macOS also keeps the permissions you gave it. The full
installer (about 85 MB) is only needed when Aven's built-in libraries change.

The installers are also published to [GitHub Packages](https://github.com/amitdeb9/Aven/pkgs/container/aven)
(`oras pull ghcr.io/amitdeb9/aven:latest`).

Or get the installer yourself from **[Releases](https://github.com/amitdeb9/Aven/releases/latest)**:

| Your Mac | Download |
|---|---|
| Apple Silicon — M1, M2, M3, M4+ | `Aven-AppleSilicon-arm64.dmg` |
| Intel | `Aven-Intel-x86_64.dmg` |

Not sure? Apple menu  → **About This Mac** → look for “Chip: Apple M…” (Apple Silicon) or “Processor: Intel”.

1. Open the `.dmg` and drag **Aven** into **Applications**.
2. Launch Aven — it lives in the **menu bar** (top-right of your screen). Click the ✦ icon to open
   Aven's panel; click ⚙️ in the panel for the full **Settings** window. Right-click the icon for a quick menu.
3. Follow the three setup steps: allow access → choose a brain → say hello.

> [!NOTE]
> Until the app is notarized with an Apple Developer ID, macOS may say it “can’t be opened”.
> Right-click **Aven** in Applications → **Open** → **Open** once, and it runs normally after that.

## 🧠 AI brains

Aven reads your Mac’s memory and recommends the right offline brain. You never need to know model formats.

| Your Mac’s memory | Brain | Download | Good for |
|---|---|---|---|
| 8 GB | **Light & Fast** — Qwen 3.5 2B / Phi-4 Mini | 1.3–2.5 GB | Quick commands with zero lag |
| 16 GB | **Balanced** — Qwen 3.5 9B / Gemma 4 12B | 5.7–7.1 GB | Daily tasks, writing, smart commands |
| 24–32 GB | **Pro** — Gemma 4 26B / Qwen 3.6 35B (MoE, Q4) | 17–22 GB | Deep reasoning, multi-step workflows |
| 64 GB+ | **Ultra** — Llama 3.3 70B / Qwen 3.6 35B (MoE, high-precision Q8) | 37–43 GB | Maximum intelligence, fully offline |

Choose how Aven thinks in **Settings → AI Brain**:

- **Cloud only** — fastest setup, just paste a free API key
- **Offline only** — 100% private, works without internet
- **Offline first** — local brain for everyday commands, cloud for the rest
- **Cloud first** — cloud normally, switches to the local brain when Wi-Fi drops

### Already use Ollama or LM Studio?

**Settings → AI Brain → Local AI apps** finds Ollama and LM Studio running on your Mac and lists the
models you already have. Pick one and click **Use** — nothing is downloaded twice, and it counts as an
offline brain (it works in **Offline only** mode). Ollama on another computer on your Wi-Fi works too:
type its address under **On another computer**.

### Use your offline brain on other devices

Click **Details** on a downloaded brain to see everything about it — size, quantization, context window,
file location, checksum and whether it's loaded. Switch on **Use on other devices** and Aven shows a server
URL, an API key and the model name: paste them into any OpenAI-compatible app (Open WebUI, Chatbox,
Continue, …) on a phone or computer on the same Wi-Fi.

```bash
curl http://<your-mac-ip>:8080/v1/chat/completions \
  -H "Authorization: Bearer <api-key>" -H "Content-Type: application/json" \
  -d '{"model":"qwen3.5-2b","messages":[{"role":"user","content":"Hello"}]}'
```

## 🎙️ Voice engines

Pick how Aven turns your voice into text in **Settings → General → Voice engine**. It switches instantly.

| Engine | Works | Speed | Notes |
|---|---|---|---|
| **Whisper Base** (default) | 🔒 Offline | ~0.4 s | Private, good accuracy — 140 MB one-time download |
| **Whisper Tiny** | 🔒 Offline | ~0.2 s | Fastest, less accurate — 75 MB |
| **Whisper Small** | 🔒 Offline | ~1–3 s | Most accurate offline — 480 MB |
| **Google** | 🌐 Online | ~1 s | Best with accents and names; uses Whisper Base when there's no internet |

## 🗣️ Try saying

```text
Hey Aven, open Safari
Hey Aven, remind me in 20 minutes to drink water
Hey Aven, turn on dark mode
Hey Aven, search YouTube for lo-fi music
Hey Aven, take a screenshot
Hey Aven, what's on my screen?
```

A few more, none of which need an AI brain:

```text
Hey Aven, set volume to 40                     Hey Aven, turn off wifi
Hey Aven, what's on my calendar today?         Hey Aven, how many days until Friday?
Hey Aven, what time is it in Tokyo?            Hey Aven, convert 5 gallons to liters
Hey Aven, will it rain tomorrow?               Hey Aven, translate good morning to Spanish
Hey Aven, make the clipboard uppercase         Hey Aven, generate a password
Hey Aven, open Safari and then take a screenshot
Hey Aven, start meeting mode                   Hey Aven, every day at 9 am tell me the weather
Hey Aven, stop                                 (cuts off whatever Aven is saying or doing)
```

The full list is in **Settings → Commands** and in [`assets/VOICE_COMMANDS.md`](assets/VOICE_COMMANDS.md).
The Commands page also has a box to **type** any command instead of saying it — handy for trying things out.

## 🤖 The agent

Anything Aven's built-in commands don't cover goes to its agent, which works the way
[OpenClaw](https://github.com/openclaw/openclaw) does: the AI brain reads your request, picks a tool, looks at
the result, and repeats until the job is done — then tells you in a sentence.

```text
Hey Aven, find the three biggest files in my Downloads and tell me their names
Hey Aven, research the best budget mechanical keyboards and save notes to my Desktop
Hey Aven, clean up my downloads            (asks before moving anything)
Hey Aven, what does this error mean?       (looks at your screen)
Hey Aven, commit my changes in the aven project
```

| Piece | What it is |
|---|---|
| **Tools** | Aven's 590+ commands, shell, files, web lookup and page reading, screen reading, clicking and typing, clipboard, memory, scheduling, messages. Risky shell commands, deletes, overwrites and messages always ask you first. |
| **Skills** | Step-by-step playbooks in `SKILL.md` files. Nine are built in (daily briefing, research, tidy downloads, git helper, draft message, explain screen, focus session, end of day, system check-up). Add your own: “Hey Aven, open the skills folder”. |
| **Memory** | Plain Markdown you can read and edit: `SOUL.md` (personality), `USER.md` (about you), `MEMORY.md` (facts it saved), and a log per day. “Hey Aven, open your memory file”. |
| **Heartbeat** | Optional check-in every 30 minutes that follows your `HEARTBEAT.md` list and speaks only when something needs you. Off by default: “Hey Aven, turn on heartbeat”. |
| **Scheduled tasks** | “Every day at 9 am brief me on my day” runs the request at that time and reads you the result. |

The agent needs an AI brain (cloud key or offline model — see below). Bigger models plan better: the 2 GB
offline brain handles simple tool use; multi-step work is more reliable with a cloud model or a 9B+ local one.
Without a search key the agent looks things up on Wikipedia, DuckDuckGo instant answers and Google News;
for a full web search put a `BRAVE_SEARCH_API_KEY` or `TAVILY_API_KEY` in `secrets.json` (Aven's data folder).

## 🩺 If Aven doesn't respond

| What you see | Why | Fix |
|---|---|---|
| Nothing happens when you say “Hey Aven…” | **Listen for “Hey Aven”** is off | Settings → General → switch it on, or press <kbd>⌥</kbd> <kbd>Space</kbd> before speaking |
| The panel says **Allow Microphone / Mac Control →** | macOS is blocking Aven — installing a new copy of the app can reset this | Click the link; Aven clears the old entry and macOS asks again |
| Commands work but questions get a stock answer | No AI brain yet (“Basic mode”) — built-in commands and Wikipedia answers still work | Settings → AI Brain → paste a free API key or download an offline brain |
| “I need the Mac Control permission” | Keyboard shortcuts, typing and locking need Accessibility | Settings → General → allow **Mac Control** |
| Calendar / Mail / Reminders commands fail the first time | macOS asks once per app before Aven may talk to it | Click **OK** on the macOS prompt, then say it again |
| Replies come late | Slow internet: the online voice takes too long | Nothing to do — after 5 s Aven answers with the Mac's own voice |

**Settings → Logs** shows what Aven heard and why it ignored something.

## 🔐 Privacy

- API keys are stored only on your Mac (`~/Library/Application Support/Aven/secrets.json`, readable only by you).
- In **Offline only** mode, speech, questions and answers never leave your Mac.
- The offline brain listens on `127.0.0.1` only — unless you switch on **Use on other devices**; then it's
  reachable on your local network and every request needs your secret API key.
- Diagnostic logs are **off** by default.
- Lookup commands contact a public service only when you use them, and send only the thing you asked about:
  weather (wttr.in), Wikipedia, dictionary (dictionaryapi.dev, Datamuse), translation (MyMemory), exchange rates
  (open.er-api.com), crypto prices (CoinGecko), Hacker News, Google News, DuckDuckGo instant answers.
  Everything else in the command library runs on your Mac.
- The agent's memory, skills and daily logs are plain files in `~/Library/Application Support/Aven/workspace/`.
  Delete them whenever you like.

## 🏗️ How it works

```mermaid
flowchart LR
    Mic["🎙️ Microphone<br/>VAD + wake word"] --> STT["Speech-to-text<br/>Whisper (offline) / Google (online)"]
    Hotkey["⌥ Space"] --> STT
    STT --> Intent["Intent parser<br/>rules + AI"]
    Intent --> Router{"AI router"}
    Router -->|cloud| Cloud["Gemini · OpenRouter · Grok"]
    Router -->|offline| Local["llama-server<br/>lazy load · auto-unload"]
    Intent --> Agents["Mac agents<br/>AppleScript · shell · files · web"]
    Agents --> TTS["🔊 Edge neural voice"]
    Cloud --> TTS
    Local --> TTS
    TTS --> Orb["✨ Living Orb UI"]
```

The window, menu bar icon and shortcut run on the main thread; listening, thinking, actions and speech
each run on background threads, so the interface never freezes.

## 🛠️ Development

```bash
brew install portaudio flac
uv venv -p 3.12 .venv
CFLAGS="-I$(brew --prefix)/include" LDFLAGS="-L$(brew --prefix)/lib" \
  uv pip install -p .venv/bin/python -r requirements.txt
scripts/fetch_llama_server.sh        # offline brain engine (optional)
.venv/bin/python -m src.main
```

When running from source, API keys in a project `.env` are imported once (see [`.env.example`](.env.example)).

### Tests

```bash
.venv/bin/python -m unittest discover -s tests/unit -t .   # unit tests
.venv/bin/python tests/checks/check_intent_accuracy.py     # spoken-command accuracy (must stay ≥ 95%)
```

### Build the app

```bash
.venv/bin/python -m pip install pyinstaller
scripts/build_app.sh                 # → dist/Aven.app + dist/Aven-AppleSilicon-arm64.dmg + dist/Aven-code-<id>.zip
```

`Aven-code-<id>.zip` is the small update. `<id>` (from [`scripts/runtime_id.py`](scripts/runtime_id.py)) is a
fingerprint of `requirements.txt`, `Aven.spec`, `launcher.py`, `entitlements.plist` and the llama-server
version: an installed app takes the small update only when its id matches. Change one of those files and
the next release is a full download for everyone.

Pushing a `v*` tag runs [`build-macos.yml`](.github/workflows/build-macos.yml), which builds both
installers and attaches them to the GitHub release. To sign and notarize, add these repository secrets:

| Secret | Value |
|---|---|
| `APPLE_SIGN_IDENTITY` | `Developer ID Application: Your Name (TEAMID)` |
| `MACOS_CERT_P12`, `MACOS_CERT_PASSWORD` | Base64 of the exported certificate, and its password |
| `APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD` | Apple ID, team ID, app-specific password |

No Developer ID? Run `scripts/make_signing_cert.sh` once. It creates a free self-signed certificate and
saves it as the same secrets, so every release has one fixed signature and **macOS keeps Aven's
permissions across updates** (ad-hoc builds lose them each time).

### Project layout

| Path | What |
|---|---|
| [`launcher.py`](launcher.py) | What Aven.app starts: runs a downloaded code update if one fits, else the built-in code |
| [`src/main.py`](src/main.py) | The app: window, menu bar icon, ⌥ Space |
| [`src/core/`](src/core) | Assistant engine, LLM providers and routing, voice enrollment |
| [`src/agents/`](src/agents), [`src/automation/`](src/automation) | Mac control agents and the reminder scheduler |
| [`src/local_ai/`](src/local_ai) | Hardware detection, model catalog, downloader, llama-server manager |
| [`src/macos/`](src/macos) | Permissions, global shortcut, launch at login, menu bar icon |
| [`src/ui/`](src/ui) | Python ↔ JavaScript bridge and the web interface |
| [`tests/unit`](tests/unit), [`tests/checks`](tests/checks) | Unit tests and self-check scripts |

## 🗺️ Roadmap

- [ ] Developer ID signing and notarization
- [ ] Progress indicator while the speech model downloads on first launch
- [ ] Voice lock (speaker enrollment) in the packaged app
- [ ] Custom wake word and shortcut from Settings

## 📄 License

Aven is released under the [MIT License](LICENSE). Bundled components keep their own licenses
(llama.cpp: MIT).

## 🙏 Built with

[llama.cpp](https://github.com/ggml-org/llama.cpp) ·
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) ·
[edge-tts](https://github.com/rany2/edge-tts) ·
[pywebview](https://github.com/r0x0r/pywebview) ·
[PyObjC](https://github.com/ronaldoussoren/pyobjc) ·
[PyInstaller](https://github.com/pyinstaller/pyinstaller)
