#!/usr/bin/env python3
"""Design sheet for Garius's walker: docs/story/art/garius/garius_sheet.png (needs PIL).

    ~/.venvs/desmume/bin/python tools/garius_sprite/design_sheet.py

Shows every frame at 6x, Garius next to the characters he shares scenes with (Barry, whose sprite he
used to borrow; Darren, the stock Lucas walker; Cyrus) at 4x, the walk cycle, the same lineup at the
DS's real 1x and at 2x, and the palette.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
SPRITES = ROOT / "res/graphics/field_sprites"
GARIUS = ROOT / "docs/story/art/garius/garius.png"
OUT = ROOT / "docs/story/art/garius/garius_sheet.png"

BG = (40, 44, 52)
GRASS = (88, 152, 88)
PAVING = (198, 186, 160)
INK = (236, 236, 240)
DIM = (160, 166, 178)
LINEUP = [("Garius", GARIUS), ("Barry", SPRITES / "npc/barry.png"),
          ("Darren (stock Lucas)", SPRITES / "player/player_m.png"), ("Cyrus", SPRITES / "npc/cyrus.png")]
DIRS = ["up", "down", "left", "right"]


def frame(path, n):
    im = Image.open(path).convert("RGBA")
    return im.crop((0, n * 32, 32, n * 32 + 32))


def tile(img, scale):
    return img.resize((img.width * scale, img.height * scale), Image.NEAREST)


def main():
    W, H = 1500, 1640
    sheet = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(sheet)
    d.text((24, 16), "Garius - overworld walker (Dazzling Platinum)", fill=INK)
    d.text((24, 34), "Dark chestnut hair swept over his left eye; maroon zip jacket, hood down; cream tee; "
                     "his late father's tan satchel across the chest; slate trousers.", fill=DIM)
    d.text((24, 50), "Built on the stock Ace Trainer (M) walk cycle; head, torso, hood and satchel hand-drawn; "
                     "16 colours, BGR555, index 0 transparent. tools/garius_sprite/gen_garius.py", fill=DIM)

    # every frame at 6x: rows up/down/left/right, columns stand/step A/stand/step B
    y0 = 80
    d.text((24, y0), "All 16 frames, 6x (stand, step A, stand, step B)", fill=INK)
    for r in range(4):
        d.text((24, y0 + 30 + r * 200 + 90), DIRS[r], fill=DIM)
        for c in range(4):
            x, y = 80 + c * 200, y0 + 24 + r * 200
            d.rectangle((x, y, x + 192, y + 192), fill=GRASS)
            sheet.alpha_composite(tile(frame(GARIUS, r * 4 + c), 6), (x, y))

    # palette
    from integrate_mawile_overworld_sprite import read_indexed_png  # noqa: E402
    _, _, _, pal = read_indexed_png(GARIUS)
    px, py = 900, 104
    d.text((px, py - 24), "Palette (index 0 transparent)", fill=INK)
    names = ["transparent", "outline", "hair dark", "hair mid", "hair light", "skin shadow", "skin mid",
             "skin light", "jacket dark", "jacket mid", "jacket light", "cream", "cream shadow", "satchel tan",
             "brown", "trousers"]
    for i, c in enumerate(pal[:16]):
        x, y = px + (i % 2) * 280, py + (i // 2) * 34
        d.rectangle((x, y, x + 26, y + 26), fill=tuple(c) if i else (90, 90, 90), outline=(0, 0, 0))
        d.text((x + 34, y + 7), f"{i:X} {names[i]} {tuple(c)}" if i else "0 transparent", fill=DIM)

    # lineup at 4x
    ly = 900
    d.text((24, ly), "Next to the cast he shares scenes with, 4x (down / left / up, stand)", fill=INK)
    for k, (name, path) in enumerate(LINEUP):
        x = 24 + k * 370
        d.text((x, ly + 24), name, fill=DIM)
        d.rectangle((x, ly + 44, x + 3 * 116, ly + 44 + 128), fill=GRASS)
        for j, n in enumerate((4, 8, 0)):
            sheet.alpha_composite(tile(frame(path, n), 4), (x + j * 116 - 6, ly + 44))

    # real size: 1x and 2x on grass and paving
    ry = 1110
    d.text((24, ry), "Real DS size (1x) and 2x, on grass and on paving", fill=INK)
    for row, (scale, ground) in enumerate(((1, GRASS), (1, PAVING), (2, GRASS), (2, PAVING))):
        y = ry + 24 + [0, 50, 100, 180][row]
        h = 32 * scale + 8
        d.rectangle((24, y, 24 + 640, y + h), fill=ground)
        for k, (name, path) in enumerate(LINEUP):
            sheet.alpha_composite(tile(frame(path, 4), scale), (40 + k * 150, y + 4))
        d.text((680, y + h // 2 - 6), f"{scale}x", fill=DIM)

    # walk cycle strip, 4x, down and left
    wy = 1420
    d.text((24, wy), "Walk cycle, 4x (down, then left)", fill=INK)
    d.rectangle((24, wy + 24, 24 + 8 * 136, wy + 24 + 136), fill=GRASS)
    for i, n in enumerate((4, 5, 6, 7, 8, 9, 10, 11)):
        sheet.alpha_composite(tile(frame(GARIUS, n), 4), (28 + i * 136, wy + 28))

    sheet.save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    main()
