# LumaDesk on macOS: design

Status: approved 2026-12-27.

## Intent
Plug the Arduino Nano (Adalight) into a MacBook and the strip around the monitor follows the picture.
The Windows version must keep working from the same code.

## What people get
- Double-click a LumaDesk app. The first run sets itself up; macOS asks once for Screen Recording permission.
- Menu bar icon, optional start at login.
- The Nano is found within a few seconds of plugging in; unplugging waits and reconnects.
- Choose the monitor once. If it is disconnected, follow the main display; return to it when it comes back.
- All modes stay. Music listens to the Mac's own sound (not the microphone) under the same permission.

## Non-goals
Notarised distribution, moving Windows settings across, changing the Nano's program, defeating copy protection.

## Constraints
- Copy-protected video may read as black.
- A final check needs the real Nano and external monitor; otherwise test with a simulated strip.

## Approaches
1. **Add Mac support to the existing app (chosen).** One program; only the system-specific parts differ.
2. A separate native Mac app: slightly more native, but two programs to maintain.
3. An existing tool such as Prismatik: no work, but loses LumaDesk's screens and scenes.

## Left to the builder
Libraries, how the system-specific parts are split, how the app is packaged.
