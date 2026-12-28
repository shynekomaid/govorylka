"""A cartridge that never was: tunes and game sounds written for the NES voices of nes.py. All of them are our own."""
import numpy as np
import music

# title, quarter notes per minute, chords (one a bar), bass, drums (a bar in sixteenths), melody
TUNES = {
    "level": ("Рівень 1: системний блок", 150, "C Am F G C Am F G F G Em Am F G C C", "bounce", "K.H.S.H.K.KHS.H.", """
        G4:2 C5:2 E5:1 r:1 D5:2 C5:2 G4:2 E5:2 r:2   A4:2 C5:2 E5:3 D5:1 C5:4 A4:2 r:2
        F5:3 E5:1 D5:2 C5:2 A4:2 C5:2 F5:4   G5:2 F5:1 E5:1 D5:4 B4:2 D5:2 G4:2 r:2
        G4:2 C5:2 E5:1 r:1 D5:2 C5:2 G4:2 E5:2 r:2   A4:2 C5:2 E5:3 D5:1 C5:4 A4:2 r:2
        F5:3 E5:1 D5:2 C5:2 A4:2 C5:2 F5:4   B4:2 D5:2 G5:2 B5:2 G5:4 r:4
        A5:4 F5:2 A5:2 C6:4 A5:4   B5:4 G5:2 B5:2 D6:6 r:2   B5:2 G5:2 E5:2 G5:2 B5:4 A5:2 G5:2   A5:6 E5:2 C5:4 r:4
        C5:2 D5:2 E5:2 F5:2 A5:4 G5:2 F5:2   D5:2 E5:2 F5:2 G5:2 B5:6 r:2   C6:2 G5:2 E5:2 G5:2 C6:4 G5:4   C5:2 r:2 C6:2 r:10"""),
    "cellar": ("Рівень 2: підвал материнки", 126, "Am Am Dm E Am Am Dm E F G Am E", "steps", "K...H...K.H.H...", """
        A4:1 r:1 E4:1 r:1 A4:1 r:1 C5:1 r:1 B4:2 A4:2 r:4   A4:1 r:1 E4:1 r:1 C5:1 r:1 D#5:1 r:1 E5:4 r:4
        D5:1 r:1 A4:1 r:1 D5:1 r:1 F5:1 r:1 E5:2 D5:2 r:4   E5:1 r:1 B4:1 r:1 G#4:1 r:1 B4:1 r:1 E4:4 r:4
        A4:1 r:1 E4:1 r:1 A4:1 r:1 C5:1 r:1 B4:2 A4:2 r:4   A4:1 r:1 E4:1 r:1 C5:1 r:1 D#5:1 r:1 E5:4 r:4
        D5:1 r:1 A4:1 r:1 D5:1 r:1 F5:1 r:1 E5:2 D5:2 r:4   E5:1 r:1 B4:1 r:1 G#4:1 r:1 B4:1 r:1 E4:4 r:4
        F5:2 E5:2 C5:2 A4:2 F5:4 r:4   G5:2 F5:2 D5:2 B4:2 G5:4 r:4   A5:3 G#5:1 A5:2 E5:2 C5:2 E5:2 A4:4   G#4:2 B4:2 E5:2 G#5:2 B5:4 r:4"""),
    "boss": ("Бос: синій екран", 176, "Em Em C B Em Em C B Em D C B Em D C B", "drive", "K.KHS.HKK.KHS.SS", """
        E5:1 E5:1 r:1 E5:1 G5:2 E5:2 B5:2 A#5:2 A5:2 G5:2   E5:1 E5:1 r:1 E5:1 D5:2 E5:2 G5:4 F#5:4
        G5:2 E5:2 C5:2 E5:2 G5:2 A5:2 B5:2 G5:2   F#5:2 D#5:2 B4:2 D#5:2 F#5:4 B5:4
        E5:1 E5:1 r:1 E5:1 G5:2 E5:2 B5:2 A#5:2 A5:2 G5:2   E5:1 E5:1 r:1 E5:1 D5:2 E5:2 G5:4 F#5:4
        G5:2 E5:2 C5:2 E5:2 G5:2 A5:2 B5:2 G5:2   F#5:2 D#5:2 B4:2 D#5:2 F#5:4 B5:4
        E6:4 D6:2 B5:2 G5:4 E5:4   F#5:2 A5:2 D6:4 C6:2 A5:2 F#5:4   E5:2 G5:2 C6:4 B5:2 G5:2 E5:4   D#5:1 E5:1 F#5:1 G5:1 A5:1 B5:1 C6:1 D#6:1 B5:8
        E6:4 D6:2 B5:2 G5:4 E5:4   F#5:2 A5:2 D6:4 C6:2 A5:2 F#5:4   E5:2 G5:2 C6:4 B5:2 G5:2 E5:4   D#5:2 F#5:2 B5:2 D#6:2 E6:4 r:4"""),
    "credits": ("Титри: Крушиал пішов на пенсію", 104, "F C Dm Bb F C Bb C F C Dm Bb F C Bb F", "steps", "K...S..HK.H.S.H.", """
        A4:4 C5:4 F5:6 E5:2   E5:4 D5:2 C5:2 G4:8   F5:4 E5:2 D5:2 A5:6 G5:2   F5:4 D5:4 Bb4:8
        A5:4 G5:2 F5:2 C6:6 Bb5:2   G5:4 E5:4 C5:8   D5:4 F5:4 G5:4 F5:4   E5:4 G5:4 C5:8
        C6:4 A5:4 F5:6 G5:2   G5:4 E5:2 C5:2 E5:8   A5:4 G5:2 F5:2 D5:6 E5:2   F5:4 G5:2 A5:2 Bb5:8
        C6:4 A5:2 F5:2 A5:6 Bb5:2   G5:4 C5:2 D5:2 E5:8   D5:4 F5:4 Bb5:4 E5:4   F5:16"""),
    "win": ("Рівень пройдено", 160, "C F G C", "bounce", "K.K.S.K.K.SSS.SS", """
        C5:2 E5:2 G5:2 C6:2 G5:2 C6:2 E6:4   F5:2 A5:2 C6:2 F6:2 C6:4 A5:4   G5:2 B5:2 D6:2 G6:2 F6:2 D6:2 B5:4   C6:2 r:1 C6:1 C6:2 r:2 E6:8"""),
    "over": ("Гейм овер", 96, "Am F Dm E", "steps", "K.......H.......", """
        E5:4 C5:4 A4:6 B4:2   C5:4 A4:4 F4:8   D5:4 A4:4 F4:4 E4:4   G#4:4 E4:4 E4:8"""),
}
SOUNDS = {"coin": "Монетка", "jump": "Стрибок", "power": "Підсилення", "laser": "Лазер", "boom": "Вибух", "hurt": "Боляче",
          "life": "Нове життя", "text": "Балакучий дід у селі"}


def names():
    return {"nes:" + k: v[0] for k, v in TUNES.items()} | {"nes:" + k: "Звук: " + v for k, v in SOUNDS.items()}


def score(name):
    """The same shape as nes.score gives"""
    _, bpm, chords, style, drums, text = TUNES[name]
    unit, top, at = 15 / bpm, [], 0
    for n, length in music.parse(text):
        if n:
            top.append((at * unit, (at + length) * unit, max(n)))
        at += length
    chords, bass, hits, bars = [], [], [], chords.split()
    for i, chord in enumerate(bars):
        root = 48 + music.ROOTS[chord.rstrip("m")]
        third = 3 if chord.endswith("m") else 4
        a = i * 16
        where = {"bounce": [(0, 0), (4, 12), (6, 0), (8, 7), (12, 12), (14, 7)], "steps": [(0, 0), (6, 7), (8, 12), (12, 7)],
                 "drive": [(k, 12 if k % 8 == 6 else 0) for k in range(0, 16, 2)]}[style]
        ends = [k for k, _ in where[1:]] + [16]
        bass += [((a + k) * unit, (a + k + (e - k) * .8) * unit, root + up) for (k, up), e in zip(where, ends)]
        for k, size in ((0, 6), (8, 6)) if style != "drive" else ((2, 2), (6, 2), (10, 2), (14, 2)):
            chords.append(((a + k) * unit, (a + k + size) * unit, [root + 12, root + 12 + third, root + 19]))
        bar = drums if i % 4 < 3 else drums[:12] + "SSSS"
        hits += [((a + k) * unit, c) for k, c in enumerate(bar) if c != "."] if i < len(bars) - 1 or len(bars) < 6 else [(a * unit, "K")]
    return top, chords, bass, hits


def sound(name, Chip):
    """Game sounds, frame by frame."""
    def pulse(chip, k, notes, loud, duty=1, at=0):
        size = min(len(notes), chip.frames - at)
        chip.pulse[k]["note"][at:at + size] = notes[:size]
        chip.pulse[k]["loud"][at:at + size] = np.broadcast_to(np.asarray(loud), len(notes))[:size]
        chip.pulse[k]["duty"][at:at + size] = duty

    def fade(size, top=13):
        return np.round(np.linspace(top, 0, size)).astype(int)
    rng = np.random.default_rng(4)
    if name == "coin":
        chip = Chip(48)
        pulse(chip, 0, [84] * 4 + [91] * 34, np.r_[[12] * 4, fade(34)], 2)
        pulse(chip, 1, [96] * 4 + [103] * 34, np.r_[[5] * 4, fade(34, 6)], 0)
    elif name == "jump":
        chip = Chip(33)
        pulse(chip, 0, 58 + 22 * np.linspace(0, 1, 22) ** .6, fade(22), 2)
    elif name == "power":
        chip, steps = Chip(75), [60, 64, 67, 72, 62, 66, 69, 74, 64, 68, 71, 76, 67, 71, 74, 79]
        pulse(chip, 0, np.repeat(steps, 4), 12, np.tile([2, 1, 0, 1], 16))
        pulse(chip, 1, np.repeat(steps, 4) + 12, 5, 0, at=3)
    elif name == "laser":
        chip = Chip(60)
        for at in (0, 18, 36):
            pulse(chip, 0, 100 - 46 * np.linspace(0, 1, 15) ** .5, fade(15, 14), 0, at)
    elif name == "boom":
        chip = Chip(90)
        k = np.arange(80)
        chip.noise["period"][:80] = np.clip(9 + k // 13 + rng.integers(-1, 2, 80), 0, 15)
        chip.noise["loud"][:80] = np.round(15 * np.exp(-k / 26) * (.75 + .25 * (k % 3 != 0)))
        chip.low["note"][:18], chip.low["on"][:18] = np.linspace(62, 38, 18), True
    elif name == "hurt":
        chip = Chip(36)
        pulse(chip, 0, 66 - np.arange(24) * .7 + 5 * (np.arange(24) % 4 < 2), fade(24, 14), 1)
        chip.noise["period"][:5], chip.noise["loud"][:5] = 6, [12, 10, 7, 4, 2]
    elif name == "life":
        chip = Chip(72)
        steps = np.repeat([76, 81, 85, 83, 88, 93], [7, 7, 7, 7, 7, 24])
        pulse(chip, 0, steps, np.r_[[12] * 35, fade(24)], 1)
        pulse(chip, 1, steps - 5, np.r_[[6] * 35, fade(24, 7)], 0)
    else:                                                           # letters of a dialogue, each with a blip
        chip, at = Chip(210), 0
        for word in (6, 3, 8, 5, 2, 7, 9):
            for _ in range(word):
                if at + 3 < chip.frames:
                    pulse(chip, 0, [62 + int(rng.integers(0, 4))] * 2, [11, 7], 2, at)
                at += 4
            at += 6
    return chip.play()


def drum(kind):
    """A drum as it was recorded for the sample voice, floats at 16 kHz"""
    t, rng = np.arange(3600) / 16000, np.random.default_rng(2)
    if kind == "K":
        return np.sin(2 * np.pi * (62 * t + 9 * (1 - np.exp(-t * 26)))) * np.exp(-t * 15)
    hiss = np.convolve(rng.uniform(-1, 1, len(t)), [.5, .5], "same")
    return .55 * np.sin(2 * np.pi * (185 * t + 2 * (1 - np.exp(-t * 60)))) * np.exp(-t * 22) + .8 * hiss * np.exp(-t * 19)
