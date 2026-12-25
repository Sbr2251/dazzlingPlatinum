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
    "ffffe6:f2dfae f6f6d5:ecd3a2 eeeecd:e2c794 e6e6c5:dcc08e e6e6d5:e4cc9c dedecd:d8bd8e",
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
    ("beach", 3): "d9bd8f",         # sand grains
    ("g1_treea_pl", 0): "2f4a34",   # a transparent slot Platinum left neon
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
    elif name == "criff":
        for y in range(16):
            for x in range(16):
                neighbours = [idx[(y + dy) % 16][(x + dx) % 16] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy]
                if idx[y][x] == 13 and 13 not in neighbours:
                    idx[y][x] = 10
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
    for cx, cy, rx, ry in ((5, 10, 4.6, 3.4), (15, 8, 3.4, 2.6), (25, 11, 5.2, 3.8),
                           (10, 19, 4.0, 3.2), (21, 20, 3.2, 2.6), (30, 18, 3.0, 2.8), (2, 22, 3.0, 2.6)):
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
    for _ in range(20):                                  # moss where it's damp
        x, y = rng.randint(0, 31), rng.randint(16, 28)
        img[y][x] = 7
    return img

def _fence():
    """White pickets with two rails behind them, a tile wide."""
    img = _canvas(32, 16)
    _rect(img, 0, 5, 32, 7, 2)
    _rect(img, 0, 11, 32, 13, 2)
    for x in range(0, 32, 4):
        _rect(img, x, 2, x + 3, 16, 4)
        _rect(img, x, 2, x + 1, 16, 5)
        _rect(img, x + 2, 2, x + 3, 16, 3)
        img[1][x + 1] = 5                               # the point
        img[2][x] = img[2][x + 2] = 0
        img[15][x] = img[15][x + 1] = img[15][x + 2] = 2
        img[6][x + 1] = img[12][x + 1] = 1              # nails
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
        _line(img, x, 31, x + dx, top, tone, rng.uniform(-2, 2))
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


def _shells():
    img = _canvas(16, 16)
    for cx, cy, c, d in ((4, 5, 3, 1), (11, 4, 4, 5), (8, 11, 3, 5), (13, 12, 6, 1), (2, 13, 4, 1)):
        _blob(img, cx, cy + 1, 1.7, 1.0, 1)             # the little shadow each shell throws
        _blob(img, cx, cy, 1.7, 1.3, c)
        for k in (-1, 0, 1):
            _line(img, cx, cy + 1, cx + k, cy - 1, d)
    return img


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
            crest = 7.5 - 4.2 * climb + 1.5 * math.sin(2 * math.pi * (3 * x / 64) + 2 * math.pi * t) \
                + .9 * math.sin(2 * math.pi * (7 * x / 64 + .3) - 2 * math.pi * t) \
                + .5 * math.sin(2 * math.pi * 13 * x / 64)
            for y in range(16):
                d = y - crest + grain[y][x] * .5
                if -0.6 <= d < 1.2:
                    img[y][x] = 3                        # the crest itself
                elif 1.2 <= d < 3.2:
                    img[y][x] = 2
                elif 3.2 <= d < 5.5 and grain[y][x] > -.2:
                    img[y][x] = 1                        # lace in the wash
                elif -2.4 <= d < -0.6 and climb < 0 and grain[y][x] > .5:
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


def _ice():
    """A thin sheet of ice holding on in a pond corner, cracked and snow-dusted."""
    img = _canvas(32, 16)
    rng = random.Random(113)
    _blob(img, 13, 5, 14, 7, 1)
    _blob(img, 11, 4, 11, 5, 2)
    _blob(img, 8, 3, 6, 2.6, 3)
    for x0, y0, x1, y1 in ((2, 8, 13, 4), (13, 4, 24, 7), (13, 4, 17, 10), (6, 2, 13, 4)):
        _line(img, x0, y0, x1, y1, 4)
    for _ in range(24):
        x, y = rng.randint(0, 27), rng.randint(0, 11)
        if img[y][x]:
            img[y][x] = 3
    return img


def _plank():
    """A weathered boardwalk, a tile across: four boards a tile of length, stringers at the edges."""
    img = _canvas(32, 32)
    rng = random.Random(97)
    for board in range(4):
        y0 = board * 8
        base = (3, 4, 3, 2)[board]
        _rect(img, 0, y0, 32, y0 + 8, base)
        _rect(img, 0, y0, 32, y0 + 1, 6)                # the gap between boards
        _rect(img, 0, y0 + 1, 32, y0 + 2, min(5, base + 2))
        _rect(img, 0, y0 + 7, 32, y0 + 8, max(0, base - 1))
        for _ in range(9):                               # grain running across the walk
            y = y0 + rng.randint(2, 6)
            x = rng.randint(0, 24)
            _rect(img, x, y, x + rng.randint(3, 8), y + 1, max(0, base - 1) if rng.random() < .6 else min(5, base + 1))
        for x in (3, 28):
            img[y0 + 4][x] = 6                           # nails
    for x in (0, 1, 30, 31):                             # stringers
        for y in range(32):
            img[y][x] = 1 if x in (1, 30) else 6
    return img


def ground_textures():
    """The towns' own gnd_ pictures, which live in set 006 with Twinleaf, Sandgem and Route 219."""
    foam = _foam_frames()
    soil = _canvas(16, 16)
    _blob(soil, 7.5, 7.5, 7.6, 7.6, 1)
    _blob(soil, 7, 7, 6.2, 6.2, 2)
    rng = random.Random(101)
    for _ in range(30):
        x, y = rng.randint(1, 14), rng.randint(1, 14)
        if soil[y][x]:
            soil[y][x] = rng.choice((1, 3))
    return {
        "gnd_stone": kit.tex(_pond_stone(), "000000 5a4636 7d6248 8a8578 a8a294 c6c0b0 dcd6c8 5d8a62 3e3630", "cut"),
        "gnd_fence": kit.tex(_fence(), "000000 6b6a63 98958c c9c6ba e8e4d8 f7f3e8", "cut"),
        "gnd_wood": kit.tex(_wood(), "3e3024 4a3826 66503a 82664c a07a5c b89470"),
        "gnd_reeds": kit.tex(_plants(103, 17, (2, 3, 3, 4), heads=(7, 8), tall=(5, 13)),
                             "000000 2d4f38 3f6b46 558356 6f9a66 8db47e b5c996 7a5c3e a07a52", "cut"),
        "gnd_dune": kit.tex(_plants(107, 22, (2, 3, 3, 4, 5), tall=(7, 17), lean=8),
                            "000000 55663e 6f7f4c 8a9a60 a8b078 c8c090 e2d8ae", "cut"),
        "gnd_flowers": kit.tex(_flowers(), "000000 2f5a3a 3f7a4c 57a05e 74bc72 f2e6ae f7f3e2 e8a8b8 a8c8ec d97a9c f0d878", "cut"),
        "gnd_shells": kit.tex(_shells(), "000000 c9a98a e8d3b8 f7ead2 d9a8a0 b98a7a 9ab0b8", "cut"),
        "gnd_foam": kit.tex(foam[0], "000000 a8d2e8 d2ecf2 ffffff", "cut", frames=foam, ticks=7),
        "gnd_water": kit.tex(_shine(), "dff2f2 ffffff bfe2ea", "soft"),
        "gnd_ice": kit.tex(_ice(), "000000 a8d2e8 d2ecf2 ffffff 7ab6d4", "cut"),
        "gnd_shade": kit.tex(_shade_img(), "24382c", "soft"),
        "gnd_soil": kit.tex(soil, "000000 4a3828 66503a 7d6248", "cut"),
        "gnd_plank": kit.tex(_plank(), "66503a 82664c a07a5c bc9a74 d0b48c e2cda6 4a3826"),
    }


# --- drawing in the towns ---------------------------------------------------------------------

def _card(p, mat, w, h, yaw=0.0, lean=.05, flip=False):
    """One upright plant picture with its normal pointing up, so the field light treats it like the
    ground it grows from rather than leaving it in the shade a south-facing wall gets."""
    u = (1, 0) if flip else (0, 1)
    with p.at(0, 0, 0, yaw=yaw):
        p.quad(mat, (-w / 2, h, -lean), (-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, h, -lean),
               [(u[0], 0), (u[0], 1), (u[1], 1), (u[1], 0)], (0, 1, 0))


def _clump(p, mat, x, y, z, w, h, seed=0, shade=True):
    with p.at(x, y, z):
        if shade:
            p.flat("gnd_shade", -w * .42, -w * .3, w * .42, w * .3, .015,
                   uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
        for k, yaw in enumerate((-14, 24, 58)):
            _card(p, mat, w * (1, .88, .76)[k], h * (1, .92, .84)[k], yaw + seed * 13, flip=(k + seed) % 2 == 0)


def _fence_run(p, x0, z0, x1, z1, h=.74):
    """A run of pickets with a real post at each joint and at both ends, which is most of what the
    stock leaning panels were missing."""
    length = math.hypot(x1 - x0, z1 - z0)
    yaw = -math.degrees(math.atan2(z1 - z0, x1 - x0))
    with p.at(x0, 0, z0, yaw=yaw):
        p.flat("gnd_shade", 0, -.16, length, .2, .012, uv=[(.5, 0), (.5, 1), (.5, 1), (.5, 0)], div=(1, 1))
        lean = .42 if abs(z1 - z0) > abs(x1 - x0) else 0.0   # side runs tip toward the camera, or they vanish edge-on
        p.quad("gnd_fence", (0, h, lean), (0, 0, 0), (length, 0, 0), (length, h, lean),
               [(0, 0), (0, 1), (length, 1), (length, 0)], (0, .35, 1))
        n = max(1, round(length / 1.5))
        for k in range(n + 1):
            x = length * k / n
            p.box("gnd_wood", .12, h + .03, .12, x=x)
            p.box("gnd_wood", .17, .045, .17, y=h + .03, x=x)


def _boardwalk(p, x, z0, z1, w=1.7):
    """A low boardwalk over the sand, which is how the way to the sea explains itself."""
    p.flat("gnd_shade", x - w / 2 - .12, z0, x + w / 2 + .12, z1, .012,
           uv=[(0, .5), (0, .5), (1, .5), (1, .5)], div=(1, 1))
    p.flat("gnd_plank", x - w / 2, z0, x + w / 2, z1, .07,
           uv=[(0, z0), (0, z1), (1, z1), (1, z0)], div=(1, max(1, round(z1 - z0))))
    for side in (-1, 1):                                 # the stringers you can see from the side
        sx = x + side * w / 2
        p.quad("gnd_wood", (sx, .07, z0), (sx, 0, z0), (sx, 0, z1), (sx, .07, z1),
               [(z0, 0), (z0, .2), (z1, .2), (z1, 0)], (side, 0, 0))
    z = z0 + .5
    while z < z1:                                        # stub posts, mostly buried in the sand
        for side in (-1, 1):
            p.box("gnd_wood", .12, .16, .12, x=x + side * (w / 2 - .06), z=z)
        z += 2.0


def _driftwood(p, x, y, z, yaw, length=1.9):
    with p.at(x, y, z, yaw=yaw):
        p.flat("gnd_shade", -length * .55, -.3, length * .55, .34, .012,
               uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
        with p.at(0, .13, 0, pitch=90):
            p.tube("gnd_wood", [(.05, -length / 2), (.13, -length * .3), (.15, 0), (.11, length * .32),
                                (.04, length / 2)], n=8, rate=(.25, .5))
        with p.at(length * .22, .2, .05, yaw=38, pitch=68):
            p.tube("gnd_wood", [(.07, 0), (.05, .34), (.02, .62)], n=7, rate=(.25, .5))


def twinleaf(defs):
    """MAP_000 from Platinum's chunk: a stone pond bank with reeds, tidy garden fences, and flowers.

    Nothing else. The paths, trees and lawn do most of this town, and they're the shared pictures."""
    c = city_kit.Chunk("000")
    c.drop(lambda mat, mid, corners: mat.startswith("imped")
           or (mat.startswith("nsandp") and 13 < mid[0] < 19 and mid[2] < 3.5)
           or (mat.startswith(("s_snow04", "s_sonwp")) and 20 < mid[0] < 27 and 3 < mid[2] < 5.5))
    bank = next(m for n, m in c.materials.items() if n.startswith("seaside3"))
    bank.update(texture="gnd_stone", palette="gnd_stone", size=[32, 32])
    p = kit.Piece(defs)
    for x0, x1 in ((6.5, 11.5), (20.5, 25.5)):           # the two gardens, on the stock footprint
        _fence_run(p, x0, 3.5, x1, 3.5)
        _fence_run(p, x1, .5, x0, .5)
        _fence_run(p, x0, .5, x0, 3.5)
        _fence_run(p, x1, 3.5, x1, .5)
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
    for x, z, seed in ((19.2, 28.3, 1), (19.3, 31.0, 2), (12.8, 31.2, 3)):
        _clump(p, "gnd_reeds", x, -.48, z, 1.2, 1.12, seed=seed, shade=False)
    p.flat("gnd_water", 12.4, 27.4, 19.6, 31.8, -.465,   # soft light, over Platinum's own ripples
           uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
    for ix, iz, iw in ((12.3, 27.3, 2.2), (15.4, 27.25, 1.5), (12.25, 29.6, 1.4)):
        p.flat("gnd_ice", ix, iz, ix + iw, iz + iw * .45, -.455, uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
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


def sandgem(defs):
    """MAP_007 from Platinum's chunk, plus the trail, dune grass, shells and the boardwalk south.

    There's no sea in this chunk -- the first sea tile is nine tiles south -- so the town notices it
    through warm dry sand, grass where the sand meets the trees, and a walk that plainly goes there.
    Rowan's lab and every door, sign and person stay where they were."""
    c = city_kit.Chunk("007")
    c.drop(lambda mat, mid, corners: mat.startswith("imped"))
    p = kit.Piece(defs)
    _trail(p, defs)
    _fence_run(p, 6.0, 27.5, 20.0, 27.5)                 # the long run that closes the south-west
    _fence_run(p, 14.5, 6.5, 20.25, 6.5)
    _fence_run(p, 14.5, 9.5, 14.5, 6.5)
    _fence_run(p, 0.0, 10.5, 6.0, 10.5)
    _boardwalk(p, 22.5, 26.2, 32.0)
    for k, (x, z) in enumerate(((29.8, 18.5), (29.8, 21.0), (29.8, 24.5), (20.6, 17.6), (20.2, 26.4),
                                (26.2, 26.7), (20.3, 29.5), (25.8, 30.5), (28.6, 16.6))):
        _clump(p, "gnd_dune", x, 0, z, 1.1, .62, seed=k)
    for x, z, r in ((24.2, 19.3, .9), (28.2, 22.4, 1.1), (20.9, 24.6, .8), (26.4, 25.2, .9), (24.4, 29.6, .8)):
        p.flat("gnd_shells", x - r / 2, z - r / 2, x + r / 2, z + r / 2, .014,
               uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
    c.add(p)
    return c.pack()


def shore(defs):
    """MAP_008, Route 219's shore, from Platinum's chunk with its collision untouched.

    The waves are drawn from the chunk's own hamabe faces, so the foam follows every inlet and the
    island without anyone tracing a coastline by hand. Each of those faces slopes from the sand at
    y0 to the sea at y-0.5; the foam takes the lower part of that slope and the crest climbs it."""
    c = city_kit.Chunk("008")
    p = kit.Piece(defs)
    _boardwalk(p, 22.5, 0.0, 5.2)
    for me in c.meshes:
        if not me["material"].startswith("hamabe"):
            continue
        for f in me["quads"]:
            pts = [me["positions"][i] for i in f]
            high = [q for q in pts if q[1] > -.25]
            low = [q for q in pts if q[1] <= -.25]
            if len(high) != 2 or len(low) != 2:
                continue
            high.sort()
            low.sort()
            if abs(high[0][0] - low[0][0]) + abs(high[0][2] - low[0][2]) > \
               abs(high[0][0] - low[1][0]) + abs(high[0][2] - low[1][2]):
                low.reverse()
            band = lambda a, b, t: tuple(a[k] + (b[k] - a[k]) * t + (.02 if k == 1 else 0) for k in range(3))  # noqa: E731
            a, b = band(high[0], low[0], .18), band(high[1], low[1], .18)
            d, e = band(high[0], low[0], 1.25), band(high[1], low[1], 1.25)
            d, e = (d[0], -.47, d[2]), (e[0], -.47, e[2])   # out over the sea, flat
            length = math.hypot(b[0] - a[0], b[2] - a[2])
            u = (a[0] + a[2]) / 4
            corners, uvs = [a, d, e, b], [(u, 0), (u, 1), (u + length / 4, 1), (u + length / 4, 0)]
            if sum((q[2] - r[2]) * (q[0] + r[0]) for q, r in zip(corners, corners[1:] + corners[:1])) < 0:
                corners, uvs = [corners[0], *reversed(corners[1:])], [uvs[0], *reversed(uvs[1:])]
            p.quad("gnd_foam", *corners, uvs, (0, 1, 0))
    for k, (x, z) in enumerate(((19.6, 3.4), (26.3, 2.6), (26.5, 5.6), (13.6, 2.2), (10.4, 5.4), (19.4, 8.6),
                                (25.6, 9.4), (8.4, 13.6), (21.6, 14.4), (12.4, 21.6), (18.4, 25.6))):
        _clump(p, "gnd_dune", x, 0, z, 1.15, .64, seed=k + 4)
    for x, z, r in ((17.2, 5.8, 1.0), (13.4, 10.2, .9), (20.4, 7.4, .8), (15.6, 24.4, 1.0), (11.8, 13.4, .8)):
        p.flat("gnd_shells", x - r / 2, z - r / 2, x + r / 2, z + r / 2, .014,
               uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
    _driftwood(p, 21.2, 0, 13.6, -24, 2.1)               # on blocked sand east of the inlet
    _driftwood(p, 9.2, 0, 11.2, 31, 1.5)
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
