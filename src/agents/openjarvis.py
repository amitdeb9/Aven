"""OpenJarvis on demand: heavy jobs go to the local `jarvis` CLI, Aven stays the fast front end.

Aven keeps its own instant loop (intent rules, Mac controls, reminders, the lazily-started
llama-server). Only when asked — "deep research …", "write and run a script …", "ask Jarvis
to …" — does it start one `jarvis ask` process, wait for the answer and speak a summary.
Nothing of OpenJarvis runs in the background: no daemon, no `monitor_operative`/`operative`
continuous agents, no second model in memory.

Shared brain (8 GB Macs): before each run Aven writes `~/.openjarvis/aven-shared.toml` — your own
OpenJarvis config with only the engine pointed at Aven's brain (its llama-server, a local AI app,
or your OpenRouter / Gemini key) — and runs the CLI with OPENJARVIS_CONFIG set to it, so models
are never loaded twice and your `~/.openjarvis/config.toml` is left untouched.
"""

import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import threading
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

logger = logging.getLogger("aven")

INSTALL_COMMAND = "curl -fsSL https://open-jarvis.github.io/OpenJarvis/install.sh | bash"
DOCS_URL = "https://open-jarvis.github.io/OpenJarvis/"
SHARED_CONFIG = "aven-shared.toml"

# On-demand agents Aven hands work to. The continuous ones (monitor_operative, operative) are
# never started by Aven: they keep a model and memory busy around the clock.
AGENT_RESEARCH = "deep_research"
AGENT_CODE = "native_openhands"
AGENT_GENERAL = "orchestrator"
CONTINUOUS_AGENTS = frozenset({"monitor_operative", "operative"})

ASK_TIMEOUT = 15 * 60       # deep research can take minutes
COMMAND_TIMEOUT = 30 * 60   # `jarvis bench …` / `skill sync` from the terminal panel
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")


def home() -> Path:
    """OpenJarvis's folder (the installer honours OPENJARVIS_HOME, default ~/.openjarvis)."""
    return Path(os.environ.get("OPENJARVIS_HOME") or Path.home() / ".openjarvis").expanduser()


def find_cli() -> Optional[str]:
    """The `jarvis` executable. Aven.app gets a bare PATH from macOS, so the installer's spots are checked too."""
    found = shutil.which("jarvis")
    if found:
        return found
    for candidate in (Path.home() / ".local/bin/jarvis", home() / ".venv/bin/jarvis",
                      Path("/opt/homebrew/bin/jarvis"), Path("/usr/local/bin/jarvis")):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def is_installed() -> bool:
    return find_cli() is not None


def clean_output(text: str) -> str:
    """Strip colours and spinner redraws from CLI output."""
    text = _ANSI.sub("", text or "").replace("\r\n", "\n")
    lines = [line.rsplit("\r", 1)[-1] for line in text.split("\n")]
    return "\n".join(lines).strip()


# ── Shared brain ──────────────────────────────────────────────

@dataclass
class Brain:
    """Where OpenJarvis should send its model calls: Aven's own brain."""
    engine: str                       # "llamacpp" (any OpenAI-compatible local server) or "cloud"
    model: str
    label: str
    host: str = ""                    # local engines: http://127.0.0.1:8080 (no /v1)
    env: Dict[str, str] = field(default_factory=dict)
    manager: Any = None               # Aven's LlamaServerManager: started on demand, kept alive per run


def _strip_v1(url: str) -> str:
    url = str(url).rstrip("/")
    return url[:-3] if url.endswith("/v1") else url


def shared_brain(llm: Any) -> Optional[Brain]:
    """Aven's first usable brain, in its routing order, as something OpenJarvis can call."""
    if llm is None:
        return None
    try:
        from src.core.llm_provider import LLMConfig
        from src.core.llm_router import LOCAL_PROVIDER
    except Exception:
        return None
    for cand in getattr(llm, "candidates", None) or []:
        name, model = cand.get("name", ""), cand.get("chat_model", "")
        if name == LOCAL_PROVIDER and getattr(llm, "manager", None) is not None:
            manager = llm.manager
            if getattr(manager, "share", False):
                continue                      # a shared server needs a key OpenJarvis doesn't send
            return Brain("llamacpp", model, f"Aven's offline brain ({model})", manager=manager)
        if cand.get("local"):
            base = getattr(cand.get("client"), "base_url", "")
            if base:
                return Brain("llamacpp", model, f"your local AI app ({model})", host=_strip_v1(base))
        if name == "openrouter" and LLMConfig.OPENROUTER_API_KEY:
            return Brain("cloud", f"openrouter/{model}", f"OpenRouter ({model})",
                         env={"OPENROUTER_API_KEY": LLMConfig.OPENROUTER_API_KEY})
        if name == "google" and LLMConfig.GEMINI_API_KEY:
            return Brain("cloud", model, f"Gemini ({model})", env={"GEMINI_API_KEY": LLMConfig.GEMINI_API_KEY})
    return None


def _toml_str(value: str) -> str:
    return json.dumps(value)        # a JSON string is a valid TOML basic string


def merge_toml(text: str, overrides: Dict[str, Dict[str, str]]) -> str:
    """`text` with the given keys of the given [tables] replaced (values are TOML literals).

    Line-based on purpose: everything else in your config — comments included — is kept as written.
    """
    out: List[str] = []
    written: Dict[str, set] = {t: set() for t in overrides}
    table = ""

    def flush(name: str):
        if name in overrides:
            for key, value in overrides[name].items():
                if key not in written[name]:
                    out.append(f"{key} = {value}")
                    written[name].add(key)

    for line in (text or "").splitlines():
        header = re.match(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$", line)
        if header:
            flush(table)
            table = header.group(1).strip()
            out.append(line)
            continue
        pair = re.match(r"^\s*([A-Za-z0-9_\-]+)\s*=", line)
        if pair and table in overrides and pair.group(1) in overrides[table]:
            key = pair.group(1)
            if key not in written[table]:
                out.append(f"{key} = {overrides[table][key]}")
                written[table].add(key)
            continue
        out.append(line)
    flush(table)
    for name, keys in overrides.items():
        if len(written[name]) < len(keys):
            out.append("")
            out.append(f"[{name}]")
            flush(name)
    return "\n".join(out).rstrip() + "\n"


def brain_overrides(brain: Brain, host: str) -> Dict[str, Dict[str, str]]:
    overrides = {
        "intelligence": {"default_model": _toml_str(brain.model), "preferred_engine": _toml_str(brain.engine)},
        "engine": {"default": _toml_str(brain.engine)},
    }
    if brain.engine == "llamacpp":
        overrides["engine.llamacpp"] = {"host": _toml_str(host)}
    return overrides


def write_shared_config(brain: Brain, host: str) -> Path:
    """~/.openjarvis/aven-shared.toml: your config, engine pointed at Aven's brain."""
    folder = home()
    folder.mkdir(parents=True, exist_ok=True)
    try:
        base = (folder / "config.toml").read_text(encoding="utf-8")
    except OSError:
        base = ""
    path = folder / SHARED_CONFIG
    header = "# Written by Aven before each OpenJarvis run — edit config.toml instead; this file is regenerated.\n"
    path.write_text(header + merge_toml(base, brain_overrides(brain, host)), encoding="utf-8")
    return path


# ── Running the CLI ───────────────────────────────────────────

@dataclass
class Result:
    ok: bool
    output: str
    code: int = 0


class OpenJarvis:
    """Runs `jarvis …` commands one at a time, on Aven's shared brain."""

    def __init__(self, llm_getter: Optional[Callable[[], Any]] = None):
        self._llm_getter = llm_getter
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self.busy = False
        self.last_brain = ""

    def _llm(self):
        try:
            return self._llm_getter() if self._llm_getter else None
        except Exception:
            return None

    @contextmanager
    def _brain_env(self, share_brain: bool = True) -> Iterator[Dict[str, str]]:
        """Environment for one run; keeps Aven's llama-server up until the run ends."""
        env = dict(os.environ)
        env.update({"NO_COLOR": "1", "TERM": "dumb", "COLUMNS": "100", "PYTHONUNBUFFERED": "1"})
        cli = find_cli()
        if cli:   # the CLI's own folder first: it may call sibling tools (uv, python)
            env["PATH"] = os.pathsep.join([str(Path(cli).parent), str(Path.home() / ".local/bin"),
                                           env.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")])
        brain = shared_brain(self._llm()) if share_brain else None
        if brain is None:
            self.last_brain = "OpenJarvis's own engine"
            yield env
            return
        session = brain.manager.session() if brain.manager is not None else nullcontext(None)
        with session as base_url:
            host = _strip_v1(base_url) if base_url else brain.host
            try:
                env["OPENJARVIS_CONFIG"] = str(write_shared_config(brain, host))
            except OSError as e:
                logger.warning(f"OpenJarvis: could not write the shared-brain config ({e})")
            env.update(brain.env)
            self.last_brain = brain.label
            logger.info(f"🧠 OpenJarvis shares {brain.label}")
            yield env

    def run(self, args: List[str], timeout: float = COMMAND_TIMEOUT, on_line: Optional[Callable[[str], None]] = None,
            share_brain: bool = True) -> Result:
        """Run `jarvis <args>`; streams each output line to on_line. One run at a time."""
        cli = find_cli()
        if cli is None:
            return Result(False, f"OpenJarvis isn't installed. Install it with:\n{INSTALL_COMMAND}", 127)
        if any(a in CONTINUOUS_AGENTS for a in args):
            return Result(False, "Aven doesn't start OpenJarvis's always-on agents (they keep a model loaded "
                                 "around the clock). Use an on-demand agent such as deep_research.", 2)
        if not self._lock.acquire(blocking=False):
            return Result(False, "OpenJarvis is still working on the last request.", 3)
        self.busy = True
        lines: List[str] = []
        timer = None
        try:
            with self._brain_env(share_brain) as env:
                logger.info(f"🤖 OpenJarvis: jarvis {' '.join(shlex.quote(a) for a in args)}")
                self._proc = subprocess.Popen([cli, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                              stderr=subprocess.STDOUT, text=True, env=env, bufsize=1,
                                              cwd=str(Path.home()))
                timer = threading.Timer(timeout, self.cancel)
                timer.start()
                for raw in self._proc.stdout:
                    line = clean_output(raw)
                    lines.append(line)
                    if on_line is not None:
                        try:
                            on_line(line)
                        except Exception:
                            logger.debug("on_line callback failed", exc_info=True)
                code = self._proc.wait()
        except Exception as e:
            logger.error(f"OpenJarvis run failed: {e}", exc_info=True)
            return Result(False, f"OpenJarvis couldn't run: {e}", 1)
        finally:
            if timer is not None:
                timer.cancel()
            if self._proc is not None and self._proc.stdout is not None:
                self._proc.stdout.close()
            self._proc = None
            self.busy = False
            self._lock.release()
        return Result(code == 0, "\n".join(lines).strip(), code)

    def cancel(self) -> bool:
        proc = self._proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            return True
        return False

    def ask(self, query: str, agent: str = AGENT_GENERAL, approve_tools: bool = False) -> Result:
        """One on-demand `jarvis ask` with the chosen agent; the reply text comes back clean."""
        args = ["ask", "--no-stream", "--json", "--agent", agent]
        if approve_tools:
            args.append("--yes")
        brain = shared_brain(self._llm())
        if brain is not None:
            args += ["--engine", brain.engine, "--model", brain.model]
        result = self.run(args + ["--", query], timeout=ASK_TIMEOUT)
        if result.ok:
            result.output = answer_text(result.output)
        return result

    def doctor(self) -> Result:
        return self.run(["doctor"], timeout=120, share_brain=False)

    def status(self) -> Dict[str, Any]:
        cli = find_cli()
        brain = shared_brain(self._llm())
        return {"installed": cli is not None, "cli": cli or "", "home": str(home()), "busy": self.busy,
                "brain": brain.label if brain else "OpenJarvis's own engine",
                "skills": len(skill_dirs()), "install_command": INSTALL_COMMAND, "docs": DOCS_URL}


def answer_text(output: str) -> str:
    """The answer from `jarvis ask --json` output (falls back to the plain text)."""
    start = output.find("{")
    if start != -1:
        try:
            data = json.loads(output[start:output.rfind("}") + 1])
        except ValueError:
            data = None
        if isinstance(data, dict):
            for key in ("content", "answer", "response", "text", "result", "output"):
                value = data.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
                if isinstance(value, dict) and isinstance(value.get("content"), str):
                    return value["content"].strip()
    return output.strip()


def split_command(line: str) -> List[str]:
    """`jarvis skill install hermes:arxiv` / `skill install …` → the CLI's arguments."""
    args = shlex.split(line or "")
    if args and args[0] in ("jarvis", "openjarvis"):
        args = args[1:]
    return args


# ── Skills (agentskills.io SKILL.md) ──────────────────────────

def skill_dirs() -> List[Path]:
    """Folders holding a SKILL.md installed by `jarvis skill install`: skills/<source>/<name>/."""
    root = home() / "skills"
    if not root.is_dir():
        return []
    found = []
    for path in root.glob("*/SKILL.md"):
        found.append(path.parent)
    for path in root.glob("*/*/SKILL.md"):
        found.append(path.parent)
    return sorted(found)


def load_skills(parse: Callable[[str, str], Any]) -> Dict[str, Any]:
    """OpenJarvis's installed skills, parsed with Aven's SKILL.md reader. Read only when asked for."""
    skills: Dict[str, Any] = {}
    for folder in skill_dirs():
        try:
            skill = parse((folder / "SKILL.md").read_text(encoding="utf-8"), folder.name)
        except OSError:
            continue
        if skill is not None:
            skill.source = "openjarvis"
            skills.setdefault(skill.name, skill)
    return skills


# ── Voice routing ─────────────────────────────────────────────

_EXPLICIT = re.compile(
    r"^(?:(?:please\s+)?(?:run|use|open|start|launch|ask|tell)\s+(?:the\s+)?(?:open\s*jarvis|jarvis)"
    r"(?:\s+(?:to|and|for|about|with|on))?|open\s*jarvis\s*[,:]?)\s+(?P<rest>.+)$")
_RESEARCH = re.compile(r"^(?:do\s+(?:a\s+|some\s+)?)?(?:deep|in\s*depth|thorough|detailed)\s+research(?:\s+(?:on|about|into|for))?\s+(?P<rest>.+)$"
                       r"|^research\s+(?:in\s+depth|thoroughly|deeply)\s+(?:on|about|into)?\s*(?P<rest2>.+)$")
_DOCS = re.compile(r"^(?:analy[sz]e|summari[sz]e|review|study|go\s+through|read\s+through)\s+(?:these|those|the|my|all\s+(?:the|my))\s+"
                   r"(?:documents?|docs|files|papers|pdfs|reports|notes)\b.*$")
_CODE = re.compile(r"^(?:write|create|make|build)\s+(?:and|then)\s+(?:run|execute)\s+(?:a|an|the|some)?\s*(?:python\s+)?(?:script|program|code)\b.*$"
                   r"|^(?:write|create)\s+(?:a|an)\s+(?:python\s+)?(?:script|program)\s+(?:that|to)\b.*\s(?:and|then)\s+(?:run|execute)\s+it\b.*$")
_CLI_VERBS = ("doctor", "digest", "skill", "bench", "init", "connect", "model", "memory", "optimize", "eval")


@dataclass
class Route:
    kind: str          # "ask" | "cli" | "doctor"
    query: str = ""
    agent: str = AGENT_GENERAL
    args: List[str] = field(default_factory=list)
    explicit: bool = False     # the user named OpenJarvis (works even when the switch is off, to say so)


def route(text: str) -> Optional[Route]:
    """What, if anything, in `text` is a job for OpenJarvis. Wake words are already stripped."""
    t = re.sub(r"\s+", " ", re.sub(r"[^\w\s:'.,-]", " ", (text or "").lower())).strip(" ,.")
    if not t:
        return None
    hit = _EXPLICIT.match(t)
    if hit:
        rest = hit.group("rest").strip(" ,.")
        first = rest.split()[0] if rest.split() else ""
        if first in ("doctor", "status", "health") and len(rest.split()) <= 2:
            return Route("doctor", explicit=True)
        if first in _CLI_VERBS:
            return Route("cli", args=split_command(rest), explicit=True)
        inner = route(rest)
        if inner is not None and inner.kind == "ask":
            inner.explicit = True
            return inner
        return Route("ask", query=rest, agent=AGENT_GENERAL, explicit=True)
    hit = _RESEARCH.match(t)
    if hit:
        return Route("ask", query=(hit.group("rest") or hit.group("rest2") or "").strip(), agent=AGENT_RESEARCH)
    if _DOCS.match(t):
        return Route("ask", query=t, agent=AGENT_RESEARCH)
    if _CODE.match(t):
        return Route("ask", query=t, agent=AGENT_CODE)
    return None
