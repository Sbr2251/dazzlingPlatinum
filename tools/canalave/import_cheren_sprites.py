#!/usr/bin/env python3
"""Import Black 2 Cheren overworld actor & animated battle front sprite assets.

Sources (pokebw2 decomp):
  - Actor:  /Users/sreddy9/dz-team.noindex/gen5-ref/pokebw2/res/field/actors/cheren/sprite.png
  - Battle: /Users/sreddy9/dz-team.noindex/gen5-ref/pokebw2/res/trainers/sprites/front/leader_cheren/

Outputs inside this repo:
  - res/graphics/field_sprites/npc/cheren.png (32x512, 4-bit indexed, 16 frames: UP/DOWN/LEFT/RIGHT)
  - res/trainers/classes/leader_cheren/{front.png, front_scan.png, front_scan.png.key,
    front_cell.json, front_anim.json}
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/gen5_extract"))

from integrate_mawile_overworld_sprite import read_indexed_png, write_indexed_png  # noqa: E402
import dsgfx  # noqa: E402
import trainer_sprites as ts  # noqa: E402

BW2_ROOT = Path("/Users/sreddy9/dz-team.noindex/gen5-ref/pokebw2")
ACTOR_SRC = BW2_ROOT / "res/field/actors/cheren/sprite.png"
BATTLE_SRC = BW2_ROOT / "res/trainers/sprites/front/leader_cheren"

ACTOR_DST = ROOT / "res/graphics/field_sprites/npc/cheren.png"
CLASS_DST = ROOT / "res/trainers/classes/leader_cheren"
CLASS_TEMPLATE = ROOT / "res/trainers/classes/eclipse_leader"

CELL = 32


def snap_bgr555(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    return tuple(round(round(v * 31 / 255) * 255 / 31) for v in rgb)


def build_overworld_sprite() -> None:
    w, h, pix, pal = read_indexed_png(ACTOR_SRC)
    if h != CELL or w < CELL * 12:
        raise ValueError(f"Unexpected BW2 actor sheet size {w}x{h}")

    # BW2 14-frame horizontal sheet order verified against cheren/sprite.png:
    #   UP: 0 (stand), 1 (step A), 2 (step B)
    #   DOWN: 3 (stand), 4 (step A), 5 (step B)
    #   LEFT: 6 (stand), 7 (step A), 8 (step B)
    #   RIGHT: 9 (stand), 10 (step A), 11 (step B)
    # Platinum 32x512 vertical strip order: 16 frames of 32x32
    #   UP(0,1,0,2), DOWN(3,4,3,5), LEFT(6,7,6,8), RIGHT(9,10,9,11)
    order = [0, 1, 0, 2, 3, 4, 3, 5, 6, 7, 6, 8, 9, 10, 9, 11]
    out_pix = [0] * (CELL * CELL * len(order))
    for out_idx, src_idx in enumerate(order):
        for y in range(CELL):
            src_row = y * w + src_idx * CELL
            dst_row = (out_idx * CELL + y) * CELL
            out_pix[dst_row : dst_row + CELL] = pix[src_row : src_row + CELL]

    snapped_pal = [snap_bgr555(c) for c in (pal + [(0, 0, 0)] * 16)[:16]]
    write_indexed_png(ACTOR_DST, CELL, CELL * len(order), out_pix, snapped_pal)
    print(f"Wrote {ACTOR_DST} (32x512, 16 frames, 16-color BGR555)")


def build_battle_class_assets() -> None:
    CLASS_DST.mkdir(parents=True, exist_ok=True)
    sp = dsgfx.McssSprite(str(BATTLE_SRC))
    frames, durs, (w, h, ox, oy) = ts.render_mcss(sp, 0)
    idle = frames[0].crop(ox - ts.B2_ORIGIN[0], oy - ts.B2_ORIGIN[1], ts.FRAME, ts.FRAME)
    pal16 = [snap_bgr555(c) for c in (list(idle.palette) + [(0, 0, 0)] * 16)[:16]]

    write_indexed_png(CLASS_DST / "front.png", ts.FRAME, ts.FRAME, list(idle.pix), pal16)

    # front_scan.png is 160x80: left 80x80 = front pose, right 80x80 = transparent (index 0)
    scan_w = ts.FRAME * 2
    scan_pix = [0] * (scan_w * ts.FRAME)
    for y in range(ts.FRAME):
        src_row = y * ts.FRAME
        dst_row = y * scan_w
        scan_pix[dst_row : dst_row + ts.FRAME] = idle.pix[src_row : src_row + ts.FRAME]
    write_indexed_png(CLASS_DST / "front_scan.png", scan_w, ts.FRAME, scan_pix, pal16)

    for fname in ("front_cell.json", "front_anim.json", "front_scan.png.key"):
        shutil.copyfile(CLASS_TEMPLATE / fname, CLASS_DST / fname)

    spawn = ts.ball_spawn(idle, "leader_cheren")
    print(
        f"Wrote {CLASS_DST}/ (front.png 80x80, front_scan.png 160x80; "
        f"MCSS intro={len(durs)} frames / {sum(durs)} ticks, ball_spawn={spawn})"
    )


def main() -> None:
    build_overworld_sprite()
    build_battle_class_assets()


if __name__ == "__main__":
    main()
