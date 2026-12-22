#include <nitro.h>
#include <string.h>

#include "constants/graphics.h"
#include "constants/narc.h"
#include "generated/genders.h"
#include "generated/text_banks.h"

#include "main_menu/main_menu_util.h"
#include "applications/title_screen.h"

#include "bg_window.h"
#include "field_overworld_state.h"
#include "font.h"
#include "game_start.h"
#include "graphics.h"
#include "gx_layers.h"
#include "heap.h"
#include "location.h"
#include "main.h"
#include "map_header_util.h"
#include "message.h"
#include "message_util.h"
#include "overlay_manager.h"
#include "palette.h"
#include "party.h"
#include "play_time.h"
#include "pokedex.h"
#include "pokemon.h"
#include "pokemon_icon.h"
#include "savedata.h"
#include "screen_fade.h"
#include "sound.h"
#include "sound_playback.h"
#include "string_gf.h"
#include "string_template.h"
#include "system.h"
#include "text.h"
#include "trainer_info.h"
#include "vram_transfer.h"

#ifdef SDK_PORT
#include "port/sim_wide.h"
#endif

#include "res/graphics/main_menu/main_menu_graphics.naix"
#include "res/text/bank/main_menu_options.h"
#include "save_player.h"

FS_EXTERN_OVERLAY(game_start);
FS_EXTERN_OVERLAY(game_opening);

/*
 * Dazzling Platinum main menu: a horizontal Continue / New Game card picker.
 *
 * Classic layout: both screens use a 256x192 layout; BG2 holds Continue and
 * BG3 holds New Game (8bpp, pre-rendered by tools/giratina_title/make_main_menu.py).
 * Wide layout (ScreenLayout=wide on GPU): single unified 342x192 16:9 screen on
 * Engine A (SIM_WIDE_SCENE_MENU_SINGLE) with Continue (trainer info + badges +
 * location + 6-slot animated party) on BG2, New Game on BG3, dynamic BG0 text
 * and icons, alpha crossfade, and mouse/touch click support.
 */

#define LAYER_TOP_TEXT        BG_LAYER_MAIN_0
#define LAYER_TOP_CONTINUE    BG_LAYER_MAIN_2
#define LAYER_TOP_NEW_GAME    BG_LAYER_MAIN_3
#define LAYER_BOTTOM_TEXT     BG_LAYER_SUB_0
#define LAYER_BOTTOM_CONTINUE BG_LAYER_SUB_2
#define LAYER_BOTTOM_NEW_GAME BG_LAYER_SUB_3

#define TEXT_PLTT_WHITE    1
#define TEXT_PLTT_SHADOW   2
#define TEXT_PLTT_LAVENDER 3
#define TEXT_COLOR_MAIN    TEXT_COLOR(TEXT_PLTT_WHITE, TEXT_PLTT_SHADOW, 0)
#define TEXT_COLOR_LEVEL   TEXT_COLOR(TEXT_PLTT_LAVENDER, TEXT_PLTT_SHADOW, 0)

// Palette indices reserved by the generator for the badge row.
#define BADGE_FILL_PLTT_IDX      32
#define BADGE_RIM_PLTT_IDX       40
#define WIDE_BADGE_FILL_PLTT_IDX 64
#define WIDE_BADGE_RIM_PLTT_IDX  72
#define NUM_BADGES               8

#define ICON_PLTT_SLOT       1
#define NUM_ICON_PLTTS       3
#define ICON_TILES_PER_FRAME (4 * 4)
#define ICON_TILES           (2 * ICON_TILES_PER_FRAME)
#define ICON_BASE_TILE       1
#define ICON_ANIM_FRAMES     12

#define STATS_WINDOW_BASE_TILE    1
#define LEVEL_WINDOWS_BASE_TILE   (ICON_BASE_TILE + MAX_PARTY_SIZE * ICON_TILES)
#define LEVEL_WINDOW_TILES        (4 * 2)
#define LOCATION_WINDOW_BASE_TILE (LEVEL_WINDOWS_BASE_TILE + MAX_PARTY_SIZE * LEVEL_WINDOW_TILES)

#define WIDE_MAIN_MENU_WIDTH           342
#define WIDE_STATS_WINDOW_BASE_TILE    (ICON_BASE_TILE + MAX_PARTY_SIZE * ICON_TILES)
#define WIDE_LEVEL_WINDOWS_BASE_TILE   (WIDE_STATS_WINDOW_BASE_TILE + 7 * 7)
#define WIDE_LOCATION_WINDOW_BASE_TILE (WIDE_LEVEL_WINDOWS_BASE_TILE + MAX_PARTY_SIZE * LEVEL_WINDOW_TILES)

#define STATS_VALUE_RIGHT         74
#define WIDE_STATS_VALUE_RIGHT    54
#define LEVEL_VALUE_RIGHT         28
#define LOCATION_VALUE_RIGHT      118
#define WIDE_LOCATION_VALUE_RIGHT 90

#define CROSSFADE_STEP 2
#define BLEND_MAX      16

enum MainMenuNextApp {
    NEXT_APP_TITLE_SCREEN = 0,
    NEXT_APP_LOAD_SAVE,
    NEXT_APP_GAME_INTRO,
};

enum MainMenuCard {
    MAIN_MENU_CARD_CONTINUE = 0,
    MAIN_MENU_CARD_NEW_GAME,
};

enum MainMenuAppState {
    MAIN_MENU_STATE_INIT = 0,
    MAIN_MENU_STATE_LOAD_GRAPHICS,
    MAIN_MENU_STATE_SELECT_CARD,
    MAIN_MENU_STATE_EXIT,
    MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION,
};

typedef struct MainMenuAppData {
    BgConfig *bgConfig;
    SaveData *saveData;
    Pokedex *pokedex;
    TrainerInfo *trainerInfo;
    PlayTime *playTime;
    BOOL pokedexObtained;
    BOOL isNewGame;
    BOOL wideMode;
    BOOL wideActive;
    enum MainMenuCard card;
    enum MainMenuNextApp nextApplication;
    int blendEva; // BLEND_MAX shows Continue, 0 shows New Game
    int framesCounter;
    int partyCount;
    BOOL iconIsEgg[MAX_PARTY_SIZE];
    u8 iconPalette[MAX_PARTY_SIZE];
    u8 iconFrame;
    Window statsWindow;
    Window levelWindows[MAX_PARTY_SIZE];
    Window locationWindow;
} MainMenuAppData;

static const u8 sPartySlotX[MAX_PARTY_SIZE] = { 24, 96, 168, 24, 96, 168 };
static const u8 sPartySlotY[MAX_PARTY_SIZE] = { 48, 48, 48, 88, 88, 88 };

// Wide mode: 2 columns x 3 rows on Engine A BG0 (tile-aligned to 8px grid).
static const u8 sWidePartySlotTileX[MAX_PARTY_SIZE] = { 23, 32, 23, 32, 23, 32 };
static const u8 sWidePartySlotTileY[MAX_PARTY_SIZE] = { 6, 6, 10, 10, 14, 14 };

static const GXRgb sBadgeFillColors[NUM_BADGES] = {
    GX_RGB(20, 18, 17), // Coal
    GX_RGB(10, 21, 10), // Forest
    GX_RGB(25, 15, 7), // Cobble
    GX_RGB(7, 17, 27), // Fen
    GX_RGB(17, 13, 11), // Relic
    GX_RGB(21, 23, 27), // Mine
    GX_RGB(28, 23, 5), // Icicle
    GX_RGB(28, 10, 7), // Beacon
};

#define BADGE_RIM_EARNED_COLOR GX_RGB(31, 30, 31)

#define MAIN_BG_PLTT ((GXRgb *)HW_BG_PLTT)
#define SUB_BG_PLTT  ((GXRgb *)HW_DB_BG_PLTT)

static void InitLayer(BgConfig *bgConfig, enum BgLayer layer, u8 colorMode, u8 screenSize, u32 bufferSize, u8 screenBase, u8 charBase, u8 priority)
{
    BgTemplate template = {
        .x = 0,
        .y = 0,
        .bufferSize = bufferSize,
        .baseTile = 0,
        .screenSize = screenSize,
        .colorMode = colorMode,
        .screenBase = screenBase,
        .charBase = charBase,
        .bgExtPltt = GX_BG_EXTPLTT_01,
        .priority = priority,
        .areaOver = 0,
        .mosaic = FALSE
    };

    Bg_InitFromTemplate(bgConfig, layer, &template, BG_TYPE_STATIC);
    Bg_ClearTilemap(bgConfig, layer);
}

static void InitEngineLayers(BgConfig *bgConfig, enum BgLayer textLayer, enum BgLayer continueLayer, enum BgLayer newGameLayer)
{
    InitLayer(bgConfig, textLayer, GX_BG_COLORMODE_16, BG_SCREEN_SIZE_256x256, 0x800, GX_BG_SCRBASE_0xf000, GX_BG_CHARBASE_0x1c000, 0);
    InitLayer(bgConfig, continueLayer, GX_BG_COLORMODE_256, BG_SCREEN_SIZE_256x256, 0x800, GX_BG_SCRBASE_0xf800, GX_BG_CHARBASE_0x00000, 1);
    InitLayer(bgConfig, newGameLayer, GX_BG_COLORMODE_256, BG_SCREEN_SIZE_256x256, 0x800, GX_BG_SCRBASE_0xe800, GX_BG_CHARBASE_0x10000, 2);
    Bg_ClearTilesRange(textLayer, TILE_SIZE_4BPP, 0, HEAP_ID_MAIN_MENU);
}

static void InitMainMenuGraphics(MainMenuAppData *appData)
{
    GXBanks vramBanks = {
        appData->wideMode ? GX_VRAM_BG_256_AB : GX_VRAM_BG_128_A,
        GX_VRAM_BGEXTPLTT_NONE,
        GX_VRAM_SUB_BG_128_C,
        GX_VRAM_SUB_BGEXTPLTT_NONE,
        GX_VRAM_OBJ_64_E,
        GX_VRAM_OBJEXTPLTT_NONE,
        GX_VRAM_SUB_OBJ_16_I,
        GX_VRAM_SUB_OBJEXTPLTT_NONE,
        appData->wideMode ? GX_VRAM_TEX_NONE : GX_VRAM_TEX_0_B,
        GX_VRAM_TEXPLTT_01_FG
    };
    GraphicsModes graphicsModes = {
        GX_DISPMODE_GRAPHICS,
        GX_BGMODE_0,
        GX_BGMODE_0,
        GX_BG0_AS_2D
    };

    GXLayers_SetBanks(&vramBanks);
    SetAllGraphicsModes(&graphicsModes);
    GXLayers_DisableEngineALayers();
    GXLayers_DisableEngineBLayers();

    if (appData->wideMode) {
        // 256 KB VRAM A+B layout (non-overlapping):
        //   0x00000..0x02FFF: 3x 4 KB 512x256 screenbases (BG0, BG2, BG3)
        //   0x04000..0x0FFFF: 48 KB BG0 4bpp text + party icons
        //   0x10000..0x1FFFF: 64 KB BG2 8bpp Continue tiles
        //   0x20000..0x2FFFF: 64 KB BG3 8bpp New Game tiles
        InitLayer(appData->bgConfig, LAYER_TOP_TEXT, GX_BG_COLORMODE_16, BG_SCREEN_SIZE_512x256, 0x1000, GX_BG_SCRBASE_0x0000, GX_BG_CHARBASE_0x04000, 0);
        InitLayer(appData->bgConfig, LAYER_TOP_CONTINUE, GX_BG_COLORMODE_256, BG_SCREEN_SIZE_512x256, 0x1000, GX_BG_SCRBASE_0x1000, GX_BG_CHARBASE_0x10000, 1);
        InitLayer(appData->bgConfig, LAYER_TOP_NEW_GAME, GX_BG_COLORMODE_256, BG_SCREEN_SIZE_512x256, 0x1000, GX_BG_SCRBASE_0x2000, GX_BG_CHARBASE_0x20000, 2);
        Bg_ClearTilesRange(LAYER_TOP_TEXT, TILE_SIZE_4BPP, 0, HEAP_ID_MAIN_MENU);
    } else {
        InitEngineLayers(appData->bgConfig, LAYER_TOP_TEXT, LAYER_TOP_CONTINUE, LAYER_TOP_NEW_GAME);
        InitEngineLayers(appData->bgConfig, LAYER_BOTTOM_TEXT, LAYER_BOTTOM_CONTINUE, LAYER_BOTTOM_NEW_GAME);
    }

    Text_ResetAllPrinters();
}

static void LoadTextColors(GXRgb *pltt)
{
    pltt[TEXT_PLTT_WHITE] = GX_RGB(31, 31, 31);
    pltt[TEXT_PLTT_SHADOW] = GX_RGB(5, 2, 8);
    pltt[TEXT_PLTT_LAVENDER] = GX_RGB(25, 22, 30);
}

static void LoadCardGraphics(MainMenuAppData *appData)
{
    BgConfig *bgConfig = appData->bgConfig;
    BOOL female = TrainerInfo_Gender(appData->trainerInfo) == GENDER_FEMALE;

    if (appData->wideMode) {
        u32 continueTilemap = female ? menu_wide_continue_female_NSCR : menu_wide_continue_NSCR;

        Graphics_LoadTilesToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_wide_continue_NCGR, bgConfig, LAYER_TOP_CONTINUE, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
        Graphics_LoadTilemapToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, continueTilemap, bgConfig, LAYER_TOP_CONTINUE, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
        Graphics_LoadTilesToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_wide_new_game_NCGR, bgConfig, LAYER_TOP_NEW_GAME, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
        Graphics_LoadTilemapToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_wide_new_game_NSCR, bgConfig, LAYER_TOP_NEW_GAME, 0, 0, FALSE, HEAP_ID_MAIN_MENU);

        Graphics_LoadPalette(NARC_INDEX_GRAPHIC__MYSTERY, menu_wide_continue_NCLR, PAL_LOAD_MAIN_BG, 0, PALETTE_SIZE_BYTES * 16, HEAP_ID_MAIN_MENU);
        LoadTextColors(MAIN_BG_PLTT);

        for (int i = 0; i < NUM_BADGES; i++) {
            if (TrainerInfo_HasBadge(appData->trainerInfo, i)) {
                MAIN_BG_PLTT[WIDE_BADGE_FILL_PLTT_IDX + i] = sBadgeFillColors[i];
                MAIN_BG_PLTT[WIDE_BADGE_RIM_PLTT_IDX + i] = BADGE_RIM_EARNED_COLOR;
            }
        }
        return;
    }

    u32 continueTopTilemap = female ? menu_top_continue_female_NSCR : menu_top_continue_NSCR;

    Graphics_LoadTilesToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_top_continue_NCGR, bgConfig, LAYER_TOP_CONTINUE, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
    Graphics_LoadTilemapToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, continueTopTilemap, bgConfig, LAYER_TOP_CONTINUE, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
    Graphics_LoadTilesToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_top_new_game_NCGR, bgConfig, LAYER_TOP_NEW_GAME, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
    Graphics_LoadTilemapToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_top_new_game_NSCR, bgConfig, LAYER_TOP_NEW_GAME, 0, 0, FALSE, HEAP_ID_MAIN_MENU);

    Graphics_LoadTilesToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_bottom_continue_NCGR, bgConfig, LAYER_BOTTOM_CONTINUE, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
    Graphics_LoadTilemapToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_bottom_continue_NSCR, bgConfig, LAYER_BOTTOM_CONTINUE, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
    Graphics_LoadTilesToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_bottom_new_game_NCGR, bgConfig, LAYER_BOTTOM_NEW_GAME, 0, 0, FALSE, HEAP_ID_MAIN_MENU);
    Graphics_LoadTilemapToBgLayer(NARC_INDEX_GRAPHIC__MYSTERY, menu_bottom_new_game_NSCR, bgConfig, LAYER_BOTTOM_NEW_GAME, 0, 0, FALSE, HEAP_ID_MAIN_MENU);

    // Both cards of a screen share one palette, the NCLRs of the two variants are identical.
    Graphics_LoadPalette(NARC_INDEX_GRAPHIC__MYSTERY, menu_top_continue_NCLR, PAL_LOAD_MAIN_BG, 0, PALETTE_SIZE_BYTES * 16, HEAP_ID_MAIN_MENU);
    Graphics_LoadPalette(NARC_INDEX_GRAPHIC__MYSTERY, menu_bottom_continue_NCLR, PAL_LOAD_SUB_BG, 0, PALETTE_SIZE_BYTES * 16, HEAP_ID_MAIN_MENU);

    LoadTextColors(MAIN_BG_PLTT);
    LoadTextColors(SUB_BG_PLTT);

    for (int i = 0; i < NUM_BADGES; i++) {
        if (TrainerInfo_HasBadge(appData->trainerInfo, i)) {
            MAIN_BG_PLTT[BADGE_FILL_PLTT_IDX + i] = sBadgeFillColors[i];
            MAIN_BG_PLTT[BADGE_RIM_PLTT_IDX + i] = BADGE_RIM_EARNED_COLOR;
        }
    }
}

static void PrintRightAligned(Window *window, MessageLoader *msgLoader, StringTemplate *strTemplate, u32 entryID, int right, int y, TextColor color)
{
    String *string = MessageUtil_ExpandedString(strTemplate, msgLoader, entryID, HEAP_ID_MAIN_MENU);
    int x = right - (int)Font_CalcStringWidth(FONT_SYSTEM, string, Font_GetAttribute(FONT_SYSTEM, FONTATTR_LETTER_SPACING));

    Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, string, x < 0 ? 0 : x, y, TEXT_SPEED_NO_TRANSFER, color, NULL);
    String_Free(string);
}

static void RenderTrainerStats(MainMenuAppData *appData, MessageLoader *msgLoader, StringTemplate *strTemplate)
{
    Window *window = &appData->statsWindow;
    int valueRight = appData->wideMode ? WIDE_STATS_VALUE_RIGHT : STATS_VALUE_RIGHT;
    int y0 = appData->wideMode ? 6 : 4;

    if (appData->wideMode) {
        Window_Add(appData->bgConfig, window, LAYER_TOP_TEXT, 15, 6, 7, 7, 0, WIDE_STATS_WINDOW_BASE_TILE);
    } else {
        Window_Add(appData->bgConfig, window, LAYER_TOP_TEXT, 17, 8, 10, 7, 0, STATS_WINDOW_BASE_TILE);
    }
    Window_FillTilemap(window, 0);

    StringTemplate_SetPlayerName(strTemplate, 0, appData->trainerInfo);
    PrintRightAligned(window, msgLoader, strTemplate, MainMenuOptions_Text_PlayerName, valueRight, y0, TEXT_COLOR_MAIN);

    StringTemplate_SetNumber(strTemplate, 0, PlayTime_GetHours(appData->playTime), 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
    StringTemplate_SetNumber(strTemplate, 1, PlayTime_GetMinutes(appData->playTime), 2, PADDING_MODE_ZEROES, CHARSET_MODE_EN);
    PrintRightAligned(window, msgLoader, strTemplate, MainMenuOptions_Text_PlayTime, valueRight, y0 + 17, TEXT_COLOR_MAIN);

    if (appData->pokedexObtained) {
        StringTemplate_SetNumber(strTemplate, 0, Pokedex_CountSeen(appData->pokedex), 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
        PrintRightAligned(window, msgLoader, strTemplate, MainMenuOptions_Text_SeenSpeciesCount, valueRight, y0 + 34, TEXT_COLOR_MAIN);
    } else {
        PrintRightAligned(window, msgLoader, strTemplate, MainMenuOptions_Text_NoPokedex, valueRight, y0 + 34, TEXT_COLOR_MAIN);
    }

    Window_CopyToVRAM(window);
}

static void DrawPartyIcons(MainMenuAppData *appData)
{
    enum BgLayer layer = appData->wideMode ? LAYER_TOP_TEXT : LAYER_BOTTOM_TEXT;

    for (int i = 0; i < appData->partyCount; i++) {
        u16 baseTile = ICON_BASE_TILE + i * ICON_TILES + appData->iconFrame * ICON_TILES_PER_FRAME;
        int tileX = appData->wideMode ? sWidePartySlotTileX[i] : (sPartySlotX[i] / TILE_WIDTH_PIXELS);
        int tileY = appData->wideMode ? sWidePartySlotTileY[i] : (sPartySlotY[i] / TILE_HEIGHT_PIXELS);

        for (int row = 0; row < 4; row++) {
            for (int col = 0; col < 4; col++) {
                Bg_FillTilemapRect(appData->bgConfig, layer, baseTile + row * 4 + col, tileX + col, tileY + row, 1, 1, appData->iconPalette[i]);
            }
        }
    }

    Bg_ScheduleTilemapTransfer(appData->bgConfig, layer);
}

static void RenderParty(MainMenuAppData *appData, MessageLoader *msgLoader, StringTemplate *strTemplate)
{
    Party *party = SaveData_GetParty(appData->saveData);
    enum BgLayer layer = appData->wideMode ? LAYER_TOP_TEXT : LAYER_BOTTOM_TEXT;
    enum PaletteLoadLocation palLoc = appData->wideMode ? PAL_LOAD_MAIN_BG : PAL_LOAD_SUB_BG;
    u32 levelBaseTile = appData->wideMode ? WIDE_LEVEL_WINDOWS_BASE_TILE : LEVEL_WINDOWS_BASE_TILE;

    appData->partyCount = Party_GetCurrentCount(party);

    if (appData->partyCount > MAX_PARTY_SIZE) {
        appData->partyCount = MAX_PARTY_SIZE;
    }

    Graphics_LoadPalette(NARC_INDEX_POKETOOL__ICONGRA__PL_POKE_ICON, PokeIconPalettesFileIndex(), palLoc, PLTT_OFFSET(ICON_PLTT_SLOT), PALETTE_SIZE_BYTES * NUM_ICON_PLTTS, HEAP_ID_MAIN_MENU);

    for (int i = 0; i < appData->partyCount; i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);
        NNSG2dCharacterData *charData;
        void *ncgrBuffer = Graphics_GetCharData(NARC_INDEX_POKETOOL__ICONGRA__PL_POKE_ICON, Pokemon_IconSpriteIndex(mon), FALSE, &charData, HEAP_ID_MAIN_MENU);

        // Icon graphics use 1D sprite mapping, so each 32x32 frame is 16 row-major tiles.
        DC_FlushRange(charData->pRawData, ICON_TILES * TILE_SIZE_4BPP);
        Bg_LoadTiles(appData->bgConfig, layer, charData->pRawData, ICON_TILES * TILE_SIZE_4BPP, ICON_BASE_TILE + i * ICON_TILES);
        Heap_Free(ncgrBuffer);

        appData->iconPalette[i] = ICON_PLTT_SLOT + Pokemon_IconPaletteIndex(mon);
        appData->iconIsEgg[i] = Pokemon_GetValue(mon, MON_DATA_IS_EGG, NULL);

        Window *window = &appData->levelWindows[i];
        int tileX = appData->wideMode ? (sWidePartySlotTileX[i] + 4) : (sPartySlotX[i] / TILE_WIDTH_PIXELS + 4);
        int tileY = appData->wideMode ? (sWidePartySlotTileY[i] + 1) : (sPartySlotY[i] / TILE_HEIGHT_PIXELS + 1);

        Window_Add(appData->bgConfig, window, layer, tileX, tileY, 4, 2, 0, levelBaseTile + i * LEVEL_WINDOW_TILES);
        Window_FillTilemap(window, 0);

        if (!appData->iconIsEgg[i]) {
            StringTemplate_SetNumber(strTemplate, 0, Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL), 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
            PrintRightAligned(window, msgLoader, strTemplate, MainMenuOptions_Text_Level, LEVEL_VALUE_RIGHT, 1, TEXT_COLOR_LEVEL);
        }

        Window_CopyToVRAM(window);
    }

    DrawPartyIcons(appData);
}

static void RenderLocation(MainMenuAppData *appData)
{
    Window *window = &appData->locationWindow;
    Location *location = FieldOverworldState_GetPlayerLocation(SaveData_GetFieldOverworldState(appData->saveData));
    String *string = String_Init(64, HEAP_ID_MAIN_MENU);
    int valueRight = appData->wideMode ? WIDE_LOCATION_VALUE_RIGHT : LOCATION_VALUE_RIGHT;

    MapHeader_LoadName(location->mapHeaderID, HEAP_ID_MAIN_MENU, string);

    if (appData->wideMode) {
        Window_Add(appData->bgConfig, window, LAYER_TOP_TEXT, 10, 17, 12, 2, 0, WIDE_LOCATION_WINDOW_BASE_TILE);
    } else {
        Window_Add(appData->bgConfig, window, LAYER_BOTTOM_TEXT, 14, 15, 16, 2, 0, LOCATION_WINDOW_BASE_TILE);
    }
    Window_FillTilemap(window, 0);

    int x = valueRight - (int)Font_CalcStringWidth(FONT_SYSTEM, string, Font_GetAttribute(FONT_SYSTEM, FONTATTR_LETTER_SPACING));
    Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, string, x < 0 ? 0 : x, 2, TEXT_SPEED_NO_TRANSFER, TEXT_COLOR_MAIN, NULL);

    Window_CopyToVRAM(window);
    String_Free(string);
}

static void RenderSaveInfo(MainMenuAppData *appData)
{
    MessageLoader *msgLoader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_MAIN_MENU_OPTIONS, HEAP_ID_MAIN_MENU);
    StringTemplate *strTemplate = StringTemplate_Default(HEAP_ID_MAIN_MENU);

    RenderTrainerStats(appData, msgLoader, strTemplate);
    RenderParty(appData, msgLoader, strTemplate);
    RenderLocation(appData);

    StringTemplate_Free(strTemplate);
    MessageLoader_Free(msgLoader);
}

static void UpdateIconAnimation(MainMenuAppData *appData)
{
    if (appData->partyCount == 0 || appData->framesCounter % ICON_ANIM_FRAMES != 0) {
        return;
    }

    appData->iconFrame ^= 1;
    DrawPartyIcons(appData);
}

static void UpdateCrossfade(MainMenuAppData *appData)
{
    int target = appData->card == MAIN_MENU_CARD_CONTINUE ? BLEND_MAX : 0;

    if (appData->blendEva < target) {
        appData->blendEva += CROSSFADE_STEP;
    } else if (appData->blendEva > target) {
        appData->blendEva -= CROSSFADE_STEP;
    }
}

static void ApplyBlend(MainMenuAppData *appData, int eva)
{
    BOOL showText = eva == BLEND_MAX;

    G2_SetBlendAlpha(GX_BLEND_PLANEMASK_BG2, GX_BLEND_PLANEMASK_BG3, eva, BLEND_MAX - eva);
    GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG0, showText);
    if (!appData->wideMode) {
        G2S_SetBlendAlpha(GX_BLEND_PLANEMASK_BG2, GX_BLEND_PLANEMASK_BG3, eva, BLEND_MAX - eva);
        GXLayers_EngineBToggleLayers(GX_PLANEMASK_BG0, showText);
    }
}

static void FreeApplicationResources(ApplicationManager *appMan)
{
    MainMenuAppData *appData = ApplicationManager_Data(appMan);

    SetVBlankCallback(NULL, NULL);

    if (appData->statsWindow.bgConfig) {
        Window_Remove(&appData->statsWindow);
    }

    for (int i = 0; i < MAX_PARTY_SIZE; i++) {
        if (appData->levelWindows[i].bgConfig) {
            Window_Remove(&appData->levelWindows[i]);
        }
    }

    if (appData->locationWindow.bgConfig) {
        Window_Remove(&appData->locationWindow);
    }

    G2_BlendNone();
    G2S_BlendNone();

    Bg_FreeTilemapBuffer(appData->bgConfig, LAYER_TOP_TEXT);
    Bg_FreeTilemapBuffer(appData->bgConfig, LAYER_TOP_CONTINUE);
    Bg_FreeTilemapBuffer(appData->bgConfig, LAYER_TOP_NEW_GAME);
    if (!appData->wideMode) {
        Bg_FreeTilemapBuffer(appData->bgConfig, LAYER_BOTTOM_TEXT);
        Bg_FreeTilemapBuffer(appData->bgConfig, LAYER_BOTTOM_CONTINUE);
        Bg_FreeTilemapBuffer(appData->bgConfig, LAYER_BOTTOM_NEW_GAME);
    }
    Heap_Free(appData->bgConfig);
}

static void MainMenuVBlankCallback(void *data)
{
    MainMenuAppData *appData = data;

    ApplyBlend(appData, appData->blendEva);
    VramTransfer_Process();
    Bg_RunScheduledUpdates(appData->bgConfig);

    OS_SetIrqCheckFlag(OS_IE_V_BLANK);
}

static BOOL MainMenu_Init(ApplicationManager *appMan, int *unused)
{
    Heap_Create(HEAP_ID_APPLICATION, HEAP_ID_MAIN_MENU, HEAP_SIZE_MAIN_MENU);

    MainMenuAppData *appData = ApplicationManager_NewData(appMan, sizeof(MainMenuAppData), HEAP_ID_MAIN_MENU);
    memset(appData, 0, sizeof(MainMenuAppData));
    appData->bgConfig = BgConfig_New(HEAP_ID_MAIN_MENU);

    SetScreenColorBrightness(DS_SCREEN_MAIN, COLOR_BLACK);
    SetScreenColorBrightness(DS_SCREEN_SUB, COLOR_BLACK);

    appData->saveData = ((ApplicationArgs *)ApplicationManager_Args(appMan))->saveData;
    appData->trainerInfo = SaveData_GetTrainerInfo(appData->saveData);
    appData->pokedex = SaveData_GetPokedex(appData->saveData);
    appData->playTime = SaveData_GetPlayTime(appData->saveData);
    appData->pokedexObtained = Pokedex_IsObtained(appData->pokedex);
    appData->card = MAIN_MENU_CARD_CONTINUE;
    appData->blendEva = BLEND_MAX;

    MainMenuUtil_Init(HEAP_ID_MAIN_MENU);

    if (!SaveData_DataExists(appData->saveData)) {
        appData->isNewGame = TRUE;
    }

#ifdef SDK_PORT
    if (!appData->isNewGame && SIM_Wide_IsWideLayout()) {
        int dummyX, dummyY;
        appData->wideMode = TRUE;
        SIM_Wide_PushScene(SIM_WIDE_SCENE_MENU_SINGLE);
        SIM_Wide_SetWide2DWidth(WIDE_MAIN_MENU_WIDTH);
        SIM_Wide_SetMainTouchEnabled(1);
        appData->wideActive = TRUE;
        while (SIM_Wide_PollMainTouch(&dummyX, &dummyY)) {
        }
    }
#endif

    Sound_ConfigureBGMChannelsAndReverb(SOUND_CHANNEL_CONFIG_DEFAULT);
    Sound_SetScene(SOUND_SCENE_NONE);

    return TRUE;
}

static BOOL MainMenu_Main(ApplicationManager *appMan, int *state)
{
    MainMenuAppData *appData = ApplicationManager_Data(appMan);

    appData->framesCounter++;

    switch (*state) {
    case MAIN_MENU_STATE_INIT:
        if (appData->isNewGame == TRUE) {
            appData->nextApplication = NEXT_APP_GAME_INTRO;
            MainMenuUtil_StartScreenFadeToState(FADE_TYPE_BRIGHTNESS_OUT, MAIN_MENU_STATE_EXIT, state, MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION);
        } else {
            InitMainMenuGraphics(appData);
            *state = MAIN_MENU_STATE_LOAD_GRAPHICS;
        }
        break;
    case MAIN_MENU_STATE_LOAD_GRAPHICS:
        LoadCardGraphics(appData);
        RenderSaveInfo(appData);
        ApplyBlend(appData, appData->blendEva);

        SetVBlankCallback(MainMenuVBlankCallback, appData);
        MainMenuUtil_StartScreenFadeToState(FADE_TYPE_BRIGHTNESS_IN, MAIN_MENU_STATE_SELECT_CARD, state, MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION);
        break;
    case MAIN_MENU_STATE_SELECT_CARD:
#ifdef SDK_PORT
        if (appData->wideMode) {
            int tx, ty;
            if (SIM_Wide_PollMainTouch(&tx, &ty)) {
                // Header tabs (y < 27): left = Continue, right = New Game
                if (ty < 27) {
                    enum MainMenuCard target = (tx < WIDE_MAIN_MENU_WIDTH / 2) ? MAIN_MENU_CARD_CONTINUE : MAIN_MENU_CARD_NEW_GAME;
                    if (target != appData->card) {
                        Sound_PlayEffect(SE_CONFIRM_sseq_3);
                        appData->card = target;
                    }
                    break;
                }
                // Side chevrons
                if (ty >= 50 && ty <= 136 && tx < 20) {
                    if (appData->card != MAIN_MENU_CARD_CONTINUE) {
                        Sound_PlayEffect(SE_CONFIRM_sseq_3);
                        appData->card = MAIN_MENU_CARD_CONTINUE;
                    }
                    break;
                }
                if (ty >= 50 && ty <= 136 && tx > WIDE_MAIN_MENU_WIDTH - 20) {
                    if (appData->card != MAIN_MENU_CARD_NEW_GAME) {
                        Sound_PlayEffect(SE_CONFIRM_sseq_3);
                        appData->card = MAIN_MENU_CARD_NEW_GAME;
                    }
                    break;
                }
                // Bottom hint bar: Back vs Confirm vs page dots
                if (ty >= 160) {
                    if (tx >= 174 && tx <= 246) {
                        Sound_PlayEffect(SE_CONFIRM_sseq_3);
                        appData->nextApplication = NEXT_APP_TITLE_SCREEN;
                        MainMenuUtil_SetFadeToWhite(TRUE);
                        MainMenuUtil_StartScreenFadeToState(FADE_TYPE_BRIGHTNESS_OUT, MAIN_MENU_STATE_EXIT, state, MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION);
                        break;
                    }
                    if (tx >= 96 && tx <= 172) {
                        Sound_PlayEffect(SE_CONFIRM_sseq_3);
                        appData->nextApplication = appData->card == MAIN_MENU_CARD_CONTINUE ? NEXT_APP_LOAD_SAVE : NEXT_APP_GAME_INTRO;
                        MainMenuUtil_StartScreenFadeToState(FADE_TYPE_BRIGHTNESS_OUT, MAIN_MENU_STATE_EXIT, state, MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION);
                        break;
                    }
                    if (tx >= 280) {
                        Sound_PlayEffect(SE_CONFIRM_sseq_3);
                        appData->card = appData->card == MAIN_MENU_CARD_CONTINUE ? MAIN_MENU_CARD_NEW_GAME : MAIN_MENU_CARD_CONTINUE;
                        break;
                    }
                }
                // Clicking inside the active card confirms it
                if (tx >= 22 && tx <= WIDE_MAIN_MENU_WIDTH - 22 && ty >= 28 && ty <= 156) {
                    Sound_PlayEffect(SE_CONFIRM_sseq_3);
                    appData->nextApplication = appData->card == MAIN_MENU_CARD_CONTINUE ? NEXT_APP_LOAD_SAVE : NEXT_APP_GAME_INTRO;
                    MainMenuUtil_StartScreenFadeToState(FADE_TYPE_BRIGHTNESS_OUT, MAIN_MENU_STATE_EXIT, state, MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION);
                    break;
                }
            }
        }
#endif
        if (JOY_NEW(PAD_BUTTON_A)) {
            Sound_PlayEffect(SE_CONFIRM_sseq_3);
            appData->nextApplication = appData->card == MAIN_MENU_CARD_CONTINUE ? NEXT_APP_LOAD_SAVE : NEXT_APP_GAME_INTRO;
            MainMenuUtil_StartScreenFadeToState(FADE_TYPE_BRIGHTNESS_OUT, MAIN_MENU_STATE_EXIT, state, MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION);
            break;
        }

        if (JOY_NEW(PAD_BUTTON_B)) {
            Sound_PlayEffect(SE_CONFIRM_sseq_3);
            appData->nextApplication = NEXT_APP_TITLE_SCREEN;
            MainMenuUtil_SetFadeToWhite(TRUE);
            MainMenuUtil_StartScreenFadeToState(FADE_TYPE_BRIGHTNESS_OUT, MAIN_MENU_STATE_EXIT, state, MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION);
            break;
        }

        if (JOY_NEW(PAD_KEY_LEFT | PAD_KEY_RIGHT)) {
            Sound_PlayEffect(SE_CONFIRM_sseq_3);
            appData->card = appData->card == MAIN_MENU_CARD_CONTINUE ? MAIN_MENU_CARD_NEW_GAME : MAIN_MENU_CARD_CONTINUE;
        }
        break;
    case MAIN_MENU_STATE_EXIT:
        if (appData->isNewGame) {
            Heap_Free(appData->bgConfig);
        } else {
            FreeApplicationResources(appMan);
        }
        return TRUE;
    case MAIN_MENU_STATE_WAIT_SCREEN_TRANSITION:
        MainMenuUtil_CheckScreenFadeDone(state);
        break;
    }

    if (appData->isNewGame == FALSE) {
        UpdateCrossfade(appData);
        UpdateIconAnimation(appData);
    }

    return FALSE;
}

static void EnqueueNextApplication(MainMenuAppData *appData)
{
    switch (appData->nextApplication) {
    case NEXT_APP_LOAD_SAVE:
        EnqueueApplication(FS_OVERLAY_ID(game_start), &gGameStartLoadSaveAppTemplate);
        break;
    case NEXT_APP_GAME_INTRO:
        EnqueueApplication(FS_OVERLAY_ID(game_start), &gGameStartRowanIntroAppTemplate);
        break;
    case NEXT_APP_TITLE_SCREEN:
        EnqueueApplication(FS_OVERLAY_ID(game_opening), &gTitleScreenAppTemplate);
        break;
    }
}

static BOOL MainMenu_Exit(ApplicationManager *appMan, int *unused)
{
    MainMenuAppData *appData = ApplicationManager_Data(appMan);
    BOOL wideActive = appData->wideActive;

    EnqueueNextApplication(appData);

    ApplicationManager_FreeData(appMan);
    Heap_Destroy(HEAP_ID_MAIN_MENU);

#ifdef SDK_PORT
    if (wideActive) {
        SIM_Wide_SetMainTouchEnabled(0);
        SIM_Wide_SetWide2DWidth(0);
        SIM_Wide_PopScene();
    }
#else
    (void)wideActive;
#endif

    MainMenuUtil_ToggleTerminateOnGBACartRemoved(FALSE);

    return TRUE;
}

const ApplicationManagerTemplate gMainMenuAppTemplate = {
    MainMenu_Init,
    MainMenu_Main,
    MainMenu_Exit,
    FS_OVERLAY_ID_NONE
};
