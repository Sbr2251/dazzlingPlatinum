"""Pack the two standing portraits for Rowan's picker. The movie uses separate run cycles."""
import argparse
import struct
from pathlib import Path

from boy_intro import ARCHIVE, narc, read_indexed_png, rgb_to_bgr555


def portrait(name, first_color):
    path = Path(__file__).with_name(f"{name}_picker.png")
    w, h, pixels, colors = read_indexed_png(path)
    if (w, h) != (112, 144) or not 2 <= len(colors) <= 65 or max(pixels) >= len(colors):
        raise ValueError(f"{path}: expected 112x144, transparent index 0 and up to 64 colors")
    # Each member starts with four palette banks, followed by 14 x 18 8bpp tiles.
    palette = [rgb_to_bgr555(c) for c in colors[1:]]
    data = bytearray(struct.pack("<64H", *(palette + [0] * (64 - len(palette)))))
    for y in range(0, h, 8):
        for x in range(0, w, 8):
            for row in range(y, y + 8):
                start = row * w + x
                data.extend(first_color + p - 1 if p else 0 for p in pixels[start:start + 8])
    return bytes(data)


def pack():
    header, names, members = narc.read_files(ARCHIVE)
    if len(members) not in (50, 52):
        raise ValueError("Unexpected Rowan intro archive layout")
    members[50:52] = [portrait("boy", 112), portrait("girl", 176)]
    return narc.build(header, names, members)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = pack()
    if data != ARCHIVE.read_bytes():
        if args.check:
            raise SystemExit("Repack the picker portraits with tools/player_sprites/picker.py")
        ARCHIVE.write_bytes(data)
