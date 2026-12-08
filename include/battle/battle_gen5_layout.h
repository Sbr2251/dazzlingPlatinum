#ifndef POKEPLATINUM_BATTLE_GEN5_LAYOUT_H
#define POKEPLATINUM_BATTLE_GEN5_LAYOUT_H

// Gen 5 battle screen layout, option A (owner decisions 2026-12-06 / 2026-12-07).
//
// The 16:9 wide canvas is WIDE_HUD_WIDTH_PX (342) x 192 DS pixels.
//
// Camera (battle_gen5_cam.c): battle.gif / Black 2's 4:3 composition is framed in SCENE
// (x [0, 256)); the arena continues to the canvas's right edge.
//
// HUD (2026-12-07, "compact HUD in the bottom right corner", reference
// /tmp/dz/keep/hud_reference_compact.png, layout only; the art is Platinum's):
//   BAND    y [144, 192): one bottom band. The BW2 translucent text strip runs along it from
//           the left edge; while a menu is up the strip ends where the menu starts.
//   PANEL   the command grid in the band's right corner: a 2x2 grid of Platinum battle-menu
//           buttons (FIGHT / BAG on top, POKeMON / RUN below), right-aligned to the canvas
//           edge. The FIGHT menu's four moves (and the doubles target select) replace it as a
//           wider 2x2 grid in the same corner (MOVE_GRID); Yes / No stack in the corner.
//   HINTS   small key hints (BALL X, HP START; BACK B, MEGA L in the FIGHT menu) above the strip
//           at the left edge, clickable.
//   Healthboxes: the foe's top left; the player's right-aligned to the canvas edge directly
//           above the command grid. Above the band the scene is free across the whole width.
// The HUD owner positions every HUD element with the constants below.

#define GEN5_LAYOUT_CANVAS_W 342
#define GEN5_LAYOUT_CANVAS_H 192

// The camera's 4:3 frame (battle.gif's 256 x 192 composition) placed on the 342-px wide canvas.
// Singles shifts right into the extra 86 px so the player back sprite clears the top-left foe
// healthbox while the foe stays cleanly framed above the bottom-right player healthbox.
// Doubles stays left-aligned (x=0..256) so both player sprites sit left of the stacked
// bottom-right player healthboxes (x=208..341).
#define GEN5_LAYOUT_SCENE_X 64
#define GEN5_LAYOUT_SCENE_X_DOUBLES 18
#define GEN5_LAYOUT_SCENE_W 256

// Bottom band and the BW2 text strip (the strip body is y 147..188; tile rows 18..23).
#define GEN5_LAYOUT_BAND_Y 144
#define GEN5_LAYOUT_STRIP_Y 147
#define GEN5_LAYOUT_STRIP_H 42

// Command grid (the corner PANEL): 2 x 2 cells of 8 tiles, x 216..342, buttons 61 x 21.
#define GEN5_LAYOUT_PANEL_X 216
#define GEN5_LAYOUT_PANEL_W (GEN5_LAYOUT_CANVAS_W - GEN5_LAYOUT_PANEL_X)
#define GEN5_LAYOUT_PANEL_CELL_W 64
#define GEN5_LAYOUT_PANEL_TOP 146 // first button row's top (second row: GEN5_LAYOUT_PANEL_ROW1_Y)
#define GEN5_LAYOUT_PANEL_ROW1_Y 169
#define GEN5_LAYOUT_PANEL_BTN_H 21
// FIGHT menu moves / doubles targets: 2 x 2 cells of 10 tiles, x 184..342, buttons 77 x 21.
#define GEN5_LAYOUT_MOVE_GRID_X 184
#define GEN5_LAYOUT_MOVE_CELL_W 80
// Yes / No (and the learn-move / switch prompts): two stacked buttons, at least 108 wide, from
// x 232 (the strip's text, x 8..223, stays readable beside them).
#define GEN5_LAYOUT_YESNO_X 232

// Key hints above the strip on the left: two 14 px rows, x 0..55, y 112..143.
#define GEN5_LAYOUT_HINT_X 0
#define GEN5_LAYOUT_HINT_Y 112
#define GEN5_LAYOUT_HINT_W 56
#define GEN5_LAYOUT_HINT_H 32

// Healthboxes (Platinum art: foe and doubles boxes 128 x 33, the singles player box 128 x 42).
#define GEN5_LAYOUT_FOE_BOX_X 0 // foe healthbox art, top-left (singles)
#define GEN5_LAYOUT_FOE_BOX_Y 12
#define GEN5_LAYOUT_PLAYER_BOX_RIGHT 341 // player healthbox art, last column (the canvas edge)
#define GEN5_LAYOUT_PLAYER_BOX_Y 103 // top of the singles player box (42 tall: bottom row 144)
// Doubles: the foe pair at the top left (y 8 / 42, 6 px stagger); the player pair side by side
// on the band, right-aligned (x 86..213 and 214..341, y 112..144), clear of the doubles foes.

#endif // POKEPLATINUM_BATTLE_GEN5_LAYOUT_H
