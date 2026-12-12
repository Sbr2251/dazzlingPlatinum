"""Build, check and preview the nine Eterna Forest map models. Run from any directory."""

import argparse
import itertools
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELD = ROOT / "res/field"
DATA = FIELD / "mapmodels/data"
SET = FIELD / "mapmodels/texture_sets/map_texture_set_085.nsbtx"
EVENTS = FIELD / "maps/eterna_forest/events.json"
sys.path.insert(0, str(ROOT / "tools/canalave"))
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import mapdata
import nsbmd
import terrain as T
import woodland
from build_canalave import MeshBuilder, flat_plate


def rectangles(cells):
    """Merge equal neighbouring cells within one chunk, never across a seam."""
    used = set()
    for (x, z), value in cells.items():
        if (x, z) in used or value is None:
            continue
        u, v = x + 1, z + 1
        while (u, z) not in used and cells.get((u, z)) == value:
            u += 1
        while all((i, v) not in used and cells.get((i, v)) == value for i in range(x, u)):
            v += 1
        used.update((i, j) for j in range(z, v) for i in range(x, u))
        yield x, z, u, v, value


def collision(grid, ox, oz):
    perm = mapdata.write_permissions(
        [[T.PERMS.get(grid[ox + x, oz + z][0], T.BLOCK) for x in range(32)] for z in range(32)]
    )
    cells = {(x, z): 1 + grid[ox + x // 2, oz + z // 2][1] for z in range(64) for x in range(64)}
    plates = []
    for x, z, h in T.STAIRS:
        if not (ox <= x < ox + 32 and oz <= z < oz + 32):
            continue
        left, top = 2 * (x - ox), 2 * (z - oz) + 1
        assert left + 6 <= 64 and top + 8 <= 64
        for i in range(left, left + 6):
            for j in range(top, top + 8):
                cells[i, j] = None
        # y + z/2 is constant. End at the centres of the landing tiles.
        x0, z0, x1, z1, *_ = flat_plate(left / 2, top / 2, left / 2 + 3, top / 2 + 4, 0)
        normal = (0, 3664, 1832)
        d = -3664 * 16 * (h + 1) - 1832 * z0 // 4096
        plates.append((x0, z0, x1, z1, normal, d))
    plates.extend(flat_plate(x / 2, z / 2, u / 2, v / 2, h) for x, z, u, v, h in rectangles(cells))
    return perm, mapdata.write_bdhc(mapdata.build_bdhc(plates))


def flat(m, mat, x, z, u, v, h, uv=(0, 0, 1, 1)):
    a, b, c, d = uv
    m.quad(mat, (x, h, v), (u, h, v), (u, h, z), (x, h, z), [(a, d), (c, d), (c, b), (a, b)])


def wall(m, mat, a, b, lo, hi, width=1, depth=1):
    m.quad(
        mat,
        (a[0], hi, a[1]),
        (a[0], lo, a[1]),
        (b[0], lo, b[1]),
        (b[0], hi, b[1]),
        [(0, 0), (0, depth), (width, depth), (width, 0)],
    )


def solid(m, x, z, h, profile, side, cap, n=8):
    """Faceted tapered rings, with radial end grain on the upper face."""
    angles = [2 * math.pi * i / n for i in range(n + 1)]

    def ring(radius, height):
        return [(x + math.sin(a) * radius, h + height, z + math.cos(a) * radius) for a in angles]

    for (r0, y0), (r1, y1) in itertools.pairwise(profile):
        p, q = ring(r0, y0), ring(r1, y1)
        for i in range(n):
            m.quad(side, q[i], p[i], p[i + 1], q[i + 1], [(0, 0), (0, 1), (0.5, 1), (0.5, 0)])
    r, y = profile[-1]
    p = ring(r, y)
    for i in range(n):
        m.tri(
            cap,
            (x, h + y, z),
            p[i],
            p[i + 1],
            [(0.5, 0.5)] + [(0.5 + 0.495 * math.sin(a), 0.5 + 0.495 * math.cos(a)) for a in angles[i : i + 2]],
        )


# The 48 degree Gen 5 camera looks north. The highest point in screen
# space is the back edge of the upper card, including its backward tilt.
SIGHT_SLOPE = math.tan(math.radians(48))
CROWN_REACH = 2.38 + 0.82 * (0.44 + 0.95 * SIGHT_SLOPE)


def canopy_limit(grid, x, z, h, size):
    # Keep the view clear above the player's boots. Check across chunk
    # boundaries and allow for raised terrain under the tree.
    for distance in range(1, 7):
        for dx in (-1, 0, 1):
            kind, level = grid.get((x + dx, z - distance), ("forest", 0))
            if kind in T.PERMS:
                clearance = level - h + 0.28 + distance * SIGHT_SLOPE
                size = min(size, clearance / CROWN_REACH)
    return size


def tree(m, x, z, h, size, sun):
    # Top-lit diamond crowns, with a dark skirt and visible flared roots.
    w = size
    flat(m, "ef_root", x - w, z - w, x + w, z + w, h + 0.025)
    m.box("ef_bark", x - 0.19, h, z - 0.19, x + 0.19, h + 1.24 * size, z + 0.19)
    m.box("ef_bark", x - 0.32, h, z - 0.29, x + 0.32, h + 0.24, z + 0.29)
    for mat, y, r in [
        ("ef_oak", 1.39, 1.1),
        ("ef_crown", 1.94, 1.03),
        ("ef_sun" if sun else "ef_crown", 2.38, 0.82),
    ]:
        a, b = r * size, y * size + h
        m.quad(
            mat,
            (x - a, b - 0.44 * a, z + 0.95 * a),
            (x + a, b - 0.44 * a, z + 0.95 * a),
            (x + a, b + 0.44 * a, z - 0.95 * a),
            (x - a, b + 0.44 * a, z - 0.95 * a),
            [(0, 1), (1, 1), (1, 0), (0, 0)],
        )


def mushrooms(m, x, z, h, size):
    for dx, dz, s in [(0, 0, 0.78), (0.35, 0.2, 0.48), (-0.22, 0.29, 0.31)]:
        w = s * size
        px, pz = x + dx * size, z + dz * size
        m.box("ef_cap", px - w * 0.1, h, pz - w * 0.1, px + w * 0.1, h + w * 0.8, pz + w * 0.1)
        solid(m, px, pz, h, [(0.45 * w, 0.64 * w), (0.38 * w, 0.86 * w), (0.22 * w, w)], "ef_stone", "ef_cap", 6)


def hollow_log(m, x, z, h):
    # South-facing cross section. The inset cap leaves an octagonal hollow.
    for i in range(8):
        a, b = i * math.pi / 4, (i + 1) * math.pi / 4

        def p(t, r, d):
            return (x + 1 + math.sin(t) * r, h + 0.69 + math.cos(t) * r, z + d)

        m.quad("ef_log", p(a, 1, 4), p(b, 1, 4), p(b, 1, 0), p(a, 1, 0), [(0, 2), (1, 2), (1, 0), (0, 0)])
        m.quad(
            "ef_rings",
            p(a, 1, 4),
            p(a, 0.69, 4),
            p(b, 0.69, 4),
            p(b, 1, 4),
            [(0, 0), (0, 0.4), (0.5, 0.4), (0.5, 0)],
        )
        m.tri("ef_dark", p(a, 0, 3.8), p(b, 0.7, 4), p(a, 0.7, 4), [(0.5, 0.5), (0.75, 0.5), (0.5, 0.75)])
    mushrooms(m, x + 0.67, z + 1.35, h + 1.6, 0.79)


def bridge(m, x, z, u, v, h):
    u, v = u + 1, v + 1
    flat(m, "ef_plank", x, z, u, v, h, (0, 0, (u - x) / 4, 1))
    wall(m, "ef_bark", (x, v), (u, v), h - 0.22, h, (u - x) / 3, 0.3)
    for side in (z + 0.06, v - 0.06):
        m.box("ef_bark", x, h + 0.49, side - 0.05, u, h + 0.61, side + 0.05)
        for px in range(x, u + 1, 2):
            m.box("ef_bark", px - 0.1, h - 0.64, side - 0.1, px + 0.1, h + 0.8, side + 0.1)
            flat(m, "ef_rings", px - 0.11, side - 0.11, px + 0.11, side + 0.11, h + 0.81)


def scenery(m, grid, ox, oz):
    owns = lambda x, z: ox <= x < ox + 32 and oz <= z < oz + 32
    for x, z, u, v, h in T.BRIDGES:
        if owns(x, z):
            bridge(m, x, z, u, v, h)
    for x, z, u in T.FALLS:
        if not owns(x, z):
            continue
        h = T.terrace(z) - 0.5
        wall(m, "ef_falls", (x, z + 0.035), (u + 1, z + 0.035), h, T.terrace(z - 1) - 0.48)
        flat(m, "ef_foam", x - 0.12, z, u + 1.12, z + 1.78, h + 0.04, (0, 0, 2, 1))
        flat(m, "ef_eddy", x, z, u + 1, z + 2.25, h + 0.025)
    for x, z, r in T.STUMPS:
        if owns(x, z):
            h = grid[x, z][1]
            for i in range(r):
                cx, cz = x + r / 2 + 0.12 * i, z + r / 2 - 0.35 * i
                w = r * 0.48 - i * 0.17
                solid(m, cx, cz, h + i * 0.89, [(w, 0), (w * 0.88, 0.9)], "ef_log", "ef_rings")
            mushrooms(m, x + 0.28, z + r - 0.3, h, 0.91)
    for x, z in T.LOGS:
        if owns(x, z):
            hollow_log(m, x, z, grid[x, z][1])
    # Red-brown boulder piles, shelf fungus and waterlogged stumps.
    for x, z in T.ROCKS:
        if owns(x, z):
            h = grid[x, z][1]
            r = 0.68 + 0.08 * ((x * 13 + z) % 5)
            solid(
                m,
                x + 0.5,
                z + 0.5,
                h,
                [(0.62, 0), (0.64, 0.46 * r), (0.46, 1.19 * r), (0.21, 1.54 * r)],
                "ef_stone",
                "ef_stone",
                7,
            )
            if (x + z) % 2:
                mushrooms(m, x + 0.27, z + 1, h, 0.83)
    for x, z in [(45, 37), (47, 45), (46, 53), (45, 58), (47, 66), (46, 75), (46, 85)]:
        if owns(x, z):
            assert grid[x, z][0] == "river"
            flat(m, "ef_ripple", x - 0.23, z - 0.23, x + 1.23, z + 1.23, grid[x, z][1] + 0.026)
            solid(m, x + 0.5, z + 0.5, grid[x, z][1], [(0.44, 0), (0.38, 0.29)], "ef_bark", "ef_rings")


def model_for(grid, cell, defs):
    ox, oz = (32 * i for i in cell)
    m = MeshBuilder()
    rng = random.Random(2181 + ox * 10 + oz)
    cells = {(x, z): grid[x, z] for z in range(oz, oz + 32) for x in range(ox, ox + 32)}
    base = {
        "brush": "ef_brush",
        "river": "ef_stream",
        "forest": "ef_shade",
        "grove": "ef_sod",
        "bridge": "ef_stream",
        "stairs": "ef_plank",
        "house": "ef_shade",
    }
    for x, z, u, v, (kind, h) in rectangles(cells):
        tex = base.get(kind, "ef_sod")
        scale = 1 if kind == "brush" else 0.25
        flat(
            m, tex, x, z, u, v, h - (0.5 if kind == "bridge" else 0), (x * scale, z * scale, u * scale, v * scale)
        )
    for (x, z), (kind, h) in cells.items():
        # Close all height transitions, including chunk boundaries.
        for p, a, b in [
            ((x, z + 1), (x, z + 1), (x + 1, z + 1)),
            ((x + 1, z), (x + 1, z + 1), (x + 1, z)),
            ((x - 1, z), (x, z), (x, z + 1)),
            ((x, z - 1), (x + 1, z), (x, z)),
        ]:
            if p not in grid:
                continue
            other, lo = grid[p]
            low = lo - 0.5 if other == "bridge" else lo
            high = h - 0.5 if kind == "bridge" else h
            if high <= low:
                continue
            if kind == "river" and other == "river":
                continue
            stair = "stairs" in (kind, other)
            wall(m, "ef_bark" if stair else "ef_cliff", a, b, low, high, 0.5, min(1, (high - low) * 0.55))
        if kind in ("forest", "grove"):
            # Far canopy uses a staggered two-tile lattice. Draw smaller
            # crowns at the south edge so the player stays in view.
            if x % 2 == (z // 2) % 2 and z % 2 == 0:
                margin = any(grid.get(p, ("forest",))[0] not in ("forest", "grove") for p in T.adjacent((x, z)))
                if margin and rng.random() < 0.2:
                    mushrooms(m, x + 0.48, z + 0.48, h, 1.25)
                else:
                    size = (1.02 if margin else 1.37) * rng.uniform(0.92, 1.09)
                    sun = rng.random() < 0.6
                    size = canopy_limit(grid, x, z, h, size)
                    if size < 0.32:
                        # Raised shelves immediately south of the trail.
                        mushrooms(m, x + 0.5, z + 0.65, h, 0.48)
                    else:
                        tree(m, x + 0.52, z + 0.55, h, size, sun)
        elif kind == "grass" and rng.random() < 0.14:
            flat(m, "ef_leaf", x, z, x + 1, z + 1, h + 0.018, (0, 0, 0.5, 0.5))
        elif kind == "brush":
            for dz in (0.39, 0.89):
                dz += 0.04 * ((x * 31 + z * 13) % 5 - 2)
                a, b = (0, 1) if (3 * x + z) % 5 < 3 else (1, 0)
                m.quad(
                    "ef_tips",
                    (x, h, z + dz),
                    (x + 1, h, z + dz),
                    (x + 1, h + 0.43, z + dz - 0.27),
                    (x, h + 0.43, z + dz - 0.27),
                    [(a, 1), (b, 1), (b, 0), (a, 0)],
                )
        elif kind in ("south", "east"):
            # The two threshold arrows show the direction of the route.
            dx, dz = (1, 0) if kind == "east" else (0, 1)
            for offset in (0.31, 0.63):
                cx, cz = x + 0.5 + dx * (offset - 0.5), z + 0.5 + dz * (offset - 0.5)
                m.tri(
                    "ef_cap",
                    (cx + dx * 0.21, h + 0.02, cz + dz * 0.21),
                    (cx + dz * 0.3, h + 0.02, cz - dx * 0.3),
                    (cx - dz * 0.3, h + 0.02, cz + dx * 0.3),
                    [(0, 0), (0, 0.3), (0.3, 0)],
                )
    scenery(m, grid, ox, oz)
    mesh = {"name": "Eterna", "materials": defs, "meshes": list(m.meshes.values())}
    return nsbmd.build_bmd([nsbmd.mesh_to_model(mesh, cell)])


def events_for(grid):
    events = json.loads(EVENTS.read_text())
    for obj in events["object_events"]:
        name = obj["id"].removeprefix("LOCALID_")
        if name in T.MOVES:
            x, z = T.MOVES[name]
            h = grid[x, z][1]
            obj.update(x=x, z=z, y=h + 1 if h else 0)
    return events


def validate_registration():
    header = json.loads(EVENTS.with_name("header.json").read_text())
    assert header["mapGroup"] == "EternaForest" and header["areaData"] == "area_data_087"
    assert header["weather"] == "OVERWORLD_WEATHER_CLEAR", (
        "Legacy forest weather adds white fog and a canopy overlay"
    )
    groups = json.loads((FIELD / "maps/groups.json").read_text())
    group = next(g for g in groups if g["id"] == header["mapGroup"])
    for cid, (x, z) in T.CHUNKS.items():
        assert group["maps"][z][x] == f"MAP_{cid}"
    area = FIELD / "area_data" / (header["areaData"] + ".json")
    config = json.loads(area.read_text())
    assert config["mapTextureSet"] == SET.stem and config["mapPropSet"] == "prop_model_set_050"
    for file, order, index in [(area, "area_data.order", 87), (SET, "map_texture_sets.order", 85)]:
        assert file.with_name(order).read_text().split()[index] == file.stem
        assert file.name in file.with_name("meson.build").read_text()


def validate_layout(grid, events):
    obstacles = {(o["x"], o["z"]): o for o in events["object_events"]}
    assert len(obstacles) == len(events["object_events"])

    def open_at(p):
        return not T.PERMS.get(grid[p][0], T.BLOCK) & T.BLOCK

    normal = T.walk(grid, obstacles)
    end = (86, 36)
    assert end in normal and (86, 37) in normal and (74, 16) not in normal
    for x, z, h in T.STAIRS:
        for i in range(x, x + 3):
            assert (i, z - 1) in normal and (i, z + 5) in normal
            assert grid[i, z - 1][1] == h and grid[i, z + 5][1] == h - 2
    for x, z, u, v, h in T.BRIDGES:
        assert all(not open_at((i, j)) for j in (z - 1, v + 1) for i in range(x, u + 1))
    assert end not in T.walk(grid, set(obstacles) | {(82, z) for z in range(34, 40)})
    west, north, _, south, _ = T.BRIDGES[0]
    assert end not in T.walk(grid, set(obstacles) | {(west, i) for i in range(north, south + 1)})
    cut = {p for p, o in obstacles.items() if o.get("script") == "FieldMoves_CutTree"}
    assert cut == {(74, 33), (75, 33), (77, 33), (41, 80), (41, 81)}
    for p in [(28, 83), (73, 33), (17, 66), (83, 39), (85, 39), (84, 38)]:
        assert p in obstacles
    assert (84, 37) in normal
    for tree in cut:
        single = T.walk(grid, set(obstacles) - {tree})
        if tree[1] == 33:
            assert (74, 16) in single and single[end] == normal[end]
        else:
            assert (74, 16) not in single and single[end] < normal[end]
    cleared = T.walk(grid, set(obstacles) - cut)
    assert (74, 16) in cleared and (80, 9) in cleared and cleared[end] < normal[end]
    for p, obj in obstacles.items():
        assert open_at(p), (p, obj["id"])
        h = grid[p][1]
        assert obj["y"] == (h + 1 if h else 0)
        access = cleared if obj["id"] == "LOCALID_ITEM_ETHER" else normal
        assert any(q in access and grid[q][1] == grid[p][1] for q in T.adjacent(p)), p
        if "trainer" in obj:
            dx, dz = {"DIR_EAST": (1, 0), "DIR_WEST": (-1, 0), "DIR_NORTH": (0, -1), "DIR_SOUTH": (0, 1)}[
                obj["initial_dir"]
            ]
            for k in range(1, obj["trainer"]["sight_range"] + 1):
                q = p[0] + dx * k, p[1] + dz * k
                assert open_at(q) and grid[q][1] == grid[p][1] and q not in obstacles, (p, q)
    assert {(w["x"], w["z"]) for w in events["warp_events"]} == set(T.WARPS)
    assert all((e["x"], e["z"]) in cleared for e in events["bg_events"])
    assert [(e["x"], e["z"], e["width"], e["length"]) for e in events["coord_events"]] == [
        (28, 85, 2, 1),
        (28, 86, 2, 1),
        (82, 34, 1, 6),
    ]
    # Scripted movements. Preserve the return warp, including Ruth and Cyrus.
    for x, z, u, v in [
        (28, 83, 29, 86),
        (81, 34, 82, 39),
        (82, 36, 86, 37),
        (83, 37, 85, 39),
        (72, 33, 73, 35),
        (73, 35, 82, 35),
        (86, 37, 86, 37),
        (23, 79, 25, 81),
    ]:
        assert all(open_at((i, j)) and grid[i, j][1] == 0 for i in range(x, u + 1) for j in range(z, v + 1))
    assert (50, 60) in normal
    for p in grid:
        if open_at(p):
            for q in T.adjacent(p):
                if open_at(q):
                    assert abs(grid[p][1] - grid[q][1]) <= 0.5, (p, q)
    # The rift trio encloses one tile until the Arc 2 departure.
    absent = {p for p, o in obstacles.items() if "ARC2_" in o["id"]}
    after = T.walk(grid, set(obstacles) - cut - absent)
    stranded = [p for p in grid if open_at(p) and p not in after and p not in obstacles]
    assert not stranded, stranded[:12]
    print(
        "Gate-to-gate steps:",
        normal[end],
        "with Cut:",
        cleared[end],
        "grass:",
        Counter(k for k, h in grid.values())["brush"],
    )


def validate_chunk(blob, cell, grid, defs):
    sections = mapdata.unpack(blob)
    collision_grid = mapdata.read_permissions(sections["permissions"])
    heights = mapdata.read_bdhc(sections["bdhc"])
    ox, oz = (32 * i for i in cell)
    for z, row in enumerate(collision_grid):
        for x, perm in enumerate(row):
            k, h = grid[ox + x, oz + z]
            assert perm == T.PERMS.get(k, T.BLOCK)
            px, pz = mapdata.tile_centre(x, z)
            assert mapdata.height_at(heights, px, pz) == (1 + h) * 65536, (x, z, k, h)
            if k == "stairs":
                for offset in (-0.5, -0.25, 0.25, 0.5):
                    assert (
                        mapdata.height_at(heights, px, pz + round(offset * 65536))
                        == (1 + h - offset * 0.5) * 65536
                    )
    model = sections["model"]
    assert len(model) <= 0x40000 and len(sections["bdhc"]) <= 0x9000
    parsed = nsbmd.parse_bmd(model)["models"]
    assert nsbmd.build_bmd(parsed) == model
    sizes = {d["name"]: d["size"] for d in defs}
    # Decode GX display lists. Match each walkable tile to the material
    # and height of its rendered floor, including the separate bridge deck.
    floors = {}
    for part in nsbmd.model_to_mesh(parsed[0], cell)["meshes"]:
        mat = part["material"]
        if mat in ("ef_oak", "ef_crown", "ef_sun"):
            # Check the exported crown bounds against camera rays from
            # walkable tile centres, even if the trail is in another model.
            for face in part["quads"]:
                xs, ys, zs = zip(*(part["positions"][i] for i in face))
                for x in range(math.ceil(min(xs) - 0.5), math.floor(max(xs) - 0.5) + 1):
                    for z in range(math.floor(min(zs)) - 6, math.floor(min(zs)) + 1):
                        kind, level = grid.get((x, z), ("forest", 0))
                        if kind in T.PERMS:
                            ray = level + 0.4 + (min(zs) - z - 0.5) * SIGHT_SLOPE
                            assert max(ys) < ray, ("canopy hides player", x, z, mat)
        if mat not in ("ef_plank", "ef_brush", "ef_sod"):
            continue
        for face in part["quads"]:
            xs, ys, zs = zip(*(part["positions"][i] for i in face))
            assert min(ys) == max(ys)
            for x in range(int(min(xs)), int(max(xs))):
                for z in range(int(min(zs)), int(max(zs))):
                    assert (x, z) not in floors
                    floors[x, z] = mat, ys[0]
    for z in range(oz, oz + 32):
        for x in range(ox, ox + 32):
            k, h = grid[x, z]
            if k in T.PERMS:
                tex = {"stairs": "ef_plank", "bridge": "ef_plank", "brush": "ef_brush"}.get(k, "ef_sod")
                assert floors[x, z] == (tex, h), (x, z, k, h)
    for mat in parsed[0]["materials"]:
        assert mat["texture"] == mat["palette"]
        assert sizes[mat["texture"]] == [mat["orig_width"], mat["orig_height"]]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--preview", type=Path)
    args = ap.parse_args()
    validate_registration()
    grid = T.layout()
    events = events_for(grid)
    validate_layout(grid, events)
    atlas, defs = woodland.pack()
    files = {SET: atlas, EVENTS: (json.dumps(events, indent=4) + "\n").encode()}
    models = {}
    chateau_props = []
    for cid, cell in T.CHUNKS.items():
        path = DATA / f"map_data_{cid:03}.bin"
        # The original Old Chateau and its animated door are separate props.
        props = mapdata.unpack(path.read_bytes())["props"]
        assert [p["model"] for p in mapdata.read_props(props)] == ([147, 441] if cid == 340 else [])
        if cid == 340:
            chateau_props = mapdata.read_props(props)
        perm, bdhc = collision(grid, cell[0] * 32, cell[1] * 32)
        models[cid] = model_for(grid, cell, defs)
        files[path] = mapdata.pack(perm, props, models[cid], bdhc)
        print(cid, "model", len(models[cid]), "BDHC", len(bdhc))
        validate_chunk(files[path], cell, grid, defs)
    if args.write:
        for path, blob in files.items():
            path.write_bytes(blob)
    if args.check:
        for path, blob in files.items():
            assert path.read_bytes() == blob, path
    if args.preview:
        from preview import render_views

        render_views(models, atlas, args.preview, chateau_props)
    print("All checks passed")


if __name__ == "__main__":
    main()
