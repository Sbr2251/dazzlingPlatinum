#!/usr/bin/env python3
"""Flag and variable namespaces at build time: the static check's good and bad fixtures."""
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
            ("    InitScriptGoToIfEqual 0x4120, 1, 1\n", "InitScriptGoToIfEqual operand 1"),
            ("    InitScriptGoToIfEqual VAR_RESULT, 0, 1\n", "InitScriptGoToIfEqual operand 1"),
            ("    InitScriptGoToIfEqual VAR_ARC1_PROGRESS, VAR_RESULT, 1\n", "InitScriptGoToIfEqual operand 2"),
            ("X:\n    SetVar VAR_ARC1_PROGRESS, 0x4120\n", "SetVar operand 2"),
            ("X:\n    CompareVarToVar VAR_RESULT, 0x4120\n", "CompareVarToVar operand 2"),
            ("X:\n    CompareVarToValue 0x4120, 0\n", "CompareVarToValue operand 1"),
            ("X:\n    GoToIfEq VAR_RESULT, VARS_END, Label\n", "GoToIfEq operand 2"),
            ("X:\n    CallIfNe 0x4120, 1, Label\n", "CallIfNe operand 1"),
            ("#define BAD 0x4120\n#define TIMER BAD\nX:\n    WaitTime 1, TIMER\n", "WaitTime operand 2"),
            ("#define BAD 0x4120\n#define TIMER BAD\n    InitScriptGoToIfEqual TIMER, 0, 1\n", "InitScriptGoToIfEqual operand 1"),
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
    open(script, "w").write("X:\n    CheckFlagFromVar VAR_0x8004, VAR_RESULT\n    InitScriptGoToIfEqual VAR_ARC1_PROGRESS, 7, 1\n    InitScriptGoToIfEqual VAR_MAP_LOCAL_0x0F, VAR_ARC1_PROGRESS, 1\n    SetVar VAR_ARC1_PROGRESS, 0xFFFF\n    GoToIfEq VAR_RESULT, 999, X\n    CompareVarToValue VAR_RESULT, 0x4120\n"); assert static_checks.check_vars_flags(root) == []
    open(fr, "w").write("X:\n    GetSystemVar 0x8000, VAR_RESULT\n"); assert static_checks.check_vars_flags(root); os.remove(fr)
    for body in ('{"var": "VAR_RESULT"}', '{"hidden_item": 2912}'):
        open(ev, "w").write(body); assert static_checks.check_vars_flags(root), body


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", default="build_linux_dev")
    ap.add_argument("--sanitize", action="store_true")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="dz-vars-") as work:
        static_fixtures(work)
    print("test_vars_flags: ok" + (" (sanitized)" if a.sanitize else ""))


if __name__ == "__main__":
    main()
