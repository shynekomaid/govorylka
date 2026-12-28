"""Pictures as sound: SSTV, the way pictures were radioed from space. Mode Robot 36:
320x240 in colour, 36 seconds, one pure tone whose pitch is the brightness, so a beeper is enough.
A phone decodes it with any SSTV app that knows Robot 36."""
import numpy as np

W, H, RATE = 320, 240, 16000


def tones(rgb):
    """240x320x3 bytes -> frequencies, durations"""
    r, g, b = np.moveaxis(rgb.astype(float), 2, 0)
    y = 16 + (65.738 * r + 129.057 * g + 25.064 * b) / 256
    ry = 128 + (112.439 * r - 94.154 * g - 18.285 * b) / 256
    by = 128 + (-37.945 * r - 74.494 * g + 112.439 * b) / 256
    hz = lambda v: 1500 + np.clip(v, 0, 255) * 800 / 255
    f, d = [], []

    def tone(freq, ms):
        f.append(np.atleast_1d(freq)); d.append(np.full(len(f[-1]), ms / len(f[-1])))
    code = 8                                                        # Robot 36
    bits = [code >> i & 1 for i in range(7)]
    for freq, ms in [(1900, 300), (1200, 10), (1900, 300), (1200, 30)]:
        tone(freq, ms)
    for bit in bits + [sum(bits) % 2]:
        tone(1100 if bit else 1300, 30)
    tone(1200, 30)
    for i in range(H):
        pair = slice(i & ~1, (i & ~1) + 2)                          # colour is shared by two lines
        tone(1200, 9); tone(1500, 3); tone(hz(y[i]), 88)
        tone(2300 if i % 2 else 1500, 4.5); tone(1900, 1.5)
        c = (by if i % 2 else ry)[pair].mean(0).reshape(-1, 2).mean(1)
        tone(hz(c), 44)
    tone(1900, 100)
    return np.concatenate(f), np.concatenate(d) / 1000


def encode(rgb_bytes):
    """RGB bytes of a 320x240 picture -> 16-bit mono sound at RATE"""
    if len(rgb_bytes) != W * H * 3:
        raise RuntimeError("Картинка не того розміру")
    f, d = tones(np.frombuffer(rgb_bytes, np.uint8).reshape(H, W, 3))
    ends = np.cumsum(d)
    cycles = np.concatenate([[0], np.cumsum(f * d)])                # exact phase, so the tone never jumps
    t = np.arange(int(ends[-1] * RATE)) / RATE
    phase = np.interp(t, np.concatenate([[0], ends]), cycles)
    y = np.sin(2 * np.pi * phase)
    edge = np.minimum(1, np.minimum(t, t[-1] - t) / .01)
    return (y * edge * 20000).astype(np.int16)
