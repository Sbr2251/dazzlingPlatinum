#include "applications/journal_display/journal_controller.h"

#include <nitro.h>
#include <string.h>

#include "constants/heap.h"
#include "generated/genders.h"

#include "applications/journal_display/journal_printer.h"

#include "bg_window.h"
#include "font.h"
#include "graphics.h"
#include "gx_layers.h"
#include "heap.h"
#include "journal.h"
#include "message.h"
#include "narc.h"
#include "network_icon.h"
#include "overlay_manager.h"
#include "save_player.h"
#include "savedata.h"
#include "screen_fade.h"
#include "sound.h"
#include "sound_playback.h"
#include "string_gf.h"
#include "string_template.h"
#include "system.h"
#include "trainer_info.h"
#include "unk_0208C098.h"

#ifdef SDK_PORT
#include "port/sim_wide.h"
#endif

#define WIDE_JOURNAL_WIDTH      342
#define WIDE_JOURNAL_COLS       42
#define WIDE_JOURNAL_HOFS       (-3)
#define WIDE_JOURNAL_HEAP_SIZE  0x38000

static void JournalController_MainCallback(void *data);
static void JournalController_SetVRAMBanks(void);
static void JournalController_SetupBgs(JournalManager *journalManager);
static void JournalController_TeardownBgs(BgConfig *bgConfig);
static void JournalController_LoadGraphics(JournalManager *journalManager);
static void JournalController_InitStringUtil(JournalManager *journalManager);
static void JournalController_FreeStringUtil(JournalManager *journalManager);
static int JournalController_IsOpeningTransitionDone(JournalManager *journalManager);
static int JournalController_HandleInput(JournalManager *journalManager);
static int JournalController_TurnPageLeft(JournalManager *journalManager);
static int JournalController_TurnPageRight(JournalManager *journalManager);
static int JournalController_IsClosingTransitionDone(JournalManager *journalManager);
static u8 JournalController_NewDirectionPageExists(JournalManager *journalManager, s8 pageChance);
static void ov81_021D1360(JournalManager *journalManager);
static void JournalController_LoadNewPagePalette(JournalManager *journalManager, u8 bgLayer, u8 palette);
static void ov81_021D1434(JournalManager *journalManager);
static u8 ov81_021D14E0(JournalManager *journalManager);
static u8 ov81_021D156C(JournalManager *journalManager);

static const u8 Unk_ov81_021D33E8[9][32] = {
    { 0x0, 0x1, 0x2, 0x3, 0x4, 0x5, 0x6, 0x7, 0x8, 0x9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F },
    { 0x0, 0x1, 0x2, 0x3, 0x6, 0x7, 0x8, 0x9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0xFF, 0xFF, 0xFF, 0xFF },
    { 0x0, 0x1, 0x2, 0x3, 0x8, 0x9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10, 0x11, 0x12, 0x13, 0x14, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF },
    { 0x0, 0x1, 0x2, 0x3, 0x8, 0x9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10, 0x11, 0x12, 0x13, 0x1C, 0x1D, 0x1E, 0x1F, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF },
    { 0x0, 0x1, 0x2, 0x3, 0x8, 0x9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10, 0x11, 0x12, 0x13, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF },
    { 0x0, 0x1, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF, 0x10, 0x11, 0x12, 0x13, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF },
    { 0xE, 0xF, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF },
    { 0x1C, 0x1D, 0x1E, 0x1F, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF },
    { 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF }
};

// Number of visible columns at each of the 9 page-turn frames in wide mode (42 -> 0).
static const u8 sWideTurnCols[9] = { 42, 37, 32, 26, 21, 16, 10, 5, 0 };

static inline int WideTilemapIdx(int x, int y)
{
    return (x < 32) ? (y * 32 + x) : (1024 + y * 32 + (x - 32));
}

int JournalController_Init(ApplicationManager *appMan, int *state)
{
    JournalManager *journalManager;
    SaveData *saveData;
    BOOL wideMode = FALSE;

#ifdef SDK_PORT
    wideMode = SIM_Wide_IsWideLayout();
#endif

    SetVBlankCallback(NULL, NULL);
    DisableHBlank();
    GXLayers_DisableEngineALayers();
    GXLayers_DisableEngineBLayers();

    GX_SetVisiblePlane(0);
    GXS_SetVisiblePlane(0);
    G2_BlendNone();
    G2S_BlendNone();

    SetAutorepeat(4, 8);
    Heap_Create(HEAP_ID_APPLICATION, HEAP_ID_JOURNAL, wideMode ? WIDE_JOURNAL_HEAP_SIZE : 0x20000);

    saveData = ApplicationManager_Args(appMan);
    journalManager = ApplicationManager_NewData(appMan, sizeof(JournalManager), HEAP_ID_JOURNAL);
    memset(journalManager, 0, sizeof(JournalManager));
    journalManager->wideMode = wideMode ? 1 : 0;
    journalManager->bgConfig = BgConfig_New(HEAP_ID_JOURNAL);

#ifdef SDK_PORT
    if (wideMode) {
        int dummyX, dummyY;
        SIM_Wide_PushScene(SIM_WIDE_SCENE_MENU_SINGLE);
        SIM_Wide_SetWide2DWidth(WIDE_JOURNAL_WIDTH);
        SIM_Wide_SetMainTouchEnabled(1);
        journalManager->wideActive = 1;
        while (SIM_Wide_PollMainTouch(&dummyX, &dummyY)) {
        }
    }
#endif

    journalManager->saveData = saveData;
    journalManager->journalEntry = SaveData_GetJournal(saveData);
    journalManager->trainerInfo = SaveData_GetTrainerInfo(saveData);

    App_StartScreenFade(FALSE, HEAP_ID_JOURNAL);
    Font_UseImmediateGlyphAccess(FONT_SYSTEM, HEAP_ID_JOURNAL);

    JournalController_SetVRAMBanks();
    JournalController_SetupBgs(journalManager);
    JournalController_LoadGraphics(journalManager);
    JournalController_InitStringUtil(journalManager);
    JournalPrinter_AddWindows(journalManager);
    JournalPrinter_PrintEntry(journalManager, 0);
    ov81_021D1434(journalManager);

    SetVBlankCallback(JournalController_MainCallback, journalManager);
    GXLayers_TurnBothDispOn();
    NetworkIcon_Init();
    GXLayers_EngineAToggleLayers(GX_PLANEMASK_OBJ, 1);
    Sound_SetSceneAndPlayBGM(SOUND_SCENE_SUB_67, SEQ_NONE, 0);

    return TRUE;
}

int JournalController_Main(ApplicationManager *appMan, int *state)
{
    JournalManager *journalManager = ApplicationManager_Data(appMan);

    switch (*state) {
    case JOURNAL_STATE_OPEN:
        *state = JournalController_IsOpeningTransitionDone(journalManager);
        break;
    case JOURNAL_STATE_HANDLE_INPUT:
        *state = JournalController_HandleInput(journalManager);
        break;
    case JOURNAL_STATE_TURN_LEFT:
        *state = JournalController_TurnPageLeft(journalManager);
        break;
    case JOURNAL_STATE_TURN_RIGHT:
        *state = JournalController_TurnPageRight(journalManager);
        break;
    case JOURNAL_STATE_CLOSE:
        if (JournalController_IsClosingTransitionDone(journalManager) == 1) {
            return TRUE;
        }
    }

    return FALSE;
}

int JournalController_Exit(ApplicationManager *appMan, int *state)
{
    JournalManager *journalManager = ApplicationManager_Data(appMan);
    u8 wideActive = journalManager->wideActive;

    SetVBlankCallback(NULL, NULL);

    JournalPrinter_RemoveWindows(journalManager);
    JournalController_TeardownBgs(journalManager->bgConfig);
    JournalController_FreeStringUtil(journalManager);

    Font_UseLazyGlyphAccess(FONT_SYSTEM);
    ApplicationManager_FreeData(appMan);
    Heap_Destroy(HEAP_ID_JOURNAL);

#ifdef SDK_PORT
    if (wideActive) {
        SIM_Wide_SetMainTouchEnabled(0);
        SIM_Wide_SetWide2DWidth(0);
        SIM_Wide_PopScene();
    }
#else
    (void)wideActive;
#endif

    return TRUE;
}

static void JournalController_MainCallback(void *data)
{
    JournalManager *journalManager = data;

    Bg_RunScheduledUpdates(journalManager->bgConfig);
    OS_SetIrqCheckFlag(OS_IE_V_BLANK);
}

static void JournalController_SetVRAMBanks(void)
{
    GXBanks v0 = {
        GX_VRAM_BG_256_AB,
        GX_VRAM_BGEXTPLTT_NONE,
        GX_VRAM_SUB_BG_128_C,
        GX_VRAM_SUB_BGEXTPLTT_NONE,
        GX_VRAM_OBJ_64_E,
        GX_VRAM_OBJEXTPLTT_NONE,
        GX_VRAM_SUB_OBJ_16_I,
        GX_VRAM_SUB_OBJEXTPLTT_NONE,
        GX_VRAM_TEX_NONE,
        GX_VRAM_TEXPLTT_NONE
    };

    GXLayers_SetBanks(&v0);
}

static void JournalController_SetupBgs(JournalManager *journalManager)
{
    BgConfig *bgConfig = journalManager->bgConfig;
    BOOL wide = journalManager->wideMode != 0;
    u32 bufSize = wide ? 0x1000 : 0x800;
    u8 scrSize = wide ? BG_SCREEN_SIZE_512x256 : BG_SCREEN_SIZE_256x256;

    GraphicsModes graphicsModes = {
        GX_DISPMODE_GRAPHICS,
        GX_BGMODE_0,
        GX_BGMODE_0,
        GX_BG0_AS_2D,
    };

    SetAllGraphicsModes(&graphicsModes);

    BgTemplate bgTemplate1 = {
        .x = 0,
        .y = 0,
        .bufferSize = bufSize,
        .baseTile = 0,
        .screenSize = scrSize,
        .colorMode = GX_BG_COLORMODE_16,
        .screenBase = wide ? GX_BG_SCRBASE_0xf000 : GX_BG_SCRBASE_0xf800,
        .charBase = GX_BG_CHARBASE_0x10000,
        .bgExtPltt = GX_BG_EXTPLTT_01,
        .priority = 0,
        .areaOver = 0,
        .mosaic = FALSE,
    };

    Bg_InitFromTemplate(bgConfig, BG_LAYER_MAIN_0, &bgTemplate1, BG_TYPE_STATIC);
    Bg_ClearTilemap(bgConfig, BG_LAYER_MAIN_0);

    BgTemplate bgTemplate2 = {
        .x = 0,
        .y = 0,
        .bufferSize = bufSize,
        .baseTile = 0,
        .screenSize = scrSize,
        .colorMode = GX_BG_COLORMODE_16,
        .screenBase = wide ? GX_BG_SCRBASE_0xe000 : GX_BG_SCRBASE_0xf000,
        .charBase = GX_BG_CHARBASE_0x20000,
        .bgExtPltt = GX_BG_EXTPLTT_01,
        .priority = 2,
        .areaOver = 0,
        .mosaic = FALSE,
    };

    Bg_InitFromTemplate(bgConfig, BG_LAYER_MAIN_1, &bgTemplate2, BG_TYPE_STATIC);
    Bg_ClearTilemap(bgConfig, BG_LAYER_MAIN_1);

    BgTemplate bgTemplate3 = {
        .x = 0,
        .y = 0,
        .bufferSize = bufSize,
        .baseTile = 0,
        .screenSize = scrSize,
        .colorMode = GX_BG_COLORMODE_16,
        .screenBase = wide ? GX_BG_SCRBASE_0xd000 : GX_BG_SCRBASE_0xe800,
        .charBase = GX_BG_CHARBASE_0x00000,
        .bgExtPltt = GX_BG_EXTPLTT_01,
        .priority = 1,
        .areaOver = 0,
        .mosaic = FALSE,
    };

    Bg_InitFromTemplate(bgConfig, BG_LAYER_MAIN_2, &bgTemplate3, BG_TYPE_STATIC);

    BgTemplate bgTemplate4 = {
        .x = 0,
        .y = 0,
        .bufferSize = bufSize,
        .baseTile = 0,
        .screenSize = scrSize,
        .colorMode = GX_BG_COLORMODE_16,
        .screenBase = wide ? GX_BG_SCRBASE_0xc000 : GX_BG_SCRBASE_0xe000,
        .charBase = GX_BG_CHARBASE_0x00000,
        .bgExtPltt = GX_BG_EXTPLTT_01,
        .priority = 3,
        .areaOver = 0,
        .mosaic = FALSE,
    };

    Bg_InitFromTemplate(bgConfig, BG_LAYER_MAIN_3, &bgTemplate4, BG_TYPE_STATIC);

    if (wide) {
        Bg_SetOffset(bgConfig, BG_LAYER_MAIN_0, BG_OFFSET_UPDATE_SET_X, WIDE_JOURNAL_HOFS);
        Bg_SetOffset(bgConfig, BG_LAYER_MAIN_1, BG_OFFSET_UPDATE_SET_X, WIDE_JOURNAL_HOFS);
        Bg_SetOffset(bgConfig, BG_LAYER_MAIN_2, BG_OFFSET_UPDATE_SET_X, WIDE_JOURNAL_HOFS);
        Bg_SetOffset(bgConfig, BG_LAYER_MAIN_3, BG_OFFSET_UPDATE_SET_X, WIDE_JOURNAL_HOFS);
    }

    Bg_ClearTilesRange(BG_LAYER_MAIN_0, 32, 0, HEAP_ID_JOURNAL);
    Bg_ClearTilesRange(BG_LAYER_MAIN_1, 32, 0, HEAP_ID_JOURNAL);
}

static void JournalController_TeardownBgs(BgConfig *bgConfig)
{
    GXLayers_DisableEngineALayers();
    Bg_FreeTilemapBuffer(bgConfig, BG_LAYER_MAIN_3);
    Bg_FreeTilemapBuffer(bgConfig, BG_LAYER_MAIN_2);
    Bg_FreeTilemapBuffer(bgConfig, BG_LAYER_MAIN_1);
    Bg_FreeTilemapBuffer(bgConfig, BG_LAYER_MAIN_0);
    Heap_FreeExplicit(HEAP_ID_JOURNAL, bgConfig);
}

static void JournalController_BuildWidePaperTilemap(JournalManager *journalManager, const u16 *src)
{
    memset(journalManager->tilemapBuffer_5C, 0, sizeof(journalManager->tilemapBuffer_5C));

    for (int y = 0; y < 24; y++) {
        for (int x = 0; x < WIDE_JOURNAL_COLS; x++) {
            int srcCol;
            if (x < 2) {
                // Left binder rings & margin
                srcCol = x;
            } else if (x < 30) {
                // Seamless repeating ruled paper + dotted header/footer
                srcCol = 2;
            } else {
                // Pencil & eraser watermark + right page border (stock cols 20..31)
                srcCol = x - 10;
            }
            journalManager->tilemapBuffer_5C[WideTilemapIdx(x, y)] = src[y * 32 + srcCol];
        }
    }
}

static void JournalController_LoadGraphics(JournalManager *journalManager)
{
    u16 *tilemapBuffer;
    NARC *narc = NARC_ctor(NARC_INDEX_GRAPHIC__F_NOTE_GRA, HEAP_ID_JOURNAL);
    BOOL isMale = TrainerInfo_Gender(journalManager->trainerInfo) == GENDER_MALE;

    Graphics_LoadTilesToBgLayerFromOpenNARC(narc, isMale ? 2 : 3, journalManager->bgConfig, 2, 0, 0, 0, HEAP_ID_JOURNAL);
    Graphics_LoadPaletteFromOpenNARC(narc, isMale ? 4 : 5, 0, 0, 0, HEAP_ID_JOURNAL);

    if (journalManager->wideMode) {
        NNSG2dScreenData *scrnData = NULL;
        void *nscrBuf = Graphics_GetScrnDataFromOpenNARC(narc, isMale ? 0 : 1, FALSE, &scrnData, HEAP_ID_JOURNAL);
        JournalController_BuildWidePaperTilemap(journalManager, (const u16 *)scrnData->rawData);
        Heap_Free(nscrBuf);
        NARC_dtor(narc);

        Bg_LoadTilemapBuffer(journalManager->bgConfig, 2, journalManager->tilemapBuffer_5C, 0x1000);
        Bg_LoadTilemapBuffer(journalManager->bgConfig, 3, journalManager->tilemapBuffer_5C, 0x1000);
        Bg_ScheduleTilemapTransfer(journalManager->bgConfig, 2);
        Bg_ScheduleTilemapTransfer(journalManager->bgConfig, 3);
    } else {
        Graphics_LoadTilemapToBgLayerFromOpenNARC(narc, isMale ? 0 : 1, journalManager->bgConfig, 2, 0, 0, 0, HEAP_ID_JOURNAL);
        NARC_dtor(narc);

        tilemapBuffer = Bg_GetTilemapBuffer(journalManager->bgConfig, 2);
        MI_CpuCopy16(tilemapBuffer, journalManager->tilemapBuffer_5C, 0x800);
        Bg_LoadTilemapBuffer(journalManager->bgConfig, 3, journalManager->tilemapBuffer_5C, 0x800);
    }

    Font_LoadTextPalette(PAL_LOAD_MAIN_BG, PLTT_OFFSET(15), HEAP_ID_JOURNAL);
    Bg_MaskPalette(BG_LAYER_SUB_0, 0);
}

static void JournalController_InitStringUtil(JournalManager *journalManager)
{
    journalManager->loader = MessageLoader_Init(MSG_LOADER_PRELOAD_ENTIRE_BANK, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_JOURNAL_ENTRIES, HEAP_ID_JOURNAL);
    journalManager->template = StringTemplate_Default(HEAP_ID_JOURNAL);
    journalManager->string = String_Init(128, HEAP_ID_JOURNAL);
}

static void JournalController_FreeStringUtil(JournalManager *journalManager)
{
    MessageLoader_Free(journalManager->loader);
    StringTemplate_Free(journalManager->template);
    String_Free(journalManager->string);
}

static int JournalController_IsOpeningTransitionDone(JournalManager *journalManager)
{
    if (IsScreenFadeDone() == TRUE) {
        return JOURNAL_STATE_HANDLE_INPUT;
    }

    return JOURNAL_STATE_OPEN;
}

static int JournalController_HandleInput(JournalManager *journalManager)
{
#ifdef SDK_PORT
    if (journalManager->wideMode) {
        int tx, ty;
        if (SIM_Wide_PollMainTouch(&tx, &ty)) {
            if (tx < WIDE_JOURNAL_WIDTH / 3) {
                if (journalManager->page != 0 && JournalController_NewDirectionPageExists(journalManager, -1) == TRUE) {
                    return JOURNAL_STATE_TURN_LEFT;
                }
                App_StartScreenFade(TRUE, HEAP_ID_JOURNAL);
                return JOURNAL_STATE_CLOSE;
            } else {
                if (JournalController_NewDirectionPageExists(journalManager, 1) == TRUE) {
                    return JOURNAL_STATE_TURN_RIGHT;
                }
                App_StartScreenFade(TRUE, HEAP_ID_JOURNAL);
                return JOURNAL_STATE_CLOSE;
            }
        }
    }
#endif

    if (gSystem.pressedKeys & PAD_KEY_LEFT) {
        if (JournalController_NewDirectionPageExists(journalManager, -1) == TRUE) {
            return JOURNAL_STATE_TURN_LEFT;
        }

        return JOURNAL_STATE_HANDLE_INPUT;
    }

    if (gSystem.pressedKeys & (PAD_BUTTON_A | PAD_KEY_RIGHT)) {
        if (JournalController_NewDirectionPageExists(journalManager, 1) == TRUE) {
            return JOURNAL_STATE_TURN_RIGHT;
        }

        return JOURNAL_STATE_HANDLE_INPUT;
    }

    if (gSystem.pressedKeys & PAD_BUTTON_B) {
        if (journalManager->page != 0) {
            if (JournalController_NewDirectionPageExists(journalManager, -1) == TRUE) {
                return JOURNAL_STATE_TURN_LEFT;
            }
        } else {
            App_StartScreenFade(TRUE, HEAP_ID_JOURNAL);
            return JOURNAL_STATE_CLOSE;
        }
    }

    if (gSystem.pressedKeys & PAD_BUTTON_START) {
        App_StartScreenFade(TRUE, HEAP_ID_JOURNAL);
        return JOURNAL_STATE_CLOSE;
    }

    return JOURNAL_STATE_HANDLE_INPUT;
}

static int JournalController_TurnPageLeft(JournalManager *journalManager)
{
    switch (journalManager->state) {
    case 0:
        ov81_021D1360(journalManager);
        JournalController_LoadNewPagePalette(journalManager, journalManager->bgLayer3, journalManager->page - 1);
        journalManager->page--;
        JournalPrinter_PrintEntry(journalManager, journalManager->unk_1060 ^ 1);
        journalManager->state = 1;
        Sound_PlayEffect(SEQ_SE_DP_MEKURU3_sseq);
        break;
    case 1:
        if (ov81_021D14E0(journalManager) == TRUE) {
            journalManager->unk_105F = 0;
            journalManager->state = 0;
            journalManager->unk_1060 ^= 1;

            if (journalManager->wideMode) {
                Bg_LoadTilemapBuffer(journalManager->bgConfig, journalManager->bgLayer2, journalManager->tilemapBuffer_85C, 0x1000);
                Bg_LoadTilemapBuffer(journalManager->bgConfig, journalManager->bgLayer1, journalManager->tilemapBuffer_5C, 0x1000);
            } else {
                Bg_LoadToTilemapRect(journalManager->bgConfig, journalManager->bgLayer2, journalManager->tilemapBuffer_85C, 0, 0, 32, 32);
                Bg_LoadToTilemapRect(journalManager->bgConfig, journalManager->bgLayer1, journalManager->tilemapBuffer_5C, 0, 0, 32, 32);
            }
            Bg_ScheduleTilemapTransfer(journalManager->bgConfig, journalManager->bgLayer2);
            Bg_ScheduleTilemapTransfer(journalManager->bgConfig, journalManager->bgLayer1);

            return JOURNAL_STATE_HANDLE_INPUT;
        }
    }

    return JOURNAL_STATE_TURN_LEFT;
}

static int JournalController_TurnPageRight(JournalManager *journalManager)
{
    switch (journalManager->state) {
    case 0:
        ov81_021D1360(journalManager);
        journalManager->page++;
        JournalPrinter_PrintEntry(journalManager, journalManager->unk_1060 ^ 1);
        journalManager->state = 1;
        Sound_PlayEffect(SEQ_SE_DP_MEKURU3_sseq);
        break;
    case 1:
        if (ov81_021D156C(journalManager) == TRUE) {
            journalManager->unk_105F = 0;
            journalManager->state = 0;
            journalManager->unk_1060 ^= 1;

            return JOURNAL_STATE_HANDLE_INPUT;
        }
    }

    return JOURNAL_STATE_TURN_RIGHT;
}

static int JournalController_IsClosingTransitionDone(JournalManager *journalManager)
{
    return IsScreenFadeDone();
}

static void ov81_021D1360(JournalManager *journalManager)
{
    if (journalManager->unk_1060 == 0) {
        journalManager->bgLayer2 = 0;
        journalManager->bgLayer1 = 2;
        journalManager->bgLayer4 = 1;
        journalManager->bgLayer3 = 3;
    } else {
        journalManager->bgLayer2 = 1;
        journalManager->bgLayer1 = 3;
        journalManager->bgLayer4 = 0;
        journalManager->bgLayer3 = 2;
    }
}

static u8 JournalController_PageExists(JournalManager *journalManager, u8 page)
{
    JournalEntryTitle journalEntryTitle;

    JournalEntry_GetData(journalManager->journalEntry, &journalEntryTitle, JOURNAL_TITLE, page);

    if (journalEntryTitle.year == 0 && journalEntryTitle.month == 0 && journalEntryTitle.day == 0) {
        return FALSE;
    }

    return TRUE;
}

static u8 JournalController_NewDirectionPageExists(JournalManager *journalManager, s8 pageChange)
{
    if (pageChange == 1) {
        if (journalManager->page != (MAX_JOURNAL_ENTRIES - 1) && JournalController_PageExists(journalManager, journalManager->page + 1) == TRUE) {
            return TRUE;
        }
    } else if (journalManager->page != 0 && JournalController_PageExists(journalManager, journalManager->page - 1) == TRUE) {
        return TRUE;
    }

    return FALSE;
}

static void JournalController_LoadNewPagePalette(JournalManager *journalManager, u8 bgLayer, u8 palette)
{
    u8 width = journalManager->wideMode ? WIDE_JOURNAL_COLS : 32;
    u8 height = journalManager->wideMode ? 24 : 32;

    Bg_ChangeTilemapRectPalette(journalManager->bgConfig, bgLayer, 0, 0, width, height, palette);
    Bg_ScheduleTilemapTransfer(journalManager->bgConfig, bgLayer);
}

static void ov81_021D1434(JournalManager *journalManager)
{
    u16 *tilemapBuffer = Bg_GetTilemapBuffer(journalManager->bgConfig, 0);
    MI_CpuCopy16(tilemapBuffer, journalManager->tilemapBuffer_85C, journalManager->wideMode ? 0x1000 : 0x800);
}

static void ov81_021D1450(JournalManager *journalManager, u16 *tilemapBufferSrc, u16 bgLayer, u16 param3)
{
    u16 *tilemapBuffer = Bg_GetTilemapBuffer(journalManager->bgConfig, bgLayer);
    u16 j, i;

    if (journalManager->wideMode) {
        int visible = sWideTurnCols[param3];
        for (int x = 0; x < WIDE_JOURNAL_COLS; x++) {
            if (x >= visible) {
                for (int y = 0; y < 24; y++) {
                    tilemapBuffer[WideTilemapIdx(x, y)] = 0;
                }
                continue;
            }
            int srcX = (visible == WIDE_JOURNAL_COLS) ? x : (x * (WIDE_JOURNAL_COLS - 1)) / (visible > 1 ? visible - 1 : 1);
            for (int y = 0; y < 24; y++) {
                tilemapBuffer[WideTilemapIdx(x, y)] = tilemapBufferSrc[WideTilemapIdx(srcX, y)];
            }
        }
        Bg_ScheduleTilemapTransfer(journalManager->bgConfig, bgLayer);
        return;
    }

    for (i = 0; i < 32; i++) {
        if (Unk_ov81_021D33E8[param3][i] == 0xff) {
            Bg_FillTilemapRect(journalManager->bgConfig, bgLayer, 0, i, 0, 1, 32, 0);
            continue;
        }

        for (j = 0; j < 32; j++) {
            tilemapBuffer[j * 32 + i] = tilemapBufferSrc[j * 32 + Unk_ov81_021D33E8[param3][i]];
        }
    }

    Bg_ScheduleTilemapTransfer(journalManager->bgConfig, bgLayer);
}

static u8 ov81_021D14E0(JournalManager *journalManager)
{
    ov81_021D1450(journalManager, journalManager->tilemapBuffer_85C, journalManager->bgLayer2, journalManager->unk_105F);
    ov81_021D1450(journalManager, journalManager->tilemapBuffer_5C, journalManager->bgLayer1, journalManager->unk_105F);
    JournalController_LoadNewPagePalette(journalManager, journalManager->bgLayer1, journalManager->page + 1);

    journalManager->unk_105F++;

    if (journalManager->unk_105F == 9) {
        Bg_SetPriority(journalManager->bgLayer4, 0);
        Bg_SetPriority(journalManager->bgLayer3, 1);
        Bg_SetPriority(journalManager->bgLayer2, 2);
        Bg_SetPriority(journalManager->bgLayer1, 3);
        return TRUE;
    }

    return FALSE;
}

static u8 ov81_021D156C(JournalManager *journalManager)
{
    ov81_021D1450(journalManager, journalManager->tilemapBuffer_85C, journalManager->bgLayer4, 8 - journalManager->unk_105F);
    ov81_021D1450(journalManager, journalManager->tilemapBuffer_5C, journalManager->bgLayer3, 8 - journalManager->unk_105F);
    JournalController_LoadNewPagePalette(journalManager, journalManager->bgLayer3, journalManager->page);

    if (journalManager->unk_105F == 1) {
        Bg_SetPriority(journalManager->bgLayer4, 0);
        Bg_SetPriority(journalManager->bgLayer3, 1);
        Bg_SetPriority(journalManager->bgLayer2, 2);
        Bg_SetPriority(journalManager->bgLayer1, 3);
    }

    journalManager->unk_105F++;

    if (journalManager->unk_105F == 9) {
        return TRUE;
    }

    return FALSE;
}
