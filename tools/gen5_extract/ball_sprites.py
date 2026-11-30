#!/usr/bin/env python3
"""Per-ball spin strips from Platinum's own ball-throw art (res/graphics/battle/ball_throws).

Each <ball>.png is the shared_cell.json layout, cells stacked one pixel apart in a 32-pixel-wide sheet: cells 0-7
are the 16x16 spin frames, cell 8 the 16x16 "about to open" frame, cell 9 the 32x32 open ball. The NANR
(shared_anim.json, or quick_dusk_heal_anim.json for those three) sequence 0 is the in-flight spin.

The ball index II is the one the legacy throw uses for a battler's ball (ov12_02235E94.c ov12_02235E94 on
BallThrow.ballID): ballID 1-16 are the ball items (ITEM_MASTER_BALL .. ITEM_CHERISH_BALL), 0xFF+17 the Park Ball,
0xFF+18 mud and 0xFF+19/20 bait (Safari); anything else draws the Poke Ball. II = row of sBallThrowGraphics + 1.

The Gen 5 renderer (fx_battle_gen5.cpp) loads ui/balls/ball_%02d.png indexed directly by SIM_Battle3DActor.ballType,
which is the ball item id (ITEM_MASTER_BALL 1 .. ITEM_CHERISH_BALL 16) with 0 meaning the Poke Ball: so II is the
item id, ball_00 is a copy of ball_04, and ball_17 is the Park Ball (legacy ballID 0xFF+17, not an item).

Writes ui/balls/ball_<II>.png (8 x 24x24 spin frames, the 16x16 art centred, transparent), ui/balls/
ball_<II>_open.png (2 x 32x32: closing frame, open ball), ui/balls/index.json, and regenerates ui/pokeball_spin.png
(the generic fallback) from the Poke Ball.
"""
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import dsgfx as g  # noqa: E402

# sBallThrowGraphics rows (src/battle_anim/ov12_02235E94.c), in order: (art, anim json)
BALL_ROWS = [
    ("master_ball", "shared_anim.json"),
    ("ultra_ball", "shared_anim.json"),
    ("great_ball", "shared_anim.json"),
    ("poke_ball", "shared_anim.json"),
    ("safari_ball", "shared_anim.json"),
    ("net_ball", "shared_anim.json"),
    ("dive_ball", "shared_anim.json"),
    ("nest_ball", "shared_anim.json"),
    ("repeat_ball", "shared_anim.json"),
    ("timer_ball", "shared_anim.json"),
    ("luxury_ball", "shared_anim.json"),
    ("premier_ball", "shared_anim.json"),
    ("dusk_ball", "quick_dusk_heal_anim.json"),
    ("heal_ball", "quick_dusk_heal_anim.json"),
    ("quick_ball", "quick_dusk_heal_anim.json"),
    ("cherish_ball", "shared_anim.json"),
    ("park_ball", "shared_anim.json"),
]
DEFAULT_ROW = 3  # ov12_02235E94: out of range -> 4 - 1 (Poke Ball)
FW = 24
OPEN_W = 32


def _cells(sheet, cell_json):
    """The sheet's cells as IndexedImages: each cell's OAM-sized picture, stacked one pixel apart (the 1-pixel
    separators and the unused right half use index 15)."""
    out = []
    y = 0
    for cell in cell_json["cells"]:
        o = cell["OAM"][0]
        w, h = g.OAM_SIZES[(o["Attr0"]["Shape"], o["Attr1"]["Size"])]
        out.append(sheet.crop(0, y, w, h))
        y += h + 1
    return out


def _centre(img, size):
    out = g.IndexedImage(size, size, None, img.palette)
    ox, oy = (size - img.w) // 2, (size - img.h) // 2
    for y in range(img.h):
        for x in range(img.w):
            v = img.get(x, y)
            if v:
                out.put(ox + x, oy + y, v)
    return out


def build_balls(repo_root, ui_dir, log=print):
    src = os.path.join(repo_root, "res", "graphics", "battle", "ball_throws")
    cell_json = json.load(open(os.path.join(src, "shared_cell.json")))
    items = [l.strip() for l in open(os.path.join(repo_root, "generated", "items.txt")) if l.strip()]
    balls_dir = os.path.join(ui_dir, "balls")
    os.makedirs(balls_dir, exist_ok=True)
    index = {
        "_doc": "ball_<II>.png: 8 spin frames of 24x24 (horizontal strip), frame durations in DS frames (1/60 s), "
                "looping; ball_<II>_open.png: 2 frames of 32x32 (closing, open). II is the ball's item id "
                "(SIM_Battle3DActor.ballType = MON_DATA_POKEBALL, the generated/items.txt index): see items. "
                "ball_00 = Poke Ball (ballType 0); ball_17 = Park Ball (legacy ballID 0xFF+17). Unknown -> default.",
        "frame_w": FW, "frame_h": FW, "frames": 8, "open_frame_w": OPEN_W, "open_frames": 2,
        "default": f"{DEFAULT_ROW + 1:02d}",
        "ball_id_to_index": {},
        "items": {},
        "balls": {},
    }
    for row, (name, anim_name) in enumerate(BALL_ROWS):
        ii = f"{row + 1:02d}"
        sheet = g.read_png_indexed(os.path.join(src, f"{name}.png"))
        cells = _cells(sheet, cell_json)
        anim = json.load(open(os.path.join(src, anim_name)))
        res = anim["animationResults"]
        spin = anim["sequences"][0]["frameData"]
        order = [res[f["resultId"]]["index"] for f in spin]
        durs = [f["frameDelay"] for f in spin]
        frames = [_centre(cells[c], FW) for c in order]
        g.write_png_rgba(os.path.join(balls_dir, f"ball_{ii}.png"), FW * len(frames), FW,
                         g.hstrip_rgba([f.to_rgba() for f in frames], FW, FW))
        opens = [_centre(cells[8], OPEN_W), _centre(cells[9], OPEN_W)]
        g.write_png_rgba(os.path.join(balls_dir, f"ball_{ii}_open.png"), OPEN_W * 2, OPEN_W,
                         g.hstrip_rgba([f.to_rgba() for f in opens], OPEN_W, OPEN_W))
        open_seq = anim["sequences"][1]["frameData"] if len(anim["sequences"]) > 1 else []
        index["balls"][ii] = {
            "name": name, "file": f"ball_{ii}.png", "open_file": f"ball_{ii}_open.png",
            "frames": durs, "cells": order,
            "open_sequence": [[res[f["resultId"]]["index"], f["frameDelay"]] for f in open_seq],
        }
        ball_id = row + 1 if row < 16 else 0xFF + row + 1
        index["ball_id_to_index"][str(ball_id)] = ii
        if row < 16:
            index["items"][str(ball_id)] = {"item": items[ball_id] if ball_id < len(items) else None,
                                            "file": f"ball_{ii}.png"}
        if name == "poke_ball":
            # the generic fallback: the Poke Ball's spin, same layout as before (8 x 24x24)
            g.write_png_rgba(os.path.join(ui_dir, "pokeball_spin.png"), FW * len(frames), FW,
                             g.hstrip_rgba([f.to_rgba() for f in frames], FW, FW))
            index["fallback"] = {"file": "../pokeball_spin.png", "frames": durs}
            # SIM_Battle3DActor.ballType 0 means the Poke Ball (sim_battle3d.h): ball_00 is its copy
            g.write_png_rgba(os.path.join(balls_dir, "ball_00.png"), FW * len(frames), FW,
                             g.hstrip_rgba([f.to_rgba() for f in frames], FW, FW))
            g.write_png_rgba(os.path.join(balls_dir, "ball_00_open.png"), OPEN_W * 2, OPEN_W,
                             g.hstrip_rgba([f.to_rgba() for f in opens], OPEN_W, OPEN_W))
            index["balls"]["00"] = dict(index["balls"][ii], file="ball_00.png", open_file="ball_00_open.png",
                                        note="ballType 0 = Poke Ball (sim_battle3d.h)")
            index["ball_id_to_index"]["0"] = "00"
    with open(os.path.join(balls_dir, "index.json"), "w") as f:
        json.dump(index, f, indent=1)
        f.write("\n")
    log(f"Ball spin strips: {len(BALL_ROWS)} balls -> {balls_dir}")
    return index
