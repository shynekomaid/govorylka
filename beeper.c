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
 *             BEEPER_METHOD=fast flicks the beeper up to a million times a second instead of using the timer
 *             BEEPER_BODY=1 with --dry: sounds like a typical beeper in a case, for headphones
 *             --measure   how evenly this motherboard could do that; silent
 *             --dry FILE  no hardware, no root: writes what the beeper would get
 *
 * The timer chip that drives the beeper (PIT channel 2) makes one short pulse for each
 * sample; the pulse width carries the loudness (PWM). 44 kHz keeps the carrier out of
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
#define TOP 27                     /* timer ticks per sample: 44.2 kHz */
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
static biquad design_at(double rate, char kind, double hz, double q, double db) {   /* h, l = pass, p = peak */
    double w = 2 * M_PI * hz / rate, c = cos(w), al = sin(w) / (2 * q), g = pow(10, db / 40);
    double b0, b1, b2, a0 = 1 + al, a1 = -2 * c, a2 = 1 - al;
    if (kind == 'h') { b0 = (1 + c) / 2; b1 = -(1 + c); b2 = b0; }
    else if (kind == 'l') { b0 = (1 - c) / 2; b1 = 1 - c; b2 = b0; }
    else { b0 = 1 + al * g; b1 = a1; b2 = 1 - al * g; a0 = 1 + al / g; a2 = 1 - al / g; }
    return (biquad){b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0, 0, 0, 0, 0};
}

static biquad design(char kind, double hz, double q, double db) { return design_at(RATE, kind, hz, q, db); }

#define BANDS 8                    /* evening out the beeper itself, by ear */
static const double BAND[BANDS] = {400, 600, 900, 1300, 1900, 2800, 4000, 5800};
/* Everything that can be turned while it plays, see read_control(). */
static struct { double volume, crush, low, high, mid, bass, even, quiet, stock, eq[BANDS]; } set =
    {1, 0, 300, 6000, 5, 0, 1, 0.012, 150, {0}};
static double drive = 4;
static biquad hp, lp, mid, sub, over1, over2, eq[BANDS];

static double limit(double x, double a, double b) { return x > a ? (x < b ? x : b) : a; }   /* also turns NaN into a */
static void retune(void) {         /* new coefficients, old memory: no click */
    biquad n[] = {design('h', set.low, .7, 0), design('l', set.high, .7, 0), design('p', 2200, .8, set.mid),
                  design('l', 220, .7, 0), design('h', 330, .7, 0), design('l', 1100, .7, 0)};
    biquad *f[] = {&hp, &lp, &mid, &sub, &over1, &over2};
    for (int i = 0; i < 6; i++) {
        n[i].x1 = f[i]->x1; n[i].x2 = f[i]->x2; n[i].y1 = f[i]->y1; n[i].y2 = f[i]->y2;
        *f[i] = n[i];
    }
    for (int i = 0; i < BANDS; i++) {
        biquad b = design('p', BAND[i], 1.8, set.eq[i]);
        b.x1 = eq[i].x1; b.x2 = eq[i].x2; b.y1 = eq[i].y1; b.y2 = eq[i].y2;
        eq[i] = b;
    }
}

/* BEEPER_CONTROL = number of an open pipe. One line sets everything:
 * volume 0..1, crush 0..20, low cut Hz, high cut Hz, speech boost dB, bass trick 0..1,
 * evening out 0..1, what counts as silence 0..0.2, stock ms, then (or not) 8 equalizer gains in dB */
static void read_control(int fd) {
    static char line[512]; static size_t used;
    ssize_t n = read(fd, line + used, sizeof line - 1 - used);
    if (n <= 0) return;
    used += n; line[used] = 0;
    char *end = strrchr(line, '\n');
    if (!end) { if (used == sizeof line - 1) used = 0; return; }
    *end = 0;
    char *last = strrchr(line, '\n'); last = last ? last + 1 : line;      /* only the newest matters */
    double v[9 + BANDS];
    int count = 0;
    for (char *p = last, *after; count < 9 + BANDS; p = after, count++) { v[count] = strtod(p, &after); if (after == p) break; }
    if (count == 9 || count == 9 + BANDS) {
        for (int i = 9; i < count; i++) set.eq[i - 9] = limit(v[i], -15, 6);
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
    for (int i = 0; i < BANDS; i++) if (set.eq[i] != 0) y = run(&eq[i], y);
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

/* From 16 kHz to the moment asked for: windowed sinc, so no whistle above the voice. */
#define TAPS 24
#define PHASES 1024
static float kernel[PHASES][TAPS];
static double past[TAPS];
static void make_kernel(void) {
    for (int p = 0; p < PHASES; p++) {
        double sum = 0;
        for (int i = 0; i < TAPS; i++) {
            double x = i - (TAPS / 2 - 1) - (double)p / PHASES, u = x / (TAPS / 2);
            double w = fabs(u) >= 1 ? 0 : 0.42 + 0.5 * cos(M_PI * u) + 0.08 * cos(2 * M_PI * u);
            sum += kernel[p][i] = w * (fabs(x) < 1e-9 ? 0.96 : sin(M_PI * 0.96 * x) / (M_PI * x));
        }
        for (int i = 0; i < TAPS; i++) kernel[p][i] /= sum;
    }
}

static int live, control = -1, filling, finished;
static uint64_t tail, gaps;
/* Move the sound on by so many seconds. -> its value now; sets finished at the end */
static double advance(double seconds) {
    static uint64_t frames;
    static double pos, speed = 1, held;
    if ((frames & 31) == 0) {
        fill(tail);
        if (control > 2 && (frames & 255) == 0) read_control(control);
        if (live) {
            double stock = RATE * set.stock / 1000, have = head - tail;
            if (have > stock + RATE * .6) tail = head - (uint64_t)stock;             /* far behind: jump */
            double off = (have - stock) / stock;           /* two clocks never agree: follow the source */
            speed += ((1 + 0.004 * (off > 1 ? 1 : off)) - speed) * 0.002;
            if (filling && have >= stock) filling = 0;
        }
    }
    frames++;
    pos += seconds * RATE * speed;
    while (pos >= 1) {
        pos -= 1;
        if (tail < head && !filling) held = shape(ring[tail++ % RING] / 32768.0);
        else if (eof) { finished = 1; held = 0; }
        else {                                             /* nothing yet: fade out, then restock */
            if (live && !filling) { filling = 1; gaps++; }
            held *= 0.9;
        }
        memmove(past, past + 1, sizeof past - sizeof *past);
        past[TAPS - 1] = held;
    }
    const float *k = kernel[(int)(pos * PHASES)];
    double y = 0;
    for (int i = 0; i < TAPS; i++) y += k[i] * past[i];
    return y;
}

/* Headphones play everything, a real beeper does not. A typical one, by guess and not measured:
 * no bass, a dull top, and in between some notes jump out while others nearly vanish. Where the
 * disc rings it also breaks up when driven hard: it lifts off and rattles, once a swing. */
#define RINGS 3
static double body(double x) {
    static const double uneven[][3] = {                    /* Hz, sharpness, dB */
        {620, 2, 4}, {880, 4, -8}, {1250, 5, 7}, {1750, 4, -9}, {2400, 4, 8}, {3150, 5, -9}, {3900, 6, 7}, {5000, 4, -7}};
    static const double ring[RINGS] = {1250, 2400, 3900};
    enum { N = sizeof uneven / sizeof *uneven };
    static biquad low, bump[N], at[RINGS], top1, top2; static int ready; static uint32_t dice = 1;
    if (!ready) {
        const double rate = PIT / TOP;
        low = design_at(rate, 'h', 450, .7, 0);
        for (int i = 0; i < N; i++) bump[i] = design_at(rate, 'p', uneven[i][0], uneven[i][1], uneven[i][2]);
        for (int i = 0; i < RINGS; i++) at[i] = design_at(rate, 'p', ring[i], 5, 6.0206);
        top1 = design_at(rate, 'l', 6000, .54, 0);         /* 4th-order low pass: takes the hiss away */
        top2 = design_at(rate, 'l', 6000, 1.31, 0);
        ready = 1;
    }
    x = run(&low, x);
    double rattle = 0;
    for (int i = 0; i < RINGS; i++) {
        double z = run(&at[i], x) - x;                     /* doubled there, less itself: only what is near the ring */
        dice = dice * 1664525u + 1013904223u;
        if (z > .22) rattle += (z - .22) * (.6 + 1.8 * (dice >> 8) / 16777216.0);
    }
    for (int i = 0; i < N; i++) x = run(&bump[i], x);
    return tanh(run(&top2, run(&top1, x * 1.1 + rattle * 1.6)));       /* the rings add up: round the peaks off */
}

static int by_size(const void *a, const void *b) { double d = *(const double *)a - *(const double *)b; return (d > 0) - (d < 0); }
/* How long one write to the beeper's switch takes, writing what is there already: silent. */
#define TRIES 40000
static double write_time(int tell) {
    static double took[TRIES];
    int n = tell ? TRIES : 2000;
    unsigned char same = inb(0x61) & 0x0F;
    double t = now();
    for (int i = 0; i < n; i++) { outb(same, 0x61); double u = now(); took[i] = u - t; t = u; }
    qsort(took, n, sizeof *took, by_size);
    if (tell) printf("write_us median %.3f p1 %.3f p90 %.3f p99 %.3f p99.9 %.3f max %.1f\n", took[n / 2] * 1e6, took[n / 100] * 1e6,
                     took[n * 9 / 10] * 1e6, took[n * 99 / 100] * 1e6, took[n / 1000 * 999] * 1e6, took[n - 1] * 1e6);
    return took[n / 2];
}

/* The second method: no timer, the switch itself goes on and off up to a million times a second.
 * What the pin really did, by the clock, is fed back, so an uneven rhythm is mostly made good. */
#define SLOTS 16
static double flicker(FILE *dry, unsigned char port61) {
    double slot = TOP / PIT / SLOTS;                       /* dry: writes every slot, 707 kHz */
    if (!dry) slot = limit(write_time(0) * 1.2 + 0.1e-6, 0.9e-6, 1);
    if (slot > 6e-6) { fprintf(stderr, "this motherboard is too slow for the fast method\n"); return -1; }
    double s1 = 0, s2 = 0, x = 0, from = 0, start = now(), last = start, next = start, frame = start;
    int y = 1;
    uint64_t frames = 0;
    while (!stop && !finished) {
        double t = dry ? frames * SLOTS * slot + start : now();
        double to = advance(frames ? (dry ? SLOTS * slot : t - frame) : slot) * 0.8;
        frame = t; frames++;
        for (int i = 0; i < SLOTS; i++) {
            x = from + (to - from) * i / SLOTS;
            double dt = 1;
            if (!dry) {
                next += slot;
                while ((t = now()) < next) { }
                if (t > next + 4 * slot) next = t;
                dt = limit((t - last) / slot, 0, 40); last = t;
            }
            s1 = limit(s1 + (x - y) * dt, -4, 4);
            s2 = limit(s2 + (s1 - y) * dt, -12, 12);
            y = s2 >= 0 ? 1 : -1;
            if (dry) { int16_t v = y * 32400; fwrite(&v, 2, 1, dry); }
            else outb(port61 | 1 | (y > 0 ? 2 : 0), 0x61);
        }
        from = to;
    }
    return dry ? frames * SLOTS * slot : now() - start;
}

int main(int argc, char **argv) {
    FILE *dry = NULL;
    if (argc == 2 && !strcmp(argv[1], "--features")) { printf("control eq fast rate=%.0f\n", PIT / TOP); return 0; }
    int measure = argc == 2 && !strcmp(argv[1], "--measure"), fast = 0, cased = 0;
    if (measure) argc = 1;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--live")) live = 1;
        else if (!strcmp(argv[i], "--gain") && i + 1 < argc && (drive = atof(argv[i + 1])) > 0) i++;
        else if (!strcmp(argv[i], "--dry") && i + 1 < argc) {
            if (!(dry = fopen(argv[++i], "wb"))) { perror(argv[i]); return 1; }
        } else { fprintf(stderr, "usage: ... | beeper [--live] [--gain N] [--dry FILE]\n"); return 1; }
    }
    if (!measure && isatty(0)) { fprintf(stderr, "Give me raw s16le mono 16 kHz sound on stdin\n"); return 1; }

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
    if (measure) { write_time(1); return 0; }
    const char *v;
    if ((v = getenv("BEEPER_METHOD"))) fast = !strcmp(v, "fast");
    if ((v = getenv("BEEPER_BODY"))) cased = atoi(v) != 0;
    if ((v = getenv("BEEPER_VOLUME"))) set.volume = limit(atof(v), 0, 1);
    if ((v = getenv("BEEPER_CRUSH"))) set.crush = limit(atof(v), 0, 20);
    if ((v = getenv("BEEPER_STOCK"))) set.stock = limit(atof(v), 20, 500);
    control = (v = getenv("BEEPER_CONTROL")) ? atoi(v) : -1;
    if (control > 2) fcntl(control, F_SETFL, fcntl(control, F_GETFL) | O_NONBLOCK);
    retune();
    make_kernel();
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

    const double period = TOP / PIT;
    uint64_t played = 0, late = 0;
    double e1 = 0, e2 = 0, next;
    /* start with a little in stock, so a live source does not stutter */
    while (!stop && !eof && head < RATE * set.stock / 1000) {
        struct pollfd p = {0, POLLIN, 0}; poll(&p, 1, 100); fill(tail);
    }
    if (fast) {
        if (!dry) usleep(100);                             /* the timer has run out: its output stays on */
        double seconds = flicker(dry, port61);
        if (!dry) { outb(port61, 0x61); outb(0xB6, 0x43); outb(0, 0x42); outb(0, 0x42); }
        if (dry) fclose(dry);
        if (seconds < 0) return 1;
        fprintf(stderr, "%.1f s played, %llu gaps\n", seconds, (unsigned long long)gaps);
        return 0;
    }
    next = now();
    while (!stop) {
        double y = advance(period);
        if (finished) break;
        double want = y * (TOP / 2.0 - 2) + TOP / 2.0 + 2 * e1 - e2;                 /* 2nd-order shaping */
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
        if (dry) { double w = (width - TOP / 2.0) / (TOP / 2.0); int16_t v = (int16_t)((cased ? body(w) : w) * 32400); fwrite(&v, 2, 1, dry); }
        else outb(width, 0x42);
        played++;
    }
    if (!dry) { outb(port61, 0x61); outb(0xB6, 0x43); outb(0, 0x42); outb(0, 0x42); }   /* silent, normal mode */
    if (dry) fclose(dry);
    fprintf(stderr, "%.1f s played, %.2f%% of samples late, %llu gaps\n", played * period,
            played ? 100.0 * late / played : 0, (unsigned long long)gaps);
    return 0;
}
