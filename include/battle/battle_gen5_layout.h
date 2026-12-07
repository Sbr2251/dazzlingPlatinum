#ifndef POKEPLATINUM_BATTLE_GEN5_LAYOUT_H
#define POKEPLATINUM_BATTLE_GEN5_LAYOUT_H

// Gen 5 battle screen layout, option A (owner decision 2026-12-06).
//
// The 16:9 wide canvas is WIDE_HUD_WIDTH_PX (342) x 192 DS pixels. It is split into:
//   SCENE   x [0, 256): reproduces battle.gif / Black 2's 4:3 battle composition pixel for
//           pixel (camera, Pokemon positions and sizes). The foe and player healthboxes and the
//           BW2 text strip are laid out inside it at battle.gif's positions.
//   PANEL   x [256, 342): the command / move / target menus (HD buttons or pixel menu). The 3D
//           scene keeps rendering underneath (the arena continues), but no Pokemon or effect
//           is composed into it at rest.
// The camera owner (battle_gen5_cam.c) frames the scene so battle.gif's 256x192 frame lands in
// SCENE; the HUD owner positions every HUD element with the constants below.
// The HUD button art itself will be redesigned later; for now only positions change.

#define GEN5_LAYOUT_CANVAS_W 342
#define GEN5_LAYOUT_CANVAS_H 192

#define GEN5_LAYOUT_SCENE_X 0
#define GEN5_LAYOUT_SCENE_W 256
#define GEN5_LAYOUT_PANEL_X 256
#define GEN5_LAYOUT_PANEL_W (GEN5_LAYOUT_CANVAS_W - GEN5_LAYOUT_PANEL_X)

// battle.gif reference positions in SCENE (DS pixels, measured on frame 480, 2x GIF / 2).
// The HUD owner may refine these against the GIF, but must keep them inside SCENE.
#define GEN5_LAYOUT_FOE_BOX_X 6        // foe healthbox, top-left
#define GEN5_LAYOUT_FOE_BOX_Y 31
#define GEN5_LAYOUT_PLAYER_BOX_RIGHT 255 // player healthbox, right-aligned above the strip
#define GEN5_LAYOUT_PLAYER_BOX_Y 112
#define GEN5_LAYOUT_STRIP_Y 147        // BW2 text strip top (spans SCENE)
#define GEN5_LAYOUT_STRIP_H 41

#endif // POKEPLATINUM_BATTLE_GEN5_LAYOUT_H
