# Gen 5 battle: visual parity with battle.gif

The target is the owner's reference `battle.gif`: a BW2-style Platinum battle, Route 202 Youngster Tristan. It is the
same battle as the `core_trainer_battle` scenario (save A1-03). This page supersedes the intro and send-out rows of
`gen5_camera_gaps.md`.

## Harness

```sh
python3 tools/dazzling/test/parity_gen5/parity_gen5.py capture --game build_macos_release/main --out /tmp/parity
python3 tools/dazzling/test/parity_gen5/parity_gen5.py sheets --ref <battle.gif> --out /tmp/parity [--segment opp_burst] [--ours-shift N]
```

- A headless run disables the battle HUD, and with it Gen 5, unless `SIM_FX_BATTLEHUD=1`. The scenario sets that,
  plus `ScreenLayout=wide`, `SIM_RENDERER=gpu` and `SIM_GEN5_ASSETS_DIR`.
- `DZ_GEN5_TIMING=1` logs every timeline event to stderr. Use it to align a segment.

## What drives what

- **Encounter transition** (`src/overlay005/encounter_effect.c` `EncounterEffect_Gen5` + libntr
  `fx_screen_fx.cpp`):
  - Two white flashes, a darken/zoom pulse, a radial tunnel, then white. There is no black frame.
  - The renderer holds full white until the first Gen 5 battle frame.
  - It applies to wild and normal trainer cut-ins. Leaders, E4, legendaries and doubles keep the vanilla transition.
- **Timeline** (`src/battle/battle_gen5_cam.c`):
  - Script driven on a vblank clock: `SetTrainerEncounter` -> `BattleGen5Cam_BeginTrainerEncounter`, and
    `ThrowPokeball` -> `BattleGen5Cam_BeginSendOut`.
  - The legacy tasks in `battle_display.c` wait on `IsBallOpened`, `IsMonLanded` and `IsSendOutDone`.
  - In Gen 5 mode the legacy 2D ball, screen flash and particle bursts are gated off.
  - Camera poses and positions are pokebw2's (`CAMERA_DEFAULT`, `DEFAULT_POSITION_SINGLE/TRAINER`). The projection
    uses the display aspect (`SIM_Wide_AspectRatio`).
- **Renderer** (libntr `fx_battle_gen5*.cpp`):
  - Ball-open burst style 1: puff, ray streaks, glow and orbs at a constant screen size.
  - Materialize: `whiteAmount` and `haloAmount`.
  - Trainer white ghost, camera roll and `screenWhite` scene reveal.
  - Trainer strips and their origins come from `trainers/throw_schedule.json`.
- **Assets** (`tools/gen5_extract/extract_bw2_battle.py`, see its README):
  - `front_intro_NNN` / `front_throw_NNN`. Black 2 trainer sprites, recoloured as Platinum Reforged does, for the
    classes the GIF style covers; Platinum art for the rest (`--no-bw2-trainers` keeps Platinum art everywhere).
  - `back_throw_player_[fm]`: Platinum's full 9-frame back throw. Its wind-up is re-timed to the GIF in
    `gen_throw_header.py`.
  - `ui/balls/ball_NN.png`, indexed by ball item ID.
- **Text** (`battle_textbox.c`):
  - A full-width BW2 translucent strip with the Platinum pixel font. The healthboxes stay authentic Platinum art
    (owner decision 2026-11-30).
  - Healthboxes, tray and strip hide during move animations and return when the camera is home.
  - A tap while a message prints fast-forwards it to the end of the page (`RenderControlFlags_SetPressFinishesPage`,
    Gen 5 battles only); the next tap continues it. With 60 Hz logic the print tasks run once per frame, so
    `RenderText` also takes a press on the frame the character delay runs out (the DS's two runs per 30 Hz frame
    never missed one).
- **Elevation**: flying and floating species hover by Platinum's sprite altitude (`addl_y_offset`, the foe's
  `MON_SPRITE_SHADOW_HEIGHT`), on both sides, at the billboard's scale (`BattleGen5Cam_SetElevation`). The
  materialize drop lands at that height. The ground shadow lies on the pad top (y 0.42) and shrinks with height.

## Known differences

- The player throw starts only after "Go! X!" has printed. At slow text speeds that is later than the GIF.
- The party tray and the challenge text come in ~10 GIF frames early (`WaitTime 96` in `subscript_start_encounter.s`).
- Move effects start while the camera is still easing onto the target. Some legacy move animations briefly draw a 2D
  copy of the defender.
- The materialize height is a constant per side, not taken from the sprite bounds.
