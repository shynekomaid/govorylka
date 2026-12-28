#!/usr/bin/env python3
"""Plain beeps through the kernel driver (pcspkr): reads "hz seconds" lines from stdin.
No tricks and no root, but only one bare tone at a time: music yes, voice no."""
import os, signal, struct, sys, time

DEVICE = os.environ.get("BEEP_DEVICE", "/dev/input/by-path/platform-pcspkr-event-spkr")


def main():
    signal.signal(signal.SIGTERM, signal.default_int_handler)       # silence the beeper before leaving
    try:
        fd = os.open(DEVICE, os.O_WRONLY)
    except OSError as e:
        sys.exit("no access" if isinstance(e, PermissionError) else "no driver")
    tone = lambda hz: os.write(fd, struct.pack("llHHi", 0, 0, 0x12, 2, hz))     # EV_SND, SND_TONE
    try:
        line = [(round(float(h)), float(s)) for h, s in (row.split() for row in sys.stdin)]
        at, now = time.monotonic(), 0
        for hz, seconds in line:
            if hz != now:
                tone(hz); now = hz
            at += seconds
            time.sleep(max(0, at - time.monotonic()))
    except KeyboardInterrupt:
        pass
    finally:
        tone(0)


main()
