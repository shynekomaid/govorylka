"""Listens to what the computer plays, tells speech from music, and sets the knobs of "Повтор" to suit it.

Speech has pauses, sits in the middle of the stereo and has no deep bass; music is the other way round.
The numbers were set on a quarter of an hour of radio: news, talk, pop, rock, jazz, classical."""
import collections
import numpy as np

RATE, HOP, SIZE = 16000, 640, 1024              # a look every 40 ms
SPAN, FIRST, EVERY = 100, 35, 10                # judges the last 4 s, at first 1.4 s, anew every 0.4 s
WINDOW, FREQ = np.hanning(SIZE), np.fft.rfftfreq(SIZE, 1 / RATE)
SCALE = 2 / (SIZE * (WINDOW ** 2).sum())        # spectrum -> mean square of the sound
SPEECH = {"low": 380, "high": 4800, "mid": 9, "bass": 0, "even": 1}
MUSIC = {"low": 200, "high": 7400, "mid": 2, "bass": .5, "even": .5}


def band(power, low, high):
    return power[:, (FREQ > low) & (FREQ < high)].sum(1)


def db(x):
    return 10 * np.log10(x + 1e-12)


def limit(x, low, high):
    return float(min(high, max(low, x)))


class Judge:
    def __init__(self):
        self.x, self.looks, self.count, self.still = np.zeros((SIZE, 2)), collections.deque(maxlen=SPAN), 0, 0
        self.speech, self.knobs, self.hears = None, None, "ще слухає"

    def feed(self, x):
        """x: floats (HOP, 2) -> True when the knobs have moved"""
        self.x = np.concatenate([self.x[HOP:], x])
        left, right = np.fft.rfft(self.x[:, 0] * WINDOW), np.fft.rfft(self.x[:, 1] * WINDOW)
        mid, side = abs((left + right) / 2) ** 2 * SCALE, abs((left - right) / 2) ** 2 * SCALE
        self.still = self.still + 1 if mid.sum() + side.sum() < 1e-8 else 0
        if self.still > 25:                                         # a pause in a speech is part of it, a long one is not
            if self.still > 75:
                self.hears = "тиша"
                self.looks.clear()
            return False
        self.looks.append((mid, side.sum()))
        self.count += 1
        if len(self.looks) < FIRST or self.count % EVERY:
            return False
        self.judge()
        return True

    def judge(self):
        mid = np.stack([m for m, _ in self.looks])
        side = sum(s for _, s in self.looks)
        voice, whole = band(mid, 100, 7000) + 1e-12, mid.sum() + 1e-12
        level = np.sqrt(voice)
        quiet, loud = np.percentile(level, 10), np.percentile(level, 90)
        dip = limit(20 * np.log10(loud / quiet), 0, 40)             # how deep the pauses are
        pauses = np.mean(level < .5 * level.mean())
        middle = limit(db(side / whole), -35, 0)
        deep = db(band(mid, 30, 140).sum() / whole)
        shape = np.sqrt(mid[:, (FREQ > 100) & (FREQ < 7000)])
        shape = shape / (shape.sum(1, keepdims=True) + 1e-12)
        change = np.abs(np.diff(shape, axis=0)).sum(1).mean()       # how fast the colour of the sound changes
        score = .16 * (dip - 19) + .08 * (-20 - middle) + .12 * (-9 - limit(deep, -25, 0)) + 5 * (change - .72) + 4 * (pauses - .22)
        now = 1 / (1 + np.exp(-1.3 * score))
        self.speech = now if self.speech is None else self.speech + (now - self.speech) * .2
        s = self.speech
        self.hears = "голос" if s > .7 else "музика" if s < .3 else "голос із музикою"

        aim = {k: SPEECH[k] * s + MUSIC[k] * (1 - s) for k in SPEECH}
        # muffled sound gets more of what makes words clear, a sharp one gets less
        clear = db(band(mid, 1500, 4000).sum() / (band(mid, 250, 1000).sum() + 1e-12))
        aim["mid"] = limit(aim["mid"] + .45 * ((-9 * s - 7 * (1 - s)) - clear), 1 - s, 13)
        # deep bass only makes the beeper choke: cut more of it and give the ear the trick instead
        aim["low"] += limit((deep + 6) * 12, 0, 70)
        aim["bass"] *= limit((deep + 16) / 11, .3, 1.2)
        # music with quiet places, like an orchestra, needs more evening out
        aim["even"] = limit(aim["even"] + (1 - s) * .035 * (dip - 7), .4, 1)
        # what counts as silence: above the noise, but well below the sound itself, however quiet that is
        aim["quiet"] = limit(max(1.8 * s * min(quiet, .35 * loud), .12 * loud) * (.4 + .6 * s), .002, .08)
        if quiet > .08 * loud and s > .5:                           # a noisy recording: less hiss
            aim["high"] -= 900 * limit((quiet / loud - .08) / .15, 0, 1) * s
        aim = {k: float(v) for k, v in aim.items()}
        self.knobs = aim if self.knobs is None else {k: self.knobs[k] + (aim[k] - self.knobs[k]) * .3 for k in aim}
