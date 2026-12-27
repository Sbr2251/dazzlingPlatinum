#!/usr/bin/env python3
"""Sync worn grass, flower beds and the Route 218 copy of Canalave paving.

Run after regenerating the outdoor texture sets. Uses only checked-in BTX
data. With --check, report stale sets without rewriting any files.
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
import nsbtx

SETS = ROOT / "res/field/mapmodels/texture_sets"
PAVING = "b2_c3bay_yuka1"


def path(number):
    return SETS / f"map_texture_set_{number:03d}.nsbtx"


def entry(atlas, kind, name):
    return next(item for item in atlas[kind] if item["name"] == name)


def grass_backing(atlas, name, palette, slots, accents):
    """Retain the worn path or leaf silhouette over the surrounding grass.

    Keep the original accent indices reserved, so repeating the conversion
    never changes the silhouette. Preserve index zero on cutout textures.
    """
    grass = entry(atlas, "textures", "ngrass")
    colours = entry(atlas, "palettes", "grass")["colors"]
    tex = entry(atlas, "textures", name)
    pal = entry(atlas, "palettes", palette)
    assert grass["fmt"] == tex["fmt"] == 3 and grass["w"] == grass["h"] == 16
    assert not (set(slots) & accents.keys()) and len(slots) == len(colours) == 8
    assert not tex["c0"] or 0 not in slots
    _, ground = nsbtx.decode(grass, colours)
    _, indices = nsbtx.decode(tex, pal["colors"])
    packed = bytearray()
    for y, row in enumerate(indices):
        for x, old in enumerate(row):
            idx = old if old in accents or (tex["c0"] and old == 0) else slots[ground[y % 16][x % 16]]
            if x % 2:
                packed[-1] |= idx << 4
            else:
                packed.append(idx)
    tex["data"] = bytes(packed)
    # If shades share a destination, keep the last shade in the pair.
    for slot, colour in zip(slots, colours):
        pal["colors"][slot] = colour
    for slot, rgb in accents.items():
        pal["colors"][slot] = nsbtx.bgr555(rgb)
    pal.pop("data", None)


def sync(number, original):
    atlas = nsbtx.parse(original)
    if number == 77:
        # Everspring inherits Canalave's textures. The older 16px paving
        # cannot use the 256px named override, while the 64px version can.
        source = nsbtx.parse(path(15).read_bytes())
        for kind in ("textures", "palettes"):
            entry(atlas, kind, PAVING).update(entry(source, kind, PAVING))
    else:
        # hage has only eight palette entries. Reserve 5 and 6 for the
        # original scuffed details and group the closest grass shades.
        grass_backing(atlas, "hage", "hage", (0, 1, 1, 3, 4, 4, 2, 7),
                      {5: (144, 196, 104), 6: (160, 184, 96)})
        if number == 8:
            grass_backing(atlas, "t3_fl_g", "t3_fl_g_pl", (6, 8, 9, 10, 12, 13, 14, 15),
                          {1: (40, 132, 64), 2: (56, 168, 80), 3: (48, 152, 72),
                           5: (88, 192, 96), 7: (80, 184, 88), 11: (104, 208, 112)})
    result = nsbtx.build(atlas["textures"], atlas["palettes"],
                         keep_offsets=number != 77, pal_flag=atlas["header"]["pal_flag"])
    decoded = nsbtx.parse(result)
    if number == 77:
        assert sum(nsbtx.vram_usage(decoded)) <= 160 * 1024
    else:
        assert len(result) == len(original)
    for kind in ("textures", "palettes"):
        assert len(atlas[kind]) == len(decoded[kind])
        for item, check in zip(atlas[kind], decoded[kind]):
            assert item["name"] == check["name"]
            if kind == "textures":
                assert all(item.get(k) == check.get(k) for k in ("w", "h", "fmt", "c0", "data", "index"))
            else:
                assert check["colors"][:len(item["colors"])] == item["colors"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale = False
    for number in (6, 8, 77):
        original = path(number).read_bytes()
        result = sync(number, original)
        if original != result:
            stale = True
            print("Stale" if args.check else "Updating", path(number))
            if not args.check:
                path(number).write_bytes(result)
    return int(args.check and stale)


if __name__ == "__main__":
    sys.exit(main())
