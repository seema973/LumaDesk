"""Local web server for the interface. Listens on this computer only."""
import base64
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__, capture
from .device import ports
from .engine import TESTS
from .layout import CORNERS
from .store import HEX
from .system import RIVALS, autostart, close_program

WEB = Path(__file__).parent / "web"
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml", ".png": "image/png"}


def make_server(engine, port, quit_, show):
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}

    def command(m):
        c = m.get("cmd")
        if c == "set":
            engine.apply(m["patch"])
        elif c == "undo":
            engine.undo()
        elif c == "scene.save":
            engine.scene_save(m.get("name", ""))
        elif c == "scene.apply":
            engine.scene_apply(m["id"])
        elif c == "scene.delete":
            engine.scene_delete(m["id"])
        elif c == "test":
            focus, hex_ = m.get("focus"), m.get("hex", "#FFFFFF")
            if m.get("kind") in TESTS and focus in (None, *CORNERS) and HEX.match(hex_):
                engine.run_test(m["kind"], focus, hex_)
            else:
                engine.end_test()
        elif c == "nudge":
            if m["corner"] not in CORNERS:
                raise ValueError("unknown corner")
            engine.nudge(m["corner"], int(m["step"]))
        elif c == "sleep":
            engine.sleep(m.get("minutes"))
        elif c == "reconnect":
            engine.device.retry.set()
        elif c == "autostart":
            autostart(bool(m["on"]))
            engine.version += 1
        elif c == "close_blocker":
            # Only programs on the known list, and only after the user confirmed in the interface.
            blocker = engine.device.blocker
            if blocker and blocker[0] in RIVALS:
                close_program(blocker[0])
                engine.device.retry.set()
        elif c == "show":
            show()
        elif c == "quit":
            quit_()
        else:
            raise ValueError("unknown command")

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, body, kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _ours(self):
            if self.headers.get("Host") in allowed:
                return True
            self._send(403, b"{}")
            return False

        def do_GET(self):
            if not self._ours():
                return
            path = self.path.split("?")[0]
            if path == "/api/live":
                return self._live()
            if path == "/api/info":
                info = {"app": "LumaDesk", "version": __version__, "ports": ports(), "autostart": autostart(),
                        "monitors": capture.labels(), "imported": engine.imported,
                        "demo": engine.demo, "mac": sys.platform == "darwin"}
                return self._send(200, json.dumps(info).encode())
            file = (WEB / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
            if WEB.resolve() not in file.parents or not file.is_file():
                return self._send(404, b"{}")
            self._send(200, file.read_bytes(), TYPES.get(file.suffix, "application/octet-stream"))

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(size) if size <= 200_000 else b""
            if not self._ours():
                return
            # Other websites can't add this header without permission, so they can't drive the lights.
            if self.path != "/api/do" or self.headers.get("X-LumaDesk") != "1":
                return self._send(403, b"{}")
            try:
                command(json.loads(body))
                self._send(200, b'{"ok":true}')
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                self._send(400, json.dumps({"error": str(e)}).encode())
            except OSError as e:
                self._send(500, json.dumps({"error": str(e)}).encode())

        def _live(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            seen, health_at = 0, 0
            try:
                while not engine.stop.is_set():
                    msg = {"f": base64.b64encode(engine.preview).decode()}
                    thumb = engine.thumb()
                    if thumb:
                        msg["t"] = base64.b64encode(thumb).decode()
                    now = time.monotonic()
                    if engine.version != seen:
                        with engine.lock:
                            seen, msg["s"], msg["xy"] = engine.version, engine.s, engine.xy.round(4).tolist()
                        health_at = 0
                    if now - health_at > 0.5:
                        health_at, msg["h"] = now, engine.health()
                    self.wfile.write(b"data: " + json.dumps(msg).encode() + b"\n\n")
                    self.wfile.flush()
                    time.sleep(0.05)
            except OSError:
                pass
            self.close_connection = True

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        # On a Mac this only skips the wait after quitting. On Windows it would let two copies share the port.
        allow_reuse_address = sys.platform != "win32"

    return Server(("127.0.0.1", port), Handler)
