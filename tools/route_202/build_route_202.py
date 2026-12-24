#!/usr/bin/env python3
"""Build Route 202, "Blossom Brook, climbed and crossed".

One chunk (map_data_014, world x 160..191, z 800..831) on three levels:

  h 0  the hollow: Sandgem's side, Alice's lesson, the first grass band
  h 1  the plateau: wayside bench, Tristan, the brook and the bridge; it crests north of the bridge and runs down to Jubilife
  h 2  the terrace: optional, reached by steps from the east meadow, with the spring under the big blossom

  r202_layout.py             heights, permissions, encounter grass (run it for the map and the path checks)
  terrain.py            ground, cliffs, steps, trees, planting
  blossom_brook.py      banks, spring, falls, bridge, lanterns, petals
  r202_trail.py         the trail
  r202_v3_textures.py   appends the falls and blossom palette to area set 006

It also lays the trail's last tiles in Sandgem (map_data_007) and Jubilife (map_data_015), appended to those chunks' models without
touching anything else in them. Stock materials and tree models come from git at pinned revisions, so re-runs are identical.

  python3 tools/route_202/build_route_202.py [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools" / d) for d in ("route_202", "coronet_lava", "lake_verity", "canalave", "world_art")]

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
from build_canalave import MeshBuilder, merge_non_overlapping_bdhc, sloped_z_plate  # noqa: E402

import blossom_brook as B  # noqa: E402
import r202_layout as L  # noqa: E402
import r202_trail as T  # noqa: E402
import terrain as G  # noqa: E402

BASE_REV = "51dd1fdb2b"                                         # stock chunk 014
NEIGHBOUR_REV = "fa9f46eed97aa6a74b046d6573f7038faadeac51"      # Sandgem and Jubilife as they were before the trail reached them
DATA = "res/field/mapmodels/data/map_data_{}.bin"
EVENTS = ROOT / "res/field/maps/route_202/events.json"
ORIGIN = (5, 25)
OX, OZ = 160, 800
MAX_MAP_FILE_BYTES = 250_000
BDHC_BUFFER = 0x9000
CODES = {L.W: 0x0000, L.G: 0x0002, L.T: 0x0000, L.S: 0x0000, L.M: 0x0000, L.B: 0x8000, L.R: 0x8000, L.L: 0x803B}


def git_chunk(chunk, rev) -> bytes:
    return subprocess.check_output(["git", "show", f"{rev}:{DATA.format(chunk)}"], cwd=ROOT)


def _mat(name, size, cull="back", c0=False, lights=1):
    return {
        "name": name, "texture": name, "palette": f"{name}_pl", "size": size, "alpha": 31, "repeat": [True, True],
        "polygon_attr": {"lights": lights, "cull": cull, "fog": lights == 1, "alpha": 31, "polygon_id": 0},
        "tex_param": {"repeat_s": True, "repeat_t": True, "color0_transparent": c0},
    }


def route_materials():
    return [_mat("r202_bridge", [32, 32], "none"), _mat("r202_timber", [32, 32]), _mat("r202_petals", [32, 32], c0=True),
            _mat("r202_lantern", [32, 32], "none", lights=0)]


def neighbour_permissions():
    out = {}
    for chunk, dz in (("015", -32), ("007", 32)):
        grid = mapdata.read_permissions(mapdata.unpack(git_chunk(chunk, NEIGHBOUR_REV))["permissions"])
        out.update({(x, z + dz): grid[z][x] for z in range(32) for x in range(32)})
    return out


def permission_grid(P):
    return [[CODES[P[x, z]] for x in range(32)] for z in range(32)]


def collision_plates(P):
    """Flat plates plus true slopes: steps, crest, bridge, and every hop row, so a hop glides down instead of snapping."""
    grid = [[1.0 + L.height(x + .5, z + .5) for x in range(32)] for z in range(32)]
    slopes = []

    def slope(x0, x1, z0, z1, h0, h1):
        for z in range(z0, z1):
            for x in range(x0, x1):
                grid[z][x] = None
        slopes.append(sloped_z_plate(float(x0), float(z0), float(x1), float(z1), 1.0 + h0, 1.0 + h1))
    x0, x1, z0, z1 = L.STAIRS_W
    slope(x0, x1 + 1, z0, z1 + 1, 1.0, 0.0)
    x0, x1, z0, z1 = L.STAIRS_E
    slope(x0, x1 + 1, z0, z1 + 1, 2.0, 1.0)
    x0, x1, z0, z1 = L.RAMP
    slope(x0, x1 + 1, z0, z1 + 1, 0.0, 1.0)
    for (za, ha), (zb, hb) in zip(B.DECK, B.DECK[1:]):
        slope(int(B.X0), int(B.X1), int(za), int(zb), B.BANK + ha, B.BANK + hb)
    for z in range(32):
        x = 0
        while x < 32:
            if P[x, z] != L.L:
                x += 1
                continue
            e = x
            while e < 32 and P[e, z] == L.L:
                e += 1
            slope(x, e, z, z + 1, L.height(x + .5, z - .5), L.height(x + .5, z + 1.5))
            x = e
    return merge_non_overlapping_bdhc(grid, slopes)


def build_route_202():
    raw = git_chunk("014", BASE_REV)
    u = mapdata.unpack(raw)
    stock = nsbmd.model_to_mesh(nsbmd.parse_bmd(u["model"])["models"][0], list(ORIGIN))
    P = L.perms()
    T.verify_trail(P, neighbour_permissions())
    trail = T.build_trail_tiles(P)

    mb = MeshBuilder()
    F = G.Face(mb)
    G.add_ground(F, P, trail)
    G.add_cliffs(F, P)
    B.add_brook(F)
    T.add_trail(F)
    G.add_steps(F, 3, 6, 17, 19, 1.0, 0.0)
    G.add_steps(F, 27, 30, 10, 12, 2.0, 1.0)
    G.add_forest(F, stock)
    G.add_planting(F)
    add_wayside(F)

    known = {m["name"]: m for m in stock["materials"] + route_materials() + B.brook_materials()}
    doc = {"name": "map_data_014", "origin_tile": list(ORIGIN), "materials": [known[n] for n in mb.meshes], "meshes": list(mb.meshes.values())}
    bmd = nsbmd.build_bmd([nsbmd.mesh_to_model(doc, ORIGIN, name="map_data_014", pos_scale=0x40000)])

    bdhc = mapdata.write_bdhc(mapdata.build_bdhc(collision_plates(P)))
    assert len(bdhc) <= BDHC_BUFFER
    perms = permission_grid(P)
    packed = mapdata.pack(mapdata.write_permissions(perms), u["props"], bmd, bdhc)
    assert len(packed) <= MAX_MAP_FILE_BYTES, len(packed)
    stats = nsbmd.model_stats(nsbmd.parse_bmd(bmd)["models"][0])
    return packed, P, {"bytes": len(packed), "polygons": stats["polygons"], "materials": len(doc["materials"])}


def add_wayside(F):
    """The bench Alice mentions, facing the trail with the brook at its back, and one lantern each side of the bend."""
    x0, x1, z0, z1 = 11.15, 12.85, 15.12, 15.74
    for x in (x0 + .10, x1 - .22):
        F.box(G.TIMBER, x, 1.0, z0 + .04, x + .12, 1.34, z1 - .04, uv_scale=.5)
    F.box(G.TIMBER, x0, 1.34, z0 + .02, x1, 1.46, z1, uv_scale=.5)
    F.box(G.TIMBER, x0, 1.46, z0, x1, 1.86, z0 + .14, uv_scale=.5)
    for x in (x0, x1 - .12):
        F.box(G.TIMBER, x, 1.46, z0 + .14, x + .12, 1.62, z1 - .04, uv_scale=.5)
    B.add_lantern(F, 10.5, 1.0, 15.45)
    B.add_lantern(F, 16.5, 1.0, 18.5)
    for x, z in ((12.0, 15.6), (10.5, 15.5), (16.5, 18.55)):
        G.soft_shadow(F, x, 1.0, z, 1.15 if x == 12.0 else .42, .52 if x == 12.0 else .34)


def build_connector(chunk, chunk_xy, z0, z1):
    """Append the trail's tiles in a neighbouring chunk to its existing model."""
    import chunkedit
    ed = chunkedit.ChunkEdit(DATA.format(chunk), chunk_xy, NEIGHBOUR_REV)
    mb = MeshBuilder()
    T.add_trail(G.Face(mb), z0, z1, {T.DIRT_MAT: "r202_dirt", T.EDGE_MAT: "r202_dirtedge"})
    new = chunkedit.MeshBuilder()
    new.material("r202_dirt", "nsand", "sandset", (16, 16))
    new.material("r202_dirtedge", "nsandp", "nsandp", (32, 32))
    for me in mb.meshes.values():
        new.meshes[me["material"]].update(me)
    ed.add(new, {})
    return ed.pack(mapdata.read_permissions(ed.sec["permissions"]), ed.model_bytes())


def verify(P):
    occupied = {}
    events = json.loads(EVENTS.read_text())
    for o in events["object_events"]:
        occupied[o["id"]] = (o["x"] - OX, o["z"] - OZ)
    for name, t in occupied.items():
        assert P[t] in (L.W, L.T, L.G), f"{name} stands on {P[t]} at {t}"
    walk = L.bfs(P, (24, 31))
    assert {(14, 0), (14, 11), (24, 8), (20, 7), (10, 18)} <= walk
    assert not [t for t, v in P.items() if v in (L.W, L.G, L.S, L.M) and t not in walk]
    print(f"  [PASS] {len(walk)} walkable tiles, {sum(v == L.G for v in P.values())} encounter grass, {len(occupied)} events placed")


def main():
    ap = argparse.ArgumentParser(description="Build Route 202.")
    ap.add_argument("--dry-run", action="store_true", help="build and check without writing")
    args = ap.parse_args()
    packed, P, st = build_route_202()
    verify(P)
    out = {"014": packed, "007": build_connector("007", (5, 26), 32.0, 38.9), "015": build_connector("015", (5, 24), -2.02, 0.0)}
    for chunk, data in out.items():
        if not args.dry_run:
            (ROOT / DATA.format(chunk)).write_bytes(data)
        print(f"  [{'CHECK' if args.dry_run else 'WROTE'}] map_data_{chunk}: {len(data)} B")
    print(f"  {st}")


if __name__ == "__main__":
    main()
