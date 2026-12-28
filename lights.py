"""The keyboard's Num, Caps and Scroll lamps dance to whatever the beeper plays. ./lights.sh allows it until the next boot."""
import glob, os, subprocess, threading, time
import numpy as np

RATE, HOP = 16000, 640                          # 25 pictures a second
BANDS = ((100, 500), (500, 1800), (1800, 7500))
LAMPS = [glob.glob(f"/sys/class/leds/*::{n}/brightness") for n in ("numlock", "capslock", "scrolllock")]
WINDOW, FREQ = np.hanning(1024), np.fft.rfftfreq(1024, 1 / RATE)


def allowed():
    return any(os.access(f, os.W_OK) for lamp in LAMPS for f in lamp)


def energy(frames):
    power = np.abs(np.fft.rfft(frames * WINDOW)) ** 2
    return np.sqrt(np.stack([power[:, (FREQ >= a) & (FREQ < b)].sum(1) for a, b in BANDS], 1))


def plan(data):
    """16-bit sound -> which lamps are on in each picture: a band shines while it is louder than around that moment"""
    x = np.concatenate([np.frombuffer(data, np.int16) / 32768, np.zeros(1024)])
    e = energy(np.lib.stride_tricks.sliding_window_view(x, 1024)[::HOP])
    near = np.pad(e, ((12, 12), (0, 0)), "edge")
    mean = np.lib.stride_tricks.sliding_window_view(near, 25, axis=0).mean(-1)
    return (e > 1.05 * mean) & (e > .08 * e.max())


class Lights:
    def __init__(self):
        self.on, self.turn, self.lock, self.before, self.tap = False, 0, threading.Lock(), None, None

    def show(self, lit, turn=None):
        with self.lock:
            if turn is not None and turn != self.turn:
                return False
            if self.before is None:
                self.before = {f: open(f).read() for lamp in LAMPS for f in lamp}
            for lamp, value in zip(LAMPS, lit):
                for f in lamp:
                    self.write(f, "1" if value else "0")
        return True

    @staticmethod
    def write(f, value):
        try:
            with open(f, "w") as lamp:
                lamp.write(value)
        except OSError:                                             # not allowed, or the keyboard was unplugged
            pass

    def play(self, data, late=.15):
        if self.on and allowed():
            threading.Thread(target=self.dance, args=(data, self.turn, time.monotonic() + late), daemon=True).start()

    def dance(self, data, turn, start):
        last = None
        for i, lit in enumerate(plan(data)):
            time.sleep(max(0, start + i * HOP / RATE - time.monotonic()))
            if self.turn != turn:
                return
            if last is None or (lit != last).any():
                if not self.show(lit, turn):
                    return
                last = lit
        self.stop()

    def follow(self, source):
        """Live: listen to the same output of the computer."""
        if self.on and allowed():
            self.tap = subprocess.Popen(["parec", "-d", source, "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=40"],
                                        stdout=subprocess.PIPE)
            threading.Thread(target=self.listen, args=(self.tap, self.turn), daemon=True).start()

    def listen(self, tap, turn):
        step = self.steps(turn)
        while self.turn == turn and len(data := tap.stdout.read(HOP * 2)) == HOP * 2:
            step(data)

    def steps(self, turn):
        """-> a function that takes the sound in pieces of 40 ms and moves the lamps"""
        x, mean, last = np.zeros(1024), np.full(3, 1e-3), None

        def step(data):
            nonlocal x, mean, last
            if len(data) != HOP * 2 or self.turn != turn:
                return
            x = np.concatenate([x[HOP:], np.frombuffer(data, np.int16) / 32768])
            e = energy(x[None])[0]
            lit = (e > 1.1 * mean) & (e > .5)
            mean = mean + (e - mean) * .08
            if last is None or (lit != last).any():
                self.show(lit, turn)
                last = lit
        return step

    def stop(self):
        with self.lock:
            self.turn += 1
            if self.tap:
                self.tap.terminate()
                self.tap.stdout.close() if self.tap.poll() is not None else None
                self.tap = None
            for f, value in (self.before or {}).items():
                self.write(f, value.strip())
            self.before = None
