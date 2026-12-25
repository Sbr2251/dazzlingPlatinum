#!/usr/bin/env python3
"""Malformed archive members through the runtime wrappers.

Usage: python3 tools/dazzling/test/test_archive_content_errors.py [--game build_linux_release/main]

Each case gets a fresh process and a valid outer archive. The wrapper has
to stop with the real member length: an 8 MiB learnset isn't allocated or
copied first, a stale format isn't mistaken for data, and a one-byte item
record isn't zero-filled into content.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
import test_reload_scripts as live  # noqa: E402

problems = live.problems
check = live.check


def run_case(game_path, what, rel, member_id, content, probe, want):
    work = tempfile.mkdtemp(prefix="archive-error-")
    run = live.make_run_dir(game_path, work)
    original = open(os.path.join(run, rel), "rb").read()
    open(os.path.join(run, rel), "wb").write(live.rebuild_narc(original, {member_id: content}))
    game = live.Game(run)
    try:
        game.cmd({"cmd": "import_save", "path": os.path.join(HERE, "fixtures/fixture_field.sav")})
        game.cmd({"cmd": "step", "frames": 900})
        for _ in range(8):
            if game.state().get("app") == "field":
                break
            game.cmd({"cmd": "press", "keys": ["A"], "frames": 10})
            game.cmd({"cmd": "step", "frames": 290})
        try:
            game.cmd(probe)
            check(False, f"{what}: the wrapper accepted it")
        except Exception:
            pass
        game.proc.wait(timeout=20)
        err = open(os.path.join(run, "game.stderr.log")).read()
        check(want in err, f"{what}: diagnostic says {want!r} (tail: {err[-300:]!r})")
    finally:
        game.close()
        shutil.rmtree(work, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", default=os.path.join(ROOT, "build_linux_release/main"))
    args = ap.parse_args()
    big = b"WOT2" + struct.pack("<HH", 1, 1) + bytes(8388608 - 8)
    probe = {"cmd": "archive_probe", "action": "levelup", "species": 122, "level": 50, "form": 0}
    run_case(args.game, "oversized learnset", "poketool/personal/wotbl2.narc", 122, big, probe,
             "species 122 form 0, 8388608-byte member")
    stale = struct.pack("<HH", (1 << 9) | 33, 0xFFFF)
    run_case(args.game, "stale learnset", "poketool/personal/wotbl2.narc", 122, stale, probe,
             "species 122 form 0, 4-byte member")
    run_case(args.game, "short item", "itemtool/itemdata/pl_item_data.narc", 1, b"\x01",
             {"cmd": "archive_probe", "action": "item", "species": 122},
             "item record 1 holds 1 bytes, not 34")
    print(f"archive content errors: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
