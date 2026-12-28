#!/usr/bin/env python3
"""Listen to what the default audio output plays and tell about it without headphones.

  python3 ear.py                 sound appears after silence -> two beeps on the PC speaker
  python3 ear.py --quiet 10      how many seconds of silence before it may beep again (default 5)
  python3 ear.py --no-beep       only the lines in the terminal
  python3 ear.py --follow        the beeper plays along with whatever is on: lead
                                         note, chords as fast arpeggios, kick and snare drums
      --voices 1                         only the strongest note, cleaner (default 3)
      --no-drums                         notes only

Nothing is recorded: the sound is measured in memory and dropped. Ctrl-C stops.
"""
import argparse, array, math, os, random, signal, struct, subprocess, sys, threading, time

BEEPER = os.environ.get("BEEP_DEVICE", "/dev/input/by-path/platform-pcspkr-event-spkr")
RATE, N, WINDOW = 8000, 160, 1024                     # 20 ms steps, 128 ms analysed each time
NOTES = [440 * 2 ** (n / 12) for n in range(-15, 27)]  # about 185 Hz ... 1.9 kHz
COEF = [2 * math.cos(2 * math.pi * f / RATE) for f in NOTES]
# the ear (and the beeper) prefers the melody range: turn down what is below 350 Hz
WEIGHT = [min(1, (f / 350) ** 2) for f in NOTES]
HANN = [.5 - .5 * math.cos(2 * math.pi * i / WINDOW) for i in range(WINDOW)]


def strongest_notes(samples, voices, before=()):
    """Goertzel over the notes, then the tallest peaks without their own overtones,
    strongest first. Notes in `before` get a bonus, so the tune does not flicker."""
    x = [v * h for v, h in zip(samples, HANN)]
    power = []
    for c, w, f in zip(COEF, WEIGHT, NOTES):
        a = b = 0.0
        for v in x:
            a, b = v + c * a - b, a
        power.append((a * a + b * b - c * a * b) * w * (1.6 if f in before else 1))
    n = len(power)
    peaks = [i for i in range(n) if power[i] >= max(power[max(0, i - 1):i + 2])]
    peaks.sort(key=lambda i: -power[i])
    if not peaks or power[peaks[0]] < 1e7:
        return []
    found = []
    for i in peaks:
        if power[i] < .04 * power[peaks[0]] or len(found) == voices:      # 14 dB below the top: ignore
            break
        if not any(i - k in (12, 19, 24, 28) for k in found):              # overtone of a found note
            found.append(i)
    return [NOTES[i] for i in found]


class Drums:
    """Kick = sudden energy below about 130 Hz, snare/hat = sudden noise."""
    def __init__(self):
        self.lp = self.prev = self.prev_d = 0.0
        self.low_avg = self.high_avg = 0.0
        self.rest = 0

    def feed(self, block):
        low = high = total = 0.0
        for x in block:
            self.lp += .1 * (x - self.lp)
            low += self.lp * self.lp
            d = x - self.prev
            self.prev = x
            high += (d - self.prev_d) ** 2                       # twice differenced: mostly above 2 kHz
            self.prev_d = d
            total += x * x
        hit = None
        self.rest -= 1
        if self.rest <= 0 and total > 1e4 * len(block):
            if high > 1.2 * total and high > 3 * self.high_avg:  # melody notes stay well below
                hit = "snare"
            elif low > .35 * total and low > 3 * self.low_avg:
                hit = "kick"
            if hit:
                self.rest = 6                                    # 120 ms
        self.low_avg += .15 * (low - self.low_avg)
        self.high_avg += .15 * (high - self.high_avg)
        return hit


class Player(threading.Thread):
    """Plays .notes (lead first) in a loop, so analysis time never slows the arpeggio."""
    def __init__(self, tone):
        super().__init__(daemon=True)
        self.tone, self.notes, self.hit, self.stop = tone, [], None, False

    def run(self):
        now, lead, i = 0, None, 0
        while not self.stop:
            hit, self.hit = self.hit, None
            if hit:
                for hz in ((230, 160, 110) if hit == "kick" else random.sample(range(1500, 3500), 5)):
                    self.tone(hz); time.sleep(.008 if hit == "kick" else .005)
                now = -1
            notes = self.notes
            if notes and lead is not None and notes[0] != lead:
                self.tone(0); time.sleep(.008); now = 0          # a tiny gap makes a new note audible
                i = 0
            lead = notes[0] if notes else None
            # lead, 2nd, lead, 3rd: the melody sounds half of the time
            cycle = [n for x in notes[1:] for n in (notes[0], x)] or notes
            want = cycle[i % len(cycle)] if cycle else 0
            i += 1
            if want != now:
                self.tone(want); now = want
            time.sleep(.012)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--quiet", type=float, default=5)
    p.add_argument("--level", type=float, default=-50, help="dB below full scale that counts as sound")
    p.add_argument("--no-beep", action="store_true")
    p.add_argument("--follow", action="store_true")
    p.add_argument("--no-drums", action="store_true")
    p.add_argument("--voices", type=int, default=3)
    p.add_argument("--device", default=BEEPER)
    p.add_argument("--source", default="@DEFAULT_MONITOR@")
    a = p.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)       # silence the beeper before leaving
    fd = None
    if not a.no_beep:
        try:
            fd = os.open(a.device, os.O_WRONLY)
        except PermissionError:
            sys.exit(f"No access to the beeper. Allow it until the next reboot:\n  sudo setfacl -m u:$USER:rw {a.device}")

    def tone(hz):
        if fd is not None:
            os.write(fd, struct.pack("llHHi", 0, 0, 0x12, 2, int(hz)))

    rec = subprocess.Popen(["parec", "-d", a.source, "--format=s16le", f"--rate={RATE}", "--channels=1",
                            "--latency-msec=30"], stdout=subprocess.PIPE)
    last, playing, samples = -1e9, False, [0] * WINDOW
    player, drums, fresh = Player(tone), Drums(), []
    if a.follow:
        player.start()
    print("Listening to the default output, Ctrl-C to stop", flush=True)
    try:
        while True:
            raw = rec.stdout.read(N * 2)
            if len(raw) < N * 2:
                break
            block = array.array("h", raw)
            rms = math.sqrt(sum(x * x for x in block) / N) / 32768
            db = 20 * math.log10(rms) if rms else -120
            t = time.monotonic()
            if db > a.level:
                if not playing and t - last > a.quiet:
                    print(f"{time.strftime('%T')} sound on  ({db:.0f} dB)", flush=True)
                    if not a.follow:
                        for hz in (880, 1175):
                            tone(hz); time.sleep(.09); tone(0); time.sleep(.04)
                playing, last = True, t
            elif playing and t - last > a.quiet:
                playing = False
                print(f"{time.strftime('%T')} silence", flush=True)
            if a.follow:
                samples = samples[N:] + list(block)
                hit = drums.feed(block)
                if hit and not a.no_drums:
                    player.hit = hit
                found = strongest_notes(samples, max(1, a.voices), player.notes) if db > a.level else []
                # a new note must be there twice in a row (40 ms), so noise does not chirp
                player.notes = [f for f in found if f in fresh or f in player.notes]
                fresh = found
    except KeyboardInterrupt:
        pass
    finally:
        player.stop = True
        if player.is_alive():
            player.join()
        tone(0)
        rec.terminate()


main()
