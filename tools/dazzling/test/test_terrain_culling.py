#!/usr/bin/env python3
"""Terrain culling must not change a pixel, and must save real CPU time.

Each run captures the same six maps, with a short walk in each, under one
clock and one culling setting. Comparing two output directories then
requires exact pictures, which covers geometry and shadows together; the
debug views separate them when a difference needs explaining. A perf run
alternates culling inside one session instead, so machine load lands on
both sides.

    test_terrain_culling.py --build build_linux_release --out DIR --rtc ... --cull 1
    test_terrain_culling.py --compare DIR_A DIR_B
    test_terrain_culling.py --build build_linux_release --perf
    test_terrain_culling.py --build build_linux_release --fallbacks --out DIR
"""
import argparse
import glob
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from repro_lib import ReproSession  # noqa: E402

MAPS = [
    ("MAP_HEADER_JUBILIFE_CITY", 160, 765),
    ("MAP_HEADER_ROUTE_202", 166, 822),
    ("MAP_HEADER_CANALAVE_CITY", 58, 723),
    ("MAP_HEADER_SOLACEON_TOWN", 592, 655),
    ("MAP_HEADER_ROUTE_218", 75, 750),
]


def session(args, extra=None):
    env = {"SIM_HEADLESS_INTERACTIVE_FX": "1", "SIM_FX_REMASTER": "1",
           "SIM_FX_FOLLOWER": "1", "SIM_WATCHDOG_SEC": "0", "LP_NUM_THREADS": "2"}
    if args.cull is not None:
        env["SIM_FIELD_TERRAIN_CULL"] = str(args.cull)
    for key in ("SIM_FX_REMASTER", "SIM_FX_GEN5_CAMERA"):
        if key in os.environ:
            env[key] = os.environ[key]
    env.update(extra or {})
    return ReproSession(build_dir=args.build, layout=args.layout, renderer=args.renderer, cine=False,
                        resolution_scale=1, rtc=args.rtc, extra_env=env, out_dir=args.out)


def capture(args):
    stats = {}
    with session(args, {"SIM_FX_REMASTER_DEBUG": args.debug, "SIM_FIELD_TERRAIN_CULL_DEBUG_TEST": "1"} if args.debug else None) as s:
        s.boot_to_field()
        s.step(120)
        stats["forest"] = s.cmd({"cmd": "terrain_cull_state"})
        s.screenshot("forest")
        for name, x, z in MAPS:
            short = name[11:].lower()
            s.warp(name, x, z, "DIR_SOUTH", settle_frames=300)
            s.step(120)
            stats[short] = s.cmd({"cmd": "terrain_cull_state"})
            s.screenshot(short)
            for k in range(6):
                s.press(["LEFT" if k % 2 else "DOWN"], frames=16)
                s.step(8)
                s.screenshot(f"{short}_w{k}")
            stats[short + "_walk"] = s.cmd({"cmd": "terrain_cull_state"})
    print(json.dumps(stats, indent=1))
    if args.out:
        json.dump(stats, open(os.path.join(args.out, "stats.json"), "w"), indent=1)


def load_bmp(path):
    b = open(path, "rb").read()
    off = struct.unpack("<I", b[10:14])[0]
    w, h = struct.unpack("<ii", b[18:26])
    return (w, abs(h), struct.unpack("<H", b[28:30])[0]), b[off:]


def compare(a, b):
    bad = 0
    paths = sorted(glob.glob(os.path.join(a, "*.bmp")))
    for path in paths:
        name = os.path.basename(path)
        other = os.path.join(b, name)
        if not os.path.exists(other):
            print(name, "missing"); bad += 1; continue
        (shape, x), (shape2, y) = load_bmp(path), load_bmp(other)
        if shape != shape2:
            print(name, "shape", shape, shape2); bad += 1; continue
        if x == y:
            print(name, "IDENTICAL"); continue
        bp = shape[2] // 8
        diff = worst = 0
        for i in range(0, shape[0] * shape[1] * bp, bp):
            if x[i:i + 3] != y[i:i + 3]:
                diff += 1
                worst = max(worst, max(abs(x[i + k] - y[i + k]) for k in range(3)))
        print(name, f"diff {diff} pixels, max {worst}")
        bad += diff > 0
    print(f"{len(paths) - bad}/{len(paths)} identical")
    return 1 if bad else 0


def perf(args):
    with session(args) as s:
        s.boot_to_field()
        places = [("forest", None)] + [(m[11:].lower(), (m, x, z)) for m, x, z in MAPS]
        for name, place in places:
            if place:
                s.warp(place[0], place[1], place[2], "DIR_SOUTH", settle_frames=300)
            s.step(60)
            totals = {True: 0.0, False: 0.0}
            counts = {}
            for _ in range(4):
                for enabled in (False, True):
                    s.cmd({"cmd": "set_terrain_culling", "enabled": enabled})
                    s.step(5)
                    s.cmd({"cmd": "perf", "reset": True})
                    pid = s.proc.pid
                    def cpu():
                        return int(open(f"/proc/{pid}/task/{pid}/schedstat").read().split()[0]) / 1e6
                    start = cpu()
                    s.step(120)
                    totals[enabled] += cpu() - start
                    p = s.cmd({"cmd": "perf"})["perf"]["g3"]["total"]
                    counts[enabled] = {k: round(v / 120) for k, v in p.items()}
                    counts[str(enabled) + "_cull"] = s.cmd({"cmd": "terrain_cull_state"})
            off, on = totals[False] / 480, totals[True] / 480
            print(f"{name}: main thread {off:.2f} -> {on:.2f} ms/frame "
                  f"({off - on:.2f} saved); off={counts[False]} on={counts[True]} {counts['True_cull']}", flush=True)


def fallbacks(args):
    """Scenic, cinematic, stock-layout and interior cameras draw everything."""
    with session(args) as s:
        s.boot_to_field()
        s.warp("MAP_HEADER_JUBILIFE_CITY", 173, 765, "DIR_NORTH", settle_frames=300)
        s.step(120)
        print("scenic jubilife", s.cmd({"cmd": "terrain_cull_state"}), s.state().get("player"))
        if args.out: s.screenshot("scenic_jubilife")
        for _ in range(20):
            s.walk("UP", tiles=1, hold_frames=16, settle_frames=4)
        print("scenic blend walk", s.cmd({"cmd": "terrain_cull_state"}), s.state().get("player"))
        if args.out: s.screenshot("scenic_blend")
        s.warp("MAP_HEADER_VERITY_BLUFFS", 100, 640, "DIR_SOUTH", settle_frames=300)
        s.step(120)
        print("verity bluffs", s.cmd({"cmd": "terrain_cull_state"}), s.state().get("player"))
        if args.out: s.screenshot("verity_bluffs")
        s.warp("MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F", 15, 12, "DIR_SOUTH", settle_frames=300)
        s.step(60)
        print("interior", s.cmd({"cmd": "terrain_cull_state"}), s.state().get("map"))
        if args.out: s.screenshot("interior")
        # The same core slots take a different interior at cell 0, then an
        # outdoor ring again. A cached box from the earlier model would
        # show up as the wrong fallback count here.
        for name, x, z in (("MAP_HEADER_OREBURGH_CITY_GYM", 15, 12),
                           ("MAP_HEADER_CANALAVE_CITY_GYM", 15, 12),
                           ("MAP_HEADER_ROUTE_218", 75, 750),
                           ("MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F", 15, 12)):
            s.warp(name, x, z, "DIR_SOUTH", settle_frames=300)
            s.step(60)
            print("slot reuse", name, s.cmd({"cmd": "terrain_cull_state"}), s.state().get("map"), flush=True)
        s.warp("MAP_HEADER_ROUTE_218", 75, 750, "DIR_SOUTH", settle_frames=300)
        s.step(60)
        print("base camera", s.cmd({"cmd": "terrain_cull_state"}), flush=True)
        s.cmd({"cmd": "swap_active_camera", "swapped": True})
        s.step(30)
        print("swapped active camera", s.cmd({"cmd": "terrain_cull_state"}), flush=True)
        s.cmd({"cmd": "swap_active_camera", "swapped": False})
        s.step(60)
        print("camera returned", s.cmd({"cmd": "terrain_cull_state"}), flush=True)
        s.cmd({"cmd": "set_shadow_sun", "y_milli": 100})
        s.step(30)
        print("low sun", s.cmd({"cmd": "terrain_cull_state"}), flush=True)
        s.cmd({"cmd": "set_shadow_sun", "y_milli": -1})
        s.step(60)
        print("sun restored", s.cmd({"cmd": "terrain_cull_state"}), flush=True)


def distortion(args):
    with session(args) as s:
        s.boot_to_field()
        s.warp("MAP_HEADER_DISTORTION_WORLD_1F", 20, 20, "DIR_SOUTH", settle_frames=600)
        s.step(120)
        print("distortion", s.cmd({"cmd": "terrain_cull_state"}), s.state().get("map"))
        if args.out: s.screenshot("distortion")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build")
    ap.add_argument("--out")
    ap.add_argument("--rtc", default="2026-01-02T12:00:00")
    ap.add_argument("--cull", type=int)
    ap.add_argument("--debug")
    ap.add_argument("--layout", default="wide")
    ap.add_argument("--renderer", default="gpu")
    ap.add_argument("--compare", nargs=2)
    ap.add_argument("--perf", action="store_true")
    ap.add_argument("--fallbacks", action="store_true")
    ap.add_argument("--distortion", action="store_true")
    args = ap.parse_args()
    if args.compare:
        return compare(*args.compare)
    if args.perf:
        perf(args)
    elif args.distortion:
        distortion(args)
    elif args.fallbacks:
        fallbacks(args)
    else:
        capture(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
