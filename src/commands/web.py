"""Web commands: open sites and addresses, search specific sites, create new documents online."""

import os
import re
import urllib.parse
from typing import Dict, List, Tuple

from src.commands.registry import Command, Context, add, command, sh

CAT = "Websites & Search"


def open_url(url: str) -> bool:
    if not re.match(r"^[a-z][a-z0-9+.\-]*:", url):
        url = "https://" + url
    ok, _ = sh(["open", url])
    return ok


# Sites opened by name. Names the engine already opens itself (youtube, facebook, google, github,
# gmail, chatgpt, reddit, twitter, linkedin, netflix, instagram) are left to it on purpose.
SITES: Dict[str, Tuple[str, List[str]]] = {
    "claude": ("https://claude.ai", ["claude", "claude ai"]),
    "gemini": ("https://gemini.google.com", ["gemini", "google gemini"]),
    "perplexity": ("https://www.perplexity.ai", ["perplexity"]),
    "copilot": ("https://copilot.microsoft.com", ["copilot", "microsoft copilot"]),
    "stackoverflow": ("https://stackoverflow.com", ["stack ?overflow"]),
    "amazon": ("https://www.amazon.com", ["amazon"]),
    "ebay": ("https://www.ebay.com", ["ebay"]),
    "wikipedia": ("https://www.wikipedia.org", ["wikipedia"]),
    "google drive": ("https://drive.google.com", ["(?:google )?drive", "my drive"]),
    "google docs": ("https://docs.google.com", ["google docs", "docs"]),
    "google sheets": ("https://sheets.google.com", ["google sheets", "sheets"]),
    "google slides": ("https://slides.google.com", ["google slides", "slides"]),
    "google calendar": ("https://calendar.google.com", ["google calendar"]),
    "google maps": ("https://maps.google.com", ["google maps"]),
    "google photos": ("https://photos.google.com", ["google photos"]),
    "google meet": ("https://meet.google.com", ["google meet"]),
    "google translate": ("https://translate.google.com", ["google translate", "translate"]),
    "google news": ("https://news.google.com", ["google news"]),
    "google keep": ("https://keep.google.com", ["google keep", "keep"]),
    "outlook": ("https://outlook.live.com", ["outlook", "hotmail"]),
    "yahoo mail": ("https://mail.yahoo.com", ["yahoo mail", "yahoo"]),
    "proton mail": ("https://mail.proton.me", ["proton ?mail", "proton"]),
    "whatsapp web": ("https://web.whatsapp.com", ["whatsapp web"]),
    "telegram web": ("https://web.telegram.org", ["telegram web"]),
    "messenger": ("https://www.messenger.com", ["messenger", "facebook messenger"]),
    "tiktok": ("https://www.tiktok.com", ["tik ?tok"]),
    "pinterest": ("https://www.pinterest.com", ["pinterest"]),
    "twitch": ("https://www.twitch.tv", ["twitch"]),
    "spotify web": ("https://open.spotify.com", ["spotify web", "web spotify"]),
    "soundcloud": ("https://soundcloud.com", ["sound ?cloud"]),
    "prime video": ("https://www.primevideo.com", ["prime video", "amazon prime"]),
    "disney plus": ("https://www.disneyplus.com", ["disney plus", "disney"]),
    "hulu": ("https://www.hulu.com", ["hulu"]),
    "imdb": ("https://www.imdb.com", ["imdb"]),
    "medium": ("https://medium.com", ["medium"]),
    "quora": ("https://www.quora.com", ["quora"]),
    "hacker news": ("https://news.ycombinator.com", ["hacker news", "y combinator"]),
    "product hunt": ("https://www.producthunt.com", ["product hunt"]),
    "dev.to": ("https://dev.to", ["dev to", "dev.to"]),
    "gitlab": ("https://gitlab.com", ["git ?lab"]),
    "bitbucket": ("https://bitbucket.org", ["bit ?bucket"]),
    "npm": ("https://www.npmjs.com", ["npm"]),
    "pypi": ("https://pypi.org", ["pypi", "pie pie"]),
    "docker hub": ("https://hub.docker.com", ["docker hub"]),
    "hugging face": ("https://huggingface.co", ["hugging ?face"]),
    "kaggle": ("https://www.kaggle.com", ["kaggle"]),
    "colab": ("https://colab.research.google.com", ["(?:google )?colab"]),
    "leetcode": ("https://leetcode.com", ["leet ?code"]),
    "codepen": ("https://codepen.io", ["code ?pen"]),
    "replit": ("https://replit.com", ["replit", "repl it"]),
    "vercel": ("https://vercel.com/dashboard", ["vercel"]),
    "netlify": ("https://app.netlify.com", ["netlify"]),
    "cloudflare": ("https://dash.cloudflare.com", ["cloudflare"]),
    "aws": ("https://console.aws.amazon.com", ["aws", "aws console", "amazon web services"]),
    "google cloud": ("https://console.cloud.google.com", ["google cloud", "gcp"]),
    "azure": ("https://portal.azure.com", ["azure"]),
    "firebase": ("https://console.firebase.google.com", ["firebase"]),
    "supabase": ("https://supabase.com/dashboard", ["supabase"]),
    "openrouter": ("https://openrouter.ai", ["open ?router"]),
    "google ai studio": ("https://aistudio.google.com", ["(?:google )?ai studio"]),
    "canva": ("https://www.canva.com", ["canva"]),
    "figma web": ("https://www.figma.com", ["figma web"]),
    "dribbble": ("https://dribbble.com", ["dribbble", "dribble"]),
    "behance": ("https://www.behance.net", ["behance"]),
    "unsplash": ("https://unsplash.com", ["unsplash"]),
    "trello": ("https://trello.com", ["trello"]),
    "jira": ("https://www.atlassian.com/software/jira", ["jira"]),
    "asana": ("https://app.asana.com", ["asana"]),
    "dropbox": ("https://www.dropbox.com/home", ["dropbox"]),
    "onedrive": ("https://onedrive.live.com", ["one ?drive"]),
    "icloud": ("https://www.icloud.com", ["icloud web", "icloud website", "icloud dot com", "icloud\\.com"]),
    "paypal": ("https://www.paypal.com", ["paypal", "pay pal"]),
    "coursera": ("https://www.coursera.org", ["coursera"]),
    "udemy": ("https://www.udemy.com", ["udemy"]),
    "khan academy": ("https://www.khanacademy.org", ["khan academy"]),
    "duolingo": ("https://www.duolingo.com", ["duolingo"]),
    "bbc": ("https://www.bbc.com/news", ["bbc", "bbc news"]),
    "cnn": ("https://www.cnn.com", ["cnn"]),
    "espn": ("https://www.espn.com", ["espn"]),
    "cricbuzz": ("https://www.cricbuzz.com", ["cric ?buzz"]),
    "speedtest": ("https://www.speedtest.net", ["speed ?test website", "speedtest.net"]),
    "booking": ("https://www.booking.com", ["booking", "booking.com"]),
    "airbnb": ("https://www.airbnb.com", ["airbnb", "air bnb"]),
    "uber": ("https://www.uber.com", ["uber"]),
    "flipkart": ("https://www.flipkart.com", ["flipkart"]),
    "daraz": ("https://www.daraz.com.bd", ["daraz"]),
    "aliexpress": ("https://www.aliexpress.com", ["ali ?express"]),
    "wolfram alpha": ("https://www.wolframalpha.com", ["wolfram(?: alpha)?"]),
    "archive": ("https://archive.org", ["internet archive", "wayback machine"]),
    "bing": ("https://www.bing.com", ["bing"]),
    "duckduckgo": ("https://duckduckgo.com", ["duck ?duck ?go"]),
}

_APP_FIRST = {"claude", "copilot", "perplexity", "outlook", "canva", "trello", "asana", "dropbox", "onedrive",
              "messenger", "tiktok", "twitch", "uber", "duolingo", "jira"}


def _installed_app(name: str) -> bool:
    wanted = re.sub(r"\W+", "", name.lower())
    for folder in ("/Applications", os.path.expanduser("~/Applications")):
        try:
            for item in os.listdir(folder):
                if item.endswith(".app") and re.sub(r"\W+", "", item[:-4].lower()) == wanted:
                    return True
        except OSError:
            continue
    return False


def _register_sites() -> None:
    for key, (url, names) in SITES.items():
        alt = "|".join(names)
        patterns = [rf"(?:open|go to|visit|launch|bring up|show me|take me to|browse to)(?: the)? (?:{alt})(?: website| site| page| dot com|\.com| app)?",
                    rf"(?:{alt}) (?:website|dot com)"]

        def handler(ctx: Context, m: "re.Match", key=key, url=url) -> str:
            if key in _APP_FIRST and _installed_app(key):
                sh(["open", "-a", key])
                return f"Opening {key.title()}."
            return f"Opening {key.title()}." if open_url(url) else f"I couldn't open {key}."

        example_name = re.sub(r"\(\?:[^)]*\)\s?|[?\\]", "", names[0]).strip()
        add(Command(f"site.{key.replace(' ', '_').replace('.', '_')}", CAT, f"Open {key.title()}",
                    [re.compile(p) for p in patterns], handler, [f"open {example_name}"]))


# ── Site-specific search ──

ENGINES: Dict[str, Tuple[str, List[str]]] = {
    "amazon": ("https://www.amazon.com/s?k={q}", ["amazon"]),
    "wikipedia": ("https://en.wikipedia.org/w/index.php?search={q}", ["wikipedia", "wiki"]),
    "github": ("https://github.com/search?q={q}", ["github", "git hub"]),
    "stack overflow": ("https://stackoverflow.com/search?q={q}", ["stack ?overflow"]),
    "reddit": ("https://www.reddit.com/search/?q={q}", ["reddit"]),
    "twitter": ("https://x.com/search?q={q}", ["twitter", "x\\.com"]),
    "linkedin": ("https://www.linkedin.com/search/results/all/?keywords={q}", ["linkedin", "linked in"]),
    "instagram": ("https://www.instagram.com/explore/search/keyword/?q={q}", ["instagram", "insta"]),
    "tiktok": ("https://www.tiktok.com/search?q={q}", ["tik ?tok"]),
    "pinterest": ("https://www.pinterest.com/search/pins/?q={q}", ["pinterest"]),
    "google maps": ("https://www.google.com/maps/search/{q}", ["google maps"]),
    "google images": ("https://www.google.com/search?tbm=isch&q={q}", ["google images", "images"]),
    "google news": ("https://news.google.com/search?q={q}", ["google news"]),
    "google scholar": ("https://scholar.google.com/scholar?q={q}", ["(?:google )?scholar"]),
    "bing": ("https://www.bing.com/search?q={q}", ["bing"]),
    "duckduckgo": ("https://duckduckgo.com/?q={q}", ["duck ?duck ?go"]),
    "spotify": ("https://open.spotify.com/search/{q}", ["spotify"]),
    "npm": ("https://www.npmjs.com/search?q={q}", ["npm"]),
    "pypi": ("https://pypi.org/search/?q={q}", ["pypi"]),
    "hugging face": ("https://huggingface.co/models?search={q}", ["hugging ?face"]),
    "arxiv": ("https://arxiv.org/search/?query={q}&searchtype=all", ["arxiv", "archive papers"]),
    "ebay": ("https://www.ebay.com/sch/i.html?_nkw={q}", ["ebay"]),
    "imdb": ("https://www.imdb.com/find/?q={q}", ["imdb"]),
    "netflix": ("https://www.netflix.com/search?q={q}", ["netflix"]),
    "medium": ("https://medium.com/search?q={q}", ["medium"]),
    "quora": ("https://www.quora.com/search?q={q}", ["quora"]),
    "flipkart": ("https://www.flipkart.com/search?q={q}", ["flipkart"]),
    "daraz": ("https://www.daraz.com.bd/catalog/?q={q}", ["daraz"]),
    "aliexpress": ("https://www.aliexpress.com/wholesale?SearchText={q}", ["ali ?express"]),
    "app store": ("macappstore://search.itunes.apple.com/WebObjects/MZSearch.woa/wa/search?q={q}", ["(?:the )?(?:mac )?app store"]),
    "perplexity": ("https://www.perplexity.ai/search?q={q}", ["perplexity"]),
    "chatgpt": ("https://chatgpt.com/?q={q}", ["chat ?gpt"]),
    "wolfram alpha": ("https://www.wolframalpha.com/input?i={q}", ["wolfram(?: alpha)?"]),
    "soundcloud": ("https://soundcloud.com/search?q={q}", ["sound ?cloud"]),
    "twitch": ("https://www.twitch.tv/search?term={q}", ["twitch"]),
    "booking": ("https://www.booking.com/searchresults.html?ss={q}", ["booking(?:\\.com)?"]),
    "unsplash": ("https://unsplash.com/s/photos/{q}", ["unsplash"]),
    "docker hub": ("https://hub.docker.com/search?q={q}", ["docker hub"]),
    "mdn": ("https://developer.mozilla.org/en-US/search?q={q}", ["mdn", "mozilla docs"]),
}


def _register_engines() -> None:
    for key, (template, names) in ENGINES.items():
        alt = "|".join(names)
        verb = r"(?:search|find|look up|look for|show me|check)"
        patterns = [
            rf"{verb}(?: for)? (?P<q>.+?) (?:on|in|at|from|using) (?:the )?(?:{alt})",
            rf"{verb} (?:on |in )?(?:the )?(?:{alt}) (?:for|about) (?P<q>.+)",
            rf"{verb} (?:on|in) (?:the )?(?:{alt}) (?P<q>.+)",
            rf"(?:{alt}) (?:search|look ?up)(?: for)? (?P<q>.+)",
            rf"(?:ask|open) (?:{alt}) (?:and (?:search|ask)(?: for)? |about |for )(?P<q>.+)",
        ]

        def handler(ctx: Context, m: "re.Match", key=key, template=template) -> str:
            q = m.group("q").strip()
            ok = open_url(template.format(q=urllib.parse.quote_plus(q)))
            return f"Searching {key.title()} for {q}." if ok else f"I couldn't open {key}."

        example_name = re.sub(r"\(\?:[^)]*\)\s?|[?\\]", "", names[0]).strip()
        add(Command(f"search.{key.replace(' ', '_')}", CAT, f"Search {key.title()}",
                    [re.compile(p) for p in patterns], handler, [f"search {example_name} for wireless headphones"]))


@command("web.images", CAT, "Search for pictures of something",
         [r"(?:show|find|search for|get|look up)(?: me)?(?: some)? (?:pictures?|images?|photos?|pics?|wallpapers?) of (?P<q>.+)",
          r"(?:pictures?|images?|photos?) of (?P<q>.+)", r"image search(?: for)? (?P<q>.+)"],
         ["show me pictures of mount fuji"])
def _images(ctx: Context, m: "re.Match") -> str:
    q = m.group("q").strip()
    open_url("https://www.google.com/search?tbm=isch&q=" + urllib.parse.quote_plus(q))
    return f"Here are pictures of {q}."


@command("web.open_domain", CAT, "Open any web address",
         [r"(?:open|go to|visit|browse to|load|navigate to|take me to)(?: the)?(?: website| site| url| page)? (?P<url>(?:https?://)?(?:[a-z0-9\-]+\.)+[a-z]{2,}(?:[/:]\S*)?)",
          r"(?P<url>(?:https?://)?(?:[a-z0-9\-]+\.)+(?:com|org|net|io|dev|ai|app|co|edu|gov|me|tv|xyz|info)(?:/\S*)?)",
          r"(?:open|go to|visit)(?: the)?(?: website| site)? (?P<url>[a-z0-9\-]+) dot (?P<tld>com|org|net|io|dev|ai|app|co|edu|gov|me|tv)"],
         ["go to example.org", "open wikipedia dot org"])
def _open_domain(ctx: Context, m: "re.Match") -> str:
    url = m.group("url")
    tld = m.groupdict().get("tld")
    if tld:
        url = f"{url}.{tld}"
    return f"Opening {re.sub(r'^https?://', '', url)}." if open_url(url) else f"I couldn't open {url}."


@command("web.site_status", CAT, "Check whether a website is up",
         [r"is (?P<site>[a-z0-9.\-]+?)(?: dot com)? (?:down|up|working|online|offline|broken)(?: right now| now| for everyone)?",
          r"check if (?P<site>[a-z0-9.\-]+?)(?: dot com)? is (?:down|up|working|online)"],
         ["is github down"], needs="internet",
         when=lambda m: m.group("site") not in ("it", "this", "that", "internet", "wifi", "wi-fi", "the", "everything", "something"))
def _site_status(ctx: Context, m: "re.Match") -> str:
    import urllib.error
    import urllib.request
    site = m.group("site")
    host = site if "." in site else f"{site}.com"
    req = urllib.request.Request(f"https://{host}", headers={"User-Agent": "Mozilla/5.0 (Macintosh) Aven/1.0"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            status = resp.status
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception:
        return f"{host} isn't responding from here. It may be down."
    if status >= 500:
        return f"{host} is having trouble. It answered with error {status}."
    return f"{host} is up and answering."


# ── New documents ──

_NEW: Dict[str, Tuple[str, List[str], str]] = {
    "google_doc": ("https://docs.new", [r"(?:google )?docs?", r"google document", r"word doc(?:ument)?"], "new google doc"),
    "google_sheet": ("https://sheets.new", [r"(?:google )?(?:sheet|spreadsheet)", r"excel(?: sheet)?"], "new spreadsheet"),
    "google_slides": ("https://slides.new", [r"(?:google )?(?:slides?|presentation|slide deck|deck)", r"powerpoint"], "new presentation"),
    "google_form": ("https://forms.new", [r"(?:google )?form", r"survey"], "new google form"),
    "meeting": ("https://meet.new", [r"(?:google )?meet(?:ing)?", r"video call", r"video meeting"], "start a new meeting"),
    "calendar_event": ("https://cal.new", [r"google calendar event"], "new google calendar event"),
    "github_repo": ("https://repo.new", [r"(?:github )?repo(?:sitory)?"], "new github repo"),
    "gist": ("https://gist.new", [r"(?:github )?gist"], "new gist"),
    "figma_file": ("https://figma.new", [r"figma (?:file|design)"], "new figma file"),
    "notion_page": ("https://notion.new", [r"notion (?:page|doc)"], "new notion page"),
    "codepen": ("https://pen.new", [r"code ?pen"], "new codepen"),
    "canva_design": ("https://canva.new", [r"canva(?: design)?"], "new canva design"),
    "google_site": ("https://sites.new", [r"google site"], "new google site"),
    "google_keep_note": ("https://keep.new", [r"google keep note", r"keep note"], "new keep note"),
    "replit": ("https://repl.new", [r"repl(?:it)?"], "new replit"),
    "excalidraw": ("https://excalidraw.com", [r"whiteboard", r"excalidraw", r"drawing board"], "new whiteboard"),
}


def _register_new() -> None:
    for key, (url, names, example) in _NEW.items():
        alt = "|".join(names)
        patterns = [rf"(?:create|make|start|begin|new)(?: me)?(?: an?| a new)?(?: new)? (?:{alt})",
                    rf"(?:{alt}) (?:new|create)"]
        label = key.replace("_", " ")

        def handler(ctx: Context, m: "re.Match", url=url, label=label) -> str:
            return f"Creating a new {label}." if open_url(url) else f"I couldn't open a new {label}."

        add(Command(f"new.{key}", CAT, f"Create a new {label} in the browser",
                    [re.compile(p) for p in patterns], handler, [example]))


_register_engines()
_register_new()
_register_sites()
