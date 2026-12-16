#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_north_gate_to_verity_bluffs.h"
#include "res/field/maps/locals/canalave_north_gate_to_verity_bluffs.h"


    ScriptEntry CanalaveNorthGateToVerityBluffs_OnTransition
    ScriptEntry CanalaveNorthGateToVerityBluffs_Policeman
    ScriptEntry CanalaveNorthGateToVerityBluffs_Sailor
    ScriptEntry CanalaveNorthGateToVerityBluffs_GateBlock
    ScriptEntry CanalaveNorthGateToVerityBluffs_SummitTremor
    ScriptEntryEnd

CanalaveNorthGateToVerityBluffs_OnTransition:
    SetVar VAR_MAP_LOCAL_0x00, 0
    SetVar VAR_MAP_LOCAL_0x01, 0
    CallIfEq VAR_ARC2_PROGRESS, 9, CanalaveNorthGateToVerityBluffs_ArmSummitTremor
    GoToIfLt VAR_ARC2_PROGRESS, 9, CanalaveNorthGateToVerityBluffs_ArmGateBlock
    End

// The Hitmonlee rift is fresh at 9, so this map load gets one tremor on the climb.
CanalaveNorthGateToVerityBluffs_ArmSummitTremor:
    SetVar VAR_MAP_LOCAL_0x01, 1
    Return

CanalaveNorthGateToVerityBluffs_ArmGateBlock:
    SetVar VAR_MAP_LOCAL_0x00, 1
    End

CanalaveNorthGateToVerityBluffs_Policeman:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfLt VAR_ARC2_PROGRESS, 9, CanalaveNorthGateToVerityBluffs_PolicemanBlocked
    Message CanalaveNorthGateToVerityBluffs_Text_Policeman
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveNorthGateToVerityBluffs_PolicemanBlocked:
    Message CanalaveNorthGateToVerityBluffs_Text_PolicemanNeedClearance
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveNorthGateToVerityBluffs_GateBlock:
    LockAll
    GoToIfGe VAR_ARC2_PROGRESS, 9, CanalaveNorthGateToVerityBluffs_GateOpen
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    ApplyMovement LOCALID_POLICEMAN, CanalaveNorthGateToVerityBluffs_Movement_Notice
    ApplyMovement LOCALID_PLAYER, CanalaveNorthGateToVerityBluffs_Movement_PlayerFaceWest
    WaitMovement
    GoToIfEq VAR_0x8005, 26, CanalaveNorthGateToVerityBluffs_PolicemanApproachZ26
    GoToIfEq VAR_0x8005, 28, CanalaveNorthGateToVerityBluffs_PolicemanApproachZ28
    ApplyMovement LOCALID_POLICEMAN, CanalaveNorthGateToVerityBluffs_Movement_PolicemanApproachZ27
    GoTo CanalaveNorthGateToVerityBluffs_GateBlockTalk

CanalaveNorthGateToVerityBluffs_PolicemanApproachZ26:
    ApplyMovement LOCALID_POLICEMAN, CanalaveNorthGateToVerityBluffs_Movement_PolicemanApproachZ26
    GoTo CanalaveNorthGateToVerityBluffs_GateBlockTalk

CanalaveNorthGateToVerityBluffs_PolicemanApproachZ28:
    ApplyMovement LOCALID_POLICEMAN, CanalaveNorthGateToVerityBluffs_Movement_PolicemanApproachZ28

CanalaveNorthGateToVerityBluffs_GateBlockTalk:
    WaitMovement
    Message CanalaveNorthGateToVerityBluffs_Text_PolicemanNeedClearance
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PLAYER, CanalaveNorthGateToVerityBluffs_Movement_StepWest
    WaitMovement
    GoToIfEq VAR_0x8005, 26, CanalaveNorthGateToVerityBluffs_PolicemanReturnZ26
    GoToIfEq VAR_0x8005, 28, CanalaveNorthGateToVerityBluffs_PolicemanReturnZ28
    ApplyMovement LOCALID_POLICEMAN, CanalaveNorthGateToVerityBluffs_Movement_PolicemanReturnZ27
    GoTo CanalaveNorthGateToVerityBluffs_GateBlockEnd

CanalaveNorthGateToVerityBluffs_PolicemanReturnZ26:
    ApplyMovement LOCALID_POLICEMAN, CanalaveNorthGateToVerityBluffs_Movement_PolicemanReturnZ26
    GoTo CanalaveNorthGateToVerityBluffs_GateBlockEnd

CanalaveNorthGateToVerityBluffs_PolicemanReturnZ28:
    ApplyMovement LOCALID_POLICEMAN, CanalaveNorthGateToVerityBluffs_Movement_PolicemanReturnZ28

CanalaveNorthGateToVerityBluffs_GateBlockEnd:
    WaitMovement
    ReleaseAll
    End

CanalaveNorthGateToVerityBluffs_GateOpen:
    SetVar VAR_MAP_LOCAL_0x00, 0
    ReleaseAll
    End

// While the rift is active at the summit (9-14), the Sailor on the mid-tower landing
// warns about the strangers who came through; otherwise he sticks to his normal line.
CanalaveNorthGateToVerityBluffs_Sailor:
    GoToIfLt VAR_ARC2_PROGRESS, 9, CanalaveNorthGateToVerityBluffs_SailorNormal
    GoToIfGe VAR_ARC2_PROGRESS, 15, CanalaveNorthGateToVerityBluffs_SailorNormal
    NPCMessage CanalaveNorthGateToVerityBluffs_Text_SailorRiftWarning
    End

CanalaveNorthGateToVerityBluffs_SailorNormal:
    NPCMessage CanalaveNorthGateToVerityBluffs_Text_Sailor
    End

// One-shot coord event at (25-28,17): the south edge of the east mid-tower landing
// (x25-29, z14-17 in tools/canalave/build_canalave_spiral_tower.py), which is the
// only way from the lower flight (x25-28, z18-22) up past the Sailor at (28,15).
CanalaveNorthGateToVerityBluffs_SummitTremor:
    LockAll
    SetVar VAR_MAP_LOCAL_0x01, 0
    PlaySE SEQ_SE_DP_WALL_HIT2_sseq
    ShakeCamera 16, 2
    PlaySE SEQ_SE_PL_SYUWA_sseq
    FadeScreenOut FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    FadeScreenIn FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    Message CanalaveNorthGateToVerityBluffs_Text_SummitTremor
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_Notice:
    FaceEast
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_PlayerFaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_PolicemanApproachZ26:
    WalkNormalEast 3
    WalkNormalNorth
    FaceEast
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_PolicemanApproachZ27:
    WalkNormalEast 3
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_PolicemanApproachZ28:
    WalkNormalEast 3
    WalkNormalSouth
    FaceEast
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_PolicemanReturnZ26:
    WalkNormalSouth
    WalkNormalWest 3
    FaceEast
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_PolicemanReturnZ27:
    WalkNormalWest 3
    FaceEast
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_PolicemanReturnZ28:
    WalkNormalNorth
    WalkNormalWest 3
    FaceEast
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_StepWest:
    WalkNormalWest
    EndMovement
