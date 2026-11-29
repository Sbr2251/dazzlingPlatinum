#!/usr/bin/env python3
"""Clean-room BDSP 3D Move VFX Mesh extractor (ParticleSystemRenderer m_RenderMode==4 + Effects/effmodel).

Scans the owner's unpacked BDSP RomFS battle effect prefabs under:
  <romfs>/Effects/effect/prefab/battle/*   (ParticleSystemRenderer.m_RenderMode == 4)
  <romfs>/Effects/effmodel/*               (standalone 3D move effect meshes)

Exports deduplicated, normalized, sanity-clamped indexed triangle meshes into:
  <out-dir>/vfx/vfx_meshes.bin   (VFXM v1 binary: 16B header + float[8] verts + uint16 indices)
  <out-dir>/vfx/vfx_meshes.json  (mesh catalog with vOff/vCount/iOff/iCount/normScale/ext/solid)

ZERO copyrighted assets or keys are stored in this repository.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import struct
from typing import Any

import numpy as np
import UnityPy
from UnityPy.helpers import MeshHelper


VFXM_MAGIC = b"VFXM"
VFXM_VERSION = 1

SKIP_MESH_TOKENS = ("dummy", "locator", "collider", "collision", "trigger", "debug")
SOLID_MESH_TOKENS = (
    "stone",
    "rock",
    "ice",
    "crystal",
    "gem",
    "diamond",
    "sword",
    "blade",
    "claw",
    "tooth",
    "fang",
    "horn",
    "shell",
    "egg",
    "spoon",
    "koban",
    "leaf",
    "petal",
    "feather",
    "wing",
    "tubasa",
    "seed",
    "tane",
    "tanm",
    "wood",
    "wall",
    "floor",
    "ground",
    "earth",
    "mud",
    "sand",
    "meteor",
    "iron",
    "steel",
    "metal",
    "gear",
    "bone",
    "finger",
    "foot",
    "tail",
    "hasami",
    "mashroom",
    "kinomi",
    "needle",
    "spike",
    "grass",
)


def _is_solid_mesh(name: str) -> int:
    low = name.lower()
    if any(tok in low for tok in ("spark", "beam", "ring", "aura", "tornado", "wind", "sphere", "cylinder", "plane", "glow", "grow", "flash", "fire", "flame", "smoke", "kem", "wave", "thunder", "elec", "water", "rasen", "whirlpool")):
        # Specific crystalline/solid overrides
        if any(tok in low for tok in ("stone", "rock", "ice01", "ice_shard", "crystal")):
            return 1
        return 0
    if any(tok in low for tok in SOLID_MESH_TOKENS):
        return 1
    return 0


def _compute_face_normals(pos: np.ndarray, tris: np.ndarray) -> np.ndarray:
    norms = np.zeros_like(pos, dtype=np.float64)
    v0 = pos[tris[:, 0]]
    v1 = pos[tris[:, 1]]
    v2 = pos[tris[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    np.add.at(norms, tris[:, 0], fn)
    np.add.at(norms, tris[:, 1], fn)
    np.add.at(norms, tris[:, 2], fn)
    nlen = np.linalg.norm(norms, axis=1, keepdims=True)
    norms = np.where(nlen > 1e-6, norms / np.maximum(nlen, 1e-6), np.array([0.0, 1.0, 0.0]))
    return norms.astype(np.float32)


def _compact_mesh(
    pos: np.ndarray, uv: np.ndarray, norm: np.ndarray, tris: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    uniq, inv = np.unique(tris.ravel(), return_inverse=True)
    c_pos = pos[uniq]
    c_uv = uv[uniq]
    c_norm = norm[uniq]
    c_tris = inv.reshape(-1, 3).astype(np.uint32)
    return c_pos, c_uv, c_norm, c_tris


def _decimate_grid(
    pos: np.ndarray,
    uv: np.ndarray,
    norm: np.ndarray,
    tris: np.ndarray,
    max_tris: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Deterministic spatial voxel-clustering decimation to keep huge meshes compact and watertight."""
    if len(tris) <= max_tris:
        return pos, uv, norm, tris

    bmin = pos.min(axis=0)
    bmax = pos.max(axis=0)
    span = np.maximum(bmax - bmin, 1e-5)

    best = None
    for res in (32, 24, 18, 14, 11, 9, 7):
        q = np.floor(((pos - bmin) / span) * res).astype(np.int64)
        q = np.clip(q, 0, res)
        keys = q[:, 0] * ((res + 1) ** 2) + q[:, 1] * (res + 1) + q[:, 2]
        _, first_inv = np.unique(keys, return_inverse=True)
        n_cells = int(first_inv.max()) + 1

        new_tris = first_inv[tris]
        keep = (
            (new_tris[:, 0] != new_tris[:, 1])
            & (new_tris[:, 1] != new_tris[:, 2])
            & (new_tris[:, 2] != new_tris[:, 0])
        )
        new_tris = new_tris[keep]
        if len(new_tris) < 8:
            continue

        # Deduplicate triangles (order-insensitive sorted vertex tuple)
        tsort = np.sort(new_tris, axis=1)
        _, uidx = np.unique(tsort, axis=0, return_index=True)
        new_tris = new_tris[np.sort(uidx)]

        counts = np.bincount(first_inv, minlength=n_cells).astype(np.float64)[:, None]
        counts = np.maximum(counts, 1.0)
        new_pos = np.zeros((n_cells, 3), dtype=np.float64)
        new_uv = np.zeros((n_cells, 2), dtype=np.float64)
        new_norm = np.zeros((n_cells, 3), dtype=np.float64)
        for c in range(3):
            new_pos[:, c] = np.bincount(first_inv, weights=pos[:, c], minlength=n_cells)
            new_norm[:, c] = np.bincount(first_inv, weights=norm[:, c], minlength=n_cells)
        for c in range(2):
            new_uv[:, c] = np.bincount(first_inv, weights=uv[:, c], minlength=n_cells)

        new_pos = (new_pos / counts).astype(np.float32)
        new_uv = (new_uv / counts).astype(np.float32)
        nlen = np.linalg.norm(new_norm, axis=1, keepdims=True)
        new_norm = np.where(nlen > 1e-6, new_norm / np.maximum(nlen, 1e-6), np.array([0.0, 1.0, 0.0])).astype(np.float32)

        c_pos, c_uv, c_norm, c_tris = _compact_mesh(new_pos, new_uv, new_norm, new_tris.astype(np.uint32))
        best = (c_pos, c_uv, c_norm, c_tris)
        if len(c_tris) <= max_tris:
            return best

    if best is not None:
        c_pos, c_uv, c_norm, c_tris = best
        if len(c_tris) > max_tris:
            c_pos, c_uv, c_norm, c_tris = _compact_mesh(c_pos, c_uv, c_norm, c_tris[:max_tris])
        return c_pos, c_uv, c_norm, c_tris

    return _compact_mesh(pos, uv, norm, tris[:max_tris])


def _extract_mesh_arrays(
    mesh_obj: Any, max_tris: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float, list[float]] | None:
    """Decode Unity Mesh -> normalized RH (pos[N,3], uv[N,2], norm[N,3], tris[T,3], raw_span, norm_ext)."""
    try:
        mh = MeshHelper.MeshHandler(mesh_obj)
        mh.process()
    except Exception:
        return None

    if not mh.m_Vertices or len(mh.m_Vertices) < 3:
        return None

    pos = np.array(mh.m_Vertices, dtype=np.float64)[:, :3]
    if not np.all(np.isfinite(pos)):
        pos = np.nan_to_num(pos, nan=0.0, posinf=0.0, neginf=0.0)

    n_verts = len(pos)
    if mh.m_UV0 and len(mh.m_UV0) == n_verts:
        uv = np.array(mh.m_UV0, dtype=np.float32)[:, :2]
        uv = np.nan_to_num(uv, nan=0.0, posinf=0.0, neginf=0.0)
        uv = np.clip(uv, -16.0, 16.0)
        # Unity UV v=0 bottom -> match PNG v=0 top convention cleanly
        uv[:, 1] = 1.0 - uv[:, 1]
    else:
        uv = np.zeros((n_verts, 2), dtype=np.float32)

    if mh.m_Normals and len(mh.m_Normals) == n_verts:
        norm = np.array(mh.m_Normals, dtype=np.float64)[:, :3]
        norm = np.nan_to_num(norm, nan=0.0, posinf=0.0, neginf=0.0)
    else:
        norm = None

    tris_all: list[np.ndarray] = []
    for sm in mh.get_triangles():
        if sm:
            arr = np.asarray(sm, dtype=np.int64)
            if arr.ndim == 2 and arr.shape[1] == 3:
                valid = (
                    (arr[:, 0] >= 0)
                    & (arr[:, 0] < n_verts)
                    & (arr[:, 1] >= 0)
                    & (arr[:, 1] < n_verts)
                    & (arr[:, 2] >= 0)
                    & (arr[:, 2] < n_verts)
                    & (arr[:, 0] != arr[:, 1])
                    & (arr[:, 1] != arr[:, 2])
                    & (arr[:, 2] != arr[:, 0])
                )
                if np.any(valid):
                    tris_all.append(arr[valid].astype(np.uint32))

    if not tris_all:
        return None

    tris = np.concatenate(tris_all, axis=0)
    if len(tris) < 1:
        return None

    # Unity LH -> RH: reflect X and flip triangle winding
    pos[:, 0] = -pos[:, 0]
    tris = tris[:, [0, 2, 1]]

    if norm is not None:
        norm[:, 0] = -norm[:, 0]
        nlen = np.linalg.norm(norm, axis=1, keepdims=True)
        bad = (nlen[:, 0] < 1e-5)
        if np.all(bad):
            norm_f32 = _compute_face_normals(pos, tris)
        else:
            norm = np.where(nlen > 1e-6, norm / np.maximum(nlen, 1e-6), np.array([0.0, 1.0, 0.0]))
            norm_f32 = norm.astype(np.float32)
    else:
        norm_f32 = _compute_face_normals(pos, tris)

    # Compact to referenced vertices before computing bounds
    pos_f32, uv, norm_f32, tris = _compact_mesh(pos.astype(np.float32), uv, norm_f32, tris)
    if len(pos_f32) < 3 or len(tris) < 1:
        return None

    bmin = pos_f32.min(axis=0).astype(np.float64)
    bmax = pos_f32.max(axis=0).astype(np.float64)
    ext = bmax - bmin
    raw_span = float(np.max(ext))
    if not math.isfinite(raw_span) or raw_span < 1e-6:
        return None

    # Preserve authored pivot (e.g. beams anchored at Z=0..1, domes at Y=0..1) unless pivot is stray far away
    center = 0.5 * (bmin + bmax)
    if float(np.linalg.norm(center)) > 2.0 * raw_span:
        pos_f32 = (pos_f32.astype(np.float64) - center).astype(np.float32)

    pos_f32 = np.clip((pos_f32.astype(np.float64) / raw_span), -2.5, 2.5).astype(np.float32)

    # Decimate oversized high-poly meshes deterministically so every mesh renders safely in real time
    if len(tris) > max_tris:
        pos_f32, uv, norm_f32, tris = _decimate_grid(pos_f32, uv, norm_f32, tris, max_tris)

    if len(pos_f32) < 3 or len(tris) < 1 or len(pos_f32) > 65535:
        return None

    nbmin = pos_f32.min(axis=0)
    nbmax = pos_f32.max(axis=0)
    norm_ext = [round(float(x), 4) for x in (nbmax - nbmin)]
    return pos_f32, uv, norm_f32, tris, raw_span, norm_ext


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract BDSP 3D Move VFX meshes into vfx_meshes.{bin,json}")
    ap.add_argument("--romfs", required=True, help="Path to RomFS Data/StreamingAssets/AssetAssistant")
    ap.add_argument("--out-dir", required=True, help="Path to untracked bdsp3d-assets directory")
    ap.add_argument("--max-meshes", type=int, default=380, help="Max total deduplicated meshes to export")
    ap.add_argument("--max-tris", type=int, default=1200, help="Max triangles per mesh (decimated if larger)")
    args = ap.parse_args()

    romfs = Path(args.romfs)
    out_dir = Path(args.out_dir)
    seq_path = out_dir / "sequences" / "waza_sequences.json"
    prefab_dir = romfs / "Effects" / "effect" / "prefab" / "battle"
    effmodel_dir = romfs / "Effects" / "effmodel"

    needed_prefabs: set[str] = set()
    if seq_path.is_file():
        seq_data = json.loads(seq_path.read_text())
        for m in seq_data.get("moves", {}).values():
            for p in m.get("particles", []):
                pn = str(p.get("prefab", "")).strip().lower()
                if pn:
                    needed_prefabs.add(pn)

    # Pass 1: Scan all battle prefabs for ParticleSystemRenderer.m_RenderMode == 4
    usage: Counter[str] = Counter()
    # mesh_name -> (bundle_path, path_id, source_label)
    mesh_sources: dict[str, tuple[Path, int, str]] = {}

    prefab_files = sorted(needed_prefabs) if needed_prefabs else sorted(
        p.name for p in prefab_dir.iterdir() if p.is_file()
    )

    for pn in prefab_files:
        bp = prefab_dir / pn
        if not bp.is_file():
            continue
        try:
            env = UnityPy.load(str(bp))
        except Exception:
            continue

        local_meshes: dict[int, str] = {}
        for o in env.objects:
            if o.type.name == "Mesh":
                try:
                    m = o.read()
                    mname = str(m.m_Name).strip()
                    if mname:
                        local_meshes[o.path_id] = mname
                except Exception:
                    continue

        for o in env.objects:
            if o.type.name != "ParticleSystemRenderer":
                continue
            try:
                t = o.read_typetree()
            except Exception:
                continue
            if not t.get("m_Enabled", 1) or int(t.get("m_RenderMode", 0)) != 4:
                continue
            mp = t.get("m_Mesh", {})
            if int(mp.get("m_FileID", 0)) != 0:
                continue
            pid = int(mp.get("m_PathID", 0))
            mname = local_meshes.get(pid)
            if not mname or any(tok in mname.lower() for tok in SKIP_MESH_TOKENS):
                continue
            usage[mname] += 1
            if mname not in mesh_sources:
                mesh_sources[mname] = (bp, pid, pn)

    # Also scan Effects/effmodel/* for standalone 3D move effect models (fills remaining budget)
    effmodel_candidates: list[tuple[str, Path, int, str]] = []
    if effmodel_dir.is_dir():
        for ef in sorted(effmodel_dir.iterdir()):
            if not ef.is_file():
                continue
            try:
                env = UnityPy.load(str(ef))
            except Exception:
                continue
            for o in env.objects:
                if o.type.name != "Mesh":
                    continue
                try:
                    m = o.read()
                    mname = str(m.m_Name).strip()
                except Exception:
                    continue
                if not mname or any(tok in mname.lower() for tok in SKIP_MESH_TOKENS):
                    continue
                if mname not in mesh_sources:
                    effmodel_candidates.append((mname, ef, o.path_id, f"effmodel/{ef.name}"))
                    # Keep first primary mesh per effmodel bundle to stay compact
                    break

    # Rank: ALL m_RenderMode==4 battle prefab meshes first (by frequency), then effmodel supplements
    selected: list[tuple[str, Path, int, str, int]] = []
    for mname, cnt in usage.most_common():
        if len(selected) >= args.max_meshes:
            break
        bp, pid, src = mesh_sources[mname]
        selected.append((mname, bp, pid, src, cnt))

    seen_names = {x[0] for x in selected}
    for mname, bp, pid, src in effmodel_candidates:
        if len(selected) >= args.max_meshes:
            break
        if mname in seen_names:
            continue
        seen_names.add(mname)
        selected.append((mname, bp, pid, src, 0))

    # Group by bundle path so each Unity bundle is only loaded once during decode
    by_bundle: dict[Path, list[tuple[str, int, str, int]]] = {}
    for mname, bp, pid, src, cnt in selected:
        by_bundle.setdefault(bp, []).append((mname, pid, src, cnt))

    vert_chunks: list[np.ndarray] = []
    idx_chunks: list[np.ndarray] = []
    mesh_meta: dict[str, dict[str, Any]] = {}
    v_cursor = 0
    i_cursor = 0
    decimated_cnt = 0

    for bp, items in by_bundle.items():
        try:
            env = UnityPy.load(str(bp))
        except Exception:
            continue
        objs_by_pid = {o.path_id: o for o in env.objects if o.type.name == "Mesh"}
        for mname, pid, src, cnt in items:
            o = objs_by_pid.get(pid)
            if o is None:
                continue
            try:
                mobj = o.read()
            except Exception:
                continue
            res = _extract_mesh_arrays(mobj, args.max_tris)
            if res is None:
                continue
            pos, uv, norm, tris, raw_span, norm_ext = res
            n_v = len(pos)
            n_i = len(tris) * 3
            if n_v > 65535 or n_i < 3:
                continue
            if len(tris) == args.max_tris:
                decimated_cnt += 1

            # Pack interleaved float32[8]: pos(3), uv(2), norm(3)
            vbuf = np.empty((n_v, 8), dtype="<f4")
            vbuf[:, 0:3] = pos
            vbuf[:, 3:5] = uv
            vbuf[:, 5:8] = norm
            ibuf = tris.ravel().astype("<u2")

            vert_chunks.append(vbuf)
            idx_chunks.append(ibuf)
            mesh_meta[mname] = {
                "vOff": v_cursor,
                "vCount": n_v,
                "iOff": i_cursor,
                "iCount": n_i,
                "normScale": round(raw_span, 5),
                "ext": norm_ext,
                "solid": _is_solid_mesh(mname),
                "uses": cnt,
                "source": src,
            }
            v_cursor += n_v
            i_cursor += n_i

    # Stable key order in JSON
    sorted_meta = {k: mesh_meta[k] for k in sorted(mesh_meta.keys())}

    vfx_dir = out_dir / "vfx"
    vfx_dir.mkdir(parents=True, exist_ok=True)
    bin_path = vfx_dir / "vfx_meshes.bin"
    json_path = vfx_dir / "vfx_meshes.json"

    tmp_bin = bin_path.with_suffix(".bin.tmp")
    with open(tmp_bin, "wb") as f:
        f.write(struct.pack("<4sIII", VFXM_MAGIC, VFXM_VERSION, v_cursor, i_cursor))
        for vc in vert_chunks:
            f.write(vc.tobytes())
        for ic in idx_chunks:
            f.write(ic.tobytes())
    tmp_bin.replace(bin_path)

    tmp_json = json_path.with_suffix(".json.tmp")
    payload = {
        "version": VFXM_VERSION,
        "bin": "vfx_meshes.bin",
        "totalVerts": v_cursor,
        "totalIndices": i_cursor,
        "meshCount": len(sorted_meta),
        "meshes": sorted_meta,
    }
    tmp_json.write_text(json.dumps(payload, separators=(",", ":")))
    tmp_json.replace(json_path)

    rm4_exported = sum(1 for v in sorted_meta.values() if v["uses"] > 0)
    eff_exported = len(sorted_meta) - rm4_exported
    bin_mb = bin_path.stat().st_size / (1024.0 * 1024.0)
    json_kb = json_path.stat().st_size / 1024.0
    print(
        f"Extracted {len(sorted_meta)} 3D VFX meshes ({rm4_exported} battle rm4 + {eff_exported} effmodel, "
        f"{v_cursor} verts, {i_cursor // 3} tris) -> {bin_path} ({bin_mb:.2f} MB) + {json_path} ({json_kb:.1f} KB)"
    )


if __name__ == "__main__":
    main()
