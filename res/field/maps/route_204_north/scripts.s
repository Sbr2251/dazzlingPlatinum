#include "macros/scrcmd.inc"
#include "res/text/bank/route_204_north.h"
#include "res/field/maps/locals/route_204_north.h"


    ScriptEntry Route204North_Youngster
    ScriptEntry Route204North_AceTrainerF
    ScriptEntry Route204North_ArrowSignpostFloaromaTown
    ScriptEntry Route204North_Arc2OnFrameResonator
    ScriptEntry Route204North_Arc2Alice
    ScriptEntry Route204North_Arc2Cyrus
    ScriptEntry Route204North_Arc2Garius
    ScriptEntry Route204North_Arc2Boulder
    ScriptEntry Route204North_Arc2RockSmashed
    ScriptEntry Route204North_OnTransition
    ScriptEntryEnd

Route204North_Youngster:
    NPCMessage Route204North_Text_RaisingDifferentPokemon
    End

Route204North_AceTrainerF:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_RECEIVED_ROUTE_204_NORTH_TM78, Route204North_CaptivateOppositeGender
    Message Route204North_Text_HaveThisTM
    SetVar VAR_0x8004, ITEM_TM78
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route204North_BagIsFull
    CallCommonScript CommonScript_AddItemQuantity
    SetFlag FLAG_RECEIVED_ROUTE_204_NORTH_TM78
    GoTo Route204North_CaptivateOppositeGender

Route204North_CaptivateOppositeGender:
    Message Route204North_Text_CaptivateOppositeGender
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route204North_BagIsFull:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
    End

Route204North_ArrowSignpostFloaromaTown:
    ShowArrowSign Route204North_Text_SignFloaromaTown
    End

// ================================================================================================================
// DISABLED: the morning Resonator scene moved to Verity Bluffs, under the Spiral Tower summit where the
// first Totem now lives. OnTransition hides Alice, Cyrus, Garius, the cracked rock and both boulders on
// every load, events.json carries no coord event, init.s has no frame table, and each Arc 2 entry point
// below is an End stub. The bodies stay under *Disabled labels, unreachable, and the ScriptEntry slots
// don't move. The stock trainers and signpost above are untouched.
//
// Historical notes (workstream s-route204, the Route 204 North half of screenplay 2.8):
//
// Flags (s-route204 block 0x0936-0x0939): none needed on this map. Map-local temporaries, set every load in
// Route204North_OnTransition (0x20 is the stock cut tree):
//   FLAG_MAP_LOCAL_HIDE_OBSTACLE_16 = hide Alice      FLAG_MAP_LOCAL_HIDE_OBSTACLE_17 = hide Cyrus     FLAG_MAP_LOCAL_HIDE_OBSTACLE_18 = hide Garius
//   FLAG_MAP_LOCAL_HIDE_OBSTACLE_19 = hide the cracked rock (171,675)                 FLAG_MAP_LOCAL_HIDE_OBSTACLE_20 = hide the two boulders
//
// VAR_ARC2_PROGRESS on this map:
//   <16    stock route (none of the Arc 2 objects).
//   16     Ravaged Path's 2.8 script warps the player to (171,678) facing north; Alice (170,678) and Cyrus (172,678)
//          flank them. The cracked rock (171,675) sits between two boulders (170,675) (172,675) across the 3-wide
//          path north. The frame script gives the Resonator (ITEM_PORTAL_READER was removed at Ravaged Path) and
//          sets 17.
//   17     the rock is the stock field-move rock (script 10001: the resonator workstream's Resonator path).
//          Stepping onto its tile once it's smashed runs the coord event: 18, Alice's lines, Garius walks down from
//          Floaroma's side, then Garius, Alice and Cyrus leave north. Sets 19.
//   19+    the boulders stay; the rock, Alice, Cyrus and Garius are gone.

Route204North_OnTransition:
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_20
    End

// 16: morning, at the rock. Alice hands over the Resonator.
Route204North_Arc2OnFrameResonator:
    End

Route204North_Arc2OnFrameResonatorDisabled:
    LockAll
    WaitTime 20, VAR_RESULT
    ApplyMovement LOCALID_PLAYER, Route204North_Movement_FaceWest
    ApplyMovement LOCALID_ARC2_ALICE, Route204North_Movement_FaceEast
    WaitMovement
    BufferCounterpartName 7
    Message Route204North_Text_Arc2AliceResonator
    WaitABPadPress
    BufferCounterpartName 7
    Message Route204North_Text_Arc2AliceHoldsShard
    WaitABPadPress
    CloseMessage
    SetVar VAR_0x8004, ITEM_RESONATOR
    SetVar VAR_0x8005, 1
    CallCommonScript CommonScript_AddItemQuantity
    WaitABPadPress
    CloseMessage
    SetVar VAR_ARC2_PROGRESS, 17
    ApplyMovement LOCALID_PLAYER, Route204North_Movement_FaceNorth
    WaitMovement
    ReleaseAll
    End

Route204North_Arc2Alice:
    End

Route204North_Arc2AliceDisabled:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferCounterpartName 7
    Message Route204North_Text_Arc2AliceHoldsShard
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route204North_Arc2Cyrus:
    End

Route204North_Arc2CyrusDisabled:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message Route204North_Text_Arc2CyrusEllipsis
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route204North_Arc2Garius:
    End

Route204North_Arc2GariusDisabled:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferRivalName 1
    Message Route204North_Text_Arc2GariusFineGood
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route204North_Arc2Boulder:
    End

Route204North_Arc2BoulderDisabled:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message Route204North_Text_Arc2Boulder
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

// 17, the player steps onto the smashed rock's tile (171,675).
Route204North_Arc2RockSmashed:
    End

Route204North_Arc2RockSmashedDisabled:
    LockAll
    SetVar VAR_ARC2_PROGRESS, 18
    ApplyMovement LOCALID_ARC2_ALICE, Route204North_Movement_AliceStepUp
    ApplyMovement LOCALID_ARC2_CYRUS, Route204North_Movement_CyrusStepUp
    ApplyMovement LOCALID_PLAYER, Route204North_Movement_FaceSouth
    WaitMovement
    BufferCounterpartName 7
    Message Route204North_Text_Arc2AliceItWorks
    WaitABPadPress
    CloseMessage
    // Garius walks down from the north (Floaroma's side), looking at his Poketch
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    AddObject LOCALID_ARC2_GARIUS
    ApplyMovement LOCALID_ARC2_GARIUS, Route204North_Movement_GariusWalkDown
    WaitMovement
    ApplyMovement LOCALID_PLAYER, Route204North_Movement_FaceNorth
    ApplyMovement LOCALID_ARC2_ALICE, Route204North_Movement_FaceNorth
    ApplyMovement LOCALID_ARC2_CYRUS, Route204North_Movement_FaceNorth
    WaitMovement
    BufferRivalName 1
    Message Route204North_Text_Arc2GariusMissedCalls
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_GARIUS, Route204North_Movement_GariusLookUp
    WaitMovement
    Message Route204North_Text_Arc2GariusCooledOff
    WaitABPadPress
    Message Route204North_Text_Arc2GariusFineGood
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_GARIUS, Route204North_Movement_GariusLeave
    WaitMovement
    RemoveObject LOCALID_ARC2_GARIUS
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    WaitTime 20, VAR_RESULT
    ApplyMovement LOCALID_PLAYER, Route204North_Movement_FaceSouth
    ApplyMovement LOCALID_ARC2_CYRUS, Route204North_Movement_FaceWest
    WaitMovement
    Message Route204North_Text_Arc2CyrusDistance
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_ALICE, Route204North_Movement_FaceEast
    WaitMovement
    BufferCounterpartName 7
    Message Route204North_Text_Arc2AliceFloaroma
    WaitABPadPress
    CloseMessage
    // The player steps aside to (170,674); Alice, then Cyrus, go north through the gap
    ApplyMovement LOCALID_PLAYER, Route204North_Movement_PlayerStepAside
    WaitMovement
    ApplyMovement LOCALID_ARC2_ALICE, Route204North_Movement_AliceLeave
    WaitMovement
    RemoveObject LOCALID_ARC2_ALICE
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    ApplyMovement LOCALID_ARC2_CYRUS, Route204North_Movement_CyrusLeave
    WaitMovement
    RemoveObject LOCALID_ARC2_CYRUS
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    SetVar VAR_ARC2_PROGRESS, 19
    ReleaseAll
    End

    .balign 4, 0
Route204North_Movement_FaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
Route204North_Movement_FaceEast:
    FaceEast
    EndMovement

    .balign 4, 0
Route204North_Movement_FaceNorth:
    FaceNorth
    EndMovement

    .balign 4, 0
Route204North_Movement_FaceSouth:
    FaceSouth
    EndMovement

    .balign 4, 0
Route204North_Movement_AliceStepUp:
    WalkNormalNorth 2
    FaceEast
    EndMovement

    .balign 4, 0
Route204North_Movement_CyrusStepUp:
    WalkNormalNorth 2
    FaceWest
    EndMovement

    .balign 4, 0
Route204North_Movement_GariusWalkDown:
    WalkSlowSouth 2
    FaceSouth
    EndMovement

    .balign 4, 0
Route204North_Movement_GariusLookUp:
    Delay8
    FaceSouth
    EndMovement

    .balign 4, 0
Route204North_Movement_GariusLeave:
    FaceNorth
    WalkNormalNorth 2
    EndMovement

    .balign 4, 0
Route204North_Movement_PlayerStepAside:
    WalkNormalNorth
    WalkNormalWest
    FaceEast
    EndMovement

    .balign 4, 0
Route204North_Movement_AliceLeave:
    WalkNormalEast
    WalkNormalNorth 4
    EndMovement

    .balign 4, 0
Route204North_Movement_CyrusLeave:
    WalkNormalWest
    WalkNormalNorth 4
    EndMovement
