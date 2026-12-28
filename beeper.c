/* Real sound (voice, music) through the motherboard beeper.
 *
 *   gcc -O2 -Wall -o beeper beeper.c -lm
 *   ... raw s16le mono 16 kHz on stdin | ./beeper
 *   options:  --live      a live source: keep about 0.15 s in stock and never lag behind
 *             --gain N    loudness, default 4; more = louder but rougher, less = cleaner
 *             BEEPER_VOLUME=0.6 in the environment makes it softer (0..1)
 *             BEEPER_CRUSH=5 flattens the wave: much louder and dirtier (0 = off .. 20)
 *             BEEPER_CONTROL=FD turns all of it while it plays, see read_control()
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

/* Everything that can be turned while it plays, see read_control(). */
static struct { double volume, crush, low, high, mid, bass, even, quiet, stock; } set =
    {1, 0, 300, 6000, 5, 0, 1, 0.012, 150};
static double drive = 4;
static biquad hp, lp, mid, sub, over1, over2;

static double limit(double x, double a, double b) { return x > a ? (x < b ? x : b) : a; }   /* also turns NaN into a */
static void retune(void) {         /* new coefficients, old memory: no click */
    biquad n[] = {design('h', set.low, .7, 0), design('l', set.high, .7, 0), design('p', 2200, .8, set.mid),
                  design('l', 220, .7, 0), design('h', 330, .7, 0), design('l', 1100, .7, 0)};
    biquad *f[] = {&hp, &lp, &mid, &sub, &over1, &over2};
    for (int i = 0; i < 6; i++) {
        n[i].x1 = f[i]->x1; n[i].x2 = f[i]->x2; n[i].y1 = f[i]->y1; n[i].y2 = f[i]->y2;
        *f[i] = n[i];
    }
}

/* BEEPER_CONTROL = number of an open pipe. One line sets everything:
 * volume 0..1, crush 0..20, low cut Hz, high cut Hz, speech boost dB, bass trick 0..1,
 * evening out 0..1, what counts as silence 0..0.2, stock ms */
static void read_control(int fd) {
    static char line[256]; static size_t used;
    ssize_t n = read(fd, line + used, sizeof line - 1 - used);
    if (n <= 0) return;
    used += n; line[used] = 0;
    char *end = strrchr(line, '\n');
    if (!end) { if (used == sizeof line - 1) used = 0; return; }
    *end = 0;
    char *last = strrchr(line, '\n'); last = last ? last + 1 : line;      /* only the newest matters */
    double v[9];
    if (sscanf(last, "%lf %lf %lf %lf %lf %lf %lf %lf %lf", v, v + 1, v + 2, v + 3, v + 4, v + 5, v + 6, v + 7, v + 8) == 9) {
        set.volume = limit(v[0], 0, 1); set.crush = limit(v[1], 0, 20);
        set.low = limit(v[2], 60, 1500); set.high = limit(v[3], 1500, 7800);
        set.mid = limit(v[4], -12, 15); set.bass = limit(v[5], 0, 1);
        set.even = limit(v[6], 0, 1); set.quiet = limit(v[7], 0.001, 0.2); set.stock = limit(v[8], 20, 500);
        retune();
    }
    used -= end + 1 - line; memmove(line, end + 1, used);
}

/* Cut what the piezo cannot play, lift the speech range, even out the loudness, and
 * keep peaks down with a look-ahead limiter: loud without the rasp of clipping. */
#define AHEAD 48                   /* 3 ms */
static double shape(double x) {
    static int at;
    static double env, gain = 1, line[AHEAD];
    double y = run(&mid, run(&lp, run(&hp, x)));
    /* the ear hears a bass note from its overtones alone, so give it only those */
    double b = run(&sub, x);
    if (set.bass > 0) y += set.bass * 3 * run(&over2, run(&over1, fabs(b) + (b > 0 ? b : 0)));
    double a = fabs(y);
    env += (a - env) * (a > env ? 0.004 : 0.00008);        /* loudness over about a second */
    y *= drive * 3.5 * pow((env > set.quiet ? env : set.quiet) / 0.1, -set.even);
    double out = line[at];
    line[at] = y; at = (at + 1) % AHEAD;
    double peak = fabs(out);
    for (int i = 0; i < AHEAD; i++) if (fabs(line[i]) > peak) peak = fabs(line[i]);
    double want = peak > 1 ? 1 / peak : 1;
    gain += (want - gain) * (want < gain ? 0.12 : 0.002);
    out *= gain;
    out = out > 1 ? 1 : out < -1 ? -1 : out;
    if (set.crush > 0) out = tanh(set.crush * out) / tanh(set.crush);  /* towards a square wave: the loudest there is */
    return out * set.volume;
}

int main(int argc, char **argv) {
    FILE *dry = NULL;
    int live = 0;
    if (argc == 2 && !strcmp(argv[1], "--features")) { puts("control"); return 0; }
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
    const char *v;
    if ((v = getenv("BEEPER_VOLUME"))) set.volume = limit(atof(v), 0, 1);
    if ((v = getenv("BEEPER_CRUSH"))) set.crush = limit(atof(v), 0, 20);
    if ((v = getenv("BEEPER_STOCK"))) set.stock = limit(atof(v), 20, 500);
    int control = (v = getenv("BEEPER_CONTROL")) ? atoi(v) : -1;
    if (control > 2) fcntl(control, F_SETFL, fcntl(control, F_GETFL) | O_NONBLOCK);
    retune();
    if (control > 2) read_control(control);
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
    uint64_t tail = 0, played = 0, late = 0, gaps = 0;
    double pos = 0, a = 0, b = 0, e1 = 0, e2 = 0, next, speed = 1;
    int filling = 0;
    /* start with a little in stock, so a live source does not stutter */
    while (!stop && !eof && head < RATE * set.stock / 1000) {
        struct pollfd p = {0, POLLIN, 0}; poll(&p, 1, 100); fill(tail);
    }
    next = now();
    while (!stop) {
        if ((played & 31) == 0) {
            fill(tail);
            if (control > 2 && (played & 255) == 0) read_control(control);
            if (live) {
                double stock = RATE * set.stock / 1000;
                double have = head - tail;
                if (have > stock + RATE * .6) tail = head - (uint64_t)stock;             /* far behind: jump */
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
