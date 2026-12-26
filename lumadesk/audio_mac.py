"""System sound on macOS, taken from ScreenCaptureKit. The microphone is not involved."""
import queue

import CoreMedia
import numpy as np
import Quartz
import ScreenCaptureKit as SC

from .mac_stream import Stream


def samples(sample):
    """One block of mono float samples."""
    block = CoreMedia.CMSampleBufferGetDataBuffer(sample)
    if block is None:
        return np.zeros(0)
    size = CoreMedia.CMBlockBufferGetDataLength(block)
    status, data = CoreMedia.CMBlockBufferCopyDataBytes(block, 0, size, None)
    if status:
        raise OSError(f"unreadable sound ({status})")
    return np.frombuffer(data, np.float32).astype(float)


def listen(audio):
    from .audio import BLOCK, RATE
    c = SC.SCStreamConfiguration.alloc().init()
    c.setCapturesAudio_(True)
    c.setSampleRate_(RATE)
    c.setChannelCount_(1)
    c.setWidth_(2)                              # a picture always comes along; keep it tiny and rare
    c.setHeight_(2)
    c.setMinimumFrameInterval_(CoreMedia.CMTimeMake(1, 1))
    blocks = queue.Queue(8)

    def take(sample):
        try:
            blocks.put_nowait(samples(sample))
        except queue.Full:                      # late sound is worse than missing sound
            pass
    stream = Stream(Quartz.CGMainDisplayID(), c, SC.SCStreamOutputTypeAudio, take)
    try:
        audio.error = None
        while audio.wanted.is_set():
            if stream.error:
                raise OSError(stream.error)
            try:
                mono = blocks.get(timeout=0.25)
            except queue.Empty:
                mono = np.zeros(BLOCK)
            if len(mono):
                audio._step(mono)
    finally:
        stream.close()
