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
  - Camera poses and positions are pokebw2's (`CAMERA_DEFAULT`, `command_zoom_single`,
    `DEFAULT_POSITION_SINGLE/TRAINER`). The projection uses the display aspect (`SIM_Wide_AspectRatio`) with the
    layout A lens shift.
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
  - A BW2 translucent strip with the Platinum pixel font along the bottom band (layout A's compact HUD,
    2026-12-07: full width during messages, ending at the corner menu while one is up; see
    gen5_layout_a.md). The healthboxes stay authentic Platinum art (owner decision 2026-11-30).
  - Healthboxes, tray and strip hide during move animations and return when the camera is home.
  - A tap while a message prints fast-forwards it to the end of the page (`RenderControlFlags_SetPressFinishesPage`,
    Gen 5 battles only); the next tap continues it. With 60 Hz logic the print tasks run once per frame, so
    `RenderText` also takes a press on the frame the character delay runs out (the DS's two runs per 30 Hz frame
    never missed one).
- **Elevation**: flying and floating species hover by Platinum's sprite altitude (`addl_y_offset`, the foe's
  `MON_SPRITE_SHADOW_HEIGHT`), on both sides, at the billboard's scale (`BattleGen5Cam_SetElevation`). The
  materialize drop lands at that height. The ground shadow lies on the pad top (y 0.42) and shrinks with height.

## Resting view (singles): layout A

Owner decision 2026-12-06 (`gen5_layout_a.md`, `include/battle/battle_gen5_layout.h`): battle.gif's
4:3 composition is reproduced pixel for pixel in SCENE, the left 256 px of the 342-px canvas.

- **Lens shift** (`SIM_Battle3DFrame.camShiftX`, `BattleGen5Cam_LayoutShiftX`): the renderer adds the
  shift to every projected NDC x (`proj[8]`). The GIF's frustum (FOV 26 degrees vertical, 4:3) lands
  at x [0, 256) and the wide part extends the arena to the right, under the command panel. Every shot
  carries it, so nothing jumps between the intro, the swoop, the move camera and the resting views.
  The game's projector (`ProjectorSetup`: the effect remap, the OAM copy maps, the legacy offsets) and
  the trainer overlay's DS-pixel placement carry the same shift.
- **Messages at home**: CAMERA_DEFAULT (GIF 458-469 and 560), the settle swoop's end.
- **Command menu**: the camera eases in 7 frames (`COMMAND_CAM_IN_DUR`) to pokebw2's
  `command_zoom_single` pose: eye (5.7, 5.2, 17.3), target (-1.0, 1.1, 0.0) (GIF 470-520). It eases
  back to CAMERA_DEFAULT 0.2 s after the menu closes. The GIF holds the pose still (its arena does not
  move between frames 473 and 529), so the idle drift is a gentle sway (`IdleSway`): about 1 DS px at
  the foe and 2 at the player's back sprite, eased in once the pose is reached. The capture ball
  (`BattleGen5Cam_HoldDefaultRest`) keeps CAMERA_DEFAULT until the next menu.
- **Sprites as Black 2's MCSS** (`UpdateMcss`, `gen5_layout_a.md` has every value and source): flat
  everywhere (2 DS px per sprite pixel on the player's side, 1 on the foe's, times the scale offsets of
  the intro scripts) except the move close-ups (depth: `DEFAULT_SCALE_SINGLE / 16` world units per
  pixel). Each species' Black 2 sprite origin (`battle_gen5_mcss_anchor.h`, made by
  `tools/gen5_sprites/gen5_anchor.py` from the decomp's MCSS data) stands on the position, so fliers
  hover by Black 2's own data. Platinum's altitude remains only for faces without Black 2 data.
- **No resting zoom and no per-matchup framing.** The old adaptive framing (`StepRestFraming`,
  `RestSolve`, `GEN5_REST_ZOOM`) is gone. `inspect gen5` still reports `rest_blend` (1 once the
  camera has settled into a resting view), `rest_zoom` 1, `command_pose` and `sway`.
- **Measured** (`parity_gen5.py capture-spec` + `sheets --scene`, Chimchar vs Starly): the pads match
  GIF 481, 466 and 441 to 1 px. At the command pose the foe matches to 0.5 px and the player to
  about 1 px (plus or minus its idle animation). At the home pose both sprites match to 0-1 px when
  compared in the same animation pose. `gen5_layout_a.md` has the rects and the remaining deltas.
- **Suite rules**: the strip crops the player's back sprite from below, as in the GIF; only the top
  25% of the sprite (its head) must stay clear of it. While messages print, battle.gif shows only
  the top 30% of Chimchar (`strip_covers_player_head`). The player may
  leave through the bottom and the left edge.

## Move camera and legacy move effects (singles)

- **Camera** (`BattleGen5Cam_NotifyAttack`): the player's physical or special move on the foe cuts to the target
  close-up (G18) when all of its effect plays on the target (Scratch, Tackle, punches, Thunderbolt, Psychic...).
  These stay at the resting view (owner request 2026-11-30):
  - status moves, and moves centred on the user or the field (range all-adjacent, user, user side, field,
    opponent side);
  - the player's moves whose strike puts an effect on the attacker or the field: an emitter on the attacker or
    travelling from it, a copy of the attacker, or an emitter on the field that crosses the screen (Energy Ball,
    Flamethrower, Hydro Pump, Air Cutter, Heat Wave...). `include/battle/battle_gen5_move_cam_table.h` lists them. It is
    generated by `tools/battle_stage/gen5_move_cam.py` from the anim scripts, along the player's strike path;
    `static_checks.py` (`gen5_move_cam`) flags a stale table;
  - the charge turn of a two-turn move (Solar Beam, Skull Bash, Sky Attack, Razor Wind, Fly, Dig, Dive, Bounce,
    Shadow Force, Focus Punch, Bide, Future Sight: an even effect chance).
  Secondary animations (stat changes, status conditions) also play at home. The foe's damaging moves stay home,
  as in the GIF.
- **Particles** (`UpdateLegacyRemap`, applied by the particle projection hook in `battle_stage_camera.c`): a 2x3
  map from legacy DS clip space to this frame's projection, with no stretch.
  - Close-up: a uniform scale about the target, at its billboard scale.
  - At home, an effect on one battler: a uniform scale about that battler, exact at its particle position, at its
    billboard scale, with no rotation. That battler is:
    - the user, for a charge turn, a user or user-side move, or a status move whose effects all play on the user
      (Growl, Teeter Dance);
    - the target, for a move whose effect plays only on the target (a status move on the foe, the foe's Tackle);
    - the secondary animation's battler.
  - Anything else at home (projectiles, beams, field effects): the similarity through both battlers' particle
    positions. It is exact at both and rotated about 20 degrees, because the Gen 5 pads lie on a steeper line than
    the DS ones.
- **Move backdrops** (`BattleStage_IsGen5SceneKept`): a move that puts its own picture where the arena is (SwitchBg,
  a BG2 effect, a window on the backdrop: Hyper Beam, Hydro Pump, Agility...) fades only the arena and its ground
  shadows (`SIM_Battle3DFrame.stageHide`), so the picture shows behind the battlers as on the DS. The billboards
  stay, the camera keeps driving and the effects stay remapped. The arena comes back as soon as RestoreBg has put
  the normal background back on BG3. A legacy BG2 picture of a battler (LoadPokemonSpriteIntoBg: Acid Armor,
  Sketch, Spite, Extrasensory) can't be drawn at the billboard: it stays hidden and the battler's billboard stands
  in for it (`BattleStage_SetGen5PictureStandIn`).
- **Substitute**: the doll is streamed to the billboard like a mon; the legacy 2D doll is not drawn as well.
- **Battler movement** (`ApplyLegacyOffsets`): during move animations, the legacy sprite's offset from its resting
  place (Func_MoveBattler lunges, recoils, shakes, dodges) moves the billboard by the same number of its own frame
  pixels, along the camera's right and the billboard's up.
- **OAM copies** (`BattleStage_GetStreamCopyTiles`, `BattleStage_DrawAnimSpriteManager`): a copy of a battler
  (stat-change window, Harden shine, flashes) holds the stream's whole opaque pose, at one texel per pixel when it
  fits in 80x80 and coarser when it doesn't. It is drawn at the billboard's size about the billboard point of its
  centre.
- **Billboards for every species** (`battle_stage_stream.c`): the form species stream B/W 2's own animated sprites
  (`gen5_stream.py --forms`, sprite_stream.md "Forms"). A template with no stream at all (Spinda, ??? Arceus) gets a
  still member made from its classic frame A (`LoadClassic`, Spinda's spots included), so it is still drawn on the
  billboard, on the pad with its shadow and elevation, and never as a legacy 2D sprite. Only the Substitute doll
  stays legacy (`Gen5IsSubstituteDoll`, by `SUBSTITUTE_BACK_NCGR` / `SUBSTITUTE_FRONT_NCGR`; it tested character 0,
  which is Deoxys's back).

## Known differences

- The player throw starts only after "Go! X!" has printed. At slow text speeds that is later than the GIF.
- The party tray and the challenge text come in ~10 GIF frames early (`WaitTime 96` in `subscript_start_encounter.s`).
- Move effects start while the camera is still easing onto the target. Some legacy move animations briefly draw a 2D
  copy of the defender.
- The player's own lunge (Tackle and other contact moves) happens off-screen, because the target close-up leaves the
  attacker behind the camera. The foe's lunges, and both sides' shakes and recoils at home, show.
- An OAM copy is a snapshot of the pose when the effect starts, while the billboard keeps animating. Copies drawn
  at more than 2x clamp to 2x (OAM double-size boxes), so a copy can be a little smaller than a very large billboard.
- The effect remap is singles only. Doubles keep the legacy positions.
- Effects that reach far beyond their battler on the DS (Bite's and Crunch's jaws, Thunder's bolt from the sky,
  Avalanche, Guillotine and Vice Grip's pincers, Wrap's dust) do so in the close-up too, at the target's scale,
  and partly leave the view. Wind and sweep effects (Whirlwind, Tailwind, Icy Wind) cross the whole wide view.
- The similarity at home is exact at both battlers but not between them: Hyper Beam's beam passes a little above
  the foe instead of through its lower body.
- Under a move backdrop the HD HUD leaves the bottom rows (the DS text box area) black: the legacy pictures are
  160 rows tall.
- The materialize height is a constant per side, not taken from the sprite bounds.
