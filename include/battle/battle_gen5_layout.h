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
// battle.gif's BW2 boxes: foe x 6..109, y 31..51 (name over the HP bar); player x 142..255,
// y 112..138. The Platinum boxes are bigger (foe and doubles 128 x 33, player singles 128 x 42,
// with the HP tail running off one edge), so the constants below are the Platinum art's own
// rect (top-left / right edge), placed on the GIF box's centre line: the foe box flush with the
// scene's left edge (its tail meets the edge, as on the DS), the player box flush with the
// scene's right edge just above the text strip. The HUD owner refines these against the GIF and
// keeps them inside SCENE.
#define GEN5_LAYOUT_FOE_BOX_X 0        // foe healthbox art, top-left (singles; GIF centre y 41)
#define GEN5_LAYOUT_FOE_BOX_Y 25
#define GEN5_LAYOUT_PLAYER_BOX_RIGHT 255 // player healthbox art, last column (right-aligned)
#define GEN5_LAYOUT_PLAYER_BOX_Y 104   // top of the singles player box (42 tall: bottom row 145)
#define GEN5_LAYOUT_STRIP_Y 147        // BW2 text strip top (spans SCENE, x 0..255)
#define GEN5_LAYOUT_STRIP_H 41

// Command panel (HUD owner): menus sit at x [GEN5_LAYOUT_PANEL_INNER_X, +GEN5_LAYOUT_PANEL_INNER_W)
// and below GEN5_LAYOUT_PANEL_TOP, clear of the fast-forward badge in the top-right corner.
#define GEN5_LAYOUT_PANEL_INNER_X (GEN5_LAYOUT_PANEL_X + 3)
#define GEN5_LAYOUT_PANEL_INNER_W (GEN5_LAYOUT_PANEL_W - 6)
#define GEN5_LAYOUT_PANEL_TOP 24

#endif // POKEPLATINUM_BATTLE_GEN5_LAYOUT_H
