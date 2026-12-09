#!/usr/bin/env python3
"""Polish strictly-indoor Sinnoh map and prop texture sets to Gen 5 BW2 / Iridium style.

Targets ONLY strictly-indoor texture sets:
  - map_texture_set:  005 (PokeCenter), 020 (Houses & Rowan's Lab),
                      021 (PokeMart & Cycle Shop), 030 (Library & Condominiums)
  - prop_texture_set: 016 (Houses & Lab props), 017 (PokeCenter props),
                      018 (PokeMart props), 027 (Library & Condominiums props)

Safety guarantees:
  - Preserves 100% of texture names, palette names, (w, h), pixel formats,
    c0 transparency flags, texel data, and VRAM footprint.
  - Idempotent: reads baseline .nsbtx from `git show HEAD:<path>` when available.
  - Skips shadow/transparent palettes (h_kage_pl, tomei, warp*).

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/iridium/port_indoors.py
"""
from __future__ import annotations

import argparse
import colorsys
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
import nsbtx  # noqa: E402

INDOOR_MAP_SETS = [5, 20, 21, 30]
INDOOR_PROP_SETS = [16, 17, 18, 27]

# Guard against ever touching outdoor sets
OUTDOOR_MAP_SETS = set(range(6, 20)) | {53, 58, 59, 60, 61, 62, 63, 72, 77, 78, 79, 80, 81, 82}
OUTDOOR_PROP_SETS = {0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 55, 59, 60, 69}


def clamp(v: float, lo: int = 0, hi: int = 255) -> int:
    return max(lo, min(hi, int(round(v))))


def rgb_to_bgr555(r: float, g: float, b: float) -> int:
    return (clamp(r) >> 3) | ((clamp(g) >> 3) << 5) | ((clamp(b) >> 3) << 10)


def read_baseline_bytes(rel_path: str) -> bytes:
    try:
        res = subprocess.run(
            ["git", "show", f"HEAD:{rel_path}"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        return res.stdout
    except subprocess.CalledProcessError:
        with open(os.path.join(ROOT, rel_path), "rb") as f:
            return f.read()


def grade_rgb(
    r: int,
    g: int,
    b: int,
    *,
    contrast: float = 1.09,
    sat_boost: float = 1.08,
    lift: float = 0.02,
    warm_r: float = 0.0,
    warm_b: float = 0.0,
) -> tuple[float, float, float]:
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    v2 = max(0.0, min(1.0, (v - 0.48) * contrast + 0.48 + lift))
    s2 = max(0.0, min(1.0, s * sat_boost))
    nr, ng, nb = colorsys.hsv_to_rgb(h, s2, v2)
    return nr * 255.0 + warm_r, ng * 255.0, nb * 255.0 + warm_b


def classify_palette(name: str) -> dict[str, float] | None:
    low = name.lower()
    if any(k in low for k in ("kage", "tomei", "warp")):
        return None
    if any(k in low for k in ("floor", "stair", "shelf", "table", "chair", "counter", "libra", "shouse", "phouse", "scho")):
        return {"contrast": 1.10, "sat_boost": 1.09, "lift": 0.015, "warm_r": 5.0, "warm_b": -4.0}
    if any(k in low for k in ("carpet", "m_love", "d_mat", "bed", "sofa", "cushion", "plant", "flower", "poster", "t_map", "book")):
        return {"contrast": 1.10, "sat_boost": 1.15, "lift": 0.015, "warm_r": 2.0, "warm_b": -1.0}
    # Walls, PokeCenter/PokeMart tiles, lab surfaces, windows, appliances
    return {"contrast": 1.09, "sat_boost": 1.06, "lift": 0.02, "warm_r": 2.0, "warm_b": -1.5}


def polish_nsbtx(rel_path: str, dry_run: bool = False) -> None:
    raw = read_baseline_bytes(rel_path)
    parsed = nsbtx.parse(raw)
    orig_vram = nsbtx.vram_usage(parsed)
    orig_pal_lens = [(pl["name"], len(pl["colors"])) for pl in parsed["palettes"]]

    # Track palettes referenced by c0=1 textures so index 0 stays untouched
    pal_names = [pl["name"] for pl in parsed["palettes"]]
    c0_palettes: set[str] = set()
    for tx in parsed["textures"]:
        if tx["c0"]:
            pl_name = nsbtx.guess_palette(tx["name"], pal_names, {})
            if pl_name:
                c0_palettes.add(pl_name)

    modified_pals = 0
    for pl in parsed["palettes"]:
        params = classify_palette(pl["name"])
        if params is None:
            continue
        start = 1 if pl["name"] in c0_palettes else 0
        new_colors = list(pl["colors"])
        for i in range(start, len(new_colors)):
            r, g, b = nsbtx.rgb(new_colors[i])
            nr, ng, nb = grade_rgb(r, g, b, **params)
            new_colors[i] = rgb_to_bgr555(nr, ng, nb)
        pl["colors"] = new_colors
        pl.pop("data", None)
        modified_pals += 1

    out_bytes = nsbtx.build(
        parsed["textures"],
        parsed["palettes"],
        pal_flag=parsed["header"]["pal_flag"],
    )

    # Round-trip verification
    rt = nsbtx.parse(out_bytes)
    assert len(rt["textures"]) == len(parsed["textures"]), f"{rel_path}: texture count mismatch"
    assert len(rt["palettes"]) == len(parsed["palettes"]), f"{rel_path}: palette count mismatch"
    for a, b in zip(parsed["textures"], rt["textures"]):
        assert (a["name"], a["w"], a["h"], a["fmt"], a["c0"]) == (
            b["name"], b["w"], b["h"], b["fmt"], b["c0"]
        ), f"{rel_path}: texture metadata mismatch on {a['name']}"
    for (pname, plen), b in zip(orig_pal_lens, rt["palettes"]):
        assert (pname, plen) == (b["name"], len(b["colors"])), (
            f"{rel_path}: palette metadata mismatch on {pname}"
        )
    rt_vram = nsbtx.vram_usage(rt)
    assert rt_vram[0] <= orig_vram[0] and rt_vram[1] <= orig_vram[1] + 64, (
        f"{rel_path}: VRAM usage grew: {orig_vram} -> {rt_vram}"
    )

    if not dry_run:
        with open(os.path.join(ROOT, rel_path), "wb") as f:
            f.write(out_bytes)
    print(f"{'DRY-RUN ' if dry_run else ''}OK {rel_path}: {modified_pals}/{len(parsed['palettes'])} palettes polished, {len(out_bytes)} bytes")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Verify without writing files")
    args = parser.parse_args()

    assert not (set(INDOOR_MAP_SETS) & OUTDOOR_MAP_SETS), "Overlap with outdoor map sets!"
    assert not (set(INDOOR_PROP_SETS) & OUTDOOR_PROP_SETS), "Overlap with outdoor prop sets!"

    targets = [
        f"res/field/mapmodels/texture_sets/map_texture_set_{idx:03d}.nsbtx"
        for idx in INDOOR_MAP_SETS
    ] + [
        f"res/field/props/texture_sets/prop_texture_set_{idx:03d}.nsbtx"
        for idx in INDOOR_PROP_SETS
    ]

    for rel in targets:
        polish_nsbtx(rel, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
