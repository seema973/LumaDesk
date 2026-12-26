"""Listens to what the computer is playing (not the microphone) and turns it into band levels."""
import sys
import threading
import time

import numpy as np

BANDS, RATE, BLOCK = 24, 48000, 1024


class Analyser:
    def __init__(self):
        self.buf = np.zeros(2048)
        self.window = np.hanning(2048)
        freqs = np.fft.rfftfreq(2048, 1 / RATE)
        edges = np.geomspace(40, 12000, BANDS + 1)
        self.slots = []
        for lo, hi in zip(edges, edges[1:]):
            idx = np.flatnonzero((freqs >= lo) & (freqs < hi))
            self.slots.append(idx if len(idx) else np.array([np.argmin(abs(freqs - (lo * hi) ** .5))]))
        self.tilt = np.linspace(1, 3.2, BANDS)
        self.peak = 1e-3
        self.levels, self.bass = np.zeros(BANDS), 0.0

    def feed(self, mono, sensitivity=50):
        self.buf = np.concatenate([self.buf, mono])[-2048:]
        mag = np.abs(np.fft.rfft(self.buf * self.window)) / 512
        raw = np.array([mag[i].max() for i in self.slots]) * self.tilt
        self.peak = max(raw.max(), self.peak * 0.997, 0.004)     # auto gain, with a floor so silence stays dark
        now = np.clip(raw / self.peak * (0.5 + sensitivity / 100), 0, 1) ** 1.3
        # Rise fast, fall gently: reads as rhythm without strobing.
        self.levels = np.maximum(now * 0.7 + self.levels * 0.3, self.levels * 0.88)
        self.bass = max(float(now[:6].max()) * 0.7 + self.bass * 0.3, self.bass * 0.86)


class Audio(threading.Thread):
    def __init__(self, demo=False):
        super().__init__(daemon=True, name="audio")
        self.demo, self.sensitivity, self.error = demo, 50, None
        self.an, self.waves = Analyser(), np.zeros(40)
        self.wanted = threading.Event()

    def _step(self, mono):
        self.an.feed(mono, self.sensitivity)
        self.waves = np.concatenate([[self.an.bass], self.waves[:-1]])

    def run(self):
        while True:
            self.wanted.wait()
            try:
                self._demo() if self.demo else self._listen()
            except Exception as e:  # device unplugged or none present
                self.error = str(e) if isinstance(e, PermissionError) else f"Can't hear this computer's sound: {e}"
                time.sleep(2)

    def _demo(self):
        t = time.perf_counter() + np.arange(BLOCK) / RATE
        beat = np.exp(-(t * 2 % 1) * 6)
        mono = .5 * beat * np.sin(2 * np.pi * 60 * t)
        for f, r in ((220, .5), (440, .8), (880, 1.3), (1760, .7), (3500, 1.9), (7000, 2.6)):
            mono = mono + .14 * (0.5 + 0.5 * np.sin(2 * np.pi * r * t)) * np.sin(2 * np.pi * f * t)
        self._step(mono)
        time.sleep(BLOCK / RATE)

    def _listen(self):
        if sys.platform == "darwin":
            from .audio_mac import listen
            return listen(self)
        import soundcard as sc
        speaker = sc.default_speaker()
        mic = sc.get_microphone(id=str(speaker.id), include_loopback=True)
        with mic.recorder(samplerate=RATE, blocksize=BLOCK) as rec:
            self.error, checked = None, time.monotonic()
            while self.wanted.is_set():
                self._step(rec.record(numframes=BLOCK).mean(1))
                if time.monotonic() - checked > 3:  # follow the user to new headphones or speakers
                    checked = time.monotonic()
                    if sc.default_speaker().id != speaker.id:
                        return
