#!/usr/bin/env python3
"""The tile run --map lands on, over indoor and outdoor maps.

Usage: python3 tools/dazzling/test/test_live_warp_tiles.py [--game build_linux_dev/main]

Events only get a starting tile close: south of a warp is a doorstep from
outside and outside the room from indoors. The game settles it after the
arrival with the same ring search a reload uses, and this test checks the
result against the built collision data rather than trusting the game's
word for it. The maps come from the data -- every Nth indoor and outdoor
map that has a tile to aim at -- and a map whose arrival script won't let
go gets skipped instead of ending the run.
"""
import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import live  # noqa: E402
import test_live_reload as T  # noqa: E402


def sample_maps(count=7):
    names = []
    for line in open(os.path.join(ROOT, "generated/map_headers.txt"), encoding="utf-8"):
        name = line.strip()
        if name.startswith("MAP_HEADER_") and "COUNT" not in name and "=" not in name:
            names.append(name)
    groups = {"indoor": [], "outdoor": []}
    for name in names:
        directory = name[len("MAP_HEADER_"):].lower()
        header = os.path.join(ROOT, "res/field/maps", directory, "header.json")
        if not live.map_tile(name) or not os.path.exists(header):
            continue
        kind = json.load(open(header, encoding="utf-8")).get("mapType", "")
        groups["indoor" if "INDOORS" in kind else "outdoor"].append(name)
    picked = []
    for label, group in groups.items():
        step = max(1, len(group) // count)
        picked += [(label, name) for name in group[::step][:count]]
    return picked


def standable(game, status, x, z):
    """Collision from the built archives, independent of the game."""
    build = os.path.dirname(os.path.abspath(game))
    def members(rel):
        data, origin, spans = T.parse_narc_bytes(open(os.path.join(build, rel), "rb").read())
        return [T.member(data, origin, spans, i) for i in range(len(spans))]
    matrix = T.parse_matrix(members(T.MATRIX)[status["ids"]["matrix"]])
    if x < 0 or z < 0 or x >= matrix["width"] * 32 or z >= matrix["height"] * 32:
        return False
    cell = (z // 32) * matrix["width"] + x // 32
    land_id = matrix["lands"][cell]
    if land_id == 0xFFFF:
        return False
    land = members(T.LAND)[land_id]
    value, = struct.unpack_from("<H", land, 16 + ((z % 32) * 32 + x % 32) * 2)
    return not value & 0x8000


def boot(game, work, map_name, x, z):
    run = T.make_run_dir(os.path.abspath(game), work, "run")
    save = os.path.join(work, "s.bin")
    shutil.copy(os.path.join(HERE, "fixtures/fixture_field.sav"), save)
    env = dict(os.environ, SIM_LIVE_RELOAD="1", SIM_SAVE_PATH=save,
               SIM_DEBUG_FAST="1", SIM_BOOT_DIRECT_SAVE="1",
               SIM_DEBUG_KEYS="400:A,700:A,1000:A,1300:A,2500:A,3500:A,4500:A",
               SIM_LIVE_WARP="%s:%d,%d" % (map_name, x, z))
    env.pop("SIM_CONTROL", None)
    env.setdefault("SIM_RENDERER", "gl")
    log = open(os.path.join(work, "log"), "w")
    proc = subprocess.Popen([os.path.join(run, "main")], cwd=run, env=env,
                            stdout=log, stderr=log)
    try:
        end = time.time() + 45
        while time.time() < end:
            try:
                s = json.load(open(os.path.join(run, ".live_reload_status.json")))
            except Exception:
                s = None
            # The arrival writes its status once the player is free, with
            # the tile they ended on. Polling may overwrite it afterwards,
            # but the map and player stay in every later status.
            if s and s.get("map") == map_name and s.get("ids", {}).get("player") \
                    and not s.get("busy"):
                time.sleep(1.5)  # let any arrival script have its say
                try:
                    s = json.load(open(os.path.join(run, ".live_reload_status.json")))
                except Exception:
                    pass
                if s.get("map") == map_name and not s.get("busy"):
                    lines = [l.strip() for l in open(os.path.join(work, "log"),
                             errors="replace") if l.startswith("[live]")]
                    return s, lines
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        return None, []
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except Exception:
            proc.kill()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev/main"))
    args = parser.parse_args()
    checked = skipped = moved = 0
    for label, name in sample_maps():
        x, z, why = live.map_tile(name)
        work = tempfile.mkdtemp(prefix="live-tile-")
        try:
            status, lines = boot(args.game, work, name, x, z)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if status is None:
            skipped += 1
            print("skip %s %s: the arrival never let go" % (label, name), flush=True)
            continue
        px, pz = status["ids"]["player"]
        checked += 1
        moved += (px, pz) != (x, z)
        T.check(standable(args.game, status, px, pz),
                "%s %s: aimed at %d,%d (%s), standing at %d,%d%s"
                % (label, name, x, z, why, px, pz,
                   " -- " + lines[-1] if lines else ""))
    print("%d checked, %d moved by the search, %d skipped" % (checked, moved, skipped))
    T.check(checked >= 8, "enough maps actually got checked")
    print("%d problems" % len(T.problems))
    return 1 if T.problems else 0


if __name__ == "__main__":
    sys.exit(main())
