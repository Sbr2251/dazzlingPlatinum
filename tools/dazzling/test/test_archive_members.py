#!/usr/bin/env python3
"""Every member validator over every shipped file it can see.

Usage: python3 tools/dazzling/test/test_archive_members.py [--build DIR] [--cc CC]

Fabricated headers agree with whatever the check already believes, which is
how a byte-order mistake can blank every Poketch icon. This test therefore
runs the production validators over all message banks, all map scripts the
reload can name, all Pokemon icons at both read sizes, all item records and
all learnsets, and it asserts that every shipped one passes.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", default=os.path.join(ROOT, "build_linux_dev"))
    ap.add_argument("--cc", default=os.environ.get("CC", "cc"))
    args = ap.parse_args()
    build = os.path.abspath(args.build)
    ids = dict(re.findall(r"#define (\w+) (\d+)",
                          open(os.path.join(build, "res/field/maps/scr_seq.naix")).read()))
    headers = open(os.path.join(build, "res/field/maps/headers.h")).read()
    scripts = sorted({int(ids[n]) for n in re.findall(r"scriptsArchiveID = (\w+)", headers)})
    # The icon members are the NCGRs in the generated index. The shared
    # palettes, cells and animations before them aren't icons, and a new
    # species moves the end of the range rather than breaking this test.
    # Contiguity alone wouldn't notice a name that stopped fitting the
    # pattern at either edge, because the rest would still join up, so the
    # index has to account for every member through its generated count,
    # and the numbers in the icon names have to run without gaps.
    defines = dict(re.findall(r"#define (\w+) (\d+)",
                              open(os.path.join(build, "res/pokemon/pl_poke_icon.naix")).read()))
    counts = [int(v) for n, v in defines.items() if n.endswith("_COUNT")]
    members = {n: int(v) for n, v in defines.items() if not n.endswith("_COUNT")}
    numbered = {int(m.group(1)): members[n] for n in members
                if (m := re.fullmatch(r"icon_(\d+)_NCGR", n))}
    icons = sorted(numbered.values())
    if (len(counts) != 1 or not icons
            or sorted(members.values()) != list(range(counts[0]))
            or sorted(numbered) != list(range(len(numbered)))
            or [numbered[n] for n in sorted(numbered)] != list(range(icons[0], counts[0]))):
        print(f"icon index doesn't cover the archive: count {counts}, {len(members)} named members, "
              f"icons {icons[:3]}..{icons[-3:] if icons else []}, "
              f"icon numbers {sorted(numbered)[:3]}..{sorted(numbered)[-3:] if numbered else []}")
        return 1
    lines = [
        f"message {build}/msgdata/pl_msg.narc 0 -1",
        f"icon {build}/poketool/icongra/pl_poke_icon.narc {icons[0]} {icons[-1]}",
        f"item {build}/itemtool/itemdata/pl_item_data.narc 0 -1",
        f"learnset {build}/poketool/personal/wotbl2.narc 0 -1",
    ] + [f"script {build}/fielddata/script/scr_seq.narc {m} {m}" for m in scripts]
    print(f"shipped members: all banks, {len(scripts)} map scripts, {len(icons)} icons x2, all items and learnsets")
    with tempfile.TemporaryDirectory(prefix="archive-members-") as work:
        manifest = os.path.join(work, "manifest.txt")
        open(manifest, "w").write("\n".join(lines) + "\n")
        binary = os.path.join(work, "test_archive_members")
        cmd = [args.cc, "-O2", "-g", "-Wall", "-Wextra", "-Wno-unused-parameter",
               "-I", os.path.join(ROOT, "include"),
               os.path.join(ROOT, "tools/dazzling/test/test_archive_members.c"),
               os.path.join(ROOT, "src/port/narc_resident.c"),
               os.path.join(ROOT, "src/port/archive_members.c"),
               os.path.join(ROOT, "src/learnset_format.c"),
               "-o", binary, "-pthread"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            print(r.stdout + r.stderr)
            return 1
        moves = [x for x in open(os.path.join(ROOT, "generated/moves.txt")).read().splitlines() if x.strip()]
        r = subprocess.run([binary, manifest, str(moves.index("MAX_MOVES"))], capture_output=True, text=True)
        print(r.stdout, end="")
        print(r.stderr, end="", file=sys.stderr)
        return r.returncode


if __name__ == "__main__":
    sys.exit(main())
