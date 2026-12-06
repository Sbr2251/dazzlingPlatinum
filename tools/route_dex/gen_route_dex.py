#!/usr/bin/env python3
"""Route Dex table: the wild species listed on each map's route card.

Reads every res/field/maps/<map>/encounters.json and writes include/generated/route_dex_table.h,
which src/route_dex.c includes. Rerun after changing a map's encounters:
    python3 tools/route_dex/gen_route_dex.py            # write the header (and the bit registry)
    python3 tools/route_dex/gen_route_dex.py --check    # exit 1 if either is stale (static_checks)
    python3 tools/route_dex/gen_route_dex.py --dump     # print the routes in browse order
    python3 tools/route_dex/gen_route_dex.py --test     # generator self-test

Listed species (distinct, in this order of first appearance, at most ROUTE_DEX_MAX_SPECIES):
    land_encounters, day, night, the GBA slots (ruby, sapphire, emerald, firered, leafgreen),
    surf_encounters, old_rod_encounters, good_rod_encounters, super_rod_encounters.
Not listed: swarms, radar, the Unown form table (unown_table / rate_form*), Trophy Garden
daily_encounters, the Great Marsh lookout and honey-tree tables, SPECIES_NONE.

Time mark: a species found only in the `day` list is ROUTE_DEX_TIME_DAY, only in `night`
ROUTE_DEX_TIME_NIGHT; anywhere else too (land, GBA, surf, rods, or both day and night) ANY.

Key: the map directory name upper-cased is its MAP_HEADER_* constant (route_202 ->
MAP_HEADER_ROUTE_202), checked against generated/map_headers.txt.

Browse order (prev/next on the Town Map, RouteDex_RouteMapHeader): routes first, by number
(Route 201 ... Route 230); a split route's halves in story order (204 south then north, 205 south
then north, 210 south then north, 211 west then east, 212 north then south) and a route's
buildings right after it (Route 209 then the Lost Tower floors). Then every other area
(towns, caves, lakes, ...) alphabetically by map name, with numbers compared numerically
(great_marsh_2 before great_marsh_10), which keeps a dungeon's floors together.

Save bits: each tile owns a bit of the route's u32 "encountered" mask in the save. The bit is
assigned once and kept in tools/route_dex/route_dex_bits.json (map -> species in bit order,
append-only, like generated/vars_flags.txt), so editing a map's encounters never moves another
tile's saved progress. A species dropped from a map keeps its bit reserved.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / "res" / "field" / "maps"
MAP_HEADERS = ROOT / "generated" / "map_headers.txt"
SPECIES_TXT = ROOT / "generated" / "species.txt"
ROUTE_DEX_H = ROOT / "include" / "route_dex.h"
OUT = ROOT / "include" / "generated" / "route_dex_table.h"
BITS = ROOT / "tools" / "route_dex" / "route_dex_bits.json"

LAND_KEYS = ["land_encounters"]
TIME_KEYS = ["day", "night"]
GBA_KEYS = ["ruby", "sapphire", "emerald", "firered", "leafgreen"]
WATER_KEYS = ["surf_encounters", "old_rod_encounters", "good_rod_encounters", "super_rod_encounters"]
SAVE_MASK_BITS = 24  # bits 0-23 of the per-map save word (src/route_dex.c)

TIME_ANY, TIME_DAY, TIME_NIGHT = 0, 1, 2
TIME_NAMES = {TIME_ANY: "ROUTE_DEX_TIME_ANY", TIME_DAY: "ROUTE_DEX_TIME_DAY", TIME_NIGHT: "ROUTE_DEX_TIME_NIGHT"}

# Split routes: story order of the halves (default: alphabetical)
SPLIT_ORDER = {
    "route_204": ["south", "north"],
    "route_205": ["south", "north"],
    "route_210": ["south", "north"],
    "route_211": ["west", "east"],
    "route_212": ["north", "south"],
}


class GenError(Exception):
    pass


def max_species():
    m = re.search(r"#define\s+ROUTE_DEX_MAX_SPECIES\s+(\d+)", ROUTE_DEX_H.read_text())
    if not m:
        raise GenError(f"{ROUTE_DEX_H}: no ROUTE_DEX_MAX_SPECIES")
    return int(m.group(1))


def known_names(path):
    return {line.split()[0] for line in path.read_text().splitlines() if line.strip() and not line.startswith("#")}


def species_of(entry):
    return entry["species"] if isinstance(entry, dict) else entry


def card_species(enc):
    """[(species, timeMark)] in card order for one encounters.json dict."""
    order, sources = [], {}

    def add(key, entries):
        for e in entries or []:
            s = species_of(e)
            if not s or s == "SPECIES_NONE":
                continue
            if s not in sources:
                order.append(s)
                sources[s] = set()
            sources[s].add(key)

    for key in LAND_KEYS + TIME_KEYS + GBA_KEYS + WATER_KEYS:
        add(key, enc.get(key))

    out = []
    for s in order:
        src = sources[s]
        if src == {"day"}:
            mark = TIME_DAY
        elif src == {"night"}:
            mark = TIME_NIGHT
        else:
            mark = TIME_ANY
        out.append((s, mark))
    return out


def natural_key(name):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


def browse_key(name):
    m = re.match(r"route_(\d+)(?:_(.*))?$", name)
    if m:
        num, rest = int(m.group(1)), m.group(2) or ""
        split = SPLIT_ORDER.get(f"route_{num}")
        if split and rest in split:
            return (0, num, 0, split.index(rest), "")
        # the route itself, then its buildings (route_209_lost_tower_*)
        return (0, num, 0 if not rest else 1, 0, natural_key(rest))
    return (1, 0, 0, 0, natural_key(name))


def load_routes():
    limit = max_species()
    headers = known_names(MAP_HEADERS)
    species_names = known_names(SPECIES_TXT)
    routes = []
    for path in sorted(MAPS.glob("*/encounters.json")):
        name = path.parent.name
        enc = json.loads(path.read_text())
        tiles = card_species(enc)
        if not tiles:
            continue
        header = "MAP_HEADER_" + name.upper()
        if header not in headers:
            raise GenError(f"{path.relative_to(ROOT)}: no {header} in generated/map_headers.txt")
        for s, _ in tiles:
            if s not in species_names:
                raise GenError(f"{path.relative_to(ROOT)}: unknown species {s}")
        if len(tiles) > limit:
            raise GenError(f"{path.relative_to(ROOT)}: {len(tiles)} species, more than ROUTE_DEX_MAX_SPECIES ({limit}); "
                           "raise it in include/route_dex.h (R2's card layout must fit it)")
        routes.append({"map": name, "header": header, "tiles": tiles, "path": path})
    routes.sort(key=lambda r: browse_key(r["map"]))
    return routes


def assign_bits(routes, registry):
    """Returns the updated registry (map -> species in bit order); sets r['bits']."""
    new = {k: list(v) for k, v in registry.items()}
    for r in routes:
        bits = new.setdefault(r["map"], [])
        for s, _ in r["tiles"]:
            if s not in bits:
                bits.append(s)
        if len(bits) > SAVE_MASK_BITS:
            raise GenError(f"{r['map']}: {len(bits)} species bits assigned over time, more than the save mask's "
                           f"{SAVE_MASK_BITS}; retire unused ones in {BITS.relative_to(ROOT)} only with a save migration")
        r["bits"] = [bits.index(s) for s, _ in r["tiles"]]
    return new


def render(routes):
    lines = [
        "// Generated by tools/route_dex/gen_route_dex.py from res/field/maps/*/encounters.json and",
        "// tools/route_dex/route_dex_bits.json. Do not edit: rerun the script after changing encounters.",
        "// Included by src/route_dex.c only.",
        "#ifndef POKEPLATINUM_GENERATED_ROUTE_DEX_TABLE_H",
        "#define POKEPLATINUM_GENERATED_ROUTE_DEX_TABLE_H",
        "",
        f"#define ROUTE_DEX_TABLE_NUM_ROUTES {len(routes)}",
        f"#define ROUTE_DEX_TABLE_NUM_TILES  {sum(len(r['tiles']) for r in routes)}",
        f"#define ROUTE_DEX_TABLE_MAX_TILES  {max(len(r['tiles']) for r in routes)}",
        "",
        "// species, timeMark, save bit",
        "static const RouteDexTableTile sRouteDexTiles[ROUTE_DEX_TABLE_NUM_TILES] = {",
    ]
    first = 0
    for r in routes:
        lines.append(f"    // {r['map']}")
        for (s, mark), bit in zip(r["tiles"], r["bits"]):
            lines.append(f"    {{ {s}, {TIME_NAMES[mark]}, {bit} }},")
        r["first"] = first
        first += len(r["tiles"])
    lines += [
        "};",
        "",
        "// In browse order: mapHeaderID, first tile, tile count",
        "static const RouteDexTableRoute sRouteDexRoutes[ROUTE_DEX_TABLE_NUM_ROUTES] = {",
    ]
    for r in routes:
        lines.append(f"    {{ {r['header']}, {r['first']}, {len(r['tiles'])} }},")
    lines += ["};", "", "#endif // POKEPLATINUM_GENERATED_ROUTE_DEX_TABLE_H", ""]
    return "\n".join(lines)


def render_bits(registry, routes):
    order = [r["map"] for r in routes] + sorted(k for k in registry if k not in {r["map"] for r in routes})
    body = ",\n".join(f'    "{k}": [' + ", ".join(f'"{s}"' for s in registry[k]) + "]" for k in order)
    return "{\n" + body + "\n}\n"


def generate():
    routes = load_routes()
    registry = json.loads(BITS.read_text()) if BITS.exists() else {}
    registry = assign_bits(routes, registry)
    return routes, render(routes), render_bits(registry, routes)


def self_test():
    routes, header, _ = generate()
    by = {r["map"]: r for r in routes}
    r202 = dict(by["route_202"]["tiles"])
    names = lambda d: {s.replace("SPECIES_", "").title(): m for s, m in d.items()}
    got = names(r202)
    want = {"Shinx": 0, "Bidoof": 0, "Starly": 0, "Kricketot": 0, "Taillow": 0, "Pidove": 0,
            "Purrloin": TIME_NIGHT, "Poochyena": TIME_NIGHT, "Growlithe": 0}
    errs = []
    if got != want:
        errs.append(f"route_202: got {got}, want {want}")
    for s in ("Zigzagoon", "Sentret"):
        if s in got:
            errs.append(f"route_202: {s} (swarm/radar) must not be listed")
    order = [r["map"] for r in routes]
    if order[0] != "route_201" or order.index("route_204_south") > order.index("route_204_north"):
        errs.append(f"browse order: {order[:8]}")
    if order.index("route_209_lost_tower_1f") != order.index("route_209") + 1:
        errs.append("browse order: Lost Tower should follow Route 209")
    if max(len(r["tiles"]) for r in routes) > max_species():
        errs.append("limit")
    # time-mark rules on a synthetic table
    t = dict(card_species({"land_encounters": [{"species": "SPECIES_A"}], "day": ["SPECIES_A", "SPECIES_B"],
                           "night": ["SPECIES_C", "SPECIES_B"], "ruby": ["SPECIES_D"], "radar": ["SPECIES_E"],
                           "swarms": ["SPECIES_F"], "surf_encounters": [{"species": "SPECIES_NONE"}],
                           "super_rod_encounters": [{"species": "SPECIES_G"}], "day2": []}))
    if t != {"SPECIES_A": 0, "SPECIES_B": 0, "SPECIES_C": TIME_NIGHT, "SPECIES_D": 0, "SPECIES_G": 0}:
        errs.append(f"synthetic time marks: {t}")
    # bits stay put when a species is inserted earlier in the card
    reg = assign_bits([{"map": "m", "tiles": [("SPECIES_A", 0), ("SPECIES_B", 0)]}], {})
    rr = {"map": "m", "tiles": [("SPECIES_C", 0), ("SPECIES_A", 0), ("SPECIES_B", 0)]}
    assign_bits([rr], reg)
    if rr["bits"] != [2, 0, 1]:
        errs.append(f"stable bits: {rr['bits']}")
    for e in errs:
        print("gen_route_dex self-test:", e)
    if not errs:
        print(f"gen_route_dex self-test: ok ({len(routes)} routes, max {max(len(r['tiles']) for r in routes)} species)")
    return 1 if errs else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if the header or bit registry is stale")
    ap.add_argument("--dump", action="store_true", help="print the routes in browse order")
    ap.add_argument("--test", action="store_true", help="run the generator self-test")
    args = ap.parse_args(argv)
    try:
        if args.test:
            return self_test()
        routes, header, bits = generate()
    except GenError as e:
        print(f"gen_route_dex: {e}")
        return 1
    if args.dump:
        for i, r in enumerate(routes):
            tiles = ", ".join(s.replace("SPECIES_", "").title() + {0: "", 1: " (DAY)", 2: " (NIGHT)"}[m]
                              for s, m in r["tiles"])
            print(f"{i:3d} {r['map']}: {tiles}")
        return 0
    if args.check:
        stale = []
        if not OUT.exists() or OUT.read_text() != header:
            stale.append(f"{OUT.relative_to(ROOT)} is stale")
        if not BITS.exists() or BITS.read_text() != bits:
            stale.append(f"{BITS.relative_to(ROOT)} is stale")
        for s in stale:
            print(f"{s}: run python3 tools/route_dex/gen_route_dex.py")
        return 1 if stale else 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(header)
    BITS.write_text(bits)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(routes)} routes) and {BITS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
