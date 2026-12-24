#!/usr/bin/env python3
"""Counted learnsets: the codec, the built archive, and every reader.

Usage: python3 tools/dazzling/test/test_learnsets.py [--build DIR] [--old wotbl.narc] [--asan]

With a build directory this compares every species and form in wotbl2.narc
against its JSON, in order. Given the old wotbl.narc as well, it proves the
format change itself moved nothing: each old member is the new one truncated
at 20 entries, and the reader rules below — default moves, the level-up
cursor, the id list daycare inherits from, and the reminder list — agree for
every species at every level except where a restored entry is the whole
point. The reader rules mirror src/pokemon.c, src/overlay005/daycare.c and
src/move_reminder_data.c exactly, breaks and continuations included.
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
from test_narc_resident import member, parse_narc  # noqa: E402

problems = []


def check(cond, message):
    if not cond:
        problems.append(message)
        print(f"FAIL {message}")
    return cond


def source_learnsets():
    moves = [line.strip() for line in open(os.path.join(ROOT, "generated/moves.txt")) if line.strip()]
    move_id = {name: i for i, name in enumerate(moves)}
    species = [line.strip() for line in open(os.path.join(ROOT, "generated/species.txt")) if line.strip()]
    dirs = [(name, name.replace("SPECIES_", "").lower()) for name in species]
    # Forms with data of their own, in the order the packer appends them.
    proc = open(os.path.join(ROOT, "tools/dataproc/src/speciesproc.c")).read()
    table = proc[proc.index("altFormsWithData[] = {"):proc.index("};", proc.index("altFormsWithData[] = {"))]
    dirs += [(icon, d) for d, icon in re.findall(r'\{\s*"([^"]+)",\s*"([^"]+)"', table)]
    out = []
    for name, d in dirs:
        data = json.load(open(os.path.join(ROOT, "res/pokemon", d, "data.json"), encoding="utf-8"))
        out.append((name, [(level, move_id[move]) for level, move in data["learnset"]["by_level"]]))
    return out, moves


def decode_new(content):
    assert content[:4] == b"WOT2", content[:16]
    version, count = struct.unpack_from("<HH", content, 4)
    assert version == 1 and len(content) == 8 + count * 4, (version, count, len(content))
    return [struct.unpack_from("<HH", content, 8 + i * 4) for i in range(count)]


def decode_old(content):
    entries = []
    for i in range(len(content) // 2):
        word = struct.unpack_from("<H", content, i * 2)[0]
        if word == 0xFFFF:
            break
        entries.append((word >> 9, word & 0x1FF))
    return entries


# A parity model for the exhaustive old/new comparison. The compiled
# readers themselves run in test_learnsets_live.py through archive_probe;
# this model only proves the format change moved nothing else.

def default_moves(learnset, level):
    slots = []
    for learn_level, move in learnset:
        if learn_level > level:
            break  # BoxPokemon_SetDefaultMoves stops here, it doesn't skip
        if move in slots:
            continue
        if len(slots) < 4:
            slots.append(move)
        else:
            slots = slots[1:] + [move]
    return slots


def level_up_moves(learnset, level):
    """Pokemon_LevelUpMove's cursor, drained: every move offered at a level."""
    index, offered = 0, []
    while True:
        while index < len(learnset) and learnset[index][0] != level:
            index += 1
        if index >= len(learnset):
            return offered
        offered.append(learnset[index][1])
        index += 1


def reminder_moves(learnset, level, current):
    out = []
    for learn_level, move in learnset:
        if learn_level > level:
            continue  # the reminder skips, where default moves break
        if move not in current and move not in out:
            out.append(move)
    return out


def inherited(learnset, shared):
    """Daycare's shared level-up moves, over the whole id list."""
    ids = [move for _level, move in learnset]
    return [move for move in shared if move in ids]


def compare_build(build, old_path):
    source, move_names = source_learnsets()
    data, origin, spans = parse_narc(os.path.join(build, "poketool/personal/wotbl2.narc"))
    check(len(spans) == len(source), f"wotbl2 holds {len(spans)} members for {len(source)} species and forms")
    built = [decode_new(member(data, origin, spans, i)) for i in range(len(spans))]
    wrong = [source[i][0] for i in range(min(len(source), len(built))) if built[i] != source[i][1]]
    check(not wrong, f"built learnsets differ from their JSON: {wrong[:8]}")
    counts = [len(x) for x in built]
    print(f"wotbl2: {len(built)} species and forms match their JSON in order, "
          f"{sum(counts)} entries, longest {max(counts)}, empty {counts.count(0)}")

    # Entries past the old 20-entry cap, and learnsets whose levels aren't
    # in order, survive exactly as authored. Which species those are, and
    # what they learn, stays the author's business, so both groups come
    # from the JSON and only get printed by name.
    def named(entries):
        return [(level, move_names[move]) for level, move in entries]
    long_sets = {source[i][0]: named(built[i][20:]) for i in range(len(built)) if len(source[i][1]) > 20}
    check(all(built[i][20:] == source[i][1][20:] for i in range(len(built))),
          "entries past the old cap don't match their JSON")
    unordered = [source[i][0] for i in range(len(built))
                 if [level for level, _ in source[i][1]] != sorted(level for level, _ in source[i][1])]
    check(all(built[i] == source[i][1] for i in range(len(built)) if source[i][0] in unordered),
          "an out-of-order learnset was resorted")
    print(f"past the old cap: {long_sets}; out of level order: {unordered}")

    if not old_path:
        print("no old archive given, so the before/after reader proof didn't run")
        return
    data, origin, spans = parse_narc(old_path)
    old = [decode_old(member(data, origin, spans, i)) for i in range(len(spans))]
    check(all(member(data, origin, spans, i)[:4] != b"WOT2" for i in range(len(spans))),
          "a stale old archive would pass the new decoder's magic")
    check(len(old) == len(built), "the old and new archives hold different species counts")
    truncated = [source[i][0] for i in range(len(built)) if old[i] != built[i][:20]]
    check(not truncated, f"old members aren't the new ones truncated at 20: {truncated[:8]}")
    restored = {source[i][0]: named(built[i][20:]) for i in range(len(built)) if len(built[i]) > 20}
    print(f"restored entries: {restored}")

    # Every reader, every species, every level. A difference is only allowed
    # where a restored entry causes it, and each one gets named.
    allowed = set(restored)
    differences = []
    for i, (name, _json) in enumerate(source):
        for level in range(1, 101):
            pairs = (
                ("default", default_moves(old[i], level), default_moves(built[i], level)),
                ("level-up", level_up_moves(old[i], level), level_up_moves(built[i], level)),
                ("reminder", reminder_moves(old[i], level, default_moves(old[i], level)),
                 reminder_moves(built[i], level, default_moves(built[i], level))),
                ("reminder-empty", reminder_moves(old[i], level, []), reminder_moves(built[i], level, [])),
            )
            for reader, before, after in pairs:
                if before != after:
                    differences.append((name, reader, level, before, after))
        if [m for _l, m in old[i]] != [m for _l, m in built[i]]:
            differences.append((name, "id-list", 0, len(old[i]), len(built[i])))
    unexpected = [d for d in differences if d[0] not in allowed]
    check(not unexpected, f"readers changed for species with nothing restored: {unexpected[:5]}")
    by_reader = {}
    for name, reader, level, _b, _a in differences:
        by_reader.setdefault((name, reader), []).append(level)
    for (name, reader), levels in sorted(by_reader.items()):
        span = f"levels {min(levels)}..{max(levels)}" if max(levels) else "the whole list"
        print(f"  {name} {reader}: differs at {span} ({len(levels)} cases), all from {restored[name]}")
    print(f"readers: {len(source)} species x 100 levels, "
          f"{len(differences)} differences and every one belongs to a restored entry")

    # Inheritance past the old 50-slot daycare array, and a full reminder list.
    long_learnset = [(1 + i % 100, 1 + i) for i in range(254)]
    check(inherited(long_learnset, [52, 200, 254, 999]) == [52, 200, 254],
          "daycare inheritance lost a move past the old array")
    check(len(reminder_moves(long_learnset, 100, [])) == 254,
          "a full reminder list didn't keep 254 moves plus its terminator")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build")
    ap.add_argument("--old", help="the old wotbl.narc, for the before/after proof")
    ap.add_argument("--asan", action="store_true")
    ap.add_argument("--cc", default=os.environ.get("CC", "cc"))
    args = ap.parse_args()

    if args.build:
        compare_build(args.build, args.old)
    with tempfile.TemporaryDirectory(prefix="learnsets-") as work:
        binary = os.path.join(work, "test_learnset_format")
        cmd = [args.cc, "-O2", "-g", "-Wall", "-Wextra", "-I", os.path.join(ROOT, "include")]
        if args.asan:
            cmd += ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        cmd += [os.path.join(HERE, "test_learnset_format.c"),
                os.path.join(ROOT, "src/learnset_format.c"), "-o", binary]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode or r.stderr.strip():
            print(r.stdout + r.stderr)
        if r.returncode:
            return 1
        r = subprocess.run([binary], capture_output=True, text=True,
                           env=dict(os.environ, ASAN_OPTIONS="detect_leaks=1"))
        print(r.stdout, end="")
        print(r.stderr, end="")
        if r.returncode:
            problems.append("the codec unit test failed")
    print(f"learnsets test: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
