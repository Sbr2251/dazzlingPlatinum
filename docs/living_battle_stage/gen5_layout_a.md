# Gen 5 battle layout A

Owner decisions:
- 2026-12-06: copy battle.gif / Black 2 positioning exactly, with the HUD laid out around it.
  - Option A: the GIF's 4:3 composition fills the left 256 px; the command menus use the right
    86 px of the 16:9 canvas. Mock: https://pxl.cl/wg5bC
- The HUD buttons will be redesigned later (they "look ugly"). This pass changes positions only.
- Keep the authentic Platinum pixel-art healthboxes, fonts and the BW2 translucent text strip.

Replaces, for the resting view, the adaptive rest framing, the rest zoom, the occlusion solver
(branch gen5-fix/occlusion) and the BW corner framing (branch gen5-fix/framing2). Their
test-suite additions may be reused.

Reference: battle.gif frames in /tmp/dz/keep/ref/fNNNN.png (GIF frame k = f{k+1:04d}.png).
- Command menu: frames 456-520.
- Settle swoop: frames 444-458.
- Wide send-out shot: frames 346-444.
Contract: include/battle/battle_gen5_layout.h.

## Camera (3D side), measured positions

The camera worker's resting views reproduce battle.gif in SCENE (branch `gen5-layoutA/cam`):
- An off-centre (lens-shift) projection (`SIM_Battle3DFrame.camShiftX`,
  `BattleGen5Cam_LayoutShiftX`) puts the GIF's 4:3 frustum (FOV 26 degrees vertical, 4:3 wide)
  at canvas x [0, 256). The extra width extends the arena to the right, under the panel. Every
  shot carries it: the intro, the settle swoop, the move camera and the resting views.
- No resting zoom and no per-matchup framing.
- Messages at home use CAMERA_DEFAULT (GIF 458-469 and 560).
- The command menu eases in 7 frames to pokebw2's `command_zoom_single` pose: eye (5.7, 5.2, 17.3),
  target (-1.0, 1.1, 0.0) (GIF 470-520). The GIF holds this pose still, so the idle drift is only
  a sway of about a pixel.
- Sprite scales follow BW2's `DEFAULT_SCALE_SINGLE`: the foe at 1.109 DS px per sprite pixel and
  the player's back sprite at 2.02, the same at both poses (BW2 draws them flat).

Measured on our frames (`inspect gen5`, DS px in the 342 x 192 canvas, so SCENE x == canvas x),
for Chimchar (player) vs Starly (foe). Rects are `[x, y, w, h]` of the opaque sprite pixels. They
move by about a pixel with the idle sway and the sprites' idle animation.

| | command menu (GIF 470-520) | messages at home (GIF 458-469, 560) |
|---|---|---|
| foe sprite (Starly) | [178, 32, 43, 42]: feet y 74, centre x 200 | [164, 57, 41, 41]: feet y 98, centre x 185 |
| player sprite (Chimchar) | [51, 82, 59, 87]: crosses the strip top (y 147) and the bottom edge | [27, 124, 54, 86]: mostly under the strip, cropped by the bottom edge |
| foe pad (ellipse bounds) | [129, 63, 154, 25]: centre (206, 76), its right end under the panel | [117, 80, 150, 31]: centre (192, 96) |
| player pad (ellipse bounds) | [-88, 115, 357, 138]: top edge y 115, far right x 269 | [-107, 143, 338, 160]: top edge y 143 |
| foe ground shadow | [161, 78, 81, 10] | [146, 98, 80, 12] |

Against battle.gif frame 481 (the GIF's 512 x 384, halved): the pad rims match to 1 px at every
column measured. The foe's eye and feet match to 1.5 px. The player's back sprite sits 2-9 px
(mean about 6) left of the GIF's. The offset changes with the idle animation and is 0 in the
wide send-out shot, so it comes from the sprite art's own sway and anchor, not from the camera.
Other species scale the same way: a tall back sprite (Wailord, Steelix, Garchomp) reaches the
foe's pad, as in Black 2.

Other matchups at the command pose (the foe's feet stay on its pad, at y 74-76):

| matchup | player rect | foe rect |
|---|---|---|
| Pikachu vs Zubat (flying, raised) | [55, 82, 70, 89] | [170, 24, 60, 43] |
| Budew vs Gyarados (tall foe) | [57, 90, 50, 76] | [147, -6, 107, 90] |
| Steelix vs Budew (big back) | [3, 38, 154, 134] | [184, 31, 29, 44] |
| Wailord vs Onix | [-12, 30, 192, 127] | [161, -4, 76, 80] |
| Garchomp vs Skarmory | [7, 32, 155, 141] | [161, 21, 76, 57] |

A small foe sits at x 175-225, y 30-76, clear of the foe box (`GEN5_LAYOUT_FOE_BOX_*`, top left)
and above the player box (y >= 112). A big foe can reach y -6 and x 147-254.
