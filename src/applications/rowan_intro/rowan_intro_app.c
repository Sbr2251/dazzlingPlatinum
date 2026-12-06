#include <nitro.h>
#include <stdlib.h>
#include <string.h>

#ifdef SDK_PORT
#include <simulator/sim.h>
#include "port/sim_wide.h"
#endif

#include "constants/heap.h"
#include "constants/string.h"
#include "constants/versions.h"
#include "generated/genders.h"

#include "applications/naming_screen.h"
#include "applications/rowan_intro/main.h"

#include "bg_window.h"
#include "brightness_controller.h"
#include "character_sprite.h"
#include "font.h"
#include "game_options.h"
#include "game_start.h"
#include "graphics.h"
#include "gx_layers.h"
#include "heap.h"
#include "list_menu.h"
#include "main.h"
#include "message.h"
#include "overlay_manager.h"
#include "palette.h"
#include "pokemon.h"
#include "render_text.h"
#include "render_window.h"
#include "save_player.h"
#include "savedata.h"
#include "savedata_misc.h"
#include "screen_fade.h"
#include "sound.h"
#include "sound_playback.h"
#include "string_gf.h"
#include "string_list.h"
#include "string_template.h"
#include "sys_task_manager.h"
#include "system.h"
#include "text.h"
#include "text_banks.h"
#include "trainer_info.h"
#include "unk_0201567C.h"
#include "yes_no_touch_menu.h"

#include "res/text/bank/rowan_intro.h"

FS_EXTERN_OVERLAY(game_start);

enum RowanIntroState {
    RI_STATE_FIRST_FADE_BLACK_START = 0,
    RI_STATE_FIRST_FADE_BLACK_END,
    RI_STATE_FADE_IN_ROWAN_START,
    RI_STATE_FADE_IN_ROWAN_END,
    RI_STATE_DIALOGUE_WELCOME,
    RI_STATE_GENDR_FADE_OUT_ROWAN,
    RI_STATE_GENDR_FADE_IN_AVATAR_PREP,
    RI_STATE_GENDR_FADE_IN_AVATAR_MALE,
    RI_STATE_GENDR_FADE_IN_AVATAR_FEMALE,
    RI_STATE_GENDR_DIALOGUE,
    RI_STATE_GENDR_CHOICE,
    RI_STATE_GENDR_FADE_OUT_AVATAR_FEMALE,
    RI_STATE_GENDR_CENTRE_AVATAR_MALE,
    RI_STATE_GENDR_FADE_OUT_AVATAR_MALE,
    RI_STATE_GENDR_CENTRE_AVATAR_FEMALE,
    RI_STATE_GENDR_CONFIRM_DIALOGUE,
    RI_STATE_GENDR_CONFIRM_CHOICE_BOX,
    RI_STATE_GENDR_REPEAT,
    RI_STATE_NAME_DIALOGUE,
    RI_STATE_NAME_APP_KEYBOARD,
    RI_STATE_NAME_KEYBOARD,
    RI_STATE_NAME_KEYBOARD_FADE_INTO_AVATAR,
    RI_STATE_NAME_CONFIRM_DIALOGUE,
    RI_STATE_NAME_CONFIRM_CHOICE_BOX,
    RI_STATE_NAME_FADE_OUT_AVATAR,
    RI_STATE_LOAD_ROWAN_TILEMAP_0,
    RI_STATE_FADE_IN_ROWAN_AFTER_NAME,
    RI_STATE_FADE_OUT_ROWAN_FOR_RIVAL,
    RI_STATE_LOAD_RIVAL_TILEMAP,
    RI_STATE_FADE_IN_RIVAL,
    RI_STATE_RIVAL_NAME_DIALOGUE,
    RI_STATE_MOVE_RIVAL_RIGHT_FOR_NAMES,
    RI_STATE_RIVAL_NAME_CHOICE_BOX,
    RI_STATE_MOVE_RIVAL_LEFT_AFTER_NAME,
    RI_STATE_RIVAL_NAME_APP_KEYBOARD,
    RI_STATE_RIVAL_NAME_KEYBOARD,
    RI_STATE_RIVAL_NAME_KEYBOARD_FADE_INTO_AVATAR,
    RI_STATE_RIVAL_NAME_CONFIRM_DIALOGUE,
    RI_STATE_RIVAL_NAME_CONFIRM_CHOICE_BOX,
    RI_STATE_FADE_OUT_RIVAL,
    RI_STATE_LOAD_ROWAN_TILEMAP_1,
    RI_STATE_FADE_IN_ROWAN_AFTER_RIVAL,
    RI_STATE_DELAY_BEFORE_END_0,
    RI_STATE_DIALOGUE_END,
    RI_STATE_FADE_OUT_ROWAN_END,
    RI_STATE_DELAY_BEFORE_END_1,
    RI_STATE_LOAD_MINI_AVATAR,
    RI_STATE_FADE_IN_AVATAR_END,
    RI_STATE_DELAY_BEFORE_END_2,
    RI_STATE_AVATAR_SHRINK_ANIMATION,
    RI_STATE_END,
    RI_STATE_EXIT,
};

enum RowanIntroAppState {
    RI_APP_STATE_INIT = 0,
    RI_APP_STATE_RUNNING,
    RI_APP_STATE_EXIT,
    RI_APP_STATE_CHANGE_APP_WAIT_FADE,
    RI_APP_STATE_CHANGE_APP,
    RI_APP_STATE_INIT_AGAIN,
};

enum MoveBgLayerCases {
    MBL_CASE_CENTRE_AVATAR = 0,
    MBL_CASE_MOVE_RIGHT,
    MBL_CASE_MOVE_LEFT,
};

enum FadeBgLayerState {
    FBL_STATE_INIT = 0,
    FBL_STATE_FADE_IN,
    FBL_STATE_FADE_OUT,
    FBL_STATE_END,
};

enum DisplayMessageState {
    DM_STATE_INIT = 0,
    DM_STATE_PRINT,
    DM_STATE_END,
};

enum ChoicesCase {
    CC_YESNO = 0,
    CC_RIVAL_NAMES,
};

typedef struct RowanIntro {
    enum HeapID heapID;
    SaveData *saveData;
    Options *options;
    enum RowanIntroState state;
    enum RowanIntroState bufferedState;
    ApplicationManager *appMan;
    BgConfig *bgConfig;
    Window textWindow;
    int choiceBoxState;
    Window choiceBoxWindow;
    ListMenu *listMenu;
    StringList *choices;
    #ifdef SDK_BUILD_ARM
    int playerChoice;
    #else
    u64 playerChoice;
    #endif
    MessageLoader *msgLoader;
    enum DisplayMessageState displayMessageState;
    int textPrinterID;
    String *string;
    PaletteAnimator *unk_60;
    StringTemplate *strFormatter;
    YesNoTouchMenu *yesNoTouchMenu;
    SysTask *unused;
    NamingScreenArgs *playerNamingScreenArgs;
    NamingScreenArgs *rivalNamingScreenArgs;
    enum FadeBgLayerState fadeBgLayerState;
    int fadeBgLayerCurAlpha;
    int fadeBgLayerCurAlphaInv;
    enum Gender playerGender;
    // This is an index into the tilemapLocations structure in RowanIntro_LoadLayer3Tilemap
    u8 bgLayer3TilemapIndex;
    // These are indices into the tilemapLocations structure in RowanIntro_LoadTilemap.
    u8 bgLayer1TilemapIndex;
    u8 bgLayer2TilemapIndex;
    // This is an index into the tilemapLocations structure in RowanIntro_LoadSubLayer3Tilemap
    u8 bgSubLayer3TilemapIndex;
    u8 maleRunAnimSpriteIndex;
    u8 maleRunAnimUpdateCounter;
    u8 femaleRunAnimSpriteIndex;
    u8 femaleRunAnimUpdateCounter;
    int delayUpdateCounter;
    int animProgressCounter;
    int animDelayUpdateCounter;
#ifdef SDK_PORT
    BOOL wideMode;
    BOOL wideActive;
#endif
} RowanIntro;

#ifdef SDK_PORT
#define WIDE_ROWAN_INTRO_WIDTH        342
#define WIDE_ROWAN_CENTER_SCROLL_X    (-4)  // tilemap cols 17..24 (x=136..200) -> screen x=140..204 (center 172 in 342px)
#define WIDE_ROWAN_AVATAR_SPREAD_X    64    // Girl at x=76..140 (center 108), Boy at x=204..268 (center 236)
#define WIDE_ROWAN_TILEMAP_COL_OFFSET 5     // shifts 32-col classic tilemap (cols 0..31) into cols 5..36 of 512x256 BG
#define WIDE_ROWAN_MSG_LEFT           4
#define WIDE_ROWAN_MSG_WIDTH          34    // 272px interior, outer frame cols 2..40 (16px left, 14px right margin)
#define WIDE_ROWAN_MSG_BASE_TILE      ((0x400 - (18 + 12) - 9) - (WIDE_ROWAN_MSG_WIDTH * 4))
#define WIDE_ROWAN_YESNO_LEFT         31
#define WIDE_ROWAN_YESNO_TOP          12
#define WIDE_ROWAN_YESNO_BASE_TILE    (WIDE_ROWAN_MSG_BASE_TILE - (6 * 4))
#define WIDE_ROWAN_RIVAL_BASE_TILE    (WIDE_ROWAN_YESNO_BASE_TILE - (14 * 10))

static BOOL RowanIntro_IsWidePixelMode(void)
{
    if (!SIM_Wide_IsWideLayout()) {
        return FALSE;
    }

    if (!SIM_Headless_Enabled()) {
        return TRUE;
    }

    const char *wideIntro = getenv("SIM_FX_WIDE_ROWAN_INTRO");
    const char *interactive = getenv("SIM_HEADLESS_INTERACTIVE_FX");
    return (wideIntro != NULL && wideIntro[0] == '1')
        || (interactive != NULL && interactive[0] == '1');
}

static void RowanIntro_DrainMainTouch(void)
{
    int tx, ty;
    while (SIM_Wide_PollMainTouch(&tx, &ty)) {
        // discard stray clicks during fades and transitions
    }
}
#endif

static int RowanIntro_CenterScrollX(const RowanIntro *manager)
{
#ifdef SDK_PORT
    if (manager->wideMode) {
        return WIDE_ROWAN_CENTER_SCROLL_X;
    }
#endif
    (void)manager;
    return 0;
}

static int RowanIntro_AvatarSpreadX(const RowanIntro *manager)
{
#ifdef SDK_PORT
    if (manager->wideMode) {
        return WIDE_ROWAN_AVATAR_SPREAD_X;
    }
#endif
    (void)manager;
    return 8 * 6;
}

static void RowanIntro_VBlankCallback(void *manager);
static void RowanIntro_InitGraphics(RowanIntro *manager);
static void RowanIntro_FreeGraphics(RowanIntro *manager);
static void RowanIntro_InitMessageStructs(RowanIntro *manager);
static void RowanIntro_FreeMessageStructs(RowanIntro *manager);
// relating to unkown structure
static void RowanIntro_InitYesNoTouchMenu(RowanIntro *manager);
static void RowanIntro_FreeYesNoTouchMenu(RowanIntro *manager);
static void RowanIntro_LoadInitialTilemaps(RowanIntro *manager);
static void RowanIntro_LoadLayer3Tilemap(RowanIntro *manager);
static void RowanIntro_LoadTilemap(RowanIntro *manager);
static void RowanIntro_LoadSubLayer3Tilemap(RowanIntro *manager);
static BOOL RowanIntro_Run(RowanIntro *manager);

int RowanIntroTv_Init(ApplicationManager *appMan, int *state);
int RowanIntroTv_Main(ApplicationManager *appMan, int *state);
int RowanIntroTv_Exit(ApplicationManager *appMan, int *state);

const ApplicationManagerTemplate sDummyApplicationManagerTemplate = {
    .init = RowanIntro_Init,
    .main = RowanIntro_Main,
    .exit = RowanIntro_Exit,
    .overlayID = FS_OVERLAY_ID_NONE,
};

static const ApplicationManagerTemplate sTvApplicationTemplate = {
    .init = RowanIntroTv_Init,
    .main = RowanIntroTv_Main,
    .exit = RowanIntroTv_Exit,
    .overlayID = FS_OVERLAY_ID_NONE,
};

BOOL RowanIntro_Init(ApplicationManager *appMan, int *unusedState)
{
    RowanIntro *manager;

    Heap_Create(HEAP_ID_APPLICATION, HEAP_ID_ROWAN_INTRO, 0x40000);

    manager = ApplicationManager_NewData(appMan, sizeof(RowanIntro), HEAP_ID_ROWAN_INTRO);
    memset(manager, 0, sizeof(RowanIntro));

    manager->heapID = HEAP_ID_ROWAN_INTRO;
    manager->saveData = ((ApplicationArgs *)ApplicationManager_Args(appMan))->saveData;
    manager->options = SaveData_GetOptions(manager->saveData);
    manager->state = RI_STATE_FIRST_FADE_BLACK_START;
    manager->bufferedState = RI_STATE_FIRST_FADE_BLACK_START;
    manager->appMan = NULL;
    manager->playerNamingScreenArgs = NamingScreenArgs_Init(HEAP_ID_ROWAN_INTRO, NAMING_SCREEN_TYPE_PLAYER, 0, TRAINER_NAME_LEN, manager->options);
    manager->rivalNamingScreenArgs = NamingScreenArgs_Init(HEAP_ID_ROWAN_INTRO, NAMING_SCREEN_TYPE_RIVAL, 0, TRAINER_NAME_LEN, manager->options);
    manager->bgLayer3TilemapIndex = 0;
    manager->bgLayer1TilemapIndex = 0;
    manager->bgLayer2TilemapIndex = 0;
    manager->bgSubLayer3TilemapIndex = 0;
    manager->delayUpdateCounter = 0;

    return TRUE;
}

BOOL RowanIntro_Main(ApplicationManager *appMan, int *state)
{
    RowanIntro *manager = ApplicationManager_Data(appMan);
    BOOL isFinished = FALSE;

    switch (*state) {
    case RI_APP_STATE_INIT:
        SetScreenColorBrightness(DS_SCREEN_MAIN, COLOR_BLACK);
        SetScreenColorBrightness(DS_SCREEN_SUB, COLOR_BLACK);

        SetVBlankCallback(NULL, NULL);
        SetHBlankCallback(NULL, NULL);

        GXLayers_DisableEngineALayers();
        GXLayers_DisableEngineBLayers();

        GX_SetVisiblePlane(0);
        GXS_SetVisiblePlane(0);
        SetAutorepeat(4, 8);

        RowanIntro_InitGraphics(manager);
        RowanIntro_InitMessageStructs(manager);
        RowanIntro_InitYesNoTouchMenu(manager);

        SetVBlankCallback(RowanIntro_VBlankCallback, (void *)manager);
        GXLayers_TurnBothDispOn();

        *state = RI_APP_STATE_RUNNING;
        break;
    case RI_APP_STATE_RUNNING:
        if (RowanIntro_Run(manager) == TRUE) {
            StartScreenFade(
                FADE_BOTH_SCREENS,
                FADE_TYPE_BRIGHTNESS_OUT,
                FADE_TYPE_BRIGHTNESS_OUT,
                COLOR_BLACK,
                6,
                1,
                manager->heapID);
            *state = RI_APP_STATE_EXIT;
        }

        if (manager->appMan != NULL) {
            StartScreenFade(
                FADE_BOTH_SCREENS,
                FADE_TYPE_BRIGHTNESS_OUT,
                FADE_TYPE_BRIGHTNESS_OUT,
                COLOR_BLACK,
                6,
                1,
                manager->heapID);
            *state = RI_APP_STATE_CHANGE_APP_WAIT_FADE;
        }
        break;
    case RI_APP_STATE_EXIT:
        if (IsScreenFadeDone() == TRUE) {
            RowanIntro_FreeMessageStructs(manager);
            RowanIntro_FreeGraphics(manager);
            RowanIntro_FreeYesNoTouchMenu(manager);
            SetVBlankCallback(NULL, NULL);

            isFinished = TRUE;
        }
        break;
    case RI_APP_STATE_CHANGE_APP_WAIT_FADE:
        if (IsScreenFadeDone() == TRUE) {
            RowanIntro_FreeMessageStructs(manager);
            RowanIntro_FreeGraphics(manager);
            RowanIntro_FreeYesNoTouchMenu(manager);
            SetVBlankCallback(NULL, NULL);
            *state = RI_APP_STATE_CHANGE_APP;
        }
        break;
    case RI_APP_STATE_CHANGE_APP:
        if (ApplicationManager_Exec(manager->appMan) == TRUE) {
            ApplicationManager_Free(manager->appMan);
            manager->appMan = NULL;
            *state = RI_APP_STATE_INIT_AGAIN;
        }
        break;
    case RI_APP_STATE_INIT_AGAIN:
        *state = RI_APP_STATE_INIT;
        break;
    }

    return isFinished;
}

BOOL RowanIntro_Exit(ApplicationManager *appMan, int *unusedState)
{
    RowanIntro *manager = ApplicationManager_Data(appMan);
    enum HeapID heapID = manager->heapID;

    TrainerInfo_SetNameFromString(
        SaveData_GetTrainerInfo(manager->saveData),
        manager->playerNamingScreenArgs->textInputStr);
    TrainerInfo_SetGender(
        SaveData_GetTrainerInfo(manager->saveData),
        manager->playerNamingScreenArgs->playerGenderOrMonSpecies);

    {
        MiscSaveBlock *miscSaveBlock = SaveData_MiscSaveBlock(manager->saveData);

        MiscSaveBlock_SetRivalName(miscSaveBlock, manager->rivalNamingScreenArgs->textInputStr);
    }

    NamingScreenArgs_Free(manager->playerNamingScreenArgs);
    NamingScreenArgs_Free(manager->rivalNamingScreenArgs);
    ApplicationManager_FreeData(appMan);
    Heap_Destroy(heapID);
    EnqueueApplication(FS_OVERLAY_ID(game_start), &gGameStartNewSaveAppTemplate);

    return TRUE;
}

static void RowanIntro_VBlankCallback(void *managerVoid)
{
    RowanIntro *manager = managerVoid;
    Bg_RunScheduledUpdates(manager->bgConfig);
}

static void RowanIntro_InitGraphics(RowanIntro *manager)
{
#ifdef SDK_PORT
    manager->wideMode = RowanIntro_IsWidePixelMode();
    if (manager->wideMode && !manager->wideActive) {
        SIM_Wide_PushScene(SIM_WIDE_SCENE_MENU_SINGLE);
        SIM_Wide_SetWide2DWidth(WIDE_ROWAN_INTRO_WIDTH);
        SIM_Wide_SetMainTouchEnabled(1);
        manager->wideActive = TRUE;
        RowanIntro_DrainMainTouch();
    }
#endif

    {
        GXBanks banks = {
            .unk_00 = GX_VRAM_BG_128_B,
            .unk_04 = GX_VRAM_BGEXTPLTT_NONE,
            .unk_08 = GX_VRAM_SUB_BG_128_C,
            .unk_0C = GX_VRAM_SUB_BGEXTPLTT_NONE,
            .unk_10 = GX_VRAM_OBJ_NONE,
            .unk_14 = GX_VRAM_OBJEXTPLTT_NONE,
            .unk_18 = GX_VRAM_SUB_OBJ_NONE,
            .unk_1C = GX_VRAM_SUB_OBJEXTPLTT_NONE,
            .unk_20 = GX_VRAM_TEX_NONE,
            .unk_24 = GX_VRAM_TEXPLTT_NONE
        };

        GXLayers_SetBanks(&banks);
    }

    {
        manager->bgConfig = BgConfig_New(manager->heapID);
    }

    {
        GraphicsModes graphicsModes = {
            .displayMode = GX_DISPMODE_GRAPHICS,
            .mainBgMode = GX_BGMODE_0,
            .subBgMode = GX_BGMODE_0,
            .bg0As2DOr3D = GX_BG0_AS_2D
        };

        SetAllGraphicsModes(&graphicsModes);
    }
    {
        BgTemplate bgConfig = {
            .x = 0,
            .y = 0,
            .bufferSize = 0x800,
            .baseTile = 0,
            .screenSize = BG_SCREEN_SIZE_256x256,
            .colorMode = GX_BG_COLORMODE_16,
            .bgExtPltt = GX_BG_EXTPLTT_01,
            .priority = 1,
            .areaOver = 0,
            .mosaic = FALSE,
        };
        int scrBase0 = GX_BG_SCRBASE_0x7800;
        int scrBase1 = GX_BG_SCRBASE_0x7000;
        int scrBase2 = GX_BG_SCRBASE_0x6800;
        int scrBase3 = GX_BG_SCRBASE_0x6000;

#ifdef SDK_PORT
        if (manager->wideMode) {
            bgConfig.bufferSize = 0x1000;
            bgConfig.screenSize = BG_SCREEN_SIZE_512x256;
            scrBase0 = GX_BG_SCRBASE_0x0000;
            scrBase1 = GX_BG_SCRBASE_0x1000;
            scrBase2 = GX_BG_SCRBASE_0x2000;
            scrBase3 = GX_BG_SCRBASE_0x3000;
        }
#endif

        bgConfig.screenBase = scrBase0;
        bgConfig.charBase = GX_BG_CHARBASE_0x18000;
        Bg_InitFromTemplate(
            manager->bgConfig,
            BG_LAYER_MAIN_0,
            &bgConfig,
            BG_TYPE_STATIC);
        Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_0);

        bgConfig.screenBase = scrBase1;
        bgConfig.charBase = GX_BG_CHARBASE_0x14000;
        Bg_InitFromTemplate(
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            &bgConfig,
            BG_TYPE_STATIC);
        Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_1);

        bgConfig.screenBase = scrBase2;
        bgConfig.charBase = GX_BG_CHARBASE_0x10000;
        Bg_InitFromTemplate(
            manager->bgConfig,
            BG_LAYER_MAIN_2,
            &bgConfig,
            BG_TYPE_STATIC);
        Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_2);

        bgConfig.screenBase = scrBase3;
        bgConfig.charBase = GX_BG_CHARBASE_0x0c000;
        Bg_InitFromTemplate(
            manager->bgConfig,
            BG_LAYER_MAIN_3,
            &bgConfig,
            BG_TYPE_STATIC);
        Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_3);

        LoadMessageBoxGraphics(
            manager->bgConfig,
            BG_LAYER_MAIN_0,
            0x400 - (18 + 12),
            4,
            0,
            manager->heapID);
        LoadStandardWindowGraphics(
            manager->bgConfig,
            BG_LAYER_MAIN_0,
            (0x400 - (18 + 12)) - 9,
            3,
            0,
            manager->heapID);
        Font_LoadTextPalette(PAL_LOAD_MAIN_BG, PLTT_OFFSET(5), manager->heapID);
        Font_LoadScreenIndicatorsPalette(
            PAL_LOAD_MAIN_BG,
            6 * (2 * 16),
            manager->heapID);
    }
    {
        BgTemplate bgConfig = {
            .x = 0,
            .y = 0,
            .bufferSize = 0x800,
            .baseTile = 0,
            .screenSize = BG_SCREEN_SIZE_256x256,
            .colorMode = GX_BG_COLORMODE_16,
            .bgExtPltt = GX_BG_EXTPLTT_01,
            .priority = 0,
            .areaOver = 0,
            .mosaic = FALSE,
        };

        bgConfig.screenBase = GX_BG_SCRBASE_0x7800;
        bgConfig.charBase = GX_BG_CHARBASE_0x18000;
        Bg_InitFromTemplate(
            manager->bgConfig,
            BG_LAYER_SUB_0,
            &bgConfig,
            BG_TYPE_STATIC);
        Bg_ClearTilemap(manager->bgConfig, BG_LAYER_SUB_0);

        bgConfig.screenBase = GX_BG_SCRBASE_0x7000;
        bgConfig.charBase = GX_BG_CHARBASE_0x14000;
        Bg_InitFromTemplate(
            manager->bgConfig,
            BG_LAYER_SUB_1,
            &bgConfig,
            BG_TYPE_STATIC);
        Bg_ClearTilemap(manager->bgConfig, BG_LAYER_SUB_1);

        bgConfig.screenBase = GX_BG_SCRBASE_0x6800;
        bgConfig.charBase = GX_BG_CHARBASE_0x10000;
        Bg_InitFromTemplate(
            manager->bgConfig,
            BG_LAYER_SUB_2,
            &bgConfig,
            BG_TYPE_STATIC);
        Bg_ClearTilemap(manager->bgConfig, BG_LAYER_SUB_2);

        bgConfig.screenBase = GX_BG_SCRBASE_0x6000;
        bgConfig.charBase = GX_BG_CHARBASE_0x0c000;
        Bg_InitFromTemplate(
            manager->bgConfig,
            BG_LAYER_SUB_3,
            &bgConfig,
            BG_TYPE_STATIC);
        Bg_ClearTilemap(manager->bgConfig, BG_LAYER_SUB_3);
    }

    Bg_ToggleLayer(BG_LAYER_MAIN_0, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_1, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_2, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_3, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_0, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_1, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_2, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_3, FALSE);

    RowanIntro_LoadInitialTilemaps(manager);

    manager->fadeBgLayerState = FBL_STATE_INIT;
}

static void RowanIntro_FreeGraphics(RowanIntro *manager)
{
    Bg_ToggleLayer(BG_LAYER_MAIN_0, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_1, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_2, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_3, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_0, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_1, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_2, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_3, FALSE);

    Bg_FreeTilemapBuffer(manager->bgConfig, BG_LAYER_MAIN_0);

    Bg_FreeTilemapBuffer(manager->bgConfig, BG_LAYER_MAIN_1);
    Bg_FreeTilemapBuffer(manager->bgConfig, BG_LAYER_MAIN_2);
    Bg_FreeTilemapBuffer(manager->bgConfig, BG_LAYER_MAIN_3);

    Bg_FreeTilemapBuffer(manager->bgConfig, BG_LAYER_SUB_0);
    Bg_FreeTilemapBuffer(manager->bgConfig, BG_LAYER_SUB_1);
    Bg_FreeTilemapBuffer(manager->bgConfig, BG_LAYER_SUB_2);
    Bg_FreeTilemapBuffer(manager->bgConfig, BG_LAYER_SUB_3);

    Heap_Free(manager->bgConfig);

#ifdef SDK_PORT
    if (manager->wideActive) {
        SIM_Wide_SetMainTouchEnabled(0);
        SIM_Wide_SetWide2DWidth(0);
        SIM_Wide_PopScene();
        manager->wideActive = FALSE;
    }
#endif
}

static void RowanIntro_InitMessageStructs(RowanIntro *manager)
{
    manager->msgLoader = MessageLoader_Init(
        MSG_LOADER_LOAD_ON_DEMAND,
        NARC_INDEX_MSGDATA__PL_MSG,
        TEXT_BANK_ROWAN_INTRO,
        manager->heapID);

    Text_ResetAllPrinters();

    manager->unk_60 = sub_0201567C(NULL, 0, 6, manager->heapID);
    manager->strFormatter = StringTemplate_Default(manager->heapID);
    manager->displayMessageState = DM_STATE_INIT;
    manager->choiceBoxState = 0;
}

static void RowanIntro_FreeMessageStructs(RowanIntro *manager)
{
    StringTemplate_Free(manager->strFormatter);
    sub_02015760(manager->unk_60);
    MessageLoader_Free(manager->msgLoader);
}

static void RowanIntro_InitYesNoTouchMenu(RowanIntro *manager)
{
    manager->yesNoTouchMenu = YesNoTouchMenu_New(manager->heapID);
}

static void RowanIntro_FreeYesNoTouchMenu(RowanIntro *manager)
{
    YesNoTouchMenu_Free(manager->yesNoTouchMenu);
}

static BOOL RowanIntro_FadeBgLayer(
    RowanIntro *manager,
    enum BgLayer bgLayer,
    enum FadeDirection fadeDirection)
{
    BOOL isFinished = FALSE;
    GXBlendPlaneMask blendPlaneMask;
    BOOL isSubLayer;

    switch (bgLayer) {
    default:
    case BG_LAYER_MAIN_0:
        blendPlaneMask = GX_BLEND_PLANEMASK_BG0;
        isSubLayer = FALSE;
        break;
    case BG_LAYER_MAIN_1:
        blendPlaneMask = GX_BLEND_PLANEMASK_BG1;
        isSubLayer = FALSE;
        break;
    case BG_LAYER_MAIN_2:
        blendPlaneMask = GX_BLEND_PLANEMASK_BG2;
        isSubLayer = FALSE;
        break;
    case BG_LAYER_SUB_0:
        blendPlaneMask = GX_BLEND_PLANEMASK_BG0;
        isSubLayer = TRUE;
        break;
    case BG_LAYER_SUB_1:
        blendPlaneMask = GX_BLEND_PLANEMASK_BG1;
        isSubLayer = TRUE;
        break;
    case BG_LAYER_SUB_2:
        blendPlaneMask = GX_BLEND_PLANEMASK_BG2;
        isSubLayer = TRUE;
        break;
    }

    switch (manager->fadeBgLayerState) {
    case FBL_STATE_INIT:
        if (fadeDirection == FADE_IN) {
            manager->fadeBgLayerCurAlpha = 0;
            manager->fadeBgLayerCurAlphaInv = 16;
            manager->fadeBgLayerState = FBL_STATE_FADE_IN;

            if (isSubLayer == FALSE) {
                G2_SetBlendAlpha(
                    blendPlaneMask,
                    GX_BLEND_PLANEMASK_BG1 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3,
                    manager->fadeBgLayerCurAlpha,
                    manager->fadeBgLayerCurAlphaInv);
            } else {
                G2S_SetBlendAlpha(
                    blendPlaneMask,
                    GX_BLEND_PLANEMASK_BG1 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3,
                    manager->fadeBgLayerCurAlpha,
                    manager->fadeBgLayerCurAlphaInv);
            }

            Bg_ToggleLayer(bgLayer, TRUE);
        } else {
            manager->fadeBgLayerCurAlpha = 16;
            manager->fadeBgLayerCurAlphaInv = 0;
            manager->fadeBgLayerState = FBL_STATE_FADE_OUT;
        }
        break;
    case FBL_STATE_FADE_IN:
        if (manager->fadeBgLayerCurAlphaInv) {
            manager->fadeBgLayerCurAlpha++;
            manager->fadeBgLayerCurAlphaInv--;

            if (isSubLayer == FALSE) {
                G2_SetBlendAlpha(
                    blendPlaneMask,
                    GX_BLEND_PLANEMASK_BG1 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3,
                    manager->fadeBgLayerCurAlpha,
                    manager->fadeBgLayerCurAlphaInv);
            } else {
                G2S_SetBlendAlpha(
                    blendPlaneMask,
                    GX_BLEND_PLANEMASK_BG1 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3,
                    manager->fadeBgLayerCurAlpha,
                    manager->fadeBgLayerCurAlphaInv);
            }
        } else {
            manager->fadeBgLayerState = FBL_STATE_END;
        }
        break;
    case FBL_STATE_FADE_OUT:
        if (manager->fadeBgLayerCurAlpha) {
            manager->fadeBgLayerCurAlpha--;
            manager->fadeBgLayerCurAlphaInv++;

            if (isSubLayer == FALSE) {
                G2_SetBlendAlpha(
                    blendPlaneMask,
                    GX_BLEND_PLANEMASK_BG1 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3,
                    manager->fadeBgLayerCurAlpha,
                    manager->fadeBgLayerCurAlphaInv);
            } else {
                G2S_SetBlendAlpha(
                    blendPlaneMask,
                    GX_BLEND_PLANEMASK_BG1 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3,
                    manager->fadeBgLayerCurAlpha,
                    manager->fadeBgLayerCurAlphaInv);
            }
        } else {
            manager->fadeBgLayerState = FBL_STATE_END;
            Bg_ToggleLayer(bgLayer, FALSE);
        }
        break;
    case FBL_STATE_END:
        G2_BlendNone();
        G2S_BlendNone();
        manager->fadeBgLayerState = FBL_STATE_INIT;
        isFinished = TRUE;
        break;
    }

    return isFinished;
}

static BOOL RowanIntro_Delay(RowanIntro *manager, int updateCount)
{
    if (manager->delayUpdateCounter < updateCount) {
        manager->delayUpdateCounter++;
        return FALSE;
    } else {
        manager->delayUpdateCounter = 0;
        return TRUE;
    }
}

static void RowanIntro_ChangePaletteAndCopyTilemap(RowanIntro *manager, enum BgLayer bgLayer, int palette)
{
    u8 width = 32;
#ifdef SDK_PORT
    if (manager->wideMode && bgLayer < BG_LAYER_SUB_0) {
        width = 64;
    }
#endif
    Bg_ChangeTilemapRectPalette(
        manager->bgConfig,
        bgLayer,
        0,
        0,
        width,
        24,
        palette);
    Bg_CopyTilemapBufferToVRAM(manager->bgConfig, bgLayer);
}

typedef struct ChoiceInfo {
    u32 textID;
    u32 choiceIndex;
} ChoiceInfo;

static const WindowTemplate sDisplayMessageTemplate = {
    .bgLayer = BG_LAYER_MAIN_0,
    .tilemapLeft = 2,
    .tilemapTop = 0x13,
    .width = 0x1B,
    .height = 4,
    .palette = 6,
    .baseTile = 0x36D,
};
static const WindowTemplate sYesNoWindowTemplate = {
    .bgLayer = BG_LAYER_MAIN_0,
    .tilemapLeft = 2,
    .tilemapTop = 3,
    .width = 6,
    .height = 4,
    .palette = 5,
    .baseTile = 0x355,
};
static const WindowTemplate sRivalNamesChoiceBoxTemplate = {
    .bgLayer = BG_LAYER_MAIN_0,
    .tilemapLeft = 2,
    .tilemapTop = 3,
    .width = 14,
    .height = 10,
    .palette = 5,
    .baseTile = 0x2E1,
};
#ifdef SDK_PORT
static const WindowTemplate sWideDisplayMessageTemplate = {
    .bgLayer = BG_LAYER_MAIN_0,
    .tilemapLeft = WIDE_ROWAN_MSG_LEFT,
    .tilemapTop = 0x13,
    .width = WIDE_ROWAN_MSG_WIDTH,
    .height = 4,
    .palette = 6,
    .baseTile = WIDE_ROWAN_MSG_BASE_TILE,
};
static const WindowTemplate sWideYesNoWindowTemplate = {
    .bgLayer = BG_LAYER_MAIN_0,
    .tilemapLeft = WIDE_ROWAN_YESNO_LEFT,
    .tilemapTop = WIDE_ROWAN_YESNO_TOP,
    .width = 6,
    .height = 4,
    .palette = 5,
    .baseTile = WIDE_ROWAN_YESNO_BASE_TILE,
};
static const WindowTemplate sWideRivalNamesChoiceBoxTemplate = {
    .bgLayer = BG_LAYER_MAIN_0,
    .tilemapLeft = 4,
    .tilemapTop = 3,
    .width = 14,
    .height = 10,
    .palette = 5,
    .baseTile = WIDE_ROWAN_RIVAL_BASE_TILE,
};
#endif
static const ListMenuTemplate sChoiceBoxTemplate = {
    .choices = NULL,
    .cursorCallback = NULL,
    .printCallback = NULL,
    .window = NULL,
    .count = 0,
    .maxDisplay = 0,
    .headerXOffset = 0,
    .textXOffset = 12,
    .cursorXOffset = 0,
    .yOffset = 0,
    .textColorFg = 1,
    .textColorBg = 15,
    .textColorShadow = 2,
    .letterSpacing = 0,
    .lineSpacing = 0,
    .pagerMode = PAGER_MODE_NONE,
    .fontID = FONT_SYSTEM,
    .cursorType = 0,
    .parent = NULL,
};

static const ChoiceInfo sYesNoChoiceInfos[] = {
    { .textID = RowanIntro_Text_ChoiceYes, .choiceIndex = 1 },
    { .textID = RowanIntro_Text_ChoiceNo, .choiceIndex = 2 }
};

static const ChoiceInfo sRivalNameChoiceInfos[] = {
    { .textID = RowanIntro_Text_RivalChoiceNew, .choiceIndex = 1 },
    { .textID = RowanIntro_Text_RivalChoiceBarry, .choiceIndex = 2 },
    { .textID = RowanIntro_Text_RivalChoiceNolan, .choiceIndex = 3 },
    { .textID = RowanIntro_Text_RivalChoiceRoy, .choiceIndex = 4 },
    { .textID = RowanIntro_Text_RivalChoiceGavin, .choiceIndex = 5 }
};

static const ChoiceInfo sUnusedRivalNameChoiceInfos[] = {
    { .textID = RowanIntro_Text_RivalChoiceNew, .choiceIndex = 0x1 },
    { .textID = RowanIntro_Text_RivalChoiceClint, .choiceIndex = 0x2 },
    { .textID = RowanIntro_Text_RivalChoiceRalph, .choiceIndex = 0x3 },
    { .textID = RowanIntro_Text_RivalChoiceLewis, .choiceIndex = 0x4 },
    { .textID = RowanIntro_Text_RivalChoiceTommy, .choiceIndex = 0x5 }
};

static BOOL RowanIntro_DisplayMessage(RowanIntro *manager, u32 textID, BOOL endEarly)
{
    BOOL isFinished = FALSE;
    const WindowTemplate *msgTmpl = &sDisplayMessageTemplate;
#ifdef SDK_PORT
    if (manager->wideMode) {
        msgTmpl = &sWideDisplayMessageTemplate;
    }
#endif

    switch (manager->displayMessageState) {
    case DM_STATE_INIT:
#ifdef SDK_PORT
        if (manager->wideMode) {
            RowanIntro_DrainMainTouch();
        }
#endif
        Window_AddFromTemplate(
            manager->bgConfig,
            &manager->textWindow,
            msgTmpl);
        Window_FillRectWithColor(&manager->textWindow, 15, 0, 0, msgTmpl->width * 8, msgTmpl->height * 8);
        Window_DrawMessageBoxWithScrollCursor(
            &manager->textWindow,
            FALSE,
            0x400 - (18 + 12),
            4);
        RenderControlFlags_SetCanABSpeedUpPrint(TRUE);
        RenderControlFlags_SetAutoScrollFlags(AUTO_SCROLL_DISABLED);

        {
            String *tmpString = String_Init(0x400, manager->heapID);

            manager->string = String_Init(0x400, manager->heapID);

            MessageLoader_GetString(manager->msgLoader, textID, tmpString);
            StringTemplate_SetString(
                manager->strFormatter,
                0,
                manager->playerNamingScreenArgs->textInputStr,
                manager->playerGender,
                1,
                GAME_LANGUAGE);
            StringTemplate_SetString(
                manager->strFormatter,
                1,
                manager->rivalNamingScreenArgs->textInputStr,
                0,
                1,
                GAME_LANGUAGE);
            StringTemplate_Format(
                manager->strFormatter,
                manager->string,
                tmpString);
            String_Free(tmpString);
        }

        manager->textPrinterID = Text_AddPrinterWithParams(
            &manager->textWindow,
            FONT_MESSAGE,
            manager->string,
            0,
            0,
            Options_TextFrameDelay(manager->options),
            NULL);
        manager->displayMessageState = DM_STATE_PRINT;
        break;
    case DM_STATE_PRINT:
#ifdef SDK_PORT
        if (manager->wideMode) {
            int tx, ty;
            if (SIM_Wide_PollMainTouch(&tx, &ty)) {
                gSystem.pressedKeys |= PAD_BUTTON_A;
            }
        }
#endif
        if (!(Text_IsPrinterActive(manager->textPrinterID))) {
            String_Free(manager->string);
            manager->displayMessageState = DM_STATE_END;
        }
        break;
    case DM_STATE_END: {
        BOOL touched = FALSE;
#ifdef SDK_PORT
        if (manager->wideMode) {
            int tx, ty;
            if (SIM_Wide_PollMainTouch(&tx, &ty)) {
                touched = TRUE;
            }
        }
#endif
        if (endEarly || touched || ((gSystem.pressedKeys & PAD_BUTTON_A) == PAD_BUTTON_A)) {
            Window_Remove(&manager->textWindow);
            manager->displayMessageState = DM_STATE_INIT;
            isFinished = TRUE;
        }
    } break;
    }

    return isFinished;
}

#ifdef SDK_BUILD_ARM
static void RowanIntro_ListMenuCursorCallback(ListMenu *menu, u32 index, u8 onInit)
#else
static void RowanIntro_ListMenuCursorCallback(ListMenu *menu, u64 index, u8 onInit)
#endif
{
    if (onInit == FALSE) {
        Sound_PlayEffect(SE_CONFIRM_sseq_3);
    }
}

static BOOL RowanIntro_ChoiceBox(RowanIntro *manager, enum ChoicesCase choicesCase, BOOL allowCancel)
{
    BOOL isFinished = FALSE;
    ListMenuTemplate menuTemplate;
    const WindowTemplate *windowTemplate;
    const ChoiceInfo *choiceInfos;
    int i, choiceInfosLength;

    // case 0: starting up, case 1: waiting for choice
    switch (manager->choiceBoxState) {
    case 0:
#ifdef SDK_PORT
        if (manager->wideMode) {
            RowanIntro_DrainMainTouch();
        }
#endif
        switch (choicesCase) {
        default:
        case CC_YESNO:
            windowTemplate = &sYesNoWindowTemplate;
#ifdef SDK_PORT
            if (manager->wideMode) {
                windowTemplate = &sWideYesNoWindowTemplate;
            }
#endif
            choiceInfos = sYesNoChoiceInfos;
            choiceInfosLength = NELEMS(sYesNoChoiceInfos);
            break;
        case CC_RIVAL_NAMES:
            windowTemplate = &sRivalNamesChoiceBoxTemplate;
#ifdef SDK_PORT
            if (manager->wideMode) {
                windowTemplate = &sWideRivalNamesChoiceBoxTemplate;
            }
#endif

            if ((gGameVersion == VERSION_DIAMOND) || (GAME_VERSION == VERSION_PLATINUM)) {
                choiceInfos = sRivalNameChoiceInfos;
                choiceInfosLength = NELEMS(sRivalNameChoiceInfos);
            } else {
                choiceInfos = sUnusedRivalNameChoiceInfos;
                choiceInfosLength = NELEMS(sUnusedRivalNameChoiceInfos);
            }
            break;
        }

        Window_AddFromTemplate(
            manager->bgConfig,
            &manager->choiceBoxWindow,
            windowTemplate);

        manager->choices = StringList_New(choiceInfosLength, manager->heapID);

        for (i = 0; i < choiceInfosLength; i++) {
            StringList_AddFromMessageBank(
                manager->choices,
                manager->msgLoader,
                choiceInfos[i].textID,
                choiceInfos[i].choiceIndex);
        }

        menuTemplate = sChoiceBoxTemplate;
        menuTemplate.choices = manager->choices;
        menuTemplate.count = choiceInfosLength;
        menuTemplate.maxDisplay = choiceInfosLength;
        menuTemplate.cursorCallback = RowanIntro_ListMenuCursorCallback;
        menuTemplate.window = &manager->choiceBoxWindow;

        manager->listMenu = ListMenu_New(&menuTemplate, 0, 0, manager->heapID);

        Window_DrawStandardFrame(
            menuTemplate.window,
            1,
            (0x400 - (18 + 12)) - 9,
            3);
        Window_CopyToVRAM(&manager->choiceBoxWindow);

        manager->choiceBoxState = 1;
        break;
    case 1:
        manager->playerChoice = MENU_NOTHING_CHOSEN;
#ifdef SDK_PORT
        if (manager->wideMode) {
            int tx, ty;
            if (SIM_Wide_PollMainTouch(&tx, &ty)) {
                int left = (Window_GetXPos(&manager->choiceBoxWindow) - 1) * 8;
                int right = (Window_GetXPos(&manager->choiceBoxWindow) + Window_GetWidth(&manager->choiceBoxWindow) + 1) * 8;
                int top = (Window_GetYPos(&manager->choiceBoxWindow) - 1) * 8;
                int bottom = (Window_GetYPos(&manager->choiceBoxWindow) + Window_GetHeight(&manager->choiceBoxWindow) + 1) * 8;
                if (tx >= left && tx < right && ty >= top && ty < bottom) {
                    int row = (ty - Window_GetYPos(&manager->choiceBoxWindow) * 8) / 16;
                    int maxRows = (choicesCase == CC_RIVAL_NAMES) ? NELEMS(sRivalNameChoiceInfos) : NELEMS(sYesNoChoiceInfos);
                    if (row < 0) row = 0;
                    if (row >= maxRows) row = maxRows - 1;
                    manager->playerChoice = (u64)(row + 1);
                }
            }
        }
#endif
        if (manager->playerChoice == MENU_NOTHING_CHOSEN) {
            manager->playerChoice = ListMenu_ProcessInput(manager->listMenu);
        }

        if (manager->playerChoice == MENU_NOTHING_CHOSEN) {
            break;
        }

        if (manager->playerChoice == MENU_CANCEL && allowCancel == TRUE) {
            break;
        }

        Window_EraseStandardFrame(&manager->choiceBoxWindow, 0);
        Window_Remove(&manager->choiceBoxWindow);
        ListMenu_Free(manager->listMenu, NULL, NULL);
        StringList_Free(manager->choices);
        Sound_PlayEffect(SE_CONFIRM_sseq_3);

        manager->choiceBoxState = 0;
        isFinished = TRUE;
        break;
    }

    return isFinished;
}

static void RowanIntro_LoadInitialTilemaps(RowanIntro *manager)
{
    Graphics_LoadTilesToBgLayer(
        NARC_INDEX_DEMO__INTRO__INTRO,
        0,
        manager->bgConfig,
        BG_LAYER_MAIN_3,
        0,
        0,
        FALSE,
        manager->heapID);
    Bg_ClearTilesRange(BG_LAYER_MAIN_0, 32, 0, manager->heapID);
    Graphics_LoadTilesToBgLayer(
        NARC_INDEX_DEMO__INTRO__INTRO,
        24,
        manager->bgConfig,
        BG_LAYER_SUB_3,
        0,
        0,
        FALSE,
        manager->heapID);

    {
        int mainBgPaletteIdx, subBgPaletteIdx;

        if (gGameVersion == VERSION_PLATINUM) {
            mainBgPaletteIdx = 3;
            subBgPaletteIdx = 27;
        } else if (gGameVersion == VERSION_DIAMOND) {
            mainBgPaletteIdx = 1;
            subBgPaletteIdx = 25;
        } else {
            mainBgPaletteIdx = 2;
            subBgPaletteIdx = 26;
        }

        Graphics_LoadPalette(
            NARC_INDEX_DEMO__INTRO__INTRO,
            mainBgPaletteIdx,
            PAL_LOAD_MAIN_BG,
            0 * (2 * 16),
            (2 * 16) * 3,
            manager->heapID);
        Graphics_LoadPalette(
            NARC_INDEX_DEMO__INTRO__INTRO,
            subBgPaletteIdx,
            PAL_LOAD_SUB_BG,
            0 * (2 * 16),
            (2 * 16) * 5,
            manager->heapID);
    }

    RowanIntro_LoadLayer3Tilemap(manager);
    RowanIntro_LoadTilemap(manager);
    RowanIntro_LoadSubLayer3Tilemap(manager);

    Bg_MaskPalette(BG_LAYER_MAIN_0, 0x0);
    Bg_MaskPalette(BG_LAYER_SUB_0, 0x0);
}

static void RowanIntro_LoadLayer3Tilemap(RowanIntro *manager)
{
    int tilemapNarcMemberIdx[] = { 4, 5, 6, 7, 8 };

    if (manager->bgLayer3TilemapIndex >= 5) {
        return;
    }

#ifdef SDK_PORT
    if (manager->wideMode) {
        NNSG2dScreenData *scrn = NULL;
        void *buf = Graphics_GetScrnData(
            NARC_INDEX_DEMO__INTRO__INTRO,
            tilemapNarcMemberIdx[manager->bgLayer3TilemapIndex],
            FALSE,
            &scrn,
            manager->heapID);
        if (buf != NULL) {
            const u16 *raw = (const u16 *)scrn->rawData;
            Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_3);
            for (int y = 0; y < 24; y++) {
                const u16 *row = raw + y * 32;
                Bg_FillTilemapRect(
                    manager->bgConfig,
                    BG_LAYER_MAIN_3,
                    row[0],
                    0,
                    y,
                    WIDE_ROWAN_TILEMAP_COL_OFFSET,
                    1,
                    TILEMAP_FILL_VAL_INCLUDES_PALETTE);
                Bg_CopyRectToTilemapRect(
                    manager->bgConfig,
                    BG_LAYER_MAIN_3,
                    WIDE_ROWAN_TILEMAP_COL_OFFSET,
                    y,
                    32,
                    1,
                    scrn->rawData,
                    0,
                    y,
                    32,
                    24);
                Bg_FillTilemapRect(
                    manager->bgConfig,
                    BG_LAYER_MAIN_3,
                    row[31],
                    WIDE_ROWAN_TILEMAP_COL_OFFSET + 32,
                    y,
                    64 - (WIDE_ROWAN_TILEMAP_COL_OFFSET + 32),
                    1,
                    TILEMAP_FILL_VAL_INCLUDES_PALETTE);
            }
            Bg_CopyTilemapBufferToVRAM(manager->bgConfig, BG_LAYER_MAIN_3);
            Heap_Free(buf);
        }
        return;
    }
#endif

    Graphics_LoadTilemapToBgLayer(
        NARC_INDEX_DEMO__INTRO__INTRO,
        tilemapNarcMemberIdx[manager->bgLayer3TilemapIndex],
        manager->bgConfig,
        BG_LAYER_MAIN_3,
        0,
        0,
        FALSE,
        manager->heapID);
}

static void RowanIntro_LoadCharacterTilemap(RowanIntro *manager, enum BgLayer bgLayer, int palette)
{
#ifdef SDK_PORT
    if (manager->wideMode) {
        NNSG2dScreenData *scrn = NULL;
        void *buf = Graphics_GetScrnData(
            NARC_INDEX_DEMO__INTRO__INTRO,
            23,
            FALSE,
            &scrn,
            manager->heapID);
        if (buf != NULL) {
            Bg_ClearTilemap(manager->bgConfig, bgLayer);
            Bg_CopyRectToTilemapRect(
                manager->bgConfig,
                bgLayer,
                WIDE_ROWAN_TILEMAP_COL_OFFSET,
                0,
                32,
                24,
                scrn->rawData,
                0,
                0,
                32,
                24);
            RowanIntro_ChangePaletteAndCopyTilemap(manager, bgLayer, palette);
            Heap_Free(buf);
        }
        return;
    }
#endif
    Graphics_LoadTilemapToBgLayer(
        NARC_INDEX_DEMO__INTRO__INTRO,
        23,
        manager->bgConfig,
        bgLayer,
        0,
        0,
        FALSE,
        manager->heapID);
    RowanIntro_ChangePaletteAndCopyTilemap(manager, bgLayer, palette);
}

static void RowanIntro_LoadTilemap(RowanIntro *manager)
{
    int tilemapNarcMemberIdx[][2] = {
        { 0, 0 },
        { 19, 20 },
        { 9, 13 },
        { 10, 13 },
        { 11, 13 },
        { 12, 13 },
        { 14, 18 },
        { 15, 18 },
        { 16, 18 },
        { 17, 18 },
        { 21, 22 }
    };

    if ((manager->bgLayer1TilemapIndex != 0) && (manager->bgLayer1TilemapIndex < 12)) {
        Graphics_LoadTilesToBgLayer(
            NARC_INDEX_DEMO__INTRO__INTRO,
            tilemapNarcMemberIdx[manager->bgLayer1TilemapIndex][0],
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            0,
            0,
            FALSE,
            manager->heapID);
        Graphics_LoadPalette(
            NARC_INDEX_DEMO__INTRO__INTRO,
            tilemapNarcMemberIdx[manager->bgLayer1TilemapIndex][1],
            PAL_LOAD_MAIN_BG,
            7 * (2 * 16),
            2 * 16,
            manager->heapID);
        RowanIntro_LoadCharacterTilemap(manager, BG_LAYER_MAIN_1, 7);
    }

    if ((manager->bgLayer2TilemapIndex != 0) && (manager->bgLayer2TilemapIndex < 12)) {
        Graphics_LoadTilesToBgLayer(
            NARC_INDEX_DEMO__INTRO__INTRO,
            tilemapNarcMemberIdx[manager->bgLayer2TilemapIndex][0],
            manager->bgConfig,
            BG_LAYER_MAIN_2,
            0,
            0,
            FALSE,
            manager->heapID);
        Graphics_LoadPalette(
            NARC_INDEX_DEMO__INTRO__INTRO,
            tilemapNarcMemberIdx[manager->bgLayer2TilemapIndex][1],
            PAL_LOAD_MAIN_BG,
            8 * (2 * 16),
            2 * 16,
            manager->heapID);
        RowanIntro_LoadCharacterTilemap(manager, BG_LAYER_MAIN_2, 8);
    }
}

static void RowanIntro_LoadSubLayer3Tilemap(RowanIntro *manager)
{
    int tilemapNarcMemberIdx[] = { 28, 29, 29, 30, 31 };

    if (manager->bgSubLayer3TilemapIndex >= 5) {
        return;
    }

    Graphics_LoadTilemapToBgLayer(
        NARC_INDEX_DEMO__INTRO__INTRO,
        tilemapNarcMemberIdx[manager->bgSubLayer3TilemapIndex],
        manager->bgConfig,
        BG_LAYER_SUB_3,
        0,
        0,
        FALSE,
        manager->heapID);

    if (manager->bgSubLayer3TilemapIndex == 1) {
        RowanIntro_ChangePaletteAndCopyTilemap(manager, 7, 3);
    } else if (manager->bgSubLayer3TilemapIndex == 2) {
        RowanIntro_ChangePaletteAndCopyTilemap(manager, 7, 2);
    }
}

static BOOL RowanIntro_MoveBgLayer(RowanIntro *manager, enum BgLayer bgLayer, enum MoveBgLayerCases mBLCase)
{
    BOOL isFinished = FALSE;
    int centerX = RowanIntro_CenterScrollX(manager);

    if (mBLCase == MBL_CASE_CENTRE_AVATAR) {
        {
            int currentXOffset = Bg_GetXOffset(manager->bgConfig, bgLayer);

            if (currentXOffset != centerX) {
                if (currentXOffset > centerX) {
                    Bg_SetOffset(
                        manager->bgConfig,
                        bgLayer,
                        BG_OFFSET_UPDATE_SUB_X,
                        4);
                } else {
                    Bg_SetOffset(
                        manager->bgConfig,
                        bgLayer,
                        BG_OFFSET_UPDATE_ADD_X,
                        4);
                }
            } else {
                isFinished = TRUE;
            }
        }
    } else if (mBLCase == MBL_CASE_MOVE_RIGHT) {
        if (Bg_GetXOffset(manager->bgConfig, bgLayer) != centerX - 8 * 6) {
            Bg_SetOffset(manager->bgConfig, bgLayer, BG_OFFSET_UPDATE_SUB_X, 4);
        } else {
            isFinished = TRUE;
        }
    } else if (mBLCase == MBL_CASE_MOVE_LEFT) {
        if (Bg_GetXOffset(manager->bgConfig, bgLayer) != centerX) {
            Bg_SetOffset(manager->bgConfig, bgLayer, BG_OFFSET_UPDATE_ADD_X, 4);
        } else {
            isFinished = TRUE;
        }
    }

    return isFinished;
}

static void RowanIntro_ResetAvatarRunAnimation(RowanIntro *manager)
{
    manager->maleRunAnimSpriteIndex = 0;
    manager->maleRunAnimUpdateCounter = 0;
    manager->femaleRunAnimSpriteIndex = 0;
    manager->femaleRunAnimUpdateCounter = 0;
}

static void RowanIntro_AnimateAvatarRun(RowanIntro *manager)
{
    if (manager->playerGender == GENDER_MALE) {
        if (manager->maleRunAnimUpdateCounter) {
            manager->maleRunAnimUpdateCounter--;
        } else {
            manager->maleRunAnimSpriteIndex++;
            manager->maleRunAnimSpriteIndex &= 3;
            manager->maleRunAnimUpdateCounter = 4;
        }

        G2_SetBlendAlpha(GX_BLEND_PLANEMASK_BG2, GX_BLEND_PLANEMASK_BG3, 6, 10);

        {
            int maleSpriteNARCIndices[] = { 9, 10, 11, 12 };
            Graphics_LoadTilesToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO,
                maleSpriteNARCIndices[manager->maleRunAnimSpriteIndex],
                manager->bgConfig,
                BG_LAYER_MAIN_1,
                0,
                0,
                FALSE,
                manager->heapID);
        }
    } else {
        if (manager->femaleRunAnimUpdateCounter) {
            manager->femaleRunAnimUpdateCounter--;
        } else {
            manager->femaleRunAnimSpriteIndex++;
            manager->femaleRunAnimSpriteIndex &= 3;
            manager->femaleRunAnimUpdateCounter = 4;
        }

        G2_SetBlendAlpha(GX_BLEND_PLANEMASK_BG1, GX_BLEND_PLANEMASK_BG3, 6, 10);

        {
            int femaleSpriteNARCIndices[] = { 14, 15, 16, 17 };
            Graphics_LoadTilesToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO,
                femaleSpriteNARCIndices[manager->femaleRunAnimSpriteIndex],
                manager->bgConfig,
                BG_LAYER_MAIN_2,
                0,
                0,
                FALSE,
                manager->heapID);
        }
    }
}

static void RowanIntro_ResetBlending(RowanIntro *manager)
{
    G2_BlendNone();
}

static void RowanIntro_ResetAnimationCounters(RowanIntro *manager)
{
    manager->animProgressCounter = 0;
    manager->animDelayUpdateCounter = 0;
}

static BOOL RowanIntro_AnimateAvatarShrink(RowanIntro *manager)
{
    BOOL isFinished = FALSE;
    int spriteID;

    if (manager->animDelayUpdateCounter) {
        manager->animDelayUpdateCounter--;
    } else {
        manager->animProgressCounter++;
        manager->animDelayUpdateCounter = 8;
    }

    if (manager->playerGender == GENDER_MALE) {
        {
            int maleSpriteIDs[] = { 9, 42, 43, 44, 45, 0xff };
            spriteID = maleSpriteIDs[manager->animProgressCounter];
        }
    } else {
        {
            int femaleSpriteIDs[] = { 14, 46, 47, 48, 49, 0xff };
            spriteID = femaleSpriteIDs[manager->animProgressCounter];
        }
    }

    if (spriteID == 0xff) {
        isFinished = TRUE;
    } else {
        Graphics_LoadTilesToBgLayer(
            NARC_INDEX_DEMO__INTRO__INTRO,
            spriteID,
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            0,
            0,
            FALSE,
            manager->heapID);
    }

    return isFinished;
}

static BOOL RowanIntro_Run(RowanIntro *manager)
{
    BOOL isFinished = FALSE;

    switch (manager->state) {
    case RI_STATE_FIRST_FADE_BLACK_START:
        Sound_SetSceneAndPlayBGM(SOUND_SCENE_2, SEQ_OPENING_sseq, 1);
        Sound_StopBGM(SEQ_OPENING_sseq, 0);
        Bg_ToggleLayer(BG_LAYER_MAIN_0, TRUE);
        Bg_ToggleLayer(BG_LAYER_SUB_3, TRUE);
        StartScreenFade(
            FADE_BOTH_SCREENS,
            FADE_TYPE_BRIGHTNESS_IN,
            FADE_TYPE_BRIGHTNESS_IN,
            COLOR_BLACK,
            6,
            1,
            manager->heapID);
        manager->state = RI_STATE_FIRST_FADE_BLACK_END;
        break;
    case RI_STATE_FIRST_FADE_BLACK_END:
        if (IsScreenFadeDone() == TRUE) {
            if (RowanIntro_Delay(manager, 40) == TRUE) {
                manager->state = RI_STATE_FADE_IN_ROWAN_START;
            }
        }
        break;
    case RI_STATE_FADE_IN_ROWAN_START:
        Sound_PlayBGM(SEQ_OPENING_sseq);
        manager->bgLayer1TilemapIndex = 1;
        manager->bgLayer2TilemapIndex = 0;
        RowanIntro_LoadTilemap(manager);
        Bg_SetOffset(
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            BG_OFFSET_UPDATE_SET_X,
            RowanIntro_CenterScrollX(manager));
        Bg_ToggleLayer(BG_LAYER_MAIN_3, TRUE);
        Bg_ToggleLayer(BG_LAYER_MAIN_1, TRUE);
        StartScreenFade(
            FADE_MAIN_ONLY,
            FADE_TYPE_BRIGHTNESS_IN,
            FADE_TYPE_BRIGHTNESS_IN,
            COLOR_BLACK,
            16,
            4,
            manager->heapID);
        manager->state = RI_STATE_FADE_IN_ROWAN_END;
        break;
    case RI_STATE_FADE_IN_ROWAN_END:
        if (IsScreenFadeDone() == TRUE) {
            manager->state = RI_STATE_DIALOGUE_WELCOME;
        }
        break;
    case RI_STATE_DIALOGUE_WELCOME:
        // Dazzling Platinum: a short welcome, then straight to the boy/girl question.
        // The stock info menu, Poke Ball / Buneary scene and lecture are removed.
        if (RowanIntro_DisplayMessage(manager, RowanIntro_Text_HelloThere, TRUE) == TRUE) {
            manager->state = RI_STATE_GENDR_FADE_OUT_ROWAN;
        }
        break;
    case RI_STATE_GENDR_FADE_OUT_ROWAN:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_OUT) == TRUE) {
            manager->state = RI_STATE_GENDR_FADE_IN_AVATAR_PREP;
        }
        break;
    case RI_STATE_GENDR_FADE_IN_AVATAR_PREP: {
        int centerX = RowanIntro_CenterScrollX(manager);
        int spreadX = RowanIntro_AvatarSpreadX(manager);
        RowanIntro_ResetAvatarRunAnimation(manager);
        manager->bgLayer1TilemapIndex = 2;
        manager->bgLayer2TilemapIndex = 6;
        RowanIntro_LoadTilemap(manager);
        Bg_SetOffset(
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            BG_OFFSET_UPDATE_SET_X,
            centerX - spreadX);
        Bg_SetOffset(
            manager->bgConfig,
            BG_LAYER_MAIN_2,
            BG_OFFSET_UPDATE_SET_X,
            centerX + spreadX);
        manager->state = RI_STATE_GENDR_FADE_IN_AVATAR_MALE;
    } break;
    case RI_STATE_GENDR_FADE_IN_AVATAR_MALE:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_IN) == TRUE) {
            manager->state = RI_STATE_GENDR_FADE_IN_AVATAR_FEMALE;
        }
        break;
    case RI_STATE_GENDR_FADE_IN_AVATAR_FEMALE:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_2, FADE_IN) == TRUE) {
            manager->state = RI_STATE_GENDR_DIALOGUE;
        }
        break;
    case RI_STATE_GENDR_DIALOGUE:
        if (RowanIntro_DisplayMessage(manager, RowanIntro_Text_GenderDialogue, TRUE) == TRUE) {
            manager->playerGender = GENDER_MALE;
#ifdef SDK_PORT
            if (manager->wideMode) {
                RowanIntro_DrainMainTouch();
            }
#endif
            manager->state = RI_STATE_GENDR_CHOICE;
        }
        break;
    case RI_STATE_GENDR_CHOICE: {
        BOOL confirmGender = ((gSystem.pressedKeys & PAD_BUTTON_A) == PAD_BUTTON_A);
#ifdef SDK_PORT
        if (!confirmGender && manager->wideMode) {
            int tx, ty;
            if (SIM_Wide_PollMainTouch(&tx, &ty)) {
                // Girl (BG2) sits at x=76..140, Boy (BG1) sits at x=204..268 (y=16..144).
                // First click on the unselected avatar selects it; clicking the selected avatar confirms.
                if (ty >= 12 && ty < 152) {
                    if (tx >= 56 && tx < 164) {
                        if (manager->playerGender == GENDER_FEMALE) {
                            confirmGender = TRUE;
                        } else {
                            manager->playerGender = GENDER_FEMALE;
                            Sound_PlayEffect(SE_CONFIRM_sseq_3);
                        }
                    } else if (tx >= 178 && tx < 286) {
                        if (manager->playerGender == GENDER_MALE) {
                            confirmGender = TRUE;
                        } else {
                            manager->playerGender = GENDER_MALE;
                            Sound_PlayEffect(SE_CONFIRM_sseq_3);
                        }
                    }
                }
            }
        }
#endif
        if (confirmGender) {
            manager->fadeBgLayerCurAlpha = 6;
            manager->fadeBgLayerCurAlphaInv = 10;
            manager->fadeBgLayerState = FBL_STATE_FADE_OUT;

            if (manager->playerGender == GENDER_MALE) {
                manager->state = RI_STATE_GENDR_FADE_OUT_AVATAR_FEMALE;
            } else {
                manager->state = RI_STATE_GENDR_FADE_OUT_AVATAR_MALE;
            }
            break;
        }

        if ((gSystem.pressedKeys & PAD_KEY_LEFT) == PAD_KEY_LEFT || (gSystem.pressedKeys & PAD_KEY_RIGHT) == PAD_KEY_RIGHT) {
            if (manager->playerGender == GENDER_MALE) {
                manager->playerGender = GENDER_FEMALE;
            } else {
                manager->playerGender = GENDER_MALE;
            }

            Sound_PlayEffect(SE_CONFIRM_sseq_3);
        }

        RowanIntro_AnimateAvatarRun(manager);
    } break;
    case RI_STATE_GENDR_FADE_OUT_AVATAR_FEMALE:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_2, FADE_OUT) == TRUE) {
            manager->state = RI_STATE_GENDR_CENTRE_AVATAR_MALE;
        }
        break;
    case RI_STATE_GENDR_CENTRE_AVATAR_MALE:
        if (RowanIntro_MoveBgLayer(manager, BG_LAYER_MAIN_1, MBL_CASE_CENTRE_AVATAR) == TRUE) {
            RowanIntro_ResetBlending(manager);
            manager->state = RI_STATE_GENDR_CONFIRM_DIALOGUE;
        }
        break;
    case RI_STATE_GENDR_FADE_OUT_AVATAR_MALE:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_OUT) == TRUE) {
            manager->state = RI_STATE_GENDR_CENTRE_AVATAR_FEMALE;
        }
        break;
    case RI_STATE_GENDR_CENTRE_AVATAR_FEMALE:
        if (RowanIntro_MoveBgLayer(manager, BG_LAYER_MAIN_2, MBL_CASE_CENTRE_AVATAR) == TRUE) {
            RowanIntro_ResetBlending(manager);
            manager->state = RI_STATE_GENDR_CONFIRM_DIALOGUE;
        }
        break;
    case RI_STATE_GENDR_CONFIRM_DIALOGUE: {
        u32 genderConfirmTextID;

        if (manager->playerGender == GENDER_MALE) {
            genderConfirmTextID = RowanIntro_Text_ConfirmBoy;
        } else {
            genderConfirmTextID = RowanIntro_Text_ConfirmGirl;
        }

        if (RowanIntro_DisplayMessage(manager, genderConfirmTextID, TRUE) == TRUE) {
            manager->state = RI_STATE_GENDR_CONFIRM_CHOICE_BOX;
        }
    } break;
    case RI_STATE_GENDR_CONFIRM_CHOICE_BOX:
        if (RowanIntro_ChoiceBox(manager, CC_YESNO, FALSE) == TRUE) {
            switch (manager->playerChoice) {
            case 1:
                manager->state = RI_STATE_NAME_DIALOGUE;
                break;
            case 2:
            case MENU_CANCEL: {
                Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_0);
            }
                manager->state = RI_STATE_GENDR_REPEAT;
                break;
            }
        }
        break;
    case RI_STATE_GENDR_REPEAT: {
        int genderRepeatBgLayer;

        if (manager->playerGender == GENDER_MALE) {
            genderRepeatBgLayer = BG_LAYER_MAIN_1;
        } else {
            genderRepeatBgLayer = BG_LAYER_MAIN_2;
        }

        if (RowanIntro_FadeBgLayer(manager, genderRepeatBgLayer, FADE_OUT) == TRUE) {
            manager->state = RI_STATE_GENDR_FADE_IN_AVATAR_PREP;
        }
    } break;
    case RI_STATE_NAME_DIALOGUE:
        if (RowanIntro_DisplayMessage(manager, RowanIntro_Text_NameDialogue, TRUE) == TRUE) {
            manager->state = RI_STATE_NAME_APP_KEYBOARD;
        }
        break;
    case RI_STATE_NAME_APP_KEYBOARD:
        manager->playerNamingScreenArgs->playerGenderOrMonSpecies = manager->playerGender;
        manager->appMan = ApplicationManager_New(
            &gNamingScreenAppTemplate,
            manager->playerNamingScreenArgs,
            manager->heapID);
        manager->state = RI_STATE_NAME_KEYBOARD;
        break;
    case RI_STATE_NAME_KEYBOARD:
        Bg_ToggleLayer(BG_LAYER_MAIN_0, TRUE);
        Bg_ToggleLayer(BG_LAYER_MAIN_3, TRUE);
        Bg_ToggleLayer(BG_LAYER_SUB_3, TRUE);

        if (manager->playerGender == GENDER_MALE) {
            Bg_ToggleLayer(BG_LAYER_MAIN_1, TRUE);
            Bg_SetOffset(
                manager->bgConfig,
                BG_LAYER_MAIN_1,
                BG_OFFSET_UPDATE_SET_X,
                RowanIntro_CenterScrollX(manager));
        } else {
            Bg_ToggleLayer(BG_LAYER_MAIN_2, TRUE);
            Bg_SetOffset(
                manager->bgConfig,
                BG_LAYER_MAIN_2,
                BG_OFFSET_UPDATE_SET_X,
                RowanIntro_CenterScrollX(manager));
        }

        StartScreenFade(
            FADE_BOTH_SCREENS,
            FADE_TYPE_BRIGHTNESS_IN,
            FADE_TYPE_BRIGHTNESS_IN,
            COLOR_BLACK,
            6,
            1,
            manager->heapID);
        manager->state = RI_STATE_NAME_KEYBOARD_FADE_INTO_AVATAR;
        break;
    case RI_STATE_NAME_KEYBOARD_FADE_INTO_AVATAR:
        if (IsScreenFadeDone() == TRUE) {
            manager->state = RI_STATE_NAME_CONFIRM_DIALOGUE;
        }
        break;
    case RI_STATE_NAME_CONFIRM_DIALOGUE: {
        u32 nameConfirmTextID;

        if (manager->playerGender == GENDER_MALE) {
            nameConfirmTextID = RowanIntro_Text_ConfirmNameMale;
        } else {
            nameConfirmTextID = RowanIntro_Text_ConfirmNameFemale;
        }

        if (RowanIntro_DisplayMessage(manager, nameConfirmTextID, TRUE) == TRUE) {
            manager->state = RI_STATE_NAME_CONFIRM_CHOICE_BOX;
        }
    } break;
    case RI_STATE_NAME_CONFIRM_CHOICE_BOX:
        if (RowanIntro_ChoiceBox(manager, CC_YESNO, FALSE) == TRUE) {
            {
                Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_0);
            }

            switch (manager->playerChoice) {
            case 1:
                manager->bufferedState = RI_STATE_LOAD_ROWAN_TILEMAP_0;
                manager->state = RI_STATE_NAME_FADE_OUT_AVATAR;
                break;
            case 2:
            case MENU_CANCEL:
                String_Clear(manager->playerNamingScreenArgs->textInputStr);
                manager->bufferedState = RI_STATE_GENDR_FADE_IN_AVATAR_PREP;
                manager->state = RI_STATE_NAME_FADE_OUT_AVATAR;
                break;
            }
        }
        break;
    case RI_STATE_NAME_FADE_OUT_AVATAR: {
        int fadeoutAvaterBgLayer;

        if (manager->playerGender == GENDER_MALE) {
            fadeoutAvaterBgLayer = BG_LAYER_MAIN_1;
        } else {
            fadeoutAvaterBgLayer = BG_LAYER_MAIN_2;
        }

        if (RowanIntro_FadeBgLayer(manager, fadeoutAvaterBgLayer, FADE_OUT) == TRUE) {
            {
                manager->state = manager->bufferedState;
            }
        }
    } break;
    case RI_STATE_LOAD_ROWAN_TILEMAP_0:
        manager->bgLayer1TilemapIndex = 1;
        manager->bgLayer2TilemapIndex = 0;
        RowanIntro_LoadTilemap(manager);
        Bg_SetOffset(
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            BG_OFFSET_UPDATE_SET_X,
            RowanIntro_CenterScrollX(manager));
        manager->state = RI_STATE_FADE_IN_ROWAN_AFTER_NAME;
        break;
    case RI_STATE_FADE_IN_ROWAN_AFTER_NAME:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_IN) == TRUE) {
            // Dazzling Platinum: rival naming is skipped, the rival is always Garius.
            String *tmpString = MessageLoader_GetNewString(manager->msgLoader, RowanIntro_Text_RivalDefaultName);

            String_Copy(manager->rivalNamingScreenArgs->textInputStr, tmpString);
            String_Free(tmpString);
            manager->state = RI_STATE_DELAY_BEFORE_END_0;
        }
        break;
    case RI_STATE_FADE_OUT_ROWAN_FOR_RIVAL:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_OUT) == TRUE) {
            manager->state = RI_STATE_LOAD_RIVAL_TILEMAP;
        }
        break;
    case RI_STATE_LOAD_RIVAL_TILEMAP:
        manager->bgLayer1TilemapIndex = 10;
        manager->bgLayer2TilemapIndex = 0;
        RowanIntro_LoadTilemap(manager);
        manager->state = RI_STATE_FADE_IN_RIVAL;
        break;
    case RI_STATE_FADE_IN_RIVAL:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_IN) == TRUE) {
            manager->state = RI_STATE_RIVAL_NAME_DIALOGUE;
        }
        break;
    case RI_STATE_RIVAL_NAME_DIALOGUE:
        if (RowanIntro_DisplayMessage(manager, RowanIntro_Text_RivalNameDialogue, TRUE) == TRUE) {
            manager->state = RI_STATE_MOVE_RIVAL_RIGHT_FOR_NAMES;
        }
        break;
    case RI_STATE_MOVE_RIVAL_RIGHT_FOR_NAMES:
        if (RowanIntro_MoveBgLayer(manager, BG_LAYER_MAIN_1, MBL_CASE_MOVE_RIGHT) == TRUE) {
            manager->state = RI_STATE_RIVAL_NAME_CHOICE_BOX;
        }
        break;
    case RI_STATE_RIVAL_NAME_CHOICE_BOX:
        if (RowanIntro_ChoiceBox(manager, CC_RIVAL_NAMES, TRUE) == TRUE) {
            switch (manager->playerChoice) {
            case 1:
                manager->state = RI_STATE_RIVAL_NAME_APP_KEYBOARD;
                break;
            case 2:
            case 3:
            case 4:
            case 5: {
                u32 rivalNameTextID;

                if ((gGameVersion == VERSION_DIAMOND) || (GAME_VERSION == VERSION_PLATINUM)) {
                    rivalNameTextID = sRivalNameChoiceInfos[manager->playerChoice - 1].textID;
                } else {
                    rivalNameTextID = sUnusedRivalNameChoiceInfos[manager->playerChoice - 1].textID;
                }

                {
                    String *tmpString = MessageLoader_GetNewString(manager->msgLoader, rivalNameTextID);

                    String_Copy(manager->rivalNamingScreenArgs->textInputStr, tmpString);
                    String_Free(tmpString);
                }
            }
                manager->state = RI_STATE_MOVE_RIVAL_LEFT_AFTER_NAME;
                break;
            }
        }
        break;
    case RI_STATE_MOVE_RIVAL_LEFT_AFTER_NAME:
        if (RowanIntro_MoveBgLayer(manager, BG_LAYER_MAIN_1, MBL_CASE_MOVE_LEFT) == TRUE) {
            manager->state = RI_STATE_RIVAL_NAME_CONFIRM_DIALOGUE;
        }
        break;
    case RI_STATE_RIVAL_NAME_APP_KEYBOARD:
        manager->appMan = ApplicationManager_New(
            &gNamingScreenAppTemplate,
            manager->rivalNamingScreenArgs,
            manager->heapID);
        manager->state = RI_STATE_RIVAL_NAME_KEYBOARD;
        break;
    case RI_STATE_RIVAL_NAME_KEYBOARD:
        Bg_ToggleLayer(BG_LAYER_MAIN_0, TRUE);
        Bg_ToggleLayer(BG_LAYER_MAIN_3, TRUE);
        Bg_ToggleLayer(BG_LAYER_SUB_3, TRUE);
        Bg_ToggleLayer(BG_LAYER_MAIN_1, TRUE);
        Bg_SetOffset(
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            BG_OFFSET_UPDATE_SET_X,
            RowanIntro_CenterScrollX(manager));
        StartScreenFade(
            FADE_BOTH_SCREENS,
            FADE_TYPE_BRIGHTNESS_IN,
            FADE_TYPE_BRIGHTNESS_IN,
            COLOR_BLACK,
            6,
            1,
            manager->heapID);
        manager->state = RI_STATE_RIVAL_NAME_KEYBOARD_FADE_INTO_AVATAR;
        break;
    case RI_STATE_RIVAL_NAME_KEYBOARD_FADE_INTO_AVATAR:
        if (IsScreenFadeDone() == TRUE) {
            manager->state = RI_STATE_RIVAL_NAME_CONFIRM_DIALOGUE;
        }
        break;
    case RI_STATE_RIVAL_NAME_CONFIRM_DIALOGUE:
        if (RowanIntro_DisplayMessage(manager, RowanIntro_Text_ConfirmRivalName, TRUE) == TRUE) {
            manager->state = RI_STATE_RIVAL_NAME_CONFIRM_CHOICE_BOX;
        }
        break;
    case RI_STATE_RIVAL_NAME_CONFIRM_CHOICE_BOX:
        if (RowanIntro_ChoiceBox(manager, CC_YESNO, FALSE) == TRUE) {
            switch (manager->playerChoice) {
            case 1: {
                Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_0);
            }
                manager->state = RI_STATE_FADE_OUT_RIVAL;
                break;
            case 2:
            case MENU_CANCEL:
                String_Clear(manager->rivalNamingScreenArgs->textInputStr);
                manager->state = RI_STATE_RIVAL_NAME_DIALOGUE;
                break;
            }
        }
        break;
    case RI_STATE_FADE_OUT_RIVAL:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_OUT) == TRUE) {
            manager->state = RI_STATE_LOAD_ROWAN_TILEMAP_1;
        }
        break;
    case RI_STATE_LOAD_ROWAN_TILEMAP_1:
        manager->bgLayer1TilemapIndex = 1;
        manager->bgLayer2TilemapIndex = 0;
        RowanIntro_LoadTilemap(manager);
        Bg_SetOffset(
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            BG_OFFSET_UPDATE_SET_X,
            RowanIntro_CenterScrollX(manager));
        manager->state = RI_STATE_FADE_IN_ROWAN_AFTER_RIVAL;
        break;
    case RI_STATE_FADE_IN_ROWAN_AFTER_RIVAL:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_IN) == TRUE) {
            manager->state = RI_STATE_DELAY_BEFORE_END_0;
        }
        break;
    case RI_STATE_DELAY_BEFORE_END_0:
        if (RowanIntro_Delay(manager, 30) == TRUE) {
            manager->state = RI_STATE_DIALOGUE_END;
        }
        break;
    case RI_STATE_DIALOGUE_END:
        if (RowanIntro_DisplayMessage(manager, RowanIntro_Text_EndDialogue, TRUE) == TRUE) {
            Sound_FadeOutBGM(0, 50);
            manager->state = RI_STATE_FADE_OUT_ROWAN_END;
        }
        break;
    case RI_STATE_FADE_OUT_ROWAN_END:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_OUT) == TRUE) {
            {
                Bg_ClearTilemap(manager->bgConfig, BG_LAYER_MAIN_0);
            }
            manager->state = RI_STATE_DELAY_BEFORE_END_1;
        }
        break;
    case RI_STATE_DELAY_BEFORE_END_1:
        if (RowanIntro_Delay(manager, 30) == TRUE) {
            manager->state = RI_STATE_LOAD_MINI_AVATAR;
        }
        break;
    case RI_STATE_LOAD_MINI_AVATAR:
        if (manager->playerGender == GENDER_MALE) {
            manager->bgLayer1TilemapIndex = 2;
            manager->bgLayer2TilemapIndex = 0;
            RowanIntro_LoadTilemap(manager);
        } else {
            manager->bgLayer1TilemapIndex = 6;
            manager->bgLayer2TilemapIndex = 0;
            RowanIntro_LoadTilemap(manager);
        }
        Bg_SetOffset(
            manager->bgConfig,
            BG_LAYER_MAIN_1,
            BG_OFFSET_UPDATE_SET_X,
            RowanIntro_CenterScrollX(manager));

        manager->state = RI_STATE_FADE_IN_AVATAR_END;
        break;
    case RI_STATE_FADE_IN_AVATAR_END:
        if (RowanIntro_FadeBgLayer(manager, BG_LAYER_MAIN_1, FADE_IN) == TRUE) {
            RowanIntro_ResetAnimationCounters(manager);
            manager->state = RI_STATE_DELAY_BEFORE_END_2;
        }
        break;
    case RI_STATE_DELAY_BEFORE_END_2:
        if (RowanIntro_Delay(manager, 30) == TRUE) {
            manager->state = RI_STATE_AVATAR_SHRINK_ANIMATION;
        }
        break;
    case RI_STATE_AVATAR_SHRINK_ANIMATION:
        if (RowanIntro_AnimateAvatarShrink(manager) == TRUE) {
            manager->state = RI_STATE_END;
        }
        break;
    case RI_STATE_END:
        // Dazzling Platinum: the stock TV screen (sTvApplicationTemplate) is skipped here.
        // The new game goes to the Distortion World flashback, and the TV interview
        // plays later in the bedroom.
        manager->state = RI_STATE_EXIT;
        break;
    case RI_STATE_EXIT:
        isFinished = TRUE;
        break;
    }

    return isFinished;
}
