"""Sound effects, all made here from sines, squares and noise."""
import numpy as np

RATE = 16000


def line(*points):
    """Pitch through (seconds, hz) points, sliding evenly for the ear."""
    t, f = zip(*points)
    x = np.arange(int(t[-1] * RATE)) / RATE
    return np.exp(np.interp(x, t, np.log(f)))


def wave(hz, square=.4):
    p = np.cumsum(hz) / RATE * 2 * np.pi
    return (1 - square) * np.sin(p) + square * np.tanh(3 * np.sin(p))


def fade(y, attack=.004, release=.02, decay=0):
    x = np.arange(len(y)) / RATE
    return y * np.minimum(1, x / attack) * np.minimum(1, (len(y) / RATE - x) / release) * np.exp(-x * decay)


def rest(seconds):
    return np.zeros(int(seconds * RATE))


def siren(rng):
    return fade(wave(line(*[(i * .6, 600 if i % 2 == 0 else 1500) for i in range(9)])))


def laser(rng):
    shot = fade(wave(line((0, 3800), (.05, 1500), (.2, 250)), .8), decay=8)
    return np.concatenate([shot, rest(.07)] * 4)


def droid(rng):
    out = []
    for _ in range(14):
        a, b = rng.uniform(600, 3400, 2)
        n = rng.uniform(.05, .2)
        hz = line((0, a), (n, b))
        out += [fade(wave(hz * (1 + .08 * np.sin(2 * np.pi * rng.uniform(15, 40) * np.arange(len(hz)) / RATE)), .2)), rest(rng.uniform(0, .06))]
    return np.concatenate(out)


def ufo(rng):
    x = np.arange(4 * RATE) / RATE
    return fade(wave(900 * 2 ** (.5 * np.sin(2 * np.pi * 5 * x) + .4 * np.sin(2 * np.pi * .4 * x)), .1), release=.5)


def boom(rng):
    n = int(1.8 * RATE)
    noise = rng.normal(size=n)
    soft = np.convolve(noise, np.ones(9) / 3, "same")
    mix = np.linspace(0, 1, n)
    return fade(noise * (1 - mix) + soft * mix + 2 * wave(line((0, 700), (.4, 250), (1.8, 180))), decay=2.6)


def modem(rng):
    """Somebody calls the internet of 1998."""
    x = lambda s: np.arange(int(s * RATE)) / RATE
    tone = lambda s, *f: fade(sum(np.sin(2 * np.pi * h * x(s)) for h in f))
    low, high = (697, 770, 852, 941), (1209, 1336, 1477)
    dial = [p for _ in range(7) for p in (tone(.08, rng.choice(low), rng.choice(high)), rest(.05))]
    bits = np.repeat(rng.choice([1070, 1270, 2025, 2225], 500), RATE // 300)
    hiss = np.convolve(rng.normal(size=2 * RATE), np.ones(3) / 2, "same") * (1 + .5 * np.sin(2 * np.pi * 1800 * x(2)))
    return np.concatenate([tone(.7, 350, 440), *dial, rest(.4), tone(.6, 2100), rest(.1), tone(.4, 1200, 2400), fade(wave(bits.astype(float))), fade(hiss * .7)])


def disk(rng):
    """A hard disk says goodbye: clicks, tries to spin up, gives up."""
    click = lambda: fade(rng.normal(size=500) + wave(np.full(500, 1900.)), attack=.0005, decay=130)
    clicks = [p for gap in (.5, .5, .25, .25, .5, .2, .2, .2) for p in (click(), rest(gap))]
    spin = lambda top: fade(wave(line((0, 180), (.8, top), (1.5, 170)), .3)) * .5
    return np.concatenate([*clicks, spin(900), click(), rest(.3), spin(600), click(), rest(.2), click(), rest(.6), fade(wave(line((0, 500), (1.6, 90)), .3), release=.4) * .6])


def coin(rng):
    return np.concatenate([fade(wave(np.full(1100, 1245.), .8)), fade(wave(np.full(9000, 1661.), .8), decay=5)])


def cricket(rng):
    chirp = np.concatenate([p for _ in range(4) for p in (fade(wave(np.full(320, 4300.), 0)), rest(.012))])
    return np.concatenate([chirp, rest(.45)] * 6)


EFFECTS = {"siren": ("Сирена", siren), "laser": ("Лазер", laser), "droid": ("Балакучий дроїд", droid), "ufo": ("НЛО", ufo),
           "boom": ("Вибух", boom), "modem": ("Модем 1998", modem), "disk": ("Крушиал помирає", disk), "coin": ("Монетка", coin),
           "cricket": ("Цвіркун", cricket)}


def names():
    return {"fx:" + k: name for k, (name, _) in EFFECTS.items()}


def play(tune):
    y = EFFECTS[tune.removeprefix("fx:")][1](np.random.default_rng())
    return (y / np.abs(y).max() * 28000).astype(np.int16).tobytes()


def compare(band, bands, seconds=90):
    """The reference note and this one in turn, wobbling a little so that the room does not matter."""
    x = np.arange(int(.55 * RATE)) / RATE
    note = lambda f: fade(np.sin(2 * np.pi * f * x + .06 * f / 7 * np.sin(2 * np.pi * 7 * x)), .03, .03)
    pair = np.concatenate([note(bands[3]), rest(.12), note(bands[band]), rest(.45)])
    return (np.tile(pair, int(seconds * RATE / len(pair)) + 1) * 900).astype(np.int16).tobytes()
