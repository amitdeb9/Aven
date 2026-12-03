"""Knowledge commands that use free public services (no API key): Wikipedia, dictionary,
translation, weather details, prices, news. Each one fails politely when offline."""

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from src.commands.registry import NUM, Context, command, fmt_num, to_number

CAT = "Knowledge & Lookups"
OFFLINE = "I couldn't reach the internet for that."
_UA = "Aven/1.0 (macOS voice assistant)"
_cache: Dict[str, Tuple[float, Any]] = {}


def fetch(url: str, timeout: float = 6.0, ttl: float = 0) -> str:
    """GET a URL as text; results are cached for `ttl` seconds."""
    hit = _cache.get(url)
    if hit and ttl and time.time() - hit[0] < ttl:
        return hit[1]
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/json, text/plain, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8", "replace")
    if ttl:
        _cache[url] = (time.time(), text)
    return text


def fetch_json(url: str, timeout: float = 6.0, ttl: float = 0) -> Any:
    return json.loads(fetch(url, timeout, ttl))


def _short(text: str, sentences: int = 2, limit: int = 380) -> str:
    """The first couple of sentences, for speaking."""
    text = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", "", text or "")).strip()
    parts = re.split(r"(?<=[.!?])\s+", text)
    out = " ".join(parts[:sentences])
    return out if len(out) <= limit else out[:limit].rsplit(" ", 1)[0] + "…"


# ── Wikipedia ──

def wikipedia(topic: str) -> str:
    """A two-sentence summary of `topic`, or "" when Wikipedia has no page."""
    topic = topic.strip()
    if not topic:
        return ""
    try:
        search = fetch_json("https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search="
                            + urllib.parse.quote(topic), ttl=3600)
        title = search[1][0] if len(search) > 1 and search[1] else topic
        page = fetch_json("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"), safe=""),
                          ttl=3600)
    except Exception:
        return ""
    if page.get("type") == "disambiguation":
        return ""
    return _short(page.get("extract", ""))


@command("know.wikipedia", CAT, "Read a short Wikipedia summary",
         [r"(?:wikipedia|wiki)(?: search| lookup)?(?: for| about| on)? (?P<topic>.+)",
          r"(?:tell me about|what does wikipedia say about|look up) (?P<topic>.+?) (?:on|in|from) wikipedia",
          r"what does wikipedia say about (?P<topic>.+)"],
         ["wikipedia alan turing", "what does wikipedia say about black holes"], needs="internet")
def _wikipedia(ctx: Context, m: "re.Match") -> str:
    summary = wikipedia(m.group("topic"))
    return summary or f"I couldn't find {m.group('topic')} on Wikipedia."


def answer_question(text: str) -> str:
    """Basic mode (no AI brain): answer "who is / what is / tell me about X" from Wikipedia."""
    hit = re.match(r"^(?:who (?:is|was|are|were)|what (?:is|was|are|were)|tell me about|where is|explain|"
                   r"what do you know about|do you know(?: about)?)\s+(?:an? |the )?(?P<topic>[\w .,'\-]{2,60})$", text.strip().lower())
    if not hit:
        return ""
    topic = hit.group("topic").strip(" .?")
    if topic in ("it", "this", "that", "up", "going on", "happening", "new", "your name", "you", "me", "love", "life"):
        return ""
    return wikipedia(topic)


# ── Dictionary ──

def _dictionary(word: str) -> List[Dict[str, Any]]:
    return fetch_json("https://api.dictionaryapi.dev/api/v2/entries/en/" + urllib.parse.quote(word), ttl=3600)


@command("know.define", CAT, "Define a word",
         [r"(?:define|definition of|meaning of|what is the (?:meaning|definition) of) (?:the word )?(?P<word>[a-z\-']+)",
          r"what does (?:the word )?(?P<word>[a-z\-']+) mean", r"what is the meaning of (?:the word )?(?P<word>[a-z\-']+)"],
         ["define serendipity", "what does ephemeral mean"], needs="internet",
         when=lambda m: m.group("word") not in ("life", "this", "that", "it", "clipboard"))
def _define(ctx: Context, m: "re.Match") -> str:
    word = m.group("word")
    try:
        entry = _dictionary(word)[0]
    except Exception:
        return f"I couldn't find a definition for {word}."
    meaning = entry["meanings"][0]
    definition = meaning["definitions"][0]["definition"]
    return f"{word.capitalize()}, {meaning.get('partOfSpeech', 'word')}: {definition}"


def _datamuse(kind: str, word: str, limit: int = 6) -> List[str]:
    data = fetch_json(f"https://api.datamuse.com/words?{kind}={urllib.parse.quote(word)}&max={limit}", ttl=3600)
    return [d["word"] for d in data]


@command("know.synonyms", CAT, "Find synonyms for a word",
         [r"(?:synonyms?|another word|other words?|a different word) (?:for|of) (?P<word>[a-z\-' ]+)",
          r"what is (?:a |another |a different )?(?:synonym|word) for (?P<word>[a-z\-' ]+)"],
         ["synonyms for happy", "another word for important"], needs="internet")
def _synonyms(ctx: Context, m: "re.Match") -> str:
    word = m.group("word").strip()
    try:
        words = _datamuse("rel_syn", word) or _datamuse("ml", word)
    except Exception:
        return OFFLINE
    return f"Synonyms for {word}: {', '.join(words)}." if words else f"I couldn't find synonyms for {word}."


@command("know.antonyms", CAT, "Find the opposite of a word",
         [r"(?:antonyms?|opposites?) (?:for|of) (?P<word>[a-z\-' ]+)", r"what is the opposite of (?P<word>[a-z\-' ]+)"],
         ["opposite of generous"], needs="internet")
def _antonyms(ctx: Context, m: "re.Match") -> str:
    word = m.group("word").strip()
    try:
        words = _datamuse("rel_ant", word)
    except Exception:
        return OFFLINE
    return f"The opposite of {word}: {', '.join(words)}." if words else f"I couldn't find an opposite for {word}."


@command("know.rhymes", CAT, "Find words that rhyme",
         [r"(?:what rhymes with|rhymes? (?:for|with)|words? that rhymes? with) (?P<word>[a-z\-']+)"],
         ["what rhymes with orange"], needs="internet")
def _rhymes(ctx: Context, m: "re.Match") -> str:
    word = m.group("word")
    try:
        words = _datamuse("rel_rhy", word, 8)
    except Exception:
        return OFFLINE
    return f"Words that rhyme with {word}: {', '.join(words)}." if words else f"Nothing rhymes well with {word}."


# ── Translation ──

LANGUAGES = {
    "english": "en", "spanish": "es", "french": "fr", "german": "de", "italian": "it", "portuguese": "pt",
    "dutch": "nl", "russian": "ru", "arabic": "ar", "hindi": "hi", "bengali": "bn", "bangla": "bn",
    "urdu": "ur", "chinese": "zh-CN", "mandarin": "zh-CN", "japanese": "ja", "korean": "ko", "turkish": "tr",
    "vietnamese": "vi", "thai": "th", "indonesian": "id", "malay": "ms", "greek": "el", "hebrew": "he",
    "polish": "pl", "swedish": "sv", "norwegian": "no", "danish": "da", "finnish": "fi", "czech": "cs",
    "hungarian": "hu", "romanian": "ro", "ukrainian": "uk", "persian": "fa", "farsi": "fa", "tamil": "ta",
    "telugu": "te", "marathi": "mr", "gujarati": "gu", "punjabi": "pa", "nepali": "ne", "swahili": "sw",
    "filipino": "tl", "tagalog": "tl", "latin": "la", "irish": "ga", "catalan": "ca",
}
_LANG = "|".join(LANGUAGES)


def translate(text: str, target: str, source: str = "en") -> str:
    """Translate via MyMemory (free, no key). "" on failure."""
    pair = f"{source}|{LANGUAGES.get(target, target)}"
    url = "https://api.mymemory.translated.net/get?" + urllib.parse.urlencode({"q": text, "langpair": pair})
    try:
        data = fetch_json(url, timeout=8, ttl=3600)
    except Exception:
        return ""
    result = (data.get("responseData") or {}).get("translatedText") or ""
    if not result.strip():
        # The top entry is sometimes blank. Use another one only if it translates exactly this phrase:
        # near matches from the translation memory ("thank you for the lovely wish") would be wrong.
        wanted = text.strip().lower()
        exact = [m for m in data.get("matches") or [] if isinstance(m, dict) and (m.get("translation") or "").strip()
                 and (m.get("segment") or "").strip().lower() == wanted]
        exact.sort(key=lambda m: -float(m.get("quality") or 0))
        result = exact[0]["translation"] if exact else ""
    return "" if "INVALID" in result.upper() or "MYMEMORY WARNING" in result.upper() else result.strip()


@command("know.translate", CAT, "Translate a phrase into another language",
         [rf"translate (?P<text>.+?) (?:to|into|in) (?P<lang>{_LANG})(?: from (?P<src>{_LANG}))?",
          rf"how do (?:you|i) say (?P<text>.+?) in (?P<lang>{_LANG})",
          rf"what is (?P<text>.+?) in (?P<lang>{_LANG})", rf"say (?P<text>.+?) in (?P<lang>{_LANG})"],
         ["translate good morning to spanish", "how do you say thank you in japanese"], needs="internet",
         when=lambda m: not re.search(r"clipboard|what i copied|copied text", m.group("text")))
def _translate(ctx: Context, m: "re.Match") -> str:
    text, lang = m.group("text").strip(), m.group("lang")
    source = LANGUAGES.get(m.groupdict().get("src") or "english", "en")
    result = translate(text, lang, source)
    if not result:
        import subprocess
        subprocess.run(["open", "https://translate.google.com/?sl=auto&tl=" + LANGUAGES[lang].split("-")[0]
                        + "&text=" + urllib.parse.quote(text)], capture_output=True, timeout=5)
        return f"I couldn't translate that myself, so I opened Google Translate for {lang.title()}."
    return f"In {lang.title()}, {text} is: {result}"


# ── Weather details (wttr.in) ──

def _weather(location: str = "") -> Dict[str, Any]:
    return fetch_json(f"https://wttr.in/{urllib.parse.quote(location.strip())}?format=j1", timeout=7, ttl=600)


_LOC = r"(?: (?:in|at|for) (?P<loc>[a-z .\-]+?))?"
_DAYS = r"today|tonight|tomorrow|this (?:morning|afternoon|evening)|right now|now"
_DAY = rf"(?: (?P<day>{_DAYS}))?"
_DAY2 = rf"(?: (?P<day2>{_DAYS}))?"


def _where(location: Optional[str]) -> str:
    return f" in {location.strip().title()}" if location and location.strip() else ""


def _clean_loc(m: "re.Match") -> str:
    loc = (m.groupdict().get("loc") or "").strip()
    return re.sub(r"\b(?:today|tonight|tomorrow|now|right now)\b", "", loc).strip()


@command("know.rain", CAT, "Will it rain today or tomorrow?",
         [rf"(?:will|is|does) it(?: going to| gonna)? (?:rain|raining|be raining|be rainy|snow|snowing){_DAY}{_LOC}{_DAY2}",
          rf"(?:do i|will i|should i) (?:need|take|bring|carry) (?:an? |my )?(?:umbrella|raincoat|jacket){_DAY}{_LOC}",
          rf"(?:chance|chances|probability) of rain{_DAY}{_LOC}", rf"is it (?:raining|rainy){_DAY}{_LOC}",
          rf"rain(?: forecast)?{_DAY}{_LOC}"],
         ["will it rain today", "do i need an umbrella tomorrow"], needs="internet")
def _rain(ctx: Context, m: "re.Match") -> str:
    groups = m.groupdict()
    day = groups.get("day") or groups.get("day2") or "today"
    loc = _clean_loc(m)
    try:
        data = _weather(loc)
        index = 1 if day == "tomorrow" else 0
        hours = data["weather"][index]["hourly"]
    except Exception:
        return OFFLINE
    if index == 0:
        now_slot = datetime.now().hour // 3
        hours = hours[now_slot:] or hours
    chance = max(int(h.get("chanceofrain", 0)) for h in hours)
    label = "tomorrow" if index else "for the rest of today"
    if chance >= 60:
        return f"Yes, rain is likely {label}{_where(loc)}, about {chance} percent. Take an umbrella."
    if chance >= 30:
        return f"Maybe. There's a {chance} percent chance of rain {label}{_where(loc)}."
    return f"No rain expected {label}{_where(loc)}. The chance is {chance} percent."


@command("know.forecast_tomorrow", CAT, "Tomorrow's weather forecast",
         [rf"(?:what is |how is |show me |tell me )?(?:the )?(?:weather|forecast|temperature)(?: forecast)?(?: like| going to be)?(?: for)? tomorrow{_LOC}",
          rf"tomorrow s (?:weather|forecast|temperature){_LOC}", rf"(?:will|is) it (?:be |going to be )?(?:hot|cold|warm|sunny|cloudy|windy) tomorrow{_LOC}",
          rf"how (?:hot|cold|warm) will it be tomorrow{_LOC}"],
         ["what is the weather tomorrow", "tomorrow's forecast"], needs="internet")
def _forecast_tomorrow(ctx: Context, m: "re.Match") -> str:
    loc = _clean_loc(m)
    try:
        day = _weather(loc)["weather"][1]
    except Exception:
        return OFFLINE
    desc = day["hourly"][4]["weatherDesc"][0]["value"].strip().lower()
    rain = max(int(h.get("chanceofrain", 0)) for h in day["hourly"])
    return (f"Tomorrow{_where(loc)}: {desc}, high of {day['maxtempC']} and low of {day['mintempC']} degrees Celsius, "
            f"with a {rain} percent chance of rain.")


@command("know.forecast_week", CAT, "The next three days of weather",
         [rf"(?:what is |show me |tell me )?(?:the )?(?:weather|forecast)(?: forecast)? (?:for |of )?(?:the |this )?(?:week|next (?:few|three|3) days|coming days|weekend){_LOC}",
          rf"(?:weekly|three day|3 day|weekend) (?:weather|forecast)(?: forecast)?{_LOC}"],
         ["weather for the week", "three day forecast"], needs="internet")
def _forecast_week(ctx: Context, m: "re.Match") -> str:
    loc = _clean_loc(m)
    try:
        days = _weather(loc)["weather"][:3]
    except Exception:
        return OFFLINE
    parts = []
    for day in days:
        name = datetime.strptime(day["date"], "%Y-%m-%d").strftime("%A")
        desc = day["hourly"][4]["weatherDesc"][0]["value"].strip().lower()
        parts.append(f"{name}, {desc}, {day['mintempC']} to {day['maxtempC']} degrees")
    return f"Forecast{_where(loc)}: " + "; ".join(parts) + "."


def _astro(kind: str, loc: str) -> str:
    try:
        astro = _weather(loc)["weather"][0]["astronomy"][0]
    except Exception:
        return OFFLINE
    if kind == "moon":
        return f"The moon is in its {astro['moon_phase'].lower()} phase, {astro['moon_illumination']} percent lit."
    return f"{kind.capitalize()} is at {astro[kind].lstrip('0')}{_where(loc)}."


@command("know.sunrise", CAT, "Today's sunrise time",
         [rf"(?:when|what time) (?:is|does|will) (?:the )?(?:sunrise|sun rise|sun come up|sun (?:going to )?rise)(?: today| tomorrow)?{_LOC}",
          rf"sunrise(?: time)?(?: today)?{_LOC}"],
         ["what time is sunrise"], needs="internet")
def _sunrise(ctx: Context, m: "re.Match") -> str:
    return _astro("sunrise", _clean_loc(m))


@command("know.sunset", CAT, "Today's sunset time",
         [rf"(?:when|what time) (?:is|does|will) (?:the )?(?:sunset|sun set|sun go down|sun (?:going to )?set|it get dark)(?: today| tonight)?{_LOC}",
          rf"sunset(?: time)?(?: today| tonight)?{_LOC}"],
         ["when is sunset"], needs="internet")
def _sunset(ctx: Context, m: "re.Match") -> str:
    return _astro("sunset", _clean_loc(m))


@command("know.moon", CAT, "The current moon phase",
         [r"(?:what is (?:the |tonight s )?)?(?:moon phase|phase of the moon)(?: tonight| today)?", r"is (?:it|there) a full moon(?: tonight| today)?",
          r"how (?:full|big) is the moon(?: tonight)?", r"what (?:does|is) the moon (?:look )?like tonight"],
         ["what is the moon phase"], needs="internet")
def _moon(ctx: Context, m: "re.Match") -> str:
    return _astro("moon", "")


def _current(field: str, loc: str) -> Optional[str]:
    try:
        return str(_weather(loc)["current_condition"][0][field])
    except Exception:
        return None


@command("know.humidity", CAT, "Current humidity", [rf"(?:what is (?:the )?|how (?:is|high is) the )?humidity(?: level)?(?: like)?(?: today| now| right now)?{_LOC}",
                                                    rf"how humid is it(?: today| now| right now| outside)?{_LOC}"],
         ["what is the humidity"], needs="internet")
def _humidity(ctx: Context, m: "re.Match") -> str:
    value = _current("humidity", _clean_loc(m))
    return f"Humidity is {value} percent{_where(_clean_loc(m))}." if value else OFFLINE


@command("know.wind", CAT, "Current wind speed", [rf"(?:what is (?:the )?|how (?:is|strong is) the )?wind(?: speed)?(?: like)?(?: today| now| right now)?{_LOC}",
                                                  rf"how windy is it(?: today| now| right now| outside)?{_LOC}", rf"is it windy(?: today| outside)?{_LOC}"],
         ["how windy is it"], needs="internet")
def _wind(ctx: Context, m: "re.Match") -> str:
    loc = _clean_loc(m)
    value = _current("windspeedKmph", loc)
    return f"The wind is {value} kilometers per hour{_where(loc)}." if value else OFFLINE


@command("know.feels_like", CAT, "What the temperature feels like",
         [rf"what does it feel like(?: outside| today| now| right now)?{_LOC}", rf"(?:feels like|real feel)(?: temperature)?{_LOC}",
          rf"how (?:hot|cold|warm) is it(?: outside| today| now| right now)?{_LOC}", rf"is it (?:hot|cold|warm|chilly|freezing)(?: outside| today| now| right now)?{_LOC}"],
         ["how hot is it outside", "is it cold outside"], needs="internet")
def _feels_like(ctx: Context, m: "re.Match") -> str:
    loc = _clean_loc(m)
    temp, feels = _current("temp_C", loc), _current("FeelsLikeC", loc)
    if temp is None:
        return OFFLINE
    return f"It's {temp} degrees Celsius{_where(loc)}, and feels like {feels}."


@command("know.uv", CAT, "Current UV index", [rf"(?:what is (?:the )?)?uv(?: index| level)?(?: today| now| right now)?{_LOC}",
                                              rf"(?:do i|should i) (?:need|wear|put on) sunscreen(?: today)?{_LOC}"],
         ["what is the uv index"], needs="internet")
def _uv(ctx: Context, m: "re.Match") -> str:
    value = _current("uvIndex", _clean_loc(m))
    if value is None:
        return OFFLINE
    level = int(float(value))
    advice = "low, no sunscreen needed" if level < 3 else ("moderate, sunscreen is a good idea" if level < 6 else "high, wear sunscreen")
    return f"The UV index is {level}, {advice}."


# ── Prices ──

_COINS = {
    "bitcoin": "bitcoin", "btc": "bitcoin", "ethereum": "ethereum", "eth": "ethereum", "ether": "ethereum",
    "solana": "solana", "sol": "solana", "dogecoin": "dogecoin", "doge": "dogecoin", "cardano": "cardano", "ada": "cardano",
    "ripple": "ripple", "xrp": "ripple", "litecoin": "litecoin", "ltc": "litecoin", "bnb": "binancecoin",
    "binance coin": "binancecoin", "polkadot": "polkadot", "tether": "tether", "usdt": "tether", "tron": "tron",
    "chainlink": "chainlink", "avalanche": "avalanche-2", "shiba inu": "shiba-inu", "shiba": "shiba-inu",
    "toncoin": "the-open-network", "ton": "the-open-network", "monero": "monero", "pepe": "pepe", "sui": "sui",
}
_COIN_ALT = "|".join(sorted(_COINS, key=len, reverse=True))


@command("know.crypto", CAT, "Live cryptocurrency price",
         [rf"(?:what is (?:the )?|check (?:the )?|how much is (?:one |a |1 )?)?(?:current |live )?(?:price of )?(?P<coin>{_COIN_ALT})(?: price| worth| at| trading at| today| right now| now| in dollars| in usd)*",
          rf"(?P<coin>{_COIN_ALT}) (?:price|value|rate)"],
         ["bitcoin price", "how much is ethereum"], needs="internet",
         when=lambda m: m.group(0) not in ("sol", "ada", "ton", "pepe", "sui", "ether", "shiba", "tron", "tether", "avalanche", "monero"))
def _crypto(ctx: Context, m: "re.Match") -> str:
    coin = _COINS[m.group("coin")]
    try:
        data = fetch_json(f"https://api.coingecko.com/api/v3/simple/price?ids={coin}&vs_currencies=usd&include_24hr_change=true", ttl=60)
        price, change = data[coin]["usd"], data[coin].get("usd_24h_change") or 0
    except Exception:
        return "I couldn't get crypto prices right now."
    direction = "up" if change >= 0 else "down"
    return f"{m.group('coin').title()} is at {fmt_num(price, 4 if price < 1 else 2)} dollars, {direction} {abs(change):.1f} percent today."


_TICKERS = {
    "apple": "aapl", "microsoft": "msft", "google": "googl", "alphabet": "googl", "amazon": "amzn", "tesla": "tsla",
    "meta": "meta", "facebook": "meta", "nvidia": "nvda", "netflix": "nflx", "amd": "amd", "intel": "intc",
    "ibm": "ibm", "oracle": "orcl", "salesforce": "crm", "adobe": "adbe", "disney": "dis", "nike": "nke",
    "coca cola": "ko", "pepsi": "pep", "walmart": "wmt", "boeing": "ba", "uber": "uber", "airbnb": "abnb",
    "spotify": "spot", "paypal": "pypl", "visa": "v", "mastercard": "ma", "jpmorgan": "jpm", "palantir": "pltr",
    "shopify": "shop", "zoom": "zm", "starbucks": "sbux", "mcdonalds": "mcd", "ford": "f", "qualcomm": "qcom",
}
_TICKER_ALT = "|".join(sorted(_TICKERS, key=len, reverse=True))


@command("know.stock", CAT, "Open the live stock quote for a company or ticker",
         [rf"(?:what is (?:the )?|check (?:the )?|how is |show (?:me )?(?:the )?)?(?:current )?(?:(?:stock|share) price (?:of|for) )?(?P<name>{_TICKER_ALT}) (?:stock|shares?)(?: price| doing| trading at| today| at)*",
          rf"(?:what is (?:the )?|check (?:the )?|show (?:me )?(?:the )?)?(?:stock|share) price (?:of|for) (?P<name>{_TICKER_ALT}|[a-z]{{1,5}})",
          r"(?:stock|ticker) (?P<name>[a-z]{1,5})(?: price)?"],
         ["apple stock price", "stock price of tesla"], needs="internet",
         when=lambda m: m.group("name") not in ("price", "prices", "market", "news", "the", "my"))
def _stock(ctx: Context, m: "re.Match") -> str:
    # Quote services refuse automated readers, so the live quote opens in the browser instead of being scraped
    import subprocess
    name = m.group("name")
    ticker = _TICKERS.get(name, name).upper()
    subprocess.run(["open", f"https://finance.yahoo.com/quote/{urllib.parse.quote(ticker)}"], capture_output=True, timeout=5)
    return f"I opened the live quote for {name.title() if name in _TICKERS else ticker}."


CURRENCIES = {
    "usd": "USD", "dollar": "USD", "dollars": "USD", "us dollar": "USD", "us dollars": "USD", "bucks": "USD",
    "eur": "EUR", "euro": "EUR", "euros": "EUR", "gbp": "GBP", "pound": "GBP", "pounds": "GBP", "sterling": "GBP",
    "inr": "INR", "rupee": "INR", "rupees": "INR", "indian rupee": "INR", "indian rupees": "INR",
    "bdt": "BDT", "taka": "BDT", "jpy": "JPY", "yen": "JPY", "cny": "CNY", "yuan": "CNY", "rmb": "CNY",
    "aud": "AUD", "australian dollar": "AUD", "australian dollars": "AUD", "cad": "CAD", "canadian dollar": "CAD",
    "canadian dollars": "CAD", "chf": "CHF", "franc": "CHF", "francs": "CHF", "sgd": "SGD", "singapore dollar": "SGD",
    "singapore dollars": "SGD", "aed": "AED", "dirham": "AED", "dirhams": "AED", "sar": "SAR", "riyal": "SAR",
    "riyals": "SAR", "pkr": "PKR", "pakistani rupee": "PKR", "pakistani rupees": "PKR", "krw": "KRW", "won": "KRW",
    "thb": "THB", "baht": "THB", "myr": "MYR", "ringgit": "MYR", "idr": "IDR", "rupiah": "IDR", "php": "PHP",
    "peso": "MXN", "pesos": "MXN", "mxn": "MXN", "brl": "BRL", "real": "BRL", "reais": "BRL", "zar": "ZAR",
    "rand": "ZAR", "try": "TRY", "lira": "TRY", "rub": "RUB", "ruble": "RUB", "rubles": "RUB", "sek": "SEK",
    "krona": "SEK", "nok": "NOK", "dkk": "DKK", "nzd": "NZD", "hkd": "HKD", "hong kong dollar": "HKD",
    "hong kong dollars": "HKD", "egp": "EGP", "ngn": "NGN", "naira": "NGN", "kwd": "KWD", "dinar": "KWD",
    "qar": "QAR", "lkr": "LKR", "npr": "NPR", "vnd": "VND", "dong": "VND", "pln": "PLN", "zloty": "PLN",
}
_CUR_ALT = "|".join(sorted(CURRENCIES, key=len, reverse=True))


def live_rate(base: str, quote: str) -> Optional[float]:
    """Today's exchange rate between two ISO currency codes; None when offline."""
    try:
        data = fetch_json(f"https://open.er-api.com/v6/latest/{base}", ttl=3600)
        return float(data["rates"][quote])
    except Exception:
        return None


def convert_currency(amount: float, src: str, dst: str) -> str:
    """Spoken live conversion, or "" when either currency is unknown or the service is unreachable."""
    base, quote = CURRENCIES.get(src.strip().lower()), CURRENCIES.get(dst.strip().lower())
    if not base or not quote:
        return ""
    rate = live_rate(base, quote)
    if rate is None:
        return ""
    return f"{fmt_num(amount)} {base} is {fmt_num(amount * rate)} {quote} at today's rate."


@command("know.exchange_rate", CAT, "Live exchange rate between two currencies",
         [rf"(?:what is (?:the )?)?(?:exchange |conversion )?rate (?:of |for |from |between )?(?:the )?(?P<a>{_CUR_ALT}) (?:to|in|and|vs|against) (?:the )?(?P<b>{_CUR_ALT})",
          rf"(?P<a>{_CUR_ALT}) (?:to|vs) (?P<b>{_CUR_ALT})(?: rate| exchange rate)?",
          rf"how (?:much|many) (?:is |are )?(?:an? |one |1 )?(?P<a>{_CUR_ALT}) (?:in|to|worth in) (?P<b>{_CUR_ALT})",
          rf"how many (?P<b>{_CUR_ALT}) (?:is|are|in|to|for|per)(?: an?| one| 1)? (?P<a>{_CUR_ALT})"],
         ["dollar to taka rate", "how much is a euro in rupees"], needs="internet")
def _exchange_rate(ctx: Context, m: "re.Match") -> str:
    return convert_currency(1, m.group("a"), m.group("b")) or "I couldn't get exchange rates right now."


@command("know.convert_currency", CAT, "Convert an amount between currencies at today's rate",
         [rf"(?:convert |change |how much is |what is |what are )?(?P<n>{NUM}(?: {NUM})?(?: (?:thousand|million|lakh|crore|k))?) (?P<a>{_CUR_ALT}) (?:to|in|into|worth in) (?P<b>{_CUR_ALT})"],
         ["convert 250 euros to yen", "how much is 5000 yen in dollars"], needs="internet",
         when=lambda m: not {CURRENCIES[m.group("a")], CURRENCIES[m.group("b")]} <= {"USD", "EUR", "GBP", "INR", "BDT"})
def _convert_currency(ctx: Context, m: "re.Match") -> str:
    return convert_currency(_amount(m.group("n")), m.group("a"), m.group("b")) or "I couldn't get exchange rates right now."


def _amount(text: str) -> float:
    scale = {"thousand": 1e3, "k": 1e3, "million": 1e6, "lakh": 1e5, "crore": 1e7}
    words = text.split()
    factor = scale.get(words[-1], 1) if words else 1
    if factor != 1:
        words = words[:-1]
    return (to_number(" ".join(words)) or 1) * factor


# ── News & facts ──

@command("know.hacker_news", CAT, "Top stories on Hacker News",
         [r"(?:what is |read |show |tell me )?(?:the )?(?:top|trending|latest|new)?(?: stories)?(?: on| from| in)? ?hacker news(?: top stories| headlines| today)?",
          r"(?:top )?tech (?:news|headlines)(?: today)?"],
         ["top stories on hacker news", "tech news"], needs="internet")
def _hacker_news(ctx: Context, m: "re.Match") -> str:
    try:
        from concurrent.futures import ThreadPoolExecutor
        ids = fetch_json("https://hacker-news.firebaseio.com/v0/topstories.json", ttl=600)[:3]
        with ThreadPoolExecutor(max_workers=3) as pool:      # the three stories at once, not one after another
            titles = list(pool.map(lambda i: fetch_json(f"https://hacker-news.firebaseio.com/v0/item/{i}.json", ttl=600)["title"], ids))
    except Exception:
        return OFFLINE
    return "Top on Hacker News: " + "; ".join(titles) + "."


@command("know.on_this_day", CAT, "What happened on this day in history",
         [r"(?:what happened )?(?:on this day|today) in history", r"on this day", r"what happened (?:on this day|today in history)",
          r"(?:this day|today) in history"],
         ["on this day in history"], needs="internet")
def _on_this_day(ctx: Context, m: "re.Match") -> str:
    now = datetime.now()
    try:
        data = fetch_json(f"https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/selected/{now.month:02d}/{now.day:02d}", ttl=21600)
        events = data["selected"][:2]
    except Exception:
        return OFFLINE
    if not events:
        return "I couldn't find anything for today."
    return "On this day: " + " Also, ".join(f"in {e['year']}, {_short(e['text'], 1, 220)}" for e in events)


@command("know.random_fact", CAT, "A random fact from the internet",
         [r"(?:tell me|give me|say)(?: an?| another| some)? (?:random |interesting |cool |new )(?:fact|facts)",
          r"(?:random|interesting) fact", r"surprise me(?: with a fact)?", r"teach me something(?: new)?", r"tell me something (?:interesting|i dont know|new)"],
         ["tell me a random fact", "teach me something new"], needs="internet")
def _random_fact(ctx: Context, m: "re.Match") -> str:
    try:
        return fetch_json("https://uselessfacts.jsph.pl/api/v2/facts/random?language=en", timeout=5)["text"].strip()
    except Exception:
        from src.commands.fun import offline_fact
        return offline_fact()


@command("know.location", CAT, "Roughly where you are (from your internet address)",
         [r"where am i(?: right now| now)?", r"what (?:city|town|country) am i in", r"what is my (?:current )?location", r"my location"],
         ["where am i"], needs="internet")
def _location(ctx: Context, m: "re.Match") -> str:
    try:
        data = fetch_json("https://ipapi.co/json/", ttl=1800)
        city, country = data.get("city"), data.get("country_name")
    except Exception:
        return OFFLINE
    return f"You appear to be in {city}, {country}." if city else "I couldn't work out your location."


@command("know.number_fact", CAT, "Trivia about a number",
         [rf"(?:tell me|give me)(?: an?)? (?:fact|trivia|something) about (?:the number )?(?P<n>\d{{1,6}})", rf"number fact(?: about| for)? (?P<n>\d{{1,6}})"],
         ["tell me a fact about the number 42"], needs="internet")
def _number_fact(ctx: Context, m: "re.Match") -> str:
    try:
        return fetch(f"http://numbersapi.com/{m.group('n')}/trivia", timeout=5).strip()
    except Exception:
        n = int(m.group("n"))
        return f"{n} is {'even' if n % 2 == 0 else 'odd'}, and its square is {fmt_num(n * n)}."
