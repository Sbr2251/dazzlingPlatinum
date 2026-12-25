#!/usr/bin/env python3
"""Structure gate for a route: does the land rise and fall under the player, and does the way through bend?

Reads the shipped chunks (permissions and collision plates), walks the shortest way between two world tiles and checks the
half of the gen5-route-redesign structure gate that can be measured. The other half, continuity, is judged by eye from the
blockout captures. Run it on the blockout, before any art, and again on the finished route.

  python3 tools/mapcraft/route_structure_gate.py verity_bluffs
  python3 tools/mapcraft/route_structure_gate.py --from 46,662 --to 152,658
  python3 tools/mapcraft/route_structure_gate.py verity_bluffs --data-dir /tmp/old_chunks     # compare an earlier build

Exit code 0 is a pass, 1 a fail.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
import mapdata  # noqa: E402

# Main way through, in world tiles (entrance, exit). Add a route here when you redesign it.
ROUTES = {
    "verity_bluffs": ((46, 662), (152, 658)),
    "route_202": ((184, 831), (174, 800)),
    "eterna_forest": ((28, 86), (86, 36)),
    "valley_windworks_outside": ((224, 662), (273, 616)),
}
GROUPS = {"eterna_forest": "EternaForest"}                                       # maps outside the Sinnoh overworld
SHUT = {"eterna_forest": {(41, 80), (41, 81), (74, 33), (75, 33), (77, 33)}}      # Cut trees: the way through can't use them
UNIT = mapdata.FX * mapdata.TILE
WATER = {0x10, 0x11, 0x12, 0x13, 0x15, 0x19, 0x1D, 0x22, 0x2A}
HOPS = {0x38: (1, 0), 0x39: (-1, 0), 0x3A: (0, -1), 0x3B: (0, 1)}
MAX_STEP = 1.25          # the engine refuses to walk across a bigger break in the ground

LONG = 80                # steps: a route this long has room for a real climb
MIN_RANGE = (1.0, 2.0)   # tiles between the lowest and highest ground on the main way (short route, long route)
STEPS_PER_CHANGE = 30    # at least one climb or descent of a full tile for this many steps, and never fewer than two
MAX_LEVEL_RUN = 32       # steps in a row at one height: one map chunk, about a widescreen view and a half
MAX_STRAIGHT_RUN = 24    # steps in a row inside a corridor three tiles wide: about one widescreen view
LEVEL_BAND = 0.75        # a way that never leaves this band around its first height counts as flat


class World:
    def __init__(self, data_dir, group="TownsAndRoutes", shut=()):
        self.shut = shut
        groups = json.loads((ROOT / "res/field/maps/groups.json").read_text())
        self.maps = next(g for g in groups if g["id"] == group)["maps"]
        self.dir, self.cache = Path(data_dir), {}

    def chunk(self, cx, cz):
        if (cx, cz) not in self.cache:
            name = self.maps[cz][cx] if 0 <= cz < len(self.maps) and 0 <= cx < len(self.maps[cz]) else "MAP_NONE"
            path = ROOT / f"res/field/mapmodels/data/map_data_{name[4:]}.bin"
            path = self.dir / path.name if (self.dir / path.name).exists() else path
            u = mapdata.unpack(path.read_bytes()) if name != "MAP_NONE" and path.exists() else None
            self.cache[cx, cz] = u and (mapdata.read_permissions(u["permissions"]), mapdata.read_bdhc(u["bdhc"]))
        return self.cache[cx, cz]

    def tile(self, x, z, h):
        """(attribute, height nearest to h) of a world tile, or None off the map."""
        c = self.chunk(x // 32, z // 32)
        if not c:
            return None
        y = mapdata.height_at(c[1], *mapdata.tile_centre(x % 32, z % 32), current=int(h * UNIT))
        return None if y is None else (c[0][z % 32][x % 32], y / UNIT)

    def neighbours(self, x, z, h):
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if (x + dx, z + dz) in self.shut:
                continue
            t = self.tile(x + dx, z + dz, h)
            if t is None:
                continue
            kind = t[0] & 0xFF
            if HOPS.get(kind) == (dx, dz):
                t = self.tile(x + 2 * dx, z + 2 * dz, h)
                if t and not t[0] & 0x8000:
                    yield x + 2 * dx, z + 2 * dz, t[1]
            elif not t[0] & 0x8000 and kind not in WATER and kind not in HOPS and abs(t[1] - h) < MAX_STEP:
                yield x + dx, z + dz, t[1]


def walk(world, start, goal, box, keep=lambda h: True):
    """Shortest way as [(x, z, height)], or None."""
    first = world.tile(*start, 5.0)
    s = (*start, round(first[1], 3))
    prev, q = {s: None}, deque([s])
    while q:
        t = q.popleft()
        if t[:2] == goal:
            way = []
            while t:
                way.append(t)
                t = prev[t]
            return way[::-1]
        for x, z, h in world.neighbours(*t):
            n = (x, z, round(h, 3))
            if n not in prev and keep(h) and box[0] <= x <= box[2] and box[1] <= z <= box[3]:
                prev[n] = t
                q.append(n)
    return None


def level_changes(way):
    """Climbs (+) and descents (-) of at least one tile between level stretches."""
    out, base, i = [], way[0][2], 0
    while i < len(way) - 1:
        j = i
        sign = 0
        while j < len(way) - 1 and abs(d := way[j + 1][2] - way[j][2]) > .01 and (not sign or d * sign > 0):
            sign = 1 if d > 0 else -1
            j += 1
        rise = way[j][2] - way[i][2]
        if abs(rise) >= .99:
            out.append(round(rise, 2))
        i = max(j, i + 1)
    return out


def longest(way, ok):
    best, i = (0, 0), 0
    for j in range(len(way)):
        while not ok(way[i:j + 1]):
            i += 1
        best = max(best, (j - i, i))
    return best


def measure(world, start, goal):
    m = 40
    box = (min(start[0], goal[0]) - m, min(start[1], goal[1]) - m, max(start[0], goal[0]) + m, max(start[1], goal[1]) + m)
    way = walk(world, start, goal, box)
    if not way:
        sys.exit(f"no way from {start} to {goal}")
    hs = [t[2] for t in way]
    flat = walk(world, start, goal, box, lambda h: abs(h - hs[0]) <= LEVEL_BAND)
    level = longest(way, lambda w: max(t[2] for t in w) - min(t[2] for t in w) < .3)
    straight = longest(way, lambda w: min(max(t[k] for t in w) - min(t[k] for t in w) for k in (0, 1)) <= 2)
    changes = level_changes(way)
    need_range, need_changes = MIN_RANGE[len(way) > LONG], max(2, (len(way) - 1) // STEPS_PER_CHANGE)
    return way, [
        ("No flat way through", flat is None, "every way leaves the starting height" if flat is None else f"a level way of {len(flat) - 1} steps exists"),
        ("Height range", max(hs) - min(hs) >= need_range, f"{max(hs) - min(hs):.1f} tiles (needs {need_range:g})"),
        ("Climbs and descents", len(changes) >= need_changes, f"{len(changes)} {changes} (needs {need_changes})"),
        ("Longest level run", level[0] <= MAX_LEVEL_RUN, f"{level[0]} steps from {way[level[1]][:2]} (limit {MAX_LEVEL_RUN})"),
        ("Longest straight run", straight[0] <= MAX_STRAIGHT_RUN, f"{straight[0]} steps from {way[straight[1]][:2]} (limit {MAX_STRAIGHT_RUN})"),
    ]


def main():
    pair = lambda s: tuple(int(v) for v in s.split(","))  # noqa: E731
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("route", nargs="?", choices=sorted(ROUTES))
    ap.add_argument("--from", dest="start", type=pair, metavar="X,Z")
    ap.add_argument("--to", dest="goal", type=pair, metavar="X,Z")
    ap.add_argument("--data-dir", default=ROOT / "res/field/mapmodels/data", help="look for map_data_NNN.bin here first")
    a = ap.parse_args()
    if not a.route and not (a.start and a.goal):
        ap.error("name a route or give --from and --to")
    start, goal = ROUTES[a.route] if a.route else (a.start, a.goal)
    way, rows = measure(World(a.data_dir, GROUPS.get(a.route, "TownsAndRoutes"), SHUT.get(a.route, ())), a.start or start, a.goal or goal)
    print(f"{a.route or 'route'}: {len(way) - 1} steps from {way[0][:2]} to {way[-1][:2]}")
    for name, ok, note in rows:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: {note}")
    good = all(ok for _, ok, _ in rows)
    print("HEIGHT AND FLOW: " + ("PASS (continuity still needs the visual check)" if good else "FAIL - stop here, change the shape before adding art"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
