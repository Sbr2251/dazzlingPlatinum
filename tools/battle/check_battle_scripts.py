#!/usr/bin/env python3
"""Fail the build on battle scripts the runtime would have to refuse.

Two halves, both reading their limits from include/constants/battle.h so the
game and the check can't disagree:

  * compiled members: every move, effect and subscript member of the archives
    passed with --narc must be a whole number of words, must not be empty,
    and must fit the script buffer;
  * call depth: the resolvable call graph of the script sources must not nest
    calls deeper than the return stack. Jumps don't count, because they
    replace the running script, and a call cycle counts as too deep however
    its conditions read. CallFromVar isn't resolvable here, so the runtime
    guard in battle_lib.c stays the authority for those paths.

Usage: check_battle_scripts.py [--root DIR] [--narc NAME=PATH ...] [--stamp PATH]
"""
import argparse, glob, os, re, struct, sys
from collections import defaultdict

# Commands whose C handler calls a subscript itself. The script text doesn't
# show these edges, so they're named here; a new one in battle_script.c has
# to be added or the depth check will undercount it.
IMPLICIT_CALLS = {
    "PlayMoveAnimation": ["subscript_wait_move_animation"],
    "PlayMoveAnimationOnMons": ["subscript_wait_move_animation"],
    "RapidSpin": ["subscript_break_bind_effect", "subscript_blow_away_hazards"],
}

# Chains the graph can draw that the battle can't actually run, each with the
# reason it can't. They're matched as whole call paths, so new content that
# reaches the same scripts a different way still fails, and the runtime guard
# covers all of them regardless.
#
# subscript_crash_on_miss and subscript_faint_check_destiny_bond both set
# SYSCTL_SKIP_SPRITE_BLINK before calling subscript_update_hp, and that flag
# is exactly what makes update_hp skip its type-resist berry call.
# subscript_pursuit only runs a Pursuit, and SYSCTL_CRASH_DAMAGE is cleared by
# BattleContext_Init before the action and set only by the crash effect
# script, so the missed script it calls can't take the crash branch. At turn
# end, where subscript_replace_fainted runs, TryPursuit can't trigger at all:
# every battler's action is already BATTLE_CONTROL_MOVE_END.
UNREACHABLE = {
    ("subscript_attack_then_switch_out", "subscript_pursuit", "subscript_missed",
     "subscript_crash_on_miss", "subscript_update_hp", "subscript_type_resist_berry"),
    ("subscript_replace_fainted", "subscript_switch_pokemon", "subscript_pursuit",
     "subscript_faint_check_destiny_bond", "subscript_update_hp", "subscript_type_resist_berry"),
    ("subscript_replace_fainted", "subscript_switch_pokemon", "subscript_pursuit",
     "subscript_missed", "subscript_crash_on_miss", "subscript_update_hp"),
    ("subscript_replace_fainted", "subscript_switch_pokemon", "subscript_pursuit",
     "subscript_missed", "subscript_crash_on_miss", "subscript_update_hp",
     "subscript_type_resist_berry"),
    ("subscript_switch_pokemon", "subscript_pursuit", "subscript_missed",
     "subscript_crash_on_miss", "subscript_update_hp", "subscript_type_resist_berry"),
}


def limits(root):
    text = open(os.path.join(root, "include/constants/battle.h"), encoding="utf-8").read()
    def constant(name):
        m = re.search(rf"#define {name}\s+(\d+)", text)
        if not m:
            raise SystemExit(f"battle_scripts: {name} isn't in include/constants/battle.h")
        return int(m.group(1))
    return constant("BATTLE_SCRIPT_SIZE_MAX"), constant("BATTLE_SCRIPT_STACK_MAX")


def check_narc(name, path, size_max):
    """Member sizes straight out of the archive's FATB, as src/narc.c reads it."""
    data = open(path, "rb").read()
    if len(data) < 16:
        return [f"battle_scripts: {name}: archive is too short to have a header"]
    fatb = struct.unpack_from("<H", data, 12)[0]
    count = struct.unpack_from("<H", data, fatb + 8)[0]
    errs, biggest = [], 0
    for i in range(count):
        start, end = struct.unpack_from("<II", data, fatb + 12 + i * 8)
        size = end - start
        biggest = max(biggest, size)
        if size == 0 or size % 4:
            errs.append(f"battle_scripts: {name} member {i} is {size} bytes, not a whole number of words")
        elif size // 4 > size_max:
            errs.append(f"battle_scripts: {name} member {i} is {size // 4} words, "
                        f"past the {size_max}-word script buffer")
    print(f"battle_scripts: {name}: {count} members, largest {biggest // 4} of {size_max} words")
    return errs


def script_graph(root):
    order = [l.strip() for l in open(os.path.join(
        root, "res/battle/scripts/subscripts/sub_seq.order"), encoding="utf-8") if l.strip()]
    names = [l.strip() for l in open(os.path.join(
        root, "generated/battle_subscripts.txt"), encoding="utf-8") if l.strip()]
    if len(order) != len(names):
        return None, [f"battle_scripts: sub_seq.order has {len(order)} scripts and "
                      f"battle_subscripts.txt has {len(names)} names"]
    by_name = dict(zip(names, order))
    sources = {}
    for name in order:
        sources[name] = os.path.join(root, "res/battle/scripts/subscripts", name + ".s")
    for path in glob.glob(os.path.join(root, "res/battle/scripts/effects/*.s")):
        sources[os.path.basename(path)[:-2]] = path
    for path in glob.glob(os.path.join(root, "res/moves/*/script.s")):
        sources["move_" + path.split(os.sep)[-2]] = path
    # res/moves/meson.build also builds the shared member for the moves past
    # the authored ones. It only jumps today, but it's an entry point all
    # the same, so a call added there has to count.
    for path in glob.glob(os.path.join(root, "res/moves/.shared/script_*.s")):
        sources["move_shared_" + os.path.basename(path)[:-2]] = path

    edges, errs = defaultdict(list), []
    effects = [k for k in sources if k.startswith("effect_script_")]
    moves = [k for k in sources if k.startswith("move_")]
    for node, path in sources.items():
        for number, line in enumerate(open(path, encoding="utf-8"), 1):
            text = line.split("//")[0].strip()
            # The assembler takes labels and a command on one line.
            while True:
                stripped = re.sub(r"^[A-Za-z_.$][\w.$]*:\s*", "", text)
                if stripped == text:
                    break
                text = stripped
            m = re.match(r"(Call|GoToSubscript)\s+(\S+)", text)
            if m:
                target = by_name.get(m.group(2))
                if target is None:
                    errs.append(f"battle_scripts: {os.path.relpath(path, root)}:{number}: "
                                f"{m.group(1)} {m.group(2)} isn't a subscript")
                else:
                    edges[node].append((target, m.group(1) == "Call"))
            elif re.match(r"GoToEffectScript\b", text):
                edges[node] += [(e, False) for e in effects]
            elif re.match(r"(GoToMoveScript|SetMirrorMove)\b", text):
                edges[node] += [(e, False) for e in moves]
            else:
                for command, targets in IMPLICIT_CALLS.items():
                    if re.match(rf"{command}\b", text):
                        edges[node] += [(t, True) for t in targets]
    return (sources, edges), errs


def check_depth(root, stack_max):
    graph, errs = script_graph(root)
    if graph is None:
        return errs
    sources, edges = graph
    sys.setrecursionlimit(20000)

    # Collapse strongly connected scripts first. Move and effect scripts jump
    # to each other freely, so without this the walk would chase its own tail.
    visited, order = set(), []
    def visit(v):
        visited.add(v)
        for w, _ in edges[v]:
            if w not in visited:
                visit(w)
        order.append(v)
    for v in sources:
        if v not in visited:
            visit(v)
    reverse = defaultdict(list)
    for v in edges:
        for w, _ in edges[v]:
            reverse[w].append(v)
    component = {}
    def assign(v, c):
        component[v] = c
        for w in reverse[v]:
            if w not in component:
                assign(w, c)
    for v in reversed(order):
        if v not in component:
            assign(v, v)
    members = defaultdict(list)
    for v, c in component.items():
        members[c].append(v)

    for v in edges:
        for w, is_call in edges[v]:
            if is_call and component[v] == component[w]:
                errs.append(f"battle_scripts: {v} calls {w}, which can get back to {v}; "
                            f"the return stack would grow without bound")

    # Unique edges between components, then every call path past the stack.
    between = {}
    for c, nodes in members.items():
        found = {}
        for v in nodes:
            for w, is_call in edges[v]:
                if component[w] != c:
                    found[(v, w, is_call)] = True
        between[c] = list(found)

    too_deep = set()
    def walk(c, depth, path):
        if depth > stack_max:
            too_deep.add(tuple(path))
        if depth > stack_max + 2:
            return
        for v, w, is_call in between[c]:
            walk(component[w], depth + is_call, path + [w] if is_call and path else
                 ([v, w] if is_call else path))
    for c in members:
        walk(c, 0, [])

    runnable = [p for p in too_deep if p not in UNREACHABLE]
    for path in sorted(runnable):
        errs.append("battle_scripts: " + " calls ".join(path) +
                    f" ({len(path) - 1} nested calls, and the return stack holds {stack_max})")
    print(f"battle_scripts: {len(sources)} scripts, {len(too_deep - UNREACHABLE)} reachable "
          f"call paths past {stack_max} nested calls "
          f"({len(too_deep & UNREACHABLE)} reviewed unreachable)")
    stale = UNREACHABLE - too_deep
    if stale:
        print(f"battle_scripts: {len(stale)} unreachable path(s) no longer exist; "
              f"drop them from check_battle_scripts.py")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--narc", action="append", default=[], metavar="NAME=PATH")
    ap.add_argument("--stamp", help="write this file when the check passes")
    ap.add_argument("--source-only", action="store_true", help="skip the compiled archives")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    size_max, stack_max = limits(root)
    errs = check_depth(root, stack_max)
    if not args.source_only:
        for entry in args.narc:
            name, _, path = entry.partition("=")
            errs += check_narc(name, path, size_max)
    for err in errs:
        print(err, file=sys.stderr)
    if errs:
        return 1
    if args.stamp:
        with open(args.stamp, "w", encoding="utf-8") as f:
            f.write(f"battle scripts fit {size_max} words and {stack_max} nested calls\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
