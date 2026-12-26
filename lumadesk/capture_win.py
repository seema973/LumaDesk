"""Screen sampling through Windows GDI. Frames are shrunk straight away and never stored."""
import ctypes
from ctypes import wintypes as w

import numpy as np

W, H = 160, 90
user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
for fn, res, args in (
    (user32.GetDC, w.HDC, [w.HWND]), (user32.ReleaseDC, ctypes.c_int, [w.HWND, w.HDC]),
    (gdi32.CreateCompatibleDC, w.HDC, [w.HDC]), (gdi32.DeleteDC, w.BOOL, [w.HDC]),
    (gdi32.CreateCompatibleBitmap, w.HBITMAP, [w.HDC, ctypes.c_int, ctypes.c_int]),
    (gdi32.SelectObject, w.HGDIOBJ, [w.HDC, w.HGDIOBJ]), (gdi32.DeleteObject, w.BOOL, [w.HGDIOBJ]),
    (gdi32.SetStretchBltMode, ctypes.c_int, [w.HDC, ctypes.c_int]),
    (gdi32.StretchBlt, w.BOOL, [w.HDC] + [ctypes.c_int] * 4 + [w.HDC] + [ctypes.c_int] * 4 + [w.DWORD]),
    (gdi32.GetDIBits, ctypes.c_int, [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]),
):
    fn.restype, fn.argtypes = res, args
MONITORENUM = ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
user32.EnumDisplayMonitors.argtypes = [w.HDC, ctypes.c_void_p, MONITORENUM, w.LPARAM]


def monitors():
    found = []

    def add(_m, _dc, r, _p):
        r = r.contents
        found.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True
    user32.EnumDisplayMonitors(None, None, MONITORENUM(add), 0)
    return sorted(found, key=lambda m: (m[:2] != (0, 0), m))  # main display first


def names():
    return None         # Windows only knows "DISPLAY1", so positions are clearer


class _Header(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("width", w.LONG), ("height", w.LONG), ("planes", w.WORD), ("bits", w.WORD),
                ("compression", w.DWORD), ("image", w.DWORD), ("xppm", w.LONG), ("yppm", w.LONG),
                ("used", w.DWORD), ("important", w.DWORD), ("mask", w.DWORD * 3)]


def grab(monitor):
    x, y, mw, mh = monitor
    screen = user32.GetDC(None)
    mem = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, W, H)
    old = gdi32.SelectObject(mem, bmp)
    try:
        gdi32.SetStretchBltMode(mem, 4)  # HALFTONE averages pixels
        if not gdi32.StretchBlt(mem, 0, 0, W, H, screen, x, y, mw, mh, 0x00CC0020):
            raise OSError("Windows refused the screen capture")
        gdi32.SelectObject(mem, old)
        head = _Header(size=40, width=W, height=-H, planes=1, bits=32)
        buf = np.empty((H, W, 4), np.uint8)
        gdi32.GetDIBits(mem, bmp, 0, H, buf.ctypes.data, ctypes.byref(head), 0)
        return buf[:, :, 2::-1].astype(np.float32) / 255
    finally:
        gdi32.DeleteDC(mem)
        gdi32.DeleteObject(bmp)
        user32.ReleaseDC(None, screen)


def release():
    """Nothing is held between frames."""
