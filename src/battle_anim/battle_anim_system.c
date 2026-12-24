#include "battle_anim/battle_anim_system.h"

#include <nitro.h>
#include <stdlib.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/battle/battle_anim.h"
#include "constants/graphics.h"
#include "generated/battle_terrains.h"
#include "generated/moves.h"

#include "struct_decls/battle_system.h"
#include "struct_defs/chatot_cry.h"
#include "struct_defs/move_animation.h"

#include "battle/battle_anim_battler_context.h"
#include "battle/battle_stage.h"
#include "battle/battle_system.h"
#include "battle/pokemon_sprite_data.h"
#include "battle_anim/battle_anim_helpers.h"
#include "battle_anim/battle_anim_util.h"
#include "battle_anim/battle_particle_util.h"
#include "battle_anim/is_form_symmetrical.h"
#include "battle_anim/ov12_022380BC.h"
#include "battle_anim/script_func_tables.h"
#include "battle_anim/struct_ov12_02223764.h"
#include "battle_anim/struct_ov12_022380DC.h"
#include "global/utility.h"
#include "overlay017/ov17_022413D8.h"

#include "bg_window.h"
#include "fx_lighting.h"
#include "graphics.h"
#include "heap.h"
#include "inlines.h"
#include "narc.h"
#include "palette.h"
#include "particle_system.h"
#include "battle/battle_gen5_cam.h"
#include "port/sim_battle3d.h"
#include "pltt_transfer.h"
#include "pokemon.h"
#include "pokemon_sprite.h"
#include "sound.h"
#include "sound_playback.h"
#include "spl.h"
#include "sprite.h"
#include "sprite_resource.h"
#include "sprite_system.h"
#include "sprite_util.h"
#include "sys_task.h"
#include "sys_task_manager.h"
#include "system.h"
#include "vram_transfer.h"

#define BATTLE_ANIM_SCRIPT_RES_ID(MEMBER_IDX)  (MEMBER_IDX + 5000)
#define BATTLE_ANIM_SCRIPT_MAX_SFX_WAIT_FRAMES 90 // 3s

typedef struct BattleAnimSoundContext {
    u8 type;

    u8 unused01;
    u8 unused02;

    u8 applyInterval; // Number of frames/ticks between application
    u8 tickCount;

    // Pan
    int startPan;
    int endPan;
    int panStep;
    int curPan;

    u8 repeatCount; // Number of times to repeat the sound effect
    u16 effectID;

    u32 unused1C[7];

    BattleAnimSystem *system;
} BattleAnimSoundContext;

enum BattleAnimSoundTaskType {
    BATTLE_ANIM_SOUND_TASK_NONE = 0,
    BATTLE_ANIM_SOUND_TASK_PAN,
    BATTLE_ANIM_SOUND_TASK_PAN_2,
    BATTLE_ANIM_SOUND_TASK_PAN_3,
    BATTLE_ANIM_SOUND_TASK_REPEAT,
    BATTLE_ANIM_SOUND_TASK_DELAY,

    BATTLE_ANIM_SOUND_TASK_COUNT,
};

enum BattleAnimParticleResource {
    PARTICLE_RESOURCE_PL_PARALLEL_ATTACK = 0, // P>E, P1>E2, P2>E1
    PARTICLE_RESOURCE_PL_DIAGONAL_ATTACK_2, // P2>E2
    PARTICLE_RESOURCE_PL_DIAGONAL_ATTACK_1, // P1>E1
    PARTICLE_RESOURCE_EM_PARALLEL_ATTACK, // E>P, E1>P2, E2>P1
    PARTICLE_RESOURCE_EM_DIAGONAL_ATTACK_2, // E2>P2
    PARTICLE_RESOURCE_EM_DIAGONAL_ATTACK_1, // E1>P1

    PARTICLE_RESOURCE_COUNT,
};

typedef struct BattleBgSwitch {
    int unread_00;
    u8 unused_04;
    u8 state;
    u8 unused_06;
    u8 unused_07;
    u8 unused_08;
    u8 blendCoeffA;
    u8 blendCoeffB;
    u8 targetBlendCoeffA;
    u8 targetBlendCoeffB;
    u8 fadeType;
    int bgID;
    int mode;
    int flags;
    int scriptVars[BATTLE_ANIM_SCRIPT_VAR_COUNT];
    u16 bgMoveAnimActive : 1;
    u16 bgWaveAnimActive : 1;
    u16 unused_44_2 : 14;
    BattleAnimSystem *battleAnimSystem;
} BattleBgSwitch;

enum BattleAnimTaskKind {
    BATTLE_ANIM_TASK_KIND_EFFECT = 1,
    BATTLE_ANIM_TASK_KIND_SOUND,
};

static void BattleBgAnim_WaveTask(SysTask *task, void *param);
static void BattleAnimScript_WaitForDelay(BattleAnimSystem *system);
static void BattleAnimScript_Execute(BattleAnimSystem *system);

// See enum BattleAnimTaskKind for 'kind'
static SysTask *BattleAnimSystem_StartTask(u8 kind, BattleAnimSystem *system, SysTaskFunc func, void *param, u32 priority);
static void BattleAnimSystem_EndTask(u8 kind, BattleAnimSystem *system, SysTask *task);

static BattleAnimSoundContext *BattleAnimSystem_CreateSoundContext(BattleAnimSystem *system);
static void BattleAnimSystem_StartSoundTaskInternal(BattleAnimSystem *system, BattleAnimSoundContext *ctx);
static void BattleAnimSound_Task(SysTask *task, void *param);
static BOOL BattleAnimSoundFunc_None(BattleAnimSoundContext *ctx);
static BOOL BattleAnimSoundFunc_Pan(BattleAnimSoundContext *ctx);
static BOOL BattleAnimSoundFunc_Pan2(BattleAnimSoundContext *ctx);
static BOOL BattleAnimSoundFunc_Pan3(BattleAnimSoundContext *ctx);
static BOOL BattleAnimSoundFunc_Repeat(BattleAnimSoundContext *ctx);
static BOOL BattleAnimSoundFunc_Delay(BattleAnimSoundContext *ctx);
static void BattleAnimScriptCmd_Delay(BattleAnimSystem *system);
static void BattleAnimScriptCmd_WaitForAnimTasks(BattleAnimSystem *system);
static void BattleAnimScriptCmd_BeginLoop(BattleAnimSystem *system);
static void BattleAnimScriptCmd_EndLoop(BattleAnimSystem *system);
static void BattleAnimScriptCmd_End(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PlaySoundEffect(BattleAnimSystem *system);
static void BattleAnimScriptCmd_Nop0(BattleAnimSystem *);
static void BattleAnimScriptCmd_Nop1(BattleAnimSystem *);
static void BattleAnimScriptCmd_SetBG0BG1AlphaBlending(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SetDefaultAlphaBlending(BattleAnimSystem *system);
static void BattleAnimScriptCmd_Call(BattleAnimSystem *system);
static void BattleAnimScriptCmd_Return(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SetVar(BattleAnimSystem *system);
static void BattleAnimScriptCmd_ResetVars(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StartBattlerSlideIn(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StartBattlerSlideOut(BattleAnimSystem *system);
static void BattleAnimScriptCmd_JumpIfEffectChanceOdd(BattleAnimSystem *system);
static void BattleAnimScriptCmd_JumpIfEffectChance(BattleAnimSystem *system);
static void BattleAnimScriptCmd_Jump(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SwitchBg(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SetBgSwitchVar(BattleAnimSystem *system);
static void BattleAnimScriptCmd_RestoreBg(BattleAnimSystem *system);
static void BattleAnimScriptCmd_WaitForPartialBgSwitch(BattleAnimSystem *system);
static void BattleAnimScriptCmd_WaitForBgSwitch(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SetBg(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PlayPannedSoundEffect(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PanSoundEffects(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PlayMovingSoundEffectAtkDef(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PlayLoopedSoundEffect(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PlayDelayedSoundEffect(BattleAnimSystem *system);
static void BattleAnimScriptCmd_Nop2(BattleAnimSystem *);
static void BattleAnimScriptCmd_Nop3(BattleAnimSystem *);
static void BattleAnimScriptCmd_WaitForSoundEffects(BattleAnimSystem *system);
static void BattleAnimScriptCmd_JumpIfEqual(BattleAnimSystem *system);
// The battle anim system whose OAM copies of battlers BattleAnimSystem_DrawPokemonSprites draws
// on the Gen 5 billboards (BattleStage_DrawAnimSpriteManager), and each copy's battler
static BattleAnimSystem *sCopySystem;
static BattleAnimSystem *sEffectSystem;
// Gen 5: a background restore (RestoreBg) has put the normal battle background back on BG3,
// so the arena comes back for the rest of its fade (BattleAnimSystem_UpdateStageSuppress)
static BOOL sBgRestoreShowsBase;
static s8 sCopyBattlers[BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES];
static s16 sCopyAnchors[BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES][2]; // where each copy was made: over its battler

static void BattleAnimScriptCmd_LoadPokemonSpriteIntoBg(BattleAnimSystem *system);
static void BattleAnimScriptCmd_InitPokemonSpriteManager(BattleAnimSystem *system);
static void BattleAnimScriptCmd_LoadPokemonSpriteDummyResources(BattleAnimSystem *system);
static void BattleAnimScriptCmd_AddPokemonSprite(BattleAnimSystem *system);
static void BattleAnimScriptCmd_FreePokemonSpriteManager(BattleAnimSystem *system);
static void BattleAnimScriptCmd_RemovePokemonSprite(BattleAnimSystem *system);
static void BattleAnimScriptCmd_CancelTrackingTask(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SetCameraProjection(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SetCameraFlip(BattleAnimSystem *system);
static void BattleAnimScriptCmd_RemovePokemonSpriteFromBg(BattleAnimSystem *system);
static void BattleAnimScriptCmd_JumpIfUnk_01(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SwitchBgEx(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PlayMovingSoundEffectNoCorrection(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PlayMovingSoundEffectAtkDef2(BattleAnimSystem *system);
static void BattleAnimScriptCmd_Nop4(BattleAnimSystem *);
static void BattleAnimScriptCmd_Nop5(BattleAnimSystem *);
static void BattleAnimScriptCmd_Nop6(BattleAnimSystem *);
static void BattleAnimScriptCmd_Nop7(BattleAnimSystem *);
static void BattleAnimScriptCmd_Nop8(BattleAnimSystem *);
static void BattleAnimScriptCmd_Nop9(BattleAnimSystem *);
static void BattleAnimScriptCmd_Nop10(BattleAnimSystem *);
static void BattleAnimScriptCmd_StopSoundEffect(BattleAnimSystem *system);
static void BattleAnimScriptCmd_JumpIfBattlerSide(BattleAnimSystem *system);
static void BattleAnimScriptCmd_JumpIfWeather(BattleAnimSystem *system);
static void BattleAnimScriptCmd_JumpIfContest(BattleAnimSystem *system);
static void BattleAnimScriptCmd_JumpIfFriendlyFire(BattleAnimSystem *system);
static void BattleAnimScriptCmd_PlayPokemonCry(BattleAnimSystem *system);
static void BattleAnimScriptCmd_WaitForPokemonCries(BattleAnimSystem *system);
static void BattleAnimScriptCmd_CallFunc(BattleAnimSystem *system);
static void BattleAnimScriptCmd_CreateEmitter(BattleAnimSystem *system);
static void BattleAnimScriptCmd_CreateEmitterEx(BattleAnimSystem *system);
static void BattleAnimScriptCmd_CreateEmitterForMove(BattleAnimSystem *system);
static void BattleAnimScriptCmd_CreateEmitterForFriendlyFire(BattleAnimSystem *system);
static void BattleAnimScriptCmd_WaitForAllEmitters(BattleAnimSystem *system);
static void BattleAnimScriptCmd_LoadParticleSystem(BattleAnimSystem *system);
static void BattleAnimScriptCmd_LoadDebugParticleSystem(BattleAnimSystem *system);
static void BattleAnimScriptCmd_UnloadParticleSystem(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SetExtraParams(BattleAnimSystem *system);
static void BattleAnimScriptCmd_Nop11(BattleAnimSystem *);
static void BattleAnimScriptCmd_InitSpriteManager(BattleAnimSystem *system);
static void BattleAnimScriptCmd_LoadCharResObj(BattleAnimSystem *system);
static void BattleAnimScriptCmd_LoadPlttRes(BattleAnimSystem *system);
static void BattleAnimScriptCmd_LoadCellResObj(BattleAnimSystem *system);
static void BattleAnimScriptCmd_LoadAnimResObj(BattleAnimSystem *system);
static void BattleAnimScriptCmd_AddSpriteWithFunc(BattleAnimSystem *system);
static void BattleAnimScriptCmd_AddSprite(BattleAnimSystem *system);
static void BattleAnimScriptCmd_FreeSpriteManager(BattleAnimSystem *system);
static void BattleAnimScriptCmd_SetPokemonSpriteVisible(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StartPokemonSpriteDrawTask(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StopPokemonSpriteDrawTask(BattleAnimSystem *system);
static void BattleAnimScriptCmd_WaitForLRX(BattleAnimSystem *system);
static int BattleAnimSystem_GetBattlerWithRole(BattleAnimSystem *system, int role);
static void BattleAnimScriptCmd_StageCameraMove(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StageCameraOrbit(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StageCameraShake(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StageCameraHome(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StageCameraWait(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StageCameraZoom(BattleAnimSystem *system);
static void BattleAnimScriptCmd_StageHealthbars(BattleAnimSystem *system);
static BOOL BattleBgSwitch_ShouldBeReversed(BattleBgSwitch *bgSwitch, BattleAnimSystem *system, int var);
static void BattleBgSwitch_SetBg(BattleBgSwitch *bgSwitch, BattleAnimSystem *system, enum BgLayer bgLayer, int bgID);
static BOOL BattleBgSwitch_IsFlagSet(int flags, int flag);
static void BattleBgSwitch_ApplyFlags(BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_Blend(SysTask *task, BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_Fade(SysTask *task, BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_FlagsOnly(SysTask *task, BattleBgSwitch *bgSwitch);
static BOOL BattleBgRestore_Blend(SysTask *task, BattleBgSwitch *bgSwitch);
static BOOL BattleBgRestore_Fade(SysTask *task, BattleBgSwitch *bgSwitch);
static BOOL BattleBgRestore_FlagsOnly(SysTask *task, BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_AnimNone(BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_AnimMoveStart(BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_AnimStop(BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_AnimCancel(BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_AnimStartWave(BattleBgSwitch *bgSwitch);
static BOOL BattleBgSwitch_AnimRegisterWave(BattleBgSwitch *bgSwitch);

static inline void BattleAnimScript_Next(BattleAnimSystem *system);
static inline void BattleAnimScript_JumpTo(BattleAnimSystem *system, u32 *dst);
static inline void BattleAnimScript_JumpBy(BattleAnimSystem *system, u32 offset);
static inline int BattleAnimScript_ReadWord(u32 *scriptPtr);

static const s16 sBgWaveScrollSpeeds[] = {
    32,
    28,
    24,
    20,
    16,
    12,
    8,
    4,
    4,
    8,
    12,
    16,
    20,
    24,
    28,
    32
};

static void BattleAnimScript_WaitForDelay(BattleAnimSystem *system)
{
    // fps60: scriptDelay is deliberately NOT half-rate gated. Particle
    // emitters advance every logic frame, ungated, and the script's Delay
    // commands are timed against them; gating the script alone would
    // leave finished emitters waiting and desync every move animation.
    // Battle anims therefore still run at 60 Hz logic speed (consistent
    // with each other); halving them needs emitter velocities halved in
    // step, which is follow-up work.
    if (system->scriptDelay == 0) {
        system->executeAnimScriptFunc = BattleAnimScript_Execute;
    } else {
        system->scriptDelay--;
    }
}

static void BattleAnimScript_Execute(BattleAnimSystem *system)
{
    do {
        BattleAnimScriptCmd cmd = BattleAnimSystem_GetScriptCmd(*system->scriptPtr);
        cmd(system);
    } while (system->scriptDelay == 0 && system->moveActive == TRUE);
}

static SysTask *BattleAnimSystem_StartTask(u8 kind, BattleAnimSystem *system, SysTaskFunc func, void *param, u32 priority)
{
    switch (kind) {
    case BATTLE_ANIM_TASK_KIND_EFFECT:
        system->activeAnimTasks++;
        break;
    case BATTLE_ANIM_TASK_KIND_SOUND:
        system->activeSoundTasks++;
        break;
    default:
        GF_ASSERT(FALSE);
        break;
    }

    return SysTask_Start(func, param, priority);
}

static void BattleAnimSystem_EndTask(u8 kind, BattleAnimSystem *system, SysTask *task)
{
    switch (kind) {
    case BATTLE_ANIM_TASK_KIND_EFFECT:
        system->activeAnimTasks--;
        break;
    case BATTLE_ANIM_TASK_KIND_SOUND:
        system->activeSoundTasks--;
        break;
    default:
        GF_ASSERT(FALSE);
        break;
    }

    SysTask_Done(task);
}

BattleAnimSystem *BattleAnimSystem_New(enum HeapID heapID)
{
    int i;
    BattleAnimSystem *system = Heap_Alloc(heapID, sizeof(BattleAnimSystem));

    if (system == NULL) {
        GF_ASSERT(system != NULL);
        return NULL;
    }

    memset(system, 0, sizeof(BattleAnimSystem));

    system->heapID = heapID;
    system->isContest = FALSE;
    system->context = Heap_Alloc(system->heapID, sizeof(BattleAnimContext));
    system->arcs[BATTLE_ANIM_SYSTEM_ARC_BATT_BG] = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, heapID);
    system->arcs[BATTLE_ANIM_SYSTEM_ARC_BATT_OBJ] = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, heapID);
    system->arcs[BATTLE_ANIM_SYSTEM_ARC_WECHAR] = NARC_ctor(NARC_INDEX_WAZAEFFECT__EFFECTCLACT__WECHAR, heapID);
    system->arcs[BATTLE_ANIM_SYSTEM_ARC_WEPLTT] = NARC_ctor(NARC_INDEX_WAZAEFFECT__EFFECTCLACT__WEPLTT, heapID);
    system->arcs[BATTLE_ANIM_SYSTEM_ARC_WECELL] = NARC_ctor(NARC_INDEX_WAZAEFFECT__EFFECTCLACT__WECELL, heapID);
    system->arcs[BATTLE_ANIM_SYSTEM_ARC_WECELLANM] = NARC_ctor(NARC_INDEX_WAZAEFFECT__EFFECTCLACT__WECELLANM, heapID);

    if (system->context == NULL) {
        GF_ASSERT(system->context != NULL);
        return NULL;
    }

    memset(system->context, 0, sizeof(BattleAnimContext));

    system->isActive = FALSE;
    system->scriptPtr = NULL;

    for (i = 0; i < 4; i++) {
        system->spriteManagers[i] = NULL;
    }

    for (i = 0; i < (4 + 1); i++) {
        system->spriteTrackingTasks[i] = NULL;
    }

    system->bgTrackingTask = NULL;
    system->isActive = TRUE;
    sEffectSystem = system;

    return system;
}

void BattleAnimSystem_SetIsContest(BattleAnimSystem *system, BOOL isContest)
{
    GF_ASSERT(system != NULL);
    system->isContest = isContest;
}

BOOL BattleAnimSystem_IsContest(BattleAnimSystem *system)
{
    GF_ASSERT(system != NULL);
    return system->isContest;
}

static BOOL BattleAnimSystem_IsEffectBgNormal(void)
{
    if ((GX_GetVisiblePlane() & GX_PLANEMASK_BG3) == 0) {
        return FALSE;
    }

    if ((reg_G2_BG3CNT & REG_G2_BG3CNT_COLORMODE_MASK) == 0) {
        return FALSE;
    }

    return ((reg_G2_BG3CNT & REG_G2_BG3CNT_CHARBASE_MASK) >> REG_G2_BG3CNT_CHARBASE_SHIFT) == GX_BG_CHARBASE_0x10000;
}

static BOOL BattleAnimSystem_WindowShowsBaseUnder3D(int planes)
{
    return (planes & (GX_WND_PLANEMASK_BG0 | GX_WND_PLANEMASK_BG2)) == (GX_WND_PLANEMASK_BG0 | GX_WND_PLANEMASK_BG2);
}

// F1 (docs/living_battle_stage/compat.md): while the arena shows and BG2 holds only a mon
// copy (LoadPokemonSpriteIntoBg), BG2 is put above the 3D layer on BG0 instead of hiding the
// arena. BG0 goes one step down (under BG2, still above BG3) so OBJs keep their order with
// BG2; if that can't be done, BG2 goes one step up. The old priorities come back when the
// copy is removed, when anything else changes the BG2 tilemap, and at the latest at End.
// The lift waits until the copy's palette is in VRAM (a lifted copy with the old palette
// shows for a frame otherwise); meanwhile the copy stays under the arena, as before.
// Only one animation system runs at a time, so the state is static.
#define BG2_COPY_LIFT_MAX_WAIT 4

typedef struct Bg2CopyLift {
    BOOL active;
    BOOL pending;
    u8 pendingFrames;
    u8 oldBg0Priority;
    u8 oldBg2Priority;
    u8 bg0Priority;
    u8 bg2Priority;
    u32 tilemapHash;
} Bg2CopyLift;

static Bg2CopyLift sBg2CopyLift;

// A BG3 shake up to this many pixels moves the stage camera instead of hiding the arena
#define STAGE_BACKDROP_SHAKE_MAX 32

// TRUE while the arena may mirror a BG3 shake: a move runs and nothing else hides the arena.
// The gain is per move (StartMove): the ground shakers shake the stage harder.
static BOOL sStageBackdropShakeOk;
static int sStageBackdropShakeGain = 1;

// Chunk 6 (docs/living_battle_stage/moves.md, D): the full-screen water picture of Surf and
// Muddy Water (ScrollCustomBg, MuddyWater) is lifted above BG0 the same way, keeping its
// blend (BG0 is one of its 2nd targets, compat.md F4), so the water washes over the lit arena
// instead of fading it out. BG2 is still off when it lifts, so there is no palette to wait
// for. The task that shows the picture drops the lift when it hides BG2; End and Delete drop
// it at the latest. Only active and the priorities are used.
static Bg2CopyLift sBg2PictureLift;

// TRUE when BG2 has something on it that the 3D stage on BG0 would cover
static BOOL BattleAnimSystem_IsBaseBgUnderStage(BattleAnimSystem *system)
{
    // F1: a mon copy that goes above the arena as soon as its palette is in VRAM
    if (sBg2CopyLift.pending) {
        return FALSE;
    }

    if ((GX_GetVisiblePlane() & GX_PLANEMASK_BG2) == 0) {
        return FALSE;
    }

    if (Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_2) < Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_0)) {
        return FALSE;
    }

    int wnd = GX_GetVisibleWnd();

    if (wnd != GX_WNDMASK_NONE) {
        BOOL covered = BattleAnimSystem_WindowShowsBaseUnder3D(reg_G2_WINOUT & REG_G2_WINOUT_WINOUT_MASK);

        if ((wnd & GX_WNDMASK_W0) && BattleAnimSystem_WindowShowsBaseUnder3D(reg_G2_WININ & REG_G2_WININ_WIN0IN_MASK)) {
            covered = TRUE;
        }

        if ((wnd & GX_WNDMASK_W1) && BattleAnimSystem_WindowShowsBaseUnder3D((reg_G2_WININ & REG_G2_WININ_WIN1IN_MASK) >> REG_G2_WININ_WIN1IN_SHIFT)) {
            covered = TRUE;
        }

        if ((wnd & GX_WNDMASK_OW) && BattleAnimSystem_WindowShowsBaseUnder3D((reg_G2_WINOUT & REG_G2_WINOUT_OBJWININ_MASK) >> REG_G2_WINOUT_OBJWININ_SHIFT)) {
            covered = TRUE;
        }

        if (covered == FALSE) {
            return FALSE;
        }
    }

    Background *bg = &system->bgConfig->bgs[BG_LAYER_MAIN_2];
    const u32 *tilemap = bg->tilemapBuffer;

    if (tilemap == NULL) {
        return FALSE;
    }

    for (u32 i = 0; i < bg->bufferSize / sizeof(u32); i++) {
        if (tilemap[i] != 0) {
            return TRUE;
        }
    }

    return FALSE;
}

// F3 (compat.md, move_audit.md "F3: window decisions"): a window that shapes the backdrop, BG3
// shown in one region and hidden in another that still shows BG0, draws its shape under the
// opaque arena, where nobody sees it. It suppresses the arena, which fades out (F6). Fake Out,
// Camouflage and Superpower did so until chunk 6 (category C); with the arena up they now
// skip or change their window instead, and this stays for any other such window and for
// those moves while the arena is hidden anyway. Windows that only hide OBJ (Dark
// Void) keep BG0 and BG3 everywhere, and the stat change / Harden silhouette hides BG0 and BG3
// together where the OAM copy covers it: those keep the arena (option a).
static BOOL BattleAnimSystem_WindowShapesBackdrop(BattleAnimSystem *system)
{
    int wnd = GX_GetVisibleWnd();

    if (system->moveActive != TRUE || wnd == GX_WNDMASK_NONE || (GX_GetVisiblePlane() & GX_PLANEMASK_BG0) == 0) {
        return FALSE;
    }

    int regions[4];
    int count = 0;

    regions[count++] = reg_G2_WINOUT & REG_G2_WINOUT_WINOUT_MASK;

    if (wnd & GX_WNDMASK_W0) {
        regions[count++] = reg_G2_WININ & REG_G2_WININ_WIN0IN_MASK;
    }

    if (wnd & GX_WNDMASK_W1) {
        regions[count++] = (reg_G2_WININ & REG_G2_WININ_WIN1IN_MASK) >> REG_G2_WININ_WIN1IN_SHIFT;
    }

    if (wnd & GX_WNDMASK_OW) {
        regions[count++] = (reg_G2_WINOUT & REG_G2_WINOUT_OBJWININ_MASK) >> REG_G2_WINOUT_OBJWININ_SHIFT;
    }

    BOOL showsBackdrop = FALSE;
    BOOL cutsBackdropUnderArena = FALSE;

    for (int i = 0; i < count; i++) {
        if (regions[i] & GX_WND_PLANEMASK_BG3) {
            showsBackdrop = TRUE;
        } else if (regions[i] & GX_WND_PLANEMASK_BG0) {
            cutsBackdropUnderArena = TRUE;
        }
    }

    return showsBackdrop && cutsBackdropUnderArena;
}

static BOOL BattleAnimSystem_IsBackdropShakeSmall(BattleAnimSystem *system)
{
    int dx = Bg_GetXOffset(system->bgConfig, BATTLE_BG_EFFECT);
    int dy = Bg_GetYOffset(system->bgConfig, BATTLE_BG_EFFECT);

    return dx >= -STAGE_BACKDROP_SHAKE_MAX && dx <= STAGE_BACKDROP_SHAKE_MAX
        && dy >= -STAGE_BACKDROP_SHAKE_MAX && dy <= STAGE_BACKDROP_SHAKE_MAX;
}

BOOL BattleAnimSystem_SyncStageBackdropShake(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsContest(system) == TRUE) {
        return FALSE;
    }

    if (sStageBackdropShakeOk == FALSE || BattleStage_IsVisible() == FALSE || BattleAnimSystem_IsBackdropShakeSmall(system) == FALSE) {
        BattleStage_SetBackdropShake(0, 0);
        return FALSE;
    }

    BattleStage_SetBackdropShake(
        Bg_GetXOffset(system->bgConfig, BATTLE_BG_EFFECT) * sStageBackdropShakeGain,
        Bg_GetYOffset(system->bgConfig, BATTLE_BG_EFFECT) * sStageBackdropShakeGain);
    return TRUE;
}

// Whether every colour of the given BG rows reads as the unfaded colour blended towards
// target at alpha, as PaletteData_StartFade blends it
static BOOL BattleAnimSystem_BgRowsFadedBy(const u16 *unfaded, const u16 *faded, u16 rows, u16 target, int alpha)
{
    for (int i = 0; i < PALETTE_SIZE * BATTLE_BG_PALETTE_MON_SPRITE; i++) {
        if ((rows & (1 << (i / PALETTE_SIZE))) == 0) {
            continue;
        }

        int r = BlendColor(ColorR(unfaded[i]), ColorR(target), alpha);
        int g = BlendColor(ColorG(unfaded[i]), ColorG(target), alpha);
        int b = BlendColor(ColorB(unfaded[i]), ColorB(target), alpha);

        if ((faded[i] & 0x7FFF) != GX_RGB(r, g, b)) {
            return FALSE;
        }
    }

    return TRUE;
}

// Whether every colour of the given BG rows reads as SetBgGrayscale's gray of the unfaded one
static BOOL BattleAnimSystem_BgRowsGrayscale(const u16 *unfaded, const u16 *faded, u16 rows)
{
    for (int i = 0; i < PALETTE_SIZE * BATTLE_BG_PALETTE_MON_SPRITE; i++) {
        if ((rows & (1 << (i / PALETTE_SIZE))) == 0) {
            continue;
        }

        u32 y = RGB_TO_GRAYSCALE(ColorR(unfaded[i]), ColorG(unfaded[i]), ColorB(unfaded[i]));

        if ((faded[i] & 0x7FFF) != ((y << 10) | (y << 5) | y)) {
            return FALSE;
        }
    }

    return TRUE;
}

// B: the arena's textures take the faded BG palette, and the stage fades the rest of the
// arena (fog, light) with the backdrop. What the base rows show is read back from the
// palette buffers each script frame, so a fade that ended, was undone or was overwritten
// never leaves the arena faded; anything that is neither a plain fade nor the grayscale
// (a background switch's blends) leaves the arena as it is.
static void BattleAnimSystem_UpdateStageBackdropFade(BattleAnimSystem *system)
{
    PaletteData *paletteData = system->paletteData;
    u16 rows = system->baseBgPalettes;
    u16 target = 0;
    int alpha = 0;
    BOOL grayscale = FALSE;

    if (system->moveActive == TRUE) {
        const u16 *unfaded = PaletteData_GetUnfadedBuffer(paletteData, PLTTBUF_MAIN_BG);
        const u16 *faded = PaletteData_GetFadedBuffer(paletteData, PLTTBUF_MAIN_BG);

        if (unfaded != NULL && faded != NULL && BattleAnimSystem_BgRowsFadedBy(unfaded, faded, rows, 0, 0) == FALSE) {
            PaletteFadeControl *fade = &paletteData->buffers[PLTTBUF_MAIN_BG].selected;

            target = fade->target;

            // The buffer is one step behind fade->cur while the fade runs
            if (BattleAnimSystem_BgRowsFadedBy(unfaded, faded, rows, target, fade->cur)) {
                alpha = fade->cur;
            } else if (BattleAnimSystem_BgRowsGrayscale(unfaded, faded, rows)) {
                grayscale = TRUE;
            } else {
                for (alpha = 16; alpha > 0; alpha--) {
                    if (BattleAnimSystem_BgRowsFadedBy(unfaded, faded, rows, target, alpha)) {
                        break;
                    }
                }
            }
        }
    }

    BattleStage_SetBackdropFade(target, alpha);
    BattleStage_SetBackdropGrayscale(grayscale);
}

// Hides the 3D battle stage while a move changes the backdrop or draws on BG2.
// The battle overlay is not loaded in contests, so the stage is never touched there.
static void BattleAnimSystem_UpdateStageSuppress(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsContest(system) == TRUE) {
        sStageBackdropShakeOk = FALSE;
        return;
    }

    BOOL bgSwitch = system->bgSwitchState != BATTLE_BG_SWITCH_STATE_NONE;

    if (system->moveActive == TRUE) {
        if (system->stageBgDirty || system->bgAnim != NULL || BattleAnimSystem_IsEffectBgNormal() == FALSE) {
            bgSwitch = TRUE;
        }

        // Earthquake, Magnitude and the shake funcs move BG3 directly, without a bgAnim task.
        // Over the normal backdrop the stage camera mirrors a small shake instead.
        if (BattleAnimSystem_IsBackdropShakeSmall(system) == FALSE) {
            bgSwitch = TRUE;
        }

        // F5: a per-line (HBlank DMA) scroll of BG3 would wave unseen under the arena
        if (BattleAnimUtil_IsBg3LineScrollActive()) {
            bgSwitch = TRUE;
        }
    }

    // Gen 5: the battlers stay through the switch and only the arena fades (BattleStage_IsGen5SceneKept),
    // so it comes back as soon as a restore has put the normal background back on BG3 (its bgAnim
    // lingers to the end of the script), instead of the legacy backdrop's 2D platforms showing
    // under the billboards for the rest of the move
    if (sBgRestoreShowsBase && SIM_Battle3D_Gen5Enabled()) {
        bgSwitch = FALSE;
    }

    // F6: reasons that start while the move (or its background restore) runs fade the arena
    BattleStage_SetInMoveAnim(system->moveActive == TRUE || system->bgSwitchState != BATTLE_BG_SWITCH_STATE_NONE);
    BOOL bg2Effect = system->moveActive == TRUE && BattleAnimSystem_IsBaseBgUnderStage(system);
    BOOL window = BattleAnimSystem_WindowShapesBackdrop(system);

    BattleStage_Suppress(BATTLE_STAGE_SUPPRESS_BG_SWITCH, bgSwitch);
    BattleStage_Suppress(BATTLE_STAGE_SUPPRESS_BG2_EFFECT, bg2Effect);
    BattleStage_Suppress(BATTLE_STAGE_SUPPRESS_WINDOW, window);
    // The stage sprites pause their idle breathing while a script runs
    BattleStage_SetMoveAnimActive(system->moveActive == TRUE);

    // The shake tasks sync again right after they write BG3, so the arena moves in their frame
    sStageBackdropShakeOk = system->moveActive == TRUE && !bgSwitch && !bg2Effect && !window;
    BattleAnimSystem_SyncStageBackdropShake(system);
    BattleAnimSystem_UpdateStageBackdropFade(system);
}

static u32 BattleAnimSystem_Bg2TilemapHash(BattleAnimSystem *system)
{
    Background *bg = &system->bgConfig->bgs[BG_LAYER_MAIN_2];
    const u32 *tilemap = bg->tilemapBuffer;
    u32 hash = 0;

    if (tilemap == NULL) {
        return 0;
    }

    for (u32 i = 0; i < bg->bufferSize / sizeof(u32); i++) {
        hash = ((hash << 5) | (hash >> 27)) ^ tilemap[i];
    }

    return hash;
}

// F1: the priorities that put BG2 above BG0, from the current ones; FALSE when there are none
static BOOL BattleAnimSystem_GetBg2LiftPriorities(BattleAnimSystem *system, Bg2CopyLift *lift)
{
    u8 bg0 = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_0);
    u8 bg2 = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_2);
    u8 bg3 = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_3);

    lift->oldBg0Priority = bg0;
    lift->oldBg2Priority = bg2;

    if (bg2 + 1 < bg3) {
        lift->bg0Priority = bg2 + 1;
        lift->bg2Priority = bg2;
    } else if (bg0 > 0) {
        lift->bg0Priority = bg0;
        lift->bg2Priority = bg0 - 1;
    } else {
        return FALSE;
    }

    return TRUE;
}

// Only undoes what is still ours
static void BattleAnimSystem_RestoreBg2LiftPriorities(BattleAnimSystem *system, const Bg2CopyLift *lift)
{
    if (Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_0) == lift->bg0Priority) {
        Bg_SetPriority(BG_LAYER_MAIN_0, lift->oldBg0Priority);
    }

    if (Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_2) == lift->bg2Priority) {
        Bg_SetPriority(BG_LAYER_MAIN_2, lift->oldBg2Priority);
    }
}

static void BattleAnimSystem_DropBg2CopyLift(BattleAnimSystem *system, BOOL restore)
{
    if (sBg2CopyLift.active == FALSE && sBg2CopyLift.pending == FALSE) {
        return;
    }

    sBg2CopyLift.pending = FALSE;

    if (restore && sBg2CopyLift.active) {
        BattleAnimSystem_RestoreBg2LiftPriorities(system, &sBg2CopyLift);
    }

    sBg2CopyLift.active = FALSE;

    if (BattleAnimSystem_IsContest(system) == FALSE) {
        BattleStage_SetBg2Lifted(FALSE);
    }
}

// After LoadPokemonSpriteIntoBg has put the copy on BG2; TRUE when BG2 is now above BG0
static BOOL BattleAnimSystem_LiftBg2Copy(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsContest(system) == TRUE || BattleStage_IsVisible() == FALSE) {
        return FALSE;
    }

    // A second copy while the first is still up: back under the arena until its palette is in
    BattleAnimSystem_DropBg2CopyLift(system, TRUE);

    if (BattleAnimSystem_GetBg2LiftPriorities(system, &sBg2CopyLift) == FALSE) {
        return FALSE;
    }

    sBg2CopyLift.tilemapHash = BattleAnimSystem_Bg2TilemapHash(system);
    sBg2CopyLift.pending = TRUE;
    sBg2CopyLift.pendingFrames = 0;

    return TRUE;
}

// Chunk 6, category C (move_audit.md, "F3: window decisions"): after LoadBaseBg, the backdrop
// copy on BG2 goes above the arena the way F1 lifts a mon copy: BG2 takes BG0's place and BG0
// goes one step down, still above BG3, so the mon OAM copies stay above BG2. The window that
// shapes the copy (the OBJ window of Camouflage) then shows it over the arena. The lift uses
// the F1 state, so it ends when the BG2 tilemap changes, at Delete and at the latest at End.
// FALSE, with nothing changed, when the arena doesn't show.
BOOL BattleAnimSystem_LiftBaseBgOverStage(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsContest(system) == TRUE || BattleStage_IsVisible() == FALSE) {
        return FALSE;
    }

    BattleAnimSystem_DropBg2CopyLift(system, TRUE);

    u8 bg0 = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_0);
    u8 bg2 = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_2);
    u8 bg3 = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_3);

    if (bg0 + 1 > bg3) {
        return FALSE;
    }

    sBg2CopyLift.oldBg0Priority = bg0;
    sBg2CopyLift.oldBg2Priority = bg2;
    sBg2CopyLift.bg0Priority = bg0 + 1;
    sBg2CopyLift.bg2Priority = bg0;
    sBg2CopyLift.tilemapHash = BattleAnimSystem_Bg2TilemapHash(system);
    sBg2CopyLift.pending = FALSE;
    sBg2CopyLift.active = TRUE;

    Bg_SetPriority(BG_LAYER_MAIN_0, sBg2CopyLift.bg0Priority);
    Bg_SetPriority(BG_LAYER_MAIN_2, sBg2CopyLift.bg2Priority);
    BattleStage_SetBg2Lifted(TRUE);

    return TRUE;
}

// Before UnloadBaseBg: BG0 and BG2 go back to their places
void BattleAnimSystem_DropBaseBgLift(BattleAnimSystem *system)
{
    BattleAnimSystem_DropBg2CopyLift(system, TRUE);
}

static BOOL BattleAnimSystem_IsBg2CopyPaletteInVram(BattleAnimSystem *system)
{
    const u16 *want = PaletteData_GetFadedBuffer(system->paletteData, PLTTBUF_MAIN_BG) + PLTT_DEST(BATTLE_BG_PALETTE_MON_SPRITE);
    const u16 *have = (const u16 *)HW_BG_PLTT + PLTT_DEST(BATTLE_BG_PALETTE_MON_SPRITE);

    for (int i = 0; i < PALETTE_SIZE; i++) {
        if (want[i] != have[i]) {
            return FALSE;
        }
    }

    return TRUE;
}

void BattleAnimSystem_DropBg2PictureLift(BattleAnimSystem *system)
{
    if (sBg2PictureLift.active == FALSE) {
        return;
    }

    BattleAnimSystem_RestoreBg2LiftPriorities(system, &sBg2PictureLift);
    sBg2PictureLift.active = FALSE;

    // A copy lift started since still holds BG2 above BG0
    if (BattleAnimSystem_IsContest(system) == FALSE && sBg2CopyLift.active == FALSE) {
        BattleStage_SetBg2Lifted(FALSE);
    }
}

BOOL BattleAnimSystem_LiftBg2Picture(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsContest(system) == TRUE || BattleStage_IsVisible() == FALSE) {
        return FALSE;
    }

    BattleAnimSystem_DropBg2CopyLift(system, TRUE);
    BattleAnimSystem_DropBg2PictureLift(system);

    if (BattleAnimSystem_GetBg2LiftPriorities(system, &sBg2PictureLift) == FALSE) {
        return FALSE;
    }

    Bg_SetPriority(BG_LAYER_MAIN_0, sBg2PictureLift.bg0Priority);
    Bg_SetPriority(BG_LAYER_MAIN_2, sBg2PictureLift.bg2Priority);
    sBg2PictureLift.active = TRUE;
    BattleStage_SetBg2Lifted(TRUE);

    return TRUE;
}

int BattleAnimSystem_GetBehindMonSpritePriority(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsContest(system) == TRUE || BattleStage_IsVisible() == FALSE) {
        return BattleAnimSystem_GetPokemonSpritePriority(system) + 1;
    }

    // BG0 also holds the arena, which would hide the sprite: in front of BG0 instead
    return Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_0);
}

// Every script frame: the lift ends as soon as BG2 holds anything but the copy
static void BattleAnimSystem_UpdateBg2CopyLift(BattleAnimSystem *system)
{
    if (sBg2CopyLift.pending) {
        if (Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_0) != sBg2CopyLift.oldBg0Priority
            || Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_2) != sBg2CopyLift.oldBg2Priority
            || BattleAnimSystem_Bg2TilemapHash(system) != sBg2CopyLift.tilemapHash) {
            // Something else took BG2 first: today's path
            sBg2CopyLift.pending = FALSE;
            return;
        }

        if (BattleAnimSystem_IsBg2CopyPaletteInVram(system) == FALSE && ++sBg2CopyLift.pendingFrames < BG2_COPY_LIFT_MAX_WAIT) {
            return;
        }

        Bg_SetPriority(BG_LAYER_MAIN_0, sBg2CopyLift.bg0Priority);
        Bg_SetPriority(BG_LAYER_MAIN_2, sBg2CopyLift.bg2Priority);
        sBg2CopyLift.pending = FALSE;
        sBg2CopyLift.active = TRUE;
        BattleStage_SetBg2Lifted(TRUE);
        return;
    }

    if (sBg2CopyLift.active == FALSE) {
        return;
    }

    if (Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_0) != sBg2CopyLift.bg0Priority
        || Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_2) != sBg2CopyLift.bg2Priority) {
        // The script set the priorities itself; leave them
        BattleAnimSystem_DropBg2CopyLift(system, FALSE);
    } else if (BattleAnimSystem_Bg2TilemapHash(system) != sBg2CopyLift.tilemapHash) {
        // An effect picture on BG2: back to the suppression
        BattleAnimSystem_DropBg2CopyLift(system, TRUE);
    }
}

enum HeapID BattleAnimSystem_GetHeapID(BattleAnimSystem *system)
{
    GF_ASSERT(system != NULL);
    return system->heapID;
}

BOOL BattleAnimSystem_Delete(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsActive(system) == FALSE) {
        return FALSE;
    }

    BattleAnimSystem_DropBg2CopyLift(system, TRUE);
    BattleAnimSystem_DropBg2PictureLift(system);

    if (BattleAnimSystem_IsContest(system) == FALSE) {
        BattleStage_ClearGroundHoles();
        BattleStage_Suppress(BATTLE_STAGE_SUPPRESS_BG_SWITCH | BATTLE_STAGE_SUPPRESS_BG2_EFFECT | BATTLE_STAGE_SUPPRESS_WINDOW, FALSE);
        BattleStage_SetGen5PictureStandIn(-1);
        BattleStage_ClearCurtain();
        BattleStage_EndStatEffect();
        BattleStage_SetMoveAnimActive(FALSE);
        BattleStage_SetInMoveAnim(FALSE);
        BattleStage_SetBackdropShake(0, 0);
        BattleStage_SetBackdropFade(0, 0);
        BattleStage_SetBackdropGrayscale(FALSE);
    }

    sStageBackdropShakeOk = FALSE;
    // fx_lighting hook: battle is over, drop every light and the rim.
    FxLighting_Clear();

    for (int i = 0; i < BATTLE_ANIM_SYSTEM_ARC_COUNT; i++) {
        NARC_dtor(system->arcs[i]);
    }

    if (sCopySystem == system) {
        sCopySystem = NULL;
    }
    if (sEffectSystem == system) {
        sEffectSystem = NULL;
    }

    Heap_Free(system->context);
    Heap_Free(system);

    return TRUE;
}

BOOL BattleAnimSystem_StartMove(BattleAnimSystem *system, MoveAnimation *moveAnim, u16 move, BattleAnimBattlerContext *battlerContext)
{
    int i;

    BattleAnimSystem_SetDefaultAlphaBlending();

    if (BattleAnimSystem_IsActive(system) == FALSE) {
        return FALSE;
    }

    sCopySystem = system;
    memset(sCopyBattlers, -1, sizeof(sCopyBattlers));

    for (i = 0; i < MAX_PARTICLE_SYSTEMS; i++) {
        system->cameraProjections[i] = CAMERA_PROJECTION_ORTHOGRAPHIC;
        system->particleSystemCameraFlip[i] = 0;
    }

    for (i = 0; i < BATTLE_ANIM_SCRIPT_VAR_COUNT; i++) {
        system->scriptVars[i] = 0;
    }

    for (i = 0; i < BATTLE_ANIM_SCRIPT_MAX_NESTED_LOOPS; i++) {
        system->loopStack[i].isActive = FALSE;
        system->loopStack[i].startPos = NULL;
        system->loopStack[i].curIteration = 0;
        system->loopStack[i].maxIterations = 0;
    }

    system->context->command = moveAnim->command;
    system->context->unk_01 = moveAnim->unk_01;
    system->context->move = moveAnim->move;
    system->context->damage = moveAnim->damage;
    system->context->power = moveAnim->power;
    system->context->friendship = moveAnim->friendship;
    system->context->fieldConditions = moveAnim->fieldConditions;
    system->context->effectChance = moveAnim->effectChance;
    system->context->terrain = moveAnim->terrain;
    system->context->attacker = moveAnim->attacker;
    system->context->defender = moveAnim->defender;
    system->context->isTransformed = moveAnim->isTransformed;
    system->context->spriteSystem = battlerContext->spriteSystem;

    GF_ASSERT(battlerContext->spriteSystem != NULL);

    system->bgConfig = battlerContext->bgConfig;
    system->paletteData = battlerContext->paletteData;
    system->context->battleType = battlerContext->battleType;

    for (i = 0; i < MAX_BATTLERS; i++) {
        system->context->pokemonSpriteData[i] = battlerContext->pokemonSpriteData[i];
        system->context->battlerTypes[i] = battlerContext->battlerTypes[i];
        system->context->battlerSprites[i] = battlerContext->pokemonSprites[i];
        system->context->battlerSpecies[i] = battlerContext->battlerSpecies[i];
        system->context->battlerGenders[i] = battlerContext->battlerGenders[i];
        system->context->battlerShinyFlags[i] = battlerContext->battlerShinyFlags[i];
        system->context->battlerForms[i] = battlerContext->battlerForms[i];
        system->context->battlerPersonalities[i] = battlerContext->battlerPersonalities[i];
        system->context->battlerMoveEffects[i] = battlerContext->battlerMoveEffects[i];
    }

    system->battleBgRefs = battlerContext->battleBgRef;
    system->context->chatotCry = battlerContext->chatotCry;
    system->context->bgPaletteBuffer = battlerContext->bgPaletteBuffer;
    system->context->bgTiles = battlerContext->bgTiles;

    int moveID = move;
    if (moveID == MOVE_SECRET_POWER) {
        int terrainMoveTable[] = {
            [TERRAIN_PLAIN] = MOVE_MUD_SLAP,
            [TERRAIN_SAND] = MOVE_MUD_SLAP,
            [TERRAIN_GRASS] = MOVE_NEEDLE_ARM,
            [TERRAIN_PUDDLE] = MOVE_NEEDLE_ARM,
            [TERRAIN_MOUNTAIN] = MOVE_ROCK_THROW,
            [TERRAIN_CAVE] = MOVE_ROCK_THROW,
            [TERRAIN_SNOW] = MOVE_AVALANCHE,
            [TERRAIN_WATER] = MOVE_WATER_PULSE,
            [TERRAIN_ICE] = MOVE_ICE_SHARD,
            [TERRAIN_BUILDING] = MOVE_BODY_SLAM,
            [TERRAIN_GREAT_MARSH] = MOVE_MUD_SHOT,
            [TERRAIN_BRIDGE] = MOVE_GUST,
            [TERRAIN_AARON] = MOVE_BODY_SLAM
        };

        if (system->context->terrain >= TERRAIN_MAX) {
            moveID = MOVE_TRI_ATTACK;
        } else {
            moveID = terrainMoveTable[system->context->terrain];
        }
    }

    if (moveID == MOVE_NONE || moveID > NUM_VALID_MOVES) {
        moveID = MOVE_POUND;
    }

    system->moveArcID = battlerContext->moveArcID;
    system->scriptData = NARC_AllocAndReadWholeMemberByIndexPair(system->moveArcID, moveID, system->heapID);

    if (system->scriptData == NULL) {
        GF_ASSERT(system->scriptData != NULL);
        return FALSE;
    }

    system->scriptPtr = (u32 *)system->scriptData;
    system->bgLayerPriorities[BG_LAYER_MAIN_0] = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_0);
    system->bgLayerPriorities[BG_LAYER_MAIN_1] = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_1);
    system->bgLayerPriorities[BG_LAYER_MAIN_2] = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_2);
    system->bgLayerPriorities[BG_LAYER_MAIN_3] = Bg_GetPriority(system->bgConfig, BG_LAYER_MAIN_3);

    for (i = 0; i < BATTLE_ANIM_SCRIPT_MAX_SPRITES; i++) {
        system->sprites[i] = NULL;
    }

    for (i = 0; i < BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES; i++) {
        system->pokemonSprites[i] = NULL;
        system->usedPokemonSprites[i] = FALSE;
    }

    system->bgAnim = NULL;
    system->stageBgDirty = FALSE;
    sBgRestoreShowsBase = FALSE;
    BattleAnimUtil_ResetBg3LineScrolls();
    sStageBackdropShakeGain = moveID == MOVE_EARTHQUAKE || moveID == MOVE_MAGNITUDE || moveID == MOVE_FISSURE ? 2 : 1;
    system->executeAnimScriptFunc = BattleAnimScript_Execute;
    system->scriptDelay = 0;

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        system->baseBgPalettes = 0x7;
    } else {
        system->baseBgPalettes = 0xFF;
    }

    // Every script starts with the stage camera at home
    if (BattleAnimSystem_IsContest(system) == FALSE) {
        BattleStage_CameraScriptStart();
    }

    system->moveActive = TRUE;

    // fx_lighting hook: start this move's light track.
    FxLighting_StartMove(moveID, moveAnim->attacker, moveAnim->defender);

    return TRUE;
}

BOOL BattleAnimSystem_ExecuteScript(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsActive(system) == FALSE) {
        return FALSE;
    }

    system->executeAnimScriptFunc(system);
    BattleAnimSystem_UpdateBg2CopyLift(system);
    BattleAnimSystem_UpdateStageSuppress(system);
    // fx_lighting hook: advance the move-light flicker / rim state.
    FxLighting_Update();
    return TRUE;
}

BOOL BattleAnimSystem_IsMoveActive(BattleAnimSystem *system)
{
    return system->moveActive == TRUE;
}

BOOL BattleAnimSystem_FreeScriptData(BattleAnimSystem *system)
{
    if (system->scriptData == NULL) {
        GF_ASSERT(system->scriptData);
        return FALSE;
    }

    Heap_Free(system->scriptData);
    return TRUE;
}

BOOL BattleAnimSystem_IsActive(BattleAnimSystem *system)
{
    if (system == NULL) {
        return FALSE;
    }

    return system->isActive == TRUE;
}

SysTask *BattleAnimSystem_StartAnimTaskEx(BattleAnimSystem *system, SysTaskFunc func, void *param, u32 priority)
{
    return BattleAnimSystem_StartTask(BATTLE_ANIM_TASK_KIND_EFFECT, system, func, param, priority);
}

SysTask *BattleAnimSystem_StartAnimTask(BattleAnimSystem *system, SysTaskFunc func, void *param)
{
    return BattleAnimSystem_StartTask(BATTLE_ANIM_TASK_KIND_EFFECT, system, func, param, 1100);
}

SysTask *BattleAnimSystem_StartSoundTask(BattleAnimSystem *system, SysTaskFunc func, void *param, u32 priority)
{
    return BattleAnimSystem_StartTask(BATTLE_ANIM_TASK_KIND_SOUND, system, func, param, priority);
}

void BattleAnimSystem_EndAnimTask(BattleAnimSystem *system, SysTask *task)
{
    BattleAnimSystem_EndTask(BATTLE_ANIM_TASK_KIND_EFFECT, system, task);
}

void BattleAnimSystem_EndSoundTask(BattleAnimSystem *system, SysTask *task)
{
    BattleAnimSystem_EndTask(BATTLE_ANIM_TASK_KIND_SOUND, system, task);
}

u16 BattleAnimSystem_GetAttacker(BattleAnimSystem *system)
{
    return system->context->attacker;
}

u16 BattleAnimSystem_GetDefender(BattleAnimSystem *system)
{
    return system->context->defender;
}

ParticleSystem *BattleAnimSystem_GetCurrentParticleSystem(BattleAnimSystem *system)
{
    return system->context->particleSystems[system->context->currentParticleSystem];
}

ParticleSystem *BattleAnimSystem_GetParticleSystem(BattleAnimSystem *system, int index)
{
    return system->context->particleSystems[index];
}

SPLEmitter *BattleAnimSystem_GetEmitter(BattleAnimSystem *system, int index)
{
    return system->context->emitters[index];
}

BgConfig *BattleAnimSystem_GetBgConfig(BattleAnimSystem *system)
{
    return system->bgConfig;
}

s32 BattleAnimSystem_GetScriptVar(BattleAnimSystem *system, int id)
{
    GF_ASSERT(id < BATTLE_ANIM_SCRIPT_VAR_COUNT);
    return system->scriptVars[id];
}

ManagedSprite *BattleAnimSystem_GetSprite(BattleAnimSystem *system, int index)
{
    GF_ASSERT(index < BATTLE_ANIM_SCRIPT_MAX_SPRITES);
    GF_ASSERT(system != NULL);
    GF_ASSERT(system->sprites[index] != NULL);

    return system->sprites[index];
}

ManagedSprite *BattleAnimSystem_GetPokemonSprite(BattleAnimSystem *system, int index)
{
    GF_ASSERT(index < BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES);
    GF_ASSERT(system != NULL);
    GF_ASSERT(system->pokemonSprites[index] != NULL);

    return system->pokemonSprites[index];
}

SpriteManager *BattleAnimSystem_GetPokemonSpriteManager(BattleAnimSystem *system)
{
    GF_ASSERT(system != NULL);
    return system->pokemonSpriteManager;
}

void BattleAnimSystem_DrawPokemonSprites(SpriteManager *manager)
{
    BattleAnimSystem *system = sCopySystem;

    if (system != NULL && manager != NULL && manager == system->pokemonSpriteManager && BattleAnimSystem_IsContest(system) == FALSE) {
        BattleStage_DrawAnimSpriteManager(manager, system->pokemonSprites, sCopyBattlers, sCopyAnchors, BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES);
        return;
    }

    SpriteSystem_DrawSprites(manager);
}

BOOL BattleAnimSystem_DrawEffectSprites(SpriteManager *manager)
{
    BattleAnimSystem *system = sEffectSystem;

    if (system == NULL || manager == NULL || BattleAnimSystem_IsContest(system) == TRUE || !SIM_Battle3D_Gen5Enabled()) {
        return FALSE;
    }

    for (int i = 0; i < BATTLE_ANIM_SCRIPT_MAX_SPRITE_MANAGERS; i++) {
        if (system->spriteManagers[i] == manager) {
            BattleStage_DrawEffectSpriteManager(manager);
            return TRUE;
        }
    }

    return FALSE;
}

int BattleAnimSystem_DebugGetPokemonSpriteCopies(ManagedSprite **sprites, s8 *battlers, s16 (*anchors)[2], int max)
{
    BattleAnimSystem *system = sCopySystem;
    int i, n;

    if (system == NULL || system->pokemonSpriteManager == NULL || BattleAnimSystem_IsContest(system)) {
        return 0;
    }

    n = max < BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES ? max : BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES;
    for (i = 0; i < n; i++) {
        sprites[i] = system->pokemonSprites[i];
        battlers[i] = sCopyBattlers[i];
        anchors[i][0] = sCopyAnchors[i][0];
        anchors[i][1] = sCopyAnchors[i][1];
    }
    return n;
}

SpriteManager *BattleAnimSystem_GetPrimarySpriteManager(BattleAnimSystem *system)
{
    return system->spriteManagers[0];
}

SpriteSystem *BattleAnimSystem_GetSpriteSystem(BattleAnimSystem *system)
{
    return system->context->spriteSystem;
}

static BOOL (*const sBattleAnimSoundFuncs[BATTLE_ANIM_SOUND_TASK_COUNT])(BattleAnimSoundContext *) = {
    [BATTLE_ANIM_SOUND_TASK_NONE] = BattleAnimSoundFunc_None,
    [BATTLE_ANIM_SOUND_TASK_PAN] = BattleAnimSoundFunc_Pan,
    [BATTLE_ANIM_SOUND_TASK_PAN_2] = BattleAnimSoundFunc_Pan2,
    [BATTLE_ANIM_SOUND_TASK_PAN_3] = BattleAnimSoundFunc_Pan3,
    [BATTLE_ANIM_SOUND_TASK_REPEAT] = BattleAnimSoundFunc_Repeat,
    [BATTLE_ANIM_SOUND_TASK_DELAY] = BattleAnimSoundFunc_Delay
};

static BattleAnimSoundContext *BattleAnimSystem_CreateSoundContext(BattleAnimSystem *system)
{
    BattleAnimSoundContext *ctx = Heap_Alloc(system->heapID, sizeof(BattleAnimSoundContext));
    if (ctx == NULL) {
        GF_ASSERT(FALSE);
        return NULL;
    }

    memset(ctx, 0, sizeof(BattleAnimSoundContext));
    system->activeSoundTasks++;

    return ctx;
}

static void BattleAnimSystem_StartSoundTaskInternal(BattleAnimSystem *system, BattleAnimSoundContext *ctx)
{
    ctx->system = system;
    SysTask_Start(BattleAnimSound_Task, ctx, 1100);
}

static void BattleAnimSound_Task(SysTask *task, void *param)
{
    BattleAnimSoundContext *ctx = param;

    BOOL result = sBattleAnimSoundFuncs[ctx->type](ctx);
    if (result == FALSE) {
        if (ctx->system->activeSoundTasks != 0) {
            ctx->system->activeSoundTasks--;
        }

        Heap_Free(ctx);
        SysTask_Done(task);
    }
}

static BOOL BattleAnimSoundFunc_None(BattleAnimSoundContext *ctx)
{
    return FALSE;
}

static BOOL BattleAnimSoundFunc_Pan(BattleAnimSoundContext *ctx)
{
    if (ctx->tickCount++ < ctx->applyInterval) {
        return TRUE;
    }

    BOOL isActive = TRUE;

    ctx->tickCount = 0;
    ctx->curPan += ctx->panStep;

    if (ctx->panStep == 0) {
        isActive = FALSE;
    } else if (ctx->startPan < ctx->endPan) {
        if (ctx->curPan >= ctx->endPan) {
            isActive = FALSE;
        }
    } else {
        if (ctx->curPan <= ctx->endPan) {
            isActive = FALSE;
        }
    }

    Sound_PanAllEffects(ctx->curPan);

    if (!Sound_IsEffectPlaying(ctx->effectID)) {
        return FALSE;
    }

    return isActive;
}

static BOOL BattleAnimSoundFunc_Pan2(BattleAnimSoundContext *ctx)
{
    return BattleAnimSoundFunc_Pan(ctx);
}

static BOOL BattleAnimSoundFunc_Pan3(BattleAnimSoundContext *ctx)
{
    return BattleAnimSoundFunc_Pan(ctx);
}

static BOOL BattleAnimSoundFunc_Repeat(BattleAnimSoundContext *ctx)
{
    if (ctx->tickCount++ < ctx->applyInterval) {
        return TRUE;
    }

    BOOL isActive = TRUE;

    ctx->tickCount = 0;
    ctx->repeatCount--;

    Sound_PlayEffect(ctx->effectID);
    Sound_PanEffect(ctx->effectID, SOUND_PLAYBACK_TRACK_ALL, ctx->curPan);

    if (ctx->repeatCount == 0) {
        isActive = FALSE;
    }

    return isActive;
}

static BOOL BattleAnimSoundFunc_Delay(BattleAnimSoundContext *ctx)
{
    BOOL isActive = TRUE;

    if ((ctx->applyInterval--) == 0) {
        Sound_PlayEffect(ctx->effectID);
        Sound_PanEffect(ctx->effectID, SOUND_PLAYBACK_TRACK_ALL, ctx->curPan);

        isActive = FALSE;
    }

    return isActive;
}

static const BattleAnimScriptCmd sBattleAnimScriptCmdTable[] = {
#include "data/scripts/btlanimcmd.h"
};

void BattleAnimSystem_SetDefaultAlphaBlending(void)
{
    G2_SetBlendAlpha(GX_BLEND_PLANEMASK_NONE, BATTLE_BG_BLENDMASK_ALL | GX_BLEND_PLANEMASK_OBJ | GX_BLEND_PLANEMASK_BD, 8, 8);
}

static inline void BattleAnimScript_Next(BattleAnimSystem *system)
{
    system->scriptPtr += 1;
}

static inline void BattleAnimScript_JumpTo(BattleAnimSystem *system, u32 *dst)
{
    system->scriptPtr = dst;
}

static inline void BattleAnimScript_JumpBy(BattleAnimSystem *system, u32 offset)
{
    system->scriptPtr += offset;
}

static inline int BattleAnimScript_ReadWord(u32 *scriptPtr)
{
    return *scriptPtr;
}

static void BattleAnimScriptCmd_WaitForLRX(BattleAnimSystem *system)
{
    system->scriptDelay = 1;

    if (gSystem.heldKeys & PAD_BUTTON_L) {
        if (gSystem.heldKeys & PAD_BUTTON_R) {
            if (gSystem.pressedKeys & PAD_BUTTON_X) {
                BattleAnimScript_Next(system);
                system->scriptDelay = 0;
            }
        }
    }
}

// The stage camera commands (docs/living_battle_stage/camera.md). Contests have no stage,
// so there they only step over their arguments.
static void BattleAnimScriptCmd_StageCameraMove(BattleAnimSystem *system)
{
    int focus, distancePct, yawDeg, pitchDeg, frames;

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        BattleAnimScript_JumpBy(system, 1 + 5);
        return;
    }

    BattleAnimScript_Next(system);
    focus = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    distancePct = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    yawDeg = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    pitchDeg = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    frames = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattleStage_CameraMove(focus, BattleAnimSystem_GetAttacker(system), BattleAnimSystem_GetDefender(system), distancePct, yawDeg, pitchDeg, frames);
}

static void BattleAnimScriptCmd_StageCameraOrbit(BattleAnimSystem *system)
{
    int yawDeltaDeg, frames;

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        BattleAnimScript_JumpBy(system, 1 + 2);
        return;
    }

    BattleAnimScript_Next(system);
    yawDeltaDeg = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    frames = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattleStage_CameraOrbit(yawDeltaDeg, frames);
}

static void BattleAnimScriptCmd_StageCameraShake(BattleAnimSystem *system)
{
    int amplitudePx, frames;

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        BattleAnimScript_JumpBy(system, 1 + 2);
        return;
    }

    BattleAnimScript_Next(system);
    amplitudePx = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    frames = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattleStage_CameraShake(amplitudePx, frames);
}

static void BattleAnimScriptCmd_StageCameraHome(BattleAnimSystem *system)
{
    int frames;

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        BattleAnimScript_JumpBy(system, 1 + 1);
        return;
    }

    BattleAnimScript_Next(system);
    frames = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattleStage_CameraHome(frames);
}

static void BattleAnimScriptCmd_StageCameraWait(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsContest(system) == TRUE || BattleStage_IsCameraMoving() == FALSE) {
        BattleAnimScript_Next(system);
        system->scriptDelay = 0;
        return;
    }

    system->scriptDelay = 1;
}

static void BattleAnimScriptCmd_StageHealthbars(BattleAnimSystem *system)
{
    int visible;

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        BattleAnimScript_JumpBy(system, 1 + 1);
        return;
    }

    BattleAnimScript_Next(system);
    visible = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    BattleStage_ScriptHealthbars(visible);
}

static void BattleAnimScriptCmd_StageCameraZoom(BattleAnimSystem *system)
{
    int fovDeg, frames;

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        BattleAnimScript_JumpBy(system, 1 + 2);
        return;
    }

    BattleAnimScript_Next(system);
    fovDeg = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    frames = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattleStage_CameraZoom(fovDeg, frames);
}

static void BattleAnimScriptCmd_Delay(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    system->scriptDelay = (u8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    system->executeAnimScriptFunc = BattleAnimScript_WaitForDelay;
}

static void BattleAnimScriptCmd_WaitForAnimTasks(BattleAnimSystem *system)
{
    if (system->activeAnimTasks == 0) {
        BattleAnimScript_Next(system);
        system->scriptDelay = 0;
    } else {
        system->scriptDelay = 1;
    }
}

static void BattleAnimScriptCmd_SetVar(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);
    u32 id = (u32)BattleAnimScript_ReadWord(system->scriptPtr);

    BattleAnimScript_Next(system);
    u32 value = (u32)BattleAnimScript_ReadWord(system->scriptPtr);

    BattleAnimScript_Next(system);

    if (id < BATTLE_ANIM_SCRIPT_VAR_COUNT) {
        system->scriptVars[id] = value;
    }
}

static void BattleAnimScriptCmd_ResetVars(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    for (int i = 0; i < BATTLE_ANIM_SCRIPT_VAR_COUNT; i++) {
        system->scriptVars[i] = 0;
    }
}

int BattleAnimSystem_GetMoveInfo(BattleAnimSystem *system, enum BattleAnimMoveInfoType info)
{
    switch (info) {
    case BATTLE_ANIM_MOVE_INFO_DAMAGE:
        return system->context->damage;
    case BATTLE_ANIM_MOVE_INFO_POWER:
        return system->context->power;
    case BATTLE_ANIM_MOVE_INFO_FRIENDSHIP:
        return system->context->friendship;
    case BATTLE_ANIM_MOVE_INFO_FIELD_CONDITIONS:
        return system->context->fieldConditions;
    case BATTLE_ANIM_MOVE_INFO_EFFECT_CHANCE:
        return system->context->effectChance;
    case BATTLE_ANIM_MOVE_INFO_TERRAIN:
        return system->context->terrain;
    default:
        return 0;
    }
}

void BattlerSpriteContext_InitFromSystem(BattleAnimSystem *system, BattlerSpriteContext *battlerSpriteCtx, int animParticipantMode)
{
    for (int battler = BATTLER_PLAYER_1; battler < MAX_BATTLERS; battler++) {
        battlerSpriteCtx->pokemonSpriteData[battler] = system->context->pokemonSpriteData[battler];
        battlerSpriteCtx->sprites[battler] = system->context->battlerSprites[battler];
        battlerSpriteCtx->species[battler] = system->context->battlerSpecies[battler];
        battlerSpriteCtx->genders[battler] = system->context->battlerGenders[battler];
        battlerSpriteCtx->shinyFlags[battler] = system->context->battlerShinyFlags[battler];
        battlerSpriteCtx->forms[battler] = system->context->battlerForms[battler];
        battlerSpriteCtx->personalities[battler] = system->context->battlerPersonalities[battler];
        battlerSpriteCtx->types[battler] = system->context->battlerTypes[battler];
    }

    switch (animParticipantMode) {
    case 0:
        battlerSpriteCtx->targetBattler = system->context->attacker;
        battlerSpriteCtx->sourceBattler = system->context->defender;
        break;
    case 1:
        battlerSpriteCtx->targetBattler = system->context->attacker;
        battlerSpriteCtx->sourceBattler = system->context->attacker;
        break;
    case 2:
        battlerSpriteCtx->targetBattler = system->context->attacker;
        battlerSpriteCtx->sourceBattler = system->context->attacker;
        break;
    case 3:
        battlerSpriteCtx->targetBattler = system->context->attacker;
        battlerSpriteCtx->sourceBattler = system->context->attacker;
        break;
    default:
        GF_ASSERT(FALSE);
        break;
    }
}

static void BattleAnimScriptCmd_StartBattlerSlideIn(BattleAnimSystem *system)
{
    int animParticipantMode;
    BattlerSpriteContext battlerSpriteCtx;

    BattleAnimScript_Next(system);
    animParticipantMode = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattlerSpriteContext_InitFromSystem(system, &battlerSpriteCtx, animParticipantMode);

    if (animParticipantMode == 2) {
        ov12_02238390(&battlerSpriteCtx, system->heapID);
    } else if (animParticipantMode == 3) {
        ov12_022380CC(&battlerSpriteCtx, system->heapID);
    } else {
        ov12_022380BC(&battlerSpriteCtx, system->heapID);
    }
}

static void BattleAnimScriptCmd_StartBattlerSlideOut(BattleAnimSystem *system)
{
    int animParticipantMode;
    BattlerSpriteContext battlerSpriteCtx;

    BattleAnimScript_Next(system);
    animParticipantMode = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattlerSpriteContext_InitFromSystem(system, &battlerSpriteCtx, animParticipantMode);
    ov12_022382BC(&battlerSpriteCtx, system->heapID);
}

static void BattleAnimScriptCmd_BeginLoop(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    for (int i = 0; i < BATTLE_ANIM_SCRIPT_MAX_NESTED_LOOPS; i++) {
        if (system->loopStack[i].isActive == TRUE) {
            continue;
        }

        system->loopStack[i].isActive = TRUE;
        system->loopStack[i].curIteration = 0;
        system->loopStack[i].maxIterations = (u8)BattleAnimScript_ReadWord(system->scriptPtr);
        BattleAnimScript_Next(system);
        system->loopStack[i].startPos = system->scriptPtr;

        return;
    }
}

static void BattleAnimScriptCmd_EndLoop(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    for (int i = BATTLE_ANIM_SCRIPT_MAX_NESTED_LOOPS - 1; i >= 0; i--) {
        if (system->loopStack[i].isActive == FALSE) {
            continue;
        }

        system->loopStack[i].curIteration++;

        if (system->loopStack[i].curIteration == system->loopStack[i].maxIterations) {
            system->loopStack[i].isActive = FALSE;
        } else {
            system->scriptPtr = system->loopStack[i].startPos;
        }

        return;
    }
}

static void BattleAnimScriptCmd_End(BattleAnimSystem *system)
{
    int i;
    int totalEmitters = 0;

    if (system->endDelayFrames < 1) {
        system->scriptDelay = 1;
        system->endDelayFrames++;
        return;
    }

    for (i = 0; i < MAX_PARTICLE_SYSTEMS; i++) {
        if (system->context->particleSystems[i]) {
            totalEmitters += ParticleSystem_GetActiveEmitterCount(system->context->particleSystems[i]);
        }
    }

    if (totalEmitters != 0 || system->activeAnimTasks != 0 || system->activeSoundTasks != 0) {
        system->scriptDelay = 1;
        system->soundEffectWaitTimer = 0;
        return;
    }

    if (Sound_IsAnyEffectPlaying()) {
        system->soundEffectWaitTimer++;

        // If sound effects are still playing after 3 seconds, continue anyway
        if (system->soundEffectWaitTimer > BATTLE_ANIM_SCRIPT_MAX_SFX_WAIT_FRAMES) {
            system->soundEffectWaitTimer = 0;
            system->scriptDelay = 0;
        } else {
            system->scriptDelay = 1;
            return;
        }
    }

    system->soundEffectWaitTimer = 0;
    system->endDelayFrames = 0;

    for (i = 0; i < BATTLE_ANIM_SCRIPT_MAX_CALL_STACK_DEPTH; i++) {
        system->callStack[i] = NULL;
    }

    for (i = 0; i < BATTLE_ANIM_SCRIPT_MAX_NESTED_LOOPS; i++) {
        system->loopStack[i].startPos = NULL;
        system->loopStack[i].curIteration = 0;
        system->loopStack[i].maxIterations = 0;
        system->loopStack[i].isActive = FALSE;
    }

    for (i = 0; i < BATTLE_ANIM_SCRIPT_MAX_SPRITE_MANAGERS; i++) {
        if (system->spriteManagers[i] != NULL) {
            SpriteSystem_FreeResourcesAndManager(system->context->spriteSystem, system->spriteManagers[i]);
        }

        system->spriteManagers[i] = NULL;
    }

    for (i = 0; i < BATTLE_ANIM_TRACKING_TASK_COUNT; i++) {
        BattleAnimSystem_CancelTrackingTask(system, i);
    }

    for (i = 0; i < MAX_PARTICLE_SYSTEMS; i++) {
        if (system->context->particleSystems[i]) {
            BattleParticleUtil_FreeParticleSystem(system->context->particleSystems[i]);
            system->context->particleSystems[i] = NULL;
        }
    }

    if (system->bgAnim != NULL) {
        system->bgAnim = NULL;
    }

    if (BattleAnimSystem_IsContest(system) == FALSE) {
        Battle_SetDefaultBlend();

        Bg_ClearTilesRange(BattleAnimSystem_GetBgLayer(system, 1), 0x4000, 0, BattleAnimSystem_GetHeapID(system));
        Bg_ClearTilemap(BattleAnimSystem_GetBgConfig(system), BattleAnimSystem_GetBgLayer(system, 1));
        Bg_ToggleLayer(BG_LAYER_MAIN_2, TRUE);
        // A Fake Out curtain cut short
        BattleStage_ClearCurtain();
        // A stat change drawn on the stage sprite, should its task outlive the script
        BattleStage_EndStatEffect();
        BattleStage_SetGen5PictureStandIn(-1);
    } else {
        ov17_022413D8();
    }

    BattleAnimSystem_DropBg2CopyLift(system, TRUE);
    BattleAnimSystem_DropBg2PictureLift(system);

    // Chunk 6 (moves.md, D): Dig's hole is gone by the end of either of its scripts
    if (BattleAnimSystem_IsContest(system) == FALSE) {
        BattleStage_ClearGroundHoles();
    }

    Bg_SetPriority(BG_LAYER_MAIN_0, system->bgLayerPriorities[BG_LAYER_MAIN_0]);
    Bg_SetPriority(BG_LAYER_MAIN_1, system->bgLayerPriorities[BG_LAYER_MAIN_1]);
    Bg_SetPriority(BG_LAYER_MAIN_2, system->bgLayerPriorities[BG_LAYER_MAIN_2]);
    Bg_SetPriority(BG_LAYER_MAIN_3, system->bgLayerPriorities[BG_LAYER_MAIN_3]);

    Bg_SetOffset(system->bgConfig, BG_LAYER_MAIN_2, BG_OFFSET_UPDATE_SET_X, 0);
    Bg_SetOffset(system->bgConfig, BG_LAYER_MAIN_2, BG_OFFSET_UPDATE_SET_Y, 0);
    Bg_SetOffset(system->bgConfig, BG_LAYER_MAIN_3, BG_OFFSET_UPDATE_SET_X, 0);
    Bg_SetOffset(system->bgConfig, BG_LAYER_MAIN_3, BG_OFFSET_UPDATE_SET_Y, 0);

    system->moveActive = FALSE;
    // fx_lighting hook: drop the move lights, keep the rim.
    FxLighting_EndMove();
}

static void BattleAnimScriptCmd_CreateEmitter(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u32 psIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    u32 resourceID = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    u32 callbackID = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    system->context->currentParticleSystem = psIndex;

    if (system->particleSystemCameraFlip[psIndex] != 0) {
        VecFx32 v3;

        ParticleSystem_GetCameraUp(system->context->particleSystems[psIndex], &v3);
        v3.y *= -1;
        ParticleSystem_SetCameraUp(system->context->particleSystems[psIndex], &v3);
    }

    ParticleSystem_SetCameraProjection(system->context->particleSystems[psIndex], system->cameraProjections[psIndex]);

    system->context->emitters[0] = BattleParticleUtil_CreateEmitter(system->context->particleSystems[psIndex], resourceID, callbackID, system);
}

static void BattleAnimScriptCmd_CreateEmitterEx(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u32 psIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    u32 emitterIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    u32 resourceID = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    u32 callbackID = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    system->context->currentParticleSystem = psIndex;

    if (system->particleSystemCameraFlip[psIndex] != 0) {
        VecFx32 v4;

        ParticleSystem_GetCameraUp(system->context->particleSystems[psIndex], &v4);
        v4.y *= -1;
        ParticleSystem_SetCameraUp(system->context->particleSystems[psIndex], &v4);
    }

    ParticleSystem_SetCameraProjection(system->context->particleSystems[psIndex], system->cameraProjections[psIndex]);

    system->context->emitters[emitterIndex] = BattleParticleUtil_CreateEmitter(system->context->particleSystems[psIndex], resourceID, callbackID, system);
}

#define _ 0xFF
static int BattleAnimSystem_GetParticleResIdxForMove(BattleAnimSystem *system)
{
    // For the meaning of these values, see enum BattleAnimParticleResource
    int indexTable[6][6] = {
        /* Atk/Def P1 E1 P1 E1 P2 E2 */
        /* P1 */ { _, 1, _, _, _, _ },
        /* E1 */ { 4, _, _, _, _, _ },
        /* P1 */ { _, _, _, 3, _, 1 },
        /* E1 */ { _, _, 6, _, 4, _ },
        /* P2 */ { _, _, _, 1, _, 2 },
        /* E2 */ { _, _, 4, _, 5, _ }
    };

    int attacker = BattleAnimSystem_GetAttacker(system);
    int defender = BattleAnimSystem_GetDefender(system);
    int attackerType = BattleAnimUtil_GetBattlerType(system, attacker);
    int defenderType = BattleAnimUtil_GetBattlerType(system, defender);
    int index = indexTable[attackerType][defenderType];

    GF_ASSERT(index != 0xFF);

    return index - 1;
}

static int BattleAnimSystem_GetParticleResIdxForFriendlyFire(BattleAnimSystem *system)
{
    int indexTable[6][6] = {
        /* Atk/Def P1 E1 P1 E1 P2 E2 */
        /* P1 */ { _, _, _, _, _, _ },
        /* E1 */ { _, _, _, _, _, _ },
        /* P1 */ { _, _, _, _, 0, _ },
        /* E1 */ { _, _, _, _, _, 1 },
        /* P2 */ { _, _, 1, _, _, _ },
        /* E2 */ { _, _, _, 0, _, _ }
    };

    int attacker = BattleAnimSystem_GetAttacker(system);
    int defender = BattleAnimSystem_GetDefender(system);
    int attackerType = BattleAnimUtil_GetBattlerType(system, attacker);
    int defenderType = BattleAnimUtil_GetBattlerType(system, defender);
    int index = indexTable[attackerType][defenderType];

    GF_ASSERT(index != 0xFF);

    return index;
}
#undef _

static void BattleAnimScriptCmd_CreateEmitterForMove(BattleAnimSystem *system)
{
    u32 resourceTable[PARTICLE_RESOURCE_COUNT];

    BattleAnimScript_Next(system);

    u32 psIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    for (int i = 0; i < PARTICLE_RESOURCE_COUNT; i++) {
        resourceTable[i] = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
        BattleAnimScript_Next(system);
    }

    u32 callbackID = (u32)BattleAnimScript_ReadWord(system->scriptPtr);

    BattleAnimScript_Next(system);
    system->context->currentParticleSystem = psIndex;

    if (system->particleSystemCameraFlip[psIndex] != 0) {
        VecFx32 up;

        ParticleSystem_GetCameraUp(system->context->particleSystems[psIndex], &up);
        up.y *= -1;
        ParticleSystem_SetCameraUp(system->context->particleSystems[psIndex], &up);
    }

    int resIdx = BattleAnimSystem_GetParticleResIdxForMove(system);
    u32 resID = resourceTable[resIdx];

    ParticleSystem_SetCameraProjection(system->context->particleSystems[psIndex], system->cameraProjections[psIndex]);
    system->context->emitters[0] = BattleParticleUtil_CreateEmitter(system->context->particleSystems[psIndex], resID, callbackID, system);
}

static void BattleAnimScriptCmd_CreateEmitterForFriendlyFire(BattleAnimSystem *system)
{
    u32 resourceTable[4];

    BattleAnimScript_Next(system);
    u32 psIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    for (int i = 0; i < 4; i++) {
        resourceTable[i] = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
        BattleAnimScript_Next(system);
    }

    u32 callbackID = (u32)BattleAnimScript_ReadWord(system->scriptPtr);

    BattleAnimScript_Next(system);
    system->context->currentParticleSystem = psIndex;

    if (system->particleSystemCameraFlip[psIndex] != 0) {
        VecFx32 up;

        ParticleSystem_GetCameraUp(system->context->particleSystems[psIndex], &up);
        up.y *= -1;
        ParticleSystem_SetCameraUp(system->context->particleSystems[psIndex], &up);
    }

    int resIdx = BattleAnimSystem_GetParticleResIdxForFriendlyFire(system);
    u32 resID = resourceTable[resIdx];

    ParticleSystem_SetCameraProjection(system->context->particleSystems[psIndex], system->cameraProjections[psIndex]);
    system->context->emitters[0] = BattleParticleUtil_CreateEmitter(system->context->particleSystems[psIndex], resID, callbackID, system);
}

static void BattleAnimScriptCmd_WaitForAllEmitters(BattleAnimSystem *system)
{
    int activeEmitters = 0;
    for (int i = 0; i < MAX_PARTICLE_SYSTEMS; i++) {
        if (system->context->particleSystems[i] == NULL) {
            continue;
        }

        activeEmitters += ParticleSystem_GetActiveEmitterCount(system->context->particleSystems[i]);
    }

    if (activeEmitters == 0) {
        BattleAnimScript_Next(system);
        system->scriptDelay = 0;
    } else {
        system->scriptDelay = 1;
    }
}

static void BattleAnimScriptCmd_LoadParticleSystem(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u32 psIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    GF_ASSERT(system->context->particleSystems[psIndex] == NULL);

    u32 memberIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    system->context->particleSystems[psIndex] = BattleParticleUtil_CreateParticleSystem(system->heapID, memberIndex, FALSE);
    system->scriptDelay = 2; // Allow the resource upload to complete
    system->executeAnimScriptFunc = BattleAnimScript_WaitForDelay;
}

static void BattleAnimScriptCmd_LoadDebugParticleSystem(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u32 psIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    u32 narcID = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    narcID = NARC_INDEX_WAZAEFFECT__PT_DEBUG__DEBUG_PARTICLE;

    GF_ASSERT(system->context->particleSystems[psIndex] == NULL);

    u32 memberIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    system->context->particleSystems[psIndex] = BattleParticleUtil_CreateParticleSystemEx(system->heapID, narcID, memberIndex, FALSE);
    system->scriptDelay = 2; // Allow the resource upload to complete
    system->executeAnimScriptFunc = BattleAnimScript_WaitForDelay;
}

static void BattleAnimScriptCmd_UnloadParticleSystem(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u32 psIndex = (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattleParticleUtil_FreeParticleSystem(system->context->particleSystems[psIndex]);
    system->context->particleSystems[psIndex] = NULL;
}

static void BattleAnimScriptCmd_Call(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    for (int i = 0; i < BATTLE_ANIM_SCRIPT_MAX_CALL_STACK_DEPTH; i++) {
        if (system->callStack[i] != NULL) {
            continue;
        }

        system->callStack[i] = system->scriptPtr + 1;
        BattleAnimScript_JumpBy(system, (u32)BattleAnimScript_ReadWord(system->scriptPtr));

        return;
    }
}

static void BattleAnimScriptCmd_Return(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    for (int i = BATTLE_ANIM_SCRIPT_MAX_CALL_STACK_DEPTH - 1; i >= 0; i--) {
        if (system->callStack[i] == NULL) {
            continue;
        }

        BattleAnimScript_JumpTo(system, system->callStack[i]);
        system->callStack[i] = NULL;

        return;
    }
}

static void BattleAnimScriptCmd_JumpIfEqual(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u32 id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    u32 value = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    if (value == system->scriptVars[id]) {
        BattleAnimScript_JumpTo(system, (u32 *)BattleAnimScript_ReadWord(system->scriptPtr));
    } else {
        BattleAnimScript_Next(system);
    }
}

static void BattleAnimScriptCmd_JumpIfUnk_01(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    if (BattleAnimContext_GetUnk_01(system->context)) {
        BattleAnimScript_JumpTo(system, (u32 *)BattleAnimScript_ReadWord(system->scriptPtr));
    } else {
        BattleAnimScript_Next(system);
    }
}

static void BattleAnimScriptCmd_CallFunc(BattleAnimSystem *system)
{
    int i;

    BattleAnimScript_Next(system);

    u32 funcID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattleAnimScriptFunc func = BattleAnimScript_GetFunc(funcID);

    u32 argCount = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    for (i = 0; i < argCount; i++) {
        system->scriptVars[i] = BattleAnimScript_ReadWord(system->scriptPtr);
        BattleAnimScript_Next(system);
    }

    for (; i < BATTLE_ANIM_SCRIPT_VAR_COUNT; i++) {
        system->scriptVars[i] = 0;
    }

    func(system);
}

static void BattleAnimScriptCmd_JumpIfEffectChanceOdd(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    if (system->context->effectChance & 1) {
        BattleAnimScript_Next(system);
    }

    BattleAnimScript_JumpBy(system, (u32)BattleAnimScript_ReadWord(system->scriptPtr));
}

static void BattleAnimScriptCmd_JumpIfBattlerSide(BattleAnimSystem *system)
{
    int battler;
    enum Battler side;

    BattleAnimScript_Next(system);

    battler = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    if (battler == 0) {
        side = BattleAnimUtil_GetBattlerSide(system, system->context->attacker);
    } else {
        side = BattleAnimUtil_GetBattlerSide(system, system->context->defender);
    }

    if (side == BTLSCR_ENEMY) {
        BattleAnimScript_Next(system);
    }

    BattleAnimScript_JumpBy(system, (u32)BattleAnimScript_ReadWord(system->scriptPtr));
}

static void BattleAnimScriptCmd_JumpIfWeather(BattleAnimSystem *system)
{
    int weatherConditions[] = {
        FIELD_CONDITION_RAINING,
        FIELD_CONDITION_SANDSTORM,
        FIELD_CONDITION_SUNNY,
        FIELD_CONDITION_HAILING,
    };

    BattleAnimScript_Next(system);
    int fieldConditions = system->context->fieldConditions;

    if (fieldConditions != 0) {
        BattleAnimScript_Next(system);

        for (int i = 0; i < NELEMS(weatherConditions); i++) {
            if (fieldConditions & weatherConditions[i]) {
                break;
            } else {
                BattleAnimScript_Next(system);
            }
        }
    }

    BattleAnimScript_JumpBy(system, (u32)BattleAnimScript_ReadWord(system->scriptPtr));
}

static void BattleAnimScriptCmd_JumpIfContest(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        BattleAnimScript_JumpBy(system, (u32)BattleAnimScript_ReadWord(system->scriptPtr));
    } else {
        BattleAnimScript_Next(system);
    }
}

static void BattleAnimScriptCmd_JumpIfFriendlyFire(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    enum Battler attackerSide = BattleAnimUtil_GetBattlerSide(system, system->context->attacker);
    enum Battler defenderSide = BattleAnimUtil_GetBattlerSide(system, system->context->defender);

    if (attackerSide == defenderSide) {
        BattleAnimScript_JumpBy(system, (u32)BattleAnimScript_ReadWord(system->scriptPtr));
    } else {
        BattleAnimScript_Next(system);
    }
}

static void BattleAnimScriptCmd_JumpIfEffectChance(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);
    int effectChance = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    if (effectChance == system->context->effectChance) {
        system->scriptPtr += (u32)BattleAnimScript_ReadWord(system->scriptPtr);
    } else {
        BattleAnimScript_Next(system);
    }
}

static void BattleAnimScriptCmd_Jump(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);
    BattleAnimScript_JumpBy(system, (u32)BattleAnimScript_ReadWord(system->scriptPtr));
}

static int BattleAnimSystem_GetBattlerWithRole(BattleAnimSystem *system, int role)
{
    int result;

    switch (role) {
    case BATTLER_ROLE_ATTACKER:
        result = system->context->attacker;
        break;
    case BATTLER_ROLE_DEFENDER:
        result = system->context->defender;
        break;
    case BATTLER_ROLE_ATTACKER_PARTNER:
        result = BattleAnimUtil_GetAlliedBattler(system, system->context->attacker);
        break;
    case BATTLER_ROLE_DEFENDER_PARTNER:
        result = BattleAnimUtil_GetAlliedBattler(system, system->context->defender);
        break;

    case BATTLER_ROLE_PLAYER_1: {
        result = BATTLER_NONE;

        for (int battler = 0; battler < MAX_BATTLERS; battler++) {
            int battlerType = BattleAnimSystem_GetBattlerType(system, battler);
            if (battlerType == BATTLER_TYPE_SOLO_PLAYER || battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                result = battler;
                break;
            }
        }

        if (result == BATTLER_NONE) {
            result = BATTLER_PLAYER_1;
        }
    } break;
    case BATTLER_ROLE_ENEMY_1: {
        result = BATTLER_NONE;

        for (int battler = 0; battler < MAX_BATTLERS; battler++) {
            int battlerType = BattleAnimSystem_GetBattlerType(system, battler);
            if (battlerType == BATTLER_TYPE_SOLO_ENEMY || battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
                result = battler;
                break;
            }
        }

        if (result == BATTLER_NONE) {
            result = BATTLER_PLAYER_1;
        }
    } break;
    case BATTLER_ROLE_PLAYER_2: {
        result = BATTLER_NONE;

        for (int battler = 0; battler < MAX_BATTLERS; battler++) {
            int battlerType = BattleAnimSystem_GetBattlerType(system, battler);
            if (battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_2) {
                result = battler;
                break;
            }
        }

        if (result == BATTLER_NONE) {
            result = BATTLER_PLAYER_1;
        }
    } break;
    case BATTLER_ROLE_ENEMY_2: {
        result = BATTLER_NONE;

        for (int battler = 0; battler < MAX_BATTLERS; battler++) {
            int battlerType = BattleAnimSystem_GetBattlerType(system, battler);
            if (battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_2) {
                result = battler;
                break;
            }
        }

        if (result == BATTLER_NONE) {
            result = BATTLER_PLAYER_1;
        }
    } break;
    }

    return result;
}

static void BattleAnimSystem_SpriteTrackingTaskFunc(SysTask *task, void *param)
{
    SpriteTrackingTask *trackingTask = param;

    if (trackingTask->data.interval != 0) {
        trackingTask->data.frameCount++;

        if (trackingTask->data.frameCount != trackingTask->data.interval) {
            return;
        }

        trackingTask->data.frameCount = 0;
    }

    s16 x = PokemonSprite_GetAttribute(trackingTask->data.sprite, MON_SPRITE_X_CENTER);
    s16 y = PokemonSprite_GetAttribute(trackingTask->data.sprite, MON_SPRITE_Y_CENTER);
    y -= PokemonSprite_GetAttribute(trackingTask->data.sprite, MON_SPRITE_SHADOW_HEIGHT);

    ManagedSprite_SetPositionXY(trackingTask->sprite, x, y);
}

static void BattleAnimSystem_BgTrackingTaskFunc(SysTask *task, void *param)
{
    BgTrackingTask *trackingTask = param;

    if (trackingTask->data.interval != 0) {
        trackingTask->data.frameCount++;

        if (trackingTask->data.frameCount != trackingTask->data.interval) {
            return;
        }

        trackingTask->data.frameCount = 0;
    }

    s16 x = PokemonSprite_GetAttribute(trackingTask->data.sprite, MON_SPRITE_X_CENTER);
    s16 y = PokemonSprite_GetAttribute(trackingTask->data.sprite, MON_SPRITE_Y_CENTER);
    y -= PokemonSprite_GetAttribute(trackingTask->data.sprite, MON_SPRITE_SHADOW_HEIGHT);

    Bg_SetOffset(trackingTask->bg, BG_LAYER_MAIN_2, BG_OFFSET_UPDATE_SET_X, -(x - 40));
    Bg_SetOffset(trackingTask->bg, BG_LAYER_MAIN_2, BG_OFFSET_UPDATE_SET_Y, -(y - 40));
}

void BattleAnimSystem_CancelTrackingTask(BattleAnimSystem *system, enum BattleAnimTrackingTask task)
{
    if (task == BATTLE_ANIM_TRACKING_TASK_BG) {
        if (system->bgTrackingTask != NULL) {
            SysTask_Done(system->bgTrackingTask->task);
            Heap_Free(system->bgTrackingTask);
            system->bgTrackingTask = NULL;
        }
    } else {
        if (system->spriteTrackingTasks[task] != NULL) {
            SysTask_Done(system->spriteTrackingTasks[task]->task);
            Heap_Free(system->spriteTrackingTasks[task]);
            system->spriteTrackingTasks[task] = NULL;
        }
    }
}

static void BattleAnimScriptCmd_Nop0(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_Nop1(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_LoadPokemonSpriteIntoBg(BattleAnimSystem *system)
{
    void *charData = NULL;

    BattleAnimScript_Next(system);

    int battlerRole = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BOOL trackBattler = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int battler = BattleAnimSystem_GetBattlerWithRole(system, battlerRole);
    enum NarcID narcID = system->context->pokemonSpriteData[battler]->narcID;
    int paletteIndex = system->context->pokemonSpriteData[battler]->palette;
    charData = system->context->pokemonSpriteData[battler]->tiles;
    int form = system->context->battlerForms[battler];

    // A streamed battler: the copy takes the pose on screen rather than frame A
    if (BattleAnimSystem_IsContest(system) == FALSE) {
        BattleStage_GetStreamFrameTiles(battler, charData);
    }

    int memberIndex;
    if ((BattleAnimSystem_IsContest(system) == TRUE) && (IsFormSymmetrical(BattleAnimSystem_GetBattlerSpecies(system, battler), form) == TRUE)) {
        memberIndex = 265;
    } else {
        memberIndex = 264;
    }

    u8 *bgTiles = Bg_GetCharPtr(BATTLE_BG_BASE);
    MI_CpuFill8(bgTiles, 0, 10 * 10 * 2 * TILE_SIZE_4BPP);

    Bg_ToggleLayer(BATTLE_BG_BASE, FALSE);
    Bg_LoadTiles(system->bgConfig, BATTLE_BG_BASE, charData, 10 * 10 * ((8 / 2) * 8), 0);
    PaletteData_LoadBufferFromFileStart(
        system->paletteData,
        narcID,
        paletteIndex,
        system->heapID,
        PLTTBUF_MAIN_BG,
        0,
        PLTT_DEST(BATTLE_BG_PALETTE_MON_SPRITE));

    Graphics_LoadTilemapToBgLayerFromOpenNARC(
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_BATT_BG],
        memberIndex,
        system->bgConfig,
        BATTLE_BG_BASE,
        0,
        0,
        FALSE,
        system->heapID);

    if (trackBattler == TRUE) {
        system->bgTrackingTask = Heap_Alloc(system->heapID, sizeof(SpriteTrackingTask));
        system->bgTrackingTask->bg = system->bgConfig;
        system->bgTrackingTask->data.sprite = BattleAnimSystem_GetBattlerSprite(system, battler);
        system->bgTrackingTask->data.frameCount = 0;
        system->bgTrackingTask->data.interval = 0;

        system->bgTrackingTask->task = SysTask_Start(BattleAnimSystem_BgTrackingTaskFunc, system->bgTrackingTask, 0x1001);
    }

    s16 x = PokemonSprite_GetAttribute(BattleAnimSystem_GetBattlerSprite(system, battler), MON_SPRITE_X_CENTER);
    s16 y = PokemonSprite_GetAttribute(BattleAnimSystem_GetBattlerSprite(system, battler), MON_SPRITE_Y_CENTER);
    y -= PokemonSprite_GetAttribute(BattleAnimSystem_GetBattlerSprite(system, battler), MON_SPRITE_SHADOW_HEIGHT);

    Bg_SetOffset(system->bgConfig, BATTLE_BG_BASE, BG_OFFSET_UPDATE_SET_X, -(x - (MON_SPRITE_FRAME_WIDTH / 2)));
    Bg_SetOffset(system->bgConfig, BATTLE_BG_BASE, BG_OFFSET_UPDATE_SET_Y, -(y - (MON_SPRITE_FRAME_HEIGHT / 2)));

    // Gen 5: the picture would sit at the battler's DS place, away from its billboard. It stays
    // hidden and the billboard stands in for it, shown even while the effect hides the sprite.
    if (BattleAnimSystem_IsContest(system) == FALSE && BattleStage_IsBattlerGen5Sprite(NULL, battler)) {
        BattleStage_SetGen5PictureStandIn(battler);
        Bg_SetPriority(BATTLE_BG_BASE, BattleAnimSystem_GetPokemonSpritePriority(system));
        return;
    }

    Bg_ToggleLayer(BATTLE_BG_BASE, TRUE);
    Bg_SetPriority(BATTLE_BG_BASE, BattleAnimSystem_GetPokemonSpritePriority(system));

    // F1 and F2: over the arena, lit like the mesh it replaces
    if (BattleAnimSystem_LiftBg2Copy(system) == TRUE) {
        BattleStage_TintCopyPalette(system->paletteData, PLTTBUF_MAIN_BG, PLTT_DEST(BATTLE_BG_PALETTE_MON_SPRITE), PALETTE_SIZE);
    }
}

static void BattleAnimScriptCmd_RemovePokemonSpriteFromBg(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);
    BattleAnimScript_Next(system);

    u8 *bgTiles = Bg_GetCharPtr(BG_LAYER_MAIN_2);
    MI_CpuFill8(bgTiles, 0, 10 * 10 * 2 * TILE_SIZE_4BPP);

    BattleAnimSystem_CancelTrackingTask(system, BATTLE_ANIM_TRACKING_TASK_BG);
    BattleStage_SetGen5PictureStandIn(-1);

    // F1: the copy is gone. Its tilemap is cleared too, as End would, so the blank tiles
    // don't count as a BG2 effect under the arena once BG2 is back in its place
    if (sBg2CopyLift.active || sBg2CopyLift.pending) {
        BattleAnimSystem_DropBg2CopyLift(system, TRUE);
        Bg_ClearTilemap(system->bgConfig, BG_LAYER_MAIN_2);
    }
}

static void BattleAnimScriptCmd_InitPokemonSpriteManager(BattleAnimSystem *system)
{
    SpriteResourceCapacities caps = {
        BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES,
        BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES,
        BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES,
        BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES,
        0,
        0
    };

    BattleAnimScript_Next(system);
    system->pokemonSpriteManager = SpriteManager_New(system->context->spriteSystem);

    SpriteSystem_InitSprites(system->context->spriteSystem, system->pokemonSpriteManager, BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES);
    SetSubScreenViewRect(SpriteSystem_GetRenderer(system->context->spriteSystem), 0, (192 + 80) << FX32_SHIFT);
    SpriteSystem_InitManagerWithCapacities(system->context->spriteSystem, system->pokemonSpriteManager, &caps);
}

static void BattleAnimScriptCmd_LoadPokemonSpriteDummyResources(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);
    int resID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int resourceIDs[SPRITE_RESOURCE_MAX];
    resourceIDs[SPRITE_RESOURCE_CHAR] = 20001 + resID + (system->context->attacker * 5000);
    resourceIDs[SPRITE_RESOURCE_PLTT] = 20001 + resID + (system->context->attacker * 5000);
    resourceIDs[SPRITE_RESOURCE_CELL] = 20001 + resID + (system->context->attacker * 5000);
    resourceIDs[SPRITE_RESOURCE_ANIM] = 20001 + resID + (system->context->attacker * 5000);
    resourceIDs[SPRITE_RESOURCE_MULTI_CELL] = 0;
    resourceIDs[SPRITE_RESOURCE_MULTI_ANIM] = 0;

    SpriteSystem_LoadCharResObjFromOpenNarc(
        system->context->spriteSystem,
        system->pokemonSpriteManager,
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_BATT_OBJ],
        76,
        FALSE,
        NNS_G2D_VRAM_TYPE_2DMAIN,
        resourceIDs[SPRITE_RESOURCE_PLTT]);

    SpriteSystem_LoadPaletteBufferFromOpenNarc(
        system->paletteData,
        PLTTBUF_MAIN_OBJ,
        system->context->spriteSystem,
        system->pokemonSpriteManager,
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_BATT_OBJ],
        75,
        FALSE,
        1,
        NNS_G2D_VRAM_TYPE_2DMAIN,
        resourceIDs[SPRITE_RESOURCE_PLTT]);

    SpriteSystem_LoadCellResObjFromOpenNarc(
        system->context->spriteSystem,
        system->pokemonSpriteManager,
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_BATT_OBJ],
        77,
        FALSE,
        resourceIDs[SPRITE_RESOURCE_CELL]);

    SpriteSystem_LoadAnimResObjFromOpenNarc(
        system->context->spriteSystem,
        system->pokemonSpriteManager,
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_BATT_OBJ],
        78,
        FALSE,
        resourceIDs[SPRITE_RESOURCE_ANIM]);
}

static void BattleAnimScriptCmd_AddPokemonSprite(BattleAnimSystem *system)
{
    u8 *charData = NULL;
    ManagedSprite *sprite = NULL;

    BattleAnimScript_Next(system);

    int battlerRole = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int trackBattler = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int spriteID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int resID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int resourceIDs[SPRITE_RESOURCE_MAX];
    resourceIDs[SPRITE_RESOURCE_CHAR] = 20001 + resID + (system->context->attacker * 5000);
    resourceIDs[SPRITE_RESOURCE_PLTT] = 20001 + resID + (system->context->attacker * 5000);
    resourceIDs[SPRITE_RESOURCE_CELL] = 20001 + resID + (system->context->attacker * 5000);
    resourceIDs[SPRITE_RESOURCE_ANIM] = 20001 + resID + (system->context->attacker * 5000);
    resourceIDs[SPRITE_RESOURCE_MULTI_CELL] = 0;
    resourceIDs[SPRITE_RESOURCE_MULTI_ANIM] = 0;

    int battler = BattleAnimSystem_GetBattlerWithRole(system, battlerRole);
    enum NarcID narcID = system->context->pokemonSpriteData[battler]->narcID;
    int paletteIndex = system->context->pokemonSpriteData[battler]->palette;
    charData = system->context->pokemonSpriteData[battler]->tiles;
    int battlerForm = system->context->battlerForms[battler];

    // A streamed battler: the copy takes the pose on screen rather than frame A (a Gen 5
    // billboard's whole pose, BattleStage_DrawAnimSpriteManager places it)
    if (BattleAnimSystem_IsContest(system) == FALSE) {
        BattleStage_GetStreamCopyTiles(battler, charData);
    }

    PokemonSprite *battlerSprite = BattleAnimSystem_GetBattlerSprite(system, battler);
    s16 battlerX;
    s16 battlerY;

    if (battlerSprite != NULL) {
        battlerX = PokemonSprite_GetAttribute(battlerSprite, MON_SPRITE_X_CENTER);
        battlerY = PokemonSprite_GetAttribute(battlerSprite, MON_SPRITE_Y_CENTER);
        battlerY -= PokemonSprite_GetAttribute(battlerSprite, MON_SPRITE_SHADOW_HEIGHT);
    }

    SpriteTemplate template;
    template.x = battlerX;
    template.y = battlerY;
    template.z = 0;
    template.animIdx = 0;
    template.priority = 100;
    template.plttIdx = 0;
    template.vramType = NNS_G2D_VRAM_TYPE_2DMAIN;
    template.bgPriority = 1;
    template.vramTransfer = FALSE;

    for (int i = 0; i < SPRITE_RESOURCE_MAX; i++) {
        template.resources[i] = resourceIDs[i];
    }

    sprite = SpriteSystem_NewSprite(system->context->spriteSystem, system->pokemonSpriteManager, &template);

    if (battlerSprite == NULL) {
        ManagedSprite_SetDrawFlag(sprite, FALSE);
    } else {
        int hidden = PokemonSprite_GetAttribute(battlerSprite, MON_SPRITE_HIDE);
        if (hidden == TRUE) {
            ManagedSprite_SetDrawFlag(sprite, FALSE);
        }
    }

    if (BattleAnimSystem_IsContest(system) == TRUE && IsFormSymmetrical(BattleAnimSystem_GetBattlerSpecies(system, battler), battlerForm) == TRUE) {
        ManagedSprite_SetFlipMode(sprite, TRUE);
    }

    if (BattleAnimSystem_GetBattlerSprite(system, battler) != NULL) {
        NNSG2dImageProxy *proxy = Sprite_GetImageProxy(sprite->sprite);
        VramTransfer_Request(
            NNS_GFD_DST_2D_OBJ_CHAR_MAIN,
            proxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN],
            charData,
            10 * 10 * ((8 / 2) * 8));
    }

    if (BattleAnimSystem_GetBattlerSprite(system, battler) != NULL) {
        NNSG2dImagePaletteProxy *proxy = Sprite_GetPaletteProxy(sprite->sprite);
        int offset = PlttTransfer_GetPlttOffset(proxy, NNS_G2D_VRAM_TYPE_2DMAIN);

        PaletteData_LoadBufferFromFileStart(
            system->paletteData,
            narcID,
            paletteIndex,
            system->heapID,
            PLTTBUF_MAIN_OBJ,
            PALETTE_SIZE_BYTES,
            PLTT_DEST(offset));
        // F2: the copy stands in for the lit mesh
        if (BattleAnimSystem_IsContest(system) == FALSE) {
            BattleStage_TintCopyPalette(system->paletteData, PLTTBUF_MAIN_OBJ, PLTT_DEST(offset), PALETTE_SIZE);
        }
    }

    GF_ASSERT(system->pokemonSprites[spriteID] == NULL);

    system->pokemonSprites[spriteID] = sprite;
    system->usedPokemonSprites[spriteID] = TRUE;
    sCopyBattlers[spriteID] = (battlerSprite != NULL) ? (s8)battler : -1;
    sCopyAnchors[spriteID][0] = template.x;
    sCopyAnchors[spriteID][1] = template.y;

    if (trackBattler == TRUE) {
        if (BattleAnimSystem_GetBattlerSprite(system, battler) == NULL) {
            return;
        }

        system->spriteTrackingTasks[spriteID] = Heap_Alloc(system->heapID, sizeof(SpriteTrackingTask));
        system->spriteTrackingTasks[spriteID]->sprite = sprite;
        system->spriteTrackingTasks[spriteID]->data.sprite = BattleAnimSystem_GetBattlerSprite(system, battler);
        system->spriteTrackingTasks[spriteID]->data.frameCount = 0;
        system->spriteTrackingTasks[spriteID]->data.interval = 0;
        system->spriteTrackingTasks[spriteID]->task = SysTask_Start(BattleAnimSystem_SpriteTrackingTaskFunc, system->spriteTrackingTasks[spriteID], 0x1001);
    }
}

static void BattleAnimScriptCmd_FreePokemonSpriteManager(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    if (system->pokemonSpriteManager != NULL) {
        SpriteSystem_FreeResourcesAndManager(system->context->spriteSystem, system->pokemonSpriteManager);
    }

    system->pokemonSpriteManager = NULL;
}

static void BattleAnimScriptCmd_RemovePokemonSprite(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int spriteID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    if (system->pokemonSprites[spriteID] != NULL) {
        Sprite_DeleteAndFreeResources(system->pokemonSprites[spriteID]);
    }

    system->usedPokemonSprites[spriteID] = FALSE;
    system->pokemonSprites[spriteID] = NULL;
    sCopyBattlers[spriteID] = -1;
}

static void BattleAnimPokemonSprite_DrawTask(SysTask *task, void *param)
{
    PokemonSpriteDrawContext *ctx = param;

    if (ctx->active == FALSE) {
        SysTask_Done(task);
        return;
    }

    if (ctx->battleAnimSys->pokemonSpriteManager != NULL) {
        BattleAnimSystem_DrawPokemonSprites(ctx->spriteManager);
    }
}

static void BattleAnimScriptCmd_StartPokemonSpriteDrawTask(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int role = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int slotIdx = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int spriteID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    system->pokemonSpriteDrawContexts[slotIdx].battleAnimSys = system;
    system->pokemonSpriteDrawContexts[slotIdx].spriteManager = system->pokemonSpriteManager;
    system->pokemonSpriteDrawContexts[slotIdx].sprite = system->pokemonSprites[spriteID];
    system->pokemonSpriteDrawContexts[slotIdx].active = TRUE;

    ManagedSprite_SetDrawFlag(system->pokemonSpriteDrawContexts[slotIdx].sprite, FALSE);

    if (BattleAnimSystem_IsDoubleBattle(system) == TRUE) {
        int attackerType, defenderType;

        attackerType = BattleAnimUtil_GetBattlerType(system, BattleAnimSystem_GetAttacker(system));
        defenderType = BattleAnimUtil_GetBattlerType(system, BattleAnimSystem_GetDefender(system));

        {
            BOOL isHidden;

            int battler = BattleAnimSystem_GetBattlerWithRole(system, role);
            PokemonSprite *battlerSprite = BattleAnimSystem_GetBattlerSprite(system, battler);

            if (battlerSprite != NULL) {
                isHidden = PokemonSprite_GetAttribute(battlerSprite, MON_SPRITE_HIDE);
            } else {
                isHidden = FALSE;
            }

            if (isHidden == TRUE) {
                ManagedSprite_SetDrawFlag(system->pokemonSpriteDrawContexts[slotIdx].sprite, FALSE);
            } else {
                ManagedSprite_SetDrawFlag(system->pokemonSpriteDrawContexts[slotIdx].sprite, TRUE);
            }
        }

        switch (role) {
        case BATTLER_ROLE_ATTACKER:
            if ((attackerType == 3) || (attackerType == 4)) {
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 1);
            } else {
                ManagedSprite_SetDrawFlag(system->pokemonSpriteDrawContexts[slotIdx].sprite, FALSE);
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 255);
            }
            break;
        case BATTLER_ROLE_ATTACKER_PARTNER:
            if ((attackerType == 5) || (attackerType == 2)) {
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 1);
            } else {
                ManagedSprite_SetDrawFlag(system->pokemonSpriteDrawContexts[slotIdx].sprite, FALSE);
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 255);
            }
            break;
        case BATTLER_ROLE_DEFENDER:
            switch (defenderType) {
            case 2:
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 255);
                break;
            case 3:
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 1);
                break;
            case 4:
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 1);
                break;
            case 5:
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 255);
                break;
            }
            break;
        case BATTLER_ROLE_DEFENDER_PARTNER:
            switch (defenderType) {
            case 2:
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 1);
                break;
            case 3:
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 255);
                break;
            case 4:
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 255);
                break;
            case 5:
                ManagedSprite_SetPriority(system->pokemonSpriteDrawContexts[slotIdx].sprite, 1);
                break;
            }
            break;
        }

        SysTask_Start(BattleAnimPokemonSprite_DrawTask, &system->pokemonSpriteDrawContexts[slotIdx], 0x1000);
    }
}

static void BattleAnimScriptCmd_StopPokemonSpriteDrawTask(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int slotIdx = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    system->pokemonSpriteDrawContexts[slotIdx].active = 0;
}

static void BattleAnimScriptCmd_CancelTrackingTask(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);
    int taskID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    BattleAnimSystem_CancelTrackingTask(system, taskID);
}

static void BattleAnimScriptCmd_SetCameraProjection(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int psIndex = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int projection = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    system->cameraProjections[psIndex] = projection;
}

void BattleAnimScriptCmd_SetCameraFlip(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int psIndex = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int flip = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);
    system->particleSystemCameraFlip[psIndex] = flip;
}

static void BattleAnimScriptCmd_Nop7(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_Nop8(BattleAnimSystem *)
{
    return;
}

static BOOL (*const sBattleBgSwitchFuncs[])(SysTask *, BattleBgSwitch *) = {
    BattleBgSwitch_Blend,
    BattleBgSwitch_Fade,
    BattleBgSwitch_FlagsOnly,
    BattleBgRestore_Blend,
    BattleBgRestore_Fade,
    BattleBgRestore_FlagsOnly
};

static BOOL (*const sBattleBgAnimFuncs[])(BattleBgSwitch *) = {
    BattleBgSwitch_AnimNone,
    BattleBgSwitch_AnimMoveStart,
    BattleBgSwitch_AnimStop,
    BattleBgSwitch_AnimCancel,
    BattleBgSwitch_AnimNone,
    BattleBgSwitch_AnimStartWave,
    BattleBgSwitch_AnimRegisterWave
};

static BOOL BattleBgSwitch_ShouldBeReversed(BattleBgSwitch *bgSwitch, BattleAnimSystem *system, int var)
{
    enum Battler attackerSide = BattleAnimUtil_GetBattlerSide(system, system->context->attacker);
    enum Battler defenderSide = BattleAnimUtil_GetBattlerSide(system, system->context->defender);

    if (bgSwitch->scriptVars[var] == BATTLE_BG_ANIM_REVERSE_DEFAULT) {
        if (attackerSide == defenderSide) {
            if (defenderSide == BTLSCR_PLAYER) {
                return FALSE;
            } else {
                return TRUE;
            }
        } else if (defenderSide == BTLSCR_PLAYER) {
            return TRUE;
        }
    } else if (bgSwitch->scriptVars[var] != BATTLE_BG_ANIM_REVERSE_NEVER) {
        if (defenderSide == BTLSCR_PLAYER) {
            return TRUE;
        }
    }

    return FALSE;
}

// Gen 5 hides the battle textbox during move animations and renders in 16:9 widescreen (342x192),
// whereas vanilla DS SwitchBg / SetBg tilemaps only author rows 0..17 (y 0..143) because rows 18..23
// sat behind the opaque DS textbox (and some only author the left 32 columns). Extend empty right/bottom
// regions from the authored border so full-screen move cut-ins (Close Combat, Hyper Beam, etc.) never
// expose black bars.
static void BattleAnimSystem_FillFullScreenSwitchBg(BgConfig *bgConfig, enum BgLayer bgLayer)
{
    if (!SIM_Battle3D_Gen5Enabled() || bgConfig == NULL) {
        return;
    }

    u16 *tilemap = Bg_GetTilemapBuffer(bgConfig, bgLayer);
    if (tilemap == NULL) {
        return;
    }

    u32 bufBytes = bgConfig->bgs[bgLayer].bufferSize;
    u32 screenSize = bgConfig->bgs[bgLayer].screenSize;
    BOOL wideBlocks = (screenSize == BG_SCREEN_SIZE_512x256 || screenSize == BG_SCREEN_SIZE_512x512) && bufBytes >= 0x1000;
    BOOL tallBlocks = (screenSize == BG_SCREEN_SIZE_512x512) && bufBytes >= 0x2000;
    int blockCount = wideBlocks ? 2 : 1;
    BOOL changed = FALSE;

    if (wideBlocks) {
        BOOL leftNonZero = FALSE, rightNonZero = FALSE;
        for (int i = 0; i < 32 * 24; i++) {
            if ((tilemap[i] & 0x3FF) != 0) leftNonZero = TRUE;
            if ((tilemap[1024 + i] & 0x3FF) != 0) rightNonZero = TRUE;
        }
        if (leftNonZero && !rightNonZero) {
            memcpy(&tilemap[1024], &tilemap[0], 32 * 32 * sizeof(u16));
            changed = TRUE;
        }
    }

    for (int blk = 0; blk < blockCount; blk++) {
        u16 *base = &tilemap[blk * 1024];
        int lastFilledRow = -1;
        for (int r = 17; r >= 0; r--) {
            for (int c = 0; c < 32; c++) {
                if ((base[r * 32 + c] & 0x3FF) != 0) {
                    lastFilledRow = r;
                    break;
                }
            }
            if (lastFilledRow >= 0) {
                break;
            }
        }
        if (lastFilledRow < 0) {
            continue;
        }
        BOOL lowerEmpty = TRUE;
        for (int r = 18; r < 24 && lowerEmpty; r++) {
            for (int c = 0; c < 32; c++) {
                if ((base[r * 32 + c] & 0x3FF) != 0) {
                    lowerEmpty = FALSE;
                    break;
                }
            }
        }
        if (lowerEmpty) {
            int altRow = lastFilledRow > 0 ? lastFilledRow - 1 : lastFilledRow;
            for (int r = 18; r < 32; r++) {
                int srcRow = ((r - 18) & 1) == 0 ? lastFilledRow : altRow;
                memcpy(&base[r * 32], &base[srcRow * 32], 32 * sizeof(u16));
            }
            changed = TRUE;
        }
    }

    if (tallBlocks) {
        BOOL botLeftNonZero = FALSE, botRightNonZero = FALSE;
        for (int i = 0; i < 32 * 24; i++) {
            if ((tilemap[2048 + i] & 0x3FF) != 0) botLeftNonZero = TRUE;
            if ((tilemap[3072 + i] & 0x3FF) != 0) botRightNonZero = TRUE;
        }
        if (!botLeftNonZero) {
            memcpy(&tilemap[2048], &tilemap[0], 32 * 32 * sizeof(u16));
            changed = TRUE;
        }
        if (!botRightNonZero) {
            memcpy(&tilemap[3072], &tilemap[1024], 32 * 32 * sizeof(u16));
            changed = TRUE;
        }
    }

    if (changed) {
        Bg_ScheduleTilemapTransfer(bgConfig, bgLayer);
    }
}

static void BattleBgSwitch_SetBg(BattleBgSwitch *bgSwitch, BattleAnimSystem *system, enum BgLayer bgLayer, int bgID)
{
    Graphics_LoadTilesToBgLayer(
        NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG,
        BattleAnimSystem_GetBgNarcMemberIndex(bgID, BG_NARC_MEMBER_NCGR),
        system->bgConfig,
        bgLayer,
        0,
        0,
        TRUE,
        system->heapID);

    PaletteData_LoadBufferFromFileStart(
        system->paletteData,
        NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG,
        BattleAnimSystem_GetBgNarcMemberIndex(bgID, BG_NARC_MEMBER_NCLR),
        system->heapID,
        PLTTBUF_MAIN_BG,
        PALETTE_SIZE_BYTES,
        PLTT_DEST(BATTLE_BG_PALETTE_EFFECT));

    Bg_ClearTilemap(system->bgConfig, bgLayer);

    enum BgNarcMemberType memberType = BG_NARC_MEMBER_NSCR1;
    if (BattleAnimSystem_IsContest(system) == TRUE) {
        memberType = BG_NARC_MEMBER_NSCR3;
    } else if (BattleBgSwitch_ShouldBeReversed(bgSwitch, system, BATTLE_ANIM_VAR_BG_SCREEN_MODE) == TRUE) {
        memberType = BG_NARC_MEMBER_NSCR2;
    }

    Graphics_LoadTilemapToBgLayer(
        NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG,
        BattleAnimSystem_GetBgNarcMemberIndex(bgID, memberType),
        system->bgConfig,
        bgLayer,
        0,
        0,
        TRUE,
        system->heapID);
    BattleAnimSystem_FillFullScreenSwitchBg(system->bgConfig, bgLayer);
}

static BOOL BattleBgSwitch_IsFlagSet(int flags, int flag)
{
    return ((flags << BATTLE_BG_SWITCH_FLAGS_SHIFT) & flag) == flag;
}

static void BattleBgSwitch_ApplyFlags(BattleBgSwitch *bgSwitch)
{
    const u32 flags[] = {
        BATTLE_BG_SWITCH_FLAG_MOVE,
        BATTLE_BG_SWITCH_FLAG_STOP,
        BATTLE_BG_SWITCH_FLAG_UNK_20,
        BATTLE_BG_SWITCH_FLAG_UNK_40
    };

    for (int i = 0; i < NELEMS(flags); i++) {
        if (!BattleBgSwitch_IsFlagSet(bgSwitch->flags, flags[i])) {
            continue;
        }

        int id = 0;
        int flag = flags[i] >> BATTLE_BG_SWITCH_FLAGS_SHIFT;

        while (flag >= 2) {
            flag /= 2;
            id++;
        }

        sBattleBgAnimFuncs[id](bgSwitch);
    }
}

static BattleBgSwitch *BattleAnimSystem_CreateBgSwitch(BattleAnimSystem *system)
{
    BattleBgSwitch *bgSwitch = Heap_Alloc(system->heapID, sizeof(BattleBgSwitch));
    if (bgSwitch == NULL) {
        GF_ASSERT(FALSE);
        return NULL;
    }

    memset(bgSwitch, 0, sizeof(BattleBgSwitch));
    sBgRestoreShowsBase = FALSE;

    bgSwitch->unread_00 = 0;
    bgSwitch->state = 0;
    bgSwitch->battleAnimSystem = system;

    // A: 0% -> 100%
    // B: 100% -> 0%
    bgSwitch->blendCoeffA = 0;
    bgSwitch->blendCoeffB = 31;
    bgSwitch->targetBlendCoeffA = 31 - 2;
    bgSwitch->targetBlendCoeffB = 0 + 2;

    if (BattleAnimSystem_GetScriptVar(system, BATTLE_ANIM_VAR_BG_BLEND_TYPE) == BATTLE_BG_BLEND_PARTIAL) {
        // A: 0% -> 100%
        // B: 100% -> 50%
        bgSwitch->blendCoeffA = 0;
        bgSwitch->blendCoeffB = 31;
        bgSwitch->targetBlendCoeffA = 15;
        bgSwitch->targetBlendCoeffB = 7;
    }

    if (BattleAnimSystem_GetScriptVar(system, BATTLE_ANIM_VAR_BG_BLEND_TYPE) == BATTLE_BG_BLEND_INVERSE_PARTIAL) {
        // A: 50% -> 100%
        // B: 100% -> 0%
        bgSwitch->blendCoeffA = 7;
        bgSwitch->blendCoeffB = 15;
        bgSwitch->targetBlendCoeffA = 31 - 2;
        bgSwitch->targetBlendCoeffB = 0 + 2;
    }

    for (int i = 0; i < BATTLE_ANIM_SCRIPT_VAR_COUNT; i++) {
        bgSwitch->scriptVars[i] = system->scriptVars[i];
    }

    system->bgSwitchState = BATTLE_BG_SWITCH_STATE_RUNNING;
    BattleAnimSystem_UpdateStageSuppress(system);

    return bgSwitch;
}

static BOOL BattleBgSwitch_Blend(SysTask *task, BattleBgSwitch *bgSwitch)
{
    switch (bgSwitch->state) {
    case 0:
        // Load normal battle/contest BG BG_BASE
        BattleAnimSystem_LoadBaseBg(bgSwitch->battleAnimSystem, BATTLE_BG_BASE);

        int effectPrio = BattleAnimSystem_GetBgPriority(bgSwitch->battleAnimSystem, BATTLE_ANIM_BG_EFFECT);
        int basePrio = BattleAnimSystem_GetBgPriority(bgSwitch->battleAnimSystem, BATTLE_ANIM_BG_BASE);

        // BUG: Second call should pass basePrio instead of effectPrio
        Bg_SetPriority(BATTLE_BG_EFFECT, effectPrio);
        Bg_SetPriority(BATTLE_BG_BASE, effectPrio);
        Bg_ToggleLayer(BATTLE_BG_BASE, TRUE);

        bgSwitch->state++;
        break;

    case 1:
        Bg_SetControlParam(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_CONTROL_PARAM_CHAR_BASE, GX_BG_CHARBASE_0x0c000);

        if (BattleAnimSystem_IsContest(bgSwitch->battleAnimSystem) != TRUE) {
            Bg_SetControlParam(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_CONTROL_PARAM_COLOR_MODE, GX_BG_COLORMODE_16);
        }

        // Load new BG into effect BG
        BattleBgSwitch_SetBg(bgSwitch, bgSwitch->battleAnimSystem, BATTLE_BG_EFFECT, bgSwitch->bgID);

        // Set BG blending
        // blendCoeffB will, in all cases, have the higher value, thus BG2 (normal battle/contest BG) will be more visible
        G2_SetBlendAlpha(BATTLE_BG_BLENDMASK_BASE, BATTLE_BG_BLENDMASK_EFFECT, bgSwitch->blendCoeffB, bgSwitch->blendCoeffA);
        BattleBgSwitch_ApplyFlags(bgSwitch);

        bgSwitch->state++;

        // fallthrough
    case 2: {
        // Do blending
        int blendCoeffsDone = 0;

        if (bgSwitch->blendCoeffA < bgSwitch->targetBlendCoeffA) {
            bgSwitch->blendCoeffA += 2;
        } else {
            blendCoeffsDone++;
        }

        if (bgSwitch->blendCoeffB > bgSwitch->targetBlendCoeffB) {
            bgSwitch->blendCoeffB -= 2;
        } else {
            blendCoeffsDone++;
        }

        if (blendCoeffsDone == 2) {
            bgSwitch->blendCoeffA = bgSwitch->targetBlendCoeffA;
            bgSwitch->blendCoeffB = bgSwitch->targetBlendCoeffB;
            bgSwitch->state++;
        }

        G2_ChangeBlendAlpha(bgSwitch->blendCoeffB, bgSwitch->blendCoeffA);

        if (bgSwitch->state != 2) {
            return FALSE;
        }
    } break;

    default:
        return FALSE;
    }

    return TRUE;
}

static BOOL BattleBgRestore_Blend(SysTask *task, BattleBgSwitch *bgSwitch)
{
    switch (bgSwitch->state) {
    case 0:
        // When this is called, BG2 would be at either 0% or 50% blending factor depending
        // on which blend type was used to initially switch the BG
        Bg_ToggleLayer(BATTLE_BG_BASE, TRUE);
        bgSwitch->state++;

        // fallthrough
    case 1: {
        int effectPrio = BattleAnimSystem_GetBgPriority(bgSwitch->battleAnimSystem, BATTLE_ANIM_BG_EFFECT);
        int basePrio = BattleAnimSystem_GetBgPriority(bgSwitch->battleAnimSystem, BATTLE_ANIM_BG_BASE);

        // BUG: Second call should pass basePrio instead of effectPrio
        Bg_SetPriority(BATTLE_BG_EFFECT, effectPrio);
        Bg_SetPriority(BATTLE_BG_BASE, effectPrio);

        G2_SetBlendAlpha(BATTLE_BG_BLENDMASK_BASE, BATTLE_BG_BLENDMASK_EFFECT, bgSwitch->blendCoeffA, bgSwitch->blendCoeffB);
        BattleBgSwitch_ApplyFlags(bgSwitch);

        bgSwitch->state++;
    }

        // fallthrough
    case 2: {
        // Do blending
        int blendCoeffsDone = 0;

        if (bgSwitch->blendCoeffA < bgSwitch->targetBlendCoeffA) {
            bgSwitch->blendCoeffA += 2;
        } else {
            blendCoeffsDone++;
        }

        if (bgSwitch->blendCoeffB > bgSwitch->targetBlendCoeffB) {
            bgSwitch->blendCoeffB -= 2;
        } else {
            blendCoeffsDone++;
        }

        if (blendCoeffsDone == 2) {
            bgSwitch->blendCoeffA = bgSwitch->targetBlendCoeffA + 2;
            bgSwitch->blendCoeffB = bgSwitch->targetBlendCoeffB - 2;
            bgSwitch->state++;
        }

        G2_ChangeBlendAlpha(bgSwitch->blendCoeffA, bgSwitch->blendCoeffB);
    } break;

    case 3:
        if (bgSwitch->bgMoveAnimActive == TRUE) {
            BattleAnimSystem_CancelBgAnim(bgSwitch->battleAnimSystem);
        }

        if (bgSwitch->bgWaveAnimActive == TRUE) {
            BattleAnimSystem_CancelBgAnim(bgSwitch->battleAnimSystem);
        }

        // Restore Effect BG and load regular battle/contest BG into it
        Bg_SetOffset(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_OFFSET_UPDATE_SET_X, 0);
        Bg_SetOffset(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_OFFSET_UPDATE_SET_Y, 0);
        Bg_SetControlParam(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_CONTROL_PARAM_CHAR_BASE, GX_BG_CHARBASE_0x10000);

        if (!BattleAnimSystem_IsContest(bgSwitch->battleAnimSystem)) {
            Bg_SetControlParam(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_CONTROL_PARAM_COLOR_MODE, GX_BG_COLORMODE_256);
            BattleAnimSystem_LoadBattleBgTiles(bgSwitch->battleAnimSystem, BATTLE_BG_EFFECT);
            BattleAnimSystem_LoadBattleBgPaletteBuffer(bgSwitch->battleAnimSystem);
        } else {
            Graphics_LoadTilesToBgLayer(bgSwitch->battleAnimSystem->battleBgRefs.narcID, bgSwitch->battleAnimSystem->battleBgRefs.tilesNarcMemberIdx, bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, 0, 0, TRUE, bgSwitch->battleAnimSystem->heapID);
            PaletteData_LoadBufferFromFileStart(bgSwitch->battleAnimSystem->paletteData, bgSwitch->battleAnimSystem->battleBgRefs.narcID, bgSwitch->battleAnimSystem->battleBgRefs.paletteNarcMemberIdx, bgSwitch->battleAnimSystem->heapID, 0, bgSwitch->battleAnimSystem->battleBgRefs.paletteSrcSize * PALETTE_SIZE_BYTES, bgSwitch->battleAnimSystem->battleBgRefs.paletteDestStart);
        }

        Graphics_LoadTilemapToBgLayer(bgSwitch->battleAnimSystem->battleBgRefs.narcID, bgSwitch->battleAnimSystem->battleBgRefs.tilemapNarcMemberIdx, bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, 0, 0, TRUE, bgSwitch->battleAnimSystem->heapID);
        bgSwitch->state++;
        break;

    case 4:
        // Restore blending and base BG
        if (!BattleAnimSystem_IsContest(bgSwitch->battleAnimSystem)) {
            Battle_SetDefaultBlend();
        } else {
            ov17_022413D8();
        }

        BattleAnimSystem_UnloadBaseBg(bgSwitch->battleAnimSystem, BATTLE_BG_BASE);
        bgSwitch->state++;
        break;

    default:
        return FALSE;
    }

    return TRUE;
}

static BOOL BattleBgSwitch_Fade(SysTask *task, BattleBgSwitch *bgSwitch)
{
    switch (bgSwitch->state) {
    case 0:
        // Fade normal battle/contest palettes to black/white and
        // set effect BG palette to black/white immediately.
        // In Gen 5 mode, keep the 3D arena visible while it fades out instead of
        // flashing the legacy 2D battle background (with gray oval pads & black bottom strip).
        if (SIM_Battle3D_Gen5Enabled()) {
            sBgRestoreShowsBase = TRUE;
            BattleAnimSystem_UpdateStageSuppress(bgSwitch->battleAnimSystem);
        }
        if (bgSwitch->fadeType == BATTLE_BG_FADE_TO_BLACK) {
            PaletteData_StartFade(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG_F, bgSwitch->battleAnimSystem->baseBgPalettes, 0, 0, 16, GX_RGBA(0, 0, 0, 0));
            PaletteData_BlendMulti(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG, BATTLE_BG_PALETTE_FLAG_EFFECT, 16, GX_RGBA(0, 0, 0, 0));
        } else {
            PaletteData_StartFade(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG_F, bgSwitch->battleAnimSystem->baseBgPalettes, 0, 0, 16, GX_RGBA(31, 31, 31, 1));
            PaletteData_BlendMulti(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG, BATTLE_BG_PALETTE_FLAG_EFFECT, 16, GX_RGBA(31, 31, 31, 1));
        }

        bgSwitch->state++;

        // fallthrough
    case 1:
        // Wait for palette fade
        if (PaletteData_GetSelectedBuffersMask(bgSwitch->battleAnimSystem->paletteData) != 0) {
            break;
        }

        // Load new BG data into effect BG
        sBgRestoreShowsBase = FALSE;
        BattleAnimSystem_UpdateStageSuppress(bgSwitch->battleAnimSystem);
        Bg_SetControlParam(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_CONTROL_PARAM_COLOR_MODE, GX_BG_COLORMODE_16);
        BattleBgSwitch_SetBg(bgSwitch, bgSwitch->battleAnimSystem, BATTLE_BG_EFFECT, bgSwitch->bgID);

        // Fade effect BG palette back to normal
        if (bgSwitch->fadeType == BATTLE_BG_FADE_TO_BLACK) {
            PaletteData_StartFade(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG_F, BATTLE_BG_PALETTE_FLAG_EFFECT, 0, 16, 0, GX_RGBA(0, 0, 0, 0));
        } else {
            PaletteData_StartFade(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG_F, BATTLE_BG_PALETTE_FLAG_EFFECT, 0, 16, 0, GX_RGBA(31, 31, 31, 1));
        }

        BattleBgSwitch_ApplyFlags(bgSwitch);

        bgSwitch->battleAnimSystem->bgSwitchState = BATTLE_BG_SWITCH_STATE_PARTIAL;
        bgSwitch->state++;
        break;

    default:
        // Wait for effect palette fade
        if (PaletteData_GetSelectedBuffersMask(bgSwitch->battleAnimSystem->paletteData) != 0) {
            break;
        }

        return FALSE;
    }

    return TRUE;
}

static BOOL BattleBgRestore_Fade(SysTask *task, BattleBgSwitch *bgSwitch)
{
    switch (bgSwitch->state) {
    case 0:
        BattleBgSwitch_ApplyFlags(bgSwitch);
        bgSwitch->state++;

        // fallthrough
    case 1:
        // Fade effect BG palette to black/white and
        // set normal battle/contest BG palettes to black/white
        if (bgSwitch->fadeType == BATTLE_BG_FADE_TO_BLACK) {
            PaletteData_StartFade(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG_F, BATTLE_BG_PALETTE_FLAG_EFFECT, 0, 0, 16, GX_RGBA(0, 0, 0, 0));
            PaletteData_BlendMulti(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG, bgSwitch->battleAnimSystem->baseBgPalettes, 16, GX_RGBA(0, 0, 0, 0));
        } else {
            PaletteData_StartFade(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG_F, BATTLE_BG_PALETTE_FLAG_EFFECT, 0, 0, 16, GX_RGBA(31, 31, 31, 1));
            PaletteData_BlendMulti(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG, bgSwitch->battleAnimSystem->baseBgPalettes, 16, GX_RGBA(31, 31, 31, 1));
        }

        bgSwitch->state++;

        // fallthrough
    case 2:
        // Wait for palette fade
        if (PaletteData_GetSelectedBuffersMask(bgSwitch->battleAnimSystem->paletteData) != 0) {
            break;
        }

        if (bgSwitch->bgMoveAnimActive == TRUE) {
            BattleAnimSystem_CancelBgAnim(bgSwitch->battleAnimSystem);
        }

        if (bgSwitch->bgWaveAnimActive == TRUE) {
            BattleAnimSystem_CancelBgAnim(bgSwitch->battleAnimSystem);
        }

        // Hide effect BG once palette is faded out
        Bg_ToggleLayer(BATTLE_BG_EFFECT, FALSE);

        if (!BattleAnimSystem_IsContest(bgSwitch->battleAnimSystem)) {
            Bg_SetControlParam(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, 0, GX_BG_COLORMODE_256);
            BattleAnimSystem_LoadBattleBgTiles(bgSwitch->battleAnimSystem, BATTLE_BG_EFFECT);
            BattleAnimSystem_LoadBattleBgPaletteBuffer(bgSwitch->battleAnimSystem);
        } else {
            Graphics_LoadTilesToBgLayer(bgSwitch->battleAnimSystem->battleBgRefs.narcID, bgSwitch->battleAnimSystem->battleBgRefs.tilesNarcMemberIdx, bgSwitch->battleAnimSystem->bgConfig, BG_LAYER_MAIN_3, 0, 0, TRUE, bgSwitch->battleAnimSystem->heapID);
            PaletteData_LoadBufferFromFileStart(bgSwitch->battleAnimSystem->paletteData, bgSwitch->battleAnimSystem->battleBgRefs.narcID, bgSwitch->battleAnimSystem->battleBgRefs.paletteNarcMemberIdx, bgSwitch->battleAnimSystem->heapID, 0, bgSwitch->battleAnimSystem->battleBgRefs.paletteSrcSize * PALETTE_SIZE_BYTES, bgSwitch->battleAnimSystem->battleBgRefs.paletteDestStart);
        }

        Graphics_LoadTilemapToBgLayer(bgSwitch->battleAnimSystem->battleBgRefs.narcID, bgSwitch->battleAnimSystem->battleBgRefs.tilemapNarcMemberIdx, bgSwitch->battleAnimSystem->bgConfig, BG_LAYER_MAIN_3, 0, 0, TRUE, bgSwitch->battleAnimSystem->heapID);
        Bg_ToggleLayer(BATTLE_BG_EFFECT, TRUE);
        sBgRestoreShowsBase = TRUE;

        bgSwitch->state++;

        // fallthrough
    case 3:
        Bg_SetOffset(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_OFFSET_UPDATE_SET_X, 0);
        Bg_SetOffset(bgSwitch->battleAnimSystem->bgConfig, BATTLE_BG_EFFECT, BG_OFFSET_UPDATE_SET_Y, 0);

        if (bgSwitch->fadeType == BATTLE_BG_FADE_TO_BLACK) {
            PaletteData_StartFade(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG_F, bgSwitch->battleAnimSystem->baseBgPalettes, 0, 16, 0, GX_RGBA(0, 0, 0, 0));
        } else {
            PaletteData_StartFade(bgSwitch->battleAnimSystem->paletteData, PLTTBUF_MAIN_BG_F, bgSwitch->battleAnimSystem->baseBgPalettes, 0, 16, 0, GX_RGBA(31, 31, 31, 1));
        }

        bgSwitch->state++;

        // fallthrough
    default:
        // Wait for palette fade
        if (PaletteData_GetSelectedBuffersMask(bgSwitch->battleAnimSystem->paletteData) != 0) {
            break;
        }

        bgSwitch->battleAnimSystem->bgSwitchState = BATTLE_BG_SWITCH_STATE_PARTIAL;
        bgSwitch->state++;

        return FALSE;
    }

    return TRUE;
}

static BOOL BattleBgSwitch_FlagsOnly(SysTask *task, BattleBgSwitch *bgSwitch)
{
    BattleBgSwitch_ApplyFlags(bgSwitch);
    return FALSE;
}

static BOOL BattleBgRestore_FlagsOnly(SysTask *task, BattleBgSwitch *bgSwitch)
{
    BattleBgSwitch_ApplyFlags(bgSwitch);

    if (bgSwitch->bgMoveAnimActive == TRUE) {
        BattleAnimSystem_CancelBgAnim(bgSwitch->battleAnimSystem);
    }

    return FALSE;
}

static void BattleBgAnimTask_Move(SysTask *task, void *param)
{
    BattleBgAnim *bgAnim = param;

    if (bgAnim->cancel == TRUE) {
        Heap_Free(bgAnim);
        SysTask_Done(task);
        return;
    }

    bgAnim->offsetX += bgAnim->stepX;
    bgAnim->offsetY += bgAnim->stepY;

    if (bgAnim->stepX != 0) {
        Bg_SetOffset(bgAnim->bgConfig, bgAnim->bg, BG_OFFSET_UPDATE_SET_X, bgAnim->offsetX);
    }

    if (bgAnim->stepY != 0) {
        Bg_SetOffset(bgAnim->bgConfig, bgAnim->bg, BG_OFFSET_UPDATE_SET_Y, bgAnim->offsetY);
    }
}

void BattleAnimSystem_CancelBgAnim(BattleAnimSystem *system)
{
    GF_ASSERT(system);

    if (system->bgAnim == NULL) {
        return;
    }

    system->bgAnim->cancel = TRUE;
}

int BattleAnimSystem_GetBaseBgPalettes(BattleAnimSystem *system)
{
    return system->baseBgPalettes;
}

static BOOL BattleBgSwitch_AnimNone(BattleBgSwitch *bgSwitch)
{
    return FALSE;
}

static BOOL BattleBgSwitch_AnimMoveStart(BattleBgSwitch *bgSwitch)
{
    BattleBgAnim *bgAnim = Heap_Alloc(bgSwitch->battleAnimSystem->heapID, sizeof(BattleBgAnim));

    bgAnim->bgConfig = bgSwitch->battleAnimSystem->bgConfig;
    bgAnim->offsetX = bgSwitch->battleAnimSystem->scriptVars[BATTLE_ANIM_VAR_BG_MOVE_START_X];
    bgAnim->offsetY = bgSwitch->battleAnimSystem->scriptVars[BATTLE_ANIM_VAR_BG_MOVE_START_Y];
    bgAnim->stepX = bgSwitch->battleAnimSystem->scriptVars[BATTLE_ANIM_VAR_BG_MOVE_STEP_X];
    bgAnim->stepY = bgSwitch->battleAnimSystem->scriptVars[BATTLE_ANIM_VAR_BG_MOVE_STEP_Y];
    bgAnim->bg = BATTLE_BG_EFFECT;
    bgAnim->unusedBg = BATTLE_BG_EFFECT;

    if (BattleBgSwitch_ShouldBeReversed(bgSwitch, bgSwitch->battleAnimSystem, BATTLE_ANIM_VAR_BG_ANIM_MODE) == TRUE) {
        bgAnim->stepX *= -1;
        bgAnim->stepY *= -1;
        bgAnim->offsetX *= -1;
        bgAnim->offsetY *= -1;
    }

    bgAnim->unused = TRUE;
    bgAnim->cancel = FALSE;

    bgSwitch->battleAnimSystem->bgAnim = bgAnim;
    bgSwitch->bgMoveAnimActive = TRUE;

    SysTask_Start(BattleBgAnimTask_Move, bgAnim, 0x1001);

    return FALSE;
}

static BOOL BattleBgSwitch_AnimStartWave(BattleBgSwitch *bgSwitch)
{
    BattleAnimSystem *system = bgSwitch->battleAnimSystem;
    BattleBgAnim *battleBgAnim = Heap_Alloc(bgSwitch->battleAnimSystem->heapID, sizeof(BattleBgAnim));

    battleBgAnim->waveAnimCtx = Heap_Alloc(system->heapID, sizeof(WaveAnimContext));
    system->bgAnim = battleBgAnim;

    bgSwitch->bgWaveAnimActive = TRUE;

    battleBgAnim->cancel = FALSE;
    battleBgAnim->waveAnimCtx->bgScrollCtx = CustomBgScrollContext_New(
        BattleAnimUtil_GetHOffsetRegisterForBg(BattleAnimSystem_GetBgID(system, BATTLE_ANIM_BG_EFFECT)),
        BattleAnimUtil_MakeBgOffsetValue(0, 0),
        system->heapID);

    for (int i = 0; i < ((192 - 64) / 8); i++) {
        battleBgAnim->waveAnimCtx->strips[i].startScanline = (i * 8);
        battleBgAnim->waveAnimCtx->strips[i].endScanline = (battleBgAnim->waveAnimCtx->strips[i].startScanline + 8);
        battleBgAnim->waveAnimCtx->strips[i].scrollSpeed = sBgWaveScrollSpeeds[i];
        battleBgAnim->waveAnimCtx->strips[i].scrollAccum = 0;
        battleBgAnim->waveAnimCtx->strips[i].baseOffset = BattleAnimUtil_MakeBgOffsetValue(0, 0);

        if (BattleBgSwitch_ShouldBeReversed(bgSwitch, bgSwitch->battleAnimSystem, BATTLE_ANIM_VAR_BG_ANIM_MODE) == TRUE) {
            battleBgAnim->waveAnimCtx->strips[i].scrollSpeed *= -1;
        }
    }

    SysTask_Start(BattleBgAnim_WaveTask, battleBgAnim, 0x1000);
    return 0;
}

static BOOL BattleBgSwitch_AnimRegisterWave(BattleBgSwitch *bgSwitch)
{
    bgSwitch->bgWaveAnimActive = TRUE;
    return FALSE;
}

static void BattleBgAnim_WaveTask(SysTask *task, void *param)
{
    int stripIdx, scanline;
    WaveAnimContext *waveCtx = ((BattleBgAnim *)param)->waveAnimCtx;
    BattleBgAnim *bgAnim = param;

    if (bgAnim->cancel == 1) {
        CustomBgScrollContext_Free(bgAnim->waveAnimCtx->bgScrollCtx);
        Heap_Free(bgAnim->waveAnimCtx);
        Heap_Free(bgAnim);
        SysTask_Done(task);
        return;
    }

    u32 *buffer = CustomBgScrollContext_GetWriteBuffer(waveCtx->bgScrollCtx);

    for (stripIdx = 0; stripIdx < ((192 - 64) / 8); stripIdx++) {
        waveCtx->strips[stripIdx].scrollAccum += waveCtx->strips[stripIdx].scrollSpeed;

        for (scanline = waveCtx->strips[stripIdx].startScanline; scanline < waveCtx->strips[stripIdx].endScanline; scanline++) {
            s16 baseX, baseY;

            baseX = waveCtx->strips[stripIdx].baseOffset & 0xffff;
            baseY = waveCtx->strips[stripIdx].baseOffset >> 16;

            buffer[scanline] = BattleAnimUtil_MakeBgOffsetValue(baseX + waveCtx->strips[stripIdx].scrollAccum, baseY);
        }
    }
}

void BattleAnimSystem_LoadBaseBg(BattleAnimSystem *system, enum BgLayer bgLayer)
{
    int effectPrio = BattleAnimSystem_GetBgPriority(system, BATTLE_ANIM_BG_EFFECT);
    Bg_SetPriority(bgLayer, effectPrio);
    Bg_ToggleLayer(bgLayer, FALSE);

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        Bg_SetControlParam(system->bgConfig, bgLayer, BG_CONTROL_PARAM_CHAR_BASE, GX_BG_CHARBASE_0x10000);
    } else {
        Bg_SetControlParam(system->bgConfig, bgLayer, BG_CONTROL_PARAM_COLOR_MODE, GX_BG_COLORMODE_256);
        Bg_SetControlParam(system->bgConfig, bgLayer, BG_CONTROL_PARAM_CHAR_BASE, GX_BG_CHARBASE_0x10000);
    }

    Bg_ClearTilemap(system->bgConfig, bgLayer);

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        Graphics_LoadTilesToBgLayer(system->battleBgRefs.narcID, system->battleBgRefs.tilesNarcMemberIdx, system->bgConfig, bgLayer, 0, 0, TRUE, system->heapID);
    } else {
        BattleAnimSystem_LoadBattleBgTiles(system, bgLayer);
    }

    Graphics_LoadTilemapToBgLayer(system->battleBgRefs.narcID, system->battleBgRefs.tilemapNarcMemberIdx, system->bgConfig, bgLayer, 0, 0, TRUE, system->heapID);
}

void BattleAnimSystem_UnloadBaseBg(BattleAnimSystem *system, enum BgLayer bgLayer)
{
    int basePrio = BattleAnimSystem_GetBgPriority(system, BATTLE_ANIM_BG_BASE);
    Bg_SetPriority(bgLayer, basePrio);

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        Bg_SetControlParam(system->bgConfig, bgLayer, BG_CONTROL_PARAM_CHAR_BASE, GX_BG_CHARBASE_0x0c000);
    } else {
        Bg_SetControlParam(system->bgConfig, bgLayer, BG_CONTROL_PARAM_COLOR_MODE, GX_BG_COLORMODE_16);
        Bg_SetControlParam(system->bgConfig, bgLayer, BG_CONTROL_PARAM_CHAR_BASE, GX_BG_CHARBASE_0x0c000);
    }

    Bg_ClearTilemap(system->bgConfig, bgLayer);
}

static BOOL BattleBgSwitch_AnimStop(BattleBgSwitch *bgSwitch)
{
    bgSwitch->bgMoveAnimActive = TRUE;
    return FALSE;
}

static BOOL BattleBgSwitch_AnimCancel(BattleBgSwitch *bgSwitch)
{
    BattleAnimSystem_CancelBgAnim(bgSwitch->battleAnimSystem);
    return FALSE;
}

static void BattleBgSwitchTask_Start(SysTask *task, void *param)
{
    BattleBgSwitch *bgSwitch = param;
    BOOL active = sBattleBgSwitchFuncs[bgSwitch->mode](task, bgSwitch);

    if (active == FALSE) {
        bgSwitch->battleAnimSystem->bgSwitchState = BATTLE_BG_SWITCH_STATE_NONE;
        BattleAnimSystem_UpdateStageSuppress(bgSwitch->battleAnimSystem);

        Heap_Free(bgSwitch);
        SysTask_Done(task);
    }
}

static void BattleAnimScriptCmd_SwitchBg(BattleAnimSystem *system)
{
    BattleBgSwitch *bgSwitch = BattleAnimSystem_CreateBgSwitch(system);

    bgSwitch->fadeType = BattleAnimSystem_GetScriptVar(system, BATTLE_ANIM_VAR_BG_FADE_TYPE);
    BattleAnimScript_Next(system);

    bgSwitch->bgID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int param = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    bgSwitch->mode = BATTLE_BG_SWITCH_MODE(param);
    bgSwitch->flags = BATTLE_BG_SWITCH_FLAGS(param);

    SysTask_Start(BattleBgSwitchTask_Start, bgSwitch, 1100);
}

static void BattleAnimScriptCmd_SetBgSwitchVar(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int var = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    s16 value = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    switch (var) {
    case BATTLE_ANIM_VAR_BG_MOVE_STEP_X:
        system->bgAnim->stepX = value;
        break;
    case BATTLE_ANIM_VAR_BG_MOVE_STEP_Y:
        system->bgAnim->stepY = value;
        break;
    case BATTLE_ANIM_VAR_BG_MOVE_START_X:
        system->bgAnim->offsetX = value;
        break;
    case BATTLE_ANIM_VAR_BG_MOVE_START_Y:
        // BUG: Should be offsetY, not offsetX
        system->bgAnim->offsetX = value;
        break;
    default:
        break;
    }
}

static void BattleAnimScriptCmd_RestoreBg(BattleAnimSystem *system)
{
    BattleBgSwitch *bgSwitch = BattleAnimSystem_CreateBgSwitch(system);

    bgSwitch->fadeType = BattleAnimSystem_GetScriptVar(system, BATTLE_ANIM_VAR_BG_FADE_TYPE);
    BattleAnimScript_Next(system);

    bgSwitch->bgID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int param = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    bgSwitch->mode = BATTLE_BG_SWITCH_MODE(param) + BATTLE_BG_SWITCH_MODE_COUNT;
    bgSwitch->flags = BATTLE_BG_SWITCH_FLAGS(param);

    SysTask_Start(BattleBgSwitchTask_Start, bgSwitch, 1100);
}

static void BattleAnimScriptCmd_WaitForPartialBgSwitch(BattleAnimSystem *system)
{
    if (system->bgSwitchState == BATTLE_BG_SWITCH_STATE_PARTIAL) {
        BattleAnimScript_Next(system);
        system->scriptDelay = 0;
    } else {
        system->scriptDelay = 1;
    }
}

static void BattleAnimScriptCmd_WaitForBgSwitch(BattleAnimSystem *system)
{
    if (system->bgSwitchState == BATTLE_BG_SWITCH_STATE_NONE) {
        BattleAnimScript_Next(system);
        system->scriptDelay = 0;
    } else {
        system->scriptDelay = 1;
    }
}

static void BattleAnimScriptCmd_SetBg(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);
    int bgID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    system->stageBgDirty = TRUE;
    BattleAnimSystem_UpdateStageSuppress(system);

    Graphics_LoadTilesToBgLayer(
        NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG,
        BattleAnimSystem_GetBgNarcMemberIndex(bgID, BG_NARC_MEMBER_NCGR),
        system->bgConfig,
        BG_LAYER_MAIN_3,
        0,
        0,
        TRUE,
        system->heapID);

    Graphics_LoadPalette(
        NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG,
        BattleAnimSystem_GetBgNarcMemberIndex(bgID, BG_NARC_MEMBER_NCLR),
        PAL_LOAD_MAIN_BG,
        0,
        0,
        system->heapID);

    Graphics_LoadTilemapToBgLayer(
        NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG,
        BattleAnimSystem_GetBgNarcMemberIndex(bgID, BG_NARC_MEMBER_NSCR1),
        system->bgConfig,
        BG_LAYER_MAIN_3,
        0,
        0,
        TRUE,
        system->heapID);
    BattleAnimSystem_FillFullScreenSwitchBg(system->bgConfig, BG_LAYER_MAIN_3);
}

static void BattleAnimScriptCmd_SwitchBgEx(BattleAnimSystem *system)
{
    BattleBgSwitch *bgSwitch = BattleAnimSystem_CreateBgSwitch(system);

    BattleAnimScript_Next(system);

    int battleBgPlayerAttack = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int battleBgEnemyAttack = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int contestBg = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        bgSwitch->bgID = contestBg;
    } else {
        if (BattleAnimUtil_GetBattlerSide(system, system->context->defender) == BTLSCR_PLAYER) {
            bgSwitch->bgID = battleBgEnemyAttack;
        } else {
            bgSwitch->bgID = battleBgPlayerAttack;
        }
    }

    SysTask_Start(BattleBgSwitchTask_Start, bgSwitch, 1100);
}

static void BattleAnimScriptCmd_Nop4(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_Nop5(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_Nop6(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_Nop9(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_Nop10(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_PlaySoundEffect(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u16 effectID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    Sound_PlayEffect(effectID);
}

static void BattleAnimScriptCmd_StopSoundEffect(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u16 effectID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    Sound_StopEffect(effectID, 0);
}

static void BattleAnimScriptCmd_PlayPannedSoundEffect(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u16 effectID = (u16)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int pan = (int)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    pan = BattleAnimSound_CorrectPanDirection(system, pan);

    Sound_PlayEffect(effectID);
    Sound_PanEffect(effectID, SOUND_PLAYBACK_TRACK_ALL, pan);
}

static void BattleAnimScriptCmd_PanSoundEffects(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int pan = (int)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    Sound_PanAllEffects(BattleAnimSound_CorrectPanDirection(system, pan));
}

static void BattleAnimScriptCmd_PlayMovingSoundEffectAtkDef(BattleAnimSystem *system)
{
    BattleAnimSoundContext *ctx = BattleAnimSystem_CreateSoundContext(system);
    memset(ctx, 0, sizeof(BattleAnimSoundContext));

    ctx->type = BATTLE_ANIM_SOUND_TASK_PAN;

    BattleAnimScript_Next(system);

    ctx->effectID = (u16)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->startPan = (int)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->endPan = (int)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->panStep = (int)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->applyInterval = (u8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->startPan = BattleAnimSound_CorrectPanDirection(system, ctx->startPan);
    ctx->endPan = BattleAnimSound_CorrectPanDirection(system, ctx->endPan);
    ctx->panStep = BattleAnimSound_CorrectStepDirection(ctx->startPan, ctx->endPan, ctx->panStep);

    Sound_PlayEffect(ctx->effectID);
    Sound_PanEffect(ctx->effectID, SOUND_PLAYBACK_TRACK_ALL, ctx->startPan);

    BattleAnimSystem_StartSoundTaskInternal(system, ctx);
}

static void BattleAnimScriptCmd_PlayMovingSoundEffectNoCorrection(BattleAnimSystem *system)
{
    BattleAnimSoundContext *ctx = BattleAnimSystem_CreateSoundContext(system);
    memset(ctx, 0, sizeof(BattleAnimSoundContext));

    ctx->type = BATTLE_ANIM_SOUND_TASK_PAN_2;
    BattleAnimScript_Next(system);

    ctx->effectID = (u16)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->startPan = (s8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->endPan = (s8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->panStep = (s8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->applyInterval = (u8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    Sound_PlayEffect(ctx->effectID);
    Sound_PanEffect(ctx->effectID, SOUND_PLAYBACK_TRACK_ALL, ctx->startPan);

    BattleAnimSystem_StartSoundTaskInternal(system, ctx);
}

static void BattleAnimScriptCmd_PlayMovingSoundEffectAtkDef2(BattleAnimSystem *system)
{
    BattleAnimSoundContext *ctx = BattleAnimSystem_CreateSoundContext(system);
    memset(ctx, 0, sizeof(BattleAnimSoundContext));

    ctx->type = BATTLE_ANIM_SOUND_TASK_PAN;
    BattleAnimScript_Next(system);

    ctx->effectID = (u16)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->startPan = (s8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->endPan = (s8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->panStep = (s8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->applyInterval = (u8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->startPan = BattleAnimSound_CorrectPanDirection(system, ctx->startPan);
    ctx->endPan = BattleAnimSound_CorrectPanDirection(system, ctx->endPan);
    ctx->panStep = BattleAnimSound_CorrectPanDirection(system, ctx->panStep);

    Sound_PlayEffect(ctx->effectID);
    Sound_PanEffect(ctx->effectID, SOUND_PLAYBACK_TRACK_ALL, ctx->startPan);

    BattleAnimSystem_StartSoundTaskInternal(system, ctx);
}

static void BattleAnimScriptCmd_PlayLoopedSoundEffect(BattleAnimSystem *system)
{
    BattleAnimSoundContext *ctx = BattleAnimSystem_CreateSoundContext(system);
    memset(ctx, 0, sizeof(BattleAnimSoundContext));

    ctx->type = BATTLE_ANIM_SOUND_TASK_REPEAT;
    BattleAnimScript_Next(system);

    ctx->effectID = (u16)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->curPan = (s8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->applyInterval = (u8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->repeatCount = (u8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->tickCount = ctx->applyInterval;
    ctx->curPan = BattleAnimSound_CorrectPanDirection(system, ctx->curPan);

    BattleAnimSystem_StartSoundTaskInternal(system, ctx);
}

static void BattleAnimScriptCmd_PlayDelayedSoundEffect(BattleAnimSystem *system)
{
    BattleAnimSoundContext *ctx = BattleAnimSystem_CreateSoundContext(system);
    memset(ctx, 0, sizeof(BattleAnimSoundContext));

    ctx->type = BATTLE_ANIM_SOUND_TASK_DELAY;

    BattleAnimScript_Next(system);

    ctx->effectID = (u16)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->curPan = (s8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->applyInterval = (u8)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ctx->curPan = BattleAnimSound_CorrectPanDirection(system, ctx->curPan);

    BattleAnimSystem_StartSoundTaskInternal(system, ctx);
}

static void BattleAnimScriptCmd_Nop3(BattleAnimSystem *)
{
    (void)0;
}

static void BattleAnimScriptCmd_WaitForSoundEffects(BattleAnimSystem *system)
{
    if (system->activeSoundTasks) {
        system->scriptDelay = 1;
        system->soundEffectWaitTimer = 0;
        return;
    }

    if (Sound_IsAnyEffectPlaying()) {
        system->soundEffectWaitTimer++;

        if (system->soundEffectWaitTimer > 90) {
            system->soundEffectWaitTimer = 0;
        } else {
            system->scriptDelay = 1;
            return;
        }
    } else {
        system->scriptDelay = 0;
        system->soundEffectWaitTimer = 0;
        BattleAnimScript_Next(system);
    }
}

static void BattleAnimScriptCmd_SetBG0BG1AlphaBlending(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    u16 ev1 = (u16)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    u16 ev2 = (u16)BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    G2S_SetBlendAlpha(GX_BLEND_PLANEMASK_BG0, GX_BLEND_PLANEMASK_BG1, ev1, ev2);
}

static void BattleAnimScriptCmd_SetDefaultAlphaBlending(BattleAnimSystem *system)
{
    BattleAnimSystem_SetDefaultAlphaBlending();
}

static void BattleAnimScriptCmd_Nop2(BattleAnimSystem *)
{
    return;
}

static void BattleAnimScriptCmd_InitSpriteManager(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int maxSprites = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    GF_ASSERT(system->spriteManagers[id] == NULL);
    system->spriteManagers[id] = SpriteManager_New(system->context->spriteSystem);
    GF_ASSERT(system->spriteManagers[id] != NULL);

    SpriteSystem_InitSprites(system->context->spriteSystem, system->spriteManagers[id], maxSprites);
    SetSubScreenViewRect(SpriteSystem_GetRenderer(system->context->spriteSystem), 0, (192 + 80) << FX32_SHIFT);

    SpriteResourceCapacities caps;

    for (int i = 0; i < SPRITE_RESOURCE_MAX; i++) {
        caps.asArray[i] = BattleAnimScript_ReadWord(system->scriptPtr);
        BattleAnimScript_Next(system);
    }

    SpriteSystem_InitManagerWithCapacities(system->context->spriteSystem, system->spriteManagers[id], &caps);
}

static void BattleAnimScriptCmd_LoadCharResObj(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int memberIndex = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    SpriteSystem_LoadCharResObjFromOpenNarc(
        system->context->spriteSystem,
        system->spriteManagers[id],
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_WECHAR],
        memberIndex,
        TRUE,
        NNS_G2D_VRAM_TYPE_2DMAIN,
        BATTLE_ANIM_SCRIPT_RES_ID(memberIndex));
}

static void BattleAnimScriptCmd_LoadPlttRes(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int memberIndex = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int paletteIndex = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    SpriteSystem_LoadPaletteBufferFromOpenNarc(
        system->paletteData,
        PLTTBUF_MAIN_OBJ,
        system->context->spriteSystem,
        system->spriteManagers[id],
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_WEPLTT],
        memberIndex,
        FALSE,
        NNS_G2D_VRAM_TYPE_2DMAIN,
        paletteIndex, // This is a bug, this parameter should be swapped with the VRAM type parameter
        BATTLE_ANIM_SCRIPT_RES_ID(memberIndex));
}

static void BattleAnimScriptCmd_LoadCellResObj(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int memberIndex = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    SpriteSystem_LoadCellResObjFromOpenNarc(
        system->context->spriteSystem,
        system->spriteManagers[id],
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_WECELL],
        memberIndex,
        TRUE,
        BATTLE_ANIM_SCRIPT_RES_ID(memberIndex));
}

static void BattleAnimScriptCmd_LoadAnimResObj(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int memberIndex = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    SpriteSystem_LoadAnimResObjFromOpenNarc(
        system->context->spriteSystem,
        system->spriteManagers[id],
        system->arcs[BATTLE_ANIM_SYSTEM_ARC_WECELLANM],
        memberIndex,
        TRUE,
        BATTLE_ANIM_SCRIPT_RES_ID(memberIndex));
}

static void BattleAnimScriptCmd_AddSpriteWithFunc(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int funcID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    SpriteTemplate template;
    int defender = BattleAnimSystem_GetDefender(system);

    template.x = BattleAnimUtil_GetBattlerPos(system, defender, BATTLE_ANIM_POSITION_MON_X);
    template.y = BattleAnimUtil_GetBattlerPos(system, defender, BATTLE_ANIM_POSITION_MON_Y);
    template.z = 0;
    template.animIdx = 0;
    template.priority = 100;
    template.plttIdx = 0;
    template.vramType = NNS_G2D_VRAM_TYPE_2DMAIN;
    template.bgPriority = 1;
    template.vramTransfer = FALSE;

    int i;
    for (i = 0; i < SPRITE_RESOURCE_MAX; i++) {
        template.resources[i] = BATTLE_ANIM_SCRIPT_RES_ID(BattleAnimScript_ReadWord(system->scriptPtr));
        BattleAnimScript_Next(system);
    }

    system->lastSpriteTemplate = template;

    ManagedSprite *sprite = SpriteSystem_NewSprite(system->context->spriteSystem, system->spriteManagers[id], &template);

    int argCount = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    for (i = 0; i < argCount; i++) {
        system->scriptVars[i] = BattleAnimScript_ReadWord(system->scriptPtr);
        BattleAnimScript_Next(system);
    }

    for (; i < BATTLE_ANIM_SCRIPT_VAR_COUNT; i++) {
        system->scriptVars[i] = 0;
    }

    BattleAnimScriptSpriteFunc func = BattleAnimScript_GetSpriteFunc(funcID);
    func(system, system->context->spriteSystem, system->spriteManagers[id], sprite);
}

static void BattleAnimScriptCmd_AddSprite(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int spriteID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    SpriteTemplate template;
    int defender = BattleAnimSystem_GetDefender(system);

    template.x = BattleAnimUtil_GetBattlerPos(system, defender, BATTLE_ANIM_POSITION_MON_X);
    template.y = BattleAnimUtil_GetBattlerPos(system, defender, BATTLE_ANIM_POSITION_MON_Y);
    template.z = 0;
    template.animIdx = 0;
    template.priority = 100;
    template.plttIdx = 0;
    template.vramType = NNS_G2D_VRAM_TYPE_2DMAIN;
    template.bgPriority = 1;
    template.vramTransfer = FALSE;

    for (int i = 0; i < SPRITE_RESOURCE_MAX; i++) {
        template.resources[i] = BATTLE_ANIM_SCRIPT_RES_ID(BattleAnimScript_ReadWord(system->scriptPtr));
        BattleAnimScript_Next(system);
    }

    system->lastSpriteTemplate = template;

    ManagedSprite *sprite = SpriteSystem_NewSprite(system->context->spriteSystem, system->spriteManagers[id], &template);

    GF_ASSERT(system->sprites[spriteID] == NULL);
    system->sprites[spriteID] = sprite;
}

static void BattleAnimScriptCmd_FreeSpriteManager(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int id = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    if (system->spriteManagers[id] != NULL) {
        SpriteSystem_FreeResourcesAndManager(system->context->spriteSystem, system->spriteManagers[id]);
    }

    system->spriteManagers[id] = NULL;
}

static void BattleAnimScriptCmd_SetPokemonSpriteVisible(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    int spriteID = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int flag = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    ManagedSprite_SetDrawFlag(system->pokemonSprites[spriteID], flag);
}

static void BattleAnimScriptCmd_SetExtraParams(BattleAnimSystem *system)
{
    GF_ASSERT(FALSE);
}

static void BattleAnimScriptCmd_PlayPokemonCry(BattleAnimSystem *system)
{
    BattleAnimScript_Next(system);

    enum PokemonCryMod modulation = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    s16 pan = (s16)BattleAnimScript_ReadWord(system->scriptPtr);
    pan = BattleAnimSound_CorrectPanDirection(system, pan);
    BattleAnimScript_Next(system);

    int volume = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    int species = system->context->battlerSpecies[system->context->attacker];
    int form = system->context->battlerForms[system->context->attacker];

    PlayCryWithParams(system->context->chatotCry,
        modulation,
        species,
        form,
        pan,
        volume,
        system->context->isTransformed,
        system->heapID);
}

static void BattleAnimScriptCmd_WaitForPokemonCries(BattleAnimSystem *system)
{
    if (Sound_IsPokemonCryPlaying() == FALSE) {
        BattleAnimScript_Next(system);

        int fadeOutFrames = BattleAnimScript_ReadWord(system->scriptPtr);
        BattleAnimScript_Next(system);

        system->scriptDelay = 0;
        Sound_StopPokemonCries(fadeOutFrames);
    } else {
        system->scriptDelay = 1;
    }
}

static void BattleAnimScriptCmd_Nop11(BattleAnimSystem *)
{
    return;
}

BattleAnimScriptCmd BattleAnimSystem_GetScriptCmd(u32 id)
{
    if (id > NELEMS(sBattleAnimScriptCmdTable)) {
        return NULL;
    }

    return sBattleAnimScriptCmdTable[id];
}

int BattleAnimContext_GetUnk_01(BattleAnimContext *ctx)
{
    return ctx->unk_01;
}

s8 BattleAnimSound_CorrectPanDirection(BattleAnimSystem *system, s8 pan)
{
    int adjustedPan = pan;
    int attacker = BattleAnimSystem_GetAttacker(system);
    int defender = BattleAnimSystem_GetDefender(system);
    UNUSED(BattleAnimUtil_GetBattlerSide(system, attacker));
    UNUSED(BattleAnimUtil_GetBattlerSide(system, defender));

    if ((BattleAnimUtil_GetBattlerSide(system, attacker) == BTLSCR_PLAYER) && (BattleAnimUtil_GetBattlerSide(system, defender) == BTLSCR_ENEMY)) { // Player attacking Oponent
        // Do nothing. Branch needed to match
    } else if ((BattleAnimUtil_GetBattlerSide(system, attacker) == BTLSCR_ENEMY) && (BattleAnimUtil_GetBattlerSide(system, defender) == BTLSCR_PLAYER)) { // Opponent attacking Player
        adjustedPan *= -1;
    } else if ((BattleAnimUtil_GetBattlerSide(system, attacker) == BTLSCR_PLAYER) && (BattleAnimUtil_GetBattlerSide(system, defender) == BTLSCR_PLAYER)) { // Player attacking Player
        if (adjustedPan > 0) {
            adjustedPan *= -1;
        }
    } else if ((BattleAnimUtil_GetBattlerSide(system, attacker) == BTLSCR_ENEMY) && (BattleAnimUtil_GetBattlerSide(system, defender) == BTLSCR_ENEMY)) { // Opponent attacking Opponent
        if (adjustedPan < 0) {
            adjustedPan *= -1;
        }
    }

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        adjustedPan *= -1;
    }

    return adjustedPan;
}

s8 BattleAnimSound_CorrectStepDirection(s8 start, s8 end, s8 step)
{
    s8 adjustedStep;

    if (start < end) {
        adjustedStep = +abs(step);
    } else if (start > end) {
        adjustedStep = -abs(step);
    } else {
        adjustedStep = 0;
    }

    return adjustedStep;
}

BOOL BattleAnimSystem_GetExtraParams(BattleAnimSystem *system, int params[], int count)
{
    BattleAnimScript_Next(system);

    int available = BattleAnimScript_ReadWord(system->scriptPtr);
    BattleAnimScript_Next(system);

    if (available != count) {
        GF_ASSERT(available == count);
        return FALSE;
    }

    for (int i = 0; i < count; i++) {
        params[i] = BattleAnimScript_ReadWord(system->scriptPtr);
        BattleAnimScript_Next(system);
    }

    return TRUE;
}

SpriteTemplate BattleAnimSystem_GetLastSpriteTemplate(BattleAnimSystem *system)
{
    return system->lastSpriteTemplate;
}

int BattleAnimSystem_GetBattlerType(BattleAnimSystem *system, int battler)
{
    return system->context->battlerTypes[battler];
}

int BattleAnimSystem_GetBattlerGender(BattleAnimSystem *system, int battler)
{
    return system->context->battlerGenders[battler];
}

int BattleAnimSystem_GetBattlerSpecies(BattleAnimSystem *system, int battler)
{
    return system->context->battlerSpecies[battler];
}

int BattleAnimSystem_GetBattlerForm(BattleAnimSystem *system, int battler)
{
    return system->context->battlerForms[battler];
}

int BattleAnimSystem_GetBattlerPersonality(BattleAnimSystem *system, int battler)
{
    return system->context->battlerPersonalities[battler];
}

PokemonSprite *BattleAnimSystem_GetBattlerSprite(BattleAnimSystem *system, int battler)
{
    if (system->context->battlerSprites[battler] == NULL) {
        return NULL;
    }

    if (PokemonSprite_IsActive(system->context->battlerSprites[battler])) {
        return system->context->battlerSprites[battler];
    } else {
        return NULL;
    }
}

PaletteData *BattleAnimSystem_GetPaletteData(BattleAnimSystem *system)
{
    return system->paletteData;
}

int BattleAnimSystem_GetBattlerSpritePaletteIndex(BattleAnimSystem *system, int battler)
{
    return system->context->pokemonSpriteData[battler]->palette;
}

int BattleAnimSystem_GetBattlerSpriteNarcID(BattleAnimSystem *system, int battler)
{
    return system->context->pokemonSpriteData[battler]->narcID;
}

int BattleAnimSystem_GetBattlerSpriteOffset(BattleAnimSystem *system, int battler)
{
    return system->context->pokemonSpriteData[battler]->yOffset;
}

BOOL BattleAnimSystem_IsDoubleBattle(BattleAnimSystem *system)
{
    return (system->context->battleType & BATTLE_TYPE_DOUBLES) ? TRUE : FALSE;
}

BOOL BattleAnimSystem_IsBattlerSemiInvulnerable(BattleAnimSystem *system, int battler)
{
    return (system->context->battlerMoveEffects[battler] & MOVE_EFFECT_SEMI_INVULNERABLE) ? TRUE : FALSE;
}

int BattleAnimSystem_GetPokemonSpritePriority(BattleAnimSystem *system)
{
    if (BattleAnimSystem_IsContest(system) == TRUE) {
        return 2;
    } else {
        return 1;
    }
}

enum BgLayer BattleAnimSystem_GetBgLayer(BattleAnimSystem *system, int bg)
{
    enum BgLayer bgLayers[][3] = {
        { BATTLE_BG_WINDOW, BATTLE_BG_BASE, BATTLE_BG_EFFECT },
        { BATTLE_BG_WINDOW, BATTLE_BG_BASE, BATTLE_BG_EFFECT }
    };

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        return bgLayers[1][bg];
    } else {
        return bgLayers[0][bg];
    }
}

int BattleAnimSystem_GetBgID(BattleAnimSystem *system, int bg)
{
    int bgIDs[][3] = {
        { BATTLE_BG_INTERNAL_ID_WINDOW, BATTLE_BG_INTERNAL_ID_BASE, BATTLE_BG_INTERNAL_ID_EFFECT },
        { BATTLE_BG_INTERNAL_ID_WINDOW, BATTLE_BG_INTERNAL_ID_BASE, BATTLE_BG_INTERNAL_ID_EFFECT }
    };

    if (BattleAnimSystem_IsContest(system) == TRUE) {
        return bgIDs[1][bg];
    } else {
        return bgIDs[0][bg];
    }
}

int BattleAnimSystem_GetBgPriority(BattleAnimSystem *system, int bg)
{
    switch (bg) {
    case BATTLE_ANIM_BG_WINDOW:
        UNUSED(BattleAnimSystem_IsContest(system));
        return BATTLE_BG_PRIORITY_WINDOW;
    case BATTLE_ANIM_BG_BASE:
        UNUSED(BattleAnimSystem_IsContest(system));
        return BATTLE_BG_PRIORITY_BASE;
    case BATTLE_ANIM_BG_EFFECT:
        UNUSED(BattleAnimSystem_IsContest(system));
        return BATTLE_BG_PRIORITY_EFFECT;
    case BATTLE_ANIM_BG_POKEMON:
        return BattleAnimSystem_GetPokemonSpritePriority(system);
    }
}

void BattleAnimSystem_LoadBattleBgTiles(BattleAnimSystem *system, enum BgLayer layer)
{
    Bg_LoadTiles(system->bgConfig, layer, system->context->bgTiles, 0x10000, 0);
}

void BattleAnimSystem_LoadBattleBgPaletteBuffer(BattleAnimSystem *system)
{
    PaletteData_LoadBuffer(system->paletteData, system->context->bgPaletteBuffer, PLTTBUF_MAIN_BG, 0, PALETTE_SIZE_BYTES * 16);
}

BOOL BattleAnimSystem_ShouldBattlerSpriteBeFlipped(BattleAnimSystem *system, int battlerRole)
{
    int battler = BattleAnimSystem_GetBattlerWithRole(system, battlerRole);
    int form = system->context->battlerForms[battler];

    if (BattleAnimSystem_IsContest(system) == TRUE && IsFormSymmetrical(BattleAnimSystem_GetBattlerSpecies(system, battler), form) == TRUE) {
        return TRUE;
    }

    return FALSE;
}

static const int sBgNarcIndices[][BG_NARC_MEMBER_COUNT] = {
    { 0x41, 0x123, 0x3E, 0x3F, 0x40 },
    { 0x41, 0x123, 0x3E, 0x3F, 0x40 },
    { 0x41, 0x123, 0x3E, 0x3F, 0x40 },
    { 0x41, 0x123, 0x3E, 0x3F, 0x40 },
    { 0x41, 0x123, 0x3E, 0x3F, 0x40 },
    { 0x41, 0x141, 0x3E, 0x3F, 0x40 },
    { 0x45, 0x124, 0x42, 0x43, 0x44 },
    { 0x45, 0x145, 0x42, 0x43, 0x44 },
    { 0x45, 0x148, 0x42, 0x43, 0x44 },
    { 0x46, 0x125, 0x47, 0x47, 0x47 },
    { 0x46, 0x125, 0x47, 0x47, 0x47 },
    { 0x46, 0x13F, 0x47, 0x47, 0x47 },
    { 0x46, 0x140, 0x47, 0x47, 0x47 },
    { 0x46, 0x147, 0x47, 0x47, 0x47 },
    { 0x4C, 0x126, 0x48, 0x48, 0x48 },
    { 0x4C, 0x128, 0x48, 0x48, 0x48 },
    { 0x4C, 0x130, 0x48, 0x48, 0x48 },
    { 0x4C, 0x138, 0x48, 0x48, 0x48 },
    { 0x4C, 0x130, 0x48, 0x48, 0x48 },
    { 0x51, 0x129, 0x52, 0x52, 0x50 },
    { 0x59, 0x12B, 0x56, 0x57, 0x58 },
    { 0x5F, 0x12D, 0x5C, 0x5D, 0x5E },
    { 0x63, 0x12E, 0x60, 0x61, 0x62 },
    { 0x64, 0x12F, 0x65, 0x65, 0x65 },
    { 0x66, 0x131, 0x67, 0x67, 0x67 },
    { 0x69, 0x132, 0x6A, 0x6A, 0x68 },
    { 0x6F, 0x133, 0x6E, 0x6E, 0x6E },
    { 0x6F, 0x153, 0x6E, 0x6E, 0x6E },
    { 0x70, 0x134, 0x71, 0x71, 0x71 },
    { 0x70, 0x135, 0x71, 0x71, 0x71 },
    { 0x70, 0x134, 0x71, 0x71, 0x71 },
    { 0x77, 0x137, 0x74, 0x75, 0x76 },
    { 0x77, 0x137, 0x74, 0x75, 0x76 },
    { 0x77, 0x137, 0x74, 0x75, 0x76 },
    { 0x7C, 0x13B, 0x7D, 0x7D, 0x7D },
    { 0x81, 0x13D, 0x82, 0x82, 0x80 },
    { 0x83, 0x13E, 0x84, 0x84, 0x85 },
    { 0x8A, 0x143, 0x88, 0x89, 0x89 },
    { 0x8B, 0x144, 0x8C, 0x8C, 0x8C },
    { 0x8D, 0x146, 0x8E, 0x8E, 0x8E },
    { 0x92, 0x149, 0x8F, 0x90, 0x91 },
    { 0x96, 0x14A, 0x93, 0x94, 0x95 },
    { 0x97, 0x14B, 0x98, 0x98, 0x98 },
    { 0x99, 0x14C, 0x9A, 0x9A, 0x9A },
    { 0x9B, 0x14D, 0x9C, 0x9C, 0x9C },
    { 0xA0, 0x14E, 0x9D, 0x9E, 0x9F },
    { 0xA1, 0x14F, 0xA2, 0xA2, 0xA2 },
    { 0x34, 0x11E, 0x35, 0x35, 0x35 },
    { 0xA3, 0x150, 0xA4, 0xA5, 0xA4 },
    { 0xA3, 0x152, 0xA4, 0xA5, 0xA4 },
    { 0xA6, 0x151, 0xA8, 0xA7, 0xA7 },
    { 0x4E, 0x127, 0x4F, 0x4F, 0x4F },
    { 0x5A, 0x12C, 0x5B, 0x5B, 0x5B },
    { 0x55, 0x12A, 0x53, 0x53, 0x53 },
    { 0x72, 0x136, 0x73, 0x73, 0x73 },
    { 0x7A, 0x13A, 0x7B, 0x7B, 0x7B },
    { 0x78, 0x139, 0x79, 0x79, 0x79 },
    { 0x86, 0x142, 0x87, 0x87, 0x87 }
};

int BattleAnimSystem_GetBgNarcMemberIndex(int bgID, enum BgNarcMemberType type)
{
    return sBgNarcIndices[bgID][type];
}

BattleMonOBJData *BattleMonOBJData_New(BattleSystem *battleSys, enum HeapID heapID, int battlerIdx)
{
    int i;
    int sPriorityByBattlerType[] = { 0, 0, 20, 10, 10, 20 };
    BattleMonOBJData *btlMonObjData = Heap_Alloc(heapID, sizeof(BattleMonOBJData));

    btlMonObjData->heapID = heapID;
    btlMonObjData->battlerIdx = battlerIdx;
    btlMonObjData->spriteContext.spriteSys = BattleSystem_GetSpriteSystem(battleSys);
    btlMonObjData->spriteContext.spriteMan = BattleSystem_GetSpriteManager(battleSys);
    btlMonObjData->spriteContext.plttData = BattleSystem_GetPaletteData(battleSys);

    {
        for (i = 0; i < 4; i++) {
            btlMonObjData->managedSprites[i] = NULL;
            btlMonObjData->pokemonSpriteDataArray[i] = BattleSystem_GetPokemonSpriteDataByIndex(battleSys, i);
        }

        BattleSystem_SetBattlerTypes(battleSys, &(btlMonObjData->battlerTypes[0]));
        BattleSystem_PopulateMonSprites(battleSys, &(btlMonObjData->pokemonSprites[0]));
    }

    {
        int spriteResIDs[6];
        NARC *spriteNarc;

        spriteNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, heapID);

        for (i = 0; i < 4; i++) {
            if ((i != btlMonObjData->battlerIdx) && (btlMonObjData->battlerIdx != 0xFF)) {
                continue;
            }

            if (btlMonObjData->pokemonSprites[i] == NULL) {
                continue;
            }

            spriteResIDs[0] = 55555 + i + ((btlMonObjData->battlerIdx) * 5000);
            spriteResIDs[1] = 55555 + i + ((btlMonObjData->battlerIdx) * 5000);
            spriteResIDs[2] = 55555 + i + ((btlMonObjData->battlerIdx) * 5000);
            spriteResIDs[3] = 55555 + i + ((btlMonObjData->battlerIdx) * 5000);
            spriteResIDs[4] = 0;
            spriteResIDs[5] = 0;

            SpriteSystem_LoadCharResObjFromOpenNarc(btlMonObjData->spriteContext.spriteSys, btlMonObjData->spriteContext.spriteMan, spriteNarc, 76, FALSE, NNS_G2D_VRAM_TYPE_2DMAIN, spriteResIDs[SPRITE_RESOURCE_CHAR]);
            SpriteSystem_LoadPaletteBufferFromOpenNarc(btlMonObjData->spriteContext.plttData, 2, btlMonObjData->spriteContext.spriteSys, btlMonObjData->spriteContext.spriteMan, spriteNarc, 75, FALSE, NNS_G2D_VRAM_TYPE_2DMAIN, 1, spriteResIDs[SPRITE_RESOURCE_PLTT]);
            SpriteSystem_LoadCellResObjFromOpenNarc(btlMonObjData->spriteContext.spriteSys, btlMonObjData->spriteContext.spriteMan, spriteNarc, 77, FALSE, spriteResIDs[SPRITE_RESOURCE_CELL]);
            SpriteSystem_LoadAnimResObjFromOpenNarc(btlMonObjData->spriteContext.spriteSys, btlMonObjData->spriteContext.spriteMan, spriteNarc, 78, FALSE, spriteResIDs[SPRITE_RESOURCE_ANIM]);
        }

        NARC_dtor(spriteNarc);
    }

    {
        int battler;
        int narcID;
        int paletteIdx;
        void *tiles;
        int spriteResIDs[6];
        ManagedSprite *managedSprite;

        for (battler = 0; battler < 4; battler++) {
            if ((battler != btlMonObjData->battlerIdx) && (btlMonObjData->battlerIdx != 0xFF)) {
                continue;
            }

            btlMonObjData->resourceIDs[battler] = 55555 + battler + ((btlMonObjData->battlerIdx) * 5000);

            spriteResIDs[0] = 55555 + battler + ((btlMonObjData->battlerIdx) * 5000);
            spriteResIDs[1] = 55555 + battler + ((btlMonObjData->battlerIdx) * 5000);
            spriteResIDs[2] = 55555 + battler + ((btlMonObjData->battlerIdx) * 5000);
            spriteResIDs[3] = 55555 + battler + ((btlMonObjData->battlerIdx) * 5000);
            spriteResIDs[4] = 0;
            spriteResIDs[5] = 0;

            narcID = btlMonObjData->pokemonSpriteDataArray[battler]->narcID;
            paletteIdx = btlMonObjData->pokemonSpriteDataArray[battler]->palette;
            tiles = btlMonObjData->pokemonSpriteDataArray[battler]->tiles;

            {
                int resourceIdx;
                SpriteTemplate spriteTemplate;
                PokemonSprite *pokemonSprite;
                s16 centerX, centerY;

                pokemonSprite = btlMonObjData->pokemonSprites[battler];

                if (pokemonSprite != NULL) {
                    centerX = PokemonSprite_GetAttribute(pokemonSprite, MON_SPRITE_X_CENTER);
                    centerY = PokemonSprite_GetAttribute(pokemonSprite, MON_SPRITE_Y_CENTER);
                    centerY -= PokemonSprite_GetAttribute(pokemonSprite, MON_SPRITE_SHADOW_HEIGHT);
                } else {
                    continue;
                }

                spriteTemplate.x = centerX;
                spriteTemplate.y = centerY;
                spriteTemplate.z = 0;
                spriteTemplate.animIdx = 0;
                spriteTemplate.priority = sPriorityByBattlerType[btlMonObjData->battlerTypes[battler]];
                spriteTemplate.plttIdx = 0;
                spriteTemplate.vramType = NNS_G2D_VRAM_TYPE_2DMAIN;
                spriteTemplate.bgPriority = 1;
                spriteTemplate.vramTransfer = FALSE;

                for (resourceIdx = 0; resourceIdx < 6; resourceIdx++) {
                    spriteTemplate.resources[resourceIdx] = spriteResIDs[resourceIdx];
                }

                managedSprite = SpriteSystem_NewSprite(btlMonObjData->spriteContext.spriteSys, btlMonObjData->spriteContext.spriteMan, &spriteTemplate);
                ManagedSprite_TickFrame(managedSprite);
                btlMonObjData->managedSprites[battler] = managedSprite;

                if (pokemonSprite == NULL) {
                    ManagedSprite_SetDrawFlag(managedSprite, 0);
                } else if (PokemonSprite_IsActive(pokemonSprite) == 0) {
                    ManagedSprite_SetDrawFlag(managedSprite, 0);
                } else {
                    int isHidden = PokemonSprite_GetAttribute(pokemonSprite, MON_SPRITE_HIDE);

                    if (isHidden == 1) {
                        ManagedSprite_SetDrawFlag(managedSprite, 0);
                    } else if (BattleStage_IsSpriteStreamed(battler)) {
                        // These copies only sit over the battler's sprite, which goes on
                        // drawing; it animates its Gen 5 stream, which a still 80x80 frame A
                        // over it would double, so the sprite shows alone
                        ManagedSprite_SetDrawFlag(managedSprite, 0);
                    }
                }

                if (pokemonSprite != NULL) {
                    NNSG2dImageProxy *imageProxy;

                    imageProxy = Sprite_GetImageProxy(managedSprite->sprite);
                    VramTransfer_Request(NNS_GFD_DST_2D_OBJ_CHAR_MAIN, imageProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN], tiles, 10 * 10 * ((8 / 2) * 8));
                }

                if (pokemonSprite != NULL) {
                    NNSG2dImagePaletteProxy *paletteProxy;
                    int paletteOffset;

                    paletteProxy = Sprite_GetPaletteProxy(managedSprite->sprite);
                    paletteOffset = PlttTransfer_GetPlttOffset(paletteProxy, NNS_G2D_VRAM_TYPE_2DMAIN);

                    PaletteData_LoadBufferFromFileStart(btlMonObjData->spriteContext.plttData, narcID, paletteIdx, btlMonObjData->heapID, PLTTBUF_MAIN_OBJ, PALETTE_SIZE_BYTES, PLTT_DEST(paletteOffset));
                }
            }
        }
    }

    return btlMonObjData;
}

BattleMonOBJData *BattleMonOBJData_NewAll(BattleSystem *battleSys, enum HeapID heapID)
{
    return BattleMonOBJData_New(battleSys, heapID, 0xFF);
}

void BattleMonOBJData_Free(BattleMonOBJData *btlMonObjData)
{
    for (int i = 0; i < 4; i++) {
        if (btlMonObjData->managedSprites[i] == NULL) {
            continue;
        }

        SpriteManager_UnloadCharObjById(btlMonObjData->spriteContext.spriteMan, btlMonObjData->resourceIDs[i]);
        SpriteManager_UnloadPlttObjById(btlMonObjData->spriteContext.spriteMan, btlMonObjData->resourceIDs[i]);
        Sprite_DeleteAndFreeResources(btlMonObjData->managedSprites[i]);
    }

    Heap_Free(btlMonObjData);
}

void BattleMonOBJData_FreeForBattler(BattleMonOBJData *btlMonObjData, int unused)
{
    for (int i = 0; i < 4; i++) {
        if (btlMonObjData->managedSprites[i] == NULL) {
            continue;
        }

        SpriteManager_UnloadCharObjById(btlMonObjData->spriteContext.spriteMan, btlMonObjData->resourceIDs[i]);
        SpriteManager_UnloadPlttObjById(btlMonObjData->spriteContext.spriteMan, btlMonObjData->resourceIDs[i]);
        Sprite_DeleteAndFreeResources(btlMonObjData->managedSprites[i]);
    }

    Heap_Free(btlMonObjData);
}

int BattleMonOBJData_GetBattlerType(BattleMonOBJData *btlMonObjData)
{
    GF_ASSERT(btlMonObjData != NULL);
    return btlMonObjData->battlerTypes[btlMonObjData->battlerIdx];
}
