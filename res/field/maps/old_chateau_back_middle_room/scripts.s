#include "macros/scrcmd.inc"
#include "res/text/bank/old_chateau.h"
#include "res/field/maps/locals/old_chateau_back_middle_room.h"


    ScriptEntry OldChateauBackMiddleRoom_OnTransition
    ScriptEntry OldChateauBackMiddleRoom_OnFrame_Girl
    ScriptEntry OldChateauBackMiddleRoom_Bed
    ScriptEntry OldChateauBackMiddleRoom_Doll
    ScriptEntryEnd

OldChateauBackMiddleRoom_OnTransition:
    SetFlag FLAG_HIDE_OLD_CHATEAU_GIRL
    End

OldChateauBackMiddleRoom_Bed:
    EventMessage OldChateau_Text_CleanBed
    End

OldChateauBackMiddleRoom_Doll:
    EventMessage OldChateau_Text_Doll
    End

// Taking the stone from the rug brings her in (VisibleItems_OldChateauBackMiddleRoom_Gengarite).
OldChateauBackMiddleRoom_OnFrame_Girl:
    SetVar VAR_MAP_LOCAL_0x02, 2
    LockAll
    FadeScreenOut
    WaitFadeScreen
    ClearFlag FLAG_HIDE_OLD_CHATEAU_GIRL
    AddObject LOCALID_GIRL
    PlaySE SEQ_SE_DP_KAIDAN2_sseq
    WaitTime 20, VAR_RESULT
    FadeScreenIn
    WaitFadeScreen
    ApplyMovement LOCALID_PLAYER, OldChateauBackMiddleRoom_Movement_PlayerNotice
    WaitMovement
    Message OldChateau_Text_GirlFoundIt
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_GIRL, OldChateauBackMiddleRoom_Movement_GirlTurn
    WaitMovement
    Message OldChateau_Text_GirlPlay
    WaitABPadPress
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    SetFlag FLAG_HIDE_OLD_CHATEAU_GIRL
    RemoveObject LOCALID_GIRL
    WaitTime 20, VAR_RESULT
    FadeScreenIn
    WaitFadeScreen
    Message OldChateau_Text_NobodyThere
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
OldChateauBackMiddleRoom_Movement_PlayerNotice:
    Delay16
    FaceSouth
    EmoteExclamationMark
    Delay16
    EndMovement

    .balign 4, 0
OldChateauBackMiddleRoom_Movement_GirlTurn:
    FaceSouth
    Delay32
    FaceNorth
    Delay16
    EndMovement
