#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║     SHELL EXECUTOR — Voice-Controlled Terminal Commands      ║
║     Run, monitor, and summarize shell output via voice       ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import time
import signal
import logging
import subprocess
import threading
from dataclasses import dataclass
from typing import Optional, List, Tuple

logger = logging.getLogger("jarvis")

try:
    import google.generativeai as genai
except ImportError:
    genai = None


# ══════════════════════════════════════════════════════════════
#                   SAFETY CLASSIFICATION
# ══════════════════════════════════════════════════════════════

class CommandSafety:
    """Classify shell commands by risk level."""

    # RED — Highly destructive, always confirm with details
    DANGEROUS_PATTERNS = [
        r'\brm\s+(-[rRf]+\s+|.*\s+)(/|~|\$HOME|\.\.)',  # rm -rf dangerous paths
        r'\brm\s+-[rRf]',                                  # rm with force/recursive
        r'\bsudo\b',                                        # sudo anything
        r'\bchmod\s+777\b',                                 # chmod 777
        r'\bchown\b',                                       # changing ownership
        r'\bmkfs\b',                                        # format filesystem
        r'\bdd\s+',                                         # disk dump
        r'\b>\s*/etc/',                                     # write to /etc
        r'\b>\s*/System/',                                  # write to /System
        r'\bcurl\b.*\|\s*(bash|sh|zsh)',                    # pipe curl to shell
        r'\bwget\b.*\|\s*(bash|sh|zsh)',                    # pipe wget to shell
        r'\bkill\s+-9\b',                                   # force kill
        r'\bkillall\b',                                     # kill all processes
        r'\bshutdown\b',                                    # shutdown
        r'\breboot\b',                                      # reboot
        r'\bdiskutil\s+erase',                              # erase disk
        r'\blaunchctl\b',                                   # system daemon control
        r'\bnpm\s+.*-g\b',                                  # global npm install
        r'\bpip\s+install\b.*--user',                       # user-wide pip
    ]

    # YELLOW — Moderate risk, quick confirm
    MODERATE_PATTERNS = [
        r'\brm\b',                                          # any rm
        r'\bmv\b',                                          # move (could overwrite)
        r'\bcp\s+-[rR]',                                    # recursive copy
        r'\bgit\s+(push|reset|rebase|force)',               # git danger zone
        r'\bnpm\s+(install|uninstall)\b',                   # npm changes
        r'\bpip\s+(install|uninstall)\b',                   # pip changes
        r'\bbrew\s+(install|uninstall|upgrade)\b',          # homebrew changes
        r'\bcurl\b',                                        # network fetch
        r'\bwget\b',                                        # network fetch
        r'\bopen\s+-a\b',                                   # open application
        r'\bdefaults\s+write\b',                            # macOS defaults
        r'\bsystemsetup\b',                                 # system configuration
    ]

    # GREEN — Safe, no confirm needed
    SAFE_PATTERNS = [
        r'\bls\b', r'\bpwd\b', r'\becho\b', r'\bcat\b', r'\bhead\b', r'\btail\b',
        r'\bgrep\b', r'\bfind\b', r'\bwc\b', r'\bdate\b', r'\bwhoami\b',
        r'\bdf\b', r'\bdu\b', r'\btop\b', r'\bps\b', r'\buname\b',
        r'\bwhich\b', r'\bwhere\b', r'\bman\b', r'\bhelp\b',
        r'\bpython3?\s+-c\b', r'\bnode\s+-e\b',
        r'\bgit\s+(status|log|diff|branch|show)\b',
        r'\bpip\s+(list|show|freeze)\b',
        r'\bbrew\s+(list|info|search)\b',
    ]

    @classmethod
    def classify(cls, command: str) -> str:
        """Returns 'red', 'yellow', or 'green'."""
        cmd = command.strip()

        for pattern in cls.DANGEROUS_PATTERNS:
            if re.search(pattern, cmd, re.IGNORECASE):
                return "red"

        for pattern in cls.MODERATE_PATTERNS:
            if re.search(pattern, cmd, re.IGNORECASE):
                return "yellow"

        for pattern in cls.SAFE_PATTERNS:
            if re.search(pattern, cmd, re.IGNORECASE):
                return "green"

        # Unknown commands default to yellow
        return "yellow"

    @classmethod
    def get_risk_description(cls, command: str, risk: str) -> str:
        """Human-readable risk explanation."""
        if risk == "red":
            return f"⚠️ HIGH RISK: '{command}' could cause irreversible damage"
        elif risk == "yellow":
            return f"⚡ MODERATE: '{command}' will modify your system"
        else:
            return f"✅ SAFE: '{command}' is a read-only operation"


# ══════════════════════════════════════════════════════════════
#                   COMMAND RESULT
# ══════════════════════════════════════════════════════════════

@dataclass
class ShellResult:
    command: str
    exit_code: int
    stdout: str
    stderr: str
    duration: float
    risk_level: str
    timed_out: bool = False

    @property
    def success(self) -> bool:
        return self.exit_code == 0

    @property
    def output(self) -> str:
        """Combined output, prioritizing stdout."""
        return self.stdout.strip() or self.stderr.strip()

    @property
    def summary(self) -> str:
        """Short summary for voice."""
        out = self.output
        if len(out) > 200:
            return out[:200] + "..."
        return out or "(no output)"


# ══════════════════════════════════════════════════════════════
#                   SHELL EXECUTOR
# ══════════════════════════════════════════════════════════════

class ShellExecutor:
    """
    Execute shell commands with safety checks, timeout, and AI summarization.
    """

    DEFAULT_TIMEOUT = 30        # seconds
    MAX_OUTPUT_LINES = 100      # truncate long outputs
    WORKING_DIR = os.path.expanduser("~")

    def __init__(self, api_key: str = "", summarize_model: str = "gemini-1.5-flash"):
        self._api_key = api_key
        self._summarizer = None
        self._history: List[ShellResult] = []
        self._running_proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._cwd = self.WORKING_DIR
        self._init_summarizer(summarize_model)

    def _init_summarizer(self, model: str):
        if not genai or not self._api_key:
            return
        try:
            genai.configure(api_key=self._api_key)
            self._summarizer = genai.GenerativeModel(
                model,
                system_instruction=(
                    "You summarize terminal/shell output for a voice assistant. "
                    "Keep summaries under 2 sentences, natural and conversational. "
                    "Mention key results, errors, or counts. "
                    "Example: 'The command ran successfully. Found 42 files matching the pattern.' "
                    "Or: 'Build failed with 3 errors in main.py, mostly import issues.'"
                ),
                generation_config={"temperature": 0.3, "max_output_tokens": 100},
            )
        except Exception as e:
            logger.error(f"Shell summarizer init error: {e}")

    # ── Execute ───────────────────────────────────────────────

    def execute(self, command: str, timeout: int = None, cwd: str = None) -> ShellResult:
        """
        Execute a shell command and return the result.
        Does NOT check safety — caller is responsible for that.
        """
        timeout = timeout or self.DEFAULT_TIMEOUT
        risk = CommandSafety.classify(command)
        work_dir = cwd or self._cwd

        logger.info(f"🔧 Shell [{risk}]: {command}")
        start = time.time()

        try:
            with self._lock:
                self._running_proc = subprocess.Popen(
                    command,
                    shell=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=work_dir,
                    env={**os.environ, "LANG": "en_US.UTF-8"},
                    preexec_fn=os.setsid,  # Create process group for clean kill
                )

            try:
                stdout, stderr = self._running_proc.communicate(timeout=timeout)
                exit_code = self._running_proc.returncode
                timed_out = False
            except subprocess.TimeoutExpired:
                # Kill the entire process group
                os.killpg(os.getpgid(self._running_proc.pid), signal.SIGTERM)
                stdout, stderr = self._running_proc.communicate(timeout=5)
                exit_code = -1
                timed_out = True

            duration = time.time() - start

            # Decode and truncate output
            stdout_text = self._truncate(stdout.decode("utf-8", errors="replace"))
            stderr_text = self._truncate(stderr.decode("utf-8", errors="replace"))

            result = ShellResult(
                command=command,
                exit_code=exit_code,
                stdout=stdout_text,
                stderr=stderr_text,
                duration=duration,
                risk_level=risk,
                timed_out=timed_out,
            )

            self._history.append(result)
            if len(self._history) > 50:
                self._history = self._history[-50:]

            # Track cd commands to update working directory
            cd_match = re.match(r'^\s*cd\s+(.+)', command)
            if cd_match and result.success:
                new_dir = cd_match.group(1).strip()
                if new_dir.startswith("~"):
                    new_dir = os.path.expanduser(new_dir)
                elif not os.path.isabs(new_dir):
                    new_dir = os.path.join(work_dir, new_dir)
                if os.path.isdir(new_dir):
                    self._cwd = os.path.realpath(new_dir)

            return result

        except Exception as e:
            logger.error(f"Shell execution error: {e}")
            return ShellResult(
                command=command, exit_code=-1,
                stdout="", stderr=str(e),
                duration=time.time() - start,
                risk_level=risk,
            )
        finally:
            with self._lock:
                self._running_proc = None

    def kill_running(self):
        """Kill the currently running process."""
        with self._lock:
            if self._running_proc and self._running_proc.poll() is None:
                try:
                    os.killpg(os.getpgid(self._running_proc.pid), signal.SIGTERM)
                    logger.info("Killed running process")
                except Exception as e:
                    logger.error(f"Kill error: {e}")

    def _truncate(self, text: str) -> str:
        """Truncate long outputs."""
        lines = text.split("\n")
        if len(lines) > self.MAX_OUTPUT_LINES:
            kept = lines[:self.MAX_OUTPUT_LINES]
            kept.append(f"\n... ({len(lines) - self.MAX_OUTPUT_LINES} more lines truncated)")
            return "\n".join(kept)
        return text

    # ── AI Summarization ──────────────────────────────────────

    def summarize_output(self, result: ShellResult) -> str:
        """Summarize command output for voice readback."""
        if not result.output:
            if result.success:
                return "Command ran successfully with no output."
            elif result.timed_out:
                return f"Command timed out after {result.duration:.0f} seconds."
            else:
                return f"Command failed with exit code {result.exit_code}."

        # Short output — just read it directly
        if len(result.output) < 100:
            status = "succeeded" if result.success else "failed"
            return f"Command {status}: {result.output}"

        # Long output — use AI to summarize
        if self._summarizer:
            try:
                prompt = (
                    f"Command: {result.command}\n"
                    f"Exit code: {result.exit_code}\n"
                    f"Output:\n{result.output[:2000]}\n\n"
                    "Summarize this for voice readback in 1-2 sentences."
                )
                response = self._summarizer.generate_content(prompt)
                return response.text.strip()
            except Exception as e:
                logger.error(f"Summarize error: {e}")

        # Fallback: first/last lines
        lines = [l for l in result.output.split("\n") if l.strip()]
        if result.success:
            return f"Command succeeded. {lines[0] if lines else 'No output.'}"
        else:
            return f"Command failed. {lines[-1] if lines else 'No details.'}"

    # ── Natural Language → Command ────────────────────────────

    def parse_natural_command(self, text: str, api_key: str = "") -> Optional[str]:
        """
        Convert natural language to a shell command using Gemini.
        e.g., "show me all python files" → "find . -name '*.py'"
        """
        if not self._summarizer:
            return None

        try:
            prompt = (
                f"Convert this natural language request to a single macOS terminal command.\n"
                f"Request: \"{text}\"\n"
                f"Current directory: {self._cwd}\n\n"
                f"Rules:\n"
                f"- Return ONLY the command, nothing else\n"
                f"- Use standard macOS/Unix commands\n"
                f"- Prefer safe, read-only commands when possible\n"
                f"- If the request is ambiguous, pick the most likely interpretation\n"
            )
            response = self._summarizer.generate_content(prompt)
            cmd = response.text.strip()
            # Strip any markdown/backticks
            cmd = re.sub(r'^```\w*\n?|```$', '', cmd).strip()
            return cmd if cmd else None
        except Exception as e:
            logger.error(f"Natural command parse error: {e}")
            return None

    # ── Properties ────────────────────────────────────────────

    @property
    def cwd(self) -> str:
        return self._cwd

    @property
    def last_result(self) -> Optional[ShellResult]:
        return self._history[-1] if self._history else None

    @property
    def history(self) -> List[ShellResult]:
        return list(self._history)

