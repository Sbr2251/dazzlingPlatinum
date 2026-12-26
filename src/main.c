#include "main.h"

#include <dwc.h>

#include "constants/graphics.h"
#include "constants/heap.h"
#include "constants/versions.h"

#include "assert.h"
#include "brightness_controller.h"
#include "chatot_cry.h"
#include "comm_manager.h"
#include "communication_system.h"
#include "font.h"
#include "game_overlay.h"
#include "game_start.h"
#include "heap.h"
#include "main.h"
#include "math_util.h"
#include "overlay_manager.h"
#include "play_time_manager.h"
#include "rtc.h"
#include "save_player.h"
#include "savedata.h"
#include "screen_fade.h"
#include "sound_system.h"
#include "sys_task_manager.h"
#include "system.h"
#include "timer.h"
#include "touch_pad.h"
#include "unk_0202419C.h"
#include "unk_02038FFC.h"
#include "unk_02039814.h"
#include "unk_02039A64.h"
#include "unk_0209A74C.h"

#ifdef SDK_PORT
#include <stdlib.h>
#include "port/headless_game.h"
#include "port/mark_game.h"
#include "port/sim_config_prj.h"
#include "port/sim_wide.h"

#include "constdata/const_020EA10C.h"
#include "constdata/const_020EA11C.h"
#include "char_transfer.h"
#include "pltt_transfer.h"
#ifdef SDK_BUILD_LINUX
#include "port/sim_icon.h"
#endif
#endif

#define RESET_COMBO (PAD_BUTTON_START | PAD_BUTTON_SELECT | PAD_BUTTON_L | PAD_BUTTON_R)

FS_EXTERN_OVERLAY(game_start);
FS_EXTERN_OVERLAY(game_opening);

typedef struct Application {
    FSOverlayID currOverlayID;
    ApplicationManager *currApplication;
    FSOverlayID nextOverlayID;
    const ApplicationManagerTemplate *nextApplication;
    ApplicationArgs args;
} Application;

static void InitApplication(void);
static void RunApplication(void);
static void WaitFrame(void);
static void TrySystemReset(enum OSResetParameter resetParam);
static void SoftReset(enum OSResetParameter resetParam);
static void HeapCanaryFailed(int resetParam, int param1);
static void CheckHeapCanary(void);

static Application sApplication;
// This variable doesn't really makes sense. If it's set to off, the game will
// repeatedly try to restore the backlight to its saved state.
static PMBackLightSwitch sSavedBacklightState;
BOOL gIgnoreCartridgeForWake;
extern const ApplicationManagerTemplate gOpeningCutsceneAppTemplate;

void NitroMain(void)
{
#ifdef SDK_PORT
    SIM_Config_prj_init();
    #ifdef SDK_BUILD_LINUX
    SetPokeplatinumAppIcon();
    #endif
#endif
    InitSystem();
    InitVRAM();
    InitKeypadAndTouchpad();

    SetGBACartridgeVersion(VERSION_NONE);
    PM_GetBackLight(&sSavedBacklightState, NULL);
    sub_0202419C();
    InitRTC();
    InitApplication();

    Fonts_Init();
    Font_InitManager(FONT_SYSTEM, HEAP_ID_APPLICATION);
    Font_InitManager(FONT_MESSAGE, HEAP_ID_APPLICATION);
    Font_InitManager(FONT_UNOWN, HEAP_ID_APPLICATION);

    sApplication.args.unk_00 = -1;
    sApplication.args.saveData = SaveData_Init();

    SoundSystem_Init(SaveData_GetChatotCry(sApplication.args.saveData), SaveData_GetOptions(sApplication.args.saveData));
    Timer_Start();

    if (sub_02038FFC(HEAP_ID_APPLICATION) == DWC_INIT_RESULT_DESTROY_OTHER_SETTING) {
        sub_02039A64(HEAP_ID_APPLICATION, 0);
    }

    if (SaveData_BackupExists(sApplication.args.saveData) == FALSE) {
        sub_0209A74C(HEAP_ID_SYSTEM);
    } else {
        switch (OS_GetResetParameter()) {
        case RESET_CLEAN:
            sApplication.args.error = FALSE;
#ifdef SDK_PORT
            // dbg-fastboot hook: use the normal game-start save loader so every
            // continue-time initialization stays identical to selecting Continue.
            // This is deliberately environment opt-in and has no DS/default effect.
            const char *directBoot = getenv("SIM_BOOT_DIRECT_SAVE");
            if (directBoot != NULL && directBoot[0] == '1' && directBoot[1] == '\0'
                && SaveData_DataExists(sApplication.args.saveData)) {
                EnqueueApplication(FS_OVERLAY_ID(game_start), &gGameStartLoadSaveAppTemplate);
            } else
#endif
            {
                EnqueueApplication(FS_OVERLAY_ID(game_opening), &gOpeningCutsceneAppTemplate);
            }
            break;

        case RESET_ERROR:
            SetScreenColorBrightness(DS_SCREEN_MAIN, COLOR_BLACK);
            SetScreenColorBrightness(DS_SCREEN_SUB, COLOR_BLACK);
            sApplication.args.error = TRUE;
            EnqueueApplication(FS_OVERLAY_ID(game_start), &gGameStartLoadSaveAppTemplate);
            break;

        default:
            GF_ASSERT(FALSE);
        }
    }

    gSystem.showTitleScreenIntro = TRUE;
    gSystem.frameCounter = 0;

    InitRNG();
    BrightnessController_ResetAllControllers();
    PlayTime_FlagNotStarted();

    gIgnoreCartridgeForWake = FALSE;

#ifdef SDK_PORT
    SIM_Config_prj_type * myConfig = SIM_Config_prj_GetConfig();
#endif

    // fps60: SoundSystem_Tick runs once per main-loop iteration. At 60 Hz
    // logic there are twice as many iterations per real second as at
    // 30 Hz, so it runs every other iteration (see below).
    BOOL halfRateTick = FALSE;

    while (TRUE) {
#ifndef PM_RELEASE_BUILD // perf-build hook: retain canary checks in dev/asan only
        CheckHeapCanary();
#endif
        Heap_UpdatePeaks(); // O(1): peaks are maintained at allocation sites
        HandleConsoleFold();
        ReadKeypadAndTouchpad();

        if ((gSystem.heldKeysRaw & RESET_COMBO) == RESET_COMBO && !gSystem.inhibitReset) {
            SoftReset(RESET_CLEAN);
        }

        if (CommSys_Update()) {
#ifndef PM_RELEASE_BUILD // perf-build hook: retain canary checks in dev/asan only
            CheckHeapCanary();
#endif
            RunApplication();
            SysTaskManager_ExecuteTasks(gSystem.mainTaskMgr);
#ifdef SDK_PORT
            // Text printing: print tasks run twice per iteration (here and
            // below). At 30 Hz logic that is 60 executions/s. At 60 Hz logic
            // one execution per iteration gives the same 60/s, so skip this
            // one in DoubleStep mode; the unconditional one below still runs.
            if (!SIM_Config_prj_DoubleStep()) {
                SysTaskManager_ExecuteTasks(gSystem.printTaskMgr);
            }
#else
            SysTaskManager_ExecuteTasks(gSystem.printTaskMgr);
#endif

            if (!gSystem.frameCounter
#ifdef SDK_PORT
             && myConfig && !(myConfig->enable60fps)
#endif
            ) {
                OS_WaitIrq(TRUE, OS_IE_V_BLANK);
                gSystem.vblankCounter++;
            }
        }

        UpdateRTC();
        PlayTime_IncrementTimer();
        sub_020241CC();
        SysTaskManager_ExecuteTasks(gSystem.printTaskMgr);

        OS_WaitIrq(TRUE, OS_IE_V_BLANK);

        gSystem.vblankCounter++;
        gSystem.frameCounter = 0;

        // fps60: ExecScreenFade and BrightnessController_Update stay at
        // logic rate, deliberately NOT half-rate gated. Cutscenes
        // synchronize to them with exact logic-frame counts and asserts
        // (e.g. game_opening: fade(4,1) must be done 5 frames after it
        // starts; a brightness transition must complete by an exact frame),
        // so stretching them to twice as many logic frames breaks those
        // waiters. Their steps therefore complete in the same number of
        // logic frames as at 30 Hz (faster in real time at 60 Hz, in step
        // with the frame-counter-driven cutscenes that use them). Warp /
        // map-change fades wait on IsScreenFadeDone() (polled), so they
        // still complete correctly, just sooner.
        BrightnessController_Update();
        ExecScreenFade();
        if (gSystem.vblankCallback != NULL) {
            gSystem.vblankCallback(gSystem.vblankCallbackData);
        }
#ifdef SDK_PORT
        // SoundSystem_Tick IS half-rate gated: its fade/cry-delay counters
        // are only ever polled (Sound_IsFadeActive), never waited on with
        // a fixed frame count, so gating restores real-time sound fades
        // without breaking any waiter. The sound sequencer itself advances
        // per rendered frame / audio callback and is not gated here.
        // Order kept as in base: vblank callback first, then the tick.
        halfRateTick = !halfRateTick;
        if (!SIM_Config_prj_DoubleStep() || halfRateTick) {
            SoundSystem_Tick();
        }
#else
        SoundSystem_Tick();
#endif
        SysTaskManager_ExecuteTasks(gSystem.postVBlankTaskMgr);
    }
}

static void InitApplication()
{
    sApplication.currOverlayID = FS_OVERLAY_ID_NONE;
    sApplication.currApplication = NULL;
    sApplication.nextOverlayID = FS_OVERLAY_ID_NONE;
    sApplication.nextApplication = NULL;
}

static void RunApplication(void)
{
    if (sApplication.currApplication == NULL) {
        if (sApplication.nextApplication == NULL) {
            return;
        }

        if (sApplication.nextOverlayID != FS_OVERLAY_ID_NONE) {
            Overlay_LoadByID(sApplication.nextOverlayID, OVERLAY_LOAD_NORMAL);
        }

        sApplication.currOverlayID = sApplication.nextOverlayID;
#ifdef SDK_PORT
        Headless_SetOverlay((int)sApplication.currOverlayID);   // headless protocol state
        MarkGame_SetTopApplication(sApplication.nextApplication);
#endif
#ifdef SDK_PORT
        // Wide layout (wide-OUT/API.md): top-level applications are the
        // field system (FIELD) or a full-screen both-screens app such as
        // title / main menu / game start (MENU). Field child processes
        // (battle, bag, ...) set their own scene in field_system.c.
        SIM_Wide_SetScene((sApplication.nextApplication == &gFieldSystemNewGameTemplate || sApplication.nextApplication == &gFieldSystemContinueTemplate) ? SIM_WIDE_SCENE_FIELD : SIM_WIDE_SCENE_MENU);
#endif
        sApplication.currApplication = ApplicationManager_New(sApplication.nextApplication, &sApplication.args, HEAP_ID_SYSTEM);
        sApplication.nextOverlayID = FS_OVERLAY_ID_NONE;
        sApplication.nextApplication = NULL;
    }

    if (ApplicationManager_Exec(sApplication.currApplication)) {
        ApplicationManager_Free(sApplication.currApplication);
        sApplication.currApplication = NULL;

        if (sApplication.currOverlayID != FS_OVERLAY_ID_NONE) {
            Overlay_UnloadByID(sApplication.currOverlayID);
        }
    }
}

void EnqueueApplication(FSOverlayID overlayID, const ApplicationManagerTemplate *template)
{
    GF_ASSERT(sApplication.nextApplication == NULL);

    sApplication.nextOverlayID = overlayID;
    sApplication.nextApplication = template;
}

static void WaitFrame(void)
{
    CommSys_Update();

    OS_WaitIrq(TRUE, OS_IE_V_BLANK);

    gSystem.vblankCounter++;
    gSystem.frameCounter = 0;

    if (gSystem.vblankCallback != NULL) {
        gSystem.vblankCallback(gSystem.vblankCallbackData);
    }
}

static void TrySystemReset(enum OSResetParameter resetParam)
{
    if (CommManager_CheckResetFinished() && CARD_TryWaitBackupAsync() == TRUE) {
        OS_ResetSystem(resetParam);
    }

    WaitFrame();
}

static void CheckHeapCanary(void)
{
    int v0 = CommManager_GetResetType();

    switch (v0) {
    case 1:
        HeapCanaryFailed(1, v0);
        break;
    case 2:
        HeapCanaryFailed(0, v0);
        break;
    case 3:
        HeapCanaryFailed(1, v0);
        break;
    }
}

static void SoftReset(enum OSResetParameter resetParam)
{
    SetScreenColorBrightness(DS_SCREEN_MAIN, COLOR_WHITE);
    SetScreenColorBrightness(DS_SCREEN_SUB, COLOR_WHITE);

    #ifdef SDK_PORT
    CharTransfer_Free();
    PlttTransfer_Free();
    #endif

    if (CommManager_ExitOrReset()) {
        SaveData_SaveStateCancel(SaveData_Ptr());
    }

    while (TRUE) {
        HandleConsoleFold();
        TrySystemReset(resetParam);
    }
}

static void HeapCanaryFailed(int resetParam, int param1)
{
    int elapsed;

    if (param1 == 3) {
        NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 3, 0);
    } else if (resetParam == RESET_CLEAN) {
        if (CommManager_IsConnectedToWifi() == TRUE) {
            NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 6, 0);
        } else {
            NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 2, 0);
        }
    } else {
        if (CommManager_IsConnectedToWifi() == TRUE) {
            NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 5, 0);
        } else {
            NetworkError_DisplayNetworkError(HEAP_ID_SYSTEM, 0, 0);
        }
    }

    CommManager_ExitOrReset();
    WaitFrame();
    SoundSystem_Tick();

    elapsed = 0;

    while (TRUE) {
        HandleConsoleFold();
        ReadKeypadAndTouchpad();

        if (elapsed >= 30 && gSystem.pressedKeys & PAD_BUTTON_A) {
            break;
        }

        WaitFrame();

        if (elapsed < 30) {
            elapsed++;
        }
    }

    SoftReset(resetParam);
}

void InitRNG(void)
{
    RTCDate date;
    RTCTime time;
    GetCurrentDateTime(&date, &time);

    u32 seed = date.year + date.month * 0x100 * date.day * 0x10000 + time.hour * 0x10000 + (time.minute + time.second) * 0x1000000 + gSystem.vblankCounter;
#ifdef SDK_PORT
    { const char *simSeed = getenv("SIM_SEED"); if (simSeed && *simSeed) seed = (u32)strtoul(simSeed, NULL, 0); }   // deterministic test runs
#endif

    MTRNG_SetSeed(seed);
    LCRNG_SetSeed(seed);
}

void HandleConsoleFold(void)
{
    PMBackLightSwitch top, bottom;
    PMWakeUpTrigger trigger;

    if (PAD_DetectFold()) {
        if (gSystem.inhibitSleep == 0) {
            BeforeSleep();

            if (CTRDG_IsPulledOut() == TRUE) {
                gIgnoreCartridgeForWake = TRUE;
            }

sleep_again:
            trigger = PM_TRIGGER_COVER_OPEN | PM_TRIGGER_CARD;

            if (gSystem.gbaCartridgeVersion && !gIgnoreCartridgeForWake) {
                trigger |= PM_TRIGGER_CARTRIDGE;
            }

            PM_GoSleepMode(trigger, 0, 0);

            if (CARD_IsPulledOut()) {
                PM_ForceToPowerOff();
            } else if (PAD_DetectFold()) {
                // Woke up because the cartridge got pulled out
                gIgnoreCartridgeForWake = TRUE;
                goto sleep_again;
            }

            AfterSleep();
        } else {
            PM_GetBackLight(&top, &bottom);

            if (top == PM_BACKLIGHT_ON) {
                PM_SetBackLight(PM_LCD_ALL, PM_BACKLIGHT_OFF);
            }
        }
    } else {
        PM_GetBackLight(&top, &bottom);

        if (top == PM_BACKLIGHT_OFF) {
            PM_SetBackLight(PM_LCD_ALL, sSavedBacklightState);
        }
    }
}
