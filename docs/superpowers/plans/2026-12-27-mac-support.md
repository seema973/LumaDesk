# Mac support Implementation Plan

**Goal:** Run LumaDesk on macOS as a double-click menu bar app that syncs an Adalight strip with the chosen monitor.

**Architecture:** Shared code stays put. Everything system-specific moves behind three pairs of modules with the same
names in each: `system_*`, `capture_*`, `audio_*`. The Mac app is one self-contained bundle built with PyInstaller.

**Tech Stack:** Python 3.12+, PyObjC (ScreenCaptureKit, WebKit, AppKit), pyserial, PyInstaller.

**Spec:** docs/superpowers/specs/2026-12-27-mac-support-design.md

## Global Constraints
- Windows behaviour is unchanged; Windows code is moved, not rewritten.
- macOS 14 or newer (needed to stretch a capture to a fixed size).
- Music uses system sound, never the microphone.

## Review Focus
1. Nano unplugged mid-frame: the device thread must survive and reconnect (macOS raises `termios.error`, not `SerialException`).
2. GlowSync already holds the port: say "busy" and name it, never send alongside it.
3. Permission not granted: say what to do, keep trying, no crash.
4. Chosen monitor disconnected: follow the main display, go back when it returns.
5. Window closed: lights must not stutter (App Nap).

## Tasks
- [x] **1. Split system-specific code.** Create `paths.py` (`DATA`, `LOGS`), `system.py` (picks a platform),
  `system_win.py`, `capture_win.py`. Each system module gives `RIVALS`, `rivals()`, `close_program(key)`,
  `autostart(enable=None)`, `show_running(port)`, `run_ui(engine, port, done, background)`.
  Capture modules give `monitors()`, `names()`, `grab(monitor)`, `release()`. Test: existing suite imports and passes on a Mac.
- [x] **2. Serial on macOS.** `device.py`: exclusive open, busy detection by errno, survive unplugging.
  Test with a pseudo-terminal acting as the Nano: header and colours arrive, unplug then replug reconnects, locked port reads busy.
- [x] **3. Screen and sound.** `capture_mac.py`, `audio_mac.py`. Test: pixel buffer to 90x160 RGB, with row padding; monitor fallback.
- [x] **4. App shell.** `system_mac.py`: menu bar item, window, start at login (LaunchAgent), App Nap off. Interface wording per system.
  Test: LaunchAgent written and removed in a temporary folder; window snapshot in demo mode.
- [x] **5. Package.** `mac/build.sh` makes `LumaDesk.app`, signed locally. README. Test: launch the built app and query `/api/info`.
