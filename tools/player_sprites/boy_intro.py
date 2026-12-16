#!/usr/bin/env python3
"""Pack boy_intro.png into Rowan's intro and the opening movie. Use --check to verify.

Each row has four 64x128 frames. The first row runs during selection and the
second shrinks into the overworld. All frames share one 16-color palette.
"""

import argparse
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from coronet_lava import narc
from integrate_mawile_overworld_sprite import read_indexed_png, rgb_to_bgr555

ARCHIVE = ROOT / "res/prebuilt/demo/intro/intro.narc"
MOVIE = ROOT / "res/prebuilt/demo/title/op_demo.narc"
SHEET = Path(__file__).with_suffix(".png")
FRAMES = (9, 10, 11, 12, 42, 43, 44, 45)
PALETTE = 13


def frame_tiles(pixels, frame):
    """Pack each 8x8 tile into 4bpp, left pixel in the low nibble."""
    start = frame // 4 * 128 * 256 + frame % 4 * 64
    tiles = bytearray()
    for y in range(0, 128, 8):
        for x in range(0, 64, 8):
            for row in range(8):
                offset = start + (y + row) * 256 + x
                for i in range(offset, offset + 8, 2):
                    tiles.append(pixels[i] | pixels[i + 1] << 4)
    # Tile zero also fills the entire empty part of the BG layer.
    if any(tiles[:32]):
        raise ValueError(f"Frame {frame} needs a blank top-left tile")
    return bytes(tiles)


def pack():
    width, height, pixels, colors = read_indexed_png(SHEET)
    if (width, height) != (256, 256) or len(colors) != 16 or max(pixels) > 15:
        raise ValueError("Expected a 256x256 indexed sprite sheet with 16 colors")
    header, names, members = narc.read_files(ARCHIVE)
    for frame, member in enumerate(FRAMES):
        data = members[member]
        if data[:4] != b"RGCN" or len(data) != 4160:
            raise ValueError(f"Unexpected intro NCGR at member {member}")
        # Keep the NCGR header and trailing SOPC block.
        members[member] = data[:48] + frame_tiles(pixels, frame) + data[4144:]
    palette = members[PALETTE]
    if palette[:4] != b"RLCN" or len(palette) != 552:
        raise ValueError("Unexpected intro palette")
    bank = struct.pack("<16H", *(rgb_to_bgr555(c) for c in colors))
    members[PALETTE] = palette[:40] + bank + palette[72:]
    intro = narc.build(header, names, members)

    # The title movie's NCER swaps the last two poses relative to Rowan.
    header, names, members = narc.read_files(MOVIE)
    sheet, palette = members[46], members[49]
    if sheet[:4] != b"RGCN" or len(sheet) != 16432 or palette[:4] != b"RLCN" or len(palette) != 552:
        raise ValueError("Unexpected opening movie sprite layout")
    members[46] = sheet[:48] + b"".join(frame_tiles(pixels, i) for i in (0, 1, 3, 2))
    members[49] = palette[:40] + bank + palette[72:]
    return {ARCHIVE: intro, MOVIE: narc.build(header, names, members)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, data in pack().items():
        if data == path.read_bytes():
            continue
        if args.check:
            raise SystemExit(f"{path} does not match boy_intro.png")
        path.write_bytes(data)
