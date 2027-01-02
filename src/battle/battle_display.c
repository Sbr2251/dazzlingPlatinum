#include "battle/battle_textbox.h"
#include "battle/battle_debug.h"
#include "battle/battle_display.h"
#include "battle/battle_gen5_cam.h"
#include "battle/battle_gen5_dialogue.h"
#include "battle/battle_hud.h"
#include "battle/battle_learn_move_wide.h"
#include "battle/battle_stage.h"
#include "port/mega_cinematic.h"

#include <nitro.h>
#include <string.h>

#include "constants/battle/battle_anim.h"
#include "constants/battle/battle_controller.h"
#include "constants/battle/battle_script.h"
#include "constants/heap.h"
#include "constants/sound.h"
#include "constants/species.h"
#include "generated/battle_boot_states.h"
#include "generated/battle_message_tags.h"
#include "generated/items.h"
#include "generated/trainer_classes.h"

#include "struct_decls/battle_system.h"
#include "struct_defs/battler_data.h"
#include "struct_defs/fraction.h"
#include "struct_defs/move_animation.h"
#include "struct_defs/sprite_animation_frame.h"
#include "struct_defs/trainer.h"

#include "battle/battle_admin_win.h"
#include "battle/btlcmd.h"
#include "battle/battle_anim_battler_context.h"
#include "battle/battle_context.h"
#include "battle/battle_controller.h"
#include "battle/battle_lib.h"
#include "battle/battle_events.h"
#include "battle/battle_main.h"
#include "battle/battle_subscreen.h"
#include "battle/battle_system.h"
#include "battle/common.h"
#include "battle/healthbox.h"
#include "battle/idle_bounce_anim.h"
#include "battle/message_defs.h"
#include "battle/party_gauge.h"
#include "battle/trainer_ai.h"
#include "battle_anim/battle_anim_system.h"
#include "battle_anim/const_ov12_0223B0A0.h"
#include "battle_anim/ov12_02235E94.h"
#include "battle_anim/ov12_02237EFC.h"
#include "battle_anim/ov12_022380BC.h"
#include "battle_anim/struct_ball_rotation_decl.h"
#include "battle_anim/struct_ov12_02223764.h"
#include "battle_anim/struct_ov12_02235FE0_decl.h"
#include "battle_anim/struct_ov12_02236030.h"
#include "battle_anim/struct_ov12_02237728.h"
#include "battle_anim/struct_ov12_02237F38.h"
#include "battle_anim/struct_ov12_022380DC.h"
#include "battle_sub_menus/battle_bag.h"
#include "battle_sub_menus/battle_bag_utils.h"
#include "battle_sub_menus/battle_party.h"

#include "assert.h"
#include "fx_particles.h"
#include "gx_layers.h"
#include "port/postfx.h"
#include "port/sim_battle3d.h"
#include "port/sim_config_prj.h"
#include "port/sim_wide.h"
#include "bg_window.h"
#include "brightness_controller.h"
#include "character_sprite.h"
#include "enums.h"
#include "flags.h"
#include "graphics.h"
#include "heap.h"
#include "item.h"
#include "message.h"
#include "move_table.h"
#include "battle/totem_aura.h"
#include "narc.h"
#include "palette.h"
#include "party.h"
#include "pokemon.h"
#include "pokemon_anim.h"
#include "pokemon_sprite.h"
#include "render_window.h"
#include "sound.h"
#include "sound_playback.h"
#include "sprite_system.h"
#include "sys_task.h"
#include "sys_task_manager.h"
#include "system.h"
#include "text.h"
#include "totem_battle.h"
#include "trainer_info.h"
#include "unk_0201567C.h"

#include "res/text/bank/battle_strings.h"

typedef struct TrainerEncounterData {
    BattleSystem *battleSys;
    Terrain *terrain;
    ManagedSprite *managedSprite;
    u8 command;
    u8 battler;
    u8 state;
    u8 face;
    s16 targetX;
    u16 ballFlashStarted : 1;
    u16 padding_12_1 : 15;
    int battlerType;
    int delay;
    int enterFrameCount;
} TrainerEncounterData;
static int BattleDisplay_LayoutType(int battlerType);
static void BattleDisplay_TotemStepAsideTask(SysTask *task, void *data);

static void Task_SetEncounter(SysTask *task, void *data);
static void Task_SetGiratinaEncounter(SysTask *task, void *data);
static void Task_ShowEncounter(SysTask *task, void *data);
static void Task_ShowPokemon(SysTask *task, void *data);
static void Task_ReturnPokemon(SysTask *task, void *data);
static void Task_OpenCaptureBall(SysTask *task, void *data);
static void Task_SetTrainerEncounter(SysTask *task, void *data);
static void Task_ThrowTrainerBall(SysTask *task, void *data);
static void Task_SlideTrainerIn(SysTask *task, void *data);
static void Task_SlideTrainerOut(SysTask *task, void *data);
static void Task_SlideHealthBoxIn(SysTask *task, void *data);
static void Task_SlideHealthBoxOut(SysTask *task, void *data);
static void Task_PlayerSetCommandSelection(SysTask *task, void *data);
static void Task_TrainerSetCommandSelection(SysTask *task, void *data);
static void Task_LinkSetCommandSelection(SysTask *task, void *data);
static void Task_SafariPokemonSetCommandSelection(SysTask *task, void *data);
static void Task_PalParkPokemonSetCommandSelection(SysTask *task, void *data);
static void Task_RecordingSetCommandSelection(SysTask *task, void *data);
static void Task_PlayerShowMoveSelectMenu(SysTask *task, void *data);
static void Task_TrainerShowMoveSelectMenu(SysTask *task, void *data);
static void Task_LinkShowMoveSelectMenu(SysTask *task, void *data);
static void Task_RecordingShowMoveSelectMenu(SysTask *task, void *data);
static void Task_PlayerShowTargetSelectMenu(SysTask *task, void *data);
static void Task_TrainerShowTargetSelectMenu(SysTask *task, void *data);
static void Task_LinkShowTargetSelectMenu(SysTask *task, void *data);
static void Task_RecordingShowTargetSelectMenu(SysTask *task, void *data);
static void Task_PlayerShowBagMenu(SysTask *task, void *data);
static void Task_TrainerShowBagMenu(SysTask *task, void *data);
static void Task_LinkShowBagMenu(SysTask *task, void *data);
static void Task_RecordingShowBagMenu(SysTask *task, void *data);
static void Task_PlayerShowPartyMenu(SysTask *task, void *data);
static void Task_TrainerShowPartyMenu(SysTask *task, void *data);
static void Task_LinkShowPartyMenu(SysTask *task, void *data);
static void AffinePulseTask(SysTask *task, void *data);
static void Task_RecordingShowPartyMenu(SysTask *task, void *data);
static void Task_PlayerShowYesNoMenu(SysTask *task, void *data);
static void Task_TrainerShowYesNoMenu(SysTask *task, void *data);
static void Task_LinkShowYesNoMenu(SysTask *task, void *data);
static void Task_RecordingShowYesNoMenu(SysTask *task, void *data);
static void Task_SetMoveAnimation(SysTask *task, void *data);
static void Task_FlickerBattler(SysTask *task, void *data);
static void Task_UpdateHPGauge(SysTask *task, void *data);
static void Task_UpdateExpGauge(SysTask *task, void *data);
static void Task_PlayFaintingSequence(SysTask *task, void *data);
static void Task_FadeOut(SysTask *task, void *data);
static void Task_ToggleVanish(SysTask *task, void *data);
static void Task_PlayLevelUpAnimation(SysTask *task, void *data);
static void Task_WaitForBattleMessagePrint(SysTask *task, void *data);
static void Task_WaitForAlertMessagePrint(SysTask *task, void *data);
// The intro fills every palette with the background colour, then brings
// back what the snapshot held. Only slots that were really loaded when the
// snapshot was taken may come back: trainer back sprites load afterwards,
// into the next free slot, and a count guessed from the battle type
// overwrites the hero in wild doubles and totems, where the enemy side has
// no send-out balls. The balls are what make the counts differ at all.
static void BattleDisplay_RestoreSavedPalettes(BattleSystem *battleSys, PaletteData *paletteData)
{
    const u16 *saved[2] = { BattleSystem_GetSavedBgPalettes(battleSys), BattleSystem_GetSavedObjPalettes(battleSys) };
    u16 masks[2] = { BattleSystem_GetSavedBgPaletteMask(battleSys), BattleSystem_GetSavedObjPaletteMask(battleSys) };
    enum PaletteBufferID buffers[2] = { PLTTBUF_MAIN_BG, PLTTBUF_MAIN_OBJ };

    for (int i = 0; i < 2; i++) {
        u16 *dest = PaletteData_GetUnfadedBuffer(paletteData, buffers[i]);

        for (int slot = 0; slot < 7; slot++) {
            if (masks[i] & (1 << slot)) {
                MI_CpuCopy16(saved[i] + slot * PALETTE_SIZE, dest + slot * PALETTE_SIZE, PALETTE_SIZE_BYTES);
            }
        }
    }
}

static void SysTask_SetupUI(SysTask *task, void *data);
static void Task_ForgetMove(SysTask *task, void *data);
static void Task_SetMosaic(SysTask *task, void *data);
static void Task_ShowPartyGauge(SysTask *task, void *data);
static void Task_HidePartyGauge(SysTask *task, void *data);
static void Task_SpriteToOAM(SysTask *task, void *data);
static void Task_OAMToSprite(SysTask *task, void *data);
static PokemonSprite *BattleDisplay_NewPokemonSprite(BattleSystem *battleSys, PokemonSpriteManager *monSpriteMan, PokemonSpriteTemplate *spriteTemplate, int x, int y, int z, int yOffset, int height, int xOffset, int shadowSize, int battler, SpriteAnimFrame *animFrames, PokemonSpriteCallback *callback);
static void LoadRecallMessage(BattleSystem *battleSys, BattlerData *battlerData, RecallMsgMessage *message, BattleMessage *battleMsg);
static void LoadSendOutMessage(BattleSystem *battleSys, BattlerData *battlerData, SendOutMsgMessage *message, BattleMessage *battleMsg);
static void LoadBattleStartMessage(BattleSystem *battleSys, BattlerData *battlerData, BattleMessage *battleMsg);
static void LoadLeadMonMessage(BattleSystem *battleSys, BattlerData *battlerData, LeadMonMsgMessage *message, BattleMessage *battleMsg);
static void LoadResultMessage(BattleSystem *battleSys, BattlerData *battlerData, BattleMessage *battleMsg);
static void LoadEscapeMessage(BattleSystem *battleSys, BattlerData *battlerData, EscapeMsgMessage *message, BattleMessage *battleMsg);
static void LoadForfeitMessage(BattleSystem *battleSys, BattlerData *battlerData, BattleMessage *battleMsg);
static ManagedSprite *BattleDisplay_NewManagedSpriteTrainer(BattleSystem *battleSys, int side, int trainerClass, int battlerType, s16 x, s16 y);
static void BattleDisplay_PlayMoveAnimation(BattleSystem *battleSys, BattlerData *battlerData, BattleAnimSystem *battleAnimSystem, MoveAnimation *animation);
static void BattleDisplay_PopulateBattlerContext(BattleSystem *battleSys, MoveAnimation *animation, BattlerSpriteContext *battlerSpriteCtx, int battler);
static void BattleDisplay_GetAnimHideFlags(u8 *hideHealthboxes, u8 *hideShadows, int animMode, int secondaryAnimID, u16 move);
static BOOL BattleDisplay_AdvanceTrainerThrowAnim(TrainerEncounterData *trainerEncounterData, ManagedSprite *unused);
static void SysTask_ScreenFlashForThrow(SysTask *task, void *data);
static void BattleDisplay_StopPlayback(BattleSystem *battleSys);
static void BattleDisplay_StopPlaybackAlt(BattleSystem *battleSys);
static u8 BattleDisplay_GetLinkTrainerClass(BattleSystem *battleSys, u8 battler, u8 trainerClass);

// ---- Gen 5 script-driven intro (battle_gen5_cam.c) ----
// ThrowPokeball starts the Gen 5 send-out; PokemonSlideIn shows the mon when the Gen 5 ball
// opens, the healthbox slides in after the Gen 5 landing and the next script command waits
// for the Gen 5 camera. No legacy 2D ball, ball-open particles or screen flash run.
#define GEN5_MSG_WAIT_MAX_FRAMES 240
#define GEN5_OPP_THROW_DELAY_VBLANKS 9
static int sGen5MsgWaitTasks; // battle messages still printing
static u8 sGen5ShowPending[MAX_BATTLERS]; // PokemonSlideIn waits on the Gen 5 ball
static u8 sGen5HudGate[MAX_BATTLERS]; // the healthbox waits on the Gen 5 landing

static BOOL Gen5IntroScripted(BattleSystem *battleSys)
{
    u32 battleType = BattleSystem_GetBattleType(battleSys);

    if (!SIM_Battle3D_IsEnabled() || !BattleGen5Cam_IsDriving()) {
        return FALSE;
    }
    // Singles only: doubles, link and tag battles keep the legacy 2D timeline (the Gen 5
    // camera then materializes their mons at the visible edge)
    return (battleType & (BATTLE_TYPE_DOUBLES | BATTLE_TYPE_LINK | BATTLE_TYPE_TAG)) == 0;
}

// The OBJ copies of the 2D mons layer them over the 2D thrown ball. In Gen 5 mode the mons
// are 3D billboards, so a copy would only draw a stray 2D mon over the arena.
static BattleMonOBJData *BattleDisplay_NewMonOBJData(BattleSystem *battleSys)
{
    if (SIM_Battle3D_IsEnabled()) {
        return NULL;
    }
    return BattleMonOBJData_NewAll(battleSys, HEAP_ID_BATTLE);
}

static BOOL Gen5MessagePrinting(void)
{
    return sGen5MsgWaitTasks > 0;
}

typedef struct Gen5ThrowCue {
    u8 battler;
    u8 state;
    u16 frames;
    u32 textDoneVblank;
} Gen5ThrowCue;

// The throw starts once the send-out message has printed (battle.gif f250 / f360) and the
// throw sound fires on the Gen 5 release (G3)
static void Task_Gen5ThrowCue(SysTask *task, void *data)
{
    Gen5ThrowCue *cue = data;

    cue->frames++;
    switch (cue->state) {
    case 0:
        if (cue->frames < 2 || (Gen5MessagePrinting() && cue->frames < GEN5_MSG_WAIT_MAX_FRAMES)) {
            break;
        }
        // The opponent's tray slides out first (text done f244, throw f250); the player
        // throws as soon as "Go! X!" is out (f358 -> f360)
        cue->textDoneVblank = gSystem.vblankCounter;
        cue->state = (cue->battler & 1) ? 1 : 2;
        break;
    case 1:
        if (gSystem.vblankCounter - cue->textDoneVblank < GEN5_OPP_THROW_DELAY_VBLANKS) {
            break;
        }
        cue->state = 2;
        // fall through
    case 2:
        BattleGen5Cam_SetSendOutHeld(cue->battler, FALSE);
        // The BW2 text strip fades as the throw starts (wild battles have no tray
        // whose PartyGauge_Hide would trigger it).
        BattleTextbox_HideStrip();
        cue->state = 3;
        break;
    case 3:
        if (BattleGen5Cam_IsBallReleased(cue->battler)) {
            Sound_PlayEffect(SEQ_SE_DP_NAGERU_sseq);
            cue->state++;
        }
        break;
    default:
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static const u16 sFadeColors[] = {
    RGB(0, 0, 0),
    RGB(23, 20, 28),
    RGB(31, 31, 15),
    RGB(16, 23, 30),
    RGB(31, 22, 30),
    RGB(23, 30, 20),
    RGB(21, 31, 25),
    RGB(12, 25, 30),
    RGB(30, 27, 10),
    RGB(31, 24, 16),
    RGB(29, 30, 30),
    RGB(31, 17, 10),
    RGB(31, 9, 10),
    RGB(14, 14, 17),
    RGB(31, 24, 28),
    RGB(17, 26, 31),
    RGB(30, 8, 5),
};

void BattleDisplay_InitTaskSetupUI(BattleSystem *battleSys, BattlerData *battlerData)
{
    UISetupTaskData *uiSetupTaskData = (UISetupTaskData *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(UISetupTaskData));
    uiSetupTaskData->battleSys = battleSys;
    uiSetupTaskData->step = 0;
    uiSetupTaskData->frameCount = 0;
    uiSetupTaskData->fadeStep = 0;

    sGen5MsgWaitTasks = 0;
    memset(sGen5ShowPending, 0, sizeof(sGen5ShowPending));
    memset(sGen5HudGate, 0, sizeof(sGen5HudGate));

    SysTask_Start(SysTask_SetupUI, uiSetupTaskData, 0);
}

typedef struct MonEncounterData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    PokemonSprite *sprite;
    Terrain *terrain;
    u8 command;
    u8 battler;
    u8 state;
    u8 face;
    s16 targetPos;
    u16 species;
    enum PokemonCryMod cryMod;
    int battlerType;
    int delay;
    int nature;
    BOOL isShiny;
    u8 formNum;
    u8 padding_2D[3];
} MonEncounterData;

void BattleDisplay_InitTaskSetEncounter(BattleSystem *battleSys, BattlerData *battlerData, MonEncounterMessage *message)
{
    BOOL isShiny;
    PokemonSpriteTemplate spriteTemplate;
    PokemonSpriteManager *spriteMan = BattleSystem_GetPokemonSpriteManager(battleSys);
    SpriteAnimFrame animFrames[MAX_ANIMATION_FRAMES];
    MonEncounterData *monEncounterData;
    int battleType = BattleSystem_GetBattleType(battleSys);
    u8 yOffset;
    s8 height;
    s8 shadowXOffset;
    u8 shadowSize;

    monEncounterData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(MonEncounterData));

    monEncounterData->state = 0;

    if (battlerData->battlerType & BATTLER_THEM) {
        monEncounterData->face = FACE_FRONT;
        monEncounterData->terrain = BattleSystem_GetTerrainForSide(battleSys, BATTLE_SIDE_ENEMY);
        ManagedSprite_SetPositionXY(monEncounterData->terrain->managedSprite, gEncounterCoords[battlerData->battlerType & BATTLER_THEM][0], 8 * 11);
    } else {
        monEncounterData->face = FACE_BACK;
        monEncounterData->terrain = BattleSystem_GetTerrainForSide(battleSys, BATTLE_SIDE_PLAYER);
        ManagedSprite_SetPositionXY(monEncounterData->terrain->managedSprite, gEncounterCoords[battlerData->battlerType & BATTLER_THEM][0], 128 + 8);
    }

    isShiny = !!message->isShiny;

    BuildPokemonSpriteTemplate(&spriteTemplate, message->species, message->gender, monEncounterData->face, isShiny, message->formNum, message->personality);

    yOffset = LoadPokemonSpriteYOffset(message->species, message->gender, monEncounterData->face, message->formNum, message->personality);

    PokemonSprite_LoadYOffset(battlerData->narc, &height, message->species);
    PokemonSprite_LoadXOffsetShadow(battlerData->narc, &shadowXOffset, message->species);
    PokemonSprite_LoadShadowSize(battlerData->narc, &shadowSize, message->species);
    PokemonSprite_LoadAnimFrames(battlerData->narc, &animFrames[0], message->species, battlerData->battlerType);

    monEncounterData->sprite = battlerData->monSprite = BattleDisplay_NewPokemonSprite(battleSys,
        spriteMan,
        &spriteTemplate,
        gEncounterCoords[BattleDisplay_LayoutType(battlerData->battlerType)][0],
        gEncounterCoords[battlerData->battlerType][1],
        gEncounterCoords[battlerData->battlerType][2],
        yOffset,
        height,
        shadowXOffset,
        shadowSize,
        battlerData->battler,
        &animFrames[0],
        NULL);

    if (monEncounterData->face == FACE_FRONT) {
        PokemonSprite_StartFade(monEncounterData->sprite, 8, 8, 0, 0);
    }

    if (monEncounterData->face == FACE_FRONT && (BattleSystem_GetBattleStatusMask(battleSys) & BATTLE_STATUS_GIRATINA)) {
        int v10 = ((24 * 8) - -80) / 2;
        int spriteYCenter = PokemonSprite_GetAttribute(monEncounterData->sprite, MON_SPRITE_Y_CENTER);

        PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_SHADOW_SIZE, 0);
        PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, 256 - 64);
        PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_Y_CENTER, spriteYCenter - v10);

        monEncounterData->targetPos = spriteYCenter;
    } else {
        monEncounterData->targetPos = gBattlerEncounterX[BattleDisplay_LayoutType(battlerData->battlerType)][0];
    }

    monEncounterData->battleSys = battleSys;
    monEncounterData->battlerData = battlerData;
    monEncounterData->command = message->command;
    monEncounterData->battler = battlerData->battler;
    monEncounterData->species = message->species;
    monEncounterData->formNum = message->formNum;
    monEncounterData->cryMod = message->cryModulation;
    monEncounterData->battlerType = BattleDisplay_LayoutType(battlerData->battlerType);
    monEncounterData->nature = Pokemon_GetNatureOf(message->personality);
    monEncounterData->isShiny = message->isShiny;

    if (monEncounterData->face == FACE_FRONT && (BattleSystem_GetBattleStatusMask(battleSys) & BATTLE_STATUS_GIRATINA)) {
        SysTask_Start(Task_SetGiratinaEncounter, monEncounterData, 0);
    } else {
        SysTask_Start(Task_SetEncounter, monEncounterData, 0);
    }

    Sound_Set2PokemonCriesAllowed(TRUE);
}

typedef struct MonShowData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    BallCapsuleSealEffect *ballCapsuleSealEffect;
    BallRotation *ballRotation;
    BattleMonOBJData *btlMonObjData;
    PokemonSpriteTemplate spriteTemplate;
    BattleAnimSystem *battleAnimSys;
    MoveAnimation moveAnim;
    u8 command;
    u8 battler;
    u8 battlerType;
    u8 state;
    u8 face;
    u8 yOffset;
    u16 species;
    enum PokemonCryMod cryMod;
    u8 selectedPartySlot;
    u8 nature;
    u16 capturedBall;
    s8 height;
    s8 shadowXOffset;
    u8 isShiny;
    u8 shadowSize;
    u16 isQuickSendOut;
    u8 delay;
    u8 formNum;
    int isSubstitute;
} MonShowData;

void BattleDisplay_InitTaskShowEncounter(BattleSystem *battleSys, BattlerData *battlerData, MonShowMessage *message)
{
    BOOL isShiny;
    MonShowData *monShowData;
    int battleType = BattleSystem_GetBattleType(battleSys);
    monShowData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(MonShowData));

    if (battlerData->battlerType & BATTLER_THEM) {
        monShowData->face = FACE_FRONT;
    } else {
        monShowData->face = FACE_BACK;
    }

    isShiny = !!message->isShiny;

    BuildPokemonSpriteTemplate(&monShowData->spriteTemplate, message->species, message->gender, monShowData->face, isShiny, message->formNum, message->personality);

    monShowData->yOffset = LoadPokemonSpriteYOffset(message->species, message->gender, monShowData->face, message->formNum, message->personality);

    PokemonSprite_LoadYOffset(battlerData->narc, &monShowData->height, message->species);
    PokemonSprite_LoadXOffsetShadow(battlerData->narc, &monShowData->shadowXOffset, message->species);
    PokemonSprite_LoadShadowSize(battlerData->narc, &monShowData->shadowSize, message->species);
    BattlerData_ClearSavedCursorPosition(battlerData);

    monShowData->battleSys = battleSys;
    monShowData->battlerData = battlerData;
    monShowData->state = 0;
    monShowData->delay = 0;
    monShowData->command = message->command;
    monShowData->battler = battlerData->battler;
    monShowData->species = message->species;
    monShowData->formNum = message->formNum;
    monShowData->battlerType = battlerData->battlerType;
    monShowData->cryMod = message->cryModulation;
    monShowData->selectedPartySlot = message->selectedPartySlot;
    monShowData->nature = Pokemon_GetNatureOf(message->personality);
    monShowData->capturedBall = message->capturedBall;
    monShowData->isShiny = message->isShiny;
    monShowData->isQuickSendOut = 0;

    Sound_Set2PokemonCriesAllowed(TRUE);
    SysTask_Start(Task_ShowEncounter, monShowData, 0);
}

void BattleDisplay_InitTaskShowPokemon(BattleSystem *battleSys, BattlerData *battlerData, MonShowMessage *message)
{
    BOOL isShiny;
    MonShowData *monShowData;
    int battleType = BattleSystem_GetBattleType(battleSys);
    monShowData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(MonShowData));
    monShowData->state = 0;

    if (battlerData->battlerType & BATTLER_THEM) {
        monShowData->face = FACE_FRONT;
    } else {
        monShowData->face = FACE_BACK;
    }

    isShiny = !!message->isShiny;

    BuildPokemonSpriteTemplate(&monShowData->spriteTemplate, message->species, message->gender, monShowData->face, isShiny, message->formNum, message->personality);

    monShowData->yOffset = LoadPokemonSpriteYOffset(message->species, message->gender, monShowData->face, message->formNum, message->personality);

    PokemonSprite_LoadYOffset(battlerData->narc, &monShowData->height, message->species);
    PokemonSprite_LoadXOffsetShadow(battlerData->narc, &monShowData->shadowXOffset, message->species);
    PokemonSprite_LoadShadowSize(battlerData->narc, &monShowData->shadowSize, message->species);
    BattlerData_ClearSavedCursorPosition(battlerData);

    monShowData->battleSys = battleSys;
    monShowData->battlerData = battlerData;
    monShowData->command = message->command;
    monShowData->battler = battlerData->battler;
    monShowData->species = message->species;
    monShowData->formNum = message->formNum;
    monShowData->battlerType = battlerData->battlerType;
    monShowData->cryMod = message->cryModulation;
    monShowData->selectedPartySlot = message->selectedPartySlot;
    monShowData->nature = Pokemon_GetNatureOf(message->personality);
    monShowData->capturedBall = message->capturedBall;
    monShowData->isShiny = message->isShiny;
    monShowData->isQuickSendOut = message->isQuickSendOut;
    monShowData->delay = 0;
    monShowData->isSubstitute = message->isSubstitute;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        monShowData->moveAnim.species[i] = message->battleMonSpecies[i];
        monShowData->moveAnim.genders[i] = message->battleMonGenders[i];
        monShowData->moveAnim.isShiny[i] = message->battleMonIsShiny[i];
        monShowData->moveAnim.formNums[i] = message->battleMonFormNums[i];
        monShowData->moveAnim.personalities[i] = message->battleMonPersonalities[i];
    }

    SysTask_Start(Task_ShowPokemon, monShowData, 0);
}

typedef struct MonReturnData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    PokemonSprite *monSprite;
    BallRotation *ballRotation;
    MoveAnimation moveAnim;
    u8 command;
    u8 battler;
    u8 battlerType;
    u8 state;
    u8 yOffset;
    u8 unused;
    u16 capturedBall;
    int isSubstitute;
} MonReturnData;

void BattleDisplay_InitTaskReturnPokemon(BattleSystem *battleSys, BattlerData *battlerData, MonReturnMessage *message)
{
    MonReturnData *monReturnData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(MonReturnData));
    monReturnData->battleSys = battleSys;
    monReturnData->battlerData = battlerData;
    monReturnData->monSprite = battlerData->monSprite;
    monReturnData->command = message->command;
    monReturnData->battler = battlerData->battler;
    monReturnData->battlerType = battlerData->battlerType;
    monReturnData->state = 0;
    monReturnData->yOffset = message->yOffset;
    monReturnData->capturedBall = message->capturedBall;
    monReturnData->isSubstitute = message->isSubstitute;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        monReturnData->moveAnim.species[i] = message->battleMonSpecies[i];
        monReturnData->moveAnim.genders[i] = message->battleMonGenders[i];
        monReturnData->moveAnim.isShiny[i] = message->battleMonIsShiny[i];
        monReturnData->moveAnim.formNums[i] = message->battleMonFormNums[i];
        monReturnData->moveAnim.personalities[i] = message->battleMonPersonalities[i];
    }
        // The player's side sends out: the stage camera's battle-start focus eases home
        BattleStage_EndIntroFocus();


    SysTask_Start(Task_ReturnPokemon, monReturnData, 0);
}

typedef struct OpenCaptureBallData {
    BattleSystem *battleSys;
    PokemonSprite *monSprite;
    u8 command;
    u8 battler;
    u8 battlerType;
    u8 state;
    u8 yOffset;
    u8 unused_0D;
    u16 unused_0E;
} OpenCaptureBallData;

void BattleDisplay_InitTaskOpenCaptureBall(BattleSystem *battleSys, BattlerData *battlerData, OpenCaptureBallMessage *message)
{
    OpenCaptureBallData *captureOpenBallData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(OpenCaptureBallData));

    captureOpenBallData->battleSys = battleSys;
    captureOpenBallData->monSprite = battlerData->monSprite;
    captureOpenBallData->command = message->command;
    captureOpenBallData->battler = battlerData->battler;
    captureOpenBallData->battlerType = battlerData->battlerType;
    captureOpenBallData->state = 0;
    captureOpenBallData->yOffset = message->yOffset;

    PokemonSprite_StartFade(captureOpenBallData->monSprite, 0, 16, 0, sFadeColors[message->ball]);
    PokemonSprite_SetAttribute(captureOpenBallData->monSprite, MON_SPRITE_SHADOW_IS_AFFINE, TRUE);
    SysTask_Start(Task_OpenCaptureBall, captureOpenBallData, 0);
}

void BattleDisplay_InitTaskSetTrainerEncounter(BattleSystem *battleSys, BattlerData *battlerData, TrainerEncounterMessage *message)
{
    TrainerEncounterData *trainerEncounterData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(TrainerEncounterData));
    int side;

    trainerEncounterData->state = 0;

    if (battlerData->battlerType & BATTLER_THEM) {
        trainerEncounterData->face = FACE_FRONT;
        trainerEncounterData->terrain = BattleSystem_GetTerrainForSide(battleSys, BATTLE_SIDE_ENEMY);
        ManagedSprite_SetPositionXY(trainerEncounterData->terrain->managedSprite, gEncounterCoords[battlerData->battlerType & BATTLER_THEM][0], 8 * 11);
    } else {
        trainerEncounterData->face = FACE_BACK;
        trainerEncounterData->terrain = BattleSystem_GetTerrainForSide(battleSys, BATTLE_SIDE_PLAYER);
        ManagedSprite_SetPositionXY(trainerEncounterData->terrain->managedSprite, gEncounterCoords[battlerData->battlerType & BATTLER_THEM][0], 128 + 8);
    }

    if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_2vs2)
        || (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_TAG && battlerData->battlerType & BATTLE_TYPE_TRAINER)) {
        side = battlerData->battlerType;
    } else {
        side = battlerData->battlerType & BATTLER_THEM;
    }

    message->trainerType = BattleDisplay_GetLinkTrainerClass(battleSys, battlerData->battler, message->trainerType);

    trainerEncounterData->managedSprite = battlerData->managedSprite = BattleDisplay_NewManagedSpriteTrainer(battleSys,
        side,
        message->trainerType,
        battlerData->battlerType,
        gEncounterCoords[side][0],
        gEncounterCoords[side][1]);
    trainerEncounterData->targetX = gBattlerEncounterX[side][0];
    // The wide opponent platform is shifted right of its DS sprite anchor.
    // Leave room for the rival's extended fist at the edge of the OBJ layer.
    if (battlerData->battlerType == BATTLER_TYPE_SOLO_ENEMY
        && message->trainerType == TRAINER_CLASS_RIVAL && BattleHud_IsWidePixelMode()) {
        trainerEncounterData->targetX += 36;
    }
    trainerEncounterData->battleSys = battleSys;
    trainerEncounterData->command = message->command;
    trainerEncounterData->battler = battlerData->battler;
    trainerEncounterData->battlerType = battlerData->battlerType;
    trainerEncounterData->enterFrameCount = 0;

    if (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_PLAYER
        || trainerEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
        Bg_SetOffset(BattleSystem_GetBgConfig(battleSys), BG_LAYER_MAIN_3, BG_OFFSET_UPDATE_SUB_X, 4 * 33);
    }

    SysTask_Start(Task_SetTrainerEncounter, trainerEncounterData, 0);
}

typedef struct TrainerThrowBallData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    u8 command;
    u8 battler;
    u8 state;
    u8 face;
    int backSpriteIdx;
    int ballTypeIn;
    int delay;
    int ballTargetState;
    BOOL gen5;
} TrainerThrowBallData;

void BattleDisplay_InitTaskThrowTrainerBall(BattleSystem *battleSys, BattlerData *battlerData, TrainerThrowBallMessage *message)
{
    TrainerThrowBallData *trainerThrowBallData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(TrainerThrowBallData));

    trainerThrowBallData->state = 0;
    trainerThrowBallData->battleSys = battleSys;
    trainerThrowBallData->command = message->command;
    trainerThrowBallData->ballTypeIn = message->ballTypeIn;
    trainerThrowBallData->battler = battlerData->battler;
    trainerThrowBallData->battlerData = battlerData;
    trainerThrowBallData->gen5 = FALSE;

    // ballTypeIn 0 is the send-out of the battler's own ball (its BallRotation was made at
    // battle start); the Gen 5 timeline throws it instead of the 2D ball
    if (message->ballTypeIn == 0 && battlerData->ballRotation != NULL && Gen5IntroScripted(battleSys)) {
        BattleContext *battleCtx = BattleSystem_GetBattleContext(battleSys);
        Gen5ThrowCue *cue = Heap_Alloc(HEAP_ID_BATTLE, sizeof(Gen5ThrowCue));
        int ball = (battleCtx != NULL) ? battleCtx->battleMons[battlerData->battler].capturedBall : 0;

        trainerThrowBallData->gen5 = TRUE;
        sGen5ShowPending[battlerData->battler] = TRUE;
        sGen5HudGate[battlerData->battler] = TRUE;
        BattleGen5Cam_BeginSendOut(battlerData->battler, ball, TRUE);
        BattleGen5Cam_SetSendOutHeld(battlerData->battler, TRUE);
        cue->battler = battlerData->battler;
        cue->state = 0;
        cue->frames = 0;
        SysTask_Start(Task_Gen5ThrowCue, cue, 0);
    }

    // The opponent is out: the stage camera pushes in on it until the player's side sends out
    if (battlerData->battlerType & BATTLER_THEM) {
        BattleStage_StartIntroFocus();
    }

    if (battlerData->battlerType & BATTLER_THEM) {
        trainerThrowBallData->face = FACE_FRONT;
        trainerThrowBallData->backSpriteIdx = 0;
    } else {
        Trainer *trainer = BattleSystem_GetTrainer(battleSys, battlerData->battler);
        trainerThrowBallData->face = FACE_BACK;
        trainerThrowBallData->backSpriteIdx = SpriteSystem_TrainerClassBackSpriteIndex(BattleDisplay_GetLinkTrainerClass(battleSys, battlerData->battler, trainer->header.trainerType));
    }

    SysTask_Start(Task_ThrowTrainerBall, trainerThrowBallData, 0);
}

// Only the mid-battle rival lines share the stage with a live opponent.
// The opening entrance and the result screens keep their own positions.
static BOOL IsRivalInterjection(BattleSystem *battleSys, BattlerData *battlerData)
{
    return battlerData->battlerType == BATTLER_TYPE_SOLO_ENEMY
        && BattleSystem_GetResultMask(battleSys) == 0
        && BattleSystem_GetTrainer(battleSys, battlerData->battler)->header.trainerType == TRAINER_CLASS_RIVAL;
}

typedef struct SlideTrainerOutData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    u8 command;
    u8 battler;
    u8 state;
    u8 face;
    BOOL vertical;
} SlideTrainerOutData;

void BattleDisplay_InitTaskSlideTrainerOut(BattleSystem *battleSys, BattlerData *battlerData)
{
    SlideTrainerOutData *slideTrainerOutData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(SlideTrainerOutData));

    slideTrainerOutData->state = 0;
    slideTrainerOutData->battleSys = battleSys;
    slideTrainerOutData->command = battlerData->data[0];
    slideTrainerOutData->battler = battlerData->battler;
    slideTrainerOutData->battlerData = battlerData;
    slideTrainerOutData->vertical = IsRivalInterjection(battleSys, battlerData) && BattleHud_IsWidePixelMode();

    if (battlerData->battlerType & BATTLER_THEM) {
        slideTrainerOutData->face = FACE_FRONT;
    } else {
        slideTrainerOutData->face = FACE_BACK;
    }

    SysTask_Start(Task_SlideTrainerOut, slideTrainerOutData, 0);
    // The first command menu of the battle: the stage camera sweeps the opponents first
    BattleStage_StartBattleSweep();
    TotemBattle_ShowHealthbars(battleSys);
}

typedef struct SlideTrainerInData {
    BattleSystem *battleSys;
    ManagedSprite *managedSprite;
    u8 command;
    u8 battler;
    u8 state;
    u8 face;
    s16 x;
    s16 y;
} SlideTrainerInData;

void BattleDisplay_InitTaskSlideTrainerIn(BattleSystem *battleSys, BattlerData *battlerData, TrainerSlideInMessage *message)
{
    PokemonSpriteManager *unused = BattleSystem_GetPokemonSpriteManager(battleSys);
    SlideTrainerInData *slideTrainerInData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(SlideTrainerInData));
    slideTrainerInData->state = 0;

    if (battlerData->battlerType & BATTLER_THEM) {
        slideTrainerInData->face = FACE_FRONT;
    } else {
        slideTrainerInData->face = FACE_BACK;
    }

    int side = battlerData->battlerType & BATTLER_THEM;
    int startX = gSlideTrainerInCoords[side][0];
    int startY = gSlideTrainerInCoords[side][1];
    slideTrainerInData->x = gBattlerEncounterX[side][message->posIn];
    slideTrainerInData->y = startY;

    if (IsRivalInterjection(battleSys, battlerData)) {
        if (BattleHud_IsWidePixelMode()) {
            // The wide opponent is further right than the sprite layer's
            // horizontal range. Use the open left side of its platform.
            slideTrainerInData->x = 202;
            startX = slideTrainerInData->x;
            startY = -40;
        } else {
            // The current rival's idle pose extends 24 pixels past its anchor.
            slideTrainerInData->x = HW_LCD_WIDTH - 1 - 24;
        }
    }

    slideTrainerInData->managedSprite = battlerData->managedSprite = BattleDisplay_NewManagedSpriteTrainer(battleSys,
        battlerData->battlerType & BATTLER_THEM,
        message->trainerType,
        battlerData->battlerType,
        startX,
        startY);
    slideTrainerInData->battleSys = battleSys;
    slideTrainerInData->command = message->command;
    slideTrainerInData->battler = battlerData->battler;

    SysTask_Start(Task_SlideTrainerIn, slideTrainerInData, 0);
}

void BattleDisplay_InitTaskSlideHealthBoxIn(BattleSystem *battleSys, BattlerData *battlerData, HealthBoxData *healthboxData)
{
    HealthBox *healthbox = &battlerData->healthbox;
    MI_CpuClearFast(&healthbox->state, sizeof(u8));

    healthbox->battleSys = battleSys;
    healthbox->battler = battlerData->battler;
    healthbox->type = HealthBox_Type(battlerData->battlerType, BattleSystem_GetBattleType(battleSys));
    healthbox->command = healthboxData->command;
    healthbox->curHP = healthboxData->curHP;
    healthbox->maxHP = healthboxData->maxHP;
    healthbox->level = healthboxData->level;
    healthbox->gender = healthboxData->gender;
    healthbox->damage = 0;
    healthbox->curExp = healthboxData->expFromLastLevel;
    healthbox->maxExp = healthboxData->expToNextLevel;
    healthbox->selectedPartySlot = healthboxData->selectedPartySlot;
    healthbox->status = healthboxData->status;
    healthbox->caughtSpecies = healthboxData->speciesCaught;
    healthbox->fastHPGaugeActive = FALSE;
    healthbox->delay = healthboxData->delay;
    healthbox->numSafariBalls = healthboxData->numSafariBalls;

    HealthBox_Enable(healthbox, FALSE);
    HealthBox_DrawInfo(healthbox, healthbox->curHP, HEALTHBOX_INFO_ALL);

    healthbox->task_10 = SysTask_Start(Task_SlideHealthBoxIn, healthbox, 1000);
}

void BattleDisplay_InitTaskSlideHealthBoxOut(BattleSystem *battleSys, BattlerData *battlerData)
{
    HealthBox *healthbox = &battlerData->healthbox;
    MI_CpuClearFast(&healthbox->state, sizeof(u8));

    healthbox->battleSys = battleSys;
    healthbox->battler = battlerData->battler;
    healthbox->command = battlerData->data[0];

    HealthBox_Scroll(healthbox, HEALTHBOX_SCROLL_OUT);

    healthbox->task_10 = SysTask_Start(Task_SlideHealthBoxOut, healthbox, 1000);
}

typedef struct CommandSetData {
    BattleSystem *battleSys;
    void *healthbox;
    u8 command;
    u8 battler;
    u8 state;
    s8 unused_0B;
    int input;
    u8 ballStatus[PARTY_GAUGE_COUNT][MAX_PARTY_SIZE];
    u8 expPercents[MAX_PARTY_SIZE];
    u8 unused_22;
    u8 partySlot;
    u16 moves[MAX_BATTLERS];
    u8 curPP[MAX_BATTLERS];
    u8 maxPP[MAX_BATTLERS];
    u8 battlerType;
    u8 msgIdx;
    s16 curHP;
    u16 maxHP;
    u8 ballStatusBattler;
    u8 switchingOrCanPickCommandMask;
} CommandSetData;

void BattleDisplay_InitTaskSetCommandSelection(BattleSystem *battleSys, BattlerData *battlerData, CommandSetMessage *message)
{
    CommandSetData *commandSetData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(CommandSetData));
    int i;
    MI_CpuClearFast(commandSetData, sizeof(CommandSetData));

    commandSetData->state = 0;
    commandSetData->unused_0B = 0;
    commandSetData->battleSys = battleSys;
    commandSetData->command = message->command;
    commandSetData->battler = battlerData->battler;
    commandSetData->battlerType = battlerData->battlerType;
    commandSetData->healthbox = &battlerData->healthbox;
    commandSetData->partySlot = message->partySlot;
    commandSetData->curHP = message->curHP;
    commandSetData->maxHP = message->maxHP;
    commandSetData->ballStatusBattler = message->ballStatusBattler;
    commandSetData->switchingOrCanPickCommandMask = message->switchingOrCanPickCommandMask;

    for (i = 0; i < PARTY_GAUGE_COUNT; i++) {
        for (int j = 0; j < MAX_PARTY_SIZE; j++) {
            commandSetData->ballStatus[i][j] = message->ballStatus[i][j];
        }
    }

    for (i = 0; i < MAX_PARTY_SIZE; i++) {
        if (message->ballStatus[0][i] == STOCK_STATUS_MON_FAINTED) {
            commandSetData->expPercents[i] = 0;
        } else {
            commandSetData->expPercents[i] = message->expPercents[i];
        }
    }

    for (int battler = 0; battler < MAX_BATTLERS; battler++) {
        commandSetData->moves[battler] = message->moves[battler];
        commandSetData->curPP[battler] = message->curPP[battler];
        commandSetData->maxPP[battler] = message->maxPP[battler];
    }

    SysTask_Start(battlerData->taskFuncs.setCommandSelection, commandSetData, 0);
}

typedef struct MoveSelectMenuData {
    BattleSystem *battleSys;
    void *healthbox;
    int input;
    u16 moves[MAX_BATTLERS];
    u8 ppCur[MAX_BATTLERS];
    u8 ppMax[MAX_BATTLERS];
    u8 command;
    u8 battler;
    u8 battlerType;
    u8 partySlot;
    u8 state;
    u8 unused;
    u16 invalidMoves;
} MoveSelectMenuData;

void BattleDisplay_InitTaskShowMoveSelectMenu(BattleSystem *battleSys, BattlerData *battlerData, MoveSelectMenuMessage *message)
{
    MoveSelectMenuData *moveSelectMenuData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(MoveSelectMenuData));

    moveSelectMenuData->state = 0;
    moveSelectMenuData->battleSys = battleSys;
    moveSelectMenuData->command = battlerData->data[0];
    moveSelectMenuData->battler = battlerData->battler;
    moveSelectMenuData->battlerType = battlerData->battlerType;
    moveSelectMenuData->healthbox = &battlerData->healthbox;
    moveSelectMenuData->partySlot = message->partySlot;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        moveSelectMenuData->moves[i] = message->moves[i];
        moveSelectMenuData->ppCur[i] = message->ppCur[i];
        moveSelectMenuData->ppMax[i] = message->ppMax[i];
    }

    moveSelectMenuData->invalidMoves = message->invalidMoves;

    SysTask_Start(battlerData->taskFuncs.showMoveSelectMenu, moveSelectMenuData, 0);
}

typedef struct TargetSelectMenuData {
    BattleSystem *battleSys;
    void *healthbox;
    int input;
    u8 command;
    u8 battler;
    u8 battlerType;
    u8 state;
    TargetMonData targetMon[MAX_BATTLERS];
    u16 range;
    u8 shouldHidePanel;
    u8 unused;
} TargetSelectMenuData;

void BattleDisplay_InitTaskShowTargetSelectMenu(BattleSystem *battleSys, BattlerData *battlerData, TargetSelectMenuMessage *message)
{
    TargetSelectMenuData *targetSelectMenuData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(TargetSelectMenuData));
    int maxBattlers;
    u32 battleType;
    u8 battlerTypes[6];

    targetSelectMenuData->state = 0;
    targetSelectMenuData->battleSys = battleSys;
    targetSelectMenuData->command = battlerData->data[0];
    targetSelectMenuData->battler = battlerData->battler;
    targetSelectMenuData->battlerType = battlerData->battlerType;
    targetSelectMenuData->range = message->range;
    targetSelectMenuData->healthbox = &battlerData->healthbox;
    // The hit blink: the stage sprite wobbles too, and a critical hit kicks the camera
    BattleStage_NotifyHit(battlerData->battler);
    BattleStage_CritKick(battlerData->battler, BattleSystem_GetBattleContext(battleSys)->criticalMul > 1);
    targetSelectMenuData->shouldHidePanel = message->shouldHidePanel;

    BattleSystem_SetBattlerTypes(battleSys, &battlerTypes[0]);

    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    battleType = BattleSystem_GetBattleType(battleSys);

    for (int i = 0; i < maxBattlers; i++) {
        targetSelectMenuData->targetMon[i] = message->targetMon[i];
    }

    SysTask_Start(battlerData->taskFuncs.showTargetSelectMenu, targetSelectMenuData, 0);
}

#include "battle_sub_menus/battle_party.h"

typedef struct PartyMenuData {
    BattleSystem *battleSys;
    BattlePartyContext *battlePartyCtx;
    u8 command;
    u8 battler;
    u8 state;
    u8 listMode;
    u8 partySlots[MAX_BATTLERS];
    int canSwitch;
    u16 selectedBattleBagItem;
    u8 doublesSelection;
    u8 isCursorEnabled;
    u8 battlersSwitchingMask;
    u8 unused[3];
    u8 partyOrder[MAX_BATTLERS][MAX_PARTY_SIZE];
} PartyMenuData;

typedef struct BagMenuData {
    BattleSystem *battleSys;
    BattleBagContext *battleBagCtx;
    PartyMenuData *partyMenuData;
    u8 command;
    u8 battler;
    u8 state;
    u8 battlerType;
    u8 isCursorEnabled;
    u8 msgIdx;
    u16 stateAfterDelay;
    u8 hasTwoOpponents;
    u8 semiInvulnerable;
    u8 substitute;
    u8 delay;
    u8 partyOrder[MAX_BATTLERS][MAX_PARTY_SIZE];
    u8 embargoTurns[MAX_BATTLERS];
} BagMenuData;

void BattleDisplay_InitTaskShowBagMenu(BattleSystem *battleSys, BattlerData *battlerData, BagMenuMessage *message)
{
    BagMenuData *bagMenuData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(BagMenuData));

    bagMenuData->partyMenuData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(PartyMenuData));
    bagMenuData->partyMenuData->battlePartyCtx = Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattlePartyContext));
    bagMenuData->partyMenuData->battlePartyCtx->party = Party_New(HEAP_ID_BATTLE);
    bagMenuData->state = 0;
    bagMenuData->battleSys = battleSys;
    bagMenuData->command = message->command;
    bagMenuData->battler = battlerData->battler;
    bagMenuData->battlerType = battlerData->battlerType;
    bagMenuData->hasTwoOpponents = message->hasTwoOpponents;
    bagMenuData->semiInvulnerable = message->semiInvulnerable;
    bagMenuData->substitute = message->substitute;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        bagMenuData->partyMenuData->partySlots[i] = message->partySlots[i];

        for (int j = 0; j < MAX_PARTY_SIZE; j++) {

    BattleStage_FaintKick(battlerData->battler);
            bagMenuData->partyOrder[i][j] = message->partyOrder[i][j];
        }

        bagMenuData->embargoTurns[i] = message->embargoTurns[i];
    }

    SysTask_Start(battlerData->taskFuncs.showBagMenu, bagMenuData, 0);
}

void BattleDisplay_InitTaskShowPartyMenu(BattleSystem *battleSys, BattlerData *battlerData, PartyMenuMessage *message)
{
    PartyMenuData *partyMenuData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(PartyMenuData));

    partyMenuData->state = 0;
    partyMenuData->battleSys = battleSys;
    partyMenuData->command = message->command;
    partyMenuData->battler = message->battler;
    partyMenuData->listMode = message->listMode;
    partyMenuData->canSwitch = message->canSwitch;
    partyMenuData->doublesSelection = message->doublesSelection;
    partyMenuData->selectedBattleBagItem = 0;
    partyMenuData->battlersSwitchingMask = message->battlersSwitchingMask;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        partyMenuData->partySlots[i] = message->selectedPartySlot[i];

        for (int j = 0; j < MAX_PARTY_SIZE; j++) {
            partyMenuData->partyOrder[i][j] = message->partyOrder[i][j];
        }
    }

    SysTask_Start(battlerData->taskFuncs.showPartyMenu, partyMenuData, 0);
}

typedef struct YesNoMenuData {
    BattleSystem *battleSys;
    void *healthbox;
    int input;
    u8 command;
    u8 battler;
    u8 state;
    u8 yesNoType;
    int promptMsg;
    int nickname;
    u16 move;
    u16 msgIdx;
} YesNoMenuData;

void BattleDisplay_InitTaskShowYesNoMenu(BattleSystem *battleSys, BattlerData *battlerData, YesNoMenuMessage *message)
{
    YesNoMenuData *yesNoMenuData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(YesNoMenuData));

    yesNoMenuData->state = 0;
    yesNoMenuData->battleSys = battleSys;
    yesNoMenuData->command = message->command;
    yesNoMenuData->battler = battlerData->battler;
    yesNoMenuData->healthbox = &battlerData->healthbox;
    yesNoMenuData->promptMsg = message->promptMsg;
    yesNoMenuData->yesNoType = message->yesNoType;
    yesNoMenuData->msgIdx = 0;
    yesNoMenuData->move = message->move;
    yesNoMenuData->nickname = message->nickname;

    SysTask_Start(battlerData->taskFuncs.showYesNoMenu, yesNoMenuData, 0);
}

typedef struct BattleMessageWaitTask {
    BattleSystem *battleSys;
    u8 command;
    u8 battler;
    u8 msgIdx;
} BattleMessageWaitTask;

static void StartBattleMessageWait(BattleMessageWaitTask *waitTask)
{
    sGen5MsgWaitTasks++;
    SysTask_Start(Task_WaitForBattleMessagePrint, waitTask, 0);
}

void BattleDisplay_PrintAttackMessage(BattleSystem *battleSys, BattlerData *battlerData, AttackMsgMessage *message)
{
    BattleMessageWaitTask *waitTask;
    MessageLoader *msgLoader = BattleSystem_GetAttackMessageLoader(battleSys);
    BattleMessage battleMsg;

    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = message->command;
    waitTask->battler = battlerData->battler;

    battleMsg.id = message->move * 3;
    battleMsg.tags = TAG_NICKNAME;
    battleMsg.params[0] = battlerData->battler | (message->partySlot << 8);

    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

void BattleDisplay_PrintMessage(BattleSystem *battleSys, BattlerData *battlerData, BattleMessage *battleMsg)
{
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(battleSys);
    BattleMessageWaitTask *waitTask = Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = battlerData->data[0];
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

typedef struct SetMoveAnimationData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    PokemonSprite *monSprite;
    BattleAnimSystem *battleAnimSys;
    MoveAnimation moveAnim;
    u8 command;
    u8 battler;
    u8 state;
    u8 hideHealthboxes;
    u8 hideShadows;
    u8 unused[3];
} SetMoveAnimationData;

void BattleDisplay_InitTaskSetMoveAnimation(BattleSystem *battleSys, BattlerData *battlerData, MoveAnimation *animation)
{
    SetMoveAnimationData *setMoveAnimationData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(SetMoveAnimationData));

    setMoveAnimationData->state = 0;
    setMoveAnimationData->battleSys = battleSys;
    setMoveAnimationData->battlerData = battlerData;
    setMoveAnimationData->command = battlerData->data[0];
    setMoveAnimationData->battler = battlerData->battler;
    setMoveAnimationData->battleAnimSys = BattleSystem_GetBattleAnimSystem(battleSys);
    setMoveAnimationData->moveAnim = *animation;
    setMoveAnimationData->monSprite = battlerData->monSprite;

    if (animation->animMode == 1 && animation->secondaryAnimID == 25) {
        battlerData->isAlternateSprite = 1;
    }

    if (animation->animMode == 1 && animation->secondaryAnimID == 26) {
        battlerData->isAlternateSprite = 0;
    }

    BattleDisplay_GetAnimHideFlags(&setMoveAnimationData->hideHealthboxes, &setMoveAnimationData->hideShadows, animation->animMode, animation->secondaryAnimID, animation->move);

    // Totem aura flare: the real battle path (the debug move tester reaches the same beat
    // through BattleDisplay_StartMoveAnimation; TotemAura_Start ignores a second call).
    if (animation->animMode != 0 && animation->secondaryAnimID == BATTLE_ANIMATION_TOTEM_AURA) {
        BattleStage_SetCameraScriptCinematic(BATTLE_STAGE_CINEMATIC_TOTEM);
        BattleStage_HoldCameraAfterScript();
        TotemBattle_HideHealthbars(battleSys);
        GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG1, FALSE);
        TotemAura_Start(battleSys);
    }

    SysTask_Start(Task_SetMoveAnimation, setMoveAnimationData, 0);
}

typedef struct FlickerBattlerData {
    BattleSystem *battleSys;
    PokemonSprite *monSprite;
    u8 battler;
    u8 counter;
    u8 delay;
    u8 unused;
} FlickerBattlerData;

void BattleDisplay_InitTaskFlickerBattler(BattleSystem *battleSys, BattlerData *battlerData)
{
    FlickerBattlerData *flickerBattlerData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(FlickerBattlerData));

    flickerBattlerData->counter = 0;
    flickerBattlerData->battleSys = battleSys;
    // "Go! {0}!": the stage camera's battle-start focus eases home
    if (!(battlerData->battlerType & 1)) {
        BattleStage_EndIntroFocus();
    }

    flickerBattlerData->monSprite = battlerData->monSprite;
    flickerBattlerData->battler = battlerData->battler;
    flickerBattlerData->delay = 0;

    SysTask_Start(Task_FlickerBattler, flickerBattlerData, 0);
}

// Instant pacing skips the time a healthbox command takes, not its result.
// These helpers put a box in the state the animated command would have left
// it in and draw the fields that changed, without a task, a sound, or an
// acknowledgement of their own. They don't touch state, command, delay or
// task_10 either, because a slide task may still own those; the next slide-in
// initialises everything it needs for itself.
static HealthBox *BattleDisplay_HealthboxForState(BattleSystem *battleSys, BattlerData *battlerData)
{
    HealthBox *healthbox = &battlerData->healthbox;

    healthbox->battleSys = battleSys;
    healthbox->battler = battlerData->battler;
    healthbox->type = HealthBox_Type(battlerData->battlerType, BattleSystem_GetBattleType(battleSys));
    return healthbox;
}

static void BattleDisplay_DrawHealthboxState(HealthBox *healthbox, u32 flags)
{
    if (healthbox->mainSprite != NULL) {
        HealthBox_DrawInfo(healthbox, healthbox->curHP, flags);
    }
}

void BattleDisplay_ApplyInstantHPGauge(BattleSystem *battleSys, BattlerData *battlerData, HPGaugeUpdateMessage *message)
{
    HealthBox *healthbox = BattleDisplay_HealthboxForState(battleSys, battlerData);
    s64 curHP = (s64)message->curHP + (s64)message->hpCalcTemp;

    // The message carries the HP the hit started from, because the rules
    // don't commit the damage until the gauge is acknowledged.
    healthbox->maxHP = message->maxHP;
    healthbox->level = message->level;
    if (message->hpCalcTemp == HP_CALC_INSTANT_ZERO || curHP < 0) {
        healthbox->curHP = 0;
    } else if (curHP > healthbox->maxHP) {
        healthbox->curHP = healthbox->maxHP;
    } else {
        healthbox->curHP = (s32)curHP;
    }
    healthbox->damage = 0;
    healthbox->hpTemp = 0;

    BattleDisplay_DrawHealthboxState(healthbox, HEALTHBOX_INFO_HP_GAUGE | HEALTHBOX_INFO_CURRENT_HP);
}

void BattleDisplay_ApplyInstantExpGauge(BattleSystem *battleSys, BattlerData *battlerData, ExpGaugeUpdateMessage *message)
{
    HealthBox *healthbox = BattleDisplay_HealthboxForState(battleSys, battlerData);

    // gainedExp is where the bar ends up inside this level, not what was
    // added to it. At the level cap expToNextLevel is zero and the draw
    // masks and the level check in the gauge keep the bar empty.
    healthbox->maxExp = (s32)message->expToNextLevel;
    healthbox->curExp = message->gainedExp > message->expToNextLevel
        ? healthbox->maxExp
        : (s32)message->gainedExp;
    if (healthbox->curExp < 0) {
        healthbox->curExp = 0;
    }
    healthbox->expReward = 0;
    healthbox->expTemp = 0;

    BattleDisplay_DrawHealthboxState(healthbox, HEALTHBOX_INFO_EXP_GAUGE);
}

static void BattleDisplay_ApplyStatusIcon(BattleSystem *battleSys, BattlerData *battlerData, SetStatusIconMessage *message)
{
    HealthBox *healthbox = BattleDisplay_HealthboxForState(battleSys, battlerData);

    healthbox->status = message->status;
    BattleDisplay_DrawHealthboxState(healthbox, HEALTHBOX_INFO_STATUS);
}

void BattleDisplay_ApplyInstantStatusIcon(BattleSystem *battleSys, BattlerData *battlerData, SetStatusIconMessage *message)
{
    BattleDisplay_ApplyStatusIcon(battleSys, battlerData, message);
}

static void BattleDisplay_ApplyRefresh(BattleSystem *battleSys, BattlerData *battlerData, RefreshHPGaugeMessage *message)
{
    HealthBox *healthbox = BattleDisplay_HealthboxForState(battleSys, battlerData);

    healthbox->curHP = message->curHP;
    healthbox->maxHP = message->maxHP;
    healthbox->level = message->level;
    healthbox->gender = message->gender;
    healthbox->damage = 0;
    healthbox->hpTemp = 0;
    healthbox->curExp = (s32)message->curExp;
    healthbox->maxExp = (s32)message->maxExp;
    healthbox->expReward = 0;
    healthbox->expTemp = 0;
    healthbox->selectedPartySlot = message->partySlot;
    healthbox->status = message->status;
    healthbox->caughtSpecies = message->caughtSpecies;
    healthbox->numSafariBalls = message->numSafariBalls;

    if (healthbox->curHP < 0) {
        healthbox->curHP = 0;
    } else if (healthbox->curHP > healthbox->maxHP) {
        healthbox->curHP = healthbox->maxHP;
    }
    if (healthbox->curExp < 0) {
        healthbox->curExp = 0;
    } else if (healthbox->maxExp >= 0 && healthbox->curExp > healthbox->maxExp) {
        healthbox->curExp = healthbox->maxExp;
    }

    // The normal refresh leaves the EXP bar to the EXP command, and so does this.
    BattleDisplay_DrawHealthboxState(healthbox, ~HEALTHBOX_INFO_EXP_GAUGE);
}

void BattleDisplay_ApplyInstantRefresh(BattleSystem *battleSys, BattlerData *battlerData, RefreshHPGaugeMessage *message)
{
    BattleDisplay_ApplyRefresh(battleSys, battlerData, message);
}

void BattleDisplay_InitTaskUpdateHPGauge(BattleSystem *battleSys, BattlerData *battlerData, HPGaugeUpdateMessage *message)
{
    HealthBox *healthbox;

    GF_ASSERT(battlerData->healthbox.mainSprite != NULL);

    healthbox = &battlerData->healthbox;
    MI_CpuClear8(&healthbox->state, sizeof(u8));

    healthbox->battleSys = battleSys;
    healthbox->command = message->command;
    healthbox->battler = battlerData->battler;
    healthbox->type = HealthBox_Type(battlerData->battlerType, BattleSystem_GetBattleType(battleSys));
    healthbox->curHP = message->curHP;
    healthbox->maxHP = message->maxHP;
    healthbox->damage = message->hpCalcTemp;
    healthbox->fastHPGaugeActive = FALSE;
    healthbox->level = message->level;

    if (message->hpCalcTemp == HP_CALC_INSTANT_ZERO) {
        healthbox->curHP = 0;
        healthbox->damage = 0;
    }

    healthbox->task_10 = SysTask_Start(Task_UpdateHPGauge, healthbox, 1000);
}

void BattleDisplay_InitTaskUpdateExpGauge(BattleSystem *battleSys, BattlerData *battlerData, ExpGaugeUpdateMessage *message)
{
    HealthBox *healthbox;

    GF_ASSERT(battlerData->healthbox.mainSprite != NULL);

    healthbox = &battlerData->healthbox;

    MI_CpuClear8(&healthbox->state, sizeof(u8));

    healthbox->battleSys = battleSys;
    healthbox->command = message->command;
    healthbox->battler = battlerData->battler;
    healthbox->curExp = message->curExp;
    healthbox->maxExp = message->expToNextLevel;
    healthbox->expReward = message->gainedExp - healthbox->curExp;

    if (battlerData->battlerType == BATTLER_TYPE_SOLO_PLAYER) {
        healthbox->task_10 = SysTask_Start(Task_UpdateExpGauge, healthbox, 1000);
        return;
    } else {
        BattleController_EmitClearCommand(healthbox->battleSys, healthbox->battler, healthbox->command);
    }
}

typedef struct FaintingSequenceData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    PokemonSprite *monSprite;
    MoveAnimation moveAnim;
    u8 command;
    u8 battler;
    u8 state;
    u8 face;
    u16 species;
    u8 gender;
    u8 form;
    u32 personality;
    u16 isSubstitute;
    u16 isTransformed;
} FaintingSequenceData;

void BattleDisplay_InitTaskPlayFaintingSequence(BattleSystem *battleSys, BattlerData *battlerData, FaintingSequenceMessage *message)
{
    FaintingSequenceData *faintingSequenceData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(FaintingSequenceData));

    if (battlerData->battlerType & BATTLER_THEM) {
        faintingSequenceData->face = FACE_FRONT;
    } else {
        faintingSequenceData->face = FACE_BACK;
    }

    faintingSequenceData->state = 0;
    faintingSequenceData->battleSys = battleSys;
    faintingSequenceData->battlerData = battlerData;
    faintingSequenceData->command = message->command;
    faintingSequenceData->battler = battlerData->battler;
    faintingSequenceData->monSprite = battlerData->monSprite;
    faintingSequenceData->species = message->species;
    faintingSequenceData->gender = message->gender;
    faintingSequenceData->form = message->form;
    faintingSequenceData->personality = message->personality;
    faintingSequenceData->isSubstitute = message->isSubstitute;
    faintingSequenceData->isTransformed = message->isTransformed;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        faintingSequenceData->moveAnim.species[i] = message->monSpecies[i];
        faintingSequenceData->moveAnim.genders[i] = message->monGenders[i];
        faintingSequenceData->moveAnim.isShiny[i] = message->monShiny[i];
        faintingSequenceData->moveAnim.formNums[i] = message->monFormNums[i];
        faintingSequenceData->moveAnim.personalities[i] = message->monPersonalities[i];
    }

    BattleStage_NotifyGen5Faint(battlerData->battler);
    SysTask_Start(Task_PlayFaintingSequence, faintingSequenceData, 0);
}

void BattleDisplay_PlaySound(BattleSystem *battleSys, BattlerData *battlerData, PlaySoundMessage *message)
{
    int pan;

    if (battlerData->battlerType & BATTLER_THEM) {
        pan = BATTLE_SOUND_PAN_RIGHT;
    } else {
        pan = BATTLE_SOUND_PAN_LEFT;
    }

    BattleController_EmitClearCommand(battleSys, battlerData->battler, message->command);
    Sound_PlayPannedEffect(message->sdatID, pan);
}

typedef struct FadeOutData {
    BattleSystem *battleSys;
    u8 command;
    u8 battler;
    u8 state;
    u8 unused;
} FadeOutData;

void BattleDisplay_InitTaskFadeOut(BattleSystem *battleSys, BattlerData *battlerData)
{
    FadeOutData *fadeOutData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(FadeOutData));

    fadeOutData->state = 0;
    fadeOutData->battleSys = battleSys;
    fadeOutData->command = battlerData->data[0];
    fadeOutData->battler = battlerData->battler;

    SysTask_Start(Task_FadeOut, fadeOutData, 0);
}

typedef struct ToggleVanishData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    MoveAnimation moveAnim;
    u8 command;
    u8 battler;
    u8 state;
    u8 toggleHide;
    int isSubstitute;
} ToggleVanishData;

void BattleDisplay_InitTaskToggleVanish(BattleSystem *battleSys, BattlerData *battlerData, ToggleVanishMessage *message)
{
    ToggleVanishData *toggleVanishData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(ToggleVanishData));

    toggleVanishData->battleSys = battleSys;
    toggleVanishData->battlerData = battlerData;
    toggleVanishData->command = message->command;
    toggleVanishData->battler = battlerData->battler;
    toggleVanishData->state = 0;
    toggleVanishData->toggleHide = message->toggle;
    toggleVanishData->isSubstitute = message->isSubstitute;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        toggleVanishData->moveAnim.species[i] = message->species[i];
        toggleVanishData->moveAnim.genders[i] = message->gender[i];
        toggleVanishData->moveAnim.isShiny[i] = message->isShiny[i];
        toggleVanishData->moveAnim.formNums[i] = message->formNum[i];
        toggleVanishData->moveAnim.personalities[i] = message->personality[i];
    }

    SysTask_Start(Task_ToggleVanish, toggleVanishData, 0);
}

void BattleDisplay_SetStatusIcon(BattleSystem *battleSys, BattlerData *battlerData, SetStatusIconMessage *message)
{
    BattleDisplay_ApplyStatusIcon(battleSys, battlerData, message);
    BattleController_EmitClearCommand(battleSys, battlerData->battler, message->command);
}

void BattleDisplay_PrintTrainerMessage(BattleSystem *battleSys, BattlerData *battlerData, TrainerMsgMessage *message)
{
    BattleMessageWaitTask *waitTask;
    int trainerID = Battler_GetTrainerID(battleSys, battlerData->battler);
    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = message->command;
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_PrintTrainerMessage(battleSys, trainerID, battlerData->battler, message->msg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

void BattleDisplay_PrintRecallMessage(BattleSystem *battleSys, BattlerData *battlerData, RecallMsgMessage *message)
{
    BattleMessageWaitTask *waitTask;
    MessageLoader *msgLoader;
    BattleMessage battleMsg;

    LoadRecallMessage(battleSys, battlerData, message, &battleMsg);

    msgLoader = BattleSystem_GetMessageLoader(battleSys);
    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = message->command;
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

void BattleDisplay_PrintSendOutMessage(BattleSystem *battleSys, BattlerData *battlerData, SendOutMsgMessage *message)
{
    BattleMessageWaitTask *waitTask;
    MessageLoader *msgLoader;
    BattleMessage battleMsg;

    LoadSendOutMessage(battleSys, battlerData, message, &battleMsg);

    msgLoader = BattleSystem_GetMessageLoader(battleSys);
    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = message->command;
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

void BattleDisplay_PrintBattleStartMessage(BattleSystem *battleSys, BattlerData *battlerData)
{
    BattleMessageWaitTask *waitTask;
    MessageLoader *msgLoader;
    BattleMessage battleMsg;

    LoadBattleStartMessage(battleSys, battlerData, &battleMsg);

    msgLoader = BattleSystem_GetMessageLoader(battleSys);
    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = BATTLE_COMMAND_PRINT_BATTLE_START_MESSAGE;
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

void BattleDisplay_PrintLeadMonMessage(BattleSystem *battleSys, BattlerData *battlerData, LeadMonMsgMessage *message)
{
    BattleMessageWaitTask *waitTask;
    MessageLoader *msgLoader;
    BattleMessage battleMsg;

    LoadLeadMonMessage(battleSys, battlerData, message, &battleMsg);

    msgLoader = BattleSystem_GetMessageLoader(battleSys);
    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = message->command;
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

typedef struct PlayLevelUpAnimationData {
    BattleSystem *battleSys;
    void *healthbox;
    u8 command;
    u8 battler;
    u8 state;
    u8 flashComplete;
} PlayLevelUpAnimationData;

void BattleDisplay_InitTaskPlayLevelUpAnimation(BattleSystem *battleSys, BattlerData *battlerData)
{
    PlayLevelUpAnimationData *playLevelUpAnimationData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(PlayLevelUpAnimationData));

    playLevelUpAnimationData->battleSys = battleSys;
    playLevelUpAnimationData->command = battlerData->data[0];
    playLevelUpAnimationData->battler = battlerData->battler;
    playLevelUpAnimationData->state = 0;
    playLevelUpAnimationData->healthbox = &battlerData->healthbox;

    SysTask_Start(Task_PlayLevelUpAnimation, playLevelUpAnimationData, 0);
}

typedef struct {
    BattleSystem *battleSys;
    u8 command;
    u8 battler;
    u8 msgIdx;
    u8 state;
    u8 delay;
    u8 unused[3];
} AlertMsgData;

void BattleDisplay_SetAlertMessage(BattleSystem *battleSys, BattlerData *battlerData, AlertMsgMessage *message)
{
    AlertMsgData *alertMsgData;
    MessageLoader *msgLoader;

    if (battlerData->bootState == BATTLER_BOOT_STATE_NORMAL) {
        msgLoader = BattleSystem_GetMessageLoader(battleSys);
        alertMsgData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(AlertMsgData));

        alertMsgData->battleSys = battleSys;
        alertMsgData->command = message->command;
        alertMsgData->battler = battlerData->battler;
        alertMsgData->state = 0;
        alertMsgData->msgIdx = BattleMessage_Print(battleSys, msgLoader, &message->msg, BattleSystem_GetTextSpeed(battleSys));

        SysTask_Start(Task_WaitForAlertMessagePrint, alertMsgData, 0);
    } else if (battlerData->bootState == BATTLER_BOOT_STATE_AI) {
        BattleController_EmitAlertMessageAck(battleSys, battlerData->battler);
        BattleController_EmitClearCommand(battleSys, battlerData->battler, message->command);
    } else {
        if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_LINK) == FALSE) {
            BattleController_EmitAlertMessageAck(battleSys, battlerData->battler);
        }

        BattleController_EmitClearCommand(battleSys, battlerData->battler, message->command);
    }
}

void BattleDisplay_RefreshHPGauge(BattleSystem *battleSys, BattlerData *battlerData, RefreshHPGaugeMessage *message)
{
    HealthBox *healthbox = &battlerData->healthbox;

    MI_CpuClearFast(&healthbox->state, sizeof(u8));
    healthbox->command = message->command;
    BattleDisplay_ApplyRefresh(battleSys, battlerData, message);
    BattleController_EmitClearCommand(healthbox->battleSys, healthbox->battler, healthbox->command);
}

typedef struct ForgetMoveData {
    BattleSystem *battleSys;
    BattlePartyContext *battlePartyCtx;
    BattleLearnMoveWide *wideScreen;
    u8 command;
    u8 battler;
    u8 state;
    u8 unused_0B;
    u16 move;
    u8 slot;
    u8 unused_0F;
} ForgetMoveData;

void BattleDisplay_InitTaskForgetMove(BattleSystem *battleSys, BattlerData *battlerData, ForgetMoveMessage *message)
{
    ForgetMoveData *forgetMoveData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(ForgetMoveData));

    forgetMoveData->state = 0;
    forgetMoveData->battleSys = battleSys;
    forgetMoveData->command = message->command;
    forgetMoveData->battler = battlerData->battler;
    forgetMoveData->move = message->move;
    forgetMoveData->slot = message->slot;
    forgetMoveData->battlePartyCtx = NULL;
    forgetMoveData->wideScreen = NULL;

    SysTask_Start(Task_ForgetMove, forgetMoveData, 0);
}

typedef struct SetMosaicData {
    BattleSystem *battleSys;
    PokemonSprite *monSprite;
    u8 command;
    u8 battler;
    u8 state;
    u8 intensity;
    u8 counter;
    u8 wait;
    u16 unused;
} SetMosaicData;

void BattleDisplay_InitTaskSetMosaic(BattleSystem *battleSys, BattlerData *battlerData, MosaicSetMessage *message)
{
    SetMosaicData *setMosaicData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(SetMosaicData));

    setMosaicData->state = 0;
    setMosaicData->battleSys = battleSys;
    setMosaicData->monSprite = battlerData->monSprite;
    setMosaicData->command = message->command;
    setMosaicData->battler = battlerData->battler;
    setMosaicData->intensity = message->intensity;
    setMosaicData->counter = 0;
    setMosaicData->wait = message->wait;

    SysTask_Start(Task_SetMosaic, setMosaicData, 0);
}

typedef struct AffinePulseTaskData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    PokemonSprite *sprite;
    u8 command;
    u8 battler;
    u16 species;
    u8 form;
    u8 gender;
    u8 isShiny;
    u8 state;
    u8 frame;
    u8 isEnemy;
    u8 cineShort; // MegaCinematicShort in sim_config_prj.ini: half-length beats
    u8 gen5Shot;
    u8 formSwapped;
    u8 stageCleared; // Healthboxes scrolled away for the cinematic
    u8 textboxHidden; // Message window BG plane hidden for the cinematic
    u16 cineFrame; // Frames since the charge started (the cinematic clock)
    s16 baseYOffset;
    u32 personality;
} AffinePulseTaskData;

void BattleDisplay_StartAffinePulse(BattleSystem *battleSys, BattlerData *battlerData, AffinePulseMessage *message)
{
    AffinePulseTaskData *data = Heap_Alloc(HEAP_ID_BATTLE, sizeof(AffinePulseTaskData));

    MI_CpuClear8(data, sizeof(AffinePulseTaskData));
    data->battleSys = battleSys;
    data->battlerData = battlerData;
    data->sprite = battlerData->monSprite;
    data->command = message->command;
    data->battler = battlerData->battler;
    data->species = message->species;
    data->form = message->form;
    data->gender = message->gender;
    data->isShiny = message->isShiny;
    data->personality = message->personality;
    data->baseYOffset = PokemonSprite_GetAttribute(data->sprite, MON_SPRITE_Y_OFFSET);
    data->isEnemy = BattleSystem_GetBattlerSide(battleSys, battlerData->battler) != 0;
    data->cineShort = SIM_Config_prj_GetConfig()->megaCinematicShort ? 1 : 0;
    data->gen5Shot = SIM_Battle3D_IsEnabled() && BattleSystem_AreAnimationsOn(battleSys);

    SysTask_Start(AffinePulseTask, data, 0);
}

void BattleDisplay_ReloadFormSprite(BattleSystem *battleSys, BattlerData *battlerData, int species, int gender, int isShiny, int form, u32 personality)
{
    int face = (battlerData->battlerType & 0x1) ? 2 : 0;
    PokemonSpriteTemplate template;
    PokemonSpriteTemplate *spriteTemplate;
    int yOffset;

    BuildPokemonSpriteTemplate(&template, species, gender, face, isShiny, form, personality);

    spriteTemplate = PokemonSprite_GetTemplate(battlerData->monSprite);
    *spriteTemplate = template;

    PokemonSprite_ScheduleReloadFromNARC(battlerData->monSprite);
    CharacterSprite_LoadPokemonSprite(spriteTemplate->narcID, spriteTemplate->character, HEAP_ID_BATTLE, PokemonSpriteData_GetTiles(BattleSystem_GetPokemonSpriteData(battleSys), battlerData->battler), personality, FALSE, face, spriteTemplate->spindaSpots);
    PokemonSpriteData_SetNarcID(BattleSystem_GetPokemonSpriteData(battleSys), battlerData->battler, spriteTemplate->narcID);
    PokemonSpriteData_SetPalette(BattleSystem_GetPokemonSpriteData(battleSys), battlerData->battler, spriteTemplate->palette);

    yOffset = LoadPokemonSpriteYOffset(species, gender, face, form, personality);
    PokemonSpriteData_SetYOffset(BattleSystem_GetPokemonSpriteData(battleSys), battlerData->battler, yOffset);

    yOffset = ov12_022384CC(battlerData->battlerType, 1) + yOffset;
    PokemonSprite_SetAttribute(battlerData->monSprite, MON_SPRITE_Y_CENTER, yOffset);
}

typedef struct PartyGaugeTask {
    BattleSystem *battleSys;
    u8 command;
    u8 battler;
    u8 battlerType;
    u8 state;
    u8 status[MAX_PARTY_SIZE];
    u8 midBattle;
    u8 gen5Deferred; // Gen 5: the player's battle-start tray waits for PLAYER_APPROACH
    u8 gen5Cleared;
    u16 gen5Frames;
} PartyGaugeTask;

void BattleDisplay_InitTaskShowBattleStartPartyGauge(BattleSystem *battleSys, BattlerData *battlerData, PartyGaugeData *partyGauge)
{
    PartyGaugeTask *task = Heap_Alloc(HEAP_ID_BATTLE, sizeof(PartyGaugeTask));

    task->state = 0;
    task->battleSys = battleSys;
    task->command = partyGauge->command;
    task->battler = battlerData->battler;
    task->battlerType = battlerData->battlerType;

    for (int i = 0; i < MAX_PARTY_SIZE; i++) {
        task->status[i] = partyGauge->status[i];
    }

    task->midBattle = FALSE;
    task->gen5Cleared = FALSE;
    task->gen5Frames = 0;
    task->gen5Deferred = (BattleSystem_GetBattlerSide(battleSys, battlerData->battler) == BATTLER_US
                             && (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_TRAINER)
                             && Gen5IntroScripted(battleSys))
        ? TRUE
        : FALSE;
    SysTask_Start(Task_ShowPartyGauge, task, 0);
}

void BattleDisplay_InitTaskHideBattleStartPartyGauge(BattleSystem *battleSys, BattlerData *battlerData, PartyGaugeData *partyGauge)
{
    PartyGaugeTask *task = Heap_Alloc(HEAP_ID_BATTLE, sizeof(PartyGaugeTask));

    task->state = 0;
    task->battleSys = battleSys;
    task->command = partyGauge->command;
    task->battler = battlerData->battler;
    task->battlerType = battlerData->battlerType;
    task->midBattle = FALSE;
    task->gen5Deferred = FALSE;
    task->gen5Cleared = FALSE;
    task->gen5Frames = 0;

    SysTask_Start(Task_HidePartyGauge, task, 0);
}

void BattleDisplay_InitTaskShowPartyGauge(BattleSystem *battleSys, BattlerData *battlerData, PartyGaugeData *partyGauge)
{
    PartyGaugeTask *task = Heap_Alloc(HEAP_ID_BATTLE, sizeof(PartyGaugeTask));

    task->state = 0;
    task->battleSys = battleSys;
    task->command = partyGauge->command;
    task->battler = battlerData->battler;
    task->battlerType = battlerData->battlerType;

    for (int i = 0; i < MAX_PARTY_SIZE; i++) {
        task->status[i] = partyGauge->status[i];
    }

    task->midBattle = TRUE;
    task->gen5Deferred = FALSE;
    task->gen5Cleared = FALSE;
    task->gen5Frames = 0;
    SysTask_Start(Task_ShowPartyGauge, task, 0);
}

void BattleDisplay_InitTaskHidePartyGauge(BattleSystem *battleSys, BattlerData *battlerData, PartyGaugeData *partyGauge)
{
    PartyGaugeTask *task = Heap_Alloc(HEAP_ID_BATTLE, sizeof(PartyGaugeTask));

    task->state = 0;
    task->battleSys = battleSys;
    task->command = partyGauge->command;
    task->battler = battlerData->battler;
    task->battlerType = battlerData->battlerType;
    task->midBattle = TRUE;
    task->gen5Deferred = FALSE;
    task->gen5Cleared = FALSE;
    task->gen5Frames = 0;

    SysTask_Start(Task_HidePartyGauge, task, 0);
}

void BattleDisplay_PrintLinkWaitMessage(BattleSystem *battleSys, BattlerData *battlerData)
{
    MessageLoader *msgLoader;
    BattleMessage battleMsg;

    if (battlerData->bootState == BATTLER_BOOT_STATE_NORMAL) {
        msgLoader = BattleSystem_GetMessageLoader(battleSys);

        battleMsg.id = BattleStrings_Text_CommunicatingPleaseStandBy;
        battleMsg.tags = TAG_NONE;

        BattleMessage_Print(battleSys, msgLoader, &battleMsg, 0);
        BattleSystem_SetWaitDial(battleSys, Window_AddWaitDial(BattleSystem_GetWindow(battleSys, 0), 1));
    }

    BattleController_EmitClearCommand(battleSys, battlerData->battler, 55);
}

void BattleDisplay_RestoreSprite(BattleSystem *battleSys, BattlerData *battlerData, MoveAnimation *animation)
{
    BattlerSpriteContext battlerSpriteCtx;

    BattleDisplay_PopulateBattlerContext(battleSys, animation, &battlerSpriteCtx, battlerData->battler);
    ov12_022382BC(&battlerSpriteCtx, HEAP_ID_BATTLE);
    BattleController_EmitClearCommand(battleSys, battlerData->battler, animation->command);
}

typedef struct SpriteToOAMData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    PokemonSprite *monSprite;
    u8 command;
    u8 battler;
    u8 state;
    u8 unused[1];
} SpriteToOAMData;

void BattleDisplay_InitTaskSpriteToOAM(BattleSystem *battleSys, BattlerData *battlerData)
{
    SpriteToOAMData *spriteToOAMData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(SpriteToOAMData));

    spriteToOAMData->state = 0;
    spriteToOAMData->battleSys = battleSys;
    spriteToOAMData->battlerData = battlerData;
    spriteToOAMData->command = battlerData->data[0];
    spriteToOAMData->battler = battlerData->battler;
    spriteToOAMData->monSprite = battlerData->monSprite;

    SysTask_Start(Task_SpriteToOAM, spriteToOAMData, 0);
}

typedef struct OAMToSpriteData {
    BattleSystem *battleSys;
    BattlerData *battlerData;
    PokemonSprite *monSprite;
    u8 command;
    u8 battler;
    u8 delay;
    u8 unused[1];
} OAMToSpriteData;

void BattleDisplay_InitTaskOAMToSprite(BattleSystem *battleSys, BattlerData *battlerData)
{
    OAMToSpriteData *oamToSpriteData = Heap_Alloc(HEAP_ID_BATTLE, sizeof(OAMToSpriteData));

    oamToSpriteData->delay = 0;
    oamToSpriteData->battleSys = battleSys;
    oamToSpriteData->battlerData = battlerData;
    oamToSpriteData->command = battlerData->data[0];
    oamToSpriteData->battler = battlerData->battler;
    oamToSpriteData->monSprite = battlerData->monSprite;

    SysTask_Start(Task_OAMToSprite, oamToSpriteData, 0);
}

void BattleDisplay_PrintResultMessage(BattleSystem *battleSys, BattlerData *battlerData)
{
    BattleMessageWaitTask *waitTask;
    MessageLoader *msgLoader;
    BattleMessage battleMsg;

    LoadResultMessage(battleSys, battlerData, &battleMsg);

    msgLoader = BattleSystem_GetMessageLoader(battleSys);
    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = BATTLE_COMMAND_PRINT_RESULT_MESSAGE;
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

void BattleDisplay_PrintEscapeMessage(BattleSystem *battleSys, BattlerData *battlerData, EscapeMsgMessage *message)
{
    BattleMessageWaitTask *waitTask;
    MessageLoader *msgLoader;
    BattleMessage battleMsg;

    LoadEscapeMessage(battleSys, battlerData, message, &battleMsg);

    msgLoader = BattleSystem_GetMessageLoader(battleSys);
    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = BATTLE_COMMAND_PRINT_ESCAPE_MESSAGE;
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

void BattleDisplay_PrintForfeitMessage(BattleSystem *battleSys, BattlerData *battlerData)
{
    BattleMessageWaitTask *waitTask;
    MessageLoader *msgLoader;
    BattleMessage battleMsg;

    LoadForfeitMessage(battleSys, battlerData, &battleMsg);

    msgLoader = BattleSystem_GetMessageLoader(battleSys);
    waitTask = (BattleMessageWaitTask *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleMessageWaitTask));

    waitTask->battleSys = battleSys;
    waitTask->command = BATTLE_COMMAND_PRINT_FORFEIT_MESSAGE;
    waitTask->battler = battlerData->battler;
    waitTask->msgIdx = BattleMessage_Print(battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(battleSys));

    StartBattleMessageWait(waitTask);
}

void BattleDisplay_RefreshSprite(BattleSystem *battleSys, BattlerData *battlerData, MoveAnimation *animation)
{
    BattlerSpriteContext battlerSpriteCtx;

    BattleDisplay_PopulateBattlerContext(battleSys, animation, &battlerSpriteCtx, battlerData->battler);
    ov12_02238390(&battlerSpriteCtx, HEAP_ID_BATTLE);
    BattleController_EmitClearCommand(battleSys, battlerData->battler, animation->command);
}

void BattleDisplay_FlyMoveHitSoundEffect(BattleSystem *battleSys, BattlerData *battlerData, MoveHitSoundMessage *message)
{
    int pan;

    if (battlerData->battlerType & BATTLER_THEM) {
        pan = BATTLE_SOUND_PAN_RIGHT;
    } else {
        pan = BATTLE_SOUND_PAN_LEFT;
    }

    switch (message->effectiveness) {
    case 0:
        Sound_PlayPannedEffect(SEQ_SE_DP_KOUKA_M_sseq, pan);
        break;
    case 2:
        Sound_PlayPannedEffect(SEQ_SE_DP_KOUKA_H_sseq, pan);
        break;
    case 1:
        Sound_PlayPannedEffect(SEQ_SE_DP_KOUKA_L_sseq, pan);
        break;
    }

    BattleController_EmitClearCommand(battleSys, battlerData->battler, message->command);
}

void BattleDisplay_PlayMusic(BattleSystem *battleSys, BattlerData *battlerData, MusicPlayMessage *message)
{
    Sound_PlayBGM(message->bgmID);
    BattleController_EmitClearCommand(battleSys, battlerData->battler, message->command);
}

static void Task_SetEncounter(SysTask *task, void *data)
{
    MonEncounterData *monEncounterData = data;
    BattleAnimSystem *battleAnimSys = BattleSystem_GetBattleAnimSystem(monEncounterData->battleSys);
    s16 x, y;

    switch (monEncounterData->state) {
    case 0:
        monEncounterData->delay = 28;
        monEncounterData->state++;
    case 1:
        if (--monEncounterData->delay) {
            break;
        }

        monEncounterData->state++;
    case 2:
        if (monEncounterData->face == FACE_FRONT) {
            ManagedSprite_GetPositionXY(monEncounterData->terrain->managedSprite, &x, &y);

            if (monEncounterData->battlerType == BATTLER_TYPE_SOLO_ENEMY || monEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
                if (x < (24 * 8)) {
                    ManagedSprite_OffsetPositionXY(monEncounterData->terrain->managedSprite, 8, 0);
                } else {
                    ManagedSprite_SetPositionXY(monEncounterData->terrain->managedSprite, 24 * 8, 8 * 11);
                }
            }

            ManagedSprite_GetPositionXY(monEncounterData->terrain->managedSprite, &x, &y);

            if (monEncounterData->battlerType == BATTLER_TYPE_SOLO_ENEMY) {
                PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, x);
            } else if (monEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
                x = PokemonSprite_GetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER) - x;
                x -= 24;

                PokemonSprite_AddAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, -x);
            } else if (monEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_2) {
                x = x - PokemonSprite_GetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER);
                x -= 16;

                PokemonSprite_AddAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, x);
            }

            if (PokemonSprite_GetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER) >= monEncounterData->targetPos) {
                PokemonSprite_InitAnim(monEncounterData->sprite, 1);
                PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_SHADOW_SHOULD_FOLLOW_Y, FALSE);
                PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_SHADOW_IS_AFFINE, FALSE);
                PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, monEncounterData->targetPos);
                PokemonSprite_LoadAnim(monEncounterData->battlerData->narc, BattleSystem_GetPokemonAnimManager(monEncounterData->battleSys), monEncounterData->sprite, monEncounterData->species, monEncounterData->face, 0, monEncounterData->battler);

                u8 cryDelay;
                PokemonSprite_LoadCryDelay(monEncounterData->battlerData->narc, &cryDelay, monEncounterData->species, monEncounterData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monEncounterData->battleSys, monEncounterData->battler),
                    monEncounterData->cryMod,
                    monEncounterData->species,
                    monEncounterData->formNum,
                    BATTLE_SOUND_PAN_RIGHT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);

                if (monEncounterData->battlerType == BATTLER_TYPE_SOLO_ENEMY || monEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
                    ManagedSprite_SetPositionXY(monEncounterData->terrain->managedSprite, 24 * 8, 8 * 11);
                }

                PokemonSprite_StartFade(monEncounterData->sprite, 8, 0, 0, 0);
                monEncounterData->state++;
            }
        } else {
            ManagedSprite_GetPositionXY(monEncounterData->terrain->managedSprite, &x, &y);

            if (monEncounterData->battlerType == BATTLER_TYPE_SOLO_PLAYER || monEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                if (x > 64) {
                    ManagedSprite_OffsetPositionXY(monEncounterData->terrain->managedSprite, -8, 0);
                } else {
                    ManagedSprite_SetPositionXY(monEncounterData->terrain->managedSprite, 64, 128 + 8);
                }
            }

            ManagedSprite_GetPositionXY(monEncounterData->terrain->managedSprite, &x, &y);

            if (monEncounterData->battlerType == BATTLER_TYPE_SOLO_PLAYER) {
                PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, x);
            } else if (monEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                x = x - PokemonSprite_GetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER);
                x -= 24;
                PokemonSprite_AddAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, x);
            } else if (monEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_2) {
                x = PokemonSprite_GetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER) - x;
                x -= 16;
                PokemonSprite_AddAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, -x);
            }

            if (PokemonSprite_GetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER) <= monEncounterData->targetPos) {
                PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_X_CENTER, monEncounterData->targetPos);
                PokemonSprite_LoadAnim(monEncounterData->battlerData->narc,
                    BattleSystem_GetPokemonAnimManager(monEncounterData->battleSys),
                    monEncounterData->sprite,
                    monEncounterData->species,
                    monEncounterData->face,
                    0,
                    monEncounterData->battler);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monEncounterData->battlerData->narc, &cryDelay, monEncounterData->species, monEncounterData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monEncounterData->battleSys, monEncounterData->battler),
                    monEncounterData->cryMod,
                    monEncounterData->species,
                    monEncounterData->formNum,
                    BATTLE_SOUND_PAN_LEFT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);

                if (monEncounterData->battlerType == BATTLER_TYPE_SOLO_PLAYER || monEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                    ManagedSprite_SetPositionXY(monEncounterData->terrain->managedSprite, 64, 128 + 8);
                }

                monEncounterData->state++;
            }
        }
        break;
    case 3:
        if (PokemonAnimManager_HasAnimCompleted(BattleSystem_GetPokemonAnimManager(monEncounterData->battleSys), monEncounterData->battler) == TRUE
            && PokemonSprite_IsAnimActive(monEncounterData->sprite) == FALSE) {
            if (monEncounterData->isShiny) {
                MoveAnimation moveAnim;

                #ifdef SDK_BUILD_ARM
                BattleController_SetMoveAnimation(monEncounterData->battleSys, NULL, &moveAnim, 1, 11, monEncounterData->battler, monEncounterData->battler, NULL);
                #else
                BattleController_SetMoveAnimation(monEncounterData->battleSys, NULL, &moveAnim, 1, 11, monEncounterData->battler, monEncounterData->battler, 0);
                #endif
                BattleDisplay_PlayMoveAnimation(monEncounterData->battleSys, monEncounterData->battlerData, battleAnimSys, &moveAnim);
                monEncounterData->state = 4;
            } else {
                monEncounterData->state = 0xFF;
            }
        }
        break;
    case 4:
        BattleAnimSystem_ExecuteScript(battleAnimSys);

        if (BattleAnimSystem_IsMoveActive(battleAnimSys) == FALSE) {
            BattleAnimSystem_FreeScriptData(battleAnimSys);
            monEncounterData->state = 0xFF;
        }
        break;
    default:
        Sound_Set2PokemonCriesAllowed(FALSE);
        BattleController_EmitClearCommand(monEncounterData->battleSys, monEncounterData->battler, monEncounterData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_SetGiratinaEncounter(SysTask *task, void *data)
{
    MonEncounterData *monEncounterData = data;
    BattleAnimSystem *battleAnimSys = BattleSystem_GetBattleAnimSystem(monEncounterData->battleSys);
    s16 x, y;

    switch (monEncounterData->state) {
    case 0:
        monEncounterData->delay = 28;
        monEncounterData->state++;
    case 1:
        if (--monEncounterData->delay) {
            break;
        }

        monEncounterData->state++;
    case 2:
        ManagedSprite_GetPositionXY(monEncounterData->terrain->managedSprite, &x, &y);

        if (monEncounterData->battlerType == BATTLER_TYPE_SOLO_ENEMY || monEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
            if (x < (24 * 8)) {
                ManagedSprite_OffsetPositionXY(monEncounterData->terrain->managedSprite, 8, 0);
            } else {
                ManagedSprite_SetPositionXY(monEncounterData->terrain->managedSprite, 24 * 8, 8 * 11);
            }
        }

        ManagedSprite_GetPositionXY(monEncounterData->terrain->managedSprite, &x, &y);
        PokemonSprite_AddAttribute(monEncounterData->sprite, MON_SPRITE_Y_CENTER, 8 / 2);

        if (PokemonSprite_GetAttribute(monEncounterData->sprite, MON_SPRITE_Y_CENTER) >= monEncounterData->targetPos) {
            PokemonSprite_InitAnim(monEncounterData->sprite, 1);
            PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_SHADOW_SHOULD_FOLLOW_Y, FALSE);
            PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_SHADOW_IS_AFFINE, FALSE);
            PokemonSprite_SetAttribute(monEncounterData->sprite, MON_SPRITE_Y_CENTER, monEncounterData->targetPos);
            PokemonSprite_LoadAnim(monEncounterData->battlerData->narc,
                BattleSystem_GetPokemonAnimManager(monEncounterData->battleSys),
                monEncounterData->sprite,
                monEncounterData->species,
                monEncounterData->face,
                0,
                monEncounterData->battler);

            u8 cryDelay;

            PokemonSprite_LoadCryDelay(monEncounterData->battlerData->narc, &cryDelay, monEncounterData->species, monEncounterData->battlerType);
            Species_PlayDelayedCry(BattleSystem_GetChatotCry(monEncounterData->battleSys, monEncounterData->battler),
                monEncounterData->cryMod,
                monEncounterData->species,
                monEncounterData->formNum,
                BATTLE_SOUND_PAN_RIGHT,
                SOUND_VOLUME_MAX,
                0,
                HEAP_ID_BATTLE,
                cryDelay);

            ManagedSprite_SetPositionXY(monEncounterData->terrain->managedSprite, 24 * 8, 8 * 11);
            PokemonSprite_StartFade(monEncounterData->sprite, 8, 0, 0, 0);

            monEncounterData->state++;
        }
        break;
    case 3:
        if (PokemonAnimManager_HasAnimCompleted(BattleSystem_GetPokemonAnimManager(monEncounterData->battleSys), monEncounterData->battler) == TRUE
            && PokemonSprite_IsAnimActive(monEncounterData->sprite) == FALSE) {
            if (monEncounterData->isShiny) {
                MoveAnimation moveAnim;

                #ifdef SDK_BUILD_ARM
                BattleController_SetMoveAnimation(monEncounterData->battleSys, NULL, &moveAnim, 1, 11, monEncounterData->battler, monEncounterData->battler, NULL);
                #else
                BattleController_SetMoveAnimation(monEncounterData->battleSys, NULL, &moveAnim, 1, 11, monEncounterData->battler, monEncounterData->battler, 0);
                #endif
                BattleDisplay_PlayMoveAnimation(monEncounterData->battleSys, monEncounterData->battlerData, battleAnimSys, &moveAnim);
                monEncounterData->state = 4;
            } else {
                monEncounterData->state = 0xFF;
            }
        }
        break;
    case 4:
        BattleAnimSystem_ExecuteScript(battleAnimSys);

        if (BattleAnimSystem_IsMoveActive(battleAnimSys) == FALSE) {
            BattleAnimSystem_FreeScriptData(battleAnimSys);
            monEncounterData->state = 0xFF;
        }
        break;
    default:
        Sound_Set2PokemonCriesAllowed(FALSE);
        BattleController_EmitClearCommand(monEncounterData->battleSys, monEncounterData->battler, monEncounterData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_ShowEncounter(SysTask *task, void *data)
{
    MonShowData *monShowData = data;

    switch (monShowData->state) {
    case 0:
        monShowData->delay = 0;
        monShowData->btlMonObjData = NULL;

        if (BattleSystem_GetBattleType(monShowData->battleSys) & BATTLE_TYPE_2vs2) {
            if ((BattleSystem_GetBattleStatusMask(monShowData->battleSys) & BATTLE_STATUS_RECORDED) == FALSE
                && monShowData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                monShowData->btlMonObjData = BattleDisplay_NewMonOBJData(monShowData->battleSys);
            }
        } else if ((BattleSystem_GetBattleStatusMask(monShowData->battleSys) & BATTLE_STATUS_RECORDED) == FALSE) {
            if (BattleSystem_IsInitialized(monShowData->battleSys) == TRUE && monShowData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                monShowData->btlMonObjData = BattleDisplay_NewMonOBJData(monShowData->battleSys);
            } else if (monShowData->battlerType == BATTLER_TYPE_SOLO_PLAYER) {
                monShowData->btlMonObjData = BattleDisplay_NewMonOBJData(monShowData->battleSys);
            }
        }

        monShowData->state++;
        break;
    case 1:
        BallCapsuleConfig ballCapCfg = { 0 };

        ballCapCfg.battlerType = monShowData->battlerType;
        ballCapCfg.mon = BattleSystem_GetPartyPokemon(monShowData->battleSys, monShowData->battler, monShowData->selectedPartySlot);
        monShowData->ballCapsuleSealEffect = ov12_02236004(HEAP_ID_BATTLE, &ballCapCfg);

        ov12_02236320(monShowData->ballCapsuleSealEffect);
        monShowData->state++;
        break;
    case 2:
        if (sGen5ShowPending[monShowData->battler]) {
            // Gen 5: the mon pops when the 3D ball opens (the stage keeps it hidden until it
            // materializes); no 2D ball, no ball-open particles
            if (ov12_02236374(monShowData->ballCapsuleSealEffect) != 1 || !BattleGen5Cam_IsBallOpened(monShowData->battler)) {
                break;
            }

            PokemonSpriteManager *monSpriteMan = BattleSystem_GetPokemonSpriteManager(monShowData->battleSys);
            SpriteAnimFrame animFrames[MAX_ANIMATION_FRAMES];

            PokemonSprite_LoadAnimFrames(monShowData->battlerData->narc, &animFrames[0], monShowData->species, monShowData->battlerType);
            monShowData->battlerData->monSprite = BattleDisplay_NewPokemonSprite(monShowData->battleSys,
                monSpriteMan,
                &monShowData->spriteTemplate,
                gBattlerEncounterX[monShowData->battlerType][0],
                gEncounterCoords[monShowData->battlerType][1],
                gEncounterCoords[monShowData->battlerType][2],
                monShowData->yOffset,
                monShowData->height,
                monShowData->shadowXOffset,
                monShowData->shadowSize,
                monShowData->battler,
                &animFrames[0],
                NULL);

            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X, 0);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_Y, 0);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SHADOW_SHOULD_FOLLOW_Y, FALSE);
            PokemonSprite_StartFade(monShowData->battlerData->monSprite, 16, 16, 0, sFadeColors[monShowData->capturedBall]);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_HIDE, FALSE);

            // Ball Capsule seals still play on the Gen 5 ball open. Without a capsule this call
            // plays the legacy 2D ball-open burst instead, which would draw a second burst
            // beside the Gen 5 one, so only call it for a mon that carries seals.
            if (Pokemon_GetValue(BattleSystem_GetPartyPokemon(monShowData->battleSys, monShowData->battler, monShowData->selectedPartySlot),
                    MON_DATA_BALL_CAPSULE_ID, NULL)
                != 0) {
                ov12_022363B4(monShowData->ballCapsuleSealEffect);
            }

            if (monShowData->face == FACE_FRONT) {
                Sound_PlayPannedEffect(SEQ_SE_DP_SLOT01_sseq_1, BATTLE_SOUND_PAN_RIGHT);
            } else {
                Sound_PlayPannedEffect(SEQ_SE_DP_SLOT01_sseq_1, BATTLE_SOUND_PAN_LEFT);
            }

            if (monShowData->btlMonObjData) {
                BattleMonOBJData_Free(monShowData->btlMonObjData);
                monShowData->btlMonObjData = NULL;
            }

            monShowData->state++;
            break;
        }

        if (ov12_02237890(monShowData->battlerData->ballRotation) != 0) {
            break;
        }

        if (ov12_02236374(monShowData->ballCapsuleSealEffect) != 1) {
            break;
        }

        if (ov12_02237810(monShowData->battlerData->ballRotation) == 1) {
            if (monShowData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_2) {
                monShowData->delay++;

                if (monShowData->delay >= 12) {
                    monShowData->delay = 0;
                } else {
                    break;
                }
            }

            PokemonSpriteManager *monSpriteMan = BattleSystem_GetPokemonSpriteManager(monShowData->battleSys);
            SpriteAnimFrame animFrames[MAX_ANIMATION_FRAMES];

            PokemonSprite_LoadAnimFrames(monShowData->battlerData->narc, &animFrames[0], monShowData->species, monShowData->battlerType);
            monShowData->battlerData->monSprite = BattleDisplay_NewPokemonSprite(monShowData->battleSys,
                monSpriteMan,
                &monShowData->spriteTemplate,
                gBattlerEncounterX[monShowData->battlerType][0],
                gEncounterCoords[monShowData->battlerType][1],
                gEncounterCoords[monShowData->battlerType][2],
                monShowData->yOffset,
                monShowData->height,
                monShowData->shadowXOffset,
                monShowData->shadowSize,
                monShowData->battler,
                &animFrames[0],
                NULL);

            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X, 0);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_Y, 0);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SHADOW_SHOULD_FOLLOW_Y, FALSE);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_HIDE, TRUE);

            PokemonSprite_StartFade(monShowData->battlerData->monSprite, 16, 16, 0, sFadeColors[monShowData->capturedBall]);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_HIDE, FALSE);

            ov12_022363B4(monShowData->ballCapsuleSealEffect);

            if (monShowData->face == FACE_FRONT) {
                Sound_PlayPannedEffect(SEQ_SE_DP_SLOT01_sseq_1, BATTLE_SOUND_PAN_RIGHT);
            } else {
                Sound_PlayPannedEffect(SEQ_SE_DP_SLOT01_sseq_1, BATTLE_SOUND_PAN_LEFT);
            }

            if (monShowData->btlMonObjData) {
                BattleMonOBJData_Free(monShowData->btlMonObjData);
                monShowData->btlMonObjData = NULL;
            }

            monShowData->state++;
        }
        break;
    case 3:
        if (monShowData->battlerData->ballRotation == NULL || ov12_022377F8(monShowData->battlerData->ballRotation) != 1) {
            monShowData->state++;
        }
    case 4:
        if (PokemonSprite_GetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X) == 0x100 && ov12_022363C4(monShowData->ballCapsuleSealEffect) == 0) {
            if (monShowData->face == FACE_FRONT) {
                PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);
                PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SHADOW_IS_AFFINE, FALSE);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler),
                    monShowData->cryMod,
                    monShowData->species,
                    monShowData->formNum,
                    BATTLE_SOUND_PAN_RIGHT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);
            } else {
                PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler),
                    monShowData->cryMod,
                    monShowData->species,
                    monShowData->formNum,
                    BATTLE_SOUND_PAN_LEFT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);
            }

            PokemonSprite_LoadAnim(monShowData->battlerData->narc,
                BattleSystem_GetPokemonAnimManager(monShowData->battleSys),
                monShowData->battlerData->monSprite,
                monShowData->species,
                monShowData->face,
                0,
                monShowData->battler);
            PokemonSprite_StartFade(monShowData->battlerData->monSprite, 16, 0, 0, sFadeColors[monShowData->capturedBall]);

            monShowData->state = 5;
        } else if (PokemonSprite_GetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X) >= 0x100) {
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X, 0x100);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_Y, 0x100);

            if (monShowData->face == FACE_FRONT) {
                PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);
                PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SHADOW_IS_AFFINE, FALSE);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler),
                    monShowData->cryMod,
                    monShowData->species,
                    monShowData->formNum,
                    BATTLE_SOUND_PAN_RIGHT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);
            } else {
                PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler),
                    monShowData->cryMod,
                    monShowData->species,
                    monShowData->formNum,
                    BATTLE_SOUND_PAN_LEFT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);
            }

            PokemonSprite_LoadAnim(monShowData->battlerData->narc,
                BattleSystem_GetPokemonAnimManager(monShowData->battleSys),
                monShowData->battlerData->monSprite,
                monShowData->species,
                monShowData->face,
                0,
                monShowData->battler);
            PokemonSprite_StartFade(monShowData->battlerData->monSprite, 16, 0, 1, sFadeColors[monShowData->capturedBall]);

            monShowData->state = 5;
        } else {
            PokemonSprite_AddAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X, 0x20);
            PokemonSprite_AddAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_Y, 0x20);
            PokemonSprite_CalcScaledYOffset(monShowData->battlerData->monSprite, monShowData->height);
        }
        break;
    case 5:
        if (ov12_022363C4(monShowData->ballCapsuleSealEffect) == 0) {
            monShowData->state = 6;
        }
        break;
    case 6:
        if (PokemonAnimManager_HasAnimCompleted(BattleSystem_GetPokemonAnimManager(monShowData->battleSys), monShowData->battler) == TRUE
            && PokemonSprite_IsAnimActive(monShowData->battlerData->monSprite) == FALSE) {
            if (monShowData->battlerData->ballRotation != NULL) {
                ov12_0223783C(monShowData->battlerData->ballRotation);
            }
            monShowData->battlerData->ballRotation = NULL;
            sGen5ShowPending[monShowData->battler] = FALSE;
            ov12_02236428(monShowData->ballCapsuleSealEffect);

            if (monShowData->isShiny) {
                MoveAnimation moveAnim;

                monShowData->battleAnimSys = BattleAnimSystem_New(HEAP_ID_BATTLE);
                #ifdef SDK_BUILD_ARM
                BattleController_SetMoveAnimation(monShowData->battleSys, NULL, &moveAnim, 1, 11, monShowData->battler, monShowData->battler, NULL);
                #else
                BattleController_SetMoveAnimation(monShowData->battleSys, NULL, &moveAnim, 1, 11, monShowData->battler, monShowData->battler, 0);
                #endif
                BattleDisplay_PlayMoveAnimation(monShowData->battleSys, monShowData->battlerData, monShowData->battleAnimSys, &moveAnim);
                monShowData->state = 7;
            } else {
                monShowData->state = 0xFF;
            }
        }
        break;
    case 7:
        BattleAnimSystem_ExecuteScript(monShowData->battleAnimSys);

        if (BattleAnimSystem_IsMoveActive(monShowData->battleAnimSys) == FALSE) {
            BattleAnimSystem_FreeScriptData(monShowData->battleAnimSys);
            BattleAnimSystem_Delete(monShowData->battleAnimSys);
            monShowData->state = 0xFF;
        }
        break;
    default:
        Sound_Set2PokemonCriesAllowed(FALSE);
        BattleController_EmitClearCommand(monShowData->battleSys, monShowData->battler, monShowData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

const u8 sBallThrowTypes[] = {
    6,
    1,
    8,
    3,
    7,
    5
};

#define TOTEM_STEP_ASIDE_FRAMES 16

typedef struct TotemStepAside {
    BattleSystem *battleSys;
    int startOffset;
    int frame;
} TotemStepAside;

// The lone Totem enters and stands where a wild single does
static int BattleDisplay_LayoutType(int battlerType)
{
    return TotemBattle_HomeOffsetX(battlerType) != 0 ? BATTLER_TYPE_SOLO_ENEMY : battlerType;
}

// Slides the Totem from centre stage to its doubles spot while its ally fades in
static void BattleDisplay_TotemStepAsideTask(SysTask *task, void *data)
{
    TotemStepAside *stepAside = data;
    PokemonSprite *sprite = BattleSystem_GetBattlerData(stepAside->battleSys, BATTLER_ENEMY_1)->monSprite;
    int offset;

    stepAside->frame++;
    offset = stepAside->startOffset - stepAside->startOffset * stepAside->frame / TOTEM_STEP_ASIDE_FRAMES;
    TotemBattle_SetHomeOffsetX(offset);

    if (sprite != NULL) {
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_X_CENTER, gBattlerEncounterX[BATTLER_TYPE_ENEMY_SIDE_SLOT_1][0] + offset);
    }

    if (stepAside->frame >= TOTEM_STEP_ASIDE_FRAMES) {
        Heap_Free(stepAside);
        SysTask_Done(task);
    }
}

static void BattleDisplay_StartTotemStepAside(BattleSystem *battleSys)
{
    TotemStepAside *stepAside;
    int offset = TotemBattle_HomeOffsetX(BATTLER_TYPE_ENEMY_SIDE_SLOT_1);

    if (offset == 0) {
        return;
    }

    stepAside = Heap_Alloc(HEAP_ID_BATTLE, sizeof(TotemStepAside));
    stepAside->battleSys = battleSys;
    stepAside->startOffset = offset;
    stepAside->frame = 0;
    SysTask_Start(BattleDisplay_TotemStepAsideTask, stepAside, 0);
}

// The Totem's ally is summoned rather than sent out, so it fades in from white with no ball
static void BattleDisplay_SummonTotemAlly(MonShowData *monShowData)
{
    PokemonSpriteManager *monSpriteMan = BattleSystem_GetPokemonSpriteManager(monShowData->battleSys);
    SpriteAnimFrame animFrames[MAX_ANIMATION_FRAMES];
    u8 cryDelay;

    PokemonSprite_LoadAnimFrames(monShowData->battlerData->narc, &animFrames[0], monShowData->species, monShowData->battlerType);
    monShowData->battlerData->monSprite = BattleDisplay_NewPokemonSprite(monShowData->battleSys,
        monSpriteMan,
        &monShowData->spriteTemplate,
        gEncounterCoords[monShowData->battlerType][0],
        gEncounterCoords[monShowData->battlerType][1],
        gEncounterCoords[monShowData->battlerType][2],
        monShowData->yOffset,
        monShowData->height,
        monShowData->shadowXOffset,
        monShowData->shadowSize,
        monShowData->battler,
        &animFrames[0],
        NULL);

    monShowData->ballRotation = NULL;
    monShowData->ballCapsuleSealEffect = NULL;
    monShowData->btlMonObjData = NULL;

    // The encounter coords are the off-screen start of the send-out slide, which a
    // summoned ally never runs: left there, its sprite stays off-screen at
    // xCenter=-100. Put it straight on its doubles home (the Totem steps aside
    // to its own doubles spot in BattleDisplay_StartTotemStepAside below), so
    // both enemy sprites stand clearly apart and move animations, which aim
    // by battler type, land on the sprite that is actually there.
    PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_X_CENTER, gBattlerEncounterX[BATTLER_TYPE_ENEMY_SIDE_SLOT_2][0]);
    PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);
    PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SHADOW_IS_AFFINE, 0);
    PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
    Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler), monShowData->cryMod, monShowData->species, monShowData->formNum, BATTLE_SOUND_PAN_RIGHT, SOUND_VOLUME_MAX, FALSE, HEAP_ID_BATTLE, cryDelay);
    PokemonSprite_LoadAnim(monShowData->battlerData->narc, BattleSystem_GetPokemonAnimManager(monShowData->battleSys), monShowData->battlerData->monSprite, monShowData->species, monShowData->face, 0, monShowData->battler);
    PokemonSprite_StartFade(monShowData->battlerData->monSprite, 16, 0, 1, 0x7FFF);
    BattleDisplay_StartTotemStepAside(monShowData->battleSys);

    monShowData->state = 5;
}

static void Task_ShowPokemon(SysTask *task, void *data)
{
    MonShowData *monShowData = data;
    BattleAnimSystem *battleAnimSys = BattleSystem_GetBattleAnimSystem(monShowData->battleSys);

    switch (monShowData->state) {
    case 0:
        if (TotemBattle_UsesSosLayout(monShowData->battleSys) && monShowData->battler == BATTLER_ENEMY_2) {
            BattleDisplay_SummonTotemAlly(monShowData);
            break;
        }

        BallThrow ballThrow;

        ballThrow.type = sBallThrowTypes[monShowData->battlerType];
        ballThrow.heapID = HEAP_ID_BATTLE;
        ballThrow.target = monShowData->battler;
        ballThrow.ballID = monShowData->capturedBall;
        ballThrow.cellActorSys = BattleSystem_GetSpriteSystem(monShowData->battleSys);
        ballThrow.paletteSys = BattleSystem_GetPaletteData(monShowData->battleSys);
        ballThrow.bgPrio = 1;
        ballThrow.surface = 0;

        if (monShowData->isQuickSendOut == 1) {
            ballThrow.mode = BALL_THROW_MODE_SEND_OUT_QUICK;
        } else {
            ballThrow.mode = BALL_THROW_MODE_SEND_OUT;
        }

        monShowData->ballRotation = ov12_02237728(&ballThrow);
        PokemonSpriteManager *monSpriteMan = BattleSystem_GetPokemonSpriteManager(monShowData->battleSys);
        SpriteAnimFrame animFrames[MAX_ANIMATION_FRAMES];

        PokemonSprite_LoadAnimFrames(monShowData->battlerData->narc, &animFrames[0], monShowData->species, monShowData->battlerType);
        monShowData->battlerData->monSprite = BattleDisplay_NewPokemonSprite(monShowData->battleSys,
            monSpriteMan,
            &monShowData->spriteTemplate,
            gBattlerEncounterX[monShowData->battlerType][0],
            gEncounterCoords[monShowData->battlerType][1],
            gEncounterCoords[monShowData->battlerType][2],
            monShowData->yOffset,
            monShowData->height,
            monShowData->shadowXOffset,
            monShowData->shadowSize,
            monShowData->battler,
            &animFrames[0],
            NULL);

        PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X, 0);
        PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_Y, 0);
        PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SHADOW_SHOULD_FOLLOW_Y, FALSE);
        PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_HIDE, TRUE);
        monShowData->btlMonObjData = NULL;
        monShowData->btlMonObjData = BattleDisplay_NewMonOBJData(monShowData->battleSys);
        monShowData->state++;
        break;
    case 1:
        BallCapsuleConfig ballCapCfg = { 0 };

        ballCapCfg.battlerType = monShowData->battlerType;
        ballCapCfg.mon = BattleSystem_GetPartyPokemon(monShowData->battleSys, monShowData->battler, monShowData->selectedPartySlot);
        ballCapCfg.ballTypeOverride = monShowData->capturedBall;

        monShowData->ballCapsuleSealEffect = ov12_02236004(HEAP_ID_BATTLE, &ballCapCfg);
        ov12_02236320(monShowData->ballCapsuleSealEffect);
        monShowData->state++;
        break;
    case 2:
        if (ov12_02237890(monShowData->ballRotation) != 0 && monShowData->isQuickSendOut == 0) {
            break;
        }

        if (ov12_02236374(monShowData->ballCapsuleSealEffect) != 1) {
            break;
        }

        if (ov12_02237810(monShowData->ballRotation) == 1) {
            if (monShowData->btlMonObjData) {
                BattleMonOBJData_Free(monShowData->btlMonObjData);
            }

            PokemonSprite_StartFade(monShowData->battlerData->monSprite, 16, 16, 0, sFadeColors[monShowData->capturedBall]);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_HIDE, FALSE);

            ov12_022363B4(monShowData->ballCapsuleSealEffect);

            if (monShowData->face == FACE_FRONT) {
                Sound_PlayPannedEffect(SEQ_SE_DP_SLOT01_sseq_1, BATTLE_SOUND_PAN_RIGHT);
            } else {
                Sound_PlayPannedEffect(SEQ_SE_DP_SLOT01_sseq_1, BATTLE_SOUND_PAN_LEFT);
            }

            monShowData->state++;
        }
        break;
    case 3:
        if (ov12_022377F8(monShowData->ballRotation) != 1) {
            monShowData->state++;
        }
    case 4:
        if (PokemonSprite_GetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X) == 0x100 && ov12_022363C4(monShowData->ballCapsuleSealEffect) == 0) {
            if (monShowData->face == FACE_FRONT) {
                PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);
                PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SHADOW_IS_AFFINE, FALSE);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler),
                    monShowData->cryMod,
                    monShowData->species,
                    monShowData->formNum,
                    BATTLE_SOUND_PAN_RIGHT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);
            } else {
                PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler),
                    monShowData->cryMod,
                    monShowData->species,
                    monShowData->formNum,
                    BATTLE_SOUND_PAN_LEFT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);
            }

            PokemonSprite_LoadAnim(monShowData->battlerData->narc,
                BattleSystem_GetPokemonAnimManager(monShowData->battleSys),
                monShowData->battlerData->monSprite,
                monShowData->species,
                monShowData->face,
                0,
                monShowData->battler);
            PokemonSprite_StartFade(monShowData->battlerData->monSprite, 16, 0, 0, sFadeColors[monShowData->capturedBall]);
            monShowData->state = 5;
        } else if (PokemonSprite_GetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X) >= 0x100) {
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X, 0x100);
            PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_Y, 0x100);

            if (monShowData->face == FACE_FRONT) {
                PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);
                PokemonSprite_SetAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SHADOW_IS_AFFINE, FALSE);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler),
                    monShowData->cryMod,
                    monShowData->species,
                    monShowData->formNum,
                    BATTLE_SOUND_PAN_RIGHT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);
            } else {
                PokemonSprite_InitAnim(monShowData->battlerData->monSprite, 1);

                u8 cryDelay;

                PokemonSprite_LoadCryDelay(monShowData->battlerData->narc, &cryDelay, monShowData->species, monShowData->battlerType);
                Species_PlayDelayedCry(BattleSystem_GetChatotCry(monShowData->battleSys, monShowData->battler),
                    monShowData->cryMod,
                    monShowData->species,
                    monShowData->formNum,
                    BATTLE_SOUND_PAN_LEFT,
                    SOUND_VOLUME_MAX,
                    0,
                    HEAP_ID_BATTLE,
                    cryDelay);
            }

            PokemonSprite_LoadAnim(monShowData->battlerData->narc,
                BattleSystem_GetPokemonAnimManager(monShowData->battleSys),
                monShowData->battlerData->monSprite,
                monShowData->species,
                monShowData->face,
                0,
                monShowData->battler);
            PokemonSprite_StartFade(monShowData->battlerData->monSprite, 16, 0, 1, sFadeColors[monShowData->capturedBall]);
            monShowData->state = 5;
        } else {
            PokemonSprite_AddAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_X, 0x20);
            PokemonSprite_AddAttribute(monShowData->battlerData->monSprite, MON_SPRITE_SCALE_Y, 0x20);
            PokemonSprite_CalcScaledYOffset(monShowData->battlerData->monSprite, monShowData->height);
        }
        break;
    case 5:
        if (monShowData->ballCapsuleSealEffect == NULL || ov12_022363C4(monShowData->ballCapsuleSealEffect) == 0) {
            monShowData->state = 6;
        }
        break;
    case 6:
        if (PokemonAnimManager_HasAnimCompleted(BattleSystem_GetPokemonAnimManager(monShowData->battleSys), monShowData->battler) == TRUE
            && PokemonSprite_IsAnimActive(monShowData->battlerData->monSprite) == FALSE) {
            if (monShowData->ballRotation != NULL) {
                ov12_0223783C(monShowData->ballRotation);
                ov12_02236428(monShowData->ballCapsuleSealEffect);
            }

            if (monShowData->isShiny) {
                MoveAnimation moveAnim;

                #ifdef SDK_BUILD_ARM
                BattleController_SetMoveAnimation(monShowData->battleSys, NULL, &moveAnim, 1, 11, monShowData->battler, monShowData->battler, NULL);
                #else
                BattleController_SetMoveAnimation(monShowData->battleSys, NULL, &moveAnim, 1, 11, monShowData->battler, monShowData->battler, 0);
                #endif
                BattleDisplay_PlayMoveAnimation(monShowData->battleSys, monShowData->battlerData, battleAnimSys, &moveAnim);
                monShowData->state = 7;
            } else {
                monShowData->state = 8;
            }
        }
        break;
    case 7:
    case 9:
    case 11:
        BattleAnimSystem_ExecuteScript(battleAnimSys);

        if (BattleAnimSystem_IsMoveActive(battleAnimSys) == FALSE) {
            BattleAnimSystem_FreeScriptData(battleAnimSys);
            monShowData->state++;
        }
        break;
    case 8:
        if (monShowData->isSubstitute) {
            MoveAnimation moveAnim;

            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(monShowData->battleSys, NULL, &moveAnim, 1, 15, monShowData->battler, monShowData->battler, NULL);
            #else
            BattleController_SetMoveAnimation(monShowData->battleSys, NULL, &moveAnim, 1, 15, monShowData->battler, monShowData->battler, 0);
            #endif
            BattleDisplay_PlayMoveAnimation(monShowData->battleSys, monShowData->battlerData, battleAnimSys, &moveAnim);
            monShowData->state++;
        } else {
            monShowData->state = 0xFF;
        }
        break;
    case 10:
        BattlerSpriteContext battlerSpriteCtx;
        MoveAnimation moveAnim;

        BattleDisplay_PopulateBattlerContext(monShowData->battleSys, &monShowData->moveAnim, &battlerSpriteCtx, monShowData->battler);
        ov12_02238390(&battlerSpriteCtx, HEAP_ID_BATTLE);
        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(monShowData->battleSys, NULL, &moveAnim, 1, 16, monShowData->battler, monShowData->battler, NULL);
        #else
        BattleController_SetMoveAnimation(monShowData->battleSys, NULL, &moveAnim, 1, 16, monShowData->battler, monShowData->battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(monShowData->battleSys, monShowData->battlerData, battleAnimSys, &moveAnim);

        monShowData->battlerData->isAlternateSprite = 1;
        monShowData->state++;
        break;
    default:
        BattleController_EmitClearCommand(monShowData->battleSys, monShowData->battler, monShowData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_ReturnPokemon(SysTask *task, void *data)
{
    MonReturnData *monReturnData = data;
    BattleAnimSystem *battleAnimSys = BattleSystem_GetBattleAnimSystem(monReturnData->battleSys);

    switch (monReturnData->state) {
    case 0:
        if (monReturnData->isSubstitute) {
            MoveAnimation moveAnim;

            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(monReturnData->battleSys, NULL, &moveAnim, 1, 15, monReturnData->battler, monReturnData->battler, NULL);
            #else
            BattleController_SetMoveAnimation(monReturnData->battleSys, NULL, &moveAnim, 1, 15, monReturnData->battler, monReturnData->battler, 0);
            #endif
            BattleDisplay_PlayMoveAnimation(monReturnData->battleSys, monReturnData->battlerData, battleAnimSys, &moveAnim);
            monReturnData->state++;
        } else {
            monReturnData->state = 4;
        }
        break;
    case 2:
        BattlerSpriteContext battlerSpriteCtx;
        MoveAnimation moveAnim;

        BattleDisplay_PopulateBattlerContext(monReturnData->battleSys, &monReturnData->moveAnim, &battlerSpriteCtx, monReturnData->battler);
        ov12_022382BC(&battlerSpriteCtx, HEAP_ID_BATTLE);
        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(monReturnData->battleSys, NULL, &moveAnim, 1, 16, monReturnData->battler, monReturnData->battler, NULL);
        #else
        BattleController_SetMoveAnimation(monReturnData->battleSys, NULL, &moveAnim, 1, 16, monReturnData->battler, monReturnData->battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(monReturnData->battleSys, monReturnData->battlerData, battleAnimSys, &moveAnim);
        monReturnData->battlerData->isAlternateSprite = 0;
        monReturnData->state++;
        break;
    case 1:
    case 3:
        BattleAnimSystem_ExecuteScript(battleAnimSys);

        if (BattleAnimSystem_IsMoveActive(battleAnimSys) == FALSE) {
            BattleAnimSystem_FreeScriptData(battleAnimSys);
            monReturnData->state++;
        }
        break;
    case 4:
        if (monReturnData->battlerType & BATTLER_THEM) {
            BallThrow ballThrow;

            ballThrow.type = sBallThrowTypes[monReturnData->battlerType];
            ballThrow.heapID = HEAP_ID_BATTLE;
            ballThrow.mode = BALL_THROW_MODE_RECALL;
            ballThrow.target = monReturnData->battler;
            ballThrow.ballID = monReturnData->capturedBall;
            ballThrow.cellActorSys = BattleSystem_GetSpriteSystem(monReturnData->battleSys);
            ballThrow.paletteSys = BattleSystem_GetPaletteData(monReturnData->battleSys);
            ballThrow.bgPrio = 1;
            ballThrow.surface = 0;
            monReturnData->ballRotation = ov12_02237728(&ballThrow);
        } else {
            BallThrow ballThrow;
            int ballThrowTypes[] = { 0, 1, 2, 3, 4, 5 };

            ballThrow.type = ballThrowTypes[monReturnData->battlerType];
            ballThrow.heapID = HEAP_ID_BATTLE;
            ballThrow.mode = BALL_THROW_MODE_RECALL;
            ballThrow.target = monReturnData->battler;
            ballThrow.ballID = monReturnData->capturedBall;
            ballThrow.cellActorSys = BattleSystem_GetSpriteSystem(monReturnData->battleSys);
            ballThrow.paletteSys = BattleSystem_GetPaletteData(monReturnData->battleSys);
            ballThrow.bgPrio = 1;
            ballThrow.surface = 0;
            monReturnData->ballRotation = ov12_02237728(&ballThrow);
        }

        monReturnData->state = 5;
        PokemonSprite_StartFade(monReturnData->monSprite, 0, 16, 0, sFadeColors[monReturnData->capturedBall]);

        switch (monReturnData->battlerType) {
        case 0:
        case 2:
        case 4:
            Sound_PlayPannedEffect(SEQ_SE_DP_SLOT01_sseq_1, BATTLE_SOUND_PAN_LEFT);
            break;
        case 1:
        case 3:
        case 5:
            Sound_PlayPannedEffect(SEQ_SE_DP_SLOT01_sseq_1, BATTLE_SOUND_PAN_RIGHT);
            break;
        }
        break;
    case 5:
        if (PokemonSprite_IsFadeActive(monReturnData->monSprite) == FALSE) {
            monReturnData->state++;
        }
        break;
    case 6:
        PokemonSprite_AddAttribute(monReturnData->monSprite, MON_SPRITE_SCALE_X, -0x20);
        PokemonSprite_AddAttribute(monReturnData->monSprite, MON_SPRITE_SCALE_Y, -0x20);
        PokemonSprite_CalcScaledYOffset(monReturnData->monSprite, monReturnData->yOffset);

        if (PokemonSprite_GetAttribute(monReturnData->monSprite, MON_SPRITE_SCALE_X) <= 0) {
            PokemonSprite_Delete(monReturnData->monSprite);

            if (monReturnData->battlerType & BATTLER_THEM) {
                monReturnData->state = 7;
            } else {
                monReturnData->state = 7;
            }
        }

        break;
    case 7:
        if (ov12_022377F8(monReturnData->ballRotation) == 0) {
            ov12_0223783C(monReturnData->ballRotation);
            monReturnData->state = 8;
        }
        break;
    case 8:
        BattleController_EmitClearCommand(monReturnData->battleSys, monReturnData->battler, monReturnData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_OpenCaptureBall(SysTask *task, void *data)
{
    OpenCaptureBallData *captureOpenBallData = data;

    switch (captureOpenBallData->state) {
    case 0:
        PokemonSprite_AddAttribute(captureOpenBallData->monSprite, MON_SPRITE_SCALE_X, -0x20);
        PokemonSprite_AddAttribute(captureOpenBallData->monSprite, MON_SPRITE_SCALE_Y, -0x20);

        if (captureOpenBallData->yOffset) {
            captureOpenBallData->yOffset--;
            PokemonSprite_AddAttribute(captureOpenBallData->monSprite, MON_SPRITE_Y_CENTER, -1);
        }

        if (PokemonSprite_GetAttribute(captureOpenBallData->monSprite, MON_SPRITE_SCALE_X) <= 0) {
            PokemonSprite_Delete(captureOpenBallData->monSprite);
            captureOpenBallData->state++;
        }
        break;
    case 1:
        BattleController_EmitClearCommand(captureOpenBallData->battleSys, captureOpenBallData->battler, captureOpenBallData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_SetTrainerEncounter(SysTask *task, void *data)
{
    TrainerEncounterData *trainerEncounterData = data;
    s16 x1, y1, x2, y2;
    u32 battleType = BattleSystem_GetBattleType(trainerEncounterData->battleSys);

    if (trainerEncounterData->enterFrameCount < 33 && trainerEncounterData->state >= 2
        && (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_PLAYER || trainerEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1)) {
        Bg_SetOffset(BattleSystem_GetBgConfig(trainerEncounterData->battleSys), BG_LAYER_MAIN_3, BG_OFFSET_UPDATE_ADD_X, 4);
        trainerEncounterData->enterFrameCount++;
    }

    switch (trainerEncounterData->state) {
    case 0:
        if (trainerEncounterData->face == FACE_FRONT) {
            BattleGen5Cam_BeginTrainerEncounter();
        }

        if (ManagedSprite_GetNumFrames(trainerEncounterData->managedSprite) > 2) {
            ManagedSprite_SetAnimationFrame(trainerEncounterData->managedSprite, 0);
            ManagedSprite_SetAnim(trainerEncounterData->managedSprite, 2);
        }

        trainerEncounterData->delay = 28;
        trainerEncounterData->state = 1;
    case 1:
        if (--trainerEncounterData->delay) {
            break;
        }

        trainerEncounterData->state = 2;
    case 2:
        ManagedSprite_GetPositionXY(trainerEncounterData->terrain->managedSprite, &x1, &y1);
        ManagedSprite_GetPositionXY(trainerEncounterData->managedSprite, &x2, &y2);

        if (trainerEncounterData->face == FACE_FRONT) {
            if (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_ENEMY || trainerEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
                if (x1 < (24 * 8)) {
                    ManagedSprite_OffsetPositionXY(trainerEncounterData->terrain->managedSprite, 8, 0);
                } else {
                    ManagedSprite_SetPositionXY(trainerEncounterData->terrain->managedSprite, 24 * 8, 8 * 11);
                }
            }

            ManagedSprite_GetPositionXY(trainerEncounterData->terrain->managedSprite, &x1, &y1);

            if (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_ENEMY
                || (trainerEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1 && (battleType == BATTLE_TYPE_TRAINER_DOUBLES || battleType == BATTLE_TYPE_FRONTIER_DOUBLES || battleType == ((BATTLE_TYPE_LINK | BATTLE_TYPE_TRAINER) | BATTLE_TYPE_DOUBLES)))) {
                if (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_ENEMY) {
                    x1 += trainerEncounterData->targetX - gBattlerEncounterX[BATTLER_TYPE_SOLO_ENEMY][0];
                }
                ManagedSprite_SetPositionXY(trainerEncounterData->managedSprite, x1, y2);
            } else if (trainerEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
                x1 = x2 - x1;
                x1 -= 24;

                ManagedSprite_OffsetPositionXY(trainerEncounterData->managedSprite, -x1, 0);
            } else if (trainerEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_2) {
                x1 = x1 - x2;
                x1 -= 16;

                ManagedSprite_OffsetPositionXY(trainerEncounterData->managedSprite, x1, 0);
            }

            ManagedSprite_GetPositionXY(trainerEncounterData->managedSprite, &x2, &y2);

            if (x2 >= trainerEncounterData->targetX) {
                ManagedSprite_SetPositionXY(trainerEncounterData->managedSprite, trainerEncounterData->targetX, y2);

                if (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_ENEMY || trainerEncounterData->battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
                    ManagedSprite_SetPositionXY(trainerEncounterData->terrain->managedSprite, 24 * 8, 8 * 11);
                }

                if (ManagedSprite_GetNumFrames(trainerEncounterData->managedSprite) > 1) {
                    ManagedSprite_SetAnimationFrame(trainerEncounterData->managedSprite, 0);
                    ManagedSprite_SetAnim(trainerEncounterData->managedSprite, 1);
                    trainerEncounterData->ballFlashStarted = 0;
                    trainerEncounterData->state = 3;
                } else {
                    trainerEncounterData->state = 4;
                }
            }
        } else {
            if (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_PLAYER || trainerEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                if (x1 > 64) {
                    ManagedSprite_OffsetPositionXY(trainerEncounterData->terrain->managedSprite, -8, 0);
                } else {
                    ManagedSprite_SetPositionXY(trainerEncounterData->terrain->managedSprite, 64, 128 + 8);
                }
            }

            ManagedSprite_GetPositionXY(trainerEncounterData->terrain->managedSprite, &x1, &y1);

            if (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_PLAYER
                || (trainerEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1
                    && (battleType == BATTLE_TYPE_TRAINER_DOUBLES || battleType == BATTLE_TYPE_FRONTIER_DOUBLES || battleType == BATTLE_TYPE_TAG_DOUBLES || battleType == BATTLE_TYPE_LINK_DOUBLES))) {
                ManagedSprite_SetPositionXY(trainerEncounterData->managedSprite, x1, y2);
            } else if (trainerEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                x1 = x1 - x2;
                x1 -= 24;

                ManagedSprite_OffsetPositionXY(trainerEncounterData->managedSprite, x1, 0);
            } else if (trainerEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_2) {
                x1 = x2 - x1;
                x1 -= 16;

                ManagedSprite_OffsetPositionXY(trainerEncounterData->managedSprite, -x1, 0);
            }

            ManagedSprite_GetPositionXY(trainerEncounterData->managedSprite, &x2, &y2);

            if (x2 <= trainerEncounterData->targetX) {
                ManagedSprite_SetPositionXY(trainerEncounterData->managedSprite, trainerEncounterData->targetX, y2);

                if (trainerEncounterData->battlerType == BATTLER_TYPE_SOLO_PLAYER || trainerEncounterData->battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                    ManagedSprite_SetPositionXY(trainerEncounterData->terrain->managedSprite, 64, 128 + 8);
                }

                trainerEncounterData->state = 4;
            }
        }
        break;
    case 3:
        if (ManagedSprite_IsAnimated(trainerEncounterData->managedSprite) == TRUE) {
            if (BattleDisplay_AdvanceTrainerThrowAnim(trainerEncounterData, trainerEncounterData->managedSprite) == 0) {
                break;
            }
        }

        trainerEncounterData->state = 4;
    case 4:
        BattleController_EmitClearCommand(trainerEncounterData->battleSys, trainerEncounterData->battler, trainerEncounterData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_ThrowTrainerBall(SysTask *task, void *data)
{
    TrainerThrowBallData *trainerThrowBallData = data;
    s16 x, y;
    int animFrame;
    u32 battleType;
    s16 v5[][6][2] = {
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFF5 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x7FFF, 0x7FFF },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFF5 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFF5 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x7FFF, 0x7FFF },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDF, 0xFFFFFFFFFFFFFFFA },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFEE },
            { 0x32, 0xFFFFFFFFFFFFFFDC },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDF, 0xFFFFFFFFFFFFFFFE },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFEE },
            { 0x32, 0xFFFFFFFFFFFFFFE4 },
            { 0x7FFF, 0x7FFF },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFF5 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x7FFF, 0x7FFF },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFF5 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x7FFF, 0x7FFF },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE9, 0xFFFFFFFFFFFFFFFF },
            { 0x32, 0xFFFFFFFFFFFFFFFE },
            { 0x7FFF, 0x7FFF },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFF5 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x7FFF, 0x7FFF },
        },
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFF5 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x7FFF, 0x7FFF },
        },
        // 10: dp_rival (never a battle back pic), padding so 11 lines up
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDE, 0x4 },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFF5 },
            { 0x32, 0xFFFFFFFFFFFFFFF4 },
            { 0x7FFF, 0x7FFF },
            { 0x7FFF, 0x7FFF },
        },
        // 11: Arc 2 Cyrus (arc2_wanderer_back), drawn over Riley's frames: Riley's offsets (4)
        {
            { 0x0, 0x80 },
            { 0xFFFFFFFFFFFFFFDF, 0xFFFFFFFFFFFFFFFE },
            { 0xFFFFFFFFFFFFFFE4, 0xFFFFFFFFFFFFFFEE },
            { 0x32, 0xFFFFFFFFFFFFFFE4 },
            { 0x7FFF, 0x7FFF },
            { 0x7FFF, 0x7FFF },
        },
    };

    battleType = BattleSystem_GetBattleType(trainerThrowBallData->battleSys);

    switch (trainerThrowBallData->state) {
    case 0:
        // The player's trainer is a 2D OBJ: it throws once the stage camera is home
        if (!trainerThrowBallData->gen5 && trainerThrowBallData->face == FACE_BACK && !BattleStage_IsIntroThrowReady(trainerThrowBallData->battler)) {
            break;
        }

        if (trainerThrowBallData->ballTypeIn == 0) {
            trainerThrowBallData->state = 1;
        } else {
            BallThrow ballThrow;

            switch (trainerThrowBallData->ballTypeIn) {
            default:
            case 1:
                ballThrow.type = 15;
                trainerThrowBallData->ballTargetState = 3;
                ballThrow.ballID = 5;
                break;
            case 2:
                ballThrow.type = 12;
                trainerThrowBallData->ballTargetState = 0;
                ballThrow.ballID = (0xFF + 18);
                break;
            case 3:
                ballThrow.type = 13;
                trainerThrowBallData->ballTargetState = 0;
                ballThrow.ballID = (0xFF + 19);
                break;
            case 4:
                ballThrow.type = 15;
                trainerThrowBallData->ballTargetState = 3;
                ballThrow.ballID = (0xFF + 17);
                break;
            }

            ballThrow.heapID = HEAP_ID_BATTLE;
            ballThrow.mode = BALL_THROW_MODE_TRAINER_SEND_OUT;
            ballThrow.target = trainerThrowBallData->battler;
            ballThrow.cellActorSys = BattleSystem_GetSpriteSystem(trainerThrowBallData->battleSys);
            ballThrow.paletteSys = BattleSystem_GetPaletteData(trainerThrowBallData->battleSys);
            ballThrow.surface = 0;
            ballThrow.battleSys = trainerThrowBallData->battleSys;

            trainerThrowBallData->battlerData->ballRotation = ov12_02237728(&ballThrow);

            ov12_02237E34(trainerThrowBallData->battlerData->ballRotation, 100);
            ov12_02237E40(trainerThrowBallData->battlerData->ballRotation, 2);
            ov12_02237E30(trainerThrowBallData->battlerData->ballRotation, 0);

            ManagedSprite_SetAnimationFrame(trainerThrowBallData->battlerData->managedSprite, 0);
            ManagedSprite_SetAnim(trainerThrowBallData->battlerData->managedSprite, 1);
            ManagedSprite_SetAnimateFlag(trainerThrowBallData->battlerData->managedSprite, TRUE);

            trainerThrowBallData->state = 3;
        }
        break;
    case 1:
        if (trainerThrowBallData->face == FACE_FRONT) {
            ManagedSprite_OffsetPositionXY(trainerThrowBallData->battlerData->managedSprite, 5, 0);
            ManagedSprite_GetPositionXY(trainerThrowBallData->battlerData->managedSprite, &x, &y);

            // Gen 5: the hidden 2D trainer still slides off (and is freed), the 2D ball stays put
            if (!trainerThrowBallData->gen5 && x >= (256 - 48) - 48 && ov12_02237890(trainerThrowBallData->battlerData->ballRotation) != 0) {
                ov12_02237E0C(trainerThrowBallData->battlerData->ballRotation, 1);
                ov12_0223786C(trainerThrowBallData->battlerData->ballRotation, 0);

                if (battleType & BATTLE_TYPE_DOUBLES && (battleType & BATTLE_TYPE_2vs2) == 0) {
                    BattlerData *battlerData = BattleSystem_GetBattlerData(trainerThrowBallData->battleSys, BattleSystem_GetPartner(trainerThrowBallData->battleSys, trainerThrowBallData->battler));

                    // An inactive partner (Totem battles: the second player
                    // slot never sends out) has no ball in flight.
                    if (battlerData->ballRotation != NULL) {
                        ov12_02237E0C(battlerData->ballRotation, 1);
                        ov12_0223786C(battlerData->ballRotation, 0);
                        ov12_02237E4C(battlerData->ballRotation, 12);
                    }
                }
            } else if (x >= (256 + 40)) {
                SpriteManager *spriteMan = BattleSystem_GetSpriteManager(trainerThrowBallData->battleSys);
                Sprite_DeleteAndFreeResources(trainerThrowBallData->battlerData->managedSprite);
                trainerThrowBallData->battlerData->managedSprite = NULL;

                SpriteManager_UnloadCharObjById(spriteMan, 20015 + trainerThrowBallData->battlerData->battlerType);
                SpriteManager_UnloadPlttObjById(spriteMan, 20010 + trainerThrowBallData->battlerData->battlerType);
                SpriteManager_UnloadCellObjById(spriteMan, 20007 + trainerThrowBallData->battlerData->battlerType);
                SpriteManager_UnloadAnimObjById(spriteMan, 20007 + trainerThrowBallData->battlerData->battlerType);
                trainerThrowBallData->state = 6;
            }
        } else {
            ManagedSprite_SetAnimationFrame(trainerThrowBallData->battlerData->managedSprite, 0);
            ManagedSprite_SetAnim(trainerThrowBallData->battlerData->managedSprite, 1);
            ManagedSprite_SetAnimateFlag(trainerThrowBallData->battlerData->managedSprite, TRUE);
            trainerThrowBallData->state = 2;
        }
        break;
    case 2: {
        int slide = 5;
#ifdef SDK_PORT
        // Keep the ball hand inside the viewport through the wind-up. The
        // trainer can finish sliding off once the ball is in flight.
        if (!trainerThrowBallData->gen5 && !(battleType & BATTLE_TYPE_DOUBLES) && BattleHud_IsWidePixelMode()) {
            slide = ManagedSprite_GetAnimationFrame(trainerThrowBallData->battlerData->managedSprite) < 3 ? 2 : 8;
        }
#endif
        ManagedSprite_OffsetPositionXY(trainerThrowBallData->battlerData->managedSprite, -slide, 0);
        ManagedSprite_GetPositionXY(trainerThrowBallData->battlerData->managedSprite, &x, &y);

        if (trainerThrowBallData->battlerData->ballRotation && !trainerThrowBallData->gen5) {
            animFrame = ManagedSprite_GetAnimationFrame(trainerThrowBallData->battlerData->managedSprite);

            // animFrame can run past the 6-entry table (the ball animation
            // has more frames than the table); index 6 reads the next row of
            // the table, and past the end of the last row. Treat it as the
            // end-of-table sentinel: no rotation update.
            if (animFrame < 6 && v5[trainerThrowBallData->backSpriteIdx][animFrame][0] != 0x7FFF) {
                ov12_02237E0C(trainerThrowBallData->battlerData->ballRotation, 1);
                ov12_02237E18(trainerThrowBallData->battlerData->ballRotation, x + v5[trainerThrowBallData->backSpriteIdx][animFrame][0], y + v5[trainerThrowBallData->backSpriteIdx][animFrame][1]);

                if (animFrame == 3 && ov12_02237890(trainerThrowBallData->battlerData->ballRotation) != 0) {
                    ov12_0223786C(trainerThrowBallData->battlerData->ballRotation, 0);
                    ov12_02237E30(trainerThrowBallData->battlerData->ballRotation, 1);

                    if (battleType & BATTLE_TYPE_DOUBLES && (battleType & BATTLE_TYPE_2vs2) == 0) {
                        BattlerData *battlerData = BattleSystem_GetBattlerData(trainerThrowBallData->battleSys, BattleSystem_GetPartner(trainerThrowBallData->battleSys, trainerThrowBallData->battler));

                        if (battlerData->ballRotation != NULL) {
                            ov12_02237E18(battlerData->ballRotation, x + v5[trainerThrowBallData->backSpriteIdx][animFrame][0], y + v5[trainerThrowBallData->backSpriteIdx][animFrame][1]);
                            ov12_02237E0C(battlerData->ballRotation, 1);
                            ov12_0223786C(battlerData->ballRotation, 0);
                            ov12_02237E30(battlerData->ballRotation, 1);
                        }
                    }
                }
            }
        }

        if (x <= -40) {
            SpriteManager *spriteMan = BattleSystem_GetSpriteManager(trainerThrowBallData->battleSys);

            Sprite_DeleteAndFreeResources(trainerThrowBallData->battlerData->managedSprite);
            trainerThrowBallData->battlerData->managedSprite = NULL;

            SpriteManager_UnloadCharObjById(spriteMan, 20015 + trainerThrowBallData->battlerData->battlerType);
            SpriteManager_UnloadPlttObjById(spriteMan, 20010 + trainerThrowBallData->battlerData->battlerType);
            SpriteManager_UnloadCellObjById(spriteMan, 20007 + trainerThrowBallData->battlerData->battlerType);
            SpriteManager_UnloadAnimObjById(spriteMan, 20007 + trainerThrowBallData->battlerData->battlerType);
            trainerThrowBallData->state = 6;
        }
        break;
    }
    case 3:
        ManagedSprite_GetPositionXY(trainerThrowBallData->battlerData->managedSprite, &x, &y);
        animFrame = ManagedSprite_GetAnimationFrame(trainerThrowBallData->battlerData->managedSprite);

        if (animFrame == 4) {
            trainerThrowBallData->delay = 8;
            trainerThrowBallData->state = 4;
        } else if (trainerThrowBallData->battlerData->ballRotation != NULL) {
            if (animFrame < 6 && v5[trainerThrowBallData->backSpriteIdx][animFrame][0] != 0x7FFF) {
                ov12_02237E18(trainerThrowBallData->battlerData->ballRotation, x + v5[trainerThrowBallData->backSpriteIdx][animFrame][0], y + v5[trainerThrowBallData->backSpriteIdx][animFrame][1]);

                if (animFrame == 3 && ov12_02237890(trainerThrowBallData->battlerData->ballRotation) != trainerThrowBallData->ballTargetState) {
                    ov12_0223786C(trainerThrowBallData->battlerData->ballRotation, trainerThrowBallData->ballTargetState);
                    ov12_02237E40(trainerThrowBallData->battlerData->ballRotation, 1);
                    ov12_02237E30(trainerThrowBallData->battlerData->ballRotation, 1);

                    if (trainerThrowBallData->ballTargetState != 3) {
                        Sound_PlayEffect(SEQ_SE_DP_NAGERU_sseq);
                    }
                }
            }
        }
        break;
    case 4:
        if (--trainerThrowBallData->delay == 0) {
            if (trainerThrowBallData->ballTargetState == 3) {
                trainerThrowBallData->state = 6;
            } else {
                trainerThrowBallData->state = 5;
            }
        }
        break;
    case 5:
        if (ov12_022377F8(trainerThrowBallData->battlerData->ballRotation) == 1) {
            break;
        }

        ov12_0223783C(trainerThrowBallData->battlerData->ballRotation);

        trainerThrowBallData->battlerData->ballRotation = NULL;
        trainerThrowBallData->state = 6;
        break;
    case 6:
        BattleController_EmitClearCommand(trainerThrowBallData->battleSys, trainerThrowBallData->battler, trainerThrowBallData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_SlideTrainerOut(SysTask *task, void *data)
{
    SlideTrainerOutData *slideTrainerOutData = data;
    s16 x;
    s16 y;

    switch (slideTrainerOutData->state) {
    case 0:
        if (slideTrainerOutData->vertical) {
            ManagedSprite_OffsetPositionXY(slideTrainerOutData->battlerData->managedSprite, 0, -5);
            ManagedSprite_GetPositionXY(slideTrainerOutData->battlerData->managedSprite, &x, &y);

            if (y <= -40) {
                slideTrainerOutData->state++;
            }
        } else if (slideTrainerOutData->face == FACE_FRONT) {
            ManagedSprite_OffsetPositionXY(slideTrainerOutData->battlerData->managedSprite, 5, 0);
            ManagedSprite_GetPositionXY(slideTrainerOutData->battlerData->managedSprite, &x, &y);

            if (x >= (256 + 40)) {
                slideTrainerOutData->state++;
            }
        } else {
            ManagedSprite_OffsetPositionXY(slideTrainerOutData->battlerData->managedSprite, -5, 0);
            ManagedSprite_GetPositionXY(slideTrainerOutData->battlerData->managedSprite, &x, &y);

            if (x <= -40) {
                slideTrainerOutData->state++;
            }
        }
        break;
    case 1:
        SpriteManager *spriteMan = BattleSystem_GetSpriteManager(slideTrainerOutData->battleSys);
        Sprite_DeleteAndFreeResources(slideTrainerOutData->battlerData->managedSprite);
        slideTrainerOutData->battlerData->managedSprite = NULL;

        SpriteManager_UnloadCharObjById(spriteMan, 20015 + slideTrainerOutData->battlerData->battlerType);
        SpriteManager_UnloadPlttObjById(spriteMan, 20010 + slideTrainerOutData->battlerData->battlerType);
        SpriteManager_UnloadCellObjById(spriteMan, 20007 + slideTrainerOutData->battlerData->battlerType);
        SpriteManager_UnloadAnimObjById(spriteMan, 20007 + slideTrainerOutData->battlerData->battlerType);
        BattleController_EmitClearCommand(slideTrainerOutData->battleSys, slideTrainerOutData->battler, slideTrainerOutData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_SlideTrainerIn(SysTask *task, void *data)
{
    SlideTrainerInData *slideTrainerInData = data;
    s16 x, y;

    switch (slideTrainerInData->state) {
    case 0:
        ManagedSprite_GetPositionXY(slideTrainerInData->managedSprite, &x, &y);

        if (y < slideTrainerInData->y) {
            y += 5;

            if (y >= slideTrainerInData->y) {
                y = slideTrainerInData->y;
                slideTrainerInData->state++;
            }
        } else if (slideTrainerInData->face == FACE_BACK) {
            x += 5;

            if (x >= slideTrainerInData->x) {
                x = slideTrainerInData->x;
                slideTrainerInData->state++;
            }
        } else {
            x -= 5;

            if (x <= slideTrainerInData->x) {
                x = slideTrainerInData->x;
                slideTrainerInData->state++;
            }
        }

        ManagedSprite_SetPositionXY(slideTrainerInData->managedSprite, x, y);
        break;
    case 1:
        BattleController_EmitClearCommand(slideTrainerInData->battleSys, slideTrainerInData->battler, slideTrainerInData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}


enum SlideHealthBoxInState {
    SLIDE_HEALTHBOX_IN_STATE_ENABLE = 0,
    SLIDE_HEALTHBOX_IN_STATE_WAIT,
    SLIDE_HEALTHBOX_IN_STATE_DONE,
};

/**
 * @brief Slide the healthbox in, then wait until it is done.
 *
 * @param task
 * @param data
 */
static void Task_SlideHealthBoxIn(SysTask *task, void *data)
{
    HealthBox *healthbox = data;

    switch (healthbox->state) {
    case SLIDE_HEALTHBOX_IN_STATE_ENABLE:
        if (healthbox->delay > 0) {
            healthbox->delay--;
            break;
        }

        // The player's throw waited for the stage camera: the bar still comes in after the mon
        if (BattleStage_HoldSendOutHealthbar(healthbox->battler)) {
            break;
        }

        // Gen 5: the bar comes in after the mon has landed (G12), the player's after the settle swoop
        if (sGen5HudGate[healthbox->battler] && !BattleGen5Cam_IsHealthBoxReady(healthbox->battler)) {
            break;
        }

        // The scroll still runs while the battle-start focus holds the bar hidden: the battle
        // waits on it, and the player's send-out is what ends the focus
        HealthBox_Scroll(healthbox, HEALTHBOX_SCROLL_IN);
        HealthBox_Enable(healthbox, !BattleStage_HoldIntroHealthbar(healthbox->battler));
        healthbox->state++;
        break;

    case SLIDE_HEALTHBOX_IN_STATE_WAIT:
        if (healthbox->doneScrolling == TRUE) {
            healthbox->state++;
        }
        break;

    default:
        // Gen 5: the next script command (the player's "Go!", the command menu) waits for
        // the camera (PLAYER_APPROACH after the opponent, the settle swoop after the player)
        if (sGen5HudGate[healthbox->battler]) {
            if (!BattleGen5Cam_IsSendOutDone(healthbox->battler)) {
                break;
            }
            sGen5HudGate[healthbox->battler] = FALSE;
        }

        BattleController_EmitClearCommand(healthbox->battleSys, healthbox->battler, healthbox->command);
        healthbox->task_10 = NULL;
        SysTask_Done(task);
        break;
    }
}

enum SlideHealthBoxOutState {
    SLIDE_HEALTHBOX_OUT_STATE_WAIT = 0,
    SLIDE_HEALTHBOX_OUT_STATE_DONE,
};

/**
 * @brief Wait until the healthbox has slid out.
 *
 * @param task
 * @param data
 */
static void Task_SlideHealthBoxOut(SysTask *task, void *data)
{
    HealthBox *healthbox = data;

    switch (healthbox->state) {
    case SLIDE_HEALTHBOX_OUT_STATE_WAIT:
        if (healthbox->doneScrolling == TRUE) {
            healthbox->state++;
        }
        break;

    default:
        BattleController_EmitClearCommand(healthbox->battleSys, healthbox->battler, healthbox->command);
        BattleStage_StartIdleCamera();
        healthbox->task_10 = NULL;
        SysTask_Done(task);
        HealthBox_Enable(healthbox, FALSE);
        break;
    }
}

static void Task_PlayerSetCommandSelection(SysTask *task, void *data)
{
    CommandSetData *commandSetData = data;
    BgConfig *bgConfig = BattleSystem_GetBgConfig(commandSetData->battleSys);
    BattleSubscreen *btlSubscreen = BattleSystem_GetBattleSubscreen(commandSetData->battleSys);
    BattlerData *battlerData = BattleSystem_GetBattlerData(commandSetData->battleSys, commandSetData->battler);
    u32 battleType = BattleSystem_GetBattleType(commandSetData->battleSys);
    int partner = BattleSystem_GetPartner(commandSetData->battleSys, commandSetData->battler);
    HealthBox *healthbox;

    if (partner != commandSetData->battler) {
        healthbox = BattleSystem_GetHealthBox(commandSetData->battleSys, partner);
    } else {
        healthbox = NULL;
    }

    // The menu waits for the stage camera to get home
    if (commandSetData->state == 0 && BattleStage_IsCameraReadyForMenu() == FALSE) {
        return;
    }

    if (commandSetData->state == 0) {
        BattleGen5Cam_SetMenuBattler(commandSetData->battler);
        BattleGen5Cam_NotifyMenu(TRUE);
    }

    switch (commandSetData->state) {
    case 0:
        MoveDisplayInfo moveDisplayInfo;
        int i;

        for (i = 0; i < LEARNED_MOVES_MAX; i++) {
            moveDisplayInfo.move[i] = commandSetData->moves[i];
            moveDisplayInfo.curPP[i] = commandSetData->curPP[i];
            moveDisplayInfo.maxPP[i] = commandSetData->maxPP[i];
        }

        BattleSubscreen_UpdateMoveDisplay(BattleSystem_GetBattleSubscreen(commandSetData->battleSys), commandSetData->battlerType, &moveDisplayInfo);
        commandSetData->state++;

    case 1: {
        MessageLoader *msgLoader = BattleSystem_GetMessageLoader(commandSetData->battleSys);
        BattleMessage battleMsg;

        if (battleType & BATTLE_TYPE_CATCH_TUTORIAL) {
            switch (BattleSystem_GetCatchingTutorialLowHP(commandSetData->battleSys)) {
            case FALSE:
                battleMsg.tags = TAG_NICKNAME;
                battleMsg.params[0] = commandSetData->battler | (commandSetData->partySlot << 8);
                battleMsg.id = BattleStrings_Text_WhatWillPokemonDo;
                BattleMessage_Print(commandSetData->battleSys, msgLoader, &battleMsg, 0);
                commandSetData->state = 3;
                break;
            case TRUE:
                battleMsg.tags = TAG_NONE;
                battleMsg.id = BattleStrings_Text_AllRightIGotItsHPDownTimeToThrowAPokeBall + BattleSystem_GetTrainerGender(commandSetData->battleSys, 0);
                commandSetData->msgIdx = BattleMessage_Print(commandSetData->battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(commandSetData->battleSys));
                commandSetData->state = 2;
                break;
            }
        } else {
            if (battleType & BATTLE_TYPE_SAFARI) {
                battleMsg.tags = TAG_TRNAME;
                battleMsg.params[0] = Battler_GetTrainerID(commandSetData->battleSys, commandSetData->battler);
                battleMsg.id = BattleStrings_Text_WhatWillPlayerThrow;
            } else if (battleType & BATTLE_TYPE_PAL_PARK) {
                battleMsg.tags = TAG_TRNAME;
                battleMsg.params[0] = Battler_GetTrainerID(commandSetData->battleSys, commandSetData->battler);
                battleMsg.id = BattleStrings_Text_WhatWillPlayerDo;
            } else {
                battleMsg.tags = TAG_NICKNAME;
                battleMsg.params[0] = commandSetData->battler | (commandSetData->partySlot << 8);
                battleMsg.id = BattleStrings_Text_WhatWillPokemonDo;
            }

            BattleMessage_Print(commandSetData->battleSys, msgLoader, &battleMsg, 0);
            commandSetData->state = 3;
        }
    } break;
    case 2:
        if (Text_IsPrinterActive(commandSetData->msgIdx) == FALSE) {
            commandSetData->state = 3;
        }
        break;
    case 3:
        Healthbox_Activate(commandSetData->healthbox);
        BattlerData_StartIdleBounceAnim(battlerData, commandSetData->battleSys);
        commandSetData->state = 4;
    case 4:
        if (BattleSubscreen_IsReady(btlSubscreen) == 0) {
            break;
        }

        // Full union, zero-initialised: BattleSubscreen_SetupBackground
        // copies sizeof(ActiveMenuData) from this, so a bare
        // ActionSelectData (10 bytes) would over-read the stack.
        ActiveMenuData actionData = { 0 };

        NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
        NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);

        actionData.actionData.battler = commandSetData->battler;
        actionData.actionData.battlerType = commandSetData->battlerType;
        actionData.actionData.partySlot = commandSetData->partySlot;
        actionData.actionData.curHp = commandSetData->curHP;
        actionData.actionData.maxHp = commandSetData->maxHP;
        actionData.actionData.ballStatusBattler = commandSetData->ballStatusBattler;
        actionData.actionData.isWaitingForPartner = BattleSystem_IsSlot2WaitingForPartner(commandSetData->battleSys, commandSetData->battler, commandSetData->switchingOrCanPickCommandMask);

        if (battlerData->commandUIReady) {
            ov16_Dummy3(btlSubscreen, 1);

            if ((BattleSystem_GetBattleStatusMask(commandSetData->battleSys) & BATTLE_STATUS_FIRST_BATTLE)
                && (BattleSystem_GetBattleType(commandSetData->battleSys) & BATTLE_TYPE_TRAINER)) { // Arc 1 Mawile: a wild first battle gets the normal menu, so the player can run
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 6, 0, &actionData);
            } else if (BattleSystem_GetBattleType(commandSetData->battleSys) & BATTLE_TYPE_PAL_PARK) {
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 10, 0, &actionData);
            } else if (BattleSystem_GetBattleType(commandSetData->battleSys) & BATTLE_TYPE_SAFARI) {
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 8, 0, &actionData);
            } else if (actionData.actionData.battlerType == 4 && (BattleSystem_GetBattleType(commandSetData->battleSys) & BATTLE_TYPE_2vs2) == FALSE) {
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 4, 0, &actionData);
            } else {
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 3, 0, &actionData);
            }

            BattleSystem_SetCommandSelectionFlags(commandSetData->battleSys, 1);
        } else {
            if ((BattleSystem_GetBattleStatusMask(commandSetData->battleSys) & BATTLE_STATUS_FIRST_BATTLE)
                && (BattleSystem_GetBattleType(commandSetData->battleSys) & BATTLE_TYPE_TRAINER)) { // Arc 1 Mawile: a wild first battle gets the normal menu, so the player can run
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 5, 0, &actionData);
            } else if (BattleSystem_GetBattleType(commandSetData->battleSys) & BATTLE_TYPE_PAL_PARK) {
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 9, 0, &actionData);
            } else if (BattleSystem_GetBattleType(commandSetData->battleSys) & BATTLE_TYPE_SAFARI) {
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 7, 0, &actionData);
            } else if (actionData.actionData.battlerType != 4) {
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 1, 0, &actionData);
            } else {
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 2, 0, &actionData);
            }

            battlerData->commandUIReady = 1;
        }

        BattleSubscreen_SetExpPercents(btlSubscreen, commandSetData->expPercents);
        BattleSubscreen_SetBallStatus(btlSubscreen, commandSetData->ballStatus[0], commandSetData->ballStatus[1]);
        BattleSubscreen_ShowBallSprites(btlSubscreen);
        NARC_dtor(bgNarc);
        NARC_dtor(objNarc);

        if (healthbox != NULL) {
            dummy_02268468(healthbox);
        }

        commandSetData->state = 5;
        break;
    case 5:
#if DEBUG_BATTLE_TOOLS
        // While L+R is held (or a test animation plays) the move tester owns the keys
        if (BattleDebug_UpdateCommandMenu(commandSetData->battleSys, battlerData)) {
            break;
        }
#endif

        if (gSystem.pressedKeys & PAD_BUTTON_START) {
            BattlerData *battlerData;

            for (int i = 0; i < BattleSystem_GetMaxBattlers(commandSetData->battleSys); i++) {
                battlerData = BattleSystem_GetBattlerData(commandSetData->battleSys, i);
                Healthbox_ToggleHPDisplayMode(&battlerData->healthbox);
            }
        }

        commandSetData->input = BattleSystem_MenuInput(btlSubscreen);
        // A queued admin win closes this menu as Run, which is the choice
        // that needs no target, item or party pick after it. The server
        // skips the escape checks and wins at the turn-order boundary, so
        // nobody actually flees. In doubles this battler's Run reads as
        // Back when the partner is waiting, which reopens the partner's
        // menu and closes that one the same way.
        if (BattleAdminWin_IsPending(commandSetData->battleSys)) {
            commandSetData->input = 4;
        }
        { BattleDecision dec; if (commandSetData->input == 0xFFFFFFFF && BattleDecisions_Peek(commandSetData->battler, &dec)) commandSetData->input = dec.action == BATTLE_DECISION_MOVE ? 1 : dec.action == BATTLE_DECISION_ITEM ? 2 : dec.action == BATTLE_DECISION_SWITCH ? 3 : 4; }

        if (commandSetData->input != 0xFFFFFFFF) {
            commandSetData->unused_0B = 10; // set but never used
            Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
            commandSetData->state = 6;
        }
        break;
    case 6:
        if (BattleSubscreen_IsReady(btlSubscreen) == 1 || commandSetData->input == 1) {
            switch (commandSetData->input) {
            case 1: // Fight
                if (BattleSystem_GetBattleType(commandSetData->battleSys) & (BATTLE_TYPE_SAFARI | BATTLE_TYPE_PAL_PARK)) {
                    commandSetData->state = 7;
                }
                break;
            case 2: { // Bag
                NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
                NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);

                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 0, 0, NULL);
                ov16_Dummy3(btlSubscreen, 0);
                dummy_0226846C(healthbox);
                Healthbox_Deactivate(commandSetData->healthbox);
                BattlerData_StopIdleBounceAnim(battlerData);
                NARC_dtor(bgNarc);
                NARC_dtor(objNarc);
            } break;
            case 3: { // Pokemon
                NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
                NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);

                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 0, 0, NULL);
                ov16_Dummy3(btlSubscreen, 0);
                dummy_0226846C(healthbox);
                Healthbox_Deactivate(commandSetData->healthbox);
                BattlerData_StopIdleBounceAnim(battlerData);
                NARC_dtor(bgNarc);
                NARC_dtor(objNarc);
            } break;
            case 4: { // Run
                NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
                NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);

                if (BattleSubscreen_IsWaitingForPartner(btlSubscreen) == 1) {
                    dummy_0226846C(healthbox);
                    commandSetData->input = 0xFF;
                }

                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 0, 0, NULL);
                NARC_dtor(bgNarc);
                NARC_dtor(objNarc);
            } break;
            default:
                GF_ASSERT(FALSE);
                break;
            }

            BattleSubscreen_HideBallSprites(btlSubscreen);
            commandSetData->state = 8;
        }
        break;
    case 7:
        if (BattleSubscreen_IsReady(btlSubscreen) == 1) {
            NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
            NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);

            BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 0, 0, NULL);
            ov16_Dummy3(btlSubscreen, 0);
            dummy_0226846C(healthbox);
            Healthbox_Deactivate(commandSetData->healthbox);
            BattlerData_StopIdleBounceAnim(battlerData);
            BattleSubscreen_HideBallSprites(btlSubscreen);

            commandSetData->state = 8;

            NARC_dtor(bgNarc);
            NARC_dtor(objNarc);
        }
        break;
    case 8:
        if (useless_0226BCD0(btlSubscreen) == 1) {
            BattleGen5Cam_NotifyMenu(FALSE);
            BattleController_EmitSelectedCommand(commandSetData->battleSys, commandSetData->battler, commandSetData->input);
            BattleController_EmitClearCommand(commandSetData->battleSys, commandSetData->battler, commandSetData->command);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static void Task_TrainerSetCommandSelection(SysTask *task, void *data)
{
    CommandSetData *commandSetData = data;
    int command = TrainerAI_PickCommand(commandSetData->battleSys, commandSetData->battler);

    BattleController_EmitSelectedCommand(commandSetData->battleSys, commandSetData->battler, command);
    BattleController_EmitClearCommand(commandSetData->battleSys, commandSetData->battler, commandSetData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_LinkSetCommandSelection(SysTask *task, void *data)
{
    CommandSetData *commandSetData = data;

    BattleController_EmitClearCommand(commandSetData->battleSys, commandSetData->battler, commandSetData->command);
    Heap_Free(data);
    SysTask_Done(task);
}

static const Fraction sFleeRateMultipliers[] = {
    { 10, 40 },
    { 10, 35 },
    { 10, 30 },
    { 10, 25 },
    { 10, 20 },
    { 10, 15 },
    { 10, 10 },
    { 15, 10 },
    { 20, 10 },
    { 25, 10 },
    { 30, 10 },
    { 35, 10 },
    { 40, 10 },
};

static void Task_SafariPokemonSetCommandSelection(SysTask *task, void *data)
{
    CommandSetData *commandSetData = data;
    u8 escapeCount = BattleSystem_GetSafariEscapeCount(commandSetData->battleSys);
    u16 species = BattleMon_Get(BattleSystem_GetBattleContext(commandSetData->battleSys), commandSetData->battler, BATTLEMON_SPECIES, NULL);
    int fleeRate = SpeciesData_GetSpeciesValue(species, SPECIES_DATA_SAFARI_FLEE_RATE);
    fleeRate = fleeRate * sFleeRateMultipliers[escapeCount].numerator / sFleeRateMultipliers[escapeCount].denominator;

    if (BattleSystem_RandNext(commandSetData->battleSys) % 255 <= fleeRate) {
        BattleController_EmitSelectedCommand(commandSetData->battleSys, commandSetData->battler, 4);
    } else {
        BattleController_EmitSelectedCommand(commandSetData->battleSys, commandSetData->battler, 5);
    }

    BattleController_EmitClearCommand(commandSetData->battleSys, commandSetData->battler, commandSetData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_PalParkPokemonSetCommandSelection(SysTask *task, void *data)
{
    CommandSetData *commandSetData = data;

    BattleController_EmitSelectedCommand(commandSetData->battleSys, commandSetData->battler, 4);
    BattleController_EmitClearCommand(commandSetData->battleSys, commandSetData->battler, commandSetData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_RecordingSetCommandSelection(SysTask *task, void *data)
{
    CommandSetData *commandSetData = data;
    u8 v1;

    if (BattleSystem_ReadNextRecordedInput(commandSetData->battleSys, commandSetData->battler, &v1) == 1) {
        BattleDisplay_StopPlaybackAlt(commandSetData->battleSys);
    }

    if (!v1 || v1 > 4 || v1 == 2) {
        BattleDisplay_StopPlayback(commandSetData->battleSys);
    }

    BattleController_EmitSelectedCommand(commandSetData->battleSys, commandSetData->battler, v1);
    BattleController_EmitClearCommand(commandSetData->battleSys, commandSetData->battler, commandSetData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_PlayerShowMoveSelectMenu(SysTask *task, void *data)
{
    MoveSelectMenuData *moveSelectMenuData = data;
    BgConfig *bgConfig = BattleSystem_GetBgConfig(moveSelectMenuData->battleSys);
    HealthBox *healthbox;

    BattleSubscreen *btlSubscreen = BattleSystem_GetBattleSubscreen(moveSelectMenuData->battleSys);
    BattlerData *battlerData = BattleSystem_GetBattlerData(moveSelectMenuData->battleSys, moveSelectMenuData->battler);
    int partner = BattleSystem_GetPartner(moveSelectMenuData->battleSys, moveSelectMenuData->battler);

    if (partner != moveSelectMenuData->battler) {
        healthbox = BattleSystem_GetHealthBox(moveSelectMenuData->battleSys, partner);
    } else {
        healthbox = NULL;
    }

    switch (moveSelectMenuData->state) {
    case 0:
        if (BattleSubscreen_IsReady(btlSubscreen) == 0) {
            break;
        }

        BattleGen5Cam_NotifyMenu(TRUE);

        MessageLoader *msgLoader = BattleSystem_GetMessageLoader(moveSelectMenuData->battleSys);
        BattleMessage battleMsg;

        battleMsg.tags = TAG_NICKNAME;
        battleMsg.params[0] = moveSelectMenuData->battler | (moveSelectMenuData->partySlot << 8);
        battleMsg.id = BattleStrings_Text_WhatWillPokemonDo;

        BattleMessage_Print(moveSelectMenuData->battleSys, msgLoader, &battleMsg, 0);

        BattleSubscreen_HideBallSprites(btlSubscreen);

        // Full union, zero-initialised (see actionData above).
        ActiveMenuData moveSelectData = { 0 };
        NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
        NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);

        for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
            moveSelectData.moveData.moveIDs[i] = moveSelectMenuData->moves[i];
            moveSelectData.moveData.currPP[i] = moveSelectMenuData->ppCur[i];
            moveSelectData.moveData.maxPP[i] = moveSelectMenuData->ppMax[i];
        }

        moveSelectData.moveData.battlerType = moveSelectMenuData->battlerType;
        moveSelectData.moveData.megaEvolutionAvailable = Battler_CanMegaEvolve(moveSelectMenuData->battleSys, BattleSystem_GetBattleContext(moveSelectMenuData->battleSys), moveSelectMenuData->battler);

        BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 11, 0, &moveSelectData);
        NARC_dtor(bgNarc);
        NARC_dtor(objNarc);
        moveSelectMenuData->state++;
        break;
    case 1:
        moveSelectMenuData->input = BattleSystem_MenuInput(btlSubscreen);
        if (BattleAdminWin_IsPending(moveSelectMenuData->battleSys)) {
            moveSelectMenuData->input = 0xFF; // admin win: back out to the command menu
        }
        { BattleDecision dec; if (moveSelectMenuData->input == 0xFFFFFFFF && BattleDecisions_Peek(moveSelectMenuData->battler, &dec) && dec.action == BATTLE_DECISION_MOVE) {
            int slot = dec.moveSlot;
            if (slot < 0 && dec.moveId > 0) { slot = -1; for (int s2 = 0; s2 < LEARNED_MOVES_MAX; s2++) if (moveSelectMenuData->moves[s2] == dec.moveId) slot = s2; }
            if (slot >= 0) { moveSelectMenuData->input = slot + 1; if (dec.mega) BattleSystem_GetBattleContext(moveSelectMenuData->battleSys)->megaEvolutionTriggered[moveSelectMenuData->battler] = TRUE; }
        } }

        if (moveSelectMenuData->input != 0xFFFFFFFF) {
            Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
            moveSelectMenuData->state++;
        }
        break;
    case 2:
        if (moveSelectMenuData->input != 0xFF) {
            if ((BattleSystem_GetBattleType(moveSelectMenuData->battleSys) & BATTLE_TYPE_DOUBLES) == FALSE) {
                ov16_Dummy3(btlSubscreen, 0);
                dummy_0226846C(healthbox);
                Healthbox_Deactivate(moveSelectMenuData->healthbox);
                BattlerData_StopIdleBounceAnim(battlerData);
            }
        }

        BattleController_EmitSelectedMove(moveSelectMenuData->battleSys, moveSelectMenuData->battler, moveSelectMenuData->input);
        BattleGen5Cam_NotifyMenu(FALSE);
        moveSelectMenuData->state++;
        break;
    case 3:
        moveSelectMenuData->state++;
    default:
        if (useless_0226BCD0(btlSubscreen) == 1) {
            BattleSystem_SetCatchingTutorialLowHP(moveSelectMenuData->battleSys, TRUE);
            BattleController_EmitClearCommand(moveSelectMenuData->battleSys, moveSelectMenuData->battler, moveSelectMenuData->command);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static void Task_TrainerShowMoveSelectMenu(SysTask *task, void *data)
{
    MoveSelectMenuData *moveSelectMenuData = data;
    int action;
    u32 battleType = BattleSystem_GetBattleType(moveSelectMenuData->battleSys);
    BattleContext *battleCtx = BattleSystem_GetBattleContext(moveSelectMenuData->battleSys);

    if ((battleType & (BATTLE_TYPE_TRAINER | BATTLE_TYPE_ROAMER))
        || (BattleSystem_GetBattleStatusMask(moveSelectMenuData->battleSys) & (BATTLE_STATUS_FIRST_BATTLE | BATTLE_STATUS_TOTEM | BATTLE_STATUS_ALPHA))
        || BattleSystem_GetBattlerSide(moveSelectMenuData->battleSys, moveSelectMenuData->battler) == BATTLER_US) {
        action = TrainerAI_Main(moveSelectMenuData->battleSys, moveSelectMenuData->battler);

        switch (action) {
        case 0xFF:
            return;
            break;
        default:
            action++;
            break;
        }
    } else {
        int validMoves[LEARNED_MOVES_MAX];
        int validMovesCount = 0;

        for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
            if ((moveSelectMenuData->invalidMoves & FlagIndex(i)) == FALSE) {
                validMoves[validMovesCount] = i + 1;
                validMovesCount++;
            }
        }

        action = validMoves[BattleSystem_RandNext(moveSelectMenuData->battleSys) % validMovesCount];

        BattleContext_Set(moveSelectMenuData->battleSys, battleCtx, 11, moveSelectMenuData->battler, BattleSystem_Defender(moveSelectMenuData->battleSys, battleCtx, moveSelectMenuData->battler, moveSelectMenuData->moves[action - 1], 1, 0));
    }

    BattleController_EmitSelectedMove(moveSelectMenuData->battleSys, moveSelectMenuData->battler, action);
    BattleController_EmitClearCommand(moveSelectMenuData->battleSys, moveSelectMenuData->battler, moveSelectMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_LinkShowMoveSelectMenu(SysTask *task, void *data)
{
    MoveSelectMenuData *moveSelectMenuData = data;

    BattleController_EmitClearCommand(moveSelectMenuData->battleSys, moveSelectMenuData->battler, moveSelectMenuData->command);
    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_RecordingShowMoveSelectMenu(SysTask *task, void *data)
{
    MoveSelectMenuData *moveSelectMenuData = data;
    u8 moveSlot;

    if (BattleSystem_ReadNextRecordedInput(moveSelectMenuData->battleSys, moveSelectMenuData->battler, &moveSlot) == 1) {
        BattleDisplay_StopPlaybackAlt(moveSelectMenuData->battleSys);
    }

    if (!moveSlot || moveSlot > LEARNED_MOVES_MAX) {
        BattleDisplay_StopPlayback(moveSelectMenuData->battleSys);
    } else {
        u16 move = BattleMon_Get(BattleSystem_GetBattleContext(moveSelectMenuData->battleSys), moveSelectMenuData->battler, BATTLEMON_MOVE_1 + (moveSlot - 1), NULL);

        if (!move || move > MAX_MOVES - 1) {
            BattleDisplay_StopPlayback(moveSelectMenuData->battleSys);
        }
    }

    BattleController_EmitSelectedMove(moveSelectMenuData->battleSys, moveSelectMenuData->battler, moveSlot);
    BattleController_EmitClearCommand(moveSelectMenuData->battleSys, moveSelectMenuData->battler, moveSelectMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_PlayerShowTargetSelectMenu(SysTask *task, void *data)
{
    TargetSelectMenuData *targetSelectMenuData = data;
    BgConfig *bgConfig = BattleSystem_GetBgConfig(targetSelectMenuData->battleSys);
    HealthBox *healthbox;
    BattlerData *battlerData = BattleSystem_GetBattlerData(targetSelectMenuData->battleSys, targetSelectMenuData->battler);
    BattleSubscreen *btlSubscreen = BattleSystem_GetBattleSubscreen(targetSelectMenuData->battleSys);
    int partner = BattleSystem_GetPartner(targetSelectMenuData->battleSys, targetSelectMenuData->battler);

    if (partner != targetSelectMenuData->battler) {
        healthbox = BattleSystem_GetHealthBox(targetSelectMenuData->battleSys, partner);
    } else {
        healthbox = NULL;
    }

    switch (targetSelectMenuData->state) {
    case 0:
        if (BattleSubscreen_IsReady(btlSubscreen) == 0) {
            break;
        }

        // Full union, zero-initialised (see actionData above).
        ActiveMenuData targetSelectData = { 0 };
        NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
        NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);

        for (int i = 0; i < 4; i++) {
            targetSelectData.targetSelectData.targetMonData[i] = targetSelectMenuData->targetMon[i];
        }

        targetSelectData.targetSelectData.battlerType = targetSelectMenuData->battlerType;
        targetSelectData.targetSelectData.targetingLayout = GetTargetSelectLayout(targetSelectMenuData->range, targetSelectMenuData->battlerType);

        BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 12, 0, &targetSelectData);
        NARC_dtor(bgNarc);
        NARC_dtor(objNarc);

        targetSelectMenuData->state++;
        break;
    case 1:
        targetSelectMenuData->input = BattleSystem_MenuInput(btlSubscreen);
        if (BattleAdminWin_IsPending(targetSelectMenuData->battleSys)) {
            targetSelectMenuData->input = 0xFF; // admin win: back out to the move menu
        }
        { BattleDecision dec; if (targetSelectMenuData->input == 0xFFFFFFFF && BattleDecisions_Peek(targetSelectMenuData->battler, &dec) && dec.target >= 0) targetSelectMenuData->input = dec.target + 1; }

        if (targetSelectMenuData->input != 0xFFFFFFFF) {
            Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
            targetSelectMenuData->state++;
        }
        break;
    case 2:
        if (targetSelectMenuData->input != 0xFF) {
            Healthbox_Deactivate(targetSelectMenuData->healthbox);
            BattlerData_StopIdleBounceAnim(battlerData);
            dummy_0226846C(healthbox);

            if (targetSelectMenuData->shouldHidePanel == 1) {
                ov16_Dummy3(btlSubscreen, 0);
            }
        }

        targetSelectMenuData->state++;
        break;
    case 3:
        targetSelectMenuData->state++;
    default:
        if (useless_0226BCD0(btlSubscreen) == 1) {
            u8 v10[6];
            int input = targetSelectMenuData->input;
            u32 battleType = BattleSystem_GetBattleType(targetSelectMenuData->battleSys);

            if (input != 0xFF) {
                BattleSystem_SetBattlersByType(targetSelectMenuData->battleSys, &v10[0]);

                if (battleType & BATTLE_TYPE_DOUBLES) {
                    input = v10[2 + (targetSelectMenuData->input - 1)] + 1;
                } else {
                    input = v10[0 + (targetSelectMenuData->input - 1)] + 1;
                }
            }

            BattleController_EmitSelectedTarget(targetSelectMenuData->battleSys, targetSelectMenuData->battler, input);
            BattleController_EmitClearCommand(targetSelectMenuData->battleSys, targetSelectMenuData->battler, targetSelectMenuData->command);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static void Task_TrainerShowTargetSelectMenu(SysTask *task, void *data)
{
    TargetSelectMenuData *targetSelectMenuData = data;
    BattleContext *battleCtx = BattleSystem_GetBattleContext(targetSelectMenuData->battleSys);
    int selectedTarget = BattleContext_Get(targetSelectMenuData->battleSys, battleCtx, BATTLECTX_AICTX_SELECTED_TARGET, targetSelectMenuData->battler) + 1;

    GF_ASSERT(selectedTarget < 5);

    BattleController_EmitSelectedTarget(targetSelectMenuData->battleSys, targetSelectMenuData->battler, selectedTarget);
    BattleController_EmitClearCommand(targetSelectMenuData->battleSys, targetSelectMenuData->battler, targetSelectMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_LinkShowTargetSelectMenu(SysTask *task, void *data)
{
    TargetSelectMenuData *targetSelectMenuData = data;

    BattleController_EmitClearCommand(targetSelectMenuData->battleSys, targetSelectMenuData->battler, targetSelectMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_RecordingShowTargetSelectMenu(SysTask *task, void *data)
{
    TargetSelectMenuData *targetSelectMenuData = data;
    u8 v1;

    if (BattleSystem_ReadNextRecordedInput(targetSelectMenuData->battleSys, targetSelectMenuData->battler, &v1) == 1) {
        BattleDisplay_StopPlaybackAlt(targetSelectMenuData->battleSys);
    }

    if (!v1 || v1 > 4) {
        BattleDisplay_StopPlayback(targetSelectMenuData->battleSys);
    } else {
        int battler = v1 - 1;

        switch (targetSelectMenuData->range) {
        case 0x0:

            if (targetSelectMenuData->battler == battler) {
                BattleDisplay_StopPlayback(targetSelectMenuData->battleSys);
            }
            break;
        case 0x200:

            if (BattleSystem_GetBattlerSide(targetSelectMenuData->battleSys, targetSelectMenuData->battler) != BattleSystem_GetBattlerSide(targetSelectMenuData->battleSys, battler)) {
                BattleDisplay_StopPlayback(targetSelectMenuData->battleSys);
            }
            break;
        case 0x1:
        case 0x2:
        case 0x4:
        case 0x8:
        case 0x10:
        case 0x20:
        case 0x40:
        case 0x80:
        case 0x100:
        case 0x400:
            break;
        }
    }

    BattleController_EmitSelectedTarget(targetSelectMenuData->battleSys, targetSelectMenuData->battler, v1);
    BattleController_EmitClearCommand(targetSelectMenuData->battleSys, targetSelectMenuData->battler, targetSelectMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_PlayerShowBagMenu(SysTask *task, void *data)
{
    BagMenuData *bagMenuData = data;
    PaletteData *paletteData = BattleSystem_GetPaletteData(bagMenuData->battleSys);

    switch (bagMenuData->state) {
    case 0:
        bagMenuData->isCursorEnabled = BattleSubscreen_GetSuppressActivationSFX(BattleSystem_GetBattleSubscreen(bagMenuData->battleSys));
        sub_02015738(BattleSystem_GetPaletteAnimator(bagMenuData->battleSys), 1);
        PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F | PLTTBUF_MAIN_OBJ_F, 0xC00, -8, 0, 7, 0);
        PaletteData_StartFade(paletteData, PLTTBUF_SUB_BG_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, -8, 0, 16, 0);
        bagMenuData->state++;
        break;
    case 1:
        if (PaletteData_GetSelectedBuffersMask(paletteData) == 0) {
            BattleSystem_EnterSubMenu(bagMenuData->battleSys);

            bagMenuData->battleBagCtx = Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleBagContext));
            memset(bagMenuData->battleBagCtx, 0, sizeof(BattleBagContext));

            bagMenuData->battleBagCtx->battleSys = bagMenuData->battleSys;
            bagMenuData->battleBagCtx->trainerInfo = BattleSystem_GetTrainerInfo(bagMenuData->battleSys, bagMenuData->battler);
            bagMenuData->battleBagCtx->heapID = HEAP_ID_BATTLE;
            bagMenuData->battleBagCtx->battleBagExited = FALSE;
            bagMenuData->battleBagCtx->bag = BattleSystem_GetBag(bagMenuData->battleSys);
            bagMenuData->battleBagCtx->battler = bagMenuData->battler;
            bagMenuData->battleBagCtx->isCursorEnabled = bagMenuData->isCursorEnabled;
            bagMenuData->battleBagCtx->hasTwoOpponents = bagMenuData->hasTwoOpponents;
            bagMenuData->battleBagCtx->opponentHidden = bagMenuData->semiInvulnerable;
            bagMenuData->battleBagCtx->opponentSubstituted = bagMenuData->substitute;
            bagMenuData->battleBagCtx->embargoRemainingTurns = bagMenuData->embargoTurns[bagMenuData->battler];
            BattleBagTask_Start(bagMenuData->battleBagCtx);
            bagMenuData->state = 3;
        }
        break;
    case 2:
        bagMenuData->battleBagCtx->isCursorEnabled = bagMenuData->isCursorEnabled;
        BattleBagTask_Start(bagMenuData->battleBagCtx);
        bagMenuData->state++;
    case 3:
        if (bagMenuData->battleBagCtx->battleBagExited) {
            bagMenuData->battleBagCtx->battleBagExited = 0;
            bagMenuData->isCursorEnabled = bagMenuData->battleBagCtx->isCursorEnabled;

            if (bagMenuData->battleBagCtx->selectedBattleBagItem) {
                switch (bagMenuData->battleBagCtx->selectedBattleBagPocket) {
                case BATTLE_POCKET_INDEX_RECOVER_STATUS:
                case BATTLE_POCKET_INDEX_RECOVER_HP_PP:
                    bagMenuData->state = 4;
                    break;
                case BATTLE_POCKET_INDEX_BATTLE_ITEMS:
                case BATTLE_POCKET_INDEX_POKE_BALLS:
                    bagMenuData->state = 6;
                    break;
                }
            } else {
                bagMenuData->state = 6;
            }
        }
        break;
    case 4:
        int battler;
        Party *party = BattleSystem_GetParty(bagMenuData->battleSys, bagMenuData->battler);
        Pokemon *mon;

        if (BattleSystem_GetBattleType(bagMenuData->battleSys) & BATTLE_TYPE_DOUBLES && (BattleSystem_GetBattleType(bagMenuData->battleSys) & BATTLE_TYPE_2vs2) == 0) {
            battler = bagMenuData->battler & 1;
        } else {
            battler = bagMenuData->battler;
        }

        Party_InitWithCapacity(bagMenuData->partyMenuData->battlePartyCtx->party, MAX_PARTY_SIZE);

        for (int i = 0; i < Party_GetCurrentCount(party); i++) {
            mon = BattleSystem_GetPartyPokemon(bagMenuData->battleSys, battler, bagMenuData->partyOrder[battler][i]);
            Party_AddPokemon(bagMenuData->partyMenuData->battlePartyCtx->party, mon);
            bagMenuData->partyMenuData->battlePartyCtx->pokemonPartySlots[i] = bagMenuData->partyOrder[battler][i];
        }

        bagMenuData->partyMenuData->battlePartyCtx->battleSys = bagMenuData->battleSys;
        bagMenuData->partyMenuData->battlePartyCtx->heapID = HEAP_ID_BATTLE;
        bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex = 0;
        bagMenuData->partyMenuData->battlePartyCtx->battlePartyExited = 0;
        bagMenuData->partyMenuData->battlePartyCtx->moveToLearn = MOVE_NONE;
        bagMenuData->partyMenuData->battlePartyCtx->battlePartyMode = BATTLE_PARTY_MODE_USE_ITEM;
        bagMenuData->partyMenuData->battlePartyCtx->selectedBattleBagItem = bagMenuData->battleBagCtx->selectedBattleBagItem;
        bagMenuData->partyMenuData->battlePartyCtx->selectedBattleBagPocket = bagMenuData->battleBagCtx->selectedBattleBagPocket;
        bagMenuData->partyMenuData->battlePartyCtx->battler = bagMenuData->battleBagCtx->battler;
        bagMenuData->partyMenuData->battlePartyCtx->isCursorEnabled = bagMenuData->isCursorEnabled;
        bagMenuData->partyMenuData->battlePartyCtx->playerPokemonPartySlot = bagMenuData->partyMenuData->partySlots[bagMenuData->battler];
        bagMenuData->partyMenuData->battlePartyCtx->partnerPokemonPartySlot = bagMenuData->partyMenuData->partySlots[BattleSystem_GetPartner(bagMenuData->battleSys, bagMenuData->battler)];

        if (bagMenuData->battlerType == 4) {
            bagMenuData->partyMenuData->battlePartyCtx->embargoRemainingTurns[0] = bagMenuData->embargoTurns[BattleSystem_GetPartner(bagMenuData->battleSys, bagMenuData->battler)];
            bagMenuData->partyMenuData->battlePartyCtx->embargoRemainingTurns[1] = bagMenuData->embargoTurns[bagMenuData->battler];
        } else {
            bagMenuData->partyMenuData->battlePartyCtx->embargoRemainingTurns[0] = bagMenuData->embargoTurns[bagMenuData->battler];
            bagMenuData->partyMenuData->battlePartyCtx->embargoRemainingTurns[1] = bagMenuData->embargoTurns[BattleSystem_GetPartner(bagMenuData->battleSys, bagMenuData->battler)];
        }

        BattlePartyTask_Start(bagMenuData->partyMenuData->battlePartyCtx);
        bagMenuData->state++;
        break;
    case 5:
        if (bagMenuData->partyMenuData->battlePartyCtx->battlePartyExited) {
            bagMenuData->isCursorEnabled = bagMenuData->partyMenuData->battlePartyCtx->isCursorEnabled;
            bagMenuData->partyMenuData->battlePartyCtx->battlePartyExited = 0;

            if (bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex == 6) {
                bagMenuData->state = 2;
            } else {
                bagMenuData->state = 6;
            }
        }
        break;
    case 6:
        BattleSystem_ExitSubMenu(bagMenuData->battleSys);
        BattleSubscreen_SetSuppressActivationSFX(BattleSystem_GetBattleSubscreen(bagMenuData->battleSys), bagMenuData->isCursorEnabled);
        PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F | PLTTBUF_MAIN_OBJ_F, 0xC00, -8, 7, 0, 0);
        PaletteData_StartFade(paletteData, PLTTBUF_SUB_BG_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, -8, 16, 0, 0);
        bagMenuData->state++;
        break;
    case 7:
        if (PaletteData_GetSelectedBuffersMask(paletteData) == 0) {
            sub_02015738(BattleSystem_GetPaletteAnimator(bagMenuData->battleSys), 0);

            if (bagMenuData->battleBagCtx->selectedBattleBagItem) {
                bagMenuData->state = 9;

                switch (bagMenuData->battleBagCtx->selectedBattleBagPocket) {
                case BATTLE_POCKET_INDEX_RECOVER_STATUS:
                    if (bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_REVIVE || bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_MAX_REVIVE) {
                        bagMenuData->state = 8;
                    } else if ((bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex < 2 && (BattleSystem_GetBattleType(bagMenuData->battleSys) == BATTLE_TYPE_TRAINER_DOUBLES || BattleSystem_GetBattleType(bagMenuData->battleSys) == BATTLE_TYPE_TAG_DOUBLES))
                        || bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex < 1) {
                        if (bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_FULL_RESTORE) {
                            if (BattleSystem_AreAnimationsOn(bagMenuData->battleSys) == TRUE) {
                                bagMenuData->stateAfterDelay = 17;
                            } else {
                                Sound_PlayPannedEffect(SEQ_SE_DP_KAIFUKU_sseq, BATTLE_SOUND_PAN_LEFT);
                                bagMenuData->stateAfterDelay = 21;
                            }
                        } else {
                            if (BattleSystem_AreAnimationsOn(bagMenuData->battleSys) == TRUE) {
                                bagMenuData->stateAfterDelay = 25;
                            } else {
                                Sound_PlayPannedEffect(SEQ_SE_DP_KAIFUKU_sseq, BATTLE_SOUND_PAN_LEFT);
                                bagMenuData->stateAfterDelay = 29;
                            }
                        }
                    } else {
                        bagMenuData->state = 8;
                    }
                    break;
                case BATTLE_POCKET_INDEX_RECOVER_HP_PP:
                    if (((bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex < 2 && (BattleSystem_GetBattleType(bagMenuData->battleSys) == BATTLE_TYPE_TRAINER_DOUBLES || BattleSystem_GetBattleType(bagMenuData->battleSys) == BATTLE_TYPE_TAG_DOUBLES))
                            || bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex < 1)
                        && Item_LoadParam(bagMenuData->battleBagCtx->selectedBattleBagItem, ITEM_PARAM_HP_RESTORE, HEAP_ID_BATTLE)) {
                        if (BattleSystem_AreAnimationsOn(bagMenuData->battleSys) == TRUE) {
                            bagMenuData->stateAfterDelay = 17;
                        } else {
                            Sound_PlayPannedEffect(SEQ_SE_DP_KAIFUKU_sseq, BATTLE_SOUND_PAN_LEFT);
                            bagMenuData->stateAfterDelay = 21;
                        }
                    } else {
                        bagMenuData->state = 8;
                    }
                    break;
                case BATTLE_POCKET_INDEX_BATTLE_ITEMS:
                    if (bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_POKE_DOLL || bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_FLUFFY_TAIL) {
                        bagMenuData->state = 8;
                    } else {
                        if (bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_GUARD_SPEC) {
                            if (BattleSystem_AreAnimationsOn(bagMenuData->battleSys) == TRUE) {
                                bagMenuData->stateAfterDelay = 13;
                            } else {
                                Sound_PlayPannedEffect(SEQ_SE_DP_KAIFUKU_sseq, BATTLE_SOUND_PAN_LEFT);
                                bagMenuData->stateAfterDelay = 15;
                            }
                        } else {
                            if (BattleSystem_AreAnimationsOn(bagMenuData->battleSys) == TRUE) {
                                bagMenuData->stateAfterDelay = 11;
                            } else {
                                Sound_PlayPannedEffect(SEQ_SE_DP_KAIFUKU_sseq, BATTLE_SOUND_PAN_LEFT);
                                bagMenuData->stateAfterDelay = 15;
                            }
                        }
                    }
                    break;
                case BATTLE_POCKET_INDEX_POKE_BALLS:
                    bagMenuData->state = 8;
                    break;
                }
            } else {
                bagMenuData->state = 8;
            }

            if (bagMenuData->state != 8) {
                BattleSystem_LoadFightOverlay(bagMenuData->battleSys, FALSE);
            }
        }
        break;
    case 8:
        BattleItemUse used;

        if (bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_NONE) {
            used.item = 0xFF;
        } else {
            used.item = bagMenuData->battleBagCtx->selectedBattleBagItem;
            used.category = bagMenuData->battleBagCtx->selectedBattleBagPocket;

            if (bagMenuData->battleBagCtx->selectedBattleBagPocket == BATTLE_POCKET_INDEX_RECOVER_STATUS
                || bagMenuData->battleBagCtx->selectedBattleBagPocket == BATTLE_POCKET_INDEX_RECOVER_HP_PP) {
                used.target = 1 + bagMenuData->partyMenuData->battlePartyCtx->pokemonPartySlots[bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex];
            }
        }

        BattleController_EmitSelectedBagItem(bagMenuData->battleSys, bagMenuData->battler, used);
        BattleController_EmitClearCommand(bagMenuData->battleSys, bagMenuData->battler, bagMenuData->command);

        Heap_Free(bagMenuData->partyMenuData->battlePartyCtx->party);
        Heap_Free(bagMenuData->partyMenuData->battlePartyCtx);
        Heap_Free(bagMenuData->partyMenuData);
        Heap_Free(bagMenuData->battleBagCtx);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    case 9:
        BattleMessage battleMsg;

        battleMsg.id = BattleStrings_Text_UsedTheItem;
        battleMsg.tags = TAG_ITEM;
        battleMsg.params[0] = bagMenuData->battleBagCtx->selectedBattleBagItem;

        MessageLoader *msgLoader = BattleSystem_GetMessageLoader(bagMenuData->battleSys);

        bagMenuData->msgIdx = BattleMessage_Print(bagMenuData->battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(bagMenuData->battleSys));
        bagMenuData->delay = 30;
        bagMenuData->state++;
        break;
    case 10:
        if (Text_IsPrinterActive(bagMenuData->msgIdx) == FALSE) {
            if (--bagMenuData->delay == 0) {
                bagMenuData->state = bagMenuData->stateAfterDelay;
            }
        }
        break;
    case 11: {
        MoveAnimation moveAnim;

        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 1, 9, bagMenuData->battler, bagMenuData->battler, NULL);
        #else
        BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 1, 9, bagMenuData->battler, bagMenuData->battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(bagMenuData->battleSys, BattleSystem_GetBattlerData(bagMenuData->battleSys, bagMenuData->battler), BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys), &moveAnim);
    }
        bagMenuData->state++;
        break;
    case 17:
    case 25: {
        MoveAnimation moveAnim;
        int battler = bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex * 2;
        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 1, 9, battler, battler, NULL);
        #else
        BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 1, 9, battler, battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(bagMenuData->battleSys, BattleSystem_GetBattlerData(bagMenuData->battleSys, battler), BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys), &moveAnim);
    }
        bagMenuData->state++;
        break;
    case 13: {
        MoveAnimation moveAnim;

        if (bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_GUARD_SPEC) {
            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 0, NULL, bagMenuData->battler, bagMenuData->battler, 54);
            #else
            BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 0, 0, bagMenuData->battler, bagMenuData->battler, 54);
            #endif
            BattleDisplay_PlayMoveAnimation(bagMenuData->battleSys, BattleSystem_GetBattlerData(bagMenuData->battleSys, bagMenuData->battler), BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys), &moveAnim);
        } else if (bagMenuData->battleBagCtx->selectedBattleBagItem == ITEM_DIRE_HIT) {
            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 0, NULL, bagMenuData->battler, bagMenuData->battler, 116);
            #else
            BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 0, 0, bagMenuData->battler, bagMenuData->battler, 116);
            #endif
            BattleDisplay_PlayMoveAnimation(bagMenuData->battleSys, BattleSystem_GetBattlerData(bagMenuData->battleSys, bagMenuData->battler), BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys), &moveAnim);
        } else {
            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 1, 12, bagMenuData->battler, bagMenuData->battler, NULL);
            #else
            BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 1, 12, bagMenuData->battler, bagMenuData->battler, 0);
            #endif
            BattleDisplay_PlayMoveAnimation(bagMenuData->battleSys, BattleSystem_GetBattlerData(bagMenuData->battleSys, bagMenuData->battler), BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys), &moveAnim);
        }

        bagMenuData->state++;
    } break;
    case 15: {
        BattleMessage battleMsg;

        battleMsg.id = BattleStrings_Text_PokemonsStatRose;
        battleMsg.tags = TAG_NICKNAME_STAT;
        battleMsg.params[0] = bagMenuData->battler | (bagMenuData->partyMenuData->partySlots[bagMenuData->battler] << 8);

        switch (bagMenuData->battleBagCtx->selectedBattleBagItem) {
        case ITEM_X_ATTACK:
            battleMsg.params[1] = 1;
            break;
        case ITEM_X_DEFENSE:
            battleMsg.params[1] = 2;
            break;
        case ITEM_X_SPEED:
            battleMsg.params[1] = 3;
            break;
        case ITEM_X_ACCURACY:
            battleMsg.params[1] = 6;
            break;
        case ITEM_X_SPECIAL:
            battleMsg.params[1] = 4;
            break;
        case ITEM_X_SP_DEF:
            battleMsg.params[1] = 5;
            break;
        case ITEM_GUARD_SPEC:
            battleMsg.id = BattleStrings_Text_YourTeamBecameShroudedInAWhiteFog;
            battleMsg.tags = TAG_NONE;
            break;
        case ITEM_DIRE_HIT:
            battleMsg.id = BattleStrings_Text_PokemonIsGettingPumped;
            battleMsg.tags = TAG_NICKNAME;
            break;
        }

        MessageLoader *msgLoader = BattleSystem_GetMessageLoader(bagMenuData->battleSys);
        bagMenuData->msgIdx = BattleMessage_Print(bagMenuData->battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(bagMenuData->battleSys));
        bagMenuData->delay = 30;
    }
        bagMenuData->state++;
        break;
    case 19:
    case 27: {
        MoveAnimation moveAnim;
        int battler = bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex * 2;
        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 1, 14, battler, battler, NULL);
        #else
        BattleController_SetMoveAnimation(bagMenuData->battleSys, NULL, &moveAnim, 1, 14, battler, battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(bagMenuData->battleSys, BattleSystem_GetBattlerData(bagMenuData->battleSys, battler), BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys), &moveAnim);
    }
        bagMenuData->state++;
        break;
    case 21: {

        int battler = bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex * 2;
        int slots = bagMenuData->partyMenuData->battlePartyCtx->pokemonPartySlots[bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex];

        HealthBox *healthbox = BattleSystem_GetHealthBox(bagMenuData->battleSys, battler);
        MI_CpuClear8(&healthbox->state, sizeof(u8));
        healthbox->type = HealthBox_Type(BattleSystem_GetBattlerType(bagMenuData->battleSys, battler), BattleSystem_GetBattleType(bagMenuData->battleSys));

        Pokemon *mon = BattleSystem_GetPartyPokemon(bagMenuData->battleSys, battler, slots);
        healthbox->curHP = Pokemon_GetValue(mon, MON_DATA_HP, NULL) - bagMenuData->partyMenuData->battlePartyCtx->currentDamage;
        healthbox->maxHP = Pokemon_GetValue(mon, MON_DATA_MAX_HP, NULL);
        healthbox->damage = bagMenuData->partyMenuData->battlePartyCtx->currentDamage;

        if (Pokemon_GetValue(mon, MON_DATA_STATUS, NULL) == 0) {
            healthbox->status = 0;
        }

        HealthBox_CalcHP(healthbox, healthbox->damage);
    }
        bagMenuData->state++;
        break;
    case 22: {
        int battler = bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex * 2;
        HealthBox *healthbox = BattleSystem_GetHealthBox(bagMenuData->battleSys, battler);

        if (Healthbox_DrawHPBar(healthbox) == -1) {
            HealthBox_DrawInfo(healthbox, 0, HEALTHBOX_INFO_STATUS);
            bagMenuData->state++;
        }
    } break;
    case 23: {
        BattleMessage battleMsg;

        MessageLoader *msgLoader = BattleSystem_GetMessageLoader(bagMenuData->battleSys);
        int battler = bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex * 2;

        if (bagMenuData->partyMenuData->battlePartyCtx->currentDamage) {
            battleMsg.id = BattleStrings_Text_PokemonsHPWasRestoredByXPoints;
            battleMsg.tags = TAG_NICKNAME_NUM;
            battleMsg.params[0] = battler | (bagMenuData->partyMenuData->partySlots[battler] << 8);
            battleMsg.params[1] = bagMenuData->partyMenuData->battlePartyCtx->currentDamage;
        } else {
            battleMsg.id = BattleStrings_Text_PokemonBecameHealthy;
            battleMsg.tags = TAG_NICKNAME;
            battleMsg.params[0] = battler | (bagMenuData->partyMenuData->partySlots[battler] << 8);
        }

        bagMenuData->msgIdx = BattleMessage_Print(bagMenuData->battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(bagMenuData->battleSys));
        bagMenuData->delay = 30;

        bagMenuData->state++;
    } break;
    case 29: {
        BattleMessage battleMsg;
        int msgType;
        int effect = 0;

        int battler = bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex * 2;
        HealthBox *healthbox = BattleSystem_GetHealthBox(bagMenuData->battleSys, battler);
        int slot = bagMenuData->partyMenuData->battlePartyCtx->pokemonPartySlots[bagMenuData->partyMenuData->battlePartyCtx->selectedPartyIndex];
        Pokemon *mon = BattleSystem_GetPartyPokemon(bagMenuData->battleSys, battler, slot);

        if (Pokemon_GetValue(mon, MON_DATA_STATUS, NULL) == 0) {
            healthbox->status = 0;
        }

        HealthBox_DrawInfo(healthbox, healthbox->curHP, HEALTHBOX_INFO_STATUS);

        battleMsg.tags = TAG_NICKNAME;
        battleMsg.params[0] = battler | (bagMenuData->partyMenuData->partySlots[battler] << 8);

        if (Item_LoadParam(bagMenuData->battleBagCtx->selectedBattleBagItem, ITEM_PARAM_HEAL_SLEEP, HEAP_ID_BATTLE)) {
            msgType = 0;
            effect++;
        }

        if (Item_LoadParam(bagMenuData->battleBagCtx->selectedBattleBagItem, ITEM_PARAM_HEAL_POISON, HEAP_ID_BATTLE)) {
            msgType = 1;
            effect++;
        }

        if (Item_LoadParam(bagMenuData->battleBagCtx->selectedBattleBagItem, ITEM_PARAM_HEAL_BURN, HEAP_ID_BATTLE)) {
            msgType = 2;
            effect++;
        }

        if (Item_LoadParam(bagMenuData->battleBagCtx->selectedBattleBagItem, ITEM_PARAM_HEAL_FREEZE, HEAP_ID_BATTLE)) {
            msgType = 3;
            effect++;
        }

        if (Item_LoadParam(bagMenuData->battleBagCtx->selectedBattleBagItem, ITEM_PARAM_HEAL_PARALYSIS, HEAP_ID_BATTLE)) {
            msgType = 4;
            effect++;
        }

        if (Item_LoadParam(bagMenuData->battleBagCtx->selectedBattleBagItem, ITEM_PARAM_HEAL_CONFUSION, HEAP_ID_BATTLE)) {
            msgType = 5;
            effect++;
        }

        if (Item_LoadParam(bagMenuData->battleBagCtx->selectedBattleBagItem, ITEM_PARAM_HEAL_ATTRACT, HEAP_ID_BATTLE)) {
            msgType = 6;
            effect++;
        }

        if (effect != 1) {
            battleMsg.id = BattleStrings_Text_PokemonGotOverItsStatusTrouble;
        } else {
            switch (msgType) {
            case 0:
                battleMsg.id = BattleStrings_Text_PokemonWokeUp;
                break;
            case 1:
                battleMsg.id = BattleStrings_Text_PokemonWasCuredOfItsPoisoning;
                break;
            case 2:
                battleMsg.id = BattleStrings_Text_PokemonsBurnWasHealed;
                break;
            case 3:
                battleMsg.id = BattleStrings_Text_PokemonWasThawedOut;
                break;
            case 4:
                battleMsg.id = BattleStrings_Text_PokemonWasCuredOfParalysis;
                break;
            case 5:
                battleMsg.id = BattleStrings_Text_PokemonSnappedOutOfItsConfusion;
                break;
            case 6:
                battleMsg.id = BattleStrings_Text_PokemonGotOverItsInfatuation;
                break;
            }
        }

        MessageLoader *msgLoader = BattleSystem_GetMessageLoader(bagMenuData->battleSys);
        bagMenuData->msgIdx = BattleMessage_Print(bagMenuData->battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(bagMenuData->battleSys));
        bagMenuData->delay = 30;
    }
        bagMenuData->state++;
        break;

    case 12:
    case 14:
    case 18:
    case 20:
    case 26:
    case 28:
        BattleAnimSystem_ExecuteScript(BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys));

        if (BattleAnimSystem_IsMoveActive(BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys)) == FALSE) {
            BattleAnimSystem_FreeScriptData(BattleSystem_GetBattleAnimSystem(bagMenuData->battleSys));
            bagMenuData->state++;
        }
        break;
    case 16:
    case 24:
    case 30:
        if (Text_IsPrinterActive(bagMenuData->msgIdx) == FALSE) {
            if (--bagMenuData->delay == 0) {
                BattleSystem_LoadFightOverlay(bagMenuData->battleSys, TRUE);
                bagMenuData->state = 8;
            }
        }
        break;
    }
}

static void Task_TrainerShowBagMenu(SysTask *task, void *data)
{
    BagMenuData *bagMenuData = data;
    BattleItemUse used;

    used.item = 1;

    BattleController_EmitSelectedBagItem(bagMenuData->battleSys, bagMenuData->battler, used);
    BattleController_EmitClearCommand(bagMenuData->battleSys, bagMenuData->battler, bagMenuData->command);

    Heap_Free(bagMenuData->partyMenuData->battlePartyCtx->party);
    Heap_Free(bagMenuData->partyMenuData->battlePartyCtx);
    Heap_Free(bagMenuData->partyMenuData);
    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_LinkShowBagMenu(SysTask *task, void *data)
{
    BagMenuData *bagMenuData = data;

    BattleController_EmitClearCommand(bagMenuData->battleSys, bagMenuData->battler, bagMenuData->command);

    Heap_Free(bagMenuData->partyMenuData->battlePartyCtx->party);
    Heap_Free(bagMenuData->partyMenuData->battlePartyCtx);
    Heap_Free(bagMenuData->partyMenuData);
    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_RecordingShowBagMenu(SysTask *task, void *data)
{
    BagMenuData *bagMenuData = data;
    BattleItemUse used;
    u8 v2;

    if (BattleSystem_ReadNextRecordedInput(bagMenuData->battleSys, bagMenuData->battler, &v2) == 1) {
        BattleDisplay_StopPlaybackAlt(bagMenuData->battleSys);
    }

    used.item = v2;

    if (BattleSystem_ReadNextRecordedInput(bagMenuData->battleSys, bagMenuData->battler, &v2) == 1) {
        BattleDisplay_StopPlaybackAlt(bagMenuData->battleSys);
    }

    used.item |= (v2 << 8);

    if (BattleSystem_ReadNextRecordedInput(bagMenuData->battleSys, bagMenuData->battler, &v2) == 1) {
        BattleDisplay_StopPlaybackAlt(bagMenuData->battleSys);
    }

    used.category = v2 & 0xF;
    used.target = (v2 & 0xF0) >> 8;

    BattleController_EmitSelectedBagItem(bagMenuData->battleSys, bagMenuData->battler, used);
    BattleController_EmitClearCommand(bagMenuData->battleSys, bagMenuData->battler, bagMenuData->command);

    Heap_Free(bagMenuData->partyMenuData->battlePartyCtx->party);
    Heap_Free(bagMenuData->partyMenuData->battlePartyCtx);
    Heap_Free(bagMenuData->partyMenuData);
    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_PlayerShowPartyMenu(SysTask *task, void *data)
{
    PartyMenuData *partyMenuData = data;

    PaletteData *paletteData = BattleSystem_GetPaletteData(partyMenuData->battleSys);

    switch (partyMenuData->state) {
    case 0:
        Window *window = BattleSystem_GetWindow(partyMenuData->battleSys, 0);

        Window_FillTilemap(window, 0xFF);
        Window_LoadTiles(window);

        partyMenuData->isCursorEnabled = BattleSubscreen_GetSuppressActivationSFX(BattleSystem_GetBattleSubscreen(partyMenuData->battleSys));
        sub_02015738(BattleSystem_GetPaletteAnimator(partyMenuData->battleSys), 1);
        PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F | PLTTBUF_MAIN_OBJ_F, 0xC00, -8, 0, 7, 0);
        PaletteData_StartFade(paletteData, PLTTBUF_SUB_BG_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, -8, 0, 16, 0);
        partyMenuData->state++;
        break;
    case 1:
        if (PaletteData_GetSelectedBuffersMask(paletteData) == 0) {
            int i;
            int battler;
            int battler1, battler2;
            Pokemon *monSrc, *monDst;

            BattleSystem_EnterSubMenu(partyMenuData->battleSys);

            partyMenuData->battlePartyCtx = Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattlePartyContext));
            partyMenuData->battlePartyCtx->party = Party_New(HEAP_ID_BATTLE);

            if ((BattleSystem_GetBattleType(partyMenuData->battleSys) & (BATTLE_TYPE_LINK | BATTLE_TYPE_2vs2)) == (BATTLE_TYPE_LINK | BATTLE_TYPE_2vs2)
                || BattleSystem_GetBattleType(partyMenuData->battleSys) == ((BATTLE_TYPE_TRAINER_DOUBLES | BATTLE_TYPE_2vs2 | BATTLE_TYPE_AI) | BATTLE_TYPE_FRONTIER)) {
                if (BattleSystem_GetBattlerType(partyMenuData->battleSys, partyMenuData->battler) == BATTLER_TYPE_PLAYER_SIDE_SLOT_1) {
                    battler1 = partyMenuData->battler;
                    battler2 = BattleSystem_GetPartner(partyMenuData->battleSys, partyMenuData->battler);
                } else {
                    battler1 = BattleSystem_GetPartner(partyMenuData->battleSys, partyMenuData->battler);
                    battler2 = partyMenuData->battler;
                }

                monSrc = Pokemon_New(HEAP_ID_BATTLE);

                for (i = 0; i < MAX_PARTY_SIZE; i++) {
                    Party_AddPokemon(partyMenuData->battlePartyCtx->party, monSrc);
                }

                Heap_Free(monSrc);

                for (i = 0; i < BattleSystem_GetPartyCount(partyMenuData->battleSys, battler1); i++) {
                    monSrc = BattleSystem_GetPartyPokemon(partyMenuData->battleSys, battler1, partyMenuData->partyOrder[battler1][i]);
                    monDst = Party_GetPokemonBySlotIndex(partyMenuData->battlePartyCtx->party, i * 2);
                    Pokemon_Copy(monSrc, monDst);
                    partyMenuData->battlePartyCtx->pokemonPartySlots[i * 2] = partyMenuData->partyOrder[battler1][i];
                }

                for (i = 0; i < BattleSystem_GetPartyCount(partyMenuData->battleSys, battler2); i++) {
                    monSrc = BattleSystem_GetPartyPokemon(partyMenuData->battleSys, battler2, partyMenuData->partyOrder[battler2][i]);
                    monDst = Party_GetPokemonBySlotIndex(partyMenuData->battlePartyCtx->party, i * 2 + 1);
                    Pokemon_Copy(monSrc, monDst);
                    partyMenuData->battlePartyCtx->pokemonPartySlots[i * 2 + 1] = partyMenuData->partyOrder[battler2][i];
                }

                if (BattleSystem_GetBattlerType(partyMenuData->battleSys, partyMenuData->battler) == BATTLER_TYPE_PLAYER_SIDE_SLOT_2) {
                    partyMenuData->battlePartyCtx->selectedPartyIndex = 1;
                } else {
                    partyMenuData->battlePartyCtx->selectedPartyIndex = 0;
                }
            } else {
                if (BattleSystem_GetBattleType(partyMenuData->battleSys) & BATTLE_TYPE_DOUBLES
                    && (BattleSystem_GetBattleType(partyMenuData->battleSys) & BATTLE_TYPE_2vs2) == FALSE) {
                    battler = partyMenuData->battler & 1;
                } else {
                    battler = partyMenuData->battler;
                }

                if (BattleSystem_GetBattlerType(partyMenuData->battleSys, partyMenuData->battler) == BATTLER_TYPE_PLAYER_SIDE_SLOT_2) {
                    partyMenuData->battlePartyCtx->selectedPartyIndex = 1;
                } else {
                    partyMenuData->battlePartyCtx->selectedPartyIndex = 0;
                }

                Party *party = BattleSystem_GetParty(partyMenuData->battleSys, partyMenuData->battler);

                for (i = 0; i < Party_GetCurrentCount(party); i++) {
                    monSrc = BattleSystem_GetPartyPokemon(partyMenuData->battleSys, battler, partyMenuData->partyOrder[battler][i]);
                    Party_AddPokemon(partyMenuData->battlePartyCtx->party, monSrc);
                    partyMenuData->battlePartyCtx->pokemonPartySlots[i] = partyMenuData->partyOrder[battler][i];
                }
            }

            partyMenuData->battlePartyCtx->battleSys = partyMenuData->battleSys;
            partyMenuData->battlePartyCtx->heapID = HEAP_ID_BATTLE;
            partyMenuData->battlePartyCtx->battlePartyExited = 0;
            partyMenuData->battlePartyCtx->moveToLearn = partyMenuData->canSwitch;
            partyMenuData->battlePartyCtx->doubleBattleFirstSelectedPartySlot = partyMenuData->doublesSelection;
            partyMenuData->battlePartyCtx->battlePartyMode = partyMenuData->listMode;
            partyMenuData->battlePartyCtx->selectedBattleBagItem = partyMenuData->selectedBattleBagItem;
            partyMenuData->battlePartyCtx->battler = partyMenuData->battler;
            partyMenuData->battlePartyCtx->isCursorEnabled = partyMenuData->isCursorEnabled;

            if ((partyMenuData->battlersSwitchingMask & FlagIndex(partyMenuData->battler)) == 0) {
                partyMenuData->battlePartyCtx->playerPokemonPartySlot = partyMenuData->partySlots[partyMenuData->battler];
            } else {
                partyMenuData->battlePartyCtx->playerPokemonPartySlot = 6;
            }

            if (BattleSystem_GetBattleType(partyMenuData->battleSys) & BATTLE_TYPE_2vs2) {
                partyMenuData->battlePartyCtx->partnerPokemonPartySlot = 6;
            } else if ((partyMenuData->battlersSwitchingMask & FlagIndex(BattleSystem_GetPartner(partyMenuData->battleSys, partyMenuData->battler))) == 0) {
                partyMenuData->battlePartyCtx->partnerPokemonPartySlot = partyMenuData->partySlots[BattleSystem_GetPartner(partyMenuData->battleSys, partyMenuData->battler)];
            } else {
                partyMenuData->battlePartyCtx->partnerPokemonPartySlot = 6;
            }

            BattlePartyTask_Start(partyMenuData->battlePartyCtx);
            partyMenuData->state++;
        }
        break;
    case 2:
        if (partyMenuData->battlePartyCtx->battlePartyExited) {
            BattleSystem_ExitSubMenu(partyMenuData->battleSys);
            BattleSubscreen_SetSuppressActivationSFX(BattleSystem_GetBattleSubscreen(partyMenuData->battleSys), partyMenuData->battlePartyCtx->isCursorEnabled);
            PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F | PLTTBUF_MAIN_OBJ_F, 0xC00, -8, 7, 0, 0);
            PaletteData_StartFade(paletteData, PLTTBUF_SUB_BG_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, -8, 16, 0, 0);
            partyMenuData->state++;
        }
        break;
    case 3:
        if (PaletteData_GetSelectedBuffersMask(paletteData) == 0) {
            sub_02015738(BattleSystem_GetPaletteAnimator(partyMenuData->battleSys), 0);

            if (partyMenuData->battlePartyCtx->selectedPartyIndex == 6) {
                BattleController_EmitPartyMenuResult(partyMenuData->battleSys, partyMenuData->battler, 0xFF);
            } else {
                BattleController_EmitPartyMenuResult(partyMenuData->battleSys, partyMenuData->battler, 1 + partyMenuData->battlePartyCtx->pokemonPartySlots[partyMenuData->battlePartyCtx->selectedPartyIndex]);
            }

            BattleController_EmitClearCommand(partyMenuData->battleSys, partyMenuData->battler, partyMenuData->command);
            Heap_Free(partyMenuData->battlePartyCtx->party);
            Heap_Free(partyMenuData->battlePartyCtx);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static void Task_TrainerShowPartyMenu(SysTask *task, void *data)
{
    PartyMenuData *partyMenuData = data;
    Party *party;
    Pokemon *mon;
    int partner;
    u32 battleType = BattleSystem_GetBattleType(partyMenuData->battleSys);
    int battler = partyMenuData->battler;

    if (battleType & BATTLE_TYPE_TAG || battleType & BATTLE_TYPE_2vs2) {
        partner = battler;
    } else {
        partner = BattleSystem_GetPartner(partyMenuData->battleSys, battler);
    }

    int slot = BattleAI_SwitchedSlot(partyMenuData->battleSys, battler);

    if (slot == 6) {
        slot = BattleAI_PostKOSwitchIn(partyMenuData->battleSys, battler);

        if (slot == 6) {
            party = BattleSystem_GetParty(partyMenuData->battleSys, partyMenuData->battler);

            for (slot = 0; slot < Party_GetCurrentCount(party); slot++) {
                mon = BattleSystem_GetPartyPokemon(partyMenuData->battleSys, partyMenuData->battler, slot);

                if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) && partyMenuData->partySlots[battler] != slot && partyMenuData->partySlots[partner] != slot) {
                    break;
                }
            }
        }
    }

    BattleController_EmitPartyMenuResult(partyMenuData->battleSys, partyMenuData->battler, 1 + slot);
    BattleController_EmitClearCommand(partyMenuData->battleSys, partyMenuData->battler, partyMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_LinkShowPartyMenu(SysTask *task, void *data)
{
    PartyMenuData *partyMenuData = data;

    BattleController_EmitClearCommand(partyMenuData->battleSys, partyMenuData->battler, partyMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_RecordingShowPartyMenu(SysTask *task, void *data)
{
    PartyMenuData *partyMenuData = data;
    u8 v1;

    if (BattleSystem_ReadNextRecordedInput(partyMenuData->battleSys, partyMenuData->battler, &v1) == 1) {
        BattleDisplay_StopPlaybackAlt(partyMenuData->battleSys);
    }

    if (!v1 || v1 > 6) {
        BattleDisplay_StopPlayback(partyMenuData->battleSys);
    } else {
        Pokemon *mon;
        int v4 = v1 - 1;

        Party *party = BattleSystem_GetParty(partyMenuData->battleSys, partyMenuData->battler);

        if (v4 == partyMenuData->partySlots[partyMenuData->battler] || v4 == partyMenuData->doublesSelection) {
            BattleDisplay_StopPlayback(partyMenuData->battleSys);
        } else if (v1 > Party_GetCurrentCount(party)) {
            BattleDisplay_StopPlayback(partyMenuData->battleSys);
        } else {
            mon = BattleSystem_GetPartyPokemon(partyMenuData->battleSys, partyMenuData->battler, v1 - 1);

            if (Pokemon_GetValue(mon, MON_DATA_HP, NULL) == 0) {
                BattleDisplay_StopPlayback(partyMenuData->battleSys);
            }

            if (Pokemon_GetValue(mon, MON_DATA_SPECIES_OR_EGG, NULL) == SPECIES_EGG) {
                BattleDisplay_StopPlayback(partyMenuData->battleSys);
            }
        }
    }

    BattleController_EmitPartyMenuResult(partyMenuData->battleSys, partyMenuData->battler, v1);
    BattleController_EmitClearCommand(partyMenuData->battleSys, partyMenuData->battler, partyMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_PlayerShowYesNoMenu(SysTask *task, void *data)
{
    YesNoMenuData *yesNoMenuData = data;
    BgConfig *bgConfig = BattleSystem_GetBgConfig(yesNoMenuData->battleSys);
    BattleSubscreen *btlSubscreen = BattleSystem_GetBattleSubscreen(yesNoMenuData->battleSys);
    int partner;
    HealthBox *healthbox;
    BattlerData *battlerData = BattleSystem_GetBattlerData(yesNoMenuData->battleSys, yesNoMenuData->battler);
    partner = BattleSystem_GetPartner(yesNoMenuData->battleSys, yesNoMenuData->battler);

    if (partner != yesNoMenuData->battler) {
        healthbox = BattleSystem_GetHealthBox(yesNoMenuData->battleSys, partner);
    } else {
        healthbox = NULL;
    }

    switch (yesNoMenuData->state) {
    case 0:
        if (BattleSubscreen_IsReady(btlSubscreen) == 0) {
            break;
        }

        if (yesNoMenuData->promptMsg) {
            MessageLoader *msgLoader = BattleSystem_GetMessageLoader(yesNoMenuData->battleSys);
            BattleMessage battleMsg;

            if (yesNoMenuData->yesNoType == 5) {
                battleMsg.tags = TAG_NICKNAME | 0x80;
                battleMsg.params[0] = yesNoMenuData->nickname;
            } else {
                battleMsg.tags = TAG_NONE;
            }

            battleMsg.id = yesNoMenuData->promptMsg;
            yesNoMenuData->msgIdx = BattleMessage_Print(yesNoMenuData->battleSys, msgLoader, &battleMsg, BattleSystem_GetTextSpeed(yesNoMenuData->battleSys));
        }

        yesNoMenuData->state = 1;
        break;
    case 1:
        // Check promptMsg first: when there is no prompt message no
        // printer was ever created, and msgIdx is meaningless -- querying
        // it reads the printer table out of bounds (msgIdx is only set by
        // BattleMessage_Print in case 0).
        if (yesNoMenuData->promptMsg == NULL || Text_IsPrinterActive(yesNoMenuData->msgIdx) == FALSE) {
            NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
            NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);
            // Full union, zero-initialised (see actionData above).
            ActiveMenuData giveUpMoveData = { 0 };

            BattleSubscreen_HideBallSprites(btlSubscreen);

            giveUpMoveData.giveUpMoveData.move = yesNoMenuData->move;

            switch (yesNoMenuData->yesNoType) {
            case 0:
            case 5:
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 13, 0, &giveUpMoveData);
                break;
            case 1:
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 14, 0, &giveUpMoveData);
                break;
            case 2:
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 15, 0, &giveUpMoveData);
                break;
            case 3:
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 16, 0, &giveUpMoveData);
                break;
            case 4:
                BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 17, 0, &giveUpMoveData);
                break;
            default:
                GF_ASSERT(FALSE);
                break;
            }

            yesNoMenuData->state = 2;

            NARC_dtor(bgNarc);
            NARC_dtor(objNarc);
        }
        break;
    case 2:
        // A queued admin win answers only the prompts whose No costs the
        // player nothing: the Frontier forfeit question, and "will you
        // switch?" after the opponent's replacement. A forced replacement,
        // a move to forget and a nickname stay the player's to choose, and
        // the win waits for the boundary after them.
        if (BattleAdminWin_IsPending(yesNoMenuData->battleSys)
            && (yesNoMenuData->yesNoType == YES_NO_BASIC || yesNoMenuData->yesNoType == YES_NO_CHANGE_MON)) {
            yesNoMenuData->input = 0xFF;
            Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
            yesNoMenuData->state = 3;
            break;
        }

        // Decision queue: the forced-switch prompts are served by this
        // Yes/No task, not by the party menu (subscript_replace_fainted:
        // "Use next Pokemon?" YES_NO_NEXT_MON, and "Will you switch your
        // Pokemon?" YES_NO_CHANGE_MON). A queued switch answers Yes here;
        // the party menu that follows consumes the queued party slot in
        // BattlePartyTask. A queued run answers Flee on the next-mon prompt.
        if (yesNoMenuData->yesNoType == YES_NO_NEXT_MON || yesNoMenuData->yesNoType == YES_NO_CHANGE_MON) {
            BattleDecision dec;
            if (BattleDecisions_PeekAction(yesNoMenuData->battler, BATTLE_DECISION_SWITCH, &dec)) {
                yesNoMenuData->input = 1;
                Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
                yesNoMenuData->state = 3;
                break;
            }
            if (yesNoMenuData->yesNoType == YES_NO_CHANGE_MON
                && (BattleDecisions_PeekAction(yesNoMenuData->battler, BATTLE_DECISION_MOVE, &dec)
                    || BattleDecisions_PeekAction(yesNoMenuData->battler, BATTLE_DECISION_RUN, &dec))) {
                // A queued move is a plan for the Pokemon that's out, so it
                // answers "will you switch?" with No. The move itself stays
                // queued for the command menu that follows.
                yesNoMenuData->input = 0xFF;
                Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
                yesNoMenuData->state = 3;
                break;
            }
            if (yesNoMenuData->yesNoType == YES_NO_NEXT_MON && BattleDecisions_PeekAction(yesNoMenuData->battler, BATTLE_DECISION_RUN, &dec)) {
                BattleDecisions_MarkDone(yesNoMenuData->battler, BATTLE_DECISION_RUN);
                yesNoMenuData->input = 0xFF;
                Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
                yesNoMenuData->state = 3;
                break;
            }
        }

        yesNoMenuData->input = BattleSystem_MenuInput(btlSubscreen);

        if (yesNoMenuData->input != 0xFFFFFFFF) {
            Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
            yesNoMenuData->state = 3;
        }
        break;
    case 3:
        if (BattleSubscreen_IsReady(btlSubscreen) == 1) {
            NARC *bgNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, HEAP_ID_BATTLE);
            NARC *objNarc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);

            Healthbox_Deactivate(yesNoMenuData->healthbox);
            BattlerData_StopIdleBounceAnim(battlerData);
            dummy_0226846C(healthbox);
            BattleSubscreen_HideBallSprites(btlSubscreen);
            BattleSubscreen_SetupBackground(bgNarc, objNarc, btlSubscreen, 0, 0, NULL);

            if (yesNoMenuData->input == 1) {
                ov16_Dummy3(btlSubscreen, 0);
            }

            yesNoMenuData->state = 4;

            NARC_dtor(bgNarc);
            NARC_dtor(objNarc);
        }
        break;
    case 4:
        if (useless_0226BCD0(btlSubscreen) == 1) {
            BattleController_EmitSelectedCommand(yesNoMenuData->battleSys, yesNoMenuData->battler, yesNoMenuData->input);
            BattleController_EmitClearCommand(yesNoMenuData->battleSys, yesNoMenuData->battler, yesNoMenuData->command);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static void Task_TrainerShowYesNoMenu(SysTask *task, void *data)
{
    YesNoMenuData *yesNoMenuData = data;

    BattleController_EmitClearCommand(yesNoMenuData->battleSys, yesNoMenuData->battler, yesNoMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_LinkShowYesNoMenu(SysTask *task, void *data)
{
    YesNoMenuData *yesNoMenuData = data;

    BattleController_EmitClearCommand(yesNoMenuData->battleSys, yesNoMenuData->battler, yesNoMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_RecordingShowYesNoMenu(SysTask *task, void *data)
{
    YesNoMenuData *yesNoMenuData = data;
    u8 v1;

    if (BattleSystem_ReadNextRecordedInput(yesNoMenuData->battleSys, yesNoMenuData->battler, &v1) == 1) {
        BattleDisplay_StopPlaybackAlt(yesNoMenuData->battleSys);
    }

    if (!v1 || (v1 != 0xFF && v1 != 1)) {
        BattleDisplay_StopPlayback(yesNoMenuData->battleSys);
    }

    BattleController_EmitSelectedCommand(yesNoMenuData->battleSys, yesNoMenuData->battler, v1);
    BattleController_EmitClearCommand(yesNoMenuData->battleSys, yesNoMenuData->battler, yesNoMenuData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

static void Task_SetMoveAnimation(SysTask *task, void *data)
{
    SetMoveAnimationData *setMoveAnimationData = data;

    switch (setMoveAnimationData->state) {
    case 0:
        if (setMoveAnimationData->moveAnim.isSubstitute && setMoveAnimationData->moveAnim.animMode == 0 && PokemonSprite_GetAttribute(setMoveAnimationData->monSprite, MON_SPRITE_HIDE) == FALSE) {
            MoveAnimation moveAnim;

            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(setMoveAnimationData->battleSys, NULL, &moveAnim, 1, 15, setMoveAnimationData->battler, setMoveAnimationData->battler, NULL);
            #else
            BattleController_SetMoveAnimation(setMoveAnimationData->battleSys, NULL, &moveAnim, 1, 15, setMoveAnimationData->battler, setMoveAnimationData->battler, 0);
            #endif
            BattleDisplay_PlayMoveAnimation(setMoveAnimationData->battleSys, setMoveAnimationData->battlerData, setMoveAnimationData->battleAnimSys, &moveAnim);
            setMoveAnimationData->state = 1;
        } else {
            setMoveAnimationData->state = 4;
        }
        break;
    case 2:
        BattlerSpriteContext battlerSpriteCtx;
        MoveAnimation moveAnim;

        BattleDisplay_PopulateBattlerContext(setMoveAnimationData->battleSys, &setMoveAnimationData->moveAnim, &battlerSpriteCtx, setMoveAnimationData->battler);
        ov12_022382BC(&battlerSpriteCtx, HEAP_ID_BATTLE);

        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(setMoveAnimationData->battleSys, NULL, &moveAnim, 1, 16, setMoveAnimationData->battler, setMoveAnimationData->battler, NULL);
        #else
        BattleController_SetMoveAnimation(setMoveAnimationData->battleSys, NULL, &moveAnim, 1, 16, setMoveAnimationData->battler, setMoveAnimationData->battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(setMoveAnimationData->battleSys, setMoveAnimationData->battlerData, setMoveAnimationData->battleAnimSys, &moveAnim);
        setMoveAnimationData->battlerData->isAlternateSprite = 0;
        setMoveAnimationData->state++;
        break;
    case 4:
        BattleSystem_SetRedHPSoundFlag(setMoveAnimationData->battleSys, 2);

        if (setMoveAnimationData->hideHealthboxes) {
            BattleSystem_HideHealthboxes(setMoveAnimationData->battleSys);
        }

        if (setMoveAnimationData->hideShadows) {
            PokemonSpriteManager_HideShadows(BattleSystem_GetPokemonSpriteManager(setMoveAnimationData->battleSys));
        }

        BattleDisplay_PlayMoveAnimation(setMoveAnimationData->battleSys, setMoveAnimationData->battlerData, setMoveAnimationData->battleAnimSys, &setMoveAnimationData->moveAnim);
        setMoveAnimationData->state++;
        break;
    case 6:
        BattleSystem_SetRedHPSoundFlag(setMoveAnimationData->battleSys, 0);

        if (setMoveAnimationData->hideHealthboxes) {
            BattleSystem_ShowHealthboxes(setMoveAnimationData->battleSys);
        }

        if (setMoveAnimationData->hideShadows) {
            PokemonSpriteManager_ShowShadows(BattleSystem_GetPokemonSpriteManager(setMoveAnimationData->battleSys));
        }

        if (setMoveAnimationData->moveAnim.isSubstitute && setMoveAnimationData->moveAnim.animMode == 0 && PokemonSprite_GetAttribute(setMoveAnimationData->monSprite, MON_SPRITE_HIDE) == FALSE) {
            MoveAnimation moveAnim;

            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(setMoveAnimationData->battleSys, NULL, &moveAnim, 1, 15, setMoveAnimationData->battler, setMoveAnimationData->battler, NULL);
            #else
            BattleController_SetMoveAnimation(setMoveAnimationData->battleSys, NULL, &moveAnim, 1, 15, setMoveAnimationData->battler, setMoveAnimationData->battler, 0);
            #endif
            BattleDisplay_PlayMoveAnimation(setMoveAnimationData->battleSys, setMoveAnimationData->battlerData, setMoveAnimationData->battleAnimSys, &moveAnim);
            setMoveAnimationData->state = 7;
        } else {
            setMoveAnimationData->state = 10;
        }
        break;
    case 8: {
        BattlerSpriteContext battlerSpriteCtx;
        MoveAnimation moveAnim;

        BattleDisplay_PopulateBattlerContext(setMoveAnimationData->battleSys, &setMoveAnimationData->moveAnim, &battlerSpriteCtx, setMoveAnimationData->battler);
        ov12_02238390(&battlerSpriteCtx, HEAP_ID_BATTLE);

        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(setMoveAnimationData->battleSys, NULL, &moveAnim, 1, 16, setMoveAnimationData->battler, setMoveAnimationData->battler, NULL);
        #else
        BattleController_SetMoveAnimation(setMoveAnimationData->battleSys, NULL, &moveAnim, 1, 16, setMoveAnimationData->battler, setMoveAnimationData->battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(setMoveAnimationData->battleSys, setMoveAnimationData->battlerData, setMoveAnimationData->battleAnimSys, &moveAnim);
        setMoveAnimationData->battlerData->isAlternateSprite = 1;
    }
        setMoveAnimationData->state++;
        break;
    case 10:
        BattleController_EmitClearCommand(setMoveAnimationData->battleSys, setMoveAnimationData->battler, setMoveAnimationData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    case 1:
    case 3:
    case 5:
    case 7:
    case 9:
        BattleAnimSystem_ExecuteScript(setMoveAnimationData->battleAnimSys);

        if (BattleAnimSystem_IsMoveActive(setMoveAnimationData->battleAnimSys) == FALSE) {
            BattleAnimSystem_FreeScriptData(setMoveAnimationData->battleAnimSys);
            setMoveAnimationData->state++;
        }
        break;
    }
}

static void Task_FlickerBattler(SysTask *task, void *data)
{
    FlickerBattlerData *flickerBattlerData = data;
    int hide;

    if (flickerBattlerData->counter == 0 && flickerBattlerData->delay == 0) {
        // Gen 5: battle.gif blinks the target once the move camera is back home (f693 -> f699),
        // not on the close-up. IsCameraAwayFromHome turns FALSE when the camera stalls.
        if (SIM_Battle3D_IsEnabled() && BattleGen5Cam_IsCameraAwayFromHome()) {
            return;
        }
        BattleStage_NotifyGen5Hit(flickerBattlerData->battler);
    }

    if (flickerBattlerData->counter < 6) {
        if (flickerBattlerData->delay == 0) {
            flickerBattlerData->delay = 2;
            flickerBattlerData->counter++;
            hide = PokemonSprite_GetAttribute(flickerBattlerData->monSprite, MON_SPRITE_HIDE);
            hide ^= 1;
            PokemonSprite_SetAttribute(flickerBattlerData->monSprite, MON_SPRITE_HIDE, hide);
        } else {
            flickerBattlerData->delay--;
        }
    } else {
        hide = FALSE;
        PokemonSprite_SetAttribute(flickerBattlerData->monSprite, MON_SPRITE_HIDE, hide);
        BattleController_EmitClearCommand(flickerBattlerData->battleSys, flickerBattlerData->battler, BATTLE_COMMAND_FLICKER_BATTLER);
        Heap_Free(data);
        SysTask_Done(task);
    }
}

static void Task_UpdateHPGauge(SysTask *task, void *data)
{
#ifdef SDK_PORT
    // fps60: the gauge advances one integer step per task execution.
    // Advance on alternate renders only (vblankCounter parity = per-logic
    // frame toggle in DoubleStep mode), so HP bars drain in the same real
    // time as at 30 Hz logic. Fast pacing intentionally uses every render.
    if (SIM_Config_prj_DoubleStep() && !SIM_Config_prj_BattleFastPacing() && (gSystem.vblankCounter & 1)) {
        return;
    }
#endif
    HealthBox *healthbox = data;
    int result;

    switch (healthbox->state) {
    case 0:
        HealthBox_CalcHP(healthbox, healthbox->damage);
        healthbox->state++;
    case 1: {
        // Fast pacing alone bounds this command's bar. Classic, link and
        // recorded battles keep their exact frames, Instant never starts the
        // task, and bag items call the classic draw for themselves.
        s32 step = 0;
#ifdef SDK_PORT
        if (SIM_Config_prj_BattleFastPacing()
            && (BattleSystem_GetBattleType(healthbox->battleSys) & BATTLE_TYPE_LINK) == FALSE
            && (BattleSystem_GetBattleStatusMask(healthbox->battleSys) & (BATTLE_STATUS_RECORDING | BATTLE_STATUS_RECORDED)) == FALSE) {
            step = HealthBox_FastHPGaugeStep(healthbox->maxHP, healthbox->damage);
        }
#endif
        result = Healthbox_DrawHPBarWithStep(healthbox, step);
        // The last advance of a knockout reaches zero a call before curHP
        // commits. Without this the HD card reads that zero as "no animation"
        // and shows the starting HP again for one frame. The finishing call
        // clears it, because curHP is the truth from there on.
        healthbox->fastHPGaugeActive = step > 0 && result != -1;
    }

        if (result == -1) {
            healthbox->state++;
        }
        break;
    default:
        BattleController_EmitClearCommand(healthbox->battleSys, healthbox->battler, healthbox->command);
        healthbox->task_10 = NULL;
        SysTask_Done(task);
        return;
    }
}

static void Task_UpdateExpGauge(SysTask *task, void *data)
{
#ifdef SDK_PORT
    if (SIM_Config_prj_DoubleStep() && !SIM_Config_prj_BattleFastPacing() && (gSystem.vblankCounter & 1)) {
        return;
    }
#endif
    HealthBox *healthbox = data;
    int result;

    switch (healthbox->state) {
    case 0:
        healthbox->expSoundTimer = 0;
        Sound_PlayEffect(SEQ_SE_DP_EXP_sseq);
        HealthBox_CalcExp(healthbox, healthbox->expReward);
        healthbox->state++;
    case 1:
        if (healthbox->expSoundTimer < 8) {
            healthbox->expSoundTimer++;
        }

        result = Healthbox_DrawExpBar(healthbox);

        if (result == -1) {
            if (healthbox->expSoundTimer >= 8) {
                Sound_StopEffect(SEQ_SE_DP_EXP_sseq, 0);
                healthbox->state = 100;
            } else {
                healthbox->state++;
            }
        }
        break;
    case 2:
        healthbox->expSoundTimer++;

        if (healthbox->expSoundTimer >= 8) {
            Sound_StopEffect(SEQ_SE_DP_EXP_sseq, 0);
            healthbox->state = 100;
        }
        break;
    default:
        BattleController_EmitClearCommand(healthbox->battleSys, healthbox->battler, healthbox->command);
        healthbox->task_10 = NULL;
        SysTask_Done(task);
        break;
    }
}

static void Task_PlayFaintingSequence(SysTask *task, void *data)
{
    FaintingSequenceData *faintingSequenceData = data;
    BattleAnimSystem *battleAnimSys = BattleSystem_GetBattleAnimSystem(faintingSequenceData->battleSys);
    int y;
    int height;

    switch (faintingSequenceData->state) {
    case 0:
        if (faintingSequenceData->isSubstitute) {
            MoveAnimation moveAnim;

            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(faintingSequenceData->battleSys, NULL, &moveAnim, 1, 15, faintingSequenceData->battler, faintingSequenceData->battler, NULL);
            #else
            BattleController_SetMoveAnimation(faintingSequenceData->battleSys, NULL, &moveAnim, 1, 15, faintingSequenceData->battler, faintingSequenceData->battler, 0);
            #endif
            BattleDisplay_PlayMoveAnimation(faintingSequenceData->battleSys, faintingSequenceData->battlerData, battleAnimSys, &moveAnim);
            faintingSequenceData->state++;
        } else {
            faintingSequenceData->state = 4;
        }
        break;
    case 2:
        BattlerSpriteContext battlerSpriteCtx;
        MoveAnimation moveAnim;

        BattleDisplay_PopulateBattlerContext(faintingSequenceData->battleSys, &faintingSequenceData->moveAnim, &battlerSpriteCtx, faintingSequenceData->battler);
        ov12_022382BC(&battlerSpriteCtx, HEAP_ID_BATTLE);

        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(faintingSequenceData->battleSys, NULL, &moveAnim, 1, 16, faintingSequenceData->battler, faintingSequenceData->battler, NULL);
        #else
        BattleController_SetMoveAnimation(faintingSequenceData->battleSys, NULL, &moveAnim, 1, 16, faintingSequenceData->battler, faintingSequenceData->battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(faintingSequenceData->battleSys, faintingSequenceData->battlerData, battleAnimSys, &moveAnim);
        faintingSequenceData->battlerData->isAlternateSprite = 0;
        faintingSequenceData->state++;
        break;
    case 1:
    case 3:
        BattleAnimSystem_ExecuteScript(battleAnimSys);

        if (BattleAnimSystem_IsMoveActive(battleAnimSys) == FALSE) {
            BattleAnimSystem_FreeScriptData(battleAnimSys);
            faintingSequenceData->state++;
        }
        break;
    case 4: {
        int pan;

        if (faintingSequenceData->face == FACE_FRONT) {
            pan = BATTLE_SOUND_PAN_RIGHT;
        } else {
            pan = BATTLE_SOUND_PAN_LEFT;
        }

        Species_PlayDelayedCry(BattleSystem_GetChatotCry(faintingSequenceData->battleSys, faintingSequenceData->battler),
            POKECRY_FAINT,
            faintingSequenceData->species,
            faintingSequenceData->form,
            pan,
            SOUND_VOLUME_MAX,
            faintingSequenceData->isTransformed,
            HEAP_ID_BATTLE,
            0);
        faintingSequenceData->state++;
    }
    case 5:
        if (Sound_IsPokemonCryPlaying() == FALSE) {
            faintingSequenceData->state++;
        }
        break;
    case 6:
        if (faintingSequenceData->face == FACE_FRONT) {
            Sound_PlayPannedEffect(SEQ_SE_DP_POKE_DEAD3_sseq, BATTLE_SOUND_PAN_RIGHT);
        } else {
            Sound_PlayPannedEffect(SEQ_SE_DP_POKE_DEAD3_sseq, BATTLE_SOUND_PAN_LEFT);
        }

        if (PokemonSprite_GetAttribute(faintingSequenceData->monSprite, MON_SPRITE_SHADOW_HEIGHT) > 0) {
            faintingSequenceData->state = 7;
        } else {
            faintingSequenceData->state = 8;
        }
        break;
    case 7:
        height = PokemonSprite_GetAttribute(faintingSequenceData->monSprite, MON_SPRITE_SHADOW_HEIGHT);
        height -= 8;

        if (height < 0) {
            height = 0;
        }

        PokemonSprite_SetAttribute(faintingSequenceData->monSprite, MON_SPRITE_SHADOW_HEIGHT, height);

        if (height) {
            break;
        }

        faintingSequenceData->state++;
    case 8:
        height = LoadPokemonSpriteYOffset(faintingSequenceData->species, faintingSequenceData->gender, faintingSequenceData->face, faintingSequenceData->form, faintingSequenceData->personality);
        height = MON_SPRITE_FRAME_HEIGHT - height;
        PokemonSprite_SetPartialDraw(faintingSequenceData->monSprite, 0, 0, MON_SPRITE_FRAME_WIDTH, height);
        faintingSequenceData->state++;
        break;
    case 9:
        y = PokemonSprite_GetAttribute(faintingSequenceData->monSprite, MON_SPRITE_Y_CENTER);
        y += 8;
        PokemonSprite_SetAttribute(faintingSequenceData->monSprite, MON_SPRITE_Y_CENTER, y);
        height = PokemonSprite_GetAttribute(faintingSequenceData->monSprite, MON_SPRITE_DRAW_HEIGHT);
        height -= 8;

        if (height < 0) {
            height = 0;
        }

        PokemonSprite_SetAttribute(faintingSequenceData->monSprite, MON_SPRITE_DRAW_HEIGHT, height);

        if (height == 0) {
            PokemonSprite_Delete(faintingSequenceData->monSprite);
            faintingSequenceData->state++;
        }
        break;
    case 10:
        BattleController_EmitClearCommand(faintingSequenceData->battleSys, faintingSequenceData->battler, faintingSequenceData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_FadeOut(SysTask *task, void *data)
{
    FadeOutData *fadeOutData = data;
    PaletteData *paletteData = BattleSystem_GetPaletteData(fadeOutData->battleSys);
    PokemonSpriteManager *monSpriteMan = BattleSystem_GetPokemonSpriteManager(fadeOutData->battleSys);

    switch (fadeOutData->state) {
    case 0:
        sub_02015738(BattleSystem_GetPaletteAnimator(fadeOutData->battleSys), 1);
        PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F | PLTTBUF_SUB_BG_F | PLTTBUF_MAIN_OBJ_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, 1, 0, 16, 0);
        PokemonSpriteManager_StartFadeAll(monSpriteMan, 0, 16, 0, 0);
        Sound_FadeOutBGM(0, 16);
        fadeOutData->state++;
    case 1:
        if (PaletteData_GetSelectedBuffersMask(paletteData) == 0) {
            fadeOutData->state++;
        }
        break;
    case 2:
        BattleController_EmitClearCommand(fadeOutData->battleSys, fadeOutData->battler, fadeOutData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_ToggleVanish(SysTask *task, void *data)
{
    ToggleVanishData *toggleVanishData = data;
    BattleAnimSystem *battleAnimSys = BattleSystem_GetBattleAnimSystem(toggleVanishData->battleSys);

    switch (toggleVanishData->state) {
    case 0:
        if (toggleVanishData->battlerData->monSprite) {
            PokemonSprite_SetAttribute(toggleVanishData->battlerData->monSprite, MON_SPRITE_HIDE, toggleVanishData->toggleHide);

            if (toggleVanishData->toggleHide == 1) {
                toggleVanishData->state = 0xFF;
            } else {
                toggleVanishData->state++;
            }
        } else {
            toggleVanishData->state = 0xFF;
        }
        break;
    case 1:
        if (toggleVanishData->isSubstitute && toggleVanishData->battlerData->isAlternateSprite == 0) {
            MoveAnimation moveAnim;

            #ifdef SDK_BUILD_ARM
            BattleController_SetMoveAnimation(toggleVanishData->battleSys, NULL, &moveAnim, 1, 15, toggleVanishData->battler, toggleVanishData->battler, NULL);
            #else
            BattleController_SetMoveAnimation(toggleVanishData->battleSys, NULL, &moveAnim, 1, 15, toggleVanishData->battler, toggleVanishData->battler, 0);
            #endif
            BattleDisplay_PlayMoveAnimation(toggleVanishData->battleSys, toggleVanishData->battlerData, battleAnimSys, &moveAnim);
            toggleVanishData->state++;
        } else {
            toggleVanishData->state = 0xFF;
        }
        break;
    case 3:
        BattlerSpriteContext battlerSpriteCtx;
        MoveAnimation moveAnim;

        BattleDisplay_PopulateBattlerContext(toggleVanishData->battleSys, &toggleVanishData->moveAnim, &battlerSpriteCtx, toggleVanishData->battler);
        ov12_02238390(&battlerSpriteCtx, HEAP_ID_BATTLE);

        #ifdef SDK_BUILD_ARM
        BattleController_SetMoveAnimation(toggleVanishData->battleSys, NULL, &moveAnim, 1, 16, toggleVanishData->battler, toggleVanishData->battler, NULL);
        #else
        BattleController_SetMoveAnimation(toggleVanishData->battleSys, NULL, &moveAnim, 1, 16, toggleVanishData->battler, toggleVanishData->battler, 0);
        #endif
        BattleDisplay_PlayMoveAnimation(toggleVanishData->battleSys, toggleVanishData->battlerData, battleAnimSys, &moveAnim);
        toggleVanishData->battlerData->isAlternateSprite = 1;
        toggleVanishData->state++;
        break;
    case 2:
    case 4:
        BattleAnimSystem_ExecuteScript(battleAnimSys);

        if (BattleAnimSystem_IsMoveActive(battleAnimSys) == FALSE) {
            BattleAnimSystem_FreeScriptData(battleAnimSys);
            toggleVanishData->state++;
        }
        break;
    default:
        BattleController_EmitClearCommand(toggleVanishData->battleSys, toggleVanishData->battler, toggleVanishData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_PlayLevelUpAnimation(SysTask *task, void *data)
{
    PlayLevelUpAnimationData *playLevelUpAnimationData = data;

    switch (playLevelUpAnimationData->state) {
    case 0:
        Healthbox_StartLevelUpFlash(playLevelUpAnimationData->healthbox, &playLevelUpAnimationData->flashComplete);
        Sound_PlayEffect(SEQ_SE_DP_EXPMAX_sseq);
        playLevelUpAnimationData->state++;
        break;
    case 1:
        if (playLevelUpAnimationData->flashComplete == 1) {
            BattleController_EmitClearCommand(playLevelUpAnimationData->battleSys, playLevelUpAnimationData->battler, playLevelUpAnimationData->command);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static void Task_WaitForBattleMessagePrint(SysTask *task, void *data)
{
    BattleMessageWaitTask *waitTask = data;

    if (BattleSystem_GetWaitDial(waitTask->battleSys)) {
        DestroyWaitDial(BattleSystem_GetWaitDial(waitTask->battleSys));
        BattleSystem_SetWaitDial(waitTask->battleSys, NULL);
    }

    if (Text_IsPrinterActive(waitTask->msgIdx) == FALSE) {
        if (sGen5MsgWaitTasks > 0) {
            sGen5MsgWaitTasks--;
        }
        BattleController_EmitClearCommand(waitTask->battleSys, waitTask->battler, waitTask->command);
        Heap_Free(data);
        SysTask_Done(task);
    }
}

static void Task_WaitForAlertMessagePrint(SysTask *task, void *data)
{
    AlertMsgData *alertMsgData = data;

    switch (alertMsgData->state) {
    case 0:
        if (Text_IsPrinterActive(alertMsgData->msgIdx) == FALSE) {
            alertMsgData->state++;
            alertMsgData->delay = 0;
        }
        break;
    case 1:
        if (++alertMsgData->delay == 40) {
            BattleController_EmitAlertMessageAck(alertMsgData->battleSys, alertMsgData->battler);
            BattleController_EmitClearCommand(alertMsgData->battleSys, alertMsgData->battler, alertMsgData->command);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static const u8 sTerrainFlashAnimIDs[] = {
    0x9,
    0x17,
    0x5,
    0x13,
    0xD,
    0x11,
    0xF,
    0x7,
    0x15,
    0xB,
    0x19,
    0xB,
    0xB,
    0xB,
    0xB,
    0xB,
    0xB,
    0x15,
    0xB,
    0xB,
    0xB,
    0xB,
    0xB,
    0xB
};

static const int sFadeTargets[] = {
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x0,
    0x0,
    0x0,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF,
    0x7FFF
};

static void SysTask_SetupUI(SysTask *task, void *data)
{
    UISetupTaskData *uiSetupTaskData = (UISetupTaskData *)data;
    BgConfig *bgConfig = BattleSystem_GetBgConfig(uiSetupTaskData->battleSys);
    PaletteData *paletteData = BattleSystem_GetPaletteData(uiSetupTaskData->battleSys);
    int terrain = BattleSystem_GetTerrain(uiSetupTaskData->battleSys);
    int fadeTarget = sFadeTargets[BattleSystem_GetBackground(uiSetupTaskData->battleSys)];

    uiSetupTaskData->frameCount++;

    switch (uiSetupTaskData->step) {
    case 0:
        ParticleEffectTemplate particleEffectTemplate;

        // Gen 5: no 2D terrain-flash particles (white radial streaks) over the scene reveal.
        // Don't create them at all: an object that is never started has an uninitialised
        // "running" flag, so waiting on it (step 2) could keep this task alive past the
        // end of the battle and touch the freed BattleSystem.
        uiSetupTaskData->noParticles = SIM_Battle3D_IsEnabled() ? TRUE : FALSE;

        if (uiSetupTaskData->noParticles) {
            uiSetupTaskData->animContext = NULL;
            uiSetupTaskData->animObjects[0] = NULL;
            uiSetupTaskData->animObjects[1] = NULL;
        } else {
            uiSetupTaskData->animContext = ov12_02237EFC(HEAP_ID_BATTLE, NULL);

            particleEffectTemplate.resourceID = sTerrainFlashAnimIDs[terrain];
            particleEffectTemplate.cameraProjection = 1;

            uiSetupTaskData->animObjects[0] = ov12_02237F38(uiSetupTaskData->animContext, &particleEffectTemplate);

            particleEffectTemplate.resourceID = sTerrainFlashAnimIDs[terrain] + 1;
            particleEffectTemplate.cameraProjection = 1;

            uiSetupTaskData->animObjects[1] = ov12_02237F38(uiSetupTaskData->animContext, &particleEffectTemplate);

            ov12_02238004(uiSetupTaskData->animObjects[0]);
        }
        Sound_PlayEffect(SEQ_SE_DP_PASA2_sseq);

        uiSetupTaskData->step = 1;
    case 1:
        if (uiSetupTaskData->frameCount == 10) {
            PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F, 0xF3FF, 0, 0, 16, fadeTarget);
            PaletteData_StartFade(paletteData, PLTTBUF_MAIN_OBJ_F, 0x3FFF, 0, 0, 16, fadeTarget);
        }

        if (uiSetupTaskData->frameCount >= 10 && uiSetupTaskData->fadeStep < 16) {
            u16 i, v7;
            u16 *buffer;

            uiSetupTaskData->fadeStep++;

            if (uiSetupTaskData->fadeStep > 16) {
                uiSetupTaskData->fadeStep = 16;
            }

            buffer = PaletteData_GetFadedBuffer(paletteData, 1);

            for (i = 0; i < 256; i++) {
                v7 = (0 + ((0x1F - 0) * uiSetupTaskData->fadeStep >> 4));
                buffer[i] = v7 | (v7 << 5) | (v7 << 10);
            }
        }

        if (uiSetupTaskData->frameCount == 20 && !uiSetupTaskData->noParticles) {
            ov12_02238004(uiSetupTaskData->animObjects[1]);
        }

        if (uiSetupTaskData->frameCount == 23) {
            Sound_PlayEffect(SEQ_SE_DP_PASA3_sseq);
        }

        if (uiSetupTaskData->frameCount == 28) {
            BattleDisplay_RestoreSavedPalettes(uiSetupTaskData->battleSys, paletteData);

            PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F, 0xF3FF, 0, 16, 0, fadeTarget);
            PaletteData_StartFade(paletteData, PLTTBUF_MAIN_OBJ_F, 0x3FFF, 0, 16, 0, fadeTarget);
            PaletteData_StartFade(paletteData, PLTTBUF_SUB_BG_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, 0, 16, 0, fadeTarget);
        }

        if (uiSetupTaskData->frameCount >= 50) {
            PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F, 0xC00, 0, 16, 0, 0);
            // Gen 5 created no particles: skip the wait/free in step 2
            uiSetupTaskData->step = uiSetupTaskData->noParticles ? 3 : uiSetupTaskData->step + 1;
        }
        break;
    case 2:
        if (ov12_0223802C(uiSetupTaskData->animObjects[1]) == 0) {
            ov12_02237F74(uiSetupTaskData->animContext);
            uiSetupTaskData->step++;
        }
        break;
    case 3:
        sub_02015738(BattleSystem_GetPaletteAnimator(uiSetupTaskData->battleSys), 0);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    case 4:
        ov12_02237F98(uiSetupTaskData->animContext);
        ov12_02237F74(uiSetupTaskData->animContext);
        uiSetupTaskData->step++;
    case 5:
        BattleDisplay_RestoreSavedPalettes(uiSetupTaskData->battleSys, paletteData);

        PaletteData_StartFade(paletteData, PLTTBUF_MAIN_BG_F, 0xFFFF, 0, 0, 0, 0x7FFF);
        PaletteData_StartFade(paletteData, PLTTBUF_MAIN_OBJ_F, 0x3FFF, 0, 0, 0, 0xFFFF);
        PaletteData_StartFade(paletteData, PLTTBUF_SUB_BG_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, 0, 0, 0, 0x7FFF);
        uiSetupTaskData->step = 3;
        break;
    }
}

static void Task_ForgetMove(SysTask *task, void *data)
{
    ForgetMoveData *forgetMoveData = data;
    PaletteData *paletteData = BattleSystem_GetPaletteData(forgetMoveData->battleSys);

    switch (forgetMoveData->state) {
    case 0:
        if (SIM_Wide_IsWideLayout()) {
            // The wide layout keeps the choice on the main screen: the
            // classic app below lives on the sub engine, and entering it
            // drops the battle to side-by-side to show that screen.
            forgetMoveData->wideScreen = BattleLearnMoveWide_Start(forgetMoveData->battleSys,
                forgetMoveData->battler, forgetMoveData->slot, forgetMoveData->move);
            forgetMoveData->state = 4;
            break;
        }
        PaletteData_StartFade(paletteData, PLTTBUF_SUB_BG_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, -8, 0, 16, 0);
        forgetMoveData->state++;
        break;
    case 4:
        if (BattleLearnMoveWide_IsDone(forgetMoveData->wideScreen)) {
            int result = BattleLearnMoveWide_Result(forgetMoveData->wideScreen);

            BattleController_EmitPartyMenuResult(forgetMoveData->battleSys, forgetMoveData->battler,
                result == 4 ? 0xFF : result + 1);
            BattleController_EmitClearCommand(forgetMoveData->battleSys, forgetMoveData->battler, forgetMoveData->command);

            BattleLearnMoveWide_Free(forgetMoveData->wideScreen);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    case 1:
        if (PaletteData_GetSelectedBuffersMask(paletteData) == 0) {
            BattleSystem_EnterSubMenu(forgetMoveData->battleSys);

            forgetMoveData->battlePartyCtx = Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattlePartyContext));
            forgetMoveData->battlePartyCtx->party = BattleSystem_GetParty(forgetMoveData->battleSys, forgetMoveData->battler);
            forgetMoveData->battlePartyCtx->battleSys = forgetMoveData->battleSys;
            forgetMoveData->battlePartyCtx->heapID = HEAP_ID_BATTLE;
            forgetMoveData->battlePartyCtx->selectedPartyIndex = forgetMoveData->slot;
            forgetMoveData->battlePartyCtx->moveToLearn = forgetMoveData->move;
            forgetMoveData->battlePartyCtx->battlePartyExited = 0;
            forgetMoveData->battlePartyCtx->doubleBattleFirstSelectedPartySlot = 0;
            forgetMoveData->battlePartyCtx->battlePartyMode = BATTLE_PARTY_MODE_LEARN_MOVE;
            forgetMoveData->battlePartyCtx->selectedBattleBagItem = 0;
            forgetMoveData->battlePartyCtx->battler = forgetMoveData->battler;
            forgetMoveData->battlePartyCtx->isCursorEnabled = 0;

            BattlePartyTask_Start(forgetMoveData->battlePartyCtx);
            forgetMoveData->state++;
        }
        break;
    case 2:
        if (forgetMoveData->battlePartyCtx->battlePartyExited) {
            BattleSystem_ExitSubMenu(forgetMoveData->battleSys);
            PaletteData_StartFade(paletteData, PLTTBUF_SUB_BG_F | PLTTBUF_SUB_OBJ_F, 0xFFFF, -8, 16, 0, 0);
            forgetMoveData->state++;
        }
        break;
    case 3:
        if (PaletteData_GetSelectedBuffersMask(paletteData) == 0) {
            if (forgetMoveData->battlePartyCtx->selectedMoveSlot == 4) {
                BattleController_EmitPartyMenuResult(forgetMoveData->battleSys, forgetMoveData->battler, 0xFF);
            } else {
                BattleController_EmitPartyMenuResult(forgetMoveData->battleSys, forgetMoveData->battler, forgetMoveData->battlePartyCtx->selectedMoveSlot + 1);
            }

            BattleController_EmitClearCommand(forgetMoveData->battleSys, forgetMoveData->battler, forgetMoveData->command);

            Heap_Free(forgetMoveData->battlePartyCtx);
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static void Task_SetMosaic(SysTask *task, void *data)
{
    SetMosaicData *setMosaicData = data;
    int intensity;

    switch (setMosaicData->state) {
    case 0:
        if (setMosaicData->counter == setMosaicData->wait) {
            setMosaicData->counter = 0;
            intensity = PokemonSprite_GetAttribute(setMosaicData->monSprite, MON_SPRITE_MOSAIC_INTENSITY);

            if (intensity > setMosaicData->intensity) {
                intensity--;
            } else if (intensity < setMosaicData->intensity) {
                intensity++;
            }

            PokemonSprite_SetAttribute(setMosaicData->monSprite, MON_SPRITE_MOSAIC_INTENSITY, intensity);

            if (intensity == setMosaicData->intensity) {
                setMosaicData->state++;
            }
        } else {
            setMosaicData->counter++;
        }
        break;
    case 1:
        BattleController_EmitClearCommand(setMosaicData->battleSys, setMosaicData->battler, setMosaicData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_ShowPartyGauge(SysTask *task, void *data)
{
    PartyGaugeTask *gaugeTask = (PartyGaugeTask *)data;
    enum PartyGaugeSide side;

    if (BattleSystem_GetBattlerSide(gaugeTask->battleSys, gaugeTask->battler) == BATTLER_US) {
        side = PARTY_GAUGE_OURS;
    } else {
        side = PARTY_GAUGE_THEIRS;
    }

    if (gaugeTask->gen5Deferred) {
        // The script goes on at once; the tray slides in when the camera pans to the player
        if (!gaugeTask->gen5Cleared) {
            BattleController_EmitClearCommand(gaugeTask->battleSys, gaugeTask->battler, gaugeTask->command);
            gaugeTask->gen5Cleared = TRUE;
        }
        if (!BattleGen5Cam_IsPlayerTrayCue()) {
            return;
        }
        gaugeTask->gen5Deferred = FALSE;
    }

    switch (gaugeTask->state) {
    case 0: {
        enum ShowPartyGaugeType showType;
        enum PartyGaugePosition gaugePosition;

        if (gaugeTask->midBattle == FALSE) {
            showType = SHOW_PARTY_GAUGE_BATTLE_START;
            gaugePosition = PARTY_GAUGE_POSITION_MIDDLE;
        } else {
            showType = SHOW_PARTY_GAUGE_MID_BATTLE;

            switch (gaugeTask->battlerType) {
            case 3:
                gaugePosition = PARTY_GAUGE_POSITION_HIGH;
                break;
            case 5:
                gaugePosition = PARTY_GAUGE_POSITION_LOW;
                break;
            default:
                gaugePosition = PARTY_GAUGE_POSITION_MIDDLE;
                break;
            }
        }

        PartyGauge *gauge = PartyGauge_Show(gaugeTask->status, side, showType, gaugePosition, BattleSystem_GetSpriteSystem(gaugeTask->battleSys), BattleSystem_GetSpriteManager(gaugeTask->battleSys));
        BattleSystem_SetPartyGauge(gaugeTask->battleSys, side, gauge);
    }
        gaugeTask->state++;
        break;
    case 1:
        if (PartyGauge_ShowIsDone(BattleSystem_GetPartyGauge(gaugeTask->battleSys, side)) == TRUE) {
            gaugeTask->state++;
        }
        break;
    default:
        if (!gaugeTask->gen5Cleared) {
            BattleController_EmitClearCommand(gaugeTask->battleSys, gaugeTask->battler, gaugeTask->command);
        }
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_HidePartyGauge(SysTask *task, void *data)
{
    PartyGaugeTask *gaugeTask = (PartyGaugeTask *)data;
    enum PartyGaugeSide side;
    enum HideArrowType hideArrowType;
    enum HidePartyGaugeType hideGaugeType;

    if (BattleSystem_GetBattlerSide(gaugeTask->battleSys, gaugeTask->battler) == BATTLER_US) {
        side = PARTY_GAUGE_OURS;
    } else {
        side = PARTY_GAUGE_THEIRS;
    }

    PartyGauge *gauge = BattleSystem_GetPartyGauge(gaugeTask->battleSys, side);

    // Gen 5: the battle-start tray slides out once the send-out message has printed (f248 /
    // f364), and never before its (deferred) slide-in has finished
    if (gaugeTask->state == 0 && gaugeTask->midBattle == FALSE && SIM_Battle3D_IsEnabled()
        && gaugeTask->gen5Frames < GEN5_MSG_WAIT_MAX_FRAMES) {
        gaugeTask->gen5Frames++;
        if (gaugeTask->gen5Frames < 2 || Gen5MessagePrinting() || gauge == NULL || PartyGauge_ShowIsDone(gauge) != TRUE) {
            return;
        }
    }

    if (gauge == NULL) {
        BattleController_EmitClearCommand(gaugeTask->battleSys, gaugeTask->battler, gaugeTask->command);
        Heap_Free(data);
        SysTask_Done(task);
        return;
    }

    switch (gaugeTask->state) {
    case 0:
        if (gaugeTask->midBattle == FALSE) {
            hideArrowType = HIDE_ARROW_FADE_AND_SCROLL;
            hideGaugeType = HIDE_PARTY_GAUGE_BATTLE_START;
        } else {
            hideArrowType = HIDE_ARROW_FADE_IN_PLACE;
            hideGaugeType = HIDE_PARTY_GAUGE_MID_BATTLE;
        }

        PartyGauge_Hide(gauge, hideArrowType, hideGaugeType);
        gaugeTask->state++;
        break;
    case 1:
        if (PartyGauge_HideIsDone(gauge) == TRUE) {
            PartyGauge_Free(gauge);
            BattleSystem_SetPartyGauge(gaugeTask->battleSys, side, NULL);
            gaugeTask->state++;
        }
        break;
    default:
        BattleController_EmitClearCommand(gaugeTask->battleSys, gaugeTask->battler, gaugeTask->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

// The Mega Evolution sequence dims and flashes the scene through the brightness blend. BG0 (the 3D layer holding the
// Pokemon sprites and particles) and BG1 (the message window) are left out of the 1st target, so the evolving
// Pokemon stays pure white and the message stays readable; the other battlers are dimmed through their palettes
// instead. The 3D battle stage on BG0 takes the same brightness through BattleStage_SetBrightness (its fog), so it
// dims and flashes with the backdrop. The 2nd targets must stay set: translucent 3D pixels (such as a Totem aura)
// only alpha-blend with 2nd-target layers, and without any they are drawn fully opaque.
#define AFFINE_PULSE_BRIGHTNESS_PLANES (BATTLE_BG_BLENDMASK_BASE | BATTLE_BG_BLENDMASK_EFFECT | GX_BLEND_PLANEMASK_OBJ | GX_BLEND_PLANEMASK_BD)
#define AFFINE_PULSE_BLEND_2ND_PLANES  (BATTLE_BG_BLENDMASK_ALL | GX_BLEND_PLANEMASK_OBJ | GX_BLEND_PLANEMASK_BD)

#define AFFINE_PULSE_DIM 8

// Charge timeline, in frames from the charge cue. The Pokemon stays visible inside the orb, glowing whiter and
// shrinking slightly, until the orb's fill has gone opaque; then it is hidden and the new form's sprite swapped in.
#define AFFINE_PULSE_CHARGE_SQUEEZE     6
#define AFFINE_PULSE_CHARGE_SQUEEZE_END 26
#define AFFINE_PULSE_CHARGE_WHITEN      26
#define AFFINE_PULSE_CHARGE_HIDE        30
#define AFFINE_PULSE_CHARGE_SWAP        31
// Where the burst lands when there is no cue to follow (animations off). Matches the Delay in mega_evolution.s.
#define AFFINE_PULSE_CHARGE_LENGTH      36

// How long to wait for a cue before going ahead without it, in case the animation never sends one
#define AFFINE_PULSE_CHARGE_CUE_TIMEOUT 60
#define AFFINE_PULSE_BURST_CUE_TIMEOUT  (AFFINE_PULSE_CHARGE_LENGTH + 30)

#define AFFINE_PULSE_REVEAL_CRY    3
#define AFFINE_PULSE_REVEAL_UNFADE 4

enum AffinePulseState {
    AFFINE_PULSE_STATE_WAIT_CHARGE = 0,
    AFFINE_PULSE_STATE_CHARGE,
    AFFINE_PULSE_STATE_REVEAL,
};

// Reveal scale per tick: the new form bursts out of the orb a little smaller than normal, overshoots to 1.25x, then
// makes a damped settle onto 1.0x.
static const u16 sAffinePulseRevealScale[] = {
    0x0B0, 0x0E0, 0x108, 0x128, 0x13C, 0x144, 0x140, 0x134,
    0x122, 0x110, 0x100, 0x0F6, 0x0F2, 0x0F4, 0x0F9, 0x0FE,
    0x102, 0x103, 0x102, 0x100
};

// Reveal scene brightness per tick: a short white flash that clears quickly, so the still-white Pokemon stands out
// against the scene while it grows.
static const s8 sAffinePulseRevealFlash[] = {
    6, 14, 16, 14, 11, 9, 7, 5, 4, 3, 2, 1
};

// Set by the Mega Evolution animation (Func_MegaEvolutionCue) as it reaches each step, so the sprite follows the
// particles however long they took to load
static u8 sMegaEvolutionCue = MEGA_EVOLUTION_CUE_NONE;

void BattleDisplay_SetMegaEvolutionCue(int cue)
{
    sMegaEvolutionCue = cue;
}

// --- Mega Evolution cinematic (mega-cine) ---
// The AffinePulse task is the cinematic's clock: it already owns the sprite
// (white silhouette, form swap, reveal scale, cry). The beats below layer the
// PostFX API (docs/postfx.md) on top, timed to the charge/reveal states.
// Beats: trigger (letterbox + violet vignette, camera is in mega_evolution.s),
// resonance (chroma + glow as the stone answers), burst (shockwave + shake),
// reveal (glow as the emblem particles blaze), title (bars retract while the
// "Mega Evolved!" message and the healthbox Mega icon land). A/B after the
// first beat skips to the burst. MegaCinematicShort halves the charge.
static int MegaCine_Scale(AffinePulseTaskData *data)
{
    return data->cineShort ? 1 : 2;
}

static void MegaCine_Center(AffinePulseTaskData *data, int *x, int *y)
{
    // Combined-display pixels (top screen): measured from captured frames.
    *x = data->isEnemy ? 178 : 74;
    *y = data->isEnemy ? 64 : 112;
}

// Slide every healthbox off-stage for the cinematic, and back at the title.
// The message textbox rides BG1: hide that plane with the stage and restore
// it on return, so no empty window shows inside the letterbox.
static void MegaCine_RestoreTextbox(AffinePulseTaskData *data)
{
    // BG1 comes back only when the task ends (the title line is about to
    // print); restoring it at the title beat would reshow the setup line
    // that is still sitting in the box.
    if (data->textboxHidden) {
        GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG1, TRUE);
        data->textboxHidden = FALSE;
    }
}

static void MegaCine_ScrollHealthboxes(AffinePulseTaskData *data, BOOL out)
{
    // Scroll IN teleports the box out first if it is already home: only
    // scroll in when the stage was actually cleared, and out only once.
    if ((out && data->stageCleared) || (!out && !data->stageCleared)) {
        return;
    }

    for (int i = 0; i < BattleSystem_GetMaxBattlers(data->battleSys); i++) {
        BattlerData *battlerData = BattleSystem_GetBattlerData(data->battleSys, i);

        if (battlerData != NULL && battlerData->healthbox.mainSprite != NULL) {
            HealthBox_Scroll(&battlerData->healthbox, out ? HEALTHBOX_SCROLL_OUT : HEALTHBOX_SCROLL_IN);
        }
    }

    data->stageCleared = out ? TRUE : FALSE;
}

static void MegaCine_ChargeStart(AffinePulseTaskData *data)
{
    int cx, cy;
    MegaCine_Center(data, &cx, &cy);
    PostFX_SetRegion(1); // battle (top) screen only; the touch screen stays clean
    PostFX_Vignette(0.07f, 0.01f, 0.19f, 0.62f, data->cineShort ? 110 : 240);
    PostFX_ZoomBlur(cx, cy, 0.16f, 40 * MegaCine_Scale(data));
    PostFX_Glow(0.28f, 50 * MegaCine_Scale(data));
    MegaCine_ScrollHealthboxes(data, TRUE);
    GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG1, FALSE);
    data->textboxHidden = TRUE;
    // Wipe the setup line from the box while the plane is hidden, so the
    // restored box is blank until the title line prints into it.
    {
        Window *msgWindow = BattleSystem_GetWindow(data->battleSys, 0);

        if (msgWindow != NULL && !BattleGen5Dialogue_ShouldSuppressWindow(msgWindow)) {
            Window_FillTilemap(msgWindow, 0xFF);
            Window_ScheduleCopyToVRAM(msgWindow);
        }
    }
}

// Key Stone cut-in, driven per task tick: the strip sweeps in over the
// first part of the charge, holds its beam on the battler, then leaves.
static void MegaCine_CutIn(AffinePulseTaskData *data)
{
    int cx, cy;
    int start = 4;
    int end = data->cineShort ? 30 : 52;
    float progress, alpha;

    if (data->state != AFFINE_PULSE_STATE_CHARGE || data->cineFrame < start || data->cineFrame > end + 8) {
        return;
    }

    MegaCine_Center(data, &cx, &cy);
    progress = (float)(data->cineFrame - start) / (float)(end - start);
    if (progress > 1.0f) {
        progress = 1.0f;
    }
    alpha = 1.0f;
    if (data->cineFrame < start + 6) {
        alpha = (float)(data->cineFrame - start) / 6.0f;
    } else if (data->cineFrame > end) {
        alpha = 1.0f - (float)(data->cineFrame - end) / 8.0f;
    }
    PostFX_CutIn(progress, alpha, cx, cy);
}

// Title card band, driven per task tick during the reveal's title beat.
static void MegaCine_TitleCard(AffinePulseTaskData *data)
{
    int start = 21; // == NELEMS(sAffinePulseRevealScale) + 2, kept in step below
    int end = start + 38;
    float progress, alpha;

    if (data->state != AFFINE_PULSE_STATE_REVEAL || data->frame < start || data->frame > end) {
        return;
    }

    progress = (float)(data->frame - start) / (float)(end - start);
    alpha = 1.0f;
    if (data->frame < start + 6) {
        alpha = (float)(data->frame - start) / 6.0f;
    } else if (data->frame > end - 8) {
        alpha = (float)(end - data->frame) / 8.0f;
    }
    PostFX_TitleCard(progress, alpha);
}

static void MegaCine_Resonance(AffinePulseTaskData *data)
{
    int cx, cy;
    MegaCine_Center(data, &cx, &cy);
    PostFX_ChromaticAberration(0.30f, 36);
    PostFX_Glow(0.50f, 44);
    PostFX_ZoomBlur(cx, cy, 0.22f, 30);
}

static void MegaCine_Burst(AffinePulseTaskData *data)
{
    int cx, cy;
    MegaCine_Center(data, &cx, &cy);
    // fx_particles hook: dense bright sparkles over the emblem particles.
    FxParticles_SetMegaBurst();
    PostFX_Shockwave(cx, cy, 0.90f, 26);
    PostFX_Shake(0.85f, 16);
    PostFX_ChromaticAberration(0.80f, 20);
    PostFX_Glow(0.75f, 28);
    PostFX_ZoomBlur(cx, cy, 0.32f, 18);
}

// Letterbox, driven every task tick: slides in over the trigger, holds
// through the burst, retracts over the title beat.
static void MegaCine_Letterbox(AffinePulseTaskData *data)
{
    float amount = 0.0f;

    if (data->state == AFFINE_PULSE_STATE_CHARGE) {
        int in = data->cineFrame < 18 ? data->cineFrame : 18;
        amount = 0.14f * (float)in / 18.0f;
    } else if (data->state == AFFINE_PULSE_STATE_REVEAL) {
        if (data->frame < 30) {
            amount = 0.14f;
        } else if (data->frame < 56) {
            amount = 0.14f * (1.0f - (float)(data->frame - 30) / 26.0f);
        }
    }

    PostFX_Letterbox(amount, 2);
}

static BOOL MegaCine_SkipPressed(AffinePulseTaskData *data)
{
    // Skippable with A/B after the first beat (the letterbox slide-in).
    return data->cineFrame > 20 && (gSystem.pressedKeys & (PAD_BUTTON_A | PAD_BUTTON_B));
}

static void AffinePulse_SetBrightness(int brightness)
{
    G2_SetBlendBrightnessExt(AFFINE_PULSE_BRIGHTNESS_PLANES, AFFINE_PULSE_BLEND_2ND_PLANES, 8, 8, brightness);
    BattleStage_SetBrightness(brightness);
}

// Panned towards the battler's side, like BattleController_EmitPlaySound
static void AffinePulse_PlaySound(AffinePulseTaskData *data, u16 seqID)
{
    Sound_PlayPannedEffect(seqID, data->isEnemy ? 117 : -117);
}

static void AffinePulse_SetScale(AffinePulseTaskData *data, int scale)
{
    // Scaling happens around the sprite's center. While the sprite is larger than normal, shift it up so that the
    // growth goes mostly upward instead of sinking into the ground or the message window.
    int anchor = data->isEnemy ? 10 : 24;
    int yOffset = data->baseYOffset;

    if (scale > 0x100) {
        yOffset -= ((scale - 0x100) * anchor) >> 8;
    }

    PokemonSprite_SetAttribute(data->sprite, MON_SPRITE_SCALE_X, scale);
    PokemonSprite_SetAttribute(data->sprite, MON_SPRITE_SCALE_Y, scale);
    PokemonSprite_SetAttribute(data->sprite, MON_SPRITE_Y_OFFSET, yOffset);
}

static PokemonSprite *AffinePulse_OtherSprite(AffinePulseTaskData *data, int battler)
{
    PokemonSprite *sprite;

    if (battler == data->battler) {
        return NULL;
    }

    sprite = BattleSystem_GetBattlerData(data->battleSys, battler)->monSprite;

    if (sprite == NULL || sprite == data->sprite || PokemonSprite_IsActive(sprite) == FALSE) {
        return NULL;
    }

    return sprite;
}

static void AffinePulse_FadeOthers(AffinePulseTaskData *data, int initAlpha, int targetAlpha, int color)
{
    for (int i = 0; i < BattleSystem_GetMaxBattlers(data->battleSys); i++) {
        PokemonSprite *sprite = AffinePulse_OtherSprite(data, i);

        if (sprite != NULL) {
            PokemonSprite_StartFade(sprite, initAlpha, targetAlpha, 0, color);
        }
    }
}

static BOOL AffinePulse_OthersFading(AffinePulseTaskData *data)
{
    for (int i = 0; i < BattleSystem_GetMaxBattlers(data->battleSys); i++) {
        PokemonSprite *sprite = AffinePulse_OtherSprite(data, i);

        if (sprite != NULL && PokemonSprite_IsFadeActive(sprite)) {
            return TRUE;
        }
    }

    return FALSE;
}

static void AffinePulse_ClearOthers(AffinePulseTaskData *data)
{
    for (int i = 0; i < BattleSystem_GetMaxBattlers(data->battleSys); i++) {
        PokemonSprite *sprite = AffinePulse_OtherSprite(data, i);

        if (sprite != NULL) {
            PokemonSprite_ClearFade(sprite);
        }
    }
}

// Charge: the scene dims while the orb forms around the battler, which glows white and shrinks a little inside it.
// Once the orb has gone opaque the battler is hidden and the new form's sprite is loaded behind it. Returns TRUE when
// it is time to burst.
static BOOL AffinePulse_Charge(AffinePulseTaskData *data)
{
    PokemonSprite *sprite = data->sprite;
    int scale = MegaCine_Scale(data);
    int t = data->frame;
    int squeezeStart = AFFINE_PULSE_CHARGE_SQUEEZE * scale;
    int squeezeEnd = AFFINE_PULSE_CHARGE_SQUEEZE_END * scale;
    int whitenT = AFFINE_PULSE_CHARGE_WHITEN * scale;
    int hideT = AFFINE_PULSE_CHARGE_HIDE * scale;
    int swapT = AFFINE_PULSE_CHARGE_SWAP * scale;

    data->cineFrame++;

    if (t == 0) {
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_HIDE, FALSE);
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_MOSAIC_INTENSITY, 0);
        PokemonSprite_StartFade(sprite, 0, 12, 1, RGB(31, 31, 31));
        AffinePulse_FadeOthers(data, 0, AFFINE_PULSE_DIM, RGB(0, 0, 0));
        AffinePulse_PlaySound(data, SEQ_SE_DP_DENSI06_sseq); // vanilla electronic charge SE (dazzling's SEQ_SE_MEGA_CHARGE dropped)
        MegaCine_ChargeStart(data);
    }

    // Skip (A/B after the first beat): swap under the orb and burst now.
    if (MegaCine_SkipPressed(data)) {
        if (!data->formSwapped) {
            BattleDisplay_ReloadFormSprite(data->battleSys, data->battlerData, data->species, data->gender, data->isShiny, data->form, data->personality);
            data->baseYOffset = PokemonSprite_GetAttribute(sprite, MON_SPRITE_Y_OFFSET);
            data->formSwapped = TRUE;
        }
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_HIDE, TRUE);
        return TRUE;
    }

    AffinePulse_SetBrightness(-(t + 1 < AFFINE_PULSE_DIM ? t + 1 : AFFINE_PULSE_DIM));

    if (t >= squeezeStart && t <= squeezeEnd) {
        // Ease out: shrink steadily, slowing as it reaches 7/8 size.
        int p = squeezeEnd - t;
        int n = squeezeEnd - squeezeStart;
        int squeeze = 0xE0 + (0x20 * p * p) / (n * n);

        PokemonSprite_SetAttribute(sprite, MON_SPRITE_SCALE_X, squeeze);
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_SCALE_Y, squeeze);
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_Y_OFFSET, data->baseYOffset + ((0x100 - squeeze) * 6 >> 8));
    }

    if (t == whitenT) {
        PokemonSprite_StartFade(sprite, 12, 16, 0, RGB(31, 31, 31));
        MegaCine_Resonance(data);
    } else if (t == hideT) {
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_HIDE, TRUE);
    } else if (t == swapT) {
        BattleDisplay_ReloadFormSprite(data->battleSys, data->battlerData, data->species, data->gender, data->isShiny, data->form, data->personality);
        // The new form can sit at a different height; the reveal scales around its own resting position.
        data->baseYOffset = PokemonSprite_GetAttribute(sprite, MON_SPRITE_Y_OFFSET);
        data->formSwapped = TRUE;
    }

    if (t > swapT) {
        if (BattleSystem_AreAnimationsOn(data->battleSys) == FALSE) {
            return t >= AFFINE_PULSE_CHARGE_LENGTH * scale;
        }

        if (sMegaEvolutionCue == MEGA_EVOLUTION_CUE_BURST || t >= (AFFINE_PULSE_CHARGE_LENGTH + 30) * scale) {
            return TRUE;
        }
    }

    if (data->frame < 0xFF) {
        data->frame++;
    }

    return FALSE;
}

// Reveal: a white flash, the new sprite bursts out of the orb and eases back to its normal size and colors while the
// scene brightness returns to normal. Blending is fully reset at the end.
static BOOL AffinePulse_Reveal(AffinePulseTaskData *data)
{
    PokemonSprite *sprite = data->sprite;
    int t = data->frame;
    int last = NELEMS(sAffinePulseRevealScale) - 1;

    data->cineFrame++;

    if (t == 0) {
        PokemonSprite_StartFade(sprite, 16, 16, 0, RGB(31, 31, 31));
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_HIDE, FALSE);
        AffinePulse_FadeOthers(data, 12, 0, RGB(31, 31, 31));
        AffinePulse_PlaySound(data, SEQ_SE_DP_KIRAKIRA2_sseq); // vanilla sparkle SE (dazzling's SEQ_SE_MEGA_BURST dropped)
        MegaCine_Burst(data);
        // The name is redrawn with the Mega symbol in front of it.
        HealthBox_DrawInfo(&data->battlerData->healthbox, data->battlerData->healthbox.curHP, HEALTHBOX_INFO_NAME);
    } else if (t == last + 2) {
        // Title beat: healthboxes slide back as the title band sweeps, and
        // the Mega icon in the name gets a short rainbow glow.
        MegaCine_ScrollHealthboxes(data, FALSE);
        PostFX_GlowAt(data->isEnemy ? 12 : 172, data->isEnemy ? 27 : 136, 0.8f, 70);
    } else if (t == last + 6) {
        // Title beat: the emblem particles (mega_evolution.s emitters 14-16)
        // blaze behind the new form while the bars retract.
        PostFX_Glow(0.35f, 30);
    } else if (MegaCine_SkipPressed(data) && t > 6) {
        AffinePulse_SetScale(data, 0x100);
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_HIDE, FALSE);
        PokemonSprite_ClearFade(sprite);
        AffinePulse_ClearOthers(data);
        MegaCine_ScrollHealthboxes(data, FALSE);
        MegaCine_RestoreTextbox(data);
        G2_BlendNone();
        BattleStage_SetBrightness(0);
        PostFX_Clear();
        return TRUE;
    } else if (t == AFFINE_PULSE_REVEAL_CRY) {
        Sound_PlayPokemonCry(data->species, data->form);
    } else if (t == AFFINE_PULSE_REVEAL_UNFADE) {
        PokemonSprite_StartFade(sprite, 16, 0, 0, RGB(31, 31, 31));
    }

    if (t <= last) {
        AffinePulse_SetBrightness(t < NELEMS(sAffinePulseRevealFlash) ? sAffinePulseRevealFlash[t] : 0);
        AffinePulse_SetScale(data, sAffinePulseRevealScale[t]);
    } else if (t > last + 36 && PokemonSprite_IsFadeActive(sprite) == FALSE && AffinePulse_OthersFading(data) == FALSE) {
        // Hold the title beat (band + healthbox return) before finishing.
        AffinePulse_SetScale(data, 0x100);
        PokemonSprite_SetAttribute(sprite, MON_SPRITE_HIDE, FALSE);
        PokemonSprite_ClearFade(sprite);
        AffinePulse_ClearOthers(data);
        MegaCine_ScrollHealthboxes(data, FALSE);
        MegaCine_RestoreTextbox(data);
        G2_BlendNone();
        BattleStage_SetBrightness(0);
        PostFX_Clear();
        return TRUE;
    }

    if (data->frame < 0xFF) {
        data->frame++;
    }

    return FALSE;
}

// The reverse angle sees BG3 beyond the edge of the 3D field. The normal
// snapshot has both flat platforms baked into it by BattleSystem_BakeSpritesToBackground.
// Use the original scenery for the orbit and keep the snapshot intact for moves.
static void MegaCine_SetReverseBackdrop(BattleSystem *battleSys, BOOL reverse)
{
    u8 *snapshot = BattleSystem_GetBgTileSnapshot(battleSys);
    BgConfig *bgConfig = BattleSystem_GetBgConfig(battleSys);

    if (snapshot == NULL) {
        return;
    }
    if (reverse) {
        Graphics_LoadTilesToBgLayer(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG, 3 + BattleSystem_GetBackground(battleSys),
            bgConfig, BG_LAYER_MAIN_3, 0, 0, TRUE, HEAP_ID_BATTLE);
    } else {
        Bg_LoadTiles(bgConfig, BG_LAYER_MAIN_3, snapshot, 0x10000, 0);
    }
}

// The wide scene has one clock for both faces, the camera and the shell.
// Keep the legacy SPA path independent for the original two-screen layout.
static BOOL MegaCine_Gen5(AffinePulseTaskData *data)
{
    const int entry = data->isEnemy ? 12 : 54;
    const int burst = entry + 133;
    const int homeStart = entry + 277;
    const int end = homeStart + (data->isEnemy ? 20 : 54);
    const int step = data->cineShort ? 2 : 1;
    int frame = data->cineFrame;
    int x = 128, y = 100, top = 45, ground = 155;
    int sx = data->isEnemy ? 270 : -14, sy = 28;

    if (frame == 0) {
        if (!data->isEnemy) {
            MegaCine_SetReverseBackdrop(data->battleSys, TRUE);
        }
        BattleTextbox_HideStrip();
        PokemonSprite_SetAttribute(data->sprite, MON_SPRITE_HIDE, FALSE);
        PokemonSprite_SetAttribute(data->sprite, MON_SPRITE_MOSAIC_INTENSITY, 0);
    }
    if (MegaCine_SkipPressed(data)) {
        // Show the opaque shell before the early swap and keep the exit
        // turn even when the player skips the emblem.
        if (frame < burst - 6) {
            frame = burst - 6;
        } else if (frame > burst + 8 && frame < homeStart) {
            frame = homeStart;
        }
    }
    BattleGen5Cam_SetMegaShot(data->battler, frame, burst, homeStart, end);
    BattleGen5Cam_GetMegaAnchor(data->battler, &x, &y, &top, &ground);
    BattleGen5Cam_GetMegaHand(data->battler, &sx, &sy);
    MegaCinematic_Draw(frame - entry, x, y, top, ground, sx, sy);
    if (frame >= entry && frame < entry + step) {
        AffinePulse_PlaySound(data, SEQ_SE_DP_DENSI06_sseq);
    }
    if (!data->formSwapped && frame >= entry + 89) {
        BattleDisplay_ReloadFormSprite(data->battleSys, data->battlerData, data->species, data->gender,
            data->isShiny, data->form, data->personality);
        data->formSwapped = TRUE;
        HealthBox_DrawInfo(&data->battlerData->healthbox, data->battlerData->healthbox.curHP, HEALTHBOX_INFO_NAME);
    }
    if (frame >= burst && frame < burst + step) {
        AffinePulse_PlaySound(data, SEQ_SE_DP_KIRAKIRA2_sseq);
        PostFX_Shake(0.36f, 10 / step);
    }
    if (frame >= burst + 30 && frame < burst + 30 + step) {
        Sound_PlayPokemonCry(data->species, data->form);
    }
    if (frame >= end) {
        if (!data->isEnemy) {
            MegaCine_SetReverseBackdrop(data->battleSys, FALSE);
        }
        BattleGen5Cam_SetMegaShot(-1, 0, 0, 0, 0);
        MegaCinematic_Clear();
        return TRUE;
    }
    data->cineFrame = frame + step;
    return FALSE;
}

// The classic renderer still runs the SPA script alongside AffinePulse.
static BOOL MegaCine_Classic(AffinePulseTaskData *data)
{
    BOOL done = FALSE;

    switch (data->state) {
    case AFFINE_PULSE_STATE_WAIT_CHARGE:
        if (BattleSystem_AreAnimationsOn(data->battleSys) == FALSE
            || sMegaEvolutionCue != MEGA_EVOLUTION_CUE_NONE
            || ++data->frame >= AFFINE_PULSE_CHARGE_CUE_TIMEOUT) {
            data->frame = 0;
            data->state = AFFINE_PULSE_STATE_CHARGE;
            AffinePulse_Charge(data);
        }
        break;
    case AFFINE_PULSE_STATE_CHARGE:
        if (AffinePulse_Charge(data)) {
            data->frame = 0;
            data->state = AFFINE_PULSE_STATE_REVEAL;
            done = AffinePulse_Reveal(data);
        }
        break;
    case AFFINE_PULSE_STATE_REVEAL:
        done = AffinePulse_Reveal(data);
        break;
    }

    // The letterbox is driven from here so it also runs while waiting for the cue.
    if (data->state != AFFINE_PULSE_STATE_WAIT_CHARGE) {
        MegaCine_Letterbox(data);
        MegaCine_CutIn(data);
        MegaCine_TitleCard(data);
    }

    return done;
}

static void AffinePulseTask(SysTask *task, void *taskData)
{
    AffinePulseTaskData *data = taskData;
    BOOL done = data->gen5Shot ? MegaCine_Gen5(data) : MegaCine_Classic(data);

    if (done) {
        // The reveal has already reset it; make sure the stage never stays dimmed after the task
        BattleStage_SetBrightness(0);
        MegaCine_ScrollHealthboxes(data, FALSE);
        MegaCine_RestoreTextbox(data);
        PostFX_Clear();
        sMegaEvolutionCue = MEGA_EVOLUTION_CUE_NONE;
        BattleController_EmitClearCommand(data->battleSys, data->battler, data->command);
        Heap_Free(data);
        SysTask_Done(task);
    }
}


static void Task_SpriteToOAM(SysTask *task, void *data)
{
    SpriteToOAMData *spriteToOAMData = data;

    switch (spriteToOAMData->state) {
    case 0:
        GF_ASSERT(spriteToOAMData->battlerData->btlMonObjData == NULL);
        if (!SIM_Battle3D_IsEnabled()) {
            spriteToOAMData->battlerData->btlMonObjData = BattleMonOBJData_New(spriteToOAMData->battleSys, HEAP_ID_BATTLE, spriteToOAMData->battler);
        }
        spriteToOAMData->state++;
        break;
    default:
        BattleController_EmitClearCommand(spriteToOAMData->battleSys, spriteToOAMData->battler, spriteToOAMData->command);
        Heap_Free(data);
        SysTask_Done(task);
        break;
    }
}

static void Task_OAMToSprite(SysTask *task, void *data)
{
    OAMToSpriteData *oamToSpriteData = data;

    // Gen 5 mode never allocated the OAM copy (SpriteToOAM); don't re-check the live gate here,
    // which can flip if the layout changes between the two commands.
    if (oamToSpriteData->battlerData->btlMonObjData == NULL) {
        BattleController_EmitClearCommand(oamToSpriteData->battleSys, oamToSpriteData->battler, oamToSpriteData->command);
        Heap_Free(data);
        SysTask_Done(task);
        return;
    }

    GF_ASSERT(oamToSpriteData->battlerData->btlMonObjData != NULL);

    if (BattleMonOBJData_GetBattlerType(oamToSpriteData->battlerData->btlMonObjData) == 3) {
        if (oamToSpriteData->delay < 5) {
            oamToSpriteData->delay++;
            return;
        }
    }

    BattleMonOBJData_FreeForBattler(oamToSpriteData->battlerData->btlMonObjData, oamToSpriteData->battler);
    oamToSpriteData->battlerData->btlMonObjData = NULL;
    BattleController_EmitClearCommand(oamToSpriteData->battleSys, oamToSpriteData->battler, oamToSpriteData->command);

    Heap_Free(data);
    SysTask_Done(task);
}

void BattlerData_SetTaskFuncs(BattleSystem *battleSys, BattlerData *battlerData)
{
    u32 battleType = BattleSystem_GetBattleType(battleSys);
    u32 battleStatusMask = BattleSystem_GetBattleStatusMask(battleSys);

    if (battleType & BATTLE_TYPE_AI) {
        if (battlerData->battler) {
            battlerData->taskFuncs.setCommandSelection = &Task_TrainerSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_TrainerShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_TrainerShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_TrainerShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_TrainerShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_TrainerShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_AI;
        } else {
            if (battleStatusMask & BATTLE_STATUS_RECORDING) {
                battlerData->taskFuncs.setCommandSelection = &Task_RecordingSetCommandSelection;
                battlerData->taskFuncs.showMoveSelectMenu = &Task_RecordingShowMoveSelectMenu;
                battlerData->taskFuncs.showTargetSelectMenu = &Task_RecordingShowTargetSelectMenu;
                battlerData->taskFuncs.showBagMenu = &Task_RecordingShowBagMenu;
                battlerData->taskFuncs.showPartyMenu = &Task_RecordingShowPartyMenu;
                battlerData->taskFuncs.showYesNoMenu = &Task_RecordingShowYesNoMenu;
                battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
            } else {
                battlerData->taskFuncs.setCommandSelection = &Task_PlayerSetCommandSelection;
                battlerData->taskFuncs.showMoveSelectMenu = &Task_PlayerShowMoveSelectMenu;
                battlerData->taskFuncs.showTargetSelectMenu = &Task_PlayerShowTargetSelectMenu;
                battlerData->taskFuncs.showBagMenu = &Task_PlayerShowBagMenu;
                battlerData->taskFuncs.showPartyMenu = &Task_PlayerShowPartyMenu;
                battlerData->taskFuncs.showYesNoMenu = &Task_PlayerShowYesNoMenu;
                battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
            }
        }
    } else if ((battleType & (BATTLE_TYPE_2vs2 | BATTLE_TYPE_FRONTIER)) == (BATTLE_TYPE_2vs2 | BATTLE_TYPE_FRONTIER)) {
        if (battlerData->battlerType & BATTLER_THEM) {
            if (BattleSystem_IsInitialized(battleSys)) {
                battlerData->taskFuncs.setCommandSelection = &Task_TrainerSetCommandSelection;
                battlerData->taskFuncs.showMoveSelectMenu = &Task_TrainerShowMoveSelectMenu;
                battlerData->taskFuncs.showTargetSelectMenu = &Task_TrainerShowTargetSelectMenu;
                battlerData->taskFuncs.showBagMenu = &Task_TrainerShowBagMenu;
                battlerData->taskFuncs.showPartyMenu = &Task_TrainerShowPartyMenu;
                battlerData->taskFuncs.showYesNoMenu = &Task_TrainerShowYesNoMenu;
                battlerData->bootState = BATTLER_BOOT_STATE_AI;
            } else {
                battlerData->taskFuncs.setCommandSelection = &Task_LinkSetCommandSelection;
                battlerData->taskFuncs.showMoveSelectMenu = &Task_LinkShowMoveSelectMenu;
                battlerData->taskFuncs.showTargetSelectMenu = &Task_LinkShowTargetSelectMenu;
                battlerData->taskFuncs.showBagMenu = &Task_LinkShowBagMenu;
                battlerData->taskFuncs.showPartyMenu = &Task_LinkShowPartyMenu;
                battlerData->taskFuncs.showYesNoMenu = &Task_LinkShowYesNoMenu;
                battlerData->bootState = BATTLER_BOOT_STATE_LINK;
            }
        } else if (battleStatusMask & BATTLE_STATUS_RECORDING) {
            battlerData->taskFuncs.setCommandSelection = &Task_RecordingSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_RecordingShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_RecordingShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_RecordingShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_RecordingShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_RecordingShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
        } else if (battlerData->battlerType != BattleSystem_GetBattlerType(battleSys, BattleSystem_GetNetworkID(battleSys) * 2)) {
            battlerData->taskFuncs.setCommandSelection = &Task_LinkSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_LinkShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_LinkShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_LinkShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_LinkShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_LinkShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_LINK;
        } else {
            battlerData->taskFuncs.setCommandSelection = &Task_PlayerSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_PlayerShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_PlayerShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_PlayerShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_PlayerShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_PlayerShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
        }
    } else if (battleType & BATTLE_TYPE_2vs2) {
        if (battleStatusMask & BATTLE_STATUS_RECORDING) {
            battlerData->taskFuncs.setCommandSelection = &Task_RecordingSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_RecordingShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_RecordingShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_RecordingShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_RecordingShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_RecordingShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
        } else if (battlerData->battlerType != BattleSystem_GetBattlerType(battleSys, BattleSystem_GetNetworkID(battleSys))) {
            battlerData->taskFuncs.setCommandSelection = &Task_LinkSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_LinkShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_LinkShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_LinkShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_LinkShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_LinkShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_LINK;
        } else {
            battlerData->taskFuncs.setCommandSelection = &Task_PlayerSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_PlayerShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_PlayerShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_PlayerShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_PlayerShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_PlayerShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
        }
    } else if (battleType & BATTLE_TYPE_LINK) {
        if (battleStatusMask & BATTLE_STATUS_RECORDING) {
            battlerData->taskFuncs.setCommandSelection = &Task_RecordingSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_RecordingShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_RecordingShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_RecordingShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_RecordingShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_RecordingShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
        } else if (battlerData->battlerType & BATTLER_THEM) {
            battlerData->taskFuncs.setCommandSelection = &Task_LinkSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_LinkShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_LinkShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_LinkShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_LinkShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_LinkShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_LINK;
        } else {
            battlerData->taskFuncs.setCommandSelection = &Task_PlayerSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_PlayerShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_PlayerShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_PlayerShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_PlayerShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_PlayerShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
        }
    } else if (battleType & BATTLE_TYPE_PAL_PARK) {
        if (battlerData->battlerType & BATTLER_THEM) {
            battlerData->taskFuncs.setCommandSelection = &Task_PalParkPokemonSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = NULL;
            battlerData->taskFuncs.showTargetSelectMenu = NULL;
            battlerData->taskFuncs.showBagMenu = NULL;
            battlerData->taskFuncs.showPartyMenu = NULL;
            battlerData->taskFuncs.showYesNoMenu = NULL;
            battlerData->bootState = BATTLER_BOOT_STATE_AI;
        } else {
            battlerData->taskFuncs.setCommandSelection = &Task_PlayerSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = NULL;
            battlerData->taskFuncs.showTargetSelectMenu = NULL;
            battlerData->taskFuncs.showBagMenu = NULL;
            battlerData->taskFuncs.showPartyMenu = NULL;
            battlerData->taskFuncs.showYesNoMenu = NULL;
            battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
        }
    } else if (battleType & BATTLE_TYPE_SAFARI) {
        if (battlerData->battlerType & BATTLER_THEM) {
            battlerData->taskFuncs.setCommandSelection = &Task_SafariPokemonSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = NULL;
            battlerData->taskFuncs.showTargetSelectMenu = NULL;
            battlerData->taskFuncs.showBagMenu = NULL;
            battlerData->taskFuncs.showPartyMenu = NULL;
            battlerData->taskFuncs.showYesNoMenu = NULL;
            battlerData->bootState = BATTLER_BOOT_STATE_AI;
        } else {
            battlerData->taskFuncs.setCommandSelection = &Task_PlayerSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = NULL;
            battlerData->taskFuncs.showTargetSelectMenu = NULL;
            battlerData->taskFuncs.showBagMenu = NULL;
            battlerData->taskFuncs.showPartyMenu = NULL;
            battlerData->taskFuncs.showYesNoMenu = &Task_PlayerShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
        }
    } else {
        if (battlerData->battlerType & BATTLER_THEM) {
            battlerData->taskFuncs.setCommandSelection = &Task_TrainerSetCommandSelection;
            battlerData->taskFuncs.showMoveSelectMenu = &Task_TrainerShowMoveSelectMenu;
            battlerData->taskFuncs.showTargetSelectMenu = &Task_TrainerShowTargetSelectMenu;
            battlerData->taskFuncs.showBagMenu = &Task_TrainerShowBagMenu;
            battlerData->taskFuncs.showPartyMenu = &Task_TrainerShowPartyMenu;
            battlerData->taskFuncs.showYesNoMenu = &Task_TrainerShowYesNoMenu;
            battlerData->bootState = BATTLER_BOOT_STATE_AI;
        } else {
            if (battleStatusMask & BATTLE_STATUS_RECORDING) {
                battlerData->taskFuncs.setCommandSelection = &Task_RecordingSetCommandSelection;
                battlerData->taskFuncs.showMoveSelectMenu = &Task_RecordingShowMoveSelectMenu;
                battlerData->taskFuncs.showTargetSelectMenu = &Task_RecordingShowTargetSelectMenu;
                battlerData->taskFuncs.showBagMenu = &Task_RecordingShowBagMenu;
                battlerData->taskFuncs.showPartyMenu = &Task_RecordingShowPartyMenu;
                battlerData->taskFuncs.showYesNoMenu = &Task_RecordingShowYesNoMenu;
                battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
            } else {
                battlerData->taskFuncs.setCommandSelection = &Task_PlayerSetCommandSelection;
                battlerData->taskFuncs.showMoveSelectMenu = &Task_PlayerShowMoveSelectMenu;
                battlerData->taskFuncs.showTargetSelectMenu = &Task_PlayerShowTargetSelectMenu;
                battlerData->taskFuncs.showBagMenu = &Task_PlayerShowBagMenu;
                battlerData->taskFuncs.showPartyMenu = &Task_PlayerShowPartyMenu;
                battlerData->taskFuncs.showYesNoMenu = &Task_PlayerShowYesNoMenu;
                battlerData->bootState = BATTLER_BOOT_STATE_NORMAL;
            }
        }
    }
}

u8 BattlerData_GetBattlerType(BattlerData *battlerData)
{
    return battlerData->battlerType;
}

u8 BattlerData_GetBootState(BattlerData *battlerData)
{
    return battlerData->bootState;
}

PokemonSprite *BattlerData_GetPokemonSprite(BattlerData *battlerData)
{
    if (battlerData->monSprite) {
        return battlerData->monSprite;
    } else {
        return battlerData->monSpriteBackup;
    }
}

HealthBox *BattlerData_GetHealthBox(BattlerData *battlerData)
{
    return &battlerData->healthbox;
}

SavedCursorPosition *BattlerData_GetSavedCursorPosition(BattlerData *battlerData)
{
    return &battlerData->savedCursorPos;
}

void BattlerData_ClearSavedCursorPosition(BattlerData *battlerData)
{
    MI_CpuClear8(&battlerData->savedCursorPos, sizeof(SavedCursorPosition));
}

void BattlerData_SetTrainerVisibility(BattlerData *battlerData, BOOL drawFlag)
{
    if (battlerData->managedSprite == NULL) {
        return;
    }

    ManagedSprite_SetDrawFlag(battlerData->managedSprite, drawFlag);
}

static PokemonSprite *BattleDisplay_NewPokemonSprite(BattleSystem *battleSys, PokemonSpriteManager *monSpriteMan, PokemonSpriteTemplate *spriteTemplate, int x, int y, int z, int yOffset, int height, int xOffset, int shadowSize, int battler, SpriteAnimFrame *animFrames, PokemonSpriteCallback *callback)
{
    PokemonSprite *monSprite;
    u8 *tiles = PokemonSpriteData_GetTiles(BattleSystem_GetPokemonSpriteData(battleSys), battler);
    int battlerType = BattleSystem_GetBattlerType(battleSys, battler);
    int face;

    if (battlerType & BATTLER_THEM) {
        face = FACE_FRONT;
    } else {
        face = FACE_BACK;
    }

    CharacterSprite_LoadPokemonSprite(spriteTemplate->narcID, spriteTemplate->character, HEAP_ID_BATTLE, tiles, spriteTemplate->personality, FALSE, face, spriteTemplate->spindaSpots);
    PokemonSpriteData_SetNarcID(BattleSystem_GetPokemonSpriteData(battleSys), battler, spriteTemplate->narcID);
    PokemonSpriteData_SetPalette(BattleSystem_GetPokemonSpriteData(battleSys), battler, spriteTemplate->palette);
    PokemonSpriteData_SetYOffset(BattleSystem_GetPokemonSpriteData(battleSys), battler, yOffset);

    monSprite = PokemonSpriteManager_CreateSpriteAtIndex(monSpriteMan, spriteTemplate, x, y + yOffset, z, battler, battler, animFrames, callback);
    BattleStage_SetMonAltitude(battler, height);

    if (battlerType & BATTLER_THEM) {
        if (battlerType > BATTLER_TYPE_SOLO_ENEMY) {
            battlerType = battlerType >> 1;
        }

        PokemonSprite_SetAttribute(monSprite, MON_SPRITE_SHADOW_PLTT_SLOT, battlerType);
        PokemonSprite_SetAttribute(monSprite, MON_SPRITE_SHADOW_SIZE, shadowSize);
        PokemonSprite_SetAttribute(monSprite, MON_SPRITE_SHADOW_Y, y + 36);
        PokemonSprite_SetAttribute(monSprite, MON_SPRITE_SHADOW_X_OFFSET, xOffset);
        PokemonSprite_SetAttribute(monSprite, MON_SPRITE_SHADOW_Y_OFFSET, 36 - yOffset);
        PokemonSprite_SetAttribute(monSprite, MON_SPRITE_SHADOW_HEIGHT, height);
    }

    return monSprite;
}

static void LoadRecallMessage(BattleSystem *battleSys, BattlerData *battlerData, RecallMsgMessage *message, BattleMessage *battleMsg)
{
    if (battlerData->battlerType & BATTLER_THEM) {
        if (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_LINK) {
            battleMsg->id = BattleStrings_Text_LinkTrWithdrewPokemon;
            battleMsg->tags = TAG_TRNAME_NICKNAME;
            battleMsg->params[0] = battlerData->battler;
            battleMsg->params[1] = battlerData->battler | (message->partySlot << 8);
        } else {
            battleMsg->id = BattleStrings_Text_TrWithdrewPokemon;
            battleMsg->tags = TAG_TRCLASS_TRNAME_NICKNAME;
            battleMsg->params[0] = battlerData->battler;
            battleMsg->params[1] = battlerData->battler;
            battleMsg->params[2] = battlerData->battler | (message->partySlot << 8);
        }
    } else {
        if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) == FALSE && (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_LINK) == FALSE) {
            if (message->hpPercent == 0) {
                battleMsg->id = BattleStrings_Text_PokemonSwitchOutComeBack;
            } else if (message->hpPercent < 25) {
                battleMsg->id = BattleStrings_Text_PokemonComeBack;
            } else if (message->hpPercent < 50) {
                battleMsg->id = BattleStrings_Text_PokemonGoodComeBack;
            } else if (message->hpPercent < 75) {
                battleMsg->id = BattleStrings_Text_PokemonOKComeBack;
            } else {
                battleMsg->id = BattleStrings_Text_PokemonEnoughGetBack;
            }
        } else {
            battleMsg->id = BattleStrings_Text_PokemonComeBack;
        }

        battleMsg->tags = TAG_NICKNAME;
        battleMsg->params[0] = battlerData->battler | (message->partySlot << 8);
    }
}

static void LoadSendOutMessage(BattleSystem *battleSys, BattlerData *battlerData, SendOutMsgMessage *message, BattleMessage *battleMsg)
{
    if (battlerData->battlerType & BATTLER_THEM) {
        if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_LINK) == FALSE) {
            battleMsg->id = BattleStrings_Text_TrSentOutPokemon;
            battleMsg->tags = TAG_TRCLASS_TRNAME_NICKNAME;
            battleMsg->params[0] = battlerData->battler;
            battleMsg->params[1] = battlerData->battler;
            battleMsg->params[2] = battlerData->battler | (message->partySlot << 8);
        } else {
            battleMsg->id = BattleStrings_Text_LinkTrSentOutPokemon;
            battleMsg->tags = TAG_TRNAME_NICKNAME;
            battleMsg->params[0] = battlerData->battler;
            battleMsg->params[1] = battlerData->battler | (message->partySlot << 8);
        }
    } else {
        if ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) == FALSE && (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_LINK) == FALSE) {
            if (message->hpPercent < 100) {
                battleMsg->id = BattleStrings_Text_YourFoesWeakGetEmPokemon;
            } else if (message->hpPercent < 325) {
                battleMsg->id = BattleStrings_Text_JustALittleMoreHangInTherePokemon;
            } else if (message->hpPercent < 550) {
                battleMsg->id = BattleStrings_Text_GoForItPokemon;
            } else if (message->hpPercent < 775) {
                battleMsg->id = BattleStrings_Text_YoureInChargePokemon;
            } else {
                battleMsg->id = BattleStrings_Text_GoPokemon;
            }
        } else {
            battleMsg->id = BattleStrings_Text_GoPokemon;
        }

        battleMsg->tags = TAG_NICKNAME;
        battleMsg->params[0] = battlerData->battler | (message->partySlot << 8);
    }
}

static void LoadBattleStartMessage(BattleSystem *battleSys, BattlerData *unused, BattleMessage *battleMsg)
{
    u32 battleType = BattleSystem_GetBattleType(battleSys);
    int battler1;
    int battler2;

    if (battleType & BATTLE_TYPE_DOUBLES) {
        battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_1);
        battler2 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_2);
    } else {
        battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_SOLO_ENEMY);
        battler2 = battler1;
    }

    if (battleType & BATTLE_TYPE_LINK) {
        if (battleType & BATTLE_TYPE_FRONTIER) {
            battleMsg->id = BattleStrings_Text_YouAreChallengedByTr1AndTr2;
            battleMsg->tags = TAG_TRCLASS_TRNAME_TRCLASS_TRNAME;
            battleMsg->params[0] = battler1;
            battleMsg->params[1] = battler1;
            battleMsg->params[2] = battler2;
            battleMsg->params[3] = battler2;
        } else if (battleType & BATTLE_TYPE_2vs2) {
            battleMsg->id = BattleStrings_Text_YouAreChallengedByLinkTr1AndLinkTr2;
            battleMsg->tags = TAG_TRNAME_TRNAME;
            battleMsg->params[0] = battler1;
            battleMsg->params[1] = battler2;
        } else {
            battleMsg->id = BattleStrings_Text_YouAreChallengedByLinkTr;
            battleMsg->tags = TAG_TRNAME;
            battleMsg->params[0] = battler1;
        }
    } else {
        if (battleType & BATTLE_TYPE_TAG || battleType & BATTLE_TYPE_2vs2) {
            battleMsg->id = BattleStrings_Text_YouAreChallengedByTr1AndTr2;
            battleMsg->tags = TAG_TRCLASS_TRNAME_TRCLASS_TRNAME;
            battleMsg->params[0] = battler1;
            battleMsg->params[1] = battler1;
            battleMsg->params[2] = battler2;
            battleMsg->params[3] = battler2;
        } else {
            battleMsg->id = BattleStrings_Text_YouAreChallengedByTr;
            battleMsg->tags = TAG_TRCLASS_TRNAME;
            battleMsg->params[0] = battler1;
            battleMsg->params[1] = battler1;
        }
    }
}

static void LoadLeadMonMessage(BattleSystem *battleSys, BattlerData *battlerData, LeadMonMsgMessage *message, BattleMessage *battleMsg)
{
    u32 battleType = BattleSystem_GetBattleType(battleSys);
    int battler1;
    int battler2;

    if (battlerData->battlerType & BATTLER_THEM) {
        if (battleType & BATTLE_TYPE_DOUBLES) {
            battler1 = battlerData->battler;
            battler2 = BattleSystem_GetPartner(battleSys, battlerData->battler);
        } else {
            battler1 = battlerData->battler;
            battler2 = battler1;
        }

        if (battleType & BATTLE_TYPE_LINK) {
            if (battleType & BATTLE_TYPE_FRONTIER) {
                battleMsg->id = BattleStrings_Text_Tr1SentOutPokemon1Tr2SentOutPokemon2;
                battleMsg->tags = TAG_TRCLASS_TRNAME_NICKNAME_TRCLASS_TRNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1;
                battleMsg->params[2] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[3] = battler2;
                battleMsg->params[4] = battler2;
                battleMsg->params[5] = battler2 | (message->partySlot[battler2] << 8);
            } else if (battleType & BATTLE_TYPE_2vs2) {
                battleMsg->id = BattleStrings_Text_LinkTr1SentOutPokemon1LinkTr2SentOutPokemon2;
                battleMsg->tags = TAG_TRNAME_NICKNAME_TRNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[2] = battler2;
                battleMsg->params[3] = battler2 | (message->partySlot[battler2] << 8);
            } else if (battleType & BATTLE_TYPE_DOUBLES) {
                battleMsg->id = BattleStrings_Text_LinkTrSentOutPokemon1AndPokemon2;
                battleMsg->tags = TAG_TRNAME_NICKNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[2] = battler2 | (message->partySlot[battler2] << 8);
            } else {
                battleMsg->id = BattleStrings_Text_LinkTrSentOutPokemon;
                battleMsg->tags = TAG_TRNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1 | (message->partySlot[battler1] << 8);
            }
        } else {
            if (battleType & BATTLE_TYPE_TAG || battleType & BATTLE_TYPE_2vs2) {
                battleMsg->id = BattleStrings_Text_Tr1SentOutPokemon1Tr2SentOutPokemon2;
                battleMsg->tags = TAG_TRCLASS_TRNAME_NICKNAME_TRCLASS_TRNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1;
                battleMsg->params[2] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[3] = battler2;
                battleMsg->params[4] = battler2;
                battleMsg->params[5] = battler2 | (message->partySlot[battler2] << 8);
            } else if (battleType & BATTLE_TYPE_DOUBLES) {
                battleMsg->id = BattleStrings_Text_TrSentOutPokemon1AndPokemon2;
                battleMsg->tags = TAG_TRCLASS_TRNAME_NICKNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1;
                battleMsg->params[2] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[3] = battler2 | (message->partySlot[battler2] << 8);
            } else {
                battleMsg->id = BattleStrings_Text_TrSentOutPokemon;
                battleMsg->tags = TAG_TRCLASS_TRNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1;
                battleMsg->params[2] = battler1 | (message->partySlot[battler1] << 8);
            }
        }
    } else {
        if (battleType & BATTLE_TYPE_LINK) {
            u8 networkID = BattleSystem_GetNetworkID(battleSys);

            if (battleType & BATTLE_TYPE_2vs2) {
                switch (BattleSystem_GetLinkPlayerPositionForBattler(battleSys, networkID)) {
                case 0:
                case 3:
                    battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_2);
                    battler2 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_1);
                    break;
                case 1:
                case 2:
                    battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_1);
                    battler2 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_2);
                    break;
                }
            } else if (battleType & BATTLE_TYPE_DOUBLES) {
                battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_1);
                battler2 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_2);
            } else {
                battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_SOLO_PLAYER);
                battler2 = battler1;
            }
        } else if (battleType & BATTLE_TYPE_2vs2) {
            battler1 = BattleSystem_GetPartner(battleSys, battlerData->battler);
            battler2 = battlerData->battler;
        } else if (battleType & BATTLE_TYPE_DOUBLES) {
            battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_1);
            battler2 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_2);
        } else {
            battler1 = battlerData->battler;
            battler2 = battler1;
        }

        if (battleType & BATTLE_TYPE_LINK) {
            if (battleType & BATTLE_TYPE_2vs2) {
                battleMsg->id = BattleStrings_Text_LinkTrSentOutPokemon1GoPokemon2;
                battleMsg->tags = TAG_TRNAME_NICKNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[2] = battler2 | (message->partySlot[battler2] << 8);
            } else if (battleType & BATTLE_TYPE_DOUBLES) {
                battleMsg->id = BattleStrings_Text_GoPokemon1AndPokemon2;
                battleMsg->tags = TAG_NICKNAME_NICKNAME;
                battleMsg->params[0] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[1] = battler2 | (message->partySlot[battler2] << 8);
            } else {
                battleMsg->id = BattleStrings_Text_GoPokemon;
                battleMsg->tags = TAG_NICKNAME;
                battleMsg->params[0] = battler1 | (message->partySlot[battler1] << 8);
            }
        } else {
            if (battleType & BATTLE_TYPE_2vs2) {
                battleMsg->id = BattleStrings_Text_TrSentOutPokemon1GoPokemon2;
                battleMsg->tags = TAG_TRCLASS_TRNAME_NICKNAME_NICKNAME;
                battleMsg->params[0] = battler1;
                battleMsg->params[1] = battler1;
                battleMsg->params[2] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[3] = battler2 | (message->partySlot[battler2] << 8);
            } else if (battleType & BATTLE_TYPE_DOUBLES) {
                battleMsg->id = BattleStrings_Text_GoPokemon1AndPokemon2;
                battleMsg->tags = TAG_NICKNAME_NICKNAME;
                battleMsg->params[0] = battler1 | (message->partySlot[battler1] << 8);
                battleMsg->params[1] = battler2 | (message->partySlot[battler2] << 8);
            } else {
                battleMsg->id = BattleStrings_Text_GoPokemon;
                battleMsg->tags = TAG_NICKNAME;
                battleMsg->params[0] = battler1 | (message->partySlot[battler1] << 8);
            }
        }
    }
}

static void LoadResultMessage(BattleSystem *battleSys, BattlerData *battlerData, BattleMessage *battleMsg)
{
    u32 battleType = BattleSystem_GetBattleType(battleSys);
    int battler1;
    int battler2;
    int battleResultMask = BattleSystem_GetResultMask(battleSys);

    if (battleType & BATTLE_TYPE_DOUBLES) {
        battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_1);
        battler2 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_2);
    } else {
        battler1 = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_SOLO_ENEMY);
        battler2 = battler1;
    }

    switch (battleResultMask) {
    case BATTLE_RESULT_WIN:
        if (battleType & BATTLE_TYPE_2vs2) {
            battleMsg->id = BattleStrings_Text_PlayerDefeatedLinkTr1AndLinkTr2;
            battleMsg->tags = TAG_TRNAME_TRNAME;
            battleMsg->params[0] = battler1;
            battleMsg->params[1] = battler2;
        } else {
            battleMsg->id = BattleStrings_Text_PlayerDefeatedLinkTr;
            battleMsg->tags = TAG_TRNAME;
            battleMsg->params[0] = battler1;
        }
        break;
    case BATTLE_RESULT_LOSE:
        if (battleType & BATTLE_TYPE_2vs2) {
            battleMsg->id = BattleStrings_Text_PlayerLostAgainstLinkTr1AndLinkTr2;
            battleMsg->tags = TAG_TRNAME_TRNAME;
            battleMsg->params[0] = battler1;
            battleMsg->params[1] = battler2;
        } else {
            battleMsg->id = BattleStrings_Text_PlayerLostAgainstLinkTr;
            battleMsg->tags = TAG_TRNAME;
            battleMsg->params[0] = battler1;
        }
        break;
    case BATTLE_RESULT_DRAW:
        if (battleType & BATTLE_TYPE_2vs2) {
            battleMsg->id = BattleStrings_Text_PlayerDrewAgainstLinkTr1AndLinkTr2;
            battleMsg->tags = TAG_TRNAME_TRNAME;
            battleMsg->params[0] = battler1;
            battleMsg->params[1] = battler2;
        } else {
            battleMsg->id = BattleStrings_Text_PlayerDrewAgainstLinkTr;
            battleMsg->tags = TAG_TRNAME;
            battleMsg->params[0] = battler1;
        }
        break;
    }
}

static void LoadEscapeMessage(BattleSystem *battleSys, BattlerData *battlerData, EscapeMsgMessage *message, BattleMessage *battleMsg)
{
    int playerMonCount = 0;
    int enemyMonCount = 0;

    for (int i = 0; i < BattleSystem_GetMaxBattlers(battleSys); i++) {
        if (message->escaperBitmask & FlagIndex(i)) {
            if (BattleSystem_GetBattlerSide(battleSys, i)) {
                enemyMonCount++;
            } else {
                playerMonCount++;
            }
        }
    }

    if (playerMonCount && enemyMonCount) {
        battleMsg->id = BattleStrings_Text_GotAwaySafely;
        battleMsg->tags = TAG_NONE;
        BattleSystem_SetResultMask(battleSys, BATTLE_RESULT_DRAW | BATTLE_RESULT_TRY_FLEE | BATTLE_RESULT_TRY_FLEE_WAIT);
    } else if (playerMonCount) {
        battleMsg->id = BattleStrings_Text_GotAwaySafely;
        battleMsg->tags = TAG_NONE;
        BattleSystem_SetResultMask(battleSys, BATTLE_RESULT_LOSE | BATTLE_RESULT_TRY_FLEE | BATTLE_RESULT_TRY_FLEE_WAIT);
    } else {
        if (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_2vs2) {
            battleMsg->id = BattleStrings_Text_LinkTr1AndLinkTr2Fled;
            battleMsg->tags = TAG_TRNAME_TRNAME;
            battleMsg->params[0] = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_1);
            battleMsg->params[1] = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_2);
        } else if (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) {
            battleMsg->id = BattleStrings_Text_LinkTrFled;
            battleMsg->tags = TAG_TRNAME;
            battleMsg->params[0] = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_ENEMY_SIDE_SLOT_1);
        } else {
            battleMsg->id = BattleStrings_Text_LinkTrFled;
            battleMsg->tags = TAG_TRNAME;
            battleMsg->params[0] = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_SOLO_ENEMY);
        }

        BattleSystem_SetResultMask(battleSys, BATTLE_RESULT_WIN | BATTLE_RESULT_TRY_FLEE | BATTLE_RESULT_TRY_FLEE_WAIT);
    }
}

static void LoadForfeitMessage(BattleSystem *battleSys, BattlerData *battlerData, BattleMessage *battleMsg)
{
    battleMsg->id = BattleStrings_Text_PlayerForfeitedTheMatch;
    battleMsg->tags = TAG_TRNAME;

    if (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_LINK) {
        if (BattleSystem_GetLinkPlayerPositionForBattler(battleSys, BattleSystem_GetNetworkID(battleSys))) {
            battleMsg->params[0] = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_2);
        } else {
            battleMsg->params[0] = BattleSystem_GetBattlerOfType(battleSys, BATTLER_TYPE_PLAYER_SIDE_SLOT_1);
        }
    } else {
        battleMsg->params[0] = battlerData->battler;
    }

    BattleSystem_SetResultMask(battleSys, BATTLE_RESULT_LOSE | BATTLE_RESULT_TRY_FLEE | BATTLE_RESULT_TRY_FLEE_WAIT);
}

static ManagedSprite *BattleDisplay_NewManagedSpriteTrainer(BattleSystem *battleSys, int side, int trainerClass, int battlerType, s16 x, s16 y)
{
    SpriteSystem *spriteSys = BattleSystem_GetSpriteSystem(battleSys);
    SpriteManager *spriteMan = BattleSystem_GetSpriteManager(battleSys);
    PaletteData *paletteData = BattleSystem_GetPaletteData(battleSys);
    int face;

    if (side & BATTLER_THEM) {
        face = FACE_FRONT;
    } else {
        face = FACE_BACK;
    }

    ManagedSprite *managedSprite = SpriteSystem_NewManagedSpriteTrainer(spriteSys, spriteMan, paletteData, x, y, trainerClass, face, battlerType, HEAP_ID_BATTLE);

    return managedSprite;
}

static void BattleDisplay_PlayMoveAnimation(BattleSystem *battleSys, BattlerData *battlerData, BattleAnimSystem *battleAnimSystem, MoveAnimation *animation)
{
    BattleAnimBattlerContext battlerContext;
    int move;

    // fx_particles hook: signature-move tuning for this move's particles.
    if (animation->animMode == 0) {
        FxParticles_SetMove(animation->move);
        BattleStage_NotifyGen5Attack(animation->attacker, animation->defender, animation->move, animation->effectChance);
    } else {
        BattleStage_NotifyGen5SubAnim(animation->attacker);
    }

    if (animation->animMode == 0) {
        battlerContext.moveArcID = NARC_INDEX_WAZAEFFECT__WE;
        move = animation->move;
    } else {
        battlerContext.moveArcID = NARC_INDEX_WAZAEFFECT__WE_SUB;
        move = animation->secondaryAnimID;
    }

    battlerContext.bgConfig = BattleSystem_GetBgConfig(battleSys);
    battlerContext.paletteData = BattleSystem_GetPaletteData(battleSys);
    battlerContext.spriteSystem = BattleSystem_GetSpriteSystem(battleSys);

    for (int i = 0; i < MAX_BATTLERS; i++) {
        battlerContext.pokemonSpriteData[i] = BattleSystem_GetPokemonSpriteDataByIndex(battleSys, i);
        battlerContext.battlerSpecies[i] = animation->species[i];
        battlerContext.battlerGenders[i] = animation->genders[i];
        battlerContext.battlerShinyFlags[i] = animation->isShiny[i];
        battlerContext.battlerForms[i] = animation->formNums[i];
        battlerContext.battlerPersonalities[i] = animation->personalities[i];
        battlerContext.battlerMoveEffects[i] = animation->moveEffectMasks[i];
    }

    BattleSystem_SetBattlerTypes(battleSys, &(battlerContext.battlerTypes[0]));
    TotemBattle_AdjustAnimTypes(&(battlerContext.battlerTypes[0]));
    BattleSystem_PopulateMonSprites(battleSys, &(battlerContext.pokemonSprites[0]));

    battlerContext.battleType = BattleSystem_GetBattleType(battleSys);
    battlerContext.chatotCry = BattleSystem_GetChatotCry(battleSys, battlerData->battler);
    battlerContext.bgTiles = BattleSystem_GetBgTileSnapshot(battleSys);
    battlerContext.bgPaletteBuffer = BattleSystem_GetBgPaletteSnapshot(battleSys);
    battlerContext.battleBgRef.narcID = 7;
    battlerContext.battleBgRef.tilesNarcMemberIdx = 3 + BattleSystem_GetBackground(battleSys);
    battlerContext.battleBgRef.paletteNarcMemberIdx = 172 + BattleSystem_GetBackground(battleSys) * 3 + BattleSystem_GetBackgroundTimeOffset(battleSys);
    battlerContext.battleBgRef.tilemapNarcMemberIdx = 2;
    battlerContext.battleBgRef.paletteDestStart = 0;
    battlerContext.battleBgRef.paletteSrcSize = 8;

    BattleAnimSystem_StartMove(battleAnimSystem, animation, move, &battlerContext);
}

static void BattleDisplay_PopulateBattlerContext(BattleSystem *battleSys, MoveAnimation *animation, BattlerSpriteContext *battlerSpriteCtx, int battler)
{
    battlerSpriteCtx->targetBattler = battler;
    battlerSpriteCtx->sourceBattler = battler;

    for (int i = 0; i < MAX_BATTLERS; i++) {
        battlerSpriteCtx->pokemonSpriteData[i] = BattleSystem_GetPokemonSpriteDataByIndex(battleSys, i);
        battlerSpriteCtx->species[i] = animation->species[i];
        battlerSpriteCtx->genders[i] = animation->genders[i];
        battlerSpriteCtx->shinyFlags[i] = animation->isShiny[i];
        battlerSpriteCtx->forms[i] = animation->formNums[i];
        battlerSpriteCtx->personalities[i] = animation->personalities[i];
    }

    BattleSystem_SetBattlerTypes(battleSys, &(battlerSpriteCtx->types[0]));
    TotemBattle_AdjustAnimTypes(&(battlerSpriteCtx->types[0]));
    BattleSystem_PopulateMonSprites(battleSys, &(battlerSpriteCtx->sprites[0]));
}

static void BattleDisplay_GetAnimHideFlags(u8 *hideHealthboxes, u8 *hideShadows, int animMode, int secondaryAnimID, u16 move)
{
    if (animMode == 0) {
        if ((MoveTable_LoadParam(move, MOVEATTRIBUTE_FLAGS) & MOVE_FLAG_HIDES_HP_GAUGES) == 0) { // MOVE_FLAG_HIDES_HP_GAUGES when true makes healthboxes visible
            hideHealthboxes[0] = 1;
        } else {
            hideHealthboxes[0] = 0;
        }

        if (MoveTable_LoadParam(move, MOVEATTRIBUTE_FLAGS) & MOVE_FLAG_HIDES_SHADOWS) {
            hideShadows[0] = 1;
        } else {
            hideShadows[0] = 0;
        }
    } else {
        switch (secondaryAnimID) {
        case BATTLE_ANIMATION_WEATHER_FOG:
        case BATTLE_ANIMATION_WEATHER_RAIN:
        case BATTLE_ANIMATION_WEATHER_HAIL:
        case BATTLE_ANIMATION_WEATHER_SAND:
        case BATTLE_ANIMATION_WEATHER_SUN:
        case BATTLE_ANIMATION_DAMAGE_NIGHTMARE:
        case BATTLE_ANIMATION_DAMAGE_LEECH_SEED:
        case BATTLE_ANIMATION_DAMAGE_WRAP:
        case BATTLE_ANIMATION_DAMAGE_FIRE_SPIN:
        case BATTLE_ANIMATION_DAMAGE_CLAMP:
        case BATTLE_ANIMATION_DAMAGE_SAND_TOMB:
            hideHealthboxes[0] = 1;
            hideShadows[0] = 0;
            break;
        case BATTLE_ANIMATION_DAMAGE_MAGMA_STORM:
        case BATTLE_ANIMATION_DAMAGE_WHIRLPOOL:
            hideHealthboxes[0] = 1;
            hideShadows[0] = 1;
            break;
        default:
            hideHealthboxes[0] = 0;
            hideShadows[0] = 0;
            break;
        }
    }
}

static BOOL BattleDisplay_AdvanceTrainerThrowAnim(TrainerEncounterData *trainerEncounterData, ManagedSprite *unused)
{
    BallThrowFlashData *ballThrowFlashData;
    BOOL val = FALSE;
    int userAttr = ManagedSprite_GetUserAttrForCurrentAnimFrame(trainerEncounterData->managedSprite);

    switch (userAttr) {
    case 1:
        // Gen 5: no full-screen white flash over the trainer's intro pose
        if (trainerEncounterData->ballFlashStarted == 0 && !SIM_Battle3D_IsEnabled()) {
            trainerEncounterData->ballFlashStarted = 1;
            ballThrowFlashData = (BallThrowFlashData *)Heap_Alloc(HEAP_ID_BATTLE, sizeof(BallThrowFlashData));
            ballThrowFlashData->state = 0;
            ballThrowFlashData->unread_04 = 0;

            SysTask_Start(SysTask_ScreenFlashForThrow, ballThrowFlashData, 0);
        }

        break;
    case 4095:
        val = TRUE;
        break;
    default:
        if ((userAttr & 0xF00) == 0x100 && userAttr & 0xFF) {
            ManagedSprite_SetAnimationFrame(trainerEncounterData->managedSprite, 0);
            ManagedSprite_SetAnim(trainerEncounterData->managedSprite, (userAttr & 0xFF) - 1);
            val = TRUE;
        }

        break;
    }

    return val;
}

static void SysTask_ScreenFlashForThrow(SysTask *task, void *data)
{
    BallThrowFlashData *ballThrowFlashData = (BallThrowFlashData *)data;

    switch (ballThrowFlashData->state) {
    case 0:
        BrightnessController_StartTransition(4, 16, 0, (GX_BLEND_PLANEMASK_BG0 | GX_BLEND_PLANEMASK_BG1 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3 | GX_BLEND_PLANEMASK_OBJ | GX_BLEND_PLANEMASK_BD) & (GX_BLEND_PLANEMASK_BG1 ^ 0xFFFF), BRIGHTNESS_MAIN_SCREEN);
        ballThrowFlashData->state++;
        break;
    case 1:
        if (BrightnessController_IsTransitionComplete(BRIGHTNESS_MAIN_SCREEN) == TRUE) {
            BrightnessController_StartTransition(4, 0, 16, (GX_BLEND_PLANEMASK_BG0 | GX_BLEND_PLANEMASK_BG1 | GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3 | GX_BLEND_PLANEMASK_OBJ | GX_BLEND_PLANEMASK_BD) & (GX_BLEND_PLANEMASK_BG1 ^ 0xFFFF), BRIGHTNESS_MAIN_SCREEN);

            ballThrowFlashData->state++;
        }
        break;
    case 2:
        if (BrightnessController_IsTransitionComplete(BRIGHTNESS_MAIN_SCREEN) == TRUE) {
            Heap_Free(data);
            SysTask_Done(task);
        }
        break;
    }
}

static void BattleDisplay_StopPlayback(BattleSystem *battleSys)
{
    BattleSystem_SetStopRecording(battleSys, 1);
    BattleSystem_IsRecordingStopped(battleSys, BattleSystem_GetBattleContext(battleSys));
}

static void BattleDisplay_StopPlaybackAlt(BattleSystem *battleSys)
{
    BattleSystem_SetStopRecording(battleSys, 2);
    BattleSystem_IsRecordingStopped(battleSys, BattleSystem_GetBattleContext(battleSys));
}

static u8 BattleDisplay_GetLinkTrainerClass(BattleSystem *battleSys, u8 battler, u8 trainerClass)
{
    if (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_LINK) {
        if (TrainerInfo_GameCode(BattleSystem_GetTrainerInfo(battleSys, battler)) == 0 && trainerClass <= TRAINER_CLASS_PLAYER_FEMALE) {
            trainerClass += TRAINER_CLASS_DP_PLAYER_MALE_2;
        }
    }

    return trainerClass;
}

#if DEBUG_BATTLE_TOOLS
void BattleDisplay_StartMoveAnimation(BattleSystem *battleSys, int attacker, MoveAnimation *animation)
{
    if (animation->animMode != 0 && animation->secondaryAnimID == BATTLE_ANIMATION_MEGA_EVOLUTION) {
        BattleStage_SetCameraScriptCinematic(BATTLE_STAGE_CINEMATIC_MEGA);
    }

    if (animation->animMode != 0 && animation->secondaryAnimID == BATTLE_ANIMATION_TOTEM_AURA) {
        BattleStage_SetCameraScriptCinematic(BATTLE_STAGE_CINEMATIC_TOTEM);
        // The camera stays on the Totem through the aura message, home at the first menu
        BattleStage_HoldCameraAfterScript();
        TotemBattle_HideHealthbars(battleSys);
        GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG1, FALSE);
        TotemAura_Start(battleSys);
    }
    BattleDisplay_PlayMoveAnimation(battleSys, BattleSystem_GetBattlerData(battleSys, attacker), BattleSystem_GetBattleAnimSystem(battleSys), animation);
}

#endif // DEBUG_BATTLE_TOOLS
