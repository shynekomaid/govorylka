/* Real sound (voice, music) through the motherboard beeper.
 *
 *   gcc -O2 -Wall -o beeper beeper.c -lm
 *   ... raw s16le mono 16 kHz on stdin | ./beeper
 *   options:  --live      a live source: keep about 0.15 s in stock and never lag behind
 *             --gain N    loudness, default 4; more = louder but rougher, less = cleaner
 *             BEEPER_VOLUME=0.6 in the environment makes it softer (0..1)
 *             BEEPER_CRUSH=5 flattens the wave: much louder and dirtier (0 = off .. 20)
 *             BEEPER_STOCK=30 keeps 30 ms in stock instead of 150: quicker answer for a piano
 *             --dry FILE  no hardware, no root: writes what the beeper would get
 *
 * The timer chip that drives the beeper (PIT channel 2) makes one short pulse for each
 * sample; the pulse width carries the loudness (PWM). 33 kHz keeps the carrier out of
 * hearing, and noise shaping moves the rounding noise above the voice.
 * Only ports 0x42, 0x43 and 0x61 are opened, then root is dropped. Ctrl-C stops.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/capability.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/io.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define PIT 1193182.0
#define TOP 36                     /* timer ticks per sample: 33.1 kHz */
#define RATE 16000.0
#define RING (1 << 16)             /* about 4 s */

static volatile sig_atomic_t stop;
static void on_signal(int s) { (void)s; stop = 1; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }

static int16_t ring[RING];
static uint64_t head;              /* samples received */
static int eof;

static void fill(uint64_t tail) {  /* take what is there, never wait */
    static unsigned char odd; static int have_odd;
    unsigned char buf[4096];
    while (!eof && head - tail < RING - 4096) {
        ssize_t n = read(0, buf + have_odd, sizeof buf - have_odd);
        if (n == 0) { eof = 1; return; }
        if (n < 0) { if (errno != EAGAIN && errno != EINTR) eof = 1; return; }
        if (have_odd) buf[0] = odd;
        n += have_odd;
        for (ssize_t i = 0; i + 1 < n; i += 2) ring[head++ % RING] = (int16_t)(buf[i] | buf[i + 1] << 8);
        have_odd = n & 1;
        if (have_odd) odd = buf[n - 1];
    }
}

/* second-order filters: x -> y */
typedef struct { double b0, b1, b2, a1, a2, x1, x2, y1, y2; } biquad;
static double run(biquad *f, double x) {
    double y = f->b0 * x + f->b1 * f->x1 + f->b2 * f->x2 - f->a1 * f->y1 - f->a2 * f->y2;
    f->x2 = f->x1; f->x1 = x; f->y2 = f->y1; f->y1 = y;
    return y;
}
static biquad design(char kind, double hz, double q, double db) {   /* h, l = pass, p = peak */
    double w = 2 * M_PI * hz / RATE, c = cos(w), al = sin(w) / (2 * q), g = pow(10, db / 40);
    double b0, b1, b2, a0 = 1 + al, a1 = -2 * c, a2 = 1 - al;
    if (kind == 'h') { b0 = (1 + c) / 2; b1 = -(1 + c); b2 = b0; }
    else if (kind == 'l') { b0 = (1 - c) / 2; b1 = 1 - c; b2 = b0; }
    else { b0 = 1 + al * g; b1 = a1; b2 = 1 - al * g; a0 = 1 + al / g; a2 = 1 - al / g; }
    return (biquad){b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0, 0, 0, 0, 0};
}

/* Cut what the piezo cannot play, lift the speech range, even out the loudness, and
 * keep peaks down with a look-ahead limiter: loud without the rasp of clipping. */
#define AHEAD 48                   /* 3 ms */
static double drive = 4;
static double volume = 1, crush = 0;
static double shape(double x) {
    static biquad hp, lp, mid; static int ready, at;
    static double env, gain = 1, line[AHEAD];
    if (!ready) { ready = 1; hp = design('h', 300, .7, 0); lp = design('l', 6000, .7, 0); mid = design('p', 2200, .8, 5); }
    double y = run(&mid, run(&lp, run(&hp, x))), a = fabs(y);
    env += (a - env) * (a > env ? 0.004 : 0.00008);        /* loudness over about a second */
    y *= drive * 0.35 / (env > 0.012 ? env : 0.012);       /* the floor keeps hiss in pauses down */
    double out = line[at];
    line[at] = y; at = (at + 1) % AHEAD;
    double peak = fabs(out);
    for (int i = 0; i < AHEAD; i++) if (fabs(line[i]) > peak) peak = fabs(line[i]);
    double want = peak > 1 ? 1 / peak : 1;
    gain += (want - gain) * (want < gain ? 0.12 : 0.002);
    out *= gain;
    out = out > 1 ? 1 : out < -1 ? -1 : out;
    if (crush > 0) out = tanh(crush * out) / tanh(crush);  /* towards a square wave: the loudest there is */
    return out * volume;
}

int main(int argc, char **argv) {
    FILE *dry = NULL;
    int live = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--live")) live = 1;
        else if (!strcmp(argv[i], "--gain") && i + 1 < argc && (drive = atof(argv[i + 1])) > 0) i++;
        else if (!strcmp(argv[i], "--dry") && i + 1 < argc) {
            if (!(dry = fopen(argv[++i], "wb"))) { perror(argv[i]); return 1; }
        } else { fprintf(stderr, "usage: ... | beeper [--live] [--gain N] [--dry FILE]\n"); return 1; }
    }
    if (isatty(0)) { fprintf(stderr, "Give me raw s16le mono 16 kHz sound on stdin\n"); return 1; }

    if (!dry) {
        /* root through sudo, or CAP_SYS_RAWIO from setup.sh; given up right after */
        if (ioperm(0x42, 2, 1) || ioperm(0x61, 1, 1)) { perror("beeper ports (run ./setup.sh or use sudo)"); return 1; }
        if (nice(-15) == -1) { /* only smoother with it */ }
        const char *g = getenv("SUDO_GID"), *u = getenv("SUDO_UID");
        if (g && u && (setgid(atoi(g)) || setuid(atoi(u)))) { perror("dropping root"); return 1; }
        struct __user_cap_header_struct h = {_LINUX_CAPABILITY_VERSION_3, 0};
        struct __user_cap_data_struct none[2] = {{0}};
        if (syscall(SYS_capset, &h, none)) { perror("dropping capabilities"); return 1; }
    }
    const char *vol = getenv("BEEPER_VOLUME");
    if (vol && atof(vol) > 0) volume = fmin(atof(vol), 1);
    if ((vol = getenv("BEEPER_CRUSH")) && atof(vol) > 0) crush = fmin(atof(vol), 20);
    struct sigaction sa = {.sa_handler = on_signal};
    sigaction(SIGINT, &sa, NULL); sigaction(SIGTERM, &sa, NULL); sigaction(SIGHUP, &sa, NULL);
    fcntl(0, F_SETFL, fcntl(0, F_GETFL) | O_NONBLOCK);

    unsigned char port61 = 0;
    if (!dry) {
        port61 = inb(0x61) & 0xFC;
        outb(0x90, 0x43);                                  /* channel 2, low byte, mode 0 */
        outb(TOP / 2, 0x42);
        outb(port61 | 3, 0x61);                            /* connect the beeper */
    }

    const double period = TOP / PIT, step = RATE * period;
    const char *ms = getenv("BEEPER_STOCK");
    const double stock = RATE * (ms && atof(ms) >= 10 ? fmin(atof(ms), 500) / 1000 : 0.15);
    uint64_t tail = 0, played = 0, late = 0, gaps = 0;
    double pos = 0, a = 0, b = 0, e1 = 0, e2 = 0, next, speed = 1;
    int filling = 0;
    /* start with a little in stock, so a live source does not stutter */
    while (!stop && !eof && head < stock) {
        struct pollfd p = {0, POLLIN, 0}; poll(&p, 1, 100); fill(tail);
    }
    next = now();
    while (!stop) {
        if ((played & 31) == 0) {
            fill(tail);
            if (live) {
                double have = head - tail;
                if (have > RATE) tail = head - (uint64_t)stock;             /* far behind: jump */
                double off = (have - stock) / stock;       /* two clocks never agree: follow the source */
                speed += ((1 + 0.004 * (off > 1 ? 1 : off)) - speed) * 0.002;
                if (filling && have >= stock) filling = 0;
            }
        }
        pos += step * speed;
        while (pos >= 1) {
            pos -= 1; a = b;
            if (tail < head && !filling) b = shape(ring[tail++ % RING] / 32768.0);
            else if (eof) goto done;
            else {                                         /* nothing yet: fade out, then restock */
                if (live && !filling) { filling = 1; gaps++; }
                b *= 0.9;
            }
        }
        double want = (a + (b - a) * pos) * (TOP / 2 - 3) + TOP / 2 + 2 * e1 - e2;   /* 2nd-order shaping */
        int width = (int)lround(want);
        if (width < 1) width = 1;
        if (width > TOP - 1) width = TOP - 1;
        e2 = e1; e1 = want - width;
        if (e1 > 1) e1 = 1;
        if (e1 < -1) e1 = -1;
        next += period;
        double t = now();
        if (t > next + period) {                           /* the system took the CPU away */
            late++;
            if (t > next + 0.05) next = t;
        } else while (now() < next) { }
        if (dry) { int16_t v = (int16_t)((width - TOP / 2) * 1800); fwrite(&v, 2, 1, dry); }
        else outb(width, 0x42);
        played++;
    }
done:
    if (!dry) { outb(port61, 0x61); outb(0xB6, 0x43); outb(0, 0x42); outb(0, 0x42); }   /* silent, normal mode */
    if (dry) fclose(dry);
    fprintf(stderr, "%.1f s played, %.2f%% of samples late, %llu gaps\n", played * period,
            played ? 100.0 * late / played : 0, (unsigned long long)gaps);
    return 0;
}
