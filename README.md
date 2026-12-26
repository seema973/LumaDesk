# LumaDesk

Ambient lighting control for Adalight LED strips (Arduino Nano and similar) on Windows and macOS.

## Start on Windows

Double-click `Start LumaDesk.bat`. Needs Python 3.12 or newer; the first run downloads its libraries into `.venv`.

LumaDesk stays by the clock when you close its window. Quit it from the tray icon, or from Settings, General.
Only one program can use the strip at a time, so close GlowSync or Prismatik first (LumaDesk offers to do this for you).

## Start on a Mac

Needs macOS 14 or newer. Build the app once with `./mac/build.sh` (needs Python 3.12 or newer), then drag `LumaDesk.app` to Applications and open it.

1. Allow **Screen & System Audio Recording** when macOS asks, then quit and reopen LumaDesk. Screen and Music modes need it. The microphone is never used.
2. Plug in the Nano. LumaDesk finds it by itself, and finds it again whenever you reconnect it.
3. In Screen mode, choose the monitor with the strip under **Display**.
4. In Settings, Strip, enter how many lights are on each side.

LumaDesk stays in the menu bar when you close its window. To have it ready whenever you plug in, turn on Settings, General, **Start when I log in**.

- macOS may ask for the recording permission again after you rebuild the app. If it is on but not working, remove LumaDesk from the list and add it again.
- Copy-protected video, such as Netflix in Safari, may appear black, so the lights stay dark.

## Match it to your screen

Move the LumaDesk window to the monitor with the strip, then open these from Screen mode or Settings:

- **Align lights** moves each corner of the strip, one light at a time, until it meets the real corner.
- **Calibrate colours** fixes colour order, white balance and shades by comparing the screen with the glow.

![Align lights](docs/renders/7%20Align%20lights.png)

## Try it without a strip

    .venv\Scripts\python run.pyw --demo --port 47399 --data demo-data

On a Mac: `build/mac/venv/bin/python run.pyw --demo --port 47399 --data demo-data`

Then open http://127.0.0.1:47399

## Code map

| File | Job |
|---|---|
| `lumadesk/app.py` | Start-up |
| `lumadesk/system_win.py`, `system_mac.py` | Window, tray or menu bar icon, starting at login |
| `lumadesk/engine.py` | The frame loop: mode, fades, brightness, power limit, timers |
| `lumadesk/device.py` | USB serial (Adalight), reconnecting, connection states |
| `lumadesk/capture.py`, `audio.py` | Screen sampling, sound analysis (`_win` and `_mac` files hold each system's part) |
| `lumadesk/effects.py`, `layout.py` | Patterns, and where each light sits |
| `lumadesk/store.py` | Settings, validation, GlowSync import |
| `lumadesk/server.py`, `web/` | Interface, served to this computer only |

Tests: `.venv\Scripts\python tests\test_lumadesk.py`. On a Mac, run `tests/test_lumadesk.py` and `tests/test_mac.py` with `build/mac/venv/bin/python`.

Settings: `%APPDATA%\LumaDesk\settings.json`. Log: `%LOCALAPPDATA%\LumaDesk\log.txt`.
On a Mac: `~/Library/Application Support/LumaDesk/settings.json` and `~/Library/Logs/LumaDesk/log.txt`.
