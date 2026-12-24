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
ROTATION = os.path.join(ROOT, "src", "battle_anim", "ov12_02235E94.c")
SPRITES = os.path.join(ROOT, "src", "sprite_system.c")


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
typedef struct NARC NARC;
typedef struct SpriteSystem SpriteSystem;
typedef struct SysTask SysTask;
typedef struct Sprite { int type; } Sprite;
typedef struct ResourceHeader { void *imageProxy; } ResourceHeader;
typedef struct ManagedSprite {
    Sprite *sprite;
    ResourceHeader *resourceHeader;
    void *resourceHeaderList;
    int vramTransfer;
} ManagedSprite;
typedef struct SpriteManager { Sprite *pool; } SpriteManager;
typedef struct BallThrow { int heapID; SpriteSystem *cellActorSys; } BallThrow;
typedef struct BallRotation {
    SpriteManager *unk_2C;
    ManagedSprite *unk_30;
    BallThrow unk_90;
    SysTask *unk_CC;
} BallRotation;
typedef struct HealthBox { int unused; } HealthBox;
typedef struct BattlerData {
    HealthBox healthbox;
    ManagedSprite *managedSprite;
    NARC *narc;
    BallRotation *ballRotation;
} BattlerData;
#define GF_ASSERT(x) ((void)(x))

static char sEvents[512];
static void Note(const char *event) { strcat(sEvents, event); strcat(sEvents, ";"); }
static void Healthbox_DestroySprites(HealthBox *h) { (void)h; Note("healthbox"); }
static void BattlerData_StopIdleBounceAnim(BattlerData *b) { (void)b; Note("bounce"); }
static void NARC_dtor(NARC *n) { (void)n; Note("narc"); }
static void SysTask_Done(SysTask *t) { (void)t; Note("task"); }
static void Heap_Free(void *p) { Note("free"); free(p); }
static void SpriteTransfer_DeleteCharTransfer(void *p) { (void)p; Note("transfer"); }
static void SpriteResourcesHeaderList_Free(void *p) { free(p); Note("headers"); }
/* Sprite_Delete reads the sprite's type first, which is exactly the read
   that lands in freed pool memory when the manager goes first. */
static int sSpriteDeletes;
static void Sprite_Delete(Sprite *sprite)
{
    if (sprite->type == 0) return;
    sprite->type = 0;
    sSpriteDeletes++;
    Note("sprite");
}
/* The manager deletes its list and frees the pool array the ball lives in. */
static void SpriteSystem_FreeResourcesAndManager(SpriteSystem *sys, SpriteManager *man)
{
    (void)sys;
    Note("manager");
    if (man) { free(man->pool); free(man); }
}

__FUNCTION__

static int sFailures;
static void Check(int ok, const char *what, const char *events)
{
    if (!ok) { printf("FAIL %s (events: %s)\n", what, events); sFailures++; }
}

static ManagedSprite *MakeManaged(Sprite *sprite)
{
    ManagedSprite *m = calloc(1, sizeof(*m));
    m->sprite = sprite;
    m->resourceHeader = calloc(1, sizeof(ResourceHeader));
    m->resourceHeaderList = m->resourceHeader;
    return m;
}
static BallRotation *MakeRotation(void)
{
    BallRotation *r = calloc(1, sizeof(*r));
    r->unk_2C = calloc(1, sizeof(SpriteManager));
    r->unk_2C->pool = calloc(4, sizeof(Sprite)); /* the manager's sprite array */
    r->unk_2C->pool[0].type = 1;
    r->unk_30 = MakeManaged(&r->unk_2C->pool[0]);
    return r;
}
static Sprite sBattlerSprite;
static BattlerData *MakeBattler(BallRotation *rotation)
{
    BattlerData *b = calloc(1, sizeof(*b));
    sBattlerSprite.type = 1;
    b->managedSprite = MakeManaged(&sBattlerSprite);
    b->ballRotation = rotation;
    return b;
}
static int sRotationsDestroyed;

int main(void)
{
    /* A ball that was never thrown still belongs to the battler. */
    sEvents[0] = 0; sSpriteDeletes = 0;
    BattlerData_Delete(NULL, MakeBattler(MakeRotation()), 0);
    Check(strcmp(sEvents, "task;sprite;headers;free;manager;free;healthbox;sprite;headers;free;bounce;narc;free;") == 0,
        "task, ball sprite, manager, rotation, then the battler", sEvents);

    /* Render mode 2 keeps the healthbox sprites, and still owns the ball. */
    sEvents[0] = 0; sSpriteDeletes = 0;
    BattlerData_Delete(NULL, MakeBattler(MakeRotation()), 2);
    Check(sSpriteDeletes == 2, "render mode 2 destroys the ball and battler sprites once each", sEvents);
    Check(strstr(sEvents, "healthbox;") == NULL, "render mode 2 keeps healthbox sprites", sEvents);

    /* A thrown ball clears the battler's pointer, so teardown must not touch it. */
    sEvents[0] = 0; sSpriteDeletes = 0;
    BallRotation *transferred = MakeRotation();
    BattlerData *b = MakeBattler(transferred);
    b->ballRotation = NULL; /* what the throw path does when it takes over */
    BattlerData_Delete(NULL, b, 0);
    Check(sSpriteDeletes == 1 && transferred->unk_30->sprite->type == 1
        && strstr(sEvents, "manager;") == NULL,
        "transferred rotation is left alone", sEvents);

    /* No ball at all is a normal no-op, not an error. */
    sEvents[0] = 0; sSpriteDeletes = 0;
    BattlerData *bare = MakeBattler(NULL);
    free(bare->managedSprite->resourceHeader); free(bare->managedSprite);
    bare->managedSprite = NULL;
    BattlerData_Delete(NULL, bare, 0);
    Check(strstr(sEvents, "manager;") == NULL && strstr(sEvents, "task;") == NULL, "null rotation is a no-op", sEvents);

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
    function = "\n\n".join([
        extract(SPRITES, "void Sprite_DeleteAndFreeResources("),
        extract(ROTATION, "void ov12_0223783C("),
        extract(SOURCE, "void BattlerData_Delete("),
    ])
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
