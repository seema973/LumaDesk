"""Windows: window, tray icon, starting with Windows, and programs that hold the port."""
import ctypes
import os
import subprocess
import sys
import time
import webbrowser
import winreg
from pathlib import Path

from .icon import draw
from .paths import LOGS

RIVALS = {"glowsync.exe": "GlowSync", "prismatik.exe": "Prismatik", "arduino.exe": "Arduino IDE",
          "arduino ide.exe": "Arduino IDE"}
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def rivals():
    """Running programs known to hold the strip's port."""
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=8,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return []
    return [(exe, name) for exe, name in RIVALS.items() if f'"{exe}"' in out]


def close_program(exe):
    subprocess.run(["taskkill", "/F", "/IM", exe], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    time.sleep(0.5)


def autostart(enable=None):
    if enable is None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.QueryValueEx(k, "LumaDesk")
            return True
        except OSError:
            return False
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enable:
            exe = Path(sys.executable).with_name("pythonw.exe")
            main = Path(__file__).parents[1] / "run.pyw"
            winreg.SetValueEx(k, "LumaDesk", 0, winreg.REG_SZ, f'"{exe}" "{main}" --background')
        else:
            try:
                winreg.DeleteValue(k, "LumaDesk")
            except FileNotFoundError:
                pass


def open_window(port):
    url = f"http://127.0.0.1:{port}/"
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        edge = Path(base or "") / "Microsoft/Edge/Application/msedge.exe"
        if edge.is_file():
            profile = LOGS / "window"
            subprocess.Popen([str(edge), f"--app={url}", f"--user-data-dir={profile}", "--window-size=1320,860",
                              "--no-first-run", "--no-default-browser-check", "--disable-sync"])
            return
    webbrowser.open(url)


def show_running(port):
    """LumaDesk is already running: open another view of it."""
    open_window(port)


show_window = open_window


def run_ui(engine, port, done, background):
    """Tray icon and window. Returns when the user quits."""
    icon = None
    if not engine.demo:
        import pystray
        from pystray import Menu, MenuItem as Item
        mode = lambda m: Item(m[1], lambda: engine.apply({"mode": m[0], "on": True}),
                              checked=lambda _: engine.s["mode"] == m[0], radio=True)
        icon = pystray.Icon("LumaDesk", draw(), "LumaDesk", Menu(
            Item("Open LumaDesk", lambda: open_window(port), default=True),
            Item("Lights on", lambda: engine.apply({"on": not engine.s["on"]}), checked=lambda _: engine.s["on"]),
            Menu.SEPARATOR,
            *map(mode, (("screen", "Screen"), ("color", "Colour"), ("effect", "Effects"), ("music", "Music"), ("paint", "Paint"))),
            Menu.SEPARATOR, Item("Quit and turn off lights", done.set)))
        icon.run_detached()
    if not (background or engine.demo):
        open_window(port)
    while not done.wait(1):
        pass
    if icon:
        icon.stop()


def prepare():
    """Before anything measures the screen: ask for real pixels."""
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
