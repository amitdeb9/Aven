"""App commands: Calendar, Reminders, Notes, Mail, Contacts, Maps, FaceTime, Shortcuts, browser info."""

import re
import subprocess
import urllib.parse
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from src.commands.registry import Context, as_quote, command, osa, permission_hint, sh

CAT = "Apps: Calendar, Mail, Notes & More"


def _fail(out: str, fallback: str) -> str:
    return permission_hint(out) or fallback


# ── Calendar ──

def _events_script(day_offset: int) -> str:
    return f'''
set dayStart to (current date) + ({day_offset} * days)
set time of dayStart to 0
set dayEnd to dayStart + (1 * days)
set found to {{}}
tell application "Calendar"
    repeat with cal in calendars
        try
            set evs to (every event of cal whose start date ≥ dayStart and start date < dayEnd)
            repeat with ev in evs
                set h to hours of (start date of ev)
                set mi to minutes of (start date of ev)
                set end of found to ((h * 60 + mi) as string) & "|" & (summary of ev)
            end repeat
        end try
    end repeat
end tell
set AppleScript's text item delimiters to linefeed
return found as string'''


def _spoken_time(minutes: int) -> str:
    return (datetime(2000, 1, 1) + timedelta(minutes=minutes)).strftime("%I:%M %p").lstrip("0")


@command("apps.calendar_day", CAT, "Read today's or tomorrow's calendar events",
         [r"(?:what is|what do i have|anything|whats) on (?:my |the )?(?:calendar|schedule|agenda)(?: for)?(?: (?P<day>today|tomorrow))?",
          r"(?:check|read|show)(?: me)?(?: my| the)? (?:calendar|schedule|agenda)(?: for)?(?: (?P<day>today|tomorrow))?",
          r"(?:what are |do i have (?:any )?)(?:my )?(?:meetings|events|appointments)(?: do i have)?(?: (?:for )?(?P<day>today|tomorrow))?",
          r"what is my (?:schedule|agenda|day)(?: like)?(?: (?:for )?(?P<day>today|tomorrow))?",
          r"(?:my )?(?:schedule|agenda|calendar) (?:for )?(?P<day>today|tomorrow)"],
         ["what's on my calendar today", "do i have any meetings tomorrow"], needs="automation")
def _calendar_day(ctx: Context, m: "re.Match") -> str:
    day = m.groupdict().get("day") or "today"
    ok, out = osa(_events_script(1 if day == "tomorrow" else 0), timeout=25)
    if not ok:
        return _fail(out, "I couldn't read your calendar.")
    events: List[Tuple[int, str]] = []
    for line in out.splitlines():
        minute, _, title = line.partition("|")
        if minute.strip().isdigit() and title.strip():
            events.append((int(minute), title.strip()))
    if not events:
        return f"Nothing on your calendar {day}."
    events.sort()
    listing = "; ".join(f"{title} at {_spoken_time(minute)}" if minute else f"{title}, all day"
                        for minute, title in events[:6])
    count = len(events)
    return f"You have {count} event{'s' if count != 1 else ''} {day}: {listing}."


_TIME = r"(?P<h>\d{1,2})(?::(?P<mi>\d{2}))?\s*(?P<ap>am|pm|a\.m\.|p\.m\.)?"


def parse_clock(hour: str, minute: Optional[str], meridiem: Optional[str]) -> Tuple[int, int]:
    h, mi = int(hour), int(minute or 0)
    ap = (meridiem or "").replace(".", "")
    if ap == "pm" and h < 12:
        h += 12
    elif ap == "am" and h == 12:
        h = 0
    elif not ap and 1 <= h <= 6:      # "at 5" with no am/pm almost always means the afternoon
        h += 12
    return h % 24, mi % 60


@command("apps.calendar_add", CAT, "Add an event to Calendar",
         [rf"(?:add|create|schedule|make|put)(?: an?| a new)? (?:calendar )?(?:event|meeting|appointment)(?: called| named| for| titled)? (?P<title>.+?) (?P<day>today|tomorrow) at {_TIME}",
          rf"(?:add|create|schedule|make|put)(?: an?| a new)? (?:calendar )?(?:event|meeting|appointment) (?P<day>today|tomorrow) at {_TIME}(?: called| named| for| titled)? (?P<title>.+)",
          rf"(?:add|put) (?P<title>.+?) (?:to|on|in) (?:my |the )?calendar (?:for )?(?P<day>today|tomorrow) at {_TIME}"],
         ["add an event dentist tomorrow at 5 pm", "schedule a meeting team sync today at 3:30 pm"], needs="automation")
def _calendar_add(ctx: Context, m: "re.Match") -> str:
    hour, minute = parse_clock(m.group("h"), m.group("mi"), m.group("ap"))
    offset = 1 if m.group("day") == "tomorrow" else 0
    title = m.group("title").strip().title()
    script = f'''
set startDate to (current date) + ({offset} * days)
set time of startDate to ({hour} * hours + {minute} * minutes)
tell application "Calendar"
    set target to missing value
    repeat with cal in calendars
        if writable of cal then
            set target to cal
            exit repeat
        end if
    end repeat
    if target is missing value then error "no writable calendar"
    make new event at end of events of target with properties {{summary:"{as_quote(title)}", start date:startDate, end date:startDate + (1 * hours)}}
    return name of target
end tell'''
    ok, out = osa(script, timeout=20)
    if not ok:
        return _fail(out, "I couldn't add that to your calendar.")
    when = datetime(2000, 1, 1, hour, minute).strftime("%I:%M %p").lstrip("0")
    return f"Added {title} {m.group('day')} at {when} to your {out or 'calendar'} calendar."


# ── Reminders app ──

@command("apps.reminders_add", CAT, "Add an item to the Apple Reminders app",
         [r"add (?P<what>.+?) to (?:my |the )?(?:apple )?reminders(?: list| app)?",
          r"(?:create|make|add) (?:an? )?(?:apple |iphone |icloud )reminder(?: to| for| called)? (?P<what>.+)",
          r"put (?P<what>.+?) (?:in|on) (?:my |the )?(?:apple )?reminders(?: list| app)?"],
         ["add buy milk to my reminders", "create an apple reminder call the bank"], needs="automation")
def _reminders_add(ctx: Context, m: "re.Match") -> str:
    what = m.group("what").strip()
    ok, out = osa(f'tell application "Reminders" to make new reminder with properties {{name:"{as_quote(what.capitalize())}"}}', timeout=15)
    return f"Added {what} to Reminders." if ok else _fail(out, "I couldn't add that to Reminders.")


@command("apps.reminders_list", CAT, "Read open items from the Apple Reminders app",
         [r"(?:what is|what are|read|show|list|check)(?: me)?(?: on| in)?(?: my| the)? (?:apple |iphone |icloud )reminders(?: list| app)?",
          r"(?:read|show|list|check)(?: me)? (?:my )?reminders (?:app|list)", r"what is (?:on|in) my reminders(?: list| app)?"],
         ["read my apple reminders", "what is on my reminders list"], needs="automation")
def _reminders_list(ctx: Context, m: "re.Match") -> str:
    script = '''tell application "Reminders"
    set openItems to name of (every reminder whose completed is false)
end tell
set AppleScript's text item delimiters to linefeed
return openItems as string'''
    ok, out = osa(script, timeout=25)
    if not ok:
        return _fail(out, "I couldn't read Reminders.")
    items = [line.strip() for line in out.splitlines() if line.strip()]
    if not items:
        return "You have no open reminders in the Reminders app."
    more = f", and {len(items) - 6} more" if len(items) > 6 else ""
    return f"You have {len(items)} open reminders: {', '.join(items[:6])}{more}."


# ── Notes app ──

@command("apps.notes_create", CAT, "Create a note in the Apple Notes app",
         [r"(?:create|make|add|write|new)(?: an?| a new)? (?:apple |icloud )note(?: in notes)?(?: saying| that says| with| called| titled|:)? (?P<body>.+)",
          r"(?:create|make|add|write)(?: an?| a new)? note in (?:apple |the )?notes(?: app)?(?: saying| that says| with| called| titled)? (?P<body>.+)",
          r"(?:save|put|write) (?P<body>.+?) (?:in|to|into) (?:apple |the )notes(?: app)?"],
         ["create an apple note saying wifi password is on the router", "write a note in apple notes saying call sam"],
         needs="automation")
def _notes_create(ctx: Context, m: "re.Match") -> str:
    body = m.group("body").strip()
    title = body[:40].capitalize()
    html = f"<div><b>{title}</b></div><div>{body.capitalize()}</div>".replace('"', "&quot;")
    ok, out = osa(f'tell application "Notes" to make new note with properties {{body:"{as_quote(html)}"}}', timeout=15)
    return "Saved to Apple Notes." if ok else _fail(out, "I couldn't create the note.")


# ── Mail ──

@command("apps.mail_unread", CAT, "Count unread emails in the Mail app",
         [r"(?:do i have|have i got|any|check for)(?: any)? (?:new |unread )?(?:e-?mails?|mail|messages in mail)",
          r"(?:check|read)(?: my| the)? (?:e-?mails?|mail|inbox)", r"how many (?:unread |new )?(?:e-?mails?|mails?)(?: do i have)?",
          r"unread (?:e-?mails?|mail)(?: count)?"],
         ["do i have any new emails", "check my mail"], needs="automation")
def _mail_unread(ctx: Context, m: "re.Match") -> str:
    script = '''tell application "Mail"
    set n to unread count of inbox
    set subjects to {}
    if n > 0 then
        set unreadMessages to (messages of inbox whose read status is false)
        repeat with i from 1 to (count of unreadMessages)
            if i > 3 then exit repeat
            set msg to item i of unreadMessages
            set end of subjects to (extract name from sender of msg) & ": " & (subject of msg)
        end repeat
    end if
end tell
set AppleScript's text item delimiters to linefeed
return (n as string) & linefeed & (subjects as string)'''
    ok, out = osa(script, timeout=30)
    if not ok:
        return _fail(out, "I couldn't check Mail. Make sure the Mail app has an account set up.")
    lines = out.splitlines()
    count = int(lines[0]) if lines and lines[0].strip().isdigit() else 0
    if not count:
        return "No unread emails."
    latest = "; ".join(line.strip() for line in lines[1:4] if line.strip())
    return f"You have {count} unread email{'s' if count != 1 else ''}." + (f" Latest: {latest}." if latest else "")


@command("apps.mail_compose", CAT, "Start a new email",
         [r"(?:compose|write|draft|start|create|new|send)(?: an?| a new)? e-?mail(?: to (?P<to>[\w.+\-]+@[\w.\-]+|[\w ]+?))?(?: (?:about|regarding|with (?:the )?subject|subject) (?P<subject>.+))?",
          r"e-?mail (?P<to>[\w.+\-]+@[\w.\-]+|[\w ]+?)(?: (?:about|regarding) (?P<subject>.+))?"],
         ["compose an email", "email john about the meeting", "write an email to sam@example.com about lunch"])
def _mail_compose(ctx: Context, m: "re.Match") -> str:
    to = (m.groupdict().get("to") or "").strip()
    subject = (m.groupdict().get("subject") or "").strip()
    address = to if "@" in to else (_contact_value(to, "email") if to else "")
    query = urllib.parse.urlencode({"subject": subject.capitalize()}, quote_via=urllib.parse.quote) if subject else ""
    url = f"mailto:{urllib.parse.quote(address)}" + (f"?{query}" if query else "")
    sh(["open", url])
    who = f" to {to}" if to else ""
    note = "" if (address or not to) else " I couldn't find their address, so add it yourself."
    return f"Starting an email{who}.{note}"


# ── Contacts ──

def _contact_value(name: str, kind: str) -> str:
    """First phone number or email of the contact whose name contains `name` ("" when unknown)."""
    name = (name or "").strip()
    if not name:
        return ""
    prop = "phones" if kind == "phone" else "emails"
    script = f'''tell application "Contacts"
    set matches to (every person whose name contains "{as_quote(name)}")
    if (count of matches) is 0 then return ""
    set p to item 1 of matches
    if (count of {prop} of p) is 0 then return ""
    return (name of p) & "|" & (value of first item of {prop} of p)
end tell'''
    try:
        ok, out = osa(script, timeout=12)
    except subprocess.TimeoutExpired:
        return ""
    return out.partition("|")[2].strip() if ok and "|" in out else ""


@command("apps.contact_lookup", CAT, "Look up a phone number or email in Contacts",
         [r"what is (?P<name>[\w ]+?)(?: s)? (?P<kind>phone|mobile|cell|telephone)(?: number)?",
          r"what is (?P<name>[\w ]+?)(?: s)? (?P<kind>number|e-?mail)(?: address)?",
          r"(?:find|get|look up|show)(?: me)? (?P<name>[\w ]+?)(?: s)? (?P<kind>phone|mobile|number|e-?mail)(?: number| address)?",
          r"(?:find|look up|show)(?: me)? (?:the )?contact(?: for| of| called| named)? (?P<name>[\w ]+)"],
         ["what is john's phone number", "find sara's email"], needs="automation",
         when=lambda m: m.group("name").strip() not in ("my", "the", "a", "your", "this", "that", "my ip", "the phone", "my phone"))
def _contact_lookup(ctx: Context, m: "re.Match") -> str:
    name = m.group("name").strip()
    kind = "email" if "mail" in (m.groupdict().get("kind") or "") else "phone"
    value = _contact_value(name, kind)
    if not value and kind == "phone":
        value = _contact_value(name, "email")
        kind = "email" if value else kind
    if not value:
        return f"I couldn't find {name} in your contacts."
    spoken = " ".join(value) if kind == "phone" else value
    return f"{name.title()}'s {'number' if kind == 'phone' else 'email'} is {spoken}."


@command("apps.facetime", CAT, "Start a FaceTime call with a contact",
         [r"(?:facetime|face time)(?: (?P<mode>audio|video))?(?: call)?(?: with| to)? (?P<name>[\w ]+)"],
         ["facetime mom"], needs="automation")
def _facetime(ctx: Context, m: "re.Match") -> str:
    name = m.group("name").strip()
    target = _contact_value(name, "phone") or _contact_value(name, "email")
    if not target:
        return f"I couldn't find {name} in your contacts."
    scheme = "facetime-audio" if m.group("mode") == "audio" else "facetime"
    sh(["open", f"{scheme}://{urllib.parse.quote(target.replace(' ', ''))}"])
    return f"Calling {name} on FaceTime. Confirm the call on screen."


# ── Maps ──

@command("apps.maps_directions", CAT, "Get directions in Maps",
         [r"(?:get |give me |show (?:me )?)?directions (?:to|for) (?P<place>.+?)(?: from (?P<origin>.+))?",
          r"(?:navigate|take me|how do i get|route) to (?P<place>.+?)(?: from (?P<origin>.+))?",
          r"how (?:far|long)(?: is it| does it take)? to (?:get to |drive to |reach )?(?P<place>.+?)(?: from (?P<origin>.+))?"],
         ["directions to the airport", "navigate to central park from times square"])
def _maps_directions(ctx: Context, m: "re.Match") -> str:
    params = {"daddr": m.group("place")}
    if m.groupdict().get("origin"):
        params["saddr"] = m.group("origin")
    sh(["open", "maps://?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)])
    return f"Showing directions to {m.group('place')}."


@command("apps.maps_search", CAT, "Find a place in Maps",
         [r"(?:find|show|search for|where is the nearest|where is the closest|where can i find|look for)(?: me)?(?: an?| the| some)? (?P<what>.+?) (?:near me|nearby|near here|around here|close to me|in the area)",
          r"(?P<what>[\w ]+?) (?:near me|nearby|near here)",
          r"(?:show|find|open)(?: me)? (?P<what>.+?) (?:on|in)(?: the| apple)? maps?",
          r"(?:open )?maps? (?:for|of|to) (?P<what>.+)", r"where is (?:the )?(?:nearest|closest) (?P<what>.+)"],
         ["find coffee near me", "show paris on the map"])
def _maps_search(ctx: Context, m: "re.Match") -> str:
    what = m.group("what").strip()
    sh(["open", "maps://?q=" + urllib.parse.quote(what)])
    return f"Showing {what} in Maps."


# ── Shortcuts app ──

def _shortcut_names() -> List[str]:
    ok, out = sh(["shortcuts", "list"], timeout=10)
    return [line.strip() for line in out.splitlines() if line.strip()] if ok else []


@command("apps.shortcut_run", CAT, "Run one of your Shortcuts by name",
         [r"(?:run|start|launch|trigger|execute)(?: the| my)? shortcut(?: called| named)? (?P<name>.+)",
          r"(?:run|start|launch|trigger|execute)(?: the| my)? (?P<name>.+?) shortcut"],
         ["run the shortcut morning routine"])
def _shortcut_run(ctx: Context, m: "re.Match") -> str:
    wanted = re.sub(r"\W+", "", m.group("name").lower())
    names = _shortcut_names()
    real = next((n for n in names if re.sub(r"\W+", "", n.lower()) == wanted), None) or \
        next((n for n in names if wanted in re.sub(r"\W+", "", n.lower())), None)
    if not real:
        return f"I couldn't find a shortcut called {m.group('name')}."
    subprocess.Popen(["shortcuts", "run", real], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Running the shortcut {real}."


@command("apps.shortcut_list", CAT, "List your Shortcuts",
         [r"(?:list|show|what are|read)(?: me)?(?: my| the)? shortcuts", r"what shortcuts do i have"], ["list my shortcuts"])
def _shortcut_list(ctx: Context, m: "re.Match") -> str:
    names = _shortcut_names()
    if not names:
        return "You have no shortcuts yet. Create one in the Shortcuts app."
    return f"You have {len(names)} shortcuts: {', '.join(names[:8])}."


# ── Browser info ──

def browser_tab() -> Tuple[str, str]:
    """(url, title) of the front tab in Safari or a Chromium browser; ("", "") when unknown."""
    from src.commands.system import frontmost_app, running_apps
    chromium = ("Google Chrome", "Brave Browser", "Microsoft Edge", "Arc", "Vivaldi", "Chromium")
    front = frontmost_app()
    open_apps = running_apps()
    order = [front] + [a for a in ("Safari",) + chromium if a != front and a in open_apps]
    for app in order:
        if app == "Safari":
            script = 'tell application "Safari" to return (URL of current tab of front window) & "\n" & (name of current tab of front window)'
        elif app in chromium:
            script = f'tell application "{app}" to return (URL of active tab of front window) & "\n" & (title of active tab of front window)'
        else:
            continue
        try:
            ok, out = osa(script, timeout=5)
        except subprocess.TimeoutExpired:
            continue
        if ok and out:
            url, _, title = out.partition("\n")
            return url.strip(), title.strip()
    return "", ""


@command("apps.browser_url", CAT, "Tell which web page is open",
         [r"(?:what|which) (?:page|site|website|web page|url|link) (?:is this|am i on|is open)", r"what is (?:this|the current) (?:page|site|website|url|link)",
          r"(?:read|say|tell me) (?:the )?(?:page title|url|link|title of (?:this|the) page)"],
         ["what page am i on"], needs="automation")
def _browser_url(ctx: Context, m: "re.Match") -> str:
    url, title = browser_tab()
    if not url:
        return "I couldn't read the browser. Open Safari or Chrome first."
    host = urllib.parse.urlsplit(url).netloc.replace("www.", "")
    return f"You're on {title or host}, at {host}."


@command("apps.browser_copy_url", CAT, "Copy the current page's link",
         [r"copy (?:the |this |page )?(?:url|link|address)(?: of (?:this|the) page)?", r"copy (?:this|the) page(?: s)? (?:link|url|address)"],
         ["copy the link"], needs="automation")
def _browser_copy_url(ctx: Context, m: "re.Match") -> str:
    url, _ = browser_tab()
    if not url:
        return "I couldn't read the browser. Open Safari or Chrome first."
    subprocess.run(["pbcopy"], input=url.encode("utf-8"), timeout=2)
    return "Link copied."


@command("apps.photo_booth", CAT, "Open Photo Booth to take a photo",
         [r"take (?:a |my )?(?:photo|picture|selfie)", r"open (?:the )?(?:camera|photo booth)", r"selfie"], ["take a selfie"])
def _photo_booth(ctx: Context, m: "re.Match") -> str:
    ok, _ = sh(["open", "-a", "Photo Booth"])
    return "Opening Photo Booth. Press return to take the photo." if ok else "I couldn't open Photo Booth."


@command("apps.mission_control", CAT, "Show Mission Control",
         [r"(?:open |show |launch )?mission control", r"show (?:all )?(?:my )?(?:open )?windows and desktops", r"(?:show )?all desktops"],
         ["mission control"])
def _mission_control(ctx: Context, m: "re.Match") -> str:
    ok, _ = sh(["open", "-a", "Mission Control"])
    return "Mission Control." if ok else "I couldn't open Mission Control."


@command("apps.launchpad", CAT, "Show all apps (Launchpad / Apps)",
         [r"(?:open |show |launch )?launch ?pad", r"show (?:me )?(?:all )?(?:my )?(?:installed )?apps", r"(?:open |show )(?:the )?app (?:library|grid|launcher)"],
         ["launchpad", "show all my apps"])
def _launchpad(ctx: Context, m: "re.Match") -> str:
    for name in ("Launchpad", "Apps"):
        ok, _ = sh(["open", "-a", name])
        if ok:
            return "Here are your apps."
    sh(["open", "/Applications"])
    return "I opened your Applications folder."
