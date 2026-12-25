#!/usr/bin/env python3
"""live.py decisions that need no game: default tiles and watch rounds.

Usage: python3 tools/dazzling/test/test_live_py.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import live  # noqa: E402

problems = []


def check(cond, message):
    print(("ok  " if cond else "FAIL") + " " + message)
    if not cond:
        problems.append(message)


def main():
    # Default tiles come from the map's own events, never 0,0.
    tile = live.map_tile("MAP_HEADER_TWINLEAF_TOWN")
    check(tile is not None and tile[:2] != (0, 0) and tile[1] > 800,
          "Twinleaf lands on a tile it really has: %s" % (tile,))
    names = [l.strip() for l in open(os.path.join(live.ROOT, "generated/map_headers.txt"),
                                     encoding="utf-8") if l.strip().startswith("MAP_HEADER_")]
    landed = [n for n in names if live.map_tile(n)]
    print("%d of %d map names land beside an event" % (len(landed), len(names)))
    check(len(landed) > 500, "most maps need no --at")
    check(live.map_tile("MAP_HEADER_EVERYWHERE") is None,
          "a map with no events gets no invented tile")

    with tempfile.TemporaryDirectory() as root:
        directory = os.path.join(root, "res/field/maps/only_people")
        os.makedirs(directory)
        json.dump({"object_events": [{"x": 40, "z": 900}]},
                  open(os.path.join(directory, "events.json"), "w"))
        check(live.map_tile("MAP_HEADER_ONLY_PEOPLE", root=root)[:2] == (41, 900),
              "a map without warps lands beside its first person")

    # Watch rounds: C notes, and surviving a failed layout.
    saved = (live.build_data, live.code_note, live.wait_for_answer)
    try:
        live.build_data = lambda build, jobs=None: ([], 0.4, "tok")
        live.wait_for_answer = lambda build, token: {"message": "Live reload: nothing changed on disk"}
        live.code_note = lambda build: "C code changed too (main.p/src_map_header.c.o), and data can't carry that"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            note = live.watch_round("/build_linux_dev", None,
                                    [os.path.join(live.ROOT, "res/field/maps/x/header.json")])
            note = live.watch_round("/build_linux_dev", None,
                                    [os.path.join(live.ROOT, "res/field/maps/x/header.json")], note)
        text = out.getvalue()
        check(text.count("C code changed too") == 1,
              "watch explains a header.json edit once, not every round:\n%s" % text)

        def locked(build, jobs=None):
            raise PermissionError("the file is mapped by a running game")
        live.build_data = locked
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            live.watch_round("/build_linux_dev", None,
                             [os.path.join(live.ROOT, "res/field/maps/x/events.json")])
        check("still watching" in out.getvalue() and "Traceback" not in out.getvalue(),
              "a locked archive doesn't kill watch: %s" % out.getvalue().strip())

        def missing(build, jobs=None):
            raise RuntimeError("ninja isn't on PATH")
        live.build_data = missing
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            live.watch_round("/build_linux_dev", None,
                             [os.path.join(live.ROOT, "res/field/maps/x/events.json")])
        check("ninja" in out.getvalue(), "a RuntimeError is said, not raised")
    finally:
        live.build_data, live.code_note, live.wait_for_answer = saved

    # The camera tool names its encoding both ways.
    source = open(os.path.join(HERE, "..", "camera_zones_dat.py"), encoding="utf-8").read()
    check('open(table_path, encoding="utf-8")' in source
          and 'open(c_path, "w", encoding="utf-8")' in source,
          "camera_zones_dat.py reads and writes utf-8")

    print("%d problems" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
