#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_north_gate_to_verity_bluffs.h"
#include "res/field/maps/locals/canalave_north_gate_to_verity_bluffs.h"


    ScriptEntry CanalaveNorthGateToVerityBluffs_OnTransition
    ScriptEntry CanalaveNorthGateToVerityBluffs_Policeman
    ScriptEntry CanalaveNorthGateToVerityBluffs_Sailor
    ScriptEntry CanalaveNorthGateToVerityBluffs_GateBlock
    ScriptEntryEnd

CanalaveNorthGateToVerityBluffs_OnTransition:
    SetVar VAR_MAP_LOCAL_0x00, 0
    GoToIfLt VAR_ARC2_PROGRESS, 9, CanalaveNorthGateToVerityBluffs_ArmGateBlock
    End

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

CanalaveNorthGateToVerityBluffs_Sailor:
    NPCMessage CanalaveNorthGateToVerityBluffs_Text_Sailor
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
