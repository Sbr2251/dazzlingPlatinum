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

## Resting view (singles)

- **Adaptive framing** (`StepRestFraming` in `battle_gen5_cam.c`): the resting view (command menu, messages at home,
  the idle drift) is fitted to each matchup once the battlers settle (after the intro, a switch or a form change).
  - A small search over the zoom (1.15-1.8, default `GEN5_REST_ZOOM` 1.3), a target shift along the camera's right
    and up (up to 3 world units, ~50 px), a yaw of the eye about the target (searched over 8 degrees, refined up to 16,
    each degree past 10 costing more) and, only when the unraised poses leave the foe behind the player, a raise of the
    eye over the target (pitch, up to 10 degrees). The pose closest to CAMERA_DEFAULT at zoom 1.3 wins among those
    that keep:
    - the foe clear of the healthboxes, the HD buttons and party strip (or the pixel command menu) and the text strip;
    - the top half of the player's back sprite clear of the same;
    - both sprites inside the side edges (the player may leave through the bottom);
    - the foe clear of the player's back sprite, which is drawn in front of it (owner report 2026-12-05: Infernape
      hid a wild Swinub). The occlusion is the foe's cells under the player's, every frame's, the foe's upper half
      weighted double. It costs less than the foe's HUD coverage up to 8% (the suite fails 3% under the HUD but 10%
      behind the player) and far more above, so a big back sprite turns the view (Infernape vs Swinub: yaw 5) while a
      huge one that only brushes the foe isn't traded for a foe under the healthboxes.
  - When nothing satisfies all of it (huge foes), the least covered pose wins, with the foe's upper rows weighted most.
  - The sprites are the renderer's opaque cells (`SIM_Battle3D_GetGen5Debug`, 16 x 12 over the sprite canvas), placed
    with the renderer's billboard and projection, as the test suite measures them. The HUD rects are fixed tables
    (`kRestHud*`, wide 342 x 192 canvas, two pixels of clearance).
  - Idle animations: the cells are gathered from the landing on, per foot row, as the union of every frame and the
    union of every frame's top half. A sprite whose top half moves between frames keeps a cell of room above and
    below it. A new frame that the fit doesn't clear refines the fit (about 1-2 ms; a full search runs only when a
    battler changes) and the view eases to it in 0.15 s.
  - The capture ball is a legacy 2D sprite aimed at the default pose, so a capture (`BattleScript_CatchMonTask`)
    eases the view back to CAMERA_DEFAULT at zoom 1.3 until the next command menu
    (`BattleGen5Cam_HoldDefaultRest`).
  - The suite counts a sample as at rest once `rest_blend` is 0.95 or more.
  - The fit eases in and out with the resting zoom (`rest_blend` in `inspect gen5`), and the idle drift moves around
    it.
  - **Idle drift** (`StepIdleCameraDrift`, `IdleDriftScale`): each segment of the 4 pokebw2 idle tracks (about 44.5 s in
    all, several held ~6 s low behind the player mon) plays only the share of its offset from home (1, 0.8, ... 0.1,
    else none) whose way there, under the fit, keeps the player's back sprite off the foe (4%, or no worse than the
    fit itself) and the HUD / edge cost within 2 of the fit's. Big back sprites keep the high and right segments and
    lose the low-behind ones; a tight fit (Wailord) barely drifts. A new fit (the sprites' idle frames
    grow it, mostly in the first seconds at the menu) checks the running segment again and lowers its share if
    needed, and a new fit whose ease would swing the foe behind the player (a yaw to the other side) is cut to. `inspect gen5` has `idle` (track, next segment,
    share), `rest_pitch` and `rest_occ` (the fit's weighted occlusion). Doubles drift in full. The intro and send-out shots and the move close-up keep the battle.gif framing. Doubles keep their fixed pose.

## Move camera and legacy move effects (singles)

- **Camera** (`BattleGen5Cam_NotifyAttack`): the player's physical or special move on the foe cuts to the target
  close-up (G18) when all of its effect plays on the target (Scratch, Tackle, punches, Thunderbolt, Psychic...).
  These stay at the resting view with the resting zoom (owner request 2026-11-30):
  - status moves, and moves centred on the user or the field (range all-adjacent, user, user side, field,
    opponent side);
  - the player's moves whose strike puts an effect on the attacker or the field: an emitter on the attacker or
    travelling from it, a copy of the attacker, or an emitter on the field that crosses the screen (Energy Ball,
    Flamethrower, Hydro Pump, Air Cutter, Heat Wave...). `include/battle/battle_gen5_move_cam_table.h` lists them. It is
    generated by `tools/battle_stage/gen5_move_cam.py` from the anim scripts, along the player's strike path;
    `static_checks.py` (`gen5_move_cam`) flags a stale table;
  - the charge turn of a two-turn move (Solar Beam, Skull Bash, Sky Attack, Razor Wind, Fly, Dig, Dive, Bounce,
    Shadow Force, Focus Punch, Bide, Future Sight: an even effect chance).
  Secondary animations (stat changes, status conditions) also play at home. The foe's damaging moves stay home at
  zoom 1, as in the GIF.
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
