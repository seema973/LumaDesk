"""macOS: window, menu bar icon, starting at login, and programs that hold the port."""
import io
import json
import plistlib
import signal
import sys
import time
import urllib.request
from pathlib import Path

import objc
from AppKit import (NSApp, NSAppearance, NSApplication, NSApplicationActivationPolicyAccessory,
                    NSApplicationActivationPolicyRegular, NSBackingStoreBuffered, NSColor, NSImage, NSMenu, NSMenuItem,
                    NSStatusBar, NSVariableStatusItemLength, NSWindow, NSWindowStyleMaskClosable,
                    NSWindowStyleMaskMiniaturizable, NSWindowStyleMaskResizable, NSWindowStyleMaskTitled, NSWorkspace)
from Foundation import (NSURL, NSActivityLatencyCritical, NSActivityUserInitiatedAllowingIdleSystemSleep, NSData,
                        NSMakeRect, NSObject, NSProcessInfo, NSTimer, NSURLRequest)
from PyObjCTools import AppHelper
from WebKit import WKWebView, WKWebViewConfiguration

RIVALS = {name: name for name in ("GlowSync", "Prismatik", "Hyperion", "Arduino IDE", "Arduino")}
AGENT = Path.home() / "Library/LaunchAgents/app.lumadesk.LumaDesk.plist"
MODES = (("screen", "Screen"), ("color", "Colour"), ("effect", "Effects"), ("music", "Music"), ("paint", "Paint"))
_ui = None


def _running():
    return [(str(a.localizedName()), a) for a in NSWorkspace.sharedWorkspace().runningApplications()
            if a.localizedName() in RIVALS]


def rivals():
    """Running programs known to hold the strip's port."""
    return [(key, RIVALS[key]) for key, _ in _running()]


def close_program(key):
    found = [a for name, a in _running() if name == key]
    for a in found:
        a.terminate()
    until = time.monotonic() + 3
    while time.monotonic() < until and not all(a.isTerminated() for a in found):
        time.sleep(0.1)
    for a in found:
        if not a.isTerminated():
            a.forceTerminate()
    time.sleep(0.5)


def _command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--background"]
    return [sys.executable, str(Path(__file__).parents[1] / "run.pyw"), "--background"]


def autostart(enable=None):
    if enable is None:
        try:
            return plistlib.loads(AGENT.read_bytes())["ProgramArguments"] == _command()
        except (OSError, KeyError, ValueError, plistlib.InvalidFileException):
            return False
    if enable:
        AGENT.parent.mkdir(parents=True, exist_ok=True)
        AGENT.write_bytes(plistlib.dumps({"Label": AGENT.stem, "ProgramArguments": _command(), "RunAtLoad": True,
                                          "ProcessType": "Interactive"}))
    else:
        AGENT.unlink(missing_ok=True)


def prepare():
    pass


def show_running(port):
    """LumaDesk is already running: ask it to show its window."""
    ask = urllib.request.Request(f"http://127.0.0.1:{port}/api/do", json.dumps({"cmd": "show"}).encode(), {"X-LumaDesk": "1"})
    urllib.request.urlopen(ask, timeout=5).close()


def show_window(_port):
    if _ui:
        AppHelper.callAfter(_ui.show)


class _UI(NSObject):
    """Lives on the main thread. Closing the window hides it; the menu bar icon stays."""

    @objc.python_method
    def build(self, engine, port, done):
        self.engine, self.port, self.done, self.window = engine, port, done, None
        # Without this macOS slows hidden apps down, and the lights would stutter.
        self.awake = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            NSActivityUserInitiatedAllowingIdleSystemSleep | NSActivityLatencyCritical, "Driving the lights")
        self._menus()
        if not engine.demo:
            self._status_item()
        self.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(0.3, self, "watch:", None, True)

    def watch_(self, _timer):
        if self.done.is_set():
            NSApp.terminate_(None)

    @objc.python_method
    def _item(self, menu, title, action, key="", target=True, tag=None):
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
        if target:
            item.setTarget_(self)
        item.setRepresentedObject_(tag)
        menu.addItem_(item)
        return item

    @objc.python_method
    def _menus(self):
        bar = NSMenu.alloc().init()
        for title, items in (("LumaDesk", (("Close Window", "performClose:", "w"), ("Quit LumaDesk", "terminate:", "q"))),
                             ("Edit", (("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"),
                                       ("Select All", "selectAll:", "a")))):
            menu = NSMenu.alloc().initWithTitle_(title)
            for text, action, key in items:
                self._item(menu, text, action, key, target=False)
            holder = NSMenuItem.alloc().init()
            holder.setSubmenu_(menu)
            bar.addItem_(holder)
        NSApp.setMainMenu_(bar)

    @objc.python_method
    def _status_item(self):
        from .icon import draw
        png = io.BytesIO()
        draw(72).save(png, "PNG")
        image = NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(png.getvalue(), len(png.getvalue())))
        image.setSize_((20, 20))
        self.status = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        self.status.button().setImage_(image)
        self.status.button().setToolTip_("LumaDesk")
        menu = NSMenu.alloc().init()
        menu.setDelegate_(self)
        self._item(menu, "Open LumaDesk", "open:")
        self.lights = self._item(menu, "Lights on", "toggle:")
        menu.addItem_(NSMenuItem.separatorItem())
        self.modes = [self._item(menu, title, "pick:", tag=mode) for mode, title in MODES]
        menu.addItem_(NSMenuItem.separatorItem())
        self._item(menu, "Quit and turn off lights", "terminate:", target=False)
        self.status.setMenu_(menu)

    def menuNeedsUpdate_(self, _menu):
        s = self.engine.s
        self.lights.setState_(int(s["on"]))
        for item in self.modes:
            item.setState_(int(item.representedObject() == s["mode"]))

    def open_(self, _sender):
        self.show()

    def toggle_(self, _sender):
        self.engine.apply({"on": not self.engine.s["on"]})

    def pick_(self, sender):
        self.engine.apply({"mode": str(sender.representedObject()), "on": True})

    @objc.python_method
    def show(self):
        if not self.window:
            style = (NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable
                     | NSWindowStyleMaskResizable)
            frame = NSMakeRect(0, 0, 1320, 860)
            self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(frame, style, NSBackingStoreBuffered, False)
            self.window.setTitle_("LumaDesk")
            self.window.setReleasedWhenClosed_(False)
            self.window.setMinSize_((900, 600))
            self.window.setAppearance_(NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua"))
            self.window.setBackgroundColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(.06, .063, .075, 1))
            self.window.setDelegate_(self)
            config = WKWebViewConfiguration.alloc().init()
            config.preferences().setElementFullscreenEnabled_(True)     # Align and Calibrate fill the monitor
            self.web = WKWebView.alloc().initWithFrame_configuration_(frame, config)
            self.window.setContentView_(self.web)
            self.window.center()
            self.window.setFrameAutosaveName_("LumaDesk")
            self._load()
        NSApp.setActivationPolicy_(NSApplicationActivationPolicyRegular)
        self.window.makeKeyAndOrderFront_(None)
        NSApp.activateIgnoringOtherApps_(True)

    @objc.python_method
    def _load(self):
        self.web.setNavigationDelegate_(self)
        self.web.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(f"http://127.0.0.1:{self.port}/")))

    def webViewWebContentProcessDidTerminate_(self, _web):
        self._load()

    def windowWillClose_(self, _note):
        NSApp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

    def applicationShouldHandleReopen_hasVisibleWindows_(self, _app, _visible):
        self.show()
        return True

    def applicationShouldTerminate_(self, _app):
        self.done.set()
        self.engine.close()         # leaves the strip dark
        return 1


def run_ui(engine, port, done, background):
    """Menu bar icon and window. Ends the process when the user quits."""
    global _ui
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    _ui = _UI.alloc().init()
    app.setDelegate_(_ui)
    _ui.build(engine, port, done)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: done.set())
    if not (background or engine.demo):
        _ui.show()
    app.run()
