#!/usr/bin/env python3
"""Generated sound and punch traits against the lists they replaced.

Usage: python3 tools/dazzling/test/test_move_traits.py [--build DIR] [--old-archive pl_waza_tbl.narc]

The old classifications live here as the record, and the test compares every
move id rather than counting totals: a move that gained or lost a trait gets
named. It also checks the packed archive hasn't moved a byte, both load paths
agree, the trainer AI keeps its Hyper Voice exception, Heal Bell and Perish
Song stay out of the trait, and the generator itself handles synthetic
records, defaults and bad trait names.
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
from test_narc_resident import member, parse_narc  # noqa: E402

# sSoundMoves and sPunchingMoves as battle_lib.c carried them.
OLD_SOUND = """MOVE_GROWL MOVE_ROAR MOVE_SING MOVE_SUPERSONIC MOVE_SCREECH MOVE_SNORE
MOVE_UPROAR MOVE_METAL_SOUND MOVE_GRASS_WHISTLE MOVE_HYPER_VOICE MOVE_BUG_BUZZ
MOVE_CHATTER""".split()
OLD_PUNCH = """MOVE_ICE_PUNCH MOVE_FIRE_PUNCH MOVE_THUNDER_PUNCH MOVE_MACH_PUNCH
MOVE_FOCUS_PUNCH MOVE_DIZZY_PUNCH MOVE_DYNAMIC_PUNCH MOVE_HAMMER_ARM MOVE_MEGA_PUNCH
MOVE_COMET_PUNCH MOVE_METEOR_MASH MOVE_SHADOW_PUNCH MOVE_DRAIN_PUNCH MOVE_BULLET_PUNCH
MOVE_SKY_UPPERCUT""".split()

problems = []


def check(cond, message):
    if not cond:
        problems.append(message)
        print(f"FAIL {message}")
    return cond


def check_classifications(build, old_archive):
    moves = [line.strip() for line in open(os.path.join(ROOT, "generated/moves.txt")) if line.strip()]
    max_moves = moves.index("MAX_MOVES")
    table = open(os.path.join(build, "res/moves/move_trait_table.h")).read()
    rows = dict(re.findall(r"\[(MOVE_\w+)\] = ([^,]+),", table))
    check(len(rows) == max_moves, f"the trait table holds {len(rows)} rows for {max_moves} moves")
    differences = []
    for i in range(max_moves):
        name = moves[i]
        want = (["MOVE_TRAIT_SOUND"] if name in OLD_SOUND else []) \
            + (["MOVE_TRAIT_PUNCH"] if name in OLD_PUNCH else [])
        got = [] if rows.get(name, "0") == "0" else [x.strip() for x in rows[name].split("|")]
        # The JSON is the source, so it has to agree with both.
        data = json.load(open(os.path.join(ROOT, "res/moves", name[5:].lower(), "data.json")))
        if got != want or data.get("traits", []) != want:
            differences.append((name, want, got, data.get("traits", [])))
    check(not differences, f"traits differ from the old lists: {differences}")
    sound = [m for m, v in rows.items() if "SOUND" in v]
    punch = [m for m, v in rows.items() if "PUNCH" in v]
    print(f"traits: {max_moves} moves compared one by one, {len(sound)} sound and {len(punch)} punch, "
          f"no differences" if not differences else "see failures")
    check(len(sound) == 12 and len(punch) == 15, "the classification counts moved")

    # The AI list is the battle list minus Hyper Voice, on purpose.
    ai = open(os.path.join(ROOT, "src/battle/trainer_ai/script.s")).read()
    block = ai[ai.index("Basic_CheckSoundproof:"):ai.index("Basic_ScoreMoveEffect:")]
    ai_moves = re.findall(r"IfMoveEqualTo (MOVE_\w+), ScoreMinus10", block)
    check(sorted(ai_moves) == sorted(m for m in OLD_SOUND if m != "MOVE_HYPER_VOICE"),
          f"the AI Soundproof list changed: {ai_moves}")
    check("MOVE_ABILITY_MOLD_BREAKER" not in block and "ABILITY_MOLD_BREAKER" in block,
          "the AI lost its Mold Breaker gate")
    print(f"AI Soundproof list: {len(ai_moves)} moves, Hyper Voice still the one exception")
    for special in ("MOVE_HEAL_BELL", "MOVE_PERISH_SONG", "MOVE_DISARMING_VOICE"):
        check(rows[special] == "0", f"{special} picked up a trait it didn't have")

    # The packed archive: same bytes, same flags, and the per-record load
    # lands exactly what a bulk copy across the members used to.
    path = os.path.join(build, "poketool/waza/pl_waza_tbl.narc")
    data, origin, spans = parse_narc(path)
    records = [member(data, origin, spans, i) for i in range(max_moves)]
    bulk = data[origin:origin + 16 * max_moves]
    check(b"".join(records) == bulk, "the single and bulk move reads disagree")
    check(all(len(r) == 16 for r in records), "a move record changed size")
    flags = [r[11] for r in records]
    print(f"packed table: {len(spans)} members of 16 bytes, flags {min(flags)}..{max(flags)}, "
          f"single and bulk reads identical")
    if old_archive:
        before = open(old_archive, "rb").read()
        after = open(path, "rb").read()
        check(before == after, "pl_waza_tbl.narc isn't byte-identical to the old archive")
        print(f"packed archive: {len(after)} bytes, byte-identical to the baseline")


def check_generator(build):
    """Synthetic records through the real moveproc: defaults, both traits, errors."""
    moveproc = os.path.join(build, "tools/dataproc/moveproc")
    if not os.path.exists(moveproc):
        check(False, f"moveproc isn't built at {moveproc}")
        return
    tackle = json.load(open(os.path.join(ROOT, "res/moves/tackle/data.json")))
    with tempfile.TemporaryDirectory(prefix="move-traits-") as work:
        cases = [
            ("MOVE_NONE", None), ("MOVE_PLAIN", None),
            ("MOVE_LOUD", ["MOVE_TRAIT_SOUND"]),
            ("MOVE_BOTH", ["MOVE_TRAIT_SOUND", "MOVE_TRAIT_PUNCH"]),
            ("MOVE_EMPTY", []),
        ]
        for name, traits in cases:
            d = os.path.join(work, name[5:].lower())
            os.makedirs(d)
            data = dict(tackle)
            data.pop("traits", None)
            if traits is not None:
                data["traits"] = traits
            json.dump(data, open(os.path.join(d, "data.json"), "w"))
        enum = os.path.join(work, "moves.h")
        with open(enum, "w") as f:
            f.write("enum Move {\n" + "".join(f"    {n},\n" for n, _t in cases) + "    MAX_MOVES,\n};\n")
        out = os.path.join(work, "out")
        os.makedirs(out)
        r = subprocess.run([moveproc, "-o", out, enum, work], cwd=build,
                           capture_output=True, text=True)
        check(r.returncode == 0, f"moveproc refused synthetic records:\n{r.stdout}{r.stderr}")
        if r.returncode == 0:
            table = open(os.path.join(out, "move_trait_table.h")).read()
            rows = dict(re.findall(r"\[(MOVE_\w+)\] = ([^,]+),", table))
            check(rows == {"MOVE_NONE": "0", "MOVE_PLAIN": "0", "MOVE_LOUD": "MOVE_TRAIT_SOUND",
                           "MOVE_BOTH": "MOVE_TRAIT_SOUND | MOVE_TRAIT_PUNCH", "MOVE_EMPTY": "0"},
                  f"synthetic trait rows came out as {rows}")
            data, origin, spans = parse_narc(os.path.join(out, "move_data.narc"))
            flags = [member(data, origin, spans, i)[11] for i in range(len(cases))]
            check(len(set(flags)) == 1, f"traits leaked into the packed flags: {flags}")
            print(f"generator: {rows}, packed flags untouched")

        for what, traits in (("an unknown trait", ["MOVE_TRAIT_BITE"]),
                             ("a repeated trait", ["MOVE_TRAIT_SOUND", "MOVE_TRAIT_SOUND"]),
                             ("a flag passed as a trait", ["MOVE_FLAG_MAKES_CONTACT"])):
            data = dict(tackle, traits=traits)
            json.dump(data, open(os.path.join(work, "loud/data.json"), "w"))
            r = subprocess.run([moveproc, "-o", out, enum, work], cwd=build,
                               capture_output=True, text=True)
            check(r.returncode != 0, f"moveproc accepted {what}")
        print("generator: unknown, repeated and flag-as-trait records all fail the build")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", default=os.path.join(ROOT, "build_linux_dev"))
    ap.add_argument("--old-archive")
    args = ap.parse_args(); args.build = os.path.abspath(args.build)
    check_classifications(args.build, args.old_archive)
    check_generator(args.build)
    print(f"move traits test: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
