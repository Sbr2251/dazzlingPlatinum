#!/usr/bin/env python3
"""Gen 5 move camera table: which damaging moves keep the resting view.

The Gen 5 move camera (src/battle/battle_gen5_cam.c, BattleGen5Cam_NotifyAttack) cuts to the
target close-up for the player's damaging moves on the foe (G18, battle.gif's Scratch). In that
view the attacker is beside or behind the camera, so an effect that starts on the attacker or
travels from it (Energy Ball, Flamethrower, Hydro Pump, a copy of the attacker...) would play
off-screen. Those moves keep the resting view, where the legacy effect is remapped through both
battlers.

This script follows each res/moves/<move>/anim.s along the path the player's single-battle
strike takes (attacker on the player side, not a contest, no friendly fire, the strike turn of a
charge move) and flags the move when that path has an effect on the attacker:

- an emitter placed on the attacker (EMITTER_CB_SET_POS_TO_ATTACKER/_2, the axis callbacks that
  start at the attacker), or a generic emitter whose SetExtraParams position is the attacker (the
  start battler with the attacker as the start, or the end battler with the attacker as the end);
- an emitter placed on the field rather than on a battler (no callback: the resource's own place
  about the screen centre; the battlers' midpoint table; a side's place; a generic emitter with no
  position or an explicit one), which crosses the screen on the DS;
- an emitter moved from the attacker to the defender (Func_MoveEmitterA2B*);
- an OAM copy of the attacker (AddPokemonSprite BATTLER_ROLE_ATTACKER).

A second list holds the flagged moves whose effects are all on the attacker (none on the field
or the defender): a status move among them is remapped about the attacker at the resting view.

It writes include/battle/battle_gen5_move_cam_table.h. Rerun after changing a move animation:
    python3 tools/battle_stage/gen5_move_cam.py            # write the header
    python3 tools/battle_stage/gen5_move_cam.py --check    # exit 1 if the header is stale
    python3 tools/battle_stage/gen5_move_cam.py --why MOVE  # the flagging statements
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MOVES = ROOT / "res" / "moves"
OUT = ROOT / "include" / "battle" / "battle_gen5_move_cam_table.h"

# battle_anim.h EMITTER_CB_*: callbacks that place the emitter on the attacker, or on the field
# (no callback: the resource's own place about the screen centre; the battlers' midpoint table;
# a side's place, for spread moves)
ATTACKER_CBS = {3, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 21}
FIELD_CBS = {0, 1, 2, 18, 19, 20, 22}
CB_GENERIC = 17
CB_NAMES = {
    "EMITTER_CB_NONE": 0, "EMITTER_CB_SET_POS_TO_ENEMY_1": 1, "EMITTER_CB_SET_POS_TO_PLAYER_1": 2,
    "EMITTER_CB_SET_POS_TO_ATTACKER": 3, "EMITTER_CB_SET_POS_TO_DEFENDER": 4, "EMITTER_CB_SET_AXIS_POS": 5,
    "EMITTER_CB_SET_AXIS_POS_REVERSED": 6, "EMITTER_CB_SET_AXIS_POS_CONVERGE_DEFAULT": 7,
    "EMITTER_CB_SET_AXIS_POS_CONVERGE_CENTER": 8, "EMITTER_CB_SET_AXIS_POS_CONVERGE_ATTACKER": 9,
    "EMITTER_CB_SET_AXIS_POS_CONVERGE_DEFENDER": 10, "EMITTER_CB_SET_AXIS_POS_CONVERGE_EXPLICIT": 11,
    "EMITTER_CB_SET_AXIS_POS_MAGNET_DEFAULT": 12, "EMITTER_CB_SET_AXIS_POS_MAGNET_CENTER": 13,
    "EMITTER_CB_SET_AXIS_POS_MAGNET_ATTACKER": 14, "EMITTER_CB_SET_AXIS_POS_MAGNET_DEFENDER": 15,
    "EMITTER_CB_SET_AXIS_POS_MAGNET_EXPLICIT": 16, "EMITTER_CB_GENERIC": 17,
    "EMITTER_CB_SET_POS_BASED_ON_BATTLERS": 18, "EMITTER_CB_SET_POS_TO_ATTACKER_SIDE": 19,
    "EMITTER_CB_SET_POS_TO_DEFENDER_SIDE": 20, "EMITTER_CB_SET_POS_TO_ATTACKER_2": 21, "EMITTER_CB_NONE_2": 22,
}
# battle_anim.h EMITTER_POS_*: positions at the start battler (the others are the end battler,
# explicit, or contest-only). 12 is the attacker's side whatever the target mode.
POS_START = {1, 4, 6, 8, 10, 14, 16, 18, 20, 22, 24, 26, 30, 31, 32, 34, 100}
POS_END = {2, 5, 7, 9, 11, 15, 17, 19, 21, 23, 25, 27, 101}
POS_ATTACKER_SIDE = 12
# no position (the resource's own place), explicit, the sides, contest-only places
POS_FIELD = {0, 3, 12, 13, 28, 29, 33}
# EMITTER_TARGET_MODE_*: the start battler is the defender in 1 and 3
TARGET_FROM_DEFENDER = {1, 3}

LINE_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*(.*?)\s*(?://.*)?$")
LABEL_RE = re.compile(r"^([A-Za-z_]\w*):")


def to_int(tok):
    tok = tok.strip()
    if tok in CB_NAMES:
        return CB_NAMES[tok]
    try:
        return int(tok, 0)
    except ValueError:
        return None


def parse(path):
    """{label: [(cmd, args, lineno)]} in order, plus the label order."""
    blocks, order, cur = {}, [], None
    for n, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.split("//")[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = LABEL_RE.match(line)
        if m:
            cur = m.group(1)
            blocks[cur] = []
            order.append(cur)
            continue
        m = LINE_RE.match(line)
        if m and cur is not None:
            args = [a.strip() for a in m.group(2).split(",")] if m.group(2) else []
            blocks[cur].append((m.group(1), args, n))
    return blocks, order


def walk(blocks, order):
    """The statements on the player's single-battle strike path, in execution order."""
    out = []
    seen = set()

    def run(label, depth=0):
        if label not in blocks or depth > 16:
            return "end"
        idx = order.index(label)
        while True:
            key = (label, depth)
            if key in seen:
                return "end"
            seen.add(key)
            for cmd, args, n in blocks[label]:
                if cmd == "End":
                    return "end"
                if cmd == "Return":
                    return "ret"
                if cmd == "Jump":
                    return run(args[0], depth + 1)
                if cmd == "Call":
                    if run(args[0], depth + 1) == "end":
                        return "end"
                    continue
                if cmd in ("JumpIfContest", "JumpIfFriendlyFire"):
                    continue  # not taken
                if cmd == "JumpIfBattlerSide":
                    # role, player-side label, enemy-side label: the attacker is on the player side
                    return run(args[1], depth + 1)
                if cmd == "JumpIfEffectChanceOdd":
                    # even, odd: the strike (odd effect chance) of a charge move
                    return run(args[1], depth + 1)
                if cmd == "JumpIfWeather":
                    continue
                out.append((cmd, args, n))
            # fall through into the next label
            idx += 1
            if idx >= len(order):
                return "end"
            label = order[idx]

    if order:
        run(order[0])
    return out


DEFENDER_CBS = {4, 6}


def defender_effects(stmts):
    """Whether the strike also puts an effect on the defender (or moves one between the two)."""
    for i, (cmd, args, n) in enumerate(stmts):
        if cmd.startswith("CreateEmitter") and args:
            cb = to_int(args[-1])
            if cb in DEFENDER_CBS:
                return True
            if cb == CB_GENERIC:
                for cmd2, args2, n2 in stmts[i + 1:i + 3]:
                    if cmd2 == "SetExtraParams" and len(args2) >= 3:
                        mode, pos = to_int(args2[1]), to_int(args2[2])
                        from_def = mode in TARGET_FROM_DEFENDER
                        if (pos in POS_END and not from_def) or (pos in POS_START and from_def):
                            return True
                        break
        elif cmd.startswith("Func_MoveEmitterA2B"):
            return True
        elif cmd == "AddPokemonSprite" and args and args[0] == "BATTLER_ROLE_DEFENDER":
            return True
    return False


def user_effects(stmts):
    """The statements that put an effect on the attacker (see the module doc)."""
    why = []
    for i, (cmd, args, n) in enumerate(stmts):
        if cmd.startswith("CreateEmitter") and args:
            cb = to_int(args[-1])
            if cb in ATTACKER_CBS:
                why.append((n, f"{cmd} {', '.join(args)}"))
            elif cb in FIELD_CBS:
                why.append((n, f"{cmd} {', '.join(args)} (field)"))
            elif cb == CB_GENERIC:
                # the SetExtraParams right after it: priority, target mode, position, ...
                for cmd2, args2, n2 in stmts[i + 1:i + 3]:
                    if cmd2 == "SetExtraParams" and len(args2) >= 3:
                        mode, pos = to_int(args2[1]), to_int(args2[2])
                        from_def = mode in TARGET_FROM_DEFENDER
                        if pos in POS_FIELD:
                            why.append((n, f"{cmd} {', '.join(args)} / SetExtraParams {', '.join(args2)} (field)"))
                        elif (pos in POS_START and not from_def) or (pos in POS_END and from_def):
                            why.append((n, f"{cmd} {', '.join(args)} / SetExtraParams {', '.join(args2)}"))
                        break
        elif cmd.startswith("Func_MoveEmitterA2B"):
            why.append((n, f"{cmd} {', '.join(args)}"))
        elif cmd == "AddPokemonSprite" and args and args[0] == "BATTLER_ROLE_ATTACKER":
            why.append((n, f"{cmd} {', '.join(args)}"))
    return why


def move_names():
    names = []
    for line in (ROOT / "generated" / "moves.txt").read_text().splitlines():
        line = line.strip()
        if line.startswith("MOVE_") and line != "MAX_MOVES":
            names.append(line)
    return names


def analyse():
    result = {}
    for name in move_names():
        path = MOVES / name[len("MOVE_"):].lower() / "anim.s"
        if not path.exists():
            continue
        blocks, order = parse(path)
        stmts = walk(blocks, order)
        result[name] = (user_effects(stmts), defender_effects(stmts))
    return result


def render(result):
    flagged = [n for n, (why, onDef) in result.items() if why]
    only = [n for n, (why, onDef) in result.items() if why and not onDef and not any(w.endswith("(field)") for _, w in why)]
    lines = [
        "// Generated by tools/battle_stage/gen5_move_cam.py from res/moves/*/anim.s; do not edit.",
        "// Moves whose player-side strike puts an effect on the attacker or the field (an emitter on",
        "// the attacker, moving from it or on the field, or a copy of the attacker): the Gen 5 move",
        "// camera keeps the resting view for them.",
        "#ifndef POKEPLATINUM_BATTLE_GEN5_MOVE_CAM_TABLE_H",
        "#define POKEPLATINUM_BATTLE_GEN5_MOVE_CAM_TABLE_H",
        "",
        "static const u16 sGen5MovesWithUserEffects[] = {",
    ]
    lines += [f"    {n}," for n in flagged]
    lines += ["};", "",
              "// Of those, the moves whose effects are all on the attacker (none on the field or the defender,",
              "// none travelling to it, no copy of it).",
              "static const u16 sGen5MovesWithUserOnlyEffects[] = {"]
    lines += [f"    {n}," for n in only]
    lines += ["};", "", "#endif // POKEPLATINUM_BATTLE_GEN5_MOVE_CAM_TABLE_H", ""]
    return "\n".join(lines)


def main(argv):
    result = analyse()
    if "--why" in argv:
        name = argv[argv.index("--why") + 1].upper()
        name = name if name.startswith("MOVE_") else "MOVE_" + name
        why, on_def = result.get(name, ([], False))
        for n, s in why:
            print(f"{n}: {s}")
        print(f"defender effects: {on_def}")
        return 0
    text = render(result)
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run python3 tools/battle_stage/gen5_move_cam.py")
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}: {sum(1 for w, d in result.values() if w)} of {len(result)} moves")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
