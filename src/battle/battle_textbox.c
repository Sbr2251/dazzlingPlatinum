#include "battle/battle_textbox.h"
#include "battle/battle_gen5_layout.h"
#include "battle/battle_hud.h"

#include <nitro.h>
#include <string.h>

#include "constants/graphics.h"

#include "battle/battle_system.h"
#include "battle_anim/battle_anim_system.h"
#include "port/sim_battle3d.h"

#include "bg_window.h"
#include "palette.h"
#include "render_window.h"
#include "text.h"

// BW2's rest blend (btlv_scu.c:2290, BtlvScuWinFade_Init) is BG1 first, everything
// else second, EVA 31 / EVB 7 over a black fill. With the hardware's divide-by-16
// blend that lets the scene through at 7/16 (about 44%); over the battle's dark
// grass and platform that still read as almost solid black, and Platinum's thick
// white frame boxed it in. This box uses EVA 22 / EVB 10 (about 60% scene) over a
// dark blue-grey fill, with no frame: the scene is visibly there while the box
// still reads as a panel. The white text saturates back to white at either
// setting, and its dark shadow stays dark.
#define TEXTBOX_BLEND_FIRST  GX_BLEND_PLANEMASK_BG1
#define TEXTBOX_BLEND_SECOND (GX_BLEND_PLANEMASK_BG0 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3 | GX_BLEND_PLANEMASK_OBJ | GX_BLEND_PLANEMASK_BD)
#define TEXTBOX_BLEND_EVA    22
#define TEXTBOX_BLEND_EVB    10

// The idle blend the battle's effects end in (Battle_SetDefaultBlend is blending off;
// BattleAnimSystem_SetDefaultAlphaBlending and the Totem aura use no first target at
// 8/8 over every plane). Only these are taken over: an effect that uses no first
// target at other coefficients (the party gauge arrow's fade) is still running.
#define TEXTBOX_IDLE_SECOND_ALL 0x3F
#define TEXTBOX_IDLE_EVA        8
#define TEXTBOX_IDLE_EVB        8

#define TEXTBOX_BLDCNT_MODE_MASK  0xC0
#define TEXTBOX_BLDCNT_MODE_ALPHA 0x40
#define TEXTBOX_BLDCNT_FIRST_MASK 0x3F
#define TEXTBOX_BLDCNT_SECOND_SHIFT 8
#define TEXTBOX_BLDCNT_SECOND_MASK  0x3F

// The battle message window's text palette (BG palette slot 11, 16 colours). The text
// renderer maps a glyph's pixels through palette indices: per {COLOR n} code, fg at
// 2n+1 and shadow at 2n+2, bg at 15 (text.c). Slot 11's vanilla palette is the font
// palette (screen_indicators.NCLR): fg 1 is dark grey, shadow 2 light grey, bg 15
// white. Here fg is white, shadow near-black, bg near-black, and the other colour
// pairs are the same hues brightened for a dark background with dark shadows, so the
// gender symbols ({COLOR 1}/{COLOR 2}) and the other coloured words stay readable.
static const u16 sBattleTextboxTextPalette[16] = {
    GX_RGB(19, 24, 13), // 0: unused (palette index 0 is transparent on the BG)
    GX_RGB(31, 31, 31), // 1: fg, default: white
    GX_RGB(3, 3, 4), // 2: shadow, default: near-black
    GX_RGB(31, 10, 8), // 3: fg, colour 1: bright red
    GX_RGB(10, 2, 2), // 4: shadow, colour 1: dark red
    GX_RGB(8, 18, 31), // 5: fg, colour 2: bright blue
    GX_RGB(1, 5, 12), // 6: shadow, colour 2: dark blue
    GX_RGB(10, 26, 10), // 7: fg, colour 3: green
    GX_RGB(2, 8, 2), // 8: shadow, colour 3: dark green
    GX_RGB(30, 26, 26), // 9: fg, colour 4: pale
    GX_RGB(8, 6, 6), // 10: shadow, colour 4: dark
    GX_RGB(31, 31, 31), // 11: fg, colour 5: white
    GX_RGB(8, 4, 6), // 12: shadow, colour 5: dark pink
    GX_RGB(27, 27, 27), // 13: fg, colour 6: light grey
    GX_RGB(4, 8, 12), // 14: shadow, colour 6: dark blue-grey
    GX_RGB(2, 2, 5), // 15: bg: the box's dark blue-grey fill
};

// The battle message box's scroll cursor and wait dial (BG palette slot 10, the
// slot the frame palette used to own). The cursor arrow is palette index 1
// (white), its shadow index 2, the dial's shading index 3, and the cursor's
// background tiles are solid index 15. The frame is no longer drawn, so this
// slot is the cursor's alone.
static const u16 sBattleTextboxCursorPalette[16] = {
    GX_RGB(0, 0, 0), // 0: unused (palette index 0 is transparent on the BG)
    GX_RGB(31, 31, 31), // 1: cursor arrow / wait dial: white
    GX_RGB(3, 3, 4), // 2: cursor arrow shadow: near-black
    GX_RGB(20, 20, 22), // 3: wait dial shading: grey
    GX_RGB(2, 2, 5), // 4..14: dark fill
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5),
    GX_RGB(2, 2, 5), // 15: cursor background tiles: dark fill
};

// The classic text palette (BG palette slot 11): the font palette
// (screen_indicators.NCLR, the palette the vanilla battle loads into slot 11).
// Kept as an array, not a NARC load, so the stat window's palette can be
// re-applied every frame while it is up without a file read per frame.
static const u16 sBattleTextboxClassicTextPalette[16] = {
    GX_RGB(19, 24, 13), // 0: unused (palette index 0 is transparent on the BG)
    GX_RGB(10, 10, 11), // 1: fg, default: dark grey
    GX_RGB(20, 20, 21), // 2: shadow, default: light grey
    GX_RGB(29, 4, 2), // 3: fg, colour 1: red
    GX_RGB(31, 21, 23), // 4: shadow, colour 1: pink
    GX_RGB(0, 14, 31), // 5: fg, colour 2: blue
    GX_RGB(15, 23, 29), // 6: shadow, colour 2: light blue
    GX_RGB(0, 0, 0), // 7: fg, colour 3: black
    GX_RGB(0, 0, 0), // 8: shadow, colour 3: black
    GX_RGB(0, 0, 0), // 9: fg, colour 4: black
    GX_RGB(0, 0, 0), // 10: shadow, colour 4: black
    GX_RGB(31, 31, 31), // 11: fg, colour 5: white
    GX_RGB(31, 23, 24), // 12: shadow, colour 5: pink
    GX_RGB(27, 27, 27), // 13: fg, colour 6: light grey
    GX_RGB(18, 26, 31), // 14: shadow, colour 6: light blue
    GX_RGB(31, 31, 31), // 15: bg: white
};

// BG palette slot of the battle message window's text (window 0's palette)
#define TEXTBOX_TEXT_PALETTE_SLOT 11
// BG palette slot of the scroll cursor / wait dial (was the frame's slot)
#define TEXTBOX_CURSOR_PALETTE_SLOT 10
// BG palette slot of the level-up stat window's text (windows[1]'s palette).
// No battle background tilemap references slots 14-15, so the stat window's
// classic palette lives here without disturbing the message box (slot 11) or
// the background, and nothing re-applies it per frame.
#define TEXTBOX_STAT_TEXT_PALETTE_SLOT 14
// Char tile for the scroll cursor / wait dial's resting background: just past
// the message window's own tiles (31-138), which nothing else uses. The
// cursor rect's resting state must be this solid dark tile, not the frame
// tiles (BG1's char memory is shared with the stage, so those hold stage
// tiles and are rewritten by the stage).
#define TEXTBOX_CURSOR_BG_TILE 139
// Char tiles the printer / wait dial write into the cursor rect for the
// resting state (the frame tiles) and for the active arrow/dial. Update
// reasserts the dark tile only when the rect holds the resting tiles, so
// the arrow/dial keeps working.
#define TEXTBOX_CURSOR_RESTING_TILE_1 11
#define TEXTBOX_CURSOR_RESTING_TILE_2 12

static BattleSystem *sTextboxBattleSys;
static BOOL sTextboxSuspended;
static BOOL sFramelessCursor;

static void Gen5Strip_Setup(BattleSystem *battleSys);
static void Gen5Strip_Update(void);

static void WriteRestBlend(void)
{
    G2_SetBlendAlpha(TEXTBOX_BLEND_FIRST, TEXTBOX_BLEND_SECOND, TEXTBOX_BLEND_EVA, TEXTBOX_BLEND_EVB);
}

void BattleTextbox_Init(BattleSystem *battleSys)
{
    sTextboxBattleSys = battleSys;
    sTextboxSuspended = FALSE;
    sFramelessCursor = FALSE;
    Gen5Strip_Setup(battleSys);
}

static void ReassertCursorRect(Window *window)
{
    // The printer and the wait dial rewrite the cursor rect when the
    // arrow/dial is active, and clear it to the (shared, stage-owned) frame
    // tiles when they finish. The cleared state would leave the rect
    // transparent (the scene shows through as a seam), so put the dedicated
    // dark tile back whenever the rect holds the resting tiles. The
    // arrow/dial tiles (19-22) are left alone.
    u8 bgLayer = Window_GetBgLayer(window);
    u16 *tilemap = Bg_GetTilemapBuffer(window->bgConfig, bgLayer);
    u8 screenSize;
    u8 widthTiles;
    u8 x;
    u8 y;
    u16 entry;

    if (tilemap == NULL) {
        return;
    }

    screenSize = window->bgConfig->bgs[bgLayer].screenSize;

    if (screenSize == BG_SCREEN_SIZE_256x256 || screenSize == BG_SCREEN_SIZE_256x512) {
        widthTiles = 32;
    } else {
        widthTiles = 64;
    }

    x = Window_GetXPos(window) + Window_GetWidth(window) + 1;
    y = Window_GetYPos(window) + 2;
    entry = tilemap[y * widthTiles + x] & 0x3FF;

    if (entry != 0 && entry != TEXTBOX_CURSOR_RESTING_TILE_1 && entry != TEXTBOX_CURSOR_RESTING_TILE_2) {
        // The dark tile itself, or the arrow/dial tiles: leave alone.
        return;
    }

    Bg_FillTilemapRect(window->bgConfig,
        bgLayer,
        TEXTBOX_CURSOR_BG_TILE,
        x,
        y,
        2,
        2,
        TEXTBOX_CURSOR_PALETTE_SLOT);
    Bg_CopyTilemapBufferToVRAM(window->bgConfig, bgLayer);
}

void BattleTextbox_Update(void)
{
    Window *window;
    u16 bldcnt;
    u16 mode;
    u16 first;

    if (sTextboxBattleSys == NULL || sTextboxSuspended) {
        return;
    }

    if (BattleTextbox_IsGen5Strip()) {
        Gen5Strip_Update();
        return;
    }

    // In wide pixel mode, the authentic Platinum frame and battle HUD stay
    // crisp and opaque on BG1 (no translucent BW2 dark-panel alpha blend).
    if (BattleHud_IsWidePixelMode()) {
        return;
    }

    // The window is removed while the Pokedex, the naming screen or battle
    // teardown owns BG1: the box is not up, so its blend is not written.
    window = BattleSystem_GetWindow(sTextboxBattleSys, 0);

    if (window == NULL || window->bgConfig == NULL) {
        return;
    }

    // Only the frameless window loads the dark tile. A fresh classic
    // battle uses the Platinum frame and needs its right border intact.
    if (sFramelessCursor) {
        ReassertCursorRect(window);
    }

    bldcnt = reg_G2_BLDCNT;
    mode = bldcnt & TEXTBOX_BLDCNT_MODE_MASK;

    if (mode == 0) {
        // Blending off: the idle state every effect ends in.
        WriteRestBlend();
        return;
    }

    if (mode != TEXTBOX_BLDCNT_MODE_ALPHA) {
        // A brightness flash (the Mega pulse, a screen flash): leave it alone.
        return;
    }

    first = bldcnt & TEXTBOX_BLDCNT_FIRST_MASK;

    if (first == 0) {
        // No first target: only the known idle blend is taken over. The idle
        // 8/8 over every plane is what the anim system and the Totem aura
        // leave behind, and it already keeps BG0 as a second target, so the
        // 3D layer's per-pixel alpha works under it.
        if (((bldcnt >> TEXTBOX_BLDCNT_SECOND_SHIFT) & TEXTBOX_BLDCNT_SECOND_MASK) == TEXTBOX_IDLE_SECOND_ALL
            && (reg_G2_BLDALPHA & 0xFF) == TEXTBOX_IDLE_EVA
            && ((reg_G2_BLDALPHA >> 8) & 0xFF) == TEXTBOX_IDLE_EVB) {
            WriteRestBlend();
        }

        return;
    }

    if (first == TEXTBOX_BLEND_FIRST) {
        // The box's own blend, but the stage fade trims its second targets
        // when it finishes (battle_stage.c UpdateFadeBlend), and other
        // writers can drift its coefficients: put the whole rest blend back.
        WriteRestBlend();
    }

    // Any other first target (a move animation, a stat change, an effect BG
    // swap) owns the registers: leave it alone until it ends.
}

void BattleTextbox_Suspend(void)
{
    sTextboxSuspended = TRUE;
    Gen5Strip_Setup(NULL);
}

void BattleTextbox_Resume(void)
{
    sTextboxSuspended = FALSE;
    Gen5Strip_Setup(sTextboxBattleSys);
}

void BattleTextbox_LoadCursorPalette(PaletteData *paletteSys)
{
    PaletteData_LoadBuffer(paletteSys, sBattleTextboxCursorPalette, PLTTBUF_MAIN_BG, TEXTBOX_CURSOR_PALETTE_SLOT * 16, sizeof(sBattleTextboxCursorPalette));
}

void BattleTextbox_LoadTextPalette(PaletteData *paletteSys)
{
    PaletteData_LoadBuffer(paletteSys, sBattleTextboxTextPalette, PLTTBUF_MAIN_BG, TEXTBOX_TEXT_PALETTE_SLOT * 16, sizeof(sBattleTextboxTextPalette));
}

void BattleTextbox_LoadClassicTextPalette(PaletteData *paletteSys)
{
    PaletteData_LoadBuffer(paletteSys, sBattleTextboxClassicTextPalette, PLTTBUF_MAIN_BG, TEXTBOX_STAT_TEXT_PALETTE_SLOT * 16, sizeof(sBattleTextboxClassicTextPalette));
}

void BattleTextbox_DrawMessageWindow(Window *window)
{
    sFramelessCursor = TRUE;
    // The scroll cursor / wait dial sits in a 2x2 rect at the window's right
    // edge. Give it the cursor palette and a dedicated solid dark tile:
    // tile 139, just past the window's own tiles (31-138), which nothing else
    // uses. The frame tiles 10/11 (char tiles 11/12) must NOT be overwritten:
    // BG1's char memory is shared with the stage, so those slots hold stage
    // tiles and get rewritten by the stage (a write there corrupts the
    // background and is lost anyway). The frame itself is not drawn.
    //
    // The printer and the wait dial rewrite this rect when the arrow/dial is
    // active (arrow/dial tiles 19-22); Update puts the dark tile back when
    // they clear it to the frame tiles (the resting state).
    {
        u8 darkTile[TILE_SIZE_4BPP];
        u32 i;

        for (i = 0; i < sizeof(darkTile); i++) {
            darkTile[i] = 0xFF;
        }

        Bg_LoadTiles(window->bgConfig, Window_GetBgLayer(window), darkTile, sizeof(darkTile), TEXTBOX_CURSOR_BG_TILE);
    }
    Bg_FillTilemapRect(window->bgConfig,
        Window_GetBgLayer(window),
        TEXTBOX_CURSOR_BG_TILE,
        Window_GetXPos(window) + Window_GetWidth(window) + 1,
        Window_GetYPos(window) + 2,
        2,
        2,
        TEXTBOX_CURSOR_PALETTE_SLOT);
    Window_DrawMessageBoxWithoutFrame(window, 1);
}

// ---------------------------------------------------------------------------
// Gen 5 (BW2) message strip for the 3D scene and the wide HD HUD
// ---------------------------------------------------------------------------
//
// Measured on battle.gif (BW2, 2x DS): the message box is a full-width strip from
// y 147 to y 188 with no frame. Its body is the scene at 7/16 over black (BW2's
// BtlvScuWinFade rest blend, EVA 31 / EVB 7, btlv_scu.c:2290), with a light line at
// y 148 (and a fainter one at y 149) and the mirror pair at y 187/186. The text is
// the Platinum message font, white with a grey shadow that the blend lifts to a
// pale tint, at x 8 / cap top y 155 (window 0 at tile (1, 19)). It fades in over a
// few frames when a message starts and fades out when the next action begins.
//
// BG1 holds the strip (rows 18-23, all 43 columns), window 0 (27x4 at (1, 19)) and
// the scroll cursor. The whole of BG1 is the blend's first target, so white text
// saturates back to white while the black fill lets the scene through.
//
// A pixel-art command/move/target menu also lives on BG1 (battle_hud.c). Blending
// would wash it out, so while one is up (and while another effect owns the blend
// registers) the strip switches to an opaque palette that approximates the blended
// look, and it leaves the menu's tile rect alone (the strip ends at the menu).

#define STRIP_ROW_TOP        18
#define STRIP_ROW_BOTTOM     23
// Layout A (battle_gen5_layout.h): the strip runs along the whole bottom band (43 columns; the
// last 2 px are past the 342 px canvas). While a menu is up it ends where the corner menu
// starts (StripInMenu), so the band reads as message box | command grid.
#define STRIP_COLS           ((GEN5_LAYOUT_CANVAS_W + 7) / 8)
#define STRIP_TOP_BLANK_ROWS 3 // STRIP_TILE_TOP's transparent rows: the body starts at y 147
#define STRIP_BOTTOM_BLANK_ROWS 3
#define STRIP_TILE_FILL      139 // just past window 0's tiles (31-138)
#define STRIP_TILE_TOP       140
#define STRIP_TILE_BOTTOM    141
#define STRIP_PALETTE        TEXTBOX_CURSOR_PALETTE_SLOT

#define STRIP_WIN_X          1
#define STRIP_HD_WIN_X       13
#define STRIP_WIN_Y          19
#define STRIP_WIN_W          27
#define STRIP_WIN_H          4
#define STRIP_WIN_BASE_TILE  ((18 + 12) + 1)

#define STRIP_COL_ARROW      1
#define STRIP_COL_SHADOW     2
#define STRIP_COL_DIAL       3
#define STRIP_COL_LINE       4
#define STRIP_COL_LINE_SOFT  5
#define STRIP_COL_FILL       15

#define STRIP_FADE_FRAMES    6
#define STRIP_BLEND_EVA      31
#define STRIP_BLEND_EVB      7
#define STRIP_BLEND_SECOND   (GX_BLEND_PLANEMASK_BG0 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3 | GX_BLEND_PLANEMASK_OBJ | GX_BLEND_PLANEMASK_BD)

// battle_main.c's BattleMain_SyncBdspMessageFrame draws Platinum's PL_WINFRAME around
// window 0 unless the tile two columns left of and one row above the window holds
// frame tile 1 (palette 10). With the window at column 1 that position wraps to
// column 63, row 18 of the 512x256 BG1 map, which is never on screen: keeping the
// frame tile there tells it the frame is already drawn.
#define STRIP_FRAME_GUARD_X  63
#define STRIP_FRAME_GUARD_Y  18
#define STRIP_FRAME_GUARD    (1 | (10 << 12))

enum Gen5StripPalette {
    STRIP_PALETTE_NONE = 0,
    STRIP_PALETTE_BLEND,
    STRIP_PALETTE_OPAQUE,
};

typedef struct Gen5Strip {
    BOOL message; // a message is in window 0 and should be shown
    BOOL hideRequested;
    BOOL drawn; // strip tiles are in the BG1 tilemap
    BOOL blendOwned; // we wrote the BG1 blend
    BOOL tilesLoaded;
    u8 printerID;
    int fade; // 0 (hidden) .. STRIP_FADE_FRAMES (fully in)
    int paletteMode;
    BOOL hasMenuRect;
    u8 menuX, menuY, menuW, menuH;
} Gen5Strip;

static Gen5Strip sStrip;

// FIGHT menu info (battle_hud.c's compact corner HUD): the highlighted move's type / PP /
// effectiveness printed in window 0 in place of "What will X do?" (Gen 3/4 style); the message
// is put back when the menu closes, unless something else was printed in the meantime.
#define MENU_INFO_BYTES (STRIP_WIN_W * STRIP_WIN_H * TILE_SIZE_4BPP)
static struct {
    BOOL saved; // window 0's message is in pixels[]
    BOOL shown; // window 0 holds the info (shownHash)
    u32 shownHash;
    u8 pixels[MENU_INFO_BYTES];
} sMenuInfo;

// Text palette (slot 11) under the blend. out = min(31, c * 31/16 + scene * 7/16):
// colours are about half their target so they land near it after the blend, white
// saturates, the grey shadow (7) comes out as a pale tint of the scene like BW2's.
static const u16 sStripTextPaletteBlend[16] = {
    GX_RGB(0, 0, 0), // 0: transparent
    GX_RGB(31, 31, 31), // 1: fg: white
    GX_RGB(7, 7, 7), // 2: shadow
    GX_RGB(16, 5, 4), // 3: fg, colour 1: red
    GX_RGB(6, 1, 1), // 4: shadow, colour 1
    GX_RGB(4, 9, 16), // 5: fg, colour 2: blue
    GX_RGB(1, 3, 7), // 6: shadow, colour 2
    GX_RGB(5, 13, 5), // 7: fg, colour 3: green
    GX_RGB(1, 4, 1), // 8: shadow, colour 3
    GX_RGB(15, 13, 13), // 9: fg, colour 4: pale
    GX_RGB(4, 3, 3), // 10: shadow, colour 4
    GX_RGB(31, 31, 31), // 11: fg, colour 5: white
    GX_RGB(4, 2, 3), // 12: shadow, colour 5
    GX_RGB(14, 14, 14), // 13: fg, colour 6: light grey
    GX_RGB(2, 4, 6), // 14: shadow, colour 6
    GX_RGB(0, 0, 0), // 15: bg: the strip fill (black: the scene shows at 7/16)
};

// Text palette (slot 11) when the strip cannot blend: a dark teal close to what the
// blended strip looks like over the arena's grass.
static const u16 sStripTextPaletteOpaque[16] = {
    GX_RGB(0, 0, 0),
    GX_RGB(31, 31, 31),
    GX_RGB(9, 12, 11),
    GX_RGB(31, 10, 8),
    GX_RGB(10, 2, 2),
    GX_RGB(8, 18, 31),
    GX_RGB(1, 5, 12),
    GX_RGB(10, 26, 10),
    GX_RGB(2, 8, 2),
    GX_RGB(30, 26, 26),
    GX_RGB(8, 6, 6),
    GX_RGB(31, 31, 31),
    GX_RGB(8, 4, 6),
    GX_RGB(27, 27, 27),
    GX_RGB(4, 8, 12),
    GX_RGB(2, 6, 5),
};

// Strip tiles + scroll cursor palette (slot 10), blended and opaque.
static const u16 sStripPaletteBlend[16] = {
    GX_RGB(0, 0, 0),
    GX_RGB(31, 31, 31), // 1: cursor arrow
    GX_RGB(7, 7, 7), // 2: cursor shadow
    GX_RGB(10, 10, 11), // 3: wait dial shading
    GX_RGB(4, 4, 4), // 4: edge line
    GX_RGB(1, 1, 1), // 5: soft edge line
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0),
    GX_RGB(0, 0, 0), // 15: fill
};

static const u16 sStripPaletteOpaque[16] = {
    GX_RGB(0, 0, 0),
    GX_RGB(31, 31, 31),
    GX_RGB(9, 12, 11),
    GX_RGB(18, 20, 20),
    GX_RGB(10, 14, 13),
    GX_RGB(5, 9, 8),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
    GX_RGB(2, 6, 5),
};

BOOL BattleTextbox_IsGen5Strip(void)
{
#ifdef SDK_PORT
    // The HD overlay also runs when the optional Gen 5 stage is absent.
    // Give its dialogue the same single owner, including the cursor tiles.
    return SIM_Battle3D_IsEnabled() || BattleHud_IsHdMode();
#else
    return FALSE;
#endif
}

static u32 StripTilemapIndex(const Background *bg, u32 x, u32 y)
{
    if (bg->screenSize == BG_SCREEN_SIZE_256x256 || bg->screenSize == BG_SCREEN_SIZE_256x512) {
        return (y * 32) + (x & 0x1F);
    }
    return ((y & 0x20) * 64) + ((x & 0x20) * 32) + ((y & 0x1F) * 32) + (x & 0x1F);
}

static u16 StripGetEntry(BgConfig *bgConfig, u32 x, u32 y)
{
    u16 *tilemap = Bg_GetTilemapBuffer(bgConfig, BG_LAYER_MAIN_1);

    if (tilemap == NULL) {
        return 0;
    }
    return tilemap[StripTilemapIndex(&bgConfig->bgs[BG_LAYER_MAIN_1], x, y)];
}

static BOOL StripInMenu(u32 x, u32 y)
{
    return sStrip.hasMenuRect
        && x >= sStrip.menuX && x < (u32)sStrip.menuX + sStrip.menuW
        && y >= sStrip.menuY && y < (u32)sStrip.menuY + sStrip.menuH;
}

static void StripPut(BgConfig *bgConfig, u16 tile, u32 x, u32 y, u8 palette)
{
    if (!StripInMenu(x, y)) {
        Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, tile, (u8)x, (u8)y, 1, 1, palette);
    }
}

static void StripLoadTiles(BgConfig *bgConfig)
{
    // 4bpp, low nibble = left pixel. Rows of the top tile (y 144-151): 3 clear rows,
    // the strip's first body row (y 147), the edge line (148), the soft line (149),
    // body. The bottom tile (y 184-191) mirrors it: body, body, soft line (186),
    // edge line (187), body (188), 3 clear rows.
    static const u8 topRows[8] = { 0, 0, 0, STRIP_COL_FILL, STRIP_COL_LINE, STRIP_COL_LINE_SOFT, STRIP_COL_FILL, STRIP_COL_FILL };
    static const u8 bottomRows[8] = { STRIP_COL_FILL, STRIP_COL_FILL, STRIP_COL_LINE_SOFT, STRIP_COL_LINE, STRIP_COL_FILL, 0, 0, 0 };
    u8 tiles[3][TILE_SIZE_4BPP];
    int row, i;

    for (row = 0; row < 8; row++) {
        for (i = 0; i < 4; i++) {
            tiles[0][row * 4 + i] = (u8)(STRIP_COL_FILL | (STRIP_COL_FILL << 4));
            tiles[1][row * 4 + i] = (u8)(topRows[row] | (topRows[row] << 4));
            tiles[2][row * 4 + i] = (u8)(bottomRows[row] | (bottomRows[row] << 4));
        }
    }

    Bg_LoadTiles(bgConfig, BG_LAYER_MAIN_1, tiles, sizeof(tiles), STRIP_TILE_FILL);
    sStrip.tilesLoaded = TRUE;
}

static void StripSetPalette(int mode)
{
    PaletteData *paletteData;
    const u16 *text;
    const u16 *strip;
    const u16 *current;

    if (sTextboxBattleSys == NULL) {
        return;
    }
    paletteData = BattleSystem_GetPaletteData(sTextboxBattleSys);
    if (paletteData == NULL) {
        return;
    }
    text = (mode == STRIP_PALETTE_OPAQUE) ? sStripTextPaletteOpaque : sStripTextPaletteBlend;
    strip = (mode == STRIP_PALETTE_OPAQUE) ? sStripPaletteOpaque : sStripPaletteBlend;

    // Compare with the buffer rather than trusting the last mode: other code
    // restores whole BG palette snapshots (move animations, sub-menus).
    current = PaletteData_GetUnfadedBuffer(paletteData, PLTTBUF_MAIN_BG);
    if (current != NULL && sStrip.paletteMode == mode
        && memcmp(current + TEXTBOX_TEXT_PALETTE_SLOT * 16, text, sizeof(sStripTextPaletteBlend)) == 0
        && memcmp(current + STRIP_PALETTE * 16, strip, sizeof(sStripPaletteBlend)) == 0) {
        return;
    }
    PaletteData_LoadBuffer(paletteData, text, PLTTBUF_MAIN_BG, TEXTBOX_TEXT_PALETTE_SLOT * 16, sizeof(sStripTextPaletteBlend));
    PaletteData_LoadBuffer(paletteData, strip, PLTTBUF_MAIN_BG, STRIP_PALETTE * 16, sizeof(sStripPaletteBlend));
    sStrip.paletteMode = mode;
}

static void StripPutGuard(BgConfig *bgConfig)
{
    if (StripGetEntry(bgConfig, STRIP_FRAME_GUARD_X, STRIP_FRAME_GUARD_Y) != STRIP_FRAME_GUARD) {
        Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, STRIP_FRAME_GUARD & 0x3FF,
            STRIP_FRAME_GUARD_X, STRIP_FRAME_GUARD_Y, 1, 1, 10);
    }
}

static void StripDraw(Window *window)
{
    BgConfig *bgConfig = window->bgConfig;
    u32 x, y;
    u32 cursorX = (u32)Window_GetXPos(window) + Window_GetWidth(window) + 1;
    u32 cursorY = (u32)Window_GetYPos(window) + 2;

    if (!sStrip.tilesLoaded) {
        StripLoadTiles(bgConfig);
    }

    for (x = 0; x < STRIP_COLS; x++) {
        StripPut(bgConfig, STRIP_TILE_TOP, x, STRIP_ROW_TOP, STRIP_PALETTE);
        StripPut(bgConfig, STRIP_TILE_BOTTOM, x, STRIP_ROW_BOTTOM, STRIP_PALETTE);
        for (y = STRIP_ROW_TOP + 1; y < STRIP_ROW_BOTTOM; y++) {
            BOOL inWindow = x >= window->tilemapLeft && x < (u32)window->tilemapLeft + window->width
                && y >= window->tilemapTop && y < (u32)window->tilemapTop + window->height;
            BOOL inCursor = x >= cursorX && x < cursorX + 2 && y >= cursorY && y < cursorY + 2;

            if (inWindow) {
                u16 tile = (u16)(window->baseTile + (y - window->tilemapTop) * window->width + (x - window->tilemapLeft));
                StripPut(bgConfig, tile, x, y, window->palette);
            } else if (inCursor) {
                u16 entry = StripGetEntry(bgConfig, x, y) & 0x3FF;
                // Keep the scroll arrow / wait dial tiles the printer wrote.
                if (entry == 0 || entry == STRIP_TILE_FILL || entry == TEXTBOX_CURSOR_RESTING_TILE_1 || entry == TEXTBOX_CURSOR_RESTING_TILE_2) {
                    StripPut(bgConfig, STRIP_TILE_FILL, x, y, STRIP_PALETTE);
                }
            } else {
                StripPut(bgConfig, STRIP_TILE_FILL, x, y, STRIP_PALETTE);
            }
        }
    }

    StripPutGuard(bgConfig);
    Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
    sStrip.drawn = TRUE;
}

static void StripClear(BgConfig *bgConfig)
{
    u32 x, y;

    for (y = STRIP_ROW_TOP; y <= STRIP_ROW_BOTTOM; y++) {
        for (x = 0; x < STRIP_COLS; x++) {
            StripPut(bgConfig, 0, x, y, STRIP_PALETTE);
        }
    }
    StripPutGuard(bgConfig);
    Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
    sStrip.drawn = FALSE;
}

// The strip is intact when its fill, its edge and window 0's first tile are in place.
static BOOL StripIsIntact(Window *window)
{
    BgConfig *bgConfig = window->bgConfig;
    u16 winEntry = (u16)(window->baseTile | (window->palette << 12));
    u16 fillEntry = (u16)(STRIP_TILE_FILL | (STRIP_PALETTE << 12));

    if (!StripInMenu(0, STRIP_ROW_TOP + 1) && StripGetEntry(bgConfig, 0, STRIP_ROW_TOP + 1) != fillEntry) {
        return FALSE;
    }
    if (!StripInMenu(0, STRIP_ROW_TOP) && StripGetEntry(bgConfig, 0, STRIP_ROW_TOP) != (u16)(STRIP_TILE_TOP | (STRIP_PALETTE << 12))) {
        return FALSE;
    }
    if (!StripInMenu(window->tilemapLeft, window->tilemapTop)
        && StripGetEntry(bgConfig, window->tilemapLeft, window->tilemapTop) != winEntry) {
        return FALSE;
    }
    return TRUE;
}

// Any trace of the strip or window 0 left on BG1 while it should be hidden: the
// printer re-puts window 0 into the tilemap on every character it prints.
static BOOL StripHasLeftovers(Window *window)
{
    BgConfig *bgConfig = window->bgConfig;

    if (!StripInMenu(window->tilemapLeft, window->tilemapTop)
        && (StripGetEntry(bgConfig, window->tilemapLeft, window->tilemapTop) & 0x3FF) != 0) {
        return TRUE;
    }
    if (!StripInMenu(0, STRIP_ROW_TOP + 1) && (StripGetEntry(bgConfig, 0, STRIP_ROW_TOP + 1) & 0x3FF) != 0) {
        return TRUE;
    }
    return FALSE;
}

static BOOL StripWindowIsBlank(const Window *window)
{
    const u8 *px = (const u8 *)window->pixels;
    u32 total, i;
    u8 fill;

    if (px == NULL) {
        return TRUE;
    }
    total = (u32)window->width * window->height * TILE_SIZE_4BPP;
    fill = px[0];
    if (fill != 0xFF && fill != 0x00) {
        return FALSE;
    }
    for (i = 1; i < total; i++) {
        if (px[i] != fill) {
            return FALSE;
        }
    }
    return TRUE;
}

// Who owns BLDCNT/BLDALPHA: TRUE when the strip may (re)write its blend.
static BOOL StripCanBlend(void)
{
    u16 bldcnt = reg_G2_BLDCNT;
    u16 mode = bldcnt & TEXTBOX_BLDCNT_MODE_MASK;
    u16 first = bldcnt & TEXTBOX_BLDCNT_FIRST_MASK;

    if (mode == 0) {
        return TRUE; // blending off (only 2nd targets the stage fade may have added)
    }
    if (mode != TEXTBOX_BLDCNT_MODE_ALPHA) {
        return FALSE; // a brightness flash
    }
    if (first == TEXTBOX_BLEND_FIRST) {
        return TRUE; // ours
    }
    if (first == 0
        && ((bldcnt >> TEXTBOX_BLDCNT_SECOND_SHIFT) & TEXTBOX_BLDCNT_SECOND_MASK) == TEXTBOX_IDLE_SECOND_ALL
        && (reg_G2_BLDALPHA & 0xFF) == TEXTBOX_IDLE_EVA
        && ((reg_G2_BLDALPHA >> 8) & 0xFF) == TEXTBOX_IDLE_EVB) {
        return TRUE; // the anim system's / Totem aura's idle blend
    }
    return FALSE;
}

static void StripApplyHealthboxAlpha(void)
{
    // Keep 2nd target = BG0..BD + BLDALPHA(11, 5) with 1st target = NONE so GX_OAM_MODE_XLU
    // Gen 5 healthboxes stay smoothly translucent (~69% opaque / 31% see-through) over the 3D
    // battle scene even while BG1 (command menu buttons) stays 100% opaque.
    if (SIM_Battle3D_Gen5Enabled() && StripCanBlend()) {
        G2_SetBlendAlpha(GX_BLEND_PLANEMASK_NONE, STRIP_BLEND_SECOND, 11, 5);
    }
}

static void StripReleaseBlend(void)
{
    if (sStrip.blendOwned) {
        if ((reg_G2_BLDCNT & TEXTBOX_BLDCNT_FIRST_MASK) == TEXTBOX_BLEND_FIRST
            && (reg_G2_BLDCNT & TEXTBOX_BLDCNT_MODE_MASK) == TEXTBOX_BLDCNT_MODE_ALPHA) {
            G2_BlendNone();
        }
        sStrip.blendOwned = FALSE;
    }
    StripApplyHealthboxAlpha();
}

static BOOL StripAnimActive(void)
{
    BattleAnimSystem *animSys = BattleSystem_GetBattleAnimSystem(sTextboxBattleSys);

    return (animSys != NULL && BattleAnimSystem_IsMoveActive(animSys)) ? TRUE : FALSE;
}

static void Gen5Strip_Setup(BattleSystem *battleSys)
{
    Window *window;
    BgConfig *bgConfig;
    int textX;

    // Leaving the battle screen (Pokedex entry, teardown) or coming back: give the
    // blend registers up before forgetting that we own them.
    StripReleaseBlend();
    memset(&sStrip, 0, sizeof(sStrip));
    memset(&sMenuInfo, 0, sizeof(sMenuInfo));
    sStrip.printerID = MAX_TEXT_PRINTERS;

    if (battleSys == NULL || !BattleTextbox_IsGen5Strip()) {
        return;
    }

    window = BattleSystem_GetWindow(battleSys, 0);
    if (window == NULL || window->bgConfig == NULL) {
        return;
    }
    bgConfig = window->bgConfig;

    // Keep all 27 text tiles. In the original arena the HD health cards
    // occupy x=4..101, so start the text at x=104 alongside the cards.
    // The Gen 5 scene keeps its original x=8 inset.
    textX = SIM_Battle3D_IsEnabled() ? STRIP_WIN_X : STRIP_HD_WIN_X;
    if (window->tilemapLeft != textX || window->tilemapTop != STRIP_WIN_Y
        || window->width != STRIP_WIN_W || window->height != STRIP_WIN_H) {
        Window_Remove(window);
        Window_Add(bgConfig, window, BG_LAYER_MAIN_1, textX, STRIP_WIN_Y, STRIP_WIN_W, STRIP_WIN_H, TEXTBOX_TEXT_PALETTE_SLOT, STRIP_WIN_BASE_TILE);
        Window_FillTilemap(window, 0xFF);
    }

    StripLoadTiles(bgConfig);
    StripSetPalette(STRIP_PALETTE_BLEND);
    StripClear(bgConfig);
}

void BattleTextbox_OnMessagePrint(u8 printerID)
{
    if (!BattleTextbox_IsGen5Strip() || sTextboxSuspended) {
        return;
    }
    sStrip.message = TRUE;
    sStrip.hideRequested = FALSE;
    sStrip.printerID = printerID;
}

void BattleTextbox_HideStrip(void)
{
    if (!BattleTextbox_IsGen5Strip()) {
        return;
    }
    sStrip.hideRequested = TRUE;
}

BOOL BattleTextbox_IsStripVisible(void)
{
    return (BattleTextbox_IsGen5Strip() && sStrip.fade > 0) ? TRUE : FALSE;
}

void BattleTextbox_SetMenuRect(u8 x, u8 y, u8 w, u8 h)
{
    if (sStrip.hasMenuRect && sStrip.menuX == x && sStrip.menuY == y && sStrip.menuW == w && sStrip.menuH == h) {
        return;
    }
    sStrip.hasMenuRect = TRUE;
    sStrip.menuX = x;
    sStrip.menuY = y;
    sStrip.menuW = w;
    sStrip.menuH = h;
    sStrip.drawn = FALSE; // redraw around the new rect
}

void BattleTextbox_ClearMenuRect(void)
{
    if (!sStrip.hasMenuRect) {
        return;
    }
    sStrip.hasMenuRect = FALSE;
    sStrip.drawn = FALSE; // fill the strip back in where the menu was
}

static void Gen5Strip_Update(void)
{
    Window *window = BattleSystem_GetWindow(sTextboxBattleSys, 0);
    BOOL printing;
    BOOL show;
    BOOL opaque;

    if (window == NULL || window->bgConfig == NULL) {
        return;
    }

    printing = (sStrip.printerID < MAX_TEXT_PRINTERS && Text_IsPrinterActive(sStrip.printerID)) ? TRUE : FALSE;

    // The 2D HD menu uses the full lower band. A yes/no prompt still needs
    // its question, and the Gen 5 corner menu shares the strip as usual.
    if (!SIM_Battle3D_IsEnabled() && BattleHud_IsWindowVisible()) {
        sStrip.message = FALSE;
        sStrip.fade = 0;
    }

    // BtlIOCmd_ClearMessageBox (and the Mega cut-in) wipe window 0: nothing to show.
    if (sStrip.message && !printing && StripWindowIsBlank(window)) {
        sStrip.message = FALSE;
    }

    // BW2 takes the box away while a move animation plays; a message that has
    // finished printing does not come back afterwards.
    if (StripAnimActive()) {
        if (!printing) {
            sStrip.message = FALSE;
        }
        show = FALSE;
    } else if (sStrip.hideRequested) {
        // The next action began (send-out throw): fade out once the message has
        // finished printing (a new message cancels the request).
        if (!printing) {
            sStrip.message = FALSE;
            sStrip.hideRequested = FALSE;
        }
        show = sStrip.message;
    } else {
        show = sStrip.message;
    }

    if (show) {
        if (sStrip.fade < STRIP_FADE_FRAMES) {
            sStrip.fade++;
        }
    } else if (sStrip.fade > 0) {
        sStrip.fade--;
    }

    if (sStrip.fade == 0) {
        StripReleaseBlend();
        if (sStrip.drawn || StripHasLeftovers(window)) {
            StripClear(window->bgConfig);
        } else {
            StripPutGuard(window->bgConfig);
        }
        return;
    }

    if (!sStrip.drawn || !StripIsIntact(window)) {
        StripDraw(window);
    } else {
        StripPutGuard(window->bgConfig);
        // The cursor rect falls back to the frame's resting tiles after the arrow.
        {
            u32 cx = (u32)Window_GetXPos(window) + Window_GetWidth(window) + 1;
            u32 cy = (u32)Window_GetYPos(window) + 2;
            u16 entry = StripGetEntry(window->bgConfig, cx, cy) & 0x3FF;

            if (!StripInMenu(cx, cy) && (entry == 0 || entry == TEXTBOX_CURSOR_RESTING_TILE_1 || entry == TEXTBOX_CURSOR_RESTING_TILE_2)) {
                StripDraw(window);
            }
        }
    }

    opaque = sStrip.hasMenuRect || !StripCanBlend();

    if (opaque) {
        if (sStrip.hasMenuRect) {
            StripReleaseBlend();
        } else {
            sStrip.blendOwned = FALSE;
        }
        StripSetPalette(STRIP_PALETTE_OPAQUE);
        return;
    }

    StripSetPalette(STRIP_PALETTE_BLEND);
    G2_SetBlendAlpha(TEXTBOX_BLEND_FIRST, STRIP_BLEND_SECOND,
        (STRIP_BLEND_EVA * sStrip.fade) / STRIP_FADE_FRAMES,
        16 - ((16 - STRIP_BLEND_EVB) * sStrip.fade) / STRIP_FADE_FRAMES);
    sStrip.blendOwned = TRUE;
}

void BattleTextbox_GetStripDebug(int *fade, int *fadeMax, BOOL *message, BOOL *menuRect, int *rowTop, int *rowBottom)
{
    *fade = BattleTextbox_IsGen5Strip() ? sStrip.fade : 0;
    *fadeMax = STRIP_FADE_FRAMES;
    *message = sStrip.message;
    *menuRect = sStrip.hasMenuRect;
    *rowTop = STRIP_ROW_TOP;
    *rowBottom = STRIP_ROW_BOTTOM;
}

void BattleTextbox_GetStripRect(int *x, int *y, int *w, int *h)
{
    *x = 0;
    *y = STRIP_ROW_TOP * 8 + STRIP_TOP_BLANK_ROWS;
    *w = (STRIP_COLS * 8 > GEN5_LAYOUT_CANVAS_W) ? GEN5_LAYOUT_CANVAS_W : STRIP_COLS * 8;
    *h = (STRIP_ROW_BOTTOM - STRIP_ROW_TOP + 1) * 8 - STRIP_TOP_BLANK_ROWS - STRIP_BOTTOM_BLANK_ROWS;
}

static u32 MenuInfoHash(const Window *window)
{
    const u8 *px = (const u8 *)window->pixels;
    u32 h = 2166136261u, i;

    for (i = 0; i < MENU_INFO_BYTES; i++) {
        h = (h ^ px[i]) * 16777619u;
    }
    return h;
}

static Window *MenuInfoWindow(void)
{
    Window *window;

    if (sTextboxBattleSys == NULL || !BattleTextbox_IsGen5Strip()) {
        return NULL;
    }
    window = BattleSystem_GetWindow(sTextboxBattleSys, 0);
    if (window == NULL || window->bgConfig == NULL || window->pixels == NULL
        || (u32)window->width * window->height * TILE_SIZE_4BPP != MENU_INFO_BYTES) {
        return NULL;
    }
    return window;
}

Window *BattleTextbox_BeginMenuInfo(void)
{
    Window *window = MenuInfoWindow();

    if (window == NULL || (sStrip.printerID < MAX_TEXT_PRINTERS && Text_IsPrinterActive(sStrip.printerID))) {
        return NULL;
    }
    if (sMenuInfo.shown && MenuInfoHash(window) != sMenuInfo.shownHash) {
        // a message was printed over the info: that is the message to put back now
        sMenuInfo.shown = FALSE;
        sMenuInfo.saved = FALSE;
    }
    if (!sMenuInfo.saved) {
        memcpy(sMenuInfo.pixels, window->pixels, MENU_INFO_BYTES);
        sMenuInfo.saved = TRUE;
    }
    Window_FillTilemap(window, 0xFF);
    return window;
}

void BattleTextbox_EndMenuInfo(void)
{
    Window *window = MenuInfoWindow();

    if (window == NULL || !sMenuInfo.saved) {
        return;
    }
    sMenuInfo.shown = TRUE;
    sMenuInfo.shownHash = MenuInfoHash(window);
    Window_ScheduleCopyToVRAM(window);
}

void BattleTextbox_ClearMenuInfo(void)
{
    Window *window = MenuInfoWindow();

    if (window != NULL && sMenuInfo.shown && sMenuInfo.saved && MenuInfoHash(window) == sMenuInfo.shownHash) {
        memcpy(window->pixels, sMenuInfo.pixels, MENU_INFO_BYTES);
        Window_ScheduleCopyToVRAM(window);
    }
    sMenuInfo.shown = FALSE;
    sMenuInfo.saved = FALSE;
}

// Text_RenderScreenIndicator draws Platinum's top/bottom screen icon into the last 3 tiles of
// window 0 for the prompts answered on the touch screen; the Gen 5 HUD answers them in the
// corner menu on the same screen, so the icon goes (the prompt texts keep clear of it).
void BattleTextbox_HideScreenIndicator(void)
{
    Window *window = MenuInfoWindow();
    const u8 *px;
    u32 x0, y, x;
    BOOL any = FALSE;

    if (window == NULL || (sStrip.printerID < MAX_TEXT_PRINTERS && Text_IsPrinterActive(sStrip.printerID))) {
        return;
    }
    px = (const u8 *)window->pixels;
    x0 = (u32)(window->width - 3) * 8;
    for (y = 0; y < (u32)window->height * 8 && !any; y++) {
        for (x = x0; x < (u32)window->width * 8; x += 2) {
            u32 tile = (y / 8) * window->width + x / 8;
            if (px[tile * TILE_SIZE_4BPP + (y % 8) * 4 + (x % 8) / 2] != 0xFF) {
                any = TRUE;
                break;
            }
        }
    }
    if (any) {
        Window_FillRectWithColor(window, 0xF, (u16)x0, 0, 24, (u16)(window->height * 8));
        Window_ScheduleCopyToVRAM(window);
    }
}
