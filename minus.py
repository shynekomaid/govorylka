"""Take the singer out of a stereo recording.

The voice nearly always sits exactly in the middle, so whatever sounds the same in both
channels goes, except the bass and short hits (drums). As a program: 16-bit stereo at
16 kHz from stdin to mono on stdout, on the fly, about 80 ms late."""
import sys
import numpy as np

RATE, SIZE, HOP = 16000, 1024, 256
PAST = 12                                       # frames that tell a drum hit from a held note
WINDOW = np.sqrt(np.hanning(SIZE + 1)[:-1])
FREQ = np.fft.rfftfreq(SIZE, 1 / RATE)
VOICE = np.clip((FREQ - 130) / 60, 0, 1)        # below that: bass and kick, always kept
RANGE = (FREQ > 300) & (FREQ < 7000)
HIT = .5             # how much of the range must jump at once to count as a drum


class Minus:
    def __init__(self):
        self.wait = np.zeros((SIZE - HOP, 2))
        self.tail = np.zeros(SIZE)
        self.loud = np.zeros((PAST, len(FREQ)))

    def feed(self, x):
        """x: floats (n, 2) -> mono floats, a whole number of hops"""
        x = np.concatenate([self.wait, x])
        count = (len(x) - SIZE) // HOP + 1
        if count < 1:
            self.wait = x
            return np.zeros(0)
        self.wait = x[count * HOP:]
        frames = np.lib.stride_tricks.sliding_window_view(x, SIZE, axis=0)[::HOP][:count] * WINDOW
        left, right = np.fft.rfft(frames[:, 0]), np.fft.rfft(frames[:, 1])
        mid, side = (left + right) / 2, (left - right) / 2
        same = 2 * (left * right.conj()).real / (abs(left) ** 2 + abs(right) ** 2 + 1e-12)
        keep = np.clip((1 - same) / .25, 0, 1)
        # a hit is wide in pitch and short in time, a voice is the other way round
        loud = np.concatenate([self.loud, abs(mid)])
        self.loud = loud[-PAST:]
        held = np.median(np.lib.stride_tricks.sliding_window_view(loud, PAST + 1, axis=0), axis=-1)
        wide = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(abs(mid), ((0, 0), (15, 15)), "edge"), 31, axis=1), axis=-1)
        hit = np.clip(wide ** 2 / (wide ** 2 + (2 * held) ** 2 + 1e-12) * 1.6 - .6, 0, 1)
        # a drum fills the whole range at once, a consonant only a part of it
        hit *= np.clip(((hit * RANGE).sum(1, keepdims=True) / RANGE.sum() - HIT) / .15, 0, 1)
        keep = np.maximum(np.maximum(keep, hit), 1 - VOICE)
        parts = np.fft.irfft(mid * keep + side * (1 - keep), SIZE) * WINDOW / 2
        out = np.zeros(count * HOP + SIZE - HOP)
        out[:SIZE] += self.tail[:SIZE]
        for i, part in enumerate(parts):
            out[i * HOP:i * HOP + SIZE] += part
        self.tail = np.concatenate([out[count * HOP:], np.zeros(HOP)])
        return out[:count * HOP]


def whole(x):
    """The same for a whole recording, as long as it was."""
    m = Minus()
    x = np.concatenate([x, np.zeros((SIZE, 2))])
    y = np.concatenate([m.feed(x[i:i + RATE * 10]) for i in range(0, len(x), RATE * 10)])
    return y[SIZE - HOP:][:len(x) - SIZE]


if __name__ == "__main__":
    m, rest = Minus(), b""
    try:
        while data := sys.stdin.buffer.read1(1 << 16):
            data = rest + data
            cut = len(data) // 4 * 4
            data, rest = data[:cut], data[cut:]
            y = m.feed(np.frombuffer(data, np.int16).reshape(-1, 2) / 32768)
            sys.stdout.buffer.write((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes())
            sys.stdout.buffer.flush()
    except (BrokenPipeError, KeyboardInterrupt):
        sys.stderr.close()
