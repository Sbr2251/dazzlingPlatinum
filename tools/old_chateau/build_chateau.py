#!/usr/bin/env python3
"""Builds the inside of the Old Chateau: MAP_509..519, the rooms as they are after the furniture has moved (MAP_690, MAP_691), their
textures (map_texture_set_065), the candle and portrait animations, and where everything stands.

  ~/.venvs/desmume/bin/python tools/old_chateau/build_chateau.py            # write everything
  ~/.venvs/desmume/bin/python tools/old_chateau/build_chateau.py --print    # floor plans
  ~/.venvs/desmume/bin/python tools/old_chateau/build_chateau.py --check    # shipped files match this source
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("tools/old_chateau", "tools/verity_bluffs", "tools/lake_verity", "tools/canalave", "tools/coronet_lava")]
import mapdata  # noqa: E402
import narc  # noqa: E402
import rooms  # noqa: E402
import textures  # noqa: E402
from build_canalave import merge_non_overlapping_bdhc, sloped_z_plate  # noqa: E402

DATA, MAPS = ROOT / "res/field/mapmodels/data", ROOT / "res/field/maps"
TEXSET = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_065.nsbtx"
ANIMATIONS = ROOT / "res/prebuilt/data/fldtanime.narc"
STAND = 1.0                              # drawn height 0 is one tile above the world's zero
LIMIT = 0x60000

W = "WARP_OLD_CHATEAU"
# events of each map: id -> (x, z). Heights follow from the floor.
PLACES = {
    "old_chateau": {"WARP_OLD_CHATEAU_SIDE_ROOMS_1": (10, 10), "WARP_OLD_CHATEAU_SIDE_ROOMS_2": (26, 15), "WARP_OLD_CHATEAU_DINING_AREA": (22, 10), "WARP_OLD_CHATEAU_CORRIDOR": (24, 4), "WARP_ETERNA_FOREST": (16, 27),
                    "OldChateau_Statue": (12, 12), "OldChateau_Clock": (7, 16), "OldChateau_BoardedDoor": (5, 15), "OldChateau_GirlOnGallery": (15, 9), "LOCALID_GIRL": (9, 9)},
    "old_chateau_side_rooms": {"WARP_OLD_CHATEAU_1": (4, 13), "WARP_OLD_CHATEAU_2": (28, 13), "LOCALID_ITEM_OLD_GATEAU": (29, 7), "OldChateauSideRooms_Notebook": (25, 10), "OldChateauSideRooms_SomethingMoves": (17, 8)},
    "old_chateau_dining_area": {W: (19, 12), "LOCALID_OLD_MAN": (19, 6), "LOCALID_ITEM_RARE_CANDY": (6, 7), "LOCALID_ITEM_BIG_PEARL": (30, 12), "FLAG_OBTAINED_HIDDEN_OLD_CHATEAU_DINING_AREA_HONEY": (4, 11), "LOCALID_OLD_CHATEAU_ALPHA": (27, 9), "OldChateauDiningArea_Fireplace": (19, 5), "OldChateauDiningArea_Dish": (17, 9)},
    "old_chateau_corridor": {W: (19, 6), "WARP_OLD_CHATEAU_BACK_WEST_ROOM": (4, 2), "WARP_OLD_CHATEAU_BACK_MIDDLE_WEST_ROOM": (11, 2), "WARP_OLD_CHATEAU_BACK_MIDDLE_ROOM": (19, 2), "WARP_OLD_CHATEAU_BACK_MIDDLE_EAST_ROOM": (27, 2),
                             "WARP_OLD_CHATEAU_BACK_EAST_ROOM": (34, 2), "OldChateauCorridor_Portrait": (7, 2), "OldChateauCorridor_Scratches": (30, 2)},
    "old_chateau_back_west_room": {"WARP_OLD_CHATEAU_CORRIDOR": (8, 9), "LOCALID_ITEM_DREAD_PLATE": (9, 6)},
    "old_chateau_back_middle_west_room": {"WARP_OLD_CHATEAU_CORRIDOR": (8, 9), "OldChateauBackMiddleWestRoom_TV": (8, 4)},
    "old_chateau_back_middle_room": {"WARP_OLD_CHATEAU_CORRIDOR": (8, 9), "LOCALID_POKEBALL_GENGARITE": (8, 6), "LOCALID_GIRL": (8, 8), "OldChateauBackMiddleRoom_Bed": (11, 5), "OldChateauBackMiddleRoom_Doll": (11, 8)},
    "old_chateau_back_middle_east_room": {"WARP_OLD_CHATEAU_CORRIDOR": (8, 9), "OldChateauBackMiddleEastRoom_Bed": (6, 6), "LOCALID_TWIN": (9, 5)},
    "old_chateau_back_east_room": {"WARP_OLD_CHATEAU_CORRIDOR": (8, 9), "LOCALID_ITEM_TM90": (8, 5)},
}
GONE = {"old_chateau_back_middle_west_room": {"LOCALID_ITEM_DREAD_PLATE"}, "old_chateau_back_middle_east_room": {"LOCALID_ITEM_TM90"}}      # seen through the wall from next door, when the rooms were drawn together


def plans(defs):
    """map ids -> (events directory, plan)"""
    return {
        (509,): ("old_chateau", rooms.hall(defs, False)), (690,): ("old_chateau", rooms.hall(defs, True)),
        (510, 511): ("old_chateau_dining_area", rooms.dining(defs, False)), (691, 511): ("old_chateau_dining_area", rooms.dining(defs, True)),
        (512,): ("old_chateau_side_rooms", rooms.library(defs)), (513, 514): ("old_chateau_corridor", rooms.corridor(defs)),
        (515,): ("old_chateau_back_west_room", rooms.lumber(defs)), (516,): ("old_chateau_back_middle_west_room", rooms.watching(defs)),
        (517,): ("old_chateau_back_middle_room", rooms.nursery(defs)), (518,): ("old_chateau_back_middle_east_room", rooms.beds(defs)),
        (519,): ("old_chateau_back_east_room", rooms.last(defs)),
    }


def reach(p, start):
    seen, todo = {start}, deque([start])
    while todo:
        x, z = todo.popleft()
        for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if n in p.walk and n not in seen and abs(p.walk[n] - p.walk[x, z]) < 1.25:
                seen.add(n)
                todo.append(n)
    return seen


def flat_grid(p, cx):
    sloped = {(x, z) for x0, z0, x1, z1, *_ in p.slopes for x in range(x0, x1) for z in range(z0, z1)}
    grid = [[None] * 32 for _ in range(32)]
    for (x, z), y in p.walk.items():
        if cx <= x < cx + 32 and (x, z) not in sloped:
            grid[z][x - cx] = y + STAND
    return grid


def sloped_x(x0, z0, x1, z1, a, b):
    from build_route import sloped_x_plate
    return sloped_x_plate(x0, z0, x1, z1, a, b)


def field_animations(packed):
    """Puts the chateau's moving pictures into the archive every field map shares, and leaves the rest of it alone."""
    header, btnf, files = narc.read_files(ANIMATIONS)
    table, entries, members = files[0], [], []
    count = int.from_bytes(table[:4], "little")
    assert len(table) == 4 + count * 52 and len(files) == count + 1
    for i, member in enumerate(files[1:]):
        if not table[4 + i * 52:].startswith(b"oc_"):
            entries.append(table[4 + i * 52:4 + (i + 1) * 52])
            members.append(member)
    at = next((i for i, e in enumerate(entries) if e.startswith(b"ef_")), len(entries))      # Eterna Forest's builder always puts its own last
    for name, (order, ticks, blob) in reversed(packed.items()):
        assert len(name) < 16 and len(order) < 18
        entries.insert(at, name.encode().ljust(16, b"\0") + b"".join(bytes((k, ticks - 1)) for k in order).ljust(36, b"\xff"))
        members.insert(at, blob)
    return narc.build(header, btnf, [len(entries).to_bytes(4, "little") + b"".join(entries), *members])


def build(show=False):
    blob, defs, packed = textures.pack()
    out = {TEXSET: blob, ANIMATIONS: field_animations(packed)}
    for ids, (name, p) in plans(defs).items():
        for i, map_id in enumerate(ids):
            cx = 32 * i
            perms = [[p.code.get((x, z), p.tile) if (x, z) in p.walk else p.code.get((x, z), rooms.BLOCKED) for x in range(cx, cx + 32)] for z in range(32)]
            plates = [(sloped_x if a == "x" else sloped_z_plate)(float(x0 - cx), float(z0), float(x1 - cx), float(z1), y0 + STAND, y1 + STAND) for x0, z0, x1, z1, a, y0, y1 in p.slopes if cx <= x0 < cx + 32]
            grid = flat_grid(p, cx)
            if not any(v is not None for row in grid for v in row) and not plates:
                grid[0][0] = STAND
            bdhc = mapdata.write_bdhc(mapdata.build_bdhc(merge_non_overlapping_bdhc(grid, plates)))
            if i:
                q = rooms.Plan(defs)
                q.flat("oc_void", 0, 0, 1, 1, -3, div=(1, 1))
                bmd = q.model(f"oc_{map_id}")
            else:
                bmd = p.model(f"oc_{map_id}")
            props = [{"model": k, "pos": [round((x - 16) * 65536), round((y + STAND) * 65536), round((z - 16) * 65536)], "rot": [0, 0, 0], "scale": [4096] * 3, "dummy": [0, 0]} for k, x, y, z in p.props] if not i else []
            assert len(bmd) <= LIMIT, (map_id, len(bmd))
            out[DATA / f"map_data_{map_id}.bin"] = mapdata.pack(b"".join(v.to_bytes(2, "little") for r in perms for v in r), mapdata.write_props(props), bmd, bdhc)
            print(f"  MAP_{map_id} {name}: model {len(bmd)} bytes")
        # what stands where
        path = MAPS / name / "events.json"
        events = json.loads(out[path].decode() if path in out else path.read_text())
        events["object_events"] = [o for o in events["object_events"] if o["id"] not in GONE.get(name, ())]
        solid = {(o["x"], o["z"]) for o in events["object_events"]}
        tv = 0
        for kind in ("bg_events", "object_events", "warp_events", "coord_events"):
            for o in events[kind]:
                key = o.get("id") or o.get("hidden_item") or o.get("script")
                if key in PLACES[name]:
                    o["x"], o["z"] = PLACES[name][key]
                    if key == "OldChateauBackMiddleWestRoom_TV":
                        o["x"] += tv
                        tv += 1
                t = o["x"], o["z"]
                near = [p.walk[a] for a in ((t[0], t[1] + 1), t, (t[0] - 1, t[1]), (t[0] + 1, t[1])) if a in p.walk]
                o["y"] = math.floor(p.walk.get(t, near[0] if near else 0) + .01) + 1
        out[path] = (json.dumps(events, indent=4) + "\n").encode()
        first = next(w for w in events["warp_events"] if p.code.get((w["x"], w["z"])) == rooms.MAT)
        seen = reach(p, (first["x"], first["z"]))
        for w in events["warp_events"]:
            assert (w["x"], w["z"]) in p.walk, (ids, w["id"])
        if show:
            mark = {(o["x"], o["z"]): c for k, c in (("bg_events", "?"), ("object_events", "O"), ("warp_events", "W"), ("coord_events", "!")) for o in events[k]}
            xs = [x for x, _ in p.walk]
            for z in range(32):
                row = "".join(mark.get((x, z)) or ("." if (x, z) in seen else "x" if (x, z) in p.walk else " ") for x in range(max(xs) + 2))
                if row.strip():
                    print(f"{z:3d} {row}")
        p.seen, p.events = seen, events
        lost = [o.get("id") or o.get("script") for k in ("object_events", "bg_events") for o in events[k] if not any(a in seen for a in ((o["x"] + 1, o["z"]), (o["x"] - 1, o["z"]), (o["x"], o["z"] + 1), (o["x"], o["z"] - 1)))]
        print("   out of reach:", [w["id"] for w in events["warp_events"] if (w["x"], w["z"]) not in seen], lost)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", action="store_true", dest="show")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    out = build(a.show)
    if a.check:
        stale = [p.name for p, d in out.items() if not p.exists() or p.read_bytes() != d]
        assert not stale, f"out of date: {stale}"
        print("shipped files match the source")
    elif not a.show:
        for p, d in out.items():
            p.write_bytes(d)
        print("wrote", len(out), "files")


if __name__ == "__main__":
    main()
