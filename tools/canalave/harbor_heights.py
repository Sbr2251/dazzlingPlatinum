"""The three walkable terraces between the north bridge and Spiral Tower.

Imported by port_black2_canalave_bridge.py. Coordinates below are world tiles.
Facades, stairs, walls and all heights are authored in mesh space, one tile
below the field's collision height.
"""
from __future__ import annotations

from collections import deque
import json
import math
from pathlib import Path
import sys

import build_canalave as bc
import mapdata
import mistral
import nsbtx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/verity_bluffs"))
import build_gen5 as vb  # noqa: E402

QUAY, LANE, SUMMIT = 1.6, 3.1, 4.6
DOOR_X, DOOR_Z = 46, 676
# Stair west edge, north edge, high and low endpoints. Each rises over three rows.
STAIRS = ((56, 686, LANE, QUAY), (44, 680, SUMMIT, LANE))
# Inclusive rectangles. No back route from the west over the rival trigger.
WALKS = (
    (55, 689, 62, 689, QUAY), (55, 690, 60, 690, QUAY),
    (39, 683, 61, 685, LANE), (40, 686, 46, 686, LANE),
    (41, 677, 51, 679, SUMMIT),
)
BLUFF_TEXTURES = {
    "vb_sod", "vb_sandstone", "vb_cobble", "vb_compass", "vb_trunk",
    "vb_root", "vb_oak", "vb_crown", "vb_sun", "vb_maple_lo", "vb_maple_mid",
    "vb_maple_hi", "vb_fl_gold", "vb_fl_blue", "vb_fl_pink", "vb_bark",
    "vb_plank", "vb_plaster", "vb_roof", "vb_lamp", "vb_portal",
}


def extend_atlas(path):
    """Share the existing Bluffs art. Retain the order of all animated city textures."""
    city = nsbtx.parse(path.read_bytes())
    coast = nsbtx.parse(vb.OUT_TEXSET.read_bytes())
    for key in ("textures", "palettes"):
        city[key] = [a for a in city[key] if a["name"] not in BLUFF_TEXTURES | {"cn_slate"}]
        city[key].extend(a for a in coast[key] if a["name"] in BLUFF_TEXTURES)
        roof = next(a for a in coast[key] if a["name"] == "vb_roof")
        slate = dict(roof, name="cn_slate")
        if key == "palettes":
            # Preserve the ridge highlights and deep mortar in a blue slate variant.
            del slate["data"]
            slate["colors"] = [nsbtx.bgr555((c >> 16, (c >> 8) & 255, c & 255)) for c in (
                0x102040, 0x103058, 0x104878, 0x185098, 0x2068a8, 0x2880c0, 0x4898d8, 0x70b8e8,
                0x284060, 0x406080, 0x508098, 0x6898b0, 0x90b8d0, 0xb8d0e0, 0xd0e8f0, 0xe8f0f8,
            )]
        city[key].append(slate)
    mistral.add_materials(city)
    raw = nsbtx.build(city["textures"], city["palettes"])
    assert len(raw) < 160 * 1024
    print(f"Harbor atlas: {len(raw)} bytes")
    if path.read_bytes() != raw:
        path.write_bytes(raw)
    return {t["name"]: (t["w"], t["h"]) for t in city["textures"]}


def set_terrain(perms, grid, slopes):
    # Default blocked seawater would reflect NPCs and the player down the sheer
    # face of the wall. Give the headland and its retaining walls dry collision.
    for z in range(672, 691):
        for x in range(32, 64):
            if z <= 686 or (40 <= x <= 46 and z <= 688) or x >= 54:
                perms[z - 672][x - 32] = 0x8000
    for x0, z0, x1, z1, h in WALKS:
        for z in range(z0, z1 + 1):
            for x in range(x0, x1 + 1):
                perms[z - 672][x - 32] = 0
                grid[z - 672][x - 32] = h + 1
    for x, z, hi, lo in STAIRS:
        for j in range(z - 672, z - 669):
            for i in range(x - 32, x - 29):
                perms[j][i] = 0
                grid[j][i] = None
        slopes.append(bc.sloped_z_plate(x - 32, z - 672, x - 29, z - 669, hi + 1, lo + 1))
    for x in (DOOR_X, DOOR_X + 1):
        perms[DOOR_Z - 672][x - 32] = 0x006E
        grid[DOOR_Z - 672][x - 32] = SUMMIT + 1


def validate(perms, bdhc):
    events = json.loads((ROOT / "res/field/maps/canalave_city/events.json").read_text())
    doors = {(w["x"], w["z"]) for w in events["warp_events"] if w["z"] < 704}
    assert doors == {(DOOR_X, DOOR_Z), (DOOR_X + 1, DOOR_Z)} | mistral.DOORS
    open_tiles = {}
    for j, row in enumerate(perms):
        for i, perm in enumerate(row):
            if perm & 0x8000:
                continue
            pos = (i + 32, j + 672)
            assert (perm == 0x006E) == (pos in doors)
            open_tiles[pos] = mapdata.height_at(bdhc, *mapdata.tile_centre(i, j)) / 65536
    for x, z, hi, lo in STAIRS:
        for dx in range(3):
            for quarter in range(1, 12):
                px = (x + dx + 0.5 - 48) * 65536
                pz = (z + quarter / 4 - 688) * 65536
                h = mapdata.height_at(bdhc, int(px), int(pz)) / 65536
                assert abs(h - (hi + 1 + (lo - hi) * quarter / 12)) < 0.01
    start = (59, 703)
    seen = {start}
    queue = deque([start])
    while queue:
        x, z = queue.popleft()
        for p in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if p in open_tiles and p not in seen:
                assert abs(open_tiles[p] - open_tiles[x, z]) < 0.51, (x, z, p)
                seen.add(p)
                queue.append(p)
    assert seen == open_tiles.keys()
    for e in events["object_events"] + events["bg_events"]:
        if e["z"] >= 704:
            continue
        if "graphics_id" in e:
            assert (e["x"], e["z"]) in open_tiles
        else:
            assert (e["x"], e["z"]) not in open_tiles
        assert round(open_tiles[e["x"], e["z"] + (1 if "graphics_id" not in e else 0)]) == e["y"]
    print(f"All {len(seen)} north harbor tiles connected, all tower and yacht portals reachable")


def building(m, x, front, y, half, roof, shop=False):
    """Gabled stone houses, plus a narrow shop with a striped canvas sunshade."""
    left, right = x - half, x + half
    rear = front - 2.9
    ridge = front - 1.4
    eave = y + (2.15 if shop else 2.92)
    m.flat("cn_stone", left - .12, front, right + .12, front + .26, y + .025, (0, 0, half, .16))
    m.box("vb_sandstone", left - .09, y, rear, right + .09, y + .36, front + .09, 2, .25)
    m.box("vb_plaster", left, y + .34, rear, right, eave, front, 2, 1.5)
    m.box("vb_bark", left - .2, eave - .13, rear, right + .2, eave, front + .24, 2, .2)
    peak = eave + 1.24
    # Hip the ends to give the roofs readable side planes at the bridge camera angle.
    for z in (front + .31, rear - .29):
        m.quad(roof, (left + .5, peak, ridge), (left - .27, eave, z),
               (right + .27, eave, z), (right - .5, peak, ridge),
               [(.38, 0), (0, 1.36), (2 * half, 1.36), (2 * half - .38, 0)])
    for x0, x1 in ((left - .27, left + .5), (right + .27, right - .5)):
        m.tri(roof, (x0, eave, rear - .29), (x0, eave, front + .31), (x1, peak, ridge),
              [(0, 1.1), (2, 1.1), (1, 0)])
    m.box(roof, left + .41, peak - .09, ridge - .1, right - .41, peak + .09, ridge + .1, 2.2, .18)
    if not shop:
        m.box("vb_sandstone", right - 1.02, peak - .75, ridge - .46, right - .47, peak + .37, ridge + .10)
        m.box("vb_sandstone", right - 1.1, peak + .37, ridge - .54, right - .39, peak + .54, ridge + .18)
        m.flat("vb_portal", right - .95, ridge - .40, right - .54, ridge, peak + .55)
    door = x + 1.02 if shop else x
    m.box("vb_bark", door - .56, y, front, door + .56, y + 1.50, front + .13, .5, .8)
    m.box("cn_slate" if roof == "cn_slate" else "vb_plank", door - .44, y + .05, front + .12, door + .44, y + 1.38, front + .17, .64, .78)
    m.box("vb_sandstone", door - .72, y, front + .12, door + .72, y + .12, front + .42, .7, .2)
    m.box("vb_lamp", door - .3, y + 1.14, front + .18, door + .3, y + 1.38, front + .20)
    for dx in (-.73, .73):
        m.box("vb_bark", door + dx - .11, y + .98, front, door + dx + .11, y + 1.45, front + .19)
        m.box("vb_lamp", door + dx - .09, y + 1.03, front + .19, door + dx + .09, y + 1.36, front + .23)
    if shop:
        for i in range(9):
            a = left + .09 + i * .30
            b = a + .30
            mat = "vb_plaster" if i % 2 else "cn_slate"
            m.quad(mat, (a, eave - .12, front), (a, eave - .53, front + .75),
                   (b, eave - .53, front + .75), (b, eave - .12, front),
                   [(0, 0), (0, .45), (.15, .45), (.15, 0)])
            m.box(mat, a, eave - .71, front + .71, b, eave - .53, front + .76, .16, .12)
        windows = [(x - 1.56, 1), (x - .53, 1)]
    else:
        m.box("vb_sandstone", left, y + 1.54, front, right, y + 1.69, front + .09, 2, .16)
        windows = [(x + dx, 2.18) for dx in (-1.51, 0, 1.51)] + [(x - 1.51, .88), (x + 1.51, .88)]
        for side in (-1, 1):
            a = door + side * .81
            m.quad(roof, (door, y + 1.92, front), (door, y + 1.92, front + .54),
                   (a, y + 1.51, front + .54), (a, y + 1.51, front),
                   [(0, 0), (.4, 0), (.4, .64), (0, .64)])
    for wx, wy in windows:
        m.box("vb_bark", wx - .42, y + wy - .43, front, wx + .42, y + wy + .43, front + .08, .35, .4)
        m.quad("vb_lamp", (wx - .34, y + wy + .35, front + .11), (wx - .34, y + wy - .35, front + .11),
               (wx + .34, y + wy - .35, front + .11), (wx + .34, y + wy + .35, front + .11),
               [(.02, .02), (.02, .98), (.98, .98), (.98, .02)])
        if roof == "cn_slate" and wy > 2:
            for dx in (-.52, .52):
                m.box(roof, wx + dx - .09, y + wy - .36, front, wx + dx + .09, y + wy + .36, front + .11, .15, .45)
        m.box("vb_plank", wx - .5, y + wy - .49, front, wx + .5, y + wy - .34, front + .28, .45, .14)
        m.flat("vb_fl_pink" if roof == "cn_slate" else "vb_fl_gold", wx - .53, front, wx + .53, front + .37, y + wy - .31)


def draw(asm, rail, foam):
    m = vb.MeshBuilder([])

    def paving(x0, z0, x1, z1, y, mat="vb_cobble"):
        for x in range(x0, x1, 3):
            for z in range(z0, z1, 3):
                w, d = min(x1 - x, 3), min(z1 - z, 3)
                m.flat(mat, x, z, x + w, z + d, y, (0, 0, w * .5, d * .5))

    def bank(x0, z0, x1, z1, h, base=-.65, ivy=False):
        length = math.hypot(x1 - x0, z1 - z0)
        def strip(mat, low, high, u, v):
            m.quad(mat, (x0, high, z0), (x0, low, z0), (x1, low, z1), (x1, high, z1),
                   [(0, 0), (0, v), (u, v), (u, 0)])
        strip("b2_cn_bluff", base, h - .52, length / 16, (h - .52 - base) / 4)
        strip("cn_stone", h - .52, h, length * .47, .35)
        if ivy and z0 == z1:
            for x in range(math.ceil(x0), int(x1 - 1), 3):
                m.quad("cn_ivy", (x, h, z0 + .02), (x, h - .95, z0 + .02),
                       (x + 1.77, h - .95, z0 + .02), (x + 1.77, h, z0 + .02),
                       [(0, 0), (0, 1), (1, 1), (1, 0)])

    def garden(x, z, w, h, flowers):
        m.box("vb_sandstone", x - w, h, z - .36, x + w, h + .32, z + .36, w, .36)
        m.flat("vb_sod", x - w + .08, z - .31, x + w - .08, z + .31, h + .34)
        m.quad(flowers, (x - w, h + .78, z - .25), (x - w, h + .34, z + .34),
               (x + w, h + .34, z + .34), (x + w, h + .78, z - .25),
               [(0, 0), (0, 1), (w * 1.7, 1), (w * 1.7, 0)])

    # The bay stays open beneath the western lookout. Coastal ledges return
    # behind the houses and conceal the seam to the higher Bluffs map.
    shore = [(16.1, 683), (20, 679), (24, 677.5), (30, 677), (34, 681), (38, 682), (38, 686),
             (40, 686), (40, 687.33), (47, 687.33), (47, 686), (54, 686),
             (54, 690.3), (64, 690.3), (64, 684), (69, 682), (74, 680), (79.5, 683.5)]
    foam(shore, width=.37, y=-.42)
    for a, b in zip(shore, shore[1:]):
        if a == (54, 686) or a[1] == 690.3:
            h = QUAY
        else:
            h = LANE
        bank(*a, *b, h, ivy=True)
        if a[0] < 38 or (a[0] >= 64 and a[1] < 690):
            m.quad("vb_sod", (a[0], h, 670), (a[0], h, a[1]), (b[0], h, b[1]), (b[0], h, 670),
                   [(0, 0), (0, 4), (2, 4), (2, 0)])
    back = [(16.1, 681.5), (21, 677), (24, 675), (31, 674.6), (35, 676), (39, 671), (46, 670.5),
            (51, 670.4), (56, 671), (62, 673), (68, 677.8), (75, 678), (79.5, 681.5)]
    for a, b in zip(back, back[1:]):
        bank(*a, *b, 17, LANE - .18)
    for x, z, scale in [(20.6, 678, 1.08), (24, 676.4, 1.3), (26.3, 676.36, 1.08), (31, 676, 1.22), (34, 678, 1.48), (36.6, 679.8, 1.3),
                        (65.7, 680, 1.3), (68, 680.6, 1.18), (70.4, 679.4, 1.5), (73, 678.8, 1.18), (75.4, 679.2, 1.04), (77.5, 680.72, 1.2)]:
        vb.stamp_tree(m, x, z, LANE, scale, sun=True)

    # Three distinct pavements and two flush retaining walls.
    paving(54, 686, 64, 690, QUAY, "b2_c3bay_yuka1")
    m.flat("b2_c3bay_yuka1", 54, 690, 64, 690.3, QUAY, (0, 0, 5, .15))
    paving(38, 677, 64, 686, LANE)
    paving(40, 686, 47, 687, LANE)
    m.flat("vb_cobble", 40, 687, 47, 687.33, LANE, (0, 0, 3.5, .165))
    paving(38, 670, 64, 680, SUMMIT, "vb_sod")
    paving(41, 676, 52, 680, SUMMIT + .012)
    bank(38, 670, 38, 680, SUMMIT, LANE - .12)
    bank(64, 680, 64, 670, SUMMIT, LANE - .12)
    for x, z, hi, lo in STAIRS:
        for a, b in ((54 if z == 686 else 38, x), (x + 3, 64)):
            bank(a, z, b, z, hi, lo - .09, ivy=True)
        for i in range(9):
            za = z + i / 3
            y = hi - i / 6
            m.box("vb_sandstone", x, y - .18, za, x + 3, y, za + 1/3, 1.5, .15)
            m.flat("vb_cobble", x, za, x + 3, za + 1/3, y + .006, (0, 0, 1.5, .15))
        for sx in (x - .26, x + 3.26):
            for side in (-.23, .23):
                m.quad("vb_sandstone", (sx + side, hi + .17, z), (sx + side, lo, z),
                       (sx + side, lo, z + 3), (sx + side, lo + .17, z + 3),
                       [(0, 0), (0, 1), (1, 1), (1, .88)])
            m.quad("cn_stone", (sx - .24, hi + .17, z), (sx - .24, lo + .17, z + 3),
                   (sx + .24, lo + .17, z + 3), (sx + .24, hi + .17, z),
                   [(0, 0), (0, 1.5), (.29, 1.5), (.29, 0)])
            for sz, sy in ((z, hi), (z + 2.91, lo)):
                m.box("vb_sandstone", sx - .25, sy - .12, sz - .24, sx + .25, sy + .68, sz + .24)
                m.box("vb_bark", sx - .28, sy + .67, sz - .27, sx + .28, sy + .76, sz + .27)
                m.box("vb_lamp", sx - .17, sy + .76, sz - .17, sx + .17, sy + 1.14, sz + .17)
                m.box("vb_bark", sx - .21, sy + 1.14, sz - .21, sx + .21, sy + 1.23, sz + .21)

    for pts, h in [
        ([(54.5, 690.2), (54.5, 686.2)], QUAY),
        ([(61, 690.18), (63.8, 690.18), (63.8, 688.8)], QUAY),
        ([(38.7, 683), (38.7, 685.91), (40.1, 685.91), (40.1, 687.23),
          (46.9, 687.23), (46.9, 685.91), (55.45, 685.91)], LANE),
        ([(59.55, 685.91), (62.2, 685.91), (62.2, 683)], LANE),
        ([(40.85, 676.8), (40.85, 679.9), (43.48, 679.9)], SUMMIT),
        ([(47.53, 679.9), (52.12, 679.9), (52.12, 676.8)], SUMMIT),
    ]:
        for a, b in zip(pts, pts[1:]):
            rail(*a, *b, h, h, h=.69)

    building(m, 61.64, 688.50, QUAY, 1.98, "vb_roof", shop=True)
    building(m, 51.5, 682.55, LANE, 2.43, "cn_slate")
    building(m, 57.5, 682.32, LANE, 2.48, "vb_roof")
    # Low slatted seat and iron end frames facing the bay.
    for i in range(3):
        m.box("cn_wood", 40.2, LANE + .39, 682.27 + .19*i, 42, LANE + .49, 682.43 + .19*i, 1.0, .14)
    for i in range(2):
        m.box("cn_wood", 40.2, LANE + .62 + .22*i, 682.13, 42, LANE + .80 + .22*i, 682.23, 1, .14)
    for x in (40.31, 41.89):
        m.box("cn_steel", x - .06, LANE, 682.21, x + .06, LANE + 1.07, 682.31)
        m.box("cn_steel", x - .06, LANE, 682.62, x + .06, LANE + .68, 682.73)
        m.box("cn_steel", x - .07, LANE + .66, 682.24, x + .07, LANE + .75, 682.74)
    garden(39.38, 682.45, .66, LANE, "vb_fl_blue")
    garden(42.86, 682.45, .63, LANE, "vb_fl_pink")
    garden(48.18, 682.45, .6, LANE, "vb_fl_gold")
    garden(54.47, 682.50, .48, LANE, "vb_fl_pink")
    garden(60.92, 682.45, .77, LANE, "vb_fl_blue")
    garden(42.54, 676.48, 1.23, SUMMIT, "vb_fl_pink")
    garden(51.25, 676.48, .92, SUMMIT, "vb_fl_gold")
    for x, z, h, size, autumn in [
        (39.5, 681, LANE, 1.25, False), (42.2, 681.1, LANE, 1.01, False),
        (61.67, 681, LANE, 1.15, False), (63.11, 682.65, LANE, .89, False),
        (39.54, 677.6, SUMMIT, 1.18, False), (41.1, 674.8, SUMMIT, 1.34, False),
        (42.51, 672.4, SUMMIT, 1.2, False), (51.63, 673.17, SUMMIT, 1.44, False),
        (53.7, 675.32, SUMMIT, 1.28, False), (56.44, 676.2, SUMMIT, 1.6, True),
        (58.8, 674.36, SUMMIT, 1.32, False), (60.52, 676.85, SUMMIT, 1.13, False),
        (62.98, 677.56, SUMMIT, 1.36, False),
    ]:
        vb.stamp_tree(m, x, z, h, size, autumn, sun=True)
    for x, z in ((43.33, 685), (57.5, 684.5)):
        m.solid(x, z, LANE + .009, [(.78, 0), (.76, .015)], "cn_stone", "vb_compass", n=16)
    for x in (41.1, 52.65):
        vb.stamp_harbor_lamp(m, x, 676.36, SUMMIT, warm_base=True)

    # Preserve the Bluffs palette names. Convert triangles to degenerate quads
    # for the harbor assembler's shared batching and emissive night materials.
    for mat, part in m.parts.items():
        lit = mat != "vb_lamp"
        for face in part["quads"] + part["tris"]:
            if len(face) == 3:
                face = [*face, face[-1]]
            pts = [part["positions"][i] for i in face]
            uv = [part["uvs"][i] for i in face]
            normal = bc.MeshBuilder._normal(pts)
            if normal[1] < -.1:
                normal = [-v for v in normal]
            asm.quad_world(mat, *pts, uv, normal=normal, pal_name=mat if mat in BLUFF_TEXTURES or mat == "cn_slate" else None,
                           lights=int(lit), fog=lit, colors=[(255, 236, 180)] * 4 if not lit else None)
