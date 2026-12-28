"""A cartridge that never was: tunes and game sounds written for the NES voices of nes.py. All of them are our own."""
import functools, re
from pathlib import Path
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
    "water": ("Рівень 3: водяне охолодження", 138, "F Dm Gm C F Dm Bb C Am Dm Gm C Bb C F F", "waltz", "K...H...H...", """
        A4:4 C5:4 F5:4   E5:2 F5:2 D5:8   Bb4:4 D5:4 G5:4   F5:2 G5:2 E5:8   A5:6 G5:2 F5:4   F5:4 E5:2 D5:2 A4:4
        D5:4 F5:4 Bb5:4   G5:12   C6:6 B5:2 A5:4   A5:4 F5:4 D5:4   Bb5:6 A5:2 G5:4   G5:4 E5:4 C5:4
        D5:2 F5:2 Bb5:4 A5:4   G5:4 Bb5:4 E5:4   F5:12   C5:4 F5:6 r:2"""),
    "snow": ("Рівень 4: рідкий азот", 126, "D Bm G A D Bm Em A G A F#m Bm G A D D", "steps", "K.H.P.H.K.HHP.H.", """
        F#5:2 A5:2 D6:2 A5:2 F#5:2 A5:2 D6:4   B5:2 D6:2 F#6:2 D6:2 B5:4 F#5:4   G5:2 B5:2 D6:2 B5:2 G5:4 B5:4   A5:2 C#6:2 E6:2 C#6:2 A5:8
        F#5:2 A5:2 D6:2 A5:2 F#5:2 A5:2 D6:4   D6:3 C#6:1 B5:4 F#5:4 B5:4   G5:2 B5:2 E6:4 D6:4 B5:4   C#6:4 B5:2 A5:2 E5:8
        D6:4 B5:4 G5:4 B5:4   E6:4 C#6:4 A5:8   C#6:4 A5:4 F#5:4 A5:4   D6:4 B5:4 F#5:8
        B5:2 A5:2 G5:4 B5:4 D6:4   C#6:2 D6:2 E6:4 A5:8   D6:4 A5:4 F#5:4 A5:4   D6:12 r:4"""),
    "race": ("Рівень 5: гонка кулерів", 184, "Am Am F G Am Am F G F G C Am F G Am E", "drive", "K.HBS.H.K.KHS.BH", """
        A5:2 A5:1 A5:1 E5:2 A5:2 C6:2 B5:2 A5:2 E5:2   A5:2 A5:1 A5:1 E5:2 A5:2 E6:4 D6:2 C6:2   C6:2 A5:2 F5:2 A5:2 C6:4 A5:4   B5:2 G5:2 D5:2 G5:2 B5:4 D6:4
        A5:2 A5:1 A5:1 E5:2 A5:2 C6:2 B5:2 A5:2 E5:2   A5:2 A5:1 A5:1 E5:2 A5:2 E6:4 D6:2 C6:2   C6:2 A5:2 F5:2 A5:2 C6:4 A5:4   B5:2 G5:2 D5:2 G5:2 B5:4 D6:4
        F5:2 G5:2 A5:2 C6:2 F6:4 C6:4   G5:2 A5:2 B5:2 D6:2 G6:4 D6:4   E6:4 G6:2 E6:2 C6:4 G5:4   C6:4 E6:2 C6:2 A5:8
        A5:2 C6:2 F6:2 C6:2 A5:4 C6:4   B5:2 D6:2 G6:2 D6:2 B5:4 D6:4   E6:2 D6:2 C6:2 B5:2 A5:4 E5:4   G#5:2 B5:2 E6:4 G#5:8"""),
    "shop": ("Крамниця підозрілого торговця", 112, "Cm Cm Fm G Cm Cm Fm G Cm", "bounce", "K..HP..HK.BHP..B", """
        C5:3 Eb5:1 G5:2 F#5:2 G5:4 r:2 C5:2   Eb5:3 D5:1 C5:2 B4:2 C5:6 r:2   F5:3 Ab5:1 C6:2 B5:2 C6:4 r:2 F5:2   G5:3 F5:1 D5:2 B4:2 G4:6 r:2
        C5:3 Eb5:1 G5:2 F#5:2 G5:4 r:2 C5:2   Eb5:3 D5:1 Eb5:2 G5:2 C6:6 r:2   Ab5:3 G5:1 F5:2 Ab5:2 C6:4 Ab5:4   B4:2 D5:2 F5:2 G5:2 B5:4 r:4   C5:2 r:2 C6:4 r:8"""),
    "farewell": ("Прощальна для диска", 76, "Dm Gm A Dm Bb F Gm A Dm Gm A Dm", "steps", "K.......P.......", """
        D5:6 E5:2 F5:4 A5:4   G5:6 F5:2 D5:8   E5:4 C#5:4 A4:4 C#5:4   D5:8 F5:4 A5:4   Bb5:6 A5:2 F5:8   A5:4 G5:2 F5:2 C5:8
        Bb4:4 D5:4 G5:4 F5:4   E5:12 r:4   A5:6 G5:2 F5:4 D5:4   Bb5:4 A5:2 G5:2 D5:8   G5:4 E5:4 C#5:4 E5:4   D5:16"""),
}
TUNES["boss2"] = ("Бос, друга фаза: він ожив", 208, TUNES["boss"][2], "drive", "KHKSKHKSKHKSKKSS", TUNES["boss"][5])
SPECIAL = {"anthem": "Гімн: спецверсія з ТА-ДАМ"}
BAR = {"water": 12}                             # sixteenths in a bar, usually 16
LEAD = {"boss2": 2.6, "anthem": 2.86}           # seconds before the tune begins
# recorded voice: when (seconds; below zero counts from the end), what, who
SHOUTS = {"boss2": [(.1, "раунд другий! бій!", "mykyta")], "over": [(-2.4, "ти програв", "mykyta")], "win": [(-2, "рівень пройдено!", "tetiana")],
          "farewell": [(-3.2, "дякую за службу. нуль відсотків, зате стабільно", "tetiana")],
          "anthem": [(-5.7, "слава україні! героям слава!", "mykyta")]}

GAME = {"coin": "Монетка", "jump": "Стрибок", "power": "Підсилення", "laser": "Лазер", "boom": "Вибух", "hurt": "Боляче",
        "life": "Нове життя", "text": "Балакучий дід у селі", "door": "Двері", "stairs": "Сходи вниз", "chest": "Скриня з лутом",
        "nomana": "Недостатньо мани", "low": "Мало життів", "timer": "Час спливає", "pause": "Пауза", "menu": "Вибір у меню",
        "walk": "Кроки", "splash": "Плюх у воду", "warp": "Телепорт", "tada": "ТА-ДАМ", "fight": "Раунд перший, бій!", "lose": "Ти програв"}
PC = {"minus": "Диск втратив відсоток", "bsod": "Синій екран", "update": "Оновлення вінди", "full": "Місце закінчилось"}
SOUNDS = GAME | PC
SAYS = {"life": (.9, "нове життя!", "tetiana"), "nomana": (.35, "недостатньо мани", "tetiana"), "fight": (.05, "раунд перший! бій!", "mykyta"),
        "lose": (1.1, "ти програв", "mykyta"), "minus": (.6, None, "mykyta"), "bsod": (1.5, "у вашого комп'ютера проблема. і це не я", "mykyta"),
        "update": (.7, "оновлення. не вимикайте комп'ютер. ніколи", "tetiana"), "full": (.8, "місце закінчилось. видали щось, наприклад вінду", "tetiana")}


def disk_words():
    """disk.log is any log whose lines have "life N%"; without it the voice does not know the number"""
    try:
        with open(Path(__file__).resolve().parent / "disk.log", "rb") as f:
            f.seek(max(0, f.seek(0, 2) - 5000))
            left = re.findall(rb"life(?: left)?\s+(\d+)\s*%", f.read())
        return f"мінус один відсоток. лишилось {int(left[-1])}%"
    except (OSError, IndexError):
        return "мінус один відсоток. диск уже все зрозумів"


def names():
    return ({"nes:" + k: v[0] for k, v in TUNES.items()} | {"nes:" + k: v for k, v in SPECIAL.items()}
            | {"nes:" + k: "Звук: " + v for k, v in GAME.items()} | {"nes:" + k: "Комп: " + v for k, v in PC.items()})


def shouts(name, seconds):
    """-> [(when, what, who)]"""
    if name in SAYS:
        at, text, who = SAYS[name]
        return [(at, text or disk_words(), who)]
    return [(t if t >= 0 else max(0, seconds + t), text, who) for t, text, who in SHOUTS.get(name, ())]


def score(name):
    """The same shape as nes.score gives"""
    _, bpm, chords, style, drums, text = TUNES[name]
    unit, size, lead, top, at = 15 / bpm, BAR.get(name, 16), LEAD.get(name, 0), [], 0
    when = lambda n: lead + n * unit
    for n, length in music.parse(text):
        if n:
            top.append((when(at), when(at + length), max(n)))
        at += length
    chords, bass, hits, bars = [], [], [], chords.split()
    for i, chord in enumerate(bars):
        root = 48 + music.ROOTS[chord.rstrip("m")]
        third = 3 if chord.endswith("m") else 4
        a = i * size
        where = {"bounce": [(0, 0), (4, 12), (6, 0), (8, 7), (12, 12), (14, 7)], "steps": [(0, 0), (6, 7), (8, 12), (12, 7)], "waltz": [(0, 0), (4, 12), (8, 7)],
                 "drive": [(k, 12 if k % 8 == 6 else 0) for k in range(0, 16, 2)]}[style]
        ends = [k for k, _ in where[1:]] + [size]
        bass += [(when(a + k), when(a + k + (e - k) * .8), root + up) for (k, up), e in zip(where, ends)]
        for k, n in {"drive": ((2, 2), (6, 2), (10, 2), (14, 2)), "waltz": ((4, 3), (8, 3))}.get(style, ((0, 6), (8, 6))):
            chords.append((when(a + k), when(a + k + n), [root + 12, root + 12 + third, root + 19]))
        last = i == len(bars) - 1
        bar = drums if i % 4 < 3 else drums[:size - 6] + "TTttuu"
        hits += [(when(a + k), c) for k, c in enumerate(bar) if c != "." and not (last and len(bars) > 5)]
        if name not in ("cellar", "over", "farewell") and (i % 8 == 0 or last):
            hits.append((when(a), "C"))
        if last or name == "boss2" and i % 4 == 0:
            hits.append((when(a), f"O{root + 12}{'m' if third == 3 else ''}"))
    if name == "boss2":
        step = 60 / bpm / 2
        hits += [(lead - (12 - k) * step / 2, c) for k, c in enumerate("TTTTttttuuuu")]
    return top, chords, bass, hits


def anthem(top, chords, bass, hits):
    """The usual anthem with more drums around it and a big end"""
    unit, lead = 15 / 84, LEAD["anthem"]
    move = lambda part: [(a + lead, b + lead, n) for a, b, n in part]
    end = max(b for _, b, _ in top)
    hits = [(t + lead, c) for t, c in hits] + [(k * unit, c) for k, c in enumerate("K...T.t.u.u.TTttuu") if c != "." and k < 16]
    t = 0
    while t < end - 1:
        hits.append((t + lead, "C"))
        t += 64 * unit
    hits += [(lead + end + .15, "O60"), (lead + end + .15, "C"), (lead + end + .15, "K")]
    # room for the voice, and TA-DAM after it
    hits += [(lead + end + 4.6, "O55"), (lead + end + 4.85, "O60"), (lead + end + 4.85, "C"), (lead + end + 4.85, "u")]
    return move(top), move(chords) + [(lead + end + 4.85, lead + end + 5.9, [72, 76, 79])], move(bass) + [(lead + end + 4.85, lead + end + 5.9, 48)], hits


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
    elif name == "door":
        chip, k = Chip(66), np.arange(40)
        pulse(chip, 0, 44 + 3 * np.sin(k / 3) + k * .25, np.where(k % 3, 7, 3), 0)
        chip.noise["period"][44:54], chip.noise["loud"][44:54] = 13, fade(10, 14)
        chip.low["note"][44:50], chip.low["on"][44:50] = np.linspace(52, 38, 6), True
    elif name == "stairs":
        chip = Chip(75)
        for i in range(5):
            chip.noise["period"][i * 12:i * 12 + 4], chip.noise["loud"][i * 12:i * 12 + 4] = 9 + i, [12 - i, 8 - i, 5 - i, 2]
            pulse(chip, 0, [62 - i * 3] * 5, fade(5, 9 - i), 2, i * 12)
    elif name == "chest":
        chip, k = Chip(105), np.arange(20)
        pulse(chip, 0, 40 + k * .4, np.where(k % 4 < 2, 6, 2), 0)
        run = np.repeat([67, 71, 74, 79, 83, 86, 91], 5)
        pulse(chip, 0, np.r_[run, [91] * 40], np.r_[[12] * 35, fade(40)], 1, 24)
        pulse(chip, 1, np.r_[run + 4, [95] * 40], np.r_[[6] * 35, fade(40, 7)], 0, 27)
    elif name == "nomana":
        chip = Chip(150)
        pulse(chip, 0, [50] * 8 + [49] * 12, np.r_[[13] * 8, fade(12)], 2)
        pulse(chip, 1, [44] * 8 + [43] * 12, np.r_[[13] * 8, fade(12)], 2)
    elif name == "low":
        chip = Chip(240)
        for i in range(8):
            pulse(chip, 0, [81] * 5 + [76] * 5, [12, 12, 11, 9, 6, 11, 10, 8, 5, 2], 1, i * 30)
    elif name == "timer":
        chip, at, gap = Chip(300), 0, 30.
        while at < 235:
            pulse(chip, 0, [88 if gap > 14 else 93] * 3, [12, 9, 4], 0, int(at))
            chip.noise["period"][int(at)], chip.noise["loud"][int(at)] = 3, 7
            at, gap = at + gap, max(5, gap * .9)
        pulse(chip, 0, np.where(np.arange(45) % 4 < 2, 86, 80), 13, 2, 240)
    elif name == "pause":
        chip = Chip(48)
        for i, n in enumerate((79, 74, 79, 74)):
            pulse(chip, 0, [n] * 7, [12, 11, 10, 8, 6, 4, 2], 2, i * 8)
    elif name == "menu":
        chip = Chip(96)
        for i in range(4):
            pulse(chip, 0, [76] * 3, [10, 8, 3], 2, i * 14)
        pulse(chip, 0, [76] * 4 + [83] * 4 + [88] * 24, np.r_[[12] * 8, fade(24)], 1, 60)
    elif name == "walk":
        chip = Chip(168)
        for i in range(8):
            at = i * 20
            chip.noise["period"][at:at + 3], chip.noise["loud"][at:at + 3] = 10 + i % 2 * 2, [10, 6, 2]
            chip.low["note"][at:at + 2], chip.low["on"][at:at + 2] = [50 - i % 2 * 3, 44], True
    elif name == "splash":
        chip, k = Chip(96), np.arange(60)
        pulse(chip, 0, 84 - np.arange(12) * 2.5, fade(12, 10), 2)
        chip.noise["period"][12:72] = np.clip(3 + k // 8 + rng.integers(0, 2, 60), 0, 15)
        chip.noise["loud"][12:72] = np.round(14 * np.exp(-k / 16))
        for i in range(5):
            pulse(chip, 0, np.linspace(66 + i * 3, 76 + i * 3, 4), [8 - i] * 4, 2, 40 + i * 9)
    elif name == "warp":
        chip, k = Chip(105), np.arange(90)
        wave = 60 + k * .35 + 9 * np.sin(k * (.25 + k / 160))
        loud = np.round(12 * np.minimum(1, (90 - k) / 30)).astype(int)
        pulse(chip, 0, wave, loud, k % 4)
        pulse(chip, 1, wave + 7, loud // 2, 2, 4)
    elif name in ("tada", "fight", "lose"):                         # these are mostly samples
        chip = Chip({"tada": 96, "fight": 216, "lose": 180}[name])
        if name == "lose":
            for i, n in enumerate((67, 66, 65, 64)):
                size = 14 if i < 3 else 60
                pulse(chip, 0, n + (.4 * np.sin(np.arange(size) * .6) if i == 3 else np.zeros(size)), fade(size, 13), 1, i * 15)
                pulse(chip, 1, [n - 8] * size, fade(size, 7), 0, i * 15)
    elif name == "minus":
        chip, k = Chip(330), np.arange(24)
        pulse(chip, 0, 66 - k * .7 + 5 * (k % 4 < 2), fade(24, 14), 1)
        chip.noise["period"][:5], chip.noise["loud"][:5] = 6, [12, 10, 7, 4, 2]
    elif name == "bsod":
        chip = Chip(330)
        pulse(chip, 0, [47] * 80, 13, 2)
        pulse(chip, 1, [47.35] * 80, 13, 2)
    elif name == "update":
        chip = Chip(330)
        for i, n in enumerate((67, 71, 74, 71) * 8):
            pulse(chip, 0, [n] * 5, [9, 7, 5, 3, 1] if i < 4 else [4, 3, 2, 1, 1], 1, i * 10)
    elif name == "full":
        chip = Chip(330)
        for i in range(3):
            pulse(chip, 0, [58] * 9, [13] * 7 + [8, 3], 2, i * 14)
            pulse(chip, 1, [52] * 9, [13] * 7 + [8, 3], 2, i * 14)
    else:                                                           # letters of a dialogue, each with a blip
        chip, at = Chip(210), 0
        for word in (6, 3, 8, 5, 2, 7, 9):
            for _ in range(word):
                if at + 3 < chip.frames:
                    pulse(chip, 0, [62 + int(rng.integers(0, 4))] * 2, [11, 7], 2, at)
                at += 4
            at += 6
    return chip.play()


HITS = {"tada": [(0, "O55"), (.22, "O60"), (.22, "C"), (.22, "K")], "fight": [(0, "u"), (2.4, "O57m"), (2.4, "C")], "lose": [(0, "u")],
        "minus": [(0, "K")], "chest": [(1.0, "C")], "boom": [(0, "K"), (.03, "C")]}      # samples in the game sounds


@functools.lru_cache(maxsize=32)
def drum(kind):
    """A drum as it was recorded for the sample voice, floats at 16 kHz; O60 is an orchestra hitting C major, O60m C minor"""
    seconds = {"C": 1.1, "O": .8, "T": .35, "t": .4, "u": .5}.get(kind[0], .225)
    t, rng = np.arange(int(seconds * 16000)) / 16000, np.random.default_rng(2)
    noise = rng.uniform(-1, 1, len(t))
    if kind == "K":
        return np.sin(2 * np.pi * (62 * t + 9 * (1 - np.exp(-t * 26)))) * np.exp(-t * 15)
    if kind == "S":
        return .55 * np.sin(2 * np.pi * (185 * t + 2 * (1 - np.exp(-t * 60)))) * np.exp(-t * 22) + .8 * np.convolve(noise, [.5, .5], "same") * np.exp(-t * 19)
    if kind in "Ttu":
        f = {"T": 210, "t": 150, "u": 105}[kind]
        return (np.sin(2 * np.pi * (f * t + f / 45 * (1 - np.exp(-t * 18)))) + .15 * noise * np.exp(-t * 60)) * np.exp(-t * {"T": 11, "t": 9, "u": 7.5}[kind]) * 1.1
    if kind == "C":
        rough = np.diff(noise, prepend=0) * .5 + sum(np.sign(np.sin(2 * np.pi * f * t)) for f in (2093, 2637, 3251, 3947)) * .07
        return rough * np.exp(-t * 4.2) * .8
    if kind == "P":
        burst = sum(np.where(t >= d, np.exp(-(t - d) * (140 if d < .02 else 26)), 0) for d in (0, .01, .021))
        return np.convolve(noise, [.3, .4, .3], "same") * np.minimum(burst, 1) * 1.1
    if kind == "B":
        return (np.sign(np.sin(2 * np.pi * 562 * t)) + np.sign(np.sin(2 * np.pi * 845 * t))) * .32 * np.exp(-t * 17)
    root, minor = int(kind[1:].rstrip("m")), kind.endswith("m")
    y = np.zeros(len(t))
    for up, loud in ((-12, 1), (0, 1), (3 if minor else 4, .7), (7, .8), (12, .7), (24, .4)):
        for off in (-.07, .06):                                     # many players, none of them quite in tune
            f = music.hertz(root + up + off)
            y += loud * sum(np.sin(2 * np.pi * f * h * t + h * off * 40) / h for h in range(1, 8) if f * h < 5000)
    y = y / np.abs(y).max() * np.minimum(1, t / .004) * np.exp(-t * 4.5) + .35 * noise * np.exp(-t * 45)
    return y * np.minimum(1, (seconds - t) / .05)
