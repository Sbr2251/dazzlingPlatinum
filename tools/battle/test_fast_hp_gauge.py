#!/usr/bin/env python3
"""Count the ticks a real HP gauge takes, Classic against Fast.

HealthBox_CalcHP, the Fast step and UpdateGauge come out of healthbox.c
verbatim, so the counts below are the game's own arithmetic rather than a
model of it. Advancing ticks, the finishing call that returns -1 and the
acknowledgement call after it are counted separately, the way the task in
battle_display.c runs them. The task itself and the HD card's animated-HP
choice are real too, because a knockout's last advance reaches zero a call
before the HP commits and the card mustn't flash the starting HP.

Usage: python3 tools/battle/test_fast_hp_gauge.py [--cc 'clang ...']
"""
import argparse, os, shlex, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battler_teardown import extract  # noqa: E402
HEALTHBOX = os.path.join(ROOT, "src", "battle", "healthbox.c")
DISPLAY = os.path.join(ROOT, "src", "battle", "battle_display.c")
HUD = os.path.join(ROOT, "src", "battle", "battle_hud.c")

HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define SDK_PORT 1
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;
typedef signed long long s64;
#define S32_MIN -2147483648
#define HEALTHBOX_NAME_BLOCK_COUNT_X 8
#define HEALTHBOX_HP_CELL_COUNT 6

typedef int BOOL;
#define TRUE 1
#define FALSE 0
#define HEALTHBOX_EXP_CELL_COUNT 12
#define HEALTHBOX_INFO_CURRENT_HP 2
#define BATTLE_TYPE_LINK (1 << 1)
#define BATTLE_STATUS_RECORDING (1 << 4)
#define BATTLE_STATUS_RECORDED (1 << 5)
enum HealthBoxGaugeType { HEALTHBOX_GAUGE_HP = 0, HEALTHBOX_GAUGE_EXP };
typedef struct BattleSystem BattleSystem;
typedef struct SysTask SysTask;
typedef struct HealthBox {
    u8 state; BattleSystem *battleSys; SysTask *task_10;
    u8 battler, command;
    s32 curHP, maxHP, damage, hpTemp, curExp, maxExp, expReward, expTemp;
    u8 numberMode : 1;
    u8 fastHPGaugeActive : 1;
} HealthBox;
static int sDoubleStep, sFastPacing, sAcks;
static u32 sBattleType, sStatusMask;
static struct { int vblankCounter; } gSystem;
static int SIM_Config_prj_DoubleStep(void) { return sDoubleStep; }
static int SIM_Config_prj_BattleFastPacing(void) { return sFastPacing; }
static u32 BattleSystem_GetBattleType(BattleSystem *s) { (void)s; return sBattleType; }
static u32 BattleSystem_GetBattleStatusMask(BattleSystem *s) { (void)s; return sStatusMask; }
static void BattleController_EmitClearCommand(BattleSystem *s, int b, int c) { (void)s; (void)b; (void)c; sAcks++; }
static void SysTask_Done(SysTask *t) { (void)t; }
static void DrawGauge(HealthBox *h, u8 t) { (void)h; (void)t; }
static void HealthBox_DrawInfo(HealthBox *h, u32 hp, u32 f) { (void)h; (void)hp; (void)f; }
static u32 CalcGaugeFill(s32 a, s32 b, s32 c, u8 d) { (void)a; (void)b; (void)c; (void)d; return 1; }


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

typedef struct TaskRun { int renders, advancing, acks, monotonic, finalHP, sawZeroActive; float last[4]; } TaskRun;
/* Drive the real task one render at a time and read the HD card after each. */
static TaskRun RunTask(HealthBox *h, int delta, int direction)
{
    TaskRun run;
    float previous = -1;
    memset(&run, 0, sizeof(run));
    run.monotonic = 1;
    h->state = 0; h->damage = delta; h->fastHPGaugeActive = 0;
    h->task_10 = (SysTask *)0x1;
    int acksBefore = sAcks;
    for (int guard = 0; guard < 10000 && h->task_10; guard++) {
        int stateBefore = h->state;
        s32 tempBefore = h->hpTemp;
        Task_UpdateHPGauge(NULL, h);
        run.renders++;
        gSystem.vblankCounter++;
        if (stateBefore <= 1 && h->state == 1 && h->hpTemp != tempBefore) run.advancing++;
        if (h->fastHPGaugeActive && h->hpTemp == 0) run.sawZeroActive = 1;
        float anim; int disp;
        HdHudAnimatedHP(h, &anim, &disp);
        float frac = h->maxHP ? anim / h->maxHP : 0;
        if (previous >= 0 && ((direction < 0 && frac > previous + 1e-6f)
            || (direction > 0 && frac < previous - 1e-6f))) run.monotonic = 0;
        previous = frac;
        run.last[0] = run.last[1]; run.last[1] = run.last[2];
        run.last[2] = run.last[3]; run.last[3] = frac;
    }
    run.acks = sAcks - acksBefore;
    run.finalHP = h->curHP;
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

    /* The real task and HD card, through the last advance, the finish and
       the one acknowledgement. */
    HealthBox box;
    #define TASK_CASE(maxhp, cur, delta, fast, dbl, type, mask) \
        (memset(&box, 0, sizeof(box)), box.maxHP = (maxhp), box.curHP = (cur), \
         sFastPacing = (fast), sDoubleStep = (dbl), sBattleType = (type), sStatusMask = (mask), \
         gSystem.vblankCounter = 0, RunTask(&box, (delta), (delta) < 0 ? -1 : 1))
    TaskRun ko = TASK_CASE(73, 73, -100, 1, 1, 0, 0);
    printf("live-shaped KO: %d renders, %d advancing, %d ack, card ends %.4f %.4f %.4f %.4f\n",
           ko.renders, ko.advancing, ko.acks, ko.last[0], ko.last[1], ko.last[2], ko.last[3]);
    Check(ko.monotonic && ko.sawZeroActive && ko.finalHP == 0 && ko.acks == 1 && !box.fastHPGaugeActive,
          "Fast KO card never flashes the starting HP", ko.renders, ko.acks);
    TaskRun exact = TASK_CASE(100, 100, -100, 1, 1, 0, 0);
    Check(exact.monotonic && exact.finalHP == 0 && exact.acks == 1, "exact zero", exact.renders, exact.acks);
    TaskRun small = TASK_CASE(47, 47, -47, 1, 1, 0, 0);
    Check(small.monotonic && small.finalHP == 0, "fixed-point KO", small.renders, small.acks);
    TaskRun healed = TASK_CASE(175, 75, 87, 1, 1, 0, 0);
    Check(healed.monotonic && healed.finalHP == 162 && healed.acks == 1, "healing", healed.renders, healed.acks);
    TaskRun drain = TASK_CASE(235, 135, 40, 1, 1, 0, 0);
    Check(drain.monotonic && drain.finalHP == 175, "drain recovery", drain.renders, drain.acks);

    /* Multi-hit: each hit is its own command, task and acknowledgement. */
    memset(&box, 0, sizeof(box)); box.maxHP = 224; box.curHP = 224;
    sFastPacing = 1; sDoubleStep = 1; sBattleType = 0; sStatusMask = 0;
    int multiAcks = 0, multiMono = 1;
    for (int hit = 0; hit < 5; hit++) {
        TaskRun r = RunTask(&box, -30, -1);
        multiAcks += r.acks; multiMono &= r.monotonic;
    }
    Check(multiMono && multiAcks == 5 && box.curHP == 74, "multi-hit", multiAcks, box.curHP);

    /* Doubles: two boxes move in the same renders and keep their own state. */
    HealthBox a, b;
    memset(&a, 0, sizeof(a)); memset(&b, 0, sizeof(b));
    a.maxHP = 73; a.curHP = 73; a.damage = -100; a.task_10 = (SysTask *)0x1;
    b.maxHP = 200; b.curHP = 50; b.damage = 100; b.task_10 = (SysTask *)0x1;
    int acksBefore = sAcks, doublesMono = 1; float pa = 1, pb = 0;
    for (int guard = 0; guard < 1000 && (a.task_10 || b.task_10); guard++) {
        if (a.task_10) Task_UpdateHPGauge(NULL, &a);
        if (b.task_10) Task_UpdateHPGauge(NULL, &b);
        gSystem.vblankCounter++;
        float fa, fb; int d;
        HdHudAnimatedHP(&a, &fa, &d); HdHudAnimatedHP(&b, &fb, &d);
        fa /= a.maxHP; fb /= b.maxHP;
        if (fa > pa + 1e-6f || fb < pb - 1e-6f) doublesMono = 0;
        pa = fa; pb = fb;
    }
    Check(doublesMono && a.curHP == 0 && b.curHP == 150 && sAcks - acksBefore == 2,
          "doubles boxes stay independent", a.curHP, b.curHP);

    /* Gates: 60 Hz Classic advances on alternate renders, 30 Hz on each, and
       Fast uses every render in both. Link and recordings get no Fast step. */
    TaskRun classic60 = TASK_CASE(224, 224, -108, 0, 1, 0, 0);
    TaskRun classic30 = TASK_CASE(224, 224, -108, 0, 0, 0, 0);
    TaskRun fast60 = TASK_CASE(224, 224, -108, 1, 1, 0, 0);
    TaskRun fast30 = TASK_CASE(224, 224, -108, 1, 0, 0, 0);
    printf("task renders: classic 60Hz %d, classic 30Hz %d, fast 60Hz %d, fast 30Hz %d\n",
           classic60.renders, classic30.renders, fast60.renders, fast30.renders);
    Check(classic60.renders == 219 || classic60.renders == 220, "Classic 60 Hz frames", classic60.renders, 220);
    Check(classic30.renders == 110, "Classic 30 Hz frames", classic30.renders, 110);
    Check(fast60.renders == 38 && fast30.renders == 38, "Fast frames at both gates", fast60.renders, fast30.renders);
    Check(classic60.acks == 1 && fast60.acks == 1, "one acknowledgement", classic60.acks, fast60.acks);
    TaskRun link = TASK_CASE(224, 224, -108, 1, 1, BATTLE_TYPE_LINK, 0);
    TaskRun rec = TASK_CASE(224, 224, -108, 1, 1, 0, BATTLE_STATUS_RECORDING);
    TaskRun recd = TASK_CASE(224, 224, -108, 1, 1, 0, BATTLE_STATUS_RECORDED);
    /* The alternate-render gate already keyed off the setting, so these run
       every render as they did before; what they mustn't get is the step. */
    Check(link.renders == 110 && rec.renders == 110 && recd.renders == 110,
          "link and recordings keep the classic step", link.renders, rec.renders);
    /* An idle zero is still no animation. */
    memset(&box, 0, sizeof(box)); box.maxHP = 73; box.curHP = 73; box.hpTemp = 0;
    float anim; int disp; HdHudAnimatedHP(&box, &anim, &disp);
    Check(disp == 73, "idle zero temporary still means curHP", disp, 73);

    printf(sFailures ? "%d failure(s)\n" : "fast HP gauge: ok\n", sFailures);
    return sFailures != 0;
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default=os.environ.get("CC", "clang"))
    ap.add_argument("--no-sanitize", action="store_true")
    args = ap.parse_args()
    functions = "\n\n".join([
        extract(HEALTHBOX, "static s32 UpdateGauge("),
        extract(HEALTHBOX, "void HealthBox_CalcHP("),
        extract(HEALTHBOX, "s32 HealthBox_FastHPGaugeStep("),
        extract(HEALTHBOX, "static s32 HealthBox_DrawGaugeWithStep("),
        extract(HEALTHBOX, "s32 Healthbox_DrawHPBarWithStep("),
        extract(HUD, "static void HdHudAnimatedHP("),
        extract(DISPLAY, "static void Task_UpdateHPGauge("),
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
