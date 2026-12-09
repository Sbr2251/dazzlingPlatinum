#!/usr/bin/env python3
"""Upgrade Sinnoh Mom (Johanna) overworld sprite to Gen 5 proportions.

Decodes the Gen-5-proportioned adult female sprite (a/0/8/1 index 13, beauty)
from /tmp/pokemon_iridium.nds, maps its 12 frames into Platinum's 16-frame
(32x512) vertical sprite-sheet layout, and recolors the 16-color RGB555 palette
to Sinnoh Mom Johanna's signature colors:
  - Warm auburn-brown hair & flats
  - Soft cream-rose cardigan
  - Navy-blue skirt
  - Clean Platinum skin & outline

Writes a 4bpp indexed PNG (bits=4, color_type=3, transparency=0) to
res/graphics/field_sprites/npc/mom.png.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import struct
import sys
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "iridium"))
from port_npcs import T4X4X12_TO_PLAT16, decode_btx0_to_platinum_sheet  # noqa: E402
from port_props import parse_narc, read_nds_file  # noqa: E402

IRIDIUM_BEAUTY_IDX = 13

# Recolor beauty's 16-color palette (indices 0..15) to Sinnoh Mom (Johanna):
#   0: transparent background
#   1: black outline
#   2, 3, 4, 5: hair (auburn/chestnut brown) & shoes
#   6, 7, 8: skin & warm shadow
#   9, 10, 11: cardigan/top (soft cream-rose)
#   12, 13: skirt (navy/slate blue)
#   14: eye white
#   15: accent / collar highlight
JOHANNA_PALETTE: list[tuple[int, int, int]] = [
    (123, 107, 66),   # 0: transparent key
    (0, 0, 0),        # 1: outline
    (123, 57, 41),    # 2: hair mid-dark (auburn)
    (198, 123, 90),   # 3: hair highlight
    (165, 90, 66),    # 4: hair mid-bright / flats
    (57, 33, 24),     # 5: hair dark outline
    (132, 74, 49),    # 6: skin shadow dark
    (222, 165, 123),  # 7: skin mid
    (255, 214, 189),  # 8: skin light
    (214, 189, 198),  # 9: cardigan mid (soft cream-rose)
    (123, 107, 115),  # 10: cardigan shadow
    (255, 230, 239),  # 11: cardigan highlight
    (82, 115, 173),   # 12: skirt mid (navy-slate blue)
    (49, 66, 107),    # 13: skirt shadow
    (255, 255, 255),  # 14: eye white
    (230, 206, 214),  # 15: soft cream accent
]


def build_mom_sprite(rom_path: Path, out_path: Path) -> None:
    narc_data = read_nds_file(str(rom_path), "a/0/8/1")
    entries = parse_narc(narc_data)
    btx_data = entries[IRIDIUM_BEAUTY_IDX]

    _, pixels = decode_btx0_to_platinum_sheet(
        btx_data, expected_frames=16, t4x4x12_remap=T4X4X12_TO_PLAT16
    )

    if len(pixels) != 32 * 512:
        raise ValueError(f"Expected 16384 pixels, got {len(pixels)}")

    # Verify all 16 frames are non-blank
    for f in range(16):
        frame_px = pixels[f * 1024 : (f + 1) * 1024]
        if not any(p != 0 for p in frame_px):
            raise ValueError(f"Frame {f} is completely blank!")

    im = Image.new("P", (32, 512))
    flat_pal: list[int] = []
    for r, g, b in JOHANNA_PALETTE:
        flat_pal.extend((r, g, b))
    im.putpalette(flat_pal)
    im.putdata(pixels)
    im.save(out_path, format="PNG", bits=4, transparency=0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=Path("/tmp/pokemon_iridium.nds"))
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "res" / "graphics" / "field_sprites" / "npc" / "mom.png",
    )
    args = parser.parse_args()
    build_mom_sprite(args.rom, args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
