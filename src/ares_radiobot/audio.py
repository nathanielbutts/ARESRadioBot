"""Input adapters and sample-based FM activity segmentation."""
import os
import struct
import subprocess
from collections import deque
from dataclasses import dataclass, field
from selectors import DefaultSelector, EVENT_READ
from time import monotonic

RATE = 16_000
SAMPLE_BYTES = 2
BLOCK_FRAMES = RATE // 50
BLOCK_BYTES = BLOCK_FRAMES * SAMPLE_BYTES


class CaptureError(Exception):
    """The current capture stream cannot continue."""


def check_wav(source):
    if (source.getnchannels(), source.getsampwidth(), source.getframerate(),
            source.getcomptype()) != (1, SAMPLE_BYTES, RATE, "NONE"):
        raise CaptureError("Replay requires mono 16 kHz PCM16 WAV audio")


def replay(source):
    remaining = source.getnframes()
    while remaining:
        frames = min(remaining, BLOCK_FRAMES)
        block = source.readframes(frames)
        if len(block) != frames * SAMPLE_BYTES:
            raise CaptureError("Truncated WAV data")
        remaining -= frames
        yield block


def capture(device, stopping):
    command = [
        "arecord", "--quiet", "--fatal-errors", "--device", device,
        "--file-type", "raw", "--format", "S16_LE", "--channels", "1",
        "--rate", str(RATE), "--period-time", "20000", "--buffer-time", "200000",
    ]
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    except OSError as error:
        raise CaptureError(str(error)) from error
    try:
        with DefaultSelector() as selector:
            selector.register(process.stdout, EVENT_READ)
            pending = bytearray()
            last_data = monotonic()
            while not stopping():
                if not selector.select(timeout=0.25):
                    if monotonic() - last_data >= 3:
                        raise CaptureError("No samples from ALSA for 3 seconds")
                    continue
                chunk = os.read(process.stdout.fileno(), BLOCK_BYTES - len(pending))
                if not chunk:
                    if stopping():
                        break
                    raise CaptureError("ALSA capture stream closed")
                last_data = monotonic()
                pending.extend(chunk)
                if len(pending) == BLOCK_BYTES:
                    yield bytes(pending)
                    pending.clear()
            if pending:
                samples = len(pending) // SAMPLE_BYTES
                if samples:
                    yield bytes(pending[:samples * SAMPLE_BYTES])
    except OSError as error:
        raise CaptureError(str(error)) from error
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


@dataclass
class Segment:
    start_frame: int
    end_frame: int
    pcm: bytes = field(repr=False)
    ended_by: str


class Segmenter:
    def __init__(self, settings):
        self.pre_roll = deque(maxlen=settings.pre_roll_ms // 20)
        self.hang_frames = settings.hang_ms * RATE // 1000
        self.max_frames = settings.max_segment_seconds * RATE
        self.min_power = settings.squelch_rms ** 2
        self.max_crossing_ratio = settings.max_zero_crossing_ratio
        self.frame = 0
        self.start = None
        self.last_active = 0
        self.audio = bytearray()

    def is_active(self, block):
        samples = [value for (value,) in struct.iter_unpack("<h", block)]
        if sum(value * value for value in samples) < self.min_power * len(samples):
            return False
        # Ignore padding silence so a short noise tail keeps its own crossing rate.
        signs = [value < 0 for value in samples if value != 0]
        crossings = sum(left != right for left, right in zip(signs, signs[1:]))
        return crossings <= self.max_crossing_ratio * max(1, len(signs) - 1)

    def feed(self, block):
        frames = len(block) // SAMPLE_BYTES
        active = self.is_active(block)
        if self.start is None:
            if not active:
                self.pre_roll.append(block)
                self.frame += frames
                return None
            self.audio.extend(b"".join(self.pre_roll))
            self.start = self.frame - len(self.audio) // SAMPLE_BYTES
            self.pre_roll.clear()

        self.audio.extend(block)
        self.frame += frames
        if active:
            self.last_active = self.frame
        if not active and self.frame - self.last_active >= self.hang_frames:
            return self.finish("hang")
        if self.frame - self.start == self.max_frames:
            segment = self.finish("limit")
            self.start = self.frame
            return segment
        return None

    def finish(self, reason):
        segment = None
        if self.audio:
            segment = Segment(self.start, self.frame, bytes(self.audio), reason)
        self.audio.clear()
        self.pre_roll.clear()
        self.start = None
        return segment
