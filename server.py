#!/usr/bin/env python3
"""Говорілка: a tiny local web page that makes the motherboard beeper talk.

Start with ./govorylka.sh. Listens on 127.0.0.1 only; every command needs the token
from the page, so other sites open in the browser cannot make the computer swear.
"""
import array, functools, json, os, secrets, shutil, signal, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from words import speakable

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", 7777))
TOKEN = secrets.token_urlsafe(24)
VOICES = {"lada": 0, "mykyta": 1, "tetiana": 2}
MODEL = HERE / "piper/voice/uk.onnx"
RATE, OUT_RATE = 16000, 33144
OUTS = ("beeper", "driver", "headphones")
DEVICE = os.environ.get("BEEP_DEVICE", "/dev/input/by-path/platform-pcspkr-event-spkr")

try:
    from piper_tts import PiperVoice, SynthesisConfig
    import music, sing
except ImportError:
    PiperVoice = music = sing = None


@functools.lru_cache(maxsize=4)
def concert(tune, speed, drums):
    return music.play(tune, speed, drums).tobytes()


# the "impudence" knob, 1..10: first real volume, then flattening the wave, which is louder than loud
KNOB = [(.08, 0), (.16, 0), (.3, 0), (.55, 0), (1, 0), (1, 1.5), (1, 3), (1, 5), (1, 9), (1, 20)]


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


class Talker:
    def __init__(self):
        self.lock, self.voice_lock = threading.Lock(), threading.Lock()
        self.procs, self.what, self.job, self.voice = [], None, 0, None

    def wav16k(self, text, who, speed, tune=None):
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
                notes = music.melody(tune, speed, -2 if who == "mykyta" else -1)
                raw = sing.sing(chunks, notes, rate)[0].tobytes()
            else:
                raw = b"".join(c.audio_int16_bytes for c in chunks)
            fmt = ["-f", "s16le", "-ac", "1", "-ar", str(rate)]
        elif shutil.which("espeak-ng"):
            raw = subprocess.run(["espeak-ng", "-v", "uk", "-s", str(int(130 * speed)), "--stdout"],
                                 input=text.encode(), stdout=subprocess.PIPE, check=True).stdout
            fmt = []
        else:
            raise RuntimeError("Нема чим говорити: запусти ./setup.sh")
        return subprocess.run(["ffmpeg", "-loglevel", "error", *fmt, "-i", "-", "-f", "s16le", "-ac", "1",
                               "-ar", str(RATE), "-"], input=raw, stdout=subprocess.PIPE, check=True).stdout

    def play(self, what, source, gain, out, live=False):
        """source: bytes to say or a running process to repeat."""
        cmd = [str(HERE / "beeper")] + (["--live"] if live else [])
        volume, crush = KNOB[round(gain) - 1]
        env = os.environ | {"BEEPER_VOLUME": str(volume), "BEEPER_CRUSH": str(crush)}
        piped = source.stdout if live else subprocess.PIPE
        procs = [source] if live else []
        if out == "beeper":
            p = subprocess.Popen(cmd, stdin=piped, stderr=subprocess.PIPE, env=env)
        else:       # the same sound chain, but into headphones
            p = subprocess.Popen(cmd + ["--dry", "/dev/stdout"], stdin=piped, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            procs.append(subprocess.Popen(["paplay", "--raw", "--volume=65536", f"--rate={OUT_RATE}", "--format=s16le", "--channels=1"],
                                          stdin=p.stdout))
            p.stdout.close()
        procs.append(p)
        self.procs, self.what = procs, what
        if live:
            source.stdout.close()
        else:
            threading.Thread(target=self.feed, args=(p, source), daemon=True).start()
        time.sleep(.15)
        if p.poll() not in (None, 0):
            err = p.stderr.read().decode(errors="replace").strip()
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

    def kill(self):
        for p in self.procs:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for p in self.procs:
            try:
                p.wait(1)
            except subprocess.TimeoutExpired:
                p.kill()
        self.procs, self.what = [], None

    def say(self, text, who, speed, gain, out, tune=None):
        if out == "driver":
            raise RuntimeError("Звичайний біп слів не вміє, лише ноти. Увімкни смарт")
        text = speakable(text)
        if not text.strip(" .,!?:;'—-"):
            raise RuntimeError("Він мовчить, бо казати нічого")
        return self.perform(lambda: self.wav16k(text, who, speed, tune), text, gain, out)

    def concert(self, tune, speed, drums, gain, out):
        if not music:
            raise RuntimeError("Для музики потрібен повний ./setup.sh")
        music.check(tune)
        if out == "driver":
            check_driver()
        return self.perform(lambda: concert(tune, speed, drums), music.names()[tune], gain, out,
                            lambda: music.arrange_tones(tune, speed, drums))

    def perform(self, make, said, gain, out, make_tones=None):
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
                self.play("say", data, gain, out)
        return {"mouth": mouth(data), "said": said}

    def live(self, gain, out):
        if out == "driver":
            check_driver()
        with self.lock:
            self.kill()
            self.job += 1
            if out == "driver":                                     # plain beeps can only hum along
                self.procs, self.what = [self.script("ear.py", "--follow", "--voices", "1", stdout=subprocess.DEVNULL)], "live"
                return
            source = subprocess.Popen(["parec", "-d", "@DEFAULT_MONITOR@", "--format=s16le", f"--rate={RATE}",
                                       "--channels=1", "--latency-msec=40"], stdout=subprocess.PIPE)
            self.play("live", source, gain, "beeper", live=True)      # never into headphones: it would echo

    def stop(self):
        with self.lock:
            self.job += 1
            self.kill()

    def state(self):
        busy = bool(self.procs) and any(p.poll() is None for p in self.procs)
        return self.what if busy else None


talker = Talker()


def clamp(value, low, high, default):
    try:
        return min(high, max(low, float(value)))
    except (TypeError, ValueError):
        return default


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
            names = json.dumps(music.names() if music else {}, ensure_ascii=False).replace("<", "\\u003c")
            page = (HERE / "index.html").read_text().replace("%TOKEN%", TOKEN).replace("{/*TUNES*/}", names)
            return self.reply(200, page.encode(), "text/html")
        if self.path == "/state":
            return self.reply(200, {"busy": talker.state()})
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not self.own_host() or not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN) or size > 20000:
            return self.reply(403, {"error": "Не твій пищик. Онови сторінку"})
        try:
            q = json.loads(self.rfile.read(size) or b"{}")
            gain = clamp(q.get("gain"), 1, 10, 5)
            out = q.get("out") if q.get("out") in OUTS else "beeper"
            if self.path == "/music":
                return self.reply(200, talker.concert(str(q.get("tune")), clamp(q.get("speed"), .5, 2, 1),
                                                      q.get("drums") if q.get("drums") in ("all", "none") else "intro", gain, out))
            if self.path == "/say":
                return self.reply(200, talker.say(str(q.get("text", ""))[:1000], q.get("voice"),
                                                  clamp(q.get("speed"), .5, 2, 1), gain, out,
                                                  q.get("tune") if music and q.get("tune") in music.names() else None))
            if self.path == "/live":
                talker.live(gain, out)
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
