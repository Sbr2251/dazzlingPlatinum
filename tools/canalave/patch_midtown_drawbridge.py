#!/usr/bin/env python3
"""Patch stock Canalave mid-town drawbridge props (canalave_bridge_{left,right}.nsbmd):

1. Preserves ALL 6 nodes/bones, SBC hierarchy, materials, shapes 0/1/3/4, and the
   embedded TEX0 block byte-for-byte so `boat_cutscene.c:323-340` animations work
   identically.
2. Fixes negative UV `v = -0.2031` (t = -104 in 12.4 fixed point) on the overhead
   horizontal counterweight beams (`shape[2]` = `polygon2`), which previously wrapped
   into transparent rows 30-31 of the `bridge` texture and created the ~0.8-tile
   floating gap on the East beam. Clamps all `t >= 16` (`v >= 0.03125 >= 0.02`).
3. Tightens the outboard counterweight X-truss arms symmetrically toward the pier
   pivots (`x_pivot = +/-8192`, scale `0.40`) so Left ends at `wx = 42.025` (flush
   over West pier `41.94..44.00`) and Right ends at `wx = 51.975` (flush over East
   pier `50.00..52.06`) — zero overhang into the Library pergola or East street.

Always seeds cleanly from `git show main:res/field/props/models/<name>` so re-runs
are 100% deterministic and idempotent.
"""
from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
import nsbmd  # noqa: E402

MODELS_DIR = ROOT / "res/field/props/models"
OUTBOARD_SCALE = 0.40
MIN_T_FX4 = 16  # 1.0 texel on 32x32 texture -> v = 0.03125 (>= 0.02, solidly in wood rows 0..19)


def extract_tex0_block(raw: bytes) -> bytes | None:
    magic, _bom, _ver, _fsize, _hsize, nblocks = struct.unpack_from("<4sHHIHH", raw, 0)
    assert magic == b"BMD0", f"Not BMD0: {magic!r}"
    if nblocks < 2:
        return None
    offs = struct.unpack_from(f"<{nblocks}I", raw, 16)
    for o in offs:
        if raw[o:o + 4] == b"TEX0":
            bsize = struct.unpack_from("<I", raw, o + 4)[0]
            return raw[o:o + bsize]
    return None


def patch_bridge_model(fname: str, side: str) -> None:
    rel = f"res/field/props/models/{fname}"
    raw = subprocess.check_output(["git", "show", f"main:{rel}"], cwd=str(ROOT))
    tex0 = extract_tex0_block(raw)
    assert tex0 is not None, f"{fname}: expected embedded TEX0 block"

    bmd = nsbmd.parse_bmd(raw)
    m = bmd["models"][0]
    orig_nodes = list(m["nodes"])
    orig_sbc = list(m["sbc"])
    orig_mats = list(m["materials"])
    orig_other_dls = [m["shapes"][i]["dl"] for i in (0, 1, 3, 4)]

    # Decode shape[2] (polygon2: overhead counterweight beam & X-truss)
    s2 = m["shapes"][2]
    prims = nsbmd.dl_primitives(nsbmd.dl_decode(s2["dl"]))
    new_prims = []
    clamped_uvs = 0
    moved_verts = 0

    for mode, verts in prims:
        nverts = []
        for v in verts:
            x, y, z = v["pos"]
            s_uv, t_uv = v["uv"]
            if t_uv < MIN_T_FX4:
                t_uv = MIN_T_FX4
                clamped_uvs += 1
            if side == "left":
                x_pivot = -8192  # -2.0 tiles -> wx = 43.50 (pier center)
                if x < x_pivot:
                    x = int(round(x_pivot + (x - x_pivot) * OUTBOARD_SCALE))
                    moved_verts += 1
            else:
                x_pivot = 8192   # +2.0 tiles -> wx = 50.50 (pier center)
                if x > x_pivot:
                    x = int(round(x_pivot + (x - x_pivot) * OUTBOARD_SCALE))
                    moved_verts += 1
            nv = dict(v)
            nv["pos"] = (x, y, z)
            nv["uv"] = (s_uv, t_uv)
            nverts.append(nv)
        new_prims.append((mode, nverts))

    cmds = nsbmd.encode_prims(new_prims)
    s2["dl"] = nsbmd.dl_pack(cmds)

    # Recompute model bounding box accurately from all shapes while preserving pos_scale
    allpos = []
    for sh in m["shapes"]:
        for _mode, vs in nsbmd.dl_primitives(nsbmd.dl_decode(sh["dl"])):
            allpos.extend(v["pos"] for v in vs)
    k = m["info"]["box_pos_scale"] // m["info"]["pos_scale"]
    mn = [min(p[i] for p in allpos) for i in range(3)]
    mx = [max(p[i] for p in allpos) for i in range(3)]
    m["info"]["box_x"] = mn[0] // k
    m["info"]["box_y"] = mn[1] // k
    m["info"]["box_z"] = mn[2] // k
    m["info"]["box_w"] = -(-(mx[0] - mn[0]) // k)
    m["info"]["box_h"] = -(-(mx[1] - mn[1]) // k)
    m["info"]["box_d"] = -(-(mx[2] - mn[2]) // k)

    out_bytes = nsbmd.build_bmd([m], tex0=tex0)
    (MODELS_DIR / fname).write_bytes(out_bytes)

    # Strict round-trip verification
    rt = nsbmd.parse_bmd(out_bytes)
    rm = rt["models"][0]
    assert len(rm["nodes"]) == 6 and rm["nodes"] == orig_nodes, f"{fname}: nodes drifted!"
    assert rm["sbc"] == orig_sbc, f"{fname}: SBC drifted!"
    assert rm["materials"] == orig_mats, f"{fname}: materials drifted!"
    assert [rm["shapes"][i]["dl"] for i in (0, 1, 3, 4)] == orig_other_dls, f"{fname}: other shapes drifted!"
    assert extract_tex0_block(out_bytes) == tex0, f"{fname}: TEX0 drifted!"

    mesh = nsbmd.model_to_mesh(rm)
    sm2 = mesh["meshes"][2]
    wx_prop = 45.5 if side == "left" else 48.5
    wxs = [wx_prop + p[0] - 16.0 for p in sm2["positions"]]
    vs = [u[1] for u in sm2["uvs"]]
    assert min(vs) >= 0.02, f"{fname}: min V {min(vs)} < 0.02!"
    print(
        f"Patched {fname}: {len(raw)} B -> {len(out_bytes)} B | "
        f"6 nodes intact | clamped_uvs={clamped_uvs} (min V={min(vs):.4f}) | "
        f"moved_verts={moved_verts} | counterweight world X=[{min(wxs):.3f}, {max(wxs):.3f}]"
    )


def main() -> None:
    patch_bridge_model("canalave_bridge_left.nsbmd", "left")
    patch_bridge_model("canalave_bridge_right.nsbmd", "right")


if __name__ == "__main__":
    main()
