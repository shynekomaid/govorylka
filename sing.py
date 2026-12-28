"""Singing: the text is spoken by Piper, then each syllable is put on a note.

Piper tells how long every letter lasts, so vowels can be stretched over the notes while
consonants keep their speed and land just before the beat. The voice is rebuilt from its own
formants (LPC) with a new pitch; hissing consonants are copied from the original as they are.
"""
import re
import numpy as np
import onnxruntime

SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_VERSE = """E5:6 E5:2 E5:2 D5:2 E5:2 F5:2 G5:6 F5:2 E5:4 D5:4 C5:4 E5:4 B4:4 E5:4 A4:2 G#4:2 A4:2 B4:2 C5:4 D5:4
 E5:6 E5:2 E5:2 D5:2 E5:2 F5:2 G5:6 F5:2 E5:4 D5:4 C5:4 A4:4 E5:6 G#4:2 A4:8 A4:4 r:4
 B4:6 B4:2 E5:2 D5:2 C5:2 B4:2 A4:2 B4:2 C5:2 A4:2 B4:4 B4:4 C5:6 C5:2 D5:4 D5:4 E5:8 E5:4 r:4
 B4:6 B4:2 E5:2 D5:2 C5:2 B4:2 A4:2 B4:2 C5:2 A4:2 B4:4 B4:4 C5:4 E5:4 B4:4 E5:4 A4:6 B4:2 C5:2 D5:2 E5:2 F5:2 """
_CHORUS = """G5:6 F#5:2 G5:4 E5:4 D5:4 D5:4 G5:2 F5:2 E5:2 D5:2 C5:4 C5:4 D5:4 D5:4 E5:6 D5:2 C5:2 D5:2 E5:2 F5:2
 G5:6 F#5:2 G5:4 E5:4 D5:4 D5:4 G5:2 F5:2 E5:2 D5:2 C5:4 A4:4 E5:6 G#4:2 A4:8 A4:4 r:4 """
TUNES = {       # quarter notes per minute, notes with lengths in sixteenths
    "anthem": (80, _VERSE + _CHORUS),
    "shchedryk": (120, "Bb4:4 A4:2 Bb4:2 G4:4 " * 4 + "D5:4 C5:2 D5:2 Bb4:4 " * 4),
    "korobeiniki": (110, """E5:4 B4:2 C5:2 D5:4 C5:2 B4:2 A4:4 A4:2 C5:2 E5:4 D5:2 C5:2 B4:6 C5:2 D5:4 E5:4 C5:4 A4:4 A4:4 r:4
        r:2 D5:4 F5:2 A5:4 G5:2 F5:2 E5:6 C5:2 E5:4 D5:2 C5:2 B4:4 B4:2 C5:2 D5:4 E5:4 C5:4 A4:4 A4:4 r:4"""),
    "funeral": (66, "Bb4:4 Bb4:3 Bb4:1 Bb4:8 Db5:3 C5:1 C5:3 Bb4:1 Bb4:3 A4:1 Bb4:8"),
    "joy": (120, """E5:4 E5:4 F5:4 G5:4 G5:4 F5:4 E5:4 D5:4 C5:4 C5:4 D5:4 E5:4 E5:6 D5:2 D5:8
        E5:4 E5:4 F5:4 G5:4 G5:4 F5:4 E5:4 D5:4 C5:4 C5:4 D5:4 E5:4 D5:6 C5:2 C5:8"""),
}
VOWELS = set("аеєиіїоуюя")
HISS = set("пткфсшщчцх")
HOP, WIN, FFT, ORDER = 0.005, 0.03, 1024, 22


def open_with_timing(model):
    """The voice hides its letter timing inside. Protobuf messages merge when concatenated,
    so a few extra bytes make that inner value an output without the onnx package."""
    name = b"/Ceil_output_0"
    info = b"\x0a" + bytes([len(name)]) + name
    output = b"\x62" + bytes([len(info)]) + info
    return onnxruntime.InferenceSession(model.read_bytes() + b"\x3a" + bytes([len(output)]) + output,
                                        providers=["CPUExecutionProvider"])


def melody(name, speed, octave):
    bpm, text = TUNES[name]
    unit = 60 / bpm / 4 / speed
    out = []
    for token in text.split():
        pitch, length = token.split(":")
        hz = 0
        if pitch != "r":
            m = re.fullmatch(r"([A-G])([#b]?)(\d)", pitch)
            n = SEMI[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]] + 12 * (int(m[3]) + 1 + octave)
            hz = 440 * 2 ** ((n - 69) / 12)
        out.append((hz, float(length) * unit))
    return out


def letters(chunks):
    """Piper chunks -> samples and [(letter, start, end)] in samples."""
    audio, marks, at = [], [], 0
    for c in chunks:
        if c.phoneme_alignments is None:
            raise RuntimeError("Цей голос не віддає таймінг, співати не вийде")
        pos = at
        for a in c.phoneme_alignments:
            marks.append((a.phoneme, pos, pos + a.num_samples))
            pos += a.num_samples
        audio.append(c.audio_float_array)
        at += len(audio[-1])
    return np.concatenate(audio).astype(float), marks


def plan(marks, notes, rate):
    """Time map (output seconds -> source seconds) and the notes [(start, end, hz)]."""
    sung = [i for i, (p, _, _) in enumerate(marks) if p in VOWELS]
    if not sung:
        raise RuntimeError("Нема жодної голосної. Це не пісня, це напад кашлю")
    first = marks[sung[0]][1] / rate
    t, k, starts = first + .05, 0, []
    score = []
    for _ in sung:
        while not notes[k % len(notes)][0]:         # rests are sung as silence
            t += notes[k % len(notes)][1]; k += 1
        hz, length = notes[k % len(notes)]; k += 1
        score.append([t, t + length, hz]); t += length
    score[-1][1] = max(score[-1][1], score[-1][0] + 1.2)        # hold the last note
    out, src = [score[0][0] - first], [0.0]
    for j, i in enumerate(sung):
        a, b = marks[i][1] / rate, marks[i][2] / rate
        out.append(score[j][0]); src.append(a)
        if j + 1 < len(sung):
            gap = marks[sung[j + 1]][1] / rate - b              # consonants before the next vowel
            room = score[j + 1][0] - score[j][0]
            end = score[j + 1][0] - min(gap, .5 * room, .35)
        else:
            end = score[j][1]
        out.append(max(end, out[-1] + .02)); src.append(max(b, a + .01))
    tail = marks[-1][2] / rate - src[-1]
    out.append(out[-1] + tail + .01); src.append(src[-1] + tail)
    return np.array(out), np.array(src), score


def formants(x, rate):
    """LPC spectrum (complex, minimum phase) for each 5 ms frame."""
    hop, win = int(HOP * rate), int(WIN * rate)
    pre = np.append(x[0], x[1:] - .9 * x[:-1])
    pad = np.pad(pre, (win // 2, win))
    frames = np.lib.stride_tricks.sliding_window_view(pad, win)[::hop][:len(x) // hop + 1] * np.hanning(win)
    spec = np.abs(np.fft.rfft(frames, 2 * FFT)) ** 2
    r = np.fft.irfft(spec)[:, :ORDER + 1]
    lag = np.exp(-.5 * (2 * np.pi * 45 * np.arange(ORDER + 1) / rate) ** 2)     # do not follow single harmonics
    r = r * lag
    r[:, 0] = r[:, 0] * 1.0001 + 1e-9
    a = np.zeros_like(r); a[:, 0] = 1
    err = r[:, 0].copy()
    for m in range(1, ORDER + 1):                               # Levinson-Durbin, all frames at once
        k = -np.einsum("ij,ij->i", a[:, :m], r[:, m:0:-1]) / err
        a[:, 1:m + 1] += k[:, None] * a[:, m - 1::-1][:, :m]
        err *= 1 - k ** 2
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(FFT))
    return np.sqrt(np.maximum(err, 0) / win)[:, None] / np.fft.rfft(a, FFT) / (1 - .9 * z)


def sing(chunks, tune, speed, octave, rate):
    """-> 16-bit mono sound at the same rate, [(start, end, hz)]"""
    x, marks = letters(chunks)
    out, src, score = plan(marks, melody(tune, speed, octave), rate)
    n = int((out[-1] + .1) * rate)
    times = np.arange(n) / rate
    where = np.interp(times, out, src)                          # source time for each output sample

    # pitch: the notes with a short glide between them and vibrato on long ones
    hz = np.full(n, score[0][2], float)
    for a, b, f in score:
        hz[int(max(0, a - .03) * rate):] = f
    glide = int(.045 * rate)
    log = np.convolve(np.pad(np.log2(hz), (glide // 2, glide - glide // 2 - 1), "edge"), np.hanning(glide + 2)[1:-1], "valid")
    log *= 1 / np.hanning(glide + 2)[1:-1].sum()
    for a, b, f in score:
        if b - a > .4:
            i, j = int((a + .2) * rate), min(n, int(b * rate))
            t = np.arange(j - i) / rate
            log[i:j] += .022 * np.minimum(1, t / .25) * np.sin(2 * np.pi * 5.4 * t)
    hz = 2 ** log

    hiss = np.zeros(len(x) + 1)
    for p, a, b in marks:
        if p in HISS:
            hiss[a:b] = 1
        elif p not in VOWELS and not p.isalpha():
            hiss[a:b] = 1                                       # pauses: whatever the original has there
    soft = np.hanning(int(.012 * rate)); hiss = np.convolve(hiss, soft / soft.sum(), "same")
    dry = np.interp(where * rate, np.arange(len(hiss)), hiss)

    # voiced part: one formant ringing per pitch period
    spec = formants(x, rate)
    phase = np.cumsum(hz) / rate
    pulse = np.searchsorted(phase, np.arange(1, int(phase[-1])))
    before = phase[pulse - 1]; frac = (np.ceil(before + 1e-9) - before) / (phase[pulse] - before)
    exact = pulse - 1 + np.clip(frac, 0, 1)
    y = np.zeros(n + 2 * FFT)
    freqs = np.fft.rfftfreq(FFT)
    fade = np.ones(FFT); fade[FFT // 2:] = np.hanning(FFT)[FFT // 2:]
    for i in range(0, len(exact), 2048):
        e = exact[i:i + 2048]; at = e.astype(int)
        f = np.clip(where[np.minimum(at, n - 1)] / HOP, 0, len(spec) - 1.001)
        lo = f.astype(int); w = (f - lo)[:, None]
        s = spec[lo] * (1 - w) + spec[lo + 1] * w
        s = s * np.exp(-2j * np.pi * freqs * (e - at)[:, None]) * np.sqrt(rate / hz[np.minimum(at, n - 1)])[:, None]
        for start, ring in zip(at, np.fft.irfft(s, FFT) * fade):
            y[start:start + FFT] += ring
    y = y[:n]

    # hissing part: grains of the original
    g = int(.02 * rate) // 2 * 2; h = g // 2
    grain = np.zeros(n + g); win = np.hanning(g + 1)[:g]
    padded = np.pad(x, (g, g))
    for start in range(0, n - 1, h):
        if dry[start] > .001 or dry[min(n - 1, start + g)] > .001:
            c = int(where[min(n - 1, start + h)] * rate) + g - h
            grain[start:start + g] += padded[c:c + g] * win
    mix = y * (1 - dry) + grain[:n] * dry
    mix -= mix.mean()
    return (mix / (np.abs(mix).max() + 1e-9) * 30000).astype(np.int16), score
