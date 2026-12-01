# Gen 5 battle asset extractor

`extract_bw2_battle.py` builds the untracked Gen 5 battle asset directory that `tools/macos/make_app.sh` bundles
(`GEN5_ASSETS_DIR`, default `~/dz-team/gen5-assets`) and that the runtime finds through `SIM_GEN5_ASSETS_DIR`,
`<writable dir>/gen5_assets` or `<data dir>/gen5_assets` (libntr `fx_battle_gen5.cpp`).

```
# Full run (needs the Black 2 ROM for the 3D stages)
python3 tools/gen5_extract/extract_bw2_battle.py --bw2-rom <black2.nds> --out <dir>

# No ROM: copy an existing set (never modified), keep its stages, regenerate trainers / balls / UI
python3 tools/gen5_extract/extract_bw2_battle.py --base ~/dz-team/gen5-assets --out <new dir>
```

Inputs besides the ROM: this repo's `res/trainers/classes` and `res/graphics/battle/ball_throws`, the pokebw2 decomp
checkout (`--bw2-decomp`, default `~/dz-team.noindex/gen5-ref/pokebw2`, for its extracted Black 2 trainer MCSS
sprites), and the Platinum Reforged checkout (`--reforged`, default
`~/dz-team.noindex/gen5-ref/platinum-reforged-anvil`), whose `tools/port/retexture_*.py` settings are imported to
recolour 13 Black 2 trainers to Platinum's look. `--no-bw2-trainers` uses Platinum art only. It also writes
`include/battle/battle_gen5_throw_data.h` (`--header ''` to skip). Python 3 standard library only; about 40 s.

Modules: `gen_throw_header.py` (A's C table), `dsgfx.py` (PNG, NNS NANR/NMCR/NMAR, BW2 MCSS and Platinum NCER composers), `trainer_sprites.py`
(trainer strips, `throw_schedule.json`, the C header), `ball_sprites.py` (ball strips, `ui/balls/index.json`),
`nsbmd_to_glb.py` (stages).

## What battle.gif shows (and so what the data is for)

battle.gif is Platinum Reforged's BW2 battle (its README's example). Frame-by-frame:

- **Opponent intro**: the trainer's encounter animation plays while his colour returns from the silhouette. The
  Youngster's arm comes up to his face from GIF frame ~169 to ~199. This is the Black 2 sprite's first multi-cell
  animation (Reforged retextures Black 2's Youngster to Platinum's colours), at 60 ticks a second: 48 ticks of motion.
- **Opponent send-out** (GIF 247-262): there is **no throw pose**. The Youngster holds his idle pose, the ball pops
  in over his cap (GIF 253) and he fades out in place over ~8 GIF frames. The ball spins (the same 8-phase cycle as
  Platinum's ball art, ~16 ticks per turn), hangs a little above his head, then opens (~GIF 271).
- **Player throw** (GIF 350-372): Platinum's 9-step back animation (`back_anim.json` sequence 1) with its own NANR
  delays at 60 Hz: cell 0 for 8 ticks, the wind-up (cells 1-2) for 22, the release pose (cell 3, the legacy
  `animFrame == 3`) at tick 30, the follow-through to cell 7 held 56 ticks. The GIF matches within the 2-GIF-frame
  sampling. Cells 3-7 sit 16-19 px right of cells 0-2 (their OAMs say so). The legacy `back_player_*.png` 5-frame
  strips drop that offset and frames 5-7, so use `back_throw_player_*.png`.

## Gen 5 throw assets: loader contract

All paths are relative to the asset root. All strips are horizontal: frame `i` is the `frame_w x frame_h` rectangle
at `x = i * frame_w`. Pixels are 8-bit RGBA, transparent background, DS resolution (draw with nearest filtering).
Durations are DS frames (1/60 s).

### `trainers/throw_schedule.json`

```
{
  "_version": 1,
  "<NNN>": {                       // TRAINER_CLASS_* enum position, zero-padded, as front_NNN.png
    "class": "TRAINER_CLASS_YOUNGSTER", "class_id": 2, "dir": "youngster",
    "file": "front_throw_NNN.png", // send-out pose strip (always 1 frame today: the idle pose)
    "frames": [6],                 // per-frame durations
    "release": 0,                  // frame index at which the ball appears
    "ball_spawn": [24, 27],        // where the ball appears, pixels in the 80x80 send-out frame
    "frame_w": 80, "frame_h": 80,
    "origin": [40, 80],            // the sprite's anchor pixel in the frame
    "origin_kind": "feet",         // "feet" (Black 2 MCSS origin) or "centre" (Platinum cell origin); both
                                   // describe the same 80x80 layout as front_NNN.png
    "source": "bw2_retextured",    // "platinum_still" | "bw2" | "bw2_retextured"
    "intro": {                     // optional: the encounter animation
      "file": "front_intro_NNN.png", "frames": [6, 6, ...],
      "frame_w": 80, "frame_h": 80, "origin": [40, 80], "origin_kind": "feet",
      "loop": false,               // play once, hold the last frame
      "cells": [...]               // Platinum intros only: the NCER cell per frame
    }
  },
  "back_player_f": {               // also back_player_m, back_rival, back_cheryl, back_riley, back_marley,
                                   // back_buck, back_mira
    "file": "back_throw_player_f.png",
    "frames": [8, 16, 6, 2, 4, 2, 2, 56, 2],
    "cells": [0, 1, 2, 3, 4, 5, 6, 7, 0],
    "release": 3,                  // the legacy Task_ThrowTrainerBall releases the ball at animFrame 3
    "frame_w": 120, "frame_h": 80, "origin": [60, 40], "origin_kind": "centre",
    "hand": [null, [-34, 4], [-28, -11], [50, -12], ...],   // legacy v5 table: ball offset from the sprite
                                   // centre (DS px) per anim frame, for the player classes
    "legacy_file": "back_player_f.png"
  }
}
```

Rules for a loader:

- When placing a strip, put its `origin` pixel where the 80x80 `front_NNN.png` / `back_*.png` would put its
  matching point (`feet` = bottom centre (40, 80) of the 80x80 frame, `centre` = (40, 40)). Frames larger than
  80x80 only add margin around that layout; the sprite itself does not move or scale.
- Opponent intro: when `intro` is present, play it once when the trainer's colour returns (battle.gif: as the
  silhouette tint finishes), then hold `front_NNN.png`. For `bw2*` sources `front_NNN.png` *is* the intro's first
  and last pose, so there is no pop.
- Opponent send-out: show `file` (the idle pose), spawn the ball at `ball_spawn` on frame `release` (sum of
  `frames[:release]` ticks after the send-out starts: 0 today), and alpha-fade the trainer out in place.
- Player send-out: play `back_throw_player_[mf].png` with `frames`; the ball leaves the hand at frame `release`
  (tick 30), from `hand[release]` relative to the sprite centre; then fade the trainer in place.
- Unknown class or missing file: fall back to `front_NNN.png` (1 frame, release 0).

### `ui/balls/`

- `ball_%02d.png`: 8 frames of 24x24 (192x24), the Platinum ball-throw art (16x16) centred. `%02d` is the battler's
  ball as the renderer receives it in `SIM_Battle3DActor.ballType`: the ball item id (1 Master, 2 Ultra, 3 Great,
  4 Poke, 5 Safari, 6 Net, 7 Dive, 8 Nest, 9 Repeat, 10 Timer, 11 Luxury, 12 Premier, 13 Dusk, 14 Heal, 15 Quick,
  16 Cherish), with **0 = Poke Ball** (`ball_00.png` is a copy of `ball_04.png`). `ball_17.png` is the Park Ball
  (legacy `ballID` 0xFF+17; not an item, only for completeness).
- `ball_%02d_open.png`: 2 frames of 32x32: the "about to open" frame (cell 8) and the open ball (cell 9).
- `index.json`: `items` (item id -> `{"item": "ITEM_POKE_BALL", "file": "ball_04.png"}` for ids 1-16),
  `ball_id_to_index` (`"0".."16"` and `"272"` for the Park Ball), `default` ("04"), and per ball
  `name`, `frames` (spin durations: `[2, 2, 6, 2, 2, 2, 6, 2]`, or `[2] * 8` for Dusk / Heal / Quick, from
  `shared_anim.json` / `quick_dusk_heal_anim.json` sequence 0, looping), `cells`, and `open_sequence`
  (`[[cell, ticks], ...]`, sequence 1: `[[0, 10], [8, 10], [9, 50]]`).
- `../pokeball_spin.png`: the fallback, same layout as `ball_04.png` (regenerated from the authentic Poke Ball; it
  used to be procedural).

The mapping is the legacy one: `ov12_02235E94.c` maps `BallThrow.ballID` to the `sBallThrowGraphics` row
`ballID - 1` (ids >= 0xFF use `ballID - 0xFF`; anything out of range draws the Poke Ball).

### `include/battle/battle_gen5_throw.h` (Worker A's format)

`python3 tools/gen5_extract/gen_throw_header.py <asset dir> [-o include/battle/battle_gen5_throw.h]` writes A's
`Gen5ThrowSchedule` table from `throw_schedule.json`: `sGen5FrontThrowDefault`, one `sGen5FrontThrowSchedules[]` row
per class (`{ class_id, numFrames, release, { durations } }`), `sGen5BackThrowPlayer` (the legacy 5-frame
`back_player_{f,m}.png`: `{ 8, 16, 6, 2, 4 }`, release 3) and `sGen5BackThrowPlayerFull` (the complete
`back_throw_player_{f,m}.png`, frames 0-7, release 3) and `sGen5TrainerIntroSchedules[]` (per-frame durations of each
`front_intro_NNN.png`; the renderer reads the frame size and origin from `throw_schedule.json` itself).

### `include/battle/battle_gen5_throw_data.h`

The same timings as C tables for the choreography (`battle_gen5_cam.c` can't read JSON):
`sGen5BackThrowFrameTicks[]`, `GEN5_BACK_THROW_RELEASE_FRAME` / `_RELEASE_TICKS` / `_TOTAL_TICKS`,
`sGen5BallSpinFrameTicks[ballType][8]`, and `sGen5TrainerThrowData[trainerClass]` (`introFrames`, `introTicks`,
`ballSpawnX/Y` in the 80x80 frame, `source`). Generated: rerun the extractor rather than editing it.
