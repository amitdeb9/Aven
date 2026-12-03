"""Clipboard commands: transform, count, encode, save, search and open what you copied."""

import base64
import json
import os
import re
import subprocess
import urllib.parse
from datetime import datetime
from typing import Callable, Optional

from src.commands.registry import Command, Context, add, command, sh

CAT = "Clipboard Tools"
_CLIP = r"(?:the |my |what is (?:in|on) (?:the |my )?)?(?:clipboard|copied text|what i copied|clipboard text|clipboard contents?)"


def paste() -> str:
    return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=3).stdout


def copy(text: str) -> None:
    subprocess.run(["pbcopy"], input=text.encode("utf-8"), timeout=3)


def _transform(id: str, help: str, phrases: list, example: str, fn: Callable[[str], str], done: str) -> None:
    def handler(ctx: Context, m: "re.Match") -> str:
        text = paste()
        if not text.strip():
            return "Your clipboard is empty."
        try:
            result = fn(text)
        except Exception:
            return "I couldn't do that with what's on your clipboard."
        copy(result)
        return done

    add(Command(f"clip.{id}", CAT, help, [re.compile(p) for p in phrases], handler, [example]))


def _sentence_case(text: str) -> str:
    return re.sub(r"(^\s*\w|[.!?]\s+\w)", lambda m: m.group(0).upper(), text.lower())


_transform("upper", "Make the clipboard text UPPERCASE",
           [rf"(?:make|convert|change|turn) {_CLIP} (?:to |into |in )?(?:upper ?case|all caps|capitals|caps)", rf"(?:upper ?case|capitali[sz]e all of) {_CLIP}",
            r"clipboard (?:to )?(?:upper ?case|all caps)"],
           "make the clipboard uppercase", str.upper, "Clipboard is now uppercase.")
_transform("lower", "Make the clipboard text lowercase",
           [rf"(?:make|convert|change|turn) {_CLIP} (?:to |into |in )?(?:lower ?case|small letters)", rf"lower ?case {_CLIP}", r"clipboard (?:to )?lower ?case"],
           "make the clipboard lowercase", str.lower, "Clipboard is now lowercase.")
_transform("title", "Make the clipboard text Title Case",
           [rf"(?:make|convert|change|turn) {_CLIP} (?:to |into |in )?title ?case", rf"(?:title ?case|capitali[sz]e) {_CLIP}", r"clipboard (?:to )?title ?case"],
           "make the clipboard title case", lambda t: t.title(), "Clipboard is now title case.")
_transform("sentence", "Make the clipboard text Sentence case",
           [rf"(?:make|convert|change|turn) {_CLIP} (?:to |into |in )?sentence ?case", rf"sentence ?case {_CLIP}"],
           "make the clipboard sentence case", _sentence_case, "Clipboard is now sentence case.")
_transform("trim", "Trim extra spaces and blank lines from the clipboard",
           [rf"(?:trim|clean|clean up|tidy|tidy up) {_CLIP}", rf"remove (?:extra |the )?(?:spaces|whitespace|blank lines)(?: from| in) {_CLIP}"],
           "clean up the clipboard",
           lambda t: "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in t.strip().splitlines() if line.strip()),
           "Clipboard cleaned up.")
_transform("one_line", "Join the clipboard into a single line",
           [rf"(?:remove|strip) (?:the )?(?:line ?breaks|new ?lines)(?: from| in) {_CLIP}", rf"(?:make|join|put) {_CLIP} (?:into |on |in )?(?:one|a single) line",
            rf"(?:flatten|join) {_CLIP}"],
           "remove line breaks from the clipboard", lambda t: re.sub(r"\s*\n\s*", " ", t.strip()), "Clipboard is now one line.")
_transform("sort", "Sort the clipboard's lines alphabetically",
           [rf"sort (?:the lines (?:in|of|on) )?{_CLIP}(?: alphabetically| lines)?", rf"alphabeti[sz]e {_CLIP}"],
           "sort the clipboard", lambda t: "\n".join(sorted(t.splitlines(), key=str.lower)), "Clipboard lines sorted.")
_transform("dedupe", "Remove duplicate lines from the clipboard",
           [rf"(?:remove|delete|strip) (?:the )?duplicates?(?: lines)?(?: from| in) {_CLIP}", rf"(?:dedupe|de-?duplicate|unique) {_CLIP}"],
           "remove duplicates from the clipboard", lambda t: "\n".join(dict.fromkeys(t.splitlines())), "Removed duplicate lines.")
_transform("reverse_lines", "Reverse the order of the clipboard's lines",
           [rf"reverse (?:the lines (?:in|of|on) )?{_CLIP}(?: lines)?"],
           "reverse the clipboard lines", lambda t: "\n".join(reversed(t.splitlines())), "Clipboard lines reversed.")
_transform("plain", "Strip formatting from the clipboard (plain text)",
           [rf"(?:make|convert|turn) {_CLIP} (?:to |into )?plain(?: text)?", rf"(?:remove|strip|clear) (?:the )?(?:formatting|styles?)(?: from| in| of) {_CLIP}",
            r"(?:copy|paste) as plain text", r"plain text clipboard"],
           "remove formatting from the clipboard", lambda t: t, "Clipboard is now plain text.")
_transform("b64_encode", "Base64-encode the clipboard",
           [rf"(?:base ?64 )?encode {_CLIP}(?: (?:to|as|in) base ?64)?", rf"base ?64 {_CLIP}", rf"convert {_CLIP} to base ?64"],
           "base64 encode the clipboard", lambda t: base64.b64encode(t.encode("utf-8")).decode("ascii"), "Clipboard encoded as base 64.")
_transform("b64_decode", "Base64-decode the clipboard",
           [rf"(?:base ?64 )?decode {_CLIP}(?: from base ?64)?", rf"decode base ?64(?: (?:from|in|on) {_CLIP})?"],
           "base64 decode the clipboard", lambda t: base64.b64decode(t.strip() + "=" * (-len(t.strip()) % 4)).decode("utf-8"),
           "Clipboard decoded.")
_transform("url_encode", "URL-encode the clipboard",
           [rf"url ?encode {_CLIP}", rf"(?:percent|uri) ?encode {_CLIP}"],
           "url encode the clipboard", lambda t: urllib.parse.quote(t.strip(), safe=""), "Clipboard URL encoded.")
_transform("url_decode", "URL-decode the clipboard",
           [rf"url ?decode {_CLIP}", rf"(?:percent|uri) ?decode {_CLIP}"],
           "url decode the clipboard", lambda t: urllib.parse.unquote(t.strip()), "Clipboard URL decoded.")
_transform("json_format", "Pretty-print JSON on the clipboard",
           [rf"(?:format|pretty ?print|prettify|beautify|indent)(?: the)? json(?: (?:in|on|from) {_CLIP})?", rf"(?:format|prettify|beautify) {_CLIP} as json"],
           "format the json on my clipboard", lambda t: json.dumps(json.loads(t), indent=2, ensure_ascii=False), "JSON formatted.")
_transform("json_minify", "Minify JSON on the clipboard",
           [rf"(?:minify|compact|compress)(?: the)? json(?: (?:in|on|from) {_CLIP})?"],
           "minify the json on my clipboard", lambda t: json.dumps(json.loads(t), separators=(",", ":"), ensure_ascii=False), "JSON minified.")
_transform("slug", "Turn the clipboard into a URL slug",
           [rf"(?:slugify|make a slug (?:from|of)) {_CLIP}", rf"(?:convert|turn|make) {_CLIP} (?:to|into) (?:a )?(?:slug|kebab ?case)"],
           "slugify the clipboard", lambda t: re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-"), "Clipboard is now a slug.")
_transform("snake", "Turn the clipboard into snake_case",
           [rf"(?:convert|turn|make) {_CLIP} (?:to|into) snake ?case", rf"snake ?case {_CLIP}"],
           "convert the clipboard to snake case", lambda t: re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_"), "Clipboard is now snake case.")
_transform("camel", "Turn the clipboard into camelCase",
           [rf"(?:convert|turn|make) {_CLIP} (?:to|into) camel ?case", rf"camel ?case {_CLIP}"],
           "convert the clipboard to camel case",
           lambda t: (lambda words: words[0].lower() + "".join(w.title() for w in words[1:]) if words else "")(re.findall(r"[A-Za-z0-9]+", t)),
           "Clipboard is now camel case.")
_transform("quote", "Wrap the clipboard in quotation marks",
           [rf"(?:quote|wrap) {_CLIP}(?: in quot(?:es|ation marks))?", rf"(?:put|add) (?:quotes|quotation marks) around {_CLIP}"],
           "put quotes around the clipboard", lambda t: f'"{t.strip()}"', "Added quotation marks.")
_transform("numbers_only", "Keep only the digits from the clipboard",
           [rf"(?:keep|extract|get) (?:only )?(?:the )?(?:numbers|digits)(?: only)?(?: from| in| on) {_CLIP}"],
           "extract the numbers from the clipboard", lambda t: " ".join(re.findall(r"-?\d+(?:\.\d+)?", t)), "Kept only the numbers.")
_transform("emails", "Extract email addresses from the clipboard",
           [rf"(?:extract|get|find|keep) (?:the |all )?(?:e-?mails?|e-?mail addresses)(?: from| in| on) {_CLIP}"],
           "extract emails from the clipboard", lambda t: "\n".join(dict.fromkeys(re.findall(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+", t))), "Copied the email addresses.")
_transform("links", "Extract links from the clipboard",
           [rf"(?:extract|get|find|keep) (?:the |all )?(?:links|urls)(?: from| in| on) {_CLIP}"],
           "extract links from the clipboard", lambda t: "\n".join(dict.fromkeys(re.findall(r"https?://[^\s<>\"')]+", t))), "Copied the links.")


@command("clip.count", CAT, "Count words, characters and lines on the clipboard",
         [rf"(?:count|how many) (?:the )?(?P<what>words|characters|letters|lines|chars)(?: are)? (?:in|on|of) {_CLIP}", rf"(?:word|character|line) count(?: (?:of|for|in|on) {_CLIP})?",
          rf"how (?:long|big) is {_CLIP}"],
         ["how many words are in my clipboard", "word count"])
def _count(ctx: Context, m: "re.Match") -> str:
    text = paste()
    if not text.strip():
        return "Your clipboard is empty."
    return f"The clipboard has {len(text.split())} words, {len(text)} characters and {len(text.splitlines()) or 1} lines."


@command("clip.search", CAT, "Search the web for what's on the clipboard",
         [rf"(?:search|google|look up|find)(?: for| the web for| online for)? {_CLIP}", rf"(?:search|google) (?:it|this|that)", rf"web search {_CLIP}"],
         ["google my clipboard"])
def _search(ctx: Context, m: "re.Match") -> str:
    text = paste().strip()
    if not text:
        return "Your clipboard is empty."
    sh(["open", "https://www.google.com/search?q=" + urllib.parse.quote_plus(text[:300])])
    return "Searching for what you copied."


@command("clip.open_link", CAT, "Open the link that's on the clipboard",
         [rf"open (?:the )?(?:link|url|address|website)(?: (?:in|on|from) {_CLIP}| i copied)", rf"open {_CLIP}(?: link| url)?", r"(?:go to|open) (?:the )?copied (?:link|url)"],
         ["open the link in my clipboard"])
def _open_link(ctx: Context, m: "re.Match") -> str:
    text = paste().strip()
    hit = re.search(r"https?://[^\s<>\"')]+", text) or re.search(r"\b(?:[a-z0-9\-]+\.)+[a-z]{2,}(?:/\S*)?", text, flags=re.IGNORECASE)
    if not hit:
        return "There's no link on your clipboard."
    url = hit.group(0)
    sh(["open", url if url.startswith("http") else "https://" + url])
    return "Opening the copied link."


@command("clip.save_file", CAT, "Save the clipboard text to a file on the Desktop",
         [rf"save {_CLIP} (?:to|as|in|into) (?:a )?(?:text )?file(?: on (?:the |my )?desktop)?", rf"(?:export|write|dump) {_CLIP}(?: to (?:a )?file)?"],
         ["save the clipboard to a file"])
def _save_file(ctx: Context, m: "re.Match") -> str:
    text = paste()
    if not text.strip():
        return "Your clipboard is empty."
    path = os.path.join(os.path.expanduser("~/Desktop"), f"Clipboard_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return f"Saved the clipboard to {os.path.basename(path)} on your Desktop."


@command("clip.translate", CAT, "Translate the clipboard text",
         [rf"translate {_CLIP} (?:to|into|in) (?P<lang>[a-z]+)"], ["translate my clipboard to french"], needs="internet")
def _translate(ctx: Context, m: "re.Match") -> str:
    from src.commands.knowledge import LANGUAGES, translate
    lang = m.group("lang")
    if lang not in LANGUAGES:
        return f"I don't know the language {lang}."
    text = paste().strip()
    if not text:
        return "Your clipboard is empty."
    result = translate(text[:450], lang)
    if not result:
        return "I couldn't translate that right now."
    copy(result)
    return f"Translated to {lang.title()} and copied: {result[:200]}"


@command("clip.define", CAT, "Define the word on the clipboard",
         [rf"define {_CLIP}", rf"what does {_CLIP} mean", r"define (?:this|that)(?: word)?"], ["define my clipboard"], needs="internet")
def _define(ctx: Context, m: "re.Match") -> str:
    word = paste().strip().split()
    if not word:
        return "Your clipboard is empty."
    from src.commands import registry
    return registry.run_text(f"define {re.sub(r'[^a-zA-Z-]', '', word[0])}", ctx.services) or "I couldn't define that."


@command("clip.calculate", CAT, "Work out the sum on the clipboard",
         [rf"(?:calculate|compute|evaluate|solve|work out) {_CLIP}", rf"(?:add up|sum|total) (?:the numbers (?:in|on) )?{_CLIP}"],
         ["add up the numbers on my clipboard"])
def _calculate(ctx: Context, m: "re.Match") -> str:
    text = paste().strip()
    if not text:
        return "Your clipboard is empty."
    if re.search(r"add up|sum|total", m.group(0)):
        numbers = [float(n.replace(",", "")) for n in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)]
        return f"The {len(numbers)} numbers add up to {sum(numbers):,.2f}." if numbers else "I found no numbers there."
    expr = text.replace("×", "*").replace("÷", "/").replace("^", "**").replace(",", "")
    if not re.fullmatch(r"[0-9.+\-*/() %\s]+", expr):
        return "That doesn't look like a sum."
    try:
        value = eval(expr, {"__builtins__": {}}, {})  # digits and operators only (checked above)
    except Exception:
        return "I couldn't work that out."
    return f"The answer is {value:,.4f}".rstrip("0").rstrip(".") + "."


def _copy_value(id: str, help: str, phrases: list, example: str, value: Callable[[], Optional[str]], label: str) -> None:
    def handler(ctx: Context, m: "re.Match") -> str:
        text = value()
        if not text:
            return f"I couldn't get {label}."
        copy(text)
        return f"Copied {label}: {text}."

    add(Command(f"clip.copy_{id}", CAT, help, [re.compile(p) for p in phrases], handler, [example]))


def _local_ip() -> Optional[str]:
    for device in ("en0", "en1"):
        ok, out = sh(["ipconfig", "getifaddr", device])
        if ok and out:
            return out
    return None


_copy_value("date", "Copy today's date", [r"copy (?:the |todays |today s )?date(?: today)?"], "copy today's date",
            lambda: datetime.now().strftime("%Y-%m-%d"), "today's date")
_copy_value("time", "Copy the current time", [r"copy (?:the )?(?:current )?time"], "copy the time",
            lambda: datetime.now().strftime("%H:%M"), "the time")
_copy_value("datetime", "Copy a date-and-time stamp", [r"copy (?:the |a )?(?:date and time|timestamp|time ?stamp)"], "copy a timestamp",
            lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "a timestamp")
_copy_value("ip", "Copy this Mac's local IP address", [r"copy (?:my |the )?(?:local )?ip(?: address)?"], "copy my ip address", _local_ip, "your IP address")
_copy_value("path", "Copy the path of the file selected in Finder",
            [r"copy (?:the |this )?(?:file |folder )?path(?: of (?:the |this )?(?:selected )?(?:file|folder))?"], "copy the file path",
            lambda: (lambda r: r.stdout.strip() if r.returncode == 0 else None)(subprocess.run(
                ["osascript", "-e", 'tell application "Finder" to get POSIX path of ((item 1 of (get selection)) as alias)'],
                capture_output=True, text=True, timeout=6)), "the file path")
