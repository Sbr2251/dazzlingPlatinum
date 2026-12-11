#!/usr/bin/env python3
"""Update map_texture_set_006.nsbtx and map_texture_set_015.nsbtx with Gen 5
textures (staying <= 64,512 B VRAM each, preserving all existing stock/custom
entries) and export 4x HD PNGs to tools/texpack/demo/TexturePack/by_name/.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/mapcraft/textures.py
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools" / "lake_verity"))
sys.path.insert(0, str(ROOT / "tools" / "iridium"))
sys.path.insert(0, str(ROOT / "tools" / "route_202"))

import nsbtx  # noqa: E402
import port_props as pp  # noqa: E402
import port_textures as pt  # noqa: E402
from r202_textures import (  # noqa: E402
    GX_TEXFMT_PLTT16,
    VRAM_CEILING,
    hex_rgb,
)

KIT_TEX = HERE / "gen5_kit" / "textures"
TEXSET_006 = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"
TEXSET_015 = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"
BY_NAME_DIR = ROOT / "tools/texpack/demo/TexturePack/by_name"


def make_bridge_stone_trim() -> Image.Image:
    """32x32 East-Iridia-style sculpted stone balustrade & coping texture."""
    im = Image.new("RGBA", (32, 32))
    px = im.load()
    for y in range(32):
        for x in range(32):
            bx = x % 16
            by = y % 8
            if by == 0:
                col = hex_rgb("#E2DDD0")
            elif by == 7 or (bx == 0 and y % 16 < 8) or (bx == 8 and y % 16 >= 8):
                col = hex_rgb("#686C74")
            elif by in (1, 2):
                col = hex_rgb("#C8C4B8") if (x + y) % 5 != 0 else hex_rgb("#B8B4A8")
            elif by in (5, 6):
                col = hex_rgb("#8C9098") if (x * 3 + y) % 4 != 0 else hex_rgb("#9AA0A8")
            else:
                col = hex_rgb("#AEB2B8") if (x + y) % 3 != 0 else hex_rgb("#A0A4AC")
            px[x, y] = (*col, 255)
    return im


def upscale_4x_crisp(im: Image.Image) -> Image.Image:
    """Crisp pixel-art 4x upscale using port_textures.pixel_detail_2x twice."""
    src = im.convert("RGBA")
    return pt.pixel_detail_2x(pt.pixel_detail_2x(src))


def vram_footprint(btx_bytes: bytes) -> int:
    s = nsbtx.parse(btx_bytes)
    h = s["header"]
    return h["tex_size"] + h["cmp_size"] + (h["cmp_size"] // 2) + h["pal_size"]


def upsert_pltt16(parsed: dict, name: str, im: Image.Image, c0: int, pal_name: str | None = None) -> None:
    """Insert or replace a 32x32 pltt16 texture and its 16-color palette."""
    im32 = im.convert("RGBA").resize((32, 32), Image.Resampling.NEAREST)
    texels, bgr_colors = pp.encode_paletted(im32, GX_TEXFMT_PLTT16, c0, 16)
    pn = pal_name or f"{name}_pl"

    existing_tx = next((t for t in parsed["textures"] if t["name"] == name), None)
    if existing_tx is not None:
        existing_tx["fmt"] = GX_TEXFMT_PLTT16
        existing_tx["w"] = 32
        existing_tx["h"] = 32
        existing_tx["c0"] = c0
        existing_tx["data"] = texels
    else:
        parsed["textures"].append({
            "name": name,
            "fmt": GX_TEXFMT_PLTT16,
            "w": 32,
            "h": 32,
            "c0": c0,
            "data": texels,
        })

    # Find matching palette (same name, _pl, or existing)
    existing_pal = next((p for p in parsed["palettes"] if p["name"] in (pn, name)), None)
    if existing_pal is not None:
        existing_pal["colors"] = bgr_colors[:16]
        existing_pal["pltt4"] = 0
        existing_pal.pop("data", None)
    else:
        parsed["palettes"].append({
            "name": pn,
            "colors": bgr_colors[:16],
            "pltt4": 0,
        })


def export_by_name_4x(name: str, im: Image.Image) -> None:
    BY_NAME_DIR.mkdir(parents=True, exist_ok=True)
    hd = upscale_4x_crisp(im)
    hd.save(BY_NAME_DIR / f"{name}.png")


def git_head_bytes(rel: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(ROOT), "show", f"HEAD:{rel}"],
        check=True,
        capture_output=True,
    ).stdout


def main() -> None:
    BY_NAME_DIR.mkdir(parents=True, exist_ok=True)

    # Load Gen 5 kit PNGs
    taki_im = Image.open(KIT_TEX / "taki.png").convert("RGBA")
    kemuri_im = Image.open(KIT_TEX / "kemuri.png").convert("RGBA")
    cliff_im = Image.open(KIT_TEX / "cliff01gs.png").convert("RGBA")
    ki02ax_im = Image.open(KIT_TEX / "ki02ax.png").convert("RGBA")
    ki02bx_im = Image.open(KIT_TEX / "ki02bx.png").convert("RGBA")
    bridge_trim_im = make_bridge_stone_trim()

    toudai1_im = Image.open(KIT_TEX / "as_toudai1.png").convert("RGBA")
    toudai2_im = Image.open(KIT_TEX / "as_toudai2.png").convert("RGBA")
    ho04a_im = Image.open(KIT_TEX / "c13_ho04a.png").convert("RGBA")
    ho04b_im = Image.open(KIT_TEX / "c13_ho04b.png").convert("RGBA")
    ship_im = Image.open(KIT_TEX / "c13_ship_04_1.png").convert("RGBA")
    conte_im = Image.open(KIT_TEX / "d5_conte01a_lm2.png").convert("RGBA")
    kolight_im = Image.open(KIT_TEX / "ko_light.png").convert("RGBA")

    # 1. Update map_texture_set_006.nsbtx (seeded from HEAD)
    s006 = nsbtx.parse(git_head_bytes("res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"))
    # Upgrade vb_* in-place (0 extra VRAM bytes)
    upsert_pltt16(s006, "vb_waterfall", taki_im, c0=0, pal_name="vb_waterfall_pl")
    upsert_pltt16(s006, "vb_cliff", cliff_im, c0=0, pal_name="vb_cliff_pl")
    upsert_pltt16(s006, "vb_cabin_wall", ho04a_im, c0=0, pal_name="vb_cabin_wall_pl")
    upsert_pltt16(s006, "vb_cabin_roof", ho04b_im, c0=0, pal_name="vb_cabin_roof_pl")
    # Add 3 compact 32x32 pltt16 textures (1,632 B total)
    upsert_pltt16(s006, "ki02ax", ki02ax_im, c0=1, pal_name="ki02ax")
    upsert_pltt16(s006, "ki02bx", ki02bx_im, c0=1, pal_name="ki02bx")
    upsert_pltt16(s006, "mc_bridge_st", bridge_trim_im, c0=0, pal_name="mc_bridge_st")

    btx_006 = nsbtx.build(s006["textures"], s006["palettes"])
    vram_006 = vram_footprint(btx_006)
    assert vram_006 <= VRAM_CEILING, f"006 VRAM {vram_006} > {VRAM_CEILING}"
    TEXSET_006.write_bytes(btx_006)
    print(f"map_texture_set_006.nsbtx: {len(s006['textures'])} tex, {len(s006['palettes'])} pal, VRAM={vram_006} B / {VRAM_CEILING} B")

    # 2. Update map_texture_set_015.nsbtx (seeded from HEAD)
    s015 = nsbtx.parse(git_head_bytes("res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"))
    upsert_pltt16(s015, "vb_cliff", cliff_im, c0=0, pal_name="vb_cliff_pl")
    upsert_pltt16(s015, "as_toudai1", toudai1_im, c0=0, pal_name="as_toudai1")
    upsert_pltt16(s015, "as_toudai2", toudai2_im, c0=0, pal_name="as_toudai2")
    upsert_pltt16(s015, "c13_ho04a", ho04a_im, c0=0, pal_name="c13_ho04a")
    upsert_pltt16(s015, "c13_ho04b", ho04b_im, c0=0, pal_name="c13_ho04b")
    upsert_pltt16(s015, "c13_ship_04_1", ship_im, c0=0, pal_name="c13_ship_04_1")
    upsert_pltt16(s015, "d5_conte01a_lm2", conte_im, c0=0, pal_name="d5_conte01a_lm2")
    upsert_pltt16(s015, "ko_light", kolight_im, c0=1, pal_name="ko_light")

    btx_015 = nsbtx.build(s015["textures"], s015["palettes"])
    vram_015 = vram_footprint(btx_015)
    assert vram_015 <= VRAM_CEILING, f"015 VRAM {vram_015} > {VRAM_CEILING}"
    TEXSET_015.write_bytes(btx_015)
    print(f"map_texture_set_015.nsbtx: {len(s015['textures'])} tex, {len(s015['palettes'])} pal, VRAM={vram_015} B / {VRAM_CEILING} B")

    # 3. Export 4x HD PNGs into TexturePack/by_name/
    hd_exports = {
        "vb_waterfall": taki_im,
        "taki": taki_im,
        "kemuri": kemuri_im,
        "vb_cliff": cliff_im,
        "cliff01gs": cliff_im,
        "vb_cabin_wall": ho04a_im,
        "vb_cabin_roof": ho04b_im,
        "ki02ax": ki02ax_im,
        "ki02bx": ki02bx_im,
        "mc_bridge_st": bridge_trim_im,
        "as_toudai1": toudai1_im,
        "as_toudai2": toudai2_im,
        "c13_ho04a": ho04a_im,
        "c13_ho04b": ho04b_im,
        "c13_ship_04_1": ship_im,
        "d5_conte01a_lm2": conte_im,
        "ko_light": kolight_im,
    }
    for name, im in hd_exports.items():
        export_by_name_4x(name, im)
    print(f"Exported {len(hd_exports)} 4x HD PNGs to {BY_NAME_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
