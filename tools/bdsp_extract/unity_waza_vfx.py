#!/usr/bin/env python3
"""Clean-room BDSP Unity Shuriken ParticleSystem move-VFX prefab extractor.

Reads all ewNNN_* battle effect bundles referenced by sequences/waza_sequences.json
from the owner's unpacked BDSP RomFS and writes compact Shuriken emitter specs to:
  <out-dir>/vfx/waza_prefabs.json

Every emitted `sprite` key is guaranteed to exist in <out-dir>/vfx/manifest.json.
"""

from __future__ import annotations

import argparse
import json
import math
import os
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
    if isinstance(obj, dict):
        if "scalar" in obj:
            s = float(obj["scalar"])
            # For two-constants mode (minMaxState == 3), average minScalar & scalar.
            if obj.get("minMaxState") == 3 and "minScalar" in obj:
                return 0.5 * (s + float(obj["minScalar"]))
            return s
    return default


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


def _eval_gradient_ends(mmg: Any, fallback_c0: list[float]) -> tuple[list[float], list[float]]:
    if not isinstance(mmg, dict):
        return fallback_c0, [fallback_c0[0], fallback_c0[1], fallback_c0[2], 0.0]
    state = int(mmg.get("minMaxState", 0))
    if state in (0, 2):  # constant or random between 2 colors
        c = _extract_rgba(mmg.get("maxColor"), fallback_c0)
        return c, [c[0], c[1], c[2], 0.0]
    grad = mmg.get("maxGradient")
    if isinstance(grad, dict):
        n_col = max(1, int(grad.get("m_NumColorKeys", 2)))
        n_alp = max(1, int(grad.get("m_NumAlphaKeys", 2)))
        k0 = _extract_rgba(grad.get("key0"), fallback_c0)
        k_end = _extract_rgba(grad.get(f"key{min(n_col - 1, 7)}"), k0)
        a0 = _extract_rgba(grad.get("key0"), (1, 1, 1, 1))[3]
        a_end = _extract_rgba(grad.get(f"key{min(n_alp - 1, 7)}"), (1, 1, 1, 0))[3]
        return [k0[0], k0[1], k0[2], a0], [k_end[0], k_end[1], k_end[2], a_end]
    c = _extract_rgba(mmg.get("maxColor"), fallback_c0)
    return c, [c[0], c[1], c[2], 0.0]


def _pick_sprite(hint: str, valid_sprites: set[str], tex_to_sprite: dict[str, str]) -> str:
    low = hint.lower()
    for tname, sname in tex_to_sprite.items():
        if tname and tname in low:
            return sname

    # Semantic BDSP material/prefab/texture keyword mapping (every target checked against valid_sprites!)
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
    if dst == 10.0:  # OneMinusSrcAlpha
        return 0
    low = (mat_name + " " + ps_name).lower()
    if any(k in low for k in ("smoke", "kem", "dust", "rock", "crack", "shadow", "dark", "mud", "leaf", "petal", "feather")):
        return 0
    if any(k in low for k in ("add", "grow", "glow", "fire", "spark", "beam", "flash", "frash", "hit", "star", "bolt", "ray", "light")):
        return 1
    return 1


def extract_prefab(bundle_path: Path, prefab_name: str,
                   valid_sprites: set[str], sprite_grid: dict[str, tuple[int, int]],
                   tex_to_sprite: dict[str, str]) -> dict[str, Any] | None:
    try:
        env = UnityPy.load(str(bundle_path))
    except Exception:
        return None

    objs = {o.path_id: o for o in env.objects}
    # Map GameObject -> Transform localPosition & ParticleSystemRenderer!
    go_name: dict[int, str] = {}
    go_pos: dict[int, list[float]] = {}
    go_psr: dict[int, dict[str, Any]] = {}
    materials: dict[int, dict[str, Any]] = {}
    tex_names: dict[int, str] = {}

    for o in env.objects:
        tn = o.type.name
        try:
            if tn == "GameObject":
                t = o.read_typetree()
                go_name[o.path_id] = str(t.get("m_Name", ""))
            elif tn == "Transform":
                t = o.read_typetree()
                gpid = t.get("m_GameObject", {}).get("m_PathID", 0)
                lp = t.get("m_LocalPosition", {})
                go_pos[gpid] = [
                    round(_clamp(float(lp.get("x", 0.0)), -8.0, 8.0), 3),
                    round(_clamp(float(lp.get("y", 0.0)), -8.0, 8.0), 3),
                    round(_clamp(float(lp.get("z", 0.0)), -8.0, 8.0), 3),
                ]
            elif tn == "ParticleSystemRenderer":
                t = o.read_typetree()
                gpid = t.get("m_GameObject", {}).get("m_PathID", 0)
                go_psr[gpid] = t
            elif tn == "Material":
                materials[o.path_id] = o.read_typetree()
            elif tn == "Texture2D":
                tex_names[o.path_id] = str(o.read().m_Name)
        except Exception:
            continue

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

        # Check rate & bursts
        rate = _mm_scalar(em.get("rateOverTime"), 0.0)
        burst_cnt = 0
        bursts = em.get("m_Bursts", [])
        if isinstance(bursts, list):
            for b in bursts:
                if isinstance(b, dict):
                    burst_cnt += int(round(_mm_scalar(b.get("countCurve"), float(b.get("minCount", 0)))))
        if rate <= 0.01 and burst_cnt <= 0:
            # Skip root container ParticleSystems that have no real material
            mats = psr.get("m_Materials", [])
            if not mats or mats[0].get("m_PathID", 0) == 0:
                continue
            burst_cnt = 4

        # Skip dummy root container stub (name == prefab_name with default Unity 5s/5spd/rate10 and no material)
        gn = go_name.get(gpid, "")
        mats = psr.get("m_Materials", [])
        mat_pid = mats[0].get("m_PathID", 0) if mats else 0
        mat = materials.get(mat_pid)
        if gn.lower() == prefab_name.lower() and mat is None:
            continue

        init = t.get("InitialModule", {})
        shape_mod = t.get("ShapeModule", {})
        col_mod = t.get("ColorModule", {})
        sz_mod = t.get("SizeModule", {})
        uv_mod = t.get("UVModule", {})

        dur = _clamp(float(t.get("lengthInSec", 1.0)), 0.05, 6.0)
        delay = _clamp(_mm_scalar(t.get("startDelay"), 0.0), 0.0, 4.0)
        life = _clamp(_mm_scalar(init.get("startLifetime"), 0.45), 0.05, 4.0)
        spd = _clamp(_mm_scalar(init.get("startSpeed"), 0.0), -18.0, 24.0)
        sz0 = _clamp(_mm_scalar(init.get("startSize"), 0.5), 0.04, 6.0)
        # Check SizeOverLifetime curve end multiplier!
        sz1 = sz0
        if sz_mod.get("enabled", 0):
            curve = sz_mod.get("curve", {}).get("maxCurve", {}).get("m_Curve", [])
            if isinstance(curve, list) and len(curve) >= 2:
                v0 = max(0.05, float(curve[0].get("value", 1.0)))
                v1 = max(0.05, float(curve[-1].get("value", 1.0)))
                sz0 = _clamp(sz0 * v0, 0.04, 6.0)
                sz1 = _clamp(sz0 * (v1 / v0), 0.04, 7.5)
        else:
            sz1 = _clamp(sz0 * 1.15, 0.04, 7.5)

        c0_init, _ = _eval_gradient_ends(init.get("startColor"), [1.0, 1.0, 1.0, 1.0])
        if col_mod.get("enabled", 0):
            gc0, gc1 = _eval_gradient_ends(col_mod.get("gradient"), [1.0, 1.0, 1.0, 1.0])
            c0 = [round(_clamp(c0_init[i] * gc0[i], 0.0, 1.5), 3) for i in range(4)]
            c1 = [round(_clamp(c0_init[i] * gc1[i], 0.0, 1.5), 3) for i in range(4)]
        else:
            c0 = c0_init
            c1 = [c0[0], c0[1], c0[2], 0.0]

        mat_name = ""
        mat_floats: dict[str, float] = {}
        tex_hint = ""
        if mat:
            mat_name = str(mat.get("m_Name", ""))
            sp = mat.get("m_SavedProperties", {})
            for k, v in sp.get("m_Floats", []):
                mat_floats[k] = float(v)
            for k, v in sp.get("m_Colors", []):
                if k in ("_Color", "_TintColor", "_BaseColor", "_MainColor"):
                    mc = _extract_rgba(v, (1.0, 1.0, 1.0, 1.0))
                    # Only apply if non-black tint
                    if mc[0] + mc[1] + mc[2] > 0.05:
                        c0 = [round(_clamp(c0[i] * mc[i], 0.0, 1.5), 3) for i in range(4)]
                        c1 = [round(_clamp(c1[i] * mc[i], 0.0, 1.5), 3) for i in range(4)]
                    break
            for k, v in sp.get("m_TexEnvs", []):
                tp = v.get("m_Texture", {}).get("m_PathID", 0)
                if tp in tex_names:
                    tex_hint += " " + tex_names[tp]

        # If color stayed pure white on an elemental move, keep subtle clean white (additive tint comes from texture/color!)
        hint = f"{tex_hint} {mat_name} {gn} {prefab_name}"
        sprite = _pick_sprite(hint, valid_sprites, tex_to_sprite)
        scols, srows = sprite_grid.get(sprite, (1, 1))
        if uv_mod.get("enabled", 0):
            # Prefer atlas native grid so frames align cleanly with vfx_atlas.png!
            pass
        add = _is_additive(mat_name, gn, mat_floats)
        render_mode = int(psr.get("m_RenderMode", 0))
        stretch = 1 if (render_mode == 1 or any(k in hint.lower() for k in ("line", "streak", "bolt", "beam", "ray", "slash"))) else 0

        shape_type = int(shape_mod.get("type", 0)) if shape_mod.get("enabled", 0) else 0
        rad = _clamp(float(shape_mod.get("radius", {}).get("value", 0.25) if isinstance(shape_mod.get("radius"), dict) else shape_mod.get("radius", 0.25)), 0.02, 4.0)
        angle = _clamp(float(shape_mod.get("angle", 20.0)), 1.0, 89.0)

        spec = {
            "delay": round(delay, 3),
            "dur": round(dur, 3),
            "life": round(life, 3),
            "sz0": round(sz0, 3),
            "sz1": round(sz1, 3),
            "spd": round(spd, 2),
            "rate": round(_clamp(rate, 0.0, 60.0), 1),
            "burst": int(_clamp(burst_cnt, 0, 48)),
            "shape": shape_type,
            "rad": round(rad, 3),
            "angle": round(angle, 1),
            "c0": c0,
            "c1": c1,
            "add": add,
            "stretch": stretch,
            "sprite": sprite,
            "cols": scols,
            "rows": srows,
            "off": go_pos.get(gpid, [0.0, 0.0, 0.0]),
        }
        score = (burst_cnt * 2.0 + rate * dur) * (sz0 + 0.5)
        emitters.append((score, spec))

    if not emitters:
        return None
    emitters.sort(key=lambda x: (-x[0], x[1]["delay"]))
    return {"emitters": [e[1] for e in emitters[:6]]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--romfs", required=True, help="Path to RomFS Data/StreamingAssets/AssetAssistant")
    ap.add_argument("--out-dir", required=True, help="Path to untracked bdsp3d-assets directory")
    args = ap.parse_args()

    romfs = Path(args.romfs)
    out_dir = Path(args.out_dir)
    seq_path = out_dir / "sequences" / "waza_sequences.json"
    man_path = out_dir / "vfx" / "manifest.json"
    out_path = out_dir / "vfx" / "waza_prefabs.json"

    manifest = json.loads(man_path.read_text())
    sprites = manifest.get("sprites", {})
    valid_sprites = set(sprites.keys())
    sprite_grid = {k: (int(v.get("cols", 1)), int(v.get("rows", 1))) for k, v in sprites.items()}
    tex_to_sprite = {}
    for k, v in sprites.items():
        st = str(v.get("source_texture", "")).lower().strip()
        if st:
            tex_to_sprite[st] = k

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
    for pn in sorted(needed_prefabs):
        bp = prefab_dir / pn
        if not bp.is_file():
            missing += 1
            continue
        res = extract_prefab(bp, pn, valid_sprites, sprite_grid, tex_to_sprite)
        if res is None:
            empty += 1
            continue
        prefabs_out[pn] = res

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"version": 1, "prefabs": prefabs_out}, separators=(",", ":")))
    # Strict verification: 100% of sprite keys exist in manifest.json!
    bad = 0
    for pn, pdata in prefabs_out.items():
        for em in pdata["emitters"]:
            if em["sprite"] not in valid_sprites:
                bad += 1
    print(f"Extracted {len(prefabs_out)}/{len(needed_prefabs)} BDSP Shuriken prefabs -> {out_path} ({out_path.stat().st_size // 1024} KB), missing={missing}, empty={empty}, bad_sprites={bad}")
    assert bad == 0, f"Found {bad} invalid sprite keys!"


if __name__ == "__main__":
    main()
