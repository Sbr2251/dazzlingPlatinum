#!/usr/bin/env python3
"""Generate tools/mapcraft/maps/verity_bluffs.tmj (128x64 Tiled JSON map)
covering MAP_681 (Canalave North Harbor) and MAP_682..685 (Verity Bluffs).

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/mapcraft/build_verity_tmj.py
"""
from __future__ import annotations

import json
from pathlib import Path

OUT_TMJ = Path(__file__).resolve().parent / "maps" / "verity_bluffs.tmj"

W, H = 128, 64

GROUND_LEGEND = {
    "1": "sea",
    "2": "ngrass",
    "3": "lgreen",
    "4": "nsand",
    "5": "r202_cobble",
    "6": "r202_timber",
    "7": "r202_brook",
    "8": "c02_road",
    "9": "c02_base",
    "10": "beach",
}
GID = {v: int(k) for k, v in GROUND_LEGEND.items()}


def main() -> None:
    OUT_TMJ.parent.mkdir(parents=True, exist_ok=True)

    elev = [[0] * W for _ in range(H)]
    ground = [[GID["sea"]] * W for _ in range(H)]
    flora = [[0] * W for _ in range(H)]
    blocked = [[0] * W for _ in range(H)]

    def fill_rect(x0: int, z0: int, x1: int, z1: int, e: int | None = None, g: str | None = None, f: int | None = None, b: int | None = None) -> None:
        for z in range(max(0, z0), min(H, z1)):
            for x in range(max(0, x0), min(W, x1)):
                if e is not None:
                    elev[z][x] = e
                if g is not None:
                    ground[z][x] = GID[g]
                if f is not None:
                    flora[z][x] = f
                if b is not None:
                    blocked[z][x] = b

    # =========================================================================
    # MAP_681 (col=0, row=1 -> x=0..31, z=32..63) : Canalave North Harbor
    # =========================================================================
    # South seam with MAP_048 (z=63): west quay lx=3..9, east promenade lx=18..29
    fill_rect(3, 52, 10, 64, e=1, g="c02_road")
    fill_rect(18, 52, 30, 64, e=1, g="c02_road")
    # Harbor cobblestone plaza & North Pier (lx=25..28, lz=32..56)
    fill_rect(24, 32, 30, 56, e=1, g="r202_cobble")
    fill_rect(25, 32, 29, 54, e=1, g="r202_timber")
    # Lighthouse breakwater island (lx=5..12, lz=37..44)
    fill_rect(5, 37, 13, 45, e=1, g="r202_cobble", b=1)
    fill_rect(6, 38, 12, 44, e=1, g="c02_base", b=1)
    # Causeway connecting west quay to lighthouse island
    fill_rect(7, 45, 9, 52, e=1, g="r202_timber", b=0)

    # =========================================================================
    # MAP_682 (col=0, row=0 -> x=0..31, z=0..31) : Sea-Stairs & Overlook
    # =========================================================================
    # Pier landing at z=24..31 (symmetric x=24..30 matching MAP_681 pier flush!)
    fill_rect(24, 24, 30, 32, e=1, g="r202_cobble")
    fill_rect(25, 24, 29, 32, e=1, g="r202_timber")
    # Mid terrace at z=18..24
    fill_rect(22, 18, 31, 24, e=2, g="ngrass")
    fill_rect(25, 19, 29, 24, e=2, g="r202_cobble")
    # Main bluff plateau (elev=3)
    fill_rect(6, 6, 32, 19, e=3, g="ngrass")
    # Sandy coastal overlook pocket (Hiker at (42,654)->(10,14), Wingull at (43,652)->(11,12))
    fill_rect(8, 10, 15, 17, e=3, g="nsand")
    # Organic cobblestone main trail across MAP_682 (scenic plaza widening at stairs & overlook!)
    fill_rect(15, 12, 32, 16, e=3, g="r202_cobble")
    fill_rect(23, 11, 30, 19, e=3, g="r202_cobble")
    # Tall grass & vibrant Gen 5 flowers (2=yellow, 3=blue, 4=pink)
    fill_rect(16, 8, 22, 11, e=3, g="lgreen", f=1)
    fill_rect(10, 8, 14, 10, e=3, g="lgreen", f=2)
    fill_rect(18, 16, 22, 18, e=3, g="lgreen", f=4)

    # =========================================================================
    # MAP_683 (col=1, row=0 -> x=32..63, z=0..31) : Twin-Waterfall Gorge & Bridge
    # =========================================================================
    # West & East bluff plateaus
    fill_rect(32, 6, 43, 21, e=3, g="ngrass")
    fill_rect(53, 6, 64, 21, e=3, g="ngrass")
    # Cobblestone approach paths to bridge
    fill_rect(32, 12, 43, 16, e=3, g="r202_cobble")
    fill_rect(53, 12, 64, 16, e=3, g="r202_cobble")
    # North canyon wall behind twin waterfalls (elev=5)
    fill_rect(43, 1, 53, 7, e=5, g="ngrass", b=1)
    # Canyon river gorge (r202_brook at y=0.5)
    fill_rect(43, 7, 53, 32, e=0, g="r202_brook", b=1)
    # Flora & tall grass on MAP_683
    fill_rect(35, 8, 40, 11, e=3, g="lgreen", f=1)
    fill_rect(56, 7, 61, 10, e=3, g="lgreen", f=1)
    fill_rect(56, 17, 60, 20, e=3, g="lgreen", f=4)

    # =========================================================================
    # MAP_684 (col=2, row=0 -> x=64..95, z=0..31) : Blossom & Healer Cabin
    # =========================================================================
    fill_rect(64, 6, 96, 22, e=3, g="ngrass")
    # Cobblestone main trail + cabin forecourt
    fill_rect(64, 12, 96, 16, e=3, g="r202_cobble")
    fill_rect(82, 10, 87, 13, e=3, g="r202_cobble")
    # Tall grass & flowers
    fill_rect(67, 7, 73, 11, e=3, g="lgreen", f=1)
    fill_rect(75, 17, 81, 20, e=3, g="lgreen", f=1)
    fill_rect(74, 8, 78, 10, e=3, g="lgreen", f=2)
    fill_rect(88, 17, 93, 20, e=3, g="lgreen", f=3)

    # =========================================================================
    # MAP_685 (col=3, row=0 -> x=96..127, z=0..31) : Floaroma Meadow Gate
    # =========================================================================
    # Raised north forest rim (z=0..6, elev=5) meeting row 19 MAP_173 (alt=10 -> y=5.0) flush with ZERO black seam!
    fill_rect(96, 0, 128, 6, e=5, g="ngrass", b=1)
    # West terrace (elev=3)
    fill_rect(96, 6, 104, 22, e=3, g="ngrass")
    fill_rect(96, 12, 104, 16, e=3, g="r202_cobble")
    # Mid terrace (elev=4)
    fill_rect(104, 6, 114, 22, e=4, g="ngrass")
    fill_rect(108, 12, 114, 16, e=4, g="r202_cobble")
    # East Floaroma gate terrace (elev=5, matches MAP_032 Floaroma y=5.0 at x=128)
    fill_rect(114, 6, 128, 22, e=5, g="ngrass")
    fill_rect(118, 12, 128, 17, e=5, g="r202_cobble")
    # Lush Floaroma flower beds feathered organically up to x=127 seam + tall grass
    fill_rect(98, 7, 103, 11, e=3, g="lgreen", f=1)
    fill_rect(109, 7, 113, 11, e=4, g="lgreen", f=4)
    fill_rect(119, 8, 128, 11, e=5, g="lgreen", f=2)
    fill_rect(121, 11, 128, 12, e=5, g="lgreen", f=3)
    fill_rect(119, 18, 128, 21, e=5, g="lgreen", f=3)
    fill_rect(122, 17, 128, 18, e=5, g="lgreen", f=4)

    # =========================================================================
    # Ramps / Stairs / Bridge Deck
    # =========================================================================
    ramps = [
        # MAP_682 sea-stairs (z=20..24: 2->1, z=16..19: 3->2)
        {"name": "sea_stairs_lower", "x": 25, "z": 20, "w": 4, "h": 4, "axis": "z", "h0": 2.0, "h1": 1.0, "tex": "newstep", "side_tex": "vb_cliff"},
        {"name": "sea_stairs_upper", "x": 25, "z": 16, "w": 4, "h": 3, "axis": "z", "h0": 3.0, "h1": 2.0, "tex": "newstep", "side_tex": "vb_cliff"},
        # MAP_683 bridge walkable deck (aligned with verity_stone_bridge.bbmodel at center x=48.5, z=14.5)
        {"name": "bridge_ramp_w", "x": 42, "z": 13, "w": 2, "h": 3, "axis": "x", "h0": 3.0, "h1": 3.25, "tex": "r202_bridge", "side_tex": "mc_bridge_st"},
        {"name": "bridge_deck_c", "x": 44, "z": 13, "w": 9, "h": 3, "axis": "x", "h0": 3.25, "h1": 3.25, "tex": "r202_bridge", "side_tex": "mc_bridge_st"},
        {"name": "bridge_ramp_e", "x": 53, "z": 13, "w": 2, "h": 3, "axis": "x", "h0": 3.25, "h1": 3.0, "tex": "r202_bridge", "side_tex": "mc_bridge_st"},
        # MAP_685 stepped terrace stairs (3->4 and 4->5)
        {"name": "gate_stairs_1", "x": 104, "z": 12, "w": 4, "h": 4, "axis": "x", "h0": 3.0, "h1": 4.0, "tex": "newstep", "side_tex": "vb_cliff"},
        {"name": "gate_stairs_2", "x": 114, "z": 12, "w": 4, "h": 4, "axis": "x", "h0": 4.0, "h1": 5.0, "tex": "newstep", "side_tex": "vb_cliff"},
    ]

    # =========================================================================
    # Twin Cascading Waterfalls on MAP_683
    # =========================================================================
    waterfalls = [
        {"name": "twin_wfall_west", "x": 44, "z": 6.9, "w": 3, "h": 1, "y_top": 5.0, "y_bot": 0.0, "tex": "vb_waterfall", "foam_tex": "kemuri"},
        {"name": "twin_wfall_east", "x": 50, "z": 6.9, "w": 3, "h": 1, "y_top": 5.0, "y_bot": 0.0, "tex": "vb_waterfall", "foam_tex": "kemuri"},
    ]

    # =========================================================================
    # 3D Props (Gen 5 kit + Blockbench hero bridge)
    # =========================================================================
    props = []

    def add_prop(model: str, x: float, z: float, elev_y: float | None = None, rot_y: float = 0.0, scale: float = 1.0,
                 solid_w: int = 0, solid_h: int = 0, remap: dict[str, str] | None = None) -> None:
        p = {"model": model, "x": x, "z": z, "rot_y": rot_y, "scale": scale, "solid_w": solid_w, "solid_h": solid_h}
        if elev_y is not None:
            p["elev"] = elev_y
        if remap:
            p["tex_remap"] = json.dumps(remap)
        props.append(p)

    # --- MAP_681 Harbor Gen 5 Hero Props ---
    harbor_remap = {"as_mado": "cn_beacon", "h_mado": "cn_beacon", "h_kage": "tshadow", "ko_pole": "cn_steel", "h": "cn_stone", "mado": "cn_beacon"}
    add_prop("as_toudai", 9.0, 41.0, elev_y=1.0, solid_w=6, solid_h=6, remap=harbor_remap)
    add_prop("dock_house", 6.0, 57.0, elev_y=1.0, solid_w=4, solid_h=4, remap=harbor_remap)
    add_prop("docked_boat", 15.0, 45.0, elev_y=0.6, remap=harbor_remap)
    add_prop("green_shipping", 21.0, 56.0, elev_y=1.0, solid_w=3, solid_h=5, remap=harbor_remap)
    for lx, lz in ((24.5, 36.0), (24.5, 46.0), (29.5, 36.0), (29.5, 46.0), (9.5, 55.0), (19.5, 54.0)):
        add_prop("ko_light", lx, lz, elev_y=1.0, solid_w=1, solid_h=1, remap=harbor_remap)

    # --- MAP_683 East-Iridia Stone Balustrade Bridge (.bbmodel) ---
    add_prop("tools/mapcraft/models/verity_stone_bridge.bbmodel", 48.5, 14.5, elev_y=3.0)

    # --- MAP_684 Healer Cottage (Blockbench verity_healer_cottage.bbmodel — crisp pixel-snapped UVs!) ---
    add_prop("tools/mapcraft/models/verity_healer_cottage.bbmodel", 84.5, 8.2, elev_y=3.0, solid_w=5, solid_h=3)

    # --- Gen 5 3D Multi-Plane Trees (Oak, Autumn, Coastal) ---
    tree_remap = {"ki02dx": "ki02bx"}
    autumn_remap = {"ki02axbw2": "r202_blossom", "ki02bxbw2": "ki02bx", "ki02dxbw2": "ki02bx"}
    # MAP_682 trees (lush framing groves along north/west/south bluff edges)
    for tx, tz in ((7.5, 7.5), (11.5, 7.2), (15.5, 7.5), (23.5, 7.5), (26.5, 7.2), (29.5, 7.5),
                   (7.5, 11.5), (7.5, 15.5), (8.5, 17.5), (15.5, 17.5), (20.5, 17.5)):
        add_prop("gen5_tree_oak", tx, tz, elev_y=3.0, solid_w=2, solid_h=2, remap=tree_remap)
    # MAP_683 trees (framing the Twin-Waterfall Gorge!)
    for tx, tz in ((34.5, 7.5), (38.5, 7.2), (41.5, 7.5), (34.5, 18.5), (39.5, 19.5),
                   (55.5, 7.5), (56.5, 19.5), (62.5, 7.5), (62.5, 19.5)):
        add_prop("gen5_tree_oak", tx, tz, elev_y=3.0, solid_w=2, solid_h=2, remap=tree_remap)
    # MAP_684 trees (rich autumn + oak grove around the Healer Cottage!)
    for tx, tz in ((66.5, 19.5), (71.5, 19.5), (78.5, 7.5), (89.5, 7.5), (94.5, 7.5), (94.5, 19.5), (88.5, 19.5)):
        add_prop("gen5_tree_oak", tx, tz, elev_y=3.0, solid_w=2, solid_h=2, remap=tree_remap)
    for tx, tz in ((65.5, 7.5), (73.5, 19.5), (82.5, 19.5), (91.5, 10.5), (79.5, 9.5)):
        add_prop("gen5_tree_autumn", tx, tz, elev_y=3.0, solid_w=2, solid_h=2, remap=autumn_remap)
    # MAP_685 trees + dense north forest wall along z=1..4 (blending seamlessly into row 19 MAP_173!)
    for tx, tz in ((98.5, 19.5), (102.5, 19.5)):
        add_prop("gen5_tree_oak", tx, tz, elev_y=3.0, solid_w=2, solid_h=2, remap=tree_remap)
    for tx, tz in ((106.5, 7.5), (112.5, 19.5), (109.5, 19.5)):
        add_prop("gen5_tree_oak", tx, tz, elev_y=4.0, solid_w=2, solid_h=2, remap=tree_remap)
    for tx, tz in ((119.5, 7.5), (126.5, 7.5), (126.5, 19.5),
                   (98.5, 3.0), (103.5, 3.0), (108.5, 3.0), (113.5, 3.0), (118.5, 3.0), (123.5, 3.0)):
        add_prop("gen5_tree_oak", tx, tz, elev_y=5.0, solid_w=2, solid_h=2, remap=tree_remap)

    # Gen 5 wooden overlook benches & coastal boulders
    bench_remap = {"as_bench": "r202_timber"}
    rock_remap = {"fu_rock": "vb_cliff"}
    for bx, bz, ey in ((19.5, 11.2, 3.0), (76.5, 11.2, 3.0)):
        add_prop("as_bench", bx, bz, elev_y=ey, solid_w=2, solid_h=1, remap=bench_remap)
    for rx, rz, ey in ((12.5, 16.5, 3.0), (40.5, 17.5, 3.0), (54.5, 17.5, 3.0)):
        add_prop("fu_rock", rx, rz, elev_y=ey, scale=0.8, solid_w=1, solid_h=1, remap=rock_remap)

    def make_tile_layer(name: str, grid: list[list[int]], lid: int) -> dict:
        return {
            "id": lid,
            "name": name,
            "type": "tilelayer",
            "visible": True,
            "opacity": 1,
            "x": 0,
            "y": 0,
            "width": W,
            "height": H,
            "data": [grid[z][x] for z in range(H) for x in range(W)],
        }

    def make_obj_layer(name: str, objs: list[dict], lid: int) -> dict:
        t_objs = []
        for oi, o in enumerate(objs, 1):
            t_objs.append({
                "id": oi,
                "name": o.get("name", f"{name}_{oi}"),
                "x": o["x"] * 16.0,
                "y": o["z"] * 16.0,
                "width": o.get("w", 1) * 16.0,
                "height": o.get("h", 1) * 16.0,
                "properties": [
                    {"name": k, "type": "float" if isinstance(v, float) else ("int" if isinstance(v, int) else "string"), "value": v}
                    for k, v in o.items() if k not in ("name", "x", "z", "w", "h")
                ],
            })
        return {
            "id": lid,
            "name": name,
            "type": "objectgroup",
            "visible": True,
            "opacity": 1,
            "x": 0,
            "y": 0,
            "objects": t_objs,
        }

    chunks_meta = [
        {"map_id": 681, "col": 0, "row": 1, "texset": "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"},
        {"map_id": 682, "col": 0, "row": 0, "texset": "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"},
        {"map_id": 683, "col": 1, "row": 0, "texset": "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"},
        {"map_id": 684, "col": 2, "row": 0, "texset": "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"},
        {"map_id": 685, "col": 3, "row": 0, "texset": "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"},
    ]

    tmj = {
        "compressionlevel": -1,
        "height": H,
        "width": W,
        "infinite": False,
        "orientation": "orthogonal",
        "renderorder": "right-down",
        "tiledversion": "1.10.2",
        "tileheight": 16,
        "tilewidth": 16,
        "type": "map",
        "version": "1.10",
        "properties": [
            {"name": "ground_legend", "type": "string", "value": json.dumps(GROUND_LEGEND)},
            {"name": "chunks", "type": "string", "value": json.dumps(chunks_meta)},
            {"name": "external_heights", "type": "string", "value": json.dumps({"south": 1.0, "east": 5.0, "west": 0.5, "north": 0.5})},
        ],
        "layers": [
            make_tile_layer("elevation", elev, 1),
            make_tile_layer("ground", ground, 2),
            make_tile_layer("flora", flora, 3),
            make_tile_layer("blocked", blocked, 4),
            make_obj_layer("ramps", ramps, 5),
            make_obj_layer("waterfalls", waterfalls, 6),
            make_obj_layer("props", props, 7),
        ],
        "tilesets": [],
    }
    OUT_TMJ.write_text(json.dumps(tmj, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_TMJ} ({W}x{H}, {len(props)} props, {len(ramps)} ramps, {len(waterfalls)} waterfalls)")


if __name__ == "__main__":
    main()
