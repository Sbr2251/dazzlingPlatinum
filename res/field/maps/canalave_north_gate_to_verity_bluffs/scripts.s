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
    ApplyMovement LOCALID_POLICEMAN, CanalaveNorthGateToVerityBluffs_Movement_Notice
    WaitMovement
    Message CanalaveNorthGateToVerityBluffs_Text_PolicemanNeedClearance
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PLAYER, CanalaveNorthGateToVerityBluffs_Movement_StepWest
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
    EndMovement

    .balign 4, 0
CanalaveNorthGateToVerityBluffs_Movement_StepWest:
    WalkNormalWest
    EndMovement
