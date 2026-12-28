"""Sound effects, all made here from sines, squares and noise."""
import struct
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


# Air-raid alerts, made here to resemble the real ones; no recordings. A string is something to say.
def spin(low, high, up, down, times, hold=0):
    """Pitch of a motor siren: gains speed quickly, then slower and slower, and runs down the same way."""
    ramp = lambda s, k: (1 - np.exp(-k * np.arange(int(s * RATE)) / RATE / s)) / (1 - np.exp(-k))
    turn = np.concatenate([p for _ in range(times) for p in (ramp(up, 3.5), np.ones(int(hold * RATE)), 1 - ramp(down, 1.5))])
    return low + (high - low) * turn


def sound(hz, square=.8):
    return fade(wave(hz, square) * (.25 + .75 * (hz - hz.min() + 1) / (np.ptp(hz) + 1)), .08, .2)


def wail(low, high, up, down, times, square=.8):
    return sound(spin(low, high, up, down, times), square)


# The signals as the emergency service and the press describe them: a steady one up to 7 s; one that rises and falls
# for a minute, three times with 30 s between (shortened here); and "attention everybody", a broken one.
# Pitches in Hz with the pauses in seconds between them, for the sound and for MIDI alike.
SIGNALS = {
    "alert-warn": lambda: [spin(200, 440, 1, .01, 1, 5.9)],
    "alert-motor": lambda: [spin(130, 440, 2.6, 3, 2), 1.5, spin(130, 440, 2.6, 3, 2), 1.5, spin(130, 440, 2.6, 3, 2)],
    "alert-all": lambda: [p for _ in range(9) for p in (spin(240, 440, .7, .5, 1, .3), .5)],
    "alert-electronic": lambda: [spin(450, 1050, 1.6, 1.6, 5)],
    "alert-phone": lambda: [spin(400, 900, 1.2, 1.2, 2)],
    "alert-car": lambda: [line(*[(i * .18, 1400 if i % 2 else 650) for i in range(15)])],
    "alert-clear": lambda: [np.full(5 * RATE, 440.)],
}


def signal(key):
    return lambda rng: np.concatenate([rest(p) if isinstance(p, float) else sound(p) for p in SIGNALS[key]()])


def midi(tune):
    """The same signal as a MIDI file: a note for each semitone on the way, bent to the exact pitch."""
    number = lambda n: bytes([n >> 7 | 128, n & 127]) if n > 127 else bytes([n])
    ticks, step = 960, RATE // 50                                   # 960 to the quarter at 120 = 1920 a second
    out, at, sent = [b"\0\xff\x51\x03" + (500000).to_bytes(3, "big"), b"\0\xc0\x51"], 0, 0      # saw lead

    def put(data):
        nonlocal sent
        out.append(number(round(at * 2 * ticks) - sent) + data)
        sent = round(at * 2 * ticks)
    for part in SIGNALS[tune.removeprefix("fx:")]():
        if isinstance(part, float):
            at += part
            continue
        now = None
        for hz in part[::step]:
            exact = 69 + 12 * np.log2(hz / 440)
            if now is None or abs(exact - now) > .55:
                old, now = now, int(round(exact))
                if old is not None:
                    put(bytes([0x80, old, 0]))
                put(bytes([0x90, now, 100]))
            bend = int(8192 + (exact - now) / 2 * 8191)
            put(bytes([0xE0, bend & 127, bend >> 7]))
            at += step / RATE
        put(bytes([0x80, now, 0]))
    track = b"".join(out) + b"\0\xff\x2f\0"
    return b"MThd" + struct.pack(">IHHH", 6, 0, 1, ticks) + b"MTrk" + struct.pack(">I", len(track)) + track


def struck(partials, decay, seconds):
    x = np.arange(int(seconds * RATE)) / RATE
    return fade(sum(a * np.sin(2 * np.pi * f * x) * np.exp(-x * decay * (f / partials[0][0]) ** .6) for f, a in partials), .001, .02)


def phone(rng):
    return [wail(400, 900, 1.2, 1.2, 2, .5), "Увага! Повітряна тривога! Пройдіть в укриття!", wail(400, 900, 1.2, 1.2, 2, .5)]


def car(rng):
    yelp = fade(wave(line(*[(i * .18, 1400 if i % 2 else 650) for i in range(15)]), .6))
    return [yelp, "Увага! Увага! Повітряна тривога! Просимо всіх пройти в укриття!", yelp]


def rail(rng):
    return [p for i in range(14) for p in (struck([(620, 1), (1710, .8), (3340, .5), (5480, .3)], 7, .42) * rng.uniform(.8, 1), rest(.03))]


def bell(rng):
    return [struck([(392, .5), (470, .8), (590, .5), (784, 1), (1180, .6), (1570, .4), (2100, .25)], 2.2, .62) for _ in range(14)]


def clear(rng):
    return [fade(wave(np.full(int(5 * RATE), 440.), .8), .5, 1), "Увага! Відбій повітряної тривоги!"]


def drive_alert(rng):
    return [wail(300, 900, 1, 1.4, 2), "Увага! Крушиал знову пише! Просимо всі файли пройти до бекапу!", wail(300, 900, 1, 1.4, 1)]


def cat_alert(rng):
    return [wail(500, 1100, .6, .9, 2), "Увага! Кіт на клавіатурі! Збережіть роботу й сховайте каву!"]


def cat_clear(rng):
    return [fade(wave(np.full(2 * RATE, 660.), .5), .2, .5), "Відбій. Кіт пішов їсти"]


ALERTS = {"alert-all": ("Увага всім: уривчаста", signal("alert-all")), "alert-motor": ("Загальна тривога: хвиля", signal("alert-motor")),
          "alert-warn": ("Попереджувальна: рівна", signal("alert-warn")), "alert-electronic": ("Електронна сирена", signal("alert-electronic")),
          "alert-phone": ("Тривога в телефоні", phone), "alert-car": ("Машина з гучномовцем", car), "alert-rail": ("Рейка й молоток", rail),
          "alert-bell": ("Дзвін на сполох", bell), "alert-clear": ("Відбій", clear), "alert-drive": ("Тривога: Крушиал пише", drive_alert),
          "alert-cat": ("Тривога: кіт на клаві", cat_alert), "alert-cat-clear": ("Відбій: кіт пішов", cat_clear)}
EFFECTS = ALERTS | {"siren": ("Сирена", siren), "laser": ("Лазер", laser), "droid": ("Балакучий дроїд", droid), "ufo": ("НЛО", ufo),
           "boom": ("Вибух", boom), "modem": ("Модем 1998", modem), "disk": ("Крушиал помирає", disk), "coin": ("Монетка", coin),
           "cricket": ("Цвіркун", cricket)}


def names():
    return {"fx:" + k: name for k, (name, _) in EFFECTS.items()}


def play(tune, say):
    """say: text -> 16-bit samples at RATE"""
    y = EFFECTS[tune.removeprefix("fx:")][1](np.random.default_rng())
    if isinstance(y, list):
        level = lambda p: p / (np.abs(p).max() or 1)
        y = np.concatenate([q for p in y for q in ((level(np.frombuffer(say(p), np.int16).astype(float)), rest(.25)) if isinstance(p, str) else (p,))])
    return (y / np.abs(y).max() * 28000).astype(np.int16).tobytes()


def compare(band, bands, seconds=90):
    """The reference note and this one in turn, wobbling a little so that the room does not matter."""
    x = np.arange(int(.55 * RATE)) / RATE
    note = lambda f: fade(np.sin(2 * np.pi * f * x + .06 * f / 7 * np.sin(2 * np.pi * 7 * x)), .03, .03)
    pair = np.concatenate([note(bands[3]), rest(.12), note(bands[band]), rest(.45)])
    return (np.tile(pair, int(seconds * RATE / len(pair)) + 1) * 900).astype(np.int16).tobytes()
