#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_library_3f.h"
#include "res/text/bank/menu_entries.h"
#include "res/field/maps/locals/canalave_library_3f.h"


    ScriptEntry CanalaveLibrary3F_OnTransition
    ScriptEntry CanalaveLibrary3F_OnFrame_Explosion
    ScriptEntry CanalaveLibrary3F_ScientistF
    ScriptEntry CanalaveLibrary3F_Youngster
    ScriptEntry CanalaveLibrary3F_SinnohMyth
    ScriptEntry CanalaveLibrary3F_SinnohRegionsMythology
    ScriptEntry CanalaveLibrary3F_SinnohsMyth
    ScriptEntry CanalaveLibrary3F_VeilstonesMyth
    ScriptEntry CanalaveLibrary3F_TheOriginalStory
    ScriptEntry CanalaveLibrary3F_HorrificMyth
    ScriptEntry CanalaveLibrary3F_SinnohFolkStories
    ScriptEntry CanalaveLibrary3F_BgSign
    ScriptEntryEnd

CanalaveLibrary3F_OnTransition:
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    CallIfEq VAR_CANALAVE_LIBRARY_STATE, 1, CanalaveLibrary3F_SetUpCombinedScene
    GoToIfNe VAR_ARC1_PROGRESS, 15, CanalaveLibrary3F_OnTransitionDone
    GoToIfGe VAR_CANALAVE_LIBRARY_STATE, 2, CanalaveLibrary3F_OnTransitionDone
    Call CanalaveLibrary3F_SetUpCombinedScene
CanalaveLibrary3F_OnTransitionDone:
    End

CanalaveLibrary3F_SetUpCombinedScene:
    SetVar VAR_CANALAVE_LIBRARY_STATE, 1
    ClearFlag FLAG_HIDE_CANALAVE_LIBRARY_ROWAN
    ClearFlag FLAG_HIDE_CANALAVE_LIBRARY_COUNTERPART
    ClearFlag FLAG_HIDE_CANALAVE_LIBRARY_RIVAL
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    Return

// Combined Scene 14 + Scene 2.2 (replaces stock Lake Valor explosion; NEVER sets FLAG_LAKE_VALOR_EXPLODED).
CanalaveLibrary3F_OnFrame_Explosion:
    LockAll
    BufferRivalName 0
    BufferPlayerName 1
    Message CanalaveLibrary3F_Text_OverHere
    CloseMessage
    ApplyMovement LOCALID_RIVAL, CanalaveLibrary3F_Movement_RivalTakePlayerToTable
    ApplyMovement LOCALID_PLAYER, CanalaveLibrary3F_Movement_PlayerFollowRivalToTable
    WaitMovement
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    AddFreeCamera VAR_0x8004, VAR_0x8005
    ApplyFreeCameraMovement CanalaveLibrary3F_Movement_CameraMoveEast
    WaitMovement
    WaitTime 20, VAR_RESULT
    // Scene 14: Rowan explains the Violet Shard & Totems; Cheren vouches for the player
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_Arc1RowanShardAndTotems
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_CHEREN, CanalaveLibrary3F_Movement_CherenFaceSouth
    WaitMovement
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_Arc1CherenVouches
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_COUNTERPART, CanalaveLibrary3F_Movement_CounterpartWalkOnSpotNorth
    WaitMovement
    BufferCounterpartName 7
    Message CanalaveLibrary3F_Text_Arc2AliceNortheastSpikes
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PROF_ROWAN, CanalaveLibrary3F_Movement_ProfRowanWalkOnSpotNorth
    WaitMovement
    Message CanalaveLibrary3F_Text_Arc2RowanAskCyrus
    WaitButton
    CloseMessage
    // Scene 2.2: Cyrus confesses his past from another world
    ApplyMovement LOCALID_CYRUS, CanalaveLibrary3F_Movement_CyrusFaceNorth
    WaitMovement
    Message CanalaveLibrary3F_Text_Arc2CyrusNotAsAStranger
    Message CanalaveLibrary3F_Text_Arc2CyrusMyName
    Message CanalaveLibrary3F_Text_Arc2CyrusSpirit
    Message CanalaveLibrary3F_Text_Arc2CyrusChained
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_COUNTERPART, CanalaveLibrary3F_Movement_CounterpartWalkOnSpotEast
    WaitMovement
    BufferCounterpartName 7
    Message CanalaveLibrary3F_Text_Arc2AliceLakeGuardians
    WaitButton
    CloseMessage
    Message CanalaveLibrary3F_Text_Arc2CyrusABoy
    Message CanalaveLibrary3F_Text_Arc2CyrusHowLong
    Message CanalaveLibrary3F_Text_Arc2RowanNobody
    Message CanalaveLibrary3F_Text_Arc2RowanFirstCrack
    WaitButton
    CloseMessage
    // Garius snaps and storms out north toward Verity Bluffs
    ApplyMovement LOCALID_RIVAL, CanalaveLibrary3F_Movement_RivalWalkNorthOnSpotSouth
    WaitMovement
    BufferRivalName 0
    Message CanalaveLibrary3F_Text_Arc2GariusChained
    Message CanalaveLibrary3F_Text_Arc2GariusSomeOfUs
    Message CanalaveLibrary3F_Text_Arc2GariusStormsOut
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_RIVAL, CanalaveLibrary3F_Movement_RivalLeave
    WaitMovement
    RemoveObject LOCALID_RIVAL
    BufferRivalName 0
    BufferCounterpartName 7
    Message CanalaveLibrary3F_Text_Arc2AliceWait
    Message CanalaveLibrary3F_Text_Arc2RowanLetHimGo
    WaitButton
    CloseMessage
    // Rowan entrusts the third starter to Cyrus
    Message CanalaveLibrary3F_Text_Arc2CyrusRightToBeAngry
    Message CanalaveLibrary3F_Text_Arc2RowanThisOne
    Message CanalaveLibrary3F_Text_Arc2CyrusNotHeld
    WaitButton
    CloseMessage
    Message CanalaveLibrary3F_Text_Arc2CherenGoodLuck
    Message CanalaveLibrary3F_Text_Arc2RowanMeetOutside
    WaitButton
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_COUNTERPART
    RemoveObject LOCALID_CYRUS
    RemoveObject LOCALID_CHEREN
    RemoveObject LOCALID_PROF_ROWAN
    RestoreCamera
    SetVar VAR_ARC1_PROGRESS, 16
    SetVar VAR_ARC2_PROGRESS, 3
    SetVar VAR_CANALAVE_LIBRARY_STATE, 2
    SetVar VAR_CANALAVE_CITY_STATE, 4
    SetFlag FLAG_HIDE_CANALAVE_LIBRARY_RIVAL
    SetFlag FLAG_HIDE_CANALAVE_LIBRARY_COUNTERPART
    SetFlag FLAG_HIDE_CANALAVE_LIBRARY_ROWAN
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    ClearFlag FLAG_HIDE_CANALAVE_CITY_PROF_ROWAN
    ClearFlag FLAG_HIDE_CANALAVE_CITY_COUNTERPART
    SetFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    SetFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_LIBRARY
    WaitTime 15, VAR_RESULT
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

    .balign 4, 0
CanalaveLibrary3F_Movement_CherenFaceSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_CyrusFaceNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_PlayerWalkOnSpotNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_ProfRowanWalkEastOnSpotSouth:
    WalkSlowEast
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_ProfRowanWalkWestOnSpotNorth:
    WalkNormalWest
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_ProfRowanWalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_ProfRowanWalkOnSpotNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_ProfRowanWalkToStairs:
    WalkNormalEast
    WalkNormalNorth 4
    WalkNormalWest 5
    WalkNormalNorth 3
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_ProfRowanLeave:
    WalkNormalEast
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_PlayerFollowRivalToTable:
    Delay8 3
    WalkOnSpotNormalSouth
    WalkNormalSouth 2
    WalkNormalEast
    WalkNormalSouth
    WalkNormalEast 2
    WalkNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_PlayerFaceTV:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_PlayerWalkOnSpotSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_CameraMoveEast:
    WalkSlowEast 3
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_CameraMoveWest:
    WalkSlowWest 3
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_RivalWalkNorthOnSpotSouth:
    WalkFastNorth
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_RivalWalkSouth:
    WalkNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_RivalTakePlayerToTable:
    WalkNormalSouth
    WalkNormalEast 2
    WalkOnSpotNormalNorth
    WalkNormalSouth
    WalkNormalEast
    WalkNormalSouth
    WalkNormalEast 3
    WalkNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_RivalLeave:
    WalkFastWest 4
    WalkFastNorth 3
    WalkFastEast
    SetInvisible
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_RivalWalkOnSpotEast:
    WalkOnSpotFastEast
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_RivalWalkOnSpotSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_RivalWalkToTV:
    WalkFastNorth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_RivalWalkOnSpotSouth2:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_CounterpartLeave:
    WalkNormalWest
    WalkNormalNorth 5
    WalkNormalWest 2
    WalkNormalNorth 2
    WalkNormalEast
    SetInvisible
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_CounterpartWalkOnSpotEast:
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
CanalaveLibrary3F_Movement_CounterpartWalkOnSpotNorth:
    WalkOnSpotNormalNorth
    EndMovement

CanalaveLibrary3F_ScientistF:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_LAKE_VALOR_EXPLODED, CanalaveLibrary3F_WasThatAnEarthquake
    Message CanalaveLibrary3F_Text_BooksContainMemories
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_WasThatAnEarthquake:
    Message CanalaveLibrary3F_Text_WasThatAnEarthquake
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_Youngster:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_LAKE_VALOR_EXPLODED, CanalaveLibrary3F_ImFeelingWobbly
    Message CanalaveLibrary3F_Text_BookAlwaysCheckedOut
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_ImFeelingWobbly:
    Message CanalaveLibrary3F_Text_ImFeelingWobbly
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_SinnohMyth:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message CanalaveLibrary3F_Text_AskReadSinnohMyth
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, CanalaveLibrary3F_ReadSinnohMyth
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutSinnohMythBack
    End

CanalaveLibrary3F_PutSinnohMythBack:
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_PutSinnohMythBack
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_ReadSinnohMyth:
    Message CanalaveLibrary3F_Text_SinnohMyth
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_SinnohRegionsMythology:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message CanalaveLibrary3F_Text_AskReadSinnohRegionsMythology
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, CanalaveLibrary3F_ReadSinnohRegionsMythology
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutSinnohRegionsMythologyBack
    End

CanalaveLibrary3F_PutSinnohRegionsMythologyBack:
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_PutSinnohRegionsMythologyBack
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_ReadSinnohRegionsMythology:
    Message CanalaveLibrary3F_Text_SinnohRegionsMythology
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_SinnohsMyth:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message CanalaveLibrary3F_Text_AskReadSinnohsMyth
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, CanalaveLibrary3F_ReadSinnohsMyth
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutSinnohsMythBack
    End

CanalaveLibrary3F_PutSinnohsMythBack:
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_PutSinnohsMythBack
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_ReadSinnohsMyth:
    Message CanalaveLibrary3F_Text_SinnohsMyth
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_VeilstonesMyth:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message CanalaveLibrary3F_Text_AskReadVeilstonesMyth
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, CanalaveLibrary3F_ReadVeilstonesMyth
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutVeilstonesMythBack
    End

CanalaveLibrary3F_PutVeilstonesMythBack:
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_PutVeilstonesMythBack
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_ReadVeilstonesMyth:
    Message CanalaveLibrary3F_Text_VeilstonesMyth1
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutVeilstonesMythBack
    Message CanalaveLibrary3F_Text_VeilstonesMyth2
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutVeilstonesMythBack
    Message CanalaveLibrary3F_Text_VeilstonesMyth3
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_TheOriginalStory:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message CanalaveLibrary3F_Text_AskReadTheOriginalStory
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, CanalaveLibrary3F_ReadTheOriginalStory
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutTheOriginalStoryBack
    End

CanalaveLibrary3F_PutTheOriginalStoryBack:
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_PutTheOriginalStoryBack
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_ReadTheOriginalStory:
    Message CanalaveLibrary3F_Text_TheOriginalStory1
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutTheOriginalStoryBack
    Message CanalaveLibrary3F_Text_TheOriginalStory2
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutTheOriginalStoryBack
    Message CanalaveLibrary3F_Text_TheOriginalStory3
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_HorrificMyth:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message CanalaveLibrary3F_Text_AskReadHorrificMyth
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_YES, CanalaveLibrary3F_ReadHorrificMyth
    GoToIfEq VAR_RESULT, MENU_NO, CanalaveLibrary3F_PutHorrificMythBack
    End

CanalaveLibrary3F_PutHorrificMythBack:
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_PutHorrificMythBack
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_ReadHorrificMyth:
    Message CanalaveLibrary3F_Text_HorrificMyth
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_SinnohFolkStories:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message CanalaveLibrary3F_Text_SinnohFolkStories
    Message CanalaveLibrary3F_Text_ReadWhichStory
    InitGlobalTextMenu 1, 1, 0, VAR_RESULT
    AddMenuEntry MenuEntries_Text_SinnohFolkStory_Part1, 0
    AddMenuEntry MenuEntries_Text_SinnohFolkStory_Part2, 1
    AddMenuEntry MenuEntries_Text_SinnohFolkStory_Part3, 2
    AddMenuEntry MenuEntries_Text_SinnohFolkStory_Exit, 3
    ShowMenu
    GoToIfEq VAR_RESULT, 0, CanalaveLibrary3F_SinnohFolkStory1
    GoToIfEq VAR_RESULT, 1, CanalaveLibrary3F_SinnohFolkStory2
    GoToIfEq VAR_RESULT, 2, CanalaveLibrary3F_SinnohFolkStory3
    GoTo CanalaveLibrary3F_PutSinnohFolkStoriesBack
    End

CanalaveLibrary3F_SinnohFolkStory1:
    Message CanalaveLibrary3F_Text_SinnohFolkStory1
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_SinnohFolkStory2:
    Message CanalaveLibrary3F_Text_SinnohFolkStory2
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_SinnohFolkStory3:
    Message CanalaveLibrary3F_Text_SinnohFolkStory3
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_PutSinnohFolkStoriesBack:
    BufferPlayerName 0
    Message CanalaveLibrary3F_Text_PutSinnohFolkStoriesBack
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveLibrary3F_BgSign:
    EventMessage CanalaveLibrary3F_Text_ManyMythsAndLegends
    End

    .balign 4, 0
