import collections
import io
import threading
import time
import wave
import winsound
from array import array

import sounddevice as sd

from .config import LIMIT


def beep(on):
    def tone():
        try:
            winsound.Beep(880 if on else 550, 80)
        except RuntimeError:
            winsound.MessageBeep()
    threading.Thread(target=tone, daemon=True).start()


def wav(data, rate):
    output = io.BytesIO()
    with wave.open(output, "wb") as file:
        file.setparams((1, 2, rate, 0, "NONE", ""))
        file.writeframes(data)
    return output.getvalue()


def clips(audio):
    """Split long mono PCM16 WAV at a quiet 60 ms window near each boundary."""
    if not audio.startswith(b"RIFF"):
        yield audio
        return
    with wave.open(io.BytesIO(audio)) as source:
        rate, total = source.getframerate(), source.getnframes()
        if total <= rate * 28:
            yield audio
            return
        data = source.readframes(total)
    pos = 0
    window = max(1, rate * 60 // 1000)
    while total - pos > rate * 28:
        def energy(frame):
            samples = array("h", data[2 * frame:2 * (frame + window)])
            return sum(s * s for s in samples)
        quiet = min(range(pos + 24 * rate, pos + 28 * rate - window, window), key=energy)
        end = quiet + window // 2
        yield wav(data[2 * pos:2 * end], rate)
        pos = end
    yield wav(data[2 * pos:], rate)


class Microphone:
    """The microphone, kept open while hands-free is on. It holds only the last few
    seconds, in memory, so a request said right after “Hey Planet” is not cut off."""

    def __init__(self, seconds=8):
        self.rate = int(sd.query_devices(kind="input")["default_samplerate"])
        self.seconds = seconds
        self.blocks = collections.deque()  # (time received, PCM16 block)
        self.taps = []                     # recorders receiving live audio
        self.lock = threading.Lock()
        self.stream = sd.RawInputStream(samplerate=self.rate, channels=1, dtype="int16", callback=self.capture)
        self.stream.start()

    def capture(self, data, frames=0, timing=None, status=None):
        block, now = bytes(data), time.monotonic()
        with self.lock:
            self.blocks.append((now, block))
            while self.blocks and now - self.blocks[0][0] > self.seconds:
                self.blocks.popleft()
            taps = list(self.taps)
        for tap in taps:
            tap(block)

    def attach(self, tap, since):
        """Start sending audio to tap, beginning with what was heard after since."""
        with self.lock:
            earlier = b"".join(block for at, block in self.blocks if at >= since)
            self.taps.append(tap)
        return earlier

    def detach(self, tap):
        with self.lock:
            if tap in self.taps:
                self.taps.remove(tap)

    def close(self):
        self.stream.close()


class Recorder:
    def __init__(self, microphone=None, since=None):
        self.data = bytearray()
        self.level = 0.0
        self.peak = 0  # loudest sample, logged to tell silence from speech
        self.microphone, self.since = microphone, since
        if microphone:
            self.rate, self.stream = microphone.rate, None  # share the hands-free microphone
        else:
            self.rate = int(sd.query_devices(kind="input")["default_samplerate"])
            self.stream = sd.RawInputStream(samplerate=self.rate, channels=1,
                                            dtype="int16", callback=self.capture)

    def feed(self, block):
        self.capture(block, 0, None, None)

    def capture(self, data, frames, timing, status):
        remaining = self.rate * LIMIT * 2 - len(self.data)
        if remaining > 0:
            block = bytes(data)[:remaining]
            self.data.extend(block)
            peak = max(map(abs, memoryview(block).cast("h")), default=0)
            self.peak = max(self.peak, peak)
            self.level = max(self.level * .65, min(1., (peak / 16000) ** .6))

    def start(self):
        if self.microphone:
            self.feed(self.microphone.attach(self.feed, self.since))
        else:
            self.stream.start()
        beep(True)

    def stop(self):
        if self.microphone:
            self.microphone.detach(self.feed)
        else:
            self.stream.close()
        beep(False)
        return wav(self.data, self.rate) if len(self.data) >= self.rate // 2 else None
