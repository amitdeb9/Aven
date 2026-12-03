"""The agent loop: the model thinks, picks a tool, sees the result, and repeats until it can answer.

Tool calls travel as plain JSON text, not a provider's native function-calling API, so the same
loop works with every brain Aven supports: cloud models, Ollama / LM Studio and the small offline
model. A reply that isn't JSON is simply treated as the spoken answer, which keeps weak models usable.
"""

import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.agent import skills as skill_store
from src.agent import workspace
from src.agent.tools import Tool

logger = logging.getLogger("aven")

CANCELLED = "Okay, I stopped."
NO_ANSWER = "I couldn't work that out. Try saying it another way."

_PROTOCOL = """HOW TO RESPOND
Reply with exactly ONE JSON object and nothing else.

To use a tool:
{"tool": "<tool name>", "args": {"<name>": "<value>"}}

To answer the user and finish:
{"say": "<what you will say aloud>"}

RULES
- You are speaking aloud. Keep "say" to one or two short sentences: no markdown, lists, emoji, code or links.
- If the user asks you to DO something, use tools to do it. Never claim an action you did not perform with a tool.
- For anything on the Mac (apps, windows, volume, Wi-Fi, timers, reminders, calendar, music, files, clipboard,
  settings, web sites) try run_command first with a short plain phrase such as "set volume to 40". It is instant.
  If you are unsure of the phrase, call find_commands.
- Do multi-step tasks one tool call at a time, and read each result before the next step.
- A plain question you can answer from your own knowledge needs no tool: reply with "say" straight away.
- For current facts (news, prices, weather, anything recent) use web_search or run_command; do not guess.
- If a tool fails, try one different approach, then tell the user plainly what went wrong.
- Ask the user (ask_user) only when you truly cannot continue without an answer.
- When a skill in the SKILLS list fits the request, call read_skill first and follow its steps."""


@dataclass
class AgentResult:
    text: str
    steps: List[Dict[str, Any]] = field(default_factory=list)
    ok: bool = True

    @property
    def tools_used(self) -> List[str]:
        return [s["tool"] for s in self.steps]


def extract_json(text: str) -> Optional[Dict[str, Any]]:
    """The first JSON object in a model reply (tolerates code fences and chatter around it)."""
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    start = cleaned.find("{")
    while start != -1:
        depth, in_string, escape = 0, False, False
        for i in range(start, len(cleaned)):
            ch = cleaned[i]
            if in_string:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        data = json.loads(cleaned[start:i + 1])
                    except ValueError:
                        break
                    if isinstance(data, dict):
                        return data
                    break
        start = cleaned.find("{", start + 1)
    return None


def parse_reply(text: str) -> Tuple[str, Any, Dict[str, Any]]:
    """Model reply -> ("tool", name, args) | ("say", text, {}).

    Accepts the common shapes models produce besides the one we ask for.
    """
    data = extract_json(text)
    if data is None:
        spoken = re.sub(r"```.*?```", "", text or "", flags=re.DOTALL).strip()
        return "say", spoken, {}
    for key in ("say", "final", "answer", "response", "reply", "message"):
        if isinstance(data.get(key), str) and "tool" not in data and "name" not in data:
            return "say", data[key].strip(), {}
    name = data.get("tool") or data.get("name") or data.get("action") or data.get("function")
    if isinstance(name, dict):                       # {"function": {"name": ..., "arguments": ...}}
        data, name = name, name.get("name")
    args = data.get("args")
    if args is None:
        args = data.get("arguments", data.get("parameters", data.get("action_input", data.get("input", {}))))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {"input": args}
    if not isinstance(args, dict):
        args = {}
    if isinstance(name, str) and name.strip():
        if name.strip().lower() in ("say", "final", "answer", "respond", "finish", "done"):
            spoken = args.get("text") or args.get("say") or args.get("input") or args.get("message") or ""
            return "say", str(spoken).strip(), {}
        return "tool", name.strip(), args
    return "say", "", {}


class AgentLoop:
    MAX_STEPS = 10
    TIME_BUDGET = 150.0          # seconds for one request
    RESULT_LIMIT = 2500          # characters of a tool result shown to the model

    def __init__(self, llm: Any, tools: Dict[str, Tool], profile: Optional[Callable[[], str]] = None,
                 on_event: Optional[Callable[[str, str], None]] = None):
        self.llm = llm
        self.tools = tools
        self.profile = profile
        self.on_event = on_event
        self._cancel = threading.Event()
        self._busy = threading.Lock()
        workspace.ensure()

    # ── State ──

    @property
    def available(self) -> bool:
        return bool(self.llm is not None and getattr(self.llm, "is_available", False))

    @property
    def busy(self) -> bool:
        return self._busy.locked()

    def cancel(self) -> bool:
        """Ask a running request to stop after the current step."""
        if not self.busy:
            return False
        self._cancel.set()
        return True

    # ── Prompt ──

    def system_prompt(self) -> str:
        now = datetime.now()
        parts = [workspace.read("SOUL.md").strip(),
                 f"NOW: {now:%A, %B %d, %Y, %I:%M %p}. The computer is a Mac."]
        about = "\n".join(p for p in ((self.profile() if self.profile else ""), workspace.user_notes()) if p)
        if about:
            parts.append("ABOUT THE USER\n" + about[:1200])
        facts = workspace.memory_facts()
        if facts:
            parts.append("MEMORY (facts you saved earlier)\n" + facts[-1500:])
        tool_lines = []
        for tool in self.tools.values():
            params = ", ".join(f"{name}: {desc}" for name, desc in tool.params.items())
            tool_lines.append(f"- {tool.name}({params}) — {tool.description}")
        parts.append("TOOLS\n" + "\n".join(tool_lines))
        skill_index = skill_store.index()
        if skill_index:
            parts.append("SKILLS (load one with read_skill before following it)\n" + skill_index)
        parts.append(_PROTOCOL)
        return "\n\n".join(p for p in parts if p)

    # ── Run ──

    def run(self, request: str, history: Optional[List[Dict[str, str]]] = None,
            preface: str = "", max_steps: Optional[int] = None) -> AgentResult:
        """Carry out one request. `history` is earlier user/assistant turns; `preface` is extra
        context for this turn only (a matched skill, a heartbeat checklist)."""
        if not self.available:
            return AgentResult("", ok=False)
        if not self._busy.acquire(blocking=False):
            return AgentResult("I'm still working on your last request. Say stop to cancel it.", ok=False)
        self._cancel.clear()
        try:
            return self._run(request, history or [], preface, max_steps or self.MAX_STEPS)
        except Exception as e:
            logger.error("Agent run failed: %s", e, exc_info=True)
            return AgentResult("Something went wrong while I was working on that.", ok=False)
        finally:
            self._busy.release()

    def _ask(self, system: str, messages: List[Dict[str, str]]) -> str:
        return self.llm.generate(prompt=messages[-1]["content"], system_prompt=system,
                                 messages=messages[:-1], temperature=0.3, max_tokens=700) or ""

    def _emit(self, kind: str, text: str) -> None:
        if self.on_event:
            try:
                self.on_event(kind, text)
            except Exception:
                logger.debug("agent event callback failed", exc_info=True)

    def _run(self, request: str, history: List[Dict[str, str]], preface: str, max_steps: int) -> AgentResult:
        system = self.system_prompt()
        user = f"{preface.strip()}\n\nUSER REQUEST: {request}" if preface else request
        messages = list(history) + [{"role": "user", "content": user}]
        steps: List[Dict[str, Any]] = []
        started = time.time()
        last_call = None
        repeats = 0

        for _ in range(max_steps):
            if self._cancel.is_set():
                return AgentResult(CANCELLED, steps, ok=False)
            if time.time() - started > self.TIME_BUDGET:
                break
            reply = self._ask(system, messages)
            if not reply:
                if steps:
                    break
                return AgentResult("", steps, ok=False)        # the brain is unreachable: caller falls back
            kind, value, args = parse_reply(reply)
            if kind == "say":
                if not value and not steps:
                    return AgentResult("", steps, ok=False)
                return AgentResult(value or self._wrap_up(system, messages, steps), steps)

            call = (value, json.dumps(args, sort_keys=True, default=str))
            repeats = repeats + 1 if call == last_call else 0
            last_call = call
            result = self._call_tool(value, args) if repeats < 2 else \
                "You already made this exact call twice. Do something different or answer the user now."
            steps.append({"tool": value, "args": args, "result": result})
            messages.append({"role": "assistant", "content": json.dumps({"tool": value, "args": args}, default=str)})
            messages.append({"role": "user", "content": f"TOOL RESULT ({value}):\n{result[:self.RESULT_LIMIT]}"})

        if self._cancel.is_set():
            return AgentResult(CANCELLED, steps, ok=False)
        return AgentResult(self._wrap_up(system, messages, steps), steps)

    def _call_tool(self, name: str, args: Dict[str, Any]) -> str:
        tool = self.tools.get(name) or self.tools.get(name.lower().replace("-", "_"))
        if tool is None:
            return f"There is no tool called {name}. Tools: {', '.join(self.tools)}."
        shown = ", ".join(f"{k}={str(v)[:60]!r}" for k, v in args.items())
        logger.info("🛠  Agent tool: %s(%s)", tool.name, shown)
        self._emit("tool", f"{tool.name}({shown})")
        try:
            result = tool.fn(args)
        except Exception as e:
            logger.warning("Agent tool %s failed: %s", tool.name, e, exc_info=True)
            return f"The tool failed: {e}"
        text = str(result if result is not None else "Done.").strip() or "Done (no output)."
        logger.info("   ↳ %s", text[:160].replace("\n", " "))
        return text

    def _wrap_up(self, system: str, messages: List[Dict[str, str]], steps: List[Dict[str, Any]]) -> str:
        """Out of steps or time: ask once for a spoken summary, else fall back to the last result."""
        closing = messages + [{"role": "user", "content":
                               'Stop using tools now. Reply with {"say": "..."}: one or two sentences telling the user '
                               "what you did and anything that is still not done."}]
        try:
            kind, value, _ = parse_reply(self._ask(system, closing))
        except Exception:
            kind, value = "say", ""
        if kind == "say" and value:
            return value
        if steps:
            return str(steps[-1]["result"])[:300]
        return NO_ANSWER
