#ifndef POKEPLATINUM_BATTLE_BATTLE_TEXTBOX_H
#define POKEPLATINUM_BATTLE_BATTLE_TEXTBOX_H

#include <nitro.h>

#include "struct_decls/battle_system.h"

#include "bg_window.h"
#include "palette.h"

// The battle message box (BG1, the top screen's bottom 48 rows) is a dark, translucent
// box, as in Black 2/White 2 (pokebw2 src/ov167/btlv_scu.c): an alpha blend with
// BG1 the first target and BG0, BG2, BG3, OBJ and the backdrop the second
// (BtlvScuWinFade_Init, btlv_scu.c:2290-2357). BW2 rests at EVA 31 / EVB 7 over a
// black fill; this box uses EVA 22 / EVB 10 over a dark blue-grey fill, so the
// scene shows through at about 60% and the box reads as a panel rather than a
// solid black rectangle. The box itself is always up on main (bw2vis's fade-out
// before animations is not ported); this module only owns the box's rest blend
// and its text palette.
//
// The blend registers are shared: move animations, the Mega pulse, the party gauge's
// arrow, the Totem aura and the stage fade all write BLDCNT/BLDALPHA. Update runs once
// per frame from the battle's draw task and only takes the registers back when they hold
// a known idle blend (blending off, or no first target at the idle 8/8 coefficients), or
// when they hold the box's own blend with its second targets trimmed by the stage fade.
// An effect that owns the blend (a first target other than BG1, a brightness flash, or
// no-first-target coefficients other than the idle 8/8) is left alone; when it ends in
// blending off or the idle blend, the box blend comes back on the next frame.
//
// Only the battle message window changes. Its text palette (BG palette slot 11) is the
// dark palette below; the level-up stat window (windows[1]) uses its own slot
// (14: no battle background tilemap references slots 14-15), so the message box
// keeps its dark translucent look while the stat window stays classic.

// At battle start, after BattleStage_Init: records the battle system; the box blend is
// written by the next Update
void BattleTextbox_Init(BattleSystem *battleSys);
// Once per frame of the battle's draw task: restores the box's rest blend when the
// registers are idle or hold the box's own blend
void BattleTextbox_Update(void);
// The Pokedex entry after a capture (and battle teardown) takes BG1: stop writing the
// blend until Resume, without touching the registers
void BattleTextbox_Suspend(void);
void BattleTextbox_Resume(void);
// The battle message window's text palette (BG palette slot 11): white text with a
// dark shadow over a dark blue-grey fill
void BattleTextbox_LoadTextPalette(PaletteData *paletteSys);
// The scroll cursor / wait dial palette (BG palette slot 10, the slot the
// frame palette used to own): white arrow, dark shadow, dark fill
void BattleTextbox_LoadCursorPalette(PaletteData *paletteSys);
// The classic text palette (BG palette slot 14), for the level-up stat window
void BattleTextbox_LoadClassicTextPalette(PaletteData *paletteSys);
// Draws the battle message window: its tiles, no frame, and the scroll cursor
// on a dark background. The frame's thick white border is Platinum's, not
// BW's; the box is a borderless dark panel. The cursor's background tiles (the
// frame's tiles 10/11 on BG1) are overwritten dark, so the two squares at the
// box's right edge stop showing as light frame tiles.
void BattleTextbox_DrawMessageWindow(Window *window);

// Gen 5 (BW2) message strip, used by the wide 16:9 3D battle (SIM_Battle3D_IsEnabled), in
// both the pixel-art and the HD battle HUD: a full-width translucent dark strip at the
// bottom of the top screen (y 147-188) carrying window 0's Platinum-font text in white,
// with no frame, fading in when a message starts and out when the next action begins.
// Init/Resume move window 0 to tile (1, 19), 27x4, and Update draws the strip on BG1 and
// owns the BG1 blend while it is up (see battle_textbox.c).
BOOL BattleTextbox_IsGen5Strip(void);
// A message started printing into window 0 (BattleMessage_Print and friends)
void BattleTextbox_OnMessagePrint(u8 printerID);
// The next action began (the send-out throw): fade the strip out once its message has
// finished printing
void BattleTextbox_HideStrip(void);
BOOL BattleTextbox_IsStripVisible(void);
// The pixel-art HUD's menu window owns this BG1 tile rect: the strip leaves it alone and
// turns opaque while it is set (blending BG1 would wash the menu out)
void BattleTextbox_SetMenuRect(u8 x, u8 y, u8 w, u8 h);
void BattleTextbox_ClearMenuRect(void);
// Gen 5 FIGHT menu: print the highlighted move's info in window 0 (Begin returns the cleared
// window, or NULL while a message prints); Clear puts the message back.
Window *BattleTextbox_BeginMenuInfo(void);
void BattleTextbox_EndMenuInfo(void);
void BattleTextbox_ClearMenuInfo(void);
// Gen 5: clear Platinum's touch-screen indicator icon from window 0 (prompts answered in the corner menu)
void BattleTextbox_HideScreenIndicator(void);
// Read-only (headless "inspect gen5"): the strip's fade (0 hidden .. *fadeMax fully in), whether a
// message is up, whether it is drawn opaque (a pixel menu is up) and its tile rows on BG1
// (the strip covers the whole canvas width between rowTop and rowBottom, inclusive)
void BattleTextbox_GetStripDebug(int *fade, int *fadeMax, BOOL *message, BOOL *menuRect, int *rowTop, int *rowBottom);
// Read-only: the strip's drawn body in the 342x192 canvas (pixels, [x, y, w, h])
void BattleTextbox_GetStripRect(int *x, int *y, int *w, int *h);

#endif // POKEPLATINUM_BATTLE_BATTLE_TEXTBOX_H
