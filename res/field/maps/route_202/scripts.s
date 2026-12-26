#include "macros/scrcmd.inc"
#include "constants/alpha_pokemon.h"
#include "res/text/bank/route_202.h"
#include "res/field/maps/locals/route_202.h"


    ScriptEntry Route202_OnTransition
    ScriptEntry Route202_Youngster
    ScriptEntry Route202_ArrowSignpostSandgemTown
    ScriptEntry Route202_ArrowSignpostJubilifeCity
    ScriptEntry Route202_TrainerTipsSignpost
    ScriptEntry Route202_CoordEvent_CatchingTutorial
    ScriptEntry Route202_Counterpart
    ScriptEntry Route202_Arc1AliceTalk
    ScriptEntry Route202_Arc1PilgrimOldMan
    ScriptEntry Route202_Arc1PilgrimFather
    ScriptEntry Route202_Arc1PilgrimSailor
    ScriptEntry Route202_Arc1PilgrimSister
    ScriptEntry Route202_Arc1PilgrimSon
    ScriptEntry Route202_Starly
    ScriptEntry Route202_Shinx
    ScriptEntry Route202_Bidoof
    ScriptEntry Route202_Kricketot
    ScriptEntry Route202_AlphaEncounter
    ScriptEntryEnd

Route202_OnTransition:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    RollAlphaSlot ALPHA_SLOT_ROUTE_202, VAR_MAP_LOCAL_0x07
    CallIfGe VAR_ROUTE_202_STATE, 2, Route202_SetCounterpartPokeRadarPosition
    // Arc 1: Alice (LOCALID_COUNTERPART) waits for the lesson only once the lab is done (state 11+).
    CallIfEq VAR_ROUTE_202_STATE, 0, Route202_Arc1SetAliceVisibility
    CallIfEq VAR_ROUTE_202_STATE, 1, Route202_Arc1HideAlice
    Call Route202_Arc1SetPilgrimVisibility
    End

Route202_SetCounterpartPokeRadarPosition:
    SetObjectEventPos LOCALID_COUNTERPART, 186, 817
    SetObjectEventDir LOCALID_COUNTERPART, DIR_SOUTH
    SetObjectEventMovementType LOCALID_COUNTERPART, MOVEMENT_TYPE_LOOK_SOUTH
    Return

Route202_Youngster:
    NPCMessage Route202_Text_SomePokemonOnlyInTheMorning
    End

Route202_ArrowSignpostSandgemTown:
    ShowArrowSign Route202_Text_SignSandgemTown
    End

Route202_ArrowSignpostJubilifeCity:
    ShowArrowSign Route202_Text_SignJubilifeCity
    End

Route202_TrainerTipsSignpost:
    ShowScrollingSign Route202_Text_TrainerTipsEarnExpPoints
    End

Route202_CoordEvent_CatchingTutorial:
    LockAll
    // Arc 1: no lesson before the lab (Alice isn't here yet); step the player back.
    GoToIfLt VAR_ARC1_PROGRESS, 11, Route202_Arc1PushBack
    GoToIfCannotFitItem ITEM_POKE_BALL, 5, VAR_RESULT, Route202_BagFull
    GoToIfCannotFitItem ITEM_TOWN_MAP, 1, VAR_RESULT, Route202_BagFull
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartNoticePlayer
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerDelay
    WaitMovement
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 825, Route202_CounterpartWalkToPlayerZ825
    GoToIfEq VAR_0x8005, 826, Route202_CounterpartWalkToPlayerZ826
    GoToIfEq VAR_0x8005, 827, Route202_CounterpartWalkToPlayerZ827
    GoToIfEq VAR_0x8005, 828, Route202_CounterpartWalkToPlayerZ828
    GoToIfEq VAR_0x8005, 829, Route202_CounterpartWalkToPlayerZ829
    End

Route202_CounterpartWalkToPlayerZ825:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkToPlayerZ825
    WaitMovement
    GoTo Route202_CheckStartCatchingTutorial

Route202_CounterpartWalkToPlayerZ826:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkToPlayerZ826
    WaitMovement
    GoTo Route202_CheckStartCatchingTutorial

Route202_CounterpartWalkToPlayerZ827:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkToPlayerZ827
    WaitMovement
    GoTo Route202_CheckStartCatchingTutorial

Route202_CounterpartWalkToPlayerZ828:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkToPlayerZ828
    WaitMovement
    GoTo Route202_CheckStartCatchingTutorial

Route202_CounterpartWalkToPlayerZ829:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkToPlayerZ829
    WaitMovement
    GoTo Route202_CheckStartCatchingTutorial

Route202_BagFull:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    // Stay on the Sandgem side until both gifts land, or Jubilife plays its stock arrival.
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerStepBackEast
    WaitMovement
    ReleaseAll
    End

Route202_CheckStartCatchingTutorial:
    // Arc 1 scene 10: no catching tutorial (everyone has played Platinum). Alice stops beside the
    // player, hands over 5 Poke Balls and the Town Map, and leaves. No Parcel gate and no gender
    // branches; the stock text paths below are left in place, unreachable.
    CallCommonScript CommonScript_SetCounterpartBGM
    BufferCounterpartName 7
    Message Route202_Text_Arc1AliceTakeThese
    SetVar VAR_0x8004, ITEM_POKE_BALL
    SetVar VAR_0x8005, 5
    CallCommonScript CommonScript_AddItemQuantity
    SetVar VAR_0x8004, ITEM_TOWN_MAP
    SetVar VAR_0x8005, 1
    CallCommonScript CommonScript_AddItemQuantity
    // The one catching rule the game does teach: Alpha Pokemon can't be caught.
    BufferCounterpartName 7
    Message Route202_Text_Arc1AliceAlphaWarning
    BufferCounterpartName 7
    Message Route202_Text_Arc1AliceAlphaCantCatch
    BufferCounterpartName 7
    Message Route202_Text_Arc1AlicePortalReader
    BufferCounterpartName 7
    Message Route202_Text_Arc1AliceAnyway
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 829, Route202_Arc1AliceExitNorth
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_Arc1AliceExitSouth
    GoTo Route202_Arc1AliceExitWalk
    End

Route202_DawnIllDemonstrateHowToCatch:
    CallCommonScript CommonScript_SetCounterpartBGM
    BufferCounterpartName 0
    BufferPlayerName 1
    Message Route202_Text_DawnIllDemonstrateHowToCatch
    GoTo Route202_DoCatchingTutorial

Route202_LucasIllDemonstrateHowToCatch:
    CallCommonScript CommonScript_SetCounterpartBGM
    BufferCounterpartName 0
    BufferPlayerName 1
    Message Route202_Text_LucasIllDemonstrateHowToCatch
    GoTo Route202_DoCatchingTutorial

Route202_DoCatchingTutorial:
    CloseMessage
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkWestIntoTallGrass
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerWalkWestIntoTallGrass
    WaitMovement
    StartCatchingTutorial
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkOnSpotEastAfterCatchingTutorial
    WaitMovement
    GetPlayerGender VAR_RESULT
    GoToIfEq VAR_RESULT, GENDER_MALE, Route202_DawnIllGiveYouFivePokeBalls
    GoToIfEq VAR_RESULT, GENDER_FEMALE, Route202_LucasIllGiveYouFivePokeBalls
    End

Route202_DawnIllGiveYouFivePokeBalls:
    BufferPlayerName 0
    Message Route202_Text_DawnIllGiveYouFivePokeBalls
    GoTo Route202_GivePokeballs

Route202_LucasIllGiveYouFivePokeBalls:
    BufferPlayerName 0
    Message Route202_Text_LucasIllGiveYouFivePokeBalls
    GoTo Route202_GivePokeballs

Route202_GivePokeballs:
    SetVar VAR_0x8004, ITEM_POKE_BALL
    SetVar VAR_0x8005, 5
    CallCommonScript CommonScript_AddItemQuantity
    GetPlayerGender VAR_RESULT
    GoToIfEq VAR_RESULT, GENDER_MALE, Route202_DawnLeave
    GoToIfEq VAR_RESULT, GENDER_FEMALE, Route202_LucasLeave
    End

Route202_DawnLeave:
    BufferPlayerName 0
    Message Route202_Text_DawnByeNow
    GoTo Route202_CounterpartLeave

Route202_LucasLeave:
    Message Route202_Text_LucasSeeYouAround
    GoTo Route202_CounterpartLeave

Route202_CounterpartLeave:
    CloseMessage
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartLeaveCatchingTutorial
    WaitMovement
    RemoveObject LOCALID_COUNTERPART
    SetVar VAR_ROUTE_202_STATE, 1
    ReleaseAll
    End

Route202_TellYourFamily:
    GetPlayerGender VAR_RESULT
    GoToIfEq VAR_RESULT, GENDER_MALE, Route202_DawnTellYourFamily
    GoToIfEq VAR_RESULT, GENDER_FEMALE, Route202_LucasTellYourFamily
    End

Route202_DawnTellYourFamily:
    BufferCounterpartName 0
    BufferPlayerName 1
    CallIfUnset FLAG_TALKED_TO_ROUTE_202_COUNTERPART, Route202_DawnDidYouTellYourFamily
    CallIfSet FLAG_TALKED_TO_ROUTE_202_COUNTERPART, Route202_DawnGoTellYourFamily
    GoTo Route202_CloseMessageTellYourFamily

Route202_DawnDidYouTellYourFamily:
    Message Route202_Text_DawnDidYouTellYourFamily
    Return

Route202_DawnGoTellYourFamily:
    Message Route202_Text_DawnGoTellYourFamily
    Return

Route202_LucasTellYourFamily:
    BufferCounterpartName 0
    BufferPlayerName 1
    CallIfUnset FLAG_TALKED_TO_ROUTE_202_COUNTERPART, Route202_LucasDidYouTellYourFamily
    CallIfSet FLAG_TALKED_TO_ROUTE_202_COUNTERPART, Route202_LucasGoTellYourFamily
    GoTo Route202_CloseMessageTellYourFamily

Route202_LucasDidYouTellYourFamily:
    Message Route202_Text_LucasDidYouTellYourFamily
    Return

Route202_LucasGoTellYourFamily:
    Message Route202_Text_LucasGoTellYourFamily
    Return

Route202_CloseMessageTellYourFamily:
    CloseMessage
    GoToIfEq VAR_0x8005, 825, Route202_CounterpartWalkBackZ825
    GoToIfEq VAR_0x8005, 826, Route202_CounterpartWalkBackZ826
    GoToIfEq VAR_0x8005, 827, Route202_CounterpartWalkBackZ827
    GoToIfEq VAR_0x8005, 828, Route202_CounterpartWalkBackZ828
    GoToIfEq VAR_0x8005, 829, Route202_CounterpartWalkBackZ829
    End

Route202_CounterpartWalkBackZ825:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartPushPlayerAndWalkBackZ825
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerStepBackEast
    WaitMovement
    GoTo Route202_TellYourFamilyEnd

Route202_CounterpartWalkBackZ826:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartPushPlayerAndWalkBackZ826
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerStepBackEast
    WaitMovement
    GoTo Route202_TellYourFamilyEnd

Route202_CounterpartWalkBackZ827:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartPushPlayerAndWalkBackZ827
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerStepBackEast
    WaitMovement
    GoTo Route202_TellYourFamilyEnd

Route202_CounterpartWalkBackZ828:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartPushPlayerAndWalkBackZ828
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerStepBackEast
    WaitMovement
    GoTo Route202_TellYourFamilyEnd

Route202_CounterpartWalkBackZ829:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartPushPlayerAndWalkBackZ829
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerStepBackEast
    WaitMovement
    GoTo Route202_TellYourFamilyEnd

Route202_TellYourFamilyEnd:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkOnSpotEast
    WaitMovement
    SetFlag FLAG_TALKED_TO_ROUTE_202_COUNTERPART
    ReleaseAll
    End

    .balign 4, 0
Route202_Movement_CounterpartNoticePlayer:
    WalkOnSpotNormalEast
    EmoteExclamationMark
    Delay16
    EndMovement

// Alice waits at (170, 827), the tile the Sandgem escort walks her to before it removes her
// off screen. Four tiles west of the stock spot keeps the zone-change spawn off screen too,
// while still leaving her in frame when the player hits the x=180 coord event. The walk-back
// movements below return to the same tile, although Arc 1 leaves that gate unreachable.
    .balign 4, 0
Route202_Movement_CounterpartWalkToPlayerZ825:
    WalkNormalEast 8
    WalkNormalNorth 2
    WalkNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkToPlayerZ826:
    WalkNormalEast 8
    WalkNormalNorth
    WalkNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkToPlayerZ827:
    WalkNormalEast 8
    WalkNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkToPlayerZ828:
    WalkNormalEast 8
    WalkNormalSouth
    WalkNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkToPlayerZ829:
    WalkNormalEast 8
    WalkNormalSouth 2
    WalkNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartPushPlayerAndWalkBackZ825:
    WalkNormalEast
    WalkNormalWest 8
    WalkNormalWest 2
    WalkNormalSouth 2
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartPushPlayerAndWalkBackZ826:
    WalkNormalEast
    WalkNormalWest 8
    WalkNormalWest 2
    WalkNormalSouth
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartPushPlayerAndWalkBackZ827:
    WalkNormalEast
    WalkNormalWest 8
    WalkNormalWest 2
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartPushPlayerAndWalkBackZ828:
    WalkNormalEast
    WalkNormalWest 8
    WalkNormalWest 2
    WalkNormalNorth
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartPushPlayerAndWalkBackZ829:
    WalkNormalEast
    WalkNormalWest 8
    WalkNormalWest 2
    WalkNormalNorth 2
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkOnSpotEast:
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkWestIntoTallGrass:
    WalkNormalWest 2
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkOnSpotEastAfterCatchingTutorial:
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartLeaveCatchingTutorial:
    WalkNormalWest 12
    EndMovement

    .balign 4, 0
Route202_Movement_PlayerDelay:
    Delay8
    FaceWest
    EndMovement

    .balign 4, 0
Route202_Movement_PlayerStepBackEast:
    LockDir
    WalkNormalEast
    UnlockDir
    EndMovement

    .balign 4, 0
Route202_Movement_PlayerWalkWestIntoTallGrass:
    WalkNormalWest 2
    EndMovement

Route202_Counterpart:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferPlayerName 0
    GetPlayerDir VAR_0x8002
    GetPlayerGender VAR_0x8000
    CallIfEq VAR_0x8000, GENDER_MALE, Route202_DawnLetMeShowPokeRadar
    CallIfEq VAR_0x8000, GENDER_FEMALE, Route202_LucasLetMeExplainPokeRadar
    CloseMessage
    PlayMusic SEQ_KUSAGASA_sseq
    AddCameraOverrideObject 189, 818
    ApplyFreeCameraMovement Route202_Movement_CameraMoveEast
    WaitMovement
    RemoveCameraOverrideObject
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartFaceGrassPatchEast
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerFaceGrassPatchEast
    WaitMovement
    WaitTime 15, VAR_RESULT
    CallIfEq VAR_0x8000, 0, Route202_DawnPokemonInPatchOfGrass
    CallIfEq VAR_0x8000, 1, Route202_LucasPokemonInPatchOfGrass
    CloseMessage
    WaitTime 15, VAR_RESULT
    PlayDefaultMusic
    CallIfEq VAR_0x8002, DIR_NORTH, Route202_PlayerCounterpartFaceEachOtherNorth
    CallIfEq VAR_0x8002, DIR_SOUTH, Route202_PlayerCounterpartFaceEachOtherSouth
    CallIfEq VAR_0x8002, DIR_WEST, Route202_PlayerCounterpartFaceEachOtherWest
    CallIfEq VAR_0x8002, DIR_EAST, Route202_PlayerCounterpartFaceEachOtherEast
    CallIfEq VAR_0x8000, GENDER_MALE, Route202_DawnItGetsInteresting
    CallIfEq VAR_0x8000, GENDER_FEMALE, Route202_LucasHeresTheStrangePart
    CloseMessage
    CallIfEq VAR_0x8002, DIR_NORTH, Route202_CounterpartLeavePokeRadarNorth
    CallIfEq VAR_0x8002, DIR_SOUTH, Route202_CounterpartLeavePokeRadarSouth
    CallIfEq VAR_0x8002, DIR_WEST, Route202_CounterpartLeavePokeRadarWest
    CallIfEq VAR_0x8002, DIR_EAST, Route202_CounterpartLeavePokeRadarEast
    GoTo Route202_CounterpartPokeRadarEnd
    End

Route202_PlayerCounterpartFaceEachOtherNorth:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkOnSpotSouth
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerWalkOnSpotNorth
    WaitMovement
    Return

Route202_PlayerCounterpartFaceEachOtherSouth:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkOnSpotNorth
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerWalkOnSpotSouth
    WaitMovement
    Return

Route202_PlayerCounterpartFaceEachOtherWest:
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerWalkOnSpotWest
    WaitMovement
    Return

Route202_PlayerCounterpartFaceEachOtherEast:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartWalkOnSpotWest
    WaitMovement
    Return

Route202_CounterpartLeavePokeRadarNorth:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartLeavePokeRadarNorth
    WaitMovement
    Return

Route202_CounterpartLeavePokeRadarSouth:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartLeavePokeRadarSouthWestEast
    WaitMovement
    Return

Route202_CounterpartLeavePokeRadarWest:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartLeavePokeRadarSouthWestEast
    WaitMovement
    Return

Route202_CounterpartLeavePokeRadarEast:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_CounterpartLeavePokeRadarSouthWestEast
    WaitMovement
    Return

Route202_CounterpartPokeRadarEnd:
    RemoveObject LOCALID_COUNTERPART
    ClearFlag FLAG_HIDE_SANDGEM_TOWN_COUNTERPART
    SetVar VAR_ROUTE_202_STATE, 3
    ReleaseAll
    End

Route202_DawnLetMeShowPokeRadar:
    Message Route202_Text_DawnLetMeShowPokeRadar
    Return

Route202_LucasLetMeExplainPokeRadar:
    Message Route202_Text_LucasLetMeExplainPokeRadar
    Return

Route202_DawnPokemonInPatchOfGrass:
    Message Route202_Text_DawnPokemonInPatchOfGrass
    Return

Route202_LucasPokemonInPatchOfGrass:
    Message Route202_Text_LucasPokemonInPatchOfGrass
    Return

Route202_DawnItGetsInteresting:
    Message Route202_Text_DawnItGetsInteresting
    Return

Route202_LucasHeresTheStrangePart:
    Message Route202_Text_LucasHeresTheStrangePart
    Return

    .balign 4, 0
Route202_Movement_CounterpartLeavePokeRadarNorth:
    WalkNormalWest
    WalkNormalSouth 3
    WalkNormalWest 10
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartLeavePokeRadarSouthWestEast:
    WalkNormalSouth 3
    WalkNormalWest 10
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartFaceGrassPatchEast:
    FaceEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkOnSpotSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkOnSpotNorth:
    WalkOnSpotNormalNorth
    EndMovement

Route202_Movement_Unused:
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CounterpartWalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

Route202_Movement_Unused2:
    Delay8
    WalkOnSpotNormalWest
    EndMovement

Route202_Movement_Unused3:
    Delay8
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
Route202_Movement_PlayerFaceGrassPatchEast:
    FaceEast
    EndMovement

    .balign 4, 0
Route202_Movement_PlayerWalkOnSpotNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
Route202_Movement_PlayerWalkOnSpotSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
Route202_Movement_PlayerWalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

Route202_Movement_Unused4:
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
Route202_Movement_CameraMoveEast:
    WalkNormalEast
    EndMovement

Route202_Arc1SetPilgrimVisibility:
    // The two travelers appear outbound and again on their way home.
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    GoToIfLt VAR_ARC1_PROGRESS, 11, Route202_Arc1PilgrimsReturn
    GoToIfGe VAR_ARC1_PROGRESS, 16, Route202_Arc1PilgrimsReturn
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    GoToIfGe VAR_ARC1_PROGRESS, 13, Route202_Arc1PilgrimsWalkHome
Route202_Arc1PilgrimsReturn:
    Return

Route202_Arc1PilgrimsWalkHome:
    SetObjectEventPos LOCALID_ARC1_PILGRIM_OLD_MAN, 171, 807
    SetObjectEventDir LOCALID_ARC1_PILGRIM_OLD_MAN, DIR_SOUTH
    SetObjectEventPos LOCALID_ARC1_PILGRIM_FATHER, 172, 820
    SetObjectEventDir LOCALID_ARC1_PILGRIM_FATHER, DIR_SOUTH
    SetObjectEventMovementType LOCALID_ARC1_PILGRIM_FATHER, MOVEMENT_TYPE_WANDER_NORTH_AND_SOUTH
    Return

Route202_Arc1SetAliceVisibility:
    SetFlag FLAG_HIDE_ROUTE_202_COUNTERPART
    GoToIfLt VAR_ARC1_PROGRESS, 11, Route202_Arc1Return
    ClearFlag FLAG_HIDE_ROUTE_202_COUNTERPART
Route202_Arc1Return:
    Return

Route202_Arc1HideAlice:
    SetFlag FLAG_HIDE_ROUTE_202_COUNTERPART
    Return

Route202_Arc1AliceExitNorth:
    ApplyMovement LOCALID_COUNTERPART, Route202_Movement_Arc1AliceExitViaNorth
Route202_Arc1AliceExitWalk:
    ApplyMovement LOCALID_PLAYER, Route202_Movement_Arc1PlayerWatchAlice
    WaitMovement
    CallCommonScript CommonScript_FadeToDefaultMusic_3
    RemoveObject LOCALID_COUNTERPART
    SetVar VAR_ROUTE_202_STATE, 1
    SetVar VAR_ARC1_PROGRESS, 12 // Arc 1: lesson done (5 Poke Balls + Town Map)
    ReleaseAll
    End

_0174_Unused_StockGate:
    GoToIfUnset FLAG_RECEIVED_PARCEL, Route202_TellYourFamily
    GetPlayerGender VAR_RESULT
    GoToIfEq VAR_RESULT, GENDER_MALE, Route202_DawnIllDemonstrateHowToCatch
    GoToIfEq VAR_RESULT, GENDER_FEMALE, Route202_LucasIllDemonstrateHowToCatch
    End

Route202_Arc1PushBack:
    Message Route202_Text_Arc1GoSeeRowanFirst
    CloseMessage
    ApplyMovement LOCALID_PLAYER, Route202_Movement_PlayerStepBackEast
    WaitMovement
    ReleaseAll
    End

Route202_Arc1AliceTalk:
    GoToIfGe VAR_ROUTE_202_STATE, 2, Route202_Counterpart
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferCounterpartName 7
    Message Route202_Text_Arc1AliceTalk
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
// Alice is at (179,z), the player at (180,z) on the coord tile. Row 830 is solid west of x180 and
// rows 832-833 are open only at x184-189, so she goes round the player and back south along x184
// toward Sandgem.
Route202_Movement_Arc1AliceExitSouth:
    WalkNormalSouth
    WalkNormalEast 5
    WalkNormalSouth 9
    EndMovement

    .balign 4, 0
Route202_Movement_Arc1AliceExitViaNorth:
    WalkNormalNorth
    WalkNormalEast 5
    WalkNormalSouth 9
    EndMovement

    .balign 4, 0
Route202_Movement_Arc1PlayerWatchAlice:
    Delay8 6
    WalkOnSpotNormalEast
    Delay8 4
    WalkOnSpotNormalSouth
    EndMovement

Route202_Arc1PilgrimOldMan:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfGe VAR_ARC1_PROGRESS, 13, Route202_Arc1PilgrimOldManHome
    Message Route202_Text_Arc1PilgrimOldMan
    GoTo Route202_Arc1PilgrimEnd

Route202_Arc1PilgrimOldManHome:
    Message Route202_Text_Arc1PilgrimOldManHome
    GoTo Route202_Arc1PilgrimEnd

Route202_Arc1PilgrimFather:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfGe VAR_ARC1_PROGRESS, 13, Route202_Arc1PilgrimFatherHome
    Message Route202_Text_Arc1PilgrimFather
    GoTo Route202_Arc1PilgrimEnd

Route202_Arc1PilgrimFatherHome:
    Message Route202_Text_Arc1PilgrimFatherHome
    GoTo Route202_Arc1PilgrimEnd

Route202_Arc1PilgrimSailor:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message Route202_Text_Arc1PilgrimSailor
    GoTo Route202_Arc1PilgrimEnd

Route202_Arc1PilgrimSister:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message Route202_Text_Arc1PilgrimSister
    GoTo Route202_Arc1PilgrimEnd

Route202_Arc1PilgrimSon:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message Route202_Text_Arc1PilgrimSon
Route202_Arc1PilgrimEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route202_Starly:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    PlayCry SPECIES_STARLY, 0
    WaitCry
    Message Route202_Text_Starly
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route202_Shinx:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    PlayCry SPECIES_SHINX, 0
    WaitCry
    Message Route202_Text_Shinx
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route202_Bidoof:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    PlayCry SPECIES_BIDOOF, 0
    WaitCry
    Message Route202_Text_Bidoof
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route202_Kricketot:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    PlayCry SPECIES_KRICKETOT, 0
    WaitCry
    Message Route202_Text_Kricketot
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route202_AlphaEncounter:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    WaitSE SE_CONFIRM_sseq_3
    Message Route202_Text_AlphaGlares
    ShowYesNoMenu VAR_RESULT
    CloseMessage
    GoToIfEq VAR_RESULT, MENU_NO, Route202_AlphaDecline
    PlaySE SEQ_SE_DP_DODON_sseq
    ShakeCamera 12, 2
    StartAlphaBattle ALPHA_SLOT_ROUTE_202
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route202_AlphaBlackOut
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    RemoveObject LOCALID_ROUTE_202_ALPHA
    Message Route202_Text_AlphaBackedOff
    WaitABPadPress
    CloseMessage
    AlphaPostWinAuraPulse VAR_RESULT
    GoToIfEq VAR_RESULT, 1, Route202_AlphaResonance
    GoToIfEq VAR_RESULT, 2, Route202_AlphaAuraUnlocked
    ReleaseAll
    End

Route202_AlphaResonance:
    Message Route202_Text_AlphaResonance
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route202_AlphaAuraUnlocked:
    PlayFanfare SEQ_FANFA4_sseq
    WaitFanfare
    Message Route202_Text_AlphaAuraUnlocked
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route202_AlphaDecline:
    ReleaseAll
    End

Route202_AlphaBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End
