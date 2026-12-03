"""Keyboard commands: shortcuts, single keys, key combos and typing (need Mac Control permission)."""

import re
import subprocess
import time
from typing import List, Optional, Sequence

from src.commands.registry import (
    NEEDS_ACCESS, NUM, Command, Context, add, as_quote, command, osa, permission_hint, to_number,
)

CAT = "Keyboard & Shortcuts"

_MODS = {
    "command": "command down", "cmd": "command down",
    "control": "control down", "ctrl": "control down",
    "option": "option down", "alt": "option down",
    "shift": "shift down",
}

# Keys that have no character: AppleScript `key code`
KEY_CODES = {
    "return": 36, "enter": 36, "tab": 48, "space": 49, "spacebar": 49, "delete": 51, "backspace": 51,
    "escape": 53, "esc": 53, "left": 123, "right": 124, "down": 125, "up": 126,
    "home": 115, "end": 119, "page up": 116, "page down": 121, "forward delete": 117,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100,
    "f9": 101, "f10": 109, "f11": 103, "f12": 111,
}
_SPOKEN_KEYS = {
    "plus": "+", "minus": "-", "dash": "-", "equals": "=", "equal": "=", "comma": ",", "period": ".",
    "dot": ".", "slash": "/", "backslash": "\\", "semicolon": ";", "quote": "'", "tilde": "`",
    "backtick": "`", "left bracket": "[", "right bracket": "]",
}


def press(key: str, mods: Sequence[str] = (), times: int = 1) -> str:
    """Press a key (character or named key) with modifiers; "" on success, else a spoken reason."""
    key = key.strip().lower()
    using = ""
    if mods:
        using = " using {" + ", ".join(_MODS[m] for m in mods) + "}"
    if key in KEY_CODES:
        stroke = f"key code {KEY_CODES[key]}{using}"
    else:
        char = _SPOKEN_KEYS.get(key, key)
        if len(char) != 1:
            return f"I don't know the key {key}."
        stroke = f'keystroke "{as_quote(char)}"{using}'
    body = stroke if times <= 1 else f"repeat {min(times, 50)} times\n{stroke}\ndelay 0.03\nend repeat"
    ok, out = osa(f'tell application "System Events"\n{body}\nend tell')
    if ok:
        return ""
    return permission_hint(out) or NEEDS_ACCESS


def type_text(text: str) -> str:
    """Type text into the frontmost app; "" on success."""
    if not text:
        return "What should I type?"
    if text.isascii():
        ok, out = osa(f'tell application "System Events" to keystroke "{as_quote(text)}"', timeout=15)
        return "" if ok else (permission_hint(out) or NEEDS_ACCESS)
    # Keystroke can't type every script (Bangla, emoji): paste it, then put the clipboard back
    old = subprocess.run(["pbpaste"], capture_output=True, timeout=2).stdout
    subprocess.run(["pbcopy"], input=text.encode("utf-8"), timeout=2)
    time.sleep(0.05)
    err = press("v", ["command"])
    time.sleep(0.25)
    subprocess.run(["pbcopy"], input=old, timeout=2)
    return err


def _shortcut(id: str, help: str, patterns: List[str], examples: List[str], key: str,
              mods: Sequence[str] = (), say: str = "Done.") -> None:
    def handler(ctx: Context, m: "re.Match", key=key, mods=mods, say=say) -> str:
        return press(key, mods) or say
    add(Command(f"keys.{id}", CAT, help, [re.compile(p) for p in patterns], handler, examples,
                needs="accessibility"))


_IT = r"(?: that| this| it)?"

# ── Editing ──
_shortcut("copy", "Copy the selection (⌘C)", [rf"copy{_IT}", r"copy (?:the )?(?:selection|selected text)"], ["copy", "copy that"], "c", ["command"], "Copied.")
_shortcut("paste", "Paste (⌘V)", [rf"paste{_IT}", r"paste (?:it )?here"], ["paste", "paste it here"], "v", ["command"], "Pasted.")
_shortcut("cut", "Cut the selection (⌘X)", [rf"cut{_IT}", r"cut (?:the )?(?:selection|selected text)"], ["cut", "cut that"], "x", ["command"], "Cut.")
_shortcut("undo", "Undo (⌘Z)", [rf"undo{_IT}", r"undo (?:the )?last (?:thing|action|change)"], ["undo", "undo that"], "z", ["command"], "Undone.")
_shortcut("redo", "Redo (⇧⌘Z)", [rf"redo{_IT}"], ["redo"], "z", ["command", "shift"], "Redone.")
_shortcut("select_all", "Select everything (⌘A)", [r"select (?:all|everything)(?: text)?"], ["select all"], "a", ["command"], "Selected all.")
_shortcut("save", "Save the document (⌘S)", [r"save(?: (?:this|the|it|my))?(?: (?:file|document|work|changes))?"], ["save", "save the file"], "s", ["command"], "Saved.")
_shortcut("save_as", "Save as… (⇧⌘S)", [r"save (?:it |this )?as(?: a)?(?: new)?(?: file| copy)?"], ["save as"], "s", ["command", "shift"], "Save as.")
_shortcut("find", "Find in the page or document (⌘F)", [r"(?:find|search) (?:on|in) (?:this |the )?(?:page|document|file)", r"open find", r"find text"], ["find on page", "open find"], "f", ["command"], "Find is open.")
_shortcut("print", "Print (⌘P)", [r"print(?: (?:this|the|it))?(?: (?:page|document|file))?"], ["print", "print this page"], "p", ["command"], "Print dialog is open.")
_shortcut("bold", "Bold (⌘B)", [r"(?:make (?:it |this |that )?)?bold(?: text)?"], ["bold", "make it bold"], "b", ["command"], "Bold.")
_shortcut("italic", "Italic (⌘I)", [r"(?:make (?:it |this |that )?)?italics?(?: text)?"], ["italic", "make it italic"], "i", ["command"], "Italic.")
_shortcut("underline", "Underline (⌘U)", [r"(?:make (?:it |this |that )?)?underlined?(?: text)?", r"underline (?:it|this|that)"], ["underline", "underline that"], "u", ["command"], "Underlined.")
_shortcut("delete_word", "Delete the previous word (⌥⌫)", [r"delete (?:the )?(?:last |previous )?word"], ["delete word", "delete the last word"], "delete", ["option"], "Deleted.")
_shortcut("delete_line", "Delete to the start of the line (⌘⌫)", [r"delete (?:the |this )?line", r"clear (?:the |this )?line"], ["delete line"], "delete", ["command"], "Deleted.")
_shortcut("line_start", "Jump to the start of the line (⌘←)", [r"(?:go|jump|move) to (?:the )?(?:start|beginning) of (?:the )?line"], ["go to start of line"], "left", ["command"], "Done.")
_shortcut("line_end", "Jump to the end of the line (⌘→)", [r"(?:go|jump|move) to (?:the )?end of (?:the )?line"], ["go to end of line"], "right", ["command"], "Done.")
_shortcut("new_line", "Start a new line (Return)", [r"new ?line", r"next line"], ["new line"], "return", (), "New line.")
_shortcut("emoji", "Open the emoji picker (⌃⌘Space)", [r"(?:open |show )?(?:the )?emoji(?:s)?(?: picker| keyboard| panel)?"], ["emoji picker", "show emojis"], "space", ["control", "command"], "Emoji picker.")

# ── Windows & apps ──
_shortcut("new_window", "Open a new window (⌘N)", [r"(?:open |make |create )?(?:a )?new window"], ["new window", "open a new window"], "n", ["command"], "New window.")
_shortcut("new_document", "Create a new document (⌘N)", [r"(?:open |make |create )?(?:a )?new document"], ["new document"], "n", ["command"], "New document.")
_shortcut("private_window", "Open a private / incognito window (⇧⌘N)", [r"(?:open |start )?(?:a )?(?:new )?(?:private|incognito) (?:window|tab|mode|browsing)", r"go incognito"], ["incognito window", "open a private window"], "n", ["command", "shift"], "Private window.")
_shortcut("close_all_windows", "Close every window of the app (⌥⌘W)", [r"close all (?:the )?(?:windows|tabs)"], ["close all windows"], "w", ["command", "option"], "Closed all windows.")
_shortcut("hide_app", "Hide the current app (⌘H)", [r"hide (?:this |the |current )?(?:app|application|window)", r"hide (?:it|this)"], ["hide this app", "hide it"], "h", ["command"], "Hidden.")
_shortcut("minimize_all", "Minimize all windows of the app (⌥⌘M)", [r"minimi[sz]e (?:all|everything)(?: windows)?"], ["minimize all windows"], "m", ["command", "option"], "Minimized.")
_shortcut("next_window", "Switch to the app's next window (⌘`)", [r"(?:next|switch|cycle) window", r"other window"], ["next window"], "`", ["command"], "Next window.")
_shortcut("app_settings", "Open the current app's settings (⌘,)", [r"(?:open |show )?(?:the |this )?app(?:lication)? (?:settings|preferences)", r"(?:open |show )?preferences"], ["app settings", "open preferences"], ",", ["command"], "Settings.")
_shortcut("spotlight", "Open Spotlight search (⌘Space)", [r"(?:open |show )?spotlight(?: search)?"], ["spotlight", "open spotlight"], "space", ["command"], "Spotlight.")
_shortcut("force_quit_menu", "Open the Force Quit window (⌥⌘Esc)", [r"(?:open |show )?(?:the )?force quit(?: menu| window| dialog)?"], ["force quit menu"], "escape", ["command", "option"], "Force quit window.")
_shortcut("app_windows", "Show all windows of this app (⌃↓)", [r"(?:show |open )?(?:app |application )(?:windows|expose)", r"show (?:all )?(?:this app s |the app s )?windows"], ["app windows", "show all windows"], "down", ["control"], "App windows.")
_shortcut("open_file", "Open a file (⌘O)", [r"open (?:a |the )?file(?: dialog| picker)?"], ["open file"], "o", ["command"], "Open dialog.")
_shortcut("screen_recording", "Open the screenshot & screen recording toolbar (⇧⌘5)", [r"(?:start |open |begin )?(?:a )?(?:screen recording|record (?:the |my )?screen)(?: toolbar)?", r"screen ?record(?:er)?"], ["record my screen", "screen recording"], "5", ["command", "shift"], "Recording toolbar is open. Choose record and click start.")

# ── Browser ──
_shortcut("address_bar", "Focus the address bar (⌘L)", [r"(?:go to |focus |select |click )?(?:the )?(?:address|url|search) bar"], ["address bar"], "l", ["command"], "Address bar.")
_shortcut("bookmark", "Bookmark this page (⌘D)", [r"bookmark(?: (?:this|the))?(?: page| site| tab)?", r"add (?:a )?bookmark"], ["bookmark this page"], "d", ["command"], "Bookmark.")
_shortcut("history", "Open browser history (⌘Y)", [r"(?:open |show )?(?:my |the )?(?:browser |browsing )?history"], ["show history", "open browser history"], "y", ["command"], "History.")
_shortcut("dev_tools", "Open developer tools (⌥⌘I)", [r"(?:open |show )?(?:the )?(?:developer|dev) tools", r"(?:open |show )?(?:the )?inspector", r"inspect (?:element|the page|this page)"], ["developer tools", "open dev tools"], "i", ["command", "option"], "Developer tools.")
_shortcut("view_source", "View the page source (⌥⌘U)", [r"(?:view|show) (?:the )?(?:page )?source(?: code)?"], ["view source"], "u", ["command", "option"], "Page source.")
_shortcut("hard_refresh", "Reload ignoring the cache (⇧⌘R)", [r"hard (?:refresh|reload)", r"(?:refresh|reload) (?:without|ignoring) (?:the )?cache"], ["hard refresh"], "r", ["command", "shift"], "Reloaded.")
_shortcut("stop_loading", "Stop the page loading (⌘.)", [r"stop (?:loading|the page)"], ["stop loading"], ".", ["command"], "Stopped.")
_shortcut("zoom_in", "Zoom in (⌘+)", [r"zoom in", r"(?:make (?:it|the text) )?(?:bigger|larger)", r"increase (?:the )?(?:font|text) size"], ["zoom in", "make it bigger"], "=", ["command"], "Zoomed in.")
_shortcut("zoom_out", "Zoom out (⌘−)", [r"zoom out", r"(?:make (?:it|the text) )?smaller", r"decrease (?:the )?(?:font|text) size"], ["zoom out", "make it smaller"], "-", ["command"], "Zoomed out.")
_shortcut("zoom_reset", "Reset zoom to actual size (⌘0)", [r"(?:reset zoom|actual size|zoom reset|normal size|default zoom)"], ["actual size", "reset zoom"], "0", ["command"], "Actual size.")
_shortcut("first_tab", "Go to the first tab (⌘1)", [r"(?:go to |switch to )?(?:the )?first tab"], ["first tab"], "1", ["command"], "First tab.")
_shortcut("final_tab", "Go to the last tab (⌘9)", [r"(?:go to |switch to )(?:the )?(?:last|final) tab", r"final tab"], ["go to the last tab"], "9", ["command"], "Last tab.")
_shortcut("close_tab", "Close the current tab (⌘W)", [r"close (?:this |the |current )?tab"], ["close tab"], "w", ["command"], "Tab closed.")
_shortcut("browser_downloads", "Open Safari's downloads list (⌥⌘L)", [r"(?:open |show )?(?:the )?browser downloads", r"show downloads (?:list|popover)"], ["browser downloads"], "l", ["command", "option"], "Downloads.")

# ── Scrolling & navigation ──
_shortcut("scroll_top", "Scroll to the top (⌘↑)", [r"(?:scroll|go|jump) (?:back )?to (?:the )?(?:very )?top(?: of (?:the )?page)?", r"top of (?:the )?page"], ["scroll to the top"], "up", ["command"], "Top of the page.")
_shortcut("scroll_bottom", "Scroll to the bottom (⌘↓)", [r"(?:scroll|go|jump) to (?:the )?(?:very )?(?:bottom|end)(?: of (?:the )?page)?", r"bottom of (?:the )?page"], ["scroll to the bottom"], "down", ["command"], "Bottom of the page.")
_shortcut("next_field", "Move to the next field (Tab)", [r"next (?:field|box|input)"], ["next field"], "tab", (), "Next field.")
_shortcut("previous_field", "Move to the previous field (⇧Tab)", [r"(?:previous|last|prev) (?:field|box|input)"], ["previous field"], "tab", ["shift"], "Previous field.")


# ── Single keys, combos and typing ──

_KEY_NAMES = "|".join(sorted((re.escape(k) for k in list(KEY_CODES) + list(_SPOKEN_KEYS)), key=len, reverse=True))
_TIMES = rf"(?: (?P<times>{NUM}) times| (?P<twice>twice)| (?P<thrice>three times|thrice))?"


@command("keys.press_key", CAT, "Press a single key, optionally several times",
         [rf"(?:press|hit|tap|push)(?: the)? (?P<key>{_KEY_NAMES}|[a-z0-9])(?: key| button| arrow)?{_TIMES}",
          rf"(?P<key>{_KEY_NAMES})(?: key)?{_TIMES}"],
         ["press enter", "press escape", "hit tab twice", "press down 3 times"], needs="accessibility",
         when=lambda m: m.group("key") not in ("up", "down", "left", "right", "home", "end", "space", "dot", "period",
                                               "quote", "dash", "minus", "plus", "comma", "slash", "equal", "equals")
         or m.group(0).startswith(("press", "hit", "tap", "push")))
def _press_key(ctx: Context, m: "re.Match") -> str:
    times = 1
    if m.group("times"):
        times = int(to_number(m.group("times")) or 1)
    elif m.group("twice"):
        times = 2
    elif m.group("thrice"):
        times = 3
    key = m.group("key")
    return press(key, (), times) or (f"Pressed {key}." if times == 1 else f"Pressed {key} {times} times.")


_MOD_WORD = r"(?:command|cmd|control|ctrl|option|alt|shift)"


@command("keys.combo", CAT, "Press any key combination",
         [rf"(?:press|hit|hold)(?: the)? (?P<mods>{_MOD_WORD}(?:(?: and| plus| \+)? {_MOD_WORD})*)(?: and| plus| \+)? (?P<key>{_KEY_NAMES}|[a-z0-9])(?: key)?"],
         ["press command shift p", "press control c", "press command and k"], needs="accessibility")
def _combo(ctx: Context, m: "re.Match") -> str:
    mods: List[str] = []
    for word in re.findall(_MOD_WORD, m.group("mods")):
        canonical = {"cmd": "command", "ctrl": "control", "alt": "option"}.get(word, word)
        if canonical not in mods:
            mods.append(canonical)
    key = m.group("key")
    return press(key, mods) or f"Pressed {' '.join(mods)} {key}."


def _spoken_text(ctx: Context, verbs: str) -> Optional[str]:
    """The words after "type"/"write" with their original capitals."""
    hit = re.search(rf"\b(?:{verbs})\s+(.+?)\s*$", ctx.text or "", flags=re.IGNORECASE | re.DOTALL)
    return hit.group(1).strip() if hit else None


@command("keys.type_and_enter", CAT, "Type text, then press Return",
         [r"(?:type|write|enter) (?P<text>.+?) and (?:then )?(?:press|hit) (?:enter|return)",
          r"(?:send|submit) (?:the )?text (?P<text>.+)"],
         ["type weather in dhaka and press enter"], needs="accessibility")
def _type_enter(ctx: Context, m: "re.Match") -> str:
    raw = _spoken_text(ctx, r"type|write|enter|send\s+(?:the\s+)?text|submit\s+(?:the\s+)?text") or m.group("text")
    text = re.sub(r"\s+and\s+(?:then\s+)?(?:press|hit)\s+(?:enter|return)\s*[.!]?$", "", raw, flags=re.IGNORECASE)
    err = type_text(text)
    if err:
        return err
    time.sleep(0.1)
    return press("return") or f"Typed {text} and pressed enter."


@command("keys.type", CAT, "Type text into the current app",
         [r"(?:type|type out|type in|enter text|input)(?: the (?:text|words?))? (?P<text>.+)"],
         ["type hello world", "type out see you tomorrow"], needs="accessibility")
def _type(ctx: Context, m: "re.Match") -> str:
    text = _spoken_text(ctx, r"type\s+out|type\s+in|type|enter\s+text|input") or m.group("text")
    text = re.sub(r"^(?:the\s+(?:text|words?)\s+)", "", text, flags=re.IGNORECASE)
    return type_text(text) or f"Typed {text}."


@command("keys.go_to_tab", CAT, "Jump to tab number 1–8 (⌘1…⌘8)",
         [r"(?:go to |switch to |open )?tab (?:number )?(?P<n>[1-8]|one|two|three|four|five|six|seven|eight)",
          r"(?:go to |switch to )(?:the )?(?P<ord>second|third|fourth|fifth|sixth|seventh|eighth) tab"],
         ["go to tab 3", "switch to the second tab"], needs="accessibility")
def _go_to_tab(ctx: Context, m: "re.Match") -> str:
    ordinals = {"second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8}
    groups = m.groupdict()
    n = ordinals[groups["ord"]] if groups.get("ord") else int(to_number(groups["n"]))
    return press(str(n), ["command"]) or f"Tab {n}."
