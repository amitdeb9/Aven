"""Today's Google Calendar and priority Gmail for the daily briefing.

A small port of OpenJarvis's gcalendar / gmail connectors: the same REST calls and the same
OAuth token files, so one `jarvis connect gdrive` (Gmail, Calendar and Tasks in one consent)
serves both apps. Aven only reads: calendar.readonly and gmail metadata (sender and subject),
never message bodies. Plain urllib, so nothing new to install.
"""

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("aven")

CALENDAR_API = "https://www.googleapis.com/calendar/v3"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URL = "https://oauth2.googleapis.com/token"
PRIORITY_QUERY = "is:unread is:important newer_than:1d"
TIMEOUT = 10


def _connectors_dir() -> Path:
    base = os.environ.get("OPENJARVIS_HOME") or str(Path.home() / ".openjarvis")
    return Path(base).expanduser() / "connectors"


def token_file(connector: str) -> Optional[Path]:
    """The connector's own token file, else the shared google.json (OpenJarvis's lookup order)."""
    for name in (f"{connector}.json", "google.json"):
        path = _connectors_dir() / name
        if path.is_file():
            return path
    return None


def is_connected() -> bool:
    return token_file("gcalendar") is not None or token_file("gmail") is not None


def _load(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _refresh(path: Path) -> Optional[str]:
    """Swap the refresh token for a new access token and save it back (owner-only, like OpenJarvis)."""
    tokens = _load(path)
    if not all(tokens.get(k) for k in ("refresh_token", "client_id", "client_secret")):
        return None
    body = urllib.parse.urlencode({"client_id": tokens["client_id"], "client_secret": tokens["client_secret"],
                                   "refresh_token": tokens["refresh_token"], "grant_type": "refresh_token"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=TIMEOUT) as resp:
            fresh = json.loads(resp.read().decode())
    except (urllib.error.URLError, ValueError) as e:
        logger.warning(f"Google token refresh failed: {e}")
        return None
    access = fresh.get("access_token")
    if not access:
        return None
    tokens.update({"access_token": access, "token": access,
                   "expires_in": fresh.get("expires_in", 3600), "token_type": fresh.get("token_type", "Bearer")})
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.fchmod(fd, 0o600)      # O_CREAT's mode only applies to a new file
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(tokens, f, indent=2)
    except OSError as e:
        logger.debug(f"Could not save refreshed Google token: {e}")
    return access


def _get(url: str, params: Dict[str, Any], path: Path) -> Dict[str, Any]:
    """GET with the stored token; refreshes once on 401 (OpenJarvis's call_with_refresh)."""
    query = urllib.parse.urlencode(params, doseq=True)
    token = _load(path).get("access_token") or _load(path).get("token")
    for attempt in range(2):
        if not token:
            token = _refresh(path)
            if not token:
                raise PermissionError("Google isn't connected (run `jarvis connect gdrive`)")
        req = urllib.request.Request(f"{url}?{query}" if query else url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 401 and attempt == 0:
                token = _refresh(path)
                continue
            raise
    return {}


def todays_events(now: Optional[datetime] = None) -> List[Dict[str, str]]:
    """Today's remaining events on the primary calendar: [{"title", "time"}], soonest first."""
    path = token_file("gcalendar")
    if path is None:
        return []
    now = (now or datetime.now()).astimezone()
    end = now.replace(hour=23, minute=59, second=59, microsecond=0)
    data = _get(f"{CALENDAR_API}/calendars/primary/events",
                {"singleEvents": "true", "orderBy": "startTime", "maxResults": 10,
                 "timeMin": now.isoformat(), "timeMax": end.isoformat()}, path)
    events = []
    for item in data.get("items", []):
        if item.get("status") == "cancelled":
            continue
        start = item.get("start", {})
        if "dateTime" in start:
            try:
                when = datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00")).astimezone()
                label = when.strftime("%I:%M %p").lstrip("0")
            except ValueError:
                label = ""
        else:
            label = "all day"
        events.append({"title": (item.get("summary") or "Untitled event").strip(), "time": label})
    return events


def priority_emails(limit: int = 5) -> List[Dict[str, str]]:
    """Unread important mail from the last day: [{"from", "subject"}] — headers only, never bodies."""
    path = token_file("gmail")
    if path is None:
        return []
    listing = _get(f"{GMAIL_API}/messages", {"q": PRIORITY_QUERY, "maxResults": limit}, path)
    mails = []
    for msg in listing.get("messages", [])[:limit]:
        meta = _get(f"{GMAIL_API}/messages/{msg['id']}",
                    {"format": "metadata", "metadataHeaders": ["From", "Subject"]}, path)
        headers = {h.get("name", "").lower(): h.get("value", "") for h in meta.get("payload", {}).get("headers", [])}
        sender = headers.get("from", "")
        name = sender.split("<")[0].strip().strip('"') or sender
        mails.append({"from": name, "subject": headers.get("subject", "(no subject)").strip()})
    return mails


def _join(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f", and {items[-1]}"


def spoken_summary(now: Optional[datetime] = None) -> str:
    """"Here's your day. You have 2 events: Standup at 10 AM and … 1 priority email: from Priya about …"
    "" when Google isn't connected (the briefing is then news only)."""
    if not is_connected():
        return ""
    parts = []
    try:
        events = todays_events(now)
        if events:
            said = [f"{e['title']} {'all day' if e['time'] == 'all day' else 'at ' + e['time']}" for e in events[:5]]
            parts.append(f"You have {len(events)} event{'s' if len(events) != 1 else ''} left today: {_join(said)}.")
        else:
            parts.append("Your calendar is clear for the rest of today.")
    except Exception as e:
        logger.warning(f"Calendar briefing failed: {e}")
    try:
        mails = priority_emails()
        if mails:
            said = [f"from {m['from']} about {m['subject']}" for m in mails[:3]]
            parts.append(f"{len(mails)} priority email{'s' if len(mails) != 1 else ''}: {_join(said)}.")
        else:
            parts.append("No priority emails waiting.")
    except Exception as e:
        logger.warning(f"Email briefing failed: {e}")
    return ("Here's your day, Boss. " + " ".join(parts)) if parts else ""
