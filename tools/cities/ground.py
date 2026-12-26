#!/usr/bin/env python3
"""The shared ground of half the region, and Twinleaf and Sandgem Towns.

    ~/.venvs/desmume/bin/python tools/cities/ground.py            # write the texture sets and the towns
    ~/.venvs/desmume/bin/python tools/cities/ground.py --check    # shipped files match this source

The old texture port changed the grass, the paths and the single trees in sets 006, 007, 008 and 015 without
changing the matching edges, tree walls and flower beds, so old mint green showed round the new grass, the lanes
were dark cliff mud, the beach was grey-brown and two kinds of tree stood side by side. Worse, it requantised the
palettes of the moving pictures (sea, hamabe, rhana and their kin live in fldtanime.narc, so the game only ever
reads their palette from here), which left those frames pointing at colours they'd never been drawn with.

This builder starts from Platinum's own pictures again and repaints them through one colour table. Because the
table is keyed by the original colour rather than by texture, everything that shared a green in Platinum still
shares one here: the lawn, its scalloped and wavy edges, the tufts, the tree shadows and the flower-bed bases all
move together, and so do the cliff faces, their lips, the cave mouths and the rocks beside them. The drawing itself
is Platinum's, which was already good; the changes are a lawn close to the original fresh green without the neon
mint, pale packed-earth paths, warm sand, calm water, and leaf dabs in the flat parts of the canopies so the single
trees and the solid tree walls read as one species, drawn a little better.

The texture pack needs care here. by_name/<name>.png wins over the hash files and it's global, so a by_name
ngrass would repaint Snowpoint too; the only one of ours that existed was taki.png, and this builder removes it
rather than replacing it. The hash files are keyed by texel data, and the ones the port wrote still serve the sets
this builder doesn't own, so they're left alone. What matters is that no hash file matches the pictures below, and
the builder checks that every time: the trees and imped are the ones that would have collided, because the demo
pack was dumped from Platinum, and the leaf dabs are what move them off those hashes.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import random
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import city_kit  # noqa: E402
from city_kit import ROOT, kit, nsbtx  # noqa: E402

SETS = ("006", "007", "008", "015")
TEXPACK = ROOT / "tools/texpack/demo/TexturePack"

# The pictures this builder owns, each with the palette the maps really bind it to. The first block is common to
# all four sets and identical between them; the rest turn up in one or two sets and are skipped where absent.
OWNED = {
    "allpeak": "apeak", "asahamabe": "asahamabe", "asasea": "asasea", "beach": "beach", "beachp": "beachp",
    "blueglay": "blueglay", "blueglayp": "blueglayp", "ckado": "ckado",
    "conttree2_b": "conttree2_b", "conttree2_t": "conttree2_t", "conttree_b": "conttree", "conttree_t": "conttree",
    "criff": "criff", "criffp": "criff", "criffp2": "criff2", "criffp3": "criff3", "wcliff": "criff",
    "dhole": "dhole", "enccliff": "enccriff", "fenter": "fenter", "hage": "hage", "hamabe": "hamabe",
    "hanger": "hanger", "imped": "imped", "lake": "lake", "lakep.1": "lakep.1_pl",
    "lgreen": "lgreen", "lgreenp": "lgreenp", "nectgr": "nectgrass", "ngrass": "grass", "nhana": "nhana",
    "nsand": "sandset", "nsandp": "nsandp", "plant2": "plant2",
    "puddle": "puddle", "puddle_b": "puddle_b", "puddlep": "puddlep", "rhana": "rhana",
    "s_snow": "s_snow_pl", "s_snow02": "s_snow02_pl", "sea": "sea", "searock": "searock",
    "seaside3": "seaside3", "shana": "shana", "taki": "taki",
    "tree01": "tree01", "tree04_2": "tree01", "tree2_01": "tree2_01", "tshadow": "tshadow",
    "t3_fl_g": "t3_fl_g_pl", "t3_fl_b.1": "t3_fl_b.1_pl", "t3_fl_p.1": "t3_fl_p.1_pl",
    "t3_fl_r.1": "t3_fl_r.1_pl", "t3_fl_y.1": "t3_fl_y.1_pl",
    "s_snow04": "s_snow04_pl", "s_sonwp": "s_sonwp_pl",
    "g1_treea": "g1_treea_pl", "g1_treeb": "g1_treeb_pl", "criffp5": "criff5",
    "c3_road_ki": "c3_road_ki_pl", "c3_road_ko": "c3_road_ko_pl", "c3_road_t": "c3_road_t_pl",
}

# Platinum's colour -> ours. Colours that aren't here keep their original value, which is most of the flowers, the
# wood and the stone: they were never the problem. The lawn's base green is 73c984 and every edge, shadow, tuft and
# flower bed that used Platinum's 52ff94 lands on it exactly.
REPAINT = {}
for _family in (
    # the lawn and everything edged with it
    "52ff94:73c984 62ff9c:78cc87 6affa4:79cc87 8bffa4:8cd692 8bffb4:7acd89 4aee9c:80cf8c 4af68b:6dc281 "
    "41f683:6cc27e 39ff83:6dc37f 31e67b:62ba78 31ee7b:6ac07c 18de62:4da85e 52f67b:6fc47e 62e68b:6ec17e "
    "6ad58b:62b478 52e66a:67ba7a 52e683:67ba7a 52de8b:6ab97c 4ade83:67b87a 4ade7b:67b87a 41d57b:60b274 "
    "41cd7b:5eaf72 39de73:5bad70 39de8b:62b478 39cd73:4a9e61 31d583:5eb174 31c56a:4a9e62 62d58b:72bf7e "
    "6aee94:80cf8c 18bd5a:3f9460 18bd6a:429862 18b45a:3d9060 10a45a:37895c 109452:318158 008b31:2d7a50 "
    "39bd5a:459c5d 39bd6a:479e60 41c573:4ea266 4abd83:4f9d66 52ac7b:569a68 73b4a4:6fa08c 298362:2f7355 "
    "319c6a:3a8560 73ffac:8ad690 73ff9c:82d28c 4ae68b:6cc07c 4ae683:6cc07c 6aff8b:7ac982 9cf694:a9d88a "
    "cdee94:d3e2a4 9cde6a:8fca7a bde69c:b7d69a 94ffac:8bd982 aceebd:b5dcc0 94eeac:9bd6a4 cdf6e6:d8efe2",
    # the sunny meadow (lgreen), a step paler and yellower than the lawn
    "a4ff9c:95d68c 83f68b:84ce82 83ee8b:7fc97e",
    # tall grass, deeper than the lawn so a patch reads from across a route
    "298318:2e6b3c 4a9429:407f40 5aac00:4b9044 6abd08:589e4a 8bcd20:6db356 a4de39:84c566 5a8339:4a7042 "
    "299431:2f7340 29ac00:359044 31bd08:3f9c4a 6ade39:63b45c 188329:28683c 5acd20:55a852 39a429:388a44 "
    "4a8339:42744a 9cc55a:93c270",
    # one tree: the cones, their walls, the broadleaf crowns and the bushes all share this ramp
    "394a31:2f4a34 394129:2f4a34 414a18:2f4a34 4a5a41:3c5a3e 4a5239:37553d 526a39:406244 526a31:406244 "
    "525a39:405c3e 527341:466846 5a734a:49714b 398b52:3d7d52 528b39:4a7f42 628b31:4f8346 6a8320:4d7e42 "
    "5aac31:57954a 7ba429:5f9750 7b9c31:5e944e 7bcd41:6eb456 8be64a:82c464 94c539:77b45e 9cbd39:7ab05e "
    "b4d539:96c66e 416229:35583a 5a7b39:49704a 73a431:619a52 9ccd41:82ba62 295a39:2b5238 4a8352:42784c "
    "62ac39:559650 83d541:74ba60 a4f65a:94d076 62b46a:5da468 5a7b4a:4d704c bddebd:c8e4c4 313120:2c2e24 "
    "524a31:53432e 6a6239:6b5c38",
    # pale packed-earth paths, with the scalloped rim Platinum drew round them
    "ffe69c:ecd09c ffeeb4:f6e0b0 ffde94:e0c088 ffd583:d8b87c eec573:cda86e ffd58b:dcb87f eec594:d8bc8c "
    "d5a441:c0965c eebd52:d3ac6e c5a483:bfa07f",
    # warm beach sand, lighter than the paths
    "ffffe6:efdbab f6f6d5:ead2a2 eeeecd:e9d1a0 e6e6c5:e7cf9e e6e6d5:e7cf9e dedecd:e2c794",
    # Platinum's purple-brown cliffs, a shade calmer so the tops sit quietly beside the deeper lawn
    "d5ac9c:cea48e c59c94:bc948a b48b83:a9837c a47b73:9a746c 9c7b73:93716a 94736a:896960 a48373:9c7a6a "
    "9c6a6a:916264 8b6262:7f5c60 7b5a5a:735456 624a4a:5c4649 5a4139:54403c 625a52:5f5350 6a5252:664e52 "
    "73736a:706c66 c58b7b:bc8472 de9c83:d5967c b4947b:aa8a72 a4ac73:9aa26e 9c8b62:948260 ac9c62:a4915c "
    "bd947b:b48c74 cda48b:c59c84 9c7362:947062 734a41:6e4c40 83524a:7c554c 624141:5e4044 5a3939:57403e "
    "4a3931:493d34 7b7362:786e60 e6cdbd:dcc2b4 523939:503d3d 392941:3a2e42 4a3939:493c3e deb4a4:d4a894 "
    "e6cdb4:dbc0a8 bd948b:b08a80 9c7373:93706e 734a52:6e4e54 836a5a:7d685c 6a5241:675242 625a20:66562e "
    "8b5220:85552c 9c6231:94633a",
    # calm water: the sea and its shore first, then Canalave's greyer sea, the lakes, puddles and falls
    "206ad5:2a76b0 296ade:2e7eb4 2973e6:3386bc 2973ee:3386bc 317bee:3d90c2 3983ee:4a9ac8 418bf6:4a9ac8 "
    "4a94f6:5aa4d2 62a4ff:76b6dc 73a4d5:74aacd 7bbdff:83bddd a4d5ff:a8d2e8 c5eeff:d2ecf2 94a4bd:8fa2b4 "
    "9cc5de:9cc2d4 acbdc5:a2b4c0 c5d5cd:beccc4",
    "8394c5:7492b2 8b94ac:7d94ac 949cb4:8598b0 9ca4bd:8fa2b8 a4acc5:93a8bc 94a4d5:86a4c0 a4b4de:97b0c8 "
    "b4cde6:b0c8d8 b4bdd5:a4b6c6 c5d5ee:bccedd bdd5ee:b4c9da cde6ee:c8dde8 bdc5c5:b4c0c2",
    "62c5ff:63b6d8 298bc5:2c7fb2 41ace6:3f97c4 9cdeff:a4d4e8 8bc5ff:84bcd8 83bdff:7eb6d4 94d5ff:98c9de "
    "9cbd52:97b96a 9cdeac:a4d0ae acf6cd:b4dec4 39bdff:4fa8d2 6aa4bd:6ca0b4 ace6ff:b2dcea",
    "3952a4:355e9c 4a62b4:406ca8 5a7bc5:5282b8 6a94de:6598c6 7bbdde:7aafd2 83c5e6:8abfd8 8bd5f6:94cade "
    "b4f6ff:c0e4ea cdf6ff:d6eef0 deffff:eaf6f4",
    # snow shadows, and the one harsh flower yellow
    "ded5e6:c6cfe2 e6e6ee:d8dfee eeeeee:e2e8f2 f6f6f6:eef2f8 e6e600:f0d84e",
    # blue-grey gravel, a step down from Platinum's near-white so it doesn't glare beside paving
    "acb4bd:9aa4ae c5cdde:adb8c4 b4c5cd:a2b0ba bdc5d5:a8b2bc acb4c5:98a2b0 b4bdc5:a0aab4",
):
    for _pair in _family.split():
        _old, _new = _pair.split(":")
        assert _old not in REPAINT, _old
        REPAINT[_old] = _new

# Entries the colour table can't reach, because the original value means something else elsewhere.
PALETTE_FIXES = {
    ("sandset", 10): "c8a473",      # path pebbles
    ("beach", 3): "e3c793",         # sand grains
    ("g1_treea_pl", 0): "2f4a34",   # a transparent slot Platinum left neon
    # Platinum's tree shadow is a saturated teal strip beside the muted lawn; these are the
    # lawn's own tones in shade, so the ground under trees reads as shaded grass
    ("tshadow", 0): "557f5e", ("tshadow", 1): "4d7356", ("tshadow", 2): "45684e",
    ("tshadow", 3): "5f8a66", ("tshadow", 4): "3d5f47",
}

def _hex(colour):
    return "%02x%02x%02x" % nsbtx.rgb(colour)

def _colour(text):
    return nsbtx.bgr555(tuple(bytes.fromhex(text)))

def _palette(original):
    """An original palette repainted. Its length and its 4-colour flag stay, so nothing else in the set moves."""
    colours = []
    for i, c in enumerate(original["colors"]):
        new = PALETTE_FIXES.get((original["name"], i)) or REPAINT.get(_hex(c))
        colours.append(_colour(new) if new else c)
    return {"name": original["name"], "colors": colours, "pltt4": original.get("pltt4", 0),
            "flag": original.get("flag", 1 if original.get("pltt4") else 0)}

def _pack(tex, idx):
    bpp = nsbtx.BPP[tex["fmt"]]
    per = 8 // bpp
    flat = [v for row in idx for v in row]
    return bytes(sum(flat[i + k] << (k * bpp) for k in range(per)) for i in range(0, len(flat), per))

def _leaf_dabs(name, idx, lighter):
    """Leaf clusters in the flat parts of a canopy, in the next tone up from whatever they sit on.

    Platinum's canopies have good silhouettes and almost no interior, which is why they look like dark blobs at the
    port's camera distance. A dab is two or three texels, and dabs keep their distance from each other, so the
    canopy gains structure without gaining noise. Only flat 3x3 interiors qualify, which keeps every edge, trunk
    and stump exactly as drawn."""
    h, w = len(idx), len(idx[0])
    flat = [(x, y) for y in range(1, h - 1) for x in range(1, w - 1)
            if idx[y][x] in lighter and all(idx[y + dy][x + dx] == idx[y][x] for dy in (-1, 0, 1) for dx in (-1, 0, 1))]
    rng = random.Random(int(hashlib.sha256(name.encode()).hexdigest()[:8], 16))
    rng.shuffle(flat)
    taken = []
    for x, y in flat:
        if any(abs(x - a) < 5 and abs(y - b) < 5 for a, b in taken):
            continue
        taken.append((x, y))
        tone, lean = lighter[idx[y][x]], rng.choice((1, 1, -1))
        idx[y][x] = tone
        idx[y][x + lean] = tone
        if rng.random() < .55:
            idx[y - 1][x] = tone
    return idx

def _texels(name, tex):
    """The picture's texels. Most keep Platinum's drawing outright; the exceptions are the canopies, a few pebbles
    and grains so the paths and sand aren't flat cream, and the cliff tops' stray dark specks."""
    if tex["fmt"] not in (2, 3):
        return tex["data"]
    _, idx = nsbtx.decode(tex, None)
    idx = [list(row) for row in idx]
    if name in ("tree01", "tree04_2", "conttree_b", "conttree_t"):
        idx = _leaf_dabs(name, idx, {8: 2, 2: 5, 5: 3, 3: 4, 4: 6})
    elif name in ("tree2_01", "conttree2_b", "conttree2_t"):
        idx = _leaf_dabs(name, idx, {4: 7, 7: 2, 2: 1, 10: 1, 1: 3, 3: 5})
    elif name == "g1_treea":
        idx = _leaf_dabs(name, idx, {5: 1, 1: 4, 4: 2, 2: 3})
    elif name == "imped":
        idx = _leaf_dabs(name, idx, {7: 8, 8: 9, 9: 10, 10: 11, 15: 14, 14: 13})
    elif name == "nsand":
        for x, y in ((3, 5), (10, 2), (13, 11), (6, 12), (12, 6), (2, 15)):
            idx[y][x] = 10
            idx[y][x + 1 if x < 15 else x - 1] = 6
    elif name == "beach":
        for x, y in ((4, 7), (11, 4), (8, 12), (14, 9), (2, 13), (6, 1)):
            idx[y][x] = 3
    elif name == "lgreen":
        for x, y in ((5, 6), (12, 12), (9, 9), (14, 3)):
            idx[y][x] = idx[y][x - 1] = idx[y][x + 1] = 0
            idx[y - 1][x] = 1
    elif name == "ngrass":
        # Platinum's tufts sit in the same place on every tile, so contrast is what makes the
        # lattice show. Half of them go back to lawn and the pale worn patch loses its hard edge.
        rng = random.Random(41)
        for y in range(16):
            for x in range(16):
                if idx[y][x] in (1, 4) and (x + y) % 2:
                    idx[y][x] = 2
                elif idx[y][x] == 6 and rng.random() < .45:
                    idx[y][x] = 2
                elif idx[y][x] == 5 and rng.random() < .5:
                    idx[y][x] = 2
    elif name == "criff":
        for y in range(16):
            for x in range(16):
                neighbours = [idx[(y + dy) % 16][(x + dx) % 16] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]
                if idx[y][x] == 13:
                    idx[y][x] = 10  # plateau tops about 40% calmer at the wide camera
                elif idx[y][x] == 10 and (x+y) % 2:
                    idx[y][x] = 11
        rng = random.Random(43)                          # small stones and scrub, at the trees' scale
        for _ in range(22):
            x, y = rng.randint(0, 15), rng.randint(0, 15)
            idx[y][x] = rng.choice((10, 11, 9))
            if x < 15:
                idx[y][x + 1] = 6
    else:
        return tex["data"]
    return _pack(tex, idx)

def replacements(set_id, current):
    """{original name: (texture, palette)} for one set, drawn from Platinum's own copy of it.

    Pictures that share a palette (the tree walls, the cliff lips) get the same repainted palette object each
    time, so the order city_kit applies them in can't matter. The flower beds aren't in set 006's original -- a
    later builder copied them in unchanged -- so those come from set 008's."""
    stock = nsbtx.parse(city_kit.stock_bytes(city_kit.SETS.format(set_id)))
    donor = nsbtx.parse(city_kit.stock_bytes(city_kit.SETS.format("008")))
    have = {t["name"] for t in current["textures"]}
    out, palettes = {}, {}
    for name, pal_name in OWNED.items():
        if name not in have:
            continue
        source = stock if any(t["name"] == name for t in stock["textures"]) else donor
        tex = next(t for t in source["textures"] if t["name"] == name)
        if pal_name not in palettes:
            palettes[pal_name] = _palette(next(p for p in source["palettes"] if p["name"] == pal_name))
        out[name] = ({k: tex[k] for k in ("name", "fmt", "w", "h", "c0")} | {"data": _texels(name, tex)},
                     palettes[pal_name])
    return out

def texpack_hash(tex):
    """The renderer's hash: FNV-1a over width, height, format and raw texels (fx_texpack.cpp)."""
    h = 1469598103934665603
    for value in (tex["w"], tex["h"], tex["fmt"]):
        for b in struct.pack("<Q", value):
            h = ((h ^ b) * 1099511628211) & ((1 << 64) - 1)
    for b in tex["data"]:
        h = ((h ^ b) * 1099511628211) & ((1 << 64) - 1)
    return f"{h:016x}"

def check_texpack(replaced):
    """No texture-pack file may override these pictures. by_name is global and wins over hashes, so a by_name file
    for a shared name would repaint regions this builder doesn't own as well."""
    hashes = {p.stem for p in TEXPACK.glob("*.png")}
    for name, (tex, _) in replaced.items():
        assert not (TEXPACK / "by_name" / f"{name}.png").exists(), f"by_name/{name}.png overrides the ground everywhere"
        assert texpack_hash(tex) not in hashes, f"a texture-pack hash file overrides {name}"

# --- the towns' own pictures ------------------------------------------------------------------
# One scale throughout: 16 texels a tile for flat things, 32 for the bank, the plants and the
# boardwalk, which the camera looks at closely. Every palette is a handful of clear steps, and the
# greens come off the same ramp as the trees above.

def _canvas(w, h, fill=0):
    return [[fill] * w for _ in range(h)]

def _put(img, x, y, c):
    if 0 <= y < len(img) and 0 <= x < len(img[0]):
        img[int(y)][int(x)] = c

def _rect(img, x0, y0, x1, y1, c):
    for y in range(int(y0), int(y1)):
        for x in range(int(x0), int(x1)):
            _put(img, x, y, c)

def _line(img, x0, y0, x1, y1, c, bend=0.0):
    """A stem or a blade, bowing sideways by bend texels at its middle."""
    n = max(2, int(max(abs(x1 - x0), abs(y1 - y0)) * 2))
    for i in range(n + 1):
        t = i / n
        _put(img, round(x0 + (x1 - x0) * t + bend * 4 * t * (1 - t)), round(y0 + (y1 - y0) * t), c)

def _blob(img, cx, cy, rx, ry, c):
    for y in range(int(cy - ry), int(cy + ry) + 1):
        for x in range(int(cx - rx), int(cx + rx) + 1):
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                _put(img, x, y, c)

def _pond_stone():
    """Twinleaf's pond bank, in the bands Platinum's seaside3 already had.

    The stock geometry gives this picture v0..0.25 for the rise from the lawn, 0.25..0.5 for the
    lip and 0.5..1 for the steep drop to the water, one repeat a tile. It's an earth bank with
    fieldstones settled into it rather than a wall, because a home town's pond shouldn't look
    built: grass noses over the top, the stones vary and don't line up, and the bottom is wet."""
    img = _canvas(32, 32)
    rng = random.Random(71)
    for y in range(32):
        base = 2 if y < 9 else 1 if y < 20 else 8
        _rect(img, 0, y, 32, y + 1, base)
    for _ in range(90):                                  # earth grain
        x, y = rng.randint(0, 31), rng.randint(4, 31)
        img[y][x] = rng.choice((1, 2, 8)) if y > 18 else rng.choice((1, 2, 3))
    for cx, cy, rx, ry in ((6, 11, 6.4, 4.6), (18, 9, 4.6, 3.4), (28, 12, 5.6, 4.4),
                           (12, 21, 5.4, 4.2), (24, 22, 4.4, 3.6), (2, 24, 4.0, 3.4)):
        for shift in (-32, 0, 32):                       # stones wrap, so the bank has no seam a tile
            _blob(img, cx + shift, cy + 1, rx, ry, 8)    # the shadow under each stone
            _blob(img, cx + shift, cy, rx, ry, 3)
            _blob(img, cx + shift - 1, cy - 1, rx - 1.2, ry - 1.0, 4)
            _blob(img, cx + shift - 1.6, cy - 1.6, rx / 2, ry / 2.4, 5)
    for x in range(32):                                  # grass coming over the top, unevenly
        depth = 3 + int(2.4 * math.sin(x * .7) + rng.uniform(0, 2.4))
        for y in range(0, max(1, depth)):
            img[y][x] = 7 if y > depth - 3 else 0
        if rng.random() < .5:
            img[min(31, depth + rng.randint(0, 3))][x] = 7
    for cx in (6, 18, 28):                               # snow settled on the biggest stones
        _blob(img, cx - 1, 6, 4.2, 1.8, 6)
    for _ in range(20):                                  # moss where it's damp
        x, y = rng.randint(0, 31), rng.randint(16, 28)
        img[y][x] = 7
    return img

def _wood():
    img = _canvas(16, 16, 2)
    rng = random.Random(73)
    for x in range(16):
        tone = 2 + (1 if x % 5 in (1, 2) else 0) - (1 if x % 7 == 4 else 0)
        for y in range(16):
            img[y][x] = max(1, min(5, tone + (1 if rng.random() < .06 else 0)))
    _blob(img, 11, 10, 1.2, 2, 1)
    return img

def _plants(seed, stems, palette_tones, heads=(), tall=(4, 14), lean=6):
    """A clump of stems and arching leaves on a 32x32 card, foot at the bottom."""
    img = _canvas(32, 32)
    rng = random.Random(seed)
    tops = []
    for _ in range(stems):
        x = rng.uniform(3, 29)
        top = rng.uniform(*tall)
        dx = rng.uniform(-lean, lean)
        tone = rng.choice(palette_tones)
        bend = rng.uniform(-2, 2)
        _line(img, x, 31, x + dx, top, tone, bend)
        _line(img, x + 1, 31, x + dx + 1, top + 2, tone, bend)
        _line(img, x, 31, x + dx * 1.8, top + rng.uniform(4, 10), min(6, tone + 1), rng.choice((-4, 4)))
        tops.append((x + dx, top))
    for x, top in tops[::3] if heads else ():
        c = rng.choice(heads)
        _blob(img, x, top - 1, 1.0, 2.4, c)             # a cattail
        _line(img, x, top - 4, x, top - 7, 6)
    return img

def _flowers():
    """A low clump of leaves with white, pink and blue blossoms, a tile wide and half a tile tall."""
    img = _canvas(32, 16)
    rng = random.Random(79)
    for cx in range(2, 32, 4):
        cy = rng.uniform(10, 13)
        _blob(img, cx + rng.uniform(-1, 1), cy, rng.uniform(3.4, 4.6), 3.4, 1)
        _blob(img, cx - 1, cy - 1, rng.uniform(2.4, 3.4), 2.4, 2)
        _blob(img, cx - 1.5, cy - 2.4, 1.8, 1.3, 3)
    for _ in range(26):                              # leaf tips catching the light
        x, y = rng.randint(1, 30), rng.randint(7, 14)
        if img[y][x]:
            img[y][x] = 4
    for _ in range(17):
        x, y = rng.randint(2, 29), rng.randint(3, 10)
        _line(img, x, 15, x, y + 2, 2)
        petal, heart = rng.choice(((6, 10), (7, 10), (8, 5), (9, 10)))
        for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1), (-1, -1), (1, -1)):
            _put(img, x + dx, y + dy, petal)
        _put(img, x, y, heart)
    return img


def _wet_sand():
    """Wet sand, v0 at the foam line. Darker and smoother than the dry beach, with the odd grain."""
    img = _canvas(32, 16)
    rng = random.Random(113)
    for y in range(16):
        for x in range(32):
            step = min(3, int((y + 1.6 * math.sin(2 * math.pi * (2 * x / 32) + y * .4)
                               + rng.uniform(-1, 1)) / 4.4))
            img[y][x] = 1 + step
            if rng.random() < .05:
                img[y][x] = 5
    return img

def _shallow():
    """Shallow water fading to Platinum's sea. v0 is the wet sand; the sea's diagonal stripes
    grow in as the colour deepens, and the last rows break into holes so the real animated sea
    shows through and there's no ruler-straight seam to find."""
    img = _canvas(32, 32)
    rng = random.Random(127)
    for y in range(32):
        t = y / 31
        for x in range(32):
            stripe = ((x + y // 2) % 8) / 8      # the sea picture's own diagonal rhythm
            depth = t + (stripe - .5) * .18 * t + .075 * math.sin(2 * math.pi * (2 * x / 32) + t * 4) + .04 * math.sin(2 * math.pi * (5 * x / 32)) + rng.uniform(-.04, .04)
            img[y][x] = 1 + max(0, min(6, int(depth * 7.4)))
            if depth > .72 and rng.random() < (depth - .72) * 2.8:
                img[y][x] = 0                    # a hole: the deep sea underneath
    return img

def _sand_tree(name, pal_name, base):
    """Platinum's tree picture with a soft brown contact shadow in place of its lawn-green disc.

    Only the flat base faces of trees standing on sand bind this; the canopy in it is never drawn,
    but it stays untouched anyway. Index 1 is the disc and nothing else, and index 2's dark inner
    ring becomes the trunk's brown inside the base region alone."""
    stock = nsbtx.parse(city_kit.stock_bytes(city_kit.SETS.format("006")))
    tex = next(t for t in stock["textures"] if t["name"] == name)
    tex = {k: tex[k] for k in ("name", "fmt", "w", "h", "c0")} | {"data": _texels(name, tex)}
    _, idx = nsbtx.decode(tex, None)
    idx = [list(row) for row in idx]
    (x0, y0), (x1, y1) = base
    for y in range(y0, y1):
        for x in range(x0, x1):
            if idx[y][x] == 2:
                idx[y][x] = 9
    pal = _palette(next(q for q in stock["palettes"] if q["name"] == pal_name))
    colours = [_hex(c) for c in pal["colors"]]
    colours[1] = "c7a97c"
    return kit.tex(idx, " ".join(colours), "cut")


def _foam_frames():
    """Small waves running up the beach. v0 is the sand side, and the crest climbs it, hangs, and
    falls back leaving lace behind; one picture covers four tiles of shore."""
    frames = []
    rng = random.Random(83)
    grain = [[rng.uniform(-1.4, 1.4) for _ in range(64)] for _ in range(16)]
    for f in range(8):
        t = f / 8
        climb = math.sin(2 * math.pi * t)                # up the sand, then back
        img = _canvas(64, 16)
        for x in range(64):
            crest = 6.0 - 3.4 * climb + 1.5 * math.sin(2 * math.pi * (3 * x / 64) + 2 * math.pi * t) \
                + .9 * math.sin(2 * math.pi * (7 * x / 64 + .3) - 2 * math.pi * t) \
                + .5 * math.sin(2 * math.pi * 13 * x / 64)
            for y in range(16):
                d = y - crest + grain[y][x] * .5
                broken = math.sin(2 * math.pi * (5 * x / 64) + 1.7) + grain[y][x] * .55
                if -0.7 <= d < 1.1 and broken > -1.5:
                    img[y][x] = 3                        # the crest itself, thin and broken
                elif 1.1 <= d < 2.8 and broken > -.9:
                    img[y][x] = 2
                elif 2.8 <= d < 5.2 and grain[y][x] > .1:
                    img[y][x] = 1                        # lace in the wash
                elif -2.0 <= d < -0.5 and climb < 0 and grain[y][x] > .8:
                    img[y][x] = 2                        # what the last wave left behind
        frames.append(img)
    return frames

def _shine():
    """Soft light on still water: a few long, faint streaks, nothing that reads as a pattern."""
    img = _canvas(64, 32)
    rng = random.Random(89)
    for _ in range(15):
        cx, cy, rx = rng.uniform(4, 60), rng.uniform(2, 30), rng.uniform(3, 9)
        for y in range(32):
            for x in range(64):
                d = ((x - cx) / rx) ** 2 + ((y - cy) / 1.3) ** 2
                if d < 1:
                    img[y][x] = max(img[y][x], 1 + 8 * int(13 * (1 - d)))
    return img

def _shade_img():
    img = _canvas(16, 16)
    for y in range(16):
        for x in range(16):
            d = ((x - 7.5) / 7.5) ** 2 + ((y - 7.5) / 7.5) ** 2
            if d < 1:
                img[y][x] = 8 * int(15 * (1 - d) ** .7)
    return img

def ground_textures():
    """The towns' own gnd_ pictures, which live in set 006 with Twinleaf, Sandgem and Route 219."""
    foam = _foam_frames()
    return {
        "gnd_stone": kit.tex(_pond_stone(), "000000 63503e 7d6248 8d7a66 a08c72 b3a184 e8eef4 5d8a62 4a3e34", "cut"),
        "gnd_wood": kit.tex(_wood(), "3e3024 4a3826 66503a 82664c a07a5c b89470"),
        "gnd_reeds": kit.tex(_plants(103, 17, (2, 3, 3, 4), heads=(7, 8), tall=(5, 13)),
                             "000000 2d4f38 3f6b46 558356 6f9a66 8db47e b5c996 7a5c3e a07a52", "cut"),
        "gnd_wetsand": kit.tex(_wet_sand(), "e6cd9f e6cd9f e1c496 dab989 d2ad7d c2a070"),
        "gnd_shallow": kit.tex(_shallow(),
                               "000000 84b8be 69a9c0 579ac0 4a8cbc 3f82b6 367ab0 2f72aa", "cut"),
        "gnd_tree01s": _sand_tree("tree01", "tree01", ((34, 0), (64, 28))),
        "gnd_contbs": _sand_tree("conttree_b", "conttree", ((0, 36), (64, 64))),
        "gnd_flowers": kit.tex(_flowers(), "000000 2f5a3a 3f7a4c 57a05e 74bc72 f2e6ae f7f3e2 e8a8b8 a8c8ec d97a9c f0d878", "cut"),
        "gnd_foam": kit.tex(foam[0], "000000 a8d2e8 d2ecf2 ffffff", "cut", frames=foam, ticks=7),
        "gnd_water": kit.tex(_shine(), "dff2f2 ffffff bfe2ea", "soft"),
        "gnd_shade": kit.tex(_shade_img(), "24382c", "soft"),
        "gnd_sandshd": kit.tex(_shade_img(), "8a6f4d", "soft"),
    }

# --- drawing in the towns ---------------------------------------------------------------------

def _card(p, mat, w, h, yaw=0.0, lean=.05, flip=False):
    """One upright plant picture with its normal pointing up, so the field light treats it like the
    ground it grows from rather than leaving it in the shade a south-facing wall gets."""
    u = (1, 0) if flip else (0, 1)
    with p.at(0, 0, 0, yaw=yaw):
        p.quad(mat, (-w / 2, h, -lean), (-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, h, -lean),
               [(u[0], 0), (u[0], 1), (u[1], 1), (u[1], 0)], (0, 1, 0))

def _clump(p, mat, x, y, z, w, h, seed=0, shade=True, shade_mat="gnd_shade"):
    with p.at(x, y, z):
        if shade:
            p.flat(shade_mat, -w * .42, -w * .3, w * .42, w * .3, .015,
                   uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
        for k, yaw in enumerate((-14, 24, 58)):
            _card(p, mat, w * (1, .88, .76)[k], h * (1, .92, .84)[k], yaw + seed * 13, flip=(k + seed) % 2 == 0)



def twinleaf(defs):
    """MAP_000 from Platinum's chunk: a stone pond bank with reeds, tidy garden fences, and flowers.

    Nothing else. The paths, trees and lawn do most of this town, and they're the shared pictures."""
    c = city_kit.Chunk("000")
    c.drop(lambda mat, mid, corners: mat.startswith("nsandp") and 13 < mid[0] < 19 and mid[2] < 3.5)
    bank = next(m for n, m in c.materials.items() if n.startswith("seaside3"))
    bank.update(texture="gnd_stone", palette="gnd_stone", size=[32, 32])
    p = kit.Piece(defs)
    # The path carries on to Route 201 instead of stopping three tiles short of it.
    defs["gnd_path"] = {"name": "gnd_path", "texture": "nsand", "palette": "sandset", "size": [16, 16],
                         "repeat": [True, True], "polygon_attr": {"lights": 1, "cull": "back", "fog": True}}
    defs["gnd_pathedge"] = {"name": "gnd_pathedge", "texture": "nsandp", "palette": "nsandp", "size": [32, 32],
                             "repeat": [True, True], "polygon_attr": {"lights": 1, "cull": "back", "fog": True}}
    p.flat("gnd_path", 15, -3, 17, 3, .01, uv=[(0, 0), (0, 6), (2, 6), (2, 0)], div=(2, 6))
    p.quad("gnd_pathedge", (15, .01, -3), (14, .01, -3), (14, .01, 3), (15, .01, 3),
           [(0, .508), (0, .992), (3, .992), (3, .508)], (0, 1, 0))
    p.quad("gnd_pathedge", (17, .01, 3), (18, .01, 3), (18, .01, -3), (17, .01, -3),
           [(0, .508), (0, .992), (3, .992), (3, .508)], (0, 1, 0))
    # On the bank itself, not in the water: clumps at the corners used to stand on surfable
    # tiles and poke through anyone surfing past.
    for x, z, seed in ((20.25, 27.7, 1), (20.25, 31.2, 2), (11.75, 31.3, 3), (11.75, 27.6, 4)):
        _clump(p, "gnd_reeds", x, 0.0, z, .85, 1.05, seed=seed)
    p.flat("gnd_water", 12.4, 27.4, 19.6, 31.8, -.465,   # soft light, over Platinum's own ripples
           uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
    c.add(p)
    return c.pack()

def _trail(p, defs):
    """Route 202's trail reaching Sandgem, which the route's builder no longer writes.

    The maths stays in r202_trail, so the centreline has one source of truth; this only lands its
    faces in this chunk. Each face arrives with a negative Newell y, and both materials are
    back-culled, so the winding has to flip or the whole trail renders back-facing."""
    sys.path.insert(0, str(ROOT / "tools/route_202"))
    import r202_trail
    defs["r202_dirt"] = {"name": "r202_dirt", "texture": "nsand", "palette": "sandset", "size": [16, 16],
                         "repeat": [True, True], "polygon_attr": {"lights": 1, "cull": "back", "fog": True}}
    defs["r202_dirtedge"] = {"name": "r202_dirtedge", "texture": "nsandp", "palette": "nsandp", "size": [32, 32],
                             "repeat": [True, True], "polygon_attr": {"lights": 1, "cull": "back", "fog": True}}

    class Trail:
        def poly(self, mat, pts, uvs):
            assert len(pts) == 4
            if sum((a[2] - b[2]) * (a[0] + b[0]) for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
                pts, uvs = [pts[0], *reversed(pts[1:])], [uvs[0], *reversed(uvs[1:])]
            p.quad(mat, *[(x, y, z - 32) for x, y, z in pts], list(uvs), (0, 1, 0))

    r202_trail.add_trail(Trail(), 32.0, 38.9,
                         {r202_trail.DIRT_MAT: "r202_dirt", r202_trail.EDGE_MAT: "r202_dirtedge"})

def _strip(p, mat, rows, uvs):
    """A run of ground quads between two rows of (x, y, z) points, north row first."""
    north, south = rows
    for i in range(len(north) - 1):
        p.quad(mat, north[i], south[i], south[i + 1], north[i + 1],
               [uvs[0][i], uvs[1][i], uvs[1][i + 1], uvs[0][i + 1]], (0, 1, 0))

def _smooth(ctrl, x):
    """Smoothstep interpolation through (x, z) control points: no overshoot, so a curve
    drawn this way stays inside whatever box its points were chosen in."""
    for (x0, z0), (x1, z1) in zip(ctrl, ctrl[1:]):
        if x <= x1:
            t = (x - x0) / (x1 - x0)
            return z0 + (z1 - z0) * t * t * (3 - 2 * t)
    return ctrl[-1][1]

def _sand_tree_bases(c, defs):
    """Trees standing on sand lose Platinum's lawn-green discs for a soft brown shadow.

    Only the flat base faces move, and only where they overlap the chunk's own beach, so the
    same trees on grass keep the disc that belongs there."""
    variant = {"tree01": "gnd_tree01s", "conttree_b": "gnd_contbs"}
    beach = []
    for me in c.meshes:
        if me["material"].startswith("beach_lm"):
            for f in me["quads"] + me["tris"]:
                q = [me["positions"][i] for i in f]
                beach.append((min(a[0] for a in q), min(a[2] for a in q),
                              max(a[0] for a in q), max(a[2] for a in q)))
    for me in list(c.meshes):
        name = next((v for k, v in variant.items() if me["material"].startswith(k)), None)
        if not name:
            continue
        moved = {"name": name, "material": name, "positions": [], "uvs": [], "normals": [],
                 "tris": [], "quads": []}
        for kind in ("quads", "tris"):
            keep = []
            for f in me[kind]:
                q = [me["positions"][i] for i in f]
                flat = all(abs(a[1] - .0625) < .02 for a in q)
                box = (min(a[0] for a in q), min(a[2] for a in q), max(a[0] for a in q), max(a[2] for a in q))
                on_sand = any(min(box[2], b[2] + 1.2) - max(box[0], b[0] - 1.2) > .3
                              and min(box[3], b[3] + 1.2) - max(box[1], b[1] - 1.2) > .3 for b in beach)
                if not (flat and on_sand):
                    keep.append(f)
                    continue
                base = len(moved["positions"])
                for i in f:
                    moved["positions"].append(me["positions"][i])
                    moved["uvs"].append(me["uvs"][i])
                    moved["normals"].append((me.get("normals") or [(0, 1, 0)] * len(me["positions"]))[i])
                moved[kind].append(list(range(base, base + len(f))))
            me[kind] = keep
        if moved["quads"] or moved["tris"]:
            c.materials[name] = defs[name]
            c.meshes.append(moved)

def _west_path(p, defs):
    """Sandgem's west entrance: the broad tan pad goes back to lawn and a two-tile path
    bends northwest to the sign corridor, which is where you really arrive.

    The pad itself lives in the neighbouring chunk, so this lays the town's own lawn over
    it at the lawn's world phase and draws the path on top, dirt core and scalloped edges
    in Platinum's pictures, the same construction as Route 202's trail."""
    defs.setdefault("gnd_lawn", {"name": "gnd_lawn", "texture": "ngrass", "palette": "grass",
                                 "size": [16, 16], "repeat": [True, True],
                                 "polygon_attr": {"lights": 1, "cull": "back", "fog": True}})
    defs.setdefault("gnd_pathedge", {"name": "gnd_pathedge", "texture": "nsandp", "palette": "nsandp",
                                     "size": [32, 32], "repeat": [True, True],
                                     "polygon_attr": {"lights": 1, "cull": "back", "fog": True}})
    p.flat("gnd_lawn", -10.2, 11.8, -1.6, 16.2, .008,
           uv=[(-10.2, 11.8), (-10.2, 16.2), (-1.6, 16.2), (-1.6, 11.8)], div=(9, 4))
    ctrl = ((-9.6, 11.35), (-7.5, 11.65), (-4.5, 12.35), (-1.0, 13.05), (2.0, 13.4), (4.6, 13.5))
    xs = [-9.6 + i * .2 for i in range(72)]
    centres = [(x, _smooth(ctrl, x)) for x in xs]
    arc = [0.0]
    for a, b in zip(centres, centres[1:]):
        arc.append(arc[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    rows = {}
    for label, offset in (("edge_n", -1.0), ("core_n", -.38), ("core_s", .38), ("edge_s", 1.0)):
        rows[label] = []
        for i, (x, z) in enumerate(centres):
            a, b = centres[max(0, i - 1)], centres[min(len(centres) - 1, i + 1)]
            slope = (b[1] - a[1]) / (b[0] - a[0])
            taper = min(1.0, .45 + arc[i] / 1.6)          # worn in at the sign, full width in town
            rows[label].append((x, .02 if "core" in label else .014,
                                z + offset * taper * math.hypot(1, slope)))
    edge_end = max(i for i, (x, _) in enumerate(centres) if x <= 2.8) + 1
    _strip(p, "gnd_pathedge", (rows["edge_n"][:edge_end], rows["core_n"][:edge_end]),
           ([(a / 2, .883) for a in arc[:edge_end]], [(a / 2, .508) for a in arc[:edge_end]]))
    _strip(p, "gnd_path", (rows["core_n"], rows["core_s"]),
           ([(q[0], q[2]) for q in rows["core_n"]], [(q[0], q[2]) for q in rows["core_s"]]))
    _strip(p, "gnd_pathedge", (rows["core_s"][:edge_end], rows["edge_s"][:edge_end]),
           ([(a / 2, .508) for a in arc[:edge_end]], [(a / 2, .883) for a in arc[:edge_end]]))


def sandgem(defs):
    """MAP_007 from Platinum's chunk: the trail north, a path west to the sign, and sand south.

    There's no sea in this chunk -- the first sea tile is nine tiles south -- so the town notices it
    through warm dry sand leading south to it. Rowan's lab and
    every door, sign and person stay where they were, and nothing small and flat pretends to be
    furniture: the door slabs and lanterns an earlier pass added are gone."""
    c = city_kit.Chunk("007")
    _sand_tree_bases(c, defs)
    p = kit.Piece(defs)
    _trail(p, defs)
    defs.setdefault("gnd_path", {"name": "gnd_path", "texture": "nsand", "palette": "sandset", "size": [16, 16],
                                  "repeat": [True, True], "polygon_attr": {"lights": 1, "cull": "back", "fog": True}})
    _west_path(p, defs)
    c.add(p)
    return c.pack()


def shore(defs):
    """MAP_008, Route 219's shore, from Platinum's chunk with its collision untouched.

    The bay and the straight coast are drawn from one smooth curve instead of the square stock
    faces, because foam that followed those faces only ever exposed the tiles. Platinum's hamabe
    slope goes, and three nested meshes take its place: dry sand up to the curve, a wet-sand band
    about 0.6 tiles wide outside it, then shallow water fading into the real sea over about 1.5
    tiles, with thin broken foam exactly on the curve. The wet bank sits on the land side, so
    the water itself is flat at sea level and covers every surfable tile. Bands offset along the curve's normal,
    so they keep their true width round the inlet's steep sides instead of streaking south, and the straight coast carries a
    gentle wave and ends behind the cliffs at both chunk borders. South of the bay, Route 219's
    own shore keeps Platinum's faces."""
    c = city_kit.Chunk("008")
    _sand_tree_bases(c, defs)
    # The curve IS the foam line, anchored between the last land centre and the first water
    # centre in each column. An earlier version anchored the dry sand instead, and the wet
    # band then pushed the visible water more than a tile into the bay, so surfing took the
    # player onto dry sand.
    ctrl = ((-3, 15.0), (0, 15.05), (5, 15.18), (9.5, 14.95), (11.5, 15.0), (12.5, 14.6),
            (13.5, 12.0), (14.5, 9.2), (15.5, 9.0), (17.5, 9.1), (18.5, 10.0), (19.5, 11.0),
            (20.5, 13.5), (21.5, 14.8), (23, 15.12), (27, 14.92), (32, 15.1), (35, 15.05))
    # Platinum's flat beach can't stay under the bank, or its square edge floats over the
    # slope. The faces that touch the shore go, and the dry sand below is redrawn back to
    # exactly the north edge each one had.
    beach = []
    for me in c.meshes:
        if me["material"].startswith("beach_lm"):
            for f in me["quads"] + me["tris"]:
                q = [me["positions"][i] for i in f]
                if max(a[2] for a in q) <= 15 and any(a[2] >= _smooth(ctrl, a[0]) - 1.2 for a in q):
                    beach.append((min(a[0] for a in q), min(a[2] for a in q), max(a[0] for a in q)))
    dropped = c.drop(lambda mat, mid, corners:
                     (mat.startswith("hamabe") and max(q[2] for q in corners) <= 16)
                     or (mat.startswith("beach_lm") and max(q[2] for q in corners) <= 15
                         and any(q[2] >= _smooth(ctrl, q[0]) - 1.2 for q in corners)))
    assert dropped > 20 and beach, dropped
    xs = [-3 + i * .125 for i in range(305)]
    curve = [_smooth(ctrl, x) for x in xs]
    # Every water tile along the bay and the z878 coast shows water under its centre, and no
    # land tile's centre is under water. Tiles south of the coast are Route 219's island, and
    # blocked tiles are the rocks standing in the sea, so neither belongs in this check.
    for z in range(17):
        for x in range(32):
            tile = c.permissions[z][x]
            if tile == 21:
                assert z + .5 > _smooth(ctrl, x + .5), f"water tile {(x + 160, z + 864)} shows sand"
            elif tile in (0, 33):
                assert z + .5 < _smooth(ctrl, x + .5), f"land tile {(x + 160, z + 864)} is under water"
    arc = [0.0]
    for i in range(len(xs) - 1):
        arc.append(arc[-1] + math.hypot(xs[i + 1] - xs[i], curve[i + 1] - curve[i]))

    def row(offset, y):
        out = []
        for i, (x, z) in enumerate(zip(xs, curve)):
            a, b = max(0, i - 1), min(len(xs) - 1, i + 1)
            slope = (curve[b] - curve[a]) / (xs[b] - xs[a])
            n = math.hypot(1, slope)
            out.append((x - offset * slope / n, y, z + offset / n))
        return out

    p = kit.Piece(defs)
    line = row(-.7, .012)
    dry = [(x, .012, min([b[1] for b in beach if b[0] <= x <= b[2]] or [z - 1.9]))
           for x, z in zip(xs, curve)]
    _strip(p, "beach", (dry, line), ([(q[0], q[2]) for q in dry], [(q[0], q[2]) for q in line]))
    deep_n, deep_s = row(0.0, -.485), row(3.2, -.485)
    _strip(p, "sea", (deep_n, deep_s),
           ([(q[0], q[2]) for q in deep_n], [(q[0], q[2]) for q in deep_s]))
    bands = (("gnd_wetsand", row(-.7, .012), row(0.0, -.46), 2),
             ("gnd_shallow", row(0.0, -.46), row(1.5, -.46), 2),
             ("gnd_foam", row(-.3, -.15), row(.35, -.43), 4))
    for mat, north, south, per in bands:
        _strip(p, mat, (north, south), ([(a / per, 0) for a in arc], [(a / per, 1) for a in arc]))
    c.add(p)
    return c.pack()


def build():
    """Every file this builder writes. The caller holds city_kit.locked(), because the sets are shared."""
    out, defs, moving = {}, None, {}
    for set_id in SETS:
        current = nsbtx.parse((ROOT / city_kit.SETS.format(set_id)).read_bytes())
        replaced = replacements(set_id, current)
        check_texpack(replaced)
        blob, found, films = city_kit.texture_set(set_id, ground_textures() if set_id == "006" else {}, "gnd_",
                                                  replace=replaced)
        out[ROOT / city_kit.SETS.format(set_id)] = blob
        if set_id == "006":
            defs, moving = found, films
    out[kit.ANIMATIONS] = city_kit.moving_pictures(moving, "gnd_")
    for map_id, town in (("000", twinleaf), ("007", sandgem), ("008", shore)):
        out[ROOT / city_kit.DATA.format(map_id)] = town(defs)
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    # The demo pack's 2x checker grain sits on Twinleaf's houses and nothing else in the town now,
    # so the roofs and bricks read at a different scale from everything round them.
    for name in ("59d917fe91842e78", "722591b8952a1fa0", "9ebe26f15034ea6d"):
        house = TEXPACK / f"{name}.png"
        if args.check:
            assert not house.exists(), f"the demo texture pack's {name}.png is back on Twinleaf's houses"
        elif house.exists():
            house.unlink()
            print(f"removed tools/texpack/demo/TexturePack/{name}.png")
    taki = TEXPACK / "by_name/taki.png"
    if args.check:
        assert not taki.exists(), "by_name/taki.png is back; it overrides every waterfall in the game"
    elif taki.exists():
        taki.unlink()
        print("removed tools/texpack/demo/TexturePack/by_name/taki.png")
    with city_kit.locked():
        city_kit.write_or_check(build(), args.check)

if __name__ == "__main__":
    main()
