#include "macros/scrcmd.inc"
#include "res/text/bank/veilstone_city.h"
#include "res/field/maps/locals/veilstone_city.h"


    ScriptEntry VeilstoneCity_OnTransition
    ScriptEntry VeilstoneCity_Guitarist1
    ScriptEntry VeilstoneCity_Guitarist2
    ScriptEntry VeilstoneCity_PokefanM
    ScriptEntry VeilstoneCity_BattleGirl1
    ScriptEntry VeilstoneCity_Roughneck1
    ScriptEntry VeilstoneCity_Roughneck2
    ScriptEntry VeilstoneCity_Lady
    ScriptEntry VeilstoneCity_BattleGirl2
    ScriptEntry VeilstoneCity_CoordEvent_GruntBlockWarehouse
    ScriptEntry VeilstoneCity_GruntMWarehouseNorth
    ScriptEntry VeilstoneCity_GruntMWarehouseSouth
    ScriptEntry VeilstoneCity_GruntMStorageKey
    ScriptEntry VeilstoneCity_GruntMSoutheast
    ScriptEntry VeilstoneCity_CoordEvent_CrasherWake
    ScriptEntry VeilstoneCity_Counterpart
    ScriptEntry VeilstoneCity_MapSignpost
    ScriptEntry VeilstoneCity_GymSignpost
    ScriptEntry VeilstoneCity_SignboardGalacticWarehouse
    ScriptEntry VeilstoneCity_SignboardGalacticBuilding
    ScriptEntry VeilstoneCity_SignboardDepartmentStore
    ScriptEntry VeilstoneCity_SignboardGameCorner
    ScriptEntry VeilstoneCity_SignboardPrizeExchange
    ScriptEntry VeilstoneCity_SignboardLakeValor
    ScriptEntry VeilstoneCity_DeoxysMeteoriteSpeed
    ScriptEntry VeilstoneCity_DeoxysMeteoriteDefense
    ScriptEntry VeilstoneCity_DeoxysMeteoriteAttack
    ScriptEntry VeilstoneCity_DeoxysMeteoriteNormal
    ScriptEntry VeilstoneCity_OnFrame_CounterpartNeedsHelp
    ScriptEntry VeilstoneCity_Looker
    ScriptEntry VeilstoneCity_Guitarist3
    ScriptEntry VeilstoneCity_BattleGirl3
    ScriptEntry VeilstoneCity_Arc2LookerCheck
    ScriptEntry VeilstoneCity_Arc2LookerTalk
    ScriptEntry VeilstoneCity_Arc2Maylene
    ScriptEntry VeilstoneCity_Arc2Cyrus
    ScriptEntry VeilstoneCity_Arc2StoneBox
    ScriptEntry VeilstoneCity_CineCityEntry
    ScriptEntryEnd

VeilstoneCity_OnTransition:
    GoToIfSet FLAG_CINE_VISITED_VEILSTONE, VeilstoneCity_OnTransition_SkipCine
    SetVar VAR_CINE_CITY_PENDING, 1
VeilstoneCity_OnTransition_SkipCine:
    Call VeilstoneCity_Arc2OnTransition
    CallIfSet FLAG_VEILSTONE_CITY_GRUNT_DROPPED_STORAGE_KEY, VeilstoneCity_SetLookerPositionAtGalacticBuilding
    CallIfGe VAR_VEILSTONE_CITY_COUNTERPART_NEEDS_HELP_STATE, 2, VeilstoneCity_SetCounterpartPositionAtWarehouse
    GetPlayerGender VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, GENDER_MALE, VeilstoneCity_SetCounterpartGraphicsDawn
    GoToIfEq VAR_MAP_LOCAL_0x00, GENDER_FEMALE, VeilstoneCity_SetCounterpartGraphicsLucas
    End

VeilstoneCity_SetCounterpartPositionAtWarehouse:
    SetObjectEventPos LOCALID_COUNTERPART, 696, 596
    SetObjectEventMovementType LOCALID_COUNTERPART, MOVEMENT_TYPE_LOOK_EAST
    SetObjectEventDir LOCALID_COUNTERPART, DIR_EAST
    Return

VeilstoneCity_SetCounterpartGraphicsDawn:
    SetVar VAR_OBJ_GFX_ID_0, OBJ_EVENT_GFX_PLAYER_F
    End

VeilstoneCity_SetCounterpartGraphicsLucas:
    SetVar VAR_OBJ_GFX_ID_0, OBJ_EVENT_GFX_PLAYER_M
    End

VeilstoneCity_SetLookerPositionAtGalacticBuilding:
    SetObjectEventPos LOCALID_LOOKER, 717, 593
    SetObjectEventMovementType LOCALID_LOOKER, MOVEMENT_TYPE_LOOK_NORTH
    SetObjectEventDir LOCALID_LOOKER, DIR_NORTH
    Return

VeilstoneCity_CoordEvent_CrasherWake:
    LockAll
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartNoticePlayerBeforeGym
    WaitMovement
    CallCommonScript CommonScript_SetCounterpartBGM
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8004, 681, VeilstoneCity_CounterpartWalkToPlayerX681
    CallIfEq VAR_0x8004, 682, VeilstoneCity_CounterpartWalkToPlayerX682
    CallIfEq VAR_0x8004, 683, VeilstoneCity_CounterpartWalkToPlayerX683
    CallIfEq VAR_0x8004, 684, VeilstoneCity_CounterpartWalkToPlayerX684
    GetPlayerGender VAR_0x8004
    CallIfEq VAR_0x8004, GENDER_MALE, VeilstoneCity_DawnWillYouTakeTheGymChallenge
    CallIfEq VAR_0x8004, GENDER_FEMALE, VeilstoneCity_LucasWillYouTakeOnTheGymLeader
    CloseMessage
    CallCommonScript CommonScript_FadeToDefaultMusic
    LoadDoorAnimation 21, 19, 12, 3, ANIMATION_TAG_DOOR_1
    PlayDoorOpenAnimation ANIMATION_TAG_DOOR_1
    WaitForAnimation ANIMATION_TAG_DOOR_1
    ClearFlag FLAG_HIDE_VEILSTONE_CRASHER_WAKE
    AddObject LOCALID_CRASHER_WAKE
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeExitGym
    WaitMovement
    PlayDoorCloseAnimation ANIMATION_TAG_DOOR_1
    WaitForAnimation ANIMATION_TAG_DOOR_1
    UnloadAnimation ANIMATION_TAG_DOOR_1
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartFaceCrasherWake
    WaitMovement
    Message VeilstoneCity_Text_CrashCrashCrasherWake
    CloseMessage
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeNoticePlayer
    WaitMovement
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8004, 681, VeilstoneCity_CrasherWakeWalkToPlayerX681
    CallIfEq VAR_0x8004, 682, VeilstoneCity_CrasherWakeWalkToPlayerX682
    CallIfEq VAR_0x8004, 683, VeilstoneCity_CrasherWakeWalkToPlayerX683
    CallIfEq VAR_0x8004, 684, VeilstoneCity_CrasherWakeWalkToPlayerX684
    Message VeilstoneCity_Text_YoureChallengingTheGymLeader
    Message VeilstoneCity_Text_ImCrasherWakeOfPastoriaGym
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8004, 681, VeilstoneCity_CrasherWakeLeaveX681
    CallIfEq VAR_0x8004, 682, VeilstoneCity_CrasherWakeLeaveX682
    CallIfEq VAR_0x8004, 683, VeilstoneCity_CrasherWakeLeaveX683
    CallIfEq VAR_0x8004, 684, VeilstoneCity_CrasherWakeLeaveX684
    RemoveObject LOCALID_CRASHER_WAKE
    WaitTime 20, VAR_RESULT
    GetPlayerGender VAR_0x8004
    CallIfEq VAR_0x8004, GENDER_MALE, VeilstoneCity_DawnGoodLuck
    CallIfEq VAR_0x8004, GENDER_FEMALE, VeilstoneCity_LucasGoodLuck
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8004, 681, VeilstoneCity_CounterpartLeaveX681
    CallIfEq VAR_0x8004, 682, VeilstoneCity_CounterpartLeaveX682
    CallIfEq VAR_0x8004, 683, VeilstoneCity_CounterpartLeaveX683
    CallIfEq VAR_0x8004, 684, VeilstoneCity_CounterpartLeaveX684
    RemoveObject LOCALID_COUNTERPART
    SetVar VAR_VEILSTONE_CITY_CRASHER_WAKE_STATE, 1
    ReleaseAll
    End

VeilstoneCity_DawnWillYouTakeTheGymChallenge:
    BufferPlayerName 0
    Message VeilstoneCity_Text_DawnWillYouTakeTheGymChallenge
    Return

VeilstoneCity_LucasWillYouTakeOnTheGymLeader:
    BufferPlayerName 0
    Message VeilstoneCity_Text_LucasWillYouTakeOnTheGymLeader
    Return

VeilstoneCity_DawnGoodLuck:
    BufferPlayerName 0
    Message VeilstoneCity_Text_DawnDotDotDot
    CloseMessage
    WaitTime 15, VAR_RESULT
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerFaceCounterpartAfterCrasherWake
    WaitMovement
    Message VeilstoneCity_Text_DawnGoodLuck
    Return

VeilstoneCity_LucasGoodLuck:
    BufferPlayerName 0
    Message VeilstoneCity_Text_LucasDotDotDot
    CloseMessage
    WaitTime 15, VAR_RESULT
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerFaceCounterpartAfterCrasherWake
    WaitMovement
    Message VeilstoneCity_Text_LucasGoodLuck
    Return

VeilstoneCity_CounterpartWalkToPlayerX681:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkToPlayerX681
    WaitMovement
    Return

VeilstoneCity_CounterpartWalkToPlayerX682:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkToPlayerX682
    WaitMovement
    Return

VeilstoneCity_CounterpartWalkToPlayerX683:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkToPlayerX683
    WaitMovement
    Return

VeilstoneCity_CounterpartWalkToPlayerX684:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkToPlayerX684
    WaitMovement
    Return

VeilstoneCity_CrasherWakeWalkToPlayerX681:
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeWalkToPlayerX681
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWatchCrasherWakeWalkToPlayerX681
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCrasherWakeWalkToPlayerX681
    WaitMovement
    Return

VeilstoneCity_CrasherWakeWalkToPlayerX682:
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeWalkToPlayerX682
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWatchCrasherWakeWalkToPlayerX682
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCrasherWakeWalkToPlayerX682
    WaitMovement
    Return

VeilstoneCity_CrasherWakeWalkToPlayerX683:
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeWalkToPlayerX683
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWatchCrasherWakeWalkToPlayerX683
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCrasherWakeWalkToPlayerX683
    WaitMovement
    Return

VeilstoneCity_CrasherWakeWalkToPlayerX684:
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeWalkToPlayerX684
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWatchCrasherWakeWalkToPlayerX684
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCrasherWakeWalkToPlayerX684
    WaitMovement
    Return

VeilstoneCity_CrasherWakeLeaveX681:
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeLeaveX681
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWatchCrasherWakeLeave
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCrasherWakeLeave
    WaitMovement
    Return

VeilstoneCity_CrasherWakeLeaveX682:
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeLeaveX682
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWatchCrasherWakeLeave
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCrasherWakeLeave
    WaitMovement
    Return

VeilstoneCity_CrasherWakeLeaveX683:
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeLeaveX683
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWatchCrasherWakeLeave
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCrasherWakeLeave
    WaitMovement
    Return

VeilstoneCity_CrasherWakeLeaveX684:
    ApplyMovement LOCALID_CRASHER_WAKE, VeilstoneCity_Movement_CrasherWakeLeaveX684
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWatchCrasherWakeLeave
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCrasherWakeLeave
    WaitMovement
    Return

VeilstoneCity_CounterpartLeaveX681:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartLeaveWest
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCounterpartLeaveWest
    WaitMovement
    Return

VeilstoneCity_CounterpartLeaveX682:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartLeaveWest
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCounterpartLeaveWest
    WaitMovement
    Return

VeilstoneCity_CounterpartLeaveX683:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartLeaveEast
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCounterpartLeaveEast
    WaitMovement
    Return

VeilstoneCity_CounterpartLeaveX684:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartLeaveEast
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchCounterpartLeaveEast
    WaitMovement
    Return

    .balign 4, 0
VeilstoneCity_Movement_CounterpartNoticePlayerBeforeGym:
    Delay8
    WalkOnSpotNormalSouth
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkToPlayerX681:
    WalkNormalWest
    WalkNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkToPlayerX682:
    WalkNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkToPlayerX683:
    WalkNormalEast
    WalkNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkToPlayerX684:
    WalkNormalEast 2
    WalkNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartFaceCrasherWake:
    WalkOnSpotFastNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWatchCrasherWakeWalkToPlayerX681:
    Delay8 4
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWatchCrasherWakeWalkToPlayerX682:
    Delay8 3
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWatchCrasherWakeWalkToPlayerX683:
    Delay8 2
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWatchCrasherWakeWalkToPlayerX684:
    Delay8 4
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartLeaveWest:
    WalkNormalEast
    WalkNormalSouth 9
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartLeaveEast:
    WalkNormalWest
    WalkNormalSouth 9
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWatchCrasherWakeLeave:
    Delay8
    WalkOnSpotNormalSouth
    EndMovement

VeilstoneCity_Movement_Unused:
    Delay8
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchCrasherWakeWalkToPlayerX681:
    Delay8 4
    Delay4
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchCrasherWakeWalkToPlayerX682:
    Delay8 3
    Delay4
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchCrasherWakeWalkToPlayerX683:
    Delay8 2
    Delay4
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchCrasherWakeWalkToPlayerX684:
    Delay8 4
    Delay4
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerFaceCounterpartAfterCrasherWake:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchCounterpartLeaveWest:
    Delay8 2
    WalkOnSpotNormalEast
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchCounterpartLeaveEast:
    Delay8 2
    WalkOnSpotNormalWest
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchCrasherWakeLeave:
    Delay8
    Delay4
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeExitGym:
    WalkNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeNoticePlayer:
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeWalkToPlayerX681:
    WalkNormalSouth 4
    WalkNormalWest 2
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeWalkToPlayerX682:
    WalkNormalSouth 4
    WalkNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeWalkToPlayerX683:
    WalkNormalSouth 4
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeWalkToPlayerX684:
    WalkNormalSouth
    WalkNormalWest
    WalkNormalSouth 3
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeLeaveX681:
    WalkNormalSouth 8
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeLeaveX682:
    WalkNormalSouth 8
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeLeaveX683:
    WalkNormalSouth 8
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CrasherWakeLeaveX684:
    WalkNormalSouth 8
    EndMovement

VeilstoneCity_Counterpart:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GetPlayerGender VAR_0x8004
    GoToIfEq VAR_0x8004, GENDER_MALE, VeilstoneCity_Dawn
    GoToIfEq VAR_0x8004, GENDER_FEMALE, VeilstoneCity_Lucas
    End

VeilstoneCity_Dawn:
    BufferPlayerName 0
    Message VeilstoneCity_Text_DawnAskForHelp
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, VeilstoneCity_DawnAcceptTeamUp
    GoTo VeilstoneCity_DawnDeclineTeamUp

VeilstoneCity_DawnAcceptTeamUp:
    Message VeilstoneCity_Text_DawnTeamUp
    GoTo VeilstoneCity_WarehouseScene

VeilstoneCity_DawnDeclineTeamUp:
    Message VeilstoneCity_Text_DawnIllBeWaiting
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_Lucas:
    BufferPlayerName 0
    Message VeilstoneCity_Text_LucasAskForHelp
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, VeilstoneCity_LucasAcceptTeamUp
    GoTo VeilstoneCity_LucasDeclineTeamUp

VeilstoneCity_LucasAcceptTeamUp:
    Message VeilstoneCity_Text_LucasTeamUp
    GoTo VeilstoneCity_WarehouseScene

VeilstoneCity_LucasDeclineTeamUp:
    Message VeilstoneCity_Text_LucasIllBeWaiting
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_WarehouseScene:
    CloseMessage
    GetPlayerDir VAR_RESULT
    CallIfEq VAR_RESULT, DIR_EAST, VeilstoneCity_PlayerAndCounterpartWalkToGruntsEast
    CallIfEq VAR_RESULT, DIR_SOUTH, VeilstoneCity_PlayerAndCounterpartWalkToGruntsSouth
    CallIfEq VAR_RESULT, DIR_NORTH, VeilstoneCity_PlayerAndCounterpartWalkToGruntsNorth
    Call VeilstoneCity_SetPlayerCounterpartPartnerTeam
    StartTagBattle VAR_0x8004, TRAINER_GALACTIC_GRUNT_VEILSTONE_CITY_1, TRAINER_GALACTIC_GRUNT_VEILSTONE_CITY_2
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VeilstoneCity_BlackOut
    Message VeilstoneCity_Text_AwwThatStinks
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8005, 595, VeilstoneCity_GruntMWarehouseSouthWalkOnSpotWest
    CallIfEq VAR_0x8005, 597, VeilstoneCity_GruntMWarehouseNorthWalkOnSpotWest
    Message VeilstoneCity_Text_TakeYourPokedex
    CloseMessage
    WaitTime 15, VAR_RESULT
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8005, 595, VeilstoneCity_GruntMWarehouseNorthLeave
    CallIfEq VAR_0x8005, 597, VeilstoneCity_GruntMWarehouseNorthLeave2
    RemoveObject LOCALID_GRUNT_M_WAREHOUSE_NORTH
    Message VeilstoneCity_Text_WeWillRunLikeGrunts
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8005, 595, VeilstoneCity_GruntMWarehouseSouthLeave
    CallIfEq VAR_0x8005, 597, VeilstoneCity_GruntMWarehouseSouthLeave2
    RemoveObject LOCALID_GRUNT_M_WAREHOUSE_SOUTH
    GetPlayerGender VAR_0x8004
    CallIfEq VAR_0x8004, GENDER_MALE, VeilstoneCity_DawnWhatsGoingOn
    CallIfEq VAR_0x8004, GENDER_FEMALE, VeilstoneCity_LucasWhatsGoingOnHere
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8005, 595, VeilstoneCity_PlayerAndCounterpartFaceEachOtherZ595
    CallIfEq VAR_0x8005, 597, VeilstoneCity_PlayerAndCounterpartFaceEachOtherZ597
    WaitTime 10, VAR_RESULT
    BufferPlayerName 0
    GetPlayerGender VAR_0x8004
    CallIfEq VAR_0x8004, GENDER_MALE, VeilstoneCity_DawnThankYouSincerely
    CallIfEq VAR_0x8004, GENDER_FEMALE, VeilstoneCity_LucasThanksHonestly
    CloseMessage
    WaitTime 15, VAR_RESULT
    ClearFlag FLAG_HIDE_VEILSTONE_CITY_LOOKER
    SetObjectEventPos LOCALID_LOOKER, 692, 606
    AddObject LOCALID_LOOKER
    CallCommonScript CommonScript_SetLookerBGM
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerEnterAfterBattle
    WaitMovement
    Message VeilstoneCity_Text_HaveNoFear
    CloseMessage
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartFaceLooker
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerFaceLooker
    WaitMovement
    GetPlayerGender VAR_0x8004
    CallIfEq VAR_0x8004, GENDER_MALE, VeilstoneCity_DawnFunnyManFromJubilife
    CallIfEq VAR_0x8004, GENDER_FEMALE, VeilstoneCity_LucasWeirdoFromJubilife
    Message VeilstoneCity_Text_YouInsultMeToMyFace
    GetPlayerGender VAR_0x8004
    CallIfEq VAR_0x8004, GENDER_MALE, VeilstoneCity_DawnIShouldBeGoingNow
    CallIfEq VAR_0x8004, GENDER_FEMALE, VeilstoneCity_LucasIllBeGoingNow
    CloseMessage
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartLeaveAfterBattle
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerWatchCounterpartLeave
    WaitMovement
    RemoveObject LOCALID_COUNTERPART
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 595, VeilstoneCity_LookerWalkToPlayerZ595
    GoToIfEq VAR_0x8005, 597, VeilstoneCity_LookerWalkToPlayerZ597
    End

VeilstoneCity_LookerWalkToPlayerZ595:
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerFaceLookerSouth
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerWalkToPlayerZ595
    WaitMovement
    GoTo VeilstoneCity_WellTakeALook
    End

VeilstoneCity_LookerWalkToPlayerZ597:
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerFaceLookerNorth
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerWalkToPlayerZ597
    WaitMovement
    GoTo VeilstoneCity_WellTakeALook
    End

VeilstoneCity_WellTakeALook:
    Message VeilstoneCity_Text_WellTakeALook
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 595, VeilstoneCity_EnterWarehouseZ595
    GoToIfEq VAR_0x8005, 597, VeilstoneCity_EnterWarehouseZ597
    End

VeilstoneCity_Unused:
    SetObjectEventPos LOCALID_LOOKER, 692, 603
    Return

VeilstoneCity_Unused2:
    SetObjectEventPos LOCALID_LOOKER, 692, 605
    Return

VeilstoneCity_EnterWarehouseZ595:
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerEnterWarehouse
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerEnterWarehouseZ595
    WaitMovement
    GoTo VeilstoneCity_WarpToWarehouse
    End

VeilstoneCity_EnterWarehouseZ597:
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerEnterWarehouse
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerEnterWarehouseZ597
    WaitMovement
    GoTo VeilstoneCity_WarpToWarehouse
    End

VeilstoneCity_WarpToWarehouse:
    SetFlag FLAG_HIDE_PASTORIA_CITY_RIVAL
    SetFlag FLAG_HIDE_VEILSTONE_CITY_LOOKER
    ClearFlag FLAG_HIDE_VEILSTONE_CITY_GALACTIC_WAREHOUSE_LOOKER
    SetVar VAR_VEILSTONE_CITY_GALACTIC_WAREHOUSE_STATE, 1
    PlaySE SEQ_SE_DP_KAIDAN2_sseq
    FadeScreenOut
    WaitFadeScreen
    Warp MAP_HEADER_VEILSTONE_CITY_GALACTIC_WAREHOUSE, 8, 11, DIR_NORTH
    FadeScreenIn
    WaitFadeScreen
    End

VeilstoneCity_SetPlayerCounterpartPartnerTeam:
    GetPlayerGender VAR_RESULT
    GoToIfEq VAR_RESULT, GENDER_MALE, VeilstoneCity_SetDawnPartnerTeam
    GoToIfEq VAR_RESULT, GENDER_FEMALE, VeilstoneCity_SetLucasPartnerTeam
    End

VeilstoneCity_SetDawnPartnerTeam:
    GetPlayerStarterSpecies VAR_RESULT
    SetVar VAR_0x8004, TRAINER_DAWN_VEILSTONE_CITY_CHIMCHAR
    GoToIfEq VAR_RESULT, SPECIES_CHIMCHAR, VeilstoneCity_SetCounterpartPartnerTeamReturn
    SetVar VAR_0x8004, TRAINER_DAWN_VEILSTONE_CITY_PIPLUP
    GoToIfEq VAR_RESULT, SPECIES_PIPLUP, VeilstoneCity_SetCounterpartPartnerTeamReturn
    SetVar VAR_0x8004, TRAINER_DAWN_VEILSTONE_CITY_TURTWIG
    Return

VeilstoneCity_SetLucasPartnerTeam:
    GetPlayerStarterSpecies VAR_RESULT
    SetVar VAR_0x8004, TRAINER_LUCAS_VEILSTONE_CITY_CHIMCHAR
    GoToIfEq VAR_RESULT, SPECIES_CHIMCHAR, VeilstoneCity_SetCounterpartPartnerTeamReturn
    SetVar VAR_0x8004, TRAINER_LUCAS_VEILSTONE_CITY_PIPLUP
    GoToIfEq VAR_RESULT, SPECIES_PIPLUP, VeilstoneCity_SetCounterpartPartnerTeamReturn
    SetVar VAR_0x8004, TRAINER_LUCAS_VEILSTONE_CITY_TURTWIG
    Return

VeilstoneCity_SetCounterpartPartnerTeamReturn:
    Return

VeilstoneCity_PlayerAndCounterpartWalkToGruntsEast:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkToGruntEast
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWalkToGruntEast
    WaitMovement
    Return

VeilstoneCity_PlayerAndCounterpartWalkToGruntsSouth:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkToGruntSouth
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWalkToGruntSouth
    WaitMovement
    Return

VeilstoneCity_PlayerAndCounterpartWalkToGruntsNorth:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkToGruntNorth
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWalkToGruntNorth
    WaitMovement
    Return

VeilstoneCity_GruntMWarehouseSouthWalkOnSpotWest:
    ApplyMovement LOCALID_GRUNT_M_WAREHOUSE_SOUTH, VeilstoneCity_Movement_GruntWalkOnSpotWest
    WaitMovement
    Return

VeilstoneCity_GruntMWarehouseNorthWalkOnSpotWest:
    ApplyMovement LOCALID_GRUNT_M_WAREHOUSE_NORTH, VeilstoneCity_Movement_GruntWalkOnSpotWest
    WaitMovement
    Return

VeilstoneCity_GruntMWarehouseNorthLeave:
    ApplyMovement LOCALID_GRUNT_M_WAREHOUSE_NORTH, VeilstoneCity_Movement_GruntMWarehouseNorthLeave
    WaitMovement
    Return

VeilstoneCity_GruntMWarehouseNorthLeave2:
    ApplyMovement LOCALID_GRUNT_M_WAREHOUSE_NORTH, VeilstoneCity_Movement_GruntMWarehouseNorthLeave
    WaitMovement
    Return

VeilstoneCity_GruntMWarehouseSouthLeave:
    ApplyMovement LOCALID_GRUNT_M_WAREHOUSE_SOUTH, VeilstoneCity_Movement_GruntMWarehouseSouthLeave
    WaitMovement
    Return

VeilstoneCity_GruntMWarehouseSouthLeave2:
    ApplyMovement LOCALID_GRUNT_M_WAREHOUSE_SOUTH, VeilstoneCity_Movement_GruntMWarehouseSouthLeave
    WaitMovement
    Return

VeilstoneCity_DawnWhatsGoingOn:
    Message VeilstoneCity_Text_DawnWhatsGoingOn
    Return

VeilstoneCity_LucasWhatsGoingOnHere:
    Message VeilstoneCity_Text_LucasWhatsGoingOnHere
    Return

VeilstoneCity_DawnThankYouSincerely:
    Message VeilstoneCity_Text_DawnThankYouSincerely
    Return

VeilstoneCity_LucasThanksHonestly:
    Message VeilstoneCity_Text_LucasThanksHonestly
    Return

VeilstoneCity_DawnFunnyManFromJubilife:
    Message VeilstoneCity_Text_DawnFunnyManFromJubilife
    Return

VeilstoneCity_LucasWeirdoFromJubilife:
    Message VeilstoneCity_Text_LucasWeirdoFromJubilife
    Return

VeilstoneCity_DawnIShouldBeGoingNow:
    Message VeilstoneCity_Text_DawnIShouldBeGoingNow
    Return

VeilstoneCity_LucasIllBeGoingNow:
    Message VeilstoneCity_Text_LucasIllBeGoingNow
    Return

VeilstoneCity_PlayerAndCounterpartFaceEachOtherZ595:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkOnSpotNorth
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWalkOnSpotSouth
    WaitMovement
    Return

VeilstoneCity_PlayerAndCounterpartFaceEachOtherZ597:
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartWalkOnSpotSouth
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWalkOnSpotNorth
    WaitMovement
    Return

VeilstoneCity_BlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
VeilstoneCity_Movement_LookerEnterAfterBattle:
    WalkFastNorth 10
    WalkFastEast 3
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_LookerWatchCounterpartLeave:
    Delay8 2
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_LookerWalkToPlayerZ595:
    WalkNormalEast
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_LookerWalkToPlayerZ597:
    WalkNormalEast
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_LookerEnterWarehouse:
    WalkNormalEast 5
    WalkNormalNorth 4
    SetInvisible
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkToGruntEast:
    WalkNormalSouth
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkToGruntSouth:
    WalkNormalSouth
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkToGruntNorth:
    WalkNormalNorth
    WalkOnSpotNormalEast
    EndMovement

VeilstoneCity_Movement_Unused2:
    Delay4
    WalkOnSpotNormalWest
    EmoteExclamationMark
    Delay8
    EndMovement

VeilstoneCity_Movement_Unused3:
    WalkNormalWest 4
    EndMovement

VeilstoneCity_Movement_Unused4:
    WalkNormalSouth 2
    WalkNormalWest 2
    WalkNormalSouth 6
    EndMovement

VeilstoneCity_Movement_Unused5:
    Delay8
    WalkOnSpotNormalNorth
    WalkOnSpotNormalWest
    EndMovement

VeilstoneCity_Movement_Unused6:
    Delay8
    WalkOnSpotNormalSouth
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkOnSpotNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartWalkOnSpotSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartFaceLooker:
    WalkOnSpotFastWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartLeaveAfterBattle:
    WalkNormalWest 3
    WalkNormalSouth 10
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWalkToGruntEast:
    WalkNormalNorth
    WalkNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWalkToGruntSouth:
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWalkToGruntNorth:
    WalkOnSpotNormalEast
    EndMovement

VeilstoneCity_Movement_Unused7:
    Delay8
    WalkOnSpotNormalSouth
    WalkOnSpotNormalWest
    EndMovement

VeilstoneCity_Movement_Unused8:
    Delay8
    WalkOnSpotNormalNorth
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWalkOnSpotSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWalkOnSpotNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerFaceLooker:
    WalkOnSpotNormalWest
    EndMovement

VeilstoneCity_Movement_Unused9:
    Delay8
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerFaceLookerSouth:
    Delay8
    FaceSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerFaceLookerNorth:
    Delay8
    FaceNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerEnterWarehouseZ595:
    WalkNormalSouth
    WalkNormalEast 5
    WalkNormalNorth 5
    SetInvisible
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerEnterWarehouseZ597:
    WalkNormalNorth
    WalkNormalEast 5
    WalkNormalNorth 5
    SetInvisible
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_GruntWalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_GruntMWarehouseNorthLeave:
    WalkFastEast 4
    WalkFastNorth 4
    WalkOnSpotFastNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_GruntMWarehouseSouthLeave:
    WalkFastEast 4
    WalkFastNorth 6
    WalkOnSpotFastNorth
    EndMovement

VeilstoneCity_Guitarist1:
    NPCMessage VeilstoneCity_Text_GalacticHasHMInWarehouse
    End

VeilstoneCity_Guitarist2:
    NPCMessage VeilstoneCity_Text_AClownIsGivingAwayCoinCases
    End

VeilstoneCity_PokefanM:
    NPCMessage VeilstoneCity_Text_GameCornerIsDangerous
    End

VeilstoneCity_BattleGirl1:
    NPCMessage VeilstoneCity_Text_IGotATMFromGameCorner
    End

VeilstoneCity_Roughneck1:
    NPCMessage VeilstoneCity_Text_MayleneIsVeilstonesGymLeader
    End

VeilstoneCity_Roughneck2:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_RECEIVED_VEILSTONE_CITY_TM63, VeilstoneCity_EmbargoMakesItemsUnusable
    Message VeilstoneCity_Text_VeilstoneIsTheCityOfStone
    SetVar VAR_0x8004, ITEM_TM63
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, VeilstoneCity_BagIsFull
    CallCommonScript CommonScript_AddItemQuantity
    SetFlag FLAG_RECEIVED_VEILSTONE_CITY_TM63
    GoTo VeilstoneCity_EmbargoMakesItemsUnusable

VeilstoneCity_EmbargoMakesItemsUnusable:
    Message VeilstoneCity_Text_EmbargoMakesItemsUnusable
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_BagIsFull:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_Lady:
    NPCMessage VeilstoneCity_Text_ICameToShopAtDepartmentStore
    End

VeilstoneCity_BattleGirl2:
    NPCMessage VeilstoneCity_Text_IBoughtANewParasol
    End

VeilstoneCity_CoordEvent_GruntBlockWarehouse:
    LockAll
    ApplyMovement LOCALID_GRUNT_M_WAREHOUSE_NORTH, VeilstoneCity_Movement_GruntFaceSouth
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerFaceNorth
    WaitMovement
    Message VeilstoneCity_Text_Arc2DepotGuard
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_GRUNT_M_WAREHOUSE_NORTH, VeilstoneCity_Movement_GruntPushPlayerBack
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerGetPushed
    WaitMovement
    ReleaseAll
    End

    .balign 4, 0
VeilstoneCity_Movement_PlayerFaceNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_GruntFaceSouth:
    WalkOnSpotNormalSouth
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_GruntPushPlayerBack:
    WalkFastSouth
    WalkOnSpotNormalWest
    Delay8 2
    WalkNormalNorth
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerGetPushed:
    WalkNormalWest
    EndMovement

VeilstoneCity_GruntMWarehouseNorth:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message VeilstoneCity_Text_Arc2DepotGuard
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End
    GoToIfBadgeAcquired BADGE_ID_COBBLE, VeilstoneCity_YouveBroughtYourBuddy
    Message VeilstoneCity_Text_ThisIsGalacticsWarehouse2
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_YouveBroughtYourBuddy:
    Message VeilstoneCity_Text_YouveBroughtYourBuddy
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_GruntMWarehouseSouth:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message VeilstoneCity_Text_Arc2DepotGuard
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End
    GoToIfBadgeAcquired BADGE_ID_COBBLE, VeilstoneCity_WellTakeYouOn
    Message VeilstoneCity_Text_ThisIsTheAwesomeWarehouse
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_WellTakeYouOn:
    Message VeilstoneCity_Text_WellTakeYouOn
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_GruntMStorageKey:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message VeilstoneCity_Text_LookAtThoseAntennae
    CloseMessage
    FacePlayer
    ApplyMovement LOCALID_GRUNT_M_STORAGE_KEY, VeilstoneCity_Movement_GruntMStorageKeyNoticePlayer
    WaitMovement
    Message VeilstoneCity_Text_IKnowNothingAboutStorageKey
    CloseMessage
    SetFlag FLAG_VEILSTONE_CITY_GRUNT_DROPPED_STORAGE_KEY
    SetObjectEventPos LOCALID_LOOKER, 723, 601
    SetObjectEventMovementType LOCALID_LOOKER, MOVEMENT_TYPE_LOOK_NORTH
    SetObjectEventDir LOCALID_LOOKER, DIR_NORTH
    ClearFlag FLAG_HIDE_VEILSTONE_CITY_LOOKER
    AddObject LOCALID_LOOKER
    GetPlayerDir VAR_RESULT
    GoToIfEq VAR_RESULT, DIR_NORTH, VeilstoneCity_GruntMStorageKeyLeaveNorth
    GoToIfEq VAR_RESULT, DIR_SOUTH, VeilstoneCity_GruntMStorageKeyLeaveSouth
    GoToIfEq VAR_RESULT, DIR_WEST, VeilstoneCity_GruntMStorageKeyLeaveWest
    GoToIfEq VAR_RESULT, DIR_EAST, VeilstoneCity_GruntMStorageKeyLeaveEast
    End

VeilstoneCity_GruntMStorageKeyLeaveNorth:
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchGruntMStorageKeyLeaveNorth
    ApplyMovement LOCALID_GRUNT_M_STORAGE_KEY, VeilstoneCity_Movement_GruntMStorageKeyLeaveNorthSouthEast
    WaitMovement
    CallCommonScript CommonScript_SetLookerBGM
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerEnterNorth
    WaitMovement
    GoTo VeilstoneCity_RemoveGruntMStorageKey
    End

VeilstoneCity_GruntMStorageKeyLeaveSouth:
    ApplyMovement LOCALID_GRUNT_M_STORAGE_KEY, VeilstoneCity_Movement_GruntMStorageKeyLeaveNorthSouthEast
    WaitMovement
    CallCommonScript CommonScript_SetLookerBGM
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerEnterSouth
    WaitMovement
    GoTo VeilstoneCity_RemoveGruntMStorageKey
    End

VeilstoneCity_GruntMStorageKeyLeaveEast:
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchGruntMStorageKeyLeaveEast
    ApplyMovement LOCALID_GRUNT_M_STORAGE_KEY, VeilstoneCity_Movement_GruntMStorageKeyLeaveNorthSouthEast
    WaitMovement
    CallCommonScript CommonScript_SetLookerBGM
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerEnterEast
    WaitMovement
    GoTo VeilstoneCity_RemoveGruntMStorageKey
    End

VeilstoneCity_GruntMStorageKeyLeaveWest:
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Movement_PlayerWatchGruntMStorageKeyLeaveWest
    ApplyMovement LOCALID_GRUNT_M_STORAGE_KEY, VeilstoneCity_Movement_GruntMStorageKeyLeaveWest
    WaitMovement
    CallCommonScript CommonScript_SetLookerBGM
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerEnterWest
    WaitMovement
    GoTo VeilstoneCity_RemoveGruntMStorageKey
    End

VeilstoneCity_RemoveGruntMStorageKey:
    RemoveObject LOCALID_GRUNT_M_STORAGE_KEY
    GoTo VeilstoneCity_AskWillYouEnterTheHideout
    End

VeilstoneCity_AskWillYouEnterTheHideout:
    Message VeilstoneCity_Text_WillYouEnterTheHideout
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, VeilstoneCity_WeWillMeetInside
    GoTo VeilstoneCity_SneakingInIsDaunting
    End

VeilstoneCity_WeWillMeetInside:
    SetVar VAR_VEILSTONE_CITY_GALACTIC_WAREHOUSE_STATE, 3
    SetFlag FLAG_AGREED_WITH_LOOKER_TO_ENTER_HIDEOUT
    Message VeilstoneCity_Text_WeWillMeetInside
    CloseMessage
    CallCommonScript CommonScript_FadeToDefaultMusic_4
    ReleaseAll
    End

VeilstoneCity_SneakingInIsDaunting:
    Message VeilstoneCity_Text_SneakingInIsDaunting
    WaitButton
    CloseMessage
    CallCommonScript CommonScript_FadeToDefaultMusic_4
    ReleaseAll
    End

    .balign 4, 0
VeilstoneCity_Movement_GruntMStorageKeyNoticePlayer:
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_GruntMStorageKeyLeaveNorthSouthEast:
    WalkFastEast
    WalkFastSouth 2
    WalkFastEast
    WalkFastSouth 9
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_GruntMStorageKeyLeaveWest:
    WalkFastSouth 2
    WalkFastEast 2
    WalkFastSouth 9
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchGruntMStorageKeyLeaveNorth:
    Delay8
    WalkOnSpotNormalEast
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchGruntMStorageKeyLeaveEast:
    Delay8 2
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_PlayerWatchGruntMStorageKeyLeaveWest:
    Delay8
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_LookerEnterSouth:
    WalkNormalNorth 6
    WalkNormalWest 2
    WalkNormalNorth 2
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_LookerEnterNorth:
    WalkNormalNorth 6
    WalkNormalWest 2
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_LookerEnterEast:
    WalkNormalNorth 6
    WalkNormalWest 3
    WalkNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_LookerEnterWest:
    WalkNormalNorth 6
    WalkNormalWest
    WalkNormalNorth
    EndMovement

VeilstoneCity_Looker:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    ApplyMovement LOCALID_LOOKER, VeilstoneCity_Movement_LookerNoticePlayer
    WaitMovement
    BufferPlayerName 0
    Message VeilstoneCity_Text_Player
    CallCommonScript CommonScript_SetLookerBGM
    GoToIfSet FLAG_AGREED_WITH_LOOKER_TO_ENTER_HIDEOUT, VeilstoneCity_WeWillMeetInside
    GoTo VeilstoneCity_AskWillYouEnterTheHideout
    End

    .balign 4, 0
VeilstoneCity_Movement_LookerNoticePlayer:
    Delay8
    EmoteExclamationMark
    Delay8
    EndMovement

VeilstoneCity_GruntMSoutheast:
    NPCMessage VeilstoneCity_Text_WeHaveHMFlyInWarehouse
    End

VeilstoneCity_MapSignpost:
    ShowMapSign VeilstoneCity_Text_MapSign
    End

VeilstoneCity_GymSignpost:
    ShowScrollingSign VeilstoneCity_Text_SignPokemonGym
    End

VeilstoneCity_SignboardGalacticWarehouse:
    ShowLandmarkSign VeilstoneCity_Text_SignGalacticWarehouse
    End

VeilstoneCity_SignboardGalacticBuilding:
    ShowLandmarkSign VeilstoneCity_Text_SignGalacticVeilstoneBuilding
    End

VeilstoneCity_SignboardDepartmentStore:
    ShowLandmarkSign VeilstoneCity_Text_SignVeilstoneDepartmentStore
    End

VeilstoneCity_SignboardGameCorner:
    ShowLandmarkSign VeilstoneCity_Text_SignVeilstoneGameCorner
    End

VeilstoneCity_SignboardPrizeExchange:
    ShowLandmarkSign VeilstoneCity_Text_SignPrizeExchange
    End

VeilstoneCity_SignboardLakeValor:
    ShowLandmarkSign VeilstoneCity_Text_SignLakeValor
    End

VeilstoneCity_DeoxysMeteoriteSpeed:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    CheckPartyHasSpecies2 SPECIES_DEOXYS, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VeilstoneCity_MeteoriteFromTheStars
    ChangeDeoxysForm DEOXYS_FORM_SPEED
    PlayCry SPECIES_DEOXYS
    Message VeilstoneCity_Text_MeteoriteSpeed
    WaitButton
    WaitCry
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_DeoxysMeteoriteDefense:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    CheckPartyHasSpecies2 SPECIES_DEOXYS, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VeilstoneCity_MeteoriteFromTheStars
    ChangeDeoxysForm DEOXYS_FORM_DEFENSE
    PlayCry SPECIES_DEOXYS
    Message VeilstoneCity_Text_MeteoriteDefense
    WaitButton
    WaitCry
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_DeoxysMeteoriteAttack:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    CheckPartyHasSpecies2 SPECIES_DEOXYS, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VeilstoneCity_MeteoriteFromTheStars
    ChangeDeoxysForm DEOXYS_FORM_ATTACK
    PlayCry SPECIES_DEOXYS
    Message VeilstoneCity_Text_MeteoriteAttack
    WaitButton
    WaitCry
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_DeoxysMeteoriteNormal:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    CheckPartyHasSpecies2 SPECIES_DEOXYS, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VeilstoneCity_MeteoriteFromTheStars
    ChangeDeoxysForm DEOXYS_FORM_NORMAL
    PlayCry SPECIES_DEOXYS
    Message VeilstoneCity_Text_MeteoriteNormal
    WaitButton
    WaitCry
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_MeteoriteFromTheStars:
    Message VeilstoneCity_Text_MeteoriteFromTheStars
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_OnFrame_CounterpartNeedsHelp:
    LockAll
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartNoticePlayerAfterGym
    WaitMovement
    GetPlayerGender VAR_0x8004
    CallIfEq VAR_0x8004, GENDER_MALE, VeilstoneCity_DawnPleaseCanYouHelpMe
    CallIfEq VAR_0x8004, GENDER_FEMALE, VeilstoneCity_LucasListenINeedYourHelp
    CloseMessage
    ApplyMovement LOCALID_COUNTERPART, VeilstoneCity_Movement_CounterpartLeaveNeedsHelp
    WaitMovement
    RemoveObject LOCALID_COUNTERPART
    Call VeilstoneCity_SetCounterpartPositionAtWarehouse
    ClearFlag FLAG_HIDE_VEILSTONE_COUNTERPART
    AddObject LOCALID_COUNTERPART
    SetVar VAR_VEILSTONE_CITY_COUNTERPART_NEEDS_HELP_STATE, 2
    ReleaseAll
    End

VeilstoneCity_DawnPleaseCanYouHelpMe:
    BufferPlayerName 0
    Message VeilstoneCity_Text_DawnPleaseCanYouHelpMe
    Return

VeilstoneCity_LucasListenINeedYourHelp:
    BufferPlayerName 0
    Message VeilstoneCity_Text_LucasListenINeedYourHelp
    Return

    .balign 4, 0
VeilstoneCity_Movement_CounterpartNoticePlayerAfterGym:
    WalkOnSpotNormalNorth
    EmoteExclamationMark
    WalkNormalEast 2
    WalkNormalNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Movement_CounterpartLeaveNeedsHelp:
    WalkNormalSouth 9
    EndMovement

VeilstoneCity_Guitarist3:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message VeilstoneCity_Text_FrenchDoYouLikePokemon
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, VeilstoneCity_FrenchHardToBelieve
    Message VeilstoneCity_Text_FrenchMeToo
    GoTo VeilstoneCity_Guitarist3End
    End

VeilstoneCity_FrenchHardToBelieve:
    Message VeilstoneCity_Text_FrenchHardToBelieve
    GoTo VeilstoneCity_Guitarist3End
    End

VeilstoneCity_Guitarist3End:
    WaitButton
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_BattleGirl3:
    NPCMessage VeilstoneCity_Text_AManSpokeInForeignLanguage
    End

    .balign 4, 0

// ------------------------------------------------------------------------------------------------------------
// Dazzling Platinum Arc 2, workstream s-veilstone: 2.17 (Looker's check) and 2.17b (Maylene's trial, Key Stone).
//
// Flags (s-veilstone allocation 0x0946-0x094A, registered in R0 as FLAG_ARC2_VEILSTONE_A-E):
//   FLAG_ARC2_VEILSTONE_A (0x0946) depot manifest copied (2.17a; heist past the stealth part)
//   FLAG_ARC2_VEILSTONE_B (0x0947) Route 215 crate seen (2.17c; guards the bit-3 add)
//   FLAG_ARC2_VEILSTONE_C (0x0948) Pokemon Center: Alice + Cyrus hidden (clear only at 57)
//   FLAG_ARC2_VEILSTONE_D (0x0949) Pokemon Center: Garius hidden (shown only in the 2.17d scene)
//   FLAG_ARC2_VEILSTONE_E (0x094A) Maylene trial won, stones still owed (a full bag retries here)
// Map-local hide flags (cleared on every map load, recomputed in VeilstoneCity_Arc2OnTransition):
//   0x0030 Looker (newspaper), 0x0031 Maylene, 0x0032 Cyrus, 0x0033 stone box, 0x0034 depot front guards,
//   0x0035 stock objects that never show in Arc 2 (Dawn, the 'HM02 in the warehouse' grunt)
//   0x0036 (polish-c) the Staraptite ball in the Meteor Shrine pit: shown from 57 until FLAG_OBTAINED_MT_CORONET_ICEBERG_RUINS_NEVERMELTICE (picked up)
// Map-local vars: VAR_MAP_LOCAL_0x01 = 1 arms the Looker coord (681-684, 616); VAR_MAP_LOCAL_0x02 = 1 disarms the
//   depot guards' push-back coord (697, 596).
//   VAR_MAP_LOCAL_0x03 = badge-check scratch (OnTransition must not write VAR_RESULT: it hangs the map load).
// VAR_ARC2_PROGRESS: 49 + Cobble Badge -> Looker; sets 51. 54 -> Maylene's trial; sets 57.
// VAR_ARC2_CHOICES bit 0 (+1): the player said Yes to "Do you trust him?" (the only write to bit 0).

VeilstoneCity_Arc2OnTransition:
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_21
    SetVar VAR_MAP_LOCAL_0x01, 0
    SetVar VAR_MAP_LOCAL_0x02, 0
    // Pokemon Center 2.17d cast (that map keeps its stock OnTransition): Alice + Cyrus only at 57, Garius never
    SetFlag FLAG_ARC2_VEILSTONE_C
    SetFlag FLAG_ARC2_VEILSTONE_D
    CallIfEq VAR_ARC2_PROGRESS, 57, VeilstoneCity_Arc2ShowPCTable
    // Depot front guards stand until Looker's favor (51); then the night shift lets the side door be
    CallIfGe VAR_ARC2_PROGRESS, 51, VeilstoneCity_Arc2HideDepotGuards
    CallIfEq VAR_ARC2_PROGRESS, 49, VeilstoneCity_Arc2TryArmLooker
    CallIfGe VAR_ARC2_PROGRESS, 54, VeilstoneCity_Arc2TryShowShrine
    // polish-c: the Staraptite in the shrine pit, from the end of Maylene's trial (57) until it's picked up
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_22
    CallIfGe VAR_ARC2_PROGRESS, 57, VeilstoneCity_Arc2TryShowStaraptite
    Return

VeilstoneCity_Arc2TryShowStaraptite:
    GoToIfSet FLAG_OBTAINED_MT_CORONET_ICEBERG_RUINS_NEVERMELTICE, VeilstoneCity_Arc2StaraptiteDone
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_22
VeilstoneCity_Arc2StaraptiteDone:
    Return

VeilstoneCity_Arc2TryShowShrine:
    GoToIfLe VAR_ARC2_PROGRESS, 56, VeilstoneCity_Arc2ShowShrine
    Return

VeilstoneCity_Arc2ShowPCTable:
    ClearFlag FLAG_ARC2_VEILSTONE_C
    Return

VeilstoneCity_Arc2HideDepotGuards:
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_20
    SetVar VAR_MAP_LOCAL_0x02, 1
    Return

VeilstoneCity_Arc2TryArmLooker:
    CheckBadgeAcquired BADGE_ID_COBBLE, VAR_MAP_LOCAL_0x03
    CallIfEq VAR_MAP_LOCAL_0x03, TRUE, VeilstoneCity_Arc2ArmLooker
    Return

VeilstoneCity_Arc2ArmLooker:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetVar VAR_MAP_LOCAL_0x01, 1
    Return

VeilstoneCity_Arc2ShowShrine:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
    Return

// 2.17: the player crosses the row below the Gym (x681-684, z616). Looker (681,617) lowers the newspaper and
// steps over to stand right below the player.
VeilstoneCity_Arc2LookerCheck:
    LockAll
    SetVar VAR_MAP_LOCAL_0x01, 0
    ApplyMovement LOCALID_ARC2_LOOKER, VeilstoneCity_Arc2Movement_Notice
    WaitMovement
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8004, 682, VeilstoneCity_Arc2LookerStepEast1
    CallIfEq VAR_0x8004, 683, VeilstoneCity_Arc2LookerStepEast2
    CallIfEq VAR_0x8004, 684, VeilstoneCity_Arc2LookerStepEast3
    ApplyMovement LOCALID_ARC2_LOOKER, VeilstoneCity_Arc2Movement_FaceNorth
    ApplyMovement LOCALID_PLAYER, VeilstoneCity_Arc2Movement_FaceSouth
    WaitMovement
    GoTo VeilstoneCity_Arc2LookerScene
    End

VeilstoneCity_Arc2LookerStepEast1:
    ApplyMovement LOCALID_ARC2_LOOKER, VeilstoneCity_Arc2Movement_East1
    WaitMovement
    Return

VeilstoneCity_Arc2LookerStepEast2:
    ApplyMovement LOCALID_ARC2_LOOKER, VeilstoneCity_Arc2Movement_East2
    WaitMovement
    Return

VeilstoneCity_Arc2LookerStepEast3:
    ApplyMovement LOCALID_ARC2_LOOKER, VeilstoneCity_Arc2Movement_East3
    WaitMovement
    Return

// Talking to him first (from beside him) runs the same scene
VeilstoneCity_Arc2LookerTalk:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    SetVar VAR_MAP_LOCAL_0x01, 0
    FacePlayer
    GoTo VeilstoneCity_Arc2LookerScene
    End

VeilstoneCity_Arc2LookerScene:
    CallCommonScript CommonScript_SetLookerBGM
    Message VeilstoneCity_Text_Arc2LookerDisguise
    WaitABPadPress
    Message VeilstoneCity_Text_Arc2LookerRanName
    WaitABPadPress
    Message VeilstoneCity_Text_Arc2LookerNoRecord
    WaitABPadPress
    Message VeilstoneCity_Text_Arc2LookerNotExist
    WaitABPadPress
    Message VeilstoneCity_Text_Arc2LookerTrust
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, VeilstoneCity_Arc2LookerTrustYes
    Message VeilstoneCity_Text_Arc2LookerTrustNo
    WaitABPadPress
    GoTo VeilstoneCity_Arc2LookerFavor
    End

VeilstoneCity_Arc2LookerTrustYes:
    AddVar VAR_ARC2_CHOICES, 1
    Message VeilstoneCity_Text_Arc2LookerTrustYes
    WaitABPadPress
    GoTo VeilstoneCity_Arc2LookerFavor
    End

VeilstoneCity_Arc2LookerFavor:
    Message VeilstoneCity_Text_Arc2LookerFavor
    WaitABPadPress
    Message VeilstoneCity_Text_Arc2LookerSideDoor
    WaitABPadPress
    CloseMessage
    SetVar VAR_ARC2_PROGRESS, 51
    // Clear the depot front guards on this load too (OnTransition only does it on the next load)
    SetVar VAR_MAP_LOCAL_0x02, 1
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_20
    RemoveObject LOCALID_GRUNT_M_WAREHOUSE_NORTH
    RemoveObject LOCALID_GRUNT_M_WAREHOUSE_SOUTH
    // Newspaper up again (upside down), and off he goes
    ApplyMovement LOCALID_ARC2_LOOKER, VeilstoneCity_Arc2Movement_LookerLeave
    WaitMovement
    RemoveObject LOCALID_ARC2_LOOKER
    CallCommonScript CommonScript_FadeToDefaultMusic
    ReleaseAll
    End

// 2.17b: Maylene at the meteorite garden (stock meteorites = the Meteor Shrine), Cyrus at the far edge
VeilstoneCity_Arc2Maylene:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    // Both stones together or neither: a won trial whose bag was full is paid here, with no
    // second battle, and a fresh trial doesn't start until the pair would fit.
    GoToIfSet FLAG_ARC2_VEILSTONE_E, VeilstoneCity_Arc2MaylenePay
    Call VeilstoneCity_Arc2ResolveStone
    CanFitUniqueItemPair ITEM_KEY_STONE, VAR_0x8004, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VeilstoneCity_Arc2MayleneBagFull
    Message VeilstoneCity_Text_Arc2MayleneBond
    WaitABPadPress
    Message VeilstoneCity_Text_Arc2MayleneStar
    WaitABPadPress
    Message VeilstoneCity_Text_Arc2MayleneMega
    WaitABPadPress
    Message VeilstoneCity_Text_Arc2MayleneForced
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_CYRUS, VeilstoneCity_Arc2Movement_FaceWest
    WaitMovement
    Message VeilstoneCity_Text_Arc2CyrusRocks
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_CYRUS, VeilstoneCity_Arc2Movement_FaceEast
    WaitMovement
    Message VeilstoneCity_Text_Arc2MayleneShowMe
    WaitABPadPress
    CloseMessage
    StartTrainerBattle TRAINER_LEADER_MAYLENE_METEOR_TRIAL
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VeilstoneCity_Arc2MayleneLost
    SetFlag FLAG_ARC2_VEILSTONE_E
VeilstoneCity_Arc2MaylenePay:
    Call VeilstoneCity_Arc2ResolveStone
    AddUniqueItemPair ITEM_KEY_STONE, VAR_0x8004, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VeilstoneCity_Arc2MayleneBagFull
    ClearFlag FLAG_ARC2_VEILSTONE_E
    SetVar VAR_0x8008, VAR_RESULT
    Message VeilstoneCity_Text_Arc2MayleneThatsIt
    WaitABPadPress
    GoToIfEq VAR_0x8008, 1, VeilstoneCity_Arc2SkipKeyStone
    GoToIfEq VAR_0x8008, 5, VeilstoneCity_Arc2SkipKeyStone
    BufferPlayerName 0
    PlayFanfare SEQ_FANFA3_sseq
    Message VeilstoneCity_Text_Arc2GotKeyStone
    WaitFanfare
    WaitABPadPress
VeilstoneCity_Arc2SkipKeyStone:
    CloseMessage
    // The stone box: three Mega Stones glow
    ApplyMovement LOCALID_ARC2_MAYLENE, VeilstoneCity_Arc2Movement_FaceEast
    WaitMovement
    PlaySE SEQ_SE_DP_KIRAKIRA_sseq
    WaitSE SEQ_SE_DP_KIRAKIRA_sseq
    WaitTime 15, VAR_RESULT
    Message VeilstoneCity_Text_Arc2MayleneBox
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_MAYLENE, VeilstoneCity_Arc2Movement_FaceWest
    WaitMovement
    BufferCounterpartName 7
    Message VeilstoneCity_Text_Arc2MayleneYours
    WaitABPadPress
    // The Mega Stone for the player's starter line went in with the Key Stone, above
    GoToIfEq VAR_0x8008, 1, VeilstoneCity_Arc2SkipMegaStone
    GoToIfEq VAR_0x8008, 3, VeilstoneCity_Arc2SkipMegaStone
    BufferPlayerName 0
    BufferItemName 1, VAR_0x8004
    PlayFanfare SEQ_FANFA4_sseq
    Message VeilstoneCity_Text_Arc2GotMegaStone
    WaitFanfare
    WaitABPadPress
VeilstoneCity_Arc2SkipMegaStone:
    CloseMessage
    SetVar VAR_ARC2_PROGRESS, 57
    ClearFlag FLAG_ARC2_VEILSTONE_C
    // Time passes toward evening (2.17d is at the Pokemon Center)
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_ARC2_MAYLENE
    RemoveObject LOCALID_ARC2_CYRUS
    RemoveObject LOCALID_ARC2_STONE_BOX
    WaitTime 20, VAR_RESULT
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

VeilstoneCity_Arc2MayleneBagFull:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
    End

VeilstoneCity_Arc2ResolveStone:
    GetPlayerStarterSpecies VAR_RESULT
    SetVar VAR_0x8004, ITEM_TORTERRITE
    CallIfEq VAR_RESULT, SPECIES_CHIMCHAR, VeilstoneCity_Arc2StoneInfernapite
    CallIfEq VAR_RESULT, SPECIES_PIPLUP, VeilstoneCity_Arc2StoneEmpoleonite
    Return

VeilstoneCity_Arc2StoneInfernapite:
    SetVar VAR_0x8004, ITEM_INFERNAPITE
    Return

VeilstoneCity_Arc2StoneEmpoleonite:
    SetVar VAR_0x8004, ITEM_EMPOLEONITE
    Return

VeilstoneCity_Arc2MayleneLost:
    BlackOutFromBattle
    ReleaseAll
    End

VeilstoneCity_Arc2Cyrus:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message VeilstoneCity_Text_Arc2CyrusRocks
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_CYRUS, VeilstoneCity_Arc2Movement_FaceEast
    WaitMovement
    ReleaseAll
    End

VeilstoneCity_Arc2StoneBox:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message VeilstoneCity_Text_Arc2StoneBox
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
VeilstoneCity_Arc2Movement_Notice:
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
VeilstoneCity_Arc2Movement_FaceNorth:
    FaceNorth
    EndMovement

    .balign 4, 0
VeilstoneCity_Arc2Movement_FaceSouth:
    FaceSouth
    EndMovement

    .balign 4, 0
VeilstoneCity_Arc2Movement_FaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
VeilstoneCity_Arc2Movement_FaceEast:
    FaceEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Arc2Movement_East1:
    WalkNormalEast
    EndMovement

    .balign 4, 0
VeilstoneCity_Arc2Movement_East2:
    WalkNormalEast 2
    EndMovement

    .balign 4, 0
VeilstoneCity_Arc2Movement_East3:
    WalkNormalEast 3
    EndMovement

    .balign 4, 0
VeilstoneCity_Arc2Movement_LookerLeave:
    FaceSouth
    Delay8
    WalkNormalSouth 6
    EndMovement

// City-entry cinematic (lane cine): on the first entry per save, a short
// pull-back and slow return while player input waits (LockAll). No-ops
// when OverworldCinematics is off.
VeilstoneCity_CineCityEntry:
    SetVar VAR_CINE_CITY_PENDING, 0
    GoToIfSet FLAG_CINE_VISITED_VEILSTONE, VeilstoneCity_CineCityEntryDone
    SetFlag FLAG_CINE_VISITED_VEILSTONE
    LockAll
    CineCamTo 0, 0, 700, 53, 0, 11, 80, 1
    CineWaitCamera
    CineCamReturn 70, 1
    CineWaitCamera
    ReleaseAll
VeilstoneCity_CineCityEntryDone:
    End
