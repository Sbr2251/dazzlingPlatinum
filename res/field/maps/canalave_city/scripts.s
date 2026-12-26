#include "macros/scrcmd.inc"
#include "generated/distribution_events.h"
#include "res/text/bank/canalave_city.h"
#include "res/text/bank/menu_entries.h"
#include "res/field/maps/locals/canalave_city.h"


    ScriptEntry CanalaveCity_OnTransition
    ScriptEntry CanalaveCity_CoordEvent_Rival
    ScriptEntry CanalaveCity_RivalBridge
    ScriptEntry CanalaveCity_OnFrame_RivalOutsideGym
    ScriptEntry CanalaveCity_OnFrame_AfterExplosion
    ScriptEntry CanalaveCity_ProfRowan
    ScriptEntry CanalaveCity_Counterpart
    ScriptEntry CanalaveCity_Collector
    ScriptEntry CanalaveCity_PokemonBreederM
    ScriptEntry CanalaveCity_AceTrainerF
    ScriptEntry CanalaveCity_Lass
    ScriptEntry CanalaveCity_Psyduck
    ScriptEntry CanalaveCity_OldMan
    ScriptEntry CanalaveCity_MapSignpost
    ScriptEntry CanalaveCity_GymSignpost
    ScriptEntry CanalaveCity_SignboardCanalaveLibrary
    ScriptEntry CanalaveCity_SignboardSailorEldritchsHouse
    ScriptEntry CanalaveCity_SignboardCanalaveDock
    ScriptEntry CanalaveCity_SignboardHarborInn
    ScriptEntry CanalaveCity_SailorEldritch
    ScriptEntry CanalaveCity_Door
    ScriptEntry CanalaveCity_AskGoingToFullmoonIsland
    ScriptEntry CanalaveCity_OnFrame_AfterDarkrai
    ScriptEntry CanalaveCity_OnLoad
    ScriptEntry CanalaveCity_RivalLibrary
    ScriptEntry CanalaveCity_CineCityEntry
    ScriptEntry CanalaveCity_LookoutSailor
    ScriptEntry CanalaveCity_BlueRoof
    ScriptEntry CanalaveCity_RedRoof
    ScriptEntry CanalaveCity_FlowerStall
    ScriptEntry CanalaveCity_Florist
    ScriptEntry CanalaveCity_PierCyrus
    ScriptEntryEnd

CanalaveCity_OnTransition:
    GoToIfSet FLAG_CINE_VISITED_CANALAVE, CanalaveCity_OnTransition_SkipCine
    SetVar VAR_CINE_CITY_PENDING, 1
CanalaveCity_OnTransition_SkipCine:
    SetFlag FLAG_HIDE_CELESTIC_TOWN_CYNTHIA
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    CallIfEq VAR_DARKRAI_EVENT_STATE, 2, CanalaveCity_ResetDarkraiEventState
    CallIfEq VAR_DARKRAI_EVENT_STATE, 3, CanalaveCity_SetSailorEldritchPositionAfterDarkrai
    Call CanalaveCity_CheckDoDarkraiEvent
    CallIfEq VAR_MAP_LOCAL_0x00, FALSE, CanalaveCity_SetHarborInnDoorClosed
    CallIfEq VAR_MAP_LOCAL_0x00, TRUE, CanalaveCity_ShowNewmoonIslandForestDarkrai
    CallIfEq VAR_CANALAVE_CITY_STATE, 1, CanalaveCity_EnsureRivalBridgeHidden
    CallIfEq VAR_CANALAVE_CITY_STATE, 2, CanalaveCity_SetRivalPositionOutsideGym
    CallIfEq VAR_CANALAVE_CITY_STATE, 4, CanalaveCity_SetUpArc2CyrusOutsideLibrary
    CallIfEq VAR_CANALAVE_CITY_STATE, 5, CanalaveCity_HideProfRowanAndCounterpart
    Call CanalaveCity_CheckShowPierCyrus
    End

CanalaveCity_CheckShowPierCyrus:
    GoToIfUnset FLAG_MISTRAL_ECLIPSE_CLEARED, CanalaveCity_CheckShowPierCyrusDone
    GoToIfSet FLAG_CANALAVE_PIER_CYRUS_SEEN, CanalaveCity_CheckShowPierCyrusDone
    GoToIfGe VAR_CANALAVE_CITY_STATE, 3, CanalaveCity_CheckShowPierCyrusDone
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
CanalaveCity_CheckShowPierCyrusDone:
    Return

CanalaveCity_ResetDarkraiEventState:
    SetVar VAR_DARKRAI_EVENT_STATE, 0
    Return

CanalaveCity_SetSailorEldritchPositionAfterDarkrai:
    SetObjectEventPos LOCALID_SAILOR_ELDRITCH, 55, 716
    SetObjectEventDir LOCALID_SAILOR_ELDRITCH, DIR_EAST
    SetObjectEventMovementType LOCALID_SAILOR_ELDRITCH, MOVEMENT_TYPE_LOOK_EAST
    Return

CanalaveCity_ShowNewmoonIslandForestDarkrai:
    ClearFlag FLAG_HIDE_NEWMOON_ISLAND_FOREST_DARKRAI
    Return

CanalaveCity_SetUpArc2CyrusOutsideLibrary:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    ClearFlag FLAG_HIDE_CANALAVE_CITY_PROF_ROWAN
    ClearFlag FLAG_HIDE_CANALAVE_CITY_COUNTERPART
    SetFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    SetFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_LIBRARY
    SetObjectEventPos LOCALID_ARC2_CYRUS, 37, 723
    SetObjectEventDir LOCALID_ARC2_CYRUS, DIR_NORTH
    SetObjectEventMovementType LOCALID_ARC2_CYRUS, MOVEMENT_TYPE_LOOK_NORTH
    SetObjectEventPos LOCALID_PROF_ROWAN, 38, 721
    SetObjectEventDir LOCALID_PROF_ROWAN, DIR_WEST
    SetObjectEventMovementType LOCALID_PROF_ROWAN, MOVEMENT_TYPE_LOOK_WEST
    SetObjectEventPos LOCALID_COUNTERPART, 39, 721
    SetObjectEventDir LOCALID_COUNTERPART, DIR_WEST
    SetObjectEventMovementType LOCALID_COUNTERPART, MOVEMENT_TYPE_LOOK_WEST
    Return

CanalaveCity_EnsureRivalBridgeHidden:
    SetFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    Return

CanalaveCity_SetRivalPositionOutsideGym:
    ClearFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    SetObjectEventPos LOCALID_RIVAL_BRIDGE, 39, 733
    SetObjectEventDir LOCALID_RIVAL_BRIDGE, DIR_NORTH
    SetObjectEventMovementType LOCALID_RIVAL_BRIDGE, MOVEMENT_TYPE_LOOK_NORTH
    Return

CanalaveCity_HideProfRowanAndCounterpart:
    SetFlag FLAG_HIDE_CANALAVE_CITY_PROF_ROWAN
    SetFlag FLAG_HIDE_CANALAVE_CITY_COUNTERPART
    SetVar VAR_CANALAVE_CITY_STATE, 6
    Return

CanalaveCity_CheckDoDarkraiEvent:
    GoToIfSet FLAG_CAUGHT_DARKRAI, CanalaveCity_SetMapLocalFalse
    GoToIfUnset FLAG_GAME_COMPLETED, CanalaveCity_SetMapLocalFalse
    GetNationalDexEnabled VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, FALSE, CanalaveCity_SetMapLocalFalse
    CheckItem ITEM_MEMBER_CARD, 1, VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, FALSE, CanalaveCity_SetMapLocalFalse
    CheckDistributionEvent DISTRIBUTION_EVENT_DARKRAI, VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, FALSE, CanalaveCity_SetMapLocalFalse
    GoToIfUnset FLAG_WOKE_UP_CANALAVE_CITY_SAILOR_ELDRITCH_HOUSE_LITTLE_BOY, CanalaveCity_SetMapLocalFalse
    SetVar VAR_MAP_LOCAL_0x00, TRUE
    Return

CanalaveCity_SetMapLocalFalse:
    SetVar VAR_MAP_LOCAL_0x00, FALSE
    Return

CanalaveCity_OnLoad:
    Call CanalaveCity_CheckDoDarkraiEvent
    CallIfEq VAR_MAP_LOCAL_0x00, FALSE, CanalaveCity_SetHarborInnDoorClosed
    End

CanalaveCity_SetHarborInnDoorClosed:
    SetBgEventPos 0, 58, 713
    SetWarpEventPos WARP_CANALAVE_CITY_HARBOR_INN, 59, 712
    Return

CanalaveCity_DrawbridgeHeldForMistral:
    LockAll
    Message CanalaveCity_Text_MistralBridgeHold
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_StepEastOffBridge
    WaitMovement
    ReleaseAll
    End

    .balign 4, 0
CanalaveCity_Movement_StepEastOffBridge:
    WalkNormalEast
    EndMovement

CanalaveCity_CoordEvent_Rival:
    GoToIfUnset FLAG_MISTRAL_ECLIPSE_CLEARED, CanalaveCity_DrawbridgeHeldForMistral
    LockAll
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GetPlayerDir VAR_0x8006
    GoToIfLe VAR_0x8005, 693, CanalaveCity_RivalNorthBridge
    GoToIfEq VAR_0x8006, DIR_EAST, CanalaveCity_RivalSouthBridgeEast
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerFaceWest
    WaitMovement
    SetObjectEventPos LOCALID_RIVAL_BRIDGE, 34, 736
    SetObjectEventDir LOCALID_RIVAL_BRIDGE, DIR_NORTH
    SetObjectEventMovementType LOCALID_RIVAL_BRIDGE, MOVEMENT_TYPE_LOOK_NORTH
    ClearFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    AddObject LOCALID_RIVAL_BRIDGE
    GoToIfEq VAR_0x8005, 723, CanalaveCity_RivalSouthWestZ723
    GoToIfEq VAR_0x8005, 724, CanalaveCity_RivalSouthWestZ724
    GoToIfEq VAR_0x8005, 725, CanalaveCity_RivalSouthWestZ725
    GoTo CanalaveCity_RivalSouthWestZ726

CanalaveCity_RivalSouthWestZ723:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthWestNoticeZ723
    GoTo CanalaveCity_RivalApproachEast5

CanalaveCity_RivalSouthWestZ724:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthWestNoticeZ724
    GoTo CanalaveCity_RivalApproachEast5

CanalaveCity_RivalSouthWestZ725:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthWestNoticeZ725
    GoTo CanalaveCity_RivalApproachEast5

CanalaveCity_RivalSouthWestZ726:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthWestNoticeZ726
    GoTo CanalaveCity_RivalApproachEast5

CanalaveCity_RivalSouthBridgeEast:
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerFaceEast
    WaitMovement
    SetObjectEventPos LOCALID_RIVAL_BRIDGE, 61, 714
    SetObjectEventDir LOCALID_RIVAL_BRIDGE, DIR_SOUTH
    SetObjectEventMovementType LOCALID_RIVAL_BRIDGE, MOVEMENT_TYPE_LOOK_SOUTH
    ClearFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    AddObject LOCALID_RIVAL_BRIDGE
    GoToIfEq VAR_0x8005, 723, CanalaveCity_RivalSouthEastZ723
    GoToIfEq VAR_0x8005, 724, CanalaveCity_RivalSouthEastZ724
    GoToIfEq VAR_0x8005, 725, CanalaveCity_RivalSouthEastZ725
    GoTo CanalaveCity_RivalSouthEastZ726

CanalaveCity_RivalSouthEastZ723:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthEastNoticeZ723
    GoTo CanalaveCity_RivalApproachWest4

CanalaveCity_RivalSouthEastZ724:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthEastNoticeZ724
    GoTo CanalaveCity_RivalApproachWest4

CanalaveCity_RivalSouthEastZ725:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthEastNoticeZ725
    GoTo CanalaveCity_RivalApproachWest4

CanalaveCity_RivalSouthEastZ726:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthEastNoticeZ726
    GoTo CanalaveCity_RivalApproachWest4

CanalaveCity_RivalNorthBridge:
    GoToIfEq VAR_0x8006, DIR_EAST, CanalaveCity_RivalNorthBridgeEast
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerFaceWest
    WaitMovement
    SetObjectEventPos LOCALID_RIVAL_BRIDGE, 36, 702
    SetObjectEventDir LOCALID_RIVAL_BRIDGE, DIR_NORTH
    SetObjectEventMovementType LOCALID_RIVAL_BRIDGE, MOVEMENT_TYPE_LOOK_NORTH
    ClearFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    AddObject LOCALID_RIVAL_BRIDGE
    GoToIfEq VAR_0x8005, 691, CanalaveCity_RivalNorthWestZ691
    GoToIfEq VAR_0x8005, 692, CanalaveCity_RivalNorthWestZ692
    GoTo CanalaveCity_RivalNorthWestZ693

CanalaveCity_RivalNorthWestZ691:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalNorthWestNoticeZ691
    GoTo CanalaveCity_RivalApproachEast5

CanalaveCity_RivalNorthWestZ692:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalNorthWestNoticeZ692
    GoTo CanalaveCity_RivalApproachEast5

CanalaveCity_RivalNorthWestZ693:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalNorthWestNoticeZ693
    GoTo CanalaveCity_RivalApproachEast5

CanalaveCity_RivalNorthBridgeEast:
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerFaceEast
    WaitMovement
    SetObjectEventPos LOCALID_RIVAL_BRIDGE, 60, 702
    SetObjectEventDir LOCALID_RIVAL_BRIDGE, DIR_NORTH
    SetObjectEventMovementType LOCALID_RIVAL_BRIDGE, MOVEMENT_TYPE_LOOK_NORTH
    ClearFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    AddObject LOCALID_RIVAL_BRIDGE
    GoToIfEq VAR_0x8005, 691, CanalaveCity_RivalNorthEastZ691
    GoToIfEq VAR_0x8005, 692, CanalaveCity_RivalNorthEastZ692
    GoTo CanalaveCity_RivalNorthEastZ693

CanalaveCity_RivalNorthEastZ691:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalNorthEastNoticeZ691
    GoTo CanalaveCity_RivalApproachWest5

CanalaveCity_RivalNorthEastZ692:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalNorthEastNoticeZ692
    GoTo CanalaveCity_RivalApproachWest5

CanalaveCity_RivalNorthEastZ693:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalNorthEastNoticeZ693
    GoTo CanalaveCity_RivalApproachWest5

CanalaveCity_RivalApproachEast5:
    WaitMovement
    CallCommonScript CommonScript_SetRivalBGM
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalWalkEast5
    WaitMovement
    GoTo CanalaveCity_RivalBridgeEnter

CanalaveCity_RivalApproachWest4:
    WaitMovement
    CallCommonScript CommonScript_SetRivalBGM
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalWalkWest4
    WaitMovement
    GoTo CanalaveCity_RivalBridgeEnter

CanalaveCity_RivalApproachWest5:
    WaitMovement
    CallCommonScript CommonScript_SetRivalBGM
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalWalkWest5
    WaitMovement

CanalaveCity_RivalBridgeEnter:
    BufferRivalName 0
    BufferPlayerName 1
    Message CanalaveCity_Text_CheckIfYoureReady
    CloseMessage
    GetPlayerStarterSpecies VAR_RESULT
    GoToIfEq VAR_RESULT, SPECIES_TURTWIG, CanalaveCity_StartRivalBattleTurtwig
    GoToIfEq VAR_RESULT, SPECIES_CHIMCHAR, CanalaveCity_StartRivalBattleChimchar
    GoTo CanalaveCity_StartRivalBattlePiplup

CanalaveCity_StartRivalBattlePiplup:
    StartTrainerBattle TRAINER_RIVAL_CANALAVE_CITY_PIPLUP
    GoTo CanalaveCity_PostRivalBattle

CanalaveCity_StartRivalBattleTurtwig:
    StartTrainerBattle TRAINER_RIVAL_CANALAVE_CITY_TURTWIG
    GoTo CanalaveCity_PostRivalBattle

CanalaveCity_StartRivalBattleChimchar:
    StartTrainerBattle TRAINER_RIVAL_CANALAVE_CITY_CHIMCHAR
    GoTo CanalaveCity_PostRivalBattle

CanalaveCity_PostRivalBattle:
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, CanalaveCity_BlackOut
    CallIfEq VAR_ARC1_PROGRESS, 13, CanalaveCity_Arc1AdvanceAfterRival
    BufferRivalName 0
    Message CanalaveCity_Text_TrainAtIronIsland
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, CanalaveCity_RivalEclipseYes
    BufferRivalName 0
    Message CanalaveCity_Text_Arc1EclipseNo
    GoTo CanalaveCity_RivalBridgeWrapUp

CanalaveCity_RivalEclipseYes:
    BufferRivalName 0
    Message CanalaveCity_Text_Arc1EclipseYes

CanalaveCity_RivalBridgeWrapUp:
    BufferRivalName 0
    Message CanalaveCity_Text_Arc1GoChallengeCheren
    WaitButton
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GetPlayerDir VAR_0x8006
    GoToIfLe VAR_0x8005, 693, CanalaveCity_RivalNorthBridgeLeave
    GoToIfEq VAR_0x8006, DIR_EAST, CanalaveCity_RivalSouthBridgeLeaveEast
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalBridgeLeave
    GoTo CanalaveCity_RivalBridgeFinish

CanalaveCity_RivalSouthBridgeLeaveEast:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalSouthBridgeLeaveEast
    GoTo CanalaveCity_RivalBridgeFinish

CanalaveCity_RivalNorthBridgeLeave:
    GoToIfEq VAR_0x8006, DIR_EAST, CanalaveCity_RivalNorthBridgeLeaveEast
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalNorthBridgeLeaveWest
    GoTo CanalaveCity_RivalBridgeFinish

CanalaveCity_RivalNorthBridgeLeaveEast:
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalNorthBridgeLeaveEast

CanalaveCity_RivalBridgeFinish:
    WaitMovement
    RemoveObject LOCALID_RIVAL_BRIDGE
    SetVar VAR_CANALAVE_CITY_STATE, 1
    ReleaseAll
    End

CanalaveCity_BlackOut:
    SetFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    BlackOutFromBattle
    ReleaseAll
    End

CanalaveCity_Arc1AdvanceAfterRival:
    SetVar VAR_ARC1_PROGRESS, 14
    Return

    .balign 4, 0
CanalaveCity_Movement_PlayerFaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_PlayerFaceEast:
    FaceEast
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthWestNoticeZ723:
    WalkFastNorth 13
    WalkFastEast 7
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthWestNoticeZ724:
    WalkFastNorth 12
    WalkFastEast 7
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthWestNoticeZ725:
    WalkFastNorth 11
    WalkFastEast 7
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthWestNoticeZ726:
    WalkFastNorth 10
    WalkFastEast 7
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthEastNoticeZ723:
    WalkFastSouth 9
    WalkFastWest 9
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthEastNoticeZ724:
    WalkFastSouth 10
    WalkFastWest 9
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthEastNoticeZ725:
    WalkFastSouth 11
    WalkFastWest 9
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthEastNoticeZ726:
    WalkFastSouth 12
    WalkFastWest 9
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalNorthWestNoticeZ691:
    WalkFastNorth 11
    WalkFastEast 6
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalNorthWestNoticeZ692:
    WalkFastNorth 10
    WalkFastEast 6
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalNorthWestNoticeZ693:
    WalkFastNorth 9
    WalkFastEast 6
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalNorthEastNoticeZ691:
    WalkFastNorth 11
    WalkFastWest 6
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalNorthEastNoticeZ692:
    WalkFastNorth 10
    WalkFastWest 6
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalNorthEastNoticeZ693:
    WalkFastNorth 9
    WalkFastWest 6
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalWalkEast5:
    WalkFastEast 5
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalWalkWest4:
    WalkFastWest 4
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalWalkWest5:
    WalkFastWest 5
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalBridgeLeave:
    WalkFastWest 12
    WalkFastSouth 13
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalSouthBridgeLeaveEast:
    WalkFastEast 13
    WalkFastNorth 9
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalNorthBridgeLeaveWest:
    WalkFastWest 11
    WalkFastSouth 11
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalNorthBridgeLeaveEast:
    WalkFastEast 11
    WalkFastSouth 11
    EndMovement

CanalaveCity_RivalBridge:
    NPCMessage CanalaveCity_Text_TrainAtIronIsland
    End

CanalaveCity_OnFrame_RivalOutsideGym:
    LockAll
    BufferRivalName 0
    BufferPlayerName 1
    Message CanalaveCity_Text_ComeToLibrary
    CloseMessage
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_RivalWalkToLibrary
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerWatchRivalWalkToLibrary
    WaitMovement
    LoadDoorAnimation 1, 22, 5, 14, ANIMATION_TAG_DOOR_1
    PlayDoorOpenAnimation ANIMATION_TAG_DOOR_1
    WaitForAnimation ANIMATION_TAG_DOOR_1
    ApplyMovement LOCALID_RIVAL_BRIDGE, CanalaveCity_Movement_EnterDoor
    WaitMovement
    PlayDoorCloseAnimation ANIMATION_TAG_DOOR_1
    WaitForAnimation ANIMATION_TAG_DOOR_1
    UnloadAnimation ANIMATION_TAG_DOOR_1
    RemoveObject LOCALID_RIVAL_BRIDGE
    SetVar VAR_CANALAVE_CITY_STATE, 3
    SetVar VAR_CANALAVE_LIBRARY_STATE, 1
    ReleaseAll
    End

    .balign 4, 0
CanalaveCity_Movement_RivalWalkToLibrary:
    WalkFastSouth
    WalkFastWest 5
    WalkFastNorth 11
    WalkFastEast 3
    WalkFastNorth 4
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_PlayerWatchRivalWalkToLibrary:
    Delay8 2
    WalkOnSpotNormalWest
    Delay8 4
    WalkOnSpotNormalNorth
    EndMovement

// Scene 2.3 (Cyrus Battle 1) outside Canalave Library when VAR_CANALAVE_CITY_STATE == 4 (VAR_ARC2_PROGRESS == 3).
CanalaveCity_OnFrame_AfterExplosion:
    LockAll
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerStepOutFromLibrary
    ApplyMovement LOCALID_ARC2_CYRUS, CanalaveCity_Movement_CyrusStepToPlayer
    WaitMovement
    Message CanalaveCity_Text_Arc2CyrusLongTime
    WaitButton
    CloseMessage
    GetPlayerStarterSpecies VAR_RESULT
    GoToIfEq VAR_RESULT, SPECIES_TURTWIG, CanalaveCity_Arc2CyrusBattleTurtwig
    GoToIfEq VAR_RESULT, SPECIES_CHIMCHAR, CanalaveCity_Arc2CyrusBattleChimchar
    GoTo CanalaveCity_Arc2CyrusBattlePiplup
    End

CanalaveCity_Arc2CyrusBattleTurtwig:
    StartTrainerBattle TRAINER_CYRUS_ARC2_1_TURTWIG
    GoTo CanalaveCity_Arc2CyrusBattleEnd
    End

CanalaveCity_Arc2CyrusBattleChimchar:
    StartTrainerBattle TRAINER_CYRUS_ARC2_1_CHIMCHAR
    GoTo CanalaveCity_Arc2CyrusBattleEnd
    End

CanalaveCity_Arc2CyrusBattlePiplup:
    StartTrainerBattle TRAINER_CYRUS_ARC2_1_PIPLUP
    GoTo CanalaveCity_Arc2CyrusBattleEnd
    End

CanalaveCity_Arc2CyrusBattleLost:
    ReturnToField
    FadeScreenIn
    WaitFadeScreen
    HealParty
    Return

CanalaveCity_Arc2CyrusBattleEnd:
    CheckWonBattle VAR_RESULT
    CallIfEq VAR_RESULT, FALSE, CanalaveCity_Arc2CyrusBattleLost
    Message CanalaveCity_Text_Arc2CyrusItListened
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_COUNTERPART, CanalaveCity_Movement_CounterpartWalkOnSpotWest
    WaitMovement
    PlaySE SEQ_SE_DP_BEEP_sseq
    BufferCounterpartName 7
    Message CanalaveCity_Text_Arc2AliceSpikedNortheast
    WaitButton
    CloseMessage
    Message CanalaveCity_Text_Arc2CyrusMeetAtRavagedPath
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PROF_ROWAN, CanalaveCity_Movement_ProfRowanWalkOnSpotWest
    WaitMovement
    BufferCounterpartName 7
    Message CanalaveCity_Text_Arc2RowanTakeSpiralTower
    WaitButton
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_ARC2_CYRUS
    RemoveObject LOCALID_PROF_ROWAN
    RemoveObject LOCALID_COUNTERPART
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetFlag FLAG_HIDE_CANALAVE_CITY_PROF_ROWAN
    SetFlag FLAG_HIDE_CANALAVE_CITY_COUNTERPART
    ClearFlag FLAG_HIDE_SANDGEM_TOWN_LAB_PROF_ROWAN
    SetVar VAR_ARC2_PROGRESS, 9
    SetVar VAR_CANALAVE_CITY_STATE, 6
    WaitTime 15, VAR_RESULT
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

    .balign 4, 0
CanalaveCity_Movement_PlayerStepOutFromLibrary:
    WalkNormalSouth 2
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_CyrusStepToPlayer:
    WalkNormalNorth
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_CounterpartWalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_ProfRowanWalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_ProfRowanWalkOnSpotSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_ProfRowanWalkOnSpotNorth:
    Delay8 2
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_SailorToWalkProfRowan:
    WalkFastWest 5
    WalkFastNorth 2
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_SailorLeave:
    WalkFastSouth 6
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalWalkOnSpotNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_RivalLeaveAfterExplosion:
    WalkFastSouth 3
    WalkFastEast 9
    EndMovement

CanalaveCity_ProfRowan:
    NPCMessage CanalaveCity_Text_WhatIsTakingPlace
    End

CanalaveCity_Counterpart:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GetPlayerGender VAR_RESULT
    GoToIfEq VAR_RESULT, GENDER_MALE, CanalaveCity_DawnGoingToLakeVerity
    GoTo CanalaveCity_LucasGoingToLakeVerity

CanalaveCity_DawnGoingToLakeVerity:
    Message CanalaveCity_Text_DawnGoingToLakeVerity
    GoTo CanalaveCity_CounterpartEnd

CanalaveCity_LucasGoingToLakeVerity:
    Message CanalaveCity_Text_LucasGoingToLakeVerity
    GoTo CanalaveCity_CounterpartEnd

CanalaveCity_CounterpartEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_Collector:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_LAKE_VALOR_EXPLODED, CanalaveCity_TremorWasNoQuake
    Message CanalaveCity_Text_YourClothesLookDamp
    GoTo CanalaveCity_NPCEnd

CanalaveCity_TremorWasNoQuake:
    Message CanalaveCity_Text_TremorWasNoQuake
    GoTo CanalaveCity_NPCEnd

CanalaveCity_NPCEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_PokemonBreederM:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_LAKE_VALOR_EXPLODED, CanalaveCity_WhatWasThatTremor
    GoToIfBadgeAcquired BADGE_ID_COAL, CanalaveCity_ImpatientBoyAtLibrary
    GoTo CanalaveCity_WelcomeToCanalCity
    End

CanalaveCity_WelcomeToCanalCity:
    Message CanalaveCity_Text_WelcomeToCanalCity
    GoTo CanalaveCity_NPCEnd
    End

CanalaveCity_WhatWasThatTremor:
    Message CanalaveCity_Text_WhatWasThatTremor
    GoTo CanalaveCity_NPCEnd
    End

CanalaveCity_ImpatientBoyAtLibrary:
    GoToIfNe VAR_CANALAVE_CITY_STATE, 3, CanalaveCity_WelcomeToCanalCity
    Message CanalaveCity_Text_ImpatientBoyAtLibrary
    GoTo CanalaveCity_NPCEnd
    End

CanalaveCity_AceTrainerF:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_LAKE_VALOR_EXPLODED, CanalaveCity_ExplosionAtLakeValor
    Message CanalaveCity_Text_GoingToStudy
    GoTo CanalaveCity_NPCEnd

CanalaveCity_ExplosionAtLakeValor:
    Message CanalaveCity_Text_ExplosionAtLakeValor
    GoTo CanalaveCity_NPCEnd

CanalaveCity_Lass:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_LAKE_VALOR_EXPLODED, CanalaveCity_CouldntForetellTremor
    Message CanalaveCity_Text_PsyduckIsVeryClose
    GoTo CanalaveCity_NPCEnd

CanalaveCity_CouldntForetellTremor:
    Message CanalaveCity_Text_CouldntForetellTremor
    GoTo CanalaveCity_NPCEnd

CanalaveCity_Psyduck:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_LAKE_VALOR_EXPLODED, CanalaveCity_PsyduckCryGuaagwa
    PlayCry SPECIES_PSYDUCK
    Message CanalaveCity_Text_PsyduckCryGua
    GoTo CanalaveCity_NPCEnd

CanalaveCity_PsyduckCryGuaagwa:
    PlayCry SPECIES_PSYDUCK
    Message CanalaveCity_Text_PsyduckCryGuaagwa
    GoTo CanalaveCity_NPCEnd

CanalaveCity_OldMan:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_LAKE_VALOR_EXPLODED, CanalaveCity_WhatCouldExplode
    Message CanalaveCity_Text_WorkOutAtIronIsland
    GoTo CanalaveCity_NPCEnd

CanalaveCity_WhatCouldExplode:
    Message CanalaveCity_Text_WhatCouldExplode
    GoTo CanalaveCity_NPCEnd

CanalaveCity_MapSignpost:
    ShowMapSign CanalaveCity_Text_MapSign
    End

CanalaveCity_GymSignpost:
    ShowScrollingSign CanalaveCity_Text_SignPokemonGym
    End

CanalaveCity_SignboardCanalaveLibrary:
    ShowLandmarkSign CanalaveCity_Text_SignCanalaveLibrary
    End

CanalaveCity_SignboardSailorEldritchsHouse:
    ShowLandmarkSign CanalaveCity_Text_SignSailorEldritchsHouse
    End

CanalaveCity_SignboardCanalaveDock:
    ShowLandmarkSign CanalaveCity_Text_SignCanalaveDock
    End

CanalaveCity_SignboardHarborInn:
    Call CanalaveCity_CheckDoDarkraiEvent
    GoToIfEq VAR_MAP_LOCAL_0x00, FALSE, CanalaveCity_SignboardHarborInnFaded
    ShowScrollingSign CanalaveCity_Text_SignHarborInn
    End

CanalaveCity_SignboardHarborInnFaded:
    ShowScrollingSign CanalaveCity_Text_SignHarborInnFaded
    End

CanalaveCity_Door:
    EventMessage CanalaveCity_Text_DoorIsTightlyShut
    End

CanalaveCity_SailorEldritch:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GetPlayerDir VAR_0x8004
    FacePlayer
    GoToIfEq VAR_LUNAR_WING_EVENT_STATE, 2, CanalaveCity_AskGoingToFullmoonIsland
    GoToIfBadgeAcquired BADGE_ID_FEN, CanalaveCity_SailorEldritchMenu
    Message CanalaveCity_Text_RoughSwellsNeedFenBadge
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_SailorEldritchMenu:
    Message CanalaveCity_Text_DoYouWannaSetSail
    InitGlobalTextMenu 1, 1, 0, VAR_RESULT
    AddMenuEntryImm MenuEntries_Text_CanalaveDock_IronIsland, 0
    CallIfSet FLAG_TALKED_TO_CANALAVE_CITY_SAILOR_ELDRITCH_HOUSE_LITTLE_BOY, CanalaveCity_AddMenuEntryFullmoonIsland
    CallIfSet FLAG_TRAVELED_TO_NEWMOON_ISLAND, CanalaveCity_AddMenuEntryNewmoonIsland
    AddMenuEntryImm MenuEntries_Text_CanalaveDock_Exit, 4
    ShowMenu
    GoToIfEq VAR_RESULT, 0, CanalaveCity_TakeShipToIronIsland
    GoToIfEq VAR_RESULT, 1, CanalaveCity_TakeShipToFullmoonIsland
    GoToIfEq VAR_RESULT, 2, CanalaveCity_TakeShipToNewmoonIsland
    GoToIfEq VAR_RESULT, 3, CanalaveCity_DontTakeShip
    GoTo CanalaveCity_DontTakeShip
    End

CanalaveCity_AddMenuEntryNewmoonIsland:
    AddMenuEntryImm MenuEntries_Text_CanalaveDock_NewmoonIsland, 2
    Return

CanalaveCity_AddMenuEntryFullmoonIsland:
    AddMenuEntryImm MenuEntries_Text_CanalaveDock_FullmoonIsland, 1
    Return

CanalaveCity_TakeShipToIronIsland:
    Call CanalaveCity_SailorEldritchEnterShip
    CallIfEq VAR_0x8004, DIR_SOUTH, CanalaveCity_PlayerEnterShipSouth
    CallIfEq VAR_0x8004, DIR_EAST, CanalaveCity_PlayerEnterShipEast
    CallIfEq VAR_0x8004, DIR_NORTH, CanalaveCity_PlayerEnterShipNorth
    TakeShipFromCanalave DIR_EAST, MAP_HEADER_IRON_ISLAND, 100, 502
    ReleaseAll
    End

CanalaveCity_TakeShipToFullmoonIsland:
    Call CanalaveCity_SailorEldritchEnterShip
    CallIfEq VAR_0x8004, DIR_SOUTH, CanalaveCity_PlayerEnterShipSouth
    CallIfEq VAR_0x8004, DIR_EAST, CanalaveCity_PlayerEnterShipEast
    CallIfEq VAR_0x8004, DIR_NORTH, CanalaveCity_PlayerEnterShipNorth
    TakeShipFromCanalave DIR_WEST, MAP_HEADER_FULLMOON_ISLAND, 39, 277
    ReleaseAll
    End

CanalaveCity_TakeShipToNewmoonIsland:
    Call CanalaveCity_SailorEldritchEnterShip
    CallIfEq VAR_0x8004, DIR_SOUTH, CanalaveCity_PlayerEnterShipSouth
    CallIfEq VAR_0x8004, DIR_EAST, CanalaveCity_PlayerEnterShipEast
    CallIfEq VAR_0x8004, DIR_NORTH, CanalaveCity_PlayerEnterShipNorth
    TakeShipFromCanalave DIR_EAST, MAP_HEADER_NEWMOON_ISLAND, 152, 277
    ReleaseAll
    End

CanalaveCity_DontTakeShip:
    Message CanalaveCity_Text_TellWheneverSetSail
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_SailorEldritchEnterShip:
    Message CanalaveCity_Text_AnchorsAweigh
    CloseMessage
    ApplyMovement LOCALID_SAILOR_ELDRITCH, CanalaveCity_Movement_SailorEldritchFaceEast
    WaitMovement
    PlaySE SEQ_SE_DP_KAIDAN2_sseq
    ApplyMovement LOCALID_SAILOR_ELDRITCH, CanalaveCity_Movement_SetInvisible
    WaitMovement
    Return

CanalaveCity_PlayerEnterShipSouth:
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerWalkToShipSouth
    WaitMovement
    PlaySE SEQ_SE_DP_KAIDAN2_sseq
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_SetInvisible
    WaitMovement
    Return

CanalaveCity_PlayerEnterShipEast:
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerWalkToShipEast
    WaitMovement
    PlaySE SEQ_SE_DP_KAIDAN2_sseq
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_SetInvisible
    WaitMovement
    Return

CanalaveCity_PlayerEnterShipNorth:
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_PlayerWalkToShipNorth
    WaitMovement
    PlaySE SEQ_SE_DP_KAIDAN2_sseq
    ApplyMovement LOCALID_PLAYER, CanalaveCity_Movement_SetInvisible
    WaitMovement
    Return

    .balign 4, 0
CanalaveCity_Movement_SailorEldritchFaceEast:
    FaceEast
    Delay15
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_SetInvisible:
    SetInvisible
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_PlayerWalkToShipSouth:
    WalkNormalSouth
    FaceEast
    Delay15
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_PlayerWalkToShipEast:
    WalkNormalEast
    Delay15
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_PlayerWalkToShipNorth:
    WalkNormalNorth
    FaceEast
    Delay15
    EndMovement

CanalaveCity_AskGoingToFullmoonIsland:
    CheckItem ITEM_LUNAR_WING, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, TRUE, CanalaveCity_TakeLunarWingToSon
    Message CanalaveCity_Text_GoingToFullmoonIsland
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, CanalaveCity_CountingOnYou
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveCity_IllBeWaiting
    End

CanalaveCity_CountingOnYou:
    Message CanalaveCity_Text_CountingOnYou
    CloseMessage
    GoTo CanalaveCity_TakeShipToFullmoonIsland

CanalaveCity_IllBeWaiting:
    Message CanalaveCity_Text_IllBeWaiting
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_TakeLunarWingToSon:
    Message CanalaveCity_Text_TakeLunarWingToSon
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_OnFrame_AfterDarkrai:
    LockAll
    ApplyMovement LOCALID_SAILOR_ELDRITCH, CanalaveCity_Movement_SailorEldritchNoticeWalkToPlayer
    WaitMovement
    Message CanalaveCity_Text_AsleepForLongTime
    CloseMessage
    ApplyMovement LOCALID_SAILOR_ELDRITCH, CanalaveCity_Movement_SailorEldritchLeave
    WaitMovement
    RemoveObject LOCALID_SAILOR_ELDRITCH
    SetObjectEventPos LOCALID_SAILOR_ELDRITCH, 45, 750
    SetObjectEventDir LOCALID_SAILOR_ELDRITCH, DIR_WEST
    SetObjectEventMovementType LOCALID_SAILOR_ELDRITCH, MOVEMENT_TYPE_LOOK_WEST
    AddObject LOCALID_SAILOR_ELDRITCH
    SetVar VAR_DARKRAI_EVENT_STATE, 4
    ReleaseAll
    End

    .balign 4, 0
CanalaveCity_Movement_SailorEldritchNoticeWalkToPlayer:
    EmoteExclamationMark
    WalkNormalEast 3
    WalkNormalNorth
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_SailorEldritchLeave:
    WalkNormalSouth
    WalkNormalWest 3
    WalkNormalSouth 12
    EndMovement

CanalaveCity_RivalLibrary:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoTo CanalaveCity_EnterLibrary
    End

CanalaveCity_EnterLibrary:
    BufferRivalName 0
    Message CanalaveCity_Text_RivalTooSlowMoveIt
    CloseMessage
    ApplyMovement LOCALID_RIVAL_LIBRARY, CanalaveCity_Movement_FaceNorth
    WaitMovement
    LoadDoorAnimation 1, 22, 5, 14, ANIMATION_TAG_DOOR_1
    PlayDoorOpenAnimation ANIMATION_TAG_DOOR_1
    WaitForAnimation ANIMATION_TAG_DOOR_1
    ApplyMovement LOCALID_RIVAL_LIBRARY, CanalaveCity_Movement_EnterDoor
    WaitMovement
    PlayDoorCloseAnimation ANIMATION_TAG_DOOR_1
    WaitForAnimation ANIMATION_TAG_DOOR_1
    UnloadAnimation ANIMATION_TAG_DOOR_1
    RemoveObject LOCALID_RIVAL_LIBRARY
    ReleaseAll
    End

    .balign 4, 0
CanalaveCity_Movement_FaceNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
CanalaveCity_Movement_EnterDoor:
    WalkNormalNorth
    SetInvisible
    EndMovement

// City-entry cinematic (lane cine): on the first entry per save, a short
// pull-back and slow return while player input waits (LockAll). No-ops
// when OverworldCinematics is off.
CanalaveCity_CineCityEntry:
    SetVar VAR_CINE_CITY_PENDING, 0
    GoToIfSet FLAG_CINE_VISITED_CANALAVE, CanalaveCity_CineCityEntryDone
    SetFlag FLAG_CINE_VISITED_CANALAVE
    LockAll
    CineCamTo 0, 0, 700, 53, 0, 11, 80, 1
    CineWaitCamera
    CineCamReturn 70, 1
    CineWaitCamera
    ReleaseAll
CanalaveCity_CineCityEntryDone:
    End

CanalaveCity_LookoutSailor:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_SQ_CANALAVE_NOTES_DONE, CanalaveCity_LookoutSailorDone
    GoToIfSet FLAG_SQ_CANALAVE_NOTES_REPLIED, CanalaveCity_LookoutSailorComplete
    GoToIfSet FLAG_SQ_CANALAVE_NOTES_ACTIVE, CanalaveCity_LookoutSailorReminder
    SetFlag FLAG_SQ_CANALAVE_NOTES_ACTIVE
    Message CanalaveCity_Text_LookoutSailor
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_LookoutSailorReminder:
    Message CanalaveCity_Text_LookoutSailorReminder
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_LookoutSailorComplete:
    Message CanalaveCity_Text_LookoutSailorComplete
    SetVar VAR_0x8004, ITEM_METRONOME
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, CanalaveCity_BagIsFull
    SetFlag FLAG_SQ_CANALAVE_NOTES_DONE
    CallCommonScript CommonScript_AddItemQuantity
    Message CanalaveCity_Text_LookoutSailorAfter
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_LookoutSailorDone:
    Message CanalaveCity_Text_LookoutSailorDone
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_BlueRoof:
    EventMessage CanalaveCity_Text_BlueRoof
    End

CanalaveCity_RedRoof:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    GoToIfSet FLAG_SQ_CANALAVE_COMPASS_DONE, CanalaveCity_RedRoofFlavor
    GoToIfSet FLAG_SQ_CANALAVE_COMPASS_FOUND, CanalaveCity_RedRoofFlavor
    GoToIfUnset FLAG_SQ_CANALAVE_COMPASS_ACTIVE, CanalaveCity_RedRoofFlavor
    Message CanalaveCity_Text_RedRoofChartCue
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_RedRoofFlavor:
    Message CanalaveCity_Text_RedRoof
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_FlowerStall:
    EventMessage CanalaveCity_Text_FlowerStall
    End

CanalaveCity_Florist:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_SQ_CANALAVE_ALPHA_DONE, CanalaveCity_FloristDone
    GoToIfSet FLAG_ALPHA_ROUTE_218_FIRST_DEFEATED, CanalaveCity_FloristComplete
    GoToIfSet FLAG_SQ_CANALAVE_ALPHA_ACTIVE, CanalaveCity_FloristReminder
    SetFlag FLAG_SQ_CANALAVE_ALPHA_ACTIVE
    Message CanalaveCity_Text_FloristOffer
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_FloristReminder:
    Message CanalaveCity_Text_FloristReminder
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_FloristComplete:
    Message CanalaveCity_Text_FloristComplete
    SetVar VAR_0x8004, ITEM_MIRACLE_SEED
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, CanalaveCity_BagIsFull
    SetFlag FLAG_SQ_CANALAVE_ALPHA_DONE
    CallCommonScript CommonScript_AddItemQuantity
    Message CanalaveCity_Text_FloristAfter
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_FloristDone:
    Message CanalaveCity_Text_FloristAfter
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveCity_BagIsFull:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
    End

CanalaveCity_PierCyrus:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message CanalaveCity_Text_PierCyrusTower
    WaitButton
    CloseMessage
    FacePlayer
    Message CanalaveCity_Text_PierCyrusGym
    WaitButton
    CloseMessage
    SetFlag FLAG_CANALAVE_PIER_CYRUS_SEEN
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_CANALAVE_PIER_CYRUS
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    WaitTime 15, VAR_RESULT
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End
