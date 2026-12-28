"""Internet radio: which stations there are, and a stream that turns into sound for the beeper."""
import collections, hashlib, json, re, select, subprocess, threading, time, urllib.parse
from pathlib import Path

RATE, CHUNK = 16000, 1280                       # 40 ms of 16-bit mono
MINE = Path(__file__).resolve().parent / "stations.json"
STOCK = 300                                     # ms that the beeper program keeps

# key: (name, address, is it mostly talk)
STATIONS = {
    "hit": ("Хіт FM", "https://online.hitfm.ua/HitFM", False),
    "hit-ua": ("Хіт FM: українські", "https://online.hitfm.ua/HitFM_Ukr", False),
    "lux": ("Люкс FM", "https://icecastdc.luxnet.ua/lux_mp3_128", False),
    "nashe": ("Наше радіо", "https://online.nasheradio.ua/NasheRadio", False),
    "melodia": ("Мелодія FM", "https://online.melodiafm.ua/MelodiaFM", False),
    "kiss": ("Kiss FM", "https://online.kissfm.ua/KissFM", False),
    "kiss-ua": ("Kiss FM: українське", "https://online.kissfm.ua/KissFM_Ukr", False),
    "roks": ("Радіо Рокс", "https://online.radioroks.ua/RadioROKS", False),
    "roks-ua": ("Рокс: українське", "https://online.radioroks.ua/RadioROKS_Ukr", False),
    "roks-hard": ("Рокс: важке", "https://online.radioroks.ua/RadioROKS_HardnHeavy", False),
    "roks-slow": ("Рокс: балади", "https://online.radioroks.ua/RadioROKS_Ballads", False),
    "kpop": ("K-pop", "https://online.radioplayer.ua/KpopRadio", False),
    "relax": ("Радіо Релакс", "https://online.radiorelax.ua/RadioRelax", False),
    "xmas": ("Релакс: Різдво", "https://online.radiorelax.ua/RadioRelax_Christmas", False),
    "jazz": ("Радіо Джаз", "https://online.radiojazz.ua/RadioJazz", False),
    "classic": ("Класик радіо", "https://online.classicradio.ua/ClassicRadio", False),
    "lounge": ("Lounge FM", "https://cast.mediaonline.net.ua/loungefm320", False),
    "ur1": ("Українське радіо", "http://91.218.213.49:8000/ur1-mp3", True),
    "nv": ("Радіо НВ", "https://online-radio.nv.ua/radionv.mp3", True),
    "hromadske": ("Громадське радіо", "http://91.218.212.67:8000/stream-ps-hi", True),
    "soma-spy": ("SomaFM: шпигунське", "https://ice1.somafm.com/secretagent-128-mp3", False),
    "soma-hack": ("SomaFM: хакерське", "https://ice1.somafm.com/defcon-128-mp3", False),
    "soma-salad": ("SomaFM: спокійне", "https://ice1.somafm.com/groovesalad-128-mp3", False),
}


def mine():
    try:
        return {str(k): (str(v[0]), address(v[1]), False) for k, v in json.loads(MINE.read_text()).items()}
    except (OSError, ValueError, AttributeError, TypeError, IndexError, RuntimeError):
        return {}


def names():
    return {k: v[0] for k, v in (STATIONS | mine()).items()}


def address(url):
    url = str(url).strip()
    try:
        parts = urllib.parse.urlsplit(url)
        good = parts.scheme in ("http", "https") and parts.hostname and len(url) < 600 and not re.search(r"\s", url)
    except ValueError:
        good = False
    if not good:
        raise RuntimeError("Треба посилання на потік, що починається з http")
    return url


def save(stations):
    fresh = MINE.with_suffix(".json.new")
    fresh.write_text(json.dumps({k: v[:2] for k, v in stations.items()}, ensure_ascii=False))
    fresh.replace(MINE)


def add(name, url):
    url = address(url)
    name = " ".join(str(name).split())[:60] or urllib.parse.urlsplit(url).hostname
    key = "my-" + hashlib.sha256(url.encode()).hexdigest()[:12]
    save(mine() | {key: (name, url, False)})
    return key


def forget(key):
    left = mine()
    if key not in left:
        raise RuntimeError("Нема такої станції")
    del left[key]
    save(left)


class Stream:
    """ffmpeg reads the station; the first seconds come at once and stay here as a reserve against a bad network."""
    def __init__(self, key, stereo=False):
        self.name, url, self.talk = (STATIONS | mine())[key]
        self.key, self.title, self.first = key, "", b""
        self.proc = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "verbose", "-rw_timeout", "10000000",
             "-protocol_whitelist", "http,https,httpproxy,tcp,tls,crypto,hls", "-reconnect", "1", "-reconnect_streamed", "1",
             "-reconnect_on_network_error", "1", "-reconnect_delay_max", "8", "-i", url, "-vn", "-f", "s16le",
             "-ac", "2" if stereo else "1", "-ar", str(RATE), "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        threading.Thread(target=self.gossip, daemon=True).start()

    def gossip(self):
        """What is on now: some stations send it along with the sound."""
        for row in self.proc.stderr:
            found = re.search(rb"StreamTitle\s*: ?(.*)", row)
            if found:
                self.title = " ".join(found[1].decode(errors="replace").strip(" -\r\n").split())[:120]

    def wait(self, seconds=12):
        """-> did any sound come in time"""
        if select.select([self.proc.stdout], [], [], seconds)[0]:
            self.first = self.proc.stdout.read(CHUNK)
        return bool(self.first)

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()


def relay(first, source, sink, tell):
    """Pass the sound on at the speed it is played, with up to half a minute in reserve.
    tell(chunk) hears each piece at about the moment when the beeper plays it."""
    pieces, ready, over = collections.deque([first]), threading.Condition(), [False]

    def read():
        rest = b""
        try:
            while data := source.read(CHUNK):
                rest += data
                while len(rest) >= CHUNK:
                    with ready:
                        while len(pieces) > 750 and not over[0]:
                            ready.wait(1)
                        if over[0]:
                            return
                        pieces.append(rest[:CHUNK])
                        ready.notify_all()
                    rest = rest[CHUNK:]
        except (OSError, ValueError):
            pass
        finally:
            with ready:
                over[0] = True
                ready.notify_all()

    threading.Thread(target=read, daemon=True).start()
    behind, at = collections.deque(), time.monotonic()
    try:
        while True:
            with ready:
                while not pieces and not over[0]:
                    ready.wait(1)
                if not pieces:
                    return
                piece = pieces.popleft()
                ready.notify_all()
            at = max(at + len(piece) / 2 / RATE, time.monotonic() - .5)
            time.sleep(max(0, at - time.monotonic()))
            sink.write(piece)
            sink.flush()
            behind.append(piece)
            if len(behind) > STOCK // 40:
                tell(behind.popleft())
    except (OSError, ValueError):                                   # the beeper was told to stop
        pass
    finally:
        with ready:
            over[0] = True
            ready.notify_all()
        try:
            sink.close()
        except (OSError, ValueError):
            pass
