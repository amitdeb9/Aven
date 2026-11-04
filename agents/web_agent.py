#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║     WEB AGENT — Voice-Controlled Web Browsing               ║
║     Navigate, search, fill forms, extract page content       ║
╚══════════════════════════════════════════════════════════════╝
"""

import os
import re
import json
import time
import logging
import subprocess
import webbrowser
import urllib.parse
from dataclasses import dataclass
from typing import Optional, List, Dict

logger = logging.getLogger("jarvis")

try:
    import pyautogui
except ImportError:
    pyautogui = None

try:
    import google.generativeai as genai
except ImportError:
    genai = None


@dataclass
class WebAction:
    action: str  # navigate, search, click, type, scroll, back, forward, refresh, tab, close_tab, extract, done
    url: str = ""
    query: str = ""
    text: str = ""
    element_desc: str = ""
    description: str = ""


class WebAgent:
    """
    Voice-controlled web browsing agent.
    Combines URL navigation with computer-use vision for in-page interaction.
    """

    # Search engines
    SEARCH_URLS = {
        "google": "https://www.google.com/search?q=",
        "youtube": "https://www.youtube.com/results?search_query=",
        "github": "https://github.com/search?q=",
        "stackoverflow": "https://stackoverflow.com/search?q=",
        "wikipedia": "https://en.wikipedia.org/wiki/Special:Search?search=",
    }

    # Common URL shortcuts
    QUICK_URLS = {
        "youtube": "https://youtube.com",
        "gmail": "https://mail.google.com",
        "google": "https://google.com",
        "github": "https://github.com",
        "instagram": "https://instagram.com",
        "facebook": "https://facebook.com",
        "twitter": "https://twitter.com",
        "x": "https://x.com",
        "reddit": "https://reddit.com",
        "linkedin": "https://linkedin.com",
        "chatgpt": "https://chat.openai.com",
        "stackoverflow": "https://stackoverflow.com",
        "amazon": "https://amazon.com",
        "netflix": "https://netflix.com",
        "spotify": "https://open.spotify.com",
    }

    def __init__(self, api_key: str = "", computer_use_agent=None):
        self._api_key = api_key
        self._cua = computer_use_agent  # For vision-based page interaction
        self._model = None
        self._browser_app = "Google Chrome"
        self._init_model()

    def _init_model(self):
        if not genai or not self._api_key:
            return
        try:
            genai.configure(api_key=self._api_key)
            self._model = genai.GenerativeModel(
                "gemini-1.5-flash",
                system_instruction=(
                    "You are a web browsing assistant. Parse user requests about web browsing "
                    "and return JSON with the action to take.\n"
                    "Actions: navigate, search, google, youtube_search, extract\n"
                    "JSON format: {\"action\": \"...\", \"url\": \"...\", \"query\": \"...\", "
                    "\"engine\": \"google\", \"description\": \"...\"}\n"
                    "Return ONLY valid JSON."
                ),
                generation_config={"temperature": 0.1, "max_output_tokens": 200},
            )
        except Exception:
            pass

    # ── Navigation ────────────────────────────────────────────

    def navigate(self, url: str) -> bool:
        """Open a URL in the default browser."""
        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        try:
            webbrowser.open(url)
            logger.info(f"🌐 Navigate: {url}")
            return True
        except Exception as e:
            logger.error(f"Navigate error: {e}")
            return False

    def open_site(self, site_name: str) -> bool:
        """Open a well-known website by name."""
        site_key = site_name.lower().strip()
        url = self.QUICK_URLS.get(site_key)

        if url:
            return self.navigate(url)

        # Try as a domain
        if "." in site_name:
            return self.navigate(site_name)

        # Fall back to google search
        return self.search_web(site_name)

    # ── Search ────────────────────────────────────────────────

    def search_web(self, query: str, engine: str = "google") -> bool:
        """Search the web using a search engine."""
        engine = engine.lower().strip()
        base_url = self.SEARCH_URLS.get(engine, self.SEARCH_URLS["google"])
        url = base_url + urllib.parse.quote(query)

        try:
            webbrowser.open(url)
            logger.info(f"🔍 Search [{engine}]: {query}")
            return True
        except Exception as e:
            logger.error(f"Search error: {e}")
            return False

    def search_youtube(self, query: str) -> bool:
        """Search YouTube specifically."""
        return self.search_web(query, engine="youtube")

    # ── Browser Control (via AppleScript on macOS) ────────────

    def get_current_url(self) -> str:
        """Get the current URL from Chrome."""
        try:
            script = '''
            tell application "Google Chrome"
                if (count windows) > 0 then
                    return URL of active tab of window 1
                end if
            end tell
            return ""
            '''
            result = subprocess.check_output(
                ["osascript", "-e", script],
                stderr=subprocess.DEVNULL, timeout=5
            ).decode().strip()
            return result
        except Exception:
            return ""

    def get_page_title(self) -> str:
        """Get the current page title from Chrome."""
        try:
            script = '''
            tell application "Google Chrome"
                if (count windows) > 0 then
                    return title of active tab of window 1
                end if
            end tell
            return ""
            '''
            result = subprocess.check_output(
                ["osascript", "-e", script],
                stderr=subprocess.DEVNULL, timeout=5
            ).decode().strip()
            return result
        except Exception:
            return ""

    def get_page_text(self, max_chars: int = 3000) -> str:
        """Extract text content from the current Chrome page."""
        try:
            script = '''
            tell application "Google Chrome"
                if (count windows) > 0 then
                    return execute active tab of window 1 javascript "document.body.innerText.substring(0, 5000)"
                end if
            end tell
            return ""
            '''
            result = subprocess.check_output(
                ["osascript", "-e", script],
                stderr=subprocess.DEVNULL, timeout=10
            ).decode().strip()
            return result[:max_chars]
        except Exception as e:
            logger.error(f"Page text extraction error: {e}")
            return ""

    def new_tab(self, url: str = "") -> bool:
        """Open a new tab in Chrome."""
        try:
            if url:
                script = f'''
                tell application "Google Chrome"
                    tell window 1
                        make new tab with properties {{URL:"{url}"}}
                    end tell
                end tell
                '''
            else:
                script = '''
                tell application "Google Chrome"
                    tell window 1
                        make new tab
                    end tell
                end tell
                '''
            subprocess.run(["osascript", "-e", script], check=False, timeout=5)
            return True
        except Exception:
            return False

    def close_tab(self) -> bool:
        """Close the current tab in Chrome."""
        try:
            script = '''
            tell application "Google Chrome"
                tell window 1
                    close active tab
                end tell
            end tell
            '''
            subprocess.run(["osascript", "-e", script], check=False, timeout=5)
            return True
        except Exception:
            return False

    def go_back(self) -> bool:
        """Navigate back in browser."""
        try:
            script = '''
            tell application "Google Chrome"
                tell active tab of window 1
                    go back
                end tell
            end tell
            '''
            subprocess.run(["osascript", "-e", script], check=False, timeout=5)
            return True
        except Exception:
            return False

    def go_forward(self) -> bool:
        """Navigate forward in browser."""
        try:
            script = '''
            tell application "Google Chrome"
                tell active tab of window 1
                    go forward
                end tell
            end tell
            '''
            subprocess.run(["osascript", "-e", script], check=False, timeout=5)
            return True
        except Exception:
            return False

    def refresh(self) -> bool:
        """Refresh the current page."""
        try:
            script = '''
            tell application "Google Chrome"
                tell active tab of window 1
                    reload
                end tell
            end tell
            '''
            subprocess.run(["osascript", "-e", script], check=False, timeout=5)
            return True
        except Exception:
            return False

    # ── AI-Powered Page Interaction ───────────────────────────

    def interact_with_page(self, instruction: str) -> str:
        """
        Use the Computer Use Agent to interact with the current web page.
        e.g., "click the login button", "fill in the search box with AI news"
        """
        if not self._cua:
            return "Page interaction requires the Computer Use Agent."

        # Ensure browser is focused
        try:
            subprocess.run(["open", "-a", self._browser_app], check=False, timeout=5)
            time.sleep(0.5)
        except Exception:
            pass

        result = self._cua.execute_task(
            f"In the web browser: {instruction}"
        )
        return result.description

    def summarize_page(self) -> str:
        """Summarize the current web page using AI."""
        if not self._model:
            return "AI summarization not available."

        text = self.get_page_text()
        title = self.get_page_title()
        url = self.get_current_url()

        if not text:
            return "Couldn't extract page content."

        try:
            prompt = (
                f"Summarize this web page in 2-3 sentences for voice readback:\n\n"
                f"Title: {title}\nURL: {url}\n\n"
                f"Content:\n{text[:3000]}"
            )
            response = self._model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            logger.error(f"Page summarize error: {e}")
            return f"You're on {title or url or 'a web page'}."

    # ── Natural Language Parsing ──────────────────────────────

    def parse_web_command(self, text: str) -> Optional[WebAction]:
        """Parse a natural language web command."""
        t = text.lower().strip()

        # Direct URL patterns
        url_match = re.search(r'(https?://\S+)', text)
        if url_match:
            return WebAction(action="navigate", url=url_match.group(1),
                             description=f"Opening {url_match.group(1)}")

        # "go to / open [site]"
        go_match = re.match(r'(?:go to|open|visit|navigate to)\s+(.+)', t)
        if go_match:
            site = go_match.group(1).strip()
            if site in self.QUICK_URLS:
                return WebAction(action="navigate", url=self.QUICK_URLS[site],
                                 description=f"Opening {site}")
            if "." in site:
                return WebAction(action="navigate", url=site,
                                 description=f"Navigating to {site}")
            return WebAction(action="search", query=site,
                             description=f"Searching for {site}")

        # "search [query]" or "google [query]"
        search_match = re.match(r'(?:search|google|look up|find)\s+(?:for\s+)?(.+)', t)
        if search_match:
            return WebAction(action="search", query=search_match.group(1),
                             description=f"Searching for {search_match.group(1)}")

        # "youtube [query]"
        yt_match = re.match(r'(?:youtube|play on youtube)\s+(.+)', t)
        if yt_match:
            return WebAction(action="youtube_search", query=yt_match.group(1),
                             description=f"Searching YouTube for {yt_match.group(1)}")

        # Browser navigation
        if t in ("go back", "back", "previous page"):
            return WebAction(action="back", description="Going back")
        if t in ("go forward", "forward", "next page"):
            return WebAction(action="forward", description="Going forward")
        if t in ("refresh", "reload", "refresh page"):
            return WebAction(action="refresh", description="Refreshing page")
        if t in ("new tab", "open new tab"):
            return WebAction(action="new_tab", description="Opening new tab")
        if t in ("close tab", "close this tab"):
            return WebAction(action="close_tab", description="Closing tab")

        # "summarize this page"
        if any(w in t for w in ("summarize", "summary", "what's on this page", "read this page")):
            return WebAction(action="extract", description="Summarizing page")

        # Fallback: treat as search
        if len(text.split()) >= 2:
            return WebAction(action="search", query=text,
                             description=f"Searching for {text}")

        return None

    # ── Execute Web Action ────────────────────────────────────

    def execute_action(self, action: WebAction) -> str:
        """Execute a parsed web action and return a voice-friendly result."""
        a = action.action

        if a == "navigate":
            success = self.navigate(action.url)
            return f"Opening {action.url}" if success else "Couldn't open the page."

        elif a == "search":
            success = self.search_web(action.query)
            return f"Searching for {action.query}" if success else "Search failed."

        elif a == "youtube_search":
            success = self.search_youtube(action.query)
            return f"Searching YouTube for {action.query}" if success else "YouTube search failed."

        elif a == "back":
            self.go_back()
            return "Going back."

        elif a == "forward":
            self.go_forward()
            return "Going forward."

        elif a == "refresh":
            self.refresh()
            return "Refreshing the page."

        elif a == "new_tab":
            self.new_tab(action.url)
            return "Opened a new tab."

        elif a == "close_tab":
            self.close_tab()
            return "Closed the tab."

        elif a == "extract":
            return self.summarize_page()

        else:
            return f"Not sure how to do: {action.description}"

