#!/usr/bin/env python3
"""Check the real trainer-AI score addition, including which move wins.

The helper is lifted out of trainer_ai.c verbatim and built with UBSan, so an
extreme script operand cannot hide an intermediate overflow. The choice half
repeats the singles and doubles selection rules (highest score, ties kept in
slot order for one random draw, an ally target under 100 dropped) and compares
the old narrowing arithmetic with the new clamp over a sweep of score sets:
the chosen move may change only where some score actually saturated.

Usage: python3 tools/battle/test_ai_move_score.py [--cc 'clang ...']
"""
import argparse, os, re, shlex, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SOURCE = os.path.join(ROOT, "src", "battle", "trainer_ai", "trainer_ai.c")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battler_teardown import extract  # noqa: E402

HARNESS = r'''
#include <limits.h>
#include <stdio.h>
#include <string.h>
typedef signed char s8;
typedef signed long long s64;
typedef int BOOL;

__FUNCTION__

static int sFailures;
static void Expect(s8 score, int val, int want, int wantSaturated)
{
    BOOL saturated = -1;
    int got = TrainerAI_AddMoveScore(score, val, &saturated);
    if (got != want || saturated != wantSaturated) {
        printf("FAIL %d + %d = %d (saturated %d), want %d (%d)\n",
               score, val, got, saturated, want, wantSaturated);
        sFailures++;
    }
}

/* The arithmetic this replaces: narrow to s8 first, then floor at zero. */
static int OldAdd(int score, int val)
{
    int narrowed = (score + val) & 0xff;
    if (narrowed > 127) narrowed -= 256;
    return narrowed < 0 ? 0 : narrowed;
}

/* Singles selection: slots holding the best score, one draw picks among them. */
static int Choose(const int *scores, const int *present, int draw)
{
    int best[4], count = 1;
    best[0] = 0;
    for (int i = 1; i < 4; i++) {
        if (!present[i]) continue;
        if (scores[best[0]] == scores[i]) best[count++] = i;
        if (scores[best[0]] < scores[i]) { best[0] = i; count = 1; }
    }
    return best[draw % count];
}

int main(void)
{
    Expect(100, 27, 127, 0);          /* exactly at the top, no saturation */
    Expect(100, 28, 127, 1);          /* one over */
    Expect(100, 0, 100, 0);
    Expect(100, -1, 99, 0);
    Expect(100, -100, 0, 0);
    Expect(100, -101, 0, 0);          /* penalties still floor at zero */
    Expect(0, -30, 0, 0);
    Expect(127, 1, 127, 1);
    Expect(127, -1, 126, 0);
    Expect(0, 127, 127, 0);
    Expect(0, 128, 127, 1);
    Expect(100, INT_MAX, 127, 1);
    Expect(100, INT_MIN, 0, 0);
    Expect(127, INT_MAX, 127, 1);
    Expect(-128, INT_MIN, 0, 0);
    Expect(-128, INT_MAX, 127, 1);

    /* Repeated boosts stick at the top, and a later penalty counts from 127. */
    s8 score = 100; BOOL sat; int saturations = 0;
    for (int i = 0; i < 20; i++) { score = TrainerAI_AddMoveScore(score, 5, &sat); saturations += sat; }
    if (score != 127 || saturations == 0) { printf("FAIL repeated boosts: %d\n", score); sFailures++; }
    score = TrainerAI_AddMoveScore(score, -10, &sat);
    if (score != 117 || sat) { printf("FAIL penalty after saturation: %d\n", score); sFailures++; }
    score = TrainerAI_AddMoveScore(score, -200, &sat);
    if (score != 0) { printf("FAIL floor after saturation: %d\n", score); sFailures++; }

    /* Sweep real-shaped evaluations: 100 to start, a few boosts and penalties
       of the sizes script.s uses, plus deliberate overflow cases. Immunity is
       the -30-and-more penalty that floors a move, ties and absent moves are
       covered by the present masks and every draw. */
    static const int kDeltas[] = {0, 1, 2, 3, 5, 8, 10, 20, 27, 28, 40, 90,
                                  -1, -2, -3, -5, -8, -10, -20, -30, -100, -150};
    long cases = 0, changed = 0, changedWithoutSaturation = 0, saturatedCases = 0;
    for (int a = 0; a < 22; a++) for (int b = 0; b < 22; b += 3)
    for (int c = 0; c < 22; c += 5) for (int mask = 1; mask < 16; mask += 5) {
        int deltas[4] = {kDeltas[a], kDeltas[b], kDeltas[c], kDeltas[(a + b + c) % 22]};
        int present[4], oldScores[4], newScores[4], anySaturated = 0;
        for (int i = 0; i < 4; i++) {
            present[i] = (mask >> i) & 1;
            /* Two thinking flags each apply their own delta, as the game does. */
            BOOL s1, s2;
            s8 s = TrainerAI_AddMoveScore(100, deltas[i], &s1);
            s = TrainerAI_AddMoveScore(s, deltas[(i + 1) % 4] / 2, &s2);
            newScores[i] = present[i] ? s : 0;
            anySaturated |= (s1 || s2) && present[i];
            oldScores[i] = present[i] ? OldAdd(OldAdd(100, deltas[i]), deltas[(i + 1) % 4] / 2) : 0;
        }
        if (!present[0]) { present[0] = 1; oldScores[0] = newScores[0] = 0; }
        saturatedCases += anySaturated;
        for (int draw = 0; draw < 8; draw++) {
            cases++;
            int oldChoice = Choose(oldScores, present, draw);
            int newChoice = Choose(newScores, present, draw);
            if (oldChoice != newChoice) {
                changed++;
                if (!anySaturated) changedWithoutSaturation++;
            }
            /* Doubles: the same scores aimed at the ally are dropped under 100,
               so a saturated ally move can only matter through saturation. */
            int oldAlly = oldScores[oldChoice] < 100 ? -1 : oldChoice;
            int newAlly = newScores[newChoice] < 100 ? -1 : newChoice;
            if (oldAlly != newAlly && !anySaturated) changedWithoutSaturation++;
        }
    }
    printf("choice sweep: %ld cases, %ld saturated score sets, %ld choices changed, "
           "%ld changed without saturation\n", cases, saturatedCases, changed, changedWithoutSaturation);
    if (changedWithoutSaturation) sFailures++;
    if (!changed) { printf("FAIL sweep never exercised a changed choice\n"); sFailures++; }

    /* The headline case in plain terms: a rewarded move used to become a zero. */
    BOOL sat2;
    int scores[4] = {TrainerAI_AddMoveScore(100, 40, &sat2), 100, 90, 0};
    int present[4] = {1, 1, 1, 1};
    if (Choose(scores, present, 0) != 0) { printf("FAIL saturated move should win\n"); sFailures++; }
    int old[4] = {OldAdd(100, 40), 100, 90, 0};
    if (old[0] != 0 || Choose(old, present, 0) != 1) { printf("FAIL old behavior not reproduced\n"); sFailures++; }

    printf(sFailures ? "%d failure(s)\n" : "AI move score: ok\n", sFailures);
    return sFailures != 0;
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default=os.environ.get("CC", "clang"))
    ap.add_argument("--no-sanitize", action="store_true")
    ap.add_argument("-O", dest="opt", default="1", help="optimisation level (3 for the release check)")
    args = ap.parse_args()
    function = extract(SOURCE, "static s8 TrainerAI_AddMoveScore(")
    with tempfile.TemporaryDirectory() as work:
        src, exe = os.path.join(work, "score.c"), os.path.join(work, "score")
        open(src, "w", encoding="utf-8").write(HARNESS.replace("__FUNCTION__", function))
        cmd = shlex.split(args.cc) + ["-std=c99", "-g", f"-O{args.opt}", "-Wall", "-Wextra",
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
