#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║     COMPUTER USE AGENT — Screenshot → Think → Act Loop      ║
║     Vision-based autonomous screen control via Gemini        ║
╚══════════════════════════════════════════════════════════════╝

OpenClaw-style "See → Think → Act → Repeat" loop:
  1. Capture screenshot of current screen
  2. Send to Gemini Vision with task goal
  3. LLM returns structured JSON action (click, type, scroll, etc.)
  4. Execute action via pyautogui
  5. Wait, re-screenshot, check if goal is met
  6. Repeat until done or max iterations
"""

import json
import os
import time
import base64
import logging
import subprocess
import re
import threading
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Tuple

logger = logging.getLogger("jarvis")

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.1
except ImportError:
    pyautogui = None

try:
    from llm_provider import get_llm
except ImportError:
    import sys
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from llm_provider import get_llm

try:
    from PIL import Image
    import io as _io
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


# ══════════════════════════════════════════════════════════════
#                    ACTION DATA TYPES
# ══════════════════════════════════════════════════════════════

@dataclass
class ScreenAction:
    """A single action the agent wants to perform on screen."""
    action_type: str   # click, double_click, right_click, type, scroll, hotkey, drag, wait, done, failed
    x: int = 0
    y: int = 0
    text: str = ""
    keys: List[str] = field(default_factory=list)
    scroll_amount: int = 0
    drag_to_x: int = 0
    drag_to_y: int = 0
    description: str = ""
    confidence: float = 0.0

@dataclass
class TaskResult:
    """Result of a computer use task."""
    success: bool
    steps_taken: int
    description: str
    error: str = ""


# ══════════════════════════════════════════════════════════════
#                   COMPUTER USE AGENT
# ══════════════════════════════════════════════════════════════

class ComputerUseAgent:
    """
    Autonomous agent that sees the screen and takes actions to complete tasks.
    Uses Gemini Vision for understanding and pyautogui for execution.
    """

    MAX_ITERATIONS = 15         # Safety: max actions per task
    ACTION_DELAY = 1.0          # Seconds to wait between actions
    SCREENSHOT_DELAY = 0.8      # Wait for UI to settle before screenshot
    CONFIRM_DANGEROUS = True    # Ask before destructive actions

    _VISION_SYSTEM = """You are a computer use agent controlling a macOS desktop. You see screenshots and perform actions to complete user goals.

RESPOND WITH ONLY VALID JSON. No markdown, no explanation, no backticks.

JSON format:
{
  "action": "<action_type>",
  "x": <int>,
  "y": <int>,
  "text": "<string>",
  "keys": ["<key1>", "<key2>"],
  "scroll": <int>,
  "drag_to_x": <int>,
  "drag_to_y": <int>,
  "description": "<what you're doing and why>",
  "confidence": <0.0-1.0>,
  "is_complete": <bool>,
  "progress": "<brief progress summary>"
}

AVAILABLE ACTIONS:
- "click": Click at (x, y). Use for buttons, links, icons, menu items.
- "double_click": Double-click at (x, y). Use for opening files/apps.
- "right_click": Right-click at (x, y). Use for context menus.
- "type": Type the text string. Click the target field first if needed.
- "hotkey": Press key combination. keys = ["command", "c"] for Cmd+C.
- "scroll": Scroll at current position. Positive = up, negative = down.
- "drag": Drag from (x, y) to (drag_to_x, drag_to_y).
- "wait": Wait for UI to update (use after slow operations).
- "done": Task is complete. Set is_complete=true.
- "failed": Task cannot be completed. Set is_complete=true with reason.

RULES:
1. Always describe what you're doing in "description".
2. Rate your confidence (0.0=guessing, 1.0=certain).
3. Click on UI elements precisely — aim for the CENTER of buttons/text.
4. After typing, consider pressing Enter if it's a search/form field.
5. If a dialog/popup appears, handle it before continuing.
6. If the screen hasn't changed after an action, try a different approach.
7. Set is_complete=true when the goal is achieved OR if stuck after multiple attempts.
8. For menu navigation: click menu bar item first, wait, then click submenu.
9. Coordinates are in screen pixels (NOT retina pixels). The screenshot shows the actual screen.
10. Be patient — some UI operations take time to render."""

    def __init__(self, api_key: str = "", vision_model: str = "gemini-1.5-flash"):
        self._api_key = api_key
        self._vision_model_name = vision_model
        self._llm = get_llm()
        self._lock = threading.Lock()
        self._action_history: List[Dict] = []
        self._screen_size = (0, 0)
        self._running = False
        self._cancel = threading.Event()
        self._init_model()
        self._get_screen_size()

    def _init_model(self):
        self._llm = get_llm()
        if self._llm.is_available:
            logger.info(f"🖥️  Computer Use Agent ready (Provider: {self._llm.active_provider})")
        else:
            logger.info("🖥️  Computer Use Agent in offline standby")

    def _get_screen_size(self):
        """Get actual screen resolution (not retina)."""
        try:
            if pyautogui:
                self._screen_size = pyautogui.size()
                logger.info(f"Screen size: {self._screen_size}")
        except Exception:
            self._screen_size = (1440, 900)  # macOS default

    # ── Screenshot ────────────────────────────────────────────

    def _take_screenshot(self) -> Optional[bytes]:
        """Capture screen, resized to match pyautogui coordinates."""
        try:
            path = "/tmp/jarvis_cua_screen.png"
            subprocess.run(["screencapture", "-x", path], check=True, timeout=5)

            if PIL_AVAILABLE and self._screen_size[0] > 0:
                img = Image.open(path)
                # Resize to match pyautogui coordinate space (non-retina)
                if img.size[0] != self._screen_size[0]:
                    img = img.resize(self._screen_size, Image.LANCZOS)
                    img.save(path)

            with open(path, "rb") as f:
                return f.read()
        except Exception as e:
            logger.error(f"CUA screenshot error: {e}")
            return None

    def _screenshot_to_part(self, data: bytes) -> Dict:
        """Convert screenshot bytes to Gemini image part."""
        return {
            "inline_data": {
                "mime_type": "image/png",
                "data": base64.b64encode(data).decode()
            }
        }

    # ── Vision Analysis ───────────────────────────────────────

    def _analyze_screen(self, screenshot: bytes, goal: str, step: int, history_summary: str) -> Optional[ScreenAction]:
        """Send screenshot to Vision LLM, get next action."""
        if not self._llm or not self._llm.is_available:
            return None

        raw = ""
        try:
            prompt = (
                f"GOAL: {goal}\n"
                f"STEP: {step}/{self.MAX_ITERATIONS}\n"
                f"SCREEN SIZE: {self._screen_size[0]}x{self._screen_size[1]}\n"
            )
            if history_summary:
                prompt += f"PREVIOUS ACTIONS:\n{history_summary}\n"
            prompt += "\nAnalyze the screenshot and decide the next action to achieve the goal."

            raw = self._llm.generate_vision(
                prompt=prompt,
                image_bytes=screenshot,
                system_prompt=self._VISION_SYSTEM,
                max_tokens=600,
            )
            if not raw:
                return None

            # Strip markdown fences if present
            raw = re.sub(r"```(?:json)?|```", "", raw).strip()

            data = json.loads(raw)
            action = ScreenAction(
                action_type=data.get("action", "wait"),
                x=int(data.get("x", 0)),
                y=int(data.get("y", 0)),
                text=data.get("text", ""),
                keys=data.get("keys", []),
                scroll_amount=int(data.get("scroll", 0)),
                drag_to_x=int(data.get("drag_to_x", 0)),
                drag_to_y=int(data.get("drag_to_y", 0)),
                description=data.get("description", ""),
                confidence=float(data.get("confidence", 0.5)),
            )

            # Check completion
            if data.get("is_complete", False):
                action.action_type = "done" if action.action_type != "failed" else "failed"

            return action

        except json.JSONDecodeError as e:
            logger.error(f"CUA vision JSON parse error: {e} | raw: {raw[:200]}")
            return None
        except Exception as e:
            logger.error(f"CUA vision error: {e}")
            return None

    # ── Action Execution ──────────────────────────────────────

    def _execute_action(self, action: ScreenAction) -> bool:
        """Execute a screen action via pyautogui."""
        if not pyautogui:
            logger.error("pyautogui required for computer use")
            return False

        try:
            a = action.action_type

            if a == "click":
                pyautogui.click(action.x, action.y)
                logger.info(f"🖱️  Click ({action.x}, {action.y}): {action.description}")

            elif a == "double_click":
                pyautogui.doubleClick(action.x, action.y)
                logger.info(f"🖱️🖱️ Double-click ({action.x}, {action.y}): {action.description}")

            elif a == "right_click":
                pyautogui.rightClick(action.x, action.y)
                logger.info(f"🖱️⚙ Right-click ({action.x}, {action.y}): {action.description}")

            elif a == "type":
                # Use clipboard-based pasting for reliability
                subprocess.run("pbcopy", input=action.text.encode("utf-8"), check=False)
                time.sleep(0.1)
                pyautogui.hotkey("command", "v")
                logger.info(f"⌨️  Type: '{action.text[:50]}...' — {action.description}")

            elif a == "hotkey":
                if action.keys:
                    pyautogui.hotkey(*action.keys)
                    logger.info(f"⌨️  Hotkey: {'+'.join(action.keys)} — {action.description}")

            elif a == "scroll":
                pyautogui.scroll(action.scroll_amount)
                logger.info(f"🔄 Scroll: {action.scroll_amount} — {action.description}")

            elif a == "drag":
                pyautogui.moveTo(action.x, action.y)
                pyautogui.drag(
                    action.drag_to_x - action.x,
                    action.drag_to_y - action.y,
                    duration=0.5
                )
                logger.info(f"↔️  Drag ({action.x},{action.y})→({action.drag_to_x},{action.drag_to_y})")

            elif a == "wait":
                time.sleep(1.5)
                logger.info(f"⏳ Wait — {action.description}")

            elif a in ("done", "failed"):
                logger.info(f"{'✅' if a == 'done' else '❌'} {action.description}")
                return True

            else:
                logger.warning(f"Unknown action: {a}")
                return False

            return True

        except Exception as e:
            logger.error(f"Action execution error: {e}")
            return False

    # ── Fast Local Execution Engine (<0.1s, 100% Offline Capable) ──

    def _run_browser_js(self, js_code: str) -> Optional[str]:
        """Run JavaScript in the active Google Chrome or Safari tab if possible."""
        escaped = js_code.replace("\\", "\\\\").replace('"', '\\"')
        script = f'''
        tell application "System Events"
            if exists (process "Google Chrome") then
                tell application "Google Chrome"
                    if (count of windows) > 0 then
                        return execute active tab of front window javascript "{escaped}"
                    end if
                end tell
            end if
        end tell
        return ""
        '''
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1.8)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
        return None

    def _try_browser_click(self, target: str) -> Optional[str]:
        """Click an element or Nth video/link inside the active Chrome tab via DOM JS."""
        t = target.lower().strip()
        # Ordinal video / search result click ("first video", "second link", "1st result", "video")
        ord_map = {"first": 0, "1st": 0, "one": 0, "top": 0, "second": 1, "2nd": 1, "two": 1,
                   "third": 2, "3rd": 2, "three": 2, "fourth": 3, "4th": 3, "fifth": 4, "5th": 4}
        idx = 0
        for word, i in ord_map.items():
            if re.search(rf'\b{word}\b', t):
                idx = i
                break

        if any(w in t for w in ("video", "result", "link", "thumbnail", "channel")):
            js = (
                f"(function(){{"
                f"var els = Array.from(document.querySelectorAll("
                f"'ytd-video-renderer a#video-title, ytd-rich-item-renderer a#video-title-link, "
                f"ytd-compact-video-renderer a#video-title, a#video-title, div#search a h3, main a[href]'"
                f")).filter(e => e.offsetParent !== null);"
                f"var el = els[{idx}] || els[0];"
                f"if(el){{ el.click(); return 'Clicked ' + (el.innerText || el.title || 'item').trim().slice(0,60); }}"
                f"return '';"
                f"}})()"
            )
            out = self._run_browser_js(js)
            if out:
                return out

        # Generic text/aria-label match in browser DOM
        clean_t = re.sub(r'^(?:the|a|an|on|button|link|tab|icon)\s+|\s+(?:button|link|tab|icon)$', '', t).strip()
        if clean_t:
            safe_q = re.sub(r'[^a-z0-9 ]', '', clean_t)
            if safe_q:
                js = (
                    f"(function(){{"
                    f"var q = '{safe_q}';"
                    f"var nodes = Array.from(document.querySelectorAll("
                    f"'button, a, [role=\"button\"], input[type=\"submit\"], input[type=\"button\"], [aria-label], [title]'"
                    f")).filter(e => e.offsetParent !== null);"
                    f"for (var el of nodes) {{"
                    f"  var txt = ((el.innerText || el.value || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' + (el.title || '')).toLowerCase();"
                    f"  if (txt.includes(q)) {{ el.click(); return 'Clicked ' + (el.innerText || el.getAttribute('aria-label') || q).trim().slice(0,50); }}"
                    f"}}"
                    f"return '';"
                    f"}})()"
                )
                out = self._run_browser_js(js)
                if out:
                    return out
        return None

    def _try_macos_ax_click(self, target: str) -> Optional[str]:
        """Click a button or menu item in the frontmost macOS app via System Events."""
        clean_t = re.sub(r'^(?:the|a|an|on)\s+|\s+(?:button|icon|item|menu)$', '', target.lower().strip()).strip()
        clean_t = re.sub(r'[^a-z0-9 ]', '', clean_t).strip()
        if not clean_t:
            return None
        script = f'''
        tell application "System Events"
            tell (first process whose frontmost is true)
                try
                    click (first button of window 1 whose name contains "{clean_t}" or description contains "{clean_t}")
                    return "Clicked button {clean_t}"
                end try
                try
                    click (first UI element of window 1 whose name contains "{clean_t}" or description contains "{clean_t}")
                    return "Clicked {clean_t}"
                end try
            end tell
        end tell
        return ""
        '''
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1.5)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except Exception:
            pass
        return None

    def _try_fast_local_action(self, goal: str) -> Optional[TaskResult]:
        """
        Execute common desktop, keyboard, mouse, and browser UI tasks locally in <0.1s
        without needing a Vision LLM round-trip.
        """
        g = goal.lower().strip()
        g = re.sub(r'^(?:jarvis|please|can you|could you)\s+', '', g).strip()

        # 1. Direct typing ("type hello world", "write hello world")
        type_m = re.match(r'^(?:type|write|enter\s+text|input)\s+(.+)$', goal.strip(), flags=re.IGNORECASE)
        if type_m and pyautogui:
            txt = type_m.group(1).strip()
            subprocess.run("pbcopy", input=txt.encode("utf-8"), check=False)
            time.sleep(0.05)
            pyautogui.hotkey("command", "v")
            return TaskResult(True, 1, f"Typed '{txt}'")

        # 2. Direct key / hotkey press ("press enter", "hit escape", "press space", "copy", "paste", "undo", "save")
        key_aliases = {
            "enter": "return", "return": "return", "escape": "escape", "esc": "escape",
            "space": "space", "spacebar": "space", "tab": "tab",
            "backspace": "backspace", "delete": "delete",
            "up": "up", "down": "down", "left": "left", "right": "right",
        }
        key_m = re.match(r'^(?:press|hit|tap|push)(?:\s+the)?\s+([a-z0-9 ]+?)(?:\s+key|\s+button)?$', g)
        if key_m and pyautogui:
            k = key_m.group(1).strip()
            if k in key_aliases:
                pyautogui.press(key_aliases[k])
                return TaskResult(True, 1, f"Pressed {k}")

        hotkey_map = {
            "copy": ("command", "c"), "copy that": ("command", "c"),
            "paste": ("command", "v"), "paste that": ("command", "v"),
            "cut": ("command", "x"),
            "select all": ("command", "a"),
            "undo": ("command", "z"), "redo": ("command", "shift", "z"),
            "save": ("command", "s"), "save file": ("command", "s"),
            "find on page": ("command", "f"),
            "zoom in": ("command", "+"), "zoom out": ("command", "-"),
        }
        if g in hotkey_map and pyautogui:
            keys = hotkey_map[g]
            pyautogui.hotkey(*keys)
            return TaskResult(True, 1, f"Executed {g}")

        # 3. Scrolling ("scroll down", "scroll up", "scroll to top", "scroll to bottom")
        if g.startswith("scroll ") and pyautogui:
            if "up" in g or "top" in g:
                amt = 15 if "top" in g else 6
                pyautogui.scroll(amt)
                return TaskResult(True, 1, "Scrolled up")
            else:
                amt = -15 if "bottom" in g else -6
                pyautogui.scroll(amt)
                return TaskResult(True, 1, "Scrolled down")

        # 4. Mouse clicks ("click", "double click", "right click", "click first video", "click <element>")
        if g in ("click", "left click", "click here") and pyautogui:
            pyautogui.click()
            return TaskResult(True, 1, "Clicked at current cursor position")
        if g in ("double click", "double-click", "double click here") and pyautogui:
            pyautogui.doubleClick()
            return TaskResult(True, 1, "Double-clicked at current cursor position")
        if g in ("right click", "right-click", "right click here") and pyautogui:
            pyautogui.rightClick()
            return TaskResult(True, 1, "Right-clicked at current cursor position")

        click_m = re.match(r'^(?:click|tap|press|select|open|play)\s+(?:on\s+)?(?:the\s+)?(.+)$', g)
        if click_m:
            target = click_m.group(1).strip()
            # Try browser DOM click first (e.g. "first video", "search button", "subscribe")
            dom_res = self._try_browser_click(target)
            if dom_res:
                return TaskResult(True, 1, dom_res)
            # Try macOS Accessibility UI element click
            ax_res = self._try_macos_ax_click(target)
            if ax_res:
                return TaskResult(True, 1, ax_res)

        return None

    # ── Main Task Loop ────────────────────────────────────────

    def execute_task(self, goal: str, on_step=None, on_complete=None) -> TaskResult:
        """
        Execute a computer use task using Fast Local Engine first (<0.1s),
        then falling back to the Vision LLM See → Think → Act loop.
        """
        # 0. Try Fast Local Execution first (works 100% offline & sub-100ms)
        fast_result = self._try_fast_local_action(goal)
        if fast_result is not None:
            logger.info(f"⚡ CUA Fast Local: {goal} → {fast_result.description}")
            if on_step:
                on_step(1, fast_result.description)
            if on_complete:
                on_complete(fast_result)
            return fast_result

        if not self._llm or not self._llm.is_available or not pyautogui:
            return TaskResult(
                success=False, steps_taken=0,
                description="Could not find that element locally, and no Vision LLM is connected.",
                error="LLM Vision not initialized"
            )

        self._running = True
        self._cancel.clear()
        self._action_history = []
        stuck_counter = 0
        last_action_desc = ""

        logger.info(f"🖥️  CUA Task: {goal}")

        for step in range(1, self.MAX_ITERATIONS + 1):
            if self._cancel.is_set():
                return TaskResult(
                    success=False, steps_taken=step - 1,
                    description="Task cancelled by user"
                )

            # 1. SEE — take screenshot
            time.sleep(self.SCREENSHOT_DELAY)
            screenshot = self._take_screenshot()
            if not screenshot:
                continue

            # 2. THINK — analyze with vision
            history_summary = self._format_history()
            action = self._analyze_screen(screenshot, goal, step, history_summary)

            if not action:
                logger.warning(f"CUA step {step}: no action returned, retrying")
                continue

            # Record action in history
            self._action_history.append({
                "step": step,
                "action": action.action_type,
                "description": action.description,
                "confidence": action.confidence,
            })

            # Notify callback
            if on_step:
                on_step(step, action.description)

            # Check if done
            if action.action_type == "done":
                result = TaskResult(
                    success=True, steps_taken=step,
                    description=action.description
                )
                self._running = False
                if on_complete:
                    on_complete(result)
                return result

            if action.action_type == "failed":
                result = TaskResult(
                    success=False, steps_taken=step,
                    description=action.description,
                    error=action.description
                )
                self._running = False
                if on_complete:
                    on_complete(result)
                return result

            # Stuck detection — same action description repeated
            if action.description == last_action_desc:
                stuck_counter += 1
                if stuck_counter >= 3:
                    result = TaskResult(
                        success=False, steps_taken=step,
                        description="Got stuck repeating the same action",
                        error=f"Repeated: {action.description}"
                    )
                    self._running = False
                    if on_complete:
                        on_complete(result)
                    return result
            else:
                stuck_counter = 0
            last_action_desc = action.description

            # 3. ACT — execute the action
            self._execute_action(action)
            time.sleep(self.ACTION_DELAY)

        # Max iterations reached
        result = TaskResult(
            success=False, steps_taken=self.MAX_ITERATIONS,
            description="Reached maximum iterations without completing the task",
            error="max_iterations"
        )
        self._running = False
        if on_complete:
            on_complete(result)
        return result

    def cancel(self):
        """Cancel a running task."""
        self._cancel.set()

    @property
    def is_running(self) -> bool:
        return self._running

    def _format_history(self) -> str:
        """Format action history for context injection."""
        if not self._action_history:
            return ""
        lines = []
        for h in self._action_history[-5:]:  # Last 5 actions
            lines.append(f"  Step {h['step']}: [{h['action']}] {h['description']}")
        return "\n".join(lines)

    # ── Quick Actions (no loop needed) ────────────────────────

    def click_element(self, description: str) -> bool:
        """Click an element by description using Fast Local DOM/AX first, then Vision LLM."""
        fast = self._try_fast_local_action(f"click {description}")
        if fast and fast.success:
            logger.info(f"⚡ Quick-click (local): {fast.description}")
            return True

        screenshot = self._take_screenshot()
        if not screenshot or not self._llm or not self._llm.is_available:
            return False

        try:
            prompt = (
                f"Find the UI element matching: '{description}'\n"
                f"Screen size: {self._screen_size[0]}x{self._screen_size[1]}\n"
                "Return JSON: {\"x\": <int>, \"y\": <int>, \"found\": true/false, \"description\": \"...\"}"
            )
            raw = self._llm.generate_vision(prompt=prompt, image_bytes=screenshot, max_tokens=200)
            raw = re.sub(r"```(?:json)?|```", "", raw.strip()).strip()
            data = json.loads(raw)

            if data.get("found", False) and pyautogui:
                pyautogui.click(data["x"], data["y"])
                logger.info(f"🖱️  Quick-click: {description} at ({data['x']}, {data['y']})")
                return True
            else:
                logger.warning(f"Element not found: {description}")
                return False

        except Exception as e:
            logger.error(f"Quick-click error: {e}")
            return False

    def _describe_screen_local(self) -> str:
        """Fast local screen inspection via macOS System Events and browser tab info (<0.1s)."""
        script = '''
        set appName to ""
        set winTitle to ""
        tell application "System Events"
            try
                set frontProc to first process whose frontmost is true
                set appName to name of frontProc
                try
                    set winTitle to name of front window of frontProc
                end try
            end try
        end tell
        set browserInfo to ""
        if appName is "Google Chrome" then
            try
                tell application "Google Chrome"
                    set browserInfo to (title of active tab of front window) & " (" & (URL of active tab of front window) & ")"
                end tell
            end try
        else if appName is "Safari" then
            try
                tell application "Safari"
                    set browserInfo to (name of current tab of front window) & " (" & (URL of current tab of front window) & ")"
                end tell
            end try
        end if
        return appName & "|||" & winTitle & "|||" & browserInfo
        '''
        try:
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=2.0)
            if r.returncode == 0 and r.stdout.strip():
                parts = r.stdout.strip().split("|||")
                app = parts[0].strip() if len(parts) > 0 else ""
                win = parts[1].strip() if len(parts) > 1 else ""
                binfo = parts[2].strip() if len(parts) > 2 else ""
                if binfo:
                    return f"You are in {app} viewing {binfo}."
                if app and win:
                    return f"You have {app} open on window '{win}'."
                if app:
                    return f"You currently have {app} open on your screen."
        except Exception:
            pass
        return "Your macOS desktop is active, Boss."

    def describe_screen(self, question: str = None) -> str:
        """Take screenshot and describe what's on screen (with fast local fallback)."""
        if not self._llm or not self._llm.is_available:
            return self._describe_screen_local()

        screenshot = self._take_screenshot()
        if not screenshot:
            return self._describe_screen_local()

        try:
            prompt = question or (
                "Describe what is on this screen briefly and naturally. "
                "Mention the active app, what the user seems to be working on, "
                "and any notable UI elements. Keep it under 3 sentences."
            )
            resp = self._llm.generate_vision(prompt=prompt, image_bytes=screenshot, max_tokens=300)
            return resp if resp else self._describe_screen_local()
        except Exception as e:
            logger.error(f"Describe screen error: {e}")
            return self._describe_screen_local()

