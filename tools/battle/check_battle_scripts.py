#!/usr/bin/env python3
"""Fail the build on battle scripts the runtime would have to refuse.

Both halves read their limits from include/constants/battle.h and work on
the assembled archives the build passes with --narc, so the game and the
check can't disagree and source spelling can't matter:

  * compiled members: every move, effect and subscript member must be a
    whole number of words, must not be empty, and must fit the script buffer;
  * call depth: the checker decodes each member's instructions from the
    command table and the assembly macros' word layouts, then requires the
    resolvable call graph to stay inside the return stack. Labels, comments
    and several statements on a line all assemble to the same words, so none
    of them can hide a call. Jumps don't count, because they replace the
    running script, and a call cycle counts as too deep however its
    conditions read. CallFromVar isn't resolvable here, so the runtime guard
    in battle_lib.c stays the authority for those paths.

Usage: check_battle_scripts.py [--root DIR] [--narc NAME=PATH ...] [--stamp PATH]
"""
import argparse, hashlib, os, re, struct, sys
from collections import defaultdict

# Commands whose C handler calls a subscript itself. The assembled words
# don't show these edges, so they're named here; a new one in battle_script.c has
# to be added or the depth check will undercount it.
IMPLICIT_CALLS = {
    "PlayMoveAnimation": ["subscript_wait_move_animation"],
    "PlayMoveAnimationOnMons": ["subscript_wait_move_animation"],
    "RapidSpin": ["subscript_break_bind_effect", "subscript_blow_away_hazards"],
}
# Fixed subscript jumps inside C handlers. These don't pop, so a call in the
# no-target script keeps whatever depth the caller had.
IMPLICIT_JUMPS = {name: ["subscript_no_target"] for name in
                  ("GoToMoveScript", "SetMirrorMove", "Counter", "MirrorCoat", "TryMetalBurst")}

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

# The exceptions above were reviewed against these exact assembled members.
# Any edit to one fails the build until someone reviews the path again and
# updates the hash, because a name alone doesn't prove a guard still exists.
REVIEWED_MEMBERS = {
    "subscript_attack_then_switch_out": "0d8465c7512e2bcb012f637806d145f7454338bc8dc2417a0d668602f3b910cf",
    "subscript_crash_on_miss": "6b2b9185b5710c85a7c62d9361d9e8835a95ef31cf6ad7f7a12ab47d99bb1a00",
    "subscript_faint_check_destiny_bond": "455834728fbf572cfdfe4cc2ebe53cbe5fca0a0e6b8375673e5933636a16f761",
    "subscript_missed": "c0f450f21ff058e67c857126a22c878455468aa392add8c4e276764899c862dd",
    "subscript_pursuit": "649b9203e97ea3d098e84bdb9ef0d17aa7f7c0ee5e90d72a299217e74a3c5acc",
    "subscript_replace_fainted": "b9ab2f186643281a21f4caec29b1ded8db4f9a4c187ddea54880a241a6274f2d",
    "subscript_switch_pokemon": "4a2fed206f4c1a9e583d12a8dac104c0ac650affea7c758afbc8053be5b1044a",
    "subscript_type_resist_berry": "950ec77a3a6fa2c60f605f0ec0d9f7130f9f94436e5a33e06c3a5970a36c6760",
    "subscript_update_hp": "9b8332b279bed300e206170c2f18cd13674fcba9a284e77c723561f9e4d0015d",
}

def limits(root):
    text = open(os.path.join(root, "include/constants/battle.h"), encoding="utf-8").read()
    def constant(name):
        m = re.search(rf"#define {name}\s+(\d+)", text)
        if not m:
            raise SystemExit(f"battle_scripts: {name} isn't in include/constants/battle.h")
        return int(m.group(1))
    return constant("BATTLE_SCRIPT_SIZE_MAX"), constant("BATTLE_SCRIPT_STACK_MAX")


def narc_members(path):
    """Members straight out of the archive, in the shape src/narc.c reads."""
    data = open(path, "rb").read()
    if len(data) < 16:
        raise ValueError("archive is too short to have a header")
    fatb = struct.unpack_from("<H", data, 12)[0]
    fatb_size = struct.unpack_from("<I", data, fatb + 4)[0]
    count = struct.unpack_from("<H", data, fatb + 8)[0]
    btnf = fatb + fatb_size
    fimg = btnf + struct.unpack_from("<I", data, btnf + 4)[0]
    members = []
    for i in range(count):
        start, end = struct.unpack_from("<II", data, fatb + 12 + i * 8)
        members.append(data[fimg + 8 + start:fimg + 8 + end])
    return members


def check_narc(name, members, size_max):
    errs, biggest = [], 0
    for i, member in enumerate(members):
        size = len(member)
        biggest = max(biggest, size)
        if size == 0 or size % 4:
            errs.append(f"battle_scripts: {name} member {i} is {size} bytes, not a whole number of words")
        elif size // 4 > size_max:
            errs.append(f"battle_scripts: {name} member {i} is {size // 4} words, "
                        f"past the {size_max}-word script buffer")
    print(f"battle_scripts: {name}: {len(members)} members, largest {biggest // 4} of {size_max} words")
    return errs


def instruction_layouts(root):
    """Word length of every opcode, from the command table and the macros.

    Most macros emit a fixed number of words. The four message macros emit
    more arguments as the message tag grows, with nested `.if \\tag > TAG_...`
    blocks; this reads those thresholds rather than copying them, so a new
    command or a changed macro can't quietly desynchronise the decoder.
    Returns {opcode: (macro name, length function, relative-jump operand
    positions, tag position or None, tag count)} plus any errors. A macro
    marks a relative jump by emitting `(jump-.) / 4 - N`.
    """
    table = open(os.path.join(root, "include/data/scripts/btlcmd.h"), encoding="utf-8").read()
    commands = re.findall(r"ScriptCommand\((\w+),", table)
    tags = [l.strip() for l in open(os.path.join(root, "generated/battle_message_tags.txt"),
                                    encoding="utf-8") if l.strip()]
    macros, name, body = [], None, []
    for line in open(os.path.join(root, "asm/macros/btlcmd.inc"), encoding="utf-8"):
        m = re.match(r"\s*\.macro\s+(\w+)", line)
        if m:
            name, body = m.group(1), []
        elif re.match(r"\s*\.endm\b", line) and name:
            macros.append((name, body))
            name = None
        elif name:
            body.append(line.strip())

    layouts, errs = {}, []
    for macro, body in macros:
        words = [l[5:].strip() for l in body if l.startswith(".long ")]
        if not words:
            errs.append(f"battle_scripts: macro {macro} emits no words")
            continue
        if words[0].isdigit():
            opcode = int(words[0])
        elif words[0] in commands:
            opcode = commands.index(words[0])
        else:
            errs.append(f"battle_scripts: macro {macro} starts with {words[0]}, which isn't a command")
            continue
        if opcode in layouts:
            errs.append(f"battle_scripts: macros {layouts[opcode][0]} and {macro} both emit opcode {opcode}")
            continue
        jumps = tuple(i for i, w in enumerate(words) if re.search(r"/ 4 - \d+$", w))
        conditions = [l for l in body if l.startswith((".if", ".else", ".rept", ".irp"))]
        if not conditions:
            layouts[opcode] = (macro, lambda words, at, n=len(words): n, jumps, None, len(tags))
            continue
        # The message shape: fixed words, then nested tag thresholds that
        # each add their own arguments.
        thresholds = []
        base, extra, current = 0, [], None
        ok = True
        for line in body:
            m = re.match(r"\.if \\tag > (\w+)$", line)
            if m and m.group(1) in tags:
                current = 0
                thresholds.append(tags.index(m.group(1)))
                extra.append(0)
            elif line.startswith(".long "):
                if current is None:
                    base += 1
                else:
                    extra[-1] += 1
            elif line.startswith((".if", ".else", ".rept", ".irp")):
                ok = False
        if not ok or "\\tag" not in words:
            errs.append(f"battle_scripts: macro {macro} has a conditional layout this checker can't decode")
            continue
        tag_at = words.index("\\tag")
        def length(words, at, base=base, thresholds=tuple(thresholds),
                   extra=tuple(extra), tag_at=tag_at):
            if at + base > len(words):
                return base + sum(extra)  # truncated; the caller reports it
            tag, total = words[at + tag_at], base
            for threshold, count in zip(thresholds, extra):
                if tag > threshold:
                    total += count
                else:
                    break
            return total
        layouts[opcode] = (macro, length, jumps, tag_at, len(tags))
    missing = [commands[i] for i in range(len(commands)) if i not in layouts]
    if missing:
        errs.append(f"battle_scripts: no macro layout for {', '.join(missing)}")
    return layouts, errs


def script_graph(root, archives):
    """Call and jump edges decoded from the assembled members."""
    order = [l.strip() for l in open(os.path.join(
        root, "res/battle/scripts/subscripts/sub_seq.order"), encoding="utf-8") if l.strip()]
    layouts, errs = instruction_layouts(root)
    if errs:
        return None, errs
    subscripts = archives.get("sub_seq", [])
    if len(order) != len(subscripts):
        return None, [f"battle_scripts: sub_seq.order has {len(order)} scripts and "
                      f"sub_seq.narc has {len(subscripts)} members"]
    members = {}
    members.update(zip(order, subscripts))
    for i, member in enumerate(archives.get("be_seq", [])):
        members[f"effect_script_{i:04d}"] = member
    # Every waza member is an entry point, shared tail members included.
    for i, member in enumerate(archives.get("waza_seq", [])):
        members[f"move_script_{i:04d}"] = member
    effects = [k for k in members if k.startswith("effect_script_")]
    moves = [k for k in members if k.startswith("move_script_")]
    if "waza_seq" not in archives:
        print("battle_scripts: waza_seq wasn't built, so move scripts weren't checked")

    edges = defaultdict(list)
    for node, member in members.items():
        if len(member) % 4:
            continue  # check_narc already reports it
        words = list(struct.unpack(f"<{len(member) // 4}i", member))
        instructions, at = [], 0
        while at < len(words):
            layout = layouts.get(words[at])
            if layout is None:
                errs.append(f"battle_scripts: {node} word {at} is {words[at]}, which isn't a battle command")
                instructions = None
                break
            name, length, jumps, tag_at, tag_count = layout
            size = length(words, at)
            if tag_at is not None and at + tag_at < len(words) \
                    and not 0 <= words[at + tag_at] < tag_count:
                # The runtime consumes no arguments for an unknown tag, so
                # guessing a length would put the decoder out of step.
                errs.append(f"battle_scripts: {node} word {at}: {name} has message tag "
                            f"{words[at + tag_at]}, which isn't a declared tag")
                instructions = None
                break
            if at + size > len(words):
                errs.append(f"battle_scripts: {node} word {at}: {name} runs past the end of its member")
                instructions = None
                break
            instructions.append((at, name, size, jumps))
            at += size
        if instructions is None:
            continue
        # The runtime checks that a relative jump lands in the script, not
        # that it lands on an instruction. Rather than decode overlapping
        # instructions, this check simply requires every target to be a
        # decoded start, which all shipped scripts already satisfy.
        starts = {at for at, _, _, _ in instructions}
        for at, name, size, jumps in instructions:
            for operand in jumps:
                target = at + size + words[at + operand]
                if target not in starts:
                    errs.append(f"battle_scripts: {node} word {at}: {name} jumps to word "
                                f"{target}, which isn't an instruction start")
            if name in ("Call", "GoToSubscript"):
                target = words[at + 1]
                if not 0 <= target < len(order):
                    errs.append(f"battle_scripts: {node} word {at}: {name} {target} isn't a subscript")
                else:
                    edges[node].append((order[target], name == "Call"))
            if name == "GoToEffectScript":
                edges[node] += [(e, False) for e in effects]
            if name in ("GoToMoveScript", "SetMirrorMove"):
                edges[node] += [(e, False) for e in moves]
            edges[node] += [(t, True) for t in IMPLICIT_CALLS.get(name, []) if t in members]
            edges[node] += [(t, False) for t in IMPLICIT_JUMPS.get(name, []) if t in members]
    return (members, edges), errs

def check_depth(root, stack_max, archives):
    graph, errs = script_graph(root, archives)
    if graph is None:
        return errs
    sources, edges = graph
    for name, digest in REVIEWED_MEMBERS.items():
        if name in sources and hashlib.sha256(sources[name]).hexdigest() != digest:
            errs.append(f"battle_scripts: {name} changed since its call-depth exception "
                        f"was reviewed; review the guarded path again and update REVIEWED_MEMBERS")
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
    ap.add_argument("--layouts-only", action="store_true",
                    help="only verify that every opcode's word layout is decodable; "
                         "call depth needs the assembled archives, so the build owns it")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    size_max, stack_max = limits(root)
    if args.layouts_only:
        layouts, errs = instruction_layouts(root)
        if not errs:
            print(f"battle_scripts: {len(layouts)} opcode layouts decodable")
    else:
        archives, errs = {}, []
        for entry in args.narc:
            name, _, path = entry.partition("=")
            try:
                archives[name] = narc_members(path)
            except (OSError, ValueError, struct.error) as problem:
                errs.append(f"battle_scripts: {name}: {problem}")
        for required in ("sub_seq", "be_seq"):
            if required not in archives:
                errs.append(f"battle_scripts: {required} wasn't passed with --narc, "
                            f"so call depth can't be checked")
        if not errs:
            errs = check_depth(root, stack_max, archives)
            for name, members in archives.items():
                errs += check_narc(name, members, size_max)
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
