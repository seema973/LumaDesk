"""macOS only: a pretend Nano on a virtual serial port, picture decoding, displays and starting at login."""
import errno
import fcntl
import os
import pty
import socket
import sys
import tempfile
import termios
import time
import tty
import unittest
from pathlib import Path
from unittest import mock

if sys.platform != "darwin":
    raise unittest.SkipTest("macOS only")

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
import Quartz
from lumadesk import capture, capture_mac, device, mac_stream, server, system_mac


def until(check, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


class Nano:
    def __init__(self):
        self.fd, self.slave = pty.openpty()
        tty.setraw(self.slave)
        os.set_blocking(self.fd, False)
        self.port, self.got = os.ttyname(self.slave), b""

    def listing(self):
        return [{"port": self.port, "chip": "CH340", "name": "Nano"}]

    def greet(self):
        os.write(self.fd, b"Ada\n")

    def heard(self, wanted):
        def check():
            try:
                self.got += os.read(self.fd, 65536)
            except BlockingIOError:
                pass
            return wanted in self.got
        return until(check)

    def unplug(self):
        os.close(self.slave)
        os.close(self.fd)


class Cable(unittest.TestCase):
    def setUp(self):
        self.found = []
        patch = mock.patch.object(device, "ports", lambda: self.found)
        patch.start()
        self.addCleanup(patch.stop)
        self.d = device.Device()
        self.addCleanup(self.d.close)

    def test_plug_in_unplug_and_plug_in_again(self):
        colours = bytes(range(1, 31))
        self.d.show(colours)
        self.d.start()
        self.assertTrue(until(lambda: self.d.state == "missing"))
        for _ in range(2):
            nano = Nano()
            self.found = nano.listing()
            self.assertTrue(until(lambda: self.d.state == "waking"))
            nano.greet()
            self.assertTrue(nano.heard(device.header(10) + colours))
            self.assertEqual(self.d.state, "live")
            self.found = []
            nano.unplug()
            self.assertTrue(until(lambda: self.d.state == "missing"), self.d.state)
            self.assertTrue(self.d.is_alive())

    def test_quitting_leaves_the_strip_dark(self):
        nano = Nano()
        self.found = nano.listing()
        self.d.show(b"\xff" * 30)
        self.d.start()
        until(lambda: self.d.state == "waking")
        nano.greet()
        self.assertTrue(nano.heard(b"\xff" * 30))
        self.d.close()
        self.assertTrue(nano.heard(device.header(10) + bytes(30)))

    def test_port_held_by_another_program(self):
        nano = Nano()
        holder = os.open(nano.port, os.O_RDWR | os.O_NOCTTY)
        self.addCleanup(os.close, holder)
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.found = nano.listing()
        with mock.patch.object(device, "rivals", lambda: [("GlowSync", "GlowSync")]):
            self.d.start()
            self.assertTrue(until(lambda: self.d.state == "busy"), self.d.state)
        self.assertEqual(self.d.blocker, ("GlowSync", "GlowSync"))


class Errors(unittest.TestCase):
    def test_unplugged_errors_from_macos_are_survived(self):
        self.assertTrue(issubclass(termios.error, device.LOST))

    def test_which_errors_mean_busy(self):
        self.assertTrue(device.in_use(OSError(errno.EBUSY, "Resource busy")))
        self.assertFalse(device.in_use(OSError(errno.ENOENT, "No such file")))


class Picture(unittest.TestCase):
    def test_padded_frame_becomes_rgb(self):
        w, h = capture.W * 4, capture.H * 4
        _, buf = Quartz.CVPixelBufferCreate(None, w, h, Quartz.kCVPixelFormatType_32BGRA,
                                            {Quartz.kCVPixelBufferBytesPerRowAlignmentKey: 4096}, None)
        Quartz.CVPixelBufferLockBaseAddress(buf, 0)
        stride = Quartz.CVPixelBufferGetBytesPerRow(buf)
        self.assertGreater(stride, w * 4)
        raw = np.frombuffer(Quartz.CVPixelBufferGetBaseAddress(buf).as_buffer(stride * h), np.uint8).reshape(h, stride)
        raw[:] = 99
        px = raw[:, :w * 4].reshape(h, w, 4)
        px[:, :w // 2] = (0, 0, 255, 255)       # red on the left
        px[:, w // 2:] = (255, 0, 0, 255)       # blue on the right
        Quartz.CVPixelBufferUnlockBaseAddress(buf, 0)
        img = capture_mac.picture(buf)
        self.assertEqual((img.shape, img.dtype), ((90, 160, 3), np.float32))
        np.testing.assert_allclose(img[0, 0], [1, 0, 0], atol=1e-6)
        np.testing.assert_allclose(img[89, 159], [0, 0, 1], atol=1e-6)


class Displays(unittest.TestCase):
    def test_every_display_has_a_name(self):
        self.assertEqual(capture.monitors()[0][:2], (0, 0))
        self.assertEqual(len(capture.labels()), len(capture.monitors()))

    def test_follows_main_until_the_chosen_monitor_returns(self):
        main, extra = (0, 0, 1470, 956), (1470, 0, 1920, 1080)
        there, seen = [main, extra], []

        def grab(m):
            seen.append(m)
            return np.zeros((90, 160, 3), np.float32)
        with mock.patch.object(capture, "monitors", lambda: list(there)), mock.patch.object(capture, "grab", grab), \
                mock.patch.object(capture, "release", lambda: None):
            s = capture.Screen()
            s.monitor = 1
            s.start()
            s.wanted.set()
            self.assertTrue(until(lambda: seen and seen[-1] == extra))
            there.remove(extra)
            self.assertTrue(until(lambda: seen[-1] == main))
            there.append(extra)
            self.assertTrue(until(lambda: seen[-1] == extra))
            s.wanted.clear()
            time.sleep(.1)

    def test_missing_permission_is_explained(self):
        with mock.patch.object(mac_stream.Quartz, "CGPreflightScreenCaptureAccess", lambda: False), \
                mock.patch.object(mac_stream.Quartz, "CGRequestScreenCaptureAccess", lambda: False):
            with self.assertRaisesRegex(PermissionError, "System Settings"):
                capture_mac.grab(capture.monitors()[0])


class Login(unittest.TestCase):
    def test_start_at_login_on_and_off(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(system_mac, "AGENT", Path(d) / "agents/a.plist"):
            self.assertFalse(system_mac.autostart())
            system_mac.autostart(True)
            self.assertTrue(system_mac.autostart())
            system_mac.autostart(False)
            system_mac.autostart(False)
            self.assertFalse(system_mac.autostart())


class Reopening(unittest.TestCase):
    def test_port_is_free_straight_after_quitting_but_never_shared(self):
        make = lambda port: server.make_server(mock.Mock(), port, None, None)
        first = make(0)
        port = first.server_address[1]
        with socket.create_connection(("127.0.0.1", port)) as window:
            ours, _ = first.socket.accept()
            with self.assertRaises(OSError):        # still running: a second copy must not start
                make(port)
            ours.close()                            # we hang up first, as when quitting with the window open
            first.server_close()
            window.recv(1)
        make(port).server_close()


if __name__ == "__main__":
    unittest.main()
