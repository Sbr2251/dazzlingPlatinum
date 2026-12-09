#!/usr/bin/env python3
"""Port unique 32x32 4bpp bag icons + JASC-PAL palettes for all 81 Mega Stones & Key Stone.

Sources:
- 76 official & Legends Z-A Mega Stones: /tmp/boundless_black2.nds a/0/2/5
  (exact 1:1 linear mapping ncgr = 1029 + (item_id - 639) * 2 for items 639..730,
   matched by exact item name from a/0/0/2[64]).
- Key Stone: /tmp/pokemon_iridium.nds a/0/1/8[1233, 1234] (glowing rainbow Key Stone).
- 4 Dazzling Platinum exclusives (torterrite, infernapite, empoleonite, rayquazite):
  Boundless Black 2's Mega Stone sphere NCGR pixel template (1029) with custom
  16-color palettes matching each Pokemon's signature colors.

All icons are centered around (12, 12) to match Platinum's native bag icon layout
(e.g. mega_stone.png bbox=(3, 2, 21, 22)), saved as 4-bit indexed PNG (index 0 =
(180, 180, 180)) + 256-entry CRLF JASC-PAL, and registered in meson.build,
item_icon.order (before none.NCGR), and res/items/data/<stem>.json.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "follow_mon"))
import build_follow_mon as bfm  # noqa: E402


# Custom 16-color palettes for the 4 Dazzling Platinum-exclusive Mega Stones,
# mapped to the exact 16 palette indices of Boundless Black 2's Mega Stone NCGR 1029:
#   0: transparent (180, 180, 180)
#   1: dark outline
#   2..5: right-side/swirl secondary color ramp (dark -> mid -> light -> bright)
#   6..9: left-side/body primary color ramp (dark -> mid -> light -> bright)
#   10..13: accent/core highlight ramp (dark -> mid -> bright -> specular)
#   14..15: deep shadow / white highlight
# We inspect NCGR 1029's exact index usage dynamically to map primary/secondary/core
# ramps cleanly!
CUSTOM_STONE_THEMES: dict[str, dict[str, tuple[int, int, int]]] = {
    "torterrite": {
        "outline": (41, 49, 41),
        "primary": (48, 152, 64),     # Torterra lush forest-green foliage
        "secondary": (156, 108, 66),  # Earthy continent-shell brown-tan
        "core": (164, 224, 96),       # Bright mossy-lime highlight
    },
    "infernapite": {
        "outline": (57, 33, 33),
        "primary": (236, 76, 36),     # Infernape blazing crimson-orange flame
        "secondary": (246, 214, 156), # Cream-white fur & gold trim
        "core": (255, 220, 64),       # Bright solar-gold flame core
    },
    "empoleonite": {
        "outline": (33, 41, 65),
        "primary": (36, 92, 184),     # Empoleon deep royal-cobalt steel
        "secondary": (152, 212, 246), # Icy sky-blue chest plate
        "core": (248, 212, 64),       # Golden crown trident accent
    },
    "rayquazite": {
        "outline": (33, 57, 41),
        "primary": (36, 164, 92),     # Rayquaza vibrant emerald scales
        "secondary": (232, 68, 76),   # Crimson fin accent
        "core": (248, 224, 64),       # Glowing golden ring markings
    },
}


def decode_gen5_text(data: bytes) -> list[str]:
    _, num_str = struct.unpack_from("<HH", data, 0)
    sec_off = struct.unpack_from("<I", data, 12)[0]
    out: list[str] = []
    for i in range(num_str):
        str_off, str_len, _ = struct.unpack_from("<IHH", data, sec_off + 4 + i * 8)
        raw = list(struct.unpack_from(f"<{str_len}H", data, sec_off + str_off))
        if raw:
            key = raw[-1] ^ 0xFFFF
            dec = []
            for w in reversed(raw):
                dec.append(w ^ key)
                key = ((key >> 3) | ((key << 13) & 0xFFFF)) & 0xFFFF
            dec.reverse()
            out.append("".join(chr(c) for c in dec if 32 <= c < 127))
        else:
            out.append("")
    return out


def decode_ncgr_nclr_indexed(ncgr: bytes, nclr: bytes) -> tuple[list[int], list[tuple[int, int, int]]]:
    """Return (32x32 flat palette indices, 16 RGB tuples with index 0 forced to (180,180,180))."""
    po = nclr.find(b"PLTT")
    if po < 0:
        po = nclr.find(b"TTLP")
    assert po >= 0, "NCLR missing PLTT/TTLP"
    p_start = po + 8 + struct.unpack_from("<I", nclr, po + 20)[0]
    pal: list[tuple[int, int, int]] = [(180, 180, 180)]
    for i in range(1, 16):
        c = struct.unpack_from("<H", nclr, p_start + i * 2)[0]
        pal.append(((c & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, ((c >> 10) & 31) * 255 // 31))

    co = ncgr.find(b"CHAR")
    if co < 0:
        co = ncgr.find(b"RAHC")
    assert co >= 0, "NCGR missing CHAR/RAHC"
    ty, tx, fmt = struct.unpack_from("<HHI", ncgr, co + 8)
    assert fmt == 3, f"Expected 4bpp NCGR (fmt=3), got {fmt}"
    c_start = co + 8 + struct.unpack_from("<I", ncgr, co + 28)[0]
    w = tx * 8 if tx and tx < 64 else 32
    h = ty * 8 if ty and ty < 64 else 32
    assert (w, h) == (32, 32), f"Expected 32x32 icon, got {w}x{h}"

    grid = [[0] * 32 for _ in range(32)]
    idx = 0
    for y0 in range(4):
        for x0 in range(4):
            for py in range(8):
                for px in range(0, 8, 2):
                    b = ncgr[c_start + idx]
                    idx += 1
                    grid[y0 * 8 + py][x0 * 8 + px] = b & 0xF
                    grid[y0 * 8 + py][x0 * 8 + px + 1] = (b >> 4) & 0xF

    # Center non-zero bounding box around (12, 12) to match Platinum bag icons
    # (mega_stone.png bbox=(3,2,21,22), center=(12.0, 12.0)).
    nz = [(x, y) for y in range(32) for x in range(32) if grid[y][x] != 0]
    if nz:
        x0, x1 = min(x for x, _ in nz), max(x for x, _ in nz)
        y0, y1 = min(y for _, y in nz), max(y for _, y in nz)
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        dx = round(12.0 - cx)
        dy = round(12.0 - cy)
        # Keep strictly inside [0..31] (and preferably [0..23] Platinum visible icon box)
        if x0 + dx < 0:
            dx = -x0
        if x1 + dx > 31:
            dx = 31 - x1
        if y0 + dy < 0:
            dy = -y0
        if y1 + dy > 31:
            dy = 31 - y1
        if dx != 0 or dy != 0:
            shifted = [[0] * 32 for _ in range(32)]
            for y in range(32):
                ny = y + dy
                if 0 <= ny < 32:
                    for x in range(32):
                        nx = x + dx
                        if 0 <= nx < 32:
                            shifted[ny][nx] = grid[y][x]
            grid = shifted

    flat = [grid[y][x] for y in range(32) for x in range(32)]
    return flat, pal


def make_custom_stone_palette(
    base_pal: list[tuple[int, int, int]],
    theme: dict[str, tuple[int, int, int]],
) -> list[tuple[int, int, int]]:
    """Recolor Boundless Black 2's Mega Stone palette (1029 Gengarite) preserving luminance ramps.

    In 1029 (Gengarite):
      0 = transparent (180,180,180)
      1 = dark outline (49,49,49)
      Purple/violet body entries (higher blue than red or balanced violet) -> theme['primary']
      Pink/magenta swirl entries (significantly higher red than blue)     -> theme['secondary']
      Very bright highlights (luma > 215)                                 -> blend toward white / theme['core']
    """
    def scale_rgb(base_rgb: tuple[int, int, int], target_luma: float) -> tuple[int, int, int]:
        bl = max(1.0, 0.299 * base_rgb[0] + 0.587 * base_rgb[1] + 0.114 * base_rgb[2])
        if target_luma <= bl:
            f = target_luma / bl
            return tuple(max(0, min(255, round(c * f))) for c in base_rgb)  # type: ignore[return-value]
        t = min(1.0, (target_luma - bl) / max(1.0, 255.0 - bl))
        return tuple(max(0, min(255, round(c + (255 - c) * t))) for c in base_rgb)  # type: ignore[return-value]

    def quant5(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
        return tuple((round(c * 31 / 255) * 255) // 31 for c in rgb)  # type: ignore[return-value]

    out: list[tuple[int, int, int]] = [(180, 180, 180), quant5(theme["outline"])]
    for i in range(2, 16):
        r, g, b = base_pal[i]
        luma = 0.299 * r + 0.587 * g + 0.114 * b
        if r == 0 and g == 0 and b == 0:
            out.append((0, 0, 0))
            continue
        if luma >= 230:
            # Specular highlight tinted gently by core
            out.append(quant5(scale_rgb(theme["core"], min(255.0, luma + 8.0))))
        elif (r - b) >= 28:
            # Swirl / secondary band (magenta-pink in Gengarite)
            out.append(quant5(scale_rgb(theme["secondary"], luma)))
        elif luma >= 180 and abs(r - b) < 28:
            # Core transition
            out.append(quant5(scale_rgb(theme["core"], luma)))
        else:
            # Primary body band (violet-purple in Gengarite)
            out.append(quant5(scale_rgb(theme["primary"], luma)))
    return out


def save_platinum_icon(stem: str, pixels: list[int], pal16: list[tuple[int, int, int]]) -> None:
    icons_dir = REPO_ROOT / "res" / "items" / "icons"
    png_path = icons_dir / f"{stem}.png"
    pal_path = icons_dir / f"{stem}.pal"

    flat_pal: list[int] = []
    for r, g, b in pal16[:16]:
        flat_pal.extend([r, g, b])
    im = Image.new("P", (32, 32))
    im.putpalette(flat_pal)
    im.putdata(pixels)
    im.save(png_path, bits=4)

    # JASC-PAL with CRLF line endings and 256 entries (16 used, rest 0 0 0)
    lines = ["JASC-PAL", "0100", "256"]
    for i in range(256):
        if i < len(pal16):
            r, g, b = pal16[i]
            lines.append(f"{r} {g} {b}")
        else:
            lines.append("0 0 0")
    pal_path.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))


def update_meson_build(stems: list[str]) -> None:
    path = REPO_ROOT / "res" / "items" / "icons" / "meson.build"
    text = path.read_text()

    png_anchor = "    'mega_stone.png',\n"
    pal_anchor = "    'mega_stone.pal',\n"
    assert png_anchor in text and pal_anchor in text

    add_pngs = "".join(
        f"    '{s}.png',\n" for s in stems if f"'{s}.png'" not in text
    )
    add_pals = "".join(
        f"    '{s}.pal',\n" for s in stems if f"'{s}.pal'" not in text
    )
    if add_pngs:
        text = text.replace(png_anchor, png_anchor + add_pngs, 1)
    if add_pals:
        text = text.replace(pal_anchor, pal_anchor + add_pals, 1)
    path.write_text(text)


def update_item_icon_order(stems: list[str]) -> None:
    path = REPO_ROOT / "res" / "items" / "item_icon.order"
    lines = path.read_text().splitlines()
    existing = set(lines)
    insert_at = lines.index("none.NCGR")
    to_add: list[str] = []
    for s in stems:
        if f"{s}.NCGR" not in existing:
            to_add.append(f"{s}.NCGR")
        if f"{s}.NCLR" not in existing:
            to_add.append(f"{s}.NCLR")
    if to_add:
        lines = lines[:insert_at] + to_add + lines[insert_at:]
        path.write_text("\n".join(lines) + "\n")


def update_item_json(stem: str) -> None:
    p = REPO_ROOT / "res" / "items" / "data" / f"{stem}.json"
    txt = p.read_text()
    data = json.loads(txt)
    data["icon"]["sprite"] = f"{stem}_NCGR"
    data["icon"]["palette"] = f"{stem}_NCLR"
    p.write_text(json.dumps(data, indent=2) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bw2-rom", type=Path, default=Path("/tmp/boundless_black2.nds"))
    parser.add_argument("--iridium-rom", type=Path, default=Path("/tmp/pokemon_iridium.nds"))
    parser.add_argument("--sheet", type=Path, default=Path("/tmp/all_81_mega_stones.png"))
    args = parser.parse_args()

    # 1. Discover all Mega Stone + Key Stone items in Dazzling Platinum
    stones: list[tuple[str, str]] = []
    for p in sorted(glob.glob(str(REPO_ROOT / "res/items/data/*.json"))):
        d = json.load(open(p))
        stem = Path(p).stem
        ic = d.get("icon", {})
        if ic.get("sprite") == "mega_stone_NCGR" or stem in CUSTOM_STONE_THEMES or stem == "key_stone" or (
            ic.get("sprite") == f"{stem}_NCGR" and (stem.endswith(("ite", "ite_x", "ite_y", "ite_z")))
        ):
            stones.append((stem, d["name"]))

    with args.bw2_rom.open("rb") as f:
        rom_bb = bfm.NdsRom(f)
        bb_names = decode_gen5_text(bfm.Narc(rom_bb.file_by_path("a/0/0/2")).files[64])
        bb_icons = bfm.Narc(rom_bb.file_by_path("a/0/2/5"))

    with args.iridium_rom.open("rb") as f:
        ir_icons = bfm.Narc(bfm.NdsRom(f).file_by_path("a/0/1/8"))

    # Exact linear lookup for Boundless Black 2 Mega Stones (items 639..730 -> gi = 1029 + (id-639)*2)
    bb_by_name = {
        bb_names[iid].strip().lower(): (iid, 1029 + (iid - 639) * 2)
        for iid in range(639, 731)
        if bb_names[iid].strip()
    }

    # Base Mega Stone template (1029 Gengarite) for the 4 Platinum-exclusive stones
    base_pixels, base_pal = decode_ncgr_nclr_indexed(bb_icons.files[1029], bb_icons.files[1030])

    rendered: list[tuple[str, str, str, Image.Image]] = []
    stems_written: list[str] = []

    for stem, display_name in stones:
        key = display_name.strip().lower()
        if stem == "key_stone":
            pixels, pal16 = decode_ncgr_nclr_indexed(ir_icons.files[1265], ir_icons.files[1266])
            src_tag = "Iridium[1265]"
        elif key in bb_by_name:
            iid, gi = bb_by_name[key]
            pixels, pal16 = decode_ncgr_nclr_indexed(bb_icons.files[gi], bb_icons.files[gi + 1])
            src_tag = f"BB2[{gi}]"
        elif stem in CUSTOM_STONE_THEMES:
            pixels = list(base_pixels)
            pal16 = make_custom_stone_palette(base_pal, CUSTOM_STONE_THEMES[stem])
            src_tag = "CustomSinnoh"
        else:
            raise RuntimeError(f"Unmapped Mega Stone: {stem} ({display_name})")

        save_platinum_icon(stem, pixels, pal16)
        update_item_json(stem)
        stems_written.append(stem)

        # Render preview RGBA image
        rgba = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        px = rgba.load()
        for idx, v in enumerate(pixels):
            if v != 0:
                r, g, b = pal16[v]
                px[idx % 32, idx // 32] = (r, g, b, 255)
        rendered.append((stem, display_name, src_tag, rgba))

    update_meson_build(stems_written)
    update_item_icon_order(stems_written)

    # Render crisp 3x contact sheet of ALL 81 icons for visual verification
    cols = 9
    rows = (len(rendered) + cols - 1) // cols
    cw, ch = 124, 100
    sh = Image.new("RGBA", (cols * cw, rows * ch), (32, 40, 48, 255))
    dr = ImageDraw.Draw(sh)
    for k, (stem, dname, tag, im) in enumerate(rendered):
        r, c = divmod(k, cols)
        x0, y0 = c * cw, r * ch
        dr.rectangle([x0 + 2, y0 + 2, x0 + cw - 3, y0 + ch - 3], outline=(64, 78, 92, 255))
        # Crop the 24x24 Platinum icon region (0..23, 0..23) and zoom 3x -> 72x72!
        im_zoom = im.crop((0, 0, 24, 24)).resize((72, 72), Image.Resampling.NEAREST)
        sh.paste(im_zoom, (x0 + 26, y0 + 2), im_zoom)
        dr.text((x0 + 6, y0 + 74), dname[:16], fill=(255, 232, 96, 255))
        dr.text((x0 + 6, y0 + 86), tag, fill=(160, 200, 225, 255))
    sh.save(args.sheet)

    print(f"Ported {len(stems_written)} unique Mega Stone / Key Stone icons!")
    print(f"  - Boundless Black 2: {sum(1 for _, _, t, _ in rendered if t.startswith('BB2'))}")
    print(f"  - Pokemon Iridium:   {sum(1 for _, _, t, _ in rendered if t.startswith('Iridium'))}")
    print(f"  - Custom Sinnoh/Ray: {sum(1 for _, _, t, _ in rendered if t.startswith('Custom'))}")
    print(f"Saved verification contact sheet: {args.sheet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
