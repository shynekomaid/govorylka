#!/usr/bin/env python3
"""Говорілка: a tiny local web page that makes the motherboard beeper talk.

Start with ./govorylka.sh. Listens on 127.0.0.1 only; every command needs the token
from the page, so other sites open in the browser cannot make the computer swear.
"""
import array, base64, datetime, functools, json, math, os, queue, secrets, shutil, signal, struct, subprocess, sys
import threading, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import notices, radio
try:
    import chirp
except ImportError:
    chirp = None
from words import speakable

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", 7777))
TOKEN = secrets.token_urlsafe(24)
VOICES = {"lada": 0, "mykyta": 1, "tetiana": 2}
MODEL = HERE / "piper/voice/uk.onnx"
RATE = 16000
OUTS = ("beeper", "fast", "nes", "driver", "headphones", "nes-headphones", "driver-headphones")
CHIPS = ("nes", "nes-headphones")       # both go through the NES chip, the second one then into headphones
BARE = ("driver", "driver-headphones")   # one bare tone at a time: from the kernel driver, or the same drawn for headphones
BANDS = (400, 600, 900, 1300, 1900, 2800, 4000, 5800)       # as in beeper.c; the 4th is what the others are compared with
DEVICE = os.environ.get("BEEP_DEVICE", "/dev/input/by-path/platform-pcspkr-event-spkr")

try:
    from piper_tts import PiperVoice, SynthesisConfig
    import adapt, cartridge, effects, lights, nes, music, numpy as np, sing, songs, sstv
except ImportError:
    PiperVoice = adapt = cartridge = nes = effects = lights = music = sing = songs = sstv = None


@functools.lru_cache(maxsize=4)
def concert(tune, speed, drums):
    return music.play(tune, speed, drums).tobytes()


# the "impudence" knob, 1..10: first real volume, then flattening the wave, which is louder than loud
# (volume, crush): every step is about 3 dB; up to 7 the sound is clean, from there it is pushed towards a square wave
KNOB = [(.09, 0), (.14, 0), (.21, 0), (.31, 0), (.46, 0), (.68, 0), (1, 0), (1, 1.8), (1, 4), (1, 20)]
CLEAN = 7
NEW_GAIN = [1, 2, 4, 5, 7, 8, 8, 9, 9, 10]       # the scale before had other steps: what was saved keeps its loudness


# how the beeper program shapes the sound: name -> (lowest, highest, usual); the order is the one it reads
SHAPE = {"low": (60, 1500, 300), "high": (1500, 7800, 6000), "mid": (-12, 15, 5), "bass": (0, 1, 0),
         "even": (0, 1, 1), "quiet": (.001, .2, .012), "stock": (30, 500, 150)}
PLAIN = {"low": 60, "high": 7800, "mid": 0, "even": 0}                # as it is, nothing improved


@functools.lru_cache(maxsize=1)
def features_of(stamp):
    return subprocess.run([str(HERE / "beeper"), "--features"], capture_output=True, text=True).stdout.split()


def features():
    """What this build of the beeper program can do: control, eq, fast, rate=..."""
    return features_of((HERE / "beeper").stat().st_mtime)


def load_eq():
    try:
        q = json.loads((HERE / "eq.json").read_text())
        return {"on": bool(q["on"]), "gains": [clamp(g, -15, 6, 0) for g in q["gains"]][:8] + [0] * (8 - len(q["gains"]))}
    except (OSError, ValueError, KeyError, TypeError):
        return {"on": True, "gains": [0] * 8}


# for recordings: wide, with some life left in the loudness and a hint of bass
CHIP = {"low": 150, "high": 7800, "mid": 0, "bass": .6, "even": .3, "quiet": .003, "stock": 200}     # square waves need all the overtones
TALK = {"low": 380, "high": 5200, "mid": 8, "bass": 0, "even": 1, "quiet": .02, "stock": 150}
SONG = {"low": 200, "high": 7400, "mid": 2, "bass": .25, "even": .45, "quiet": .008, "stock": 150}


def clamp(value, low, high, default):
    try:
        return min(high, max(low, float(value)))
    except (TypeError, ValueError):
        return default


def clock(text):
    return time.strftime("%H:%M", time.strptime(str(text), "%H:%M"))


def check_driver():
    if not os.path.exists(DEVICE):
        raise RuntimeError("Нема драйвера пищика. Спробуй: sudo modprobe pcspkr")
    if not os.access(DEVICE, os.W_OK):
        raise RuntimeError(f"Драйвер не пускає. До перезавантаження допоможе: sudo setfacl -m u:$USER:rw {DEVICE}")


def mouth(data):
    """Loudness 25 times a second, 0..1: how wide the mouth is."""
    samples, step = array.array("h", data), RATE // 25
    loud = [max(map(abs, samples[i:i + step])) for i in range(0, len(samples), step)]
    top = max(loud, default=1) or 1
    return [round(m / top, 2) for m in loud]


class Keys:
    """Piano and theremin: sounds the notes that are held right now."""
    def __init__(self, sink, fd=None, chip=False, plain=False):
        self.sink, self.fd = sink, fd           # a pipe to the beeper program, or the driver's device
        self.notes, self.glide, self.alive, self.used = [], False, True, time.monotonic()
        threading.Thread(target=self.bare if fd is not None else self.console if chip else self.plain if plain else self.smart, daemon=True).start()

    def hold(self, notes, glide):
        self.notes, self.glide, self.used = notes, glide, time.monotonic()

    def idle(self):
        return not self.notes and time.monotonic() - self.used > 30

    def smart(self):
        voices, block, at = {}, RATE // 100, time.monotonic()       # note -> [phase, loudness, pitch]
        slide = None
        while self.alive and not self.idle():
            notes = self.notes
            out = [0.0] * block
            if self.glide and notes:                                # one voice that slides
                slide = slide or [0.0, 0.0, notes[0]]
                want, targets = notes[0], [(slide, 1)]
            else:
                want, targets = None, [(slide, 0)] if slide else []
            for f in notes if not self.glide else ():
                voices.setdefault(f, [0.0, 0.0, f])
            targets += [(v, 1 if f in notes and not self.glide else 0) for f, v in voices.items()]
            for v, goal in targets:
                for i in range(block):
                    v[1] += (goal - v[1]) * (.01 if goal else .003)
                    if want and v is slide:
                        v[2] += (want - v[2]) * .004
                    v[0] += v[2] / RATE
                    x = 2 * math.pi * v[0]
                    out[i] += v[1] * (math.sin(x) + .35 * math.sin(3 * x) + .15 * math.sin(5 * x))
            voices = {f: v for f, v in voices.items() if v[1] > .003 or f in notes}
            try:
                self.sink.write(array.array("h", (int(max(-1, min(1, x * .3)) * 30000) for x in out)).tobytes())
                self.sink.flush()
            except (OSError, ValueError):
                break
            at += .01
            time.sleep(max(0, at - time.monotonic()))
        self.stop()

    def console(self):
        """The two pulses of the NES: the first note alone, the others in turn, 60 times a second."""
        synth, at, frame, age, before = nes.Synth(), time.monotonic(), 0, 0, None
        while self.alive and not self.idle():
            notes, chip = [69 + 12 * math.log2(f / 440) for f in self.notes], nes.Chip(3)
            for k in range(3):
                if notes:
                    age = age + 1 if notes[0] == before else 0
                    before, frame = notes[0], frame + 1
                    loud = int(nes.ATTACK[min(age, len(nes.ATTACK) - 1)])
                    chip.pulse[0]["note"][k], chip.pulse[0]["loud"][k] = notes[0] + (.25 * math.sin(age * .63) if age > 15 and not self.glide else 0), loud
                    if notes[1:]:
                        chip.pulse[1]["note"][k], chip.pulse[1]["loud"][k] = notes[1 + frame % (len(notes) - 1)], loud
                        chip.pulse[1]["duty"][k] = 2
                else:
                    before = None
            try:
                self.sink.write((np.clip(synth.render(chip), -1, 1) * 28000).astype(np.int16).tobytes())
                self.sink.flush()
            except (OSError, ValueError):
                break
            at += .05
            time.sleep(max(0, at - time.monotonic()))
        self.stop()

    def plain(self):
        """What bare() would sound like: a square wave, the held notes in turn."""
        i, phase, block, at = 0, 0.0, RATE * 15 // 1000, time.monotonic()
        while self.alive and not self.idle():
            notes, out = self.notes, array.array("h", bytes(2 * block))
            if notes:
                step = round(notes[i % len(notes)]) / RATE
                i += 1
                for k in range(block):                              # the edges are softened, as in music.play()
                    y = 1.0 if phase < .5 else -1.0
                    for p, sign in ((phase, 1), ((phase + .5) % 1, -1)):
                        if p < step:
                            y -= sign * (1 - p / step) ** 2
                        elif p > 1 - step:
                            y += sign * (1 + (p - 1) / step) ** 2
                    out[k] = int(y * 20000)
                    phase = (phase + step) % 1
            try:
                self.sink.write(out.tobytes())
                self.sink.flush()
            except (OSError, ValueError):
                break
            at += .015
            time.sleep(max(0, at - time.monotonic()))
        self.stop()

    def bare(self):
        i, now = 0, 0
        tone = lambda hz: os.write(self.fd, struct.pack("llHHi", 0, 0, 0x12, 2, hz))
        while self.alive and not self.idle():
            notes = self.notes
            want = round(notes[i % len(notes)]) if notes else 0
            i += 1
            if want != now:
                tone(want); now = want
            time.sleep(.015)
        tone(0)
        os.close(self.fd)
        self.alive = False

    def stop(self):
        self.alive = False
        if self.sink:
            try:
                self.sink.close()
            except (OSError, ValueError):
                pass


def sinks():
    """Where the headphone modes can play: {name: what a person calls it}. Asked anew each time, as they come and go."""
    try:
        found = subprocess.run(["pactl", "-f", "json", "list", "sinks"], capture_output=True, timeout=3, check=True).stdout
        return {x["name"]: x.get("description") or x["name"] for x in json.loads(found)}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return {}


class Talker:
    def __init__(self):
        self.lock, self.voice_lock = threading.Lock(), threading.Lock()
        self.procs, self.what, self.job, self.voice = [], None, 0, None
        self.control, self.top, self.shape = None, 10, {}
        self.stream, self.ear, self.judge, self.gain = None, None, None, CLEAN
        self.eq = load_eq()
        self.lights = lights.Lights() if lights else None
        self.waiting = queue.Queue(3)
        self.notices = notices.Notices(self.hear)
        self.settings = {"lights": False, "notices": False, "whole": False, "from": "22:00", "to": "09:00", "voice": "tetiana", "gain": CLEAN, "scale": 1, "out": "beeper", "sink": ""}
        try:
            self.settings |= {k: v for k, v in json.loads((HERE / "settings.json").read_text()).items() if k in self.settings}
            if self.settings["scale"] != 2:
                self.settings["gain"] = NEW_GAIN[round(clamp(self.settings["gain"], 1, 10, 5)) - 1]
        except (OSError, ValueError, AttributeError):
            pass
        self.settings["scale"] = 2
        self.apply()
        self.keys, self.keys_out, self.seq, self.alarm, self.ringing = None, None, 0, None, False

    def wav16k(self, text, who, speed, tune=None, band=False):
        """Text -> 16 kHz mono samples, spoken or sung."""
        if tune and (who not in VOICES or not PiperVoice):
            raise RuntimeError("Праска співати не вміє. Вибери живий голос")
        if who in VOICES and PiperVoice and MODEL.exists():
            with self.voice_lock:
                if not self.voice:
                    voice = PiperVoice.load(MODEL)
                    voice.session = sing.open_with_timing(MODEL)
                    self.voice = voice
                chunks = list(self.voice.synthesize(text, SynthesisConfig(
                    speaker_id=VOICES[who], length_scale=1.1 if tune else 1.1 / speed,
                    sentence_silence=0 if tune else 0.25), include_alignments=bool(tune)))
            rate = chunks[0].sample_rate if chunks else RATE
            if tune:
                notes, where = music.melody(tune, speed, -2 if who == "mykyta" else -1)
                sung, clock = sing.sing(chunks, notes, rate)
                raw = sung.tobytes()
            else:
                raw = b"".join(c.audio_int16_bytes for c in chunks)
            fmt = ["-f", "s16le", "-ac", "1", "-ar", str(rate)]
        elif shutil.which("espeak-ng"):
            raw = subprocess.run(["espeak-ng", "-v", "uk", "-s", str(int(130 * speed)), "--stdout"],
                                 input=text.encode(), stdout=subprocess.PIPE, check=True).stdout
            fmt = []
        else:
            raise RuntimeError("Нема чим говорити: запусти ./setup.sh")
        voice = subprocess.run(["ffmpeg", "-loglevel", "error", *fmt, "-i", "-", "-f", "s16le", "-ac", "1",
                                "-ar", str(RATE), "-"], input=raw, stdout=subprocess.PIPE, check=True).stdout
        if not (tune and band):
            return voice
        x = np.frombuffer(voice, np.int16) / 30000
        behind = music.band(tune, clock, where, speed, len(x) / RATE)
        mix = np.pad(x, (0, len(behind) - len(x))) * .75 + behind * .22
        return (mix / np.abs(mix).max() * 30000).astype(np.int16).tobytes()

    def adjust(self, gain, shape=None):
        """Turn the knobs of whatever is playing now."""
        if shape is not None:
            self.shape = {k: clamp(shape.get(k), *SHAPE[k]) for k in SHAPE}
        self.gain = gain
        if self.control is None:
            return
        volume, crush = KNOB[min(self.top, round(gain)) - 1]
        gains = (self.eq["gains"] if self.eq["on"] else [0] * 8) if "eq" in features() else ()
        try:
            os.write(self.control, (" ".join(f"{x:.4f}" for x in (volume, crush, *self.shape.values(), *gains)) + "\n").encode())
        except OSError:                                             # full or already closed: the next one will do
            pass

    def play(self, what, source, gain, out, live=False, stock=150, shape=None):
        """source: bytes to say, a running process to repeat, or None to feed it by hand (live)."""
        if out == "nes":                                            # the sound is ready, it needs the cleaner method
            out = "fast" if "fast" in features() else "beeper"
        if out == "fast" and "fast" not in features():
            raise RuntimeError("Для смарт 2 запусти ./setup.sh ще раз")
        cmd = [str(HERE / "beeper")] + (["--live"] if live else [])
        volume, crush = KNOB[round(gain) - 1]
        fds = ()
        if "control" in features():
            far, self.control = os.pipe()
            os.set_blocking(self.control, False)
            fds = (far,)
            self.adjust(gain, shape or {"stock": stock})
        env = os.environ | {"BEEPER_CONTROL": str(fds[0] if fds else -1),
                            "BEEPER_METHOD": "fast" if out == "fast" else "", "BEEPER_VOLUME": str(volume), "BEEPER_CRUSH": str(crush), "BEEPER_STOCK": str(stock),
                            "BEEPER_BODY": os.environ.get("BEEPER_BODY", "1")}         # headphones only: like a beeper in a case
        piped = source.stdout if live and source else subprocess.PIPE
        procs = [source] if live and source else []
        if out in ("beeper", "fast"):
            p = subprocess.Popen(cmd, stdin=piped, stderr=subprocess.PIPE, env=env, pass_fds=fds)
        else:       # the same sound chain, but into headphones
            p = subprocess.Popen(cmd + ["--dry", "/dev/stdout"], stdin=piped, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                                 pass_fds=fds)
            sink = self.settings["sink"]
            where = [f"--device={sink}"] if sink and sink in sinks() else []         # unplugged: wherever the system plays
            procs.append(subprocess.Popen(["paplay", *where, "--raw", "--volume=65536", "--rate=" + next((x[5:] for x in features() if x.startswith("rate=")), "33144"), "--format=s16le", "--channels=1", f"--latency-msec={max(40, stock)}"],
                                          stdin=p.stdout))
            p.stdout.close()
        procs.append(p)
        for fd in fds:
            os.close(fd)
        self.procs, self.what = procs, what
        if live:
            if source:
                source.stdout.close()
        else:
            threading.Thread(target=self.feed, args=(p, source), daemon=True).start()
        time.sleep(.15)
        if p.poll() not in (None, 0):
            err = p.stderr.read().decode(errors="replace").strip()
            err = "Ця материнка заповільна для смарт 2" if "too slow" in err else err
            self.kill()
            raise RuntimeError("Пищик не пускає. Запусти ./setup.sh ще раз" if "ports" in err else err or "beeper впав")

    @staticmethod
    def script(name, *args, **kw):
        return subprocess.Popen([sys.executable, str(HERE / name), *args], **kw)

    @staticmethod
    def feed(p, data):
        try:
            p.stdin.write(data)
            p.stdin.close()
        except (BrokenPipeError, ValueError):
            pass

    def apply(self):
        q = self.settings
        if self.lights:
            self.lights.on = bool(q["lights"])
        self.notices.set(bool(q["notices"]), bool(q["whole"]), (str(q["from"]), str(q["to"])))

    def change(self, q):
        """New settings from the page; only the known ones."""
        good = {"lights": bool, "notices": bool, "whole": bool, "from": clock, "to": clock, "gain": lambda g: clamp(g, 1, 10, CLEAN),
                "voice": lambda v: v if v in VOICES else "tetiana", "out": lambda o: o if o in ("fast", "nes", "headphones", "nes-headphones") else "headphones" if o == "driver-headphones" else "beeper",
                "sink": lambda n: n if n in sinks() else ""}
        was = self.settings["sink"]
        self.settings |= {k: f(q[k]) for k, f in good.items() if k in q}
        if self.settings["sink"] != was:
            self.keys_out = None                                    # the piano opens its sound again, on the new one
        fresh = HERE / "settings.json.new"
        fresh.write_text(json.dumps(self.settings))
        fresh.replace(HERE / "settings.json")
        self.apply()
        if self.lights and not self.settings["lights"]:
            self.lights.stop()

    def hear(self, text):
        try:
            self.waiting.put_nowait(text)
        except queue.Full:                                          # a flood: the rest is not worth hearing
            pass

    def announce(self):
        """Say the notifications one by one, never over something that is playing."""
        while True:
            text, end = self.waiting.get(), time.monotonic() + 20
            while (self.state() or self.ringing) and time.monotonic() < end:
                time.sleep(.3)
            if self.state() or self.ringing or not self.settings["notices"]:
                continue
            try:
                self.say(text, self.settings["voice"], 1, self.settings["gain"], self.settings["out"])
            except (RuntimeError, OSError, subprocess.CalledProcessError):
                print("Сповіщення не прочиталось", flush=True)      # its words stay out of the log

    def listen(self, on):
        """Live: let the computer's own sound turn the knobs."""
        if self.ear and (not on or self.ear.poll() is not None):
            self.ear.terminate()
            self.ear = self.judge = None
        if on and not self.ear and adapt:
            self.ear = subprocess.Popen(["parec", "-d", "@DEFAULT_MONITOR@", "--format=s16le", f"--rate={RATE}", "--channels=2", "--latency-msec=40"],
                                        stdout=subprocess.PIPE)
            self.judge = adapt.Judge()
            threading.Thread(target=self.follow, args=(self.ear, self.judge), daemon=True).start()

    def follow(self, ear, judge):
        size = adapt.HOP * 4
        while len(data := ear.stdout.read(size)) == size:
            if judge.feed(np.frombuffer(data, np.int16).reshape(-1, 2) / 32768):
                with self.lock:
                    if self.ear is not ear:
                        break
                    self.adjust(self.gain, self.shape | judge.knobs)
        ear.stdout.close()
        ear.wait()

    def kill(self):
        self.listen(False)
        if self.lights:
            self.lights.stop()
        if self.keys:
            self.keys.stop()
            self.keys = None
        for p in self.procs:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for p in self.procs:
            try:
                p.wait(1)
            except subprocess.TimeoutExpired:
                p.kill()
        self.procs, self.what = [], None
        if self.stream:
            self.stream.close()
            self.stream = None
        if self.control is not None:
            os.close(self.control)
        self.control, self.top = None, 10

    def say(self, text, who, speed, gain, out, tune=None, band=False):
        if out in BARE:
            raise RuntimeError("Звичайний біп слів не вміє, лише ноти. Увімкни смарт")
        text = speakable(text)
        if not text.strip(" .,!?:;'—-"):
            raise RuntimeError("Він мовчить, бо казати нічого")
        if out in CHIPS and nes:
            return self.perform(lambda: nes.sampled(self.wav16k(text, who, speed, tune, band)), text, gain, out, shape=SONG)
        return self.perform(lambda: self.wav16k(text, who, speed, tune, band), text, gain, out)

    def concert(self, tune, speed, drums, gain, out, minus=False):
        if not music:
            raise RuntimeError("Для музики потрібен повний ./setup.sh")
        if out in BARE and (minus or tune.startswith(("song:", "fx:", "nes:"))):
            raise RuntimeError("Звичайний біп такого не вміє, вибери смарт")
        if tune.startswith("nes:"):                                 # always by the chip, whatever plays it
            if tune not in cartridge.names():
                raise RuntimeError("Нема такого картриджа")
            return self.perform(lambda: nes.play(tune, speed, drums != "none", minus, lambda text, who: self.wav16k(speakable(text), who, 1)).tobytes(), cartridge.names()[tune], gain, out, shape=CHIP)
        if tune in effects.names():
            # an alert should amuse the room, not frighten the street
            old = nes.sampled if out in CHIPS else bytes
            return self.perform(lambda: old(effects.play(tune, lambda text: self.wav16k(text.lower(), "tetiana" if tune in ("fx:alert-phone", "fx:alert-cat", "fx:alert-cat-clear") else "mykyta", 1))),
                                effects.names()[tune], gain, out, top=8 if tune.startswith("fx:alert") else 10)
        if tune.startswith("song:"):
            if tune not in songs.names():
                raise RuntimeError("Нема такої пісні")
            if out in CHIPS:
                return self.perform(lambda: nes.covered(songs.play(tune, speed, minus)), songs.names()[tune], gain, out, shape=CHIP)
            return self.perform(lambda: songs.play(tune, speed, minus), songs.names()[tune], gain, out, shape=SONG)
        if out in CHIPS:
            music.check(tune)
            return self.perform(lambda: nes.play(tune, speed, drums != "none", minus).tobytes(), music.names()[tune], gain, out, shape=CHIP)
        if minus:
            music.check(tune)
            return self.perform(lambda: music.alone(tune, speed).tobytes(), music.names()[tune], gain, out)
        music.check(tune)
        if out == "driver":
            check_driver()
        return self.perform(lambda: concert(tune, speed, drums), music.names()[tune], gain, out,
                            lambda: music.arrange_tones(tune, speed, drums), shape=PLAIN if out in BARE else None)

    def picture(self, rgb, gain, out):
        if not sstv:
            raise RuntimeError("Для картинок потрібен повний ./setup.sh")
        if out in BARE:
            raise RuntimeError("Картинку передає лише смарт")
        return self.perform(lambda: sstv.encode(rgb).tobytes(), "", min(gain, CLEAN), out, top=CLEAN)     # louder spoils the colours

    def chirp(self, text, gain, out):
        if not chirp:
            raise RuntimeError("Для цього потрібен свіжий ./setup.sh")
        if out in BARE:
            raise RuntimeError("Текст передає лише смарт")
        return self.perform(lambda: chirp.encode(text), "", gain, out, top=8)

    def ghost(self, rgb, gain, out):
        if out in BARE or not effects:
            raise RuntimeError("Картинку грає лише смарт")
        if len(rgb) != 320 * 240 * 3:
            raise RuntimeError("Картинка не того розміру")
        plain = {"low": 60, "high": 7800, "mid": 0, "even": 0}
        return self.perform(lambda: effects.ghost(rgb), "", gain, out, top=CLEAN, shape=plain)

    def sweep(self, gain, out):
        if out in BARE or not music:
            raise RuntimeError("Для пошуку місця потрібен смарт")
        return self.perform(lambda: music.sweep().tobytes(), "", gain, out)

    def compare(self, band, gain, out):
        if out in BARE or not effects or "eq" not in features():
            raise RuntimeError("Для вирівнювання потрібен смарт і свіжий ./setup.sh")
        plain = {"low": 60, "high": 7800, "mid": 0, "even": 0}      # nothing but the equalizer may change the loudness
        return self.perform(lambda: effects.compare(band, BANDS), "", gain, out, top=CLEAN, shape=plain)

    def set_eq(self, on, gains, gain):
        self.eq = {"on": on, "gains": [clamp(g, -15, 6, 0) for g in gains][:8] + [0] * (8 - len(gains))}
        fresh = HERE / "eq.json.new"
        fresh.write_text(json.dumps(self.eq))
        fresh.replace(HERE / "eq.json")
        self.adjust(gain)

    def press(self, notes, glide, seq, gain, out):
        with self.lock:
            if seq < self.seq and self.seq - seq < 1000:            # a late message: the hand has moved on
                return
            self.seq = seq
            if not self.keys or not self.keys.alive or self.keys_out != out:
                if not notes:
                    return
                self.kill()
                self.job += 1
                if out == "driver":
                    check_driver()
                    self.keys = Keys(None, os.open(DEVICE, os.O_WRONLY))
                else:
                    self.play("keys", None, gain, out, live=True, stock=70 if out in CHIPS else 30, shape=CHIP | {"stock": 70} if out in CHIPS else PLAIN | {"stock": 30} if out in BARE else None)
                    self.keys = Keys(self.procs[-1].stdin, chip=out in CHIPS, plain=out in BARE)
                self.keys_out = out
            self.keys.hold(notes, glide)

    def set_alarm(self, clock, what):
        """clock "07:30" or None; what: keyword arguments for ring()"""
        if not clock:
            self.alarm = None
            return
        hour, minute = map(int, clock.split(":"))
        now = datetime.datetime.now()
        at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if at <= now:
            at += datetime.timedelta(days=1)
        self.alarm = {"at": at, "what": what}

    def watch(self):
        while True:
            time.sleep(.5)
            alarm, now = self.alarm, datetime.datetime.now()
            if alarm and now >= alarm["at"]:
                self.alarm = None
                if now - alarm["at"] < datetime.timedelta(minutes=30):      # the computer may have been asleep
                    self.ring(**alarm["what"])

    def ring(self, tune, text, voice):
        """Louder each time, until stopped or for ten minutes."""
        self.ringing, end, gain = True, time.monotonic() + 600, 4
        try:
            while self.ringing and time.monotonic() < end:
                gain = min(10, gain + 2)
                try:
                    if text:
                        self.say(text, voice, 1, gain, "beeper")
                    else:
                        self.concert(tune, 1, "all", gain, "beeper")
                except (RuntimeError, OSError, subprocess.CalledProcessError):
                    self.concert(tune if music and tune in music.names() else "anthem", 1, "all", gain, "driver")
                job = self.job
                while self.ringing and self.job == job and self.state() and time.monotonic() < end:
                    time.sleep(.1)
                if self.job != job:                                 # someone is awake and pressed something
                    break
                time.sleep(.7)
        except (RuntimeError, OSError) as e:
            print("Будильник не зміг:", e, flush=True)
        finally:
            self.ringing = False

    def perform(self, make, said, gain, out, make_tones=None, top=10, shape=None):
        with self.lock:
            self.kill()
            self.job += 1
            job = self.job
        data = make()
        line = make_tones() if out == "driver" else None
        with self.lock:
            if job != self.job:             # stopped or replaced while thinking
                return {"mouth": [], "said": ""}
            self.kill()
            if line:
                self.procs, self.what = [self.script("beep.py", stdin=subprocess.PIPE)], "say"
                self.feed(self.procs[0], "".join(f"{hz:.1f} {s:.5f}\n" for hz, s in line).encode())
            else:
                self.play("say", data, min(gain, top), out, shape=shape)
                self.top = top
            if self.lights:
                self.lights.play(data)
        return {"mouth": mouth(data), "said": said}

    def live(self, gain, out, shape, voices, drums, minus=False, auto=False):
        if out in BARE:
            check_driver()
        with self.lock:
            self.kill()
            self.job += 1
            if out in BARE:                                     # plain beeps can only hum along
                self.procs, self.what = [self.script("ear.py", "--follow", "--voices", str(voices),
                                                     *([] if drums else ["--no-drums"]), stdout=subprocess.DEVNULL)], "live"
                return
            source = subprocess.Popen(["parec", "-d", "@DEFAULT_MONITOR@", "--format=s16le", f"--rate={RATE}",
                                       f"--channels={2 if minus or out in CHIPS else 1}", "--latency-msec=40"], stdout=subprocess.PIPE)
            heard = source
            if minus:
                source = self.script("minus.py", stdin=heard.stdout, stdout=subprocess.PIPE)
                heard.stdout.close()
            before = [heard] if minus else []
            if out in CHIPS:
                raw, before = source, [heard, source] if minus else [heard]
                source = self.script("nes.py", *([] if minus else ["--stereo"]), stdin=raw.stdout, stdout=subprocess.PIPE)
                raw.stdout.close()
                if auto:
                    shape, auto = CHIP | {"stock": shape.get("stock")}, False        # the chip listens for itself
                shape = shape | {"stock": max(120, clamp(shape.get("stock"), *SHAPE["stock"]))}
            try:
                self.play("live", source, gain, "nes" if out in CHIPS else out if out == "fast" else "beeper", live=True, shape=shape)      # never into headphones: it would echo
            except BaseException:
                heard.terminate()
                raise
            self.procs = before + self.procs
            if self.lights:
                self.lights.follow("@DEFAULT_MONITOR@")
            self.listen(auto)

    def tune_in(self, key, gain, out, minus=False):
        if out in BARE:
            raise RuntimeError("Радіо грає лише смарт")
        if key not in radio.names():
            raise RuntimeError("Нема такої станції")
        with self.lock:
            self.kill()
            self.job += 1
            job = self.job
            stream = self.stream = radio.Stream(key, minus or out in CHIPS)
        heard = stream.wait()
        with self.lock:
            if job != self.job:                                     # stopped or replaced while connecting
                stream.close()
                return False
            if not heard:
                self.kill()
                raise RuntimeError(f"{stream.name} мовчить. Перевір інтернет або посилання на потік")
            source, first, more = stream.proc.stdout, stream.first, []
            if minus:
                more.append(self.script("minus.py", stdin=subprocess.PIPE, stdout=subprocess.PIPE))
            if out in CHIPS:
                more.append(self.script("nes.py", *([] if minus else ["--stereo"]), stdin=more[0].stdout if more else subprocess.PIPE, stdout=subprocess.PIPE))
            if more:
                threading.Thread(target=self.pour, args=(first, source, more[0].stdin), daemon=True).start()
                if more[1:]:
                    more[0].stdout.close()
                source, first = more[-1].stdout, b""
            try:
                self.play("radio", None, gain, out, live=True, shape=(CHIP if out in CHIPS else TALK if stream.talk else SONG) | {"stock": radio.STOCK})
            except BaseException:
                self.kill()
                for p in more:
                    p.kill()
                raise
            sink = self.procs[-1].stdin
            self.procs += [stream.proc, *more]
            step = self.lights.steps(self.lights.turn) if self.lights else None
            tell = lambda piece: step(piece) if step and self.lights.on and lights.allowed() else None
            threading.Thread(target=radio.relay, args=(first, source, sink, tell), daemon=True).start()
        return True

    @staticmethod
    def pour(first, source, sink):
        try:
            sink.write(first)
            while data := source.read(4096):
                sink.write(data)
                sink.flush()
        except (OSError, ValueError):
            pass
        try:
            sink.close()
        except (OSError, ValueError):
            pass

    def stop(self):
        self.ringing = False
        with self.lock:
            self.job += 1
            self.kill()

    def state(self):
        busy = bool(self.procs) and any(p.poll() is None for p in self.procs)
        return self.what if busy else None


talker = Talker()
threading.Thread(target=talker.watch, daemon=True).start()
threading.Thread(target=talker.announce, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def own_host(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        if not self.own_host():
            return self.reply(403, {"error": "no"})
        if self.path == "/":
            names = json.dumps(music.names() | cartridge.names() | songs.names() | effects.names() if music else {}, ensure_ascii=False).replace("<", "\\u003c")
            page = (HERE / "index.html").read_text().replace("%TOKEN%", TOKEN).replace("{/*TUNES*/}", names).replace("[/*SIGNALS*/]", json.dumps(list(effects.SIGNALS) if effects else [])).replace("{/*RADIO*/}", json.dumps(radio.names(), ensure_ascii=False).replace("<", "\\u003c")).replace("{/*SET*/}", json.dumps(talker.settings)).replace("{/*EQ*/}", json.dumps(talker.eq))
            return self.reply(200, page.encode(), "text/html")
        if self.path.startswith("/midi/") and effects and self.path[6:].removesuffix(".mid") in effects.SIGNALS:
            return self.reply(200, effects.midi(self.path[6:].removesuffix(".mid")), "audio/midi")
        if self.path == "/sinks":
            return self.reply(200, sinks())
        if self.path == "/state":
            a, air, judge = talker.alarm, talker.stream, talker.judge
            return self.reply(200, {"busy": talker.state(), "gain": talker.gain, "adjustable": "control" in features(), "eq": "eq" in features(),
                                    "fast": "fast" in features(), "ringing": talker.ringing,
                                    "lamps": bool(lights) and lights.allowed(), "notices": talker.notices.alive(),
                                    "auto": judge and {"hears": judge.hears, "shape": judge.knobs}, "canauto": bool(adapt),
                                    "station": air and air.key, "title": air.title if air else "",
                                    "alarm": a and a["at"].strftime("%H:%M")})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not self.own_host() or not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN) \
                or size > (40_000_000 if self.path.startswith("/song?") else 400000):
            return self.reply(403, {"error": "Не твій пищик. Онови сторінку"})
        try:
            if self.path.startswith("/song?"):
                if not songs:
                    raise RuntimeError("Для пісень потрібен повний ./setup.sh")
                return self.reply(200, {"tunes": songs.add(urllib.parse.unquote(self.path.split("?", 1)[1]), self.rfile.read(size))})
            q = json.loads(self.rfile.read(size) or b"{}")
            gain = clamp(q.get("gain"), 1, 10, CLEAN)
            out = q.get("out") if q.get("out") in OUTS else "beeper"
            if self.path == "/music":
                return self.reply(200, talker.concert(str(q.get("tune")), clamp(q.get("speed"), .5, 2, 1),
                                                      q.get("drums") if q.get("drums") in ("all", "none") else "intro", gain, out, bool(q.get("minus"))))
            if self.path == "/say":
                return self.reply(200, talker.say(str(q.get("text", ""))[:1000], q.get("voice"),
                                                  clamp(q.get("speed"), .5, 2, 1), gain, out,
                                                  q.get("tune") if music and q.get("tune") in music.names() else None,
                                                  bool(q.get("band"))))
            if self.path == "/picture":
                return self.reply(200, talker.picture(base64.b64decode(str(q.get("rgb", ""))), gain, out))
            if self.path == "/midi":
                if not music:
                    raise RuntimeError("Для MIDI потрібен повний ./setup.sh")
                return self.reply(200, {"tunes": music.add_midi(str(q.get("name")), base64.b64decode(str(q.get("data", ""))))})
            if self.path == "/compare":
                return self.reply(200, talker.compare(int(clamp(q.get("band"), 0, 7, 0)), gain, out))
            if self.path == "/forget":
                tune = str(q.get("tune"))
                if music and tune in songs.names():
                    (songs.DIR / tune.removeprefix("song:")).unlink()
                elif music and tune in music.midi_files():
                    (music.MIDI_DIR / tune.split(":", 2)[2]).unlink()
                else:
                    raise RuntimeError("Нема такої пісні")
                return self.reply(200, {"tunes": list(music.names() | cartridge.names() | songs.names() | effects.names())})
            if self.path == "/radio":
                return self.reply(200, {"on": talker.tune_in(str(q.get("station")), gain, out, bool(q.get("minus")))})
            if self.path == "/station":
                key = radio.forget(str(q["forget"])) if q.get("forget") else radio.add(q.get("name") or "", q.get("url"))
                return self.reply(200, {"key": key, "stations": radio.names()})
            if self.path == "/chirp":
                return self.reply(200, talker.chirp(str(q.get("text", ""))[:300], gain, out))
            if self.path == "/ghost":
                return self.reply(200, talker.ghost(base64.b64decode(str(q.get("rgb", ""))), gain, out))
            if self.path == "/settings":
                talker.change(q)
                return self.reply(200, {"ok": True})
            if self.path == "/sweep":
                return self.reply(200, talker.sweep(gain, out))
            if self.path == "/keys":
                notes = [clamp(n, 60, 5000, 440) for n in list(q.get("notes") or [])[:6]]
                talker.press(notes, bool(q.get("glide")), int(clamp(q.get("seq"), 0, 1e15, 0)), gain, out)
            elif self.path == "/alarm":
                tune = q.get("tune") if music and q.get("tune") in music.names() else "anthem"
                talker.set_alarm(q.get("at"), {"tune": tune, "text": str(q.get("text") or "")[:1000], "voice": q.get("voice")})
            elif self.path == "/live":
                talker.live(gain, out, q.get("shape") or {}, round(clamp(q.get("voices"), 1, 3, 1)), bool(q.get("drums", True)), bool(q.get("minus")), bool(q.get("auto")))
            elif self.path == "/eq":
                with talker.lock:
                    talker.set_eq(bool(q.get("on")), list(q.get("gains") or []), gain)
            elif self.path == "/adjust":
                with talker.lock:
                    shape = q.get("shape") if talker.what == "live" and talker.control is not None else None
                    if shape:
                        chip = q.get("out") in CHIPS
                        talker.listen(bool(q.get("auto")) and not chip)
                        if chip and q.get("auto"):
                            shape = CHIP | {"stock": max(120, clamp(shape.get("stock"), *SHAPE["stock"]))}
                        elif talker.ear:                              # by itself: only the delay is still turned by hand
                            shape = talker.shape | {"stock": shape.get("stock")}
                    talker.adjust(gain, shape or None)
            elif self.path == "/stop":
                talker.stop()
            else:
                return self.reply(404, {"error": "not found"})
            self.reply(200, {"ok": True})
        except (RuntimeError, OSError, subprocess.CalledProcessError, ValueError) as e:
            self.reply(500, {"error": str(e)})

    def log_message(self, *args):
        pass


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    server.daemon_threads = True
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    url = f"http://127.0.0.1:{PORT}"
    print(f"Говорілка: {url}  (Ctrl-C зупиняє)", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        talker.stop()


main()
