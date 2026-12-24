#!/usr/bin/env python3
"""Count the ticks a real HP gauge takes, Classic against Fast.

HealthBox_CalcHP, the Fast step and UpdateGauge come out of healthbox.c
verbatim, so the counts below are the game's own arithmetic rather than a
model of it. Advancing ticks, the finishing call that returns -1 and the
acknowledgement call after it are counted separately, the way the task in
battle_display.c runs them.

Usage: python3 tools/battle/test_fast_hp_gauge.py [--cc 'clang ...']
"""
import argparse, os, shlex, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battler_teardown import extract  # noqa: E402
HEALTHBOX = os.path.join(ROOT, "src", "battle", "healthbox.c")

HARNESS = r'''
#include <stdio.h>
#include <string.h>
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;
typedef signed long long s64;
#define S32_MIN -2147483648
#define HEALTHBOX_NAME_BLOCK_COUNT_X 8
#define HEALTHBOX_HP_CELL_COUNT 6
typedef struct HealthBox { s32 curHP, maxHP, damage, hpTemp; } HealthBox;

__FUNCTIONS__

static int sFailures;
static void Check(int ok, const char *what, long a, long b)
{
    if (!ok) { printf("FAIL %s (%ld, %ld)\n", what, a, b); sFailures++; }
}

typedef struct Run { int advancing, finishing, finalHP, monotonic, pixelsMonotonic; } Run;

/* One command's bar, from the clamp to the -1 that ends it. The task then
   spends one more call acknowledging, which the caller adds. */
static Run Gauge(s32 maxHP, s32 curHP, s32 delta, int fast)
{
    HealthBox h;
    Run run = {0, 0, 0, 1, 1};
    int previous = curHP, previousPixels = -1;
    memset(&h, 0, sizeof(h));
    h.maxHP = maxHP; h.curHP = curHP;
    HealthBox_CalcHP(&h, delta);
    s32 step = fast ? HealthBox_FastHPGaugeStep(h.maxHP, h.damage) : 0;
    for (int guard = 0; guard < 100000; guard++) {
        s32 result = UpdateGauge(h.maxHP, h.curHP, h.damage, &h.hpTemp,
                                 HEALTHBOX_HP_CELL_COUNT, 1, step);
        if (result == -1) { run.finishing++; break; }
        run.advancing++;
        if ((delta < 0 && result > previous) || (delta > 0 && result < previous)) run.monotonic = 0;
        previous = result;
        int pixels = maxHP ? (int)((s64)result * 48 / maxHP) : 0;
        if (previousPixels >= 0
            && ((delta < 0 && pixels > previousPixels) || (delta > 0 && pixels < previousPixels))) {
            run.pixelsMonotonic = 0;
        }
        previousPixels = pixels;
    }
    h.curHP -= h.damage; /* what Healthbox_DrawHPBar does on the -1 */
    run.finalHP = h.curHP;
    return run;
}

int main(void)
{
    int maxima[] = {1, 2, 20, 47, 48, 49, 100, 224, 235, 700, 999};
    int deltas[] = {0, 1, 5, 36, 37, 72, 108, 200, 700, 5000};
    for (unsigned m = 0; m < sizeof(maxima) / sizeof(*maxima); m++) {
        for (unsigned d = 0; d < sizeof(deltas) / sizeof(*deltas); d++) {
            for (int sign = -1; sign <= 1; sign += 2) {
                int maxHP = maxima[m];
                int cur = sign < 0 ? maxHP : 0;
                int delta = sign * deltas[d];
                int want = cur + delta;
                if (want < 0) want = 0;
                if (want > maxHP) want = maxHP;
                Run fast = Gauge(maxHP, cur, delta, 1);
                Run classic = Gauge(maxHP, cur, delta, 0);
                Check(fast.advancing <= 36, "Fast advances at most 36 ticks", maxHP, fast.advancing);
                Check(fast.finishing == 1 && classic.finishing == 1, "one finishing call", maxHP, delta);
                Check(fast.finalHP == want && classic.finalHP == want, "exact final HP", fast.finalHP, want);
                Check(fast.monotonic && fast.pixelsMonotonic, "numbers and pixels only move one way", maxHP, delta);
                Check(fast.advancing <= classic.advancing, "Fast is never slower", fast.advancing, classic.advancing);
                /* Anything the classic bar already did inside the ceiling keeps
                   its exact tick count: no padding, no minimum delay. */
                if (classic.advancing <= 36 && maxHP >= 48) {
                    Check(fast.advancing == classic.advancing, "small changes keep their ticks",
                          fast.advancing, classic.advancing);
                }
            }
        }
    }

    /* The audited example: 108 damage against 224 HP. Classic draws it over
       108 advancing ticks plus the finish and the acknowledgement, at one
       tick per alternate 60 Hz render; Fast takes every render. */
    Run classic = Gauge(224, 224, -108, 0);
    Run fast = Gauge(224, 224, -108, 1);
    printf("224 HP, 108 damage: classic %d advancing + %d finishing + 1 acknowledgement "
           "(%d renders at 60 Hz), fast %d + %d + 1 (%d renders)\n",
           classic.advancing, classic.finishing, (classic.advancing + classic.finishing + 1) * 2,
           fast.advancing, fast.finishing, fast.advancing + fast.finishing + 1);
    Check(classic.advancing == 108, "classic still moves one HP a tick", classic.advancing, 108);
    Check((classic.advancing + classic.finishing + 1) * 2 == 220,
          "classic task still spans 220 renders", (classic.advancing + 2) * 2, 220);
    Check(fast.advancing == 36, "fast lands on the ceiling here", fast.advancing, 36);
    Check(classic.finalHP == 116 && fast.finalHP == 116, "both end at 116", fast.finalHP, 116);

    /* Zero, the KO sentinel's already-zeroed box, overkill and a full heal. */
    Check(Gauge(224, 224, 0, 1).advancing == 0, "no change doesn't advance", 0, 0);
    Check(Gauge(224, 0, 0, 1).advancing == 0, "instant zero doesn't advance", 0, 0);
    Run overkill = Gauge(47, 47, -5000, 1);
    Check(overkill.finalHP == 0 && overkill.advancing <= 36, "overkill in fixed point", overkill.advancing, 36);
    Run heal = Gauge(700, 1, 5000, 1);
    Check(heal.finalHP == 700 && heal.advancing <= 36, "a full heal", heal.advancing, 36);
    /* Below 48 HP the classic pixel rate is the floor, so a one-point change
       on a tiny bar isn't slowed down or hurried up. */
    for (int maxHP = 1; maxHP < 48; maxHP++) {
        Run f = Gauge(maxHP, maxHP, -1, 1), c = Gauge(maxHP, maxHP, -1, 0);
        /* A single point is the whole bar at 1 HP, so the ceiling does apply there. */
        if (c.advancing <= 36) {
            Check(f.advancing == c.advancing, "one point on a small bar keeps its rate", maxHP, f.advancing);
        }
    }
    printf("47 HP, full bar: classic %d advancing, fast %d\n",
           Gauge(47, 47, -47, 0).advancing, Gauge(47, 47, -47, 1).advancing);
    printf("700 HP, full bar: classic %d advancing, fast %d\n",
           Gauge(700, 700, -700, 0).advancing, Gauge(700, 700, -700, 1).advancing);

    printf(sFailures ? "%d failure(s)\n" : "fast HP gauge: ok\n", sFailures);
    return sFailures != 0;
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default=os.environ.get("CC", "clang"))
    ap.add_argument("--no-sanitize", action="store_true")
    args = ap.parse_args()
    functions = "\n\n".join(extract(HEALTHBOX, signature) for signature in [
        "void HealthBox_CalcHP(",
        "s32 HealthBox_FastHPGaugeStep(",
        "static s32 UpdateGauge(",
    ])
    with tempfile.TemporaryDirectory() as work:
        src, exe = os.path.join(work, "gauge.c"), os.path.join(work, "gauge")
        open(src, "w", encoding="utf-8").write(HARNESS.replace("__FUNCTIONS__", functions))
        cmd = shlex.split(args.cc) + ["-std=c99", "-g", "-O1", "-Wall", "-Wextra",
                                      "-fno-omit-frame-pointer"]
        if not args.no_sanitize:
            cmd.append("-fsanitize=address,undefined")
        build = subprocess.run(cmd + [src, "-o", exe], capture_output=True, text=True)
        if build.returncode:
            sys.stderr.write(build.stdout + build.stderr)
            return build.returncode
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=1",
                   UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
        run = subprocess.run([exe], capture_output=True, text=True, env=env)
        sys.stdout.write(run.stdout); sys.stderr.write(run.stderr)
        return run.returncode


if __name__ == "__main__":
    sys.exit(main())
