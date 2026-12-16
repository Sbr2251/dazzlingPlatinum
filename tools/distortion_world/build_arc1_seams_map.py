#!/usr/bin/env python3
"""Builds map_data_667/668 (the Arc 1 wall-walk puzzle map) from Distortion World B1F's map_data_602/603.

The terrain model and BDHC are copied unchanged (Phase 0). Only the permissions change: the void tiles along the
chasm lips become walkable so the player can step off the edge; coord events there run the fall script
(res/field/events/events_distortion_world_arc1_seams.json). Tile coordinates below are DW world tiles of the new
map, which sits at DW offset (0,0,0): x 0-31 is map_data_667, x 32-63 is map_data_668.

Usage: python3 tools/distortion_world/build_arc1_seams_map.py [--check]
Then: python3 tools/distortion_world/twarc.py build tools/distortion_world/arc1_seams.json
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
import mapdata  # noqa: E402
import nsbmd  # noqa: E402

DATA = os.path.join(ROOT, "res/field/mapmodels/data")
SRC = {667: 602, 668: 603}

# Chasm lips (x0, z0, x1, z1 inclusive), world tiles. Keep in sync with the coord events.
LIPS = [
    (16, 13, 21, 13),   # upper walkway, south edge (toward the briefcase platform)
    (15, 11, 21, 11),   # upper walkway, north edge
    (12, 15, 15, 15),   # jump-on ledge, south edge
]

# Stock B1F floor tiles with no visible terrain (the floor-transition landing zones east of the stepping stones):
# blocked, so the stepping-stone paths are dead ends instead of walks on thin air.
BLOCKS = [
    (29, 12, 31, 12),   # upper stepping stones: the last hop and the invisible landing
    (31, 9, 31, 11),
    (30, 22, 31, 22),   # lower stepping stones: the last hop
    (32, 0, 63, 31),    # all of map_data_668 (invisible landing platforms)
]

# West wall decals (grid y, grid z) matching tools/distortion_world/arc1_seams.json
# and src/overlay009/dw_puzzle_arc1_seams.c.
BLOCKED_TILES = [
    (4, 13), (4, 18), (4, 21), (4, 22),
    (3, 15), (3, 16), (3, 18), (3, 20), (3, 21), (3, 22),
    (2, 15), (2, 16),
]
RUNE_TILE = (4, 20)
# The barrier tiles (2, 20) and (2, 21) deliberately get NO decal. Two kind-23
# land-rock ghost props plug them at load (arc1_seams.json, ghost group 2), and
# stepping on RUNE_TILE dissolves those rocks -- what the player then walks on
# has to be clean, normal wall stone, not a black pit.
WALL_X = 11.0
DECAL_DX = 0.03


def add_decals(model_bytes, tiles, texture, suffix):
    """Appends one material + shape (decals for `tiles`) to the chunk model; the rest of the model is unchanged."""
    bmd = nsbmd.parse_bmd(model_bytes)
    m = bmd["models"][0]
    assert all(x["name"] != texture + "_" + suffix for x in m["materials"]), "decals already present"
    pos, uvs, quads = [], [], []
    for gy, gz in tiles:
        x, z0, y0 = WALL_X + DECAL_DX, gz + 1, gy - 0.5
        k = len(pos)
        pos += [[x, y0 + 1, z0 + 1], [x, y0, z0 + 1], [x, y0, z0], [x, y0 + 1, z0]]
        uvs += [[0.0, 1.0], [1.0, 1.0], [1.0, 0.0], [0.0, 0.0]]
        quads.append([k, k + 1, k + 2, k + 3])
    mat = {"name": texture + "_" + suffix, "texture": texture, "palette": texture, "size": [16, 16],
           "repeat": [True, True]}
    mesh = {"name": suffix, "materials": [mat],
            "meshes": [{"material": mat["name"], "positions": pos, "uvs": uvs, "normals": [[1.0, 0.0, 0.0]] * len(pos),
                        "tris": [], "quads": quads}]}
    dm = nsbmd.mesh_to_model(mesh, (0, 0), pos_scale=m["info"]["pos_scale"])
    mi, si = len(m["materials"]), len(m["shapes"])
    m["materials"].append(dm["materials"][0])
    shape = dm["shapes"][0]
    shape["name"] = "polygon%d" % si
    m["shapes"].append(shape)
    end = m["sbc"].index("2b")
    m["sbc"][end:end] = ["04%02x" % mi, "05%02x" % si]
    for key in ("tex_bind", "pltt_bind"):
        existing = next((b for b in m[key] if b["name"] == texture), None)
        if existing is None:
            m[key].append({"name": texture, "mats": [mi], "flag": m[key][0].get("flag", 0)})
        elif mi not in existing["mats"]:
            existing["mats"].append(mi)
        m[key].sort(key=lambda b: b["name"])
    for k in ("num_vertex", "num_polygon", "num_triangle", "num_quad"):
        m["info"][k] += dm["info"][k]
    m["info"]["num_mat"] += 1
    m["info"]["num_shp"] += 1
    return nsbmd.build_bmd(bmd["models"], bmd["tex0"], bmd["version"])


def add_wall_decals(model_bytes):
    """Appends the boulder and rune decals to map_data_667 (no barrier-tile decal; see above)."""
    for tiles, texture, suffix in ((BLOCKED_TILES, "s_land4", "boulder"),
                                   ([RUNE_TILE], "s_land3", "rune")):
        model_bytes = add_decals(model_bytes, tiles, texture, suffix)
    return model_bytes


def strip_wall_trees(model_bytes):
    """Remove the two sideways wall trees (x <= 16.5, h in [2.0, 5.0]) from tree_sbt01_lm2.

    In 16:9 widescreen from the Arc 1 starting platform, those B1F wall trees stick out
    horizontally from the left edge of the screen with their base wall off-screen.
    """
    bmd = nsbmd.parse_bmd(model_bytes)
    m = bmd["models"][0]
    ps = m["info"]["pos_scale"] / nsbmd.FX
    mat_of_shape = {si: mi for mi, si in nsbmd.shape_material_pairs(m)}

    def to_tile(pos):
        wx, wy, wz = (c * ps / nsbmd.FX for c in pos)
        return (wx / 16.0 + 16.0, (wy - 16.0) / 16.0, wz / 16.0 + 16.0)

    def is_wall_tree_face(face):
        return all(
            (lambda x, h, z: x <= 16.5 and 2.0 <= h <= 5.0)(*to_tile(v["pos"]))
            for v in face
        )

    for si, shape in enumerate(m["shapes"]):
        if m["materials"][mat_of_shape[si]]["name"] != "tree_sbt01_lm2":
            continue
        tris, quads = nsbmd.prims_to_faces(nsbmd.dl_primitives(nsbmd.dl_decode(shape["dl"])))
        nt = [f for f in tris if not is_wall_tree_face(f)]
        nq = [f for f in quads if not is_wall_tree_face(f)]
        if len(nt) != len(tris) or len(nq) != len(quads):
            shape["dl"] = nsbmd.dl_pack(nsbmd.encode_prims(nsbmd.faces_to_prims(nt, nq)))

    st = nsbmd.model_stats(m)
    m["info"]["num_vertex"] = st["vertices_sent"]
    m["info"]["num_polygon"] = st["polygons"]
    m["info"]["num_triangle"] = st["triangles"]
    m["info"]["num_quad"] = st["quads"]
    return nsbmd.build_bmd(bmd["models"], bmd["tex0"], bmd["version"])


def build():
    out = {}
    for dst, src in SRC.items():
        parts = mapdata.unpack(open(os.path.join(DATA, f"map_data_{src}.bin"), "rb").read())
        perm = mapdata.read_permissions(parts["permissions"])
        x_base = 0 if dst == 667 else 32
        for x0, z0, x1, z1 in BLOCKS:
            for z in range(z0, z1 + 1):
                for x in range(x0, x1 + 1):
                    if x_base <= x < x_base + 32:
                        perm[z][x - x_base] |= 0x8000
        for x0, z0, x1, z1 in LIPS:
            for z in range(z0, z1 + 1):
                for x in range(x0, x1 + 1):
                    if x_base <= x < x_base + 32:
                        assert perm[z][x - x_base] & 0x8000, (x, z, "lip tile is not void in the stock map")
                        perm[z][x - x_base] = 0x0000
        parts["permissions"] = mapdata.write_permissions(perm)
        if dst == 667:
            parts["model"] = add_wall_decals(strip_wall_trees(parts["model"]))
        out[dst] = mapdata.pack(parts["permissions"], parts["props"], parts["model"], parts["bdhc"])
    return out


def main():
    out = build()
    check = "--check" in sys.argv
    ok = True
    for dst, data in out.items():
        path = os.path.join(DATA, f"map_data_{dst}.bin")
        same = os.path.exists(path) and open(path, "rb").read() == data
        ok &= same
        if not check:
            open(path, "wb").write(data)
            print(path, "unchanged" if same else "written")
    if check:
        print("OK" if ok else "map_data differs (run without --check)")
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
