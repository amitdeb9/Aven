"""Menu bar icon with Aven's menu: status, Open Aven, Settings…, mic, Quit.

Must be created on the main thread while the Cocoa run loop (pywebview) runs.
"""

import logging
import threading
from typing import Callable, Dict, Optional

import objc
from AppKit import NSImage, NSMenu, NSMenuItem, NSStatusBar, NSVariableStatusItemLength
from Foundation import NSObject

from src.config import LOGGER_NAME, resource_path

log = logging.getLogger(f"{LOGGER_NAME}.statusitem")

_OPTION = 1 << 19   # NSEventModifierFlagOption
_COMMAND = 1 << 20  # NSEventModifierFlagCommand


def _run_action(name, action):
    try:
        action()
    except Exception:
        log.exception("Menu action %s failed", name)


class _StatusTarget(NSObject):
    """Objective-C target for the menu items and the menu's delegate."""

    def initWithActions_(self, actions):
        self = objc.super(_StatusTarget, self).init()
        if self is None:
            return None
        self.actions = actions
        self.status_line = None
        self.mic_line = None
        return self

    def menuAction_(self, sender):
        name = str(sender.representedObject())
        action = self.actions.get(name)
        if action:
            # Off the main thread: actions may wait on the UI, which needs the main thread
            threading.Thread(target=_run_action, args=(name, action), name=f"menu-{name}", daemon=True).start()

    def menuWillOpen_(self, menu):
        # Refresh the live lines every time the menu opens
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
    """actions: show, settings, logs, mic, quit (callables); status_text() -> str; mic_on() -> bool."""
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
        button.setTitle_("◉")
    button.setToolTip_("Aven")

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

    item.setMenu_(menu)  # click the icon -> this menu
    target.status_line = status_line
    target.mic_line = mic_line
    _target, _item = target, item
