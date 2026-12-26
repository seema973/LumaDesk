"""Entry point: starts the light engine, the local interface and the tray or menu bar icon."""
import argparse
import json
import threading
import urllib.request

from . import system

PORT = 47321


def already_running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=2) as r:
            return json.load(r).get("app") == "LumaDesk"
    except (OSError, ValueError):
        return False


def main():
    p = argparse.ArgumentParser(prog="LumaDesk")
    p.add_argument("--background", action="store_true", help="start in the tray without a window")
    p.add_argument("--demo", action="store_true", help="simulated strip, picture and sound; no hardware needed")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--data", help="settings folder")
    a = p.parse_args()
    if already_running(a.port):
        return None if a.background else system.show_running(a.port)
    system.prepare()

    from .engine import Engine
    from .server import make_server
    from .store import Store
    engine, done = Engine(Store(a.data), a.demo), threading.Event()
    server = make_server(engine, a.port, done.set, lambda: system.show_window(a.port))
    engine.start()
    threading.Thread(target=server.serve_forever, daemon=True).start()

    try:
        system.run_ui(engine, a.port, done, a.background)
    except KeyboardInterrupt:
        pass
    engine.close()
    server.shutdown()


if __name__ == "__main__":
    main()
