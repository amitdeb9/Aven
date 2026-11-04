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
    import google.generativeai as genai
except ImportError:
    genai = None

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

    def __init__(self, api_key: str, vision_model: str = "gemini-1.5-flash"):
        self._api_key = api_key
        self._vision_model_name = vision_model
        self._model = None
        self._lock = threading.Lock()
        self._action_history: List[Dict] = []
        self._screen_size = (0, 0)
        self._running = False
        self._cancel = threading.Event()
        self._init_model()
        self._get_screen_size()

    def _init_model(self):
        if not genai or not self._api_key:
            logger.warning("Computer Use Agent: Gemini not available")
            return
        try:
            genai.configure(api_key=self._api_key)
            self._model = genai.GenerativeModel(
                self._vision_model_name,
                system_instruction=self._VISION_SYSTEM,
                generation_config={
                    "temperature": 0.1,
                    "max_output_tokens": 500,
                },
            )
            logger.info("🖥️  Computer Use Agent ready")
        except Exception as e:
            logger.error(f"Computer Use Agent init error: {e}")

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
        """Send screenshot to Gemini Vision, get next action."""
        if not self._model:
            return None

        try:
            image_part = self._screenshot_to_part(screenshot)
            prompt = (
                f"GOAL: {goal}\n"
                f"STEP: {step}/{self.MAX_ITERATIONS}\n"
                f"SCREEN SIZE: {self._screen_size[0]}x{self._screen_size[1]}\n"
            )
            if history_summary:
                prompt += f"PREVIOUS ACTIONS:\n{history_summary}\n"
            prompt += "\nAnalyze the screenshot and decide the next action to achieve the goal."

            response = self._model.generate_content([image_part, prompt])
            raw = response.text.strip()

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

    # ── Main Task Loop ────────────────────────────────────────

    def execute_task(self, goal: str, on_step=None, on_complete=None) -> TaskResult:
        """
        Execute a computer use task using the See → Think → Act loop.

        Args:
            goal: Natural language description of what to accomplish
            on_step: Callback(step_num, description) called after each step
            on_complete: Callback(TaskResult) called when done

        Returns:
            TaskResult with success status and description
        """
        if not self._model or not pyautogui:
            return TaskResult(
                success=False, steps_taken=0,
                description="Computer use not available",
                error="Gemini Vision or pyautogui not initialized"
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
        """Take screenshot, find element matching description, click it."""
        screenshot = self._take_screenshot()
        if not screenshot:
            return False

        try:
            image_part = self._screenshot_to_part(screenshot)
            prompt = (
                f"Find the UI element matching: '{description}'\n"
                f"Screen size: {self._screen_size[0]}x{self._screen_size[1]}\n"
                "Return JSON: {\"x\": <int>, \"y\": <int>, \"found\": true/false, \"description\": \"...\"}"
            )
            response = self._model.generate_content([image_part, prompt])
            raw = re.sub(r"```(?:json)?|```", "", response.text.strip()).strip()
            data = json.loads(raw)

            if data.get("found", False):
                pyautogui.click(data["x"], data["y"])
                logger.info(f"🖱️  Quick-click: {description} at ({data['x']}, {data['y']})")
                return True
            else:
                logger.warning(f"Element not found: {description}")
                return False

        except Exception as e:
            logger.error(f"Quick-click error: {e}")
            return False

    def describe_screen(self, question: str = None) -> str:
        """Take screenshot and describe what's on screen."""
        screenshot = self._take_screenshot()
        if not screenshot or not self._model:
            return "Cannot see the screen right now."

        try:
            image_part = self._screenshot_to_part(screenshot)
            prompt = question or (
                "Describe what is on this screen briefly and naturally. "
                "Mention the active app, what the user seems to be working on, "
                "and any notable UI elements. Keep it under 3 sentences."
            )
            response = self._model.generate_content([image_part, prompt])
            return response.text.strip()
        except Exception as e:
            logger.error(f"Describe screen error: {e}")
            return "Had trouble analyzing the screen."

