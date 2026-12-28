// Battle HUD (lane battlehud): battle menus as buttons on the TOP screen.
// See include/battle/battle_hud.h.
//
// Rendering: one Window on BG_LAYER_MAIN_1 above the message box. The
// panel and buttons are solid tiles (the same trick as the message box's
// scroll-cursor tile in battle_textbox.c: a generated solid 4bpp tile in
// a free BG1 char slot) through the battle text palette (slot 11: dark
// fill index 15, light-grey button index 13, red selection index 3, plus
// red/blue/green label colours). Labels are printed with
// Text_AddPrinterWithParamsAndColor over the button fills, with the type
// colour for move buttons. While the HUD is up, the player's healthboxes
// slide up (HealthBox_OffsetPositionXY) so the button strip never
// overlaps them; they slide back when the menu closes.
//
// Layout is anchored to the main-screen tile grid (32x24), not to pixel
// assumptions about the battlers: strip at tiles y=11..17, message box
// at y=19. In the wide layout the HUD stays inside the centred 4:3 2D
// rect (the main engine cannot draw outside 256x192; the wide margin is
// 3D-only in the composite) and the bottom panel is suppressed.
//
// Gen 5 battles (the 3D scene; layout A, battle_gen5_layout.h): the pixel and HD menus stack
// in the command panel, the right 86 px of the 342 px canvas (PANEL_* below), and the touch /
// click hit tests use the same rects.

#include "battle/battle_gen5_cam.h"
#include "port/mega_cinematic.h"
#include "battle/battle_gen5_dialogue.h"
#include "battle/battle_gen5_layout.h"
#include "battle/battle_hud.h"

#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef SDK_PORT
#include <simulator/sim_headless.h>
#endif

#include "constants/battle.h"
#include "constants/battle/condition.h"
#include "constants/battle/moves.h"
#include "constants/charcode.h"
#include "constants/graphics.h"
#include "constants/narc.h"
#include "generated/pokemon_types.h"

#include "battle/battle_context.h"
#include "battle/battle_display.h"
#include "battle/battle_lib.h"
#include "battle/battle_system.h"
#include "battle/battle_textbox.h"
#include "battle/healthbox.h"
#include "battle/trainer_aura.h"
#include "battle_anim/battle_anim_system.h"
#include "port/sim_battle3d.h"
#include "port/sim_config_prj.h"
#include "port/sim_hud_hd.h"
#include "port/sim_wide.h"

#include "bg_window.h"
#include "message.h"
#include "message_util.h"
#include "move_table.h"
#include "overlay011/move_palettes.h"
#include "palette.h"
#include "party.h"
#include "pokemon.h"
#include "render_window.h"
#include "sprite_system.h"
#include "string_gf.h"
#include "string_template.h"
#include "system.h"
#include "text.h"

#include "res/text/bank/battle_strings.h"

// Menu config indices (sBattleMenuConfigs in battle_subscreen.c).
#define HUD_MENU_IDLE 0
#define HUD_MENU_MOVE 11
#define HUD_MENU_TARGET 12
// 13..17 are the yes/no family; 1..10 the action-menu family.

#define HUD_TILE_X 0
#define HUD_TILE_Y 11
#define HUD_TILE_W 32
#define HUD_TILE_H 7
#define HUD_SOLID_TILE 860 // free BG1 char slot (message win 31-138, cursor 139)
#define HUD_PALETTE 11 // battle text palette slot
#define HUD_HEALTHBOX_LIFT 84

// Native 16:9 wide pixel-art Battle HUD (342x192, 43x24 tiles).
// All menus dock inside the bottom 6-tile bar (y=18..23, 48px tall) using
// BG1 char base 500 (max 43x6 = 258 tiles -> 500..757, well below 1024) and
// dedicated Platinum-harmonized palette slot 15.
#define WIDE_HUD_WIDTH_PX 342
#define WIDE_HUD_BAR_Y 18
#define WIDE_HUD_BAR_H 6
#define WIDE_HUD_BAR_Y_PX (WIDE_HUD_BAR_Y * 8)
#define WIDE_HUD_BAR_H_PX (WIDE_HUD_BAR_H * 8)
#define WIDE_HUD_CHAR_BASE 500
#define WIDE_HUD_PALETTE 15

#define WIDE_HUD_ACTION_X 20
#define WIDE_HUD_ACTION_W 23
#define WIDE_HUD_FULL_X 0
#define WIDE_HUD_FULL_W 43
#define WIDE_HUD_YESNO_X 32
#define WIDE_HUD_YESNO_W 11

// Legacy wide HD HUD (no 3D scene; sim_hud_hd.h): its menus stack in an 80 px column at the
// canvas's right edge. Gen 5 / 3D battles use the compact corner HUD (CG_* below) in both HUD
// styles, pixel and HD.
#define PANEL_INNER_X 259
#define PANEL_BW 80
#define PANEL_CMD_PILL_Y 52
#define PANEL_CMD_PILL_H 18
#define PANEL_CMD_Y 74
#define PANEL_CMD_H 21
#define PANEL_CMD_STEP 23
#define PANEL_TARGET_Y 72
#define PANEL_TARGET_ROW_Y(row, col) (PANEL_TARGET_Y + 4 + (row) * 46 + (col) * 20)
#define PANEL_TARGET_H 18
#define PANEL_TARGET_CANCEL_Y (PANEL_TARGET_Y + 96)
#define PANEL_YESNO_Y 96

// Palette slot 15 indices (4bpp).
#define WHUD_COL_TRANSPARENT 0
#define WHUD_COL_BORDER 1 // dark olive-charcoal border & normal text fg
#define WHUD_COL_TEXT_SHADOW 2 // Platinum light warm-grey text shadow
#define WHUD_COL_MINT_TRIM 3 // mint-sage outer frame trim (matches PL_WINFRAME)
#define WHUD_COL_PANEL_BG 4 // deep olive-sage recessed panel backing
#define WHUD_COL_BTN_FACE 5 // warm DS off-white beveled button face
#define WHUD_COL_BTN_SHADOW 6 // soft warm-grey button bottom/right bevel
#define WHUD_COL_WHITE 7 // pure white bevel highlight & selected text fg
#define WHUD_COL_CRIMSON 8 // FIGHT crimson (Fire/Fighting)
#define WHUD_COL_DARK_SHADOW 9 // deep shadow under white selected text
#define WHUD_COL_CERULEAN 10 // BAG cerulean (Water/Flying/Ice)
#define WHUD_COL_EMERALD 11 // POKeMON emerald (Grass/Bug)
#define WHUD_COL_SLATE 12 // RUN / CANCEL slate (Normal/Steel/Dark)
#define WHUD_COL_MEGA_GOLD 13 // MEGA gold (Electric / active highlight trim)
#define WHUD_COL_VIOLET 14 // Psychic/Poison/Ghost/Dragon/Fairy accent
#define WHUD_COL_AMBER 15 // Ground/Rock / warm selected fill accent

static const u16 sWideHudPalette[16] = {
    GX_RGB(0, 0, 0),    //  0: transparent
    GX_RGB(5, 6, 5),    //  1: dark olive-charcoal border & ink
    GX_RGB(20, 21, 20), //  2: light warm-grey text shadow
    GX_RGB(19, 24, 17), //  3: mint-sage trim matching PL_WINFRAME
    GX_RGB(11, 14, 11), //  4: dark olive-sage panel backing
    GX_RGB(30, 30, 29), //  5: warm DS off-white button face
    GX_RGB(23, 23, 22), //  6: button bottom/right bevel shadow
    GX_RGB(31, 31, 31), //  7: pure white highlight & selected text
    GX_RGB(25, 6, 6),   //  8: FIGHT crimson
    GX_RGB(8, 4, 5),    //  9: deep shadow under white selected text
    GX_RGB(5, 14, 25),  // 10: BAG cerulean
    GX_RGB(5, 18, 9),   // 11: POKeMON emerald
    GX_RGB(10, 12, 15), // 12: RUN / CANCEL slate
    GX_RGB(29, 22, 5),  // 13: MEGA gold
    GX_RGB(16, 8, 22),  // 14: royal violet
    GX_RGB(22, 12, 3),  // 15: warm amber-ochre
};

typedef struct BattleHudState {
    Window window;
    BOOL windowAdded;
    BOOL tilesLoaded;
    BOOL healthboxesLifted;
    BOOL wideModeWindow;
    BOOL bdspModeWindow;
    u8 winX;
    u8 winY;
    u8 winW;
    u8 winH;
    int lastMenu;
    int lastCursorX;
    int lastCursorY;
    int lastMega;
    int lastMoveSlot;
    u16 lastMovePP[4];
    BattleSubscreen *activeSubscreen;
    Window hintWindow; // compact corner HUD: the key hints above the strip
    BOOL hintAdded;
    u32 lastDumpHash;
    BOOL hasDumped;
} BattleHudState;

static BattleHudState sHud;

// Compact corner HUD (Gen 5 / 3D battles), below
static void CgRemoveBand(BgConfig *bgConfig);
static void CgRemoveHints(BgConfig *bgConfig);

BOOL BattleHud_IsEnabled(void)
{
    static int sHeadless = -1;
    const char *env = getenv("SIM_FX_BATTLEHUD");

    if (env != NULL && env[0] != '\0') {
        return env[0] != '0' ? TRUE : FALSE;
    }
    if (sHeadless < 0) {
        const char *headless = getenv("SIM_HEADLESS");
        sHeadless = (headless != NULL && headless[0] != '\0' && headless[0] != '0') ? 1 : 0;
    }
    if (sHeadless) {
        return FALSE;
    }
    return SIM_Config_prj_GetConfig()->battleHud;
}

BOOL BattleHud_IsWidePixelMode(void)
{
#ifdef SDK_PORT
    if (!SIM_Wide_IsWideLayout() || !BattleHud_IsEnabled()) {
        return FALSE;
    }
    if (SIM_Battle3D_IsEnabled()) {
        return TRUE;
    }
    if (!SIM_Headless_Enabled()) {
        return TRUE;
    }
    {
        const char *wideHud = getenv("SIM_FX_WIDE_BATTLEHUD");
        const char *interactive = getenv("SIM_HEADLESS_INTERACTIVE_FX");
        if ((wideHud != NULL && wideHud[0] == '1') || (interactive != NULL && interactive[0] == '1')) {
            return TRUE;
        }
    }
    return FALSE;
#else
    return FALSE;
#endif
}

BOOL BattleHud_IsHdMode(void)
{
#ifdef SDK_PORT
    const char *env;

    if (!SIM_Wide_IsWideLayout() || !BattleHud_IsEnabled()) {
        return FALSE;
    }
    env = getenv("SIM_FX_HUDHD");
    if (!GameHudHD_IsSupported()) {
        if (env != NULL && env[0] == '1') {
            return TRUE;
        }
        return FALSE;
    }
    if (env != NULL && env[0] != '\0') {
        return env[0] != '0' ? TRUE : FALSE;
    }
    if (SIM_Headless_Enabled()) {
        return FALSE;
    }
    return SIM_Config_prj_GetConfig()->battleHudStyleHd ? TRUE : FALSE;
#else
    return FALSE;
#endif
}

void BattleHud_DrawWideMessageFrame(BattleSystem *battleSys)
{
    BgConfig *bgConfig;
    Window *msgWin;

    if (battleSys == NULL) {
        return;
    }
    bgConfig = BattleSystem_GetBgConfig(battleSys);
    if (bgConfig == NULL) {
        return;
    }

    // Authentic Platinum PL_WINFRAME (tiles 1..18, slot 10) spanning 43x6 tiles
    // across x=0..42, y=18..23 around windows[0] (x=2..28, y=19..22).
    // Top border (y = 18):
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 1, 0, 18, 1, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 2, 1, 18, 1, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 3, 2, 18, 38, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 4, 40, 18, 1, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 5, 41, 18, 1, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 6, 42, 18, 1, 1, 10);

    // Middle rows (y = 19..22): left border 0..1, windows[0] 2..28,
    // solid interior tile 9 at 29..39, right border 40..42.
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 7, 0, 19, 1, 4, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 8, 1, 19, 1, 4, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 9, 29, 19, 11, 4, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 10, 40, 19, 1, 4, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 11, 41, 19, 1, 4, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 12, 42, 19, 1, 4, 10);

    // Bottom border (y = 23):
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 13, 0, 23, 1, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 14, 1, 23, 1, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 15, 2, 23, 38, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 16, 40, 23, 1, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 17, 41, 23, 1, 1, 10);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 18, 42, 23, 1, 1, 10);

    msgWin = BattleSystem_GetWindow(battleSys, 0);
    if (msgWin != NULL && msgWin->bgConfig != NULL) {
        Window_PutToTilemap(msgWin);
    }

    Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
}

// Button/panel fills are window-bitmap colours (palette slot 11 indices:
// 15 panel, 13 button, 3 selected), drawn with Window_FillRectWithColor
// before the labels are printed over them.
static void HudFillRect(BattleSubscreen *btlSubscreen, int color, int x, int y, int w, int h)
{
    (void)btlSubscreen;
    Window_FillRectWithColor(&sHud.window, (u8)color, (u16)(x * 8), (u16)(y * 8), (u16)(w * 8), (u16)(h * 8));
}

// Button in tile coords (window-local). selected swaps fill + label colour.
static void HudButton(BattleSubscreen *btlSubscreen, String *label, TextColor normalColor,
    int tx, int ty, int tw, BOOL selected, String *rightLabel)
{
    HudFillRect(btlSubscreen, selected ? 3 : 13, tx, ty, tw, 2);
    {
        TextColor color = selected ? TEXT_COLOR(1, 2, 3) : normalColor;
        Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, label,
            tx * 8 + 6, ty * 8 + 4, 0, color, NULL);
    }
    if (rightLabel != NULL) {
        TextColor color = selected ? TEXT_COLOR(1, 2, 3) : TEXT_COLOR(9, 1, 13);
        int width = Font_CalcStringWidth(FONT_SYSTEM, rightLabel, 0);
        Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, rightLabel,
            (tx + tw) * 8 - 6 - width, ty * 8 + 4, 0, color, NULL);
    }
}

static void HudLiftHealthboxes(BattleSubscreen *btlSubscreen, BOOL lift)
{
    BattleSystem *battleSys = btlSubscreen->battleSys;
    int i, maxBattlers;

    if (BattleHud_IsWidePixelMode()) {
        return; // wide pixel mode keeps player healthboxes docked lower-right
    }
    if (!lift && !sHud.healthboxesLifted) {
        return;
    }
    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    for (i = 0; i < maxBattlers; i++) {
        HealthBox *healthbox;
        if (i % 2 != 0) {
            continue; // enemy side (left) stays put; player side is even
        }
        healthbox = BattleSystem_GetHealthBox(battleSys, i);
        if (healthbox != NULL) {
            if (lift) {
                // The active battler's bob task re-seats its box at the
                // template position every frame; stop it while lifted
                // (the game re-activates it at the next command phase).
                Healthbox_StopBobAnimation(healthbox);
            }
            HealthBox_OffsetPositionXY(healthbox, 0, lift ? -HUD_HEALTHBOX_LIFT : 0);
        }
    }
    sHud.healthboxesLifted = lift;
}

static void HudHideInternal(BattleSubscreen *btlSubscreen)
{
    if (sHud.windowAdded && btlSubscreen != NULL) {
        BgConfig *bgConfig = BattleSystem_GetBgConfig(btlSubscreen->battleSys);
        if (sHud.bdspModeWindow) {
            // compact corner HUD: the band window, the key hints, the strip's move info
            BattleTextbox_ClearMenuInfo();
            CgRemoveHints(bgConfig);
            CgRemoveBand(bgConfig);
            Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
        } else if (sHud.wideModeWindow) {
            Window_FillRectWithColor(&sHud.window, 0, 0, 0, (u16)(sHud.winW * 8), (u16)(sHud.winH * 8));
            Window_Remove(&sHud.window);
            sHud.windowAdded = FALSE;
            sHud.wideModeWindow = FALSE;
            BattleHud_DrawWideMessageFrame(btlSubscreen->battleSys);
        } else {
            // Clear the strip so no panel tiles linger over the scene: wipe
            // the window bitmap to transparent and upload both the char
            // tiles and the tilemap (a tilemap-buffer write alone never
            // reaches VRAM).
            Window_FillRectWithColor(&sHud.window, 0, 0, 0, HUD_TILE_W * 8, HUD_TILE_H * 8);
            Window_ScheduleCopyToVRAM(&sHud.window);
            Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1,
                0, HUD_TILE_X, HUD_TILE_Y, HUD_TILE_W, HUD_TILE_H, HUD_PALETTE);
            Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
            Window_Remove(&sHud.window);
            sHud.windowAdded = FALSE;
        }
    }
    if (sHud.hintAdded && btlSubscreen != NULL) {
        BgConfig *bgConfig = BattleSystem_GetBgConfig(btlSubscreen->battleSys);
        CgRemoveHints(bgConfig);
        Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
    }
    if (btlSubscreen != NULL) {
        BattleTextbox_ClearMenuInfo();
        HudLiftHealthboxes(btlSubscreen, FALSE);
    }
    sHud.lastMenu = -2;
}

void BattleHud_Hide(BattleSubscreen *btlSubscreen)
{
    sHud.activeSubscreen = NULL;
    HudHideInternal(btlSubscreen);
    SIM_Wide_SetMainTouchEnabled(0);
    if (BattleHud_IsEnabled()) {
        int keepDock = (btlSubscreen != NULL && btlSubscreen->activeMenuConfigIndex == 18) ? 1 : 0;
        SIM_Wide_SetBattleTouchNeeded(keepDock);
    }
}

// Confirm in BattleSystem_MenuInput: the panel goes away and the
// healthboxes return, but the wide touch state is left alone (the next
// menu, if any, keeps the bottom panel suppressed; the final hide via
// menu config 0 / subscreen free restores it).
void BattleHud_HideOnConfirm(BattleSubscreen *btlSubscreen)
{
    sHud.activeSubscreen = NULL;
    HudHideInternal(btlSubscreen);
    SIM_Wide_SetMainTouchEnabled(0);
}

static void HudEnsureWindow(BattleSubscreen *btlSubscreen)
{
    if (sHud.windowAdded) {
        return;
    }
    Window_Add(BattleSystem_GetBgConfig(btlSubscreen->battleSys), &sHud.window,
        BG_LAYER_MAIN_1, HUD_TILE_X, HUD_TILE_Y, HUD_TILE_W, HUD_TILE_H, HUD_PALETTE, 600);
    sHud.windowAdded = TRUE;
    sHud.lastMenu = -2;
}

// Move type -> label colour index pair in the text palette (fg index).
static TextColor HudMoveColor(u16 moveID, BOOL selected)
{
    int type;
    int fg;

    if (selected) {
        return TEXT_COLOR(1, 2, 3);
    }
    type = MoveTable_LoadParam(moveID, MOVEATTRIBUTE_TYPE);
    switch (type) {
    case 9: // FIRE
    case 11: // WATER -> blue below, fire red
        fg = 3;
        break;
    default:
        fg = 9;
        break;
    }
    if (type == 11 || type == 2) { // WATER, FLYING-ish blue
        fg = 5;
    } else if (type == 12 || type == 4) { // GRASS, POISON green
        fg = 7;
    }
    return TEXT_COLOR(fg, 1, 13);
}

static void HudDrawAction(BattleSubscreen *btlSubscreen)
{
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    u32 battleType = BattleSystem_GetBattleType(btlSubscreen->battleSys);
    String *fight, *bag, *party, *run;
    int cx = btlSubscreen->cursor.x, cy = btlSubscreen->cursor.y;

    if (battleType & BATTLE_TYPE_SAFARI) {
        fight = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Ball);
        bag = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Bait);
        party = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Mud);
    } else if (battleType & BATTLE_TYPE_PAL_PARK) {
        fight = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_BallPalPark);
        bag = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Bait);
        party = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Mud);
    } else {
        fight = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Fight);
        bag = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Bag);
        party = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Pokemon);
    }
    run = MessageLoader_GetNewString(msgLoader,
        btlSubscreen->activeMenuData.actionData.isWaitingForPartner
            ? BattleStrings_Text_Cancel : BattleStrings_Text_Run);

    HudButton(btlSubscreen, fight, TEXT_COLOR(3, 1, 13), 0, 0, 15, cx == 0 && cy == 0, NULL);
    HudButton(btlSubscreen, party, TEXT_COLOR(7, 1, 13), 16, 0, 15, cx == 1 && cy == 0, NULL);
    HudButton(btlSubscreen, bag, TEXT_COLOR(5, 1, 13), 0, 3, 15, cx == 0 && cy == 1, NULL);
    HudButton(btlSubscreen, run, TEXT_COLOR(9, 1, 13), 16, 3, 15, cx == 1 && cy == 1, NULL);

    String_Free(fight);
    String_Free(bag);
    String_Free(party);
    String_Free(run);
}

static void HudDrawMoves(BattleSubscreen *btlSubscreen)
{
    MoveSelectData *moveData = &btlSubscreen->activeMenuData.moveData;
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    StringTemplate *template = BattleSystem_GetStringTemplate(btlSubscreen->battleSys);
    int cx = btlSubscreen->cursor.x, cy = btlSubscreen->cursor.y;
    int i;

    for (i = 0; i < 4; i++) {
        int tx = (i & 1) ? 16 : 0;
        int ty = (i & 2) ? 2 : 0;
        BOOL selected = (cx == (i & 1) && cy == (i >> 1));
        if (moveData->moveIDs[i] == 0) {
            continue;
        }
        {
            String *name = MessageUtil_MoveName(moveData->moveIDs[i], HEAP_ID_BATTLE);
            String *fmt = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_CurPPOutOfMaxPP);
            String *pp = String_Init(16, HEAP_ID_BATTLE);
            StringTemplate_SetNumber(template, 0, moveData->currPP[i], 2, 1, 0);
            StringTemplate_SetNumber(template, 1, moveData->maxPP[i], 2, 1, 0);
            StringTemplate_Format(template, pp, fmt);
            HudButton(btlSubscreen, name, HudMoveColor(moveData->moveIDs[i], selected),
                tx, ty, 15, selected, pp);
            String_Free(name);
            String_Free(fmt);
            String_Free(pp);
        }
        sHud.lastMovePP[i] = moveData->currPP[i];
    }

    if (moveData->megaEvolutionAvailable) {
        BattleContext *ctx = BattleSystem_GetBattleContext(btlSubscreen->battleSys);
        int battler = BattleSystem_GetBattlerOfType(btlSubscreen->battleSys, btlSubscreen->battlerType);
        int on = ctx->megaEvolutionTriggered[battler] ? 1 : 0;
        String *mega = MessageLoader_GetNewString(msgLoader, 1272); // "MEGA"
        // Mega strip: full-width button under the moves; red fill when armed.
        HudFillRect(btlSubscreen, on ? 3 : 13, 0, 5, 32, 2);
        Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, mega, 14, 5 * 8 + 4, 0,
            on ? TEXT_COLOR(1, 2, 3) : TEXT_COLOR(3, 1, 13), NULL);
        {
            String *label = MessageLoader_GetNewString(msgLoader,
                on ? BattleStrings_Text_Yes : BattleStrings_Text_No);
            Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, label, 64, 5 * 8 + 4, 0,
                on ? TEXT_COLOR(1, 2, 3) : TEXT_COLOR(2, 1, 13), NULL);
            String_Free(label);
        }
        String_Free(mega);
        sHud.lastMega = on;
    }
}

static void HudDrawTarget(BattleSubscreen *btlSubscreen)
{
    TargetSelectData *data = &btlSubscreen->activeMenuData.targetSelectData;
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    StringTemplate *template = BattleSystem_GetStringTemplate(btlSubscreen->battleSys);
    String *message = String_Init(32, HEAP_ID_BATTLE);
    u8 battlersByType[6];
    int i;

    BattleSystem_SetBattlersByType(btlSubscreen->battleSys, battlersByType);

    for (i = 0; i < 4; i++) {
        int battlerIndex = battlersByType[2 + i];
        int tx = (i & 1) ? 16 : 0;
        int ty = (i & 2) ? 3 : 0;
        BOOL selected = (btlSubscreen->cursor.x == (i & 1) && btlSubscreen->cursor.y == (i >> 1));
        if (!data->targetMonData[battlerIndex].isPresent) {
            continue;
        }
        {
            String *formatMsg = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_HealthBoxPokemonName);
            Pokemon *partyMon = BattleSystem_GetPartyPokemon(btlSubscreen->battleSys, battlerIndex, data->targetMonData[battlerIndex].partySlot);
            StringTemplate_SetNickname(template, 0, Pokemon_GetBoxPokemon(partyMon));
            StringTemplate_Format(template, message, formatMsg);
            HudButton(btlSubscreen, message, TEXT_COLOR(9, 1, 13), tx, ty, 15, selected, NULL);
            String_Free(formatMsg);
        }
    }
    String_Free(message);
}

static void HudDrawYesNo(BattleSubscreen *btlSubscreen)
{
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    String *yes = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Yes);
    String *no = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_No);
    int cy = btlSubscreen->cursor.y;

    HudButton(btlSubscreen, yes, TEXT_COLOR(7, 1, 13), 0, 0, 15, cy == 0, NULL);
    HudButton(btlSubscreen, no, TEXT_COLOR(3, 1, 13), 0, 3, 15, cy == 1, NULL);

    String_Free(yes);
    String_Free(no);
}

// --- Native 16:9 Wide Pixel-Art Battle HUD (342x192, bottom bar y=18..23) ---

static String *WideHudAsciiString(const char *ascii)
{
    charcode_t buf[64];
    int inIdx = 0;
    int outIdx = 0;

    while (ascii[inIdx] != '\0' && outIdx < 63) {
        unsigned char uc = (unsigned char)ascii[inIdx];
        if (uc == 0xC2 && (unsigned char)ascii[inIdx + 1] == 0xB7) {
            // UTF-8 middle dot (U+00B7)
            buf[outIdx++] = CHAR_DOT;
            inIdx += 2;
            continue;
        }
        if (uc >= 'A' && uc <= 'Z') {
            buf[outIdx++] = (charcode_t)(CHAR_A + (uc - 'A'));
        } else if (uc >= 'a' && uc <= 'z') {
            buf[outIdx++] = (charcode_t)(CHAR_a + (uc - 'a'));
        } else if (uc >= '0' && uc <= '9') {
            buf[outIdx++] = (charcode_t)(CHAR_0 + (uc - '0'));
        } else if (uc == '-') {
            buf[outIdx++] = CHAR_MINUS;
        } else if (uc == '/') {
            buf[outIdx++] = CHAR_SLASH;
        } else if (uc == ':') {
            buf[outIdx++] = CHAR_COLON;
        } else if (uc == '+') {
            buf[outIdx++] = CHAR_PLUS;
        } else if (uc == '*') {
            buf[outIdx++] = CHAR_STAR;
        } else if (uc == '%') {
            buf[outIdx++] = CHAR_PERCENT;
        } else if (uc == '.') {
            buf[outIdx++] = CHAR_PERIOD;
        } else if (uc == ',') {
            buf[outIdx++] = CHAR_COMMA;
        } else if (uc == '(') {
            buf[outIdx++] = CHAR_PAREN_OPEN;
        } else if (uc == ')') {
            buf[outIdx++] = CHAR_PAREN_CLOSE;
        } else if (uc == '!') {
            buf[outIdx++] = CHAR_EXCLAMATION;
        } else if (uc == '\'') {
            buf[outIdx++] = CHAR_SINGLE_QUOTE_CLOSE;
        } else {
            buf[outIdx++] = CHAR_SPACE;
        }
        inIdx++;
    }
    buf[outIdx] = CHAR_EOS;
    {
        String *str = String_Init(64, HEAP_ID_BATTLE);
        String_CopyChars(str, buf);
        return str;
    }
}

static u8 WideHudMoveTypeStripeColor(int type)
{
    switch (type) {
    case TYPE_FIRE:
    case TYPE_FIGHTING:
        return WHUD_COL_CRIMSON;
    case TYPE_WATER:
    case TYPE_FLYING:
    case TYPE_ICE:
        return WHUD_COL_CERULEAN;
    case TYPE_GRASS:
    case TYPE_BUG:
        return WHUD_COL_EMERALD;
    case TYPE_ELECTRIC:
        return WHUD_COL_MEGA_GOLD;
    case TYPE_GROUND:
    case TYPE_ROCK:
        return WHUD_COL_AMBER;
    case TYPE_POISON:
    case TYPE_GHOST:
    case TYPE_PSYCHIC:
    case TYPE_DRAGON:
    case TYPE_FAIRY:
        return WHUD_COL_VIOLET;
    case TYPE_NORMAL:
    case TYPE_STEEL:
    case TYPE_MYSTERY:
    case TYPE_DARK:
    default:
        return WHUD_COL_SLATE;
    }
}

static u8 WideHudMoveTypeFillColor(int type)
{
    // Electric uses warm amber for the selected fill so pure white text pops
    // while keeping gold for the stripe and highlight trim.
    if (type == TYPE_ELECTRIC) {
        return WHUD_COL_AMBER;
    }
    return WideHudMoveTypeStripeColor(type);
}

static void WideHudFillPx(int x, int y, int w, int h, u8 color)
{
    if (w <= 0 || h <= 0) {
        return;
    }
    Window_FillRectWithColor(&sHud.window, color, (u16)x, (u16)y, (u16)w, (u16)h);
}

static void WideHudDrawPanelFrameEx(int visW, int visH)
{
    // Clear full tile-aligned window width (including 2px right of 342px edge)
    // to border color, then draw authentic Platinum olive-charcoal + mint-sage
    // frame matching PL_WINFRAME's 4px bezel around the button interior.
    WideHudFillPx(0, 0, sHud.winW * 8, visH, WHUD_COL_BORDER);
    WideHudFillPx(1, 1, visW - 2, visH - 2, WHUD_COL_MINT_TRIM);
    WideHudFillPx(3, 3, visW - 6, visH - 6, WHUD_COL_BORDER);
    WideHudFillPx(4, 4, visW - 8, visH - 8, WHUD_COL_PANEL_BG);
}

static void WideHudDrawPanelFrame(int visW)
{
    WideHudDrawPanelFrameEx(visW, WIDE_HUD_BAR_H_PX);
}

static void WideHudDrawVerticalDivider(int x)
{
    // Crisp 4px vertical mint-sage divider between left/right zones.
    WideHudFillPx(x, 3, 4, WIDE_HUD_BAR_H_PX - 6, WHUD_COL_BORDER);
    WideHudFillPx(x + 1, 3, 2, WIDE_HUD_BAR_H_PX - 6, WHUD_COL_MINT_TRIM);
}

static void WideHudDrawRecessedPlaque(int x, int y, int w, int h, u8 stripeCol)
{
    WideHudFillPx(x, y, w, h, WHUD_COL_BORDER);
    WideHudFillPx(x + 1, y + 1, w - 2, h - 2, WHUD_COL_PANEL_BG);
    // Subtle bottom/right mint inset rim.
    WideHudFillPx(x + 1, y + h - 2, w - 2, 1, WHUD_COL_MINT_TRIM);
    WideHudFillPx(x + w - 2, y + 1, 1, h - 2, WHUD_COL_MINT_TRIM);
    if (stripeCol != 0) {
        WideHudFillPx(x + 1, y + 1, 2, h - 2, stripeCol);
    }
}

static void WideHudDrawButton(int x, int y, int w, int h, u8 stripeCol, u8 selectedFillCol,
    BOOL selected, BOOL drawStripe, const String *label, BOOL centerLabel, const String *rightLabel)
{
    int contentLeft;
    int textY = y + (h - 12) / 2;

    if (selected) {
        // Selected DS pixel-art button: dark outer border, crisp white inner
        // highlight rim, rich saturated fill, gold cursor bar, pure white text.
        WideHudFillPx(x, y, w, h, WHUD_COL_BORDER);
        WideHudFillPx(x + 1, y + 1, w - 2, h - 2, WHUD_COL_WHITE);
        WideHudFillPx(x + 2, y + 2, w - 4, h - 4, selectedFillCol);
        if (drawStripe) {
            u8 barCol = (selectedFillCol == WHUD_COL_AMBER || selectedFillCol == WHUD_COL_MEGA_GOLD)
                ? WHUD_COL_WHITE : WHUD_COL_MEGA_GOLD;
            WideHudFillPx(x + 2, y + 2, 3, h - 4, barCol);
            contentLeft = 7;
        } else {
            contentLeft = 4;
        }
    } else {
        // Normal DS beveled button: dark border, off-white face, top/left white
        // highlight, bottom/right soft warm-grey shadow, optional 3px accent stripe.
        WideHudFillPx(x, y, w, h, WHUD_COL_BORDER);
        WideHudFillPx(x + 1, y + 1, w - 2, h - 2, WHUD_COL_BTN_FACE);
        WideHudFillPx(x + 1, y + 1, w - 2, 1, WHUD_COL_WHITE);
        WideHudFillPx(x + 1, y + 1, 1, h - 2, WHUD_COL_WHITE);
        WideHudFillPx(x + 1, y + h - 2, w - 2, 1, WHUD_COL_BTN_SHADOW);
        WideHudFillPx(x + w - 2, y + 1, 1, h - 2, WHUD_COL_BTN_SHADOW);
        if (drawStripe) {
            WideHudFillPx(x + 1, y + 1, 3, h - 2, stripeCol);
            contentLeft = 7;
        } else {
            contentLeft = 4;
        }
    }

    if (label != NULL) {
        TextColor col = selected
            ? TEXT_COLOR(WHUD_COL_WHITE, WHUD_COL_DARK_SHADOW, 0)
            : TEXT_COLOR(WHUD_COL_BORDER, WHUD_COL_TEXT_SHADOW, 0);
        int labelX = x + contentLeft;
        if (centerLabel && rightLabel == NULL) {
            int textW = Font_CalcStringWidth(FONT_SYSTEM, label, 0);
            int availW = w - contentLeft - 3;
            int centered = x + contentLeft + (availW - textW) / 2;
            if (centered > labelX) {
                labelX = centered;
            }
        }
        Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, label,
            (u32)labelX, (u32)textY, TEXT_SPEED_NO_TRANSFER, col, NULL);
    }

    if (rightLabel != NULL) {
        TextColor col = selected
            ? TEXT_COLOR(WHUD_COL_WHITE, WHUD_COL_DARK_SHADOW, 0)
            : TEXT_COLOR(WHUD_COL_SLATE, WHUD_COL_TEXT_SHADOW, 0);
        int rightW = Font_CalcStringWidth(FONT_SYSTEM, rightLabel, 0);
        int rightX = x + w - 4 - rightW;
        if (rightX < x + contentLeft) {
            rightX = x + contentLeft;
        }
        Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, rightLabel,
            (u32)rightX, (u32)textY, TEXT_SPEED_NO_TRANSFER, col, NULL);
    }
}

static void WideHudEnsureWindow(BattleSubscreen *btlSubscreen, int menu)
{
    u8 tx, ty, tw, th;
    BgConfig *bgConfig = BattleSystem_GetBgConfig(btlSubscreen->battleSys);
    PaletteData *paletteData = BattleSystem_GetPaletteData(btlSubscreen->battleSys);

    ty = WIDE_HUD_BAR_Y;
    th = WIDE_HUD_BAR_H;
    if (menu == HUD_MENU_MOVE || menu == HUD_MENU_TARGET) {
        tx = WIDE_HUD_FULL_X;
        tw = WIDE_HUD_FULL_W;
    } else if (menu >= 13 && menu <= 17) {
        tx = WIDE_HUD_YESNO_X;
        tw = WIDE_HUD_YESNO_W;
    } else {
        tx = WIDE_HUD_ACTION_X;
        tw = WIDE_HUD_ACTION_W;
    }

    if (sHud.windowAdded && (!sHud.wideModeWindow || sHud.bdspModeWindow || sHud.winX != tx || sHud.winY != ty
            || sHud.winW != tw || sHud.winH != th)) {
        Window_FillRectWithColor(&sHud.window, 0, 0, 0, (u16)(sHud.winW * 8), (u16)(sHud.winH * 8));
        Window_Remove(&sHud.window);
        sHud.windowAdded = FALSE;
        sHud.wideModeWindow = FALSE;
        sHud.bdspModeWindow = FALSE;
        BattleHud_DrawWideMessageFrame(btlSubscreen->battleSys);
    }

    if (!sHud.windowAdded) {
        Window_Add(bgConfig, &sHud.window, BG_LAYER_MAIN_1,
            tx, ty, tw, th, WIDE_HUD_PALETTE, WIDE_HUD_CHAR_BASE);
        sHud.windowAdded = TRUE;
        sHud.wideModeWindow = TRUE;
        sHud.winX = tx;
        sHud.winY = ty;
        sHud.winW = tw;
        sHud.winH = th;
        sHud.lastMenu = -2;
    }

    if (paletteData != NULL) {
        PaletteData_LoadBuffer(paletteData, sWideHudPalette, PLTTBUF_MAIN_BG,
            WIDE_HUD_PALETTE * 16, sizeof(sWideHudPalette));
    }
}

static void WideHudKeepTilemapIntact(BattleSubscreen *btlSubscreen)
{
    BgConfig *bgConfig;
    u16 *tilemap;
    u32 x, y, idx;
    u16 expected;

    if (!sHud.windowAdded || !sHud.wideModeWindow) {
        return;
    }
    bgConfig = BattleSystem_GetBgConfig(btlSubscreen->battleSys);
    if (bgConfig == NULL) {
        return;
    }
    tilemap = Bg_GetTilemapBuffer(bgConfig, BG_LAYER_MAIN_1);
    if (tilemap == NULL) {
        return;
    }

    // windows[0] overlaps x=20..28, y=19..22. If message text reprinted and
    // put windows[0] back into the tilemap over our right-docked menu, restore
    // our menu window's tilemap entries cleanly.
    x = sHud.winX;
    y = sHud.winY + 1;
    idx = ((y & 0x20) * 32) + ((x & 0x20) * 32) + ((y & 0x1F) * 32) + (x & 0x1F);
    expected = (u16)((sHud.window.baseTile + sHud.winW) | (WIDE_HUD_PALETTE << 12));
    if (tilemap[idx] != expected) {
        Window_PutToTilemap(&sHud.window);
        Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
    }
}

static void WideHudDrawAction(BattleSubscreen *btlSubscreen)
{
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    u32 battleType = BattleSystem_GetBattleType(btlSubscreen->battleSys);
    int menu = btlSubscreen->activeMenuConfigIndex;
    int cx = btlSubscreen->cursor.x;
    int cy = btlSubscreen->cursor.y;
    int visW = WIDE_HUD_WIDTH_PX - WIDE_HUD_ACTION_X * 8; // 182px

    WideHudDrawPanelFrame(visW);

    if (menu == 5 || menu == 6) {
        // First battle: FIGHT only (sFirstBattleMenuTouchRects, button 0).
        String *fight = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Fight);
        WideHudDrawButton(4, 4, 174, 40, WHUD_COL_CRIMSON, WHUD_COL_CRIMSON,
            TRUE, TRUE, fight, TRUE, NULL);
        String_Free(fight);
        return;
    }

    if (menu == 9 || menu == 10) {
        // Pal Park: BALL (cy==0, button 0) and RUN (cy==1, button 1).
        String *ball = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_BallPalPark);
        String *run = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Run);
        WideHudDrawButton(4, 4, 174, 19, WHUD_COL_CRIMSON, WHUD_COL_CRIMSON,
            cy == 0, TRUE, ball, TRUE, NULL);
        WideHudDrawButton(4, 25, 174, 19, WHUD_COL_SLATE, WHUD_COL_SLATE,
            cy == 1, TRUE, run, TRUE, NULL);
        String_Free(ball);
        String_Free(run);
        return;
    }

    {
        String *fight, *bag, *party, *run;
        if (battleType & BATTLE_TYPE_SAFARI) {
            fight = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Ball);
            bag = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Bait);
            party = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Mud);
        } else {
            fight = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Fight);
            bag = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Bag);
            party = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Pokemon);
        }
        run = MessageLoader_GetNewString(msgLoader,
            btlSubscreen->activeMenuData.actionData.isWaitingForPartner
                ? BattleStrings_Text_Cancel : BattleStrings_Text_Run);

        // Authentic Platinum 2x3 silhouette matching sBattleMenuButtonLayout[2][3]:
        // Top full-width FIGHT (cy==0, button 0);
        // Bottom trio: BAG (cx==0, btn 1), RUN/CANCEL (cx==1, btn 3), POKeMON (cx==2, btn 2).
        WideHudDrawButton(4, 4, 174, 19, WHUD_COL_CRIMSON, WHUD_COL_CRIMSON,
            cy == 0, TRUE, fight, TRUE, NULL);
        WideHudDrawButton(4, 25, 52, 19, WHUD_COL_CERULEAN, WHUD_COL_CERULEAN,
            cy == 1 && cx == 0, TRUE, bag, TRUE, NULL);
        WideHudDrawButton(58, 25, 56, 19, WHUD_COL_SLATE, WHUD_COL_SLATE,
            cy == 1 && cx == 1, TRUE, run, TRUE, NULL);
        WideHudDrawButton(116, 25, 62, 19, WHUD_COL_EMERALD, WHUD_COL_EMERALD,
            cy == 1 && cx == 2, TRUE, party, TRUE, NULL);

        String_Free(fight);
        String_Free(bag);
        String_Free(party);
        String_Free(run);
    }
}

static void WideHudDrawMoves(BattleSubscreen *btlSubscreen)
{
    MoveSelectData *moveData = &btlSubscreen->activeMenuData.moveData;
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    StringTemplate *template = BattleSystem_GetStringTemplate(btlSubscreen->battleSys);
    int cx = btlSubscreen->cursor.x;
    int cy = btlSubscreen->cursor.y;
    int i;

    WideHudDrawPanelFrame(WIDE_HUD_WIDTH_PX);
    WideHudDrawVerticalDivider(258);

    // Track last focused move slot so the info plaque stays meaningful even
    // while cursor rests on CANCEL.
    if (cy >= 0 && cy < 2 && cx >= 0 && cx < 2) {
        int focusIdx = cy * 2 + cx;
        if (moveData->moveIDs[focusIdx] != 0) {
            sHud.lastMoveSlot = focusIdx;
        }
    }
    if (sHud.lastMoveSlot < 0 || sHud.lastMoveSlot >= 4 || moveData->moveIDs[sHud.lastMoveSlot] == 0) {
        sHud.lastMoveSlot = 0;
        for (i = 0; i < 4; i++) {
            if (moveData->moveIDs[i] != 0) {
                sHud.lastMoveSlot = i;
                break;
            }
        }
    }

    // Left 2x2 move grid: 125x19px beveled buttons with 3px type-color stripe,
    // FONT_SYSTEM move name + right-aligned PP.
    // Col 0: x=4..128 (w=125), gap 3px, Col 1: x=132..256 (w=125).
    for (i = 0; i < 4; i++) {
        int col = i & 1;
        int row = i >> 1;
        int bx = col ? 132 : 4;
        int by = row ? 25 : 4;
        BOOL selected = (cx == col && cy == row);

        sHud.lastMovePP[i] = moveData->currPP[i];

        if (moveData->moveIDs[i] == 0) {
            WideHudDrawRecessedPlaque(bx, by, 125, 19, 0);
            continue;
        }
        {
            int moveType = (int)MoveTable_LoadParam(moveData->moveIDs[i], MOVEATTRIBUTE_TYPE);
            u8 stripeCol = WideHudMoveTypeStripeColor(moveType);
            u8 fillCol = WideHudMoveTypeFillColor(moveType);
            String *name = MessageUtil_MoveName(moveData->moveIDs[i], HEAP_ID_BATTLE);
            String *fmt = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_CurPPOutOfMaxPP);
            String *pp = String_Init(16, HEAP_ID_BATTLE);

            StringTemplate_SetNumber(template, 0, moveData->currPP[i], 2, 1, 0);
            StringTemplate_SetNumber(template, 1, moveData->maxPP[i], 2, 1, 0);
            StringTemplate_Format(template, pp, fmt);

            WideHudDrawButton(bx, by, 125, 19, stripeCol, fillCol,
                selected, TRUE, name, FALSE, pp);

            String_Free(name);
            String_Free(fmt);
            String_Free(pp);
        }
    }

    // Right column (x=264..337, 74px wide):
    // Top (y=4, h=19): MEGA toggle button when megaEvolutionAvailable,
    // else official Type name (TEXT_BANK_POKEMON_TYPE_NAMES) + base power.
    if (moveData->megaEvolutionAvailable) {
        BattleContext *ctx = BattleSystem_GetBattleContext(btlSubscreen->battleSys);
        int battler = BattleSystem_GetBattlerOfType(btlSubscreen->battleSys, btlSubscreen->battlerType);
        int on = ctx->megaEvolutionTriggered[battler] ? 1 : 0;
        BOOL megaSel = (cy == 2 && cx == 0);
        String *mega = MessageLoader_GetNewString(msgLoader, 1272); // "MEGA"
        String *stateStr = on ? WideHudAsciiString("ON") : NULL;

        if (on) {
            // Armed Mega Evolution: glowing gold/amber fill with crisp border.
            WideHudFillPx(264, 4, 74, 19, WHUD_COL_BORDER);
            WideHudFillPx(265, 5, 72, 17, megaSel ? WHUD_COL_WHITE : WHUD_COL_MEGA_GOLD);
            WideHudFillPx(266, 6, 70, 15, WHUD_COL_AMBER);
            WideHudFillPx(266, 6, 3, 15, WHUD_COL_MEGA_GOLD);
            Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, mega,
                272, 7, TEXT_SPEED_NO_TRANSFER,
                TEXT_COLOR(WHUD_COL_WHITE, WHUD_COL_BORDER, 0), NULL);
            if (stateStr != NULL) {
                int sw = Font_CalcStringWidth(FONT_SYSTEM, stateStr, 0);
                Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, stateStr,
                    (u32)(264 + 74 - 4 - sw), 7, TEXT_SPEED_NO_TRANSFER,
                    TEXT_COLOR(WHUD_COL_MEGA_GOLD, WHUD_COL_BORDER, 0), NULL);
            }
        } else {
            WideHudDrawButton(264, 4, 74, 19, WHUD_COL_MEGA_GOLD, WHUD_COL_VIOLET,
                megaSel, TRUE, mega, TRUE, NULL);
        }

        if (stateStr != NULL) {
            String_Free(stateStr);
        }
        String_Free(mega);
        sHud.lastMega = on;
    } else {
        u16 selMoveId = moveData->moveIDs[sHud.lastMoveSlot];
        int moveType = selMoveId ? (int)MoveTable_LoadParam(selMoveId, MOVEATTRIBUTE_TYPE) : TYPE_NORMAL;
        int movePower = selMoveId ? (int)MoveTable_LoadParam(selMoveId, MOVEATTRIBUTE_POWER) : 0;
        u8 stripeCol = WideHudMoveTypeStripeColor(moveType);
        MessageLoader *typeLoader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND,
            NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_POKEMON_TYPE_NAMES, HEAP_ID_BATTLE);
        String *typeName = MessageLoader_GetNewString(typeLoader, (u32)moveType);
        char pwrBuf[8];
        String *pwrStr;
        int pwrW;

        MessageLoader_Free(typeLoader);
        if (movePower > 0) {
            snprintf(pwrBuf, sizeof(pwrBuf), "%d", movePower);
        } else {
            snprintf(pwrBuf, sizeof(pwrBuf), "--");
        }
        pwrStr = WideHudAsciiString(pwrBuf);
        pwrW = Font_CalcStringWidth(FONT_SYSTEM, pwrStr, 0);

        WideHudDrawRecessedPlaque(264, 4, 74, 19, stripeCol);
        Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, typeName,
            268, 7, TEXT_SPEED_NO_TRANSFER,
            TEXT_COLOR(WHUD_COL_WHITE, WHUD_COL_BORDER, 0), NULL);
        Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, pwrStr,
            (u32)(264 + 74 - 3 - pwrW), 7, TEXT_SPEED_NO_TRANSFER,
            TEXT_COLOR(WHUD_COL_MEGA_GOLD, WHUD_COL_BORDER, 0), NULL);

        String_Free(typeName);
        String_Free(pwrStr);
        sHud.lastMega = -1;
    }

    // Bottom right (x=264, y=25, w=74, h=19): CANCEL / BACK button (button 0).
    {
        BOOL cancelSel = (cy == 2 && (cx == 1 || !moveData->megaEvolutionAvailable));
        String *cancel = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Cancel2);
        WideHudDrawButton(264, 25, 74, 19, WHUD_COL_SLATE, WHUD_COL_SLATE,
            cancelSel, TRUE, cancel, TRUE, NULL);
        String_Free(cancel);
    }
}

static BOOL WideHudTargetMultiSelected(int targetingLayout, int row, int col)
{
    // Multi-target layouts from BattleSystem_Cursor_Battler:
    // 1=opponents, 2=all adj (slot1), 3=field, 5=user side, 7=all adj (slot2).
    switch (targetingLayout) {
    case 1:
        return row == 0;
    case 2:
        return row == 0 || (row == 1 && col == 1);
    case 7:
        return row == 0 || (row == 1 && col == 0);
    case 3:
        return TRUE;
    case 5:
        return row == 1;
    default:
        return FALSE;
    }
}

static void WideHudDrawTarget(BattleSubscreen *btlSubscreen)
{
    TargetSelectData *data = &btlSubscreen->activeMenuData.targetSelectData;
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    StringTemplate *template = BattleSystem_GetStringTemplate(btlSubscreen->battleSys);
    int cx = btlSubscreen->cursor.x;
    int cy = btlSubscreen->cursor.y;
    int layout = btlSubscreen->targetingLayout;
    BOOL isMultiTarget = (layout == 1 || layout == 2 || layout == 3 || layout == 5 || layout == 7);
    BOOL cancelSel = isMultiTarget ? (cy > 0) : (cy == 2);
    String *targetHdr = WideHudAsciiString("TARGET");
    String *cancel = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Cancel3);
    String *message = String_Init(32, HEAP_ID_BATTLE);
    u8 battlersByType[6];
    // Spatial 2x2 grid matching sSelectTargetMenuButtonLayout[3][2] & 3D battlefield:
    // Row 0 (Enemies): Left = battlersByType[5] (btn 3), Right = battlersByType[3] (btn 1)
    // Row 1 (Allies):  Left = battlersByType[2] (btn 0), Right = battlersByType[4] (btn 2)
    static const u8 sGridTypeIdx[2][2] = {
        { 5, 3 },
        { 2, 4 }
    };
    int row, col;

    BattleSystem_SetBattlersByType(btlSubscreen->battleSys, battlersByType);

    WideHudDrawPanelFrame(WIDE_HUD_WIDTH_PX);
    WideHudDrawVerticalDivider(83);

    // Left column (x=4..81, 78px wide): "TARGET" plaque + CANCEL button (btn 4).
    WideHudDrawRecessedPlaque(4, 4, 78, 19, WHUD_COL_MINT_TRIM);
    {
        int hw = Font_CalcStringWidth(FONT_SYSTEM, targetHdr, 0);
        int hx = 4 + (78 - hw) / 2;
        Text_AddPrinterWithParamsAndColor(&sHud.window, FONT_SYSTEM, targetHdr,
            (u32)hx, 7, TEXT_SPEED_NO_TRANSFER,
            TEXT_COLOR(WHUD_COL_WHITE, WHUD_COL_BORDER, 0), NULL);
    }
    WideHudDrawButton(4, 25, 78, 19, WHUD_COL_SLATE, WHUD_COL_SLATE,
        cancelSel, TRUE, cancel, TRUE, NULL);

    // Right 2x2 spatial grid (x=88..337: two 124px cols + 2px gap).
    for (row = 0; row < 2; row++) {
        for (col = 0; col < 2; col++) {
            int battlerIndex = battlersByType[sGridTypeIdx[row][col]];
            int bx = col ? 214 : 88;
            int by = row ? 25 : 4;
            BOOL isEnemy = (row == 0);
            u8 accent = isEnemy ? WHUD_COL_CRIMSON : WHUD_COL_EMERALD;
            BOOL selected;

            if (isMultiTarget) {
                selected = (!cancelSel) && WideHudTargetMultiSelected(layout, row, col);
            } else {
                selected = (!cancelSel) && (cy == row && cx == col);
            }

            if (!data->targetMonData[battlerIndex].isPresent) {
                WideHudDrawRecessedPlaque(bx, by, 124, 19, 0);
                continue;
            }
            {
                String *formatMsg = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_HealthBoxPokemonName);
                Pokemon *partyMon = BattleSystem_GetPartyPokemon(btlSubscreen->battleSys,
                    battlerIndex, data->targetMonData[battlerIndex].partySlot);
                StringTemplate_SetNickname(template, 0, Pokemon_GetBoxPokemon(partyMon));
                StringTemplate_Format(template, message, formatMsg);
                WideHudDrawButton(bx, by, 124, 19, accent, accent,
                    selected, TRUE, message, FALSE, NULL);
                String_Free(formatMsg);
            }
        }
    }

    String_Free(targetHdr);
    String_Free(cancel);
    String_Free(message);
}

static void WideHudDrawYesNo(BattleSubscreen *btlSubscreen)
{
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    String *yes = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Yes);
    String *no = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_No);
    int cy = btlSubscreen->cursor.y;
    int visW = WIDE_HUD_WIDTH_PX - WIDE_HUD_YESNO_X * 8; // 86px

    WideHudDrawPanelFrame(visW);
    WideHudDrawButton(4, 4, 78, 19, WHUD_COL_EMERALD, WHUD_COL_EMERALD,
        cy == 0, TRUE, yes, TRUE, NULL);
    WideHudDrawButton(4, 25, 78, 19, WHUD_COL_CRIMSON, WHUD_COL_CRIMSON,
        cy == 1, TRUE, no, TRUE, NULL);

    String_Free(yes);
    String_Free(no);
}

static int WideHudTouchButtonIndex(BattleSubscreen *btlSubscreen, int x, int y)
{
    int menu = btlSubscreen->activeMenuConfigIndex;
    int ly;

    // Wide pixel-art HUD bar lives at y=144..191 (tiles 18..23), x=0..341.
    if (y < WIDE_HUD_BAR_Y_PX || y >= WIDE_HUD_BAR_Y_PX + WIDE_HUD_BAR_H_PX) {
        return -1;
    }
    if (x < 0 || x >= WIDE_HUD_WIDTH_PX) {
        return -1;
    }
    ly = y - WIDE_HUD_BAR_Y_PX; // 0..47; top row 4..22, bottom row 25..43

    if (menu >= 13 && menu <= 17) {
        if (x < WIDE_HUD_YESNO_X * 8) {
            return -1;
        }
        return ly < 24 ? 0 : 1; // YES=0, NO=1
    }

    if (menu == HUD_MENU_MOVE) {
        if (x >= 260) {
            if (ly < 24) {
                return btlSubscreen->activeMenuData.moveData.megaEvolutionAvailable ? 5 : -1;
            }
            return 0; // CANCEL / BACK
        }
        {
            int col = x < 130 ? 0 : 1;
            int row = ly < 24 ? 0 : 1;
            int moveIdx = row * 2 + col;
            if (btlSubscreen->activeMenuData.moveData.moveIDs[moveIdx] == 0) {
                return -1;
            }
            return 1 + moveIdx; // moves 1..4 at touch indices 1..4
        }
    }

    if (menu == HUD_MENU_TARGET) {
        if (x < 84) {
            return ly >= 24 ? 4 : -1; // CANCEL=4; top is TARGET header
        }
        {
            static const u8 layout[2][2] = { { 3, 1 }, { 0, 2 } };
            int col = x < 213 ? 0 : 1;
            int row = ly < 24 ? 0 : 1;
            return layout[row][col];
        }
    }

    if (menu >= 1 && menu <= 10) {
        int lx;
        if (x < WIDE_HUD_ACTION_X * 8) {
            return -1;
        }
        lx = x - WIDE_HUD_ACTION_X * 8; // 0..181
        if (menu == 5 || menu == 6) {
            return 0; // First battle: FIGHT only
        }
        if (menu == 9 || menu == 10) {
            return ly < 24 ? 0 : 1; // Pal Park: BALL=0, RUN=1
        }
        if (ly < 24) {
            return 0; // FIGHT / BALL
        }
        if (lx < 57) {
            return 1; // BAG / BAIT
        }
        if (lx < 115) {
            return 3; // RUN / CANCEL
        }
        return 2; // POKeMON / MUD
    }

    return -1;
}

// --- Option A: Authentic Platinum Pixel-Art BDSP Corner-Docked Battle HUD ---

static BOOL BdspHudHasWildQuickBall(BattleSubscreen *btlSubscreen, int menu)
{
    u32 battleType;

    if (menu < 1 || menu > 10 || menu == 5 || menu == 6 || menu == 9 || menu == 10) {
        return FALSE;
    }
    battleType = BattleSystem_GetBattleType(btlSubscreen->battleSys);
    if (battleType & (BATTLE_TYPE_TRAINER | BATTLE_TYPE_SAFARI | BATTLE_TYPE_PAL_PARK)) {
        return FALSE;
    }
    if ((BattleSystem_GetBattleStatusMask(btlSubscreen->battleSys) & (BATTLE_STATUS_TOTEM | BATTLE_STATUS_ALPHA)) != 0) {
        return FALSE;
    }
    return TRUE;
}

static void BdspHudClearBg1Lower(BattleSystem *battleSys)
{
    BgConfig *bgConfig = BattleSystem_GetBgConfig(battleSys);

    if (bgConfig == NULL) {
        return;
    }
    // Keep BG_LAYER_MAIN_1 transparent outside the right-docked BDSP menu
    // so 100% of the 3D clearing and bottom-left player healthbox show cleanly.
    // The Gen 5 message strip owns rows 18-23 ("What will X do?" stays up next
    // to the menu, as in BW2); battle_textbox.c keeps it clear of the menu rect.
    if (BattleTextbox_IsGen5Strip()) {
        Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 0, 0, 10, WIDE_HUD_FULL_W, 8, WIDE_HUD_PALETTE);
        return;
    }
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 0, 0, 10, WIDE_HUD_FULL_W, 14, WIDE_HUD_PALETTE);
}

static int HdHudEffectiveness(BattleSystem *battleSys, BattleSubscreen *btlSubscreen, u16 moveID);

// --- Compact corner HUD (Gen 5 / 3D battles; pixel and HD HUD styles alike) ---
//
// Owner request 2026-12-07 (reference /tmp/dz/keep/hud_reference_compact.png, used for the
// layout only): one bottom band, the BW2 text strip on the left and a compact 2x2 command grid
// in the bottom-right corner (FIGHT / BAG, POKeMON / RUN), the player's healthbox right above
// it, small clickable key hints above the strip on the left. battle_gen5_layout.h has the
// rects. The FIGHT menu puts its four moves in a wider 2x2 grid in the same corner and shows the
// highlighted move's type / PP / effectiveness in the strip (battle_textbox.c, Gen 3/4 style).
// The HD HUD's rounded buttons ("ugly", owner) are not used in these battles: both HUD styles
// draw this pixel menu.
//
// Art: Platinum's own touch-screen battle menu (pl_batt_bg.narc tiles 28 / palette 242): the
// buttons are drawn from the same 16-colour index layout as Platinum's button tiles (dark rim
// 10, black outline 15, white highlight 1, the glossy cap 3/9/2/7, side shading 8/7/6, body 5),
// compressed to 21 px tall, each button with its own authentic Platinum palette in a BG
// palette slot (12..15): FIGHT red, BAG gold, POKeMON green, RUN blue (242 palettes 1-4), the
// moves Platinum's per-type move-button palettes (GetMoveTypePalette). Labels use
// FONT_SUBSCREEN, Platinum's touch-screen button font, in the label colours of Platinum's font
// palette (pl_batt_obj.narc 72). The selection is Platinum's keypad cursor (pl_batt_obj 250:
// red corner brackets with a white outline), scaled down.

#define CG_PAL_FIRST 12 // BG palette slots 12..15, one per button
#define CG_MAX_BUTTONS 4
#define CG_MAX_HINTS 2
#define CG_BAND_TY (GEN5_LAYOUT_BAND_Y / 8) // 18
#define CG_BAND_TH 6
#define CG_HINT_TX (GEN5_LAYOUT_HINT_X / 8)
#define CG_HINT_TY (GEN5_LAYOUT_HINT_Y / 8) // 14
#define CG_HINT_TW (GEN5_LAYOUT_HINT_W / 8) // 7
#define CG_HINT_TH (GEN5_LAYOUT_HINT_H / 8) // 4
#define CG_HINT_CHAR_BASE 700 // band window 500..655 at most (26 x 6), hints 700..727
#define CG_HINT_ROW_H 14
#define CG_HINT_ROW_Y(row) (GEN5_LAYOUT_HINT_Y + 17 - (row) * 15) // row 0 (lower) 129, row 1 114
#define CG_HINT_CHIP_W 54
#define CG_ROW_Y(row) ((row) == 0 ? GEN5_LAYOUT_PANEL_TOP : GEN5_LAYOUT_PANEL_ROW1_Y)
#define CG_BTN_H GEN5_LAYOUT_PANEL_BTN_H
#define CG_YESNO_MIN_W 108

// Index layout shared by every button palette (Platinum's battle-menu button tiles), plus
// the label / cursor / keycap colours this HUD puts in unused entries.
#define CGI_WHITE 1
#define CGI_PALE 2
#define CGI_LIGHT 3
#define CGI_LABEL1 4 // label: the glyphs' light stroke
#define CGI_BODY 5
#define CGI_STRIP_EDGE 6 // the strip's edge line (Platinum's shade 6 is folded into 7)
#define CGI_SHADE2 7
#define CGI_SHADE3 8
#define CGI_LIGHT2 9
#define CGI_RIM 10
#define CGI_CURSOR 11 // keypad cursor red
#define CGI_LABEL2 12
#define CGI_LABEL3 13 // label: the glyphs' dark edge
#define CGI_STRIP_FILL 14 // the strip's (opaque) fill: the band continues behind the grid
#define CGI_BLACK 15

enum CgColour {
    CG_COL_RED = 0, // FIGHT / YES / foes
    CG_COL_GOLD, // BAG
    CG_COL_GREEN, // POKeMON
    CG_COL_BLUE, // RUN / NO / allies
    CG_COL_GREY, // empty slot
    CG_COL_MOVE, // a move's type palette
};

enum CgKind {
    CG_KIND_FIGHT = 0,
    CG_KIND_BAG,
    CG_KIND_POKEMON,
    CG_KIND_RUN,
    CG_KIND_PARK_BALL,
    CG_KIND_MOVE,
    CG_KIND_TARGET,
    CG_KIND_YES,
    CG_KIND_NO,
};

enum CgHint {
    CG_HINT_BALL = 0,
    CG_HINT_HP,
    CG_HINT_BACK,
    CG_HINT_MEGA,
};

#define CG_TOUCH_HP_TOGGLE (-2) // the HP hint: Healthbox_ToggleHPDisplayMode, like START

typedef struct CgButton {
    s16 x, y, w, h; // canvas px
    u8 colour; // enum CgColour
    s8 moveType; // CG_COL_MOVE: TYPE_*
    u8 kind; // enum CgKind
    u8 index; // move slot / target battler
    s8 touchIdx;
    BOOL selected;
    BOOL empty; // empty move or target slot: dark, no label, not clickable
} CgButton;

typedef struct CgHintRow {
    u8 hint; // enum CgHint
    s8 touchIdx;
    BOOL lit; // keypad selection (BACK) / armed (MEGA)
} CgHintRow;

typedef struct CgLayout {
    u8 winTx, winTw; // band window columns (rows CG_BAND_TY .. +CG_BAND_TH)
    int numButtons;
    CgButton buttons[CG_MAX_BUTTONS];
    int numHints;
    CgHintRow hints[CG_MAX_HINTS]; // hints[0] on the lower row, right above the strip
} CgLayout;

// pl_batt_bg.narc member 242, palettes 1-4 (the action-menu buttons) and 6 (grey).
static const u16 sCgPalettes[5][16] = {
    { GX_RGB(13, 14, 29), GX_RGB(31, 31, 31), GX_RGB(31, 21, 22), GX_RGB(31, 17, 18), GX_RGB(30, 10, 11), GX_RGB(29, 7, 7), GX_RGB(24, 8, 8), GX_RGB(21, 8, 8),
        GX_RGB(17, 8, 8), GX_RGB(31, 19, 21), GX_RGB(6, 6, 6), GX_RGB(11, 1, 31), GX_RGB(12, 12, 12), GX_RGB(17, 17, 17), GX_RGB(25, 25, 25), GX_RGB(0, 0, 0) },
    { GX_RGB(13, 14, 29), GX_RGB(31, 31, 31), GX_RGB(31, 30, 25), GX_RGB(31, 24, 9), GX_RGB(31, 22, 5), GX_RGB(28, 19, 5), GX_RGB(25, 17, 5), GX_RGB(21, 15, 6),
        GX_RGB(17, 13, 7), GX_RGB(31, 29, 17), GX_RGB(6, 6, 6), GX_RGB(11, 1, 31), GX_RGB(12, 12, 12), GX_RGB(17, 17, 17), GX_RGB(25, 25, 25), GX_RGB(0, 0, 0) },
    { GX_RGB(13, 14, 29), GX_RGB(31, 31, 31), GX_RGB(24, 31, 24), GX_RGB(14, 31, 10), GX_RGB(10, 25, 5), GX_RGB(11, 22, 5), GX_RGB(9, 18, 5), GX_RGB(9, 16, 6),
        GX_RGB(10, 14, 8), GX_RGB(22, 30, 19), GX_RGB(6, 6, 6), GX_RGB(11, 1, 31), GX_RGB(12, 12, 12), GX_RGB(17, 17, 17), GX_RGB(25, 25, 25), GX_RGB(0, 0, 0) },
    { GX_RGB(13, 14, 29), GX_RGB(31, 31, 31), GX_RGB(24, 29, 31), GX_RGB(8, 25, 31), GX_RGB(5, 23, 30), GX_RGB(5, 18, 25), GX_RGB(6, 15, 21), GX_RGB(7, 13, 17),
        GX_RGB(8, 11, 14), GX_RGB(22, 28, 31), GX_RGB(6, 6, 6), GX_RGB(11, 1, 31), GX_RGB(12, 12, 12), GX_RGB(17, 17, 17), GX_RGB(22, 22, 22), GX_RGB(0, 0, 0) },
    { GX_RGB(13, 14, 29), GX_RGB(31, 31, 31), GX_RGB(29, 29, 31), GX_RGB(27, 27, 29), GX_RGB(25, 25, 27), GX_RGB(22, 22, 24), GX_RGB(19, 19, 22), GX_RGB(17, 16, 19),
        GX_RGB(14, 13, 16), GX_RGB(28, 28, 29), GX_RGB(6, 6, 6), GX_RGB(11, 1, 31), GX_RGB(12, 12, 12), GX_RGB(17, 17, 17), GX_RGB(22, 22, 22), GX_RGB(0, 0, 0) },
};

// Label colours (light stroke, mid, dark edge) from Platinum's touch-screen font palette
// (pl_batt_obj.narc 72): FIGHT TEXT_COLOR(1, 2, 3), BAG (4, 5, 6), POKeMON (7, 8, 9),
// RUN (10, 11, 12) of row 2; the move names (7, 8, 9) of row 3 (dark text).
static const u16 sCgLabelColours[6][3] = {
    { GX_RGB(31, 31, 31), GX_RGB(29, 26, 26), GX_RGB(11, 4, 4) },
    { GX_RGB(31, 31, 31), GX_RGB(29, 28, 23), GX_RGB(12, 8, 0) },
    { GX_RGB(31, 31, 31), GX_RGB(26, 29, 26), GX_RGB(4, 9, 3) },
    { GX_RGB(31, 31, 31), GX_RGB(25, 25, 28), GX_RGB(2, 4, 11) },
    { GX_RGB(18, 18, 16), GX_RGB(14, 14, 13), GX_RGB(4, 4, 3) },
    { GX_RGB(18, 18, 16), GX_RGB(14, 14, 13), GX_RGB(4, 4, 3) },
};

// The button, one row per string: the left cap (mirrored for the right), then the fill index
// for the middle. Platinum's 47 px button (rim, outline, tab-shaped white highlight, glossy
// cap, side shading, body, bottom shade) with the body cut to fit 21 px: rows 0-6 are the top,
// CG_ART_BODY the body (repeated), the last four the bottom. '.' is transparent; digits and
// A-F are palette indices.
#define CG_ART_CAP 6
static const char *const sCgArtTop[7] = {
    "...AAAA",
    ".AAAFFF",
    "AAFF111",
    "AF3333" "3",
    "AF5999" "9",
    "AF3222" "2",
    "AF7777" "7",
};
static const char sCgArtBody[] = "AF8775" "5";
static const char *const sCgArtBottom[4] = {
    "AFF877" "7",
    "AAFFFF" "F",
    ".AAAAA" "A",
    "...AAA" "A",
};

static int CgHexIndex(char c)
{
    if (c >= '0' && c <= '9') {
        return c - '0';
    }
    if (c >= 'A' && c <= 'F') {
        return c - 'A' + 10;
    }
    return -1;
}

static void CgPx(Window *win, int x, int y, int w, int h, int idx)
{
    if (w <= 0 || h <= 0 || idx < 0) {
        return;
    }
    Window_FillRectWithColor(win, (u8)idx, (u16)x, (u16)y, (u16)w, (u16)h);
}

static void CgDrawArtRow(Window *win, const char *row, int x, int y, int w, BOOL emptySlot)
{
    int i, fill = CgHexIndex(row[CG_ART_CAP]);

    if (emptySlot) {
        // An empty move / target slot: Platinum's recessed dark slot (rim and outline only).
        fill = (fill == CGI_RIM || fill == CGI_BLACK) ? fill : CGI_RIM;
    }
    CgPx(win, x + CG_ART_CAP, y, w - 2 * CG_ART_CAP, 1, fill);
    for (i = 0; i < CG_ART_CAP; i++) {
        int idx = CgHexIndex(row[i]);
        if (emptySlot && idx >= 0 && idx != CGI_RIM && idx != CGI_BLACK) {
            idx = CGI_RIM;
        }
        CgPx(win, x + i, y, 1, 1, idx);
        CgPx(win, x + w - 1 - i, y, 1, 1, idx);
    }
}

static void CgDrawButtonArt(Window *win, int x, int y, int w, int h, BOOL emptySlot)
{
    int r, bodyRows = h - 7 - 4;

    for (r = 0; r < 7; r++) {
        CgDrawArtRow(win, sCgArtTop[r], x, y + r, w, emptySlot);
    }
    for (r = 0; r < bodyRows; r++) {
        CgDrawArtRow(win, sCgArtBody, x, y + 7 + r, w, emptySlot);
    }
    for (r = 0; r < 4; r++) {
        CgDrawArtRow(win, sCgArtBottom[r], x, y + 7 + bodyRows + r, w, emptySlot);
    }
}

// Platinum's keypad cursor: a red L bracket with a white outline at each corner of the
// selected button (pl_batt_obj 250: 4 px stroke, scaled to 2 px for the compact buttons).
static void CgDrawCursor(Window *win, int x, int y, int w, int h)
{
    static const s8 sCorner[4][2] = { { 0, 0 }, { 1, 0 }, { 0, 1 }, { 1, 1 } };
    const int arm = 7;
    int i;

    for (i = 0; i < 4; i++) {
        int right = sCorner[i][0], bottom = sCorner[i][1];
        int cx = right ? x + w - arm : x;
        int cy = bottom ? y + h - arm : y;
        int vx = right ? x + w - 4 : x;
        int hy = bottom ? y + h - 4 : y;

        // white outline: 4 px strokes
        CgPx(win, cx, hy, arm, 4, CGI_WHITE);
        CgPx(win, vx, cy, 4, arm, CGI_WHITE);
        // red: 2 px strokes inset by 1
        CgPx(win, cx + (right ? 0 : 1), hy + 1, arm - 1, 2, CGI_CURSOR);
        CgPx(win, vx + 1, cy + (bottom ? 0 : 1), 2, arm - 1, CGI_CURSOR);
    }
}

static int CgLabelPalette(const CgButton *b)
{
    switch (b->kind) {
    case CG_KIND_FIGHT:
    case CG_KIND_PARK_BALL:
    case CG_KIND_YES:
        return 0;
    case CG_KIND_BAG:
        return 1;
    case CG_KIND_POKEMON:
        return 2;
    case CG_KIND_RUN:
    case CG_KIND_NO:
        return 3;
    case CG_KIND_TARGET:
        return b->colour == CG_COL_RED ? 0 : 3;
    default:
        return 4;
    }
}

static void CgLoadButtonPalette(PaletteData *paletteData, int slot, const CgButton *b)
{
    u16 pal[16];
    const u16 *label = sCgLabelColours[CgLabelPalette(b)];

    if (b->colour == CG_COL_MOVE && !b->empty) {
        MI_CpuCopy16(GetMoveTypePalette(b->moveType), pal, sizeof(pal));
    } else {
        int src = b->empty ? CG_COL_GREY : b->colour;
        MI_CpuCopy16(sCgPalettes[src > CG_COL_GREY ? CG_COL_GREY : src], pal, sizeof(pal));
    }
    pal[CGI_LABEL1] = label[0];
    pal[CGI_LABEL2] = label[1];
    pal[CGI_LABEL3] = label[2];
    pal[CGI_CURSOR] = GX_RGB(31, 0, 0);
    // battle_textbox.c's opaque strip colours (the strip is opaque while a menu is up)
    pal[CGI_STRIP_FILL] = GX_RGB(2, 6, 5);
    pal[CGI_STRIP_EDGE] = GX_RGB(10, 14, 13);
    pal[CGI_RIM] = GX_RGB(6, 6, 6);
    pal[CGI_BLACK] = GX_RGB(0, 0, 0);
    PaletteData_LoadBuffer(paletteData, pal, PLTTBUF_MAIN_BG, slot * 16, sizeof(pal));
}

static void CgCellRect(int col, int row, int gridX, int cellW, CgButton *b)
{
    b->x = (s16)(gridX + col * cellW + (col == 0 ? 1 : 0));
    b->w = (s16)(col == 0 ? cellW - 3 : cellW - 3);
    b->y = (s16)CG_ROW_Y(row);
    b->h = CG_BTN_H;
}

static String *CgYesNoLabelRaw(BattleSubscreen *btlSubscreen, int menu, int row)
{
    static const u32 sIds[5][2] = {
        { BattleStrings_Text_Yes, BattleStrings_Text_No },
        { BattleStrings_Text_ForgetAMove, BattleStrings_Text_KeepOldMoves },
        { BattleStrings_Text_GiveUpOnMove, BattleStrings_Text_DontGiveUpOnMove },
        { BattleStrings_Text_UseNextPokemon, BattleStrings_Text_Flee },
        { BattleStrings_Text_SwitchPokemon, BattleStrings_Text_KeepBattling },
    };
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    String *fmt = MessageLoader_GetNewString(msgLoader, sIds[menu - 13][row]);

    if (menu >= 15) {
        StringTemplate *template = BattleSystem_GetStringTemplate(btlSubscreen->battleSys);
        String *out = String_Init(100, HEAP_ID_BATTLE);
        StringTemplate_SetMoveName(template, 0, btlSubscreen->activeMenuData.giveUpMoveData.move);
        StringTemplate_Format(template, out, fmt);
        String_Free(fmt);
        return out;
    }
    return fmt;
}

// The widest label that keeps the prompt buttons right of the strip's text (x >= 216 with the
// 18 px of art and padding); FONT_SYSTEM counts if FONT_SUBSCREEN is too wide.
#define CG_YESNO_MAX_LABEL_W (GEN5_LAYOUT_CANVAS_W - 2 - GEN5_LAYOUT_PANEL_X - 18)

static int CgLabelFitWidth(const String *label)
{
    int w = Font_CalcStringWidth(FONT_SUBSCREEN, label, 0);
    return w <= CG_YESNO_MAX_LABEL_W ? w : Font_CalcStringWidth(FONT_SYSTEM, label, 0);
}

// Platinum's own prompt labels (Forget a move! / Keep old moves!, ...) when both fit beside
// the strip's question; otherwise Yes / No (the long Give up on <move>! pair), which answer the
// question in the strip just as well.
static String *CgYesNoLabel(BattleSubscreen *btlSubscreen, int menu, int row)
{
    String *labels[2];
    BOOL fit;
    int i;

    for (i = 0; i < 2; i++) {
        labels[i] = CgYesNoLabelRaw(btlSubscreen, menu, i);
    }
    fit = (CgLabelFitWidth(labels[0]) <= CG_YESNO_MAX_LABEL_W && CgLabelFitWidth(labels[1]) <= CG_YESNO_MAX_LABEL_W)
        ? TRUE
        : FALSE;
    String_Free(labels[row ^ 1]);
    if (fit) {
        return labels[row];
    }
    String_Free(labels[row]);
    return CgYesNoLabelRaw(btlSubscreen, 13, row);
}

static enum Font CgLabelFont(const String *label, int availW)
{
    return Font_CalcStringWidth(FONT_SUBSCREEN, label, 0) <= availW ? FONT_SUBSCREEN : FONT_SYSTEM;
}

static BOOL CgTargetMultiSelected(int targetingLayout, int row, int col);

// The corner HUD's layout for the current menu: what CgDraw draws and CgTouch hit-tests.
static BOOL CgBuildLayout(BattleSubscreen *btlSubscreen, CgLayout *L)
{
    int menu = btlSubscreen->activeMenuConfigIndex;
    int cx = btlSubscreen->cursor.x;
    int cy = btlSubscreen->cursor.y;
    u32 battleType = BattleSystem_GetBattleType(btlSubscreen->battleSys);
    int i;

    memset(L, 0, sizeof(*L));

    if (menu >= 1 && menu <= 10) {
        L->winTx = GEN5_LAYOUT_PANEL_X / 8;
        L->winTw = (u8)(WIDE_HUD_FULL_W - L->winTx);
        if (menu == 5 || menu == 6) {
            // First battle: FIGHT only, the whole grid
            CgButton *b = &L->buttons[L->numButtons++];
            CgCellRect(0, 0, GEN5_LAYOUT_PANEL_X, GEN5_LAYOUT_PANEL_CELL_W, b);
            b->w = (s16)(2 * GEN5_LAYOUT_PANEL_CELL_W - 3);
            b->h = (s16)(CG_ROW_Y(1) + CG_BTN_H - CG_ROW_Y(0));
            b->colour = CG_COL_RED;
            b->kind = CG_KIND_FIGHT;
            b->touchIdx = 0;
            b->selected = TRUE;
            return TRUE;
        }
        if (menu == 9 || menu == 10) {
            // Pal Park: BALL above RUN, full grid width
            for (i = 0; i < 2; i++) {
                CgButton *b = &L->buttons[L->numButtons++];
                CgCellRect(0, i, GEN5_LAYOUT_PANEL_X, GEN5_LAYOUT_PANEL_CELL_W, b);
                b->w = (s16)(2 * GEN5_LAYOUT_PANEL_CELL_W - 3);
                b->colour = i == 0 ? CG_COL_RED : CG_COL_BLUE;
                b->kind = i == 0 ? CG_KIND_PARK_BALL : CG_KIND_RUN;
                b->touchIdx = (s8)i;
                b->selected = (cy == i);
            }
            return TRUE;
        }
        {
            // FIGHT (0,0) BAG (1,0) / POKeMON (0,1) RUN (1,1); the DS cursor values: FIGHT (0, 0),
            // BAG (0, 1), RUN (1, 1), POKeMON (2, 1); touch indices FIGHT 0, BAG 1, POKeMON 2, RUN 3.
            static const u8 sKinds[4] = { CG_KIND_FIGHT, CG_KIND_BAG, CG_KIND_POKEMON, CG_KIND_RUN };
            static const u8 sColours[4] = { CG_COL_RED, CG_COL_GOLD, CG_COL_GREEN, CG_COL_BLUE };
            static const s8 sCursorX[4] = { -1, 0, 2, 1 };
            for (i = 0; i < 4; i++) {
                CgButton *b = &L->buttons[L->numButtons++];
                CgCellRect(i & 1, i >> 1, GEN5_LAYOUT_PANEL_X, GEN5_LAYOUT_PANEL_CELL_W, b);
                b->colour = sColours[i];
                b->kind = sKinds[i];
                b->touchIdx = (s8)i;
                b->selected = (i == 0) ? (cy == 0) : (cy == 1 && cx == sCursorX[i]);
            }
        }
        if (BdspHudHasWildQuickBall(btlSubscreen, menu)) {
            L->hints[L->numHints++] = (CgHintRow){ CG_HINT_BALL, 1, FALSE };
        }
        if (battleType & BATTLE_TYPE_DOUBLES) {
            // START toggles the doubles player boxes' HP numbers (Healthbox_ToggleHPDisplayMode;
            // the singles box always shows them)
            L->hints[L->numHints++] = (CgHintRow){ CG_HINT_HP, CG_TOUCH_HP_TOGGLE, FALSE };
        }
        return TRUE;
    }

    if (menu == HUD_MENU_MOVE) {
        MoveSelectData *moveData = &btlSubscreen->activeMenuData.moveData;
        L->winTx = GEN5_LAYOUT_MOVE_GRID_X / 8;
        L->winTw = (u8)(WIDE_HUD_FULL_W - L->winTx);
        for (i = 0; i < 4; i++) {
            CgButton *b = &L->buttons[L->numButtons++];
            CgCellRect(i & 1, i >> 1, GEN5_LAYOUT_MOVE_GRID_X, GEN5_LAYOUT_MOVE_CELL_W, b);
            b->colour = CG_COL_MOVE;
            b->kind = CG_KIND_MOVE;
            b->index = (u8)i;
            if (moveData->moveIDs[i] == 0) {
                b->empty = TRUE;
                b->touchIdx = -1;
                b->moveType = -1;
                continue;
            }
            b->moveType = (s8)MoveTable_LoadParam(moveData->moveIDs[i], MOVEATTRIBUTE_TYPE);
            b->touchIdx = (s8)(1 + i);
            b->selected = (cx == (i & 1) && cy == (i >> 1));
        }
        L->hints[L->numHints++] = (CgHintRow){ CG_HINT_BACK, 0,
            (cy == 2 && (cx == 1 || !moveData->megaEvolutionAvailable)) ? TRUE : FALSE };
        if (moveData->megaEvolutionAvailable) {
            BattleContext *ctx = BattleSystem_GetBattleContext(btlSubscreen->battleSys);
            int battler = BattleSystem_GetBattlerOfType(btlSubscreen->battleSys, btlSubscreen->battlerType);
            BOOL on = (ctx != NULL && ctx->megaEvolutionTriggered[battler]) ? TRUE : FALSE;
            L->hints[L->numHints++] = (CgHintRow){ CG_HINT_MEGA, 5, (on || (cy == 2 && cx == 0)) ? TRUE : FALSE };
        }
        return TRUE;
    }

    if (menu == HUD_MENU_TARGET) {
        TargetSelectData *data = &btlSubscreen->activeMenuData.targetSelectData;
        int layout = btlSubscreen->targetingLayout;
        BOOL isMultiTarget = (layout == 1 || layout == 2 || layout == 3 || layout == 5 || layout == 7);
        BOOL cancelSel = isMultiTarget ? (cy > 0) : (cy == 2);
        static const u8 sGridTypeIdx[2][2] = { { 5, 3 }, { 2, 4 } };
        static const u8 sGridTouchIdx[2][2] = { { 3, 1 }, { 0, 2 } };
        u8 battlersByType[6];
        int row, col;

        BattleSystem_SetBattlersByType(btlSubscreen->battleSys, battlersByType);
        L->winTx = GEN5_LAYOUT_MOVE_GRID_X / 8;
        L->winTw = (u8)(WIDE_HUD_FULL_W - L->winTx);
        // The foes on top, the allies below, in the doubles pose's left-to-right order.
        for (row = 0; row < 2; row++) {
            for (col = 0; col < 2; col++) {
                int battlerIndex = battlersByType[sGridTypeIdx[row][col]];
                CgButton *b = &L->buttons[L->numButtons++];
                CgCellRect(col, row, GEN5_LAYOUT_MOVE_GRID_X, GEN5_LAYOUT_MOVE_CELL_W, b);
                b->colour = row == 0 ? CG_COL_RED : CG_COL_BLUE;
                b->kind = CG_KIND_TARGET;
                b->index = (u8)battlerIndex;
                if (!data->targetMonData[battlerIndex].isPresent) {
                    b->empty = TRUE;
                    b->touchIdx = -1;
                    continue;
                }
                b->touchIdx = (s8)sGridTouchIdx[row][col];
                b->selected = isMultiTarget ? ((!cancelSel) && CgTargetMultiSelected(layout, row, col))
                                            : ((!cancelSel) && cy == row && cx == col);
            }
        }
        L->hints[L->numHints++] = (CgHintRow){ CG_HINT_BACK, 4, cancelSel };
        return TRUE;
    }

    if (menu >= 13 && menu <= 17) {
        int maxW = 0, w, tiles;
        for (i = 0; i < 2; i++) {
            String *label = CgYesNoLabel(btlSubscreen, menu, i);
            int fw = CgLabelFitWidth(label);
            if (fw > maxW) {
                maxW = fw;
            }
            String_Free(label);
        }
        w = maxW + 18;
        if (w < CG_YESNO_MIN_W) {
            w = CG_YESNO_MIN_W;
        }
        tiles = (w + 2 + 7) / 8;
        if (tiles < (WIDE_HUD_FULL_W - GEN5_LAYOUT_YESNO_X / 8)) {
            tiles = WIDE_HUD_FULL_W - GEN5_LAYOUT_YESNO_X / 8;
        }
        if (tiles > 26) {
            tiles = 26;
        }
        L->winTx = (u8)(WIDE_HUD_FULL_W - tiles);
        L->winTw = (u8)tiles;
        for (i = 0; i < 2; i++) {
            CgButton *b = &L->buttons[L->numButtons++];
            b->x = (s16)(L->winTx * 8 + 1);
            b->w = (s16)(GEN5_LAYOUT_CANVAS_W - 1 - b->x);
            b->y = (s16)CG_ROW_Y(i);
            b->h = CG_BTN_H;
            b->colour = i == 0 ? CG_COL_RED : CG_COL_BLUE;
            b->kind = i == 0 ? CG_KIND_YES : CG_KIND_NO;
            b->touchIdx = (s8)i;
            b->selected = (cy == i);
        }
        return TRUE;
    }

    return FALSE;
}

static BOOL CgTargetMultiSelected(int targetingLayout, int row, int col)
{
    return WideHudTargetMultiSelected(targetingLayout, row, col);
}

static String *CgButtonLabel(BattleSubscreen *btlSubscreen, const CgButton *b)
{
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(btlSubscreen->battleSys);
    u32 battleType = BattleSystem_GetBattleType(btlSubscreen->battleSys);
    BOOL safari = (battleType & BATTLE_TYPE_SAFARI) ? TRUE : FALSE;

    switch (b->kind) {
    case CG_KIND_FIGHT:
        return MessageLoader_GetNewString(msgLoader, safari ? BattleStrings_Text_Ball : BattleStrings_Text_Fight);
    case CG_KIND_BAG:
        return MessageLoader_GetNewString(msgLoader, safari ? BattleStrings_Text_Bait : BattleStrings_Text_Bag);
    case CG_KIND_POKEMON:
        return MessageLoader_GetNewString(msgLoader, safari ? BattleStrings_Text_Mud : BattleStrings_Text_Pokemon);
    case CG_KIND_RUN:
        return MessageLoader_GetNewString(msgLoader,
            (btlSubscreen->activeMenuConfigIndex != 9 && btlSubscreen->activeMenuConfigIndex != 10
                && btlSubscreen->activeMenuData.actionData.isWaitingForPartner)
                ? BattleStrings_Text_Cancel
                : BattleStrings_Text_Run);
    case CG_KIND_PARK_BALL:
        return MessageLoader_GetNewString(msgLoader, BattleStrings_Text_BallPalPark);
    case CG_KIND_MOVE:
        return MessageUtil_MoveName(btlSubscreen->activeMenuData.moveData.moveIDs[b->index], HEAP_ID_BATTLE);
    case CG_KIND_TARGET: {
        TargetSelectData *data = &btlSubscreen->activeMenuData.targetSelectData;
        StringTemplate *template = BattleSystem_GetStringTemplate(btlSubscreen->battleSys);
        String *fmt = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_HealthBoxPokemonName);
        String *out = String_Init(32, HEAP_ID_BATTLE);
        Pokemon *mon = BattleSystem_GetPartyPokemon(btlSubscreen->battleSys, b->index, data->targetMonData[b->index].partySlot);
        StringTemplate_SetNickname(template, 0, Pokemon_GetBoxPokemon(mon));
        StringTemplate_Format(template, out, fmt);
        String_Free(fmt);
        return out;
    }
    case CG_KIND_YES:
    case CG_KIND_NO:
        return CgYesNoLabel(btlSubscreen, btlSubscreen->activeMenuConfigIndex, b->kind == CG_KIND_YES ? 0 : 1);
    default:
        return NULL;
    }
}

static void CgDrawButton(BattleSubscreen *btlSubscreen, Window *win, const CgButton *b, int originX, int originY)
{
    int x = b->x - originX, y = b->y - originY;

    CgDrawButtonArt(win, x, y, b->w, b->h, b->empty);
    if (!b->empty) {
        String *label = CgButtonLabel(btlSubscreen, b);
        if (label != NULL) {
            enum Font font = CgLabelFont(label, b->w - 10);
            int tw = Font_CalcStringWidth(font, label, 0);
            int tx = x + (b->w - tw) / 2;
            // FONT_SUBSCREEN's strokes are rows 3..12 of the 16 px cell; centre them on the body
            int ty = y + (b->h - 16) / 2 + 1;
            TextColor col = (font == FONT_SUBSCREEN)
                ? TEXT_COLOR(CGI_LABEL1, CGI_LABEL2, CGI_LABEL3)
                : TEXT_COLOR(CGI_LABEL3, CGI_LABEL2, 0);
            if (tx < x + 4) {
                tx = x + 4;
            }
            Text_AddPrinterWithParamsAndColor(win, font, label, (u32)tx, (u32)ty, TEXT_SPEED_NO_TRANSFER, col, NULL);
            String_Free(label);
        }
    }
    if (b->selected) {
        CgDrawCursor(win, x, y, b->w, b->h);
    }
}

static const char *const sCgHintLabels[4] = { "BALL", "HP", "BACK", "MEGA" };
static const char *const sCgHintKeys[4] = { "X", "START", "B", "L" };

// Chip width: label, a gap, the keycap.
static int CgHintChipW(const CgHintRow *hint, int *outKeyW)
{
    String *label = WideHudAsciiString(sCgHintLabels[hint->hint]);
    String *key = WideHudAsciiString(sCgHintKeys[hint->hint]);
    int kw = Font_CalcStringWidth(FONT_SYSTEM, key, 0) + 5;
    int w = 4 + Font_CalcStringWidth(FONT_SYSTEM, label, 0) + 3 + kw + 2;

    String_Free(label);
    String_Free(key);
    if (outKeyW != NULL) {
        *outKeyW = kw;
    }
    return w > CG_HINT_CHIP_W ? CG_HINT_CHIP_W : w;
}

// Key hint chip: the label in white on a black chip (red while selected / armed), the DS
// button in black on a white keycap.
static void CgDrawHint(BattleSubscreen *btlSubscreen, Window *win, const CgHintRow *hint, int row)
{
    int y = CG_HINT_ROW_Y(row) - GEN5_LAYOUT_HINT_Y;
    int kw;
    int x = 1, w = CgHintChipW(hint, &kw), h = CG_HINT_ROW_H;
    int chip = hint->lit ? CGI_CURSOR : CGI_BLACK;
    String *label = WideHudAsciiString(sCgHintLabels[hint->hint]);
    String *key = WideHudAsciiString(sCgHintKeys[hint->hint]);
    int kx = x + w - 2 - kw;

    (void)btlSubscreen;
    // rounded chip with a dark rim
    CgPx(win, x + 1, y, w - 2, h, CGI_RIM);
    CgPx(win, x, y + 1, w, h - 2, CGI_RIM);
    CgPx(win, x + 1, y + 1, w - 2, h - 2, chip);
    // keycap
    CgPx(win, kx + 1, y + 2, kw - 2, h - 4, CGI_WHITE);
    CgPx(win, kx, y + 3, kw, h - 6, CGI_WHITE);
    Text_AddPrinterWithParamsAndColor(win, FONT_SYSTEM, label, (u32)(x + 4), (u32)(y - 1), TEXT_SPEED_NO_TRANSFER,
        TEXT_COLOR(CGI_WHITE, CGI_RIM, 0), NULL);
    Text_AddPrinterWithParamsAndColor(win, FONT_SYSTEM, key, (u32)(kx + 3), (u32)(y - 1), TEXT_SPEED_NO_TRANSFER,
        TEXT_COLOR(CGI_BLACK, CGI_WHITE, 0), NULL);
    String_Free(label);
    String_Free(key);
}

static u32 CgTilemapIndex(const Background *bg, u32 x, u32 y)
{
    if (bg->screenSize == BG_SCREEN_SIZE_256x256 || bg->screenSize == BG_SCREEN_SIZE_256x512) {
        return (y * 32) + (x & 0x1F);
    }
    return ((y & 0x20) * 64) + ((x & 0x20) * 32) + ((y & 0x1F) * 32) + (x & 0x1F);
}

// Palette slot of a band-window tile: the button whose cell holds the tile's centre.
static u8 CgTilePalette(const CgLayout *L, int tx, int ty)
{
    int px = tx * 8 + 4, py = ty * 8 + 4, i;

    for (i = 0; i < L->numButtons; i++) {
        const CgButton *b = &L->buttons[i];
        int x0 = b->x - 2, x1 = b->x + b->w + 2;
        int y0 = (b->y < CG_ROW_Y(1)) ? GEN5_LAYOUT_BAND_Y : CG_ROW_Y(1) - 1;
        int y1 = b->y + b->h + 2;
        if (px >= x0 && px < x1 && py >= y0 && py < y1) {
            return (u8)(CG_PAL_FIRST + i);
        }
    }
    return CG_PAL_FIRST;
}

static void CgPutBandTilemap(BgConfig *bgConfig, const CgLayout *L)
{
    u16 *tilemap = Bg_GetTilemapBuffer(bgConfig, BG_LAYER_MAIN_1);
    const Background *bg = &bgConfig->bgs[BG_LAYER_MAIN_1];
    int tx, ty;

    Window_PutToTilemap(&sHud.window);
    if (tilemap == NULL) {
        return;
    }
    for (ty = 0; ty < sHud.winH; ty++) {
        for (tx = 0; tx < sHud.winW; tx++) {
            u32 idx = CgTilemapIndex(bg, sHud.winX + tx, sHud.winY + ty);
            u16 pal = CgTilePalette(L, sHud.winX + tx, sHud.winY + ty);
            tilemap[idx] = (u16)((tilemap[idx] & 0x0FFF) | (pal << 12));
        }
    }
}

static BOOL CgBandTilemapIntact(BgConfig *bgConfig, const CgLayout *L)
{
    u16 *tilemap = Bg_GetTilemapBuffer(bgConfig, BG_LAYER_MAIN_1);
    const Background *bg = &bgConfig->bgs[BG_LAYER_MAIN_1];
    int ty;

    if (tilemap == NULL) {
        return TRUE;
    }
    // check first and last columns of every row (both left and right button columns)
    for (ty = 0; ty < sHud.winH; ty++) {
        u16 expectedL = (u16)((sHud.window.baseTile + ty * sHud.winW)
            | (CgTilePalette(L, sHud.winX, sHud.winY + ty) << 12));
        u16 expectedR = (u16)((sHud.window.baseTile + ty * sHud.winW + sHud.winW - 1)
            | (CgTilePalette(L, sHud.winX + sHud.winW - 1, sHud.winY + ty) << 12));
        if (tilemap[CgTilemapIndex(bg, sHud.winX, sHud.winY + ty)] != expectedL
            || tilemap[CgTilemapIndex(bg, sHud.winX + sHud.winW - 1, sHud.winY + ty)] != expectedR) {
            return FALSE;
        }
    }
    return TRUE;
}

static void CgRemoveHints(BgConfig *bgConfig)
{
    if (!sHud.hintAdded) {
        return;
    }
    Window_FillRectWithColor(&sHud.hintWindow, 0, 0, 0, CG_HINT_TW * 8, CG_HINT_TH * 8);
    Window_LoadTiles(&sHud.hintWindow);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 0, CG_HINT_TX, CG_HINT_TY, CG_HINT_TW, CG_HINT_TH, CG_PAL_FIRST);
    Window_Remove(&sHud.hintWindow);
    sHud.hintAdded = FALSE;
}

static void CgRemoveBand(BgConfig *bgConfig)
{
    if (!sHud.windowAdded) {
        return;
    }
    Window_FillRectWithColor(&sHud.window, 0, 0, 0, (u16)(sHud.winW * 8), (u16)(sHud.winH * 8));
    Window_LoadTiles(&sHud.window);
    Bg_FillTilemapRect(bgConfig, BG_LAYER_MAIN_1, 0, sHud.winX, sHud.winY, sHud.winW, sHud.winH, CG_PAL_FIRST);
    Window_Remove(&sHud.window);
    sHud.windowAdded = FALSE;
    sHud.wideModeWindow = FALSE;
    sHud.bdspModeWindow = FALSE;
    BattleTextbox_ClearMenuRect();
}

static void HudSyncAuraCrests(BattleSystem *battleSys)
{
    int i, maxBattlers;

    if (battleSys == NULL || (!BattleHud_IsWidePixelMode() && !SIM_Battle3D_Gen5Enabled())) {
        return;
    }
    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > MAX_BATTLERS) {
        maxBattlers = MAX_BATTLERS;
    }
    for (i = 0; i < maxBattlers; i++) {
        HealthBox *hb = BattleSystem_GetHealthBox(battleSys, i);
        if (hb != NULL && hb->mainSprite != NULL) {
            HealthBox_DrawInfo(hb, (u32)hb->curHP, HEALTHBOX_INFO_NONE);
        }
    }
}

static int HudResolvePreviewTarget(BattleSystem *battleSys, BattleContext *ctx)
{
    u32 battleType;

    if (battleSys == NULL || ctx == NULL) {
        return -1;
    }
    battleType = BattleSystem_GetBattleType(battleSys);
    if (!(battleType & BATTLE_TYPE_DOUBLES)) {
        int solo = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_SOLO_ENEMY);
        return (solo >= 0 && solo < MAX_BATTLERS) ? solo : -1;
    }
    {
        int enemy1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_1);
        int enemy2 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_2);
        if (enemy1 >= 0 && enemy1 < MAX_BATTLERS && ctx->battleMons[enemy1].curHP > 0) {
            return enemy1;
        }
        if (enemy2 >= 0 && enemy2 < MAX_BATTLERS && ctx->battleMons[enemy2].curHP > 0) {
            return enemy2;
        }
        if (enemy1 >= 0 && enemy1 < MAX_BATTLERS) {
            return enemy1;
        }
        if (enemy2 >= 0 && enemy2 < MAX_BATTLERS) {
            return enemy2;
        }
    }
    return -1;
}

static BOOL HudMoveBlockedByAuraImmunity(BattleSystem *battleSys, BattleContext *ctx,
    int attacker, int target, int moveID, int moveType)
{
    u32 battleType;

    if (battleSys == NULL || ctx == NULL || attacker < 0 || attacker >= MAX_BATTLERS) {
        return FALSE;
    }
    battleType = BattleSystem_GetBattleType(battleSys);
    if (!(battleType & BATTLE_TYPE_DOUBLES)) {
        if (target < 0 || target >= MAX_BATTLERS) {
            return FALSE;
        }
        return TrainerAura_BlocksMoveByImmunity(battleSys, ctx, attacker, target, moveID, moveType);
    }
    {
        int foes[2];
        int aliveFoes = 0;
        int blockedFoes = 0;
        int i;

        foes[0] = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_1);
        foes[1] = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_2);
        for (i = 0; i < 2; i++) {
            int f = foes[i];
            if (f >= 0 && f < MAX_BATTLERS && ctx->battleMons[f].curHP > 0) {
                aliveFoes++;
                if (TrainerAura_BlocksMoveByImmunity(battleSys, ctx, attacker, f, moveID, moveType)) {
                    blockedFoes++;
                }
            }
        }
        return (aliveFoes > 0 && blockedFoes == aliveFoes) ? TRUE : FALSE;
    }
}

static TextColor HudAuraNoteTextColor(const char *note)
{
    BOOL hasPlus = (strchr(note, '+') != NULL) ? TRUE : FALSE;
    BOOL hasMinus = (strchr(note, '-') != NULL) ? TRUE : FALSE;

    if (hasPlus && !hasMinus) {
        return TEXT_COLOR(7, 8, 15); // green: player Aura damage boost
    }
    if (hasMinus && !hasPlus) {
        return TEXT_COLOR(3, 4, 15); // red: boss Aura damage reduction
    }
    return TEXT_COLOR(11, 12, 15); // bright white accent: combined or neutral note
}

// Type / PP / effectiveness / Trainer Aura preview of the highlighted move in the strip (Gen 3/4 style).
static void CgShowMoveInfo(BattleSubscreen *btlSubscreen)
{
    MoveSelectData *moveData = &btlSubscreen->activeMenuData.moveData;
    int slot = sHud.lastMoveSlot;
    Window *win;
    u16 moveID;

    if (slot < 0 || slot >= 4 || moveData->moveIDs[slot] == 0) {
        return;
    }
    win = BattleTextbox_BeginMenuInfo();
    if (win == NULL) {
        return;
    }
    moveID = moveData->moveIDs[slot];
    {
        BattleSystem *battleSys = btlSubscreen->battleSys;
        BattleContext *battleCtx = BattleSystem_GetBattleContext(battleSys);
        int battler = BattleSystem_GetBattlerOfType(battleSys, btlSubscreen->battlerType);
        int target = HudResolvePreviewTarget(battleSys, battleCtx);
        MessageLoader *typeLoader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND,
            NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_POKEMON_TYPE_NAMES, HEAP_ID_BATTLE);
        int moveType = (int)MoveTable_LoadParam(moveID, MOVEATTRIBUTE_TYPE);
        String *typeName = MessageLoader_GetNewString(typeLoader, (u32)moveType);
        String *typeTag = WideHudAsciiString("TYPE/");
        char ppBuf[24];
        char auraNote[64];
        BOOL auraImmune = FALSE;
        String *pp;
        int cur = moveData->currPP[slot], max = moveData->maxPP[slot];
        int ppRight = GEN5_LAYOUT_MOVE_GRID_X - 8 - 8; // window 0 starts at x 8
        int eff = HdHudEffectiveness(battleSys, btlSubscreen, moveID);
        TextColor ppCol = TEXT_COLOR(1, 2, 15);
        int tagW = Font_CalcStringWidth(FONT_MESSAGE, typeTag, 0);

        auraNote[0] = '\0';
        if (battleCtx != NULL && battler >= 0 && battler < MAX_BATTLERS && target >= 0 && target < MAX_BATTLERS) {
            auraImmune = HudMoveBlockedByAuraImmunity(battleSys, battleCtx, battler, target, (int)moveID, moveType);
            TrainerAura_FormatMovePreviewNote(battleSys, battleCtx, battler, target,
                (int)moveID, moveType, auraNote, (int)sizeof(auraNote));
        }

        MessageLoader_Free(typeLoader);
        snprintf(ppBuf, sizeof(ppBuf), "PP %d/%d", cur, max);
        pp = WideHudAsciiString(ppBuf);
        if (cur == 0 || cur * 4 <= max) {
            ppCol = TEXT_COLOR(3, 4, 15); // Platinum: low PP in red
        }

        Text_AddPrinterWithParamsAndColor(win, FONT_MESSAGE, typeTag, 0, 0, TEXT_SPEED_NO_TRANSFER, TEXT_COLOR(9, 10, 15), NULL);
        Text_AddPrinterWithParamsAndColor(win, FONT_MESSAGE, typeName, (u32)tagW, 0, TEXT_SPEED_NO_TRANSFER, TEXT_COLOR(1, 2, 15), NULL);
        Text_AddPrinterWithParamsAndColor(win, FONT_MESSAGE, pp, (u32)(ppRight - Font_CalcStringWidth(FONT_MESSAGE, pp, 0)), 0,
            TEXT_SPEED_NO_TRANSFER, ppCol, NULL);

        if (auraImmune) {
            char immBuf[64];
            const TrainerAuraDef *def = (battleCtx != NULL && target >= 0 && target < MAX_BATTLERS)
                ? TrainerAura_GetDef(TrainerAura_GetBattlerAura(battleCtx, target))
                : NULL;
            String *immStr;
            enum Font immFont;

            if (def != NULL && def->name != NULL && def->name[0] != '\0') {
                snprintf(immBuf, sizeof(immBuf), "IMMUNE \xC2\xB7 %s", def->name);
            } else if (auraNote[0] != '\0') {
                snprintf(immBuf, sizeof(immBuf), "IMMUNE \xC2\xB7 %s", auraNote);
            } else {
                snprintf(immBuf, sizeof(immBuf), "IMMUNE");
            }
            immStr = WideHudAsciiString(immBuf);
            immFont = (Font_CalcStringWidth(FONT_MESSAGE, immStr, 0) <= ppRight) ? FONT_MESSAGE : FONT_SYSTEM;
            Text_AddPrinterWithParamsAndColor(win, immFont, immStr, 0, 16, TEXT_SPEED_NO_TRANSFER,
                TEXT_COLOR(3, 4, 15), NULL);
            String_Free(immStr);
        } else {
            BOOL hasEff = (eff == SIM_HUDHD_EFF_SUPER || eff == SIM_HUDHD_EFF_NOT_VERY || eff == SIM_HUDHD_EFF_NONE)
                ? TRUE
                : FALSE;
            BOOL hasNote = (auraNote[0] != '\0') ? TRUE : FALSE;

            if (hasEff && hasNote) {
                static const char *const sEffFull[3] = { "Super effective", "Not very effective", "No effect" };
                static const char *const sEffShort[3] = { "Super", "Not very", "No effect" };
                static const u8 sEffCol[3] = { 7, 5, 9 };
                int e = eff == SIM_HUDHD_EFF_SUPER ? 0 : (eff == SIM_HUDHD_EFF_NOT_VERY ? 1 : 2);
                String *effStr = WideHudAsciiString(sEffFull[e]);
                String *sepStr = WideHudAsciiString(" \xC2\xB7 ");
                String *noteStr = WideHudAsciiString(auraNote);
                enum Font rowFont = FONT_MESSAGE;
                int effW = Font_CalcStringWidth(FONT_MESSAGE, effStr, 0);
                int sepW = Font_CalcStringWidth(FONT_MESSAGE, sepStr, 0);
                int noteW = Font_CalcStringWidth(FONT_MESSAGE, noteStr, 0);

                if (effW + sepW + noteW > ppRight) {
                    String_Free(effStr);
                    effStr = WideHudAsciiString(sEffShort[e]);
                    effW = Font_CalcStringWidth(FONT_MESSAGE, effStr, 0);
                    if (effW + sepW + noteW > ppRight) {
                        rowFont = FONT_SYSTEM;
                        effW = Font_CalcStringWidth(FONT_SYSTEM, effStr, 0);
                        sepW = Font_CalcStringWidth(FONT_SYSTEM, sepStr, 0);
                    }
                }
                Text_AddPrinterWithParamsAndColor(win, rowFont, effStr, 0, 16, TEXT_SPEED_NO_TRANSFER,
                    TEXT_COLOR(sEffCol[e], sEffCol[e] + 1, 15), NULL);
                Text_AddPrinterWithParamsAndColor(win, rowFont, sepStr, (u32)effW, 16, TEXT_SPEED_NO_TRANSFER,
                    TEXT_COLOR(9, 10, 15), NULL);
                Text_AddPrinterWithParamsAndColor(win, rowFont, noteStr, (u32)(effW + sepW), 16, TEXT_SPEED_NO_TRANSFER,
                    HudAuraNoteTextColor(auraNote), NULL);
                String_Free(effStr);
                String_Free(sepStr);
                String_Free(noteStr);
            } else if (hasEff) {
                static const char *const sEff[3] = { "Super effective", "Not very effective", "No effect" };
                static const u8 sEffCol[3] = { 7, 5, 9 };
                int e = eff == SIM_HUDHD_EFF_SUPER ? 0 : (eff == SIM_HUDHD_EFF_NOT_VERY ? 1 : 2);
                String *effStr = WideHudAsciiString(sEff[e]);
                Text_AddPrinterWithParamsAndColor(win, FONT_MESSAGE, effStr, 0, 16, TEXT_SPEED_NO_TRANSFER,
                    TEXT_COLOR(sEffCol[e], sEffCol[e] + 1, 15), NULL);
                String_Free(effStr);
            } else if (hasNote) {
                String *noteStr = WideHudAsciiString(auraNote);
                enum Font noteFont = (Font_CalcStringWidth(FONT_MESSAGE, noteStr, 0) <= ppRight)
                    ? FONT_MESSAGE
                    : FONT_SYSTEM;
                Text_AddPrinterWithParamsAndColor(win, noteFont, noteStr, 0, 16, TEXT_SPEED_NO_TRANSFER,
                    HudAuraNoteTextColor(auraNote), NULL);
                String_Free(noteStr);
            }
        }
        String_Free(typeName);
        String_Free(typeTag);
        String_Free(pp);
    }
    BattleTextbox_EndMenuInfo();
}

static void CgDraw(BattleSubscreen *btlSubscreen)
{
    BattleSystem *battleSys = btlSubscreen->battleSys;
    BgConfig *bgConfig = BattleSystem_GetBgConfig(battleSys);
    PaletteData *paletteData = BattleSystem_GetPaletteData(battleSys);
    int menu = btlSubscreen->activeMenuConfigIndex;
    CgLayout L;
    int i;

    if (!CgBuildLayout(btlSubscreen, &L)) {
        return;
    }

    if (sHud.windowAdded && (!sHud.bdspModeWindow || sHud.winX != L.winTx || sHud.winY != CG_BAND_TY
            || sHud.winW != L.winTw || sHud.winH != CG_BAND_TH)) {
        CgRemoveBand(bgConfig);
    }
    if (!sHud.windowAdded) {
        BdspHudClearBg1Lower(battleSys);
        Window_Add(bgConfig, &sHud.window, BG_LAYER_MAIN_1, L.winTx, CG_BAND_TY, L.winTw, CG_BAND_TH, CG_PAL_FIRST, WIDE_HUD_CHAR_BASE);
        sHud.windowAdded = TRUE;
        sHud.wideModeWindow = TRUE;
        sHud.bdspModeWindow = TRUE;
        sHud.winX = L.winTx;
        sHud.winY = CG_BAND_TY;
        sHud.winW = L.winTw;
        sHud.winH = CG_BAND_TH;
    }
    BattleTextbox_SetMenuRect(sHud.winX, sHud.winY, sHud.winW, sHud.winH);

    if (paletteData != NULL) {
        for (i = 0; i < L.numButtons; i++) {
            CgLoadButtonPalette(paletteData, CG_PAL_FIRST + i, &L.buttons[i]);
        }
    }

    // The strip continues behind the grid (one band): its fill y 147..188 and its edge lines
    // y 148 / 187, as battle_textbox.c draws them.
    WideHudFillPx(0, 0, sHud.winW * 8, sHud.winH * 8, 0);
    WideHudFillPx(0, GEN5_LAYOUT_STRIP_Y - GEN5_LAYOUT_BAND_Y, sHud.winW * 8, GEN5_LAYOUT_STRIP_H, CGI_STRIP_FILL);
    WideHudFillPx(0, GEN5_LAYOUT_STRIP_Y + 1 - GEN5_LAYOUT_BAND_Y, sHud.winW * 8, 1, CGI_STRIP_EDGE);
    WideHudFillPx(0, GEN5_LAYOUT_STRIP_Y + GEN5_LAYOUT_STRIP_H - 2 - GEN5_LAYOUT_BAND_Y, sHud.winW * 8, 1, CGI_STRIP_EDGE);
    for (i = 0; i < L.numButtons; i++) {
        CgDrawButton(btlSubscreen, &sHud.window, &L.buttons[i], sHud.winX * 8, sHud.winY * 8);
    }
    // Upload char tiles without calling Window_ScheduleCopyToVRAM, whose PutWindowToTilemapText
    // would overwrite CgPutBandTilemap's per-button palette slots (12..15) back to slot 12 for 1 frame!
    Window_LoadTiles(&sHud.window);

    if (L.numHints > 0) {
        if (!sHud.hintAdded) {
            Window_Add(bgConfig, &sHud.hintWindow, BG_LAYER_MAIN_1, CG_HINT_TX, CG_HINT_TY, CG_HINT_TW, CG_HINT_TH,
                CG_PAL_FIRST, CG_HINT_CHAR_BASE);
            sHud.hintAdded = TRUE;
        }
        Window_FillRectWithColor(&sHud.hintWindow, 0, 0, 0, CG_HINT_TW * 8, CG_HINT_TH * 8);
        for (i = 0; i < L.numHints; i++) {
            CgDrawHint(btlSubscreen, &sHud.hintWindow, &L.hints[i], i);
        }
        Window_LoadTiles(&sHud.hintWindow);
        Window_PutToTilemap(&sHud.hintWindow);
    } else {
        CgRemoveHints(bgConfig);
    }

    if (menu >= 13 && menu <= 17) {
        // Platinum's "look at the touch screen" icon in the message box: one screen here
        BattleTextbox_HideScreenIndicator();
    }
    if (menu == HUD_MENU_MOVE) {
        MoveSelectData *moveData = &btlSubscreen->activeMenuData.moveData;
        int cx = btlSubscreen->cursor.x, cy = btlSubscreen->cursor.y;
        if (cy >= 0 && cy < 2 && cx >= 0 && cx < 2 && moveData->moveIDs[cy * 2 + cx] != 0) {
            sHud.lastMoveSlot = cy * 2 + cx;
        }
        if (sHud.lastMoveSlot < 0 || sHud.lastMoveSlot >= 4 || moveData->moveIDs[sHud.lastMoveSlot] == 0) {
            sHud.lastMoveSlot = 0;
        }
        for (i = 0; i < 4; i++) {
            sHud.lastMovePP[i] = moveData->currPP[i];
        }
        {
            BattleContext *ctx = BattleSystem_GetBattleContext(battleSys);
            int battler = BattleSystem_GetBattlerOfType(battleSys, btlSubscreen->battlerType);
            sHud.lastMega = moveData->megaEvolutionAvailable ? (ctx->megaEvolutionTriggered[battler] ? 1 : 0) : -1;
        }
        CgShowMoveInfo(btlSubscreen);
    } else {
        BattleTextbox_ClearMenuInfo();
    }
    // Put the band tilemap AFTER CgShowMoveInfo / BattleTextbox_ClearMenuInfo because
    // BattleTextbox's 29-tile window overlaps the left column of the move grid (columns 24..29)
    // and Window_ScheduleCopyToVRAM would otherwise clobber moves 0 & 2 for 1 frame!
    CgPutBandTilemap(bgConfig, &L);
    HudSyncAuraCrests(battleSys);
    Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
}

static void CgKeepTilemapIntact(BattleSubscreen *btlSubscreen)
{
    BgConfig *bgConfig = BattleSystem_GetBgConfig(btlSubscreen->battleSys);
    CgLayout L;
    BOOL dirty = FALSE;

    if (bgConfig == NULL || !sHud.windowAdded || !sHud.bdspModeWindow || !CgBuildLayout(btlSubscreen, &L)) {
        return;
    }
    if (!CgBandTilemapIntact(bgConfig, &L)) {
        CgPutBandTilemap(bgConfig, &L);
        dirty = TRUE;
    }
    if (sHud.hintAdded) {
        u16 *tilemap = Bg_GetTilemapBuffer(bgConfig, BG_LAYER_MAIN_1);
        u32 idx = CgTilemapIndex(&bgConfig->bgs[BG_LAYER_MAIN_1], CG_HINT_TX, CG_HINT_TY + CG_HINT_TH - 1);
        u16 expected = (u16)((sHud.hintWindow.baseTile + (CG_HINT_TH - 1) * CG_HINT_TW) | (CG_PAL_FIRST << 12));
        if (tilemap != NULL && tilemap[idx] != expected) {
            Window_PutToTilemap(&sHud.hintWindow);
            dirty = TRUE;
        }
    }
    if (dirty) {
        Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
    }
}

static BOOL CgHit(int x, int y, int rx, int ry, int rw, int rh)
{
    return (x >= rx && x < rx + rw && y >= ry && y < ry + rh) ? TRUE : FALSE;
}

// Touch / click hit test (canvas pixels) on the rects CgDraw draws; the 2-3 px gaps between
// buttons go to their neighbours.
static int CgTouch(BattleSubscreen *btlSubscreen, int x, int y)
{
    CgLayout L;
    int i;

    if (!CgBuildLayout(btlSubscreen, &L)) {
        return -1;
    }
    for (i = 0; i < L.numButtons; i++) {
        const CgButton *b = &L.buttons[i];
        if (b->touchIdx >= 0 && CgHit(x, y, b->x - 1, b->y - 1, b->w + 2, b->h + 2)) {
            return b->touchIdx;
        }
    }
    for (i = 0; i < L.numHints; i++) {
        if (CgHit(x, y, GEN5_LAYOUT_HINT_X, CG_HINT_ROW_Y(i) - 1, CgHintChipW(&L.hints[i], NULL) + 3, CG_HINT_ROW_H + 1)) {
            return L.hints[i].touchIdx;
        }
    }
    return -1;
}

static void CgToggleHpDisplay(BattleSystem *battleSys)
{
    int i;

    for (i = 0; i < BattleSystem_GetMaxBattlers(battleSys); i++) {
        BattlerData *bd = BattleSystem_GetBattlerData(battleSys, i);
        HealthBox *hb = (bd != NULL) ? BattlerData_GetHealthBox(bd) : NULL;
        if (hb != NULL) {
            Healthbox_ToggleHPDisplayMode(hb);
        }
    }
}

// --- HD Battle HUD (BDSP parity, sim_hud_hd.h) ---

static void HudStringToUtf8(const String *str, char *out, int outSize)
{
    int pos = 0;
    u32 i;
    const charcode_t *data;

    if (out == NULL || outSize <= 0) {
        return;
    }
    out[0] = '\0';
    if (str == NULL) {
        return;
    }

    data = String_GetData(str);
    if (data == NULL) {
        return;
    }

    for (i = 0; i < 64 && pos < outSize - 1; i++) {
        charcode_t c = data[i];
        if (c == CHAR_EOS) {
            break;
        }
        if (c == 0xFFFE) {
            // Skip format control sequence (tag, id, argc, args...)
            if (i + 2 < 64) {
                u16 argc = data[i + 2];
                i += 2 + argc;
            }
            continue;
        }
        if (c >= CHAR_0 && c <= CHAR_9) {
            out[pos++] = (char)('0' + (c - CHAR_0));
        } else if (c >= CHAR_A && c <= CHAR_Z) {
            out[pos++] = (char)('A' + (c - CHAR_A));
        } else if (c >= CHAR_a && c <= CHAR_z) {
            out[pos++] = (char)('a' + (c - CHAR_a));
        } else if (c == CHAR_SPACE || c == CHAR_WIDE_SPACE) {
            out[pos++] = ' ';
        } else if (c == CHAR_EXCLAMATION) {
            out[pos++] = '!';
        } else if (c == CHAR_QUESTION) {
            out[pos++] = '?';
        } else if (c == CHAR_PERIOD) {
            out[pos++] = '.';
        } else if (c == CHAR_COMMA) {
            out[pos++] = ',';
        } else if (c == CHAR_SINGLE_QUOTE_OPEN || c == CHAR_SINGLE_QUOTE_CLOSE) {
            out[pos++] = '\'';
        } else if (c == CHAR_DOUBLE_QUOTE_OPEN || c == CHAR_DOUBLE_QUOTE_CLOSE || c == CHAR_DOUBLE_QUOTE_CLOSE_INVERTED) {
            out[pos++] = '"';
        } else if (c == CHAR_MINUS) {
            out[pos++] = '-';
        } else if (c == CHAR_COLON) {
            out[pos++] = ':';
        } else if (c == CHAR_SLASH) {
            out[pos++] = '/';
        } else if (c == CHAR_PAREN_OPEN) {
            out[pos++] = '(';
        } else if (c == CHAR_PAREN_CLOSE) {
            out[pos++] = ')';
        } else if (c == CHAR_PLUS) {
            out[pos++] = '+';
        } else if (c == CHAR_STAR) {
            out[pos++] = '*';
        } else if (c == CHAR_ELLIPSIS) {
            if (pos + 3 < outSize) {
                out[pos++] = '.';
                out[pos++] = '.';
                out[pos++] = '.';
            }
        } else if (c == CHAR_MALE) {
            if (pos + 3 < outSize) {
                out[pos++] = (char)0xE2;
                out[pos++] = (char)0x99;
                out[pos++] = (char)0x82;
            }
        } else if (c == CHAR_FEMALE) {
            if (pos + 3 < outSize) {
                out[pos++] = (char)0xE2;
                out[pos++] = (char)0x99;
                out[pos++] = (char)0x80;
            }
        } else if (c == CHAR_e_ACUTE) {
            if (pos + 2 < outSize) {
                out[pos++] = (char)0xC3;
                out[pos++] = (char)0xA9;
            }
        } else {
            out[pos++] = '?';
        }
    }
    out[pos] = '\0';
}

static int HdHudEffectiveness(BattleSystem *battleSys, BattleSubscreen *btlSubscreen, u16 moveID)
{
    u32 battleType;
    BattleContext *ctx;
    int attacker, defender;
    u32 moveClass;
    u32 moveStatusMask = 0;

    if (battleSys == NULL || btlSubscreen == NULL || moveID == 0) {
        return SIM_HUDHD_EFF_UNKNOWN;
    }
    battleType = BattleSystem_GetBattleType(battleSys);
    if (battleType & BATTLE_TYPE_DOUBLES) {
        return SIM_HUDHD_EFF_UNKNOWN;
    }
    moveClass = MoveTable_LoadParam(moveID, MOVEATTRIBUTE_CLASS);
    if (moveClass == CLASS_STATUS) {
        return SIM_HUDHD_EFF_UNKNOWN;
    }

    ctx = BattleSystem_GetBattleContext(battleSys);
    if (ctx == NULL) {
        return SIM_HUDHD_EFF_UNKNOWN;
    }
    attacker = BattleSystem_GetBattlerOfType(battleSys, btlSubscreen->battlerType);
    defender = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_SOLO_ENEMY);
    if (attacker < 0 || attacker >= MAX_BATTLERS || defender < 0 || defender >= MAX_BATTLERS) {
        return SIM_HUDHD_EFF_UNKNOWN;
    }

    if (TrainerAura_BlocksMoveByImmunity(battleSys, ctx, attacker, defender, (int)moveID,
            (int)MoveTable_LoadParam(moveID, MOVEATTRIBUTE_TYPE))) {
        return SIM_HUDHD_EFF_NONE;
    }

    BattleSystem_ApplyTypeChart(battleSys, ctx, moveID, 0, attacker, defender, 100, &moveStatusMask);

    if (moveStatusMask & (MOVE_STATUS_INEFFECTIVE | MOVE_STATUS_LEVITATED | MOVE_STATUS_MAGNET_RISE | MOVE_STATUS_WONDER_GUARD)) {
        return SIM_HUDHD_EFF_NONE;
    }
    if (moveStatusMask & MOVE_STATUS_SUPER_EFFECTIVE) {
        return SIM_HUDHD_EFF_SUPER;
    }
    if (moveStatusMask & MOVE_STATUS_NOT_VERY_EFFECTIVE) {
        return SIM_HUDHD_EFF_NOT_VERY;
    }
    return SIM_HUDHD_EFF_NORMAL;
}

// HD HUD rects (layout A): the same panel rows as the pixel HUD. Without the Gen 5 scene (the
// legacy wide HD HUD) the enemy card and party strip sit at the panel's top right, so the move
// list starts below them.
static SIM_HudHD_Rect HdPanelRect(float y, float h)
{
    return (SIM_HudHD_Rect){ (float)PANEL_INNER_X, y, (float)PANEL_BW, h };
}

static float HdMoveCardY(int i)
{
    return 46.0f + (float)(i * 25);
}

static float HdMoveCardH(void)
{
    return 23.0f;
}

static void HdHudPopulateButtonsAndMoves(BattleSubscreen *btlSubscreen, SIM_HudHD_Frame *frame,
    int *btnTouchIdx, int *moveTouchIdx)
{
    BattleSystem *battleSys = btlSubscreen->battleSys;
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(battleSys);
    u32 battleType = BattleSystem_GetBattleType(battleSys);
    int menu = btlSubscreen->activeMenuConfigIndex;
    int cx = btlSubscreen->cursor.x;
    int cy = btlSubscreen->cursor.y;
    int i;

    frame->numButtons = 0;
    frame->numMoves = 0;
    for (i = 0; i < SIM_HUDHD_MAX_BUTTONS; i++) {
        btnTouchIdx[i] = -1;
    }
    for (i = 0; i < SIM_HUDHD_MAX_MOVES; i++) {
        moveTouchIdx[i] = -1;
    }

    if (menu == HUD_MENU_IDLE || menu < 0) {
        return;
    }

    if (menu >= 13 && menu <= 17) {
        String *yesStr = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_Yes);
        String *noStr = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_No);

        SIM_HudHD_Button *b0 = &frame->buttons[0];
        b0->visible = 1;
        b0->style = SIM_HUDHD_BUTTON_YES;
        b0->rect = HdPanelRect((float)PANEL_YESNO_Y, 20.0f);
        HudStringToUtf8(yesStr, b0->label, sizeof(b0->label));
        b0->selected = (cy == 0) ? 1 : 0;
        b0->enabled = 1;
        btnTouchIdx[0] = 0;

        SIM_HudHD_Button *b1 = &frame->buttons[1];
        b1->visible = 1;
        b1->style = SIM_HUDHD_BUTTON_NO;
        b1->rect = HdPanelRect((float)PANEL_YESNO_Y + 24.0f, 20.0f);
        HudStringToUtf8(noStr, b1->label, sizeof(b1->label));
        b1->selected = (cy == 1) ? 1 : 0;
        b1->enabled = 1;
        btnTouchIdx[1] = 1;

        frame->numButtons = 2;
        String_Free(yesStr);
        String_Free(noStr);
        return;
    }

    if (menu == HUD_MENU_MOVE) {
        MoveSelectData *moveData = &btlSubscreen->activeMenuData.moveData;
        for (i = 0; i < 4; i++) {
            int col = i & 1;
            int row = i >> 1;
            SIM_HudHD_MoveCard *mc = &frame->moves[i];

            if (moveData->moveIDs[i] == 0) {
                mc->visible = 0;
                continue;
            }
            {
                String *nameStr = MessageUtil_MoveName(moveData->moveIDs[i], HEAP_ID_BATTLE);
                u32 moveClass = MoveTable_LoadParam(moveData->moveIDs[i], MOVEATTRIBUTE_CLASS);
                mc->visible = 1;
                mc->rect = HdPanelRect(HdMoveCardY(i), HdMoveCardH());
                HudStringToUtf8(nameStr, mc->name, sizeof(mc->name));
                mc->type = (int)MoveTable_LoadParam(moveData->moveIDs[i], MOVEATTRIBUTE_TYPE);
                if (moveClass == CLASS_PHYSICAL) {
                    mc->category = SIM_HUDHD_CAT_PHYSICAL;
                } else if (moveClass == CLASS_SPECIAL) {
                    mc->category = SIM_HUDHD_CAT_SPECIAL;
                } else {
                    mc->category = SIM_HUDHD_CAT_STATUS;
                }
                mc->pp = moveData->currPP[i];
                mc->maxPp = moveData->maxPP[i];
                mc->effectiveness = HdHudEffectiveness(battleSys, btlSubscreen, moveData->moveIDs[i]);
                mc->selected = (cx == col && cy == row) ? 1 : 0;
                mc->enabled = (moveData->currPP[i] > 0) ? 1 : 0;
                moveTouchIdx[i] = 1 + i;
                String_Free(nameStr);
            }
        }
        frame->numMoves = 4;

        if (moveData->megaEvolutionAvailable) {
            BattleContext *ctx = BattleSystem_GetBattleContext(battleSys);
            int battler = BattleSystem_GetBattlerOfType(battleSys, btlSubscreen->battlerType);
            int on = (ctx != NULL && ctx->megaEvolutionTriggered[battler]) ? 1 : 0;
            String *megaStr = MessageLoader_GetNewString(msgLoader, 1272); // "MEGA"
            SIM_HudHD_Button *mb = &frame->buttons[frame->numButtons];
            mb->visible = 1;
            mb->style = SIM_HUDHD_BUTTON_MEGA;
            mb->rect = HdPanelRect(HdMoveCardY(4), 18.0f);
            HudStringToUtf8(megaStr, mb->label, sizeof(mb->label));
            mb->selected = (cy == 2 && cx == 0) ? 1 : 0;
            mb->enabled = 1;
            mb->toggled = on;
            btnTouchIdx[frame->numButtons] = 5;
            frame->numButtons++;
            String_Free(megaStr);
        }

        {
            String *cancelStr = NULL;
            SIM_HudHD_Button *cb = &frame->buttons[frame->numButtons];
            cb->visible = 1;
            cb->style = SIM_HUDHD_BUTTON_CANCEL;
            // CANCEL under the MEGA toggle, or in its place
            cb->rect = moveData->megaEvolutionAvailable
                ? HdPanelRect(HdMoveCardY(4) + 21.0f, 18.0f)
                : HdPanelRect(HdMoveCardY(4), 18.0f);
            snprintf(cb->label, sizeof(cb->label), "Back");
            cb->selected = (cy == 2 && (cx == 1 || !moveData->megaEvolutionAvailable)) ? 1 : 0;
            cb->enabled = 1;
            btnTouchIdx[frame->numButtons] = 0;
            frame->numButtons++;
            (void)cancelStr;
        }
        return;
    }

    if (menu == HUD_MENU_TARGET) {
        TargetSelectData *data = &btlSubscreen->activeMenuData.targetSelectData;
        StringTemplate *template = BattleSystem_GetStringTemplate(battleSys);
        int layout = btlSubscreen->targetingLayout;
        BOOL isMultiTarget = (layout == 1 || layout == 2 || layout == 3 || layout == 5 || layout == 7);
        BOOL cancelSel = isMultiTarget ? (cy > 0) : (cy == 2);
        u8 battlersByType[6];
        static const u8 sGridTypeIdx[2][2] = { { 5, 3 }, { 2, 4 } };
        static const u8 sGridTouchIdx[2][2] = { { 3, 1 }, { 0, 2 } };
        int row, col;

        BattleSystem_SetBattlersByType(battleSys, battlersByType);

        for (row = 0; row < 2; row++) {
            for (col = 0; col < 2; col++) {
                int battlerIndex = battlersByType[sGridTypeIdx[row][col]];
                SIM_HudHD_Button *tb = &frame->buttons[frame->numButtons];
                BOOL selected = isMultiTarget
                    ? ((!cancelSel) && WideHudTargetMultiSelected(layout, row, col))
                    : ((!cancelSel) && (cy == row && cx == col));

                // One button per row: the foes on top, the allies below
                tb->rect = HdPanelRect((float)PANEL_TARGET_ROW_Y(row, col), (float)PANEL_TARGET_H);
                tb->style = SIM_HUDHD_BUTTON_GENERIC;
                tb->selected = selected ? 1 : 0;
                if (data->targetMonData[battlerIndex].isPresent) {
                    String *fmt = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_HealthBoxPokemonName);
                    String *msg = String_Init(32, HEAP_ID_BATTLE);
                    Pokemon *mon = BattleSystem_GetPartyPokemon(battleSys, battlerIndex, data->targetMonData[battlerIndex].partySlot);
                    StringTemplate_SetNickname(template, 0, Pokemon_GetBoxPokemon(mon));
                    StringTemplate_Format(template, msg, fmt);
                    tb->visible = 1;
                    tb->enabled = 1;
                    HudStringToUtf8(msg, tb->label, sizeof(tb->label));
                    String_Free(msg);
                    String_Free(fmt);
                    btnTouchIdx[frame->numButtons] = sGridTouchIdx[row][col];
                    frame->numButtons++;
                }
            }
        }

        {
            SIM_HudHD_Button *cb = &frame->buttons[frame->numButtons];
            cb->visible = 1;
            cb->style = SIM_HUDHD_BUTTON_CANCEL;
            cb->rect = HdPanelRect((float)PANEL_TARGET_CANCEL_Y, (float)PANEL_TARGET_H);
            snprintf(cb->label, sizeof(cb->label), "Back");
            cb->selected = cancelSel ? 1 : 0;
            cb->enabled = 1;
            btnTouchIdx[frame->numButtons] = 4;
            frame->numButtons++;
        }
        return;
    }

    if (menu >= 1 && menu <= 10) {
        if (menu == 5 || menu == 6) {
            SIM_HudHD_Button *b = &frame->buttons[0];
            b->visible = 1;
            b->style = SIM_HUDHD_BUTTON_FIGHT;
            b->rect = HdPanelRect((float)PANEL_CMD_Y, (float)(PANEL_CMD_H + 5));
            snprintf(b->label, sizeof(b->label), "Battle");
            b->selected = 1;
            b->enabled = 1;
            btnTouchIdx[0] = 0;
            frame->numButtons = 1;
            return;
        }

        if (menu == 9 || menu == 10) {
            SIM_HudHD_Button *b0 = &frame->buttons[0];
            SIM_HudHD_Button *b1 = &frame->buttons[1];

            b0->visible = 1;
            b0->style = SIM_HUDHD_BUTTON_FIGHT;
            b0->rect = HdPanelRect((float)PANEL_CMD_Y, (float)PANEL_CMD_H);
            snprintf(b0->label, sizeof(b0->label), "Ball");
            b0->selected = (cy == 0) ? 1 : 0;
            b0->enabled = 1;
            btnTouchIdx[0] = 0;

            b1->visible = 1;
            b1->style = SIM_HUDHD_BUTTON_RUN;
            b1->rect = HdPanelRect((float)(PANEL_CMD_Y + PANEL_CMD_STEP), (float)PANEL_CMD_H);
            snprintf(b1->label, sizeof(b1->label), "Run");
            b1->selected = (cy == 1) ? 1 : 0;
            b1->enabled = 1;
            btnTouchIdx[1] = 1;

            frame->numButtons = 2;
            return;
        }

        if (BdspHudHasWildQuickBall(btlSubscreen, menu)) {
            SIM_HudHD_Button *qb = &frame->buttons[frame->numButtons];
            qb->visible = 1;
            qb->style = SIM_HUDHD_BUTTON_QUICK_BALL;
            qb->rect = HdPanelRect((float)PANEL_CMD_PILL_Y, (float)PANEL_CMD_PILL_H);
            snprintf(qb->label, sizeof(qb->label), "Ball");
            qb->selected = 0;
            qb->enabled = 1;
            btnTouchIdx[frame->numButtons] = 1;
            frame->numButtons++;
        }

        {
            const char *fightLbl = (battleType & BATTLE_TYPE_SAFARI) ? "Ball" : "Battle";
            const char *partyLbl = (battleType & BATTLE_TYPE_SAFARI) ? "Mud" : "Pok\xC3\xA9mon";
            const char *bagLbl = (battleType & BATTLE_TYPE_SAFARI) ? "Bait" : "Bag";
            const char *runLbl = btlSubscreen->activeMenuData.actionData.isWaitingForPartner ? "Back" : "Run";
            SIM_HudHD_Button *b;

            b = &frame->buttons[frame->numButtons];
            b->visible = 1;
            b->style = SIM_HUDHD_BUTTON_FIGHT;
            b->rect = HdPanelRect((float)PANEL_CMD_Y, (float)PANEL_CMD_H);
            snprintf(b->label, sizeof(b->label), "%s", fightLbl);
            b->selected = (cy == 0) ? 1 : 0;
            b->enabled = 1;
            btnTouchIdx[frame->numButtons++] = 0;

            b = &frame->buttons[frame->numButtons];
            b->visible = 1;
            b->style = SIM_HUDHD_BUTTON_POKEMON;
            b->rect = HdPanelRect((float)(PANEL_CMD_Y + PANEL_CMD_STEP), (float)PANEL_CMD_H);
            snprintf(b->label, sizeof(b->label), "%s", partyLbl);
            b->selected = (cy == 1 && cx == 2) ? 1 : 0;
            b->enabled = 1;
            btnTouchIdx[frame->numButtons++] = 2;

            b = &frame->buttons[frame->numButtons];
            b->visible = 1;
            b->style = SIM_HUDHD_BUTTON_BAG;
            b->rect = HdPanelRect((float)(PANEL_CMD_Y + 2 * PANEL_CMD_STEP), (float)PANEL_CMD_H);
            snprintf(b->label, sizeof(b->label), "%s", bagLbl);
            b->selected = (cy == 1 && cx == 0) ? 1 : 0;
            b->enabled = 1;
            btnTouchIdx[frame->numButtons++] = 1;

            b = &frame->buttons[frame->numButtons];
            b->visible = 1;
            b->style = SIM_HUDHD_BUTTON_RUN;
            b->rect = HdPanelRect((float)(PANEL_CMD_Y + 3 * PANEL_CMD_STEP), (float)PANEL_CMD_H);
            snprintf(b->label, sizeof(b->label), "%s", runLbl);
            b->selected = (cy == 1 && cx == 1) ? 1 : 0;
            b->enabled = 1;
            btnTouchIdx[frame->numButtons++] = 3;
        }
    }
}

static int HdHudTouchButtonIndex(BattleSubscreen *btlSubscreen, int x, int y)
{
    SIM_HudHD_Frame frame;
    int btnTouchIdx[SIM_HUDHD_MAX_BUTTONS];
    int moveTouchIdx[SIM_HUDHD_MAX_MOVES];
    int i;

    if (btlSubscreen == NULL || x < 0 || x >= WIDE_HUD_WIDTH_PX || y < 0 || y >= HW_LCD_HEIGHT) {
        return -1;
    }

    memset(&frame, 0, sizeof(frame));
    HdHudPopulateButtonsAndMoves(btlSubscreen, &frame, btnTouchIdx, moveTouchIdx);

    for (i = 0; i < frame.numMoves; i++) {
        if (!frame.moves[i].visible) {
            continue;
        }
        {
            SIM_HudHD_Rect r = frame.moves[i].rect;
            if ((float)x >= r.x && (float)x < r.x + r.w && (float)y >= r.y && (float)y < r.y + r.h) {
                return moveTouchIdx[i];
            }
        }
    }
    for (i = 0; i < frame.numButtons; i++) {
        if (!frame.buttons[i].visible) {
            continue;
        }
        {
            SIM_HudHD_Rect r = frame.buttons[i].rect;
            if ((float)x >= r.x && (float)x < r.x + r.w && (float)y >= r.y && (float)y < r.y + r.h) {
                return btnTouchIdx[i];
            }
        }
    }
    return -1;
}

static int HdHudMapStatus(const HealthBox *hb, Pokemon *mon)
{
    if (hb->curHP <= 0 && hb->type != HEALTHBOX_TYPE_SAFARI_ZONE && hb->type != HEALTHBOX_TYPE_PAL_PARK) {
        return SIM_HUDHD_STATUS_FNT;
    }
    switch (hb->status) {
    case BATTLE_ANIMATION_ASLEEP:
        return SIM_HUDHD_STATUS_SLP;
    case BATTLE_ANIMATION_POISONED:
        if (mon != NULL && (Pokemon_GetValue(mon, MON_DATA_STATUS, NULL) & MON_CONDITION_TOXIC)) {
            return SIM_HUDHD_STATUS_TOX;
        }
        return SIM_HUDHD_STATUS_PSN;
    case BATTLE_ANIMATION_BURNED:
        return SIM_HUDHD_STATUS_BRN;
    case BATTLE_ANIMATION_FROZEN:
        return SIM_HUDHD_STATUS_FRZ;
    case BATTLE_ANIMATION_PARALYZED:
        return SIM_HUDHD_STATUS_PAR;
    default:
        return SIM_HUDHD_STATUS_NONE;
    }
}

static SIM_HudHD_Rect HdHudCardRect(u8 healthboxType)
{
    switch (healthboxType) {
    case HEALTHBOX_TYPE_PLAYER_SOLO:
    case HEALTHBOX_TYPE_SAFARI_ZONE:
    case HEALTHBOX_TYPE_PAL_PARK:
        return (SIM_HudHD_Rect){ 8.0f, 144.0f, 110.0f, 33.0f };
    case HEALTHBOX_TYPE_ENEMY_SOLO:
        return (SIM_HudHD_Rect){ 234.0f, 8.0f, 100.0f, 22.0f };
    case HEALTHBOX_TYPE_PLAYER_SLOT_1:
        return (SIM_HudHD_Rect){ 8.0f, 118.0f, 102.0f, 29.0f };
    case HEALTHBOX_TYPE_PLAYER_SLOT_2:
        return (SIM_HudHD_Rect){ 8.0f, 149.0f, 102.0f, 29.0f };
    case HEALTHBOX_TYPE_ENEMY_SLOT_1:
        return (SIM_HudHD_Rect){ 236.0f, 6.0f, 98.0f, 21.0f };
    case HEALTHBOX_TYPE_ENEMY_SLOT_2:
        return (SIM_HudHD_Rect){ 236.0f, 29.0f, 98.0f, 21.0f };
    default:
        return (SIM_HudHD_Rect){ 8.0f, 144.0f, 110.0f, 33.0f };
    }
}

// What the card shows while a bar moves. An idle hpTemp of zero means no
// animation, which is why this can't just accept zero: only a Fast HP task
// that says it's mid-animation gets its zero endpoint believed.
static void HdHudAnimatedHP(const HealthBox *hb, float *animHp, int *dispHp)
{
    if (hb->hpTemp != (-0x7fffffff - 1) && (hb->hpTemp > 0 || hb->fastHPGaugeActive)) {
        if (hb->maxHP < 48) {
            *animHp = (float)hb->hpTemp / 256.0f;
            *dispHp = (hb->hpTemp >> 8) + ((hb->hpTemp & 0xFF) > 0 ? 1 : 0);
        } else {
            *animHp = (float)hb->hpTemp;
            *dispHp = hb->hpTemp;
        }
    } else {
        *animHp = (float)hb->curHP;
        *dispHp = hb->curHP;
    }
}

static void HdHudFillCard(BattleSystem *battleSys, const HealthBox *hb, SIM_HudHD_Card *card)
{
    u32 battleType = BattleSystem_GetBattleType(battleSys);
    BOOL isPlayer;
    Pokemon *mon;
    float animHp;
    int dispHp;

    if (hb == NULL || hb->mainSprite == NULL || !hb->hdVisible) {
        card->visible = 0;
        return;
    }
    if (hb->maxHP <= 0 && hb->type != HEALTHBOX_TYPE_SAFARI_ZONE && hb->type != HEALTHBOX_TYPE_PAL_PARK) {
        card->visible = 0;
        return;
    }

    isPlayer = (hb->type == HEALTHBOX_TYPE_PLAYER_SOLO
        || hb->type == HEALTHBOX_TYPE_PLAYER_SLOT_1
        || hb->type == HEALTHBOX_TYPE_PLAYER_SLOT_2
        || hb->type == HEALTHBOX_TYPE_SAFARI_ZONE
        || hb->type == HEALTHBOX_TYPE_PAL_PARK);

    card->visible = 1;
    card->isPlayer = isPlayer ? 1 : 0;
    card->rect = HdHudCardRect(hb->type);
    card->level = hb->level;
    card->alpha = 1.0f;

    if (hb->scrollDirection == HEALTHBOX_SCROLL_OUT && hb->doneScrolling) {
        card->alpha = 0.0f;
    }

    if (hb->type == HEALTHBOX_TYPE_SAFARI_ZONE || hb->type == HEALTHBOX_TYPE_PAL_PARK) {
        snprintf(card->name, sizeof(card->name), "%s",
            (hb->type == HEALTHBOX_TYPE_SAFARI_ZONE) ? "Safari Balls" : "Park Balls");
        card->gender = SIM_HUDHD_GENDER_NONE;
        card->hpFrac = 1.0f;
        card->hp = hb->numSafariBalls;
        card->maxHp = 30;
        card->showHpNumbers = 1;
        card->showExp = 0;
        card->expFrac = 0.0f;
        card->status = SIM_HUDHD_STATUS_NONE;
        card->caught = 0;
        return;
    }

    mon = BattleSystem_GetPartyPokemon(battleSys, hb->battler, hb->selectedPartySlot);
    if (mon != NULL) {
        String *nick = String_Init(MON_NAME_LEN + 4, HEAP_ID_BATTLE);
        Pokemon_GetValue(mon, MON_DATA_NICKNAME_STRING, nick);
        HudStringToUtf8(nick, card->name, sizeof(card->name));
        String_Free(nick);
    }

    if (hb->gender == GENDER_MALE) {
        card->gender = SIM_HUDHD_GENDER_MALE;
    } else if (hb->gender == GENDER_FEMALE) {
        card->gender = SIM_HUDHD_GENDER_FEMALE;
    } else {
        card->gender = SIM_HUDHD_GENDER_NONE;
    }

    HdHudAnimatedHP(hb, &animHp, &dispHp);

    card->maxHp = hb->maxHP;
    card->hp = dispHp;
    card->hpFrac = (hb->maxHP > 0) ? (animHp / (float)hb->maxHP) : 0.0f;
    if (card->hpFrac < 0.0f) {
        card->hpFrac = 0.0f;
    } else if (card->hpFrac > 1.0f) {
        card->hpFrac = 1.0f;
    }
    card->showHpNumbers = isPlayer ? 1 : 0;

    if (hb->type == HEALTHBOX_TYPE_PLAYER_SOLO && hb->level < MAX_POKEMON_LEVEL && hb->maxExp > 0) {
        float animExp;
        if (hb->expTemp != (-0x7fffffff - 1) && hb->expTemp > 0) {
            animExp = (hb->maxExp < 64) ? ((float)hb->expTemp / 256.0f) : (float)hb->expTemp;
        } else {
            animExp = (float)hb->curExp;
        }
        card->showExp = 1;
        card->expFrac = animExp / (float)hb->maxExp;
        if (card->expFrac < 0.0f) {
            card->expFrac = 0.0f;
        } else if (card->expFrac > 1.0f) {
            card->expFrac = 1.0f;
        }
    } else {
        card->showExp = 0;
        card->expFrac = 0.0f;
    }

    card->status = HdHudMapStatus(hb, mon);
    card->caught = (!isPlayer && !(battleType & BATTLE_TYPE_TRAINER) && hb->caughtSpecies) ? 1 : 0;
}

static int HdHudBallState(Pokemon *mon)
{
    u32 hp, status;
    if (mon == NULL || Pokemon_GetValue(mon, MON_DATA_IS_EGG, NULL)) {
        return SIM_HUDHD_BALL_EMPTY;
    }
    hp = Pokemon_GetValue(mon, MON_DATA_HP, NULL);
    if (hp == 0) {
        return SIM_HUDHD_BALL_FAINTED;
    }
    status = Pokemon_GetValue(mon, MON_DATA_STATUS, NULL);
    if (status & MON_CONDITION_ANY) {
        return SIM_HUDHD_BALL_STATUS;
    }
    return SIM_HUDHD_BALL_OK;
}

static void HdHudFillPartyStrip(BattleSystem *battleSys, int battler, SIM_HudHD_Rect rect,
    BOOL visible, SIM_HudHD_PartyStrip *strip)
{
    Party *party;
    int count, i;

    strip->visible = visible ? 1 : 0;
    strip->rect = rect;
    strip->count = 0;
    for (i = 0; i < 6; i++) {
        strip->balls[i] = SIM_HUDHD_BALL_EMPTY;
    }
    if (!visible) {
        return;
    }

    party = BattleSystem_GetParty(battleSys, battler);
    if (party == NULL) {
        return;
    }
    count = Party_GetCurrentCount(party);
    if (count > 6) {
        count = 6;
    }
    // Always draw 6 slots (unused slots remain SIM_HUDHD_BALL_EMPTY).
    strip->count = 6;
    for (i = 0; i < count; i++) {
        strip->balls[i] = HdHudBallState(Party_GetPokemonBySlotIndex(party, i));
    }
}

static u32 HdHudHashBytes(const void *data, size_t len)
{
    const u8 *p = (const u8 *)data;
    u32 h = 2166136261u;
    size_t i;
    for (i = 0; i < len; i++) {
        h ^= p[i];
        h *= 16777619u;
    }
    return h;
}

static void HdHudDumpFrame(const SIM_HudHD_Frame *frame)
{
    const char *path = getenv("SIM_HUDHD_DUMP");
    u32 h;
    FILE *f;
    int i, j;

    if (path == NULL || path[0] == '\0') {
        return;
    }
    h = HdHudHashBytes(frame, sizeof(*frame));
    if (sHud.hasDumped && h == sHud.lastDumpHash) {
        return;
    }
    sHud.lastDumpHash = h;
    sHud.hasDumped = TRUE;

    f = fopen(path, "a");
    if (f == NULL) {
        return;
    }

    fprintf(f, "{\"active\":%d,\"canvas\":[%.0f,%.0f],\"cards\":[",
        frame->active, frame->canvasW, frame->canvasH);
    for (i = 0; i < SIM_HUDHD_MAX_CARDS; i++) {
        const SIM_HudHD_Card *c = &frame->cards[i];
        if (i > 0) {
            fprintf(f, ",");
        }
        fprintf(f, "{\"visible\":%d,\"isPlayer\":%d,\"rect\":[%.0f,%.0f,%.0f,%.0f],"
            "\"name\":\"%s\",\"gender\":%d,\"level\":%d,\"hpFrac\":%.3f,"
            "\"hp\":%d,\"maxHp\":%d,\"showHpNumbers\":%d,\"expFrac\":%.3f,"
            "\"showExp\":%d,\"status\":%d,\"caught\":%d,\"alpha\":%.2f}",
            c->visible, c->isPlayer, c->rect.x, c->rect.y, c->rect.w, c->rect.h,
            c->name, c->gender, c->level, c->hpFrac, c->hp, c->maxHp,
            c->showHpNumbers, c->expFrac, c->showExp, c->status, c->caught, c->alpha);
    }
    fprintf(f, "],\"partyStrips\":[");
    for (i = 0; i < 2; i++) {
        const SIM_HudHD_PartyStrip *ps = &frame->partyStrips[i];
        if (i > 0) {
            fprintf(f, ",");
        }
        fprintf(f, "{\"visible\":%d,\"count\":%d,\"balls\":[", ps->visible, ps->count);
        for (j = 0; j < 6; j++) {
            fprintf(f, "%s%d", j > 0 ? "," : "", ps->balls[j]);
        }
        fprintf(f, "]}");
    }
    fprintf(f, "],\"numButtons\":%d,\"buttons\":[", frame->numButtons);
    for (i = 0; i < frame->numButtons; i++) {
        const SIM_HudHD_Button *b = &frame->buttons[i];
        if (i > 0) {
            fprintf(f, ",");
        }
        fprintf(f, "{\"style\":%d,\"rect\":[%.0f,%.0f,%.0f,%.0f],\"label\":\"%s\",\"selected\":%d,\"enabled\":%d,\"toggled\":%d}",
            b->style, b->rect.x, b->rect.y, b->rect.w, b->rect.h, b->label, b->selected, b->enabled, b->toggled);
    }
    fprintf(f, "],\"numMoves\":%d,\"moves\":[", frame->numMoves);
    for (i = 0; i < frame->numMoves; i++) {
        const SIM_HudHD_MoveCard *m = &frame->moves[i];
        if (i > 0) {
            fprintf(f, ",");
        }
        fprintf(f, "{\"visible\":%d,\"rect\":[%.0f,%.0f,%.0f,%.0f],\"name\":\"%s\",\"type\":%d,\"category\":%d,\"pp\":%d,\"maxPp\":%d,\"eff\":%d,\"selected\":%d,\"enabled\":%d}",
            m->visible, m->rect.x, m->rect.y, m->rect.w, m->rect.h, m->name, m->type, m->category, m->pp, m->maxPp, m->effectiveness, m->selected, m->enabled);
    }
    fprintf(f, "]}\n");
    fclose(f);
}

// Gen 5: battle.gif hides the healthboxes (and the text box, see battle_textbox.c)
// for the length of every move animation and brings them back, in one frame each way,
// when it ends (sheet s05 tiles 15-19, s06 tiles 9-14). Only the move animations
// themselves (WAZAEFFECT/WE); the sub-animations (status, stat change, ball shake)
// keep the boxes up. The draw flags are saved and only the ones this hid come back.
static struct {
    BOOL hidden;
    u8 main[MAX_BATTLERS];
    u8 arrow[MAX_BATTLERS];
} sMoveAnimHide;

static void HudGen5MoveAnimHide(BattleSystem *battleSys)
{
    BattleAnimSystem *animSys;
    BOOL active;
    int i, maxBattlers;

    animSys = (battleSys != NULL) ? BattleSystem_GetBattleAnimSystem(battleSys) : NULL;
    active = SIM_Battle3D_IsEnabled() && (MegaCinematic_Active()
        || (animSys != NULL && BattleAnimSystem_IsMoveActive(animSys)
            && animSys->moveArcID == NARC_INDEX_WAZAEFFECT__WE));
    // Healthboxes come back with the camera, not when the animation ends (BW2 / battle.gif)
    if (!active && sMoveAnimHide.hidden && SIM_Battle3D_IsEnabled() && BattleGen5Cam_IsCameraAwayFromHome()) {
        active = TRUE;
    }

    if (active == sMoveAnimHide.hidden || battleSys == NULL) {
        return;
    }

    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > MAX_BATTLERS) {
        maxBattlers = MAX_BATTLERS;
    }

    for (i = 0; i < maxBattlers; i++) {
        HealthBox *hb = BattleSystem_GetHealthBox(battleSys, i);

        if (hb == NULL) {
            continue;
        }
        if (active) {
            sMoveAnimHide.main[i] = (hb->mainSprite != NULL && ManagedSprite_GetDrawFlag(hb->mainSprite)) ? 1 : 0;
            sMoveAnimHide.arrow[i] = (hb->arrowSprite != NULL && ManagedSprite_GetDrawFlag(hb->arrowSprite)) ? 1 : 0;
            if (sMoveAnimHide.main[i]) {
                ManagedSprite_SetDrawFlag(hb->mainSprite, FALSE);
            }
            if (sMoveAnimHide.arrow[i]) {
                ManagedSprite_SetDrawFlag(hb->arrowSprite, FALSE);
            }
        } else {
            if (sMoveAnimHide.main[i] && hb->mainSprite != NULL && !ManagedSprite_GetDrawFlag(hb->mainSprite)) {
                ManagedSprite_SetDrawFlag(hb->mainSprite, TRUE);
            }
            if (sMoveAnimHide.arrow[i] && hb->arrowSprite != NULL && !ManagedSprite_GetDrawFlag(hb->arrowSprite)) {
                ManagedSprite_SetDrawFlag(hb->arrowSprite, TRUE);
            }
            sMoveAnimHide.main[i] = 0;
            sMoveAnimHide.arrow[i] = 0;
        }
    }
    sMoveAnimHide.hidden = active;
}

BOOL BattleHud_IsGen5MoveAnimHidden(void)
{
    return sMoveAnimHide.hidden;
}

void BattleHud_SyncFrame(BattleSystem *battleSys)
{
    SIM_HudHD_Frame frame;
    int maxBattlers, i;
    BOOL anyPlayerCard = FALSE;
    BOOL anyEnemyCard = FALSE;
    u32 battleType;
    int btnTouchIdx[SIM_HUDHD_MAX_BUTTONS];
    int moveTouchIdx[SIM_HUDHD_MAX_MOVES];

    HudGen5MoveAnimHide(battleSys);
    HudSyncAuraCrests(battleSys);

    if (battleSys == NULL || !BattleHud_IsHdMode()) {
        return;
    }

    memset(&frame, 0, sizeof(frame));
    frame.active = 1;
    frame.canvasW = (float)WIDE_HUD_WIDTH_PX;
    frame.canvasH = (float)HW_LCD_HEIGHT;

    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > SIM_HUDHD_MAX_CARDS) {
        maxBattlers = SIM_HUDHD_MAX_CARDS;
    }
    for (i = 0; i < maxBattlers; i++) {
        BattlerData *bd = BattleSystem_GetBattlerData(battleSys, i);
        HealthBox *hb = (bd != NULL) ? BattlerData_GetHealthBox(bd) : NULL;
        HdHudFillCard(battleSys, hb, &frame.cards[i]);
        if (frame.cards[i].visible) {
            if (frame.cards[i].isPlayer) {
                anyPlayerCard = TRUE;
            } else {
                anyEnemyCard = TRUE;
            }
        }
    }

    battleType = BattleSystem_GetBattleType(battleSys);
    if (battleType & (BATTLE_TYPE_SAFARI | BATTLE_TYPE_PAL_PARK)) {
        anyPlayerCard = FALSE;
    }
    HdHudFillPartyStrip(battleSys, BATTLER_PLAYER_1,
        (battleType & BATTLE_TYPE_DOUBLES)
            ? (SIM_HudHD_Rect){ 8.0f, 180.0f, 102.0f, 10.0f }
            : (SIM_HudHD_Rect){ 8.0f, 179.0f, 110.0f, 10.0f },
        anyPlayerCard, &frame.partyStrips[0]);
    HdHudFillPartyStrip(battleSys, BATTLER_ENEMY_1,
        (battleType & BATTLE_TYPE_DOUBLES)
            ? (SIM_HudHD_Rect){ 236.0f, 52.0f, 98.0f, 10.0f }
            : (SIM_HudHD_Rect){ 234.0f, 32.0f, 100.0f, 11.0f },
        anyEnemyCard && (battleType & BATTLE_TYPE_TRAINER), &frame.partyStrips[1]);

    if (sHud.activeSubscreen != NULL && !SIM_Battle3D_IsEnabled()) {
        HdHudPopulateButtonsAndMoves(sHud.activeSubscreen, &frame, btnTouchIdx, moveTouchIdx);
    }

    BattleGen5Dialogue_FillFrame(battleSys, &frame);
    if (SIM_Battle3D_Gen5Enabled()) {
        int ci, bi;
        int visButtons = 0, visMoves = 0;
        BOOL enemyCardVis = FALSE, playerCardVis = FALSE;
        BOOL menuOpen;
        BOOL isDoubles = (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) ? TRUE : FALSE;
        for (bi = 0; bi < frame.numButtons && bi < SIM_HUDHD_MAX_BUTTONS; ++bi) {
            if (frame.buttons[bi].visible && frame.buttons[bi].rect.h > 0.5f) visButtons++;
        }
        for (bi = 0; bi < frame.numMoves && bi < SIM_HUDHD_MAX_MOVES; ++bi) {
            if (frame.moves[bi].visible && frame.moves[bi].rect.h > 0.5f) visMoves++;
        }
        menuOpen = (visButtons > 0 || visMoves > 0 || sHud.windowAdded) ? TRUE : FALSE;

        // Authentic Pokémon Platinum pixel-art HealthBoxes (healthbox.c) draw in Gen 5 mode;
        // hide duplicate HD cards and position party strips cleanly below them!
        frame.gen5Style = 1;
        for (ci = 0; ci < SIM_HUDHD_MAX_CARDS; ++ci) {
            if (frame.cards[ci].visible) {
                if (frame.cards[ci].isPlayer) playerCardVis = TRUE;
                else enemyCardVis = TRUE;
            }
            frame.cards[ci].visible = 0;
        }
        // Layout A: the foe's party strip hangs under its healthbox(es) in the scene's top
        // left (battle.gif's foe tray zone); the player's sits in the command panel beside its
        // healthbox, level with the box's lower half, and gives way to the menus.
        if (frame.partyStrips[1].visible) {
            frame.partyStrips[1].rect.x = 6.0f;
            frame.partyStrips[1].rect.y = enemyCardVis
                ? (float)(isDoubles ? 63 : (GEN5_LAYOUT_FOE_BOX_Y + 31))
                : (float)(GEN5_LAYOUT_FOE_BOX_Y + 8);
            frame.partyStrips[1].rect.w = 90.0f;
            frame.partyStrips[1].rect.h = 12.0f;
        }
        if (frame.partyStrips[0].visible) {
            if (menuOpen) {
                frame.partyStrips[0].visible = 0;
            } else {
                // 84 px: the renderer's minimum gen5 strip width (fx_hudhd.cpp). Just above the
                // player's healthbox(es), right-aligned but clear of the simulator's drawer tab at
                // the canvas edge.
                frame.partyStrips[0].rect.x = (float)(GEN5_LAYOUT_CANVAS_W - 10 - 84);
                frame.partyStrips[0].rect.y = (float)(isDoubles ? (GEN5_LAYOUT_PLAYER_BOX_Y + 42 - 67 - 14)
                                                                : (GEN5_LAYOUT_PLAYER_BOX_Y - 14));
                frame.partyStrips[0].rect.w = 84.0f;
                frame.partyStrips[0].rect.h = 12.0f;
                (void)playerCardVis;
            }
        }
    }

    HdHudDumpFrame(&frame);
    GameHudHD_Submit(&frame);
}

void BattleHud_Reset(void)
{
    SIM_HudHD_Frame frame;
    sHud.activeSubscreen = NULL;
    memset(&sMoveAnimHide, 0, sizeof(sMoveAnimHide));
    if (!BattleHud_IsHdMode()) {
        return;
    }
    memset(&frame, 0, sizeof(frame));
    frame.active = 0;
    frame.canvasW = (float)WIDE_HUD_WIDTH_PX;
    frame.canvasH = (float)HW_LCD_HEIGHT;
    HdHudDumpFrame(&frame);
    BattleGen5Dialogue_Reset();
    GameHudHD_Submit(&frame);
}

// Map a main-touch click (DS coords) to a touch-array button index for
// the current menu, mirroring the bottom screen's button layout.
static int HudTouchButtonIndex(BattleSubscreen *btlSubscreen, int x, int y)
{
    int menu = btlSubscreen->activeMenuConfigIndex;
    int col, row;

    if (SIM_Battle3D_IsEnabled()) {
        return CgTouch(btlSubscreen, x, y); // the compact corner HUD, both HUD styles
    }

    if (BattleHud_IsHdMode()) {
        return HdHudTouchButtonIndex(btlSubscreen, x, y);
    }

    if (BattleHud_IsWidePixelMode()) {
        return WideHudTouchButtonIndex(btlSubscreen, x, y);
    }

    // Strip at tiles (0,11,32,7) -> pixels y 88..144, full width.
    if (y < HUD_TILE_Y * 8 || y >= (HUD_TILE_Y + HUD_TILE_H) * 8) {
        return -1;
    }
    col = x < 128 ? 0 : 1;
    row = y < (HUD_TILE_Y + 3) * 8 ? 0 : 1;

    if (menu >= 13 && menu <= 17) {
        return row; // yes=0, no=1
    }
    if (menu == HUD_MENU_MOVE) {
        if (y >= (HUD_TILE_Y + 5) * 8) {
            // Mega strip (or Back on the right half, mirroring bottom bar)
            return x < 128 ? 5 : 0;
        }
        return 1 + row * 2 + col; // moves 1..4 at touch indices 1..4
    }
    if (menu == HUD_MENU_TARGET) {
        static const u8 layout[2][2] = { { 3, 1 }, { 0, 2 } };
        if (y >= (HUD_TILE_Y + 5) * 8) {
            return 4; // cancel strip area
        }
        return layout[row][col];
    }
    if (menu >= 1 && menu <= 10) {
        static const u8 layout[2][2] = { { 0, 3 }, { 1, 2 } };
        return layout[row][col]; // FIGHT, POKEMON / BAG, RUN
    }
    return -1;
}

// Test hook (headless has no main-screen click): SIM_DEBUG_HUD_TAPS="menu:x,y;menu:x,y;..." feeds
// canvas taps, in order, through the same path as a Mac click / iOS touch, each once its menu
// has been up for 45 updates.
static BOOL HudDebugTap(int menu, int *x, int *y)
{
    static const char *sPos = NULL;
    static BOOL sInit = FALSE;
    static int sWait = 0, sLastMenu = -1;
    int m, tx, ty, n = 0;

    if (!sInit) {
        sInit = TRUE;
        sPos = getenv("SIM_DEBUG_HUD_TAPS");
    }
    if (sPos == NULL || *sPos == '\0') {
        return FALSE;
    }
    if (menu != sLastMenu) {
        sLastMenu = menu;
        sWait = 0;
    }
    if (sscanf(sPos, "%d:%d,%d%n", &m, &tx, &ty, &n) != 3) {
        sPos = NULL;
        return FALSE;
    }
    if (m != menu || ++sWait < 45) {
        return FALSE;
    }
    sWait = 0;
    sPos += n;
    if (*sPos == ';') {
        sPos++;
    }
    *x = tx;
    *y = ty;
    return TRUE;
}

int BattleHud_Update(BattleSubscreen *btlSubscreen)
{
    int menu, cx, cy, touchX, touchY;
    BOOL hdMode;
    BOOL bdsp3d;
    BOOL widePixel;

    if (!BattleHud_IsEnabled() || btlSubscreen == NULL) {
        if (btlSubscreen != NULL) {
            sHud.activeSubscreen = NULL;
            HudHideInternal(btlSubscreen);
        }
        return -1;
    }

    menu = btlSubscreen->activeMenuConfigIndex;
    if (menu == HUD_MENU_IDLE || menu < 0) {
        sHud.activeSubscreen = NULL;
        HudHideInternal(btlSubscreen);
        return -1;
    }

    hdMode = BattleHud_IsHdMode();
    bdsp3d = SIM_Battle3D_IsEnabled();
    widePixel = BattleHud_IsWidePixelMode();

    // Wide layout: HUD is up on the top screen, bottom panel not needed.
    if (SIM_Wide_IsWideLayout()) {
        SIM_Wide_SetBattleTouchNeeded(0);
    }
    SIM_Wide_SetMainTouchEnabled(1);

    // Wild quick-ball shortcut: X opens Bag immediately in BDSP corner HUD.
    if ((bdsp3d || hdMode) && !btlSubscreen->isPanelSliding
        && BdspHudHasWildQuickBall(btlSubscreen, menu)
        && (gSystem.pressedKeys & PAD_BUTTON_X)) {
        return 1;
    }

    // Main-screen click: confirm like a bottom-screen touch.
    if (SIM_Wide_PollMainTouch(&touchX, &touchY) || HudDebugTap(menu, &touchX, &touchY)) {
        int button = HudTouchButtonIndex(btlSubscreen, touchX, touchY);
        if (button >= 0) {
            return button;
        }
        if (button == CG_TOUCH_HP_TOGGLE) {
            CgToggleHpDisplay(btlSubscreen->battleSys); // the HP hint: as START
        }
    }

    sHud.activeSubscreen = btlSubscreen;
    if (hdMode && !bdsp3d) {
        sHud.activeSubscreen = btlSubscreen;
        if (sHud.windowAdded) {
            HudHideInternal(btlSubscreen);
        }
        if (menu >= 1 && menu <= 12) {
            BdspHudClearBg1Lower(btlSubscreen->battleSys);
            Bg_ScheduleTilemapTransfer(BattleSystem_GetBgConfig(btlSubscreen->battleSys), BG_LAYER_MAIN_1);
        }
        return -1;
    }

    HudLiftHealthboxes(btlSubscreen, TRUE);
    cx = btlSubscreen->cursor.x;
    cy = btlSubscreen->cursor.y;

    if (sHud.windowAdded && sHud.wideModeWindow == widePixel && sHud.bdspModeWindow == bdsp3d
        && menu == sHud.lastMenu && cx == sHud.lastCursorX && cy == sHud.lastCursorY
        && menu != HUD_MENU_MOVE) {
        if (bdsp3d) {
            CgKeepTilemapIntact(btlSubscreen);
        } else if (widePixel) {
            WideHudKeepTilemapIntact(btlSubscreen);
        } else {
            HudLiftHealthboxes(btlSubscreen, TRUE);
        }
        return -1;
    }
    if (menu == HUD_MENU_MOVE && sHud.windowAdded && sHud.wideModeWindow == widePixel && sHud.bdspModeWindow == bdsp3d
        && menu == sHud.lastMenu && cx == sHud.lastCursorX && cy == sHud.lastCursorY) {
        MoveSelectData *md = &btlSubscreen->activeMenuData.moveData;
        BattleContext *ctx = BattleSystem_GetBattleContext(btlSubscreen->battleSys);
        int battler = BattleSystem_GetBattlerOfType(btlSubscreen->battleSys, btlSubscreen->battlerType);
        int on = md->megaEvolutionAvailable ? (ctx->megaEvolutionTriggered[battler] ? 1 : 0) : -1;
        BOOL same = (on == sHud.lastMega);
        int i;
        for (i = 0; i < 4; i++) {
            if (md->currPP[i] != sHud.lastMovePP[i]) {
                same = FALSE;
            }
        }
        if (same) {
            if (bdsp3d) {
                CgKeepTilemapIntact(btlSubscreen);
            } else if (widePixel) {
                WideHudKeepTilemapIntact(btlSubscreen);
            } else {
                HudLiftHealthboxes(btlSubscreen, TRUE);
            }
            return -1;
        }
    }

    if (bdsp3d) {
        CgDraw(btlSubscreen);
        sHud.lastMenu = menu;
        sHud.lastCursorX = cx;
        sHud.lastCursorY = cy;
        return -1;
    } else if (widePixel) {
        WideHudEnsureWindow(btlSubscreen, menu);

        if (menu == HUD_MENU_MOVE) {
            WideHudDrawMoves(btlSubscreen);
        } else if (menu == HUD_MENU_TARGET) {
            WideHudDrawTarget(btlSubscreen);
        } else if (menu >= 13 && menu <= 17) {
            WideHudDrawYesNo(btlSubscreen);
        } else {
            WideHudDrawAction(btlSubscreen);
        }
    } else {
        HudEnsureWindow(btlSubscreen);
        HudLiftHealthboxes(btlSubscreen, TRUE);

        Window_FillTilemap(&sHud.window, 0xFF);
        // Panel background: dark fill over the whole strip.
        HudFillRect(btlSubscreen, 1, 0, 0, HUD_TILE_W, HUD_TILE_H);

        if (menu == HUD_MENU_MOVE) {
            HudDrawMoves(btlSubscreen);
        } else if (menu == HUD_MENU_TARGET) {
            HudDrawTarget(btlSubscreen);
        } else if (menu >= 13 && menu <= 17) {
            HudDrawYesNo(btlSubscreen);
        } else {
            HudDrawAction(btlSubscreen);
        }
    }

    Window_ScheduleCopyToVRAM(&sHud.window);
    Bg_ScheduleTilemapTransfer(BattleSystem_GetBgConfig(btlSubscreen->battleSys), BG_LAYER_MAIN_1);
    sHud.lastMenu = menu;
    sHud.lastCursorX = cx;
    sHud.lastCursorY = cy;
    return -1;
}

BOOL BattleHud_IsWindowVisible(void)
{
    if (BattleHud_IsHdMode() && !SIM_Battle3D_IsEnabled() && sHud.activeSubscreen != NULL) {
        int menu = sHud.activeSubscreen->activeMenuConfigIndex;
        if (menu >= 1 && menu <= 12) {
            return TRUE;
        }
    }
    return sHud.windowAdded;
}

BOOL BattleHud_IsBdspCornerHud(void)
{
#ifdef SDK_PORT
    return BattleHud_IsEnabled() && (SIM_Battle3D_IsEnabled() || BattleHud_IsHdMode());
#else
    return FALSE;
#endif
}

int BattleHud_TopTouchButton(BattleSubscreen *btlSubscreen, int x, int y)
{
    if (!BattleHud_IsEnabled() || btlSubscreen == NULL) {
        return -1;
    }
    return HudTouchButtonIndex(btlSubscreen, x, y);
}

BOOL BattleHud_GetWindowDebug(int *tileX, int *tileY, int *tileW, int *tileH, int *menu)
{
    *tileX = sHud.winX;
    *tileY = sHud.winY;
    *tileW = sHud.winW;
    *tileH = sHud.winH;
    *menu = sHud.activeSubscreen != NULL ? sHud.activeSubscreen->activeMenuConfigIndex : -1;
    return sHud.windowAdded;
}

BOOL BattleHud_GetHintDebug(int *x, int *y, int *w, int *h)
{
    CgLayout L;
    int i, top = GEN5_LAYOUT_HINT_Y + GEN5_LAYOUT_HINT_H, right = 0;

    *x = *y = *w = *h = 0;
    if (!sHud.hintAdded || sHud.activeSubscreen == NULL || !CgBuildLayout(sHud.activeSubscreen, &L) || L.numHints == 0) {
        return FALSE;
    }
    for (i = 0; i < L.numHints; i++) {
        int cw = CgHintChipW(&L.hints[i], NULL) + 1;
        if (CG_HINT_ROW_Y(i) < top) {
            top = CG_HINT_ROW_Y(i);
        }
        if (cw > right) {
            right = cw;
        }
    }
    *x = GEN5_LAYOUT_HINT_X;
    *y = top;
    *w = right;
    *h = CG_HINT_ROW_Y(0) + CG_HINT_ROW_H - top;
    return TRUE;
}
