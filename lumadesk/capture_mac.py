"""Screen sampling through ScreenCaptureKit. Frames are shrunk by the graphics chip and never stored."""
import threading

import CoreMedia
import numpy as np
import Quartz
import ScreenCaptureKit as SC

from .mac_stream import Stream

W, H = 160, 90
FINE = 4                # macOS delivers 4x that each way, then the pixels are averaged
_current = None


def _displays():
    """[(id, (x, y, width, height))], main display first."""
    _, ids, count = Quartz.CGGetActiveDisplayList(16, None, None)
    found = []
    for i in ids[:count]:
        r = Quartz.CGDisplayBounds(i)
        found.append((i, (int(r.origin.x), int(r.origin.y), int(r.size.width), int(r.size.height))))
    return sorted(found, key=lambda d: (d[1][:2] != (0, 0), d[1]))


def monitors():
    return [bounds for _, bounds in _displays()]


def names():
    from AppKit import NSScreen
    known = {s.deviceDescription()["NSScreenNumber"]: s.localizedName() for s in NSScreen.screens()}
    return [str(known.get(i, "Display")) for i, _ in _displays()]


def picture(buffer):
    """A BGRA pixel buffer as (H, W, 3) RGB between 0 and 1."""
    Quartz.CVPixelBufferLockBaseAddress(buffer, Quartz.kCVPixelBufferLock_ReadOnly)
    try:
        w, h = Quartz.CVPixelBufferGetWidth(buffer), Quartz.CVPixelBufferGetHeight(buffer)
        stride = Quartz.CVPixelBufferGetBytesPerRow(buffer)      # rows may be padded
        raw = np.frombuffer(Quartz.CVPixelBufferGetBaseAddress(buffer).as_buffer(stride * h), np.uint8)
        img = raw.reshape(h, stride)[:, :w * 4].reshape(H, h // H, W, w // W, 4)
        return (img[..., 2::-1].mean((1, 3), dtype=np.float32) / 255)
    finally:
        Quartz.CVPixelBufferUnlockBaseAddress(buffer, Quartz.kCVPixelBufferLock_ReadOnly)


class _Watch:
    """Follows one display and keeps only its newest frame."""

    def __init__(self, monitor):
        self.monitor, self.frame, self.first = monitor, None, threading.Event()
        c = SC.SCStreamConfiguration.alloc().init()
        c.setWidth_(W * FINE)
        c.setHeight_(H * FINE)
        c.setPreservesAspectRatio_(False)       # fill the frame whatever the monitor's shape
        c.setPixelFormat_(Quartz.kCVPixelFormatType_32BGRA)
        c.setColorSpaceName_(Quartz.kCGColorSpaceSRGB)
        c.setMinimumFrameInterval_(CoreMedia.CMTimeMake(1, 30))
        c.setShowsCursor_(False)
        display = next((i for i, bounds in _displays() if bounds == monitor), None)
        self.stream = Stream(display, c, SC.SCStreamOutputTypeScreen, self._take)

    def _take(self, sample):
        buffer = CoreMedia.CMSampleBufferGetImageBuffer(sample)
        if buffer is not None:                  # an unchanged screen sends empty updates
            self.frame = picture(buffer)
            self.first.set()


def grab(monitor):
    """Newest frame of the display with these bounds. The stream restarts when the display changes."""
    global _current
    if _current and (_current.monitor != monitor or _current.stream.error):
        release()
    if not _current:
        _current = _Watch(monitor)
    if not _current.first.wait(3):
        release()
        raise OSError("The screen is not sending a picture")
    return _current.frame


def release():
    """Stop recording, so macOS stops showing its recording sign."""
    global _current
    if _current:
        _current.stream.close()
        _current = None
