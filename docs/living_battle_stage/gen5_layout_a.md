# Gen 5 battle layout A

Owner decisions:
- 2026-12-06: copy battle.gif / Black 2 positioning exactly, with the HUD laid out around it.
  - Option A: the GIF's 4:3 composition fills the left 256 px; the command menus use the right
    86 px of the 16:9 canvas. Mock: https://pxl.cl/wg5bC
- ~~The HUD buttons will be redesigned later (they "look ugly"). This pass changes positions only.~~
  Done 2026-12-07: the compact corner HUD below.
- Keep the authentic Platinum pixel-art healthboxes, fonts and the BW2 translucent text strip.

Replaces, for the resting view, the adaptive rest framing, the rest zoom, the occlusion solver
(branch gen5-fix/occlusion) and the BW corner framing (branch gen5-fix/framing2). Their
test-suite additions may be reused.

Reference: battle.gif frames in /tmp/dz/keep/ref/fNNNN.png (GIF frame k = f{k+1:04d}.png).
- Command menu: frames 456-520.
- Settle swoop: frames 444-458.
- Wide send-out shot: frames 346-444.
Contract: include/battle/battle_gen5_layout.h.

## HUD: compact corner layout (owner request 2026-12-07)

"Update the Battle HUD so that it shows in the bottom right corner and is more compact like this
image" (reference /tmp/dz/keep/hud_reference_compact.png, layout only; preview
https://pxl.cl/wwfVb). The art rule stands: authentic Platinum pixel art.

Decisions:
- **The HD HUD's rounded buttons are gone from Gen 5 / 3D battles.** Both HUD styles (pixel and
  HD) draw the same compact Platinum pixel-art menu (battle_hud.c `Cg*`); the HD renderer still
  draws the HD party strips. The legacy wide HD HUD without the 3D scene is unchanged.
- **One bottom band** (y 144..192): the BW2 strip runs the full canvas width during messages;
  while a menu is up it ends where the corner menu starts and continues (opaque, same colours)
  behind the buttons, so the band reads as message box | command grid.
- **Command grid**: 2x2, FIGHT / BAG on top, POKeMON / RUN below, right-aligned (x 216..342), cells
  64 px, buttons 61 x 21. Safari: BALL / BAIT / MUD / RUN in the same cells; Pal Park: BALL above
  RUN, full grid width; the first battle: FIGHT over the whole grid.
- **Button art**: Platinum's touch-screen battle-menu buttons (pl_batt_bg.narc tiles 28,
  palette 242), the same index layout (dark rim, black outline, tab-shaped white highlight,
  glossy cap, side shading, body) cut to 21 px; each button has its own Platinum palette in a BG
  palette slot 12..15: FIGHT red, BAG gold, POKeMON green, RUN blue (242 palettes 1-4); moves use
  Platinum's per-type move-button palettes (`GetMoveTypePalette`); YES / foes red, NO / allies
  blue. Labels: FONT_SUBSCREEN (Platinum's button font) in Platinum's label colours
  (pl_batt_obj.narc 72: white with a dark tinted edge on the action buttons, dark grey on the
  moves); FONT_SYSTEM when a name is too long. Selection: Platinum's keypad cursor (red corner
  brackets with a white outline, pl_batt_obj 250) at the selected button's corners.
- **FIGHT menu**: the four moves as a 2x2 grid in the corner (x 184..342, cells 80 px, buttons
  77 x 21). The highlighted move's TYPE/<type>, PP cur/max (red at a quarter or less) and the
  effectiveness against the foe (singles: Super effective / Not very effective / No effect) are
  printed in the strip in place of "What will X do?" (Gen 3/4 style); the message comes back when
  the menu closes (battle_textbox.c `BattleTextbox_*MenuInfo`).
- **Key hints** above the strip at the left edge (x 0..55, y 114..143), clickable: command menu
  BALL X (wild battles: opens the Bag) and, in doubles, HP START (START toggles the doubles
  player boxes' HP numbers; singles boxes always show them); FIGHT menu BACK B and MEGA L (when
  Mega Evolution is available; red while armed); target select BACK B. They sit over the player's
  back sprite like the reference's INFO / BALL.
- **Target select (doubles)**: the 2x2 move grid's cells, foes on top (red), allies below (blue).
- **Yes / No and the prompts** (learn move: Forget a move! / Keep old moves!, Give up on X! /
  Don't give up on X!; Use next Pokemon / Flee; Switch Pokemon / Keep battling): two stacked
  buttons in the corner with Platinum's own labels, at least 108 px wide from x 232 (wider for
  long labels), so the strip's question stays readable. Platinum's "look at the touch screen"
  icon in the message box is cleared while they are up.
- **Healthboxes**: foe top-left (unchanged); the player's right-aligned to the canvas edge directly
  above the grid (x 214..341, y 103..144). Doubles: foes top-left (y 8 / 42); the player pair side
  by side on the band (x 86..213, 214..341, y 112..144): the doubles foes reach y ~101 at the home
  pose (x 192..241) and sit at x 258..303 / y 38..83 at the first command pose, so a stacked pair
  would cover them. The player's intro tray is right-aligned to the canvas edge.
- **Input**: arrows move in the 2x2 grids (empty move slots skipped); A confirms, B backs out, L
  toggles Mega, X opens the Bag (wild). Mac click / iOS touch hit-test the same rects (buttons
  and hints; `SIM_DEBUG_HUD_TAPS` feeds test taps through that path headless).
- The fast-forward MAX pill (canvas x ~300..338, y ~4..18) has nothing under it.

Constants: include/battle/battle_gen5_layout.h (`BAND_*`, `STRIP_*`, `PANEL_*` = the command grid,
`MOVE_GRID_X`, `MOVE_CELL_W`, `YESNO_X`, `HINT_*`, `PLAYER_BOX_*`). `SCENE_*` stays the camera's
4:3 frame; the scene is free above the band across the whole width, which the camera may use.

## Camera (3D side): Black 2's positioning, verbatim

Owner decision (2026-12-07): copy Black 2's battle positioning code and data verbatim from the
pokebw2 decomp (`~/dz-team.noindex/gen5-ref/pokebw2`); battle.gif is only the check. Platinum
Reforged patches Black 2's compiled engine in, so the decomp is the source of truth.

### Values taken from pokebw2

| what | pokebw2 source | value | where here |
|---|---|---|---|
| home camera | `src/battle/view/view_camera.c` `CAMERA_DEFAULT_POS` / `_TARGET` | eye (6.7, 6.7, 17.3), target (0, 2.6, 0) | `kCamDefaultPos/Tgt` (singles and doubles) |
| FOV, aspect, clip | `view_camera.c` `GFL_G3DCameraCreate(PERSPECTIVE, 0x399, 0xf97, FX32_CONST(1.35), 0, 1, 512)` | fov 26 degrees (sin 0x399 / cos 0xf97), aspect 1.35, near 1, far 512 | `sG5.fov`; renderer near/far; `BW2_PROJ_X_SCALE` |
| command camera | `res/battle/animations/effects/command_zoom_single.s` `CameraMove 1, 0x5b33, 0x5333, 0x114cd, -0x1000, 0x119a, 0, 7` | eye (5.7, 5.2, 17.3), target (-1, 1.1, 0), 7 frames | `kCamCommandPos/Tgt`, `COMMAND_CAM_IN_DUR` |
| doubles command cameras | `command_zoom_double_first.s` / `_second.s` | eye (2.7, 5.2, 17.3) target (-4, 1.1, 0); eye (7.7, 5.2, 17.3) target (1, 1.1, 0) | `kCamCommandDoublePos/Tgt` |
| wide send-out shot | `player_trainer_appear.s` `CameraMove 2, 0xa000, 0x1000, 0x10000, 0x6000, 0x2000, 0x10000, 32` (by, from CAMERA_DEFAULT) | eye (16.7, 7.7, 33.3), target (6, 4.6, 16) | `kCamPlayerWidePos/Tgt` |
| move close-ups | `src/move_effect/move_effect_battle_view_effect_vm.c` `sCameraPositionSingle` / `sCameraTargetSingle` | (unchanged from before) | `kCamSingle*` |
| settle swoop ease | `recall_camera_default.s` `CameraMove ..., 20, 0, 18` | 20 frames, braking | `SETTLE_DUR`, `GEN5_EASE_BRAKE` |
| battler positions | `src/battle/view/view_multi_cell_sprite.c` `DEFAULT_POSITION_SINGLE` / `_DOUBLE` | singles (0x800, 0x666, 0x7000), (0x4cd, 0x666, -0xa000); doubles (-0x1b00, 0x666, 0x6600), (0x26cd, 0x666, -0xa600), (0x2800, 0x666, 0x7a00), (-0x2333, 0x666, -0xb900) | `kSinglePlayerPos`, `kSingleEnemyPos`, `kDoublePos` (doubles were at y 0.15) |
| flat sprite scale | `view_multi_cell_sprite.c` `BattleViewMultiCellSprite_GetDefaultScaleImpl(flat)`: `FX32_CONST(32)` player side, `16` foe side; `pml_multi_cell_sprite.c` ortho draw `scale / 16` | 2 DS px per sprite pixel (player), 1 (foe) | `MCSS_FLAT_PX_*` |
| depth sprite scale | `DEFAULT_SCALE_SINGLE` {0x1030, 0x11bf}, `DEFAULT_SCALE_DOUBLE` {0x11b8, 0x118e, 0xe6a, 0x1320}; cells 1/16 unit per pixel (`G3_Vtx 0x100`) | world units per pixel = scale / 16 | `kMcssScale*`, `MCSS_UNITS_PER_PIXEL` |
| flat vs depth | `BattleViewMultiCellSprite_Create` (`flat = TRUE`); `BattleViewEffectVM_CommandCameraMovePreset` (a preset other than the default clears flat; the default sets it again after the camera stops) | flat everywhere but the move close-ups | `UpdateMcss` |
| scale offsets | `player_send_out.s` (0x800), `player_trainer_appear.s` (foe side 0x800), `command_zoom_single.s` / idle cameras (0x1000) | wide shot 0.5 / 0.5, elsewhere 1 | `WIDE_*_SCALE_MUL`, `COMMAND_*_SCALE_MUL` |
| sprite origin per species | `res/pokemon/<species>/{front,back}_multi_cells.nmcr`, `_animations.nanr.lz11`, `_info.bin`, drawn by `MultiCellSpriteSystem_Draw` | the art's offset from the origin (fliers hover by their own data, Gyarados' front is drawn off centre) | `include/battle/battle_gen5_mcss_anchor.h` (generated) |

### Conversions (where our renderer differs from MCSS)

- **Sprite origin.** Our streams (`gen5_stream.py`) hold the PokeAPI GIFs' union box, centred and
  standing on canvas row 87; Black 2's origin is lost there. `tools/gen5_sprites/gen5_anchor.py`
  renders each species' first idle frame from the decomp's MCSS data (`gen5_mcss.py`, origin
  known), registers it on the stream's first frame (opaque-mask agreement 0.85 or more; Chimchar,
  Starly and the matchups below register at 0.97-1.00), and writes the origin's canvas texel per
  species and face. The renderer puts that texel on the battler's position (`anchorU/V`).
  1016 of 1190 faces are anchored. 30 faces don't register (resized or cropped streams: Lugia,
  Ho-Oh, Rayquaza fronts...). Species after Black 2 have no data. Forms (PL_OTHERPOKE) are not in
  the table yet. Those keep the old placement (centre column, feet on the union bottom) and
  Platinum's altitude. A female member takes the male anchor.
- **Flat sprites.** MCSS projects the origin and draws the sprite orthographically. Our quad lies in
  the image plane at the origin's view depth, sized so a texel covers exactly `flatPx` DS pixels
  (`SIM_Battle3DBattler.flatPx`), with the width divided by the projection's x squeeze.
- **Depth sprites** (move close-ups): an image-plane quad of `scale / 16` world units per texel
  (`texelWorld`).
- **Aspect 1.35.** Black 2 projects with aspect 1.35 on the 4:3 screen. `camProjXScale` = (4/3) /
  1.35 scales the projection's x (the arena, the positions); the flat sprites stay square.
- **Layout A.** The lens shift (`camShiftX`) puts the 4:3 frame at SCENE x [0, 256).
- **Not converted.** Black 2's ground shadow is the sprite's own cells laid flat
  (`MULTI_CELL_SPRITE_MTX_SHADOW`, `SPECIES_SHADOWS` offsets); ours stays the ellipse under the
  position. Black 2's long idle camera tracks (`idle_camera_1..6.s`) and the move-menu zoom-out
  (`move_select_zoom_out.s`) are not used: battle.gif holds the command pose still, so the idle
  sway is about a pixel.

### Measured positions (Chimchar vs Starly, `inspect gen5`, DS px, SCENE x == canvas x)

Rects are `[x, y, w, h]` of the opaque sprite pixels. They move by a pixel or two with the idle sway
and the sprites' idle animations.

| | command menu (GIF 470-520) | messages at home (GIF 458-469, 560) |
|---|---|---|
| foe sprite (Starly) | [181, 37, 38, 38] | [167, 60, 36, 38] |
| player sprite (Chimchar) | [57, 79, 58, 92]: the strip (y 147) and the bottom edge crop it | [34, 120, 52, 92]: mostly under the strip |
| foe pad (ellipse bounds) | [129, 63, 153, 25] | [117, 80, 148, 31] |
| player pad (ellipse bounds) | [-85, 115, 352, 138] | [-104, 143, 334, 160] |
| foe ground shadow | [161, 78, 78, 9] | [148, 98, 75, 11] |

Other matchups at the command pose:

| matchup | player rect | foe rect |
|---|---|---|
| Pikachu vs Zubat (Black 2's origin: Zubat hovers by its own data) | [51, 77, 70, 94] | [177, 12, 53, 39] |
| Budew vs Gyarados | [63, 87, 50, 80] | [174, -4, 94, 81] |
| Steelix vs Budew | [9, 19, 152, 140] | [187, 36, 25, 40] |
| Wailord vs Onix | [-15, 25, 188, 130] | [159, 6, 66, 72] |
| Garchomp vs Skarmory | [13, 27, 152, 146] | [162, 26, 68, 52] |

### Remaining deltas against battle.gif (`parity_gen5.py capture-spec` + `sheets --scene`, mask registration)

- Pads: 0-1 px at the command pose (GIF 481), the home pose (GIF 466) and the wide shot (GIF 441).
- Command pose: foe 0 px across, 0.5 px down over GIF 474-510. The player's back sprite is 1 px
  across on average (from -1 to +3); its vertical offset follows the two idle animations (from -4
  to +3).
- Home pose (messages, GIF 458-469 and 556-570): 0-1 px for both sprites, compared frame by frame
  in the same animation pose (2026-12-07). Black 2 draws this pose flat, like the command pose:
  `recall_camera_default.s` and the end of `player_send_out.s` run `MultiCellSpriteCameraMode 0, 0`
  (EFFECT_VM_MULTI_CELL_SPRITE_CAMERA_FLAT), and `CameraMovePreset` to the default sets
  `cameraReset`, so `BattleViewEffectVM_WaitNative` calls `SetFlatAll` when the camera stops.
  `offsetScale` stays FX32_ONE in battle (only the summary screen sets it), and depth mode would
  change the foe by less than 0.3 px anyway. The 2.5-4.5 px measured before came from comparing
  different poses:
  - Starly hops briefly every ~0.8 s and rests between hops. GIF 458-467 is a rest, but our capture
    was in a hop. In the rest frames, ours is (167, 60)-(202, 98) and the GIF is (166, 60)-(203, 98).
    At GIF 540-564 both rest at (167, 59)-(201..203, 98) and hop at (166, 57)-(203, 95).
  - Chimchar is still settling at GIF 458-468. Our swoop runs about 4 GIF frames ahead of the
    capture's `settle` anchor. With that 4-frame shift, Chimchar's head box matches the GIF to
    0-1 px, and exactly at GIF 468: (48, 120)-(82, 146).
- Wide send-out shot (GIF 441): player 2.5 px left and 1.5 px up, foe 1 px.

### Doubles (checked 2026-12-07)

Our doubles framing is Black 2's own:
- Home: CAMERA_DEFAULT.
- Command menu: `command_zoom_double_first` for battler 0 (BW2 PLAYER_1, left) and `_second` for
  battler 2.
- Positions: DEFAULT_POSITION_DOUBLE. Platinum battler 0/1/2/3 is BW2 PLAYER_1 / ENEMY_1 / PLAYER_2 /
  ENEMY_2.
- Sprites: flat, 2 px per pixel for the player's side and 1 for the foe's, as
  `GetDefaultScaleImpl` does for every position below 8. DEFAULT_SCALE_DOUBLE applies only in depth
  mode.

At the first command pose, Black 2 projects the right foe (ENEMY_1) at x 280 and PLAYER_2 at x 265,
outside its own 256-px screen. In layout A they fall in PANEL, under the menus. The player's back
sprites are about 150 px tall, because Black 2 doubles them too. Measured at the first pose
(Infernape and Garchomp vs Bidoof and Starly): battler 0 [45, 31, 154, 136], battler 1
[259, 41, 44, 40], battler 3 [194, 36, 34, 39]. At the second pose: battler 1 [180, 40, 43, 38],
battler 2 [4, 39, 152, 148].

### Move-effect remap: hovering foes (2026-12-07)

A hovering foe's legacy sprite is drawn `shadow.height` px above its position
(`pokemon_sprite.c`), but its particle position does not move. On the DS the particle point
therefore sits that much lower in the sprite's frame. The legacy billboard got this right by
leaving the foe's elevation out of its canvas points. The MCSS canvas is placed by the sprite
itself, so `LegacyRefPoint` now adds `shadow.height` to the foe's frame row.

Without it, the particles of a move on a hovering foe landed 13-14 px too high. With Mew (Bide),
the clouds were 21 px above the sprite; on the DS they touch its head.
