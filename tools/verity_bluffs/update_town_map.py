#!/usr/bin/env python3
"""Stamp the Canalave North -> Verity Bluffs -> Floaroma Town route onto
the Sinnoh Town Map & Fly Map NSCR tilemaps.
"""

import argparse
import pathlib
import struct


REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
TOP_NSCR = REPO_ROOT / "res/graphics/town_map/top_screen_region_map_tilemap.NSCR"
BOTTOM_NSCR = REPO_ROOT / "res/graphics/town_map/bottom_screen_region_map_tilemap.NSCR"
TOP_TILES = REPO_ROOT / "res/graphics/town_map/top_screen_map_tiles.png"
BOTTOM_TILES = REPO_ROOT / "res/graphics/town_map/bottom_screen_map_tiles.png"
TOP_PAL = REPO_ROOT / "res/graphics/town_map/top_screen_map.pal"
BOTTOM_PAL = REPO_ROOT / "res/graphics/town_map/bottom_screen_map.pal"


def read_nscr(path: pathlib.Path):
    data = bytearray(path.read_bytes())
    w_px, h_px = struct.unpack_from("<HH", data, 0x18)
    data_size = struct.unpack_from("<I", data, 0x20)[0]
    entries = list(struct.unpack_from(f"<{data_size // 2}H", data, 0x24))
    return data, w_px // 8, h_px // 8, entries


def write_nscr(path: pathlib.Path, header_data: bytearray, entries: list[int]):
    out = bytearray(header_data)
    struct.pack_into(f"<{len(entries)}H", out, 0x24, *entries)
    path.write_bytes(out)


def bottom_idx(col: int, row: int) -> int:
    """64x64 NDS BG tilemaps are stored as four 32x32 quadrants."""
    quad = (row // 32) * 2 + (col // 32)
    return quad * 1024 + (row % 32) * 32 + (col % 32)


def update_top_nscr() -> dict[tuple[int, int], int]:
    header, cols, rows, entries = read_nscr(TOP_NSCR)
    assert (cols, rows) == (32, 24), f"Unexpected top NSCR size: {cols}x{rows}"

    stamps = {
        (3, 15): 0x15F8,  # Canalave North -> Route 218 / Verity Bluffs junction (hf=1 of 0x11F8)
        (3, 14): 0x11FB,  # Canalave North Pier (thick vertical land route, same as Route 204)
        (3, 13): 0x11FB,  # Canalave North Pier (x=1, z=21)
        (3, 12): 0x11D8,  # Verity Bluffs S<->E thick corner (x=1, z=20)
        (4, 12): 0x1215,  # Verity Bluffs thick horizontal road (x=2, z=20; same as Route 218)
        (5, 12): 0x1215,  # Verity Bluffs thick horizontal road (x=3, z=20)
        (6, 12): 0x1215,  # Verity Bluffs thick horizontal road (x=4, z=20) -> Floaroma (7,12)
        (4, 13): 0x11A0,  # Verity Bluffs thick horizontal road bottom edge
        (5, 13): 0x11A0,  # Verity Bluffs thick horizontal road bottom edge
        (6, 13): 0x11A0,  # Verity Bluffs thick horizontal road bottom edge
    }
    for (c, r), val in stamps.items():
        entries[r * cols + c] = val

    write_nscr(TOP_NSCR, header, entries)
    return stamps


def update_bottom_nscr() -> dict[tuple[int, int], int]:
    header, cols, rows, entries = read_nscr(BOTTOM_NSCR)
    assert (cols, rows) == (64, 64), f"Unexpected bottom NSCR size: {cols}x{rows}"

    stamps: dict[tuple[int, int], int] = {}

    # Vertical route from Canalave North (r44) up to Verity Bluffs corner (r36)
    for r in range(36, 45):
        stamps[(4, r)] = 0x128C
        stamps[(5, r)] = 0x1E8C

    # South-to-East elbow corner (c04..c05, r34..r35)
    stamps[(4, 34)] = 0x128A
    stamps[(5, 34)] = 0x1290
    stamps[(4, 35)] = 0x128C
    stamps[(5, 35)] = 0x1E96

    # Horizontal route east into Floaroma Town (c06..c13, r34..r35)
    for c in range(6, 14):
        stamps[(c, 34)] = 0x1290
        stamps[(c, 35)] = 0x1E90

    # Outer coastline borders
    stamps[(3, 33)] = 0x1281
    for r in range(34, 45):
        stamps[(3, r)] = 0x1283

    for c in (4, 5, 6, 11, 12):
        stamps[(c, 33)] = 0x1282

    stamps[(6, 36)] = 0x128B
    for c in range(7, 11):
        stamps[(c, 36)] = 0x1E82
    for r in range(37, 45):
        stamps[(6, r)] = 0x1E83

    for (c, r), val in stamps.items():
        entries[bottom_idx(c, r)] = val

    write_nscr(BOTTOM_NSCR, header, entries)
    return stamps


def load_jasc_pal(path: pathlib.Path) -> list[tuple[int, int, int]]:
    lines = path.read_text().splitlines()
    n = int(lines[2])
    return [tuple(map(int, line.split())) for line in lines[3 : 3 + n]]


def render_nscr(
    nscr_path: pathlib.Path,
    tiles_path: pathlib.Path,
    pal_path: pathlib.Path,
    out_path: pathlib.Path,
    is_quad: bool = False,
):
    from PIL import Image

    _, cols, rows, entries = read_nscr(nscr_path)
    tiles_img = Image.open(tiles_path)
    pal = load_jasc_pal(pal_path)
    tw = tiles_img.width // 8
    out = Image.new("RGB", (cols * 8, rows * 8))

    for r in range(rows):
        for c in range(cols):
            idx = bottom_idx(c, r) if is_quad else (r * cols + c)
            val = entries[idx]
            tid = val & 0x3FF
            hf = (val >> 10) & 1
            vf = (val >> 11) & 1
            pb = (val >> 12) & 0xF
            tx, ty = (tid % tw) * 8, (tid // tw) * 8
            tile = tiles_img.crop((tx, ty, tx + 8, ty + 8))
            if hf:
                tile = tile.transpose(Image.FLIP_LEFT_RIGHT)
            if vf:
                tile = tile.transpose(Image.FLIP_TOP_BOTTOM)
            px = tile.load()
            for y in range(8):
                for x in range(8):
                    cidx = pb * 16 + (px[x, y] % 16)
                    if cidx < len(pal):
                        out.putpixel((c * 8 + x, r * 8 + y), pal[cidx])

    out.save(out_path)


def main():
    parser = argparse.ArgumentParser(description="Update Sinnoh Town Map & Fly Map NSCRs for Verity Bluffs.")
    parser.add_argument("--render-dir", type=pathlib.Path, default=None, help="Optional directory to write rendered PNG previews.")
    args = parser.parse_args()

    top_stamps = update_top_nscr()
    bottom_stamps = update_bottom_nscr()
    print(f"Updated {TOP_NSCR.name}: {len(top_stamps)} tiles stamped")
    print(f"Updated {BOTTOM_NSCR.name}: {len(bottom_stamps)} tiles stamped")

    if args.render_dir is not None:
        args.render_dir.mkdir(parents=True, exist_ok=True)
        render_nscr(TOP_NSCR, TOP_TILES, TOP_PAL, args.render_dir / "top_after.png", is_quad=False)
        render_nscr(BOTTOM_NSCR, BOTTOM_TILES, BOTTOM_PAL, args.render_dir / "bottom_after.png", is_quad=True)
        print(f"Rendered previews to {args.render_dir}")


if __name__ == "__main__":
    main()
