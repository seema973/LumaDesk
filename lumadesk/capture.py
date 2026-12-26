"""Samples the chosen monitor. Each system has its own way of reading the screen."""
import sys
import threading
import time

import numpy as np

if sys.platform == "darwin":
    from .capture_mac import H, W, grab, monitors, names, release
else:
    from .capture_win import H, W, grab, monitors, names, release


def labels():
    """Names people can match to their desk, such as 'Left of main (1920 x 1080)'."""
    found, out, known = monitors(), [], names()
    if known:
        return [f"{name} ({mw} × {mh})" for name, (_, _, mw, mh) in zip(known, found)]
    for i, (x, y, mw, mh) in enumerate(found):
        main = found[0]
        if i == 0:
            side = "Main display"
        elif x + mw <= main[0]:
            side = "Left of main"
        elif x >= main[0] + main[2]:
            side = "Right of main"
        else:
            side = "Above main" if y < main[1] else "Below main"
        out.append(f"{side} ({mw} × {mh})")
    return out


def demo_picture(t):
    """A sunset over the sea, for demo mode and screenshots."""
    y, x = np.mgrid[0:H, 0:W] / np.array([H, W])[:, None, None]
    sky = np.stack([np.interp(y, [0, .3, .52, .62], c) for c in
                    ([.13, .55, .98, 1.0], [.10, .18, .42, .72], [.38, .46, .30, .34])], -1)
    sun = np.exp(-(((x - .68 - .03 * np.sin(t * .2)) * 1.78) ** 2 + (y - .5) ** 2) * 38)[..., None]
    sky = np.clip(sky + sun * [.6, .5, .3], 0, 1)
    glint = np.exp(-((x - .68) * 6) ** 2) * (0.5 + 0.5 * np.sin(y * 160 + t * 2.4 + 5 * np.sin(x * 14)))
    sea = np.stack([.03 + .75 * glint, .20 + .32 * glint + .1 * (y - .6), .36 + .1 * glint], -1)
    return np.where((y > .6)[..., None], sea, sky).astype(np.float32)


def black_bars(img, threshold=0.03):
    """Width of matching black bars as (x, y) pixels, at most a quarter of the picture each."""
    def bar(profile):
        lit = np.flatnonzero(profile > threshold)
        if not len(lit):
            return 0
        a, b = int(lit[0]), len(profile) - 1 - int(lit[-1])
        return min(a, b) if abs(a - b) <= 2 and min(a, b) <= len(profile) // 4 else 0
    peak = img.max(2)
    return bar(np.percentile(peak, 98, axis=0)), bar(np.percentile(peak, 98, axis=1))


def average(img, rects):
    """Mean colour of each rectangle, using a summed-area table."""
    s = np.zeros((img.shape[0] + 1, img.shape[1] + 1, 3))
    s[1:, 1:] = img.cumsum(0, dtype=float).cumsum(1)
    x0, y0, x1, y1 = np.asarray(rects).T
    return (s[y1, x1] - s[y0, x1] - s[y1, x0] + s[y0, x0]) / ((x1 - x0) * (y1 - y0))[:, None]


class Screen(threading.Thread):
    """Samples the chosen monitor only while screen mode needs it."""

    def __init__(self, demo=False):
        super().__init__(daemon=True, name="capture")
        self.demo, self.monitor, self.frame, self.error = demo, 0, None, None
        self.wanted = threading.Event()

    def run(self):
        while True:
            if not self.wanted.is_set():
                if not self.demo:
                    release()
                self.wanted.wait()
            begun = time.perf_counter()
            try:
                if self.demo:
                    self.frame = demo_picture(begun)
                else:
                    all_ = monitors()
                    self.frame = grab(all_[min(self.monitor, len(all_) - 1)])
                self.error = None
            except Exception as e:  # locked desktop, display change: keep trying
                self.error = str(e) or "Screen capture is unavailable"
                time.sleep(1)
            time.sleep(max(0.004, 0.036 - (time.perf_counter() - begun)))
