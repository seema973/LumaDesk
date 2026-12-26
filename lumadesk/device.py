"""Talks Adalight over USB serial, and explains in plain words what is wrong when it can't."""
import errno
import threading
import time

import serial
from serial.tools import list_ports

from .system import rivals

CHIPS = {0x0403: "FTDI", 0x1A86: "CH340", 0x10C4: "CP210x", 0x2341: "Arduino", 0x2A03: "Arduino"}
try:
    from termios import error as TermiosError       # macOS: what an unplugged board raises mid-frame
except ImportError:
    TermiosError = OSError
LOST = (OSError, TermiosError)                      # SerialException is an OSError


def header(count):
    hi, lo = (count - 1) >> 8 & 255, (count - 1) & 255
    return bytes([65, 100, 97, hi, lo, hi ^ lo ^ 0x55])


def frame_period(count, baud):
    """Shortest safe gap between frames: wire time, LED refresh (interrupts are off then), and a margin."""
    return (6 + 3 * count) * 10 / baud + count * 30e-6 + 0.004


def ports():
    return [{"port": p.device, "chip": CHIPS.get(p.vid, ""), "name": p.description or p.device}
            for p in sorted(list_ports.comports(), key=lambda p: (p.vid not in CHIPS, p.device))]


def in_use(error):
    """True if opening failed because another program has the port."""
    return (getattr(error, "errno", None) in (errno.EBUSY, errno.EAGAIN, errno.EACCES)
            or "PermissionError" in str(error) or "exclusively lock" in str(error))


class Device(threading.Thread):
    """States: searching, waking, live, quiet (sending but board never said hello), busy, missing, virtual."""

    def __init__(self, port="auto", baud=115200, virtual=False):
        super().__init__(daemon=True, name="device")
        self.port, self.baud, self.virtual = port, baud, virtual
        self.state, self.active, self.blocker, self.fps = "searching", None, None, 0.0
        self.payload, self.count = b"", 1
        self.stop, self.retry, self.fresh = threading.Event(), threading.Event(), threading.Event()

    def configure(self, port, baud, virtual):
        if (port, baud, virtual) != (self.port, self.baud, self.virtual):
            self.port, self.baud, self.virtual = port, baud, virtual
            self.retry.set()

    def show(self, rgb_bytes):
        self.payload, self.count = rgb_bytes, len(rgb_bytes) // 3
        self.fresh.set()

    def _choose(self):
        found = ports()
        names = [p["port"] for p in found]
        if self.port != "auto" and self.port in names:
            return self.port
        likely = [p["port"] for p in found if p["chip"]]
        return likely[0] if likely else None

    def run(self):
        while not self.stop.is_set():
            self.retry.clear()
            if self.virtual:
                self.state, self.active = "virtual", None
                self._pump(None)
                continue
            port = self._choose()
            if not port:
                self.state, self.active, self.fps = "missing", None, 0
                self.retry.wait(2)
                continue
            self.active = port
            link = None
            try:
                link = serial.Serial(port, self.baud, timeout=0.1, write_timeout=2, exclusive=True)
                self.state, self.blocker = "waking", None
                self._pump(link) if self._hello(link) is not None else None
            except LOST as e:
                denied = link is None and in_use(e)
                self.state, self.fps = ("busy" if denied else "missing"), 0
                self.blocker = next(iter(rivals()), None) if denied else None
            finally:
                if link:
                    try:
                        link.close()
                    except LOST:
                        pass
            if not self.stop.is_set():
                self.retry.wait(2)

    def _hello(self, link):
        """Opening the port restarts the board. It runs its own colour test, then says 'Ada'."""
        heard, until = b"", time.monotonic() + 6
        while time.monotonic() < until:
            if self.stop.is_set() or self.retry.is_set():
                return None
            heard += link.read(16)
            if b"Ada" in heard:
                self.state = "live"
                return True
        self.state = "quiet"
        return False

    def _pump(self, link):
        sent, since = 0, time.perf_counter()
        while not (self.stop.is_set() or self.retry.is_set()):
            begun = time.perf_counter()
            self.fresh.wait(0.5)            # repeat the last frame if nothing new arrives
            self.fresh.clear()
            if link and self.payload:
                link.write(header(self.count) + self.payload)
                link.reset_input_buffer()
            sent += 1
            now = time.perf_counter()
            if now - since >= 1:
                self.fps, sent, since = sent / (now - since), 0, now
            time.sleep(max(0.001, frame_period(self.count, self.baud) - (now - begun)))
        if link and self.payload:           # leave the strip dark, not frozen
            for _ in range(2):
                link.write(header(self.count) + bytes(3 * self.count))
                time.sleep(frame_period(self.count, self.baud) + 0.01)

    def close(self):
        self.stop.set()
        self.retry.set()
        self.fresh.set()
        self.join(3)
