#!/usr/bin/env python3
"""Standalone BFS solver and repo parity verifier for the DW Arc 1 seams puzzle.

Models the west wall (x = 11, z = 13..22, y = 5..2) of MAP_HEADER_DISTORTION_WORLD_ARC1_SEAMS:
* Entry on wall: (y=2, z=13) from floor ledge (12, 14).
* Exit off wall: (y=2, z=22) to floor ledge (12, 23).
* Fork trigger: (y > 1, z = 19) (Deino shadow cutscene).
* Sigil S (SET group 0 to 0, the blue rune): (y=4, z=20).
* Barrier B (group 0, BLOCKED when ON, SOLID when OFF, initial ON):
  two visible kind-23 land rocks plugging (y=2, z=20) and (y=2, z=21).
  Stepping on S dissolves them; the wall stone underneath is clean (the
  builder paints no socket decal there).

Wall controls (facing west wall -x):
* Left  = +z
* Right = -z
* Up    = +y
* Down  = -y

Usage:
  python3 tools/distortion_world/arc1_seams_solver.py
  python3 tools/distortion_world/arc1_seams_solver.py --check-repo
"""
import argparse
import ast
from collections import deque
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# West wall x=11, z=13..22 (columns h = z - 13), y=5..2 (rows v = 5 - y, top first).
WALL_ROWS = [
    "##########",  # y=5
    "#....#..##",  # y=4
    "..##.#.###",  # y=3
    "..##......",  # y=2
]

WALL_TILES = set()
HASH_TILES_Y2_TO_Y4 = set()
for _v, _row in enumerate(WALL_ROWS):
    _y = 5 - _v
    for _h, _ch in enumerate(_row):
        _z = 13 + _h
        if _ch != "#":
            WALL_TILES.add((_y, _z))
        elif 2 <= _y <= 4:
            HASH_TILES_Y2_TO_Y4.add((_y, _z))

ENTRY = (2, 13)
EXIT = (2, 22)
FORK_Z = 19
SIGIL = (4, 20)
BARRIER = {(2, 20), (2, 21)}
# Ghost props that draw the barrier, as (group, kind, x, y, z) tw_arc tiles.
# The tile offset is the point: DistWorldObstacleProp_AnimInit puts a prop
# origin at (16*x+8, 16*y+8, 16*z+8) + sPropInitialPosOffsetByKind (0,-32,-6
# for kind 23), the land-rock node/mesh spans y +16..+32, and the wall draws
# grid (gy, gz) at world y 16*gy+8..16*gy+24, z 16*(gz+1)..16*(gz+2). So
# (11, 3, gz+1) is the integer tile that puts the mesh on wall tile (2, gz):
# world y 40..56 exactly, z centred 6 units (the stock -6) off the face
# centre, x centred on the wall tile with its back in the wall. Kind 23 is
# PROP_KIND_LAND_ROCK (15 is ROTATED_PLATFORM_WEST); unlike the platform
# kinds it doesn't bob, it has the obstacle dissolve animation, and its cap
# uses s_land3, the rune's texture.
BARRIER_PROPS = {(2, 23, 11, 3, 21), (2, 23, 11, 3, 22)}

MOVES = (
    ("Left", 0, 1),   # +z
    ("Right", 0, -1), # -z
    ("Up", 1, 0),     # +y
    ("Down", -1, 0),  # -y
)


def transitions(state, sigil_enabled=True, y2_only=False, block_fork=False):
    """Yield (next_state, move_label) from state = (y, z, barrier_on)."""
    y, z, barrier_on = state
    if (y, z) == EXIT:
        return
    for label, dy, dz in MOVES:
        ny, nz = y + dy, z + dz
        if (ny, nz) not in WALL_TILES:
            continue
        if y2_only and ny != 2:
            continue
        if block_fork and nz == FORK_Z and ny > 1:
            continue
        if (ny, nz) in BARRIER and barrier_on:
            continue
        # SET 0: the rune dissolves the barrier and never raises it again.
        nbarrier = barrier_on and not (sigil_enabled and (ny, nz) == SIGIL)
        yield (ny, nz, nbarrier), label


def bfs(start, sigil_enabled=True, y2_only=False, block_fork=False, want_edges=False):
    """Uniform-cost BFS over wall states (y, z, barrier_on)."""
    dist = {start: 0}
    parent = {start: None}
    edges = {}
    q = deque([start])
    while q:
        st = q.popleft()
        succs = []
        for ns, label in transitions(
            st,
            sigil_enabled=sigil_enabled,
            y2_only=y2_only,
            block_fork=block_fork,
        ):
            succs.append(ns)
            if ns not in dist:
                dist[ns] = dist[st] + 1
                parent[ns] = (st, label)
                q.append(ns)
        if want_edges:
            edges[st] = succs
    return dist, parent, edges


def reconstruct(parent, goal_state):
    path = []
    st = goal_state
    while parent[st] is not None:
        prev, label = parent[st]
        path.append((prev, label, st))
        st = prev
    path.reverse()
    return path


def self_check():
    """Verify basic transition semantics."""
    # The barrier blocks while it is up (initial state) and passes once down.
    assert (2, 20, True) not in [
        ns for ns, _ in transitions((2, 19, True))
    ], "barrier must block when ON"
    assert (2, 20, False) in [
        ns for ns, _ in transitions((2, 19, False))
    ], "barrier tiles must be passable when OFF"
    # Sigil sets barrier_on False and never toggles it back up.
    assert (4, 20, False) in [
        ns for ns, _ in transitions((4, 19, True))
    ], "sigil must dissolve the barrier"
    assert (4, 20, False) in [
        ns for ns, _ in transitions((4, 19, False))
    ], "SET sigil must keep the barrier down"
    # Exit is absorbing.
    assert list(transitions((2, 22, False))) == []


def verify_puzzle():
    """Run BFS and prove all required Arc 1 seams puzzle properties."""
    self_check()
    start = (ENTRY[0], ENTRY[1], True)  # barrier starts up
    dist, parent, edges = bfs(start, want_edges=True)

    goal_states = [s for s in dist if (s[0], s[1]) == EXIT]
    assert goal_states, "exit (y=2, z=22) is unreachable"
    goal = min(goal_states, key=lambda s: dist[s])
    path = reconstruct(parent, goal)

    # 1. Unsolvable without pressing Sigil S (barrier_on=True cannot reach z=22).
    dist_nosigil, _, _ = bfs(start, sigil_enabled=False)
    assert not any(s[1] == EXIT[1] for s in dist_nosigil), (
        "puzzle must be unsolvable without pressing Sigil S"
    )

    # 2. Must climb vertically (cannot stay on y=2 alone).
    dist_y2, _, _ = bfs(start, y2_only=True)
    assert not any((s[0], s[1]) == EXIT for s in dist_y2), (
        "puzzle must require vertical climbing off y=2"
    )

    # 3. Every solution hits the Fork column z=19 (y > 1) before reaching Sigil S.
    dist_nofork, _, _ = bfs(start, block_fork=True)
    assert not any((s[0], s[1]) == SIGIL for s in dist_nofork), (
        "Sigil S must be unreachable without first hitting Fork column z=19 (y>1)"
    )

    # 4. Zero softlocks: from every reachable state, goal (y=2, z=22) is reachable.
    incoming = {}
    for src, succs in edges.items():
        for dst in succs:
            incoming.setdefault(dst, []).append(src)
    rev = {g for g in goal_states}
    q = deque(goal_states)
    while q:
        cur = q.popleft()
        for src in incoming.get(cur, ()):
            if src not in rev:
                rev.add(src)
                q.append(src)
    soft_locked = [s for s in dist if s not in rev]
    assert not soft_locked, f"soft-locked reachable states found: {soft_locked}"

    # Print summary and optimal path.
    moves = [lab for _, lab, _ in path]
    print(f"states explored: {len(dist)}")
    print(f"optimal wall steps (y=2,z=13 -> y=2,z=22): {dist[goal]}")
    print(f"optimal move sequence: {' '.join(moves)}")
    print("optimal path:")
    for i, (a, lab, b) in enumerate(path, 1):
        tags = []
        if (b[0], b[1]) == (2, FORK_Z) or (a[1] < FORK_Z and b[1] == FORK_Z):
            tags.append("FORK (z=19)")
        if (b[0], b[1]) == SIGIL:
            tags.append("SIGIL S (barrier dissolves)")
        if (b[0], b[1]) in BARRIER:
            tags.append("BARRIER B (cleared)")
        if (b[0], b[1]) == EXIT:
            tags.append("EXIT")
        tag_str = f"  <- {', '.join(tags)}" if tags else ""
        print(f"  {i:2d}. {lab:5s} ({a[0]}, {a[1]}) -> ({b[0]}, {b[1]}) [barrier={b[2]}]{tag_str}")
    print("assertions: PASS (unsolvable without S, requires climb, "
          "fork z=19 precedes S on all paths, 0 softlocks)")


def _extract_pairs(obj):
    """Recursively extract (y, z) integer pairs from nested lists/tuples/sets."""
    pairs = set()
    if isinstance(obj, (list, tuple, set)):
        if len(obj) == 2 and all(isinstance(v, int) for v in obj):
            pairs.add((obj[0], obj[1]))
        else:
            for item in obj:
                pairs |= _extract_pairs(item)
    return pairs


def _parse_json_spec(json_path):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    platforms = data.get("platforms", [])
    assert platforms, f"no platforms in {json_path}"
    rows = platforms[0].get("rows")
    assert rows == WALL_ROWS, (
        f"JSON wall rows mismatch:\n  expected: {WALL_ROWS}\n  got:      {rows}"
    )

    # Sigils
    sigils = data.get("sigils", [])
    assert len(sigils) == 1, f"expected 1 sigil in {json_path}, got {len(sigils)}"
    json_sigil = tuple(sigils[0]["tile"])
    assert sigils[0].get("set_value") == 0, (
        f"JSON sigil must SET the barrier to 0, got {sigils[0].get('set_value')}"
    )
    assert sigils[0].get("target_group") == 0

    # Barrier (the spec key is still "bridges": twarc.py's group metadata)
    bridges = data.get("bridges", [])
    assert len(bridges) == 1, f"expected 1 barrier group in {json_path}, got {len(bridges)}"
    json_barrier = {tuple(t) for t in bridges[0]["tiles"]}
    assert bridges[0].get("initial_on") == 1, (
        f"JSON barrier must start ON, got {bridges[0].get('initial_on')}"
    )
    assert bridges[0].get("ghost_prop_group") == 2

    # The rocks themselves, and their load-time visibility: 5 = stock B1F
    # group 0 (0x1) | barrier group 2 (1<<2). Anything less and the player
    # meets an invisible wall; that's the bug this layout replaced.
    props = {(pr["group"], pr["kind"], pr["x"], pr["y"], pr["z"])
             for pr in data.get("extra_ghost_props", [])}
    assert props == BARRIER_PROPS, f"JSON barrier props {props} != {BARRIER_PROPS}"
    assert data.get("ghost_default_visible") == 5, (
        f"ghost_default_visible must be 5 (groups 0 and 2), "
        f"got {data.get('ghost_default_visible')}"
    )

    return rows, json_sigil, json_barrier


def _eval_builder_expr(node, env):
    """Evaluate simple AST expressions in build_arc1_seams_map.py."""
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id]
    try:
        return ast.literal_eval(node)
    except Exception:
        return None


def _parse_builder_py(builder_path):
    with open(builder_path, "r", encoding="utf-8") as f:
        source = f.read()
    tree = ast.parse(source, filename=builder_path)

    env = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            val = _eval_builder_expr(node.value, env)
            if val is not None:
                env[node.targets[0].id] = val

    # Check if WALL_ROWS is defined in builder too.
    if "WALL_ROWS" in env:
        assert env["WALL_ROWS"] == WALL_ROWS, (
            f"builder WALL_ROWS mismatch: {env['WALL_ROWS']} != {WALL_ROWS}"
        )

    # The decal specs the builder actually paints: (tiles, texture, suffix)
    # triples. There must be exactly two -- s_land4 boulders and the s_land3
    # rune. A third spec, an s_land2 texture, or any decal on a barrier tile
    # would put the old black pit back under the rocks.
    specs = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Tuple) and len(node.elts) == 3:
            tex_val = _eval_builder_expr(node.elts[1], env)
            suf_val = _eval_builder_expr(node.elts[2], env)
            if not (isinstance(tex_val, str) and isinstance(suf_val, str)):
                continue
            tiles_node = node.elts[0]
            if isinstance(tiles_node, ast.List):  # [RUNE_TILE]
                tiles = set()
                for elt in tiles_node.elts:
                    tiles |= _extract_pairs(_eval_builder_expr(elt, env))
            else:
                tiles = _extract_pairs(_eval_builder_expr(tiles_node, env))
            specs.append((tiles, tex_val, suf_val))

    by_suffix = {suf: (tiles, tex) for tiles, tex, suf in specs}
    assert len(specs) == 2 and set(by_suffix) == {"boulder", "rune"}, (
        f"builder must paint only boulder + rune decals, got {sorted(by_suffix)}"
    )
    assert all(tex != "s_land2" for _, tex, _ in specs), "s_land2 socket decal is back"
    wall_decal_tiles, boulder_tex = by_suffix["boulder"]
    sigil_tiles, rune_tex = by_suffix["rune"]
    assert boulder_tex == "s_land4" and rune_tex == "s_land3", specs
    assert len(sigil_tiles) == 1, f"expected 1 sigil decal in {builder_path}, got {sigil_tiles}"
    painted = wall_decal_tiles | sigil_tiles
    assert not (painted & BARRIER), (
        f"barrier tiles must stay clean wall stone, but {sorted(painted & BARRIER)} have decals"
    )

    missing_decals = sorted(HASH_TILES_Y2_TO_Y4 - wall_decal_tiles)
    assert not missing_decals, (
        f"invisible wall tiles ('#' in y2..y4 without decal in {builder_path}): {missing_decals}"
    )
    assert len(wall_decal_tiles) == 12, f"expected 12 boulder decals, got {sorted(wall_decal_tiles)}"

    return next(iter(sigil_tiles)), wall_decal_tiles

def _strip_c_comments(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def _parse_c_table(c_path):
    with open(c_path, "r", encoding="utf-8") as f:
        src = _strip_c_comments(f.read())

    # Find barrier tiles array (DwPuzzleTile s...BarrierTiles[] = { ... };)
    barrier_match = re.search(
        r"DwPuzzleTile\s+\w*Barrier\w*\[\]\s*=\s*\{(.*?)\};",
        src,
        flags=re.DOTALL,
    )
    assert barrier_match, f"could not find Barrier DwPuzzleTile array in {c_path}"
    c_barrier = set()
    for m in re.finditer(
        r"\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,[^}]*DW_PUZZLE_SURFACE_WEST_WALL",
        barrier_match.group(1),
    ):
        x, y, z = int(m.group(1)), int(m.group(2)), int(m.group(3))
        assert x == 11, f"expected west wall x=11 for barrier tile, got x={x}"
        c_barrier.add((y, z))
    assert c_barrier, f"no barrier tiles parsed from {c_path}"

    # Find sigils array (DwPuzzleSigil s...Sigils[] = { ... };)
    sigil_match = re.search(
        r"DwPuzzleSigil\s+\w*Sigil\w*\[\]\s*=\s*\{(.*?)\};",
        src,
        flags=re.DOTALL,
    )
    assert sigil_match, f"could not find DwPuzzleSigil array in {c_path}"
    c_sigils = set()
    for m in re.finditer(
        r"\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*DW_PUZZLE_SIGIL_SET\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*DW_PUZZLE_SURFACE_WEST_WALL",
        sigil_match.group(1),
    ):
        x, y, z, target, set_value = (int(m.group(i)) for i in range(1, 6))
        assert x == 11, f"expected west wall x=11 for sigil tile, got x={x}"
        assert (target, set_value) == (0, 0), (
            f"C sigil must SET group 0 to 0 (dissolve), got target={target} setValue={set_value}"
        )
        c_sigils.add((y, z))
    assert len(c_sigils) == 1, f"expected 1 SET sigil in {c_path}, got {c_sigils}"

    # Group 0, in DwPuzzleGroup field order: the inverted barrier semantics.
    group_match = re.search(
        r"DwPuzzleGroup\s+\w*Groups\w*\[\]\s*=\s*\{(.*?)\};", src, flags=re.DOTALL
    )
    assert group_match, f"could not find DwPuzzleGroup array in {c_path}"
    rows = re.findall(
        r"\{\s*\w+\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*"
        r"(DW_PUZZLE_TILE_\w+)\s*,\s*(DW_PUZZLE_TILE_\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}",
        group_match.group(1),
    )
    assert rows == [("2", "2", "0", "0", "DW_PUZZLE_TILE_BLOCKED",
                     "DW_PUZZLE_TILE_SOLID", "1", "0")], (
        "C group 0 must be 2 tiles, ghost group 2, onState BLOCKED, "
        f"offState SOLID, initialOn 1; got {rows}"
    )

    return next(iter(c_sigils)), c_barrier


def verify_repo_parity():
    """Verify data parity across JSON, map builder decals, and C puzzle table."""
    json_path = os.path.join(ROOT, "tools", "distortion_world", "arc1_seams.json")
    builder_path = os.path.join(ROOT, "tools", "distortion_world", "build_arc1_seams_map.py")
    c_path = os.path.join(ROOT, "src", "overlay009", "dw_puzzle_arc1_seams.c")

    for p in (json_path, builder_path, c_path):
        assert os.path.exists(p), f"required repo file missing: {p}"

    _rows, json_sigil, json_barrier = _parse_json_spec(json_path)
    b_sigil, b_walls = _parse_builder_py(builder_path)
    c_sigil, c_barrier = _parse_c_table(c_path)

    assert json_sigil == SIGIL, f"JSON sigil {json_sigil} != spec {SIGIL}"
    assert b_sigil == SIGIL, f"builder sigil decal {b_sigil} != spec {SIGIL}"
    assert c_sigil == SIGIL, f"C table sigil {c_sigil} != spec {SIGIL}"

    assert json_barrier == BARRIER, f"JSON barrier {json_barrier} != spec {BARRIER}"
    assert c_barrier == BARRIER, f"C table barrier {c_barrier} != spec {BARRIER}"

    print(
        f"repo parity: PASS (wall rows match, {len(HASH_TILES_Y2_TO_Y4)}/{len(HASH_TILES_Y2_TO_Y4)} "
        f"y2..y4 '#' tiles have decals [total wall decals={len(b_walls)}], "
        f"sigil={SIGIL} SET 0, barrier={sorted(BARRIER)} initial ON/BLOCKED with "
        f"kind-23 rocks {sorted(BARRIER_PROPS)} visible at load (ghost_default_visible=5), "
        f"no s_land2 socket decal; JSON/builder/C match)"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-repo",
        action="store_true",
        help="Verify parity against arc1_seams.json, build_arc1_seams_map.py, and dw_puzzle_arc1_seams.c",
    )
    args = parser.parse_args()

    verify_puzzle()

    c_path = os.path.join(ROOT, "src", "overlay009", "dw_puzzle_arc1_seams.c")
    if args.check_repo or os.path.exists(c_path):
        verify_repo_parity()
    else:
        print("repo parity: skipped (dw_puzzle_arc1_seams.c not present; pass --check-repo to enforce)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
