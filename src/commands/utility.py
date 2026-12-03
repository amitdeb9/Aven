"""Offline utilities: maths, unit conversion, number bases, money helpers, generators, spelling."""

import math
import re
import secrets
import string
import subprocess
import uuid
from typing import Dict, Optional, Tuple

from src.commands.registry import NUM, Context, command, fmt_num, to_number

CAT = "Calculator & Converters"
N = rf"(?:-?{NUM}(?: {NUM})?)"


def _copy(text: str) -> None:
    subprocess.run(["pbcopy"], input=text.encode("utf-8"), timeout=2)


# ── Maths ──

@command("math.sqrt", CAT, "Square root or cube root",
         [rf"(?:what is (?:the )?)?(?P<kind>square|cube) root of (?P<n>{N})", rf"(?P<kind>square|cube) root (?P<n>{N})", rf"root of (?P<n>{N})"],
         ["square root of 144", "cube root of 27"])
def _sqrt(ctx: Context, m: "re.Match") -> str:
    n = to_number(m.group("n"))
    cube = m.groupdict().get("kind") == "cube"
    if n < 0 and not cube:
        return "Negative numbers have no real square root."
    result = math.copysign(abs(n) ** (1 / 3), n) if cube else math.sqrt(n)
    return f"The {'cube' if cube else 'square'} root of {fmt_num(n)} is {fmt_num(result, 4)}."


@command("math.power", CAT, "Powers: squared, cubed, to the power of",
         [rf"(?:what is )?(?P<n>{N}) (?P<kind>squared|cubed)", rf"(?:what is )?(?P<n>{N}) (?:to the power(?: of)?|raised to(?: the power(?: of)?)?|to the) (?P<p>{N})(?:th|st|nd|rd)?(?: power)?",
          rf"(?:what is )?(?P<n>{N}) power (?P<p>{N})"],
         ["12 squared", "2 to the power of 10"])
def _power(ctx: Context, m: "re.Match") -> str:
    n = to_number(m.group("n"))
    kind = m.groupdict().get("kind")
    p = 2 if kind == "squared" else 3 if kind == "cubed" else to_number(m.group("p"))
    try:
        result = n ** p
    except OverflowError:
        return "That number is too big for me."
    if abs(result) > 1e15:
        return f"That's about {result:.3e}."
    return f"{fmt_num(n)} to the power of {fmt_num(p)} is {fmt_num(result, 4)}."


@command("math.factorial", CAT, "Factorial of a number", [rf"(?:what is (?:the )?)?factorial of (?P<n>{NUM})", rf"(?:what is )?(?P<n>{NUM}) factorial"],
         ["factorial of 6"])
def _factorial(ctx: Context, m: "re.Match") -> str:
    n = int(to_number(m.group("n")))
    if n > 20:
        return f"{n} factorial is about {math.factorial(min(n, 170)):.3e}." if n <= 170 else "That's too big to say."
    return f"{n} factorial is {fmt_num(math.factorial(n))}."


def _is_prime(n: int) -> bool:
    if n < 2:
        return False
    return all(n % i for i in range(2, int(math.isqrt(n)) + 1))


@command("math.prime", CAT, "Check whether a number is prime", [rf"is (?P<n>{NUM}(?: {NUM})?) (?:a )?prime(?: number)?"], ["is 97 a prime number"])
def _prime(ctx: Context, m: "re.Match") -> str:
    n = int(to_number(m.group("n")))
    if n > 10 ** 12:
        return "That's too big for me to check quickly."
    if _is_prime(n):
        return f"Yes, {fmt_num(n)} is prime."
    factor = next((i for i in range(2, int(math.isqrt(n)) + 1) if n % i == 0), None)
    return f"No, {fmt_num(n)} is not prime." + (f" It's divisible by {factor}." if factor else "")


@command("math.even_odd", CAT, "Check whether a number is even or odd", [rf"is (?P<n>{NUM}(?: {NUM})?) (?:an? )?(?:even|odd)(?: number)?(?: or (?:even|odd))?"],
         ["is 42 even or odd"])
def _even_odd(ctx: Context, m: "re.Match") -> str:
    n = int(to_number(m.group("n")))
    return f"{fmt_num(n)} is {'even' if n % 2 == 0 else 'odd'}."


@command("math.percent_of", CAT, "What percentage one number is of another",
         [rf"(?:what |which )?(?:percent|percentage)(?: of (?P<b2>{N}))? is (?P<a>{N})(?: of (?P<b>{N}))?",
          rf"(?P<a>{N}) (?:is|as|out of) (?:what|a) (?:percent|percentage) of (?P<b>{N})", rf"(?P<a>{N}) out of (?P<b>{N})(?: as a (?:percent|percentage)| in percent)?"],
         ["what percent is 45 of 180", "30 out of 120 as a percentage"])
def _percent_of(ctx: Context, m: "re.Match") -> str:
    groups = m.groupdict()
    a, b = to_number(groups["a"]), to_number(groups.get("b") or groups.get("b2") or "0")
    if not b:
        return "I need two numbers for that."
    return f"{fmt_num(a)} is {fmt_num(a / b * 100)} percent of {fmt_num(b)}."


@command("math.percent_change", CAT, "Percentage change between two numbers",
         [rf"(?:what is the )?(?:percent|percentage) (?:change|increase|decrease|difference) (?:from|between) (?P<a>{N}) (?:to|and) (?P<b>{N})"],
         ["percentage change from 80 to 100"])
def _percent_change(ctx: Context, m: "re.Match") -> str:
    a, b = to_number(m.group("a")), to_number(m.group("b"))
    if not a:
        return "I can't measure a change from zero."
    change = (b - a) / abs(a) * 100
    return f"That's {'an increase' if change >= 0 else 'a decrease'} of {fmt_num(abs(change))} percent."


@command("math.percent_adjust", CAT, "Add or take a percentage (discounts, tax)",
         [rf"(?:what is )?(?P<n>{N})(?: dollars| taka| rupees| euros)? (?P<op>plus|minus|with|less|after) (?:an? )?(?P<p>{N}) percent(?: (?:tax|vat|discount|off|tip))?",
          rf"(?:what is )?(?P<p>{N}) percent (?P<op>off|discount on|tax on|vat on|added to|more than|less than) (?P<n>{N})(?: dollars| taka| rupees| euros)?"],
         ["200 minus 15 percent", "20 percent off 80"])
def _percent_adjust(ctx: Context, m: "re.Match") -> str:
    n, p, op = to_number(m.group("n")), to_number(m.group("p")), m.group("op")
    tail = m.group(0)
    down = op in ("minus", "less", "off", "discount on", "less than") or (op in ("with", "after") and re.search(r"discount|off", tail))
    part = n * p / 100
    result = n - part if down else n + part
    return f"{fmt_num(n)} {'minus' if down else 'plus'} {fmt_num(p)} percent is {fmt_num(result)}. The {fmt_num(p)} percent is {fmt_num(part)}."


@command("math.average", CAT, "Average of a list of numbers",
         [rf"(?:what is the )?(?P<kind>average|mean|sum|total|median) of (?P<nums>(?:{N}(?:,? and |, | and | )?)+)", rf"(?P<kind>add|sum|average)(?: up)? (?P<nums>(?:{N}(?:,? and |, | and | )?)+)"],
         ["average of 12 15 and 18", "sum of 4 8 15 16 23 42"])
def _average(ctx: Context, m: "re.Match") -> str:
    values = [to_number(tok) for tok in re.findall(rf"-?\d+(?:\.\d+)?", m.group("nums"))]
    if not values:
        values = [to_number(w) for w in re.split(r",| and ", m.group("nums")) if w.strip()]
    if not values:
        return "Give me the numbers."
    kind = m.group("kind")
    if kind in ("sum", "total", "add"):
        return f"The sum is {fmt_num(sum(values))}."
    if kind == "median":
        ordered = sorted(values)
        mid = len(ordered) // 2
        median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
        return f"The median is {fmt_num(median)}."
    return f"The average is {fmt_num(sum(values) / len(values))}."


@command("math.remainder", CAT, "Remainder of a division", [rf"(?:what is )?(?P<a>{N}) (?:mod|modulo|modulus) (?P<b>{N})",
                                                          rf"(?:what is the )?remainder (?:of|when) (?P<a>{N}) (?:divided by|is divided by|over) (?P<b>{N})"],
         ["17 mod 5"])
def _remainder(ctx: Context, m: "re.Match") -> str:
    a, b = to_number(m.group("a")), to_number(m.group("b"))
    return "You can't divide by zero." if not b else f"The remainder is {fmt_num(a % b)}."


@command("math.round", CAT, "Round a number", [rf"round (?P<n>{N})(?: to (?P<d>{NUM}) (?:decimal )?(?:places?|decimals?|digits?))?(?: (?P<dir>up|down))?"],
         ["round 3.14159 to 2 decimal places"])
def _round(ctx: Context, m: "re.Match") -> str:
    n = to_number(m.group("n"))
    digits = int(to_number(m.group("d"))) if m.group("d") else 0
    if m.group("dir") == "up":
        return f"{fmt_num(math.ceil(n))}."
    if m.group("dir") == "down":
        return f"{fmt_num(math.floor(n))}."
    return f"{fmt_num(round(n, digits), max(digits, 0))}."


@command("math.circle", CAT, "Area and circumference of a circle",
         [rf"(?:what is the )?(?P<what>area|circumference|perimeter) of a circle (?:with|of|having)(?: a| an)? (?P<kind>radius|diameter)(?: of)? (?P<n>{N})"],
         ["area of a circle with radius 5"])
def _circle(ctx: Context, m: "re.Match") -> str:
    n = to_number(m.group("n"))
    radius = n / 2 if m.group("kind") == "diameter" else n
    if m.group("what") == "area":
        return f"The area is {fmt_num(math.pi * radius ** 2)}."
    return f"The circumference is {fmt_num(2 * math.pi * radius)}."


@command("math.pi", CAT, "Mathematical constants", [r"what is (?:the value of )?(?P<c>pi|e|eulers number|the golden ratio|tau)", r"value of (?P<c>pi|e|tau)"],
         ["what is pi"])
def _constant(ctx: Context, m: "re.Match") -> str:
    value = {"pi": math.pi, "e": math.e, "eulers number": math.e, "the golden ratio": (1 + 5 ** 0.5) / 2, "tau": math.tau}[m.group("c")]
    return f"{m.group('c').capitalize()} is about {value:.6f}."


# ── Number bases & roman numerals ──

@command("math.to_base", CAT, "Convert a number to binary, hex or octal",
         [rf"(?:convert |what is )?(?P<n>\d+) (?:to|in|into|as) (?P<base>binary|hex|hexadecimal|octal)"], ["convert 255 to binary", "255 in hex"])
def _to_base(ctx: Context, m: "re.Match") -> str:
    n, base = int(m.group("n")), m.group("base")
    text = bin(n)[2:] if base == "binary" else oct(n)[2:] if base == "octal" else hex(n)[2:].upper()
    spoken = " ".join(text) if len(text) <= 16 else text
    return f"{n} in {base} is {spoken}."


@command("math.from_base", CAT, "Convert binary, hex or octal to decimal",
         [r"(?:convert |what is )?(?P<base>binary|hex|hexadecimal|octal) (?P<n>[0-9a-f ]+) (?:to|in|into|as) (?:decimal|a number|base 10)",
          r"(?:convert |what is )?(?P<n>[0-9a-f]+) (?:in |from )?(?P<base>binary|hex|hexadecimal|octal) (?:to|in|into|as) (?:decimal|a number|base 10)"],
         ["binary 1010 to decimal", "hex ff to decimal"])
def _from_base(ctx: Context, m: "re.Match") -> str:
    base = {"binary": 2, "octal": 8}.get(m.group("base"), 16)
    try:
        value = int(m.group("n").replace(" ", ""), base)
    except ValueError:
        return f"That isn't a valid {m.group('base')} number."
    return f"That is {fmt_num(value)} in decimal."


_ROMAN = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
          (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


@command("math.to_roman", CAT, "Convert a number to roman numerals",
         [r"(?:convert |what is |write )?(?P<n>\d{1,4}) (?:to|in|into|as) roman(?: numerals?)?", r"roman numerals? (?:for|of) (?P<n>\d{1,4})"],
         ["2026 in roman numerals"])
def _to_roman(ctx: Context, m: "re.Match") -> str:
    n = int(m.group("n"))
    if not 0 < n < 4000:
        return "Roman numerals go from 1 to 3999."
    out, rest = "", n
    for value, numeral in _ROMAN:
        while rest >= value:
            out, rest = out + numeral, rest - value
    return f"{n} is {' '.join(out)} in roman numerals."


@command("math.from_roman", CAT, "Read a roman numeral",
         [r"(?:what is |convert )?(?:the )?roman numeral (?P<r>[ivxlcdm]+)(?: to (?:a )?number| in numbers)?", r"(?:what is |convert )?(?P<r>[ivxlcdm]{2,}) in (?:numbers|decimal|arabic numerals)"],
         ["roman numeral xiv"])
def _from_roman(ctx: Context, m: "re.Match") -> str:
    values = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
    total, prev = 0, 0
    for ch in reversed(m.group("r")):
        value = values[ch]
        total += -value if value < prev else value
        prev = max(prev, value)
    return f"{m.group('r').upper()} is {total}."


# ── Money helpers ──

@command("money.tip", CAT, "Work out a tip",
         [rf"(?:what is |calculate |how much is )?(?:an? )?(?P<p>{N}) percent tip (?:on|for|of)(?: a| an)? (?P<n>{N})(?: dollars?| bucks| taka| rupees| euros| bill)*",
          rf"(?:calculate |what is )?(?:the |a )?tip (?:on|for)(?: a| an)? (?P<n>{N})(?: dollars?| bucks| taka| rupees| euros| bill)*(?: at (?P<p>{N}) percent)?"],
         ["15 percent tip on 60 dollars", "tip on 85"])
def _tip(ctx: Context, m: "re.Match") -> str:
    n = to_number(m.group("n"))
    p = to_number(m.group("p")) if m.group("p") else 15
    tip = n * p / 100
    return f"A {fmt_num(p)} percent tip is {fmt_num(tip)}, so the total is {fmt_num(n + tip)}."


@command("money.split", CAT, "Split a bill between people",
         [rf"split (?:a |the )?(?:bill of |bill for |check of )?(?P<n>{N})(?: dollars?| bucks| taka| rupees| euros)? (?:between|among|by|with|for|into|across) (?P<k>{N})(?: people| persons| ways| of us| friends)?",
          rf"(?:what is )?(?P<n>{N})(?: dollars?| taka| rupees| euros)? (?:split|divided) (?:between|among|by) (?P<k>{N}) (?:people|persons|ways|friends)"],
         ["split 120 between 4 people"])
def _split(ctx: Context, m: "re.Match") -> str:
    n, k = to_number(m.group("n")), to_number(m.group("k"))
    return "I need at least one person." if k < 1 else f"That's {fmt_num(n / k)} each."


@command("money.loan", CAT, "Monthly payment on a loan",
         [rf"(?:what is the )?(?:monthly payment|emi|installment) (?:on|for)(?: a| an)?(?: loan of)? (?P<n>{N}(?: (?:thousand|million|lakh|crore|k))?)(?: dollars?| taka| rupees| loan)* at (?P<r>{N}) percent(?: interest)? (?:for|over) (?P<y>{N}) (?P<unit>years?|months?)"],
         ["monthly payment on 20000 at 6 percent for 5 years"])
def _loan(ctx: Context, m: "re.Match") -> str:
    from src.commands.knowledge import _amount
    principal, rate = _amount(m.group("n")), to_number(m.group("r")) / 100 / 12
    months = to_number(m.group("y")) * (12 if m.group("unit").startswith("y") else 1)
    if months <= 0:
        return "I need the length of the loan."
    payment = principal / months if rate == 0 else principal * rate / (1 - (1 + rate) ** -months)
    return (f"The monthly payment is about {fmt_num(payment)}, and you'd pay {fmt_num(payment * months - principal)} "
            "in interest overall.")


@command("health.bmi", CAT, "Body mass index",
         [rf"(?:what is (?:my|the) |calculate (?:my |the )?)?bmi(?: for| of| if i am| if i weigh)? (?P<w>{N}) ?(?:kg|kilos?|kilograms?)(?: and| at| with(?: a)? height(?: of)?)? (?P<h>{N}) ?(?P<hu>cm|centimeters?|m|meters?)"],
         ["bmi for 70 kg and 175 cm"])
def _bmi(ctx: Context, m: "re.Match") -> str:
    weight, height = to_number(m.group("w")), to_number(m.group("h"))
    height_m = height / 100 if m.group("hu").startswith("c") else height
    if not height_m:
        return "I need your height."
    bmi = weight / height_m ** 2
    band = "underweight" if bmi < 18.5 else "in the healthy range" if bmi < 25 else "overweight" if bmi < 30 else "in the obese range"
    return f"Your BMI is {bmi:.1f}, which is {band}."


# ── Unit conversion ──

# dimension -> unit -> factor to the base unit
_UNITS: Dict[str, Dict[str, float]] = {
    "length": {"mm": 0.001, "millimeter": 0.001, "millimeters": 0.001, "cm": 0.01, "centimeter": 0.01, "centimeters": 0.01,
               "m": 1, "meter": 1, "meters": 1, "metre": 1, "metres": 1, "km": 1000, "kilometer": 1000, "kilometers": 1000,
               "inch": 0.0254, "inches": 0.0254, "foot": 0.3048, "feet": 0.3048, "ft": 0.3048, "yard": 0.9144, "yards": 0.9144,
               "mile": 1609.344, "miles": 1609.344, "nautical mile": 1852, "nautical miles": 1852, "light year": 9.4607e15,
               "light years": 9.4607e15},
    "mass": {"mg": 1e-6, "milligram": 1e-6, "milligrams": 1e-6, "g": 0.001, "gram": 0.001, "grams": 0.001, "kg": 1, "kilo": 1,
             "kilos": 1, "kilogram": 1, "kilograms": 1, "ton": 1000, "tons": 1000, "tonne": 1000, "tonnes": 1000,
             "oz": 0.0283495, "ounce": 0.0283495, "ounces": 0.0283495, "lb": 0.453592, "lbs": 0.453592, "pound": 0.453592,
             "pounds": 0.453592, "stone": 6.35029, "stones": 6.35029},
    "volume": {"ml": 0.001, "milliliter": 0.001, "milliliters": 0.001, "l": 1, "liter": 1, "liters": 1, "litre": 1, "litres": 1,
               "gallon": 3.78541, "gallons": 3.78541, "quart": 0.946353, "quarts": 0.946353, "pint": 0.473176, "pints": 0.473176,
               "cup": 0.24, "cups": 0.24, "fluid ounce": 0.0295735, "fluid ounces": 0.0295735, "tablespoon": 0.0147868,
               "tablespoons": 0.0147868, "teaspoon": 0.00492892, "teaspoons": 0.00492892},
    "speed": {"kmh": 1, "km/h": 1, "kph": 1, "kilometers per hour": 1, "km per hour": 1, "mph": 1.609344, "miles per hour": 1.609344,
              "knot": 1.852, "knots": 1.852, "m/s": 3.6, "meters per second": 3.6},
    "data": {"bit": 0.125, "bits": 0.125, "byte": 1, "bytes": 1, "kb": 1e3, "kilobyte": 1e3, "kilobytes": 1e3, "mb": 1e6,
             "megabyte": 1e6, "megabytes": 1e6, "gb": 1e9, "gigabyte": 1e9, "gigabytes": 1e9, "tb": 1e12, "terabyte": 1e12,
             "terabytes": 1e12},
    "time": {"second": 1, "seconds": 1, "minute": 60, "minutes": 60, "hour": 3600, "hours": 3600, "day": 86400, "days": 86400,
             "week": 604800, "weeks": 604800, "month": 2629800, "months": 2629800, "year": 31557600, "years": 31557600,
             "decade": 315576000, "decades": 315576000, "century": 3155760000, "centuries": 3155760000},
    "area": {"square meter": 1, "square meters": 1, "sq m": 1, "square foot": 0.092903, "square feet": 0.092903, "sq ft": 0.092903,
             "acre": 4046.86, "acres": 4046.86, "hectare": 10000, "hectares": 10000, "square kilometer": 1e6,
             "square kilometers": 1e6, "square mile": 2.59e6, "square miles": 2.59e6, "katha": 66.89, "bigha": 1337.8},
    "energy": {"calorie": 4.184, "calories": 4.184, "kilocalorie": 4184, "kilocalories": 4184, "kcal": 4184, "joule": 1,
               "joules": 1, "kilojoule": 1000, "kilojoules": 1000, "kwh": 3.6e6, "kilowatt hour": 3.6e6, "kilowatt hours": 3.6e6},
}
_UNIT_DIM = {unit: dim for dim, table in _UNITS.items() for unit in table}
_UNIT_ALT = "|".join(sorted((re.escape(u) for u in _UNIT_DIM), key=len, reverse=True))
# Pairs the engine's original converter already answers (kept so its behaviour and tests don't change)
_LEGACY = {"km", "kilometer", "kilometers", "mile", "miles", "m", "meter", "meters", "feet", "ft", "inch", "inches", "cm",
           "centimeter", "centimeters", "kg", "kilo", "kilos", "kilogram", "kilograms", "lb", "lbs", "pound", "pounds"}


def convert(value: float, src: str, dst: str) -> Optional[float]:
    if _UNIT_DIM.get(src) is None or _UNIT_DIM.get(src) != _UNIT_DIM.get(dst):
        return None
    table = _UNITS[_UNIT_DIM[src]]
    return value * table[src] / table[dst]


def _convertible(m: "re.Match") -> bool:
    a, b = m.group("a"), m.group("b")
    return convert(1, a, b) is not None and not (a in _LEGACY and b in _LEGACY)


@command("convert.units", CAT, "Convert length, weight, volume, speed, data, time, area and energy",
         [rf"(?:convert |change |what is |what are |how much is |how many is )?(?P<n>{N}|an?) (?P<a>{_UNIT_ALT}) (?:to|in|into|as|equals how many) (?P<b>{_UNIT_ALT})",
          rf"how many (?P<b>{_UNIT_ALT}) (?:are |is )?(?:there )?(?:in|to|per|make)(?: an?)? (?P<n>{N}|an?)? ?(?P<a>{_UNIT_ALT})"],
         ["convert 5 gallons to liters", "how many ounces in a pound", "60 mph in kmh", "how many seconds in a day"],
         when=_convertible)
def _convert_units(ctx: Context, m: "re.Match") -> str:
    raw = (m.group("n") or "1").strip()
    value = 1.0 if raw in ("a", "an", "") else to_number(raw)
    a, b = m.group("a"), m.group("b")
    result = convert(value, a, b)
    return f"{fmt_num(value)} {a} is {fmt_num(result, 4 if result < 1 else 2)} {b}."


@command("convert.temperature", CAT, "Convert Celsius, Fahrenheit and Kelvin",
         [rf"(?:convert |what is )?(?P<n>{N}) (?:degrees? )?(?P<a>kelvin|k) (?:to|in|into) (?:degrees? )?(?P<b>celsius|fahrenheit|c|f)",
          rf"(?:convert |what is )?(?P<n>{N}) (?:degrees? )?(?P<a>celsius|fahrenheit|c|f) (?:to|in|into) (?P<b>kelvin|k)"],
         ["convert 300 kelvin to celsius"])
def _convert_temp(ctx: Context, m: "re.Match") -> str:
    n, a, b = to_number(m.group("n")), m.group("a")[0], m.group("b")[0]
    kelvin = n if a == "k" else n + 273.15 if a == "c" else (n - 32) * 5 / 9 + 273.15
    result = kelvin if b == "k" else kelvin - 273.15 if b == "c" else (kelvin - 273.15) * 9 / 5 + 32
    names = {"k": "Kelvin", "c": "degrees Celsius", "f": "degrees Fahrenheit"}
    return f"{fmt_num(n)} {names[a]} is {fmt_num(result)} {names[b]}."


# ── Generators ──

@command("gen.password", CAT, "Generate a strong password and copy it (never read aloud)",
         [rf"(?:generate|create|make|give me|suggest)(?: me)?(?: an?)?(?: new| strong| secure| random)*(?: (?P<n>{NUM}(?: {NUM})?)[ -](?:character|char|digit|letter))? password(?: (?:of|with) (?P<n2>{NUM}(?: {NUM})?) (?:characters|chars|letters))?",
          r"(?:new|random|strong) password"],
         ["generate a password", "create a 24 character password"])
def _password(ctx: Context, m: "re.Match") -> str:
    groups = m.groupdict()
    length = int(to_number(groups.get("n") or groups.get("n2") or "18") or 18)
    length = max(8, min(length, 64))
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_=+"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.islower() for c in password) and any(c.isupper() for c in password) and any(c.isdigit() for c in password):
            break
    _copy(password)
    return f"I made a {length} character password and copied it to your clipboard. I won't say it out loud."


@command("gen.pin", CAT, "Generate a random PIN and copy it",
         [rf"(?:generate|create|make|give me)(?: me)?(?: an?)?(?: new| random)*(?: (?P<n>{NUM})[ -]digit)? (?:pin|pin code|passcode)(?: number)?"],
         ["generate a 6 digit pin"])
def _pin(ctx: Context, m: "re.Match") -> str:
    length = max(4, min(int(to_number(m.group("n") or "4") or 4), 12))
    _copy("".join(secrets.choice(string.digits) for _ in range(length)))
    return f"I made a {length} digit PIN and copied it to your clipboard."


@command("gen.uuid", CAT, "Generate a UUID and copy it",
         [r"(?:generate|create|make|give me)(?: me)?(?: an?)?(?: new| random)? (?:uuid|guid|unique id)", r"new (?:uuid|guid)"], ["generate a uuid"])
def _uuid(ctx: Context, m: "re.Match") -> str:
    _copy(str(uuid.uuid4()))
    return "I generated a UUID and copied it to your clipboard."


@command("gen.lorem", CAT, "Copy placeholder text (lorem ipsum)",
         [rf"(?:generate|create|give me|copy|make)(?: me)?(?: some)?(?: (?P<n>{NUM}) (?:paragraphs?|sentences?) of)? (?:lorem ipsum|placeholder text|dummy text|filler text)",
          r"lorem ipsum"],
         ["generate lorem ipsum"])
def _lorem(ctx: Context, m: "re.Match") -> str:
    para = ("Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore "
            "magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo "
            "consequat. Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur.")
    count = max(1, min(int(to_number(m.groupdict().get("n") or "1") or 1), 10))
    _copy("\n\n".join([para] * count))
    return f"Copied {count} paragraph{'s' if count != 1 else ''} of placeholder text."


# ── Words ──

@command("word.spell", CAT, "Spell a word letter by letter",
         [r"(?:how do (?:you|i) spell|spell(?: out)?|what is the spelling of|spelling of)(?: the word)? (?P<word>[a-z\-' ]{2,40})"],
         ["how do you spell necessary", "spell rhythm"])
def _spell(ctx: Context, m: "re.Match") -> str:
    word = m.group("word").strip()
    letters = ", ".join(ch.upper() if ch != " " else "space" for ch in word)
    return f"{word.capitalize()} is spelled {letters}."


@command("word.count_letters", CAT, "Count the letters in a word or phrase",
         [r"how many (?P<what>letters|characters|vowels|consonants|words)(?: are)?(?: there)? in(?: the (?:word|phrase|sentence))? (?P<text>.+)"],
         ["how many letters in mississippi"],
         when=lambda m: not re.search(r"clipboard|alphabet|\b(?:a|an|one)\s+\w+$", m.group("text")) or len(m.group("text").split()) > 3)
def _count_letters(ctx: Context, m: "re.Match") -> str:
    text, what = m.group("text").strip(), m.group("what")
    letters = [c for c in text if c.isalpha()]
    count = {"letters": len(letters), "characters": len(text), "words": len(text.split()),
             "vowels": sum(c in "aeiou" for c in letters), "consonants": sum(c not in "aeiou" for c in letters)}[what]
    return f"{text.capitalize()} has {count} {what}."


@command("word.reverse", CAT, "Say a word backwards", [r"(?:reverse|say|spell) (?:the word )?(?P<word>[a-z\-' ]{2,40}) (?:backwards?|in reverse)",
                                                      r"what is (?P<word>[a-z\-' ]{2,40}) (?:backwards?|spelled backwards?|in reverse)"],
         ["say hello backwards"])
def _reverse(ctx: Context, m: "re.Match") -> str:
    word = m.group("word").strip()
    return f"{word.capitalize()} backwards is {word[::-1]}, spelled {', '.join(word[::-1].upper())}."


@command("word.palindrome", CAT, "Check whether a word is a palindrome", [r"is (?P<word>[a-z\-' ]{2,40}) a palindrome"], ["is racecar a palindrome"])
def _palindrome(ctx: Context, m: "re.Match") -> str:
    word = m.group("word").strip()
    compact = re.sub(r"[^a-z]", "", word)
    return f"Yes, {word} is a palindrome." if compact == compact[::-1] else f"No, {word} is not a palindrome."


@command("word.alphabet", CAT, "Position of a letter in the alphabet",
         [r"what (?:number|position) is (?:the letter )?(?P<l>[a-z]) in the alphabet", r"what is the (?P<n>\d{1,2})(?:st|nd|rd|th) letter of the alphabet"],
         ["what is the 10th letter of the alphabet"])
def _alphabet(ctx: Context, m: "re.Match") -> str:
    groups = m.groupdict()
    if groups.get("l"):
        return f"{groups['l'].upper()} is letter number {ord(groups['l']) - 96}."
    n = int(groups["n"])
    return f"Letter {n} is {chr(96 + n).upper()}." if 1 <= n <= 26 else "The alphabet has 26 letters."
