#!/usr/bin/env python3
"""Flag and variable namespaces: the C guards, and the static check's own fixtures.

    python3 tools/dazzling/test/test_vars_flags.py [--build build_linux_dev] [--sanitize]

The C half compiles src/vars_flags.c with the build's own flags and runs each invalid id in its
own process, because the right answer there is a controlled stop before anything is read or
written. Canaries on both sides of the struct prove the valid boundaries stay inside it.
"""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
import static_checks  # noqa: E402

HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>
#include "vars_flags.h"

void *SaveData_SaveTable(SaveData *saveData, int saveTableID) { (void)saveData; (void)saveTableID; return NULL; }
void SIM_Headless_AssertFail(const char *file, int line, const char *msg) {
    fprintf(stderr, "%s:%d: %s\n", file, line, msg);
    fflush(stderr);
    _Exit(134);
}

static struct { unsigned char before[64]; VarsFlags vf; unsigned char after[64]; } s;

int main(int argc, char **argv) {
    memset(&s, 0xA5, sizeof(s));
    VarsFlags_Init(&s.vf);
    if (argc > 1) {
        static jmp_buf guard; VarsFlags_ScriptGuardSet(&guard);
        if (setjmp(guard)) { printf("survived\n"); return 0; }
        long id = strtol(argv[2], NULL, 0);
        if (!strcmp(argv[1], "flag")) VarsFlags_SetFlag(&s.vf, (u16)id);
        else if (!strcmp(argv[1], "check")) printf("%d\n", VarsFlags_CheckFlag(&s.vf, (u16)id));
        else *VarsFlags_GetVarAddress(&s.vf, (u16)id) = 1;
        printf("survived\n");
        return 0;
    }
    // Flag 0 means no flag, and setting or clearing it does nothing.
    VarsFlags_SetFlag(&s.vf, 0);
    if (VarsFlags_CheckFlag(&s.vf, 0)) return 2;
    VarsFlags_ClearFlag(&s.vf, 0);
    // Saved boundaries, daily flags included, then the transient flags on their own.
    u16 flags[] = {1, 64, 730, 1013, 1360, 2287, 2720, 2911, VARS_START, VARS_START + 63};
    for (unsigned i = 0; i < sizeof(flags) / sizeof(flags[0]); i++) {
        if (VarsFlags_CheckFlag(&s.vf, flags[i])) return 3;
        VarsFlags_SetFlag(&s.vf, flags[i]);
        if (!VarsFlags_CheckFlag(&s.vf, flags[i])) return 4;
    }
    VarsFlags_ClearFlag(&s.vf, 2911);
    if (VarsFlags_CheckFlag(&s.vf, 2911) || !VarsFlags_CheckFlag(&s.vf, 2720)) return 5;
    // Transient flags share numbers with the first variables without sharing storage.
    *VarsFlags_GetVarAddress(&s.vf, VARS_START) = 0;
    if (!VarsFlags_CheckFlag(&s.vf, VARS_START)) return 6;
    *VarsFlags_GetVarAddress(&s.vf, VARS_START) = 1234;
    *VarsFlags_GetVarAddress(&s.vf, VARS_END - 1) = 5678;
    if (*VarsFlags_GetVarAddress(&s.vf, VARS_START) != 1234) return 7;
    if (*VarsFlags_GetVarAddress(&s.vf, VARS_END - 1) != 5678) return 8;
    for (int i = 0; i < 64; i++) if (s.before[i] != 0xA5 || s.after[i] != 0xA5) return 9;
    printf("valid ok\n");
    return 0;
}
'''


def compile_harness(build, work, sanitize):
    commands = json.load(open(os.path.join(ROOT, build, "compile_commands.json")))
    entry = next(c for c in commands if c["file"] == "../src/vars_flags.c")
    cmd, out, i = shlex.split(entry["command"]), [], 0
    while i < len(cmd):
        arg = cmd[i]
        if arg in ("-MQ", "-MF", "-include-pch", "-o"):
            i += 2
            continue
        if arg in ("-MD", "-c", "../src/vars_flags.c") or arg.startswith("-fdiagnostics"):
            i += 1
            continue
        out.append(arg)
        i += 1
    harness = os.path.join(work, "harness.c")
    open(harness, "w").write(HARNESS)
    exe = os.path.join(work, "harness")
    out += ["-include", "../include/pch/global_pch.h", "../src/vars_flags.c", harness, "-o", exe]
    if sanitize and not any("sanitize" in x for x in out):
        out += ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    r = subprocess.run(out, cwd=os.path.join(ROOT, build), text=True, capture_output=True)
    assert r.returncode == 0, r.stderr[-4000:]
    return exe


def static_fixtures(work):
    root = os.path.join(work, "root")
    os.makedirs(os.path.join(root, "generated"))
    os.makedirs(os.path.join(root, "res", "field", "maps", "x"))
    for name in ("vars_flags.txt", "trainers.txt"):
        shutil.copy(os.path.join(ROOT, "generated", name), os.path.join(root, "generated", name))
    os.makedirs(os.path.join(root, "asm", "macros")); os.makedirs(os.path.join(root, "res", "field", "frontier_scripts")); os.makedirs(os.path.join(root, "src"))
    for name in ("scrcmd.inc", "frscrcmd.inc"):
        shutil.copy(os.path.join(ROOT, "asm", "macros", name), os.path.join(root, "asm", "macros", name))
    script = os.path.join(root, "res", "field", "maps", "x", "scripts.s")
    # Unused declarations past the saved array are in the copied list already, and they stay legal.
    open(script, "w").write("X:\n    SetFlag FLAG_DAILY_0x0B5F\n    SetVar VAR_RESULT, 1\n    End\n")
    assert static_checks.check_vars_flags(root) == []
    for body, needle in (
            ("X:\n    SetFlag FLAG_UNK_0x0B60\n", "FLAG_UNK_0x0B60 is 2912"),
            ("#define MINE FLAG_UNK_0x0FFF\nX:\n    SetFlag MINE\n", "MINE"),
            ("X:\n    SetFlag 2912\n", "SetFlag operand 1 2912"),
            ("X:\n    SetVar 16672, 1\n", "SetVar operand 1 16672"),
            ("X:\n    SetVar 5, 1\n", "SetVar operand 1 5"),
            ("X:\n    SetVar FR_VAR_0x8010, 1\n", "frontier variable in a field script"),
            ("X:\n    WaitTime 1, 0x4120\n", "WaitTime operand 2"),
            ("X:\n    CallBattleTowerFunction BT_FUNC_GET_CHALLENGE_MODE, 0, 0\n", "CallBattleTowerFunction operand 3"),
            ("X:\n    SetVarFromVar VAR_ARC1_PROGRESS, 0x4120\n", "SetVarFromVar operand 2"),
            ("X:\n    SetFlagFromVar 0x4120\n", "SetFlagFromVar operand 1"),
            ("X:\n    SetTrainerFlag 928\n", "SetTrainerFlag 928"),
    ):
        open(script, "w").write(body)
        problems = static_checks.check_vars_flags(root)
        assert any(needle in p for p in problems), (needle, problems)
    # No-result Tower actions keep their zero, and the other VMs and files get their own checks.
    open(script, "w").write("X:\n    CallBattleTowerFunction BT_FUNC_QUICKSAVE, 0, 0\n")
    assert static_checks.check_vars_flags(root) == []
    fr = os.path.join(root, "res", "field", "frontier_scripts", "x.s")
    open(fr, "w").write("X:\n    SetVar VAR_ARC2_PROGRESS, 1\n"); assert static_checks.check_vars_flags(root)
    os.remove(fr)
    ev = os.path.join(root, "res", "field", "maps", "x", "events.json")
    open(ev, "w").write('{"hidden_flag": 2912}'); assert static_checks.check_vars_flags(root)
    os.remove(ev)
    c = os.path.join(root, "src", "x.c")
    open(c, "w").write("void f(void){ VarsFlags_SetFlag(vf, 2912); }"); assert static_checks.check_vars_flags(root)
    open(c, "w").write("void f(void){ VarsFlags_GetVarAddress(vf, VAR_RESULT); }"); assert static_checks.check_vars_flags(root)
    os.remove(c)
    open(script, "w").write("X:\n    CheckFlagFromVar VAR_0x8004, VAR_RESULT\n"); assert static_checks.check_vars_flags(root) == []
    open(fr, "w").write("X:\n    GetSystemVar 0x8000, VAR_RESULT\n"); assert static_checks.check_vars_flags(root); os.remove(fr)
    for body in ('{"var": "VAR_RESULT"}', '{"hidden_item": 2912}'):
        open(ev, "w").write(body); assert static_checks.check_vars_flags(root), body


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", default="build_linux_dev")
    ap.add_argument("--sanitize", action="store_true")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="dz-vars-") as work:
        exe = compile_harness(a.build, work, a.sanitize)
        r = subprocess.run([exe], text=True, capture_output=True)
        assert (r.returncode, r.stdout.strip()) == (0, "valid ok"), (r.returncode, r.stdout, r.stderr)
        invalid = [("flag", 2912), ("flag", 4095), ("flag", 16383), ("flag", 16384 + 64),
                   ("flag", 65535), ("check", 2912), ("var", 0), ("var", 16383),
                   ("var", 16672), ("var", 32768), ("var", 65535)]
        for kind, ident in invalid:
            r = subprocess.run([exe, kind, str(ident)], text=True, capture_output=True)
            if "release" in a.build:
                assert r.returncode == 0 and "has no storage" in r.stderr and "survived" in r.stdout, (kind, ident, r.returncode, r.stdout, r.stderr)
            else:
                assert r.returncode == 134 and "has no storage" in r.stderr and "survived" not in r.stdout, (kind, ident, r.returncode, r.stdout, r.stderr)
        static_fixtures(work)
    print("test_vars_flags: ok" + (" (sanitized)" if a.sanitize else ""))


if __name__ == "__main__":
    main()
