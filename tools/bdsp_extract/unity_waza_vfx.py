#!/usr/bin/env python3
"""Clean-room BDSP Unity Shuriken ParticleSystem move-VFX prefab extractor.

Extracts all ewNNN_* battle effect bundles referenced by sequences/waza_sequences.json
from the owner's unpacked BDSP RomFS into:
  <out-dir>/vfx/waza_prefabs.json

Wave 10 upgrades:
  - Emits "mesh" (+ optional "mScale"/"mRot") for ParticleSystemRenderer.m_RenderMode == 4
    emitters whose mesh is present in vfx/vfx_meshes.json.
  - Emits "worldSpace": 1 for Unity World simulation-space emitters (moveWithTransform == 1
    or rateOverDistance > 0 in Unity 2019.4 BDSP prefabs) and converts rateOverDistance
    into emission rate so moving beams/flames/projectiles leave persistent world-space trails.
  - Emits 3-key "cMid" (RGBA at t=0.5) and "szMid" (size at t=0.5) from BDSP's true
    CustomDataModule.color0/1, ColorModule.gradient, and SizeModule.curve keyframes.
  - Preserves up to 8 emitters per prefab (prioritizing real 3D mesh emitters + colored bursts),
    composes parent Transform m_LocalScale/m_LocalPosition/m_LocalRotation chains into meters,
    preserves disabled ShapeModule as shape=-1 (forward point emitter), and validates 100%
    sprite & mesh key coverage against vfx/manifest.json & vfx/vfx_meshes.json before atomic publish.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import UnityPy


def _clamp(v: float, lo: float, hi: float) -> float:
    if not math.isfinite(v):
        return lo
    return max(lo, min(hi, v))


def _mm_scalar(obj: Any, default: float = 0.0) -> float:
    if isinstance(obj, (int, float)):
        return float(obj)
    if isinstance(obj, dict) and "scalar" in obj:
        s = float(obj["scalar"])
        if obj.get("minMaxState") == 3 and "minScalar" in obj:
            return 0.5 * (s + float(obj["minScalar"]))
        return s
    return default


def _eval_anim_curve(curve: Any, t: float, default: float = 1.0) -> float:
    """Piecewise-linear evaluation of a Unity AnimationCurve m_Curve list at normalized t in [0, 1]."""
    if not isinstance(curve, list) or not curve:
        return default
    pts: list[tuple[float, float]] = []
    for kf in curve:
        if isinstance(kf, dict):
            kt = float(kf.get("time", 0.0))
            kv = float(kf.get("value", default))
            if math.isfinite(kt) and math.isfinite(kv):
                pts.append((kt, kv))
    if not pts:
        return default
    pts.sort(key=lambda x: x[0])
    if t <= pts[0][0]:
        return pts[0][1]
    if t >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        t0, v0 = pts[i]
        t1, v1 = pts[i + 1]
        if t <= t1:
            span = t1 - t0
            u = (t - t0) / span if span > 1e-6 else 0.0
            return v0 + (v1 - v0) * u
    return pts[-1][1]


def _extract_rgba(c: Any, default=(1.0, 1.0, 1.0, 1.0)) -> list[float]:
    if isinstance(c, dict):
        if "rgba" in c and isinstance(c["rgba"], int):
            v = c["rgba"] & 0xFFFFFFFF
            return [
                round((v & 0xFF) / 255.0, 3),
                round(((v >> 8) & 0xFF) / 255.0, 3),
                round(((v >> 16) & 0xFF) / 255.0, 3),
                round(((v >> 24) & 0xFF) / 255.0, 3),
            ]
        if "r" in c:
            return [
                round(_clamp(float(c.get("r", 1.0)), 0.0, 2.0), 3),
                round(_clamp(float(c.get("g", 1.0)), 0.0, 2.0), 3),
                round(_clamp(float(c.get("b", 1.0)), 0.0, 2.0), 3),
                round(_clamp(float(c.get("a", 1.0)), 0.0, 1.0), 3),
            ]
    return list(default)


def _is_neutral_white(c: list[float]) -> bool:
    return abs(c[0] - 1.0) < 0.03 and abs(c[1] - 1.0) < 0.03 and abs(c[2] - 1.0) < 0.03


def _sample_unity_gradient(grad: dict[str, Any], t: float, fallback: list[float]) -> list[float]:
    """Sample a Unity Gradient dict at normalized t in [0, 1] using ctime/atime keys."""
    n_col = max(1, min(8, int(grad.get("m_NumColorKeys", 2))))
    n_alp = max(1, min(8, int(grad.get("m_NumAlphaKeys", 2))))

    ckeys: list[tuple[float, list[float]]] = []
    for i in range(n_col):
        ct = float(grad.get(f"ctime{i}", int(round(65535 * i / max(1, n_col - 1))))) / 65535.0
        col = _extract_rgba(grad.get(f"key{i}"), fallback)
        ckeys.append((_clamp(ct, 0.0, 1.0), col[:3]))
    ckeys.sort(key=lambda x: x[0])

    akeys: list[tuple[float, float]] = []
    for i in range(n_alp):
        at = float(grad.get(f"atime{i}", int(round(65535 * i / max(1, n_alp - 1))))) / 65535.0
        alp = _extract_rgba(grad.get(f"key{i}"), fallback)[3]
        akeys.append((_clamp(at, 0.0, 1.0), alp))
    akeys.sort(key=lambda x: x[0])

    # Interpolate RGB
    rgb = ckeys[0][1]
    if t >= ckeys[-1][0]:
        rgb = ckeys[-1][1]
    elif t > ckeys[0][0]:
        for i in range(len(ckeys) - 1):
            t0, c0 = ckeys[i]
            t1, c1 = ckeys[i + 1]
            if t <= t1:
                u = (t - t0) / (t1 - t0) if (t1 - t0) > 1e-6 else 0.0
                rgb = [c0[j] + (c1[j] - c0[j]) * u for j in range(3)]
                break

    # Interpolate Alpha
    a = akeys[0][1]
    if t >= akeys[-1][0]:
        a = akeys[-1][1]
    elif t > akeys[0][0]:
        for i in range(len(akeys) - 1):
            t0, a0 = akeys[i]
            t1, a1 = akeys[i + 1]
            if t <= t1:
                u = (t - t0) / (t1 - t0) if (t1 - t0) > 1e-6 else 0.0
                a = a0 + (a1 - a0) * u
                break

    return [round(_clamp(rgb[0], 0.0, 2.0), 3), round(_clamp(rgb[1], 0.0, 2.0), 3), round(_clamp(rgb[2], 0.0, 2.0), 3), round(_clamp(a, 0.0, 1.0), 3)]


def _eval_gradient_3key(mmg: Any, fallback_c0: list[float]) -> tuple[list[float], list[float], list[float], bool]:
    """Returns (c0, cMid, c1, has_authored_color) sampled at t=0.0, 0.5, 1.0."""
    if not isinstance(mmg, dict):
        c_mid = [fallback_c0[0], fallback_c0[1], fallback_c0[2], round(fallback_c0[3] * 0.75, 3)]
        c_end = [fallback_c0[0], fallback_c0[1], fallback_c0[2], 0.0]
        return list(fallback_c0), c_mid, c_end, False
    state = int(mmg.get("minMaxState", 0))
    if state in (0, 2):
        c = _extract_rgba(mmg.get("maxColor"), fallback_c0)
        if state == 2 and isinstance(mmg.get("minColor"), dict):
            cm = _extract_rgba(mmg.get("minColor"), c)
            c = [round(0.5 * (c[i] + cm[i]), 3) for i in range(4)]
        c_mid = [c[0], c[1], c[2], round(c[3], 3)]
        c_end = [c[0], c[1], c[2], max(0.0, round(c[3] * 0.15, 3))]
        return c, c_mid, c_end, not _is_neutral_white(c)
    grad = mmg.get("maxGradient")
    if isinstance(grad, dict):
        k0 = _sample_unity_gradient(grad, 0.0, fallback_c0)
        km = _sample_unity_gradient(grad, 0.5, k0)
        k1 = _sample_unity_gradient(grad, 1.0, k0)
        # Preserve vibrant mid-color if key0 is pure white flash at t=0
        if _is_neutral_white(k0) and not _is_neutral_white(km):
            k0 = [km[0], km[1], km[2], max(k0[3], km[3] * 0.85)]
        if k0[3] < 0.35 and km[3] >= 0.35:
            k0[3] = round(max(k0[3], km[3] * 0.65), 3)
        has_col = (not _is_neutral_white(k0)) or (not _is_neutral_white(km)) or (not _is_neutral_white(k1))
        return k0, km, k1, has_col
    c = _extract_rgba(mmg.get("maxColor"), fallback_c0)
    return c, list(c), [c[0], c[1], c[2], 0.0], not _is_neutral_white(c)


def _element_fallback_color(hint: str) -> tuple[list[float], list[float], list[float]] | None:
    low = hint.lower()
    table = [
        (["fire", "flame", "flare", "burn", "lava", "magma", "ember", "heat"],
         ([1.0, 0.88, 0.35, 0.95], [1.0, 0.52, 0.10, 0.92], [0.96, 0.18, 0.04, 0.0])),
        (["thunder", "elec", "spark", "volt", "bolt", "lightning", "shock"],
         ([1.0, 0.98, 0.55, 0.98], [1.0, 0.90, 0.22, 0.95], [0.95, 0.72, 0.08, 0.0])),
        (["ice", "frost", "freeze", "snow", "blizz", "hail", "cold"],
         ([0.84, 0.98, 1.0, 0.95], [0.54, 0.88, 1.0, 0.90], [0.24, 0.68, 0.98, 0.0])),
        (["water", "hydro", "surf", "aqua", "splash", "bubble", "rain", "wave"],
         ([0.55, 0.90, 1.0, 0.92], [0.28, 0.70, 0.98, 0.88], [0.10, 0.44, 0.94, 0.0])),
        (["leaf", "grass", "petal", "vine", "seed", "wood", "solar"],
         ([0.52, 0.96, 0.38, 0.95], [0.32, 0.84, 0.22, 0.90], [0.16, 0.64, 0.12, 0.0])),
        (["rock", "stone", "earth", "quake", "sand", "mud", "crack", "ground"],
         ([0.84, 0.70, 0.48, 0.95], [0.72, 0.56, 0.34, 0.92], [0.52, 0.38, 0.22, 0.0])),
        (["psy", "psychic", "tele", "zen", "dream", "hypno"],
         ([1.0, 0.54, 0.90, 0.92], [0.88, 0.34, 0.92, 0.88], [0.64, 0.18, 0.92, 0.0])),
        (["shadow", "ghost", "dark", "night", "curse", "hex", "crunch"],
         ([0.56, 0.32, 0.82, 0.92], [0.38, 0.18, 0.62, 0.86], [0.16, 0.06, 0.30, 0.0])),
        (["dragon", "draco", "outrage", "twister"],
         ([0.52, 0.48, 1.0, 0.95], [0.66, 0.34, 0.98, 0.90], [0.78, 0.20, 0.94, 0.0])),
        (["poison", "toxic", "sludge", "venom", "acid"],
         ([0.82, 0.34, 0.96, 0.92], [0.66, 0.22, 0.84, 0.88], [0.44, 0.10, 0.64, 0.0])),
        (["fight", "combat", "punch", "kick", "chop", "aura", "ew370"],
         ([1.0, 0.66, 0.32, 0.95], [0.98, 0.40, 0.18, 0.90], [0.90, 0.18, 0.12, 0.0])),
        (["fairy", "moon", "dazzl", "star", "charm"],
         ([1.0, 0.76, 0.94, 0.95], [0.98, 0.58, 0.86, 0.90], [0.96, 0.40, 0.76, 0.0])),
        (["steel", "iron", "metal", "meteor", "flash_cannon"],
         ([0.88, 0.92, 1.0, 0.95], [0.72, 0.78, 0.88, 0.90], [0.50, 0.60, 0.74, 0.0])),
    ]
    for keys, cols in table:
        if any(k in low for k in keys):
            return cols
    return None


def _pick_sprite(hint: str, valid_sprites: set[str], tex_to_sprite: dict[str, str]) -> str:
    low = hint.lower()
    for tname, sname in tex_to_sprite.items():
        if tname and tname in low:
            return sname
    rules = [
        (["fire", "flame", "flare", "burn", "lava", "magma", "ember", "heat"],
         ["fire_flipbook", "fire_main", "fire_core", "ember"]),
        (["thunder", "elec", "spark", "volt", "bolt", "lightning", "shock", "paraly"],
         ["electric_bolt", "electric_spark", "electric_arc", "electric_flash"]),
        (["ice", "frost", "freeze", "snow", "blizz", "hail", "cold"],
         ["ice_burst", "ice_crystal", "ice_shard"]),
        (["water", "hydro", "surf", "aqua", "splash", "wave", "rain", "bubble", "mist"],
         ["water_splash", "water_spray", "water_hit", "water_ring", "bubble"]),
        (["leaf", "grass", "petal", "vine", "seed", "wood", "solar", "razor"],
         ["leaf", "petal"]),
        (["rock", "stone", "earth", "quake", "sand", "mud", "crack", "debris", "ground", "dig"],
         ["rock_chunk", "ground_crack", "ground_dust", "contact_dust"]),
        (["psy", "psychic", "tele", "zen", "dream", "future", "mind", "hypno"],
         ["psychic_wave", "psychic_ring", "ring_ripple"]),
        (["shadow", "ghost", "dark", "night", "curse", "hex", "crunch", "bite", "sucker"],
         ["shadow_wisp", "ghost_wisp", "dark_aura", "shadow_flash"]),
        (["dragon", "draco", "outrage", "twister"],
         ["dragon_energy", "beam_core", "ring_ripple"]),
        (["poison", "toxic", "sludge", "venom", "acid", "gunk"],
         ["poison_drop", "bubble", "smoke_puff"]),
        (["bug", "web", "silk", "xscissor", "buzz", "signal"],
         ["bug_silk", "claw_slash", "ring_ripple"]),
        (["steel", "iron", "metal", "meteor", "flash_cannon", "bullet"],
         ["steel_gleam", "impact_star", "spark_dot"]),
        (["wind", "gust", "air", "wing", "fly", "aerial", "feather", "brave", "hurricane"],
         ["feather", "wind_gust", "slash_arc"]),
        (["fairy", "moon", "dazzl", "star", "wish", "charm", "sweet"],
         ["fairy_star", "impact_star", "glow_halo"]),
        (["slash", "srash", "cut", "claw", "blade", "chop", "slice", "scissor"],
         ["claw_slash", "contact_slash", "slash_arc"]),
        (["smoke", "kem", "dust", "cloud", "smog", "fog"],
         ["smoke_billow", "smoke_flipbook", "smoke_puff", "contact_dust"]),
        (["line", "speed", "streak", "rush", "dash", "quick"],
         ["speed_line", "slash_arc"]),
        (["ring", "ripple", "shockwave", "wave", "pulse", "aura"],
         ["impact_ring", "ring_ripple", "shock_ring", "energy_ring"]),
        (["beam", "ray", "laser", "hyper"],
         ["beam_core", "glow_orb"]),
        (["explod", "boom", "blast", "bomb"],
         ["explosion_burst", "impact_burst"]),
        (["hit", "punch", "kick", "fight", "combat", "tackle", "slam", "impact", "frash", "flash"],
         ["contact_hitmark", "impact_burst", "impact_star", "electric_flash"]),
        (["grow", "glow", "orb", "ball", "light", "shine", "glint"],
         ["glow_orb", "glow_halo", "spark_dot"]),
    ]
    for keys, cands in rules:
        if any(k in low for k in keys):
            for c in cands:
                if c in valid_sprites:
                    return c
    for fb in ("glow_orb", "impact_star", "contact_hitmark"):
        if fb in valid_sprites:
            return fb
    return next(iter(sorted(valid_sprites)))


def _is_additive(mat_name: str, ps_name: str, mat_floats: dict[str, float]) -> int:
    dst = mat_floats.get("_DstBlend", -1.0)
    if dst == 1.0:
        return 1
    if dst == 10.0:
        return 0
    low = (mat_name + " " + ps_name).lower()
    if any(k in low for k in ("smoke", "kem", "dust", "rock", "stone", "crack", "shadow", "dark", "mud", "leaf", "petal", "feather")):
        return 0
    if any(k in low for k in ("add", "grow", "glow", "fire", "spark", "beam", "flash", "frash", "hit", "star", "bolt", "ray", "light")):
        return 1
    return 1


def _mat3_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    out = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            out[i][j] = a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j]
    return out


def _quat_to_mat3(qx: float, qy: float, qz: float, qw: float) -> list[list[float]]:
    n = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw)
    if n < 1e-6:
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    x, y, z, w = qx / n, qy / n, qz / n, qw / n
    return [
        [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)],
        [2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)],
        [2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)],
    ]


def _unity_euler_zxy_to_mat3(rx: float, ry: float, rz: float) -> list[list[float]]:
    """Unity intrinsic Z-X-Y rotation matrix R = Ry * Rx * Rz (left-handed)."""
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = [[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]]
    Ry = [[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]]
    Rz = [[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]]
    return _mat3_mul(_mat3_mul(Ry, Rx), Rz)


def _mat3_lh_to_rh(R: list[list[float]]) -> list[list[float]]:
    """Similarity transform F * R * F where F = diag(-1, 1, 1)."""
    return [
        [R[0][0], -R[0][1], -R[0][2]],
        [-R[1][0], R[1][1], R[1][2]],
        [-R[2][0], R[2][1], R[2][2]],
    ]


def _mat3_to_xyz_euler(R: list[list[float]]) -> list[float]:
    """Decompose RH rotation matrix R = Rz(rz) * Ry(ry) * Rx(rx) into [rx, ry, rz] radians."""
    sy = _clamp(-R[2][0], -1.0, 1.0)
    ry = math.asin(sy)
    cy = math.cos(ry)
    if abs(cy) > 1e-5:
        rx = math.atan2(R[2][1], R[2][2])
        rz = math.atan2(R[1][0], R[0][0])
    else:
        rx = math.atan2(-R[1][2], R[1][1])
        rz = 0.0
    return [round(rx, 3), round(ry, 3), round(rz, 3)]


def extract_prefab(
    bundle_path: Path,
    prefab_name: str,
    valid_sprites: set[str],
    sprite_grid: dict[str, tuple[int, int]],
    tex_to_sprite: dict[str, str],
    mesh_catalog: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    try:
        env = UnityPy.load(str(bundle_path))
    except Exception:
        return None

    go_name: dict[int, str] = {}
    tf_by_pid: dict[int, dict[str, Any]] = {}
    go_to_tf: dict[int, int] = {}
    go_psr: dict[int, dict[str, Any]] = {}
    materials: dict[int, dict[str, Any]] = {}
    tex_names: dict[int, str] = {}
    mesh_names: dict[int, str] = {}

    for o in env.objects:
        tn = o.type.name
        try:
            if tn == "GameObject":
                t = o.read_typetree()
                go_name[o.path_id] = str(t.get("m_Name", ""))
            elif tn == "Transform":
                t = o.read_typetree()
                tf_by_pid[o.path_id] = t
                gpid = t.get("m_GameObject", {}).get("m_PathID", 0)
                if gpid:
                    go_to_tf[gpid] = o.path_id
            elif tn == "ParticleSystemRenderer":
                t = o.read_typetree()
                gpid = t.get("m_GameObject", {}).get("m_PathID", 0)
                go_psr[gpid] = t
            elif tn == "Material":
                materials[o.path_id] = o.read_typetree()
            elif tn == "Texture2D":
                tex_names[o.path_id] = str(o.read().m_Name)
            elif tn == "Mesh":
                mesh_names[o.path_id] = str(o.read().m_Name).strip()
        except Exception:
            continue

    # Compose parent Transform hierarchy -> world-relative offset + cumulative scale + cumulative LH rotation!
    def _compose_tf(gpid: int) -> tuple[list[float], float, list[list[float]]]:
        tf_pid = go_to_tf.get(gpid, 0)
        chain = []
        seen = set()
        while tf_pid and tf_pid in tf_by_pid and tf_pid not in seen and len(chain) < 16:
            seen.add(tf_pid)
            t = tf_by_pid[tf_pid]
            chain.append(t)
            tf_pid = t.get("m_Father", {}).get("m_PathID", 0)
        chain.reverse()
        px = py = pz = 0.0
        sx = sy = sz = 1.0
        R_u = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        for t in chain:
            lp = t.get("m_LocalPosition", {})
            ls = t.get("m_LocalScale", {})
            lr = t.get("m_LocalRotation", {})
            px += float(lp.get("x", 0.0)) * sx
            py += float(lp.get("y", 0.0)) * sy
            pz += float(lp.get("z", 0.0)) * sz
            sx *= abs(float(ls.get("x", 1.0)))
            sy *= abs(float(ls.get("y", 1.0)))
            sz *= abs(float(ls.get("z", 1.0)))
            q_mat = _quat_to_mat3(
                float(lr.get("x", 0.0)),
                float(lr.get("y", 0.0)),
                float(lr.get("z", 0.0)),
                float(lr.get("w", 1.0)),
            )
            R_u = _mat3_mul(R_u, q_mat)
        uni_s = (sx + sy + sz) / 3.0
        if not math.isfinite(uni_s) or uni_s < 0.001:
            uni_s = 1.0
        # Flip X for RH offset consistency
        return (
            [round(_clamp(-px, -3.5, 3.5), 3), round(_clamp(py, -3.5, 3.5), 3), round(_clamp(pz, -3.5, 3.5), 3)],
            _clamp(uni_s, 0.005, 5.0),
            R_u,
        )

    emitters: list[tuple[float, dict[str, Any]]] = []
    for o in env.objects:
        if o.type.name != "ParticleSystem":
            continue
        try:
            t = o.read_typetree()
        except Exception:
            continue
        gpid = t.get("m_GameObject", {}).get("m_PathID", 0)
        psr = go_psr.get(gpid)
        if not psr or not psr.get("m_Enabled", 1):
            continue
        em = t.get("EmissionModule", {})
        if not em.get("enabled", 1):
            continue

        gn = go_name.get(gpid, "")
        mats = psr.get("m_Materials", [])
        mat_pid = mats[0].get("m_PathID", 0) if mats else 0
        mat = materials.get(mat_pid)
        if gn.lower() == prefab_name.lower() and mat is None:
            continue

        dur = _clamp(float(t.get("lengthInSec", 1.0)), 0.08, 6.0)
        delay = _clamp(_mm_scalar(t.get("startDelay"), 0.0), 0.0, 4.0)
        rate = _mm_scalar(em.get("rateOverTime"), 0.0)
        rod = _mm_scalar(em.get("rateOverDistance"), 0.0)
        if rod > 0.01:
            # Convert rateOverDistance (particles/meter) to continuous emission rate (~4 m/s travel)
            rate += _clamp(rod * 4.5, 4.0, 48.0)

        burst_cnt = 0
        bursts = em.get("m_Bursts", [])
        if isinstance(bursts, list):
            for b in bursts:
                if isinstance(b, dict):
                    cnt = int(round(_mm_scalar(b.get("countCurve"), float(b.get("maxCount", b.get("minCount", 0))))))
                    cyc = int(b.get("cycleCount", 1))
                    rep = float(b.get("repeatInterval", 0.0))
                    if cyc == 0 and rep > 0.02 and cnt > 0:
                        rate += cnt / rep
                    elif cyc > 1 and rep > 0.02 and cnt > 0:
                        rate += (cnt * min(cyc, 10)) / max(dur, rep * min(cyc, 10))
                    else:
                        burst_cnt += max(0, cnt)
        if rate <= 0.01 and burst_cnt <= 0:
            if mat is None:
                continue
            burst_cnt = 3

        init = t.get("InitialModule", {})
        shape_mod = t.get("ShapeModule", {})
        col_mod = t.get("ColorModule", {})
        custom_mod = t.get("CustomDataModule", {})
        sz_mod = t.get("SizeModule", {})

        off, tf_scale, R_tf_u = _compose_tf(gpid)
        life = _clamp(_mm_scalar(init.get("startLifetime"), 0.45), 0.08, 4.0)
        spd = _clamp(_mm_scalar(init.get("startSpeed"), 0.0) * tf_scale, -14.0, 18.0)

        # Unity 2019.4 BDSP ParticleSystem.moveWithTransform is ParticleSystemSimulationSpace:
        # 0 = Local (72% of prefabs), 1 = World (137/139 rateOverDistance trail emitters!), 2 = Custom.
        mwt = int(t.get("moveWithTransform", 0))
        world_space = 1 if (mwt == 1 or rod > 0.01) else 0

        # Check for real BDSP 3D mesh particle (m_RenderMode == 4)
        render_mode = int(psr.get("m_RenderMode", 0))
        mesh_key = ""
        mesh_info: dict[str, Any] | None = None
        if render_mode == 4:
            mp = psr.get("m_Mesh", {})
            if int(mp.get("m_FileID", 0)) == 0:
                cand = mesh_names.get(int(mp.get("m_PathID", 0)), "")
                if cand and cand in mesh_catalog:
                    mesh_key = cand
                    mesh_info = mesh_catalog[cand]

        # Compute size & 3-key curve (sz0, szMid, sz1)
        m_scale_out: list[float] | None = None
        m_rot_out: list[float] | None = None
        if mesh_info is not None:
            norm_scale = float(mesh_info.get("normScale", 1.0))
            if not math.isfinite(norm_scale) or norm_scale < 1e-5:
                norm_scale = 1.0
            sx_raw = abs(_mm_scalar(init.get("startSize"), 0.5)) * tf_scale * norm_scale
            if bool(init.get("size3D", False)):
                sy_raw = abs(_mm_scalar(init.get("startSizeY"), _mm_scalar(init.get("startSize"), 0.5))) * tf_scale * norm_scale
                sz_raw = abs(_mm_scalar(init.get("startSizeZ"), _mm_scalar(init.get("startSize"), 0.5))) * tf_scale * norm_scale
            else:
                sy_raw = sx_raw
                sz_raw = sx_raw
            max_axis = max(sx_raw, sy_raw, sz_raw, 1e-4)
            # Clamp physical mesh size in meters (rocks min 0.16m, beams up to 6.5m)
            base_sz = _clamp(max_axis, 0.16, 6.5)
            ratio = [
                round(_clamp(sx_raw / max_axis, 0.05, 1.0), 3),
                round(_clamp(sy_raw / max_axis, 0.05, 1.0), 3),
                round(_clamp(sz_raw / max_axis, 0.05, 1.0), 3),
            ]
            if abs(ratio[0] - 1.0) > 0.03 or abs(ratio[1] - 1.0) > 0.03 or abs(ratio[2] - 1.0) > 0.03:
                m_scale_out = ratio

            # Compose Transform rotation + InitialModule startRotation3D -> RH Euler XYZ
            if bool(init.get("rotation3D", False)):
                irx = _mm_scalar(init.get("startRotationX"), 0.0)
                iry = _mm_scalar(init.get("startRotationY"), 0.0)
                irz = _mm_scalar(init.get("startRotation"), 0.0)
            else:
                irx = 0.0
                iry = 0.0
                irz = _mm_scalar(init.get("startRotation"), 0.0)
            R_init_u = _unity_euler_zxy_to_mat3(irx, iry, irz)
            R_rh = _mat3_lh_to_rh(_mat3_mul(R_tf_u, R_init_u))
            euler = _mat3_to_xyz_euler(R_rh)
            if abs(euler[0]) > 0.02 or abs(euler[1]) > 0.02 or abs(euler[2]) > 0.02:
                m_rot_out = euler
        else:
            raw_sz = _mm_scalar(init.get("startSize"), 0.5) * tf_scale
            if raw_sz > 6.0:
                raw_sz *= 0.05
            base_sz = _clamp(raw_sz, 0.08, 3.2)

        sz_lo = 0.14 if mesh_info is not None else 0.08
        sz_hi = 6.8 if mesh_info is not None else 3.8
        sz0 = base_sz
        sz_mid = base_sz
        sz1 = base_sz
        if sz_mod.get("enabled", 0):
            sc_mult = _mm_scalar(sz_mod.get("curve"), 1.0)
            if sc_mult <= 0.05:
                sc_mult = 1.0
            curve = sz_mod.get("curve", {}).get("maxCurve", {}).get("m_Curve", [])
            if isinstance(curve, list) and len(curve) >= 2:
                v0 = max(0.05, _eval_anim_curve(curve, 0.0, 1.0))
                vm = max(0.05, _eval_anim_curve(curve, 0.5, 0.5 * (v0 + 1.0)))
                v1 = max(0.05, _eval_anim_curve(curve, 1.0, 1.0))
                sz0 = _clamp(base_sz * v0 * sc_mult, sz_lo, sz_hi)
                sz_mid = _clamp(base_sz * vm * sc_mult, sz_lo, sz_hi)
                sz1 = _clamp(base_sz * v1 * sc_mult, sz_lo, sz_hi)
            else:
                sz_mid = _clamp(base_sz * 1.05, sz_lo, sz_hi)
                sz1 = _clamp(base_sz * 1.10, sz_lo, sz_hi)

        # Extract BDSP's TRUE 3-key particle color: CustomDataModule -> ColorModule -> InitialModule -> Material -> fallback
        c0_init, cm_init, _, init_has = _eval_gradient_3key(init.get("startColor"), [1.0, 1.0, 1.0, 1.0])
        c0 = list(c0_init)
        c_mid = list(cm_init)
        c1 = [c0[0], c0[1], c0[2], 0.0]
        got_color = init_has

        if custom_mod.get("enabled", 0):
            if int(custom_mod.get("mode0", 0)) == 2:
                cc0, ccm, cc1, ch0 = _eval_gradient_3key(custom_mod.get("color0"), [1.0, 1.0, 1.0, 1.0])
                if ch0:
                    c0 = [round(_clamp(c0_init[i] * cc0[i], 0.0, 1.5), 3) for i in range(4)]
                    c_mid = [round(_clamp(cm_init[i] * ccm[i], 0.0, 1.5), 3) for i in range(4)]
                    c1 = [round(_clamp(c0_init[i] * cc1[i], 0.0, 1.5), 3) for i in range(4)]
                    got_color = True
            if not got_color and int(custom_mod.get("mode1", 0)) == 2:
                cc0, ccm, cc1, ch1 = _eval_gradient_3key(custom_mod.get("color1"), [1.0, 1.0, 1.0, 1.0])
                if ch1:
                    c0 = [round(_clamp(c0_init[i] * cc0[i], 0.0, 1.5), 3) for i in range(4)]
                    c_mid = [round(_clamp(cm_init[i] * ccm[i], 0.0, 1.5), 3) for i in range(4)]
                    c1 = [round(_clamp(c0_init[i] * cc1[i], 0.0, 1.5), 3) for i in range(4)]
                    got_color = True

        if col_mod.get("enabled", 0):
            gc0, gcm, gc1, gh = _eval_gradient_3key(col_mod.get("gradient"), [1.0, 1.0, 1.0, 1.0])
            c0 = [round(_clamp(c0[i] * gc0[i], 0.0, 1.5), 3) for i in range(4)]
            c_mid = [round(_clamp(c_mid[i] * gcm[i], 0.0, 1.5), 3) for i in range(4)]
            c1 = [round(_clamp(c1[i] * gc1[i], 0.0, 1.5), 3) for i in range(4)]
            if gh:
                got_color = True

        mat_name = ""
        mat_floats: dict[str, float] = {}
        tex_hint = ""
        if mat:
            mat_name = str(mat.get("m_Name", ""))
            sp = mat.get("m_SavedProperties", {})
            for k, v in sp.get("m_Floats", []):
                mat_floats[k] = float(v)
            for k, v in sp.get("m_Colors", []):
                if k in ("_MulColor", "_Color", "_TintColor", "_BaseColor", "_MainColor", "_StripeColor0"):
                    mc = _extract_rgba(v, (1.0, 1.0, 1.0, 1.0))
                    if not _is_neutral_white(mc) and (mc[0] + mc[1] + mc[2] > 0.08):
                        c0 = [round(_clamp(c0[i] * mc[i], 0.0, 1.5), 3) for i in range(4)]
                        c_mid = [round(_clamp(c_mid[i] * mc[i], 0.0, 1.5), 3) for i in range(4)]
                        c1 = [round(_clamp(c1[i] * mc[i], 0.0, 1.5), 3) for i in range(4)]
                        got_color = True
                        break
            for k, v in sp.get("m_TexEnvs", []):
                tp = v.get("m_Texture", {}).get("m_PathID", 0)
                if tp in tex_names:
                    tex_hint += " " + tex_names[tp]

        hint = f"{tex_hint} {mat_name} {gn} {mesh_key} {prefab_name}"
        if not got_color:
            fb_col = _element_fallback_color(hint)
            if fb_col is not None:
                c0, c_mid, c1 = fb_col
                got_color = True

        # Ensure every emitted particle is visible (never all alpha keys <= 0.20)
        if c0[3] < 0.25 and c_mid[3] < 0.25 and c1[3] < 0.25:
            c0[3] = 0.85
            c_mid[3] = 0.88

        sprite = _pick_sprite(hint, valid_sprites, tex_to_sprite)
        scols, srows = sprite_grid.get(sprite, (1, 1))
        add = _is_additive(mat_name, gn, mat_floats)
        if mesh_info is not None and int(mesh_info.get("solid", 0)) == 1:
            # Solid 3D rocks/ice crystals/blades render in alpha pass for crisp toon shading
            add = 0
        stretch = 1 if (render_mode == 1 or (mesh_key == "" and any(k in hint.lower() for k in ("line", "streak", "bolt", "beam", "ray", "slash")))) else 0

        # Disabled ShapeModule -> shape=-1 (point emitter facing forward, NEVER a giant sphere!)
        shape_enabled = bool(shape_mod.get("enabled", 0))
        shape_type = int(shape_mod.get("type", 0)) if shape_enabled else -1
        raw_rad = float(shape_mod.get("radius", {}).get("value", 0.25) if isinstance(shape_mod.get("radius"), dict) else shape_mod.get("radius", 0.25)) * tf_scale
        if raw_rad > 2.5:
            raw_rad *= 0.15
        rad = _clamp(raw_rad, 0.02, 1.4) if shape_enabled else 0.05
        angle = _clamp(float(shape_mod.get("angle", 18.0)), 1.0, 75.0)

        spec: dict[str, Any] = {
            "delay": round(delay, 3),
            "dur": round(dur, 3),
            "life": round(life, 3),
            "sz0": round(sz0, 3),
            "szMid": round(sz_mid, 3),
            "sz1": round(sz1, 3),
            "spd": round(spd, 2),
            "rate": round(_clamp(rate, 0.0, 50.0), 1),
            "burst": int(_clamp(burst_cnt, 0, 32)),
            "shape": shape_type,
            "rad": round(rad, 3),
            "angle": round(angle, 1),
            "c0": c0,
            "cMid": c_mid,
            "c1": c1,
            "add": add,
            "stretch": stretch,
            "sprite": sprite,
            "cols": scols,
            "rows": srows,
            "off": off,
        }
        if world_space:
            spec["worldSpace"] = 1
        if mesh_key:
            spec["mesh"] = mesh_key
            if m_scale_out is not None:
                spec["mScale"] = m_scale_out
            if m_rot_out is not None:
                spec["mRot"] = m_rot_out

        # Prioritize real 3D mesh emitters + rateOverDistance trail emitters so signature meshes are never dropped
        mesh_boost = 45.0 if mesh_key else 0.0
        trail_boost = 20.0 if rod > 0.01 else 0.0
        score = mesh_boost + trail_boost + (burst_cnt * 2.0 + rate * dur + (3.0 if got_color else 0.0)) * (min(sz0, 2.5) + 0.5)
        emitters.append((score, spec))

    if not emitters:
        return None
    emitters.sort(key=lambda x: (-x[0], x[1]["delay"]))
    return {"emitters": [e[1] for e in emitters[:8]]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--romfs", required=True, help="Path to RomFS Data/StreamingAssets/AssetAssistant")
    ap.add_argument("--out-dir", required=True, help="Path to untracked bdsp3d-assets directory")
    args = ap.parse_args()

    romfs = Path(args.romfs)
    out_dir = Path(args.out_dir)
    seq_path = out_dir / "sequences" / "waza_sequences.json"
    man_path = out_dir / "vfx" / "manifest.json"
    mesh_path = out_dir / "vfx" / "vfx_meshes.json"
    out_path = out_dir / "vfx" / "waza_prefabs.json"

    manifest = json.loads(man_path.read_text())
    sprites = manifest.get("sprites", {})
    if not sprites:
        raise RuntimeError(f"Empty sprite manifest: {man_path}")
    valid_sprites = set(sprites.keys())
    sprite_grid = {k: (int(v.get("cols", 1)), int(v.get("rows", 1))) for k, v in sprites.items()}
    tex_to_sprite = {}
    for k, v in sprites.items():
        st = str(v.get("source_texture", "")).lower().strip()
        if st:
            tex_to_sprite[st] = k

    mesh_catalog: dict[str, dict[str, Any]] = {}
    if mesh_path.is_file():
        mesh_json = json.loads(mesh_path.read_text())
        mesh_catalog = mesh_json.get("meshes", {})

    seq_data = json.loads(seq_path.read_text())
    moves = seq_data.get("moves", {})
    needed_prefabs: set[str] = set()
    for m in moves.values():
        for p in m.get("particles", []):
            pn = str(p.get("prefab", "")).strip().lower()
            if pn:
                needed_prefabs.add(pn)

    prefab_dir = romfs / "Effects" / "effect" / "prefab" / "battle"
    prefabs_out: dict[str, Any] = {}
    missing = 0
    empty = 0
    total_em = 0
    colored_em = 0
    point_em = 0
    mesh_em = 0
    ws_em = 0
    max_rad = 0.0
    for pn in sorted(needed_prefabs):
        bp = prefab_dir / pn
        if not bp.is_file():
            missing += 1
            continue
        res = extract_prefab(bp, pn, valid_sprites, sprite_grid, tex_to_sprite, mesh_catalog)
        if res is None:
            empty += 1
            continue
        for em in res["emitters"]:
            if em["sprite"] not in valid_sprites:
                raise RuntimeError(f"Invalid sprite key {em['sprite']} in {pn}")
            if "mesh" in em and em["mesh"] not in mesh_catalog:
                raise RuntimeError(f"Invalid mesh key {em['mesh']} in {pn}")
            total_em += 1
            if not _is_neutral_white(em["c0"]):
                colored_em += 1
            if em["shape"] == -1:
                point_em += 1
            if em.get("mesh"):
                mesh_em += 1
            if em.get("worldSpace"):
                ws_em += 1
            max_rad = max(max_rad, em["rad"])
        prefabs_out[pn] = res

    # Atomic publish via temp file!
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps({"version": 2, "prefabs": prefabs_out}, separators=(",", ":")))
    tmp_path.replace(out_path)
    print(
        f"Extracted {len(prefabs_out)}/{len(needed_prefabs)} prefabs ({total_em} emitters: "
        f"{colored_em * 100 // max(total_em, 1)}% colored, {mesh_em} 3D-mesh, {ws_em} worldSpace, "
        f"{point_em} point-emitters, max_rad={max_rad:.2f}m) -> {out_path} ({out_path.stat().st_size // 1024} KB)"
    )


if __name__ == "__main__":
    main()
