"""Music for the beeper: built-in tunes and MIDI files from the midi/ folder.

One square wave at a time, chords as fast arpeggios, drums as short bursts: the way
a PC speaker really sounded. The same melodies are used for singing."""
import random, re, struct
from pathlib import Path
import numpy as np

RATE = 16000
MIDI_DIR = Path(__file__).resolve().parent / "midi"
SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

SHCHEDRYK_LOW, SHCHEDRYK_HIGH = "Bb5:4 A5:2 Bb5:2 G5:4 ", "D6:4 C6:2 D6:2 Bb5:4 "
ANTHEM_VERSE = """
    E5:6 E5:2 E5:2 D5:2 E5:2 F5:2  G5:6 F5:2 E5:4 D5:4  C5:4 E5:4 B4:4 E5:4  A4:2 G#4:2 A4:2 B4:2 C5:4 D5:4
    E5:6 E5:2 E5:2 D5:2 E5:2 F5:2  G5:6 F5:2 E5:4 D5:4  C5:4 A4:4 E5:6 G#4:2  A4:8 A4:4 r:4
    B4:6 B4:2 E5:2 D5:2 C5:2 B4:2  A4:2 B4:2 C5:2 A4:2 B4:4 B4:4  C5:6 C5:2 D5:4 D5:4  E5:8 E5:4 r:4
    B4:6 B4:2 E5:2 D5:2 C5:2 B4:2  A4:2 B4:2 C5:2 A4:2 B4:4 B4:4  C5:4 E5:4 B4:4 E5:4  A4:6 B4:2 C5:2 D5:2 E5:2 F5:2 """
ANTHEM_CHORUS = """
    G5:6 F#5:2 G5:4 E5:4  D5:4 D5:4 G5:2 F5:2 E5:2 D5:2  C5:4 C5:4 D5:4 D5:4  E5:6 D5:2 C5:2 D5:2 E5:2 F5:2
    G5:6 F#5:2 G5:4 E5:4  D5:4 D5:4 G5:2 F5:2 E5:2 D5:2  C5:4 A4:4 E5:6 G#4:2  A4:8 A4:4 r:4 """
# accompaniment: one chord per half bar
CHORDS = {"Am": (9, 0, 4), "C": (0, 4, 7), "G": (7, 11, 2), "E": (4, 8, 11)}
VERSE_CHORDS = """Am Am C G Am E Am G  Am Am C G Am E Am Am
                  E E Am E Am G C C  E E Am E Am E Am G"""
CHORUS_CHORDS = "C C G G Am G C G  C C G G Am E Am Am"


def arrange(melody, chords, style):
    """Put chords under a melody. verse: long notes only; chorus: all notes;
    finale: also doubles the melody an octave up."""
    chords, out, at = chords.split(), [], 0
    for token in melody.split():
        name, length = token.split(":")
        if name != "r":
            m = re.fullmatch(r"([A-G])(#?)(\d)", name)
            top = SEMI[m[1]] + bool(m[2]) + 12 * int(m[3])
            tones = CHORDS[chords[at // 8]]
            below = [n for n in range(top - 3, top - 17, -1) if n % 12 in tones]
            pick = below[:2] if int(length) >= 4 else below[:1] if style != "verse" else []
            seq = [top] + pick
            if style == "finale":
                seq = [top, top + 12] + pick
            if len(pick) == 2:
                seq.insert(-1, top)                 # the melody sounds twice per cycle, so it leads
            name = "+".join(f"{'C C# D D# E F F# G G# A A# B'.split()[n % 12]}{n // 12}" for n in seq)
        out.append(f"{name}:{length}")
        at += int(length)
    return " ".join(out) + " "


DRUMS = "A3:2 r:1 A3:1 E3:2 r:2 A3:1 E3:1 A3:1 E3:1 " + "A3:0.5 E3:0.5 " * 4
TUNES = {   # name: (quarter notes per minute, description, notes)
    "anthem": (84, "Verbytsky, the anthem of Ukraine: drum intro, verse, chorus, big finale",
        arrange(ANTHEM_VERSE, VERSE_CHORDS, "verse") + arrange(ANTHEM_CHORUS, CHORUS_CHORDS, "chorus")
        + arrange(ANTHEM_CHORUS, CHORUS_CHORDS, "finale").rsplit(" ", 4)[0]
        + " A4:1 C5:1 E5:1 A5:1 C6:1 E6:1 A5+C6+E6+A6:14"),
    "anthem-simple": (80, "the same, melody only", ANTHEM_VERSE + ANTHEM_CHORUS * 2),
    "funeral": (60, "Chopin, Funeral March", """
        Bb4:4 Bb4:3 Bb4:1 Bb4:8  Db5:3 C5:1 C5:3 Bb4:1 Bb4:3 A4:1 Bb4:4
        Bb4:4 Bb4:3 Bb4:1 Bb4:8  Db5:3 C5:1 C5:3 Bb4:1 Bb4:3 A4:1 Bb4+Db5+F5:12"""),
    "shchedryk": (160, "Leontovych, Shchedryk",
        SHCHEDRYK_LOW * 4 + SHCHEDRYK_HIGH * 4 + SHCHEDRYK_LOW * 3 + "Bb5:4 A5:2 Bb5:2 G5+Bb5+D6:12"),
    "korobeiniki": (150, "Korobeiniki, the folk song from Tetris", """
        E5:4 B4:2 C5:2 D5:4 C5:2 B4:2  A4:4 A4:2 C5:2 E5:4 D5:2 C5:2
        B4:6 C5:2 D5:4 E5:4  C5:4 A4:4 A4:4 r:4
        r:2 D5:4 F5:2 A5:4 G5:2 F5:2  E5:6 C5:2 E5:4 D5:2 C5:2
        B4:4 B4:2 C5:2 D5:4 E5:4  C5:4 A4:4 A4:4 r:4"""),
    "joy": (140, "Beethoven, Ode to Joy, for when he finally dies", """
        E5:4 E5:4 F5:4 G5:4 G5:4 F5:4 E5:4 D5:4 C5:4 C5:4 D5:4 E5:4 E5:6 D5:2 D5:8
        E5:4 E5:4 F5:4 G5:4 G5:4 F5:4 E5:4 D5:4 C5:4 C5:4 D5:4 E5:4 D5:6 C5:2 C5+E5+G5:8"""),
    "nokia": (190, "Tarrega, Gran Vals (1902), better known from phones", """
        E6:2 D6:2 F#5:4 G#5:4  C#6:2 B5:2 D5:4 E5:4  B5:2 A5:2 C#5:4 E5:4  A5:12
        E6:2 D6:2 F#5:4 G#5:4  C#6:2 B5:2 D5:4 E5:4  B5:2 A5:2 C#5:4 E5:4  A5:12"""),
    "mountain": (130, "Grieg, In the Hall of the Mountain King, faster and faster", """
        B4:2 C#5:2 D5:2 E5:2 F#5:2 D5:2 F#5:4  F5:2 C#5:2 F5:4 E5:2 C5:2 E5:4
        B4:2 C#5:2 D5:2 E5:2 F#5:2 D5:2 F#5:2 B5:2  A5:2 F#5:2 D5:2 F#5:2 A5:8
        F#5:2 G#5:2 A#5:2 B5:2 C#6:2 A#5:2 C#6:4  D6:2 A#5:2 D6:4 C#6:2 A#5:2 C#6:4
        F#5:2 G#5:2 A#5:2 B5:2 C#6:2 A#5:2 C#6:4  D6:2 A#5:2 D6:4 C#6:8"""),
    "toccata": (90, "Bach, Toccata in D minor: the villain enters", """
        A5:1 G5:1 A5:10 r:4  G5:1 F5:1 E5:1 D5:1 C#5:4 D5:6 r:2
        A4:1 G4:1 A4:10 r:4  E4:2 F4:2 C#4:2 D4:8 r:2
        C#4:2 E4:2 G4:2 Bb4:2 C#5:2 E5:2 G5:4  D4+F#4+A4+D5:16"""),
    "elise": (140, "Beethoven, Fur Elise", "r:8 E5:2 D#5:2 " + """
        E5:2 D#5:2 E5:2 B4:2 D5:2 C5:2  A4:4 r:2 C4:2 E4:2 A4:2  B4:4 r:2 E4:2 G#4:2 B4:2  C5:4 r:2 E4:2 E5:2 D#5:2
        E5:2 D#5:2 E5:2 B4:2 D5:2 C5:2  A4:4 r:2 C4:2 E4:2 A4:2  B4:4 r:2 E4:2 C5:2 B4:2  A4:12"""),
    "cancan": (160, "Offenbach, the can-can", """
        C5:8 D5:2 F5:2 E5:2 D5:2  G5:4 G5:4 G5:2 A5:2 E5:2 F5:2  D5:4 D5:4 D5:2 F5:2 E5:2 D5:2  C5:2 C6:2 B5:2 A5:2 G5:2 F5:2 E5:2 D5:2
        C5:8 D5:2 F5:2 E5:2 D5:2  G5:4 G5:4 G5:2 A5:2 E5:2 F5:2  D5:4 D5:4 D5:2 F5:2 E5:2 D5:2  C5:2 G5:2 D5:2 E5:2 C5:8"""),
    "entertainer": (80, "Joplin, The Entertainer", """
        r:6 D5:1 D#5:1  E5:1 C6:2 E5:1 C6:2 E5:1 C6:6 C6:1 D6:1 D#6:1  E6:1 C6:1 D6:1 E6:2 B5:1 D6:2  C6:6 D5:1 D#5:1
        E5:1 C6:2 E5:1 C6:2 E5:1 C6:7 A5:1 G5:1  F#5:1 A5:1 C6:1 E6:2 D6:1 C6:1 A5:1  D6:6 D5:1 D#5:1
        E5:1 C6:2 E5:1 C6:2 E5:1 C6:6 C6:1 D6:1 D#6:1  E6:1 C6:1 D6:1 E6:2 B5:1 D6:2  C6:6 C6:1 D6:1
        E6:1 C6:1 D6:1 E6:2 C6:1 D6:1 C6:1  E6:1 C6:1 D6:1 E6:2 C6:1 D6:1 C6:1  E6:1 C6:1 D6:1 E6:2 B5:1 D6:2  C6:8"""),
    "turkish": (125, "Mozart, Turkish March", "r:4 " + """
        B4:1 A4:1 G#4:1 A4:1  C5:2 r:2 D5:1 C5:1 B4:1 C5:1  E5:2 r:2 F5:1 E5:1 D#5:1 E5:1
        B5:1 A5:1 G#5:1 A5:1 B5:1 A5:1 G#5:1 A5:1  C6:4 A5:2 C6:2  B5:2 A5:2 G5:2 A5:2
        B5:2 A5:2 G5:2 A5:2  B5:2 A5:2 G5:2 F#5:2  E5:4 """ * 2 + "r:4"),
    "valkyries": (105, "Wagner, Ride of the Valkyries", """
        B4:3 F#4:1 B4:2 D5:6 B4:6  D5:3 B4:1 D5:2 F#5:6 D5:6  F#5:3 D5:1 F#5:2 A5:6 A4:6  D5:3 A4:1 D5:2 F#5:12
        B4:3 F#4:1 B4:2 D5:6 B4:6  D5:3 B4:1 D5:2 F#5:6 D5:6  F#5:3 D5:1 F#5:2 A5:6 A4:6  D5:3 A4:1 D5:2 F#5:12"""),
    "bride": (76, "Wagner, Bridal Chorus", """
        G4:4 C5:3 C5:1 C5:8  G4:4 D5:3 B4:1 C5:8  G4:4 C5:3 F5:1 F5:4 E5:3 D5:1  C5:4 B4:3 C5:1 D5:8
        G4:4 C5:3 C5:1 C5:8  G4:4 D5:3 B4:1 C5:8  G4:4 C5:3 E5:1 G5:4 E5:3 C5:1  A4:4 D5:3 E5:1 C5:8"""),
    "bella": (140, "Bella ciao, Italian folk song", """
        r:10 E4:2 A4:2 B4:2  C5:2 A4:8 E4:2 A4:2 B4:2  C5:2 A4:8 E4:2 A4:2 B4:2
        C5:4 B4:2 A4:2 C5:4 B4:2 A4:2  E5:4 E5:4 E5:2 D5:2 E5:2 F5:2  F5:10 F5:2 E5:2 D5:2
        F5:2 E5:8 E5:2 D5:2 C5:2  B4:4 E5:4 B4:4 C5:4  A4:16"""),
    "cucaracha": (170, "La Cucaracha, Mexican folk song", """
        r:10 C5:2 C5:2 C5:2  F5:6 A5:4 C5:2 C5:2 C5:2  F5:6 A5:10  F5:6 F5:2 E5:2 E5:2 D5:2 D5:2
        C5:10 C5:2 C5:2 C5:2  E5:6 G5:4 C5:2 C5:2 C5:2  E5:6 G5:10  C6:6 D6:2 C6:2 Bb5:2 A5:2 G5:2  F5:16"""),
    "sailor": (190, "Drunken Sailor, a sea shanty", """
        A5:4 A5:2 A5:2 A5:4 A5:2 A5:2  A5:4 D5:4 F5:4 A5:4  G5:4 G5:2 G5:2 G5:4 G5:2 G5:2  G5:4 C5:4 E5:4 G5:4
        A5:4 A5:2 A5:2 A5:4 A5:2 A5:2  A5:4 B5:4 C6:4 D6:4  C6:4 A5:4 G5:4 E5:4  D5:8 D5:8 """ * 2),
    "jingle": (190, "Pierpont, Jingle Bells", """
        E5:4 E5:4 E5:8  E5:4 E5:4 E5:8  E5:4 G5:4 C5:6 D5:2  E5:16
        F5:4 F5:4 F5:6 F5:2  F5:4 E5:4 E5:4 E5:2 E5:2  E5:4 D5:4 D5:4 E5:4  D5:8 G5:8
        E5:4 E5:4 E5:8  E5:4 E5:4 E5:8  E5:4 G5:4 C5:6 D5:2  E5:16
        F5:4 F5:4 F5:6 F5:2  F5:4 E5:4 E5:4 E5:2 E5:2  G5:4 G5:4 F5:4 D5:4  C5:16"""),
    "birthday": (120, "Happy Birthday", """
        r:8 G4:3 G4:1  A4:4 G4:4 C5:4  B4:8 G4:3 G4:1  A4:4 G4:4 D5:4  C5:8 G4:3 G4:1
        G5:4 E5:4 C5:4  B4:4 A4:4 F5:3 F5:1  E5:4 C5:4 D5:4  C5:12"""),
    "polka": (250, "Ievan polkka: the Finnish folk tune, later known with a leek", """
        A4:4 A4:4 A4:4 B4:4  C5:4 A4:4 A4:4 C5:4  B4:4 G4:4 G4:4 B4:4  C5:4 A4:4 A4:8
        A4:4 A4:4 A4:4 B4:4  C5:4 A4:4 A4:4 C5:4  E5:4 D5:4 C5:4 B4:4  C5:4 A4:4 A4:8
        E5:4 E5:4 D5:4 C5:4  B4:4 G4:4 G4:4 B4:4  D5:4 D5:4 C5:4 B4:4  C5:4 A4:4 A4:4 C5:4
        E5:4 E5:4 D5:4 C5:4  B4:4 G4:4 G4:4 B4:4  D5:4 D5:4 C5:4 B4:4  C5:4 A4:4 A4:8 """ * 2),
    "trombone": (100, "the sad trombone", "Bb4:4 A4:4 G#4:4 " + "G4:0.5 F#4:0.5 " * 14 + "F4:6"),
    "shave": (200, "Shave and a Haircut", "C5:4 G4:2 G4:2 A4:4 G4:4 r:4 B4:4 C5:8"),
}
RUSH = {"mountain": (1, 1.3, 1.7, 2.3), "polka": (1, 1.25)}     # played several times, each time faster
HIGH = {"shchedryk", "entertainer"}    # written an octave higher than it is sung


INTRO = {"anthem": DRUMS}
# one bar in sixteenths: K kick, S snare; the 4th bar of every phrase ends with a roll
MARCH = ("K...S...K.K.S...", "K...S...K.K.SSSS")
WALTZ = ("K...S...S...", "K...S...S.SS")
NINE = ("K..S..K..S..K..S..", "K..S..K..S..KSSSSS")
BARS = {"shchedryk": WALTZ, "nokia": WALTZ, "elise": WALTZ, "birthday": WALTZ, "valkyries": NINE}      # the rest is in 4/4


def drum_hits(name, start, total):
    """[(position in sixteenths, 'K' or 'S')] from start to total."""
    plain, fill = BARS.get(name, MARCH)
    hits, bar = [], 0
    while start + bar * len(plain) < total:
        for i, c in enumerate(fill if bar % 4 == 3 else plain):
            if c != "." and start + bar * len(plain) + i < total:
                hits.append((start + bar * len(plain) + i, c))
        bar += 1
    return hits


NAMES = {"anthem": "Гімн України", "anthem-simple": "Гімн, лише мелодія", "funeral": "Похоронний марш",
         "shchedryk": "Щедрик", "korobeiniki": "Та, що з тетріса", "joy": "Ода до радості",
         "nokia": "Нокія, візьми трубку", "mountain": "Печера гірського короля, все швидше", "toccata": "Вихід лиходія (Бах)",
         "elise": "До Елізи", "cancan": "Канкан", "entertainer": "Регтайм із німого кіно",
         "turkish": "Турецький марш", "valkyries": "Політ валькірій", "bride": "Наречена йде", "bella": "Белла чао",
         "cucaracha": "Кукарача", "sailor": "П'яний матрос", "jingle": "Джингл белс", "birthday": "З днем народження",
         "polka": "Полька з цибулею", "trombone": "Сумний тромбон", "shave": "Тук-тук-тук, тук-тук"}


def midi_note(name):
    m = re.fullmatch(r"([A-G])([#b]?)(\d)", name)
    return SEMI[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]] + 12 * (int(m[3]) + 1)


def hertz(note):
    return 440 * 2 ** ((note - 69) / 12)


def parse(text):
    """-> [(notes, sixteenths)]"""
    out = []
    for token in text.split():
        name, length = token.split(":")
        out.append(([] if name == "r" else [midi_note(n) for n in name.split("+")], float(length)))
    return out


def midi_files():
    """Each file gives its melody track and, if that is another one, its highest track."""
    out = {}
    for f in sorted(MIDI_DIR.glob("*.mid")) if MIDI_DIR.is_dir() else []:
        title = f.stem.replace("-", " ").replace("_", " ").title()
        try:
            parts = read_midi(f)
            out["midi:lead:" + f.name] = title
            if highest(parts) is not lead(parts):
                out["midi:high:" + f.name] = title + ", синт"
        except (RuntimeError, IndexError, struct.error):
            pass                                                    # a broken file is simply not offered
    return out


def add_midi(title, data):
    """Keep somebody's MIDI file in midi/. -> the tunes it gives"""
    name = re.sub(r"[^\w-]+", "-", Path(title).stem).strip("-")[:60] or "tune"
    MIDI_DIR.mkdir(exist_ok=True)
    fresh = MIDI_DIR / f".{name}.new"
    fresh.write_bytes(data)
    try:
        if not highest(read_midi(fresh))["notes"]:
            raise RuntimeError("У цьому MIDI нема нот")
        fresh.replace(MIDI_DIR / f"{name}.mid")
    except (IndexError, struct.error, ValueError):
        raise RuntimeError("Цей MIDI зламаний")
    finally:
        fresh.unlink(missing_ok=True)
    return {k: v for k, v in midi_files().items() if k.split(":", 2)[2] == f"{name}.mid"}


def midi_part(tune):
    _, which, name = tune.split(":", 2)
    return (lead if which == "lead" else highest)(read_midi(MIDI_DIR / name))["notes"]


def names():
    return NAMES | midi_files()


def read_midi(path):
    """-> [{name, drums, notes: [(start, end, note)]}], times in seconds"""
    d = path.read_bytes()
    if d[:4] != b"MThd":
        raise RuntimeError(f"Це не MIDI")
    count, div = struct.unpack(">HH", d[10:14])
    if div & 0x8000:
        raise RuntimeError(f"Такий MIDI не вмію")
    pos, tempo, parts = 8 + struct.unpack(">I", d[4:8])[0], [(0, 500000)], {}
    for tr in range(count):
        size = struct.unpack(">I", d[pos + 4:pos + 8])[0]
        i, end, t, status, title, on = pos + 8, pos + 8 + size, 0, 0, "", {}
        pos = end

        def number():
            nonlocal i
            v = 0
            while True:
                b = d[i]; i += 1
                v = v << 7 | b & 127
                if b < 128:
                    return v
        while i < end:
            t += number()
            if d[i] >= 128:
                status = d[i]; i += 1
            if status == 0xFF:
                kind = d[i]; i += 1
                n = number(); data = d[i:i + n]; i += n
                if kind == 0x51:
                    tempo.append((t, int.from_bytes(data, "big")))
                elif kind == 3:
                    title = data.decode("utf-8", "replace")
            elif status in (0xF0, 0xF7):
                n = number(); i += n
            else:
                kind, ch = status >> 4, status & 15
                a, b = d[i], 0 if kind in (12, 13) else d[i + 1]
                i += 1 if kind in (12, 13) else 2
                if kind in (8, 9):
                    if (ch, a) in on:
                        parts.setdefault((tr, ch), {"name": title, "drums": ch == 9, "notes": []})["notes"].append((on.pop((ch, a)), t, a))
                    if kind == 9 and b:
                        on[ch, a] = t
    tempo.sort()
    ticks, secs = [0], [0.0]
    for (t, us), (t2, _) in zip(tempo, tempo[1:] + [(tempo[-1][0] + 10 ** 7, 0)]):
        ticks.append(t2); secs.append(secs[-1] + (t2 - t) * us / div / 1e6)
    at = lambda x: float(np.interp(x, ticks, secs))
    for p in parts.values():
        p["notes"] = sorted((at(a), at(b), n) for a, b, n in p["notes"])
    return list(parts.values())


def highest(parts):
    tonal = [p for p in parts if not p["drums"]]
    if not tonal:
        raise RuntimeError("У цьому MIDI самі барабани")
    busy = max(len(p["notes"]) for p in tonal)
    return max((p for p in tonal if len(p["notes"]) > busy / 3), key=lambda p: np.mean([n for *_, n in p["notes"]]))


def lead(parts):
    """The melody: a track that says so, otherwise the highest busy one."""
    for word in ("vocal", "melod", "voice", "lead", "sing"):
        for p in parts:
            if word in p["name"].lower() and not p["drums"]:
                return p
    return highest(parts)


def check(tune):
    if tune not in names():
        raise RuntimeError("Нема такої мелодії")


def melody(tune, speed, octave):
    """For singing: [(hz, seconds)] with hz 0 = rest, and where each note is in the tune (seconds)."""
    check(tune)
    out, where = [], []
    if tune in TUNES:
        bpm, _, text = TUNES["anthem-simple" if tune == "anthem" else tune]
        octave -= tune in HIGH
        at = 0
        for n, length in parse(text):
            out.append((hertz(max(n) + 12 * octave) if n else 0, length * 15 / bpm / speed)); where.append(at)
            at += length * 15 / bpm
        return out, where
    notes = midi_part(tune)
    middle = np.median([n for *_, n in notes])
    shift = 12 * round((72 + 12 * octave - middle) / 12)            # into the singer's range
    for i, (a, b, n) in enumerate(notes):
        after = notes[i + 1][0] if i + 1 < len(notes) else b
        if after - a < .03:                                         # chords: keep one note
            continue
        rest = after - b
        out.append((hertz(n + shift), (after - a if rest < .15 else b - a) / speed)); where.append(a)
        if rest >= .15:
            out.append((0, min(rest, .6) / speed)); where.append(b)  # nobody waits for a guitar solo
    return out, where


# the band behind the singer: how many sixteenths a chord lasts, then the chords
BACKING = {
    "anthem": (8, f"{VERSE_CHORDS} {CHORUS_CHORDS} {CHORUS_CHORDS}"),
    "joy": (16, "C G C G C G C C"),
    "shchedryk": (12, "Gm F Eb D"),
    "korobeiniki": (16, "E Am E Am Dm C E Am"),
    "funeral": (16, "Bbm"),
    "nokia": (12, "E E A A"),
    "mountain": (16, "Bm Bm Bm D F# F# F# F#"),
    "toccata": (16, "Dm"),
    "elise": (12, "Am Am Am E Am Am Am E Am"),
    "cancan": (16, "C C G C"),
    "entertainer": (8, "C C C G C C C D G C C G C C C G C"),
    "turkish": (8, "Am Am Am Am Am Em Em B"),
    "valkyries": (18, "Bm Bm D D"),
    "bride": (16, "C C F G C C C C"),
    "bella": (16, "Am Am Am Am Am Dm Am E Am"),
    "cucaracha": (16, "F F F F C C C C F"),
    "sailor": (16, "Dm Dm C C Dm Dm C Dm"),
    "jingle": (16, "C C C C F C D G C C C C F C G C"),
    "birthday": (12, "C C G G C C F C C"),
    "polka": (16, "Am Am G Am Am Am E Am C G G Am C G G Am"),
    "trombone": (16, "Gm"),
    "shave": (16, "C G"),
}
ROOTS = {"C": 0, "D": 2, "Eb": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "A": 9, "Bb": 10, "B": 11}


def backing(tune):
    """-> [(start, end, note, loudness)], [(time, "K" | "S" | "H")] in seconds of the tune"""
    if tune not in TUNES:
        _, which, name = tune.split(":", 2)
        parts = read_midi(MIDI_DIR / name)
        main = lead(parts) if which == "lead" else highest(parts)
        others = [p for p in parts if p is not main and not p["drums"]]
        notes = [(a, b, n if n >= 48 else n + 12, 1.2 / max(3, len(others))) for p in others for a, b, n in p["notes"]]
        return notes, [(a, "K" if n in (35, 36) else "S" if 37 <= n <= 40 else "H")
                       for p in parts if p["drums"] for a, _, n in p["notes"]]
    tune = tune.removesuffix("-simple")
    bpm, _, text = TUNES["anthem-simple" if tune == "anthem" else tune]
    unit, (span, chords) = 15 / bpm, BACKING[tune]
    chords, total, notes = chords.split(), sum(n for _, n in parse(text)), []
    for i in range(int(np.ceil(total / span))):
        name = chords[i % len(chords)]
        root = 48 + ROOTS[name.rstrip("m")]
        third = root + (15 if name.endswith("m") else 16)
        for k in range(0, span, 4):                                 # oom-pah: bass, then the chord
            for n, loud in [(root, .7)] if k % 8 == 0 else [(root + 12, .35), (third, .35), (root + 19, .35)]:
                notes.append(((i * span + k) * unit, (i * span + k + 3) * unit, n, loud))
    return notes, [(n * unit, c) for n, c in drum_hits(tune, 0, total)]


def band(tune, clock, where, speed, seconds):
    """The backing, note by note in step with the singer. -> floats at RATE, about -1..1"""
    notes, hits = backing(tune)
    y, noise = np.zeros(int(seconds * RATE) + RATE), np.random.default_rng(1)
    starts, hit_at = np.array([n[0] for n in notes]), np.array([h[0] for h in hits])
    order, hit_order = np.argsort(starts, kind="stable"), np.argsort(hit_at, kind="stable")
    starts, hit_at = starts[order], hit_at[hit_order]
    for j, (k, t) in enumerate(clock):
        a = where[k % len(where)] - 1e-6
        until = clock[j + 1][1] if j + 1 < len(clock) else seconds - .4
        b = a + (until - t) * speed
        if (k + 1) % len(where):
            b = min(b, where[(k + 1) % len(where)] - 1e-6)
        for m in order[np.searchsorted(starts, a):np.searchsorted(starts, b)]:
            s, e, n, loud = notes[m]
            i, size = int((t + (s - a) / speed) * RATE), max(300, int((e - s) / speed * RATE))
            size = min(size, len(y) - i)
            x, f = np.arange(size) / RATE, hertz(n)
            w = sum(np.sin(2 * np.pi * f * h * x) / h for h in range(1, 10, 2) if f * h < 5000)
            y[i:i + size] += loud * w * np.minimum(1, x / .004) * np.minimum(1, (size / RATE - x) / .02) * (.4 + .6 * np.exp(-x * 6))
        for m in hit_order[np.searchsorted(hit_at, a):np.searchsorted(hit_at, b)]:
            s, c = hits[m]
            i = int((t + (s - a) / speed) * RATE)
            x = np.arange({"K": 1600, "S": 1100, "H": 400}[c]) / RATE
            w = noise.uniform(-1, 1, len(x))
            w = (1.6 * np.sin(2 * np.pi * (110 * x + 6 * (1 - np.exp(-x * 40)))) * np.exp(-x * 28) if c == "K"
                 else .9 * w * np.exp(-x * 38) if c == "S" else .3 * np.diff(w, prepend=0) * np.exp(-x * 90))
            w = w[:len(y) - i]
            y[i:i + len(w)] += w
    top = np.percentile(np.abs(y), 99.5) or 1
    return np.clip(y / top, -1.3, 1.3)


def alone(tune, speed=1):
    """The band without the melody, to sing over it yourself."""
    check(tune)
    notes, hits = backing(tune)
    if not notes and not hits:
        raise RuntimeError("Тут сама мелодія, мінуса нема")
    end = max([e for _, e, *_ in notes] + [t for t, _ in hits]) / speed
    return (band(tune, [(0, 0)], [0], speed, end + .4) * 22000).astype(np.int16)


def sweep(seconds=12):
    """Up and down through the range, to find by ear where on the case the beeper sounds best."""
    x = np.arange(int(seconds * RATE)) / RATE
    up = .5 - .5 * np.cos(2 * np.pi * x / 6)
    return (np.sin(2 * np.pi * np.cumsum(300 * 14 ** up) / RATE) * 20000).astype(np.int16)


def tones(notes, unit, hits):
    """What the beeper does, moment by moment: [(hz, seconds)]. A drum interrupts the note."""
    out, t, at = [], 0.0, 0.0
    hits = [(n * unit, c) for n, c in hits]

    def hold(f, until):
        nonlocal t
        if until > t:
            out.append((f, until - t)); t = until

    def drum():
        for f in ((230, 160, 110) if hits.pop(0)[1] == "K" else random.sample(range(1500, 3500), 5)):
            hold(f, t + (.008 if f < 1000 else .005))

    for chord, length in notes:
        end = at + length * unit
        stop, i = end - min(.03, length * unit * .15), 0            # a short gap, so equal notes do not merge
        while chord and t < stop - 1e-6:
            if hits and t >= hits[0][0] - 1e-6:
                drum(); continue
            step = .02 if len(chord) > 1 else 9
            hold(hertz(chord[i % len(chord)]), min(stop, t + step, max(t + 1e-4, hits[0][0]) if hits else stop)); i += 1
        while hits and hits[0][0] < end - 1e-6:
            hold(0, hits[0][0]); drum()
        hold(0, end)
        at = end
    return out


def arrange_tones(tune, speed=1, drums="intro"):
    """drums: "intro", "all" or "none" -> [(hz, seconds)]"""
    check(tune)
    if tune in TUNES:
        bpm, _, text = TUNES[tune]
        intro = parse(INTRO.get(tune, "")) if drums != "none" else []
        notes = intro + parse(text)
        hits = drum_hits(tune, sum(n for _, n in intro), sum(n for _, n in notes)) if drums == "all" else []
        return [t for s in RUSH.get(tune, (1,)) for t in tones(notes, 15 / bpm / speed / s, hits)]
    part, notes, t = midi_part(tune), [], None
    for i, (a, b, n) in enumerate(part):
        after = part[i + 1][0] if i + 1 < len(part) else b
        if t is not None and a > t:
            notes.append(([], a - t))
        b = min(b, after) if after > a else a                   # one voice: the next note cuts this one
        if b > a:
            notes.append(([n], b - a)); t = b
    return tones(notes, 1 / speed, [])


def play(tune, speed=1, drums="intro"):
    """-> 16-bit mono sound at RATE"""
    line = arrange_tones(tune, speed, drums)
    # square wave with softened edges (polyBLEP), so high notes do not ring falsely at 16 kHz
    edges = np.round(np.cumsum([0] + [d for _, d in line]) * RATE).astype(int)
    f = np.repeat([float(h) for h, _ in line], np.diff(edges))
    dt = np.maximum(f / RATE, 1e-9)
    phase = np.cumsum(f / RATE) % 1

    def edge(p):
        a, b = p / dt, (p - 1) / dt
        return np.where(p < dt, 2 * a - a * a - 1, np.where(p > 1 - dt, b * b + 2 * b + 1, 0))
    y = np.where(phase < .5, 1.0, -1.0) + edge(phase) - edge((phase + .5) % 1)
    return (np.where(f > 0, y, 0) * 20000).astype(np.int16)
