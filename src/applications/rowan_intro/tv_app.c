#include <nitro.h>
#include <string.h>

#include "generated/genders.h"
#include "generated/text_banks.h"

#include "bg_window.h"
#include "font.h"
#include "graphics.h"
#include "gx_layers.h"
#include "hardware_palette.h"
#include "heap.h"
#include "message.h"
#include "overlay_manager.h"
#include "palette.h"
#include "screen_fade.h"
#include "sound.h"
#include "string_gf.h"
#include "system.h"
#include "text.h"

#include "res/text/bank/rowan_intro_tv_app.h"
#include "res/text/bank/twinleaf_town_player_house_2f.h"

#include "game_options.h"
#include "render_text.h"
#include "save_player.h"
#include "sound_playback.h"
#include "string_template.h"
#include "trainer_info.h"

#ifdef SDK_PORT
#include "port/sim_wide.h"
#endif

enum RowanIntroTvAppState {
    RIT_APP_STATE_INIT = 0,
    RIT_APP_STATE_WAIT_AND_START_BGM,
    RIT_APP_STATE_WAIT_AND_START_FADE_IN,
    RIT_APP_STATE_WAIT_SCREEN_FADE,
    RIT_APP_STATE_DISPLAY_TEXT_WAIT_INPUT,
    RIT_APP_STATE_BROADCAST_PRINT_STAGE,
    RIT_APP_STATE_BROADCAST_WAIT_PRINTER,
    RIT_APP_STATE_BROADCAST_STATIC_GLITCH,
    RIT_APP_STATE_BROADCAST_WAIT_FINAL_INPUT,
    RIT_APP_STATE_EXIT_AFTER_FADE,
};

enum RowanIntroTvState {
    RIT_STATE_INIT = 0,
    RIT_STATE_WAIT_BEFORE_INPUT,
    RIT_STATE_WAIT_INPUT,
    RIT_STATE_EXIT,
};

typedef struct {
    enum HeapID heapID;
    BgConfig *bgConfig;
    MessageLoader *msgLoader;
    StringTemplate *strTemplate;
    String *activeString;
    SaveData *saveData;
    enum RowanIntroTvState state;
    Window window;
    int crtOverlayPosition;
    int delayUpdateCounter;
    int broadcastStage;
    int exclamTimer;
    u8 textPrinterID;
} RowanIntroTv;

enum AssistantShot {
    TV_INTERVIEW,
    TV_REACTION,
    TV_STEADY,
};

static int RowanIntroTv_AssistantShot(const RowanIntroTv *tv, enum AssistantShot shot)
{
    static const u8 alice[] = { 8, 0, 10 };
    static const u8 darren[] = { 11, 12, 13 };

    if (tv->saveData && TrainerInfo_Gender(SaveData_GetTrainerInfo(tv->saveData)) == GENDER_FEMALE) {
        return darren[shot];
    }

    return alice[shot];
}

BOOL RowanIntroTv_Init(ApplicationManager *appMan, int *state);
BOOL RowanIntroTv_Main(ApplicationManager *appMan, int *state);
BOOL RowanIntroTv_Exit(ApplicationManager *appMan, int *state);
static void RowanIntroTv_VBlankCallback(void *uncastTv);
static void RowanIntroTv_InitGraphics(RowanIntroTv *tv);
static void RowanIntroTv_FreeGraphics(RowanIntroTv *tv);
static void RowanIntroTv_InitMessageStructs(RowanIntroTv *tv);
static void RowanIntroTv_FreeMessageStructs(RowanIntroTv *tv);
static BOOL RowanIntroTv_Run(RowanIntroTv *tv, int msgEntryID, int unused0, int unused1);
static void RowanIntroTv_ShiftCrtOverlay(RowanIntroTv *tv);

static const WindowTemplate sBroadcastWindowTemplate = {
    .bgLayer = BG_LAYER_MAIN_2,
    .tilemapLeft = 2,
    .tilemapTop = 3,
    .width = 28,
    .height = 12,
    .palette = 1,
    .baseTile = 1,
};

BOOL RowanIntroTv_Init(ApplicationManager *appMan, int *unusedState)
{
    RowanIntroTv *tv;
    // changing this to enum HeapID breaks the checksum.
    int heapID = HEAP_ID_ROWAN_INTRO_TV;

#ifdef SDK_PORT
    SIM_Wide_PushScene(SIM_WIDE_SCENE_MENU_SINGLE);
#endif

    Heap_Create(HEAP_ID_APPLICATION, heapID, 0x40000);

    tv = ApplicationManager_NewData(appMan, sizeof(RowanIntroTv), heapID);
    memset(tv, 0, sizeof(RowanIntroTv));

    tv->heapID = heapID;
    tv->saveData = (SaveData *)ApplicationManager_Args(appMan);
    tv->delayUpdateCounter = 0;

    return TRUE;
}

BOOL RowanIntroTv_Main(ApplicationManager *appMan, int *state)
{
    RowanIntroTv *tv = ApplicationManager_Data(appMan);
    BOOL isFinished = FALSE;

    switch (*state) {
    case RIT_APP_STATE_INIT:
        SetScreenColorBrightness(DS_SCREEN_MAIN, COLOR_BLACK);
        SetScreenColorBrightness(DS_SCREEN_SUB, COLOR_BLACK);

        SetVBlankCallback(NULL, NULL);
        SetHBlankCallback(NULL, NULL);

        GXLayers_DisableEngineALayers();
        GXLayers_DisableEngineBLayers();
        GX_SetVisiblePlane(0);
        GXS_SetVisiblePlane(0);
        SetAutorepeat(4, 8);

        RowanIntroTv_InitGraphics(tv);
        RowanIntroTv_InitMessageStructs(tv);

        SetVBlankCallback(RowanIntroTv_VBlankCallback, (void *)tv);
        GXLayers_TurnBothDispOn();

        {
            u16 *paletteAddress = (u16 *)GetHardwareMainBgPaletteAddress();

            // Palette 1 is the TV's white-on-dark text palette: map {COLOR 0}'s
            // fg slot (index 1) to white (index 15) so inline {COLOR 1}...{COLOR 0}
            // accents restore crisp white text instead of dark-grey dialogue ink.
            paletteAddress[16 + 1] = paletteAddress[16 + 15];
            BlendPalettes(paletteAddress, paletteAddress, 0xFFFC, 7, 0);
            GX_LoadBGPltt((const void *)paletteAddress, 0, 16 * 0x20);
        }

        tv->delayUpdateCounter = (tv->saveData != NULL) ? 10 : (2 * 30);
        *state = RIT_APP_STATE_WAIT_AND_START_BGM;
        break;
    case RIT_APP_STATE_WAIT_AND_START_BGM:
        if (tv->delayUpdateCounter) {
            tv->delayUpdateCounter--;
        } else {
            Sound_SetFieldBGM(SEQ_TV_HOUSOU_sseq);
            Sound_SetSceneAndPlayBGM(SOUND_SCENE_FIELD, SEQ_TV_HOUSOU_sseq, 1);

            tv->delayUpdateCounter = (tv->saveData != NULL) ? 10 : (3 * 30);
            *state = RIT_APP_STATE_WAIT_AND_START_FADE_IN;
        }
        break;
    case RIT_APP_STATE_WAIT_AND_START_FADE_IN:
        if (tv->delayUpdateCounter) {
            tv->delayUpdateCounter--;
        } else {
            tv->delayUpdateCounter = 0;
            StartScreenFade(
                FADE_BOTH_SCREENS,
                FADE_TYPE_BRIGHTNESS_IN,
                FADE_TYPE_BRIGHTNESS_IN,
                COLOR_BLACK,
                6,
                1,
                tv->heapID);
            *state = RIT_APP_STATE_WAIT_SCREEN_FADE;
        }
        break;
    case RIT_APP_STATE_WAIT_SCREEN_FADE:
        RowanIntroTv_ShiftCrtOverlay(tv);

        if (IsScreenFadeDone() == TRUE) {
            if (tv->saveData != NULL) {
                Window_AddFromTemplate(tv->bgConfig, &tv->window, &sBroadcastWindowTemplate);
                Window_FillRectWithColor(&tv->window, 0, 0, 0, 28 * 8, 12 * 8);
                Window_CopyToVRAM(&tv->window);
                Bg_ToggleLayer(BG_LAYER_MAIN_2, TRUE);
                RenderControlFlags_SetCanABSpeedUpPrint(TRUE);
                RenderControlFlags_SetAutoScrollFlags(AUTO_SCROLL_DISABLED);
                tv->broadcastStage = 0;
                *state = RIT_APP_STATE_BROADCAST_PRINT_STAGE;
            } else {
                *state = RIT_APP_STATE_DISPLAY_TEXT_WAIT_INPUT;
            }
        }
        break;
    case RIT_APP_STATE_DISPLAY_TEXT_WAIT_INPUT:
        RowanIntroTv_ShiftCrtOverlay(tv);

        if (RowanIntroTv_Run(tv, RowanIntroTv_TextId, 5 * 8, 6 * 8) == TRUE) {
            StartScreenFade(
                FADE_BOTH_SCREENS,
                FADE_TYPE_BRIGHTNESS_OUT,
                FADE_TYPE_BRIGHTNESS_OUT,
                COLOR_BLACK,
                6,
                1,
                tv->heapID);
            *state = RIT_APP_STATE_EXIT_AFTER_FADE;
        }
        break;
    case RIT_APP_STATE_BROADCAST_PRINT_STAGE: {
        int msgID;
        u32 renderDelay;
        String *rawString;

        RowanIntroTv_ShiftCrtOverlay(tv);

        if (tv->broadcastStage == 0) {
            msgID = TwinleafTownPlayerHouse2F_Text_InterviewerTeamEclipse;
        } else if (tv->broadcastStage == 1) {
            msgID = TwinleafTownPlayerHouse2F_Text_ProfRowanTeamEclipse;
        } else {
            msgID = TwinleafTownPlayerHouse2F_Text_BreakingNews;
        }

        Window_FillRectWithColor(&tv->window, 0, 0, 0, 28 * 8, 12 * 8);
        Window_CopyToVRAM(&tv->window);

        if (tv->activeString != NULL) {
            String_Free(tv->activeString);
            tv->activeString = NULL;
        }

        rawString = String_Init(0x400, tv->heapID);
        tv->activeString = String_Init(0x400, tv->heapID);
        MessageLoader_GetString(tv->msgLoader, msgID, rawString);
        StringTemplate_Format(tv->strTemplate, tv->activeString, rawString);
        String_Free(rawString);

        renderDelay = Options_TextFrameDelay(SaveData_GetOptions(tv->saveData));
        if (renderDelay == TEXT_SPEED_INSTANT) {
            renderDelay = 1;
        }

        tv->textPrinterID = Text_AddPrinterWithParamsAndColor(
            &tv->window,
            FONT_MESSAGE,
            tv->activeString,
            4,
            8,
            renderDelay,
            TEXT_COLOR(15, 2, 0),
            NULL);
        *state = RIT_APP_STATE_BROADCAST_WAIT_PRINTER;
        break;
    }
    case RIT_APP_STATE_BROADCAST_WAIT_PRINTER:
        RowanIntroTv_ShiftCrtOverlay(tv);
        if (tv->exclamTimer > 0) {
            tv->exclamTimer--;
            if (tv->exclamTimer == 0) {
                Graphics_LoadTilesToBgLayer(
                    NARC_INDEX_DEMO__INTRO__INTRO_TV,
                    RowanIntroTv_AssistantShot(tv, TV_STEADY),
                    tv->bgConfig,
                    BG_LAYER_MAIN_3,
                    0,
                    0,
                    FALSE,
                    tv->heapID);
            }
        }

        if (!Text_IsPrinterActive(tv->textPrinterID)) {
            if (tv->activeString != NULL) {
                String_Free(tv->activeString);
                tv->activeString = NULL;
            }

            if (tv->broadcastStage == 0) {
                tv->broadcastStage = 1;
                *state = RIT_APP_STATE_BROADCAST_PRINT_STAGE;
            } else if (tv->broadcastStage == 1) {
                Sound_StopBGM(SEQ_TV_HOUSOU_sseq, 0);
                Sound_PlayEffect(SEQ_SE_DP_TV_NOISE_sseq);
                Window_FillRectWithColor(&tv->window, 0, 0, 0, 28 * 8, 12 * 8);
                Window_CopyToVRAM(&tv->window);
                tv->delayUpdateCounter = 35;
                *state = RIT_APP_STATE_BROADCAST_STATIC_GLITCH;
            } else {
                *state = RIT_APP_STATE_BROADCAST_WAIT_FINAL_INPUT;
            }
        }
        break;
    case RIT_APP_STATE_BROADCAST_STATIC_GLITCH:
        tv->crtOverlayPosition += 32;
        Bg_SetOffset(
            tv->bgConfig,
            BG_LAYER_MAIN_1,
            BG_OFFSET_UPDATE_SET_Y,
            tv->crtOverlayPosition >> 4);
        GX_SetMasterBrightness((tv->delayUpdateCounter & 2) ? 5 : -5);

        if (tv->delayUpdateCounter > 0) {
            tv->delayUpdateCounter--;
        } else {
            // Rowan and the assistant look up for the breaking news shot.
            Graphics_LoadTilesToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO_TV,
                RowanIntroTv_AssistantShot(tv, TV_REACTION),
                tv->bgConfig,
                BG_LAYER_MAIN_3,
                0,
                0,
                FALSE,
                tv->heapID);
            tv->exclamTimer = 35;
            GX_SetMasterBrightness(0);
            tv->broadcastStage = 2;
            *state = RIT_APP_STATE_BROADCAST_PRINT_STAGE;
        }
        break;
    case RIT_APP_STATE_BROADCAST_WAIT_FINAL_INPUT:
        RowanIntroTv_ShiftCrtOverlay(tv);
        if (tv->exclamTimer > 0) {
            tv->exclamTimer--;
            if (tv->exclamTimer == 0) {
                Graphics_LoadTilesToBgLayer(
                    NARC_INDEX_DEMO__INTRO__INTRO_TV,
                    RowanIntroTv_AssistantShot(tv, TV_STEADY),
                    tv->bgConfig,
                    BG_LAYER_MAIN_3,
                    0,
                    0,
                    FALSE,
                    tv->heapID);
            }
        }

        if (JOY_NEW(PAD_BUTTON_A) == PAD_BUTTON_A || JOY_NEW(PAD_BUTTON_B) == PAD_BUTTON_B) {
            Window_Remove(&tv->window);
            Bg_ClearTilemap(tv->bgConfig, BG_LAYER_MAIN_2);
            StartScreenFade(
                FADE_BOTH_SCREENS,
                FADE_TYPE_BRIGHTNESS_OUT,
                FADE_TYPE_BRIGHTNESS_OUT,
                COLOR_BLACK,
                6,
                1,
                tv->heapID);
            *state = RIT_APP_STATE_EXIT_AFTER_FADE;
        }
        break;
    case RIT_APP_STATE_EXIT_AFTER_FADE:
        RowanIntroTv_ShiftCrtOverlay(tv);

        if (IsScreenFadeDone() == TRUE) {
            RowanIntroTv_FreeMessageStructs(tv);
            RowanIntroTv_FreeGraphics(tv);
            SetVBlankCallback(NULL, NULL);

            isFinished = TRUE;
        }
        break;
    }

    return isFinished;
}

BOOL RowanIntroTv_Exit(ApplicationManager *appMan, int *unusedState)
{
    RowanIntroTv *tv = ApplicationManager_Data(appMan);
    enum HeapID heapID = tv->heapID;

    ApplicationManager_FreeData(appMan);
    Heap_Destroy(heapID);

#ifdef SDK_PORT
    SIM_Wide_PopScene();
#endif

    return TRUE;
}

static void RowanIntroTv_VBlankCallback(void *uncastTv)
{
    RowanIntroTv *tv = uncastTv;
    Bg_RunScheduledUpdates(tv->bgConfig);
}

static void RowanIntroTv_InitGraphics(RowanIntroTv *tv)
{
    {
        GXBanks banks = {
            .unk_00 = GX_VRAM_BG_256_AB,
            .unk_04 = GX_VRAM_BGEXTPLTT_NONE,
            .unk_08 = GX_VRAM_SUB_BG_NONE,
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
        tv->bgConfig = BgConfig_New(tv->heapID);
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
        // changing to enum BgLayer breaks the checksum
        int bgLayer;
        int tilesNarcMemberIdx, tilemapNarcMemberIdx;
        {
            BgTemplate layerMain2Template = {
                .x = 0,
                .y = 0,
                .bufferSize = 0x800,
                .baseTile = 0,
                .screenSize = BG_SCREEN_SIZE_256x256,
                .colorMode = GX_BG_COLORMODE_16,
                .screenBase = GX_BG_SCRBASE_0x0000,
                .charBase = GX_BG_CHARBASE_0x18000,
                .bgExtPltt = GX_BG_EXTPLTT_01,
                .priority = 1,
                .areaOver = 0,
                .mosaic = FALSE,
            };

            bgLayer = BG_LAYER_MAIN_2;

            Bg_InitFromTemplate(tv->bgConfig, bgLayer, &layerMain2Template, BG_TYPE_STATIC);
            Bg_ClearTilesRange(bgLayer, 32, 0, tv->heapID);
            Bg_ClearTilemap(tv->bgConfig, bgLayer);
        }
        {
            BgTemplate layerMain0Template = {
                .x = 0,
                .y = 0,
                .bufferSize = 0x800,
                .baseTile = 0,
                .screenSize = BG_SCREEN_SIZE_256x256,
                .colorMode = GX_BG_COLORMODE_16,
                .screenBase = GX_BG_SCRBASE_0x0800,
                .charBase = GX_BG_CHARBASE_0x14000,
                .bgExtPltt = GX_BG_EXTPLTT_01,
                .priority = 1,
                .areaOver = 0,
                .mosaic = FALSE,
            };

            bgLayer = BG_LAYER_MAIN_0;
            tilesNarcMemberIdx = 1;
            tilemapNarcMemberIdx = 4;

            Bg_InitFromTemplate(tv->bgConfig, bgLayer, &layerMain0Template, BG_TYPE_STATIC);
            Graphics_LoadTilesToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO_TV,
                tilesNarcMemberIdx,
                tv->bgConfig,
                bgLayer,
                0,
                0,
                FALSE,
                tv->heapID);
            Graphics_LoadTilemapToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO_TV,
                tilemapNarcMemberIdx,
                tv->bgConfig,
                bgLayer,
                0,
                0,
                FALSE,
                tv->heapID);
        }
        {
            BgTemplate layerMain1Template = {
                .x = 0,
                .y = 0,
                .bufferSize = 0x800,
                .baseTile = 0,
                .screenSize = BG_SCREEN_SIZE_256x256,
                .colorMode = GX_BG_COLORMODE_16,
                .screenBase = GX_BG_SCRBASE_0x1000,
                .charBase = GX_BG_CHARBASE_0x10000,
                .bgExtPltt = GX_BG_EXTPLTT_01,
                .priority = 1,
                .areaOver = 0,
                .mosaic = FALSE,
            };

            bgLayer = BG_LAYER_MAIN_1;
            tilesNarcMemberIdx = 2;
            tilemapNarcMemberIdx = 5;

            Bg_InitFromTemplate(tv->bgConfig, bgLayer, &layerMain1Template, BG_TYPE_STATIC);
            Graphics_LoadTilesToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO_TV,
                tilesNarcMemberIdx,
                tv->bgConfig,
                bgLayer,
                0,
                0,
                FALSE,
                tv->heapID);
            Graphics_LoadTilemapToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO_TV,
                tilemapNarcMemberIdx,
                tv->bgConfig,
                bgLayer,
                0,
                0,
                FALSE,
                tv->heapID);
        }
        {
            BgTemplate layerMain3Template = {
                .x = 0,
                .y = 0,
                .bufferSize = 0x800,
                .baseTile = 0,
                .screenSize = BG_SCREEN_SIZE_256x256,
                .colorMode = GX_BG_COLORMODE_256,
                .screenBase = GX_BG_SCRBASE_0x1800,
                .charBase = GX_BG_CHARBASE_0x20000,
                .bgExtPltt = GX_BG_EXTPLTT_01,
                .priority = 1,
                .areaOver = 0,
                .mosaic = FALSE,
            };

            bgLayer = BG_LAYER_MAIN_3;
            tilesNarcMemberIdx = RowanIntroTv_AssistantShot(tv, TV_INTERVIEW);
            tilemapNarcMemberIdx = 7;

            Bg_InitFromTemplate(tv->bgConfig, bgLayer, &layerMain3Template, BG_TYPE_STATIC);
            Graphics_LoadTilesToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO_TV,
                tilesNarcMemberIdx,
                tv->bgConfig,
                bgLayer,
                0,
                0,
                FALSE,
                tv->heapID);
            Graphics_LoadTilemapToBgLayer(
                NARC_INDEX_DEMO__INTRO__INTRO_TV,
                tilemapNarcMemberIdx,
                tv->bgConfig,
                bgLayer,
                0,
                0,
                FALSE,
                tv->heapID);
        }
    }
    Graphics_LoadPalette(NARC_INDEX_DEMO__INTRO__INTRO_TV, 6, PAL_LOAD_MAIN_BG, 0, 0, tv->heapID);
    Graphics_LoadPaletteWithSrcOffset(
        NARC_INDEX_DEMO__INTRO__INTRO_TV,
        9,
        PAL_LOAD_MAIN_BG,
        0x20 * 2,
        0x20 * 2,
        0x20 * 14,
        tv->heapID);
    Font_LoadTextPalette(PAL_LOAD_MAIN_BG, PLTT_OFFSET(1), tv->heapID);
    Bg_MaskPalette(BG_LAYER_MAIN_0, 0);
    Bg_MaskPalette(BG_LAYER_SUB_0, 0);

    G2_SetBlendAlpha(GX_BLEND_PLANEMASK_BG1, GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3, 4, 12);
}

static void RowanIntroTv_FreeGraphics(RowanIntroTv *tv)
{
    Bg_ToggleLayer(BG_LAYER_MAIN_0, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_1, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_2, FALSE);
    Bg_ToggleLayer(BG_LAYER_MAIN_3, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_0, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_1, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_2, FALSE);
    Bg_ToggleLayer(BG_LAYER_SUB_3, FALSE);

    G2_BlendNone();

    Bg_FreeTilemapBuffer(tv->bgConfig, BG_LAYER_MAIN_3);
    Bg_FreeTilemapBuffer(tv->bgConfig, BG_LAYER_MAIN_1);
    Bg_FreeTilemapBuffer(tv->bgConfig, BG_LAYER_MAIN_0);
    Bg_FreeTilemapBuffer(tv->bgConfig, BG_LAYER_MAIN_2);
    Heap_Free(tv->bgConfig);
}

static void RowanIntroTv_InitMessageStructs(RowanIntroTv *tv)
{
    tv->msgLoader = MessageLoader_Init(
        MSG_LOADER_LOAD_ON_DEMAND,
        NARC_INDEX_MSGDATA__PL_MSG,
        tv->saveData != NULL ? TEXT_BANK_TWINLEAF_TOWN_PLAYER_HOUSE_2F : TEXT_BANK_ROWAN_INTRO_TV_APP,
        tv->heapID);

    if (tv->saveData != NULL) {
        tv->strTemplate = StringTemplate_Default(tv->heapID);
        StringTemplate_SetCounterpartName(tv->strTemplate, 0, tv->saveData);
    }

    Text_ResetAllPrinters();
    tv->state = 0;
}

static void RowanIntroTv_FreeMessageStructs(RowanIntroTv *tv)
{
    if (tv->activeString != NULL) {
        String_Free(tv->activeString);
        tv->activeString = NULL;
    }
    if (tv->strTemplate != NULL) {
        StringTemplate_Free(tv->strTemplate);
        tv->strTemplate = NULL;
    }
    MessageLoader_Free(tv->msgLoader);
}

static const WindowTemplate sMessageWindowTemplate = {
    .bgLayer = BG_LAYER_MAIN_2,
    .tilemapLeft = 0,
    .tilemapTop = 0,
    .width = 0x20,
    .height = 0x18,
    .palette = 1,
    .baseTile = 1,
};

static BOOL RowanIntroTv_Run(RowanIntroTv *tv, int msgEntryID, int unused0, int unused1)
{
    BOOL isFinished = FALSE;
    switch (tv->state) {
    case RIT_STATE_INIT:
        Bg_ToggleLayer(BG_LAYER_MAIN_2, 0);
        String *tmpString = String_Init(0x400, tv->heapID);
        MessageLoader_GetString(tv->msgLoader, msgEntryID, tmpString);
        Window_AddFromTemplate(tv->bgConfig, &tv->window, &sMessageWindowTemplate);
        Window_FillRectWithColor(&tv->window, 0, 0, 0, 0x100, 0xc0);
        u32 xOffset = (0x100 - Font_CalcMaxLineWidth(FONT_SYSTEM, tmpString, 0)) / 2;
        u32 yOffset = (0xc0 - String_NumLines(tmpString) * 16) / 2;
        Text_AddPrinterWithParamsAndColor(
            &tv->window,
            FONT_SYSTEM,
            tmpString,
            xOffset,
            yOffset,
            TEXT_SPEED_INSTANT,
            TEXT_COLOR(15, 2, 0),
            NULL);
        String_Free(tmpString);
        Window_CopyToVRAM(&tv->window);
        Bg_ToggleLayer(BG_LAYER_MAIN_2, TRUE);
        tv->delayUpdateCounter = 240;
        tv->state = RIT_STATE_WAIT_BEFORE_INPUT;
        break;
    case RIT_STATE_WAIT_BEFORE_INPUT:
        if (tv->delayUpdateCounter) {
            tv->delayUpdateCounter--;
        } else {
            tv->state = RIT_STATE_WAIT_INPUT;
        }
        break;
    case RIT_STATE_WAIT_INPUT:
        if (JOY_NEW(PAD_BUTTON_A) == PAD_BUTTON_A || JOY_NEW(PAD_BUTTON_B) == PAD_BUTTON_B) {
            tv->state = RIT_STATE_EXIT;
        }
        break;
    case RIT_STATE_EXIT:
        Window_Remove(&tv->window);
        Bg_ClearTilemap(tv->bgConfig, BG_LAYER_MAIN_2);
        tv->state = RIT_STATE_INIT;
        isFinished = TRUE;
        break;
    }
    return isFinished;
}

static void RowanIntroTv_ShiftCrtOverlay(RowanIntroTv *tv)
{
    tv->crtOverlayPosition += 4;
    Bg_SetOffset(
        tv->bgConfig,
        BG_LAYER_MAIN_1,
        BG_OFFSET_UPDATE_SET_Y,
        tv->crtOverlayPosition >> 4);
}
