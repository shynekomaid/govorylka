"""The sound chip of the NES (Dendy), played through the beeper.

Four voices as in the console (NTSC): two pulses with 4 widths and 16 steps of loudness, a 32-step triangle,
a noise from a 15-bit shift register, all through its uneven mixer and moved 60 times a second,
so the usual tricks are here too: chords as fast arpeggios, late vibrato, echo on the second pulse,
a changing width, drums made of noise and a falling triangle.
Everything else (speech, recordings, radio) goes through the fifth voice, 1-bit samples at 33 kHz.
As a program: 16-bit mono at 16 kHz from stdin to stdout, on the fly."""
import os, subprocess, sys
import numpy as np
import cartridge, music

RATE, CPU, FPS, OVER = 16000, 1789773, 60, 6
FINE = RATE * OVER                              # 96 kHz: exactly 1600 in a frame
STEP = FINE // FPS
DUTY = np.array([[0, 1, 0, 0, 0, 0, 0, 0], [0, 1, 1, 0, 0, 0, 0, 0], [0, 1, 1, 1, 1, 0, 0, 0], [1, 0, 0, 1, 1, 1, 1, 1]])
TRIANGLE = np.r_[15:-1:-1, 0:16]
NOISE = np.array([4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068])
SAMPLE_RATE = CPU / 54
ATTACK = np.array([15, 14, 13, 12, 11, 11, 10, 10, 10, 9, 9, 9, 9, 8])
# how each drum goes, frame by frame: noise periods, noise loudness, triangle notes
DRUM = {"K": ([12, 14, 14], [12, 8, 3], [64, 52, 43, 38]), "S": ([6, 7, 7, 8, 8, 9, 9], [13, 11, 9, 6, 4, 2, 1], [62, 55]),
        "H": ([2, 2], [5, 2], [])}


def shift_register(tap):
    x, seen = 1, []
    while True:
        seen.append(1 - (x & 1))
        x = x >> 1 | ((x ^ x >> tap) & 1) << 14
        if x == 1 or len(seen) > 40000:
            return np.array(seen)


HISS = shift_register(1)
_t = np.arange(-95, 96)
FILTER = np.sinc(_t * 2 * 7600 / FINE) * np.blackman(len(_t))
FILTER /= FILTER.sum()


def tuned(notes, steps):
    """The nearest pitch that the 11-bit timer can give: high notes are a little false, as they were"""
    timer = np.clip(np.round(CPU / (steps * music.hertz(notes)) - 1), 8, 2047)
    return CPU / (steps * (timer + 1))


class Chip:
    """What each voice does, frame by frame."""
    def __init__(self, frames):
        self.pulse = [{"note": np.full(frames, 60.), "loud": np.zeros(frames, int), "duty": np.ones(frames, int)} for _ in range(2)]
        self.low = {"note": np.full(frames, 48.), "on": np.zeros(frames, bool)}
        self.noise = {"period": np.zeros(frames, int), "loud": np.zeros(frames, int)}
        self.frames = frames

    def play(self):
        """The whole tune -> 16-bit mono at RATE"""
        y = Synth().render(self)
        top = np.abs(y).max()
        return (y / (top if top > 1e-4 else 1) * 29000).astype(np.int16)       # all voices may be silent


class Synth:
    """The waves themselves. Remembers where they stopped, so it can go on in pieces of 3 frames (50 ms)."""
    def __init__(self):
        self.phase, self.tail, self.past = np.zeros(4), None, None

    def render(self, chip):
        """-> floats at RATE, about -1..1; the number of frames is rounded up to three"""
        inside = np.arange(1, STEP + 1) / FINE
        pitch = [tuned(p["note"], 16) for p in chip.pulse] + [tuned(chip.low["note"], 32) * chip.low["on"], CPU / NOISE[chip.noise["period"]]]
        start = []
        for k, hz in enumerate(pitch):                              # where each frame starts, so that the wave never jumps
            ends = self.phase[k] + np.cumsum(hz * STEP / FINE)
            start.append(np.concatenate([[self.phase[k]], ends[:-1]]))
            self.phase[k] = ends[-1] % len(HISS)
        out = []
        for a in range(0, chip.frames, 600):
            part = slice(a, a + 600)
            phase = [(s[part, None] + hz[part, None] * inside) for s, hz in zip(start, pitch)]
            both = sum(DUTY[p["duty"][part, None], (ph * 8).astype(np.int64) % 8] * p["loud"][part, None] for p, ph in zip(chip.pulse, phase))
            low = TRIANGLE[(phase[2] * 32).astype(np.int64) % 32]
            hiss = HISS[phase[3].astype(np.int64) % len(HISS)] * chip.noise["loud"][part, None]
            y = (95.88 / (8128 / np.maximum(both, 1e-9) + 100) + 159.79 / (1 / np.maximum(low / 8227 + hiss / 12241, 1e-12) + 100)).ravel()
            if self.tail is None:
                self.tail = np.full(len(FILTER) - 1, y[0])
            y = np.concatenate([self.tail, y])
            self.tail = y[-(len(FILTER) - 1):]
            out.append(np.convolve(y, FILTER, "valid")[::OVER])
        y = np.concatenate(out)
        if self.past is None:
            self.past = np.full(799, y[0])
        wide = np.concatenate([self.past, y])
        self.past = wide[-799:]
        total = np.concatenate([[0], np.cumsum(wide)])
        return (y - (total[800:] - total[:-800]) / 800) * 3         # the console has no constant level either


def score(tune):
    """-> melody [(start, end, note)], chords [(start, end, notes)], bass [(start, end, note)], drums [(time, kind)]"""
    if tune.startswith("nes:"):
        return cartridge.anthem(*score("anthem")) if tune == "nes:anthem" else cartridge.score(tune[4:])
    music.check(tune)
    if tune not in music.TUNES:
        _, which, name = tune.split(":", 2)
        parts = music.read_midi(music.MIDI_DIR / name)
        main = music.lead(parts) if which == "lead" else music.highest(parts)
        rest = [p for p in parts if p is not main and not p["drums"] and p["notes"]]
        deep = min(rest, key=lambda p: np.mean([n for *_, n in p["notes"]]), default=None)
        drums = music.backing(tune)[1]
        return main["notes"], [(a, b, [n]) for p in rest if p is not deep for a, b, n in p["notes"]], deep["notes"] if deep else [], drums
    bpm, _, text = music.TUNES["anthem-simple" if tune == "anthem" else tune]
    unit, at, top, notes = 15 / bpm, 0, [], music.parse(text)
    for rush in music.RUSH.get(tune, (1,)):
        for n, length in notes:
            if n:
                top.append((at, at + length * unit / rush, max(n)))
            at += length * unit / rush
    if tune == "anthem-simple":
        return top, [], [], []
    chords, bass, drums, shift = {}, [], [], 0
    behind, hits = music.backing(tune)
    whole = sum(n for _, n in notes) * unit
    for rush in music.RUSH.get(tune, (1,)):
        for a, b, n, loud in behind:
            if a >= whole:
                continue
            a, b = shift + a / rush, shift + min(b, whole) / rush
            if loud > .5:
                bass += [(a, a + (b - a) * .6, n), (a + (b - a) * 4 / 3, a + (b - a) * 1.9, n + 12)]     # low, then an octave up
            else:
                chords.setdefault((a, b), []).append(n)
        drums += [(shift + t / rush, c) for t, c in hits]
        shift += whole / rush
    return top, [(a, a + (b - a) * 1.25, n) for (a, b), n in chords.items()], bass, drums


def recorded(sound, name, hits, speed, say):
    """Mix drums and the voice into the music, both through the sample voice. say(text, who) -> 16-bit sound at RATE"""
    mix, crisp = sound * .8, {}
    for t, c in hits:
        a = int(round(t / speed * FPS)) * RATE // FPS
        if c == "H" or a >= len(mix):
            continue
        if c not in crisp:
            y = cartridge.drum(c)
            crisp[c] = Samples(even=False).feed(y) * np.minimum(1, np.arange(len(y), 0, -1) / 400)
        y = crisp[c][:len(mix) - a]
        mix[a:a + len(y)] += y * (13000 if c[0] == "O" else 9000)
    for t, text, who in cartridge.shouts(name, len(sound) / RATE * speed) if say else ():
        try:
            y = np.frombuffer(say(text, who), np.int16) / 32768
        except (RuntimeError, OSError, subprocess.CalledProcessError):
            continue                                                # no voice here: the music goes on
        loud = np.flatnonzero(np.abs(y) > .02)
        y = Samples().feed(y[loud[0]:loud[-1] + 800]) if len(loud) else y
        a = int(t / speed * RATE)
        if a + len(y) + 1600 > len(mix):
            mix = np.concatenate([mix, np.zeros(a + len(y) + 1600 - len(mix))])
        mix[a:a + len(y)] *= .3
        mix[a:a + len(y)] += y * 20000
    return (mix / (np.abs(mix).max() or 1) * 29000).astype(np.int16)


def play(tune, speed=1, drums=True, minus=False, say=None):
    if tune[4:] in cartridge.SOUNDS and tune.startswith("nes:"):
        return recorded(cartridge.sound(tune[4:], Chip), tune[4:], cartridge.HITS.get(tune[4:], ()), 1, say)
    top, chords, bass, hits = score(tune)
    if minus and not chords and not bass:
        raise RuntimeError("Тут сама мелодія, мінуса нема")
    frame = lambda t: int(round(t / speed * FPS))
    frames = max(frame(b) for part in (top, chords, bass) for _, b, *_ in part) + 40
    frames += -frames % 3
    chip = Chip(frames)
    lead, second = chip.pulse

    keys = sorted({(frame(a), n): frame(b) for a, b, n in top}.items(), key=lambda k: (k[0][0], -k[0][1]))
    tune_notes = []                                                 # one voice: the highest of a chord, the next cuts the last
    for (a, n), b in keys:
        if tune_notes and tune_notes[-1][0] == a:
            continue
        if tune_notes and tune_notes[-1][1] > a:
            tune_notes[-1][1] = a
        tune_notes.append([a, max(b, a + 2), n])
    phrase = 8 * FPS
    for i, (a, b, n) in enumerate(tune_notes):
        b = min(b, tune_notes[i + 1][0]) if i + 1 < len(tune_notes) else b
        size = b - a
        if size < 1:
            continue
        k = np.arange(size)
        wobble = np.where(k > 15, .28 * np.sin(2 * np.pi * 6 * (k - 15) / FPS), 0)
        lead["note"][a:b] = n + wobble - ((k < 1) & (size > 10))    # long notes are reached from below
        loud = ATTACK[np.minimum(k, len(ATTACK) - 1)] - np.minimum(np.maximum(k - 40, 0) // 12, 4)
        loud[-1] = min(loud[-1], 3) if size > 3 else loud[-1]       # a breath between notes
        lead["loud"][a:b] = loud
        lead["duty"][a:b] = np.where(k < 2, 2, (1, 2, 1, 0)[a // phrase % 4])

    held = [[] for _ in range(frames)]
    for a, b, notes in chords:
        for f in range(frame(a), min(frames, max(frame(b), frame(a) + 2))):
            held[f] += notes
    age, before = 0, None
    for f, notes in enumerate(held):
        if notes:
            notes = sorted(set(notes))[-4:]
            age = age + 1 if notes == before else 0
            second["note"][f] = notes[f % len(notes)]
            second["loud"][f] = max(3, 8 - age // 3)
            second["duty"][f] = 0 if len(notes) > 1 else 1
        elif f >= 9 and lead["loud"][f - 9] and not minus:          # free: an echo of the melody
            second["note"][f] = lead["note"][f - 9] + .06
            second["loud"][f] = lead["loud"][f - 9] // 3
            second["duty"][f] = lead["duty"][f - 9]
        before = notes
    for a, b, n in bass:
        a, b = frame(a), max(frame(b), frame(a) + 2)
        chip.low["note"][a:b], chip.low["on"][a:b] = n if n >= 40 else n + 12, True
    for t, c in hits if drums else ():
        a = frame(t)
        periods, loud, falls = DRUM.get(c, ((), (), ()))
        for i, (p, v) in enumerate(zip(periods, loud)):
            if a + i < frames and v >= chip.noise["loud"][a + i]:
                chip.noise["period"][a + i], chip.noise["loud"][a + i] = p, v
        for i, n in enumerate(falls):
            if a + i < frames:
                chip.low["note"][a + i], chip.low["on"][a + i] = n, True
    if minus:
        lead["loud"][:] = 0
    sound = chip.play()
    if tune.startswith("nes:"):                                     # these also have recorded drums and shouts
        sound = recorded(sound, tune[4:], hits if drums else (), speed, say)
    return sound


class Samples:
    """The fifth voice: every sample may only go one step up or down, so everything comes out crunchy."""
    def __init__(self, even=True):
        self.even, self.level, self.at, self.last, self.loud, self.slow = even, 63, 0.0, 0.0, .1, np.full(2, 63.)

    def feed(self, x):
        """x: floats at RATE -> the same length"""
        if not len(x):
            return x
        # first even out the loudness, or quiet places would drown in the steps
        size, parts = 160, []
        for i in range(0, len(x), size):
            piece = x[i:i + size]
            now = np.abs(piece).max()
            before, self.loud = self.loud, max(.02, self.loud + (now - self.loud) * (.7 if now > self.loud else .03))
            parts.append(piece / np.linspace(before, self.loud, len(piece)))
        x = np.clip(np.concatenate(parts) if self.even else x, -1.2, 1.2)
        wave = np.concatenate([[self.last], x])
        self.last = x[-1]
        ratio = RATE / SAMPLE_RATE
        count = int(np.ceil((len(x) - self.at) / ratio))
        places = self.at + ratio * np.arange(count)
        want = (63 + DEPTH * np.interp(places, np.arange(len(wave)), wave)).tolist()
        level, heard = self.level, []
        for w in want:
            level += 2 if w > level and level < 126 else -2 if level > 1 else 0
            heard.append(level)
        heard = np.array([self.level, *heard], float)
        self.level = level
        smooth = np.concatenate([self.slow, heard[1:]])             # half a sample late: hides the zigzag of the steps
        self.slow = heard[-2:] if len(heard) > 2 else self.slow
        smooth = (smooth[:-2] + 2 * smooth[1:-1] + smooth[2:]) / 4
        y = np.interp(np.arange(len(x)), places, smooth) if count else np.full(len(x), smooth[-1] if len(smooth) else 0)
        self.at = places[-1] + ratio - len(x) if count else self.at - len(x)
        return (y - 63) / DEPTH


DEPTH = 52


def sampled(data):
    """A whole 16-bit recording -> through the fifth voice"""
    y = Samples().feed(np.frombuffer(data, np.int16) / 32768)
    return (np.clip(y, -1.4, 1.4) / 1.4 * 30000).astype(np.int16).tobytes()


SIZE, BINS = 2048, 8192
HANN, FREQ = np.hanning(SIZE), np.fft.rfftfreq(BINS, 1 / RATE)
SHORT = np.concatenate([np.zeros(SIZE - 1200), np.hanning(1200)])   # the melody moves faster than the bass
RANGE = np.arange(36, 91)


def comb():
    """notes x harmonics -> where to look in the spectrum"""
    f = music.hertz(RANGE)[:, None] * np.arange(1, 7)
    return np.minimum(np.round(f / RATE * BINS).astype(int), BINS // 2 - 2), .72 ** np.arange(6) * (f < 5000)


PLACES, WORTH = comb()


class Cover:
    """Hears a tune and plays it again with the voices of the chip, 50 ms at a time.
    Speech goes through the sample voice; under music that voice stays, quieter, so the song can be recognised."""
    BLOCK = 800

    def __init__(self, kind=None):
        """kind: None finds out by itself, 0 is music, 1 is speech"""
        import adapt
        self.kind, self.judge, self.samples, self.synth = kind, adapt.Judge(), Samples(), Synth()
        self.x, self.rest, self.wait = np.zeros(SIZE), np.zeros((0, 2)), np.zeros((0, 2))
        self.top, self.speech, self.flux = 1e-3, .5 if kind is None else kind, np.ones(2)
        self.lead, self.second, self.bass = [None, 0, 0], [None, 0, 0], [None, 0, 0]      # note, frames held, frames missing
        self.before, self.hit, self.frame = None, (None, 9), 0

    def feed(self, x):
        """x: floats (n, 2) -> mono floats, in whole blocks"""
        self.rest = np.concatenate([self.rest, x])
        out = []
        while len(self.rest) >= self.BLOCK:
            block, self.rest = self.rest[:self.BLOCK], self.rest[self.BLOCK:]
            out.append(self.block(block))
        return np.concatenate(out) if out else np.zeros(0)

    def block(self, x):
        if self.kind is None:
            self.wait = np.concatenate([self.wait, x])
            while len(self.wait) >= 640:
                self.judge.feed(self.wait[:640])
                self.wait = self.wait[640:]
            if self.judge.speech is not None:
                self.speech += (self.judge.speech - self.speech) * .1
        mono = x.mean(1)
        chip = Chip(3)
        for k in range(3):
            a, b = k * self.BLOCK // 3, (k + 1) * self.BLOCK // 3
            self.x = np.concatenate([self.x[b - a:], mono[a:b]])
            self.look(chip, k)
        tune, raw = self.synth.render(chip), self.samples.feed(mono) * min(1, self.top * 60)
        s = np.clip((self.speech - .3) / .4, 0, 1)
        return tune * (1 - s) * .8 + raw * (.22 + .48 * s)

    def look(self, chip, k):
        """One frame: which notes sound now?"""
        self.frame += 1
        level = np.sqrt((self.x[-600:] ** 2).mean())
        self.top = max(level, self.top * .9985, 2e-4)               # forgets a loud place in about ten seconds
        power = np.abs(np.fft.rfft(self.x * SHORT, BINS)) / 300
        deep = np.abs(np.fft.rfft(self.x * HANN, BINS)) / 512
        # a tone stands above its surroundings, noise does not
        size = 40
        total = np.concatenate([[0], np.cumsum(np.pad(power, (size, size + 1), "edge"))])
        floor = (total[2 * size + 1:] - total[:-2 * size - 1])[:len(power)] / (2 * size + 1)
        tone = np.sqrt(np.maximum(power - 1.3 * floor, 0))
        near = np.maximum(np.maximum(tone[PLACES - 1], tone[PLACES + 1]), np.maximum(tone[PLACES], tone[PLACES - 2]))
        near = np.maximum(near, tone[PLACES + 2])
        sums = (near * WORTH).sum(1)
        sums *= np.where(near[:, 0] < .25 * near.max(1), .5, 1)     # the note itself has to be there, not only its overtones
        first = self.choose(self.lead, sums, 55, 86, level)
        if first is not None:                                       # what is left after the melody
            i = first - RANGE[0]
            other = sums.copy()
            for step in (-24, -19, -12, -1, 0, 1, 12, 19, 24):
                if 0 <= i + step < len(other):
                    other[i + step] *= .25
            second = self.choose(self.second, other, 50, 80, level)
        else:
            second = self.choose(self.second, sums * 0, 50, 80, level)
        low = np.maximum(np.maximum(deep[PLACES[:, 0] - 1], deep[PLACES[:, 0] + 1]), deep[PLACES[:, 0]])
        bass = self.choose(self.bass, np.sqrt(low) + .5 * np.sqrt(deep[PLACES[:, 1]]), 36, 54, level)

        loud = np.clip(level / self.top, 0, 1) ** .7
        for voice, note, state, most, duty in ((chip.pulse[0], first, self.lead, 13, 1), (chip.pulse[1], second, self.second, 8, 0)):
            if note is not None:
                age = state[1]
                voice["note"][k] = note + (.22 * np.sin(2 * np.pi * 6 * age / FPS) if age > 18 else 0)
                voice["loud"][k] = max(1, round(most * loud * ATTACK[min(age, len(ATTACK) - 1)] / 12))
                voice["duty"][k] = 2 if age < 2 else duty
        if bass is not None:
            chip.low["note"][k], chip.low["on"][k] = bass if bass >= 43 else bass + 12, True

        # drums: a sudden rise at the bottom or at the top
        bands = np.array([power[(FREQ > 35) & (FREQ < 120)].sum(), power[FREQ > 4000].sum()])
        if self.before is not None:
            rise = np.maximum(bands - self.before, 0)
            kind, age = self.hit
            if age > 6 and level > .1 * self.top:
                strong = rise > 3.2 * self.flux
                if strong[1] and bands[1] > .25 * power.sum() * .5:
                    self.hit = ("S" if bands[1] > 1.5 * bands[0] else "K", 0)
                elif strong[0] and bands[0] > .1 * power.sum():
                    self.hit = ("K", 0)
            self.flux += (rise - self.flux) * .06
            self.flux = np.maximum(self.flux, 1e-4)
        self.before = bands
        kind, age = self.hit
        if kind:
            periods, noise, falls = DRUM[kind]
            if age < len(periods):
                chip.noise["period"][k], chip.noise["loud"][k] = periods[age], noise[age]
            if age < len(falls):
                chip.low["note"][k], chip.low["on"][k] = falls[age], True
        self.hit = (kind, age + 1)

    def choose(self, state, sums, low, high, level):
        """Keeps to the note it has, unless another one is clearly stronger. -> the note or None"""
        note, held, missing = state
        part = sums[low - RANGE[0]:high + 1 - RANGE[0]].copy()
        if note is not None:
            part[max(0, note - low)] *= 1.35
        best = int(part.argmax())
        good = level > .06 * self.top and level > 1e-3 and part[best] > 2.2 * np.median(part) + 1e-4
        if good and low + best == note:
            state[1:] = held + 1, 0
        elif good and (missing >= 2 or note is None):
            state[:] = low + best, 0, 0
        else:
            state[2] += 1
            state[1] += 1
            if missing > 4:
                state[:] = None, 0, 0
        return state[0]


def covered(data):
    """A whole 16-bit mono song -> as the console would play it. Several programs share the work, or one would think too long."""
    x = np.frombuffer(data, np.int16)
    x = np.concatenate([x, np.zeros(-len(x) % Cover.BLOCK, np.int16)])
    crew = max(1, min((os.cpu_count() or 2) - 2, len(x) // (RATE * 8), 12))
    size, lead_in = -(-len(x) // crew // Cover.BLOCK) * Cover.BLOCK, 40 * Cover.BLOCK       # 2 s to get used to the song
    work = []
    for a in range(0, len(x), size):
        early = min(a, lead_in)
        p = subprocess.Popen([sys.executable, __file__, "--music"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        work.append((p, early, x[a - early:a + size].tobytes()))
    import threading
    parts = [b""] * len(work)

    def run(i, p, early, piece):
        parts[i] = p.communicate(piece)[0][early * 2:]
    team = [threading.Thread(target=run, args=(i, *w)) for i, w in enumerate(work)]
    for t in team:
        t.start()
    for t in team:
        t.join()
    return b"".join(parts)


if __name__ == "__main__":
    wide = 2 if "--stereo" in sys.argv else 1
    cover, rest = Cover(0 if "--music" in sys.argv else None), b""
    try:
        while data := sys.stdin.buffer.read1(1 << 16):
            data = rest + data
            cut = len(data) // (2 * wide) * 2 * wide
            data, rest = data[:cut], data[cut:]
            x = np.frombuffer(data, np.int16).reshape(-1, wide) / 32768
            y = cover.feed(x if wide == 2 else np.repeat(x, 2, 1))
            sys.stdout.buffer.write((np.clip(y, -1.1, 1.1) * 29000).astype(np.int16).tobytes())
            sys.stdout.buffer.flush()
    except (BrokenPipeError, KeyboardInterrupt):
        sys.stderr.close()
