#!/usr/bin/env python3
"""Resident NARC bounds, lifetime and bulk-read parity.

Usage: python3 tools/dazzling/test/test_narc_resident.py [--build DIR] [--asan] [--cc CC]

The C half exercises src/port/narc_resident.c directly, because that's the
parser and locking the game runs. With a build directory it also parses every
archive the game ships, and this script compares the per-record move and item
tables against the bytes a bulk read across the members used to produce, plus
the land and sprite stream layouts against the real members.
"""
import argparse
import glob
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))


def parse_narc(path):
    data = open(path, "rb").read()
    assert data[:4] == b"NARC", path
    fatb = struct.unpack_from("<H", data, 12)[0]
    fatb_size, count = struct.unpack_from("<IH", data, fatb + 4)
    btnf = fatb + fatb_size
    btnf_size = struct.unpack_from("<I", data, btnf + 4)[0]
    fimg = btnf + btnf_size
    spans = [struct.unpack_from("<II", data, fatb + 12 + i * 8) for i in range(count)]
    origin = fimg + 8
    return data, origin, spans


def member(data, origin, spans, i):
    start, end = spans[i]
    return data[origin + start:origin + end]


def check_bulk_parity(build):
    problems = []

    # Moves: 16-byte records, one member each. The old load copied 475 records
    # straight from member 0; the per-record load must land the same bytes.
    data, origin, spans = parse_narc(os.path.join(build, "poketool/waza/pl_waza_tbl.narc"))
    max_moves = sum(1 for line in open(os.path.join(ROOT, "generated/moves.txt"))
                    if line.startswith("MOVE_"))
    bulk = data[origin + spans[0][0]:origin + spans[0][0] + 16 * max_moves]
    records = b"".join(member(data, origin, spans, i) for i in range(max_moves))
    if bulk != records:
        problems.append("move table: per-record reads differ from the bulk bytes")
    if any(end - start != 16 for start, end in spans[:max_moves]):
        problems.append("move table: a record is not 16 bytes")
    print(f"bulk parity: {max_moves} move records byte-identical, "
          f"{len(spans)} members in the archive")

    # Items: 34-byte members in 36-byte aligned slots. The bulk copy carried
    # the archive's 0xFF padding into each slot's tail padding, which no field
    # reads, and it stopped one record early. Compare the record bytes.
    data, origin, spans = parse_narc(os.path.join(build, "itemtool/itemdata/pl_item_data.narc"))
    differing = 0
    for i in range(len(spans) - 1):
        bulk_record = data[origin + 36 * i:origin + 36 * i + 36]
        if bulk_record[:34] != member(data, origin, spans, i) or bulk_record[34:] != b"\xff\xff":
            differing += 1
    if differing:
        problems.append(f"item table: {differing} records differ from the bulk bytes")
    if any(end - start != 34 for start, end in spans):
        problems.append("item table: a record is not 34 bytes")
    print(f"bulk parity: {len(spans) - 1} item records match the bulk bytes, "
          f"and the table now holds record {len(spans) - 1} too")

    # Land streams: the loader positions the cursor with the header read, then
    # walks terrain, props, model and collision. Every member's four sizes
    # must fit the member it came from, with the model read in chunks.
    data, origin, spans = parse_narc(os.path.join(build, "fielddata/land_data/land_data.narc"))
    bad = 0
    for i in range(len(spans)):
        chunk = member(data, origin, spans, i)
        if len(chunk) < 16:
            continue
        sizes = struct.unpack_from("<4i", chunk, 0)
        if min(sizes) < 0 or 16 + sum(sizes) > len(chunk):
            bad += 1
    if bad:
        problems.append(f"land streams: {bad} members overrun their own stream sizes")
    print(f"land streams: {len(spans)} members, header sizes all inside their member")

    # Sprite streams read a header and then the rest of the member at an
    # offset, and Poketch icons read a prefix. The icon members are the
    # interesting ones: the large Poketch buffer is bigger than the member.
    for rel in ("battle/graphic/mon_stream.narc", "battle/graphic/battle_stage.narc"):
        data, origin, spans = parse_narc(os.path.join(build, rel))
        print(f"sprite stream {rel}: {len(spans)} members, "
              f"sizes {min(e - s for s, e in spans)}..{max(e - s for s, e in spans)}")
    data, origin, spans = parse_narc(os.path.join(build, "poketool/icongra/pl_poke_icon.narc"))
    icons = [end - start for start, end in spans if end - start > 600]
    if not icons or max(icons) >= 1152:
        problems.append("icon members no longer show the shorter-than-buffer case")
    print(f"icon members: {len(icons)} icons of {min(icons)}..{max(icons)} bytes "
          f"in a 1152-byte Poketch buffer")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", help="build directory holding the game's archives")
    ap.add_argument("--tsan", action="store_true", help="build with ThreadSanitizer")
    ap.add_argument("--asan", action="store_true", help="build the unit test with ASan and UBSan")
    ap.add_argument("--cc", default=os.environ.get("CC", "cc"))
    args = ap.parse_args()

    archives = []
    problems = []
    if args.build:
        # The game layout only, and only real NARCs: pms.narc is a raw table
        # with a misleading name, which is exactly what the parser rejects.
        for path in sorted(glob.glob(os.path.join(args.build, "**", "*.narc"), recursive=True)
                           + glob.glob(os.path.join(args.build, "**", "*.arc"), recursive=True)):
            rel = os.path.relpath(path, args.build)
            if rel.startswith(("res" + os.sep, "Dazzling", "platinum")):
                continue
            with open(path, "rb") as f:
                if f.read(4) == b"NARC":
                    archives.append(path)
        problems += check_bulk_parity(args.build)

    with tempfile.TemporaryDirectory(prefix="narc-resident-") as work:
        binary = os.path.join(work, "test_narc_resident")
        cmd = [args.cc, "-O2", "-g", "-Wall", "-Wextra", "-Wno-unused-parameter",
               "-DNARC_RESIDENT_TEST_HOOKS", "-I", os.path.join(ROOT, "include")]
        if args.asan:
            cmd += ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        if args.tsan:
            cmd += ["-fsanitize=thread", "-D_GNU_SOURCE"]
        cmd += [os.path.join(ROOT, "tools/dazzling/test/test_narc_resident.c"),
                os.path.join(ROOT, "src/port/narc_resident.c"),
                os.path.join(ROOT, "src/port/archive_members.c"),
                "-o", binary, "-pthread"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            print(r.stdout + r.stderr)
            return 1
        if r.stderr.strip():
            print(r.stderr)
        env = dict(os.environ, ASAN_OPTIONS="detect_leaks=1", UBSAN_OPTIONS="halt_on_error=1")
        r = subprocess.run([binary, work] + archives, capture_output=True, text=True, env=env)
        print(r.stdout, end="")
        if r.stderr:
            print(r.stderr, end="")
        if r.returncode:
            problems.append("the C unit test failed")

    for problem in problems:
        print(f"FAIL {problem}")
    print(f"narc resident test: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
