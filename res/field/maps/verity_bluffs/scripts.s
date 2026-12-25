#include "macros/scrcmd.inc"
#include "res/text/bank/verity_bluffs.h"
#include "res/field/maps/locals/verity_bluffs.h"
#include "res/text/bank/arc2_common.h"
#include "generated/text_banks.h"


    ScriptEntry VerityBluffs_OnTransition
    ScriptEntry VerityBluffs_Healer
    ScriptEntry VerityBluffs_Hiker
    ScriptEntry VerityBluffs_Picnicker
    ScriptEntry VerityBluffs_Lass
    ScriptEntry VerityBluffs_SignCanalave
    ScriptEntry VerityBluffs_SignFloaroma
    ScriptEntry VerityBluffs_Wingull
    ScriptEntry VerityBluffs_Buizel
    ScriptEntry VerityBluffs_Pachirisu
    ScriptEntry VerityBluffs_Combee
    ScriptEntry VerityBluffs_Arc2Alice
    ScriptEntry VerityBluffs_Arc2Cyrus
    ScriptEntry VerityBluffs_Arc2Grunt
    ScriptEntry VerityBluffs_Arc2Rift
    ScriptEntry VerityBluffs_Arc2Frame
    ScriptEntry VerityBluffs_Arc2Garius
    ScriptEntry VerityBluffs_Arc2Boulder
    ScriptEntry VerityBluffs_Arc2Crystal
    ScriptEntry VerityBluffs_Arc2SceneL0
    ScriptEntry VerityBluffs_Arc2OnFrameBack
    ScriptEntry VerityBluffs_Arc2OnFrameResonator
    ScriptEntry VerityBluffs_Arc2RockSmashed
    ScriptEntryEnd

VerityBluffs_OnTransition:
    SetVar VAR_MAP_LOCAL_0x0F, 0
    CallIfEq VAR_ARC2_PROGRESS, 16, VerityBluffs_ArmResonator
    SetVar VAR_MAP_LOCAL_0x01, 0
    SetVar VAR_MAP_LOCAL_0x02, 0
    SetVar VAR_MAP_LOCAL_0x05, 0
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_10
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_2
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_3
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_4
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_5
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_6
    SetFlag FLAG_MAP_LOCAL_0x3E
    SetFlag FLAG_MAP_LOCAL_0x3F
    SetFlag FLAG_MAP_LOCAL_0x18
    GoToIfLt VAR_ARC2_PROGRESS, 9, VerityBluffs_OnTransitionEnd
    ClearFlag FLAG_MAP_LOCAL_0x3F
    GoToIfGe VAR_ARC2_PROGRESS, 19, VerityBluffs_OnTransitionDone
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_10
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_6
    GoToIfGe VAR_ARC2_PROGRESS, 18, VerityBluffs_OnTransitionBridge
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_5
    GoToIfGe VAR_ARC2_PROGRESS, 16, VerityBluffs_OnTransitionBridge
    GoToIfEq VAR_ARC2_PROGRESS, 15, VerityBluffs_OnTransitionBack
    // 9..14: the rift and both crystals corrupt the summit, and the rockslide already seals the bridge
    ClearFlag FLAG_MAP_LOCAL_0x3E
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_2
    GoToIfGe VAR_ARC2_PROGRESS, 11, VerityBluffs_OnTransitionRiftOpen
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_3
    SetVar VAR_MAP_LOCAL_0x01, 1
    SetObjectEventPos LOCALID_ARC2_ALICE, 45, 659
    SetObjectEventDir LOCALID_ARC2_ALICE, DIR_EAST
    SetObjectEventMovementType LOCALID_ARC2_ALICE, MOVEMENT_TYPE_LOOK_EAST
    SetObjectEventPos LOCALID_ARC2_CYRUS, 47, 659
    SetObjectEventDir LOCALID_ARC2_CYRUS, DIR_WEST
    SetObjectEventMovementType LOCALID_ARC2_CYRUS, MOVEMENT_TYPE_LOOK_WEST
    SetObjectEventPos LOCALID_ARC2_GRUNT_M, 45, 656
    SetObjectEventPos LOCALID_ARC2_GRUNT_F, 47, 656
    End

VerityBluffs_OnTransitionRiftOpen:
    SetObjectEventPos LOCALID_ARC2_CYRUS, 47, 658
    SetObjectEventDir LOCALID_ARC2_CYRUS, DIR_NORTH
    SetObjectEventMovementType LOCALID_ARC2_CYRUS, MOVEMENT_TYPE_LOOK_NORTH
    SetObjectEventPos LOCALID_ARC2_ALICE, 45, 659
    SetObjectEventDir LOCALID_ARC2_ALICE, DIR_EAST
    SetObjectEventMovementType LOCALID_ARC2_ALICE, MOVEMENT_TYPE_LOOK_EAST
    End

// 15: Hitmonlee calmed, so 0x3E stays set and the summit is clean again the moment the DW exit lands
VerityBluffs_OnTransitionBack:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_2
    SetObjectEventPos LOCALID_ARC2_CYRUS, 45, 658
    SetObjectEventDir LOCALID_ARC2_CYRUS, DIR_EAST
    SetObjectEventMovementType LOCALID_ARC2_CYRUS, MOVEMENT_TYPE_LOOK_EAST
    SetObjectEventPos LOCALID_ARC2_ALICE, 45, 660
    SetObjectEventDir LOCALID_ARC2_ALICE, DIR_EAST
    SetObjectEventMovementType LOCALID_ARC2_ALICE, MOVEMENT_TYPE_LOOK_EAST
    End

// 16..18: Alice and Cyrus wait west of the rockslide; Garius is staged east of it, hidden until the demo lands
VerityBluffs_OnTransitionBridge:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_2
    SetObjectEventPos LOCALID_ARC2_ALICE, 77, 656
    SetObjectEventDir LOCALID_ARC2_ALICE, DIR_EAST
    SetObjectEventMovementType LOCALID_ARC2_ALICE, MOVEMENT_TYPE_LOOK_EAST
    SetObjectEventPos LOCALID_ARC2_CYRUS, 77, 658
    SetObjectEventDir LOCALID_ARC2_CYRUS, DIR_EAST
    SetObjectEventMovementType LOCALID_ARC2_CYRUS, MOVEMENT_TYPE_LOOK_EAST
    SetObjectEventPos LOCALID_ARC2_GARIUS, 83, 657
    SetObjectEventDir LOCALID_ARC2_GARIUS, DIR_WEST
    SetObjectEventMovementType LOCALID_ARC2_GARIUS, MOVEMENT_TYPE_LOOK_WEST
    GoToIfNe VAR_ARC2_PROGRESS, 17, VerityBluffs_OnTransitionEnd
    SetVar VAR_MAP_LOCAL_0x02, 1
    End

// 19+: the two boulders and the frame stay as the scar of it; the cracked rock never returns, so the bridge is open
VerityBluffs_OnTransitionDone:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_6
VerityBluffs_OnTransitionEnd:
    End

VerityBluffs_Healer:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message VerityBluffs_Text_HealerWelcome
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    PlayFanfare SEQ_ASA_sseq
    WaitFanfare
    HealParty
    FadeScreenIn
    WaitFadeScreen
    Message VerityBluffs_Text_HealerRestored
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

VerityBluffs_Hiker:
    NPCMessage VerityBluffs_Text_HikerOverlook
    End

VerityBluffs_Picnicker:
    NPCMessage VerityBluffs_Text_PicnickerBridge
    End

VerityBluffs_Lass:
    NPCMessage VerityBluffs_Text_LassFloaroma
    End

VerityBluffs_SignCanalave:
    ShowArrowSign VerityBluffs_Text_SignCanalave
    End

VerityBluffs_SignFloaroma:
    ShowArrowSign VerityBluffs_Text_SignFloaroma
    End

VerityBluffs_Wingull:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    PlayCry SPECIES_WINGULL, 0
    WaitCry
    Message VerityBluffs_Text_Wingull
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

VerityBluffs_Buizel:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    PlayCry SPECIES_BUIZEL, 0
    WaitCry
    Message VerityBluffs_Text_Buizel
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

VerityBluffs_Pachirisu:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    PlayCry SPECIES_PACHIRISU, 0
    WaitCry
    Message VerityBluffs_Text_Pachirisu
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

VerityBluffs_Combee:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    PlayCry SPECIES_COMBEE, 0
    WaitCry
    Message VerityBluffs_Text_Combee
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

// ================================================================================================================
// Arc 2: the first totem (Hitmonlee), Leak L0, the Resonator morning-after and the S8 echo replay, moved here
// from Ravaged Path + Route 204 North onto the Spiral Tower summit (MAP_682) and the arched limestone bridge
// (MAP_683). VAR_ARC2_PROGRESS 9 -> 19 plays out entirely on this map, apart from the Distortion World itself.
//
// Geometry (read from map_data_682/683.bin): the tower warps land at (46,662)/(47,662), the causeway runs north
// through (45..47,661) and the summit terrace opens up from z=660. The bridge is the only way east: MAP_683 is
// solid at x=73..86 except z=656..658, so a rockslide at x=80 across those three rows seals the route outright.
//
// Map-local temporaries, set on every load in VerityBluffs_OnTransition:
//   FLAG_MAP_LOCAL_HIDE_OBSTACLE_1  Alice          _2 Cyrus      _3 both Eclipse grunts   _4 Garius
//   FLAG_MAP_LOCAL_HIDE_OBSTACLE_5  cracked rock  _6 boulders   _10 ambient summit/bridge NPCs, hidden 9..18
//   FLAG_MAP_LOCAL_0x3E  the rift and both violet crystals (9..14 only, so 15 restores the clean summit)
//   FLAG_MAP_LOCAL_0x3F  the shard frame (>= 9, it stays for the S8 echo)   FLAG_MAP_LOCAL_0x18  echo ghosts
//   VAR_MAP_LOCAL_0x01   arms the summit coord event (progress 9)   VAR_MAP_LOCAL_0x02  the bridge one (17)
//   VAR_MAP_LOCAL_0x05   echo ghost opacity (src/field_move_tasks.c)
//
//   <9     stock bluffs.  9      Scene 2.5 on the summit terrace -> 13 (12 mid-scene, battle won).
//   13-14  the rift takes you to DW_RAVAGED_PATH.  15  back here, 2.8a, one night passes -> 16 at the bridge.
//   16     Alice hands over the Resonator -> 17.  17  smash the cracked rock and step through -> 18 -> 19, east open.
//   19+    the boulders and the frame stay; the cracked rock doesn't come back.

VerityBluffs_End:
    End

// ------------------------------------------------------------------------------------------------ talk scripts
VerityBluffs_Arc2Alice:
    GoToIfLt VAR_ARC2_PROGRESS, 11, VerityBluffs_Arc2SceneL0
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfGe VAR_ARC2_PROGRESS, 16, VerityBluffs_Arc2AliceBridge
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceWatch
    GoTo VerityBluffs_Arc2TalkEnd
    End

VerityBluffs_Arc2AliceBridge:
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceHoldsShard
VerityBluffs_Arc2TalkEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

VerityBluffs_Arc2Cyrus:
    GoToIfLt VAR_ARC2_PROGRESS, 11, VerityBluffs_Arc2SceneL0
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfGe VAR_ARC2_PROGRESS, 16, VerityBluffs_Arc2CyrusBridge
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2CyrusGoThrough
    GoTo VerityBluffs_Arc2TalkEnd
    End

VerityBluffs_Arc2CyrusBridge:
    Message VerityBluffs_Text_Arc2CyrusEllipsis
    GoTo VerityBluffs_Arc2TalkEnd
    End

VerityBluffs_Arc2Grunt:
    GoTo VerityBluffs_Arc2SceneL0
    End

VerityBluffs_Arc2Garius:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferRivalName 1
    Message VerityBluffs_Text_Arc2GariusFineGood
    GoTo VerityBluffs_Arc2TalkEnd
    End

VerityBluffs_Arc2Boulder:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message VerityBluffs_Text_Arc2Boulder
    GoTo VerityBluffs_Arc2TalkEnd
    End

VerityBluffs_Arc2Crystal:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message VerityBluffs_Text_Arc2Crystal
    GoTo VerityBluffs_Arc2TalkEnd
    End

// The frame (47,657) stays on the summit from 9 on, and it's where the S8 echo replays.
VerityBluffs_Arc2Frame:
    GoToIfLt VAR_ARC2_PROGRESS, 9, VerityBluffs_End
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message VerityBluffs_Text_Arc2Frame
    WaitButton
    CloseMessage
    Call VerityBluffs_Echo
    ReleaseAll
    End

// Touching the open rift (13-14): into the Distortion World. Its exit warps back to (46,658) here.
VerityBluffs_Arc2Rift:
    GoToIfLt VAR_ARC2_PROGRESS, 13, VerityBluffs_End
    GoToIfGe VAR_ARC2_PROGRESS, 15, VerityBluffs_End
    LockAll
    SetVar VAR_ARC2_PROGRESS, 14
    PlaySE SEQ_SE_PL_SYUWA_sseq
    FadeScreenOut
    WaitFadeScreen
    DoDWWarp
    ReturnToField
    Warp MAP_HEADER_DW_RAVAGED_PATH, 20, 12, DIR_WEST
    FadeScreenIn
    WaitFadeScreen
    End

// ------------------------------------------------------------------------------------------------ 2.5
// The coord event across (45..47,660) starts it, one step off the causeway; the player is first walked to
// (46,659), between Alice (45,659) and Cyrus (47,659), with the rift and frame two rows north.
VerityBluffs_Arc2SceneL0:
    LockAll
    SetVar VAR_MAP_LOCAL_0x01, 0
    SetVar VAR_ARC2_PROGRESS, 10
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfNe VAR_0x8005, 661, VerityBluffs_Arc2SceneL0Elsewhere
    GoToIfEq VAR_0x8004, 45, VerityBluffs_Arc2SceneL0FromWest
    GoToIfEq VAR_0x8004, 47, VerityBluffs_Arc2SceneL0FromEast
    GoToIfNe VAR_0x8004, 46, VerityBluffs_Arc2SceneL0Elsewhere
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_PlayerWalkUp1
    WaitMovement
    GoTo VerityBluffs_Arc2SceneL0Placed
    End

// Talking to Alice, Cyrus or a grunt first can start it from anywhere, so fade the player into place.
VerityBluffs_Arc2SceneL0Elsewhere:
    FadeScreenOut
    WaitFadeScreen
    SetPosition LOCALID_PLAYER, 46, 0, 659, DIR_NORTH
    FadeScreenIn
    WaitFadeScreen
    GoTo VerityBluffs_Arc2SceneL0Placed
    End

VerityBluffs_Arc2SceneL0FromWest:
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_PlayerInFromWest
    WaitMovement
    GoTo VerityBluffs_Arc2SceneL0Placed
    End

VerityBluffs_Arc2SceneL0FromEast:
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_PlayerInFromEast
    WaitMovement
VerityBluffs_Arc2SceneL0Placed:
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceWest
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_FaceEast
    WaitMovement
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceReadings
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceEast
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_FaceWest
    WaitMovement
    Message VerityBluffs_Text_Arc2CyrusStayClose
    WaitButton
    CloseMessage
    // Player to (46,658) in front of the rift, Cyrus to (47,658) in front of the frame
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_PlayerStepToRift
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_CyrusWalkUp1
    WaitMovement
    ApplyMovement LOCALID_ARC2_GRUNT_M, VerityBluffs_Movement_GruntNotice
    ApplyMovement LOCALID_ARC2_GRUNT_F, VerityBluffs_Movement_GruntNotice
    WaitMovement
    Message VerityBluffs_Text_Arc2GruntRightOnTime
    WaitButton
    Message VerityBluffs_Text_Arc2GruntWalkedOut
    WaitButton
    CloseMessage
VerityBluffs_Arc2TagBattle:
    Call VerityBluffs_SetCyrusPartner
    StartTagBattle VAR_0x8004, TRAINER_ECLIPSE_GRUNT_ARC2_01, TRAINER_ECLIPSE_GRUNT_ARC2_02
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VerityBluffs_Arc2LostBattle
    SetVar VAR_ARC2_PROGRESS, 12
    Message VerityBluffs_Text_Arc2GruntDoesntMatter
    WaitButton
    CloseMessage
    // The grunts run east across the bluffs, toward the bridge and Floaroma
    ApplyMovement LOCALID_ARC2_GRUNT_M, VerityBluffs_Movement_GruntRunEast
    ApplyMovement LOCALID_ARC2_GRUNT_F, VerityBluffs_Movement_GruntRunEast
    WaitMovement
    RemoveObject LOCALID_ARC2_GRUNT_M
    RemoveObject LOCALID_ARC2_GRUNT_F
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_3
    WaitTime 15, VAR_RESULT
    // Cyrus is already at the frame (47,658); he looks it over
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_CyrusToFrame
    WaitMovement
    WaitTime 20, VAR_RESULT
    Message VerityBluffs_Text_Arc2CyrusEllipsis
    WaitButton
    CloseMessage
    WaitTime 15, VAR_RESULT
    Message VerityBluffs_Text_Arc2CyrusSeenMachine
    WaitButton
    CloseMessage
    // Alice runs up from her readings to (45,658)
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_AliceRunIn
    WaitMovement
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceWest
    WaitMovement
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceHowDidTheyKnow
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_FaceWest
    WaitMovement
    Message VerityBluffs_Text_Arc2CyrusHowThatLooks
    WaitButton
    CloseMessage
    Call VerityBluffs_LedgerL0
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceEyesOpen
    WaitButton
    CloseMessage
    // The rift wakes
    SetVar VAR_ARC2_PROGRESS, 13
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceNorth
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_FaceNorth
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_FaceNorth
    WaitMovement
    PlaySE SEQ_SE_PL_SYUWA_sseq
    ShakeCamera 16, 2
    FadeScreenOut FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    FadeScreenIn FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    WaitFanfare
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_FaceWest
    WaitMovement
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2CyrusGoThrough
    WaitButton
    CloseMessage
    // Alice goes back to her readings at (45,659); Cyrus waits by the rift at (47,658)
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_AliceBackToReadings
    WaitMovement
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_FaceNorth
    WaitMovement
    SetObjectEventMovementType LOCALID_ARC2_CYRUS, MOVEMENT_TYPE_LOOK_NORTH
    SetObjectEventMovementType LOCALID_ARC2_ALICE, MOVEMENT_TYPE_LOOK_EAST
    ReleaseAll
    End

// A lost tag battle is no game over: back to the field, the party is healed, and the grunts go again.
VerityBluffs_Arc2LostBattle:
    ReturnToField
    FadeScreenIn FADE_SCREEN_SPEED_MEDIUM
    WaitFadeScreen
    HealParty
    WaitTime 20, VAR_RESULT
    GoTo VerityBluffs_Arc2TagBattle
    End

// Cyrus fights with the starter weak to the player's; the id suffix is the PLAYER's starter.
VerityBluffs_SetCyrusPartner:
    GetPlayerStarterSpecies VAR_RESULT
    SetVar VAR_0x8004, TRAINER_CYRUS_ARC2_1_CHIMCHAR
    GoToIfEq VAR_RESULT, SPECIES_CHIMCHAR, VerityBluffs_Return
    SetVar VAR_0x8004, TRAINER_CYRUS_ARC2_1_PIPLUP
    GoToIfEq VAR_RESULT, SPECIES_PIPLUP, VerityBluffs_Return
    SetVar VAR_0x8004, TRAINER_CYRUS_ARC2_1_TURTWIG
VerityBluffs_Return:
    Return

// Ledger L0: prompt from arc2_common, 4-way menu, B = Bad luck. VAR_ARC2_SUSPECT += pick (0 Cyrus, 1 Garius,
// 2 Alice, 3 Bad luck) + 256 (L0 answered). Runs once, and there's one neutral reaction box per pick.
VerityBluffs_LedgerL0:
    BufferRivalName 1
    BufferCounterpartName 7
    MessageFromBank TEXT_BANK_ARC2_COMMON, Arc2Common_Text_LedgerWhoKnew
    InitLocalTextMenu 31, 9, 0, VAR_RESULT
    SetMenuXOriginToRight
    AddMenuEntryImm VerityBluffs_Text_Arc2LedgerCyrus, 0
    AddMenuEntryImm VerityBluffs_Text_Arc2LedgerGarius, 1
    BufferCounterpartName 7
    AddMenuEntryImm VerityBluffs_Text_Arc2LedgerAlice, 2
    AddMenuEntryImm VerityBluffs_Text_Arc2LedgerBadLuck, 3
    ShowMenu
    SetVar VAR_0x8008, VAR_RESULT
    GoToIfEq VAR_0x8008, 0, VerityBluffs_LedgerL0Cyrus
    GoToIfEq VAR_0x8008, 1, VerityBluffs_LedgerL0Garius
    GoToIfEq VAR_0x8008, 2, VerityBluffs_LedgerL0Alice
    GoTo VerityBluffs_LedgerL0BadLuck
    End

VerityBluffs_LedgerL0Cyrus:
    SetVar VAR_0x8009, 256
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2ReactCyrus
    GoTo VerityBluffs_LedgerL0Store
    End

VerityBluffs_LedgerL0Garius:
    SetVar VAR_0x8009, 257
    BufferRivalName 1
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2ReactGarius
    GoTo VerityBluffs_LedgerL0Store
    End

VerityBluffs_LedgerL0Alice:
    SetVar VAR_0x8009, 258
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2ReactAlice
    GoTo VerityBluffs_LedgerL0Store
    End

VerityBluffs_LedgerL0BadLuck:
    SetVar VAR_0x8009, 259
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2ReactBadLuck
    GoTo VerityBluffs_LedgerL0Store
    End

VerityBluffs_LedgerL0Store:
    WaitButton
    CloseMessage
    GoToIfGe VAR_ARC2_SUSPECT, 256, VerityBluffs_Return
    AddVar VAR_ARC2_SUSPECT, VAR_0x8009
    Return

// ------------------------------------------------------------------------------------------------ 2.8a
// Back from the DW at 15, at (46,658) facing south with Cyrus at (45,658) and Alice at (45,660). The rift and both
// crystals are gone, so the summit the player first sees here is the clean golden one again.
VerityBluffs_Arc2OnFrameBack:
    LockAll
    WaitTime 20, VAR_RESULT
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_ExclamationMark
    WaitMovement
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_AliceRunToPlayer
    WaitMovement
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceReadingsDropped
    WaitButton
    CloseMessage
    WaitTime 15, VAR_RESULT
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceItsClear
    WaitButton
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceOneNight
    WaitButton
    CloseMessage
    RemoveItem ITEM_PORTAL_READER, 1, VAR_RESULT
    BufferPlayerName 0
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2HandedReader
    WaitButton
    CloseMessage
    // One night passes. Morning: the arched bridge, west of the rockslide at x=80. This same-map warp reloads
    // the map, so OnTransition restages Alice and Cyrus at the bridge and the frame table picks up 16.
    FadeScreenOut FADE_SCREEN_SPEED_MEDIUM
    WaitFadeScreen
    HealParty
    SetVar VAR_ARC2_PROGRESS, 16
    WaitTime 30, VAR_RESULT
    Warp MAP_HEADER_VERITY_BLUFFS, 77, 657, DIR_EAST
    FadeScreenIn FADE_SCREEN_SPEED_MEDIUM
    WaitFadeScreen
    ReleaseAll
    End

// ------------------------------------------------------------------------------------------------ 2.8b
// 16: morning at the rockslide, player (77,657), Alice (77,656), Cyrus (77,658). Alice hands over the Resonator,
// then the cracked rock at (80,657) is the stock field-move rock (FieldMoves_Rock, the Resonator path).
VerityBluffs_ArmResonator:
    SetVar VAR_MAP_LOCAL_0x0F, 1
    Return

VerityBluffs_Arc2OnFrameResonator:
    SetVar VAR_MAP_LOCAL_0x0F, 0 // disarm first: an armed frame script eats every input
    CanFitItem ITEM_RESONATOR, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, TRUE, VerityBluffs_Arc2OnFrameResonatorStart
    LockAll
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
VerityBluffs_Arc2OnFrameResonatorWaiting:
    End
VerityBluffs_Arc2OnFrameResonatorStart:
    LockAll
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfNe VAR_0x8004, 77, VerityBluffs_Arc2ResonatorWarp
    GoToIfNe VAR_0x8005, 657, VerityBluffs_Arc2ResonatorWarp
    GoTo VerityBluffs_Arc2ResonatorScene
VerityBluffs_Arc2ResonatorWarp:
    FadeScreenOut
    WaitFadeScreen
    Warp MAP_HEADER_VERITY_BLUFFS, 77, 657, DIR_EAST
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End
VerityBluffs_Arc2ResonatorScene:
    WaitTime 20, VAR_RESULT
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceNorth
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_FaceSouth
    WaitMovement
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceResonator
    WaitABPadPress
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceHoldsShard
    WaitABPadPress
    CloseMessage
    SetVar VAR_0x8004, ITEM_RESONATOR
    SetVar VAR_0x8005, 1
    CallCommonScript CommonScript_AddItemQuantity
    WaitABPadPress
    CloseMessage
    SetVar VAR_ARC2_PROGRESS, 17
    SetVar VAR_MAP_LOCAL_0x02, 1
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceEast
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_FaceEast
    WaitMovement
    ReleaseAll
    End

// 17, the player steps onto the smashed rock's tile (80,657). Garius comes back from the Floaroma side, and
// everybody leaves east through the gap the Resonator just opened.
VerityBluffs_Arc2RockSmashed:
    LockAll
    SetVar VAR_MAP_LOCAL_0x02, 0
    SetVar VAR_ARC2_PROGRESS, 18
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_AliceStepUp
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_CyrusStepUp
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceWest
    WaitMovement
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceItWorks
    WaitABPadPress
    CloseMessage
    // Garius walks back from the east, looking at his Pokétch
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_4
    AddObject LOCALID_ARC2_GARIUS
    ApplyMovement LOCALID_ARC2_GARIUS, VerityBluffs_Movement_GariusWalkIn
    WaitMovement
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceEast
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_FaceEast
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_FaceEast
    WaitMovement
    BufferRivalName 1
    Message VerityBluffs_Text_Arc2GariusMissedCalls
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_GARIUS, VerityBluffs_Movement_GariusLookUp
    WaitMovement
    Message VerityBluffs_Text_Arc2GariusCooledOff
    WaitABPadPress
    Message VerityBluffs_Text_Arc2GariusFineGood
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_GARIUS, VerityBluffs_Movement_GariusLeave
    WaitMovement
    RemoveObject LOCALID_ARC2_GARIUS
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_4
    WaitTime 20, VAR_RESULT
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_FaceWest
    WaitMovement
    Message VerityBluffs_Text_Arc2CyrusDistance
    WaitABPadPress
    CloseMessage
    BufferCounterpartName 7
    Message VerityBluffs_Text_Arc2AliceFloaroma
    WaitABPadPress
    CloseMessage
    // The player steps aside to (81,656) so Alice, then Cyrus, can go east through the gap
    ApplyMovement LOCALID_PLAYER, VerityBluffs_Movement_PlayerStepAside
    WaitMovement
    ApplyMovement LOCALID_ARC2_ALICE, VerityBluffs_Movement_AliceLeave
    WaitMovement
    RemoveObject LOCALID_ARC2_ALICE
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    ApplyMovement LOCALID_ARC2_CYRUS, VerityBluffs_Movement_CyrusLeave
    WaitMovement
    RemoveObject LOCALID_ARC2_CYRUS
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_2
    SetVar VAR_ARC2_PROGRESS, 19
    ReleaseAll
    End

// ------------------------------------------------------------------------------------------------ echo (S8)
// Called from the frame script after its line. The ghosts replay the torture on the terrace north of the frame.
VerityBluffs_Echo:
    GoToIfGe VAR_ARC2_PROGRESS, 16, VerityBluffs_EchoCheck
    Return

VerityBluffs_EchoCheck:
    GoToIfUnset FLAG_TOTEM_VESPIQUEN_DEFEATED, VerityBluffs_Return
    GoToIfSet FLAG_ARC1_SPARE_A, VerityBluffs_Return
    CheckItem ITEM_RESONATOR, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, VerityBluffs_Return
    Message VerityBluffs_Text_EchoHum
    WaitButton
    CloseMessage
    // The echo starts: a white flash, then the ghosts fade in
    PlaySE SEQ_SE_PL_SYUWA_sseq
    FadeScreenOut FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    SetVar VAR_MAP_LOCAL_0x05, 1
    ClearFlag FLAG_MAP_LOCAL_0x18
    AddObject LOCALID_ECHO_GHOST_CRATE
    AddObject LOCALID_ECHO_GHOST_GRUNT_M
    AddObject LOCALID_ECHO_GHOST_GRUNT_F
    FadeScreenIn FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    WaitFanfare
    Call VerityBluffs_EchoFadeIn
    WaitTime 20, VAR_RESULT
    // The crate is pried open
    ApplyMovement LOCALID_ECHO_GHOST_GRUNT_M, VerityBluffs_Movement_FaceEast
    ApplyMovement LOCALID_ECHO_GHOST_GRUNT_F, VerityBluffs_Movement_FaceWest
    WaitMovement
    PlaySE SEQ_SE_DP_BOX03_sseq
    ShakeCamera 4, 1
    WaitFanfare
    Message VerityBluffs_Text_EchoCrate
    WaitButton
    CloseMessage
    // The Hitmonlee is hauled out and into the frame (47,657); the grunts watch from behind it
    AddObject LOCALID_ECHO_GHOST_HITMONLEE
    WaitTime 10, VAR_RESULT
    ApplyMovement LOCALID_ECHO_GHOST_HITMONLEE, VerityBluffs_Movement_EchoHitmonleeToFrame
    ApplyMovement LOCALID_ECHO_GHOST_GRUNT_M, VerityBluffs_Movement_EchoGruntWatch
    ApplyMovement LOCALID_ECHO_GHOST_GRUNT_F, VerityBluffs_Movement_EchoGruntWatch
    WaitMovement
    PlaySE SEQ_SE_PL_KUSARI_sseq
    WaitSE SEQ_SE_PL_KUSARI_sseq
    Message VerityBluffs_Text_EchoStrapped
    WaitButton
    CloseMessage
    // It fights the straps
    PlayCry SPECIES_HITMONLEE
    ApplyMovement LOCALID_ECHO_GHOST_HITMONLEE, VerityBluffs_Movement_EchoKick
    WaitMovement
    WaitCry
    Message VerityBluffs_Text_EchoHitmonlee
    WaitButton
    CloseMessage
    // The air tears beside it, where the rift stood
    AddObject LOCALID_ECHO_GHOST_TEAR
    PlaySE SEQ_SE_PL_SYUWA_sseq
    ShakeCamera 16, 2
    FadeScreenOut FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    FadeScreenIn FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    WaitFanfare
    Message VerityBluffs_Text_EchoTear
    WaitButton
    CloseMessage
    // It fades; the ghosts go and the opacity is back to 0 before the player moves again
    Call VerityBluffs_EchoFadeOut
    RemoveObject LOCALID_ECHO_GHOST_CRATE
    RemoveObject LOCALID_ECHO_GHOST_GRUNT_M
    RemoveObject LOCALID_ECHO_GHOST_GRUNT_F
    RemoveObject LOCALID_ECHO_GHOST_HITMONLEE
    RemoveObject LOCALID_ECHO_GHOST_TEAR
    SetFlag FLAG_MAP_LOCAL_0x18
    SetVar VAR_MAP_LOCAL_0x05, 0
    WaitTime 2, VAR_RESULT
    SetFlag FLAG_ARC1_SPARE_A
    Message VerityBluffs_Text_EchoFade
    WaitButton
    CloseMessage
    Return

VerityBluffs_EchoFadeIn:
    AddVar VAR_MAP_LOCAL_0x05, 1
    WaitTime 1, VAR_RESULT
    GoToIfLt VAR_MAP_LOCAL_0x05, 18, VerityBluffs_EchoFadeIn
    Return

VerityBluffs_EchoFadeOut:
    SubVar VAR_MAP_LOCAL_0x05, 1
    WaitTime 1, VAR_RESULT
    GoToIfGt VAR_MAP_LOCAL_0x05, 1, VerityBluffs_EchoFadeOut
    Return

// ------------------------------------------------------------------------------------------------ movements
    .balign 4, 0
VerityBluffs_Movement_FaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_FaceEast:
    FaceEast
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_FaceNorth:
    FaceNorth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_FaceSouth:
    FaceSouth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_PlayerWalkUp1:
    WalkNormalNorth 2
    FaceNorth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_PlayerStepToRift:
    WalkNormalNorth
    FaceNorth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_PlayerInFromWest:
    WalkNormalEast
    WalkNormalNorth 2
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_PlayerInFromEast:
    WalkNormalWest
    WalkNormalNorth 2
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_CyrusWalkUp1:
    Delay8
    WalkNormalNorth
    FaceNorth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_GruntNotice:
    FaceSouth
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_GruntRunEast:
    FaceEast
    WalkFastEast 16
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_CyrusToFrame:
    Delay8
    FaceNorth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_AliceRunIn:
    WalkFastNorth
    FaceEast
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_AliceBackToReadings:
    WalkNormalSouth
    FaceEast
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_ExclamationMark:
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_AliceRunToPlayer:
    WalkFastEast
    WalkFastNorth
    FaceNorth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_AliceStepUp:
    WalkNormalEast 2
    FaceEast
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_CyrusStepUp:
    WalkNormalEast 2
    FaceEast
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_GariusWalkIn:
    WalkSlowWest 2
    FaceWest
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_GariusLookUp:
    Delay8
    FaceWest
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_GariusLeave:
    FaceEast
    WalkNormalEast 8
    WalkNormalNorth 5
    WalkNormalEast 9
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_PlayerStepAside:
    WalkNormalEast
    WalkNormalNorth
    FaceWest
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_AliceLeave:
    WalkNormalSouth
    WalkNormalEast 10
    WalkNormalNorth 5
    WalkNormalEast 9
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_CyrusLeave:
    WalkNormalNorth
    WalkNormalEast 10
    WalkNormalNorth 5
    WalkNormalEast 9
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_EchoHitmonleeToFrame:
    WalkSlowEast
    WalkSlowSouth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_EchoGruntWatch:
    Delay16
    Delay8
    FaceSouth
    EndMovement

    .balign 4, 0
VerityBluffs_Movement_EchoKick:
    JumpOnSpotFastSouth
    JumpOnSpotFastSouth
    Delay8
    JumpOnSpotFastSouth
    EndMovement
