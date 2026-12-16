#!/usr/bin/env python3
"""Static geometry + BFS proof for the Spiral Tower summit / totem move to Verity Bluffs.

Usage:
  python3 tools/verity_bluffs/verify_summit_totem.py             # full check (default)
  python3 tools/verity_bluffs/verify_summit_totem.py --geometry  # terrain report only, no story events needed

What the terrain actually looks like (permissions in map_data_682..685.bin, resolved to world
coordinates through res/field/maps/groups.json; run --geometry to re-derive all of this):

  Verity Bluffs is one row of the TownsAndRoutes matrix, columns 1..4, so MAP_682..685 cover
  x=32..159, z=640..671. The whole north (z=640..645, plus 646 east of the windmills) is blocked
  cliff and the whole south below the bluff rim is sea or blocked, which leaves a single
  east-west meadow band. Every walkable tile in the four chunks is reachable on foot from the
  summit warp, and no walkable tile touches the outer border, so you can't leave the Bluffs by
  walking off an edge.

  - MAP_682 (x=32..63) is a wide open plaza/meadow, z=646..660, with only scattered blocked
    decoration tiles. There is no cliff neck in it worth the name: the one pinch is the summit
    stairwell itself, (45..47, 661) between the warp tiles (45..47, 662) and the plaza. That's
    the natural home for the Scene 2.5 coord trigger, because every step off the summit funnels
    through those three tiles, and a terrible home for the Resonator rock, because it would seal
    the player out of the plaza the scene just staged.
  - MAP_683 (x=64..95) splits at the twin-waterfall gorge, x=73..86. The river is 0x8000
    (blocked, not surfable water) and the arched limestone bridge is four tiles wide,
    z=655..658 for every column x=73..85. It reads as the obvious chokepoint and it is airtight,
    but sealing it takes a cracked rock plus three flanker boulders, not two.
  - MAP_684 (x=96..127) has the narrowest eastbound cut on the route: the timber brook bridge.
    Column x=118 contains exactly three walkable tiles, (118, 654..656), and nothing else. A
    cracked rock at (118, 655) with flankers at (118, 654) and (118, 656) is a minimum vertex
    cut (the max-flow bound for warp -> gate is 3, so nothing on the route beats it), and
    smashing the middle tile reopens a clean one-wide deck.
  - MAP_685 (x=128..159) opens back out into the Floaroma meadows. The gate warp (152, 658..659)
    isn't a pinch at all: the sandstone plaza runs z=654..663 around it.

  The Spiral Tower interior (canalave_north_gate_to_verity_bluffs, group CanalaveNorthSpiralTower)
  is the single chunk MAP_686, x/z=0..31. From the Canalave warp (15..16, 29) the only way up is
  the east arm: the lobby narrows to x=23..26 at z=24, then the arm runs north at x=25..28, with a
  one-tile alcove at x=29, z=14..17 where the sailor stands at (28, 15), before turning west into
  the summit lobby and the Verity Bluffs warp (15..16, 2). The alcove doesn't open a bypass: it
  joins the arm only along its west side, so a four-wide rectangle at z=17 still catches everyone
  climbing or descending. The west arm (x=3..8) is a dead end off the summit lobby, blocked at
  z=21, so it offers no bypass either.

How the proofs here work, and what they deliberately don't assume:

  * BFS runs on terrain alone (bit 15 blocked, behaviour 0x15 water impassable) plus only the
    tiles a given check names. Counting every object event would make the tests vacuous, since
    the hidden rock and boulders cut the route by themselves, so a leaky coord trigger would
    still look sealed. Water counts as impassable because Surf needs the Lapras totem and the Fen
    Badge (res/field/scripts/field_moves.s), neither of which exists at VAR_ARC2_PROGRESS 9 or
    16..17. Note that later, with Surf, the sea under the gorge does connect the summit stairwell
    to the Floaroma shore; these proofs are about the states the scenes run in.
  * The verifier discovers the summit trigger, the cracked rock and its flankers from
    events.json instead of hard-coding coordinates, so it checks whatever the scene work lands,
    including the four-wide limestone bridge if that's where the rock ends up.
  * Overlap checks follow the engine rather than a literal "no two events share a tile". Coord
    rectangles for different VAR_ARC2_PROGRESS values legitimately share tiles, and the
    rock-smashed coord event has to sit on the cracked rock's tile, because it fires when the
    player steps onto it after RemoveObject. What fails is a real collision: two objects that
    can be visible at once on one tile, two different scripts armed on the same (var, value)
    tile (sub_0203CC14 returns the first match, so the second would be dead), an object on a
    warp, or a coord tile buried under an always-visible object.
  * Ravaged Path and Route 204 North keep their Arc 2 objects in events.json, hidden on every
    load with End stubs for talk scripts. The check verifies exactly that - the script init.s
    actually runs on transition has to set every one of those hide flags - rather than demanding
    the objects be deleted and the ScriptEntry slots moved.

Exit status is 0 when everything passes and 1 otherwise. Missing story events are reported as
PENDING and do fail the full check, which is what you want in CI; use --geometry while the scene
work is still in flight.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAPMODELS = ROOT / "res/field/mapmodels/data"
MAPS = ROOT / "res/field/maps"

BLOCKED = 0x8000
WATER = 0x15
# Behaviours the BFS knows how to walk. Anything else (a ledge, ice, a one-way tile) would make
# undirected BFS wrong, so an unknown behaviour is a hard failure rather than a silent guess.
WALK_BEHAVIOURS = {0x00: "ground", 0x02: "tall grass", 0x65: "warp", 0x6C: "warp",
                   0x6E: "warp", 0x6F: "warp"}

SUMMIT_WARP = (46, 662)
SUMMIT_WARPS = {(46, 662), (47, 662)}
EAST_GATE = (152, 658)
EAST_GATES = {(152, 658), (152, 659)}
ARC2 = "VAR_ARC2_PROGRESS"

# Geometry the report quotes. These are checked against the bins, never assumed by the proofs.
SUMMIT_NECK = {(45, 661), (46, 661), (47, 661)}
LIMESTONE_BRIDGE = {(79, z) for z in range(655, 659)}
TIMBER_BRIDGE = {(118, 654), (118, 655), (118, 656)}
TOWER_TREMOR = {(x, 12) for x in range(25, 29)}


class Report:
    def __init__(self):
        self.failures = []
        self.warnings = []

    def ok(self, msg):
        print(f"  ok      {msg}")

    def fail(self, msg, pending=False):
        self.failures.append(msg)
        print(f"  {'PENDING' if pending else 'FAIL   '} {msg}")

    def warn(self, msg):
        self.warnings.append(msg)
        print(f"  warn    {msg}")

    def check(self, cond, good, bad, pending=False):
        if cond:
            self.ok(good)
        else:
            self.fail(bad, pending=pending)
        return bool(cond)


# ----------------------------------------------------------------------------------
# map data
# ----------------------------------------------------------------------------------

def read_permissions(map_id):
    """32x32 u16 permissions out of map_data_NNN.bin (u32 section sizes, permissions first)."""
    path = MAPMODELS / f"map_data_{map_id:03d}.bin"
    data = path.read_bytes()
    sizes = struct.unpack_from("<4I", data)
    assert 16 + sum(sizes) == len(data), f"{path.name}: section sizes don't add up"
    assert sizes[0] == 0x800, f"{path.name}: permissions section is {sizes[0]} bytes, want 2048"
    values = struct.unpack("<1024H", data[16:16 + sizes[0]])
    return [values[z * 32:(z + 1) * 32] for z in range(32)]


def groups():
    return json.loads((MAPS / "groups.json").read_text())


class Grid:
    """One or more chunks stitched into world coordinates."""

    def __init__(self, name, chunks):
        """chunks: [(map_id, origin_x, origin_z)]"""
        self.name = name
        self.chunks = chunks
        self.perm = {}
        for map_id, ox, oz in chunks:
            grid = read_permissions(map_id)
            for z in range(32):
                for x in range(32):
                    assert (ox + x, oz + z) not in self.perm, f"{name}: chunks overlap"
                    self.perm[(ox + x, oz + z)] = grid[z][x]
        xs = [c[0] for c in self.perm]
        zs = [c[1] for c in self.perm]
        self.bounds = (min(xs), min(zs), max(xs), max(zs))

    def walkable(self, tile):
        value = self.perm.get(tile)
        return value is not None and not value & BLOCKED and (value & 0xFF) != WATER

    def describe(self, tile):
        value = self.perm.get(tile)
        if value is None:
            return "off the map"
        if value & BLOCKED:
            return f"blocked (0x{value:04x})"
        if (value & 0xFF) == WATER:
            return f"water (0x{value:04x})"
        return WALK_BEHAVIOURS.get(value & 0xFF, f"behaviour 0x{value & 0xFF:02x}")

    def walkable_tiles(self):
        return {t for t in self.perm if self.walkable(t)}

    def unknown_behaviours(self):
        return sorted({v & 0xFF for v in self.perm.values()
                       if not v & BLOCKED and (v & 0xFF) not in set(WALK_BEHAVIOURS) | {WATER}})

    def bfs(self, start, removed=frozenset()):
        """Tiles reachable on foot, treating `removed` as solid. Start is always included."""
        removed = set(removed) - {start}
        seen = {start}
        queue = deque([start])
        while queue:
            x, z = queue.popleft()
            for tile in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                if tile not in seen and tile not in removed and self.walkable(tile):
                    seen.add(tile)
                    queue.append(tile)
        return seen

    def distance(self, start, goal, removed=frozenset()):
        removed = set(removed) - {start}
        seen = {start: 0}
        queue = deque([start])
        while queue:
            x, z = queue.popleft()
            if (x, z) == goal:
                return seen[goal]
            for tile in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                if tile not in seen and tile not in removed and self.walkable(tile):
                    seen[tile] = seen[(x, z)] + 1
                    queue.append(tile)
        return None

    def cuts(self, start, goal, removed):
        return goal not in self.bfs(start, removed)


def verity_bluffs_grid(report):
    """Locate MAP_682..685 in the TownsAndRoutes matrix rather than assuming the origin."""
    matrix = next(g for g in groups() if g["id"] == "TownsAndRoutes")
    chunks = []
    for map_id in (682, 683, 684, 685):
        found = [(row, col) for row, line in enumerate(matrix["maps"])
                 for col, name in enumerate(line) if name == f"MAP_{map_id}"]
        if len(found) != 1:
            report.fail(f"MAP_{map_id} appears {len(found)} times in TownsAndRoutes, want once")
            return None
        row, col = found[0]
        header = matrix["headers"][row][col]
        if header != "MAP_HEADER_VERITY_BLUFFS":
            report.fail(f"MAP_{map_id} sits under {header}, not MAP_HEADER_VERITY_BLUFFS")
        chunks.append((map_id, col * 32, row * 32))
    origins = [(x, z) for _, x, z in chunks]
    if origins != [(32, 640), (64, 640), (96, 640), (128, 640)]:
        report.fail(f"Verity Bluffs chunks aren't one row at x=32..159, z=640: {origins}")
    return Grid("Verity Bluffs", chunks)


def tower_grid(report):
    header = json.loads((MAPS / "canalave_north_gate_to_verity_bluffs/header.json").read_text())
    group = next((g for g in groups() if g["id"] == header["mapGroup"]), None)
    if group is None:
        report.fail(f"map group {header['mapGroup']} isn't in groups.json")
        return None
    chunks = [(int(name.split("_")[1]), col * 32, row * 32)
              for row, line in enumerate(group["maps"])
              for col, name in enumerate(line) if name != "MAP_NONE"]
    return Grid("Spiral Tower interior", chunks)


# ----------------------------------------------------------------------------------
# minimum vertex cut (Dinic on the vertex-split grid) - this is what makes "narrowest" a claim
# ----------------------------------------------------------------------------------

def min_vertex_cut(grid, start, goal):
    tiles = sorted(grid.walkable_tiles())
    index = {t: i for i, t in enumerate(tiles)}
    graph = defaultdict(list)
    infinite = len(tiles)

    def add(a, b, cap):
        graph[a].append([b, cap, len(graph[b])])
        graph[b].append([a, 0, len(graph[a]) - 1])

    for tile, i in index.items():
        add(2 * i, 2 * i + 1, infinite if tile in (start, goal) else 1)
    for x, z in tiles:
        for other in ((x + 1, z), (x, z + 1)):
            if other in index:
                add(2 * index[(x, z)] + 1, 2 * index[other], infinite)
                add(2 * index[other] + 1, 2 * index[(x, z)], infinite)

    source, sink = 2 * index[start] + 1, 2 * index[goal]
    flow = 0
    sys.setrecursionlimit(20000)
    while True:
        level = {source: 0}
        queue = deque([source])
        while queue:
            node = queue.popleft()
            for other, cap, _ in graph[node]:
                if cap and other not in level:
                    level[other] = level[node] + 1
                    queue.append(other)
        if sink not in level:
            return flow
        progress = defaultdict(int)

        def push(node, amount):
            if node == sink:
                return amount
            while progress[node] < len(graph[node]):
                edge = graph[node][progress[node]]
                other, cap, back = edge
                if cap and level.get(other, -1) == level[node] + 1:
                    sent = push(other, min(amount, cap))
                    if sent:
                        edge[1] -= sent
                        graph[other][back][1] += sent
                        return sent
                progress[node] += 1
            return 0

        while True:
            sent = push(source, infinite)
            if not sent:
                break
            flow += sent


# ----------------------------------------------------------------------------------
# events and scripts
# ----------------------------------------------------------------------------------

def load_events(map_name):
    return json.loads((MAPS / map_name / "events.json").read_text())


def coord_tiles(event):
    return {(event["x"] + dx, event["z"] + dz)
            for dx in range(event.get("width", 1)) for dz in range(event.get("length", 1))}


def always_visible(obj):
    return str(obj.get("hidden_flag", "0")) in ("0", "None", "")


def active_script_lines(map_name, filename="scripts.s"):
    """Script lines with comments stripped, so a stale header comment can't pass a warp check."""
    path = MAPS / map_name / filename
    if not path.exists():
        return [], ""
    text = path.read_text()
    lines = []
    for number, line in enumerate(text.splitlines(), 1):
        code = line.split("//", 1)[0].strip()
        if code:
            lines.append((number, code))
    return lines, text


def script_entries(map_name):
    """ScriptEntry labels in order (init.s refers to them by 1-based slot), plus the raw text."""
    lines, text = active_script_lines(map_name)
    entries = [m.group(1) for _, code in lines
               for m in [re.match(r"ScriptEntry\s+([A-Za-z_]\w*)", code)] if m]
    return entries, text


def label_bodies(map_name):
    """label -> its instructions, up to the next label. Comments are already gone."""
    bodies = {}
    current = None
    for _, code in active_script_lines(map_name)[0]:
        match = re.match(r"([A-Za-z_]\w*):$", code)
        if match:
            current = match.group(1)
            bodies[current] = []
        elif current is not None and not code.startswith(("ScriptEntry", "#", ".")):
            bodies[current].append(code)
    return bodies


_common_labels = None


def common_labels():
    """Labels in res/field/scripts/*.s (FieldMoves_Rock, VisibleItems_*, ...)."""
    global _common_labels
    if _common_labels is None:
        _common_labels = set()
        for path in (ROOT / "res/field/scripts").glob("*.s"):
            _common_labels |= set(re.findall(r"^([A-Za-z_]\w*):", path.read_text(), re.M))
    return _common_labels


def spans(values):
    values = sorted(values)
    out = []
    for v in values:
        if out and v == out[-1][1] + 1:
            out[-1][1] = v
        else:
            out.append([v, v])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in out) or "-"


def tiles_text(tiles):
    tiles = sorted(tiles)
    if len(tiles) > 1 and len({x for x, _ in tiles}) == 1:
        return f"x={tiles[0][0]} z={spans(z for _, z in tiles)}"
    if len(tiles) > 1 and len({z for _, z in tiles}) == 1:
        return f"z={tiles[0][1]} x={spans(x for x, _ in tiles)}"
    return " ".join(str(t) for t in tiles)


def check_events(report, grid, map_name, start):
    """Every object/coord/warp tile is real ground, and nothing collides in a way the engine sees."""
    events = load_events(map_name)
    entries = set(script_entries(map_name)[0])
    reachable = grid.bfs(start)
    objects = events.get("object_events", [])
    coords = events.get("coord_events", [])
    warps = events.get("warp_events", [])

    ids = [o["id"] for o in objects] + [w["id"] for w in warps]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    report.check(not dupes, f"{map_name}: {len(objects)} objects, {len(coords)} coord events, "
                            f"{len(warps)} warps, ids unique", f"{map_name}: duplicate ids {dupes}")

    bad = []
    for obj in objects:
        tile = (obj["x"], obj["z"])
        if not grid.walkable(tile):
            bad.append(f"{obj['id']} at {tile} is on {grid.describe(tile)}")
        elif tile not in reachable:
            bad.append(f"{obj['id']} at {tile} is walkable but unreachable from {start}")
        elif not any(grid.walkable((tile[0] + dx, tile[1] + dz))
                     for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            bad.append(f"{obj['id']} at {tile} has no walkable tile to talk from")
    report.check(not bad, f"{map_name}: every object stands on reachable ground the player can reach",
                 f"{map_name}: " + "; ".join(bad))

    # A ground item in tall grass is invisible in practice, and build_gen5.py already guards its two.
    grassy = [o["id"] for o in objects
              if o.get("graphics_id") == "OBJ_EVENT_GFX_POKEBALL"
              and grid.perm.get((o["x"], o["z"]), 0) & 0xFF == 0x02]
    if grassy:
        report.warn(f"{map_name}: ground items hidden in tall grass: {grassy}")

    bad = []
    for event in coords:
        if event.get("width", 1) < 1 or event.get("length", 1) < 1:
            bad.append(f"{event['script']} has an empty rectangle")
            continue
        for tile in sorted(coord_tiles(event)):
            if not grid.walkable(tile):
                bad.append(f"{event['script']} ({event['var']}=={event['value']}) covers {tile}, "
                           f"which is {grid.describe(tile)} and can never fire")
            elif tile not in reachable:
                bad.append(f"{event['script']} covers unreachable {tile}")
    report.check(not bad, f"{map_name}: every coord rectangle covers only reachable ground",
                 f"{map_name}: " + "; ".join(bad))

    warp_tiles = {(w["x"], w["z"]) for w in warps}
    bad = [f"{w['id']} at {(w['x'], w['z'])} is {grid.describe((w['x'], w['z']))}"
           for w in warps if not grid.walkable((w["x"], w["z"]))]
    report.check(not bad, f"{map_name}: warp tiles {tiles_text(warp_tiles)} are walkable",
                 f"{map_name}: " + "; ".join(bad))

    # Collisions the engine actually feels.
    by_tile = defaultdict(list)
    for obj in objects:
        by_tile[(obj["x"], obj["z"])].append(obj)
    bad, shared = [], []
    for tile, here in sorted(by_tile.items()):
        if tile in warp_tiles:
            bad.append(f"{[o['id'] for o in here]} standing on warp {tile}")
        if len(here) < 2:
            continue
        flags = [str(o.get("hidden_flag", "0")) for o in here]
        if any(always_visible(o) for o in here) or len(set(flags)) != len(flags):
            bad.append(f"{tile} holds {[o['id'] for o in here]} and they can be visible together")
        else:
            shared.append(f"{tile} {[o['id'] for o in here]}")
    report.check(not bad, f"{map_name}: no two objects share a tile while visible, none on a warp",
                 f"{map_name}: " + "; ".join(bad))
    if shared:
        report.warn(f"{map_name}: tiles shared under different hide flags (the scripts have to keep "
                    f"them apart): {'; '.join(shared)}")

    armed = defaultdict(set)
    for event in coords:
        for tile in coord_tiles(event):
            armed[(event["var"], event["value"], tile)].add(event["script"])
    bad = [f"{var}=={value} at {tile} arms {sorted(scripts)}"
           for (var, value, tile), scripts in sorted(armed.items(), key=lambda kv: str(kv[0]))
           if len(scripts) > 1]
    report.check(not bad, f"{map_name}: no tile arms two scripts for the same (var, value)",
                 f"{map_name}: the engine takes the first match, so the rest are dead - "
                 + "; ".join(bad))

    bad, buried = [], []
    for event in coords:
        for tile in sorted(coord_tiles(event) & set(by_tile)):
            for obj in by_tile[tile]:
                note = (f"{event['script']} ({event['var']}=={event['value']}) on {tile}, "
                        f"where {obj['id']} stands")
                (bad if always_visible(obj) else buried).append(note)
        for tile in sorted(coord_tiles(event) & warp_tiles):
            bad.append(f"{event['script']} covers warp tile {tile}")
    report.check(not bad, f"{map_name}: no coord tile sits on a warp or under an always-visible object",
                 f"{map_name}: " + "; ".join(bad))
    for note in buried:
        report.warn(f"{map_name}: {note} - it can only fire once that object is hidden or removed")

    missing = []
    for event in objects + coords + events.get("bg_events", []):
        script = event.get("script")
        if script and script not in entries and script not in common_labels():
            missing.append(script)
    report.check(not missing, f"{map_name}: every event script is a ScriptEntry here or a common script",
                 f"{map_name}: event scripts with no entry: {sorted(set(missing))}")
    return events


# ----------------------------------------------------------------------------------
# the Bluffs proofs
# ----------------------------------------------------------------------------------

def check_bluffs_terrain(report, grid):
    unknown = grid.unknown_behaviours()
    report.check(not unknown, "682..685 use only ground, tall grass, warp, water and blocked tiles",
                 f"unknown tile behaviours {[hex(u) for u in unknown]} - BFS can't be trusted")
    walkable = grid.walkable_tiles()
    reachable = grid.bfs(SUMMIT_WARP)
    report.check(reachable == walkable,
                 f"all {len(walkable)} walkable tiles are reachable from the summit warp {SUMMIT_WARP}",
                 f"{len(walkable - reachable)} walkable tiles are unreachable: "
                 f"{sorted(walkable - reachable)[:12]}")
    x0, z0, x1, z1 = grid.bounds
    border = sorted(t for t in walkable if t[0] in (x0, x1) or t[1] in (z0, z1))
    report.check(not border, f"no walkable tile touches the x={x0}-{x1}, z={z0}-{z1} border, so the "
                             f"neighbouring chunks can't offer a bypass",
                 f"walkable border tiles {border[:12]} - check the neighbouring chunks too")
    report.check(all(grid.walkable(t) for t in SUMMIT_WARPS | EAST_GATES),
                 f"summit warp {tiles_text(SUMMIT_WARPS)} and Floaroma gate {tiles_text(EAST_GATES)} "
                 f"are walkable",
                 "a warp tile isn't walkable")
    steps = grid.distance(SUMMIT_WARP, EAST_GATE)
    report.check(steps is not None, f"open terrain: summit -> Floaroma gate in {steps} steps",
                 "open terrain doesn't connect the summit to the Floaroma gate")


def locally_armed(map_name, state):
    """(var, value) pairs a script arms when VAR_ARC2_PROGRESS equals `state`.

    The tower tremor already works this way (CallIfEq VAR_ARC2_PROGRESS, 9, ...ArmSummitTremor,
    which sets a map local), so the summit trigger may too. Only the direct branch is recognised;
    a coord event armed straight on VAR_ARC2_PROGRESS needs none of this.
    """
    bodies = label_bodies(map_name)
    found = set()
    for body in bodies.values():
        for code in body:
            match = re.match(r"(?:Call|GoTo)IfEq\s+" + ARC2 + rf"\s*,\s*{state}\s*,\s*(\w+)", code)
            if not match:
                continue
            for target in bodies.get(match.group(1), []):
                setting = re.match(r"SetVar\s+(\w+)\s*,\s*(\d+)", target)
                if setting:
                    found.add((setting.group(1), int(setting.group(2))))
    return found


def check_summit_trigger(report, grid, events):
    wanted = {(ARC2, 9)} | locally_armed("verity_bluffs", 9)
    armed = [e for e in events.get("coord_events", [])
             if (e.get("var"), e.get("value")) in wanted]
    if armed and wanted != {(ARC2, 9)}:
        report.ok(f"Scene 2.5 arming recognised as {sorted(wanted)}")
    if not armed:
        report.fail("no coord event on verity_bluffs is armed at VAR_ARC2_PROGRESS==9, directly or through a map local, so Scene 2.5 "
                    f"isn't placed yet (the airtight spot is {tiles_text(SUMMIT_NECK)}, one rectangle "
                    "at x=45, z=661, width=3, length=1)", pending=True)
        return
    tiles = set().union(*(coord_tiles(e) for e in armed))
    scripts = sorted({e['script'] for e in armed})
    reached = grid.bfs(SUMMIT_WARP, tiles)
    if not report.check(EAST_GATE not in reached,
                        f"Scene 2.5 {scripts} covers {tiles_text(tiles)}; removing just those tiles "
                        f"leaves {len(reached)} tiles reachable and the Floaroma gate out of reach, "
                        "so the trigger can't be walked around",
                        f"Scene 2.5 {scripts} covers {tiles_text(tiles)}, but the Floaroma gate is "
                        f"still reachable without stepping on any of it "
                        f"({grid.distance(SUMMIT_WARP, EAST_GATE, tiles)} steps) - the trigger is leaky"):
        return
    # Both warp tiles have to funnel through it, not just the one the BFS started on.
    leaky = [w for w in sorted(SUMMIT_WARPS) if not grid.cuts(w, EAST_GATE, tiles)]
    report.check(not leaky, "both summit warp tiles funnel through the Scene 2.5 trigger",
                 f"arriving on {leaky} gets past the trigger")
    if SUMMIT_NECK - tiles:
        report.warn(f"Scene 2.5 seals the route somewhere other than the summit stairwell "
                    f"{tiles_text(SUMMIT_NECK)}, so the player can reach {len(reached)} tiles of "
                    "the Bluffs before it fires")


def find_rock_barrier(report, events):
    objects = events.get("object_events", [])
    obstacles = [o for o in objects
                 if o.get("graphics_id") in ("OBJ_EVENT_GFX_ROCK_SMASH", "OBJ_EVENT_GFX_STRENGTH_BOULDER")
                 or re.search(r"(ROCK|BOULDER)", o["id"])]
    if not obstacles:
        report.fail("no cracked rock or flanker boulders on verity_bluffs yet (the narrowest cut is "
                    f"{tiles_text(TIMBER_BRIDGE)}: cracked (118, 655), flankers (118, 654) and "
                    "(118, 656); the limestone bridge needs four, z=655-658)", pending=True)
        return None, []

    smashable = [o for o in obstacles if o.get("script") == "FieldMoves_Rock"]
    if len(smashable) != 1:
        story = [o for o in smashable if re.search(r"(ARC2|RESONATOR|TOTEM|SUMMIT)", o["id"])]
        if len(story) == 1:
            smashable = story
    if len(smashable) != 1:
        report.fail("want exactly one cracked rock running FieldMoves_Rock, found "
                    f"{[(o['id'], o.get('script')) for o in obstacles]}")
        return None, []
    cracked = smashable[0]
    flankers = [o for o in obstacles if o is not cracked]
    if not flankers:
        report.fail(f"{cracked['id']} has no flanker boulders, so one tile can't seal a route whose "
                    "minimum cut is three")
    return cracked, flankers


def check_rock(report, grid, events):
    cracked, flankers = find_rock_barrier(report, events)
    if cracked is None:
        return
    rock_tile = (cracked["x"], cracked["z"])
    flanker_tiles = {(o["x"], o["z"]) for o in flankers}
    where = (f"{cracked['id']} at {rock_tile} plus "
             f"{', '.join(f'{o['id']} {(o['x'], o['z'])}' for o in flankers) or 'no flankers'}")

    sealed = grid.bfs(SUMMIT_WARP, flanker_tiles | {rock_tile})
    report.check(EAST_GATE not in sealed,
                 f"{where} seals the route: {len(sealed)} tiles reachable, Floaroma gate out of reach "
                 "while the rock stands (VAR_ARC2_PROGRESS 16..17)",
                 f"{where} doesn't seal anything - the gate is still "
                 f"{grid.distance(SUMMIT_WARP, EAST_GATE, flanker_tiles | {rock_tile})} steps away "
                 "around it")

    steps = grid.distance(SUMMIT_WARP, EAST_GATE, flanker_tiles)
    report.check(steps is not None,
                 f"with the cracked rock smashed and the flankers left standing, the gate is "
                 f"{steps} steps from the summit",
                 "smashing the cracked rock doesn't reopen the route - a flanker is sitting on the "
                 "only way through")

    if EAST_GATE not in sealed and steps is not None:
        # Is every flanker load-bearing? A spare one is decoration, and worth saying so.
        spare = [o["id"] for o in flankers
                 if grid.cuts(SUMMIT_WARP, EAST_GATE,
                              (flanker_tiles - {(o["x"], o["z"])}) | {rock_tile})]
        if spare:
            report.warn(f"flankers {spare} aren't load-bearing; the rest of the barrier seals without them")
        else:
            report.ok(f"the barrier is exactly {len(flanker_tiles) + 1} tiles and every one of them "
                      "is load-bearing")

    # Permanent NPCs and signs shouldn't turn the reopened gap into a dead end.
    permanent = {(o["x"], o["z"]) for o in events.get("object_events", []) if always_visible(o)}
    report.check(grid.distance(SUMMIT_WARP, EAST_GATE, flanker_tiles | permanent) is not None,
                 f"the reopened route also survives all {len(permanent)} always-visible objects",
                 "an always-visible NPC or sign blocks the route once the rock is gone")

    if always_visible(cracked):
        report.warn(f"{cracked['id']} has no hide flag, so nothing can keep it smashed across a map load")
    else:
        code = [c for _, c in active_script_lines("verity_bluffs")[0]]
        report.check(any(cracked["hidden_flag"] in c for c in code),
                     f"verity_bluffs/scripts.s drives {cracked['hidden_flag']}, the rock's hide flag",
                     f"nothing in verity_bluffs/scripts.s touches {cracked['hidden_flag']}, so the "
                     "rock's visibility across VAR_ARC2_PROGRESS 16..19 isn't set up")
    pushable = [o["id"] for o in flankers if o.get("script") == "FieldMoves_Boulder"]
    if pushable:
        report.warn(f"flankers {pushable} run FieldMoves_Boulder; once the player has Strength they "
                    "can shove one into the one-wide gap the rock left")
    smashed = [e for e in events.get("coord_events", [])
               if e.get("var") == ARC2 and e.get("value") == 17]
    if smashed and not any(rock_tile in coord_tiles(e) for e in smashed):
        report.warn(f"a VAR_ARC2_PROGRESS==17 coord event exists but none of it covers the rock tile "
                    f"{rock_tile}, where the player steps after smashing it")


# ----------------------------------------------------------------------------------
# tower, Distortion World return, and the old Route 204 / Ravaged Path triggers
# ----------------------------------------------------------------------------------

def check_tower(report, grid):
    chunks = ", ".join(f"MAP_{m} at ({x}, {z})" for m, x, z in grid.chunks)
    report.ok(f"canalave_north_gate_to_verity_bluffs resolves through its map group to {chunks}")
    events = load_events("canalave_north_gate_to_verity_bluffs")
    warps = {w["id"]: (w["x"], w["z"]) for w in events.get("warp_events", [])}
    bottom = warps.get("WARP_CANALAVE_CITY", (15, 29))
    top = warps.get("WARP_VERITY_BLUFFS", (15, 2))
    reachable = grid.bfs(bottom)
    report.check(reachable == grid.walkable_tiles(),
                 f"all {len(reachable)} walkable tower tiles are reachable from the Canalave warp {bottom}",
                 f"{len(grid.walkable_tiles() - reachable)} tower tiles are unreachable")
    report.check(grid.distance(bottom, top) is not None,
                 f"Canalave warp {bottom} -> summit warp {top} in {grid.distance(bottom, top)} steps; "
                 "the east arm (x=25-28) is the only way up, the west arm dead-ends at z=21",
                 "the tower doesn't connect Canalave to the summit")
    check_events(report, grid, "canalave_north_gate_to_verity_bluffs", bottom)

    by_script = defaultdict(set)
    for event in events.get("coord_events", []):
        by_script[event["script"]] |= coord_tiles(event)
    tremors = {s: t for s, t in by_script.items() if not s.endswith("_GateBlock")}
    if not tremors:
        report.fail("the tower has no mid-climb tremor coord event yet (a clean rectangle is "
                    f"{tiles_text(TOWER_TREMOR)}, x=25, z=12, width=4, length=1; z=17 works too, "
                    "because the x=29 alcove only joins the arm along its west side)", pending=True)
        return
    for script, tiles in sorted(tremors.items()):
        report.check(grid.cuts(bottom, top, tiles) and grid.cuts(top, bottom, tiles),
                     f"{script} covers {tiles_text(tiles)} and cuts the climb in both directions, "
                     "so it can't be walked around",
                     f"{script} covers {tiles_text(tiles)}, which the player can walk around "
                     f"({grid.distance(bottom, top, tiles)} steps from Canalave to the summit without it)")


def check_dw_return(report, grid, events):
    lines, text = active_script_lines("dw_ravaged_path")
    defines = dict(re.findall(r"#define\s+(\w+)\s+(-?\d+)\s*$", text, re.M))
    warps = []
    for number, code in lines:
        match = re.match(r"Warp\s+(MAP_HEADER_\w+)\s*,\s*([-\w]+)\s*,\s*([-\w]+)\s*(?:,\s*(\w+))?", code)
        if match:
            header, x, z, facing = match.groups()
            resolved = []
            for value in (x, z):
                value = defines.get(value, value)
                resolved.append(int(value) if value.lstrip("-").isdigit() else None)
            warps.append((number, header, resolved[0], resolved[1], facing))

    old = [w for w in warps if w[1] == "MAP_HEADER_RAVAGED_PATH"]
    report.check(not old, "dw_ravaged_path/scripts.s no longer warps back to Ravaged Path",
                 f"dw_ravaged_path/scripts.s still warps to Ravaged Path: "
                 f"{[(f'line {n}', (x, z)) for n, _, x, z, _ in old]}", pending=bool(old))
    home = [w for w in warps if w[1] == "MAP_HEADER_VERITY_BLUFFS"]
    if not home:
        report.fail("dw_ravaged_path/scripts.s has no Warp to MAP_HEADER_VERITY_BLUFFS yet", pending=True)
        return
    objects = {(o["x"], o["z"]): o for o in events.get("object_events", [])}
    reachable = grid.bfs(SUMMIT_WARP)
    for number, _, x, z, facing in home:
        tile = (x, z)
        if x is None or z is None:
            report.fail(f"dw_ravaged_path/scripts.s line {number}: can't resolve the warp coordinates")
            continue
        if not report.check(grid.walkable(tile) and tile in reachable,
                            f"the Distortion World return lands on {tile} ({grid.describe(tile)}, "
                            f"{facing or 'no facing'}), reachable ground on Verity Bluffs",
                            f"the Distortion World return lands on {tile}, which is {grid.describe(tile)}"):
            continue
        if tile in SUMMIT_WARPS | EAST_GATES:
            report.fail(f"the return tile {tile} is a warp tile, so the player would bounce straight out")
        obj = objects.get(tile)
        if obj:
            (report.fail if always_visible(obj) else report.warn)(
                f"the return tile {tile} is also {obj['id']}'s tile")
        report.ok(f"from {tile} the summit warp is {grid.distance(tile, SUMMIT_WARP)} steps west and "
                  f"the Floaroma gate {grid.distance(tile, EAST_GATE)} steps east on open terrain")


def check_old_triggers(report):
    for map_name in ("ravaged_path", "route_204_north"):
        events = load_events(map_name)
        coords = [e for e in events.get("coord_events", []) if e.get("var") == ARC2]
        bg = [e for e in events.get("bg_events", []) if "Arc2" in str(e.get("script"))]
        report.check(not coords and not bg,
                     f"{map_name} arms no VAR_ARC2_PROGRESS coord or bg event",
                     f"{map_name} still arms {sorted({(e['script'], e.get('value')) for e in coords + bg})}",
                     pending=bool(coords or bg))
        init = active_script_lines(map_name, "init.s")[0]
        frames = [c for _, c in init if "InitScriptGoToIfEqual" in c and ARC2 in c]
        report.check(not frames, f"{map_name}/init.s arms no Arc 2 frame script",
                     f"{map_name}/init.s still arms {frames}", pending=bool(frames))

        # The objects stay in events.json so the ScriptEntry slots don't move. What has to hold is
        # that the transition script init.s actually picks hides every one of them, whatever the
        # story state, and that talking to one can't start the old scene.
        story = [o for o in events.get("object_events", [])
                 if re.match(r"LOCALID_(ARC2|ECHO)_", o["id"])]
        if not story:
            report.ok(f"{map_name} holds no Arc 2 objects at all")
            continue
        entries = script_entries(map_name)[0]
        bodies = label_bodies(map_name)
        slot = next((int(m.group(1)) for _, c in init
                     for m in [re.match(r"InitScriptEntry_OnTransition\s+(\d+)", c)] if m), None)
        if slot is None or not 1 <= slot <= len(entries):
            report.fail(f"{map_name}/init.s doesn't name a usable OnTransition script (slot {slot})")
            continue
        transition = entries[slot - 1]
        body = bodies.get(transition, [])
        hidden = {m.group(1) for c in body for m in [re.match(r"SetFlag\s+(\w+)", c)] if m}
        cleared = {m.group(1) for c in body for m in [re.match(r"ClearFlag\s+(\w+)", c)] if m}
        conditional = [c for c in body if ARC2 in c]
        flags = {str(o.get("hidden_flag")) for o in story}
        report.check(flags <= hidden and not (flags & cleared) and not conditional,
                     f"{map_name}: {transition} (init slot {slot}) hides all {len(story)} Arc 2 "
                     f"objects on every load, with no VAR_ARC2_PROGRESS branch to bring them back",
                     f"{map_name}: {transition} (init slot {slot}) doesn't put the old scene away - "
                     f"hide flags it misses {sorted(flags - hidden)}, flags it clears "
                     f"{sorted(flags & cleared)}, Arc 2 branches {conditional}",
                     pending=True)
        live = []
        for obj in story:
            script = obj.get("script")
            if script and script in bodies and bodies[script][:1] != ["End"]:
                live.append(f"{obj['id']} -> {script}")
        report.check(not live, f"{map_name}: every Arc 2 talk script is an End stub",
                     f"{map_name}: talk scripts that can still start the old scene: {live}",
                     pending=bool(live))


# ----------------------------------------------------------------------------------
# geometry report
# ----------------------------------------------------------------------------------

def draw(grid, map_id, ox, oz):
    print(f"\n  MAP_{map_id}  x={ox}-{ox + 31}  z={oz}-{oz + 31}     "
          ". blocked   ~ water   g tall grass   , ground   D warp")
    for z in range(oz, oz + 32):
        row = ""
        for x in range(ox, ox + 32):
            value = grid.perm[(x, z)]
            row += ("." if value & BLOCKED else "~" if value & 0xFF == WATER else
                    "g" if value & 0xFF == 0x02 else "," if value & 0xFF == 0 else "D")
        walk = [x for x in range(ox, ox + 32) if grid.walkable((x, z))]
        print(f"    {z:>3} {row}  {spans(walk)}")


def geometry_report(grid, tower):
    print("\nVerity Bluffs terrain, chunk by chunk")
    for map_id, ox, oz in grid.chunks:
        draw(grid, map_id, ox, oz)

    print("\n  Straight column cuts of four tiles or fewer, summit warp -> Floaroma gate")
    walkable = grid.walkable_tiles()
    for x in range(grid.bounds[0], grid.bounds[2] + 1):
        column = {t for t in walkable if t[0] == x}
        if column and len(column) <= 4 and grid.cuts(SUMMIT_WARP, EAST_GATE, column):
            print(f"    x={x}: {len(column)} tiles, {tiles_text(column)}")
    cut = min_vertex_cut(grid, SUMMIT_WARP, EAST_GATE)
    print(f"\n  Minimum vertex cut, summit -> gate: {cut} tiles. No barrier anywhere on the "
          "route can be\n  narrower than that, straight or staggered.")
    for name, tiles in (("summit stairwell (MAP_682)", SUMMIT_NECK),
                        ("limestone bridge x=79 (MAP_683)", LIMESTONE_BRIDGE),
                        ("timber brook bridge x=118 (MAP_684)", TIMBER_BRIDGE)):
        here = grid.bfs(SUMMIT_WARP, tiles)
        middle = sorted(tiles)[len(tiles) // 2]
        print(f"    {name}: {tiles_text(tiles)} - seals={EAST_GATE not in here}, "
              f"{len(here)} tiles west of it, removing {middle} "
              f"reopens={grid.distance(SUMMIT_WARP, EAST_GATE, tiles - {middle}) is not None}")
    print("  Recommendation: the Scene 2.5 trigger belongs on the summit stairwell, and the "
          "Resonator\n  rock belongs on the timber bridge at (118, 655) with flankers (118, 654) "
          "and (118, 656).\n  The limestone bridge works too, but it's four wide, so it needs a "
          "third flanker.")

    print("\nSpiral Tower interior")
    for map_id, ox, oz in tower.chunks:
        draw(tower, map_id, ox, oz)
    print(f"\n  Minimum vertex cut, Canalave warp -> summit warp: "
          f"{min_vertex_cut(tower, (15, 29), (15, 2))} tiles (the diagonal stair bends, which one\n"
          "  coord rectangle can't cover). Four-wide rectangles across the east arm do the job: "
          f"{tiles_text(TOWER_TREMOR)}\n  seals going up="
          f"{tower.cuts((15, 29), (15, 2), TOWER_TREMOR)}, coming down="
          f"{tower.cuts((15, 2), (15, 29), TOWER_TREMOR)}; z=17 x=25-28 seals both ways too.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--geometry", action="store_true",
                        help="print the terrain maps and chokepoint analysis, and skip the story checks")
    args = parser.parse_args()

    report = Report()
    grid = verity_bluffs_grid(report)
    tower = tower_grid(report)
    if grid is None or tower is None:
        return 1

    print("Verity Bluffs terrain")
    check_bluffs_terrain(report, grid)
    if args.geometry:
        geometry_report(grid, tower)
    else:
        print("\nSpiral Tower interior")
        check_tower(report, tower)
        print("\nVerity Bluffs events")
        events = check_events(report, grid, "verity_bluffs", SUMMIT_WARP)
        warps = {(w["x"], w["z"]) for w in events.get("warp_events", [])}
        report.check(SUMMIT_WARPS | EAST_GATES <= warps,
                     f"the summit and Floaroma warps are where the proofs expect them "
                     f"({tiles_text(SUMMIT_WARPS)} and {tiles_text(EAST_GATES)})",
                     f"verity_bluffs warps are {sorted(warps)}, not the summit and gate these "
                     "proofs start and end on")
        print("\nBFS proofs")
        check_summit_trigger(report, grid, events)
        check_rock(report, grid, events)
        print("\nDistortion World return and the old triggers")
        check_dw_return(report, grid, events)
        check_old_triggers(report)

    print(f"\n{len(report.failures)} failure(s), {len(report.warnings)} warning(s)")
    if report.failures:
        print("PENDING means the scene work hasn't landed that piece yet; FAIL means it's placed "
              "and wrong.")
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
