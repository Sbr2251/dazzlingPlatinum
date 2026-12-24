#include "macros/scrcmd.inc"
#include "res/text/bank/team_galactic_eterna_building_4f.h"
#include "res/field/maps/locals/team_galactic_eterna_building_4f.h"

// Dazzling Platinum Arc 2 (s-eterna, screenplay 2.12): Eclipse Haven 4F, the loading bay. After the 3F battle
// (FLAG_ARC2_ETERNA_A (0x093E)), stepping into the bay (coord, row 10) runs the end of the Haven: Indra is
// quietly checking the shipping ledger before Gardenia confronts her about Bramble and Clover; Indra calmly
// states Eclipse's conviction and slips out with the main ledger (FLAG_HAVEN_4F_INDRA_SEEN). Then Gardenia
// finds Pip in a crate (no Budew field sprite yet: the crate shakes and Budew cries), Looker calls it in and asks
// Cyrus's name. Then VAR_ARC2_PROGRESS 35, the stock "building cleared" flags, and the warp to the 2.13 cutaway.
// Stock Jupiter, the Clefairy/Buneary owner scene and the Galactic signs are removed.
// Map-local: hide flags 16 Looker, 17 Gardenia, 18 Alice, 19 Indra, 20 crates (hidden at 35+);
// VAR_MAP_LOCAL_0x00 = 0 arms the coord.

    ScriptEntry TeamGalacticEternaBuilding4F_OnLoad
    ScriptEntry Haven4F_LoadingBayScene
    ScriptEntry Haven4F_PipCrate
    ScriptEntry Haven4F_Crate
    ScriptEntry Haven4F_Sign
    ScriptEntry Haven4F_OnTransition
    ScriptEntryEnd

TeamGalacticEternaBuilding4F_OnLoad:
    ScrCmd_2CD
    End

Haven4F_OnTransition:
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_20
    SetVar VAR_MAP_LOCAL_0x00, 1
    GoToIfGe VAR_ARC2_PROGRESS, 35, Haven4F_OnTransitionEnd
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_20
    GoToIfNe VAR_ARC2_PROGRESS, 34, Haven4F_OnTransitionEnd
    GoToIfUnset FLAG_ARC2_ETERNA_A, Haven4F_OnTransitionEnd
    SetVar VAR_MAP_LOCAL_0x00, 0
    GoToIfSet FLAG_HAVEN_4F_INDRA_SEEN, Haven4F_OnTransitionEnd
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
Haven4F_OnTransitionEnd:
    End

Haven4F_PipCrate:
Haven4F_Crate:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message Haven4F_Text_Crate
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Haven4F_Sign:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message Haven4F_Text_Sign
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

// The player steps onto row 10 (x 13-15) below the loading bay. They walk north through the doorway into the open bay at (14,6).
Haven4F_LoadingBayScene:
    LockAll
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8004, 13, Haven4F_WalkInFrom13
    CallIfEq VAR_0x8004, 14, Haven4F_WalkInFrom14
    CallIfEq VAR_0x8004, 15, Haven4F_WalkInFrom15
    // Indra is already by the crates at (16,5), quietly checking the shipping ledger.
    WaitTime 15, VAR_RESULT
    ApplyMovement LOCALID_HAVEN_4F_INDRA, Haven4F_Movement_FaceSouth
    WaitMovement
    Message Haven4F_Text_IndraLedger
    WaitABPadPress
    CloseMessage
    // Gardenia rushes through the doorway to (15,6), clear north of the partition wall, facing Indra at (16,5)
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    SetObjectEventPos LOCALID_HAVEN_4F_GARDENIA, 15, 11
    AddObject LOCALID_HAVEN_4F_GARDENIA
    ApplyMovement LOCALID_HAVEN_4F_GARDENIA, Haven4F_Movement_GardeniaConfrontIndra
    WaitMovement
    Message Haven4F_Text_GardeniaWhereAreThey
    WaitABPadPress
    CloseMessage
    Message Haven4F_Text_IndraSameThing
    WaitABPadPress
    Message Haven4F_Text_IndraSeeThemAgain
    WaitABPadPress
    Message Haven4F_Text_IndraLedgerLeave
    WaitABPadPress
    CloseMessage
    // Indra calmly steps back and slips out with the main ledger.
    ApplyMovement LOCALID_HAVEN_4F_INDRA, Haven4F_Movement_IndraStepAway
    WaitMovement
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_HAVEN_4F_INDRA
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
    SetFlag FLAG_HAVEN_4F_INDRA_SEEN
    FadeScreenIn
    WaitFadeScreen
    // Gardenia rushes to the crate at (18,5), stopping at (18,6) facing north
    ApplyMovement LOCALID_HAVEN_4F_GARDENIA, Haven4F_Movement_GardeniaRunToCrate
    WaitMovement
    Message Haven4F_Text_GardeniaPip
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_HAVEN_4F_PIP_CRATE, Haven4F_Movement_CrateShake
    WaitMovement
    PlayCry SPECIES_BUDEW
    Message Haven4F_Text_BudewCry
    WaitCry
    WaitABPadPress
    Message Haven4F_Text_GardeniaAlreadySent
    WaitABPadPress
    CloseMessage
    // Looker and Alice come into the open bay beside the player: Looker at (13,6), Alice at (15,6)
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetObjectEventPos LOCALID_HAVEN_4F_LOOKER, 13, 11
    SetObjectEventPos LOCALID_HAVEN_4F_ALICE, 15, 11
    AddObject LOCALID_HAVEN_4F_LOOKER
    AddObject LOCALID_HAVEN_4F_ALICE
    ApplyMovement LOCALID_HAVEN_4F_LOOKER, Haven4F_Movement_LookerComeUp
    ApplyMovement LOCALID_HAVEN_4F_ALICE, Haven4F_Movement_AliceComeUp
    WaitMovement
    ApplyMovement LOCALID_PLAYER, Haven4F_Movement_FaceWest
    WaitMovement
    // he talks into his collar
    ApplyMovement LOCALID_HAVEN_4F_LOOKER, Haven4F_Movement_FaceNorth
    WaitMovement
    Message Haven4F_Text_LookerBiggerThanOneBuilding
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_HAVEN_4F_LOOKER, Haven4F_Movement_FaceEast
    WaitMovement
    Message Haven4F_Text_LookerWhatIsHisName
    WaitABPadPress
    BufferCounterpartName 7
    Message Haven4F_Text_AliceCyrus
    WaitABPadPress
    Message Haven4F_Text_LookerCyrusHm
    WaitABPadPress
    CloseMessage
    // he writes it down
    ApplyMovement LOCALID_HAVEN_4F_LOOKER, Haven4F_Movement_FaceNorth
    WaitMovement
    WaitTime 30, VAR_RESULT
    ApplyMovement LOCALID_HAVEN_4F_LOOKER, Haven4F_Movement_FaceEast
    WaitMovement
    Message Haven4F_Text_LookerYouHaveNotSeenMe
    WaitABPadPress
    CloseMessage
    // The Haven is shut. Stock "Galactic building cleared" state: Cycle Shop, Pokemon Center Buneary, Rotom room.
    SetVar VAR_ARC2_PROGRESS, 35
    SetFlag FLAG_HIDE_ETERNA_CITY_GALACTIC_GRUNTS
    SetFlag FLAG_HIDE_TEAM_GALACTIC_ETERNA_BUILDING_1F_LOOKER
    SetFlag FLAG_HIDE_TEAM_GALACTIC_ETERNA_BUILDING_1F_GRUNT_M_LOOKER
    SetFlag FLAG_TEAM_GALACTIC_LEFT_ETERNA_BUILDING
    ClearFlag FLAG_HIDE_CYCLE_SHOP_POKEFAN_M
    ClearFlag FLAG_HIDE_CYCLE_SHOP_CLEFAIRY
    ClearFlag FLAG_HIDE_ETERNA_CITY_POKECENTER_1F_BUNEARY
    SetFlag FLAG_ALT_MUSIC_GALACTIC_ETERNA_BUILDING
    FadeScreenOut
    WaitFadeScreen
    GoTo Haven4F_GoToCutaway213

// Handoff to the 2.13 cutaway, s-cutaways' contract: progress 35 set, screen faded to black, warp into the violet
// room with no FadeScreenIn. The cutaway sets 39 and returns the player to Eterna (305,520), facing south.
Haven4F_GoToCutaway213:
    Warp MAP_HEADER_GALACTIC_HQ_CONTROL_ROOM, 8, 9, DIR_NORTH
    ReleaseAll
    End

Haven4F_WalkInFrom13:
    ApplyMovement LOCALID_PLAYER, Haven4F_Movement_InFrom13
    WaitMovement
    Return

Haven4F_WalkInFrom14:
    ApplyMovement LOCALID_PLAYER, Haven4F_Movement_InFrom14
    WaitMovement
    Return

Haven4F_WalkInFrom15:
    ApplyMovement LOCALID_PLAYER, Haven4F_Movement_InFrom15
    WaitMovement
    Return

    .balign 4, 0
Haven4F_Movement_InFrom13:
    WalkNormalNorth
    WalkNormalEast
    WalkNormalNorth 3
    EndMovement

    .balign 4, 0
Haven4F_Movement_InFrom14:
    WalkNormalNorth 4
    EndMovement

    .balign 4, 0
Haven4F_Movement_InFrom15:
    WalkNormalNorth
    WalkNormalWest
    WalkNormalNorth 3
    EndMovement

    .balign 4, 0
Haven4F_Movement_GardeniaConfrontIndra:
    WalkFastNorth 5
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
Haven4F_Movement_IndraStepAway:
    WalkSlowEast
    WalkSlowNorth
    EndMovement

    .balign 4, 0
Haven4F_Movement_GardeniaRunToCrate:
    WalkFastEast 3
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
Haven4F_Movement_FaceSouth:
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
Haven4F_Movement_CrateShake:
    JumpOnSpotFastSouth
    JumpOnSpotFastSouth
    EndMovement

    .balign 4, 0
Haven4F_Movement_LookerComeUp:
    WalkNormalNorth 5
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
Haven4F_Movement_AliceComeUp:
    WalkNormalNorth 5
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
Haven4F_Movement_FaceWest:
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
Haven4F_Movement_FaceNorth:
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
Haven4F_Movement_FaceEast:
    WalkOnSpotNormalEast
    EndMovement
