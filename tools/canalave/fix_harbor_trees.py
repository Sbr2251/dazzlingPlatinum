#!/usr/bin/env python3
"""Replace MAP_048's malformed harbor trees in the checked-in map.

The trees either side of the yacht are not a texture, palette or HD-pack
problem. build_canalave.py used to map the whole tree01 atlas onto three
double-sided pyramids per tree, so every pyramid face drew all four of the
atlas's transparent cutouts at once. This patch gives the tree01_cn shape
the geometry build_canalave.add_pine_tree now emits -- the intact stock
tree01_lm40 tree's four quads, each with its own atlas sub-rectangle -- on
the surviving stock lattice, and drops the wooden trunk boxes those cutouts
make redundant.

Why not rerun the builders: build_chunk_048 seeds itself from
`main:res/field/mapmodels/data/map_data_048.bin`, a path that does not exist
on main any more, and the last step of the chain reads a local ROM. Patching
at shape level instead keeps every other display list, the permissions, the
props and the BDHC byte-for-byte, which is also the smaller change. The
builder carries the same fix, so a future rebuild won't undo this.

Idempotent: a second run finds no trunk boxes and rewrites identical bytes.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import build_canalave as bc  # noqa: E402
import mapdata  # noqa: E402
import nsbmd  # noqa: E402

MAP048_PATH = ROOT / "res/field/mapmodels/data/map_data_048.bin"
CHUNK = (1, 22)
# The 17 pyramid trees this replaces: (cx, ground y, cz, scale). Two east
# trunks, at (62.0, 707.4) and (63.3, 708.2), and one face of a third were
# already eaten by the broad cn_wood overlook strip in
# port_black2_canalave_bridge.upgrade_map048_overlook, which is why those
# canopies floated with nothing under them at all.
OLD_TREES = [
    (47.4, 0.0, 704.4, 1.20), (47.8, 0.0, 706.5, 1.05),
    *[(x, 0.01, z, s) for x, z, s in [
        (61.8, 705.2, 1.15), (63.2, 705.8, 1.22), (62.0, 707.4, 1.10),
        (63.3, 708.2, 1.24), (61.8, 709.6, 1.14), (63.2, 710.4, 1.20),
        (62.2, 711.8, 1.12), (63.3, 712.8, 1.22), (62.3, 714.0, 1.15),
        (33.2, 705.0, 1.15), (34.5, 705.0, 1.10), (32.8, 706.5, 1.08),
        (32.8, 709.2, 1.10), (32.8, 711.6, 1.08), (33.0, 713.4, 1.12),
    ]],
]


def tree_shape() -> dict:
    """The tree01_cn display list, built through the builder's own prefab."""
    mb = bc.MeshBuilder()
    for cx, y0, cz in bc.MAP048_TREES:
        bc.add_pine_tree(mb, cx, y0, cz)
    doc = {"name": "map_data_048", "origin_tile": list(CHUNK),
           "materials": bc.make_materials(), "meshes": list(mb.meshes.values())}
    model = nsbmd.mesh_to_model(doc, CHUNK, name="map_data_048")
    assert [m["name"] for m in model["materials"]] == ["tree01_cn"]
    return model["shapes"][0]


def drop_trunk_boxes(model: dict, shape: dict) -> int:
    """Strip face groups that lie wholly inside an old trunk box."""
    ps = model["info"]["pos_scale"] / nsbmd.FX

    def world(v) -> tuple[float, float, float]:
        x, y, z = v["pos"]
        return ((x / nsbmd.FX * ps) / nsbmd.TILE + 16 + CHUNK[0] * 32,
                (y / nsbmd.FX * ps - nsbmd.GROUND_Y) / nsbmd.TILE,
                (z / nsbmd.FX * ps) / nsbmd.TILE + 16 + CHUNK[1] * 32)

    def is_trunk(face) -> bool:
        pts = [world(v) for v in face]
        return any(all(abs(p[0] - cx) <= 0.22 * s + 0.01
                       and y0 - 0.01 <= p[1] <= y0 + 0.75 * s + 0.01
                       and abs(p[2] - cz) <= 0.22 * s + 0.01 for p in pts)
                   for cx, y0, cz, s in OLD_TREES)

    tris, quads = nsbmd.prims_to_faces(nsbmd.dl_primitives(nsbmd.dl_decode(shape["dl"])))
    kept = [[f for f in faces if not is_trunk(f)] for faces in (tris, quads)]
    dropped = len(tris) + len(quads) - sum(len(f) for f in kept)
    if dropped:
        shape["dl"] = nsbmd.dl_pack(nsbmd.encode_prims(nsbmd.faces_to_prims(*kept)))
    return dropped


def refresh_header(model: dict) -> None:
    """Recount vertices and polygons and refit the box, as make_model does."""
    nv = ntri = nquad = 0
    allpos = []
    for shape in model["shapes"]:
        for kind, vs in nsbmd.dl_primitives(nsbmd.dl_decode(shape["dl"])):
            nv += len(vs)
            allpos += [v["pos"] for v in vs]
            if kind == nsbmd.PRIM_TRI:
                ntri += len(vs) // 3
            elif kind == nsbmd.PRIM_QUAD:
                nquad += len(vs) // 4
            elif kind == nsbmd.PRIM_TRISTRIP:
                ntri += max(0, len(vs) - 2)
            else:
                nquad += max(0, (len(vs) - 2) // 2)
    info = model["info"]
    k = info["box_pos_scale"] // info["pos_scale"]
    mn = [min(p[i] for p in allpos) for i in range(3)]
    mx = [max(p[i] for p in allpos) for i in range(3)]
    info.update(num_vertex=nv, num_polygon=ntri + nquad, num_triangle=ntri, num_quad=nquad,
                box_x=mn[0] // k, box_y=mn[1] // k, box_z=mn[2] // k,
                box_w=-(-(mx[0] - mn[0]) // k), box_h=-(-(mx[1] - mn[1]) // k),
                box_d=-(-(mx[2] - mn[2]) // k))


def verify(before: bytes, after: bytes) -> str:
    old, new = mapdata.unpack(before), mapdata.unpack(after)
    for key in ("permissions", "props", "bdhc"):
        assert old[key] == new[key], f"{key} drifted"
    a = nsbmd.parse_bmd(old["model"])["models"][0]
    b = nsbmd.parse_bmd(new["model"])["models"][0]
    assert a["sbc"] == b["sbc"] and a["nodes"] == b["nodes"]
    pairs = dict(nsbmd.shape_material_pairs(b))
    touched = {pairs[i] for i, m in enumerate(b["materials"])
               if m["name"] in ("tree01_cn", "cn_wood")}
    for i, (x, y) in enumerate(zip(a["shapes"], b["shapes"])):
        assert i in touched or x["dl"] == y["dl"], f"shape {i} ({x['name']}) drifted"
    for x, y in zip(a["materials"], b["materials"]):
        stripped = [{k: v for k, v in m.items() if k != "poly_attr"} for m in (x, y)]
        assert stripped[0] == stripped[1], f"material {x['name']} drifted"
        assert x["name"] == "tree01_cn" or x["poly_attr"] == y["poly_attr"]

    mesh = nsbmd.model_to_mesh(b, CHUNK)
    mats = {m["name"]: m for m in mesh["materials"]}
    trees = next(m for m in mesh["meshes"] if m["material"] == "tree01_cn")
    stock = next(m for m in mesh["meshes"] if m["material"] == "tree01_lm40")
    mat = mats["tree01_cn"]
    assert (mat["texture"], mat["palette"]) == ("tree01", "tree01")
    assert mat["polygon_attr"]["cull"] == mats["tree01_lm40"]["polygon_attr"]["cull"] == "back"
    assert not trees["tris"] and len(trees["quads"]) == 4 * len(bc.MAP048_TREES)

    def uv_rects(me):
        return {tuple(round(c, 5) for c in (min(me["uvs"][i][0] for i in f),
                                              min(me["uvs"][i][1] for i in f),
                                              max(me["uvs"][i][0] for i in f),
                                              max(me["uvs"][i][1] for i in f))) for f in me["quads"]}

    # Every new face samples one of the four sub-rectangles the intact stock
    # trees use; none of them samples the whole atlas.
    assert uv_rects(trees) == uv_rects(stock), (uv_rects(trees), uv_rects(stock))
    # One canopy silhouette per anchor, at stock size, and the east row runs
    # straight into the surviving stock tree at (63, 715).
    widths = sorted(round(max(trees["positions"][i][0] for i in f)
                          - min(trees["positions"][i][0] for i in f), 3) for f in trees["quads"])
    assert widths == sorted([1.375, 2.0, 2.062, 2.5] * len(bc.MAP048_TREES)), widths
    return (f"{len(bc.MAP048_TREES)} trees, {len(trees['quads'])} quads, "
            f"{len(a['shapes']) - len(touched)} shape display lists untouched, "
            f"perms/props/BDHC identical")


def main() -> None:
    before = MAP048_PATH.read_bytes()
    u = mapdata.unpack(before)
    model = nsbmd.parse_bmd(u["model"])["models"][0]
    pairs = {model["materials"][mi]["name"]: si
             for mi, si in nsbmd.shape_material_pairs(model)}
    old_trees = nsbmd.prims_to_faces(nsbmd.dl_primitives(
        nsbmd.dl_decode(model["shapes"][pairs["tree01_cn"]]["dl"])))

    new_shape = tree_shape()
    shape = model["shapes"][pairs["tree01_cn"]]
    shape["dl"], shape["flag"] = new_shape["dl"], new_shape["flag"]
    # Stock trees draw their front faces only. Clearing the back-face bit
    # stops the far side of a canopy plane showing through its own cutout.
    mat = next(m for m in model["materials"] if m["name"] == "tree01_cn")
    assert mat["poly_attr"] & 0x80, "tree01_cn does not draw front faces"
    mat["poly_attr"] &= ~0x40
    trunks = drop_trunk_boxes(model, model["shapes"][pairs["cn_wood"]])
    assert trunks in (0, 74), f"expected 74 surviving trunk faces, found {trunks}"
    refresh_header(model)

    after = mapdata.pack(u["permissions"], u["props"],
                         nsbmd.build_bmd([model]), u["bdhc"])
    summary = verify(before, after)
    if after != before:
        MAP048_PATH.write_bytes(after)
    print(f"MAP_048 harbor trees: {len(old_trees[0])} pyramid triangles + "
          f"{trunks} trunk-box faces -> {summary}; "
          f"{len(before)} B -> {len(after)} B"
          f"{' (already patched)' if after == before else ''}")


if __name__ == "__main__":
    main()
