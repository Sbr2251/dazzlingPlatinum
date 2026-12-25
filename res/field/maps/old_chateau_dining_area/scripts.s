#include "macros/scrcmd.inc"
#include "constants/alpha_pokemon.h"
#include "res/text/bank/old_chateau.h"
#include "res/field/maps/locals/old_chateau_dining_area.h"


    ScriptEntry OldChateauDiningArea_OnTransition
    ScriptEntry OldChateauDiningArea_OnFrame_OldManLeave
    ScriptEntry OldChateauDiningArea_AlphaEncounter
    ScriptEntry OldChateauDiningArea_Fireplace
    ScriptEntry OldChateauDiningArea_Dish
    ScriptEntryEnd

OldChateauDiningArea_OnTransition:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    RollAlphaSlot ALPHA_SLOT_OLD_CHATEAU, VAR_MAP_LOCAL_0x07
    CheckShouldShowGhost 10, VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, 1, OldChateauDiningArea_ShowOldMan
    SetFlag FLAG_HIDE_OLD_CHATEAU_DINING_AREA_OLD_MAN
    End

OldChateauDiningArea_Fireplace:
    GoToIfSet FLAG_OLD_CHATEAU_DINING_MOVED, OldChateauDiningArea_VioletFire
    EventMessage OldChateau_Text_ColdAshes
    End

OldChateauDiningArea_VioletFire:
    EventMessage OldChateau_Text_VioletFire
    End

OldChateauDiningArea_Dish:
    EventMessage OldChateau_Text_Dish
    End

OldChateauDiningArea_AlphaEncounter:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    WaitSE SE_CONFIRM_sseq_3
    Message OldChateau_Text_AlphaGlares
    ShowYesNoMenu VAR_RESULT
    CloseMessage
    GoToIfEq VAR_RESULT, MENU_NO, OldChateauDiningArea_AlphaDecline
    PlaySE SEQ_SE_DP_DODON_sseq
    ShakeCamera 12, 2
    StartAlphaBattle ALPHA_SLOT_OLD_CHATEAU
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, OldChateauDiningArea_AlphaBlackOut
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    RemoveObject LOCALID_OLD_CHATEAU_ALPHA
    Message OldChateau_Text_AlphaVanished
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

OldChateauDiningArea_AlphaDecline:
    ReleaseAll
    End

OldChateauDiningArea_AlphaBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

OldChateauDiningArea_ShowOldMan:
    ClearFlag FLAG_HIDE_OLD_CHATEAU_DINING_AREA_OLD_MAN
    SetVar VAR_OLD_CHATEAU_DINING_AREA_OLD_MAN_STATE, 1
    End

OldChateauDiningArea_OnFrame_OldManLeave:
    LockAll
    ApplyMovement LOCALID_PLAYER, OldChateauDiningArea_Movement_PlayerWatchOldManLeave
    ApplyMovement LOCALID_OLD_MAN, OldChateauDiningArea_Movement_OldManLeave
    WaitMovement
    SetFlag FLAG_HIDE_OLD_CHATEAU_DINING_AREA_OLD_MAN
    RemoveObject LOCALID_OLD_MAN
    SetVar VAR_OLD_CHATEAU_DINING_AREA_OLD_MAN_STATE, 0
    ReleaseAll
    End

    .balign 4, 0
OldChateauDiningArea_Movement_PlayerWatchOldManLeave:
    WalkNormalNorth
    Delay32
    FaceWest
    EndMovement

    .balign 4, 0
OldChateauDiningArea_Movement_OldManLeave:
    Delay8
    FaceWest
    Delay16
    PauseAnimation
    WalkNormalWest 10
    ResumeAnimation
    SetInvisible
    EndMovement
