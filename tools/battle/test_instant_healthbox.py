#!/usr/bin/env python3
"""Check what Instant pacing leaves on a healthbox, command by command.

The helpers come out of battle_display.c verbatim, with the draw recorded
instead of performed, so the test can cover cases a spec battle reaches
slowly or not at all: the KO sentinel, overheal, a cure, EXP at the level
cap, a box with no sprite yet, and a slide task that still owns the box.
tools/battle/test_battle_pacing_live.py runs the same code in the game.

Usage: python3 tools/battle/test_instant_healthbox.py [--cc 'clang ...']
"""
import argparse, os, shlex, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battler_teardown import extract  # noqa: E402
DISPLAY = os.path.join(ROOT, "src", "battle", "battle_display.c")

HARNESS = r'''
#include <stdio.h>
#include <string.h>
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef short s16;
typedef int s32;
typedef signed long long s64;
typedef int BOOL;
typedef struct BattleSystem BattleSystem;
typedef struct ManagedSprite ManagedSprite;
typedef struct SysTask SysTask;
#define HP_CALC_INSTANT_ZERO 0x7FFF
#define HEALTHBOX_INFO_HP_GAUGE (1 << 0)
#define HEALTHBOX_INFO_CURRENT_HP (1 << 1)
#define HEALTHBOX_INFO_EXP_GAUGE (1 << 5)
#define HEALTHBOX_INFO_STATUS (1 << 8)

typedef struct HealthBox {
    u8 state; ManagedSprite *mainSprite; BattleSystem *battleSys; SysTask *task_10;
    u8 battler, type, selectedPartySlot, numSafariBalls;
    s32 curHP, maxHP, damage, hpTemp, curExp, maxExp, expReward, expTemp;
    u8 level, gender, status, caughtSpecies, command, delay;
} HealthBox;
typedef struct BattlerData { HealthBox healthbox; u8 battler; u8 battlerType; } BattlerData;
typedef struct HPGaugeUpdateMessage {
    u8 command, level; s16 curHP; u16 maxHP; u8 padding_06, gender;
    int hpCalcTemp; u32 exp, expToNextLevel;
} HPGaugeUpdateMessage;
typedef struct ExpGaugeUpdateMessage {
    u8 command; u8 padding_01[3]; u32 curExp, gainedExp, expToNextLevel;
} ExpGaugeUpdateMessage;
typedef struct SetStatusIconMessage { u8 command, status; u16 padding_02; } SetStatusIconMessage;
typedef struct RefreshHPGaugeMessage {
    u8 command, level; s16 curHP; u16 maxHP; u8 partySlot;
    u8 status : 5; u8 gender : 2; u8 caughtSpecies : 1;
    u32 curExp, maxExp; int numSafariBalls;
} RefreshHPGaugeMessage;

static u32 BattleSystem_GetBattleType(BattleSystem *s) { (void)s; return 0; }
static u8 HealthBox_Type(int battlerType, u32 battleType) { (void)battleType; return (u8)battlerType; }
static int sDraws; static u32 sLastFlags; static u32 sLastHP;
static void HealthBox_DrawInfo(HealthBox *h, u32 hp, u32 flags)
{
    (void)h; sDraws++; sLastFlags = flags; sLastHP = hp;
}

__FUNCTIONS__

static int sFailures;
static void Check(int ok, const char *what)
{
    if (!ok) { printf("FAIL %s\n", what); sFailures++; }
}
static BattlerData Box(int sprite)
{
    BattlerData b;
    memset(&b, 0, sizeof(b));
    b.battler = 1; b.battlerType = 1;
    b.healthbox.mainSprite = sprite ? (ManagedSprite *)0x1 : NULL;
    b.healthbox.curHP = 235; b.healthbox.maxHP = 235; b.healthbox.level = 50;
    b.healthbox.hpTemp = 235; b.healthbox.expTemp = 400; /* stale animation values */
    b.healthbox.damage = 31; b.healthbox.expReward = -400;
    sDraws = 0; sLastFlags = 0;
    return b;
}

int main(void)
{
    /* Damage arrives as the HP the hit started from plus a signed delta. */
    BattlerData b = Box(1);
    HPGaugeUpdateMessage hp = {0};
    hp.curHP = 235; hp.maxHP = 235; hp.level = 50; hp.hpCalcTemp = -31;
    BattleDisplay_ApplyInstantHPGauge(NULL, &b, &hp);
    Check(b.healthbox.curHP == 204, "damage lands on the final HP, not the starting HP");
    Check(b.healthbox.damage == 0 && b.healthbox.hpTemp == 0, "no stale delta for the HD card");
    Check(sDraws == 1 && sLastHP == 204
        && sLastFlags == (HEALTHBOX_INFO_HP_GAUGE | HEALTHBOX_INFO_CURRENT_HP), "bar and numbers redrawn");

    hp.curHP = 20; hp.hpCalcTemp = -50;
    BattleDisplay_ApplyInstantHPGauge(NULL, &b, &hp);
    Check(b.healthbox.curHP == 0, "overkill floors at zero");
    hp.curHP = 200; hp.hpCalcTemp = 90;
    BattleDisplay_ApplyInstantHPGauge(NULL, &b, &hp);
    Check(b.healthbox.curHP == 235, "overheal stops at max HP");
    hp.curHP = 235; hp.hpCalcTemp = HP_CALC_INSTANT_ZERO;
    BattleDisplay_ApplyInstantHPGauge(NULL, &b, &hp);
    Check(b.healthbox.curHP == 0, "the KO sentinel means zero, not a huge heal");
    hp.curHP = 100; hp.hpCalcTemp = 0;
    BattleDisplay_ApplyInstantHPGauge(NULL, &b, &hp);
    Check(b.healthbox.curHP == 100, "no change stays put");

    /* EXP is a destination inside the level. */
    b = Box(1);
    ExpGaugeUpdateMessage exp = {0};
    exp.curExp = 400; exp.gainedExp = 900; exp.expToNextLevel = 1000;
    BattleDisplay_ApplyInstantExpGauge(NULL, &b, &exp);
    Check(b.healthbox.curExp == 900 && b.healthbox.maxExp == 1000, "EXP ends at its destination");
    Check(b.healthbox.expReward == 0 && b.healthbox.expTemp == 0, "no stale EXP animation");
    Check(sLastFlags == HEALTHBOX_INFO_EXP_GAUGE, "EXP bar redrawn");
    exp.curExp = 900; exp.gainedExp = 1400; /* rolled over before the refresh */
    BattleDisplay_ApplyInstantExpGauge(NULL, &b, &exp);
    Check(b.healthbox.curExp == 1000, "EXP clamps against this level");
    exp.curExp = 0; exp.gainedExp = 0; exp.expToNextLevel = 0; /* level cap */
    BattleDisplay_ApplyInstantExpGauge(NULL, &b, &exp);
    Check(b.healthbox.curExp == 0 && b.healthbox.maxExp == 0, "the level cap leaves an empty bar");

    /* Status sets and clears. */
    b = Box(1);
    SetStatusIconMessage status = {0};
    status.status = 6;
    BattleDisplay_ApplyInstantStatusIcon(NULL, &b, &status);
    Check(b.healthbox.status == 6 && sLastFlags == HEALTHBOX_INFO_STATUS, "status icon set");
    status.status = 0;
    BattleDisplay_ApplyInstantStatusIcon(NULL, &b, &status);
    Check(b.healthbox.status == 0, "a cure clears the icon");

    /* A refresh is a whole snapshot, Safari fields included. */
    b = Box(1);
    RefreshHPGaugeMessage refresh = {0};
    refresh.level = 51; refresh.curHP = 180; refresh.maxHP = 240; refresh.partySlot = 3;
    refresh.status = 6; refresh.gender = 1; refresh.caughtSpecies = 1;
    refresh.curExp = 120; refresh.maxExp = 1100; refresh.numSafariBalls = 17;
    BattleDisplay_ApplyInstantRefresh(NULL, &b, &refresh);
    HealthBox *h = &b.healthbox;
    Check(h->curHP == 180 && h->maxHP == 240 && h->level == 51 && h->gender == 1
        && h->selectedPartySlot == 3 && h->status == 6 && h->caughtSpecies == 1
        && h->numSafariBalls == 17 && h->curExp == 120 && h->maxExp == 1100, "refresh mirrors every field");
    Check(h->damage == 0 && h->hpTemp == 0 && h->expReward == 0 && h->expTemp == 0,
          "refresh drops obsolete deltas");
    Check((sLastFlags & HEALTHBOX_INFO_EXP_GAUGE) == 0 && (sLastFlags & HEALTHBOX_INFO_STATUS),
          "refresh draws what the normal refresh draws");

    /* No sprite yet, and a slide task that still owns the box. */
    b = Box(0);
    hp.curHP = 235; hp.hpCalcTemp = -31; hp.maxHP = 235;
    BattleDisplay_ApplyInstantHPGauge(NULL, &b, &hp);
    BattleDisplay_ApplyInstantRefresh(NULL, &b, &refresh);
    status.status = 6;
    BattleDisplay_ApplyInstantStatusIcon(NULL, &b, &status);
    Check(sDraws == 0 && b.healthbox.curHP == 180, "state lands without dereferencing a sprite");

    b = Box(1);
    b.healthbox.task_10 = (SysTask *)0x2;
    b.healthbox.state = 1; b.healthbox.command = 42; b.healthbox.delay = 9;
    BattleDisplay_ApplyInstantHPGauge(NULL, &b, &hp);
    BattleDisplay_ApplyInstantExpGauge(NULL, &b, &exp);
    BattleDisplay_ApplyInstantStatusIcon(NULL, &b, &status);
    BattleDisplay_ApplyInstantRefresh(NULL, &b, &refresh);
    Check(b.healthbox.task_10 == (SysTask *)0x2 && b.healthbox.state == 1
        && b.healthbox.command == 42 && b.healthbox.delay == 9,
          "an active slide task keeps its own fields");

    printf(sFailures ? "%d failure(s)\n" : "instant healthbox: ok\n", sFailures);
    return sFailures != 0;
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default=os.environ.get("CC", "clang"))
    ap.add_argument("--no-sanitize", action="store_true")
    args = ap.parse_args()
    functions = "\n\n".join(extract(DISPLAY, signature) for signature in [
        "static HealthBox *BattleDisplay_HealthboxForState(",
        "static void BattleDisplay_DrawHealthboxState(",
        "void BattleDisplay_ApplyInstantHPGauge(",
        "void BattleDisplay_ApplyInstantExpGauge(",
        "static void BattleDisplay_ApplyStatusIcon(",
        "void BattleDisplay_ApplyInstantStatusIcon(",
        "static void BattleDisplay_ApplyRefresh(",
        "void BattleDisplay_ApplyInstantRefresh(",
    ])
    with tempfile.TemporaryDirectory() as work:
        src, exe = os.path.join(work, "instant.c"), os.path.join(work, "instant")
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
