#!/usr/bin/env python3
"""Checks for the Route 202 meadow shaping in meadow.py.

The interesting risks here aren't visual. Shaping grass moves encounter
tiles, so this test pins the things a screenshot can't show: the painted
grass and the encounter permissions stay the same set of tiles, no tile
changes whether it blocks the player, the seams and the hero bridge don't
move, Alice's five approach rows and both trainer sightlines stay usable,
and there's still no way north that avoids tall grass altogether.

Usage: python3 tools/route_202/test_meadow.py
"""
from __future__ import annotations

from collections import deque
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import build_route_202 as builder  # noqa: E402
import meadow  # noqa: E402

FAILURES: list[str] = []
CHECKS = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(f"{name}: {detail}" if detail else name)


def tiles_with(perms, value):
    return {(x, z) for z in range(32) for x in range(32) if perms[z][x] == value}


def reachable(perms, start, avoid_grass=False):
    """Walk the chunk the way the player can, including hopping south ledges."""
    seen = {start}
    queue = deque([start])
    while queue:
        x, z = queue.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = x + dx, z + dz
            if not (0 <= nx < 32 and 0 <= nz < 32):
                continue
            landing = (nx, nz)
            if perms[nz][nx] & 0x8000:
                if not (dz == 1 and perms[nz][nx] == builder.TILE_LEDGE_SOUTH and nz + 1 < 32):
                    continue
                landing = (nx, nz + 1)
                if perms[landing[1]][landing[0]] & 0x8000:
                    continue
            if landing in seen:
                continue
            if avoid_grass and perms[landing[1]][landing[0]] == meadow.TILE_TALL_GRASS:
                continue
            seen.add(landing)
            queue.append(landing)
    return seen


def components(tiles):
    remaining = set(tiles)
    found = []
    while remaining:
        queue = [remaining.pop()]
        patch = set(queue)
        while queue:
            x, z = queue.pop()
            for neighbour in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                if neighbour in remaining:
                    remaining.remove(neighbour)
                    patch.add(neighbour)
                    queue.append(neighbour)
        found.append(patch)
    return found


def main() -> int:
    unpacked = builder.mapdata.unpack(builder.git_stock_chunk())
    stock_perms = builder.mapdata.read_permissions(unpacked["permissions"])
    perms = [list(row) for row in stock_perms]
    model = builder.nsbmd.parse_bmd(unpacked["model"])
    stock_mesh = builder.nsbmd.model_to_mesh(model["models"][0], list(builder.ORIGIN))
    filtered, _ = builder.filter_stock_mesh_014(stock_mesh)
    untouched = copy.deepcopy(filtered)

    def mesh_tiles(doc, material):
        return meadow.mesh_tiles(meadow._find_mesh(doc, material))

    ground_before = mesh_tiles(filtered, meadow.TALL_GRASS_MAT) | mesh_tiles(filtered, meadow.LAWN_MAT)
    stats = meadow.shape_grass(filtered, perms)
    grass = tiles_with(perms, meadow.TILE_TALL_GRASS)

    # The seen grass is the encounter grass, and the two ground meshes still
    # cover exactly the ground they covered before, without overlapping.
    check("mesh_matches_perms", mesh_tiles(filtered, meadow.TALL_GRASS_MAT) == grass)
    lawn = mesh_tiles(filtered, meadow.LAWN_MAT)
    check("ground_coverage", grass | lawn == ground_before)
    check("ground_no_overlap", not grass & lawn)
    check("grass_count", (stats["grass_before"], stats["grass_after"]) == (252, 238), str(stats))

    # Nothing else in the model was rewritten.
    def others(doc):
        return [m for m in doc["meshes"]
                if m["material"] not in (meadow.TALL_GRASS_MAT, meadow.LAWN_MAT)]
    check("other_meshes_untouched", others(filtered) == others(untouched))
    check("materials_untouched", filtered["materials"] == untouched["materials"])
    for material in (meadow.TALL_GRASS_MAT, meadow.LAWN_MAT):
        mesh = meadow._find_mesh(filtered, material)
        check(f"{material}_vertex_arrays",
              len(mesh["positions"]) == len(mesh["positions_local"]) == len(mesh["uvs"])
              == len(mesh["normals"]) == len(mesh["colors"]))
        check(f"{material}_quad_budget", len(mesh["quads"]) <= 140, str(len(mesh["quads"])))

    # Collision is exactly what it was: the shaping only trades 0x0000 for
    # 0x0002, on the tiles it says it does.
    def blocked(p):
        return {(x, z) for z in range(32) for x in range(32) if p[z][x] & 0x8000}
    check("collision_unchanged", blocked(perms) == blocked(stock_perms))
    changed = {(x, z) for z in range(32) for x in range(32) if perms[z][x] != stock_perms[z][x]}
    check("only_declared_tiles_changed", changed == meadow.GRASS_ADD | meadow.GRASS_REMOVE,
          str(sorted(changed ^ (meadow.GRASS_ADD | meadow.GRASS_REMOVE))))
    for lz in (0, 1, 2, 29, 30, 31):
        check(f"seam_row_{lz}", perms[lz] == stock_perms[lz])
    check("east_seam", [perms[z][31] for z in range(32)] == [stock_perms[z][31] for z in range(32)])
    check("hero_bridge_untouched", not changed & meadow.HERO_BRIDGE)
    check("no_grass_in_hero_bridge", not grass & meadow.HERO_BRIDGE)

    # The same five patches, each still substantial, with no orphaned tuft.
    patches = components(grass)
    check("five_patches", sorted(len(p) for p in patches) == [22, 26, 35, 56, 99],
          str(sorted(len(p) for p in patches)))
    lonely = [t for t in grass
              if sum((t[0] + dx, t[1] + dz) in grass for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))) < 2]
    # The entry patch's southeast seam corner is the one exception: the seam
    # row can't move, and the bite above it is what keeps the east edge from
    # running straight into the treeline.
    check("no_singleton_tufts", lonely == [(19, 29)], str(lonely))

    # Tall grass is still mandatory. A player who avoids it entirely gets no
    # further than the ledge footings above the southeast clearing, while a
    # player who walks through it reaches the north gate, the northern
    # clearing and the glade inside the east patch.
    dry = reachable(perms, (22, 31), avoid_grass=True)
    check("grass_still_mandatory", min(z for _, z in dry) == 24,
          f"grass-free walk reached lz {min(z for _, z in dry)}")
    full = reachable(perms, (22, 31))
    for name, tile in [("north_gate", (14, 0)), ("northern_clearing", (26, 8)),
                       ("east_glade", (27, 14)), ("potion_notch", (2, 6)),
                       ("central_meadow", (10, 18))]:
        check(f"reachable_{name}", tile in full)
    check("reachable_unchanged", full == reachable(stock_perms, (22, 31)))

    # Events, sightlines and Alice's scene, read from the map data rather than
    # trusted from meadow.py's constants.
    events = json.loads((ROOT / "res/field/maps/route_202/events.json").read_text())
    for obj in events["object_events"]:
        lx, lz = obj["x"] - meadow.OX, obj["z"] - meadow.OZ
        check(f"event_walkable_{obj['id']}", not perms[lz][lx] & 0x8000)
        if obj.get("trainer_type") == "TRAINER_TYPE_NORMAL":
            sightline = {(lx, lz + dz) for dz in range(obj["trainer"]["sight_range"] + 1)}
            check(f"sightline_clear_{obj['id']}",
                  all(perms[z][x] == meadow.TILE_WALKABLE for x, z in sightline), str(sightline))
            check(f"sightline_reserved_{obj['id']}", sightline <= meadow.TRAINER_SIGHTLINES)
    coord = events["coord_events"][0]
    trigger = {(coord["x"] - meadow.OX, coord["z"] - meadow.OZ + dz)
               for dz in range(coord["length"])}
    check("five_approach_rows", trigger == {(20, lz) for lz in range(25, 30)}, str(trigger))
    check("trigger_clear", all(perms[z][x] == meadow.TILE_WALKABLE for x, z in trigger))
    check("trigger_reserved", trigger <= meadow.SCRIPTED_TILES)
    # Alice waits west of the patch, crosses it along lz 27, and can meet the
    # player on every approach row.
    check("alice_waits_clear", perms[27][10] == meadow.TILE_WALKABLE)
    check("alice_crosses_grass", all((x, 27) in grass for x in range(14, 20)))
    check("alice_rows_walkable",
          all(not perms[z][x] & 0x8000 for x, z in meadow.SCRIPTED_TILES
              if 0 <= x < 32 and 0 <= z < 32))
    check("pokeradar_patch", (26, 17) in grass and (26, 18) in grass)

    # Flowers: flat decals on plain lawn, off every reserved tile, and they
    # give way to the trail.
    trail = {(8, 25), (24, 9), (10, 27), (13, 6)}
    mb = builder.MeshBuilder()
    result = meadow.add_meadow(mb, perms, trail)
    flowers = set(result["flower_tiles"])
    check("flowers_yield_to_trail", (8, 25) not in flowers and (8, 25) in result["flowers_skipped"])
    check("petals_yield_to_trail", result["petal_flecks"] == len(meadow.PETAL_FLECKS) - 1)
    check("flowers_off_reserved", not flowers & (meadow.SCRIPTED_TILES | meadow.HERO_BRIDGE
                                                 | meadow.SEAM_TILES | meadow.STOCK_FLOWER_TILES | trail))
    check("flowers_on_plain_lawn",
          all(perms[z][x] == meadow.TILE_WALKABLE for x, z in flowers))
    check("flower_materials", set(mb.meshes) == {meadow.FLOWER_MAT, meadow.PETAL_MAT},
          str(set(mb.meshes)))
    painted_flowers = set()
    for material, mesh in mb.meshes.items():
        for quad in mesh["quads"]:
            pts = [mesh["positions"][i] for i in quad]
            check(f"{material}_flat_and_low", len({p[1] for p in pts}) == 1 and 0 < pts[0][1] <= 0.03,
                  str(pts))
            if material == meadow.FLOWER_MAT:
                xs = [p[0] - meadow.OX for p in pts]
                zs = [p[2] - meadow.OZ for p in pts]
                painted_flowers |= {(x, int(min(zs))) for x in range(int(min(xs)), int(max(xs)))}
    check("flower_geometry_matches", painted_flowers == flowers)

    # Test the shipped chunk too: the stock-only shaping checks above can't
    # catch a later trail, bank or permission edit undoing the result.
    import blossom_brook
    import r202_trail

    packed, grid, _, _ = builder.build_route_202()
    check("reproducible_map", packed == (ROOT / "res/field/mapmodels/data/map_data_014.bin").read_bytes())
    sections = builder.mapdata.unpack(packed)
    model = builder.nsbmd.parse_bmd(sections["model"])["models"][0]
    built = builder.nsbmd.model_to_mesh(model, list(builder.ORIGIN))
    check("shipped_grass", mesh_tiles(built, meadow.TALL_GRASS_MAT) == tiles_with(grid, meadow.TILE_TALL_GRASS) == grass)
    check("clear_deck", not r202_trail.build_trail_tiles(grid) & builder.UNDER_BRIDGE_TILES)
    check("stone_only_at_landings", r202_trail.build_cobble_approach_tiles(grid)
          == {(x, z) for x in range(13, 17) for z in (9, 13)})
    bdhc = builder.mapdata.read_bdhc(sections["bdhc"])
    unit = builder.mapdata.FX * builder.mapdata.TILE
    for x in range(13, 17):
        for step in range(13):
            z = 10 + step / 4
            height = builder.mapdata.height_at(bdhc, int((x + .5 - 16) * unit), int((z - 16) * unit))
            check(f"deck_height_{x}_{step}", height is not None and
                  abs(height / unit - 1 - blossom_brook._deck_y(z)) < .001)

    # After the lesson Alice leaves; other actors and items still occupy
    # their own tiles. Test each gate as an obstacle, including ledge jumps.
    occupied = {(o["x"] - meadow.OX, o["z"] - meadow.OZ) for o in events["object_events"]
                if o["id"] != "LOCALID_COUNTERPART"}
    def walk_without(excluded):
        test_grid = [row[:] for row in grid]
        for x, z in occupied | excluded:
            test_grid[z][x] = builder.TILE_BLOCKED
        return reachable(test_grid, (25, 31))

    gate = (14, 0)
    walk = walk_without(set())
    check("all_interactions", all(any((x + dx, z + dz) in walk for dx, dz in
          ((1, 0), (-1, 0), (0, 1), (0, -1))) for x, z in occupied))
    check("gate_via_bridge", gate in walk and builder.UNDER_BRIDGE_TILES <= walk)
    check("no_lesson_bypass", gate not in walk_without(trigger))
    check("no_grass_bypass", gate not in walk_without(grass))
    for obj in events["object_events"]:
        if "trainer" not in obj:
            continue
        sight = {(obj["x"] - meadow.OX, obj["z"] - meadow.OZ + dz)
                 for dz in range(1, obj["trainer"]["sight_range"] + 1)}
        check(obj["id"] + "_pacing", sight <= walk and
              (gate in walk_without(sight)) == (obj["id"] == "LOCALID_LASS_NATALIE"))

    # A second shaping pass should refuse rather than shape the shaping.
    try:
        meadow.shape_grass(filtered, perms)
        check("shape_grass_not_idempotent", False, "second call didn't raise")
    except ValueError:
        check("shape_grass_not_idempotent", True)

    print(f"grass {stats['grass_before']} -> {stats['grass_after']} tiles "
          f"({stats['grass_quads']} grass quads, {stats['lawn_quads']} lawn quads), "
          f"{len(flowers)} flower tiles, {result['petal_flecks']} petal flecks")
    if FAILURES:
        print(f"FAIL {len(FAILURES)}/{CHECKS}")
        for failure in FAILURES:
            print(f"  {failure}")
        return 1
    print(f"PASS {CHECKS} meadow checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
