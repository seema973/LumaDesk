"""One ScreenCaptureKit stream. macOS gives both the picture and the system sound through this, under one permission."""
import threading

import objc
import Quartz
import ScreenCaptureKit as SC
from Foundation import NSObject
from libdispatch import DISPATCH_QUEUE_SERIAL, dispatch_queue_create

NEEDS_PERMISSION = ("macOS is not letting LumaDesk see the screen. Turn on LumaDesk in System Settings, Privacy & Security, "
                    "Screen & System Audio Recording, then quit and reopen LumaDesk.")
_asked = threading.Event()


def check_permission():
    if Quartz.CGPreflightScreenCaptureAccess():
        return
    if not _asked.is_set():             # macOS shows its own question, once
        _asked.set()
        Quartz.CGRequestScreenCaptureAccess()
    raise PermissionError(NEEDS_PERMISSION)


def _wait(begin, seconds=8):
    """Run a call that answers through a (result, error) handler and wait for it."""
    done, box = threading.Event(), []

    def answer(*args):
        box.extend(args)
        done.set()
    begin(answer)
    if not done.wait(seconds):
        raise OSError("macOS did not answer in time")
    if box[-1] is not None:
        raise OSError(str(box[-1].localizedDescription()))
    return box[0]


class _Output(NSObject, protocols=[objc.protocolNamed("SCStreamOutput"), objc.protocolNamed("SCStreamDelegate")]):
    owner = None

    def stream_didOutputSampleBuffer_ofType_(self, _stream, sample, kind):
        owner = self.owner
        if owner and kind == owner.kind:
            try:
                owner.handler(sample)
            except Exception as e:
                owner.error = str(e) or "Unreadable frame"

    def stream_didStopWithError_(self, _stream, error):
        if self.owner:
            self.owner.error = str(error.localizedDescription()) if error else "Capture stopped"


class Stream:
    """Starts at once. handler(sample) runs on its own queue; error is set if macOS stops the stream."""

    def __init__(self, display, config, kind, handler):
        check_permission()
        self.kind, self.handler, self.error = kind, handler, None
        content = _wait(lambda h: SC.SCShareableContent.getShareableContentWithCompletionHandler_(h))
        found = [d for d in content.displays() if d.displayID() == display] or list(content.displays())
        if not found:
            raise OSError("No display is awake")
        area = SC.SCContentFilter.alloc().initWithDisplay_excludingWindows_(found[0], [])
        self.output = _Output.alloc().init()
        self.output.owner = self
        self.stream = SC.SCStream.alloc().initWithFilter_configuration_delegate_(area, config, self.output)
        self.queue = dispatch_queue_create(b"lumadesk.capture", DISPATCH_QUEUE_SERIAL)
        for wanted in {SC.SCStreamOutputTypeScreen, kind}:
            ok, error = self.stream.addStreamOutput_type_sampleHandlerQueue_error_(self.output, wanted, self.queue, None)
            if not ok:
                raise OSError(str(error.localizedDescription()))
        _wait(lambda h: self.stream.startCaptureWithCompletionHandler_(h))

    def close(self):
        self.output.owner = None
        self.stream.stopCaptureWithCompletionHandler_(lambda _error: None)
