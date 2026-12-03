"""The agent's tools. Each one takes a dict of arguments and returns text the model reads.

Tools reuse what Aven already has (its command library, shell executor, file manager, screen
reader, scheduler) so the agent and plain voice commands always behave the same way.
Anything destructive or outward-facing asks the user aloud first.
"""

import html
import json
import logging
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from src.agent import skills as skill_store
from src.agent import workspace
from src.commands import registry

logger = logging.getLogger("aven")

DENIED = "The user said no, so this was not done."


@dataclass
class Tool:
    name: str
    description: str
    params: Dict[str, str] = field(default_factory=dict)
    fn: Callable[[Dict[str, Any]], str] = lambda args: ""


def _arg(args: Dict[str, Any], *names: str, default: str = "") -> str:
    """First present argument (models often rename them), as a stripped string."""
    for name in names + ("input",):
        value = args.get(name)
        if value not in (None, ""):
            return str(value).strip()
    return default


# ── Web helpers ──────────────────────────────────────────────

# Aven identifies itself honestly. Sites that refuse automated clients are reported as unreachable
# rather than fetched under a browser's name.
_UA = "Aven/1.0 (macOS voice assistant)"


def _get(url: str, timeout: float = 10.0, limit: int = 600_000, headers: Optional[Dict[str, str]] = None,
         data: Optional[bytes] = None) -> str:
    if not re.match(r"^https?://", url, flags=re.IGNORECASE):
        url = "https://" + url
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept-Language": "en", **(headers or {})}, data=data)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(limit)
        charset = resp.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, "replace")


def html_to_text(page: str) -> str:
    page = re.sub(r"(?is)<(script|style|noscript|svg|head|nav|footer|form)\b.*?</\1>", " ", page)
    page = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>|</tr>", "\n", page)
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    lines = (re.sub(r"\s+", " ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def _strip_tags(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def _search_brave(query: str, key: str, limit: int) -> List[str]:
    data = json.loads(_get("https://api.search.brave.com/res/v1/web/search?count=%d&q=%s" % (limit, urllib.parse.quote_plus(query)),
                           headers={"X-Subscription-Token": key, "Accept": "application/json"}))
    return [f"{r.get('title', '')}\n   {r.get('url', '')}\n   {_strip_tags(r.get('description', ''))}"
            for r in (data.get("web") or {}).get("results", [])[:limit]]


def _search_tavily(query: str, key: str, limit: int) -> List[str]:
    body = json.dumps({"api_key": key, "query": query, "max_results": limit}).encode("utf-8")
    data = json.loads(_get("https://api.tavily.com/search", headers={"Content-Type": "application/json"}, data=body))
    return [f"{r.get('title', '')}\n   {r.get('url', '')}\n   {(r.get('content') or '')[:300]}" for r in data.get("results", [])[:limit]]


def _search_instant(query: str) -> List[str]:
    """DuckDuckGo's instant-answer API: a direct answer or topic summary when it has one."""
    data = json.loads(_get("https://api.duckduckgo.com/?format=json&no_html=1&skip_disambig=1&q=" + urllib.parse.quote_plus(query)))
    out = []
    if data.get("Answer"):
        out.append(f"Answer: {data['Answer']}")
    if data.get("AbstractText"):
        out.append(f"{data.get('Heading') or query}\n   {data.get('AbstractURL', '')}\n   {data['AbstractText'][:500]}")
    return out


def _search_wikipedia(query: str, limit: int) -> List[str]:
    data = json.loads(_get("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=%d&srsearch=%s"
                           % (limit, urllib.parse.quote_plus(query))))
    return [f"{r['title']} (Wikipedia)\n   https://en.wikipedia.org/wiki/{urllib.parse.quote(r['title'].replace(' ', '_'))}\n   {_strip_tags(r.get('snippet', ''))}"
            for r in data.get("query", {}).get("search", [])[:limit]]


def _search_news(query: str, limit: int) -> List[str]:
    """Recent headlines from Google News RSS (newest coverage of the query)."""
    import xml.etree.ElementTree as ET
    feed = _get("https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q=" + urllib.parse.quote_plus(query))
    out = []
    for item in ET.fromstring(feed).iter("item"):
        title = (item.findtext("title") or "").strip()
        if title:
            out.append(f"{title} (news, {(item.findtext('pubDate') or '')[:16].strip()})\n   {(item.findtext('link') or '').strip()}")
        if len(out) >= limit:
            break
    return out


def web_search(query: str, limit: int = 5) -> str:
    """Search results as text.

    With a search key (BRAVE_SEARCH_API_KEY or TAVILY_API_KEY in Aven's secrets or the environment)
    this is a full web search. Without one it combines sources that are open to API clients:
    DuckDuckGo instant answers, Wikipedia and Google News headlines.
    """
    from src import config as app_config
    for name, engine in (("BRAVE_SEARCH_API_KEY", _search_brave), ("TAVILY_API_KEY", _search_tavily)):
        key = app_config.get_secret(name) or os.environ.get(name, "")
        if key:
            try:
                results = engine(query, key.strip(), limit)
                if results:
                    return "\n".join(f"{i}. {r}" for i, r in enumerate(results, 1))
            except Exception as e:
                logger.info("%s search failed: %s", name, e)
    def attempt(source: Callable[[], List[str]]) -> List[str]:
        try:
            return source()
        except Exception as e:
            logger.debug("search source failed: %s", e)
            return []

    from concurrent.futures import ThreadPoolExecutor
    sources = (lambda: _search_instant(query), lambda: _search_wikipedia(query, 3), lambda: _search_news(query, 4))
    with ThreadPoolExecutor(max_workers=len(sources)) as pool:       # all three at once
        results = [line for found in pool.map(attempt, sources) for line in found]
    return "\n".join(f"{i}. {r}" for i, r in enumerate(results, 1))


# ── Tool set ─────────────────────────────────────────────────

def build_tools(services: Any) -> Dict[str, Tool]:
    """All tools, bound to the running assistant (`services` is the CommandProcessor)."""
    tools: List[Tool] = []

    def tool(tool_name: str, description: str, /, **params: str) -> Callable:
        def wrap(fn: Callable[[Dict[str, Any]], str]) -> Callable:
            tools.append(Tool(tool_name, description, params, fn))
            return fn
        return wrap

    def confirm(question: str) -> bool:
        asker = getattr(services, "_ask_confirm", None)
        return bool(asker(question)) if asker else False

    # ── Aven's own command library ──

    @tool("run_command", "Run one of Aven's built-in voice commands and get its spoken result. Fast and reliable; "
          "covers apps, windows, volume, brightness, Wi-Fi, Bluetooth, dark mode, timers, reminders, alarms, notes, "
          "to-dos, calendar, mail count, music, weather, news, maths, unit and currency conversion, clipboard, "
          "folders, System Settings, keyboard shortcuts and web sites.",
          phrase="a short command as a person would say it, e.g. 'open safari', 'set volume to 30', 'remind me in 10 minutes to stretch'")
    def run_command(args: Dict[str, Any]) -> str:
        phrase = _arg(args, "phrase", "command", "text")
        if not phrase:
            return "Give a phrase."
        reply = services.execute(phrase, allow_agent=False)
        return reply or "No built-in command matched that phrase. Call find_commands, or use another tool."

    @tool("find_commands", "Search Aven's built-in commands by keyword. Returns example phrases you can pass to run_command.",
          query="keywords, e.g. 'bluetooth', 'screenshot', 'calendar'")
    def find_commands(args: Dict[str, Any]) -> str:
        words = [w for w in re.findall(r"[a-z0-9]+", _arg(args, "query", "keywords").lower()) if len(w) > 2]
        scored = []
        for cmd in registry.REGISTRY:
            haystack = f"{cmd.id} {cmd.help} {cmd.category} {' '.join(cmd.examples)}".lower()
            score = sum(haystack.count(w) for w in words)
            if score:
                scored.append((score, f'"{cmd.examples[0]}" — {cmd.help}'))
        scored.sort(key=lambda item: -item[0])
        extra = getattr(services, "legacy_command_help", lambda q: [])(words)
        lines = [line for _, line in scored[:10]] + extra[:5]
        return "\n".join(lines) or "No built-in command for that. Use shell, files or web tools instead."

    # ── Shell ──

    @tool("shell", "Run a zsh command on the Mac and get its output (git, ls, grep, python, brew, curl, …). "
          "Risky commands are confirmed with the user automatically.",
          command="the exact command line", cwd="optional working directory")
    def shell(args: Dict[str, Any]) -> str:
        executor = getattr(services, "shell", None)
        command = _arg(args, "command", "cmd")
        if executor is None:
            return "The shell is not available."
        if not command:
            return "Give a command."
        from src.agents.shell_executor import CommandSafety
        if CommandSafety.classify(command) == "red" and not confirm(f"This command is risky: {command}. Run it?"):
            return DENIED
        cwd = os.path.expanduser(_arg(args, "cwd", default="")) or None
        result = executor.execute(command, timeout=60, cwd=cwd if cwd and os.path.isdir(cwd) else None)
        out = result.output or "(no output)"
        status = "ok" if result.success else ("timed out" if result.timed_out else f"exit code {result.exit_code}")
        return f"[{status}]\n{out[-3000:]}"

    # ── Files ──

    def files() -> Any:
        return getattr(services, "files", None)

    def file_result(result: Any, with_content: bool = False) -> str:
        if with_content and result.success and result.content:
            return result.content[:6000]
        return result.message + (f"\n{result.content[:3000]}" if result.content and not with_content else "")

    @tool("read_file", "Read a text file.", path="file path (~, Desktop/… and names like 'downloads' work)")
    def read_file(args: Dict[str, Any]) -> str:
        return file_result(files().read_file(_arg(args, "path", "file")), with_content=True) if files() else "Files are not available."

    @tool("write_file", "Create or overwrite a text file with the given content.", path="file path", content="the full text to write")
    def write_file(args: Dict[str, Any]) -> str:
        if not files():
            return "Files are not available."
        path = _arg(args, "path", "file")
        resolved = files()._resolve_path(path)
        if os.path.exists(resolved) and os.path.getsize(resolved) > 0 and not confirm(f"Overwrite {os.path.basename(resolved)}?"):
            return DENIED
        return file_result(files().create_file(path, str(args.get("content", ""))))

    @tool("append_file", "Append text to the end of a file.", path="file path", content="text to add")
    def append_file(args: Dict[str, Any]) -> str:
        return file_result(files().append_file(_arg(args, "path", "file"), str(args.get("content", "")))) if files() else "Files are not available."

    @tool("list_dir", "List a folder's contents.", path="folder path, e.g. '~/Downloads'")
    def list_dir(args: Dict[str, Any]) -> str:
        return file_result(files().list_dir(_arg(args, "path", "folder", default="~"))) if files() else "Files are not available."

    @tool("find_files", "Find files by name pattern.", pattern="name or glob, e.g. '*.pdf' or 'invoice'", path="optional folder to search in")
    def find_files(args: Dict[str, Any]) -> str:
        return file_result(files().search_files(_arg(args, "pattern", "name", "query"), _arg(args, "path", "folder", default="~"))) if files() else "Files are not available."

    @tool("move_file", "Move or rename a file or folder.", source="current path", destination="new path")
    def move_file(args: Dict[str, Any]) -> str:
        return file_result(files().move_file(_arg(args, "source", "src", "from"), _arg(args, "destination", "dst", "to"))) if files() else "Files are not available."

    @tool("copy_file", "Copy a file or folder.", source="path to copy", destination="where the copy goes")
    def copy_file(args: Dict[str, Any]) -> str:
        return file_result(files().copy_file(_arg(args, "source", "src", "from"), _arg(args, "destination", "dst", "to"))) if files() else "Files are not available."

    @tool("delete_file", "Delete a file (the user is asked to confirm).", path="file path")
    def delete_file(args: Dict[str, Any]) -> str:
        if not files():
            return "Files are not available."
        path = _arg(args, "path", "file")
        if not confirm(f"Delete {os.path.basename(path) or path}? This can't be undone."):
            return DENIED
        return file_result(files().delete_file(path))

    # ── Web ──

    @tool("web_search", "Look something up online: direct answers, Wikipedia and recent news headlines, with links "
          "(a full web search when the user has added a search key). Use for facts you are unsure of and anything recent.",
          query="what to search for")
    def search(args: Dict[str, Any]) -> str:
        query = _arg(args, "query", "q", "search")
        if not query:
            return "Give a query."
        try:
            results = web_search(query)
        except Exception as e:
            results = ""
            logger.info("web_search failed: %s", e)
        return results or "No results. The internet may be unreachable, or nothing matched; try other words or fetch_url on a site you know."

    @tool("fetch_url", "Download a web page and return its readable text.", url="the page address")
    def fetch_url(args: Dict[str, Any]) -> str:
        url = _arg(args, "url", "link")
        if not url:
            return "Give a url."
        try:
            return html_to_text(_get(url))[:5000] or "The page had no readable text."
        except Exception as e:
            return (f"Could not load the page ({e}). Some sites refuse automated readers; "
                    "open_url shows it to the user, and browser_page can then read it from their browser.")

    @tool("open_url", "Open a web page in the user's browser (for them to look at).", url="the page address")
    def open_url(args: Dict[str, Any]) -> str:
        from src.commands.web import open_url as _open
        url = _arg(args, "url", "link")
        return f"Opened {url}." if url and _open(url) else "Could not open that address."

    @tool("browser_page", "Read the page that is open in the user's browser: address, title and visible text.")
    def browser_page(args: Dict[str, Any]) -> str:
        from src.commands.apps import browser_tab
        url, title = browser_tab()
        if not url:
            return "No browser page is open (Safari or Chrome)."
        web = getattr(services, "web", None)
        text = web.get_page_text(3000) if web else ""
        if not text:
            try:
                text = html_to_text(_get(url))[:3000]
            except Exception:
                text = ""
        return f"URL: {url}\nTitle: {title}\n\n{text}"

    # ── Screen & input ──

    @tool("look_at_screen", "Take a screenshot and describe it, or answer a question about what is on screen (needs a vision-capable brain).",
          question="optional question about the screen")
    def look_at_screen(args: Dict[str, Any]) -> str:
        reader = getattr(services, "screen", None)
        return reader.analyze(_arg(args, "question", "prompt") or None) if reader else "Screen reading is not available."

    @tool("click", "Click a button, link or item by its visible name in the front app or web page.",
          target="the visible label, e.g. 'Sign in' or 'first video'")
    def click(args: Dict[str, Any]) -> str:
        cua = getattr(services, "cua", None)
        target = _arg(args, "target", "label", "element")
        if cua is None:
            return "Clicking is not available."
        fast = cua._try_fast_local_action(f"click {target}")
        if fast is not None and fast.success:
            return fast.description
        result = cua.execute_task(f"click {target}")
        return result.description if result.success else f"Could not click {target}: {result.description}"

    @tool("type_text", "Type text into the app the user is in.", text="what to type", press_enter="'yes' to press Return afterwards")
    def type_text(args: Dict[str, Any]) -> str:
        from src.commands import keys
        text = str(args.get("text") or args.get("input") or "")
        err = keys.type_text(text)
        if err:
            return err
        if str(args.get("press_enter", "")).lower() in ("yes", "true", "1"):
            time.sleep(0.1)
            return keys.press("return") or "Typed it and pressed Return."
        return "Typed it."

    @tool("press_keys", "Press a key or shortcut.", keys="e.g. 'return', 'escape', 'command+s', 'command+shift+4'")
    def press_keys(args: Dict[str, Any]) -> str:
        from src.commands import keys as keyboard
        parts = [p.strip().lower() for p in re.split(r"[+\s]+", _arg(args, "keys", "key", "shortcut")) if p.strip()]
        if not parts:
            return "Give keys."
        alias = {"cmd": "command", "ctrl": "control", "alt": "option", "opt": "option", "enter": "return", "esc": "escape"}
        parts = [alias.get(p, p) for p in parts]
        mods = [p for p in parts[:-1] if p in ("command", "control", "option", "shift")]
        return keyboard.press(parts[-1], mods) or f"Pressed {'+'.join(parts)}."

    @tool("clipboard_read", "Read the text on the clipboard.")
    def clipboard_read(args: Dict[str, Any]) -> str:
        text = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=3).stdout
        return text[:4000] or "The clipboard is empty."

    @tool("clipboard_write", "Put text on the clipboard (good for code, links and long answers the user can paste).", text="text to copy")
    def clipboard_write(args: Dict[str, Any]) -> str:
        subprocess.run(["pbcopy"], input=str(args.get("text") or args.get("input") or "").encode("utf-8"), timeout=3)
        return "Copied to the clipboard."

    # ── Memory ──

    @tool("remember", "Save a durable fact about the user or their preferences for future conversations.", fact="one short sentence")
    def remember(args: Dict[str, Any]) -> str:
        fact = _arg(args, "fact", "text")
        if not fact:
            return "Give a fact."
        workspace.remember(fact)
        return "Saved to memory."

    @tool("memory_search", "Search saved memory and past conversation logs.", query="keywords")
    def memory_search(args: Dict[str, Any]) -> str:
        return "\n".join(workspace.search(_arg(args, "query", "keywords"))) or "Nothing in memory about that."

    # ── Scheduling ──

    @tool("schedule_task", "Run a task later or on a schedule. The task is any request Aven can do; it is carried out "
          "and the result spoken at that time.",
          task="what to do, e.g. 'tell me the weather and my calendar'",
          when="'in 20 minutes', 'at 17:30', 'every day at 09:00', 'every 2 hours'")
    def schedule_task(args: Dict[str, Any]) -> str:
        from src.commands import schedule
        task, when = _arg(args, "task", "prompt", "command"), _arg(args, "when", "time", "schedule")
        if not task or not when:
            return "Give both task and when."
        return schedule.create(services, task, when)

    @tool("list_tasks", "List reminders and scheduled tasks.")
    def list_tasks(args: Dict[str, Any]) -> str:
        scheduler = getattr(services, "scheduler", None)
        if scheduler is None:
            return "The scheduler is not available."
        rows = [t for t in scheduler.list_tasks() if t["enabled"]]
        return "\n".join(f"{t['name']} — next {t['next_run']} ({t['interval']})" for t in rows) or "Nothing is scheduled."

    @tool("cancel_task", "Cancel a reminder or scheduled task by (part of) its name.", name="words from the task's name")
    def cancel_task(args: Dict[str, Any]) -> str:
        scheduler = getattr(services, "scheduler", None)
        if scheduler is None:
            return "The scheduler is not available."
        return "Cancelled." if scheduler.cancel_task(_arg(args, "name", "task")) else "No task matches that name."

    # ── People ──

    @tool("send_message", "Send a message to one of the user's contacts (the user confirms before it is sent).",
          contact="contact name", text="the message", platform="whatsapp | telegram | discord | imessage (optional)")
    def send_message(args: Dict[str, Any]) -> str:
        sender = getattr(services, "send_message", None)
        if sender is None:
            return "Messaging is not available."
        return sender(_arg(args, "contact", "to", "name"), _arg(args, "text", "message", "body"), _arg(args, "platform", default=""))

    @tool("ask_user", "Ask the user a question aloud and wait for their spoken answer.", question="the question")
    def ask_user(args: Dict[str, Any]) -> str:
        asker = getattr(services, "ask_user", None)
        if asker is None:
            return "The user cannot be asked right now; make a sensible assumption."
        answer = asker(_arg(args, "question", "text"))
        return f"The user said: {answer}" if answer else "The user did not answer; make a sensible assumption or stop."

    # ── Skills & misc ──

    @tool("read_skill", "Load the step-by-step instructions of a skill from the SKILLS list.", name="skill name")
    def read_skill(args: Dict[str, Any]) -> str:
        skill = skill_store.get(_arg(args, "name", "skill"))
        if skill is None:
            return f"No such skill. Available: {', '.join(skill_store.load()) or 'none'}."
        return f"SKILL {skill.name}\n{skill.body}"

    @tool("save_skill", "Save a new reusable skill (a workflow the user wants you to remember how to do).",
          name="short-kebab-name", description="one line: what it does and when to use it", steps="numbered steps in Markdown")
    def save_skill(args: Dict[str, Any]) -> str:
        name = re.sub(r"[^a-z0-9]+", "-", _arg(args, "name").lower()).strip("-")
        description, steps = _arg(args, "description"), str(args.get("steps") or args.get("body") or "").strip()
        if not name or not description or not steps:
            return "Give name, description and steps."
        folder = workspace.root() / "skills" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {description}\n---\n\n{steps}\n", encoding="utf-8")
        return f"Saved the skill {name}."

    @tool("wait", "Pause for a few seconds (for an app or page to finish loading).", seconds="1 to 30")
    def wait(args: Dict[str, Any]) -> str:
        try:
            seconds = float(_arg(args, "seconds", default="2"))
        except ValueError:
            seconds = 2.0
        time.sleep(max(0.2, min(seconds, 30)))
        return "Waited."

    @tool("notify", "Show a macOS notification (use when the user may not be listening).", title="short title", message="the text")
    def notify(args: Dict[str, Any]) -> str:
        title, message = registry.as_quote(_arg(args, "title", default="Aven")), registry.as_quote(_arg(args, "message", "text"))
        ok, _ = registry.osa(f'display notification "{message}" with title "{title}"')
        return "Notification shown." if ok else "Could not show the notification."

    return {t.name: t for t in tools}
