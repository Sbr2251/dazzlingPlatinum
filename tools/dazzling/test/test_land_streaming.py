#!/usr/bin/env python3
"""Ring streaming test: empty matrix cells must not spend the load budget.

Twinleaf's 5x5 window holds four empty cells, which used to be retried
every tick and ate both ordinary load credits, so real blocks from a
boundary crossing waited for the next midline. The trace now has to show
two real blocks loading in one ordinary tick beside those empty cells.
The script also walks the crossing both ways at radii 2, 3 and 5, revisits
the map, and checks the player stays on the ground.

Usage:
    python3 tools/dazzling/test/test_land_streaming.py --build build_linux_dev [--out DIR]
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from repro_lib import ReproSession  # noqa: E402

RADII = {
    2: {},
    3: {"SIM_FX_WIDE": "1"},
    5: {"SIM_FX_GEN5_CAMERA": "1"},
}
REFRESH = re.compile(r"\[fx-wide\] refresh centre=(\d+) budget=(\d+) empty=(\d+) "
                     r"loaded=(\d+) occupied=(\d+) indexes=([\d,]*)")


def check(cond, message):
    print(("ok   " if cond else "FAIL ") + message)
    if not cond:
        raise SystemExit(1)


def trace_rows(path):
    rows = []
    if os.path.exists(path):
        for centre, budget, empty, loaded, occupied, indexes in REFRESH.findall(open(path, errors="replace").read()):
            rows.append({"centre": int(centre), "budget": int(budget), "empty": int(empty),
                         "loaded": int(loaded), "occupied": int(occupied),
                         "indexes": [int(i) for i in indexes.split(",") if i]})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    for radius, extra in RADII.items():
        out = os.path.join(args.out, f"radius{radius}") if args.out else None
        env = {"SIM_FX_WIDE_DEBUG": "1", "SIM_WATCHDOG_SEC": "0", "LP_NUM_THREADS": "2"}
        env.update(extra)
        with ReproSession(build_dir=args.build, layout=None, renderer="gl", cine=False,
                          resolution_scale=1, extra_env=env, out_dir=out) as s:
            s.boot_to_field()
            st = s.warp("MAP_HEADER_TWINLEAF_TOWN", 111, 868, "DIR_NORTH", settle_frames=240)
            check(st.get("map") == "MAP_HEADER_TWINLEAF_TOWN", f"radius {radius}: Twinleaf loads")
            heights = set()
            for direction, expected in (("UP", "MAP_HEADER_ROUTE_201"),
                                        ("DOWN", "MAP_HEADER_TWINLEAF_TOWN"),
                                        ("UP", "MAP_HEADER_ROUTE_201")):
                for _ in range(10):
                    st = s.walk(direction, tiles=1, hold_frames=16, settle_frames=4)
                    heights.add(st["player"]["pos_fx"][1])
                s.step(60)
                check(s.state().get("map") == expected,
                      f"radius {radius}: crossing {direction} reaches {expected}")
            check(heights == {65536}, f"radius {radius}: collision keeps the player at ground height {heights}")
            # Leave and re-enter, so the ring rebuilds from nothing again.
            s.warp("MAP_HEADER_SANDGEM_TOWN", 175, 845, "DIR_SOUTH", settle_frames=240)
            st = s.warp("MAP_HEADER_TWINLEAF_TOWN", 111, 868, "DIR_NORTH", settle_frames=240)
            check(st.get("map") == "MAP_HEADER_TWINLEAF_TOWN", f"radius {radius}: re-entry works")
            if out:
                s.screenshot(os.path.join(out, "twinleaf"))
            stderr = s.stderr_path
            rows = trace_rows(stderr)
        ordinary = [r for r in rows if r["budget"] == 2]
        print(f"radius {radius}: {len(rows)} refresh traces, "
              f"ordinary loads {[(r['centre'], r['empty'], r['indexes']) for r in ordinary if r['loaded']][:8]}")
        if radius == 2:
            check(not rows, "radius 2 allocates no ring and never refreshes it")
        elif radius == 3:
            check(any(r["loaded"] for r in rows), "radius 3 streams real ring blocks")
            check(all(r["loaded"] <= r["budget"] for r in rows), "radius 3 keeps every budget")
        else:
            check(any(r["centre"] == 813 and r["budget"] == 2 and r["empty"] >= 2 and r["loaded"] == 2
                      for r in rows),
                  "Twinleaf loads two real blocks in one ordinary tick beside its empty cells")
            check(any(r["centre"] == 783 and r["budget"] == 2 and r["loaded"] == 2 for r in rows),
                  "incoming Route 201 blocks progress two per tick, before any midline")
            check(all(r["occupied"] <= 21 and r["loaded"] <= r["budget"] for r in rows),
                  "empty cells claim no slot and no tick exceeds its budget")
            check(sum(1 for r in rows if r["budget"] == 21 and r["centre"] == 813) >= 2,
                  "the synchronous initial and re-entry refreshes still run")
    print("land streaming: all checks passed")


if __name__ == "__main__":
    main()
