#!/usr/bin/env python3
"""Exercise the real battle-script loader, stack and cursor on bad scripts.

Shipped content can't hold a malformed script, so this lifts the loader and
the interpreter's cursor helpers out of battle_lib.c and battle_script.c
verbatim, gives them in-memory archives, and turns the controlled stop into
a longjmp the test can inspect. That makes the important half checkable: a
bad script stops before anything copies, dispatches or changes the stack.

Usage: python3 tools/battle/test_battle_script_bounds.py [--cc 'clang ...'] [-O3]
"""
import argparse, os, re, shlex, struct, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_battler_teardown import extract  # noqa: E402

LIB = os.path.join(ROOT, "src", "battle", "battle_lib.c")
SCRIPT = os.path.join(ROOT, "src", "battle", "battle_script.c")

HARNESS = r'''
#include <limits.h>
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned int u32;
typedef int BOOL;
#define TRUE 1
#define FALSE 0
#define BATTLE_SCRIPT_SIZE_MAX __SIZE_MAX__
#define BATTLE_SCRIPT_STACK_MAX __STACK_MAX__
#define HEAP_ID_BATTLE 0
enum NarcID { NARC_INDEX_BATTLE__SKILL__WAZA_SEQ = 0, NARC_INDEX_BATTLE__SKILL__SUB_SEQ = 1,
              NARC_INDEX_BATTLE__SKILL__BE_SEQ = 29, NARC_OTHER = 7 };
enum HeapID { HEAP_DUMMY };
typedef struct NARC { int numFiles; } NARC;
typedef struct BattleSystem BattleSystem;
typedef struct BattleContext {
    enum NarcID scriptNarc;
    int scriptFile;
    int scriptCursor;
    int scriptWordCount;
    int scriptStackPointer;
    enum NarcID scriptStackNarc[BATTLE_SCRIPT_STACK_MAX];
    int scriptStackFile[BATTLE_SCRIPT_STACK_MAX];
    int scriptStackCursor[BATTLE_SCRIPT_STACK_MAX];
    int scriptTemp;
    int battleScript[BATTLE_SCRIPT_SIZE_MAX];
    int guardAfterScript; /* battleMons follows the buffer in the real context */
} BattleContext;

#include "__BOUNDS_HEADER__"

/* Three archives of members the test can resize between cases. */
#define ARCHIVES 30
#define MEMBERS 8
static int sMemberWords[ARCHIVES][MEMBERS];
static int sMemberBytes[ARCHIVES][MEMBERS]; /* nonzero overrides the word count */
static int sMemberBase[ARCHIVES][MEMBERS];
static int sCounts[ARCHIVES];
static int sCopies;
static NARC *NARC_ctor(enum NarcID id, enum HeapID heap)
{
    (void)heap;
    NARC *n = malloc(sizeof(*n));
    n->numFiles = (id >= 0 && id < ARCHIVES) ? sCounts[id] : 0;
    return n;
}
static void NARC_dtor(NARC *n) { free(n); }
static u32 NARC_GetMemberSizeByIndexPair(enum NarcID id, int file)
{
    return sMemberBytes[id][file] ? (u32)sMemberBytes[id][file]
                                  : (u32)sMemberWords[id][file] * 4;
}
static void NARC_ReadWholeMemberByIndexPair(void *dest, enum NarcID id, int file)
{
    int *words = dest;
    sCopies++;
    for (int i = 0; i < sMemberWords[id][file]; i++) words[i] = sMemberBase[id][file] + i;
}

static jmp_buf sStop;
static void TestAbort(void) { longjmp(sStop, 1); }
#define abort TestAbort

/* The real lookup returns NULL for a selector it doesn't know. */
static void *BattleScript_VarAddress(BattleSystem *sys, BattleContext *ctx, int var)
{
    (void)sys;
    return var == 1234 ? &ctx->scriptTemp : NULL;
}

__FUNCTIONS__

static int sFailures;
static void Check(int ok, const char *what)
{
    if (!ok) { printf("FAIL %s\n", what); sFailures++; }
}
/* Run a statement that must stop; the diagnostic goes to stderr, which the
   driver checks. Returns 1 when it stopped. */
#define STOPS(statement) (setjmp(sStop) == 0 ? ((statement), 0) : 1)

static BattleContext Ctx(void)
{
    BattleContext c;
    memset(&c, 0, sizeof(c));
    c.guardAfterScript = 0x5eed;
    return c;
}
static void Members(void)
{
    memset(sMemberWords, 0, sizeof(sMemberWords));
    memset(sMemberBytes, 0, sizeof(sMemberBytes));
    memset(sCounts, 0, sizeof(sCounts));
    sCopies = 0;
    int ids[3] = {0, 1, 29};
    for (int a = 0; a < 3; a++) {
        sCounts[ids[a]] = MEMBERS;
        for (int i = 0; i < MEMBERS; i++) {
            sMemberWords[ids[a]][i] = 8;
            sMemberBase[ids[a]][i] = ids[a] * 1000 + i * 100;
        }
    }
}

int main(void)
{
    /* Capacity, on both entry points. 400 and 401 are the old ceiling and
       one past it; the buffer now holds four figures' worth of words. */
    int sizes[] = {1, 400, 401, BATTLE_SCRIPT_SIZE_MAX};
    for (int i = 0; i < 4; i++) {
        Members(); BattleContext c = Ctx();
        sMemberWords[1][0] = sizes[i];
        BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0);
        Check(c.scriptWordCount == sizes[i] && c.guardAfterScript == 0x5eed, "load at or under capacity");
        Check(c.battleScript[sizes[i] - 1] == 1000 + sizes[i] - 1, "load copies the whole member");

        Members(); c = Ctx();
        BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 1);
        c.scriptCursor = 2;
        sMemberWords[1][0] = sizes[i];
        BattleSystem_CallScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0);
        Check(c.scriptWordCount == sizes[i] && c.scriptStackPointer == 1 && c.guardAfterScript == 0x5eed,
              "call at or under capacity");
    }
    int bad[] = {BATTLE_SCRIPT_SIZE_MAX + 1, BATTLE_SCRIPT_SIZE_MAX + 500};
    for (int i = 0; i < 2; i++) {
        Members(); BattleContext c = Ctx();
        BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 1);
        int copies = sCopies, first = c.battleScript[0];
        sMemberWords[1][0] = bad[i];
        Check(STOPS(BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0)), "oversized load stops");
        Check(sCopies == copies && c.battleScript[0] == first && c.scriptFile == 1 && c.guardAfterScript == 0x5eed,
              "oversized load copies nothing");
        c.scriptCursor = 2;
        Check(STOPS(BattleSystem_CallScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0)), "oversized call stops");
        Check(sCopies == copies && c.scriptStackPointer == 0, "oversized call leaves the stack alone");
    }

    /* Empty, unaligned, and members that aren't there. */
    Members(); BattleContext c = Ctx();
    sMemberWords[1][0] = 0;
    Check(STOPS(BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0)), "empty script stops");
    Members(); c = Ctx(); sMemberBytes[1][0] = 33;
    Check(STOPS(BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0)), "unaligned script stops");
    Members(); c = Ctx(); sMemberBytes[1][0] = 2;
    Check(STOPS(BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0)), "truncated script stops");
    Members(); c = Ctx();
    Check(STOPS(BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, MEMBERS)), "member past the archive stops");
    Check(STOPS(BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, -1)), "negative member stops");
    Check(STOPS(BattleSystem_LoadScript(&c, NARC_OTHER, 0)), "a non-script archive stops");
    Check(sCopies == 0, "nothing invalid was ever copied");

    /* Four nested calls are the contract; the fifth stops before pushing. */
    Members(); c = Ctx();
    BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__WAZA_SEQ, 0);
    for (int depth = 1; depth <= BATTLE_SCRIPT_STACK_MAX; depth++) {
        c.scriptCursor = depth; /* a distinct resume point per frame */
        BattleSystem_CallScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, depth);
        Check(c.scriptStackPointer == depth, "nested call within the stack");
    }
    c.scriptCursor = 3;
    int copies = sCopies;
    Check(STOPS(BattleSystem_CallScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 5)), "fifth nested call stops");
    Check(c.scriptStackPointer == BATTLE_SCRIPT_STACK_MAX && sCopies == copies,
          "fifth call neither pushes nor copies");
    /* And every frame comes back to its own script and cursor. */
    for (int depth = BATTLE_SCRIPT_STACK_MAX; depth >= 1; depth--) {
        Check(BattleSystem_PopScript(&c) == FALSE, "return reloads the caller");
        Check(c.scriptCursor == depth && c.scriptWordCount == 8, "resume cursor is the caller's");
    }
    Check(BattleSystem_PopScript(&c) == TRUE, "a top-level return is normal");
    Check(BattleSystem_PopScript(&c) == TRUE, "and stays normal");

    /* A caller that no longer fits, or whose cursor no longer lands in it. */
    Members(); c = Ctx();
    BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0);
    c.scriptCursor = 7;
    BattleSystem_CallScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 1);
    sMemberWords[1][0] = 4; /* the caller shrank under its resume cursor */
    copies = sCopies;
    Check(STOPS(BattleSystem_PopScript(&c)), "resume past the reloaded script stops");
    Check(c.scriptStackPointer == 1 && sCopies == copies, "bad return keeps its frame");
    sMemberWords[1][0] = BATTLE_SCRIPT_SIZE_MAX + 1;
    Check(STOPS(BattleSystem_PopScript(&c)), "an oversized caller stops the return");
    c.scriptStackPointer = -1;
    Check(STOPS(BattleSystem_PopScript(&c)), "a negative depth stops");
    c.scriptStackPointer = BATTLE_SCRIPT_STACK_MAX + 1;
    Check(STOPS(BattleSystem_PopScript(&c)), "a depth past the stack stops");

    /* Fetch, operands and jumps judge the loaded words, not the buffer. */
    Members(); c = Ctx();
    sMemberWords[1][0] = 4;
    BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0);
    c.battleScript[0] = 5; c.battleScript[1] = 6; c.battleScript[2] = 7; c.battleScript[3] = 8;
    c.battleScript[4] = 9; /* spare capacity, and a perfectly good opcode */
    Check(BattleScript_FetchOpcode(&c, 224) == 5, "fetch inside the script");
    BattleScript_Iter(&c, 1);
    Check(BattleScript_Read(&c) == 6, "operand inside the script");
    BattleScript_JumpBy(&c, 1);
    Check(c.scriptCursor == 3, "jump inside the script");
    Check(STOPS(BattleScript_JumpBy(&c, 1)), "a jump to one past the end stops");
    Check(c.scriptCursor == 3, "a refused jump doesn't move the cursor");
    Check(STOPS(BattleScript_JumpBy(&c, -4)), "a jump before the start stops");
    Check(STOPS(BattleScript_JumpBy(&c, INT_MAX)), "an extreme jump stops without overflowing");
    Check(STOPS(BattleScript_JumpBy(&c, INT_MIN)), "and so does the other direction");
    BattleScript_Iter(&c, 1); /* stepping over the last opcode is allowed */
    Check(c.scriptCursor == 4, "step to the end");
    Check(STOPS(BattleScript_FetchOpcode(&c, 224)), "fetch from spare capacity stops");
    Check(STOPS(BattleScript_Read(&c)), "an operand in spare capacity stops");
    Check(STOPS(BattleScript_Iter(&c, 1)), "stepping further stops");

    c.scriptCursor = 0; c.battleScript[0] = 224;
    Check(STOPS(BattleScript_FetchOpcode(&c, 224)), "an opcode past the table stops");
    c.battleScript[0] = -1;
    Check(STOPS(BattleScript_FetchOpcode(&c, 224)), "a negative opcode stops");
    c.battleScript[0] = INT_MAX;
    Check(STOPS(BattleScript_FetchOpcode(&c, 224)), "an extreme opcode stops");
    c.scriptCursor = -1;
    Check(STOPS(BattleScript_FetchOpcode(&c, 224)), "a negative cursor stops");

    /* Reloading a shorter script shrinks what's legal straight away. */
    Members(); c = Ctx();
    sMemberWords[1][0] = BATTLE_SCRIPT_SIZE_MAX;
    BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0);
    sMemberWords[1][1] = 2;
    BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 1);
    c.scriptCursor = 2;
    Check(STOPS(BattleScript_FetchOpcode(&c, 224)), "a reload doesn't inherit the old length");

    /* A dynamic call the checker can't resolve, through its command handler. */
    Members(); c = Ctx();
    BattleSystem_LoadScript(&c, NARC_INDEX_BATTLE__SKILL__SUB_SEQ, 0);
    c.battleScript[0] = 0; c.battleScript[1] = 999999; /* no such variable */
    copies = sCopies;
    Check(STOPS(BtlCmd_CallFromVar(NULL, &c)), "an unknown CallFromVar selector stops with a diagnostic");
    Check(c.scriptStackPointer == 0 && sCopies == copies, "unknown selector neither pushes nor copies");
    c.scriptCursor = 0; c.battleScript[1] = 1234; c.scriptTemp = MEMBERS + 5;
    Check(STOPS(BtlCmd_CallFromVar(NULL, &c)), "a valid selector holding a bad member stops");
    Check(c.scriptStackPointer == 0 && sCopies == copies, "bad dynamic member neither pushes nor copies");
    c.scriptCursor = 0; c.scriptTemp = 2;
    Check(BtlCmd_CallFromVar(NULL, &c) == FALSE && c.scriptStackPointer == 1 && c.scriptFile == 2,
          "a valid dynamic call still calls");

    printf(sFailures ? "%d failure(s)\n" : "battle script bounds: ok\n", sFailures);
    return sFailures != 0;
}
'''


def constant(name):
    text = open(os.path.join(ROOT, "include", "constants", "battle.h"), encoding="utf-8").read()
    return re.search(rf"#define {name}\s+(\d+)", text).group(1)


def check_checker():
    """The build check has to fail on the things it claims to catch.

    Fixtures are assembled archives, because that's what the checker reads.
    The spelling cases use the exact words the game's assembler emitted for
    them, which is the point: numeric labels, block comments and several
    statements on a line can't change what the decoder sees.
    """
    checker = os.path.join(ROOT, "tools", "battle", "check_battle_scripts.py")
    problems = []
    table = open(os.path.join(ROOT, "include/data/scripts/btlcmd.h"), encoding="utf-8").read()
    commands = re.findall(r"ScriptCommand\((\w+),", table)
    op = lambda name: commands.index(name)
    CALL, GOTO, END, WAIT = op("BTLCMD_CALL"), op("BTLCMD_GOTOSUBSCRIPT"), op("BTLCMD_END"), op("BTLCMD_WAIT")
    with tempfile.TemporaryDirectory() as root:
        def write(rel, text):
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w", encoding="utf-8").write(text)
        write("include/constants/battle.h",
              "#define BATTLE_SCRIPT_SIZE_MAX  1024\n#define BATTLE_SCRIPT_STACK_MAX 4\n")
        names = [f"subscript_{i}" for i in range(6)] + ["subscript_no_target"]
        write("res/battle/scripts/subscripts/sub_seq.order", "\n".join(names) + "\n")
        for rel in ("include/data/scripts/btlcmd.h", "asm/macros/btlcmd.inc",
                    "generated/battle_message_tags.txt"):
            write(rel, open(os.path.join(ROOT, rel), encoding="utf-8").read())

        def narc(path, members):
            """An archive in the shape src/narc.c reads; members are word lists
            or raw bytes."""
            blobs = [m if isinstance(m, bytes) else struct.pack(f"<{len(m)}i", *m) for m in members]
            fatb, fatb_size, btnf_size = 16, 12 + 8 * len(blobs), 8
            fimg = fatb + fatb_size + btnf_size
            data = bytearray(fimg + 8 + sum(len(b) for b in blobs))
            struct.pack_into("<H", data, 12, fatb)
            struct.pack_into("<I", data, fatb + 4, fatb_size)
            struct.pack_into("<H", data, fatb + 8, len(blobs))
            struct.pack_into("<I", data, fatb + fatb_size + 4, btnf_size)
            at = 0
            for i, blob in enumerate(blobs):
                struct.pack_into("<II", data, fatb + 12 + i * 8, at, at + len(blob))
                data[fimg + 8 + at:fimg + 8 + at + len(blob)] = blob
                at += len(blob)
            open(path, "wb").write(data)
            return path

        def run(subs, effects=None, moves=None):
            args = [sys.executable, checker, "--root", root,
                    "--narc", "sub_seq=" + narc(os.path.join(root, "sub.narc"), subs),
                    "--narc", "be_seq=" + narc(os.path.join(root, "be.narc"), effects or [[END]])]
            if moves is not None:
                args += ["--narc", "waza_seq=" + narc(os.path.join(root, "waza.narc"), moves)]
            return subprocess.run(args, capture_output=True, text=True)

        def chain(opcode, links, first=None):
            subs = [[opcode, i + 1, END] if i < links else [END] for i in range(7)]
            if first is not None:
                subs[0] = first
            return subs

        if run(chain(CALL, 4)).returncode != 0:
            problems.append("four nested calls should pass")
        deep = run(chain(CALL, 5))
        if deep.returncode == 0 or "5 nested calls" not in deep.stderr:
            problems.append(f"five nested calls should fail: {deep.stdout}{deep.stderr}")
        if run(chain(GOTO, 6)).returncode != 0:
            problems.append("jumps shouldn't count against the stack")
        cycle = chain(CALL, 2)
        cycle[2] = [CALL, 0, END]
        result = run(cycle)
        if result.returncode == 0 or "without bound" not in result.stderr:
            problems.append("a call cycle should fail")

        # What the assembler emitted for each spelling of the first call.
        for spelling, words in [
                ("a named inline label", [60, 1, 222]),
                ("a numeric local label", [60, 1, 222]),
                ("a leading block comment", [60, 1, 222]),
                ("an earlier statement on the line", [14, 60, 1, 222])]:
            result = run(chain(CALL, 5, first=words))
            if result.returncode == 0 or "5 nested calls" not in result.stderr:
                problems.append(f"five calls with {spelling} should fail: {result.stdout}{result.stderr}")
        if run(chain(CALL, 4, first=[GOTO, 1, END])).returncode != 0:
            problems.append("a jump into a four-call chain shouldn't count")

        # The shared tail members are waza members like any other.
        moves = [[END]] * 476 + [[CALL, 0, END]]
        result = run(chain(CALL, 4), moves=moves)
        if result.returncode == 0 or "5 nested calls" not in result.stderr:
            problems.append(f"a fifth call from a shared move member should fail: {result.stdout}{result.stderr}")

        # Message arguments aren't instructions. A long tag carries six of
        # them, and these spell a call that mustn't become an edge, while a
        # real call after the message still counts.
        tags = [l.strip() for l in open(os.path.join(ROOT, "generated/battle_message_tags.txt"),
                                        encoding="utf-8") if l.strip()]
        message = [op("BTLCMD_PRINTMESSAGE"), 7, len(tags) - 1, CALL, 0, CALL, 1, 2, 3]
        if run(chain(CALL, 4, first=message + [END])).returncode != 0:
            problems.append("message arguments shouldn't decode as calls")
        result = run(chain(CALL, 5, first=message + [CALL, 1, END]))
        if result.returncode == 0 or "5 nested calls" not in result.stderr:
            problems.append("a call after a long message should still count")
        for label, member in [("an unknown opcode", [9999, END]),
                              ("a truncated instruction", [CALL]),
                              ("a call outside the archive", [CALL, 99, END])]:
            if run(chain(CALL, 1, first=member)).returncode == 0:
                problems.append(f"{label} should fail")

        if run(chain(CALL, 1), effects=[[END] * 1024]).returncode != 0:
            problems.append("a member at capacity should pass")
        if run(chain(CALL, 1), effects=[[END] * 1025]).returncode == 0:
            problems.append("a member one word over should fail")
        if run(chain(CALL, 1), effects=[struct.pack("<2i", END, END) + b"xx"]).returncode == 0:
            problems.append("an unaligned member should fail")
        # Five handlers jump to subscript_no_target without popping, so a
        # call there keeps the caller's depth.
        for name, words in [("GoToMoveScript", [37, 1, END]), ("SetMirrorMove", [62, END]),
                            ("Counter", [90, END]), ("MirrorCoat", [91, END]),
                            ("TryMetalBurst", [147, 0, END])]:
            subs = chain(CALL, 4)
            subs[4], subs[6] = words, [CALL, 5, END]
            result = run(subs, moves=[[END]])
            if result.returncode == 0 or "5 nested calls" not in result.stderr:
                problems.append(f"a fifth call through {name}'s no-target jump should fail: "
                                f"{result.stdout}{result.stderr}")
            subs = chain(CALL, 3)
            subs[3], subs[6] = words, [CALL, 5, END]
            if run(subs, moves=[[END]]).returncode != 0:
                problems.append(f"four calls through {name}'s no-target jump should pass")

        # A relative jump into an operand would execute a different
        # instruction stream, so the check won't guess at it.
        subs = chain(CALL, 4)
        subs[4] = [59, 1, 50, 60, 5, 222]
        result = run(subs)
        if result.returncode == 0 or "isn't an instruction start" not in result.stderr:
            problems.append(f"a jump into an operand should fail: {result.stdout}{result.stderr}")
        subs = chain(CALL, 1)
        subs[0] = [59, 1, WAIT, END]              # forward, onto the End
        subs[1] = [WAIT, 59, -3, END]             # backward, onto the Wait
        if run(subs).returncode != 0:
            problems.append("valid forward and backward jumps should pass")
        subs[0] = [59, 99, END]
        if run(subs).returncode == 0:
            problems.append("a jump outside the member should fail")

        # An unknown message tag consumes no arguments at run time.
        subs = chain(CALL, 4)
        subs[4] = [21, 1, len(tags), CALL, 5, END, END, END, END, END]
        result = run(subs)
        if result.returncode == 0 or "isn't a declared tag" not in result.stderr:
            problems.append(f"an unknown message tag should fail: {result.stdout}{result.stderr}")
        subs[4] = [21, 1, len(tags) - 1, CALL, 5, END, END, END, END, END]
        if run(subs).returncode != 0:
            problems.append("the longest declared tag should still pass")

        # Reviewed exceptions are pinned to the members that were reviewed.
        # Same names, unconditional calls, no guards: that has to fail.
        reviewed = ["subscript_replace_fainted", "subscript_switch_pokemon",
                    "subscript_pursuit", "subscript_missed", "subscript_crash_on_miss",
                    "subscript_update_hp", "subscript_type_resist_berry"]
        write("res/battle/scripts/subscripts/sub_seq.order", "\n".join(reviewed) + "\n")
        result = run([[CALL, i + 1, END] if i < 5 else [END] for i in range(7)])
        if result.returncode == 0 or "review the guarded path again" not in result.stderr:
            problems.append(f"an unguarded chain with reviewed names should fail: "
                            f"{result.stdout}{result.stderr}")
        write("res/battle/scripts/subscripts/sub_seq.order", "\n".join(names) + "\n")

        if run(chain(CALL, 1), effects=[b""]).returncode == 0:
            problems.append("an empty member should fail")
    for problem in problems:
        print(f"FAIL build check: {problem}")
    if not problems:
        print("battle script build check: ok")
    return not problems

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", default=os.environ.get("CC", "clang"))
    ap.add_argument("--no-sanitize", action="store_true")
    ap.add_argument("-O", dest="opt", default="1")
    args = ap.parse_args()
    functions = "\n\n".join([
        extract(LIB, "void BattleSystem_StopMalformedScript("),
        extract(LIB, "static int BattleScript_ValidateMember("),
        extract(LIB, "void BattleSystem_LoadScript("),
        extract(LIB, "void BattleSystem_CallScript("),
        extract(LIB, "BOOL BattleSystem_PopScript("),
        extract(SCRIPT, "static int BattleScript_Read("),
        extract(SCRIPT, "static int BattleScript_FetchOpcode("),
        extract(SCRIPT, "static void BattleScript_Iter("),
        extract(SCRIPT, "static void BattleScript_JumpBy("),
        extract(SCRIPT, "static void BattleScript_Call("),
        extract(SCRIPT, "static BOOL BtlCmd_CallFromVar("),
    ])
    source = (HARNESS.replace("__FUNCTIONS__", functions)
              .replace("__SIZE_MAX__", constant("BATTLE_SCRIPT_SIZE_MAX"))
              .replace("__STACK_MAX__", constant("BATTLE_SCRIPT_STACK_MAX"))
              .replace("__BOUNDS_HEADER__",
                       os.path.join(ROOT, "include", "battle", "battle_script_bounds.h")))
    with tempfile.TemporaryDirectory() as work:
        src, exe = os.path.join(work, "bounds.c"), os.path.join(work, "bounds")
        open(src, "w", encoding="utf-8").write(source)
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
        sys.stdout.write(run.stdout)
        # Every stop has to name the archive, member, cursor, size and depth.
        diagnostics = [l for l in run.stderr.splitlines() if l.startswith("battle script:")]
        pattern = re.compile(r"\(archive -?\d+, member -?\d+, cursor -?\d+, size -?\d+ bytes, depth -?\d+\)$")
        bad = [l for l in diagnostics if not pattern.search(l)]
        print(f"{len(diagnostics)} diagnostics, all with archive/member/cursor/size/depth"
              if diagnostics and not bad else f"FAIL diagnostics: {bad or 'none printed'}")
        if run.returncode or bad or not diagnostics:
            sys.stderr.write(run.stderr)
            return 1
        return 0 if check_checker() else 1


if __name__ == "__main__":
    sys.exit(main())
