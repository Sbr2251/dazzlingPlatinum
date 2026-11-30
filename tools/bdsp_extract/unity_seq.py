#!/usr/bin/env python3
"""Clean-room BDSP Gen 1-4 move sequence extractor for Dazzling Platinum.

Parses BDSP Battle/btlv/waza/sequence/ew001..ew467 MonoBehaviour timelines from
a legally user-dumped BDSP RomFS and writes a compact, runtime-ready JSON bank
(`sequences/waza_sequences.json`) outside git.

Extracted timelines per move (in seconds at BDSP's 30 fps sequence rate):
  - duration    : clamped to [0.5, 4.5] seconds (long sequences uniformly scaled)
  - camShots    : CameraMoveRelativePoke keyframes normalized to meters in
                  attacker/defender local space (preserving move easing, fov, node)
  - camPans     : CameraMovePosition keyframes (relative or field-anchored pans)
  - camResets   : CameraReset / CameraResetFieldAll return-to-HOME cues (smooth vs cut)
  - shakes      : CameraShake impact/rumble intervals with normalized amplitude
  - bgTints     : EffSpBackColSet / EffSpBackColFlg arena & sky tint spans
  - radialBlurs : PostEffectRadialBlurSet / PostEffectRadialBlurFlg spans
  - shaderCols  : PokemonShaderCol attacker/defender elemental shader tint spans
  - gauges      : GaugeDispAll / GaugeDisp HUD visibility mode cues
  - particles   : ParticleCreate / ParticleMoveRelativePoke / ParticleScale cues
  - visCues     : PokemonVisible / PokemonVisibleOther Shot-1/Shot-2 isolation cues
  - pokeMoves   : PokemonMoveRelativePoke / PokemonMoveReset dash & recoil offsets
  - pokeMotions : PokemonAttackMotion / PokemonMotion / PokemonSetMotionSpeed cues
  - pokeShakes  : PokemonSpMoveShake per-battler impact tremor intervals

ZERO copyrighted assets are stored in this repository.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from typing import Any

import UnityPy

BDSP_SEQ_FPS = 30.0
MIN_DURATION_SEC = 0.50
MAX_DURATION_SEC = 4.50

# Safe camera & framing bounds (enforced both at extraction and in C runtime)
MIN_REL_Y = 0.45
MAX_REL_Y = 5.50
MAX_REL_XZ = 7.20
MAX_ARENA_R = 8.80
MIN_FOV_DEG = 22.0
MAX_FOV_DEG = 50.0
DEFAULT_FOV_DEG = 36.0

# Dazzling Platinum canonical singles battler world coords (for bounds verification)
SINGLES_PLAYER_POS = (-2.15, 0.0, 2.25)
SINGLES_ENEMY_POS = (2.35, 0.0, -2.15)

# Approximate locator node heights (meters above feet) in BDSP battle sequences
NODE_Y_OFFSETS = {
    0: 0.00,   # Origin / feet
    2: 0.95,   # Head / mouth
    3: 0.85,   # Face / crest
    4: 0.90,   # Eye
    5: 0.72,   # Center / chest
    6: 0.55,   # Waist / hip
    7: 0.50,   # Low center
    8: 0.95,   # Upper body
    15: 0.72,  # Root / body center
    16: 0.72,
    30: 0.72,
}


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _float_val(vals: dict[str, list[str]], key: str, idx: int = 0, default: float = 0.0) -> float:
    arr = vals.get(key)
    if not arr or idx >= len(arr):
        return default
    try:
        v = float(arr[idx])
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def _int_val(vals: dict[str, list[str]], key: str, idx: int = 0, default: int = 0) -> int:
    arr = vals.get(key)
    if not arr or idx >= len(arr):
        return default
    try:
        return int(float(arr[idx]))
    except (TypeError, ValueError):
        return default


def _group_is_canonical(grp: dict[str, Any]) -> bool:
    """Keep general (0) and singles/player-canonical groups; skip rule/side duplicates."""
    opts = {int(o.get("Option", -1)): int(o.get("Value", 0)) for o in grp.get("GroupOption", [])}
    # Option 0: BtlRule (0=all, 1=singles, 2=doubles-only, 4=non-singles)
    if opts.get(0, 0) in (2, 4):
        return False
    # Option 1: Side branch (0=all, 1=player, 2=enemy duplicate)
    if opts.get(1, 0) == 2:
        return False
    # Option 12: secondary height/form camera branch duplicate
    if opts.get(12, 0) == 103:
        return False
    # Option 28: indoor-only background override
    if opts.get(28, 0) == 221:
        return False
    return True


def _sanitize_rel_vec(eye: list[float], trg: list[float]) -> tuple[list[float], list[float]]:
    """Clamp Pokémon-relative camera eye/target offsets to safe arena clearance."""
    ex, ey, ez = float(eye[0]), float(eye[1]), float(eye[2])
    tx, ty, tz = float(trg[0]), float(trg[1]), float(trg[2])

    # Clamp extreme target vertical offsets (e.g. Fly / Sky Attack 20m up)
    tx = _clamp(tx, -4.5, 4.5)
    ty = _clamp(ty, 0.25, 3.8)
    tz = _clamp(tz, -4.5, 4.5)

    # Clamp horizontal eye distance so world eye stays cleanly inside the clearing
    r_xz = math.hypot(ex, ez)
    if r_xz > MAX_REL_XZ and r_xz > 1e-4:
        s = MAX_REL_XZ / r_xz
        ex *= s
        ez *= s
    elif r_xz < 1.35:
        # Prevent camera landing inside the Pokémon's body
        if r_xz < 1e-4:
            ex, ez = 0.85, 2.60
        else:
            s = 1.65 / r_xz
            ex *= s
            ez *= s

    ey = _clamp(ey, MIN_REL_Y, MAX_REL_Y)

    # Ensure non-degenerate eye -> target vector
    if math.sqrt((ex - tx) ** 2 + (ey - ty) ** 2 + (ez - tz) ** 2) < 0.75:
        ez += 1.5
        ey = max(ey, 1.15)

    return (
        [round(ex, 3), round(ey, 3), round(ez, 3)],
        [round(tx, 3), round(ty, 3), round(tz, 3)],
    )


def _resolve_cam_shots(
    cam_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Convert raw BDSP CameraMoveRelativePoke commands into normalized camShots keyframes."""
    shots: list[dict[str, Any]] = []
    last_fov = DEFAULT_FOV_DEG

    cam_cmds.sort(key=lambda x: (x[0], x[2]))

    for sf, ef, _ord, mname, vals in cam_cmds:
        if mname != "CameraMoveRelativePoke":
            continue
        if "pos" not in vals or len(vals["pos"]) < 3:
            continue
        st = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
        et = _clamp((ef / BDSP_SEQ_FPS) * time_scale, st, duration)

        poke = _int_val(vals, "poke", 0, 0)
        poke_ref = 1 if poke == 1 else 0
        node = _int_val(vals, "node", 0, 5)
        node_y = NODE_Y_OFFSETS.get(node, 0.72)
        move_flag = _int_val(vals, "move", 0, 0)

        px = _float_val(vals, "pos", 0, 100.0) / 100.0
        py = _float_val(vals, "pos", 1, 40.0) / 100.0 + node_y
        pz = _float_val(vals, "pos", 2, 320.0) / 100.0

        if "trg" in vals and len(vals["trg"]) >= 3:
            tx = _float_val(vals, "trg", 0, 0.0) / 100.0
            ty = _float_val(vals, "trg", 1, 0.0) / 100.0 + node_y
            tz = _float_val(vals, "trg", 2, 0.0) / 100.0
        else:
            tx, ty, tz = 0.0, node_y, 0.0

        raw_fov = _float_val(vals, "fov", 0, 0.0)
        fov = _clamp(raw_fov, MIN_FOV_DEG, MAX_FOV_DEG) if raw_fov > 1.0 else last_fov

        rel_eye, rel_trg = _sanitize_rel_vec([px, py, pz], [tx, ty, tz])
        last_fov = fov

        shots.append({
            "startT": round(st, 3),
            "endT": round(et, 3),
            "pokeRef": poke_ref,
            "relEye": rel_eye,
            "relTrg": rel_trg,
            "fov": round(fov, 1),
            "move": move_flag,
            "node": node,
        })

    if len(shots) > 16:
        shots = shots[:15] + [shots[-1]]
    return shots


def _resolve_cam_pans(
    cam_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Convert raw BDSP CameraMovePosition commands into normalized camPans keyframes."""
    pans: list[dict[str, Any]] = []
    cam_cmds.sort(key=lambda x: (x[0], x[2]))

    for sf, ef, _ord, mname, vals in cam_cmds:
        if mname != "CameraMovePosition":
            continue
        if "pos" not in vals or len(vals["pos"]) < 3:
            continue
        st = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
        et = _clamp((ef / BDSP_SEQ_FPS) * time_scale, st, duration)
        is_rel = 1 if _int_val(vals, "relative", 0, 0) != 0 else 0
        move_flag = _int_val(vals, "move", 0, 0)

        dx = _float_val(vals, "pos", 0, 0.0) / 100.0
        dy = _float_val(vals, "pos", 1, 0.0) / 100.0
        dz = _float_val(vals, "pos", 2, 0.0) / 100.0
        tx = _float_val(vals, "trg", 0, 0.0) / 100.0 if "trg" in vals else 0.0
        ty = _float_val(vals, "trg", 1, 0.0) / 100.0 if "trg" in vals else 0.0
        tz = _float_val(vals, "trg", 2, 0.0) / 100.0 if "trg" in vals else 0.0

        raw_fov = _float_val(vals, "fov", 0, 0.0)
        fov = round(_clamp(raw_fov, MIN_FOV_DEG, MAX_FOV_DEG), 1) if raw_fov > 1.0 else 0.0

        if is_rel:
            pos = [round(_clamp(dx, -6.0, 6.0), 3), round(_clamp(dy, -4.0, 4.0), 3), round(_clamp(dz, -6.0, 6.0), 3)]
            trg = [round(_clamp(tx, -6.0, 6.0), 3), round(_clamp(ty, -4.0, 4.0), 3), round(_clamp(tz, -6.0, 6.0), 3)]
        else:
            pos, trg = _sanitize_rel_vec([dx, dy + 0.75, dz], [tx, ty + 0.75, tz])

        pans.append({
            "t0": round(st, 3),
            "t1": round(et, 3),
            "pos": pos,
            "trg": trg,
            "rel": is_rel,
            "fov": fov,
            "move": move_flag,
        })

    return pans[:12]


def _resolve_cam_resets(
    cam_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Extract CameraReset / CameraResetFieldAll cues that return the camera to HOME."""
    cam_cmds.sort(key=lambda x: (x[0], x[2]))
    resets: list[dict[str, Any]] = []
    seen_cam_move = False

    for sf, ef, _ord, mname, vals in cam_cmds:
        st = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
        et = _clamp((ef / BDSP_SEQ_FPS) * time_scale, st, duration)
        if mname in ("CameraMoveRelativePoke", "CameraMovePosition"):
            seen_cam_move = True
        elif mname in ("CameraReset", "CameraResetFieldAll"):
            if not seen_cam_move or st <= 0.05:
                continue
            move_flag = _int_val(vals, "move", 0, 0)
            st_r = round(st, 3)
            et_r = round(et, 3)
            if resets and abs(resets[-1]["t"] - st_r) < 0.005:
                # Merge same-frame CameraReset + CameraResetFieldAll, keeping smooth move/t1 if present
                if move_flag > 0 and resets[-1]["move"] == 0:
                    resets[-1]["move"] = move_flag
                if et_r > resets[-1]["t1"]:
                    resets[-1]["t1"] = et_r
            else:
                resets.append({
                    "t": st_r,
                    "t1": et_r,
                    "move": move_flag,
                })

    return resets[:8]


def _resolve_vis_cues(
    vis_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Extract PokemonVisible (trg 0=atk, 1=def) and PokemonVisibleOther (trg=2) isolation cues."""
    vis_cmds.sort(key=lambda x: (x[0], x[2]))
    cues: list[dict[str, Any]] = []

    for sf, _ef, _ord, mname, vals in vis_cmds:
        t = round(_clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration), 3)
        vis = 1 if _int_val(vals, "visible", 0, 1) != 0 else 0
        if mname == "PokemonVisibleAll":
            trgs = (0, 1, 2)
        elif mname == "PokemonVisibleOther":
            trgs = (2,)
        else:
            raw_trg = _int_val(vals, "trg", 0, 0)
            trgs = (0 if raw_trg == 0 else (1 if raw_trg == 1 else 2),)

        for trg in trgs:
            replaced = False
            for k in range(len(cues) - 1, -1, -1):
                if abs(cues[k]["t"] - t) >= 0.005:
                    break
                if cues[k]["trg"] == trg:
                    cues[k]["vis"] = vis
                    replaced = True
                    break
            if not replaced:
                cues.append({"t": t, "trg": trg, "vis": vis})

    return cues[:16]


def _resolve_poke_moves(
    pmove_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Extract PokemonMoveRelativePoke dash/recoil offsets and PokemonMoveReset cues."""
    pmove_cmds.sort(key=lambda x: (x[0], x[2]))
    moves: list[dict[str, Any]] = []
    has_moved = {0: False, 1: False}

    for sf, ef, _ord, mname, vals in pmove_cmds:
        st = round(_clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration), 3)
        et = round(_clamp((ef / BDSP_SEQ_FPS) * time_scale, st, duration), 3)

        if mname == "PokemonMoveRelativePoke":
            trg = 1 if _int_val(vals, "moveTrg", 0, 0) == 1 else 0
            pos_trg = 1 if _int_val(vals, "posTrg", 0, trg) == 1 else 0
            ox = _clamp(_float_val(vals, "ofs", 0, 0.0) / 100.0, -3.5, 3.5)
            oy = _clamp(_float_val(vals, "ofs", 1, 0.0) / 100.0, -0.25, 3.5)
            oz = _clamp(_float_val(vals, "ofs", 2, 0.0) / 100.0, -3.5, 3.5)
            entry: dict[str, Any] = {
                "t0": st,
                "t1": et,
                "trg": trg,
                "ofs": [round(ox, 3), round(oy, 3), round(oz, 3)],
                "reset": 0,
            }
            if pos_trg != trg:
                entry["posTrg"] = pos_trg
            has_moved[trg] = True
            moves.append(entry)
        elif mname in ("PokemonMoveReset", "PokemonMoveResetAll"):
            trgs = (0, 1) if mname == "PokemonMoveResetAll" else ((1 if _int_val(vals, "trg", 0, 0) == 1 else 0),)
            for trg in trgs:
                if not has_moved[trg]:
                    continue
                if (moves and moves[-1]["reset"] == 1 and moves[-1]["trg"] == trg
                        and abs(moves[-1]["t0"] - st) < 0.005):
                    if et > moves[-1]["t1"]:
                        moves[-1]["t1"] = et
                    continue
                moves.append({
                    "t0": st,
                    "t1": et,
                    "trg": trg,
                    "ofs": [0.0, 0.0, 0.0],
                    "reset": 1,
                })

    return moves[:16]


def _resolve_poke_motions(
    pmot_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Extract PokemonAttackMotion, PokemonMotion, and PokemonSetMotionSpeed cues."""
    pmot_cmds.sort(key=lambda x: (x[0], x[2]))
    cues: list[dict[str, Any]] = []

    for sf, _ef, _ord, mname, vals in pmot_cmds:
        t = round(_clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration), 3)
        trg = 1 if _int_val(vals, "trg", 0, 0) == 1 else 0
        if mname in ("PokemonAttackMotion", "PokemonMotion"):
            motion = _int_val(vals, "motion", 0, 0)
            cues.append({
                "t": t,
                "trg": trg,
                "motion": motion,
            })
        elif mname == "PokemonSetMotionSpeed":
            # In BDSP, flg==1 restores default 1.0x speed even when speed field is 0.0
            flg = _int_val(vals, "flg", 0, 0)
            raw_speed = _float_val(vals, "speed", 0, 1.0)
            speed = 1.0 if flg != 0 else _clamp(raw_speed, 0.0, 2.5)
            cues.append({
                "t": t,
                "trg": trg,
                "speed": round(speed, 3),
            })

    return cues[:16]


def _resolve_poke_shakes(
    pshake_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Extract PokemonSpMoveShake per-battler impact tremor spans."""
    pshake_cmds.sort(key=lambda x: (x[0], x[2]))
    out: list[dict[str, Any]] = []

    for sf, ef, _ord, _mname, vals in pshake_cmds:
        st = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
        et = _clamp((max(ef, sf + 3) / BDSP_SEQ_FPS) * time_scale, min(duration, st + 0.05), duration)
        trg = 1 if _int_val(vals, "trg", 0, 1) == 1 else 0
        axis = int(_clamp(_int_val(vals, "axis", 0, 0), 0, 3))
        srate = _clamp(abs(_float_val(vals, "srate", 0, 0.0)), 0.0, 50.0)
        erate = _clamp(abs(_float_val(vals, "erate", 0, 0.0)), 0.0, 50.0)
        if max(srate, erate) <= 0.01:
            continue
        out.append({
            "t0": round(st, 3),
            "t1": round(et, 3),
            "trg": trg,
            "axis": axis,
            "srate": round(srate, 3),
            "erate": round(erate, 3),
        })

    return out[:12]


def _resolve_shakes(
    shake_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Extract normalized CameraShake intervals."""
    out: list[dict[str, Any]] = []
    shake_cmds.sort(key=lambda x: (x[0], x[2]))
    for sf, ef, _ord, _mname, vals in shake_cmds:
        st = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
        et = _clamp((max(ef, sf + 3) / BDSP_SEQ_FPS) * time_scale, st + 0.05, duration)
        srate = abs(_float_val(vals, "srate", 0, 0.0))
        erate = abs(_float_val(vals, "erate", 0, 0.0))
        raw = max(srate, erate)
        if raw <= 0.01:
            continue
        amp = _clamp(raw * 0.012, 0.02, 0.32)
        out.append({
            "startT": round(st, 3),
            "endT": round(et, 3),
            "amp": round(amp, 3),
        })
    return out[:12]


def _resolve_bg_tints(
    bg_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Resolve stateful EffSpBackColFlg / EffSpBackColSet commands into active color spans."""
    bg_cmds.sort(key=lambda x: (x[0], x[2]))
    spans: list[dict[str, Any]] = []
    enabled = False
    cur_start = 0.0
    cur_col = [0.0, 0.0, 0.0]
    cur_alpha = 0.0

    def flush(end_t: float) -> None:
        nonlocal cur_alpha
        if cur_alpha > 0.02 and end_t > cur_start + 0.02:
            spans.append({
                "startT": round(cur_start, 3),
                "endT": round(end_t, 3),
                "r": round(_clamp(cur_col[0], 0.0, 1.0), 3),
                "g": round(_clamp(cur_col[1], 0.0, 1.0), 3),
                "b": round(_clamp(cur_col[2], 0.0, 1.0), 3),
                "alpha": round(_clamp(cur_alpha, 0.0, 0.85), 3),
            })

    for sf, ef, _ord, mname, vals in bg_cmds:
        st = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
        et = _clamp((ef / BDSP_SEQ_FPS) * time_scale, st, duration)
        if mname == "EffSpBackColFlg":
            vis = _int_val(vals, "visible", 0, 0)
            if vis == 0:
                if enabled and cur_alpha > 0.02:
                    flush(st)
                enabled = False
                cur_alpha = 0.0
            else:
                enabled = True
                a = _float_val(vals, "alpha", 0, 0.0)
                if a > 0.02:
                    flush(st)
                    cur_start = st
                    cur_col = [
                        _float_val(vals, "col", 0, 0.0),
                        _float_val(vals, "col", 1, 0.0),
                        _float_val(vals, "col", 2, 0.0),
                    ]
                    cur_alpha = a
        elif mname == "EffSpBackColSet":
            enabled = True
            a = _float_val(vals, "alpha", 0, 0.0)
            col = [
                _float_val(vals, "col", 0, cur_col[0]),
                _float_val(vals, "col", 1, cur_col[1]),
                _float_val(vals, "col", 2, cur_col[2]),
            ]
            if a <= 0.02:
                # Fade-out finishes at et
                if cur_alpha > 0.02:
                    flush(max(st, et))
                cur_alpha = 0.0
            else:
                if cur_alpha > 0.02:
                    flush(st)
                cur_start = st
                cur_col = col
                cur_alpha = a

    if enabled and cur_alpha > 0.02:
        flush(duration)

    return spans[:10]


def _resolve_radial_blurs(
    blur_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Resolve stateful PostEffectRadialBlurFlg / PostEffectRadialBlurSet into spans."""
    blur_cmds.sort(key=lambda x: (x[0], x[2]))
    spans: list[dict[str, Any]] = []
    cur_start = 0.0
    cur_str = 0.0

    def flush(end_t: float) -> None:
        if cur_str > 0.015 and end_t > cur_start + 0.02:
            spans.append({
                "startT": round(cur_start, 3),
                "endT": round(end_t, 3),
                "strength": round(_clamp(cur_str, 0.0, 1.0), 3),
            })

    for sf, ef, _ord, mname, vals in blur_cmds:
        st = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
        et = _clamp((ef / BDSP_SEQ_FPS) * time_scale, st, duration)
        if mname == "PostEffectRadialBlurFlg":
            en = _int_val(vals, "isEnable", 0, _int_val(vals, "enable", 0, 0))
            if en == 0:
                if cur_str > 0.015:
                    flush(st)
                cur_str = 0.0
        elif mname == "PostEffectRadialBlurSet":
            if "Intensity" in vals:
                inten = _float_val(vals, "Intensity", 0, 0.0)
                scale = _float_val(vals, "Scale", 0, 1.0)
                strength = _clamp(inten * max(scale, 0.25) * 2.2, 0.0, 1.0)
            else:
                inten = _float_val(vals, "intensity", 0, 0.0)
                # Lowercase intensity in BDSP is typically 0.03..0.15; boost to visible 0..1 range
                strength = _clamp(inten * 6.5, 0.0, 1.0)
            if strength <= 0.015:
                if cur_str > 0.015:
                    flush(max(st, et))
                cur_str = 0.0
            else:
                if cur_str > 0.015:
                    flush(st)
                cur_start = st
                cur_str = strength

    if cur_str > 0.015:
        flush(duration)

    return spans[:8]


def _resolve_shader_cols(
    shader_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Resolve PokemonShaderCol ramps & holds per target (0=attacker, 1=defender)."""
    shader_cmds.sort(key=lambda x: (x[0], x[2]))
    by_trg: dict[int, list[tuple[int, int, dict[str, list[str]]]]] = {0: [], 1: []}
    for sf, ef, _ord, _mname, vals in shader_cmds:
        trg = 1 if _int_val(vals, "trg", 0, 1) == 1 else 0
        by_trg[trg].append((sf, ef, vals))

    spans: list[dict[str, Any]] = []
    for trg, cmds in by_trg.items():
        cur_start = 0.0
        cur_col = [1.0, 1.0, 1.0]
        cur_alpha = 0.0

        def flush(end_t: float) -> None:
            if cur_alpha > 0.03 and end_t > cur_start + 0.02:
                spans.append({
                    "startT": round(cur_start, 3),
                    "endT": round(end_t, 3),
                    "target": trg,
                    "r": round(_clamp(cur_col[0], 0.0, 1.5), 3),
                    "g": round(_clamp(cur_col[1], 0.0, 1.5), 3),
                    "b": round(_clamp(cur_col[2], 0.0, 1.5), 3),
                    "alpha": round(_clamp(cur_alpha, 0.0, 1.0), 3),
                })

        for sf, ef, vals in cmds:
            st = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
            et = _clamp((ef / BDSP_SEQ_FPS) * time_scale, st, duration)
            s_pow = _float_val(vals, "start_pow", 0, 0.0)
            e_pow = _float_val(vals, "end_pow", 0, 0.0)
            s_col = [_float_val(vals, "start_col", i, 1.0) for i in range(3)]
            e_col = [_float_val(vals, "end_col", i, 1.0) for i in range(3)]

            # BDSP sometimes resets shader color via a 0-frame identity white [1,1,1] pow=1.0 command
            is_identity_reset = (
                sf == ef
                and e_col[0] >= 0.98 and e_col[1] >= 0.98 and e_col[2] >= 0.98
                and e_pow >= 0.95
            )
            if is_identity_reset:
                if cur_alpha > 0.03:
                    flush(st)
                cur_alpha = 0.0
            elif e_pow <= 0.03 and s_pow > 0.03:
                # Ramp down to 0
                if cur_alpha > 0.03:
                    flush(max(st, et))
                elif et > st + 0.02:
                    spans.append({
                        "startT": round(st, 3),
                        "endT": round(et, 3),
                        "target": trg,
                        "r": round(_clamp(s_col[0], 0.0, 1.5), 3),
                        "g": round(_clamp(s_col[1], 0.0, 1.5), 3),
                        "b": round(_clamp(s_col[2], 0.0, 1.5), 3),
                        "alpha": round(_clamp(s_pow, 0.0, 1.0), 3),
                    })
                cur_alpha = 0.0
            elif e_pow > 0.03:
                if cur_alpha > 0.03:
                    flush(st)
                cur_start = st
                cur_col = e_col
                cur_alpha = e_pow

        if cur_alpha > 0.03:
            flush(duration)

    spans.sort(key=lambda s: (s["startT"], s["target"]))
    return spans[:10]


def _resolve_gauges(
    gauge_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Extract GaugeDispAll / GaugeDisp HUD visibility cues (0=hideAll, 1=showDefOnly, 2=showAll)."""
    gauge_cmds.sort(key=lambda x: (x[0], x[2]))
    events: list[dict[str, Any]] = []
    for sf, _ef, _ord, mname, vals in gauge_cmds:
        t = round(_clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration), 3)
        vis = _int_val(vals, "visible", 0, 1)
        if mname == "GaugeDispAll":
            mode = 2 if vis != 0 else 0
        else:
            # GaugeDisp
            if vis != 0:
                mode = 1
            else:
                mode = 0
        if events and abs(events[-1]["t"] - t) < 0.005:
            events[-1]["mode"] = mode
        elif not events or events[-1]["mode"] != mode:
            events.append({"t": t, "mode": mode})
    return events[:8]


def _infer_particle_trg(prefab: str) -> int:
    """Infer default target anchor when a group has no ParticleMoveRelativePoke."""
    p = prefab.lower()
    if any(tok in p for tok in ("at_", "muzzle", "start", "charge")):
        return 0
    if any(tok in p for tok in ("df_", "hit")):
        return 1
    if any(tok in p for tok in ("field", "crack", "ground")):
        return 2
    return 0


def _resolve_particles(
    particle_groups: list[dict[str, Any]],
    time_scale: float,
    duration: float,
) -> list[dict[str, Any]]:
    """Convert per-group ParticleCreate / ParticleMoveRelativePoke / ParticleScale commands.

    Matches Wave 9 Contract #1:
      - t0: StartFrame / 30.0 (scaled if sequence exceeded MAX_DURATION_SEC)
      - t1: max(EndFrame, StartFrame + 6) / 30.0 (scaled & clamped to duration)
      - prefab: lowercase stem of ParticleCreate.file
      - trg: 0=attacker, 1=defender, 2=field/origin
      - node: BDSP locator int from ParticleMoveRelativePoke.node (default 5)
      - p0, p1: earliest & latest ParticleMoveRelativePoke.pos in meters (cm/100, clamped [-12, 12])
      - sc: ParticleScale.scale[0] clamped [0.2, 4.0] (default 1.0)
    Sorted by t0, capped at 16 entries per move.
    """
    entries: list[tuple[float, int, dict[str, Any]]] = []

    for grp_info in particle_groups:
        creates = grp_info["creates"]
        moves_rel = grp_info["moves_rel"]
        scales = grp_info["scales"]
        moves_rel.sort(key=lambda x: (x[0], x[2]))
        scales.sort(key=lambda x: (x[0], x[2]))

        for sf, ef, ord_idx, vals in creates:
            raw_file = vals.get("file", [""])[0] if vals.get("file") else ""
            stem = os.path.splitext(os.path.basename(raw_file.replace("\\", "/")))[0].strip().lower()
            if not stem:
                continue

            t0 = _clamp((sf / BDSP_SEQ_FPS) * time_scale, 0.0, duration)
            raw_ef = max(ef, sf + 6)
            t1 = _clamp((raw_ef / BDSP_SEQ_FPS) * time_scale, min(duration, t0 + 0.05), duration)
            if t1 < t0:
                t1 = t0

            if moves_rel:
                first_mv = moves_rel[0][3]
                last_mv = moves_rel[-1][3]
                raw_trg = _int_val(first_mv, "trg", 0, _infer_particle_trg(stem))
                trg = 0 if raw_trg <= 0 else (1 if raw_trg == 1 else 2)
                node = _int_val(first_mv, "node", 0, 5)
                if "pos" in first_mv and len(first_mv["pos"]) >= 3:
                    p0 = [
                        round(_clamp(_float_val(first_mv, "pos", i, 0.0) / 100.0, -12.0, 12.0), 3)
                        for i in range(3)
                    ]
                else:
                    p0 = [0.0, 0.0, 0.0]
                if "pos" in last_mv and len(last_mv["pos"]) >= 3:
                    p1 = [
                        round(_clamp(_float_val(last_mv, "pos", i, 0.0) / 100.0, -12.0, 12.0), 3)
                        for i in range(3)
                    ]
                else:
                    p1 = list(p0)
            else:
                trg = _infer_particle_trg(stem)
                node = 5
                p0 = [0.0, 0.0, 0.0]
                p1 = [0.0, 0.0, 0.0]

            # Use peak positive scale[0] in the group so fade-in ramps from 0.0/0.01 don't squash beams
            sc_val = 1.0
            if scales:
                pos_scales = [
                    _float_val(sv, "scale", 0, 0.0)
                    for _sf, _ef, _ord, sv in scales
                    if "scale" in sv and len(sv["scale"]) >= 1
                ]
                pos_scales = [s for s in pos_scales if s > 0.001]
                if pos_scales:
                    sc_val = max(pos_scales)
            sc = round(_clamp(sc_val, 0.2, 4.0), 3)

            entries.append((
                t0,
                ord_idx,
                {
                    "t0": round(t0, 3),
                    "t1": round(t1, 3),
                    "prefab": stem,
                    "trg": trg,
                    "node": node,
                    "p0": p0,
                    "p1": p1,
                    "sc": sc,
                },
            ))

    entries.sort(key=lambda x: (x[0], x[1]))
    return [e[2] for e in entries[:16]]


def extract_single_sequence(bundle_path: str, move_id: int) -> dict[str, Any]:
    """Extract normalized timelines from one BDSP ewNNN sequence bundle."""
    env = UnityPy.load(bundle_path)
    max_frame = 0
    cam_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    shake_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    bg_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    blur_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    shader_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    gauge_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    vis_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    pmove_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    pmot_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    pshake_cmds: list[tuple[int, int, int, str, dict[str, list[str]]]] = []
    particle_groups: list[dict[str, Any]] = []

    order_idx = 0
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        tt = obj.read_typetree()
        for grp in tt.get("_groupData", []):
            if not _group_is_canonical(grp):
                continue
            grp_creates: list[tuple[int, int, int, dict[str, list[str]]]] = []
            grp_moves_rel: list[tuple[int, int, int, dict[str, list[str]]]] = []
            grp_scales: list[tuple[int, int, int, dict[str, list[str]]]] = []
            for cmd in grp.get("Commands", []):
                if not cmd.get("IsActive", 1):
                    continue
                sf = int(cmd.get("StartFrame", 0))
                ef = int(cmd.get("EndFrame", sf))
                if ef > max_frame:
                    max_frame = ef
                if sf > max_frame:
                    max_frame = sf
                macro = cmd.get("Macro", {})
                mname = macro.get("Name", "")
                vals = {v["Name"]: v["Values"] for v in macro.get("Values", [])}
                item = (sf, ef, order_idx, mname, vals)
                order_idx += 1

                if mname in ("CameraMoveRelativePoke", "CameraMovePosition", "CameraReset", "CameraResetFieldAll"):
                    cam_cmds.append(item)
                elif mname == "CameraShake":
                    shake_cmds.append(item)
                elif mname in ("EffSpBackColFlg", "EffSpBackColSet"):
                    bg_cmds.append(item)
                elif mname in ("PostEffectRadialBlurFlg", "PostEffectRadialBlurSet"):
                    blur_cmds.append(item)
                elif mname == "PokemonShaderCol":
                    shader_cmds.append(item)
                elif mname in ("GaugeDispAll", "GaugeDisp"):
                    gauge_cmds.append(item)
                elif mname in ("PokemonVisible", "PokemonVisibleOther", "PokemonVisibleAll"):
                    vis_cmds.append(item)
                elif mname in ("PokemonMoveRelativePoke", "PokemonMoveReset", "PokemonMoveResetAll"):
                    pmove_cmds.append(item)
                elif mname in ("PokemonAttackMotion", "PokemonMotion", "PokemonSetMotionSpeed"):
                    pmot_cmds.append(item)
                elif mname == "PokemonSpMoveShake":
                    pshake_cmds.append(item)
                elif mname == "ParticleCreate":
                    grp_creates.append((sf, ef, order_idx - 1, vals))
                elif mname == "ParticleMoveRelativePoke":
                    grp_moves_rel.append((sf, ef, order_idx - 1, vals))
                elif mname == "ParticleScale":
                    grp_scales.append((sf, ef, order_idx - 1, vals))

            if grp_creates:
                particle_groups.append({
                    "creates": grp_creates,
                    "moves_rel": grp_moves_rel,
                    "scales": grp_scales,
                })

    raw_dur = max_frame / BDSP_SEQ_FPS if max_frame > 0 else 1.5
    duration = _clamp(raw_dur, MIN_DURATION_SEC, MAX_DURATION_SEC)
    time_scale = (duration / raw_dur) if raw_dur > MAX_DURATION_SEC and raw_dur > 1e-4 else 1.0

    return {
        "duration": round(duration, 3),
        "camShots": _resolve_cam_shots(cam_cmds, time_scale, duration),
        "camPans": _resolve_cam_pans(cam_cmds, time_scale, duration),
        "camResets": _resolve_cam_resets(cam_cmds, time_scale, duration),
        "shakes": _resolve_shakes(shake_cmds, time_scale, duration),
        "bgTints": _resolve_bg_tints(bg_cmds, time_scale, duration),
        "radialBlurs": _resolve_radial_blurs(blur_cmds, time_scale, duration),
        "shaderCols": _resolve_shader_cols(shader_cmds, time_scale, duration),
        "gauges": _resolve_gauges(gauge_cmds, time_scale, duration),
        "particles": _resolve_particles(particle_groups, time_scale, duration),
        "visCues": _resolve_vis_cues(vis_cmds, time_scale, duration),
        "pokeMoves": _resolve_poke_moves(pmove_cmds, time_scale, duration),
        "pokeMotions": _resolve_poke_motions(pmot_cmds, time_scale, duration),
        "pokeShakes": _resolve_poke_shakes(pshake_cmds, time_scale, duration),
    }


def _eval_world_eye(shot: dict[str, Any], atk_pos: tuple[float, float, float], def_pos: tuple[float, float, float]) -> tuple[float, float, float]:
    """Project a Pokémon-relative camShot into arena world coordinates (matching C runtime)."""
    dx = def_pos[0] - atk_pos[0]
    dz = def_pos[2] - atk_pos[2]
    dlen = math.hypot(dx, dz)
    if dlen > 1e-4:
        fwd_x, fwd_z = dx / dlen, dz / dlen
    else:
        fwd_x, fwd_z = 0.7071, -0.7071
    # RH Y-up: atkRight = cross(atkFwd, up) = (-fwdZ, 0, fwdX)
    right_x, right_z = -fwd_z, fwd_x

    pref = int(shot["pokeRef"])
    rx, ry, rz = shot["relEye"]
    if pref == 0:
        ax, ay, az = atk_pos
        fx, fz = fwd_x, fwd_z
    elif pref == 1:
        ax, ay, az = def_pos
        # Defender faces attacker; keep +atkRight for 180-degree cinematic continuity
        fx, fz = -fwd_x, -fwd_z
    else:
        return (rx, ry, rz)

    ex = ax + rx * right_x + rz * fx
    ey = ay + ry
    ez = az + rx * right_z + rz * fz

    r_xz = math.hypot(ex, ez)
    if r_xz > MAX_ARENA_R:
        s = MAX_ARENA_R / r_xz
        ex *= s
        ez *= s
    ey = max(ey, MIN_REL_Y)
    return (ex, ey, ez)


def verify_sequences(moves: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Verify arena clearance, bounds, and stats across all extracted moves."""
    errors: list[str] = []
    max_raw_r = 0.0
    clamped_shots = 0
    total_shots = 0
    counts = {
        "total_moves": len(moves),
        "with_camShots": 0,
        "with_camPans": 0,
        "with_camResets": 0,
        "with_shakes": 0,
        "with_bgTints": 0,
        "with_radialBlurs": 0,
        "with_shaderCols": 0,
        "with_gauges": 0,
        "with_particles": 0,
        "with_visCues": 0,
        "with_pokeMoves": 0,
        "with_pokeMotions": 0,
        "with_pokeShakes": 0,
    }
    total_particles = 0

    for mid_str, seq in moves.items():
        dur = float(seq["duration"])
        if dur < MIN_DURATION_SEC - 1e-4 or dur > MAX_DURATION_SEC + 1e-4:
            errors.append(f"move {mid_str}: duration {dur} out of [{MIN_DURATION_SEC}, {MAX_DURATION_SEC}]")
        if seq["camShots"]:
            counts["with_camShots"] += 1
        if seq.get("camPans"):
            counts["with_camPans"] += 1
        if seq.get("camResets"):
            counts["with_camResets"] += 1
        if seq["shakes"]:
            counts["with_shakes"] += 1
        if seq["bgTints"]:
            counts["with_bgTints"] += 1
        if seq["radialBlurs"]:
            counts["with_radialBlurs"] += 1
        if seq["shaderCols"]:
            counts["with_shaderCols"] += 1
        if seq["gauges"]:
            counts["with_gauges"] += 1
        if seq.get("particles"):
            counts["with_particles"] += 1
        if seq.get("visCues"):
            counts["with_visCues"] += 1
        if seq.get("pokeMoves"):
            counts["with_pokeMoves"] += 1
        if seq.get("pokeMotions"):
            counts["with_pokeMotions"] += 1
        if seq.get("pokeShakes"):
            counts["with_pokeShakes"] += 1

        for sh in seq["camShots"]:
            total_shots += 1
            if sh["pokeRef"] == -1 and sh["fov"] == 0.0:
                continue
            fov = float(sh["fov"])
            if fov < MIN_FOV_DEG - 0.1 or fov > MAX_FOV_DEG + 0.1:
                errors.append(f"move {mid_str}: fov {fov} out of range")
            # Check singles both player-attacking and enemy-attacking
            for atk_p, def_p in ((SINGLES_PLAYER_POS, SINGLES_ENEMY_POS), (SINGLES_ENEMY_POS, SINGLES_PLAYER_POS)):
                ex, ey, ez = _eval_world_eye(sh, atk_p, def_p)
                r = math.hypot(ex, ez)
                if r > MAX_ARENA_R + 1e-3:
                    errors.append(f"move {mid_str}: world r={r:.3f} > {MAX_ARENA_R}")
                if ey < MIN_REL_Y - 1e-3:
                    errors.append(f"move {mid_str}: world y={ey:.3f} < {MIN_REL_Y}")
                # Track raw unclamped radius too
                rx, ry, rz = sh["relEye"]
                dx, dz = def_p[0] - atk_p[0], def_p[2] - atk_p[2]
                dl = math.hypot(dx, dz)
                fx, fz = dx / dl, dz / dl
                rgx, rgz = -fz, fx
                ax, az = (atk_p[0], atk_p[2]) if sh["pokeRef"] == 0 else (def_p[0], def_p[2])
                if sh["pokeRef"] == 1:
                    fx, fz = -fx, -fz
                raw_r = math.hypot(ax + rx * rgx + rz * fx, az + rx * rgz + rz * fz)
                max_raw_r = max(max_raw_r, raw_r)
                if raw_r > MAX_ARENA_R:
                    clamped_shots += 1

        for pt in seq.get("particles", []):
            total_particles += 1
            if pt["t0"] < -1e-4 or pt["t1"] > dur + 1e-3 or pt["t1"] < pt["t0"] - 1e-4:
                errors.append(f"move {mid_str}: particle {pt['prefab']} invalid timing [{pt['t0']}, {pt['t1']}] vs dur={dur}")
            if pt["trg"] not in (0, 1, 2):
                errors.append(f"move {mid_str}: particle {pt['prefab']} invalid trg={pt['trg']}")
            if pt["sc"] < 0.2 - 1e-4 or pt["sc"] > 4.0 + 1e-4:
                errors.append(f"move {mid_str}: particle {pt['prefab']} invalid sc={pt['sc']}")
            for vec_name in ("p0", "p1"):
                vec = pt[vec_name]
                if len(vec) != 3 or any(abs(v) > 12.0 + 1e-3 for v in vec):
                    errors.append(f"move {mid_str}: particle {pt['prefab']} invalid {vec_name}={vec}")

        for pan in seq.get("camPans", []):
            if pan["t0"] < -1e-4 or pan["t1"] > dur + 1e-3 or pan["t1"] < pan["t0"] - 1e-4:
                errors.append(f"move {mid_str}: camPan invalid timing [{pan['t0']}, {pan['t1']}]")
            if pan["rel"] not in (0, 1):
                errors.append(f"move {mid_str}: camPan invalid rel={pan['rel']}")

        for rst in seq.get("camResets", []):
            if rst["t"] < -1e-4 or rst["t"] > dur + 1e-3:
                errors.append(f"move {mid_str}: camReset invalid t={rst['t']}")

        for vc in seq.get("visCues", []):
            if vc["t"] < -1e-4 or vc["t"] > dur + 1e-3 or vc["trg"] not in (0, 1, 2) or vc["vis"] not in (0, 1):
                errors.append(f"move {mid_str}: visCue invalid {vc}")

        for pm in seq.get("pokeMoves", []):
            if pm["t0"] < -1e-4 or pm["t1"] > dur + 1e-3 or pm["t1"] < pm["t0"] - 1e-4:
                errors.append(f"move {mid_str}: pokeMove invalid timing {pm}")
            if pm["trg"] not in (0, 1) or len(pm["ofs"]) != 3:
                errors.append(f"move {mid_str}: pokeMove invalid {pm}")

        for mot in seq.get("pokeMotions", []):
            if mot["t"] < -1e-4 or mot["t"] > dur + 1e-3 or mot["trg"] not in (0, 1):
                errors.append(f"move {mid_str}: pokeMotion invalid {mot}")
            if "speed" in mot and (mot["speed"] < -1e-4 or mot["speed"] > 2.5 + 1e-3):
                errors.append(f"move {mid_str}: pokeMotion invalid speed {mot}")

        for ps in seq.get("pokeShakes", []):
            if ps["t0"] < -1e-4 or ps["t1"] > dur + 1e-3 or ps["t1"] < ps["t0"] - 1e-4:
                errors.append(f"move {mid_str}: pokeShake invalid timing {ps}")
            if ps["trg"] not in (0, 1) or ps["axis"] not in (0, 1, 2, 3):
                errors.append(f"move {mid_str}: pokeShake invalid {ps}")

    return {
        "ok": len(errors) == 0,
        "counts": counts,
        "total_cam_shots": total_shots,
        "total_particles": total_particles,
        "max_raw_world_r": round(max_raw_r, 3),
        "runtime_clamped_shots": clamped_shots,
        "errors": errors[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract BDSP ew001..ew467 battle move sequences to JSON.")
    parser.add_argument(
        "--seq-dir",
        default=os.path.expanduser("~/dz-team/bdsp3d-scratch/romfs/Data/StreamingAssets/AssetAssistant/Battle/btlv/waza/sequence"),
        help="Path to BDSP RomFS Battle/btlv/waza/sequence directory",
    )
    parser.add_argument(
        "--out",
        default=os.path.expanduser("~/dz-team/bdsp3d-assets/sequences/waza_sequences.json"),
        help="Output JSON path (must be outside git)",
    )
    parser.add_argument(
        "--max-move",
        type=int,
        default=467,
        help="Highest Gen 1-4 move ID to extract (default: 467)",
    )
    parser.add_argument(
        "--inspect-ids",
        default="53,85,58,56,89,370,33,94",
        help="Comma-separated move IDs to print detailed diagnostics for",
    )
    args = parser.parse_args()

    seq_dir = os.path.abspath(os.path.expanduser(args.seq_dir))
    if not os.path.isdir(seq_dir):
        print(f"[unity_seq] ERROR: sequence dir not found: {seq_dir}", file=sys.stderr)
        return 1

    moves: dict[str, dict[str, Any]] = {}
    missing: list[int] = []

    for move_id in range(1, args.max_move + 1):
        bundle_path = os.path.join(seq_dir, f"ew{move_id:03d}")
        if not os.path.isfile(bundle_path):
            missing.append(move_id)
            continue
        moves[str(move_id)] = extract_single_sequence(bundle_path, move_id)

    report = verify_sequences(moves)

    payload = {
        "version": 1,
        "fps": BDSP_SEQ_FPS,
        "maxMoveId": args.max_move,
        "moveCount": len(moves),
        "moves": moves,
    }

    out_path = os.path.abspath(os.path.expanduser(args.out))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))
        f.write("\n")

    size_kb = os.path.getsize(out_path) / 1024.0
    print(f"[unity_seq] Extracted {len(moves)}/{args.max_move} moves -> {out_path} ({size_kb:.1f} KiB)")
    print(f"[unity_seq] Stats: {json.dumps(report['counts'])}")
    print(f"[unity_seq] Camera shots: {report['total_cam_shots']}, particles: {report['total_particles']}, max_raw_r={report['max_raw_world_r']}m, runtime_clamped={report['runtime_clamped_shots']}")
    if missing:
        print(f"[unity_seq] Missing ({len(missing)}): {missing[:20]}")

    inspect_ids = [s.strip() for s in args.inspect_ids.split(",") if s.strip()]
    for mid in inspect_ids:
        if mid in moves:
            seq = moves[mid]
            print(f"\n--- ew{int(mid):03d} (dur={seq['duration']}s) ---")
            print(f"  camShots   ({len(seq['camShots'])}): {seq['camShots']}")
            print(f"  camPans    ({len(seq['camPans'])}): {seq['camPans']}")
            print(f"  camResets  ({len(seq['camResets'])}): {seq['camResets']}")
            print(f"  shakes     ({len(seq['shakes'])}): {seq['shakes']}")
            print(f"  bgTints    ({len(seq['bgTints'])}): {seq['bgTints']}")
            print(f"  blurs      ({len(seq['radialBlurs'])}): {seq['radialBlurs']}")
            print(f"  shader     ({len(seq['shaderCols'])}): {seq['shaderCols']}")
            print(f"  gauges     ({len(seq['gauges'])}): {seq['gauges']}")
            print(f"  particles  ({len(seq['particles'])}): {seq['particles']}")
            print(f"  visCues    ({len(seq['visCues'])}): {seq['visCues']}")
            print(f"  pokeMoves  ({len(seq['pokeMoves'])}): {seq['pokeMoves']}")
            print(f"  pokeMotions({len(seq['pokeMotions'])}): {seq['pokeMotions']}")
            print(f"  pokeShakes ({len(seq['pokeShakes'])}): {seq['pokeShakes']}")

    if not report["ok"]:
        print("[unity_seq] VERIFICATION FAILED:", file=sys.stderr)
        for err in report["errors"]:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("\n[unity_seq] ALL BOUNDS & CLEARANCE CHECKS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
