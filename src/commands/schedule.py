"""Scheduled commands: run any Aven command later or on a repeat ("every day at 9 am tell me the weather").

A scheduled task stores the phrase and runs it through the normal command path when it is due,
so anything you can say now you can also schedule — including multi-step agent requests.
"""

import re
import time
from datetime import datetime, timedelta
from typing import Any, Optional, Tuple

from src.commands.registry import NUM, Context, command, fmt_num, to_number

CAT = "Routines & Chains"

_CLOCK = r"(?P<h>\d{1,2})(?::(?P<mi>\d{2}))?\s?(?P<ap>am|pm)?"
_PART_OF_DAY = {"morning": (9, 0), "afternoon": (14, 0), "evening": (18, 0), "night": (21, 0), "noon": (12, 0), "midnight": (0, 0)}


def _clock(h: str, mi: Optional[str], ap: Optional[str]) -> Tuple[int, int]:
    hour, minute = int(h), int(mi or 0)
    if ap == "pm" and hour < 12:
        hour += 12
    elif ap == "am" and hour == 12:
        hour = 0
    return hour % 24, minute % 60


def parse_when(when: str) -> Optional[dict]:
    """"in 20 minutes" | "at 17:30" | "every day at 9 am" | "every 2 hours" | "every morning"
    -> {"next_run", "interval_minutes", "cron", "label"}; None when not understood."""
    w = re.sub(r"\s+", " ", (when or "").lower().replace(".", "").strip())
    now = datetime.now()

    hit = re.fullmatch(rf"(?:in |after )?(?P<n>{NUM}(?: {NUM})?) (?P<unit>seconds?|secs?|minutes?|mins?|hours?|hrs?)(?: from now)?", w)
    if hit:
        amount = to_number(hit.group("n"))
        seconds = amount * (1 if hit.group("unit").startswith("s") else 3600 if hit.group("unit").startswith("h") else 60)
        unit = re.sub(r"s$", "", hit.group("unit")).replace("min", "minute").replace("minuteute", "minute")
        unit = {"sec": "second", "hr": "hour"}.get(unit, unit)
        return {"next_run": time.time() + seconds, "interval_minutes": 0, "cron": "",
                "label": f"in {fmt_num(amount)} {unit}{'' if amount == 1 else 's'}"}

    hit = re.fullmatch(rf"every (?P<n>{NUM}(?: {NUM})?)? ?(?P<unit>minutes?|mins?|hours?|hrs?)", w) or \
        re.fullmatch(r"(?P<unit>hourly)(?P<n>)", w)
    if hit:
        amount = to_number(hit.group("n")) if hit.group("n") else 1
        minutes = max(1, int(amount * (60 if hit.group("unit").startswith("h") else 1)))
        return {"next_run": time.time() + minutes * 60, "interval_minutes": minutes, "cron": "",
                "label": f"every {minutes} minutes" if minutes < 60 or minutes % 60 else f"every {minutes // 60} hour{'s' if minutes != 60 else ''}"}

    hit = re.fullmatch(rf"(?:every ?day|daily|each day|every (?P<part>morning|afternoon|evening|night))(?: at {_CLOCK})?", w) or \
        re.fullmatch(rf"every (?:day|morning|afternoon|evening|night) at (?P<part>noon|midnight)", w)
    if hit:
        groups = hit.groupdict()
        if groups.get("h"):
            hour, minute = _clock(groups["h"], groups.get("mi"), groups.get("ap"))
            if not groups.get("ap") and groups.get("part") in ("evening", "night", "afternoon") and hour < 12:
                hour += 12
        else:
            hour, minute = _PART_OF_DAY.get(groups.get("part") or "morning", (9, 0))
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        return {"next_run": target.timestamp(), "interval_minutes": 0, "cron": f"{minute} {hour} * * *",
                "label": f"every day at {target.strftime('%I:%M %p').lstrip('0')}"}

    hit = re.fullmatch(rf"(?:(?P<day>today|tomorrow|tonight) )?at {_CLOCK}(?: (?P<day2>today|tomorrow|tonight))?", w) or \
        re.fullmatch(r"(?:(?P<day>today|tomorrow|tonight) )?at (?P<named>noon|midnight)", w)
    if hit:
        groups = hit.groupdict()
        if groups.get("named"):
            hour, minute = _PART_OF_DAY[groups["named"]]
        else:
            hour, minute = _clock(groups["h"], groups.get("mi"), groups.get("ap"))
            if not groups.get("ap") and hour < 12 and (groups.get("day") == "tonight" or groups.get("day2") == "tonight"):
                hour += 12
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        day = groups.get("day") or groups.get("day2")
        if day == "tomorrow" or target <= now:
            target += timedelta(days=1)
        label_day = "" if target.date() == now.date() else " tomorrow"
        return {"next_run": target.timestamp(), "interval_minutes": 0, "cron": "",
                "label": f"at {target.strftime('%I:%M %p').lstrip('0')}{label_day}"}
    return None


def create(services: Any, task: str, when: str) -> str:
    """Schedule `task` (a phrase Aven can carry out) for `when`; returns the spoken confirmation."""
    scheduler = getattr(services, "scheduler", None)
    if scheduler is None:
        return "Scheduling isn't available right now."
    plan = parse_when(when)
    if plan is None:
        return "I didn't understand when. Say something like in 20 minutes, at 5 pm, or every day at 9 am."
    task = task.strip(" ,.")
    can_run = getattr(services, "can_run", None)
    runnable = bool(can_run(task)) if can_run else False
    scheduler.create_task(
        name=task[:60],
        action_type="command" if runnable else "reminder",
        action_data={"text": task} if runnable else {"message": task},
        next_run=plan["next_run"], interval_minutes=plan["interval_minutes"], cron=plan["cron"],
        max_runs=0 if (plan["interval_minutes"] or plan["cron"]) else 1,
    )
    verb = "I'll do that" if runnable else "I'll remind you"
    return f"Scheduled. {verb} {plan['label']}: {task}."


_EVERY = (rf"(?:every ?day|daily|each day|every (?:morning|afternoon|evening|night))(?: at (?:\d{{1,2}}(?::\d{{2}})?\s?(?:am|pm)?|noon|midnight))?"
          rf"|every (?:{NUM}(?: {NUM})? )?(?:minutes?|mins?|hours?|hrs?)|hourly")
_ONCE = rf"(?:in|after) {NUM}(?: {NUM})? (?:seconds?|secs?|minutes?|mins?|hours?|hrs?)|(?:(?:today|tomorrow|tonight) )?at (?:\d{{1,2}}(?::\d{{2}})?\s?(?:am|pm)?|noon|midnight)(?: (?:today|tomorrow|tonight))?"


def _not_reminder(m: "re.Match") -> bool:
    task = m.group("task").strip()
    return bool(task) and not re.match(r"(?:remind|tell me to|alert me|notify me|wake me)", task)


@command("schedule.every", CAT, "Run any command on a repeating schedule",
         [rf"(?P<when>{_EVERY}),? (?:please )?(?P<task>.+)", rf"(?P<task>.+?),? (?P<when>{_EVERY})",
          rf"schedule (?P<task>.+?) (?:for |to run )?(?P<when>{_EVERY})"],
         ["every day at 9 am tell me the weather", "every 2 hours check my mail", "read the news every morning"],
         when=lambda m: _not_reminder(m) and not re.match(r"(?:set|create|add|start|a|an)\b.*\b(?:timer|alarm)", m.group("task")))
def _every(ctx: Context, m: "re.Match") -> str:
    return create(ctx.services, m.group("task"), m.group("when"))


@command("schedule.once", CAT, "Run any command once, later",
         [rf"(?P<when>{_ONCE}),? (?:please )?(?P<task>.+)", rf"schedule (?P<task>.+?) (?:for |to run )?(?P<when>{_ONCE})"],
         ["in 10 minutes turn off wifi", "at 6 pm start movie mode", "schedule lock screen in 30 minutes"],
         when=lambda m: _not_reminder(m) and len(m.group("task").split()) >= 2
         and not re.match(r"(?:what|how|is|will|the|a|an|to)\b", m.group("task")))
def _once(ctx: Context, m: "re.Match") -> str:
    return create(ctx.services, m.group("task"), m.group("when"))


@command("schedule.list", CAT, "Hear what is scheduled",
         [r"(?:what is|what s|list|show|read)(?: me)?(?: my| the| all)? (?:scheduled|schedule|upcoming|pending)(?: tasks?| commands?| jobs?| reminders?)?",
          r"(?:list|show|read)(?: me)?(?: my| the| all)? (?:tasks|reminders|scheduled tasks)", r"what (?:tasks|reminders) (?:do i have|are (?:set|scheduled))",
          r"(?:my|any) (?:tasks|reminders)", r"do i have any reminders"],
         ["what is scheduled", "list my reminders"])
def _list(ctx: Context, m: "re.Match") -> str:
    scheduler = getattr(ctx.services, "scheduler", None)
    if scheduler is None:
        return "Scheduling isn't available right now."
    tasks = sorted((t for t in scheduler.store.get_all_tasks() if t.enabled), key=lambda t: t.next_run or 0)
    if not tasks:
        return "Nothing is scheduled."
    listing = "; ".join(f"{re.sub(r'^Reminder: ', '', t.name)}, {_spoken_next(t)}" for t in tasks[:5])
    more = f", and {len(tasks) - 5} more" if len(tasks) > 5 else ""
    return f"You have {len(tasks)} scheduled: {listing}{more}."


def _spoken_next(task: Any) -> str:
    """"every 30 minutes" / "every day at 9:00 AM" / "at 5:30 PM" / "tomorrow at 8:00 AM"."""
    when = datetime.fromtimestamp(task.next_run) if task.next_run else None
    clock = when.strftime("%I:%M %p").lstrip("0") if when else ""
    if task.interval_minutes:
        minutes = task.interval_minutes
        return f"every {minutes // 60} hours" if minutes >= 120 and minutes % 60 == 0 else "every hour" if minutes == 60 else f"every {minutes} minutes"
    if task.cron_expression:
        return f"every day at {clock}"
    if when is None:
        return "soon"
    days = (when.date() - datetime.now().date()).days
    return f"at {clock}" if days <= 0 else f"tomorrow at {clock}" if days == 1 else f"on {when.strftime('%A')} at {clock}"


@command("schedule.cancel", CAT, "Cancel a scheduled task or reminder by name",
         [r"(?:cancel|delete|remove|stop)(?: the| my)? (?:scheduled )?(?:task|reminder|schedule|job)(?: (?:for|about|to|called|named))? (?P<name>.+)",
          r"(?:cancel|delete|remove|stop)(?: the| my)? (?P<name>.+?) (?:task|reminder|schedule)", r"stop reminding me (?:to|about) (?P<name>.+)"],
         ["cancel the reminder about stretching"], when=lambda m: m.group("name") not in ("all", "every", "everything"))
def _cancel(ctx: Context, m: "re.Match") -> str:
    scheduler = getattr(ctx.services, "scheduler", None)
    if scheduler is None:
        return "Scheduling isn't available right now."
    name = m.group("name").strip()
    words = [w for w in name.split() if len(w) > 3] or [name]
    for candidate in [name] + words:
        if scheduler.cancel_task(candidate):
            return f"Cancelled {name}."
    return f"I couldn't find a task about {name}."


@command("schedule.cancel_all", CAT, "Cancel every scheduled task and reminder (asks first)",
         [r"(?:cancel|delete|remove|clear|stop) (?:all|every)(?: of)?(?: my| the)? (?:scheduled )?(?:tasks|reminders|schedules|jobs)(?: and reminders)?"],
         ["cancel all my reminders"], confirm="Cancel every scheduled task and reminder?")
def _cancel_all(ctx: Context, m: "re.Match") -> str:
    scheduler = getattr(ctx.services, "scheduler", None)
    if scheduler is None:
        return "Scheduling isn't available right now."
    tasks = scheduler.store.get_all_tasks()
    for task in tasks:
        scheduler.store.remove_task(task.id)
    return f"Cancelled {len(tasks)} scheduled task{'s' if len(tasks) != 1 else ''}."
