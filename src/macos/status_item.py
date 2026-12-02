"""Menu bar icon: left-click toggles the Aven popover, right-click shows a small menu.

Must be created on the main thread while the Cocoa run loop (pywebview) runs.
"""

import logging
import threading
from typing import Callable, Dict, Optional, Tuple

import objc
from AppKit import (NSApp, NSEventTypeRightMouseUp, NSImage, NSMenu, NSMenuItem, NSScreen, NSStatusBar,
                    NSVariableStatusItemLength)
from Foundation import NSObject

from src.config import LOGGER_NAME, resource_path

log = logging.getLogger(f"{LOGGER_NAME}.statusitem")

_OPTION = 1 << 19   # NSEventModifierFlagOption
_COMMAND = 1 << 20  # NSEventModifierFlagCommand
_LEFT_AND_RIGHT_MOUSE_UP = (1 << 2) | (1 << 4)


def _run_action(name, action):
    try:
        action()
    except Exception:
        log.exception("Menu action %s failed", name)


class _StatusTarget(NSObject):
    """Objective-C target for the icon, the menu items and the menu's delegate."""

    def initWithActions_(self, actions):
        self = objc.super(_StatusTarget, self).init()
        if self is None:
            return None
        self.actions = actions
        self.status_item = None
        self.menu = None
        self.status_line = None
        self.mic_line = None
        return self

    def clicked_(self, sender):
        event = NSApp.currentEvent()
        if event is not None and event.type() == NSEventTypeRightMouseUp:
            # Attach the menu only for this click so a left-click keeps opening the popover
            self.status_item.setMenu_(self.menu)
            self.status_item.button().performClick_(None)
            self.status_item.setMenu_(None)
        else:
            _run_action("toggle", self.actions["toggle"])  # main thread; must not block

    def menuAction_(self, sender):
        name = str(sender.representedObject())
        action = self.actions.get(name)
        if action:
            # Off the main thread: actions may wait on the UI, which needs the main thread
            threading.Thread(target=_run_action, args=(name, action), name=f"menu-{name}", daemon=True).start()

    def menuWillOpen_(self, menu):
        try:
            status = self.actions.get("status_text")
            if status and self.status_line is not None:
                self.status_line.setTitle_(f"Aven — {status()}")
            mic_on = self.actions.get("mic_on")
            if mic_on and self.mic_line is not None:
                self.mic_line.setTitle_("Mute Microphone" if mic_on() else "Unmute Microphone")
        except Exception:
            log.exception("Menu refresh failed")


_target: Optional[_StatusTarget] = None   # strong references for the app's lifetime
_item = None


def _menu_item(target, title: str, name: str, key: str = "", modifiers: int = _COMMAND) -> NSMenuItem:
    item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "menuAction:", key)
    item.setTarget_(target)
    item.setRepresentedObject_(name)
    if key:
        item.setKeyEquivalentModifierMask_(modifiers)
    return item


def install(actions: Dict[str, Callable]) -> None:
    """actions: toggle (non-blocking), show, settings, logs, mic, quit; status_text() -> str; mic_on() -> bool."""
    global _target, _item
    target = _StatusTarget.alloc().initWithActions_(actions)
    item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
    item.setAutosaveName_("AvenStatusItem")
    button = item.button()
    icon = NSImage.alloc().initWithContentsOfFile_(str(resource_path("assets/menubarTemplate.png")))
    if icon is not None:
        icon.setTemplate_(True)  # adapts to light/dark menu bar
        icon.setSize_((18, 18))
        button.setImage_(icon)
    else:
        button.setTitle_("✦")
    button.setToolTip_("Aven")
    button.setTarget_(target)
    button.setAction_("clicked:")
    button.sendActionOn_(_LEFT_AND_RIGHT_MOUSE_UP)

    menu = NSMenu.alloc().init()
    menu.setAutoenablesItems_(False)
    menu.setDelegate_(target)
    status_line = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Aven", None, "")
    status_line.setEnabled_(False)
    menu.addItem_(status_line)
    menu.addItem_(NSMenuItem.separatorItem())
    menu.addItem_(_menu_item(target, "Open Aven", "show", " ", _OPTION))   # shows ⌥Space
    menu.addItem_(_menu_item(target, "Settings…", "settings", ","))
    menu.addItem_(_menu_item(target, "View Logs…", "logs", "l"))
    menu.addItem_(NSMenuItem.separatorItem())
    mic_line = _menu_item(target, "Mute Microphone", "mic")
    menu.addItem_(mic_line)
    menu.addItem_(NSMenuItem.separatorItem())
    menu.addItem_(_menu_item(target, "Quit Aven", "quit", "q"))

    target.status_item = item
    target.menu = menu
    target.status_line = status_line
    target.mic_line = mic_line
    _target, _item = target, item


def popover_origin(width: float) -> Optional[Tuple[float, float]]:
    """Top-left (x, y) for a popover centred under the menu bar icon, in the
    icon's screen coordinates measured from that screen's top-left corner.
    Call on the main thread."""
    if _item is None:
        return None
    window = _item.button().window()
    if window is None:
        return None
    frame = window.frame()
    screen = window.screen() or NSScreen.mainScreen()
    sf = screen.frame()
    x = frame.origin.x + frame.size.width / 2 - width / 2
    x = max(sf.origin.x + 6, min(x, sf.origin.x + sf.size.width - width - 6))
    y = (sf.origin.y + sf.size.height) - frame.origin.y   # bottom edge of the menu bar icon
    return x - sf.origin.x, y
