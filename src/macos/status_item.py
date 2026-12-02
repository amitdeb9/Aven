"""Menu bar icon: left-click toggles the Aven panel, right-click shows a small menu.

Must be created on the main thread while the Cocoa run loop (pywebview) runs.
"""

import logging
from typing import Callable, Dict, Optional

import objc
from AppKit import (NSApp, NSEventTypeRightMouseUp, NSImage, NSMenu, NSMenuItem, NSStatusBar,
                    NSVariableStatusItemLength)
from Foundation import NSObject

from src.config import LOGGER_NAME, resource_path

log = logging.getLogger(f"{LOGGER_NAME}.statusitem")

_LEFT_AND_RIGHT_MOUSE_UP = (1 << 2) | (1 << 4)  # NSEventMaskLeftMouseUp | NSEventMaskRightMouseUp


class _StatusTarget(NSObject):
    """Objective-C target for the status item and its menu items."""

    def initWithActions_(self, actions):
        self = objc.super(_StatusTarget, self).init()
        if self is None:
            return None
        self.actions = actions
        self.status_item = None
        self.menu = None
        return self

    def clicked_(self, sender):
        event = NSApp.currentEvent()
        if event is not None and event.type() == NSEventTypeRightMouseUp:
            # Attach the menu just for this click so left-click keeps toggling the panel
            self.status_item.setMenu_(self.menu)
            self.status_item.button().performClick_(None)
            self.status_item.setMenu_(None)
        else:
            self._run("toggle")

    def menuAction_(self, sender):
        self._run(sender.representedObject())

    def _run(self, name):
        action = self.actions.get(str(name))
        if action:
            try:
                action()
            except Exception:
                log.exception("Menu action %s failed", name)


_target: Optional[_StatusTarget] = None  # keep a strong reference for the app's lifetime


def install(actions: Dict[str, Callable[[], None]]) -> None:
    """actions: toggle, show, settings, mic, quit."""
    global _target
    target = _StatusTarget.alloc().initWithActions_(actions)
    item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
    button = item.button()
    icon = NSImage.alloc().initWithContentsOfFile_(str(resource_path("assets/menubarTemplate.png")))
    if icon is not None:
        icon.setTemplate_(True)  # adapts to light/dark menu bar
        icon.setSize_((18, 18))
        button.setImage_(icon)
    else:
        button.setTitle_("◉")
    button.setToolTip_("Aven")
    button.setTarget_(target)
    button.setAction_("clicked:")
    button.sendActionOn_(_LEFT_AND_RIGHT_MOUSE_UP)

    menu = NSMenu.alloc().init()
    for title, name in (("Show Aven", "show"), ("Settings…", "settings"),
                        ("Mute / Unmute Mic", "mic"), (None, None), ("Quit Aven", "quit")):
        if title is None:
            menu.addItem_(NSMenuItem.separatorItem())
            continue
        mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "menuAction:", "")
        mi.setTarget_(target)
        mi.setRepresentedObject_(name)
        menu.addItem_(mi)

    target.status_item = item
    target.menu = menu
    _target = target
