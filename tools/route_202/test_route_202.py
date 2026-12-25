#!/usr/bin/env python3
"""Checks Route 202's shipped chunk against its layout, its events and its neighbours. No game build needed.

  python3 tools/route_202/test_route_202.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_route_202 as R  # noqa: E402

B, L, T, mapdata, nsbmd = R.B, R.L, R.T, R.mapdata, R.nsbmd
FAILURES, CHECKS = [], 0


def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILURES.append(f"{name}: {detail}" if detail else name)


def main() -> int:
    packed, P, _ = R.build_route_202()
    shipped = (ROOT / R.DATA.format("014")).read_bytes()
    check("chunk_is_reproducible", packed == shipped, "run build_route_202.py")
    # The connector chunks and the shared ground belong to the city builders now, and set 006 is
    # shared by half the region, so nobody can claim it byte for byte. What this route can still
    # promise is that its own entries are in the set and haven't been repainted under it.
    import r202_v3_textures
    textures, palettes = r202_v3_textures.entries()
    shipped_set = r202_v3_textures.nsbtx.parse((ROOT / r202_v3_textures.SETS.format("006")).read_bytes())
    have_t = {t["name"]: t for t in shipped_set["textures"]}
    have_p = {p["name"]: p for p in shipped_set["palettes"]}
    for t in textures:
        check(f"texture_{t['name']}", t["name"] in have_t and all(have_t[t["name"]][k] == t[k] for k in ("data", "fmt", "w", "h", "c0")))
    for p in palettes:
        check(f"palette_{p['name']}", p["name"] in have_p and have_p[p["name"]]["colors"][:len(p["colors"])] == p["colors"])

    sec = mapdata.unpack(shipped)
    grid = mapdata.read_permissions(sec["permissions"])
    check("permissions_match_layout", grid == R.permission_grid(P))
    stock = mapdata.read_permissions(mapdata.unpack(R.git_chunk("014", R.BASE_REV))["permissions"])
    for z in (0, 1, 2, 30, 31):
        check(f"seam_row_{z}", [v & 0x8000 for v in grid[z]] == [v & 0x8000 for v in stock[z]])

    # What you stand on is what you see: collision height at the centre and quarter points of every walkable tile.
    bdhc, unit = mapdata.read_bdhc(sec["bdhc"]), mapdata.FX * mapdata.TILE
    for (x, z), v in P.items():
        if v in (L.B, L.R):
            continue
        for q in (.25, .5, .75):
            h = mapdata.height_at(bdhc, int((x + .5 - 16) * unit), int((z + q - 16) * unit), current=int(2 * unit))
            if v == L.M:
                want = B.BANK + B.deck_h(z + q)
            elif v == L.L:
                top, low = L.height(x + .5, z - .5), L.height(x + .5, z + 1.5)
                want = top + (low - top) * q
            else:
                want = L.surface(x + .5, z + q)
            check(f"height_{x}_{z}_{q}", h is not None and abs(h / unit - 1 - want) < .02, f"{h and h / unit - 1} != {want}")

    # The grass you see is the grass you can meet something in.
    mesh = nsbmd.model_to_mesh(nsbmd.parse_bmd(sec["model"])["models"][0], [5, 25])
    grass = {t for t, v in P.items() if v == L.G}
    painted = set()
    for me in mesh["meshes"]:
        if me["material"] == "nectgr_lm51":
            for f in me["quads"]:
                xs, zs = ([me["positions"][i][k] - o for i in f] for k, o in ((0, R.OX), (2, R.OZ)))
                painted |= {(x, z) for x in range(round(min(xs)), round(max(xs))) for z in range(round(min(zs)), round(max(zs)))}
    check("grass_matches_encounters", painted == grass, str(sorted(painted ^ grass)[:6]))
    check("grass_amount", 160 <= len(grass) <= 200, str(len(grass)))
    T.verify_trail(P, R.neighbour_permissions())

    # The route's promises, with everyone standing where the events put them.
    events = json.loads(R.EVENTS.read_text())
    where = {o["id"]: (o["x"] - R.OX, o["z"] - R.OZ) for o in events["object_events"]}
    solid = {t for n, t in where.items() if n != "LOCALID_COUNTERPART"}
    start, gate = (24, 31), (14, 0)
    walk = L.bfs(P, start, solid)
    check("gate_reachable", gate in walk)
    check("terrace_reachable", {(20, 7), (24, 8)} <= walk)
    check("everyone_can_be_talked_to", all(any((x + a, z + b) in walk for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))) for x, z in solid))
    coord = events["coord_events"][0]
    trigger = {(coord["x"] - R.OX, coord["z"] - R.OZ + k) for k in range(coord["length"])}
    check("lesson_rows", trigger == {t for t, v in P.items() if v == L.T})
    check("lesson_cannot_be_skipped", gate not in L.bfs(P, start, solid | trigger))
    for band, rows in (("first", {t for t in grass if 14 <= t[0] <= 19}), ("second", {t for t in grass if t[0] <= 7 and t[1] >= 19})):
        check(f"{band}_grass_band_is_crossed", gate not in L.bfs(P, start, solid | rows))
    for o in events["object_events"]:
        if "trainer" not in o:
            continue
        x, z = where[o["id"]]
        dx, dz = {"DIR_SOUTH": (0, 1), "DIR_EAST": (1, 0)}[o["initial_dir"]]
        sight = {(x + dx * k, z + dz * k) for k in range(1, o["trainer"]["sight_range"] + 1)}
        check(o["id"] + "_sees_clear_ground", all(P[t] == L.W for t in sight), str(sight))
        check(o["id"] + "_pacing", (gate in L.bfs(P, start, solid | sight)) == (o["id"] == "LOCALID_LASS_NATALIE"))
    # Trainers bring something new: nobody fields a Pokemon that lives in the grass here or on a neighbouring route.
    local = set()
    for m in ("route_201", "route_202", "route_203", "route_204_south", "route_218", "route_219", "lake_verity"):
        local |= set(re.findall(r"SPECIES_\w+", (ROOT / f"res/field/maps/{m}/encounters.json").read_text()))
    fielded = [p["species"] for o in events["object_events"] if "trainer" in o
               for p in json.loads((ROOT / f"res/trainers/data/{o['trainer']['id'][8:].lower()}.json").read_text())["party"]]
    check("three_trainers_six_species", len(fielded) == len(set(fielded)) == 6, str(fielded))
    check("trainers_bring_new_species", not local & set(fielded), str(local & set(fielded)))
    check("hops_only_go_down", all(L.height(x + .5, z - .5) - L.height(x + .5, z + 1.5) == 1 for (x, z), v in P.items() if v == L.L))
    check("bridge_on_the_city_axis", B.CENTRE == 14.5 and (B.X0 + B.X1) / 2 == B.CENTRE)

    # Alice crosses open ground, and the travellers' homeward spots exist on this map.
    script = (ROOT / "res/field/maps/route_202/scripts.s").read_text()
    check("alice_path", all(P[t] in (L.W, L.G, L.T) for t in [(x, 27) for x in range(10, 20)] + [(18, z) for z in range(25, 30)] + [(24, z) for z in range(26, 32)]))
    for who, x, z in re.findall(r"SetObjectEventPos (LOCALID_\w+), (\d+), (\d+)", script):
        t = (int(x) - R.OX, int(z) - R.OZ)
        check(f"{who}_moved_spot", P.get(t) in (L.W, L.G), f"{t} is {P.get(t)}")

    for f in FAILURES:
        print("FAIL", f)
    print(f"{'FAIL' if FAILURES else 'PASS'} {CHECKS - len(FAILURES)}/{CHECKS} Route 202 checks")
    return bool(FAILURES)


if __name__ == "__main__":
    sys.exit(main())
