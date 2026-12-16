"""Refresh player strips in the bundled Gen 5 pack from the native trainer sheets."""
import json
from pathlib import Path
import sys

import dsgfx
from trainer_sprites import _write_strip, render_platinum_seq


def pack(trainers):
    source = Path(__file__).resolve().parents[2] / "res/trainers/classes/player_male"
    front = dsgfx.PlatinumCellAnim(source, "front")
    back = dsgfx.PlatinumCellAnim(source, "back")
    frames, delays, cells, (w, h, ox, oy) = render_platinum_seq(back, 1)
    schedule = trainers / "throw_schedule.json"
    if schedule.exists():
        entry = json.loads(schedule.read_text())["back_player_m"]
        expected = (entry["frames"], entry["cells"], entry["frame_w"], entry["frame_h"], entry["origin"])
        if (delays, cells, w, h, [ox, oy]) != expected:
            raise ValueError("Player throw geometry or timing changed. Regenerate the Gen 5 pack.")
        _write_strip(trainers / entry["file"], frames, w, h)

    # Legacy mode draws the first five raw frames without the NCER offsets.
    legacy = [back.sheet.crop(0, i * 81, 80, 80) for i in range(5)]
    _write_strip(trainers / "back_player_m.png", legacy, 80, 80)
    for name in ("front_000.png", "front_throw_000.png"):
        _write_strip(trainers / name, [front.draw_cell(0)], 80, 80)


if __name__ == "__main__":
    pack(Path(sys.argv[1]))
