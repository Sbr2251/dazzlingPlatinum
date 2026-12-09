#!/usr/bin/env python3
"""Replace the Spear Pillar stone floor texture in titledemo[16] (giratina_portal.nsbmd)
with Lake Verity Castle's terrace masonry texture (lv_paving.png), keeping the
swirling Distortion World vortex and backdrop 100% intact.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/iridium/port_dwwarp_lake_verity.py
"""
import argparse
import os
import struct
import sys

from PIL import Image

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "tools", "lake_verity"))

import nsbmd  # noqa: E402
import nsbtx  # noqa: E402

DEFAULT_NSBMD = os.path.join(REPO_ROOT, "res", "graphics", "title_screen", "giratina_portal.nsbmd")
DEFAULT_TEXTURE = os.path.join(REPO_ROOT, "tools", "lake_verity", "assets", "textures", "lv_paving.png")


def encode_pltt16_from_indexed(png_path):
    """Load an indexed (mode 'P') 64x64 PNG and return (texel_bytes, palette_bytes)."""
    im = Image.open(png_path)
    if im.mode != "P":
        im = im.convert("P", palette=Image.ADAPTIVE, colors=16)
    w, h = im.size
    if (w, h) != (64, 64):
        raise ValueError(f"Expected 64x64 texture, got {w}x{h}")

    raw_pal = im.getpalette() or []
    n_colors = min(16, len(raw_pal) // 3)
    bgr555_list = []
    for i in range(n_colors):
        r, g, b = raw_pal[3 * i : 3 * i + 3]
        bgr555_list.append(nsbtx.bgr555((r, g, b)))
    while len(bgr555_list) < 16:
        bgr555_list.append(0)
    pal_bytes = struct.pack("<16H", *bgr555_list)

    pixels = list(im.getdata())
    if any(p >= 16 for p in pixels):
        raise ValueError("Pixel index >= 16 in pltt16 texture")
    tex_bytes = bytearray(w * h // 2)
    for i in range(0, len(pixels), 2):
        tex_bytes[i // 2] = (pixels[i] & 0xF) | ((pixels[i + 1] & 0xF) << 4)

    return bytes(tex_bytes), pal_bytes


def patch_portal_nsbmd(in_path, out_path, tex_png_path):
    with open(in_path, "rb") as f:
        orig_data = f.read()

    bmd = nsbmd.parse_bmd(orig_data)
    if not bmd["tex0"]:
        raise RuntimeError("No TEX0 block found in input NSBMD")

    tex = nsbtx.parse(bmd["tex0"])
    new_tex_data, new_pal_data = encode_pltt16_from_indexed(tex_png_path)

    tex_replaced = False
    for t in tex["textures"]:
        if t["name"] == "op_ana02":
            assert (t["w"], t["h"]) == (64, 64)
            assert t["fmt"] == nsbtx.FMT_IDS["pltt16"]
            t["data"] = new_tex_data
            tex_replaced = True
            break
    if not tex_replaced:
        raise RuntimeError("Texture 'op_ana02' not found in TEX0")

    pal_replaced = False
    for p in tex["palettes"]:
        if p["name"] == "op_ana02_pl":
            p["data"] = new_pal_data
            pal_replaced = True
            break
    if not pal_replaced:
        raise RuntimeError("Palette 'op_ana02_pl' not found in TEX0")

    rebuilt_btx = nsbtx.build(tex["textures"], tex["palettes"])
    new_tex0 = rebuilt_btx[rebuilt_btx.index(b"TEX0") :]
    new_bmd = nsbmd.build_bmd(bmd["models"], tex0=new_tex0, version=bmd["version"])

    with open(out_path, "wb") as f:
        f.write(new_bmd)

    return len(orig_data), len(new_bmd)


def verify_roundtrip(path):
    with open(path, "rb") as f:
        data = f.read()
    bmd = nsbmd.parse_bmd(data)
    assert len(bmd["models"]) == 1
    m = bmd["models"][0]
    assert len(m["materials"]) == 8
    assert len(m["shapes"]) == 8
    assert bmd["tex0"] is not None
    tex = nsbtx.parse(bmd["tex0"])
    tex_names = [t["name"] for t in tex["textures"]]
    pal_names = [p["name"] for p in tex["palettes"]]
    assert tex_names == ["op_ana01", "op_ana02", "op_ana03", "op_ana04", "op_ana05", "op_ana06"], tex_names
    assert pal_names == [
        "op_ana01_pl",
        "op_ana02_pl",
        "op_ana03_pl",
        "op_ana04_pl",
        "op_ana05_pl",
        "op_ana06_pl",
    ], pal_names
    print(f"Verified {path}: {len(data)} bytes, {len(m['materials'])} materials, {len(m['shapes'])} shapes, {len(tex_names)} textures")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=DEFAULT_NSBMD)
    parser.add_argument("--output", default=DEFAULT_NSBMD)
    parser.add_argument("--texture", default=DEFAULT_TEXTURE)
    args = parser.parse_args()

    old_len, new_len = patch_portal_nsbmd(args.input, args.output, args.texture)
    print(f"Patched {args.output}: {old_len} -> {new_len} bytes (op_ana02 <- {os.path.relpath(args.texture, REPO_ROOT)})")
    verify_roundtrip(args.output)


if __name__ == "__main__":
    main()
