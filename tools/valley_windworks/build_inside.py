#!/usr/bin/env python3
"""Builds the inside of Valley Windworks: MAP_305, its own area data, texture set and prop sets.

  ~/.venvs/desmume/bin/python tools/valley_windworks/build_inside.py              # write everything
  ~/.venvs/desmume/bin/python tools/valley_windworks/build_inside.py --blockout   # the shape alone, without dressing
  ~/.venvs/desmume/bin/python tools/valley_windworks/build_inside.py --print      # floor plan, heights and story tiles
  ~/.venvs/desmume/bin/python tools/valley_windworks/build_inside.py --check      # shipped files match this source

The room has two floors over the crossing tiles, so collision is built a height at a time rather than a tile at a
time. The builder then walks its own plates with the engine's rule -- nearest plate, and a step of 1.25 tiles or
more refused -- and fails if any floor, story tile or height can't be reached.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("tools/valley_windworks", "tools/lake_verity", "tools/canalave")]
import inside_rooms  # noqa: E402
import kit  # noqa: E402
import mapdata  # noqa: E402
import plan  # noqa: E402
from build_canalave import merge_non_overlapping_bdhc, sloped_z_plate  # noqa: E402

DATA = ROOT / "res/field/mapmodels/data/map_data_305.bin"
TEXSET = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_087.nsbtx"
AREA = ROOT / "res/field/area_data/area_data_089.json"
PROP_SET = ROOT / "res/field/props/model_sets/prop_model_set_072.json"
PROP_TEX = ROOT / "res/field/props/texture_sets/prop_texture_set_072.nsbtx"
HEADER = ROOT / "res/field/maps/valley_windworks_building/header.json"
STAND = 1.0                              # drawn height 0 is one tile above the world's zero
LIMIT = 0x60000
MACHINES = {"generator", "cage", "pc_west", "pc_east"}      # story tiles a machine stands on, so the player faces them


def collision(p):
    """Permissions and plates. Plates go under every floor tile, blocked or not, because they're also how an object
    standing on that tile gets its height; the permission bit is what keeps the player out of a machine."""
    perms = [[inside_rooms.BLOCKED] * 32 for _ in range(32)]
    for (x, z) in p.levels:
        perms[z][x] = inside_rooms.BLOCKED if (x, z) in p.blocked else inside_rooms.FLOOR
    for (x, z), code in p.code.items():
        perms[z][x] = code
    plates = []
    for h in sorted({h for _r, h, _k in plan.FLOORS.values()}):
        grid = [[None] * 32 for _ in range(32)]
        for (x0, z0, x1, z1), fh, _k in plan.FLOORS.values():
            if fh == h:
                for x in range(x0, x1):
                    for z in range(z0, z1):
                        grid[z][x] = h + STAND
        plates += merge_non_overlapping_bdhc(grid, [])
    plates += [sloped_z_plate(float(x0), float(z0), float(x1), float(z1), a + STAND, b + STAND)
               for (x0, z0, x1, z1), _axis, a, b in plan.STAIRS]
    return perms, plates


def walk(p, perms, bdhc):
    """Walk the plates the way TerrainCollisionManager does.

    CalculateObjectHeight returns the plate nearest the object's current height, and GetVerticalDirection refuses
    the step outright when the result is 20 world units (1.25 tiles) or more away. Only a step that passes that
    test ever looks at the tile's permission bit. A tile with no plate reports world height 0, which is why the
    ground floor needs its blocked bits and the upper decks don't."""
    start = (*plan.IN["exit"], STAND)
    seen, todo, entries = {start}, deque([start]), set()
    control = {(x, z) for x in range(9, 22) for z in range(2, 8)}
    while todo:
        x, z, h = todo.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = x + dx, z + dz
            if not (0 <= a < 32 and 0 <= b < 32):
                continue
            cx, cz = mapdata.tile_centre(a, b)
            got = mapdata.height_at(bdhc, cx, cz, round(h * 16 * mapdata.FX))
            target = 0.0 if got is None else got / (16 * mapdata.FX)
            if abs(target - h) >= inside_rooms.DROPS or perms[b][a] & inside_rooms.BLOCKED:
                continue
            state = (a, b, round(target, 3))
            if (a, b) in control and (x, z) not in control:
                entries.add(((x, z, h), (a, b)))
            if state not in seen:
                seen.add(state)
                todo.append(state)
    return seen, entries


def verify(p, perms, bdhc):
    seen, entries = walk(p, perms, bdhc)
    got = {}
    for x, z, h in seen:
        got.setdefault((x, z), set()).add(round(h - STAND, 3))
    want = {t: {round(h, 3) for h in hs} for t, hs in p.levels.items() if t not in p.blocked}
    bad = {t: (sorted(want[t]), sorted(got.get(t, ()))) for t in want if got.get(t) != want[t]}
    assert not bad, f"floors the walk couldn't reach at the right height: {dict(list(bad.items())[:12])}"
    extra = sorted(set(got) - set(want))
    assert not extra, f"the walk got onto tiles that aren't floors: {extra[:12]}"
    crossing = {(x, z): sorted(got[x, z]) for x in (15, 16) for z in (11, 12)}
    assert all(v == [0.0, 3.0] for v in crossing.values()), crossing
    assert perms[plan.IN["exit"][1]][plan.IN["exit"][0]] == inside_rooms.MAT
    assert entries and all(a[0] == 22 and a[1] in (3, 4) and b[0] == 21 for a, b in entries), \
        f"the control room has another way in: {sorted(entries)}"
    for name, tile in plan.IN.items():
        tiles = tile if isinstance(tile, list) else [tile]
        for t in tiles:
            assert t in p.levels, (name, t, "isn't on a floor")
            if name in MACHINES:
                assert t in p.blocked, (name, "should block")
                assert any((t[0] + dx, t[1] + dz) in got for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))), (name, "can't be faced")
            else:
                assert t in got, (name, t, "can't be stood on")
    for x in range(9, 22):                   # the scripted walks in the control room don't route around furniture
        assert (x, 4) in got, f"the row from the shutter to the door is blocked at {(x, 4)}"
    for t in [(x, 5) for x in range(10, 14)] + [(12, 6), (18, 6), (21, 3), (21, 4)]:
        assert t in got, f"a scripted tile is blocked: {t}"
    for name in ("worker", "alice", "cyrus"):
        x, z = plan.IN[name]
        assert all((x + dx, z + dz) in got for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))), f"{name} has furniture beside them"
    return seen


def _register(path, entry, after=None):
    """A meson or .order file with our entry in it, whether or not somebody else got there first."""
    text = path.read_text()
    if after is None:                        # an .order file: one name to a line, ours last
        return text if entry in text.splitlines() else text.rstrip("\n") + "\n" + entry + "\n"
    if f"'{entry}'" in text:
        return text
    lines = text.splitlines(keepends=True)
    at = next(i for i, q in enumerate(lines) if f"'{after}'" in q)
    comma = lines[at].rstrip("\n").endswith(",")
    if not comma:
        lines[at] = lines[at].rstrip("\n") + ",\n"
    lines.insert(at + 1, f"    '{entry}'{',' if comma else ''}\n")
    return "".join(lines)


def registrations():
    field = ROOT / "res/field"
    pairs = [
        (field / "area_data/area_data.order", "area_data_089", None),
        (field / "area_data/meson.build", "area_data_089.json", "area_data_088.json"),
        (field / "mapmodels/texture_sets/map_texture_sets.order", "map_texture_set_087", None),
        (field / "mapmodels/texture_sets/meson.build", "map_texture_set_087.nsbtx", "map_texture_set_086.nsbtx"),
        (field / "props/model_sets/prop_model_sets.order", "prop_model_set_072", None),
        (field / "props/model_sets/meson.build", "prop_model_set_072.json", "prop_model_set_071.json"),
        (field / "props/texture_sets/prop_texture_sets.order", "prop_texture_set_072.nsbtx", None),
        (field / "props/texture_sets/meson.build", "prop_texture_set_072.nsbtx", "prop_texture_set_071.nsbtx"),
    ]
    return {path: _register(path, entry, after).encode() for path, entry, after in pairs}


def build(dressed=True):
    blob, defs, moving = kit.pack(inside_rooms.textures())
    p = inside_rooms.hangar(defs, dressed)
    perms, plates = collision(p)
    bdhc = mapdata.build_bdhc(plates)
    seen = verify(p, perms, bdhc)
    prop, props = inside_rooms.fan_prop(), []
    if prop is not None:
        x, z, y, _r = plan.FAN
        props.append({"model": prop["id"], "pos": [round((x - 16) * 65536), round((y + STAND) * 65536), round((z - 16) * 65536)],
                      "rot": [0, 0, 0], "scale": [4096] * 3, "dummy": [0, 0]})
    bmd = p.model("ww_305")
    assert len(bmd) <= LIMIT, len(bmd)
    header = json.loads(HEADER.read_text())
    header["areaData"] = "area_data_089"
    header["cameraType"] = "CAMERA_TYPE_CANALAVE_GYM"       # real perspective, steep enough for stacked decks
    prop_blob, _defs, _moving = kit.pack(prop["textures"] if prop else {})
    out = {
        DATA: mapdata.pack(mapdata.write_permissions(perms), mapdata.write_props(props), bmd, mapdata.write_bdhc(bdhc)),
        TEXSET: blob,
        kit.ANIMATIONS: kit.field_animations(moving, "ww_i"),
        AREA: (json.dumps({"mapPropSet": "prop_model_set_072", "mapTextureSet": "map_texture_set_087",
                           "lightingSet": "lighting_set_001", "dummy": 3}, indent=4) + "\n").encode(),
        PROP_SET: (json.dumps({"mapPropModels": [prop["name"]] if prop else []}, indent=4) + "\n").encode(),
        PROP_TEX: prop_blob,
        HEADER: (json.dumps(header, indent=2) + "\n").encode(),
        **registrations(),
    }
    p.seen, p.plates, p.tex_bytes, p.prop_bytes, p.model_bytes = seen, plates, sum(kit.nsbtx.vram_usage(kit.nsbtx.parse(blob))), \
        sum(kit.nsbtx.vram_usage(kit.nsbtx.parse(prop_blob))), len(bmd)
    return p, out


def show(p):
    mark = {}
    for name, tile in plan.IN.items():
        for t in tile if isinstance(tile, list) else [tile]:
            mark[t] = name[0].upper()
    print("    " + "".join(str(x // 10 or " ") for x in range(32)))
    print("    " + "".join(str(x % 10) for x in range(32)))
    for z in range(32):
        row = ""
        for x in range(32):
            hs = p.levels.get((x, z))
            row += mark.get((x, z)) or ("#" if (x, z) in p.blocked else " " if not hs else "X" if len(hs) > 1 else
                                         "/" if (x, z) in p.stair_tiles else str(int(hs[0])))
        if row.strip():
            print(f"{z:3d} {row}")
    print("digits are heights, / is a stair, X carries two floors, # blocks, letters are plan.IN:")
    print("  " + ", ".join(f"{k} {v}" for k, v in plan.IN.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--blockout", action="store_true")
    ap.add_argument("--print", action="store_true", dest="show")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    p, out = build(not a.blockout)
    if a.show:
        show(p)
    reached = {(x, z) for x, z, _h in p.seen}
    print(f"MAP_305: {p.triangles()} triangles, model {p.model_bytes} bytes, textures {p.tex_bytes} bytes "
          f"(+ {p.prop_bytes} in the prop set), {len(p.plates)} plates")
    print(f"the walk reached {len(reached)} tiles in {len(p.seen)} height states, crossing included at 0 and 3")
    if a.check:
        stale = [str(q.relative_to(ROOT)) for q, d in out.items() if not q.exists() or q.read_bytes() != d]
        assert not stale, f"out of date: {stale}"
        print("shipped files match the source")
    elif not a.show:
        for q, d in out.items():
            q.write_bytes(d)
        print("wrote", len(out), "files")


if __name__ == "__main__":
    main()
