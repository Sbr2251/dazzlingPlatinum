#!/usr/bin/env python3
"""Fix MAP_173 (res/field/mapmodels/data/map_data_173.bin) cream-white void.

MAP_173 (ro_treec) is used on 44 forest-border cells in TownsAndRoutes (including
(c2, r22) directly east of Canalave City's PokeMart). 43 of those 44 cells have
MAP_HEADER_EVERYWHERE (area_data_000 -> map_texture_set_000), which does NOT contain
the `tshadow` texture used by MAP_173's 32x32 ground mesh (`tshadow_lm10`), causing
the entire ground under the trees to render as a solid cream-white void in 16:9.

Replacing `tshadow_lm10` with `ngrass_lm10` (tex=ngrass, pal=grass, 16x16) — which
is present in map_texture_set_000 AND every outdoor texture set adjacent to MAP_173
(006, 007, 008, 015, 077) — gives MAP_173 a full 32x32 opaque green grass floor at
y=-1.0 (matching adjacent ground at altitude=2) beneath its 384 forest tree quads.

Usage:
  python3 tools/verity_bluffs/fix_canalave_east.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402

MAP_173_PATH = os.path.join(ROOT, "res", "field", "mapmodels", "data", "map_data_173.bin")
MAX_MAP_FILE_BYTES = 240_000


def main():
    raw = open(MAP_173_PATH, "rb").read()
    parts = mapdata.unpack(raw)

    # Verify permissions are 100% 0x8000 blocked
    perms = mapdata.read_permissions(parts["permissions"])
    assert all(p == 0x8000 for row in perms for p in row), "MAP_173 must remain 100% 0x8000 blocked"

    bmd = nsbmd.parse_bmd(parts["model"])
    m = bmd["models"][0]
    mesh = nsbmd.model_to_mesh(m)

    # Replace tshadow_lm10 material with ngrass_lm10 (ngrass / grass, 16x16)
    replaced_mat = False
    for mat in mesh["materials"]:
        if mat["name"] == "tshadow_lm10":
            mat["name"] = "ngrass_lm10"
            mat["texture"] = "ngrass"
            mat["palette"] = "grass"
            mat["size"] = [16, 16]
            mat["repeat"] = [True, True]
            mat["flip"] = [False, False]
            replaced_mat = True
    assert replaced_mat, "tshadow_lm10 material not found in MAP_173"

    # Update ground mesh to ngrass_lm10 with clean 4x4 repeats per 8x8 quad (1 repeat per 2x2 tiles)
    replaced_mesh = False
    for me in mesh["meshes"]:
        if me["material"] == "tshadow_lm10":
            me["material"] = "ngrass_lm10"
            # Each quad is 8x8 tiles; map UVs cleanly to [0, 4] x [0, 4]
            # (matches MAP_048 ngrass_cn density of 0.5 repeats per tile)
            new_uvs = []
            for i in range(len(me["positions"])):
                x, _, z = me["positions"][i]
                new_uvs.append([x * 0.5, z * 0.5])
            me["uvs"] = new_uvs
            replaced_mesh = True
    assert replaced_mesh, "tshadow_lm10 mesh not found in MAP_173"

    new_model = nsbmd.mesh_to_model(mesh, (0, 0), name=m["name"], pos_scale=0x40000)
    new_bmd = nsbmd.build_bmd([new_model])
    packed = mapdata.pack(parts["permissions"], parts["props"], new_bmd, parts["bdhc"])
    assert len(packed) <= MAX_MAP_FILE_BYTES, f"map_data_173.bin ({len(packed)} B) exceeds {MAX_MAP_FILE_BYTES} B"

    with open(MAP_173_PATH, "wb") as f:
        f.write(packed)

    # Round-trip verify
    check_parts = mapdata.unpack(open(MAP_173_PATH, "rb").read())
    check_bmd = nsbmd.parse_bmd(check_parts["model"])
    check_m = check_bmd["models"][0]
    st = nsbmd.model_stats(check_m)
    print(f"Wrote {os.path.relpath(MAP_173_PATH, ROOT)}: {len(raw)} B -> {len(packed)} B "
          f"(polys={st['polygons']}, mats={[mat['name'] for mat in check_m['materials']]})")


if __name__ == "__main__":
    main()
