"""The user's own recordings: recordings and tracker music (MOD, XM, S3M, IT). Kept in songs/ as small stereo FLAC, played whole or without the singer."""
import re, subprocess
from pathlib import Path
import numpy as np
import minus

RATE = 16000
DIR = Path(__file__).resolve().parent / "songs"


def names():
    return {"song:" + f.name: f.stem.replace("-", " ").replace("_", " ") for f in sorted(DIR.glob("*.flac"))}


def convert(*args, **kw):
    try:
        return subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *map(str, args)],
                              check=True, capture_output=True, timeout=120, **kw).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise RuntimeError("Не можу прочитати цю пісню")


def add(title, data):
    """-> the song as names() gives it"""
    name = re.sub(r"[^\w-]+", "-", Path(title).stem).strip("-")[:80] or "song"
    DIR.mkdir(exist_ok=True)
    kind = Path(title).suffix.lower()
    kind = kind if re.fullmatch(r"\.\w{1,5}", kind) else ""        # old tracker files are known by it
    raw, fresh = DIR / f".{name}.in{kind}", DIR / f".{name}.new"
    try:
        raw.write_bytes(data)
        convert("-protocol_whitelist", "file", "-i", raw, "-map", "0:a:0", "-map_metadata", "-1", "-t", 900,
                "-ac", 2, "-ar", RATE, "-sample_fmt", "s16", "-f", "flac", fresh)
        fresh.replace(DIR / f"{name}.flac")
    finally:
        raw.unlink(missing_ok=True)
        fresh.unlink(missing_ok=True)
    return {k: v for k, v in names().items() if k == f"song:{name}.flac"}


def play(song, speed, without_voice):
    """-> 16-bit mono sound at RATE"""
    raw = convert("-i", DIR / song.removeprefix("song:"), "-af", f"atempo={speed}", "-f", "s16le", "-")
    x = np.frombuffer(raw, np.int16).reshape(-1, 2) / 32768
    y = x.mean(1)
    if without_voice:
        if (x[:, 0] - x[:, 1]).std() < .02 * y.std():
            raise RuntimeError("Це моно: голос від музики не відділити. Грає лише плюс")
        y = minus.whole(x)
    return (y / (abs(y).max() or 1) * 30000).astype(np.int16).tobytes()
