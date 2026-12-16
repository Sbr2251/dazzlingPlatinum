#!/usr/bin/env python3
"""Generate the Team Eclipse Rally Banner ("WHO DID YOU LOSE?") overworld sprite.

Outputs:
  - res/field/objects/jubilife_rally/eclipse_rally_banner.png
      32x64 4-bit indexed PNG (16-color BGR555-safe palette, index 0 = transparent).
      Frame A in rows 0..31, Frame B in rows 32..63 (nitrobtx --spritesheet --num-frames 2).
  - tools/jubilife_rally/banner_preview.png
      4x scaled preview sheet (Frame A, Frame B, and dark/light plaza swatches) for inspection.

Standard library only (reuses tools/lake_verity/png.py).
"""

from __future__ import annotations

import argparse
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
import png  # noqa: E402

CELL = 32
DEFAULT_OUT = os.path.join(ROOT, "res", "field", "objects", "jubilife_rally", "eclipse_rally_banner.png")
DEFAULT_PREVIEW = os.path.join(HERE, "banner_preview.png")

# 16-color palette (index 0 = transparent magenta)
PALETTE = [
    (255, 0, 255),    # 0: transparent
    (16, 12, 22),     # 1: obsidian outline / eclipse disc
    (34, 24, 52),     # 2: obsidian cloth dark
    (58, 36, 92),     # 3: obsidian-violet cloth mid
    (88, 52, 138),    # 4: violet cloth highlight
    (142, 86, 216),   # 5: glowing violet ring mid
    (196, 156, 250),  # 6: glowing violet ring bright
    (248, 238, 255),  # 7: violet-white core glint
    (156, 110, 28),   # 8: gold dark
    (216, 164, 48),   # 9: gold mid
    (255, 222, 112),  # 10: gold bright
    (240, 230, 212),  # 11: rally text cream
    (168, 152, 140),  # 12: rally text shadow
    (48, 52, 66),     # 13: iron pole dark
    (96, 104, 124),   # 14: iron pole light
    (28, 26, 38),     # 15: weighted base / deep slate
]


class Canvas:
    def __init__(self, w: int = CELL, h: int = CELL) -> None:
        self.w = w
        self.h = h
        self.px = [[0] * w for _ in range(h)]

    def set(self, x: int, y: int, c: int) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = c

    def get(self, x: int, y: int) -> int:
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.px[y][x]
        return 0

    def rect(self, x0: int, y0: int, x1: int, y1: int, c: int) -> None:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.set(x, y, c)

    def hline(self, x0: int, x1: int, y: int, c: int) -> None:
        self.rect(x0, y, x1, y, c)

    def vline(self, x: int, y0: int, y1: int, c: int) -> None:
        self.rect(x, y0, x, y1, c)

    def outline(self, c: int = 1) -> None:
        edges = []
        for y in range(self.h):
            for x in range(self.w):
                if self.px[y][x] == 0:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if self.get(x + dx, y + dy) != 0:
                            edges.append((x, y))
                            break
        for x, y in edges:
            self.set(x, y, c)


def draw_eclipse_emblem(f: Canvas, cx: float, cy: float, pulse: bool) -> None:
    """Draw the glowing violet Eclipse ring + dark sun disc + 8 subtle rays."""
    for y in range(7, 17):
        for x in range(10, 22):
            dx = x + 0.5 - cx
            dy = y + 0.5 - cy
            d = math.hypot(dx, dy)
            if d > 4.9:
                continue
            angle = math.atan2(dy, dx) % (2.0 * math.pi)
            step = 2.0 * math.pi / 8.0
            k = int(round(angle / step))
            da = abs(angle - k * step)
            is_cardinal = (k % 2 == 0)

            if d <= 2.1:
                # Black sun disc
                f.set(x, y, 1)
            elif d <= 3.15:
                # Glowing inner ring
                if pulse:
                    f.set(x, y, 7 if (dy < 0 and dx < 1.0) else 6)
                else:
                    f.set(x, y, 6 if dy < 0 else 5)
            elif d <= 3.9:
                # Outer corona / gold-violet transition
                if is_cardinal and da * d < 0.85:
                    f.set(x, y, 10 if pulse else 9)
                else:
                    f.set(x, y, 5 if pulse else 4)
            else:
                # Ray tips
                if is_cardinal and da * d < 0.7:
                    f.set(x, y, 6 if pulse else 5)


# 5px tall pixel glyphs for "WHO?" (width 17px total, centered on x=7..23)
GLYPHS = {
    "W": [
        "1...1",
        "1...1",
        "1.1.1",
        "11.11",
        "1...1",
    ],
    "H": [
        "1.1",
        "1.1",
        "111",
        "1.1",
        "1.1",
    ],
    "O": [
        "111",
        "1.1",
        "1.1",
        "1.1",
        "111",
    ],
    "?": [
        "111",
        "..1",
        ".11",
        "...",
        ".1.",
    ],
}


def draw_who_text(f: Canvas, x0: int, y0: int, sway: int) -> None:
    """Render 'WHO?' in crisp cream pixel lettering on a dark obsidian band."""
    # Dark obsidian band behind the text for high contrast
    f.rect(6 + sway, y0 - 1, 25 + sway, y0 + 5, 1)
    f.hline(6 + sway, 25 + sway, y0 - 1, 2)
    f.hline(6 + sway, 25 + sway, y0 + 5, 2)

    cursor_x = x0 + sway
    for ch in "WHO?":
        rows = GLYPHS[ch]
        w = len(rows[0])
        for dy, row in enumerate(rows):
            for dx, ch_px in enumerate(row):
                if ch_px == "1":
                    f.set(cursor_x + dx, y0 + dy, 11)
                    # Subtle 1px drop-shadow below if still inside band
                    if dy + 1 < 5 and rows[dy + 1][dx] == ".":
                        f.set(cursor_x + dx, y0 + dy + 1, 12)
        cursor_x += w + 1


def build_frame(pulse: bool) -> Canvas:
    f = Canvas()
    sway = 1 if pulse else 0

    # 1. Gold spearhead finial at the top (rows 2..4)
    f.set(15, 2, 10)
    f.set(16, 2, 9)
    f.hline(14, 17, 3, 9)
    f.set(14, 3, 10)
    f.hline(15, 16, 4, 8)

    # 2. Horizontal ornate crossbar (rows 5..6)
    f.hline(5, 26, 5, 14)
    f.hline(5, 26, 6, 13)
    # Gold end-caps on crossbar
    f.rect(4, 5, 5, 6, 9)
    f.set(4, 5, 10)
    f.rect(26, 5, 27, 6, 9)
    f.set(27, 5, 8)
    # Gold center collar
    f.rect(14, 5, 17, 6, 9)
    f.set(15, 5, 10)

    # 3. Draped obsidian-violet cloth body (rows 7..23)
    f.rect(6, 7, 25, 22, 3)
    # Left lit edge and vertical drape folds
    f.vline(6, 7, 22, 4)
    f.vline(7, 7, 22, 4)
    f.vline(9, 8, 16, 2)
    f.vline(22, 8, 16, 2)
    # Right shaded edge
    f.vline(24, 7, 22, 2)
    f.vline(25, 7, 22, 2)
    # Subtle breeze shift on lower half in frame B
    if sway:
        f.vline(6, 17, 22, 0)
        f.vline(7, 17, 22, 4)
        f.vline(25, 17, 22, 2)
        f.vline(26, 17, 22, 2)

    # Gold side trim lines
    f.vline(6 + (0 if not sway else 0), 7, 16, 8)
    f.vline(25, 7, 16, 8)

    # 4. Glowing Eclipse emblem (centered at x=16.0, y=12.0)
    draw_eclipse_emblem(f, 16.0, 12.0, pulse=pulse)

    # 5. "WHO?" rally inscription band (rows 18..22)
    draw_who_text(f, x0=7, y0=18, sway=sway)

    # 6. Swallowtail / pointed ceremonial hem + gold fringe (rows 23..25)
    for x in range(6 + sway, 26 + sway):
        dist_center = abs(x - (15.5 + sway))
        if dist_center <= 4.5:
            # Center notch / peak
            f.set(x, 23, 3)
            f.set(x, 24, 9 if x % 2 == 0 else 8)
        elif dist_center <= 7.5:
            f.set(x, 23, 3)
            f.set(x, 24, 9)
            f.set(x, 25, 10 if x % 2 == 0 else 8)
        else:
            f.set(x, 23, 2)
            f.set(x, 24, 9)

    # 7. Iron pole shaft & weighted stand (rows 25..29, lowest pixel at y=29)
    f.vline(15, 25, 27, 14)
    f.vline(16, 25, 27, 13)
    f.rect(12, 27, 19, 28, 15)
    f.hline(13, 18, 27, 14)
    f.hline(13, 18, 28, 13)

    # 8. Crisp 1px obsidian outline around the entire sprite
    f.outline(1)

    # Keep lowest pixel strictly on row 29 (y=29)
    # If outline touched row 30, shift up by 1; if lowest is 28, shift down by 1.
    lowest = max(y for y in range(CELL) for x in range(CELL) if f.get(x, y) != 0)
    if lowest > 29:
        shift = lowest - 29
        f.px = f.px[shift:] + [[0] * CELL for _ in range(shift)]
    elif lowest < 29:
        shift = 29 - lowest
        f.px = [[0] * CELL for _ in range(shift)] + f.px[:-shift]

    return f


def make_preview(frame_a: Canvas, frame_b: Canvas, out_path: str) -> None:
    """Write a 4x scaled RGBA preview sheet with Frame A and Frame B on dark & light tiles."""
    scale = 4
    pad = 8
    w = (CELL * 2 + pad * 3) * scale
    h = (CELL * 2 + pad * 3) * scale
    pixels = [[(38, 42, 54, 255) for _ in range(w)] for _ in range(h)]

    def blit_scaled(frame: Canvas, ox: int, oy: int, bg: tuple[int, int, int, int]) -> None:
        for y in range(CELL):
            for x in range(CELL):
                idx = frame.get(x, y)
                col = bg if idx == 0 else (*PALETTE[idx], 255)
                for sy in range(scale):
                    for sx in range(scale):
                        pixels[(oy + y) * scale + sy][(ox + x) * scale + sx] = col

    # Top row: dark plaza background; bottom row: light stone background
    dark_bg = (46, 48, 62, 255)
    light_bg = (188, 184, 172, 255)
    blit_scaled(frame_a, pad, pad, dark_bg)
    blit_scaled(frame_b, pad * 2 + CELL, pad, dark_bg)
    blit_scaled(frame_a, pad, pad * 2 + CELL, light_bg)
    blit_scaled(frame_b, pad * 2 + CELL, pad * 2 + CELL, light_bg)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    png.write_rgba(out_path, w, h, pixels)


def validate_sheet(path: str) -> None:
    im = png.read(path)
    assert im.width == 32 and im.height == 64, f"Expected 32x64, got {im.width}x{im.height}"
    assert im.bit_depth == 4 and im.color_type == 3, f"Expected 4-bit indexed PNG, got bit_depth={im.bit_depth}, color_type={im.color_type}"
    assert im.palette is not None and len(im.palette) == 16, f"Expected 16-color palette, got {len(im.palette or [])}"
    for frame_idx, y0 in enumerate((0, 32)):
        rows = im.indices[y0 : y0 + 32]
        lowest = max(y for y in range(32) for x in range(32) if rows[y][x] != 0)
        assert lowest == 29, f"Frame {frame_idx}: lowest opaque pixel on row {lowest}, expected 29"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the Jubilife Rally Team Eclipse Banner sprite.")
    parser.add_argument("--out", default=DEFAULT_OUT, help="Output 32x64 4-bit PNG path")
    parser.add_argument("--preview", default=DEFAULT_PREVIEW, help="Output 4x preview PNG path")
    args = parser.parse_args()

    frame_a = build_frame(pulse=False)
    frame_b = build_frame(pulse=True)
    sheet_indices = [row[:] for row in frame_a.px] + [row[:] for row in frame_b.px]

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    png.write_indexed(args.out, CELL, CELL * 2, sheet_indices, PALETTE, bits=4, transparent0=True)
    validate_sheet(args.out)

    make_preview(frame_a, frame_b, args.preview)
    print(f"Wrote {args.out} (32x64, 4-bit indexed, 16 colors, validated)")
    print(f"Wrote {args.preview} (4x preview)")


if __name__ == "__main__":
    main()
