"""Time commands: dates, world clock, date maths, countdowns to events, stopwatch, alarms."""

import calendar
import re
import time
from datetime import date, datetime, timedelta
from typing import Dict, Optional, Tuple

from src.commands.registry import NUM, Context, command, fmt_num, to_number

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

CAT = "Time & Dates"

_MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
_MONTHS.update({name.lower(): i for i, name in enumerate(calendar.month_abbr) if name})
_MONTH_ALT = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WEEKDAYS = [d.lower() for d in calendar.day_name]
_WEEKDAY_ALT = "|".join(_WEEKDAYS)


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def spoken_date(d: date, year: bool = True) -> str:
    return f"{d.strftime('%A')}, {d.strftime('%B')} {_ordinal(d.day)}" + (f", {d.year}" if year else "")


def spoken_time(dt: datetime) -> str:
    return dt.strftime("%I:%M %p").lstrip("0")


# ── Today ──

@command("time.date", CAT, "Today's date",
         [r"what(?: is| s)? (?:the |todays |today s )?date(?: today| is it)?(?: today)?", r"what day is (?:it|today)(?: today)?",
          r"what is today(?: s date)?", r"(?:todays|today s) date", r"which day is (?:it|today)", r"what is the day today",
          r"tell me (?:the|todays|today s) date", r"date today", r"what date is it(?: today)?"],
         ["what is the date", "what day is it"])
def _date(ctx: Context, m: "re.Match") -> str:
    return f"Today is {spoken_date(date.today())}."


@command("time.tomorrow", CAT, "What day tomorrow or yesterday is",
         [r"what (?:day|date) is (?P<which>tomorrow|the day after tomorrow)", r"what (?:day|date) was (?P<which>yesterday|the day before yesterday)",
          r"what is (?P<which>tomorrow|yesterday)(?: s date)?", r"(?P<which>tomorrow|yesterday) s date"],
         ["what day is tomorrow"])
def _tomorrow(ctx: Context, m: "re.Match") -> str:
    which = m.group("which")
    offset = {"tomorrow": 1, "the day after tomorrow": 2, "yesterday": -1, "the day before yesterday": -2}[which]
    verb = "was" if offset < 0 else "is"
    return f"{which.capitalize()} {verb} {spoken_date(date.today() + timedelta(days=offset))}."


@command("time.week_number", CAT, "The current week number",
         [r"what (?:is the )?week(?: number)?(?: is it| are we in)?", r"which week (?:is it|are we in)(?: of the year)?", r"week number",
          r"what week of the year is it"],
         ["what week is it"])
def _week_number(ctx: Context, m: "re.Match") -> str:
    week = date.today().isocalendar()[1]
    return f"It's week {week} of the year."


@command("time.year_month", CAT, "The current month or year",
         [r"what (?P<what>month|year) is (?:it|this)", r"which (?P<what>month|year) is (?:it|this)", r"what is the (?:current )?(?P<what>month|year)"],
         ["what month is it"])
def _year_month(ctx: Context, m: "re.Match") -> str:
    today = date.today()
    return f"It's {today.strftime('%B %Y')}." if m.group("what") == "month" else f"It's {today.year}."


@command("time.day_of_year", CAT, "Day of the year and days left",
         [r"what day of the year is it", r"how many days (?:are )?(?:left|remaining) (?:in|of|this) (?:the |this )?year", r"day of the year",
          r"how many days until (?:the )?(?:end of the year|year end)", r"how much of the year is (?:left|gone|over)"],
         ["how many days are left in the year"])
def _day_of_year(ctx: Context, m: "re.Match") -> str:
    today = date.today()
    day = today.timetuple().tm_yday
    total = 366 if calendar.isleap(today.year) else 365
    return f"Today is day {day} of {total}. {total - day} days are left in {today.year}."


@command("time.days_in_month", CAT, "Days left in this month",
         [r"how many days (?:are )?(?:left|remaining) (?:in|of|this) (?:the |this )?month", r"how many days until (?:the )?(?:end of the month|month end)"],
         ["how many days are left in this month"])
def _days_left_month(ctx: Context, m: "re.Match") -> str:
    today = date.today()
    last = calendar.monthrange(today.year, today.month)[1]
    return f"{last - today.day} days are left in {today.strftime('%B')}."


@command("time.unix", CAT, "The current Unix timestamp",
         [r"what is the (?:current )?(?:unix|epoch) (?:time|timestamp)", r"(?:unix|epoch) (?:time|timestamp)", r"current timestamp"],
         ["unix timestamp"])
def _unix(ctx: Context, m: "re.Match") -> str:
    return f"The Unix time is {int(time.time())}."


# ── Named dates ──

def _next_occurrence(month: int, day: int, today: Optional[date] = None) -> date:
    today = today or date.today()
    try:
        target = date(today.year, month, day)
    except ValueError:
        target = date(today.year, month, 28)
    return target if target >= today else date(today.year + 1, month, day if not (month == 2 and day == 29) else 28)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """n-th (1-based, or -1 for last) weekday (Mon=0) of a month."""
    days = [d for d in calendar.Calendar().itermonthdates(year, month) if d.month == month and d.weekday() == weekday]
    return days[n - 1] if n > 0 else days[-1]


def _easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    j, k = divmod(c, 4)
    m = (a + 11 * h) // 319
    r = (2 * e + 2 * j - k - h + m + 32) % 7
    month = (h - m + r + 90) // 25
    day = (h - m + r + month + 19) % 32
    return date(year, month, day)


_FIXED = {
    "christmas": (12, 25), "christmas day": (12, 25), "xmas": (12, 25), "christmas eve": (12, 24), "new year": (1, 1),
    "new years": (1, 1), "new years day": (1, 1), "new year s day": (1, 1), "the new year": (1, 1),
    "new years eve": (12, 31), "new year s eve": (12, 31), "halloween": (10, 31), "valentines day": (2, 14),
    "valentine s day": (2, 14), "valentines": (2, 14), "independence day": (7, 4), "the fourth of july": (7, 4),
    "st patricks day": (3, 17), "saint patricks day": (3, 17), "april fools": (4, 1), "april fools day": (4, 1),
    "earth day": (4, 22), "boxing day": (12, 26), "pi day": (3, 14), "womens day": (3, 8), "labour day": (5, 1),
    "may day": (5, 1), "victory day": (12, 16), "bangladesh independence day": (3, 26), "language day": (2, 21),
    "mother language day": (2, 21), "pohela boishakh": (4, 14), "bengali new year": (4, 14), "republic day": (1, 26),
    "gandhi jayanti": (10, 2), "star wars day": (5, 4), "programmers day": (9, 13), "summer": (6, 21), "winter": (12, 21),
    "spring": (3, 20), "autumn": (9, 22), "fall": (9, 22),
}


def _floating(name: str, year: int) -> Optional[date]:
    if name in ("thanksgiving", "thanksgiving day"):
        return _nth_weekday(year, 11, 3, 4)
    if name == "black friday":
        return _nth_weekday(year, 11, 3, 4) + timedelta(days=1)
    if name == "cyber monday":
        return _nth_weekday(year, 11, 3, 4) + timedelta(days=4)
    if name in ("mothers day", "mother s day"):
        return _nth_weekday(year, 5, 6, 2)
    if name in ("fathers day", "father s day"):
        return _nth_weekday(year, 6, 6, 3)
    if name in ("easter", "easter sunday"):
        return _easter(year)
    if name == "good friday":
        return _easter(year) - timedelta(days=2)
    if name in ("memorial day",):
        return _nth_weekday(year, 5, 0, -1)
    if name in ("labor day",):
        return _nth_weekday(year, 9, 0, 1)
    return None


def resolve_day(text: str, today: Optional[date] = None) -> Optional[date]:
    """"christmas" / "friday" / "december 25" / "25th of december" / "the weekend" / "2027-01-05" -> next such date."""
    today = today or date.today()
    t = re.sub(r"\s+", " ", (text or "").lower().strip())
    t = re.sub(r"^(?:the |next |this (?:coming )?|my )", "", t)
    if t in ("today",):
        return today
    if t in ("tomorrow",):
        return today + timedelta(days=1)
    if t in ("weekend", "the weekend", "saturday"):
        return today + timedelta(days=(5 - today.weekday()) % 7 or 7)
    if t in _WEEKDAYS:
        return today + timedelta(days=(_WEEKDAYS.index(t) - today.weekday()) % 7 or 7)
    if t in _FIXED:
        return _next_occurrence(*_FIXED[t], today=today)
    floating = _floating(t, today.year)
    if floating is not None:
        return floating if floating >= today else _floating(t, today.year + 1)
    iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None
    hit = re.fullmatch(rf"(?P<month>{_MONTH_ALT}) (?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?:,? (?P<year>\d{{4}}))?", t) or \
        re.fullmatch(rf"(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<month>{_MONTH_ALT})(?:,? (?P<year>\d{{4}}))?", t)
    if hit:
        month, day = _MONTHS[hit.group("month")], int(hit.group("day"))
        try:
            if hit.group("year"):
                return date(int(hit.group("year")), month, day)
            return _next_occurrence(month, day, today)
        except ValueError:
            return None
    if t in _MONTHS:
        return _next_occurrence(_MONTHS[t], 1, today)
    return None


@command("time.days_until", CAT, "Count the days until a date, weekday or holiday",
         [r"how (?:many days|long|many sleeps)(?: are there| is it| do we have)?(?: left)? (?:until|till|to|before) (?P<what>.+?)(?: is| comes| arrives)?",
          r"(?:days|countdown) (?:until|till|to) (?P<what>.+)", r"when is (?P<what>.+)", r"how far (?:away )?is (?P<what>.+)"],
         ["how many days until christmas", "when is easter", "how long until friday"],
         when=lambda m: resolve_day(m.group("what")) is not None)
def _days_until(ctx: Context, m: "re.Match") -> str:
    what = m.group("what").strip()
    target = resolve_day(what)
    days = (target - date.today()).days
    label = re.sub(r"^(?:the |next |this |my )", "", what).title()
    if days == 0:
        return f"{label} is today."
    if days < 0:
        return f"{label} was {-days} days ago, on {spoken_date(target)}."
    weeks = f", about {days // 7} weeks" if days >= 21 else ""
    return f"{label} is in {days} day{'s' if days != 1 else ''}{weeks}, on {spoken_date(target, year=target.year != date.today().year)}."


@command("time.weekday_of", CAT, "Which weekday a date falls on",
         [rf"what day(?: of the week)? (?:is|was|will be|does) (?P<what>.+?)(?: fall on| on)?", rf"which day(?: of the week)? (?:is|was) (?P<what>.+)"],
         ["what day is december 25", "what day of the week was 2000-01-01"],
         when=lambda m: resolve_day(m.group("what")) is not None and m.group("what") not in ("today", "tomorrow", "it"))
def _weekday_of(ctx: Context, m: "re.Match") -> str:
    target = resolve_day(m.group("what"))
    verb = "was" if target < date.today() else "is"
    return f"{target.strftime('%B')} {_ordinal(target.day)}, {target.year} {verb} a {target.strftime('%A')}."


@command("time.days_between", CAT, "Days between two dates",
         [r"how many days (?:are there |is it )?(?:between|from) (?P<a>.+?) (?:and|to|until) (?P<b>.+)"],
         ["how many days between january 1 and march 15"],
         when=lambda m: resolve_day(m.group("a")) is not None and resolve_day(m.group("b")) is not None)
def _days_between(ctx: Context, m: "re.Match") -> str:
    a, b = resolve_day(m.group("a")), resolve_day(m.group("b"))
    if b < a:
        b = resolve_day(m.group("b"), today=a) or b
    return f"There are {abs((b - a).days)} days between {a.strftime('%B')} {_ordinal(a.day)} and {b.strftime('%B')} {_ordinal(b.day)}."


_UNIT = r"(?P<unit>seconds?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?)"


def _delta(amount: float, unit: str) -> timedelta:
    unit = unit.rstrip("s")
    seconds = {"second": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86400, "week": 604800,
               "month": 2629800, "year": 31557600}[unit]
    return timedelta(seconds=amount * seconds)


@command("time.date_offset", CAT, "The date or time some amount from now, or ago",
         [rf"what (?:is the date|date is it|day is it|will the date be|day will it be|is the day) (?P<dir>in|after) (?P<n>{NUM}(?: {NUM})?) {_UNIT}(?: from now| time)?",
          rf"what (?:was the date|date was it|day was it) (?P<n>{NUM}(?: {NUM})?) {_UNIT} (?P<dir>ago|back|before)",
          rf"what time (?:will it be|is it) (?P<dir>in|after) (?P<n>{NUM}(?: {NUM})?) {_UNIT}(?: from now)?",
          rf"what time was it (?P<n>{NUM}(?: {NUM})?) {_UNIT} (?P<dir>ago|back)",
          rf"(?P<n>{NUM}(?: {NUM})?) {_UNIT} (?P<dir>from now|from today|ago)"],
         ["what is the date in 45 days", "what time will it be in 3 hours", "what was the date 2 weeks ago"])
def _date_offset(ctx: Context, m: "re.Match") -> str:
    amount, unit = to_number(m.group("n")), m.group("unit")
    past = m.group("dir") in ("ago", "back", "before")
    target = datetime.now() + (-1 if past else 1) * _delta(amount, unit)
    phrase = f"{fmt_num(amount)} {unit} {'ago' if past else 'from now'}"
    if unit.startswith(("second", "min", "hour", "hr")):
        day = "" if target.date() == date.today() else f" on {target.strftime('%A')}"
        return f"{phrase.capitalize()} it {'was' if past else 'will be'} {spoken_time(target)}{day}."
    return f"{phrase.capitalize()} {'was' if past else 'is'} {spoken_date(target.date())}."


@command("time.until_clock", CAT, "How long until a time of day",
         [r"how (?:long|many hours|many minutes|much time)(?: is it| do i have)? (?:until|till|to|before) (?P<h>\d{1,2})(?::(?P<mi>\d{2}))?\s?(?P<ap>am|pm)?",
          r"how (?:long|many hours|much time) (?:until|till|to) (?P<named>midnight|noon|midday)"],
         ["how long until 5 pm", "how many hours until midnight"])
def _until_clock(ctx: Context, m: "re.Match") -> str:
    from src.commands.apps import parse_clock
    groups = m.groupdict()
    if groups.get("named"):
        hour, minute = (0, 0) if groups["named"] == "midnight" else (12, 0)
    else:
        hour, minute = parse_clock(groups["h"], groups.get("mi"), groups.get("ap"))
    now = datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    total = int((target - now).total_seconds() // 60)
    hours, minutes = divmod(total, 60)
    parts = ([f"{hours} hour{'s' if hours != 1 else ''}"] if hours else []) + [f"{minutes} minute{'s' if minutes != 1 else ''}"]
    return f"{' and '.join(parts)} until {spoken_time(target)}."


@command("time.leap_year", CAT, "Whether a year is a leap year",
         [r"is (?P<y>\d{4}|it|this year|next year) a leap year", r"when is the next leap year", r"is this a leap year"],
         ["is 2028 a leap year"])
def _leap_year(ctx: Context, m: "re.Match") -> str:
    token = (m.groupdict().get("y") or "")
    this_year = date.today().year
    if "next leap" in m.group(0):
        year = next(y for y in range(this_year + 1, this_year + 9) if calendar.isleap(y))
        return f"The next leap year is {year}."
    year = int(token) if token.isdigit() else (this_year + 1 if token == "next year" else this_year)
    return f"Yes, {year} is a leap year." if calendar.isleap(year) else f"No, {year} is not a leap year."


@command("time.days_in", CAT, "How many days a month has",
         [rf"how many days (?:are (?:there )?)?in (?P<month>{_MONTH_ALT})(?: (?P<y>\d{{4}}))?", rf"how long is (?P<month>{_MONTH_ALT})"],
         ["how many days in february"])
def _days_in(ctx: Context, m: "re.Match") -> str:
    month = _MONTHS[m.group("month")]
    year = int(m.groupdict().get("y") or date.today().year)
    return f"{calendar.month_name[month]} {year} has {calendar.monthrange(year, month)[1]} days."


@command("time.age", CAT, "Work out an age from a birth year or date",
         [r"how old (?:is|are|would|will) (?:someone|a person|somebody|you|i|he|she|they)(?: be)?(?: if| who (?:is|was)| that (?:is|was))?(?: (?:they|he|she|i) (?:were|was|am))? born (?:in|on) (?P<when>.+)",
          r"(?:age|how old)(?: of someone)? (?:if )?born (?:in|on) (?P<when>.+)", r"i was born (?:in|on) (?P<when>.+?) how old am i"],
         ["how old is someone born in 1995"])
def _age(ctx: Context, m: "re.Match") -> str:
    when = m.group("when").strip()
    today = date.today()
    if re.fullmatch(r"\d{4}", when):
        years = today.year - int(when)
        return f"Someone born in {when} is {years - 1} or {years} years old."
    born = resolve_day(when)
    if not born:
        return "Tell me the birth year or the full date."
    years = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return f"They are {years} years old."


# ── World clock ──

ZONES: Dict[str, str] = {
    "london": "Europe/London", "uk": "Europe/London", "england": "Europe/London", "britain": "Europe/London",
    "new york": "America/New_York", "nyc": "America/New_York", "boston": "America/New_York", "miami": "America/New_York",
    "washington": "America/New_York", "toronto": "America/Toronto", "chicago": "America/Chicago", "texas": "America/Chicago",
    "dallas": "America/Chicago", "houston": "America/Chicago", "denver": "America/Denver", "los angeles": "America/Los_Angeles",
    "la": "America/Los_Angeles", "california": "America/Los_Angeles", "san francisco": "America/Los_Angeles",
    "seattle": "America/Los_Angeles", "vancouver": "America/Vancouver", "mexico city": "America/Mexico_City",
    "mexico": "America/Mexico_City", "sao paulo": "America/Sao_Paulo", "brazil": "America/Sao_Paulo",
    "buenos aires": "America/Argentina/Buenos_Aires", "argentina": "America/Argentina/Buenos_Aires",
    "paris": "Europe/Paris", "france": "Europe/Paris", "berlin": "Europe/Berlin", "germany": "Europe/Berlin",
    "madrid": "Europe/Madrid", "spain": "Europe/Madrid", "rome": "Europe/Rome", "italy": "Europe/Rome",
    "amsterdam": "Europe/Amsterdam", "netherlands": "Europe/Amsterdam", "brussels": "Europe/Brussels",
    "zurich": "Europe/Zurich", "switzerland": "Europe/Zurich", "vienna": "Europe/Vienna", "stockholm": "Europe/Stockholm",
    "sweden": "Europe/Stockholm", "oslo": "Europe/Oslo", "norway": "Europe/Oslo", "copenhagen": "Europe/Copenhagen",
    "helsinki": "Europe/Helsinki", "dublin": "Europe/Dublin", "ireland": "Europe/Dublin", "lisbon": "Europe/Lisbon",
    "portugal": "Europe/Lisbon", "athens": "Europe/Athens", "greece": "Europe/Athens", "istanbul": "Europe/Istanbul",
    "turkey": "Europe/Istanbul", "moscow": "Europe/Moscow", "russia": "Europe/Moscow", "warsaw": "Europe/Warsaw",
    "poland": "Europe/Warsaw", "kyiv": "Europe/Kyiv", "ukraine": "Europe/Kyiv", "cairo": "Africa/Cairo", "egypt": "Africa/Cairo",
    "lagos": "Africa/Lagos", "nigeria": "Africa/Lagos", "nairobi": "Africa/Nairobi", "kenya": "Africa/Nairobi",
    "johannesburg": "Africa/Johannesburg", "south africa": "Africa/Johannesburg", "dubai": "Asia/Dubai", "uae": "Asia/Dubai",
    "abu dhabi": "Asia/Dubai", "riyadh": "Asia/Riyadh", "saudi arabia": "Asia/Riyadh", "saudi": "Asia/Riyadh",
    "doha": "Asia/Qatar", "qatar": "Asia/Qatar", "kuwait": "Asia/Kuwait", "tehran": "Asia/Tehran", "iran": "Asia/Tehran",
    "karachi": "Asia/Karachi", "pakistan": "Asia/Karachi", "lahore": "Asia/Karachi", "islamabad": "Asia/Karachi",
    "delhi": "Asia/Kolkata", "new delhi": "Asia/Kolkata", "india": "Asia/Kolkata", "mumbai": "Asia/Kolkata",
    "kolkata": "Asia/Kolkata", "bangalore": "Asia/Kolkata", "bengaluru": "Asia/Kolkata", "chennai": "Asia/Kolkata",
    "hyderabad": "Asia/Kolkata", "dhaka": "Asia/Dhaka", "bangladesh": "Asia/Dhaka", "chittagong": "Asia/Dhaka",
    "sylhet": "Asia/Dhaka", "kathmandu": "Asia/Kathmandu", "nepal": "Asia/Kathmandu", "colombo": "Asia/Colombo",
    "sri lanka": "Asia/Colombo", "bangkok": "Asia/Bangkok", "thailand": "Asia/Bangkok", "hanoi": "Asia/Ho_Chi_Minh",
    "vietnam": "Asia/Ho_Chi_Minh", "jakarta": "Asia/Jakarta", "indonesia": "Asia/Jakarta", "singapore": "Asia/Singapore",
    "kuala lumpur": "Asia/Kuala_Lumpur", "malaysia": "Asia/Kuala_Lumpur", "manila": "Asia/Manila", "philippines": "Asia/Manila",
    "hong kong": "Asia/Hong_Kong", "beijing": "Asia/Shanghai", "shanghai": "Asia/Shanghai", "china": "Asia/Shanghai",
    "taipei": "Asia/Taipei", "taiwan": "Asia/Taipei", "seoul": "Asia/Seoul", "korea": "Asia/Seoul", "south korea": "Asia/Seoul",
    "tokyo": "Asia/Tokyo", "japan": "Asia/Tokyo", "osaka": "Asia/Tokyo", "sydney": "Australia/Sydney", "australia": "Australia/Sydney",
    "melbourne": "Australia/Melbourne", "brisbane": "Australia/Brisbane", "perth": "Australia/Perth", "auckland": "Pacific/Auckland",
    "new zealand": "Pacific/Auckland", "honolulu": "Pacific/Honolulu", "hawaii": "Pacific/Honolulu", "utc": "UTC", "gmt": "UTC",
    "est": "America/New_York", "eastern time": "America/New_York", "pst": "America/Los_Angeles", "pacific time": "America/Los_Angeles",
    "cst": "America/Chicago", "central time": "America/Chicago", "ist": "Asia/Kolkata", "india time": "Asia/Kolkata",
    "cet": "Europe/Paris", "jst": "Asia/Tokyo", "bst": "Asia/Dhaka", "bangladesh time": "Asia/Dhaka",
}
_ZONE_ALT = "|".join(sorted((re.escape(z) for z in ZONES), key=len, reverse=True))


def zone_now(place: str) -> Optional[datetime]:
    key = ZONES.get(place.strip().lower())
    if not key or ZoneInfo is None:
        return None
    try:
        return datetime.now(ZoneInfo(key))
    except Exception:
        return None


@command("time.world_clock", CAT, "The time in another city or country",
         [rf"(?:what is the |what |whats the |current |tell me the )?time(?: is it)?(?: right now| now)? (?:in|at|for) (?P<place>{_ZONE_ALT})(?: right now| now)?",
          rf"(?P<place>{_ZONE_ALT}) time(?: now| right now)?", rf"what time is it in (?P<place>{_ZONE_ALT})(?: right now| now)?"],
         ["what time is it in tokyo", "time in london"])
def _world_clock(ctx: Context, m: "re.Match") -> str:
    place = m.group("place")
    there = zone_now(place)
    if there is None:
        return f"I don't know the time zone for {place}."
    day = ""
    if there.date() != date.today():
        day = " tomorrow" if there.date() > date.today() else " yesterday"
    return f"It's {spoken_time(there)}{day} in {place.title() if len(place) > 3 else place.upper()}."


@command("time.zone_difference", CAT, "Time difference between two places",
         [rf"(?:what is the )?time difference between (?P<a>{_ZONE_ALT}) and (?P<b>{_ZONE_ALT})",
          rf"how many hours (?:ahead|behind|apart|difference)(?: is| are)? (?P<a>{_ZONE_ALT}) (?:and|from|than|of) (?P<b>{_ZONE_ALT})",
          rf"how far ahead is (?P<a>{_ZONE_ALT}) (?:of|from|than) (?P<b>{_ZONE_ALT})",
          rf"(?:what is the )?time difference (?:with|to|from) (?P<a>{_ZONE_ALT})"],
         ["time difference between dhaka and new york"])
def _zone_difference(ctx: Context, m: "re.Match") -> str:
    a = m.group("a")
    b = m.groupdict().get("b")
    there_a = zone_now(a)
    there_b = zone_now(b) if b else datetime.now().astimezone()
    if there_a is None or there_b is None:
        return "I don't know one of those time zones."
    diff = (there_a.utcoffset() - there_b.utcoffset()).total_seconds() / 3600
    other = b.title() if b else "you"
    if diff == 0:
        return f"{a.title()} and {other} are on the same time."
    return f"{a.title()} is {fmt_num(abs(diff))} hour{'s' if abs(diff) != 1 else ''} {'ahead of' if diff > 0 else 'behind'} {other}."


# ── Stopwatch ──

def _elapsed(seconds: float) -> str:
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    parts = ([f"{hours} hour{'s' if hours != 1 else ''}"] if hours else []) + \
            ([f"{minutes} minute{'s' if minutes != 1 else ''}"] if minutes else []) + \
            ([f"{secs} second{'s' if secs != 1 else ''}"] if not hours else [])
    return " and ".join(parts) or "0 seconds"


@command("time.stopwatch_start", CAT, "Start the stopwatch",
         [r"(?:start|begin|run)(?: the| a| my)? (?:stopwatch|stop watch|clock|timing)", r"stopwatch(?: start| go)?", r"start timing(?: me)?",
          r"time me"],
         ["start the stopwatch", "time me"])
def _stopwatch_start(ctx: Context, m: "re.Match") -> str:
    ctx.state["stopwatch"] = time.time()
    ctx.state.pop("stopwatch_stopped", None)
    return "Stopwatch started."


@command("time.stopwatch_check", CAT, "Check the stopwatch",
         [r"(?:check|read|what is|how long on)(?: the| my)? (?:stopwatch|stop watch)(?: time| at)?", r"how long has it been", r"(?:lap|elapsed)(?: time)?",
          r"how much time has passed"],
         ["check the stopwatch", "how long has it been"])
def _stopwatch_check(ctx: Context, m: "re.Match") -> str:
    if "stopwatch_stopped" in ctx.state:
        return f"The stopwatch stopped at {_elapsed(ctx.state['stopwatch_stopped'])}."
    started = ctx.state.get("stopwatch")
    return f"{_elapsed(time.time() - started)} so far." if started else "The stopwatch isn't running. Say start the stopwatch."


@command("time.stopwatch_stop", CAT, "Stop the stopwatch",
         [r"(?:stop|end|pause|finish)(?: the| my)? (?:stopwatch|stop watch|timing)", r"stop timing(?: me)?"],
         ["stop the stopwatch"])
def _stopwatch_stop(ctx: Context, m: "re.Match") -> str:
    started = ctx.state.pop("stopwatch", None)
    if not started:
        return "The stopwatch isn't running."
    ctx.state["stopwatch_stopped"] = time.time() - started
    return f"Stopped at {_elapsed(ctx.state['stopwatch_stopped'])}."


@command("time.stopwatch_reset", CAT, "Reset the stopwatch",
         [r"(?:reset|clear|restart)(?: the| my)? (?:stopwatch|stop watch)"], ["reset the stopwatch"])
def _stopwatch_reset(ctx: Context, m: "re.Match") -> str:
    ctx.state.pop("stopwatch", None)
    ctx.state.pop("stopwatch_stopped", None)
    return "Stopwatch reset."


# ── Alarms (use Aven's scheduler, so they survive a restart) ──

def _schedule(ctx: Context, message: str, when: datetime) -> Optional[str]:
    scheduler = getattr(ctx.services, "scheduler", None)
    if scheduler is None:
        return None
    minutes = max((when - datetime.now()).total_seconds() / 60, 0.05)
    scheduler.create_reminder(message, minutes=minutes)
    return spoken_time(when)


@command("time.alarm", CAT, "Set an alarm for a time of day",
         [r"(?:set|create|add|make)(?: an?| my)? alarm (?:for|at) (?P<h>\d{1,2})(?::(?P<mi>\d{2}))?\s?(?P<ap>am|pm)?(?: (?P<day>today|tomorrow|tonight))?",
          r"wake me(?: up)?(?: (?P<day>today|tomorrow))? at (?P<h>\d{1,2})(?::(?P<mi>\d{2}))?\s?(?P<ap>am|pm)?(?: (?P<day2>today|tomorrow))?",
          r"alarm (?:for|at) (?P<h>\d{1,2})(?::(?P<mi>\d{2}))?\s?(?P<ap>am|pm)?"],
         ["set an alarm for 7 am", "wake me up at 6:30"])
def _alarm(ctx: Context, m: "re.Match") -> str:
    groups = m.groupdict()
    hour, minute = int(groups["h"]), int(groups.get("mi") or 0)
    ap = groups.get("ap")
    if ap == "pm" and hour < 12:
        hour += 12
    elif ap == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return "That isn't a time I understand."
    now = datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if not ap and hour <= 12:           # "alarm at 7" -> the next 7 o'clock, morning or evening
        while target <= now:
            target += timedelta(hours=12)
    elif target <= now or (groups.get("day") or groups.get("day2")) == "tomorrow" and target.date() == now.date():
        target += timedelta(days=1)
    spoken = _schedule(ctx, "Alarm! It's time.", target)
    if spoken is None:
        return "Alarms aren't available right now."
    day = "" if target.date() == now.date() else " tomorrow"
    return f"Alarm set for {spoken}{day}."


@command("time.alarm_in", CAT, "Set an alarm after a delay",
         [rf"(?:set|create)(?: an?)? alarm (?:in|for) (?P<n>{NUM}(?: {NUM})?) (?P<unit>minutes?|mins?|hours?|hrs?)(?: from now)?",
          rf"wake me(?: up)? in (?P<n>{NUM}(?: {NUM})?) (?P<unit>minutes?|mins?|hours?|hrs?)"],
         ["wake me up in 20 minutes"])
def _alarm_in(ctx: Context, m: "re.Match") -> str:
    when = datetime.now() + _delta(to_number(m.group("n")), m.group("unit"))
    spoken = _schedule(ctx, "Alarm! It's time.", when)
    return f"Alarm set for {spoken}." if spoken else "Alarms aren't available right now."
