#!/usr/bin/env python3
"""Compile the real BattlerData_Delete under ASan and check who owns the ball.

The game heap is an arena, so a whole-game ASan build cannot see a suballocation
free. This test lifts the function out of battle_io_command.c verbatim, stubs
its neighbours, and backs Heap_Free with free(), which lets ASan catch any read
of the battler after the free. The stubs also record the teardown order, so the
test pins exactly one destruction of a still-owned rotation and none for a
null or already-transferred one.

Usage: python3 tools/battle/test_battler_teardown.py [--cc 'clang ...']
"""
import argparse, os, re, shlex, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SOURCE = os.path.join(ROOT, "src", "battle", "battle_io_command.c")


def extract(path, signature):
    text = open(path, encoding="utf-8").read()
    # The definition, not the prototype near the top of the file.
    match = re.search(re.escape(signature) + r"[^;{]*\{", text)
    if not match:
        raise ValueError(f"no definition of {signature}")
    start, brace = match.start(), match.end() - 1
    depth = 0
    for i in range(brace, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError(f"unterminated {signature}")


HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct BattleSystem BattleSystem;
typedef struct BallRotation BallRotation;
typedef struct NARC NARC;
typedef struct ManagedSprite ManagedSprite;
typedef struct HealthBox { int unused; } HealthBox;
typedef struct BattlerData {
    HealthBox healthbox;
    ManagedSprite *managedSprite;
    NARC *narc;
    BallRotation *ballRotation;
} BattlerData;

static char sEvents[256];
static void Note(const char *event) { strcat(sEvents, event); strcat(sEvents, ";"); }
static void Healthbox_DestroySprites(HealthBox *h) { (void)h; Note("healthbox"); }
static void Sprite_DeleteAndFreeResources(ManagedSprite *s) { (void)s; Note("sprite"); }
static void BattlerData_StopIdleBounceAnim(BattlerData *b) { (void)b; Note("bounce"); }
static void NARC_dtor(NARC *n) { (void)n; Note("narc"); }
static int sRotationsDestroyed;
static void ov12_0223783C(BallRotation *r) { (void)r; sRotationsDestroyed++; Note("rotation"); }
static void Heap_Free(void *p) { Note("free"); free(p); }

__FUNCTION__

static int sFailures;
static void Check(int ok, const char *what, const char *events)
{
    if (!ok) { printf("FAIL %s (events: %s)\n", what, events); sFailures++; }
}

static BattlerData *MakeBattler(BallRotation *rotation)
{
    BattlerData *b = calloc(1, sizeof(*b));
    b->managedSprite = (ManagedSprite *)0x1;
    b->narc = (NARC *)0x2;
    b->ballRotation = rotation;
    return b;
}

int main(void)
{
    /* A ball that was never thrown still belongs to the battler. */
    sEvents[0] = 0; sRotationsDestroyed = 0;
    BattlerData_Delete(NULL, MakeBattler((BallRotation *)0x3), 0);
    Check(sRotationsDestroyed == 1, "still-owned rotation destroyed exactly once", sEvents);
    Check(strcmp(sEvents, "rotation;healthbox;sprite;bounce;narc;free;") == 0,
        "rotation first, then the resources, and the free last", sEvents);
    Check(strstr(sEvents, "rotation;") < strstr(sEvents, "free;"),
        "rotation stopped before the battler is freed", sEvents);

    /* Render mode 2 keeps the healthbox sprites, and still owns the ball. */
    sEvents[0] = 0; sRotationsDestroyed = 0;
    BattlerData_Delete(NULL, MakeBattler((BallRotation *)0x3), 2);
    Check(sRotationsDestroyed == 1, "render mode 2 destroys the rotation once", sEvents);
    Check(strstr(sEvents, "healthbox;") == NULL, "render mode 2 keeps healthbox sprites", sEvents);

    /* A thrown ball clears the battler's pointer, so teardown must not touch it. */
    sEvents[0] = 0; sRotationsDestroyed = 0;
    BallRotation *transferred = (BallRotation *)0x3;
    BattlerData *b = MakeBattler(transferred);
    b->ballRotation = NULL; /* what the throw path does when it takes over */
    BattlerData_Delete(NULL, b, 0);
    Check(sRotationsDestroyed == 0 && transferred != NULL,
        "transferred rotation is left alone", sEvents);

    /* No ball at all is a normal no-op, not an error. */
    sEvents[0] = 0; sRotationsDestroyed = 0;
    BattlerData *bare = MakeBattler(NULL);
    bare->managedSprite = NULL;
    BattlerData_Delete(NULL, bare, 0);
    Check(sRotationsDestroyed == 0, "null rotation is a no-op", sEvents);

    printf(sFailures ? "%d failure(s)\n" : "battler teardown: ok\n", sFailures);
    return sFailures != 0;
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default=os.environ.get("CC", "clang"))
    ap.add_argument("--no-sanitize", action="store_true",
                    help="build without ASan/UBSan (the order checks still run)")
    args = ap.parse_args()
    function = extract(SOURCE, "void BattlerData_Delete(")
    with tempfile.TemporaryDirectory() as work:
        src = os.path.join(work, "teardown.c")
        exe = os.path.join(work, "teardown")
        with open(src, "w", encoding="utf-8") as f:
            f.write(HARNESS.replace("__FUNCTION__", function))
        cmd = shlex.split(args.cc) + ["-std=c99", "-g", "-O1", "-Wall", "-Wextra",
                                      "-fno-omit-frame-pointer"]
        if not args.no_sanitize:
            cmd.append("-fsanitize=address,undefined")
        cmd += [src, "-o", exe]
        build = subprocess.run(cmd, capture_output=True, text=True)
        if build.returncode:
            sys.stderr.write(build.stdout + build.stderr)
            return build.returncode
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0:abort_on_error=1",
                   UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
        run = subprocess.run([exe], capture_output=True, text=True, env=env)
        sys.stdout.write(run.stdout)
        sys.stderr.write(run.stderr)
        return run.returncode


if __name__ == "__main__":
    sys.exit(main())
