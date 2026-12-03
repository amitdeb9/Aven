"""Command registry: a spoken phrase -> one handler that does the work and returns what to say."""

import logging
import re
import subprocess
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("aven")

Handler = Callable[["Context", "re.Match"], Optional[str]]


@dataclass
class Context:
    """What a handler may use. `services` is the CommandProcessor (None in tests)."""
    text: str = ""
    services: Any = None
    state: Dict[str, Any] = field(default_factory=dict)   # shared across commands (stopwatch, caffeinate, ...)

    def confirm(self, question: str) -> bool:
        """Ask a yes/no question aloud. Without a voice (tests, agent dry runs) the answer is no."""
        asker = getattr(self.services, "_ask_confirm", None)
        return bool(asker(question)) if asker else False


@dataclass
class Command:
    id: str
    category: str
    help: str
    patterns: List["re.Pattern"]
    handler: Handler
    examples: List[str]
    confirm: str = ""          # asked aloud before the handler runs
    needs: str = ""            # "accessibility" | "automation" | "internet" | "" (shown in docs)
    when: Optional[Callable[["re.Match"], bool]] = None   # extra check a regex can't express

    def run(self, ctx: Context, m: "re.Match") -> str:
        if self.confirm and not ctx.confirm(self.confirm):
            return "Okay, cancelled."
        try:
            return self.handler(ctx, m) or "Done."
        except subprocess.TimeoutExpired:
            return "That took too long, so I stopped it."
        except Exception as e:  # one broken command must never take the assistant down
            logger.error("Command %s failed: %s", self.id, e, exc_info=True)
            return "Sorry, that didn't work."


REGISTRY: List[Command] = []
_BY_ID: Dict[str, Command] = {}
STATE: Dict[str, Any] = {}


def command(id: str, category: str, help: str, patterns: List[str], examples: List[str],
            confirm: str = "", needs: str = "",
            when: Optional[Callable[["re.Match"], bool]] = None) -> Callable[[Handler], Handler]:
    """Decorator: register `fn(ctx, match) -> spoken reply` under the given phrase patterns.

    Patterns are regular expressions matched against the *whole* normalized phrase, so a
    command only fires when the phrase is that command — never on a word inside a question.
    """
    def wrap(fn: Handler) -> Handler:
        add(Command(id, category, help, [re.compile(p) for p in patterns], fn, examples, confirm, needs, when))
        return fn
    return wrap


def add(cmd: Command) -> None:
    if cmd.id in _BY_ID:
        raise ValueError(f"duplicate command id: {cmd.id}")
    _BY_ID[cmd.id] = cmd
    REGISTRY.append(cmd)


def get(command_id: str) -> Optional[Command]:
    return _BY_ID.get(command_id)


# ── Phrase normalisation ─────────────────────────────────────

_CONTRACTIONS = (
    (r"\bwhat's\b", "what is"), (r"\bwhats\b", "what is"), (r"\bwho's\b", "who is"),
    (r"\bwhere's\b", "where is"), (r"\bhow's\b", "how is"), (r"\bit's\b", "it is"),
    (r"\bi'm\b", "i am"), (r"\bthat's\b", "that is"), (r"\bwhen's\b", "when is"),
    (r"\blet's\b", "lets"), (r"\bdon't\b", "dont"), (r"\bcan't\b", "cant"),
)
_WAKE = r"(?:(?:hey|hi|ok|okay|hello)\s+)?(?:aven|avin|aiven)\b[\s,]*"
_POLITE_PREFIX = (r"^(?:please\s+|kindly\s+|can\s+you\s+(?:please\s+)?|could\s+you\s+(?:please\s+)?|"
                  r"would\s+you\s+(?:please\s+)?|will\s+you\s+|i\s+want\s+you\s+to\s+|i\s+need\s+you\s+to\s+|"
                  r"i\s+would\s+like\s+you\s+to\s+|go\s+ahead\s+and\s+|just\s+)+")
_POLITE_SUFFIX = r"(?:\s+(?:please|for\s+me|right\s+now|now|thanks|thank\s+you))+$"


def normalize(text: str, polite: bool = True) -> str:
    """Lower-case, expand contractions, drop the wake word, polite wrappers and punctuation.

    Dots inside tokens survive ("google.com", "3.5"), so do % and digits. With polite=False the
    "can you / would you / please" wrappers stay, for phrases where they carry the meaning
    ("can you hear me", "would you rather").
    """
    t = (text or "").lower().replace("’", "'").strip()
    for pat, rep in _CONTRACTIONS:
        t = re.sub(pat, rep, t)
    t = t.replace("%", " percent ")
    t = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", t)             # "5 p.m." -> "5 pm"
    t = re.sub(r"[^\w\s.\-+*/:@#$]", " ", t)          # keep . - + * / : @ # $ for numbers, urls, maths
    t = re.sub(r"\.(?=\s|$)|(?<![\w])\.(?!\d)", " ", t)          # sentence dots go; "google.com", "3.5", ".5" stay
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(rf"^{_WAKE}", "", t).strip()
    if not polite:
        return t
    prev = None
    while prev != t:                                   # "can you please just ..." peels in layers
        prev = t
        t = re.sub(_POLITE_PREFIX, "", t).strip()
    stripped = re.sub(_POLITE_SUFFIX, "", t).strip()
    return stripped or t                               # "thank you" itself is a command


def match(text: str) -> Optional[Tuple[Command, "re.Match"]]:
    """The first registered command whose pattern matches the whole phrase."""
    spoken, peeled = normalize(text, polite=False), normalize(text)
    for t in dict.fromkeys((spoken, peeled)):
        if not t:
            continue
        for cmd in REGISTRY:
            for pat in cmd.patterns:
                m = pat.fullmatch(t)
                if m and (cmd.when is None or cmd.when(m)):
                    return cmd, m
    return None


def run_text(text: str, services: Any = None) -> Optional[str]:
    """Match and run a phrase; None when no command matches."""
    hit = match(text)
    if not hit:
        return None
    cmd, m = hit
    return cmd.run(Context(text=text, services=services, state=STATE), m)


# ── Chained commands ("open safari and then take a screenshot") ──

_STEP_SPLIT = re.compile(r"\s*(?:,\s*)?\b(?:and\s+then|then|after\s+that|and\s+also|and\s+after\s+that)\b\s*|\s*;\s*")


def split_steps(text: str) -> List[str]:
    """Split a spoken chain into steps on "then" / "and then" / "after that".

    A bare "and" is split only when *both* sides are commands in their own right
    (checked by the caller), because "search for salt and pepper" is one command.
    """
    parts = [p.strip(" ,.") for p in _STEP_SPLIT.split(text or "") if p and p.strip(" ,.")]
    return parts if len(parts) > 1 else []


# ── Small helpers shared by command modules ──────────────────

def osa(script: str, timeout: float = 6.0) -> Tuple[bool, str]:
    """Run AppleScript; (ok, output-or-error)."""
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        logger.warning("AppleScript failed: %s", (r.stderr or "").strip()[:200])
        return False, (r.stderr or "").strip()
    return True, (r.stdout or "").strip()


def sh(args: List[str], timeout: float = 6.0, input_text: Optional[str] = None) -> Tuple[bool, str]:
    """Run a program (no shell); (ok, stdout)."""
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=input_text)
    return r.returncode == 0, (r.stdout or "").strip()


def as_quote(text: str) -> str:
    """Escape text for use inside an AppleScript string literal."""
    return (text or "").replace("\\", "\\\\").replace('"', '\\"')


NEEDS_ACCESS = ("I need the Mac Control permission for that. Open Aven's Settings, "
                "then General, and allow it.")


def permission_hint(error: str) -> str:
    """Turn an AppleScript permission error into something a person can act on."""
    low = (error or "").lower()
    if "not allowed assistive access" in low or "1002" in low or "-25211" in low or "not allowed to send keystrokes" in low:
        return NEEDS_ACCESS
    if "not authorized to send apple events" in low or "-1743" in low:
        return "macOS blocked that. Allow Aven under System Settings, Privacy and Security, Automation."
    return ""


_NUM_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
    "a": 1, "an": 1, "half": 0.5,
}
NUM = r"(?:\d+(?:\.\d+)?|" + "|".join(k for k in _NUM_WORDS if k not in ("a", "an")) + r")"


def to_number(token: str) -> float:
    """"12" / "12.5" / "twelve" / "twenty five" -> number (0 when it isn't one)."""
    token = (token or "").strip().lower()
    try:
        return float(token)
    except ValueError:
        pass
    total, seen = 0.0, False
    for word in token.replace("-", " ").split():
        if word in _NUM_WORDS:
            value = _NUM_WORDS[word]
            total = total * 100 if value == 100 and total else total + value
            seen = True
    return total if seen else 0.0


def fmt_num(value: float, digits: int = 2) -> str:
    """4.0 -> "4", 4.256 -> "4.26", 1234567 -> "1,234,567"."""
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}"
    return f"{round(value, digits):,}"
