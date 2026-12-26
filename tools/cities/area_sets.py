#!/usr/bin/env python3
"""Gives each area only the ground pictures its own maps use.

The builders keep their pictures together in the source sets (006, 008, 015, 083 ...), which no area loads any more. This step reads the finished maps and
writes a small set per area, because the game holds the player's area and up to four neighbouring ones in texture memory at once.

  ~/.venvs/desmume/bin/python tools/cities/area_sets.py            # after any map or picture changed
  ~/.venvs/desmume/bin/python tools/cities/area_sets.py --check    # shipped sets match the maps and pictures
"""
from __future__ import annotations

import argparse
import json

import city_kit
from city_kit import ROOT, mapdata, nsbmd, nsbtx

AREAS = {                       # area data file: (set the pictures come from, set written for it)
    "area_data_090": ("008", "088"),      # Floaroma Town
    "area_data_091": ("008", "089"),      # Eterna City
    "area_data_092": ("008", "090"),      # Valley Windworks, outside
    "area_data_008": ("008", "091"),      # Routes 204 north, 205 and 211 west, Floaroma Meadow, Fuego Ironworks, Eterna Forest's edge
    "area_data_006": ("006", "092"),      # Twinleaf, Sandgem, Jubilife and the routes between them
    "area_data_015": ("015", "093"),      # Canalave and the islands
    "area_data_007": ("007", "094"),      # Oreburgh
    "area_data_009": ("009", "095"),      # Hearthome and around
    "area_data_010": ("010", "096"),      # Solaceon, Celestic and around
    "area_data_011": ("011", "097"),      # Veilstone and around
    "area_data_012": ("012", "098"),      # Pastoria and around
    "area_data_013": ("013", "099"),      # Sunyshore and around
    "area_data_014": ("014", "100"),      # Snowpoint and around
    "area_data_017": ("017", "101"),
    "area_data_018": ("018", "102"),
    "area_data_019": ("019", "103"),
    "area_data_079": ("077", "104"),      # Route 218
    "area_data_080": ("078", "105"),
    "area_data_081": ("079", "106"),      # Route 206
    "area_data_082": ("080", "107"),
    "area_data_083": ("081", "108"),
    "area_data_084": ("082", "109"),
    "area_data_085": ("083", "110"),      # Verity Bluffs
}
MAPS = ROOT / "res/field/maps"
FILLER = "MAP_HEADER_EVERYWHERE"        # the mountains and forest between areas: drawn with the pictures of whichever area is near
REACH = 2                               # how many chunks away the camera can still see filler


def chunks_by_area():
    """{area data file: every map chunk drawn under one of its headers}"""
    area = {f"MAP_HEADER_{p.parent.name.upper()}": json.loads(p.read_text())["areaData"] for p in MAPS.glob("*/header.json")}
    out = {}
    for g in json.loads((MAPS / "groups.json").read_text()):
        for row_h, row_m in zip(g["headers"], g["maps"]) if g.get("headers") else ():
            for h, m in zip(row_h, row_m):
                if m != "MAP_NONE" and h in area:
                    out.setdefault(area[h], set()).add(m[4:])
        if not g.get("headers"):                          # a group with one header for the whole map
            for h in [v for k, v in g.items() if k == "header"]:
                out.setdefault(area.get(h), set()).update(m[4:] for row in g["maps"] for m in row if m != "MAP_NONE")
    return out


def filler_by_area():
    """{area data file: the filler chunks close enough to be seen from it}"""
    area = {f"MAP_HEADER_{p.parent.name.upper()}": json.loads(p.read_text())["areaData"] for p in MAPS.glob("*/header.json")}
    out = {}
    g = json.loads((MAPS / "groups.json").read_text())[0]              # the overworld
    maps, heads = g["maps"], g["headers"]
    for z, row in enumerate(heads):
        for x, h in enumerate(row):
            if h == FILLER or maps[z][x] == "MAP_NONE" or h not in area:
                continue
            for z2 in range(max(z - REACH, 0), min(z + REACH + 1, len(maps))):
                for x2 in range(max(x - REACH, 0), min(x + REACH + 1, len(row))):
                    if heads[z2][x2] == FILLER and maps[z2][x2] != "MAP_NONE":
                        out.setdefault(area[h], set()).add(maps[z2][x2][4:])
    return out


def used(chunks):
    """Names of the pictures and palettes these chunks draw with."""
    texs, pals = set(), set()
    for c in chunks:
        model = nsbmd.parse_bmd(mapdata.unpack((ROOT / city_kit.DATA.format(c)).read_bytes())["model"])["models"][0]
        for m in nsbmd.model_to_mesh(model, (0, 0))["materials"]:
            texs.add(m["texture"])
            pals.add(m["palette"])
    return texs, pals


def build():
    out, chunks, filler = {}, chunks_by_area(), filler_by_area()
    for name, (source, target) in AREAS.items():
        assert json.loads((ROOT / f"res/field/area_data/{name}.json").read_text())["mapTextureSet"] == f"map_texture_set_{target}", name
        texs, pals = used(chunks[name])
        shared = nsbtx.parse((ROOT / city_kit.SETS.format(source)).read_bytes())
        lost = texs - {t["name"] for t in shared["textures"]} | pals - {p["name"] for p in shared["palettes"]}
        if lost:
            print(f"  {name}: not in set {source}: {sorted(lost)}")
        near = used(filler.get(name, ()))          # some sets never had all of the filler's pictures, in the original too
        texs, pals = texs | near[0], pals | near[1]
        blob = nsbtx.build([t for t in shared["textures"] if t["name"] in texs], [p for p in shared["palettes"] if p["name"] in pals])
        out[ROOT / city_kit.SETS.format(target)] = blob
        print(f"  {name}: {len(chunks[name])} chunks and {len(filler.get(name, ()))} filler, {sum(t['name'] in texs for t in shared['textures'])} of {len(shared['textures'])} pictures, {sum(nsbtx.vram_usage(nsbtx.parse(blob)))} bytes")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    with city_kit.locked():
        city_kit.write_or_check(build(), a.check)


if __name__ == "__main__":
    main()
