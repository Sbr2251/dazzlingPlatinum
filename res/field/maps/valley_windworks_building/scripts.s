#include "macros/scrcmd.inc"
#include "res/text/bank/valley_windworks_building.h"
#include "res/field/maps/locals/valley_windworks_building.h"

// Arc 2 (s-floaroma), scene 2.9: the cold site and leak L1. Reads VAR_ARC2_PROGRESS 21, sets 22.
// Stock Mars, Charon, the grunts and the twin are hidden for good (FLAG_MAP_LOCAL_0x3E, map-local temp, set every
// load); the Mars coord event and the fleeing-grunt frame script are gone. The whole cold site sits in the control
// room at the top of the hangar (tools/valley_windworks/plan.py, IN): the scientist (local 2) is the "Windworks
// Worker" there, and the player climbs the catwalks to reach any of it.
// Locals added: 8 Alice, 9 Cyrus (shown at 21, FLAG_MAP_LOCAL_HIDE_OBSTACLE_16 map-local temp), 10 Minun (PIKACHU sprite as a
// stand-in; shown from 21 until it flees: FLAG_MAP_LOCAL_HIDE_OBSTACLE_17 map-local temp, FLAG_ARC2_FLOAROMA_A = FLAG_ARC2_FLOAROMA_A
// once it fled), 11 the cage (ECLIPSE_CRATE placeholder).
// Ledger L1 writes VAR_ARC2_SUSPECT: Cyrus +0, Garius +4, Alice +8, Bad luck (or B) +12, answered +512.
#define LOCALID_WORKER     2
#define LOCALID_ARC2_ALICE  8
#define LOCALID_ARC2_CYRUS 9
#define LOCALID_ARC2_MINUN 10
#define FLAG_ARC2_FLOAROMA_MINUN_FLED FLAG_ARC2_FLOAROMA_A
#define FLAG_WINDWORKS_KAHN_DEFEATED  FLAG_ARC2_FLOAROMA_C

// Arc 2, workstream echo (R3): the Resonator echo at the cold site (S8 Echo stage). From the second calmed totem on
// (FLAG_TOTEM_VESPIQUEN_DEFEATED) and with the Resonator, examining the bolt holes replays the site once, as ghosts
// (src/field_move_tasks.c, FieldMoves_EchoGhostDraw): the Plusle strapped into a frame over the bolts, its sparks
// drawn off; the hurried packing; the Plusle carried out of the loading door while the Minun calls from the cage.
// No one comments; it's what the player sees. Nothing else changes, so it never blocks progress.
//   Flag: FLAG_ARC2_ECHO_WINDWORKS = FLAG_ARC1_SPARE_B (P2 pool), set when the echo has played.
//   Map-local: FLAG_MAP_LOCAL_0x17 hides the ghost actors (set every load, cleared only while the echo plays: AddObject
//   checks it); VAR_MAP_LOCAL_0x05 is their opacity (0 = off).
//   Ghost actors (object events with fixed local IDs 0xC0-0xC4, script-only): the frame and the Plusle on the bolt
//   holes (12,5), a grunt beside them (11,5, or 13,5 when the player stands at 11,5), and the Minun at the cage
//   (14,4, in front of it and clear of the real one). It's all one room now, so the grunt carries the Plusle straight
//   to the loading shutter (9,4) from the holes and no camera move is needed: the actors are around or north of the
//   player, well clear of the text box.
#define FLAG_ARC2_ECHO_WINDWORKS FLAG_ARC1_SPARE_B
#define LOCALID_ECHO_FRAME  0xC0
#define LOCALID_ECHO_PLUSLE 0xC1
#define LOCALID_ECHO_GRUNT  0xC2
#define LOCALID_ECHO_MINUN  0xC3
#define ECHO_OPACITY        18


    ScriptEntry ValleyWindworksBuilding_OnTransition
    ScriptEntry ValleyWindworksBuilding_OnFrame_FirstEntry
    ScriptEntry ValleyWindworksBuilding_GruntM
    ScriptEntry ValleyWindworksBuilding_CoordEvent_Mars
    ScriptEntry ValleyWindworksBuilding_ScientistPapa
    ScriptEntry ValleyWindworksBuilding_Twin
    ScriptEntry ValleyWindworksBuilding_PCWest
    ScriptEntry ValleyWindworksBuilding_PCEast
    ScriptEntry ValleyWindworksBuilding_Arc2Alice
    ScriptEntry ValleyWindworksBuilding_Arc2Cyrus
    ScriptEntry ValleyWindworksBuilding_Arc2Minun
    ScriptEntry ValleyWindworksBuilding_Arc2Cage
    ScriptEntry ValleyWindworksBuilding_Arc2BoltHoles
    ScriptEntry ValleyWindworksBuilding_Arc2Generator
    ScriptEntry ValleyWindworksBuilding_Arc2DragMarks
    ScriptEntry ValleyWindworksBuilding_Arc2KahnScene
    ScriptEntryEnd

ValleyWindworksBuilding_OnTransition:
    SetFlag FLAG_FIRST_ARRIVAL_VALLEY_WINDWORKS
    SetFlag FLAG_MAP_LOCAL_0x17
    SetFlag FLAG_MAP_LOCAL_0x3E
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetVar VAR_MAP_LOCAL_0x03, 0
    CallIfEq VAR_ARC2_PROGRESS, 21, ValleyWindworksBuilding_Arc2ShowAliceCyrus
    GoToIfLt VAR_ARC2_PROGRESS, 21, ValleyWindworksBuilding_Arc2TransitionEnd
    GoToIfSet FLAG_ARC2_FLOAROMA_MINUN_FLED, ValleyWindworksBuilding_Arc2TransitionEnd
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    GoToIfNe VAR_ARC2_PROGRESS, 21, ValleyWindworksBuilding_Arc2TransitionEnd
    GoToIfSet FLAG_WINDWORKS_KAHN_DEFEATED, ValleyWindworksBuilding_Arc2TransitionEnd
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetVar VAR_MAP_LOCAL_0x03, 1
ValleyWindworksBuilding_Arc2TransitionEnd:
    End

ValleyWindworksBuilding_Arc2ShowAliceCyrus:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    Return

ValleyWindworksBuilding_SetGirlAndPapaPositions:
    SetObjectEventPos LOCALID_LITTLE_GIRL, 10, 3
    SetObjectEventDir LOCALID_LITTLE_GIRL, DIR_EAST
    SetObjectEventMovementType LOCALID_LITTLE_GIRL, MOVEMENT_TYPE_LOOK_EAST
    SetObjectEventPos LOCALID_SCIENTIST_PAPA, 17, 3
    SetObjectEventDir LOCALID_SCIENTIST_PAPA, DIR_SOUTH
    SetObjectEventMovementType LOCALID_SCIENTIST_PAPA, MOVEMENT_TYPE_LOOK_SOUTH
    End

// Dead stock scene (the grunt is always hidden), kept in the bay: he spots the player at the door and runs north
// up the low catwalk.
ValleyWindworksBuilding_OnFrame_FirstEntry:
    LockAll
    ApplyMovement LOCALID_GALACTIC_GRUNT_1, ValleyWindworksBuilding_Movement_GalacticGrunt1NoticePlayer
    WaitMovement
    Message ValleyWindworksBuilding_Text_GotToAlertCommander
    CloseMessage
    ApplyMovement LOCALID_GALACTIC_GRUNT_1, ValleyWindworksBuilding_Movement_GalacticGrunt1Leave
    ApplyMovement LOCALID_PLAYER, ValleyWindworksBuilding_Movement_PlayerWatchGalacticGrunt1Leave
    WaitMovement
    RemoveObject LOCALID_GALACTIC_GRUNT_1
    SetVar VAR_VALLEY_WINDWORKS_TEAM_GALACTIC_STATE, 1
    ReleaseAll
    End

    .balign 4, 0
ValleyWindworksBuilding_Movement_GalacticGrunt1NoticePlayer:
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_GalacticGrunt1Leave:
    WalkFastNorth 9
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_PlayerWatchGalacticGrunt1Leave:
    Delay8
    WalkOnSpotNormalNorth
    EndMovement

ValleyWindworksBuilding_GruntM:
    NPCMessage ValleyWindworksBuilding_Text_CommanderWillSmooshYou
    End

// Dead stock scene (Mars is always hidden and her coord event is gone), kept in the control room: Mars (20,6),
// Charon (21,6), the worker (17,3), the twin (10,3); the player rows it answers are 5 and 6.
ValleyWindworksBuilding_CoordEvent_Mars:
    LockAll
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 5, ValleyWindworksBuilding_MarsNoticeAndWalkToPlayer
    GoToIfEq VAR_0x8005, 6, ValleyWindworksBuilding_MarsNoticePlayer
    End

ValleyWindworksBuilding_MarsNoticeAndWalkToPlayer:
    ApplyMovement LOCALID_MARS, ValleyWindworksBuilding_Movement_MarsNoticeAndWalkToPlayer
    WaitMovement
    GoTo ValleyWindworksBuilding_Mars
    End

ValleyWindworksBuilding_MarsNoticePlayer:
    ApplyMovement LOCALID_MARS, ValleyWindworksBuilding_Movement_MarsNoticePlayer
    WaitMovement
    GoTo ValleyWindworksBuilding_Mars
    End

ValleyWindworksBuilding_Mars:
    Message ValleyWindworksBuilding_Text_LetsHaveABattle
    CloseMessage
    StartTrainerBattle TRAINER_COMMANDER_MARS_VALLEY_WINDWORKS
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, ValleyWindworksBuilding_BlackOut
    Message ValleyWindworksBuilding_Text_IMessedThatOneUp
    CloseMessage
    ApplyMovement LOCALID_CHARON, ValleyWindworksBuilding_Movement_CharonWalkOnSpotWest
    WaitMovement
    WaitTime 15, VAR_RESULT
    Message ValleyWindworksBuilding_Text_LoseToAChild
    ApplyMovement LOCALID_MARS, ValleyWindworksBuilding_Movement_MarsWalkOnSpotEast
    WaitMovement
    Message ValleyWindworksBuilding_Text_WillYouShutIt
    ApplyMovement LOCALID_MARS, ValleyWindworksBuilding_Movement_MarsWalkOnSpotWest
    WaitMovement
    Message ValleyWindworksBuilding_Text_LeaveForTheTimeBeing
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_MARS
    RemoveObject LOCALID_CHARON
    RemoveObject LOCALID_GRUNT_M
    RemoveObject LOCALID_GALACTIC_GRUNT_2
    RemoveObject LOCALID_GALACTIC_GRUNT_3
    SetFlag FLAG_HIDE_ROUTE_205_SOUTH_GRUNTS
    ClearFlag FLAG_HIDE_ROUTE_205_SOUTH_YOUNGSTER
    SetVar VAR_VALLEY_WINDWORKS_STATE, 2
    SetFlag FLAG_DAILY_WON_AGAINST_VALLEY_WINDWORKS_OUTSIDE_DRIFLOON
    FadeScreenIn
    WaitFadeScreen
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 5, ValleyWindworksBuilding_ScientistPapaWalkToPlayerZ5
    GoToIfEq VAR_0x8005, 6, ValleyWindworksBuilding_ScientistPapaWalkToPlayerZ6
    End

ValleyWindworksBuilding_ScientistPapaWalkToPlayerZ5:
    ApplyMovement LOCALID_SCIENTIST_PAPA, ValleyWindworksBuilding_Movement_ScientistPapaWalkToPlayerZ5
    WaitMovement
    GoTo ValleyWindworksBuilding_FinallySeeMyDaughterAgain
    End

ValleyWindworksBuilding_ScientistPapaWalkToPlayerZ6:
    ApplyMovement LOCALID_SCIENTIST_PAPA, ValleyWindworksBuilding_Movement_ScientistPapaWalkToPlayerZ6
    WaitMovement
    GoTo ValleyWindworksBuilding_FinallySeeMyDaughterAgain
    End

ValleyWindworksBuilding_FinallySeeMyDaughterAgain:
    Message ValleyWindworksBuilding_Text_FinallySeeMyDaughterAgain
    CloseMessage
    SetFlag FLAG_HIDE_ROUTE_205_SOUTH_LITTLE_GIRL
    ClearFlag FLAG_HIDE_VALLEY_WINDWORKS_BUILDING_LITTLE_GIRL
    SetObjectEventMovementType LOCALID_LITTLE_GIRL, MOVEMENT_TYPE_LOOK_WEST
    AddObject LOCALID_LITTLE_GIRL
    LockObject LOCALID_LITTLE_GIRL
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 5, ValleyWindworksBuilding_LittleGirlWalkToScientistPapaZ5
    GoToIfEq VAR_0x8005, 6, ValleyWindworksBuilding_LittleGirlWalkToScientistPapaZ6
    End

ValleyWindworksBuilding_LittleGirlWalkToScientistPapaZ5:
    ApplyMovement LOCALID_LITTLE_GIRL, ValleyWindworksBuilding_Movement_LittleGirlWalkToScientistPapaZ5
    ApplyMovement LOCALID_SCIENTIST_PAPA, ValleyWindworksBuilding_Movement_ScientistPapaWalkOnSpotSouth
    WaitMovement
    GoTo ValleyWindworksBuilding_YuckPapaYoureStinky
    End

ValleyWindworksBuilding_LittleGirlWalkToScientistPapaZ6:
    ApplyMovement LOCALID_LITTLE_GIRL, ValleyWindworksBuilding_Movement_LittleGirlWalkToScientistPapaZ6
    ApplyMovement LOCALID_SCIENTIST_PAPA, ValleyWindworksBuilding_Movement_ScientistPapaWalkOnSpotNorth
    WaitMovement
    GoTo ValleyWindworksBuilding_YuckPapaYoureStinky
    End

ValleyWindworksBuilding_YuckPapaYoureStinky:
    Message ValleyWindworksBuilding_Text_YuckPapaYoureStinky
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 5, ValleyWindworksBuilding_ScientistPapaTurnInSpotFaceSouth
    GoToIfEq VAR_0x8005, 6, ValleyWindworksBuilding_ScientistPapaTurnInSpotFaceNorth
    End

ValleyWindworksBuilding_ScientistPapaTurnInSpotFaceSouth:
    ApplyMovement LOCALID_SCIENTIST_PAPA, ValleyWindworksBuilding_Movement_ScientistPapaTurnInSpotFaceSouth
    WaitMovement
    GoTo ValleyWindworksBuilding_BalloonPokemonWillVisitAgain
    End

ValleyWindworksBuilding_ScientistPapaTurnInSpotFaceNorth:
    ApplyMovement LOCALID_SCIENTIST_PAPA, ValleyWindworksBuilding_Movement_ScientistPapaTurnInSpotFaceNorth
    WaitMovement
    GoTo ValleyWindworksBuilding_BalloonPokemonWillVisitAgain
    End

ValleyWindworksBuilding_BalloonPokemonWillVisitAgain:
    Message ValleyWindworksBuilding_Text_SorryWorkingNonstop
    Message ValleyWindworksBuilding_Text_BalloonPokemonWillVisitAgain
    WaitButton
    CloseMessage
    SetVar VAR_VALLEY_WINDWORKS_LOOKER_STATE, 1
    ClearFlag FLAG_HIDE_VALLEY_WINDWORKS_OUTSIDE_LOOKER
    SetVar VAR_VALLEY_WINDWORKS_TEAM_GALACTIC_STATE, 2
    SetFlag FLAG_ALT_MUSIC_VALLEY_WINDWORKS_BUILDING
    ReleaseAll
    End

ValleyWindworksBuilding_BlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
ValleyWindworksBuilding_Movement_LittleGirlWalkToScientistPapaZ5:
    WalkFastSouth 3
    WalkFastEast 8
    WalkOnSpotFastNorth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_LittleGirlWalkToScientistPapaZ6:
    WalkFastSouth 2
    WalkFastEast 8
    WalkOnSpotFastSouth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_ScientistPapaWalkToPlayerZ5:
    WalkNormalSouth 2
    WalkNormalEast
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_ScientistPapaWalkToPlayerZ6:
    WalkNormalSouth 3
    WalkNormalEast
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_ScientistPapaWalkOnSpotSouth:
    Delay8 6
    WalkOnSpotNormalSouth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_ScientistPapaWalkOnSpotNorth:
    Delay8 6
    WalkOnSpotNormalNorth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_ScientistPapaTurnInSpotFaceSouth:
    FaceEast
    Delay8 2
    FaceWest
    Delay8 2
    FaceSouth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_ScientistPapaTurnInSpotFaceNorth:
    FaceEast
    Delay8 2
    FaceWest
    Delay8 2
    FaceNorth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_MarsNoticeAndWalkToPlayer:
    EmoteExclamationMark
    WalkNormalNorth
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_MarsNoticePlayer:
    EmoteExclamationMark
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_MarsWalkOnSpotEast:
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_MarsWalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_CharonWalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

ValleyWindworksBuilding_ScientistPapa:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfEq VAR_ARC2_PROGRESS, 21, ValleyWindworksBuilding_Arc2Worker
    GoTo ValleyWindworksBuilding_ValleyWindworksUsesTurbines
    Message 11
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

ValleyWindworksBuilding_ValleyWindworksUsesTurbines:
    Message ValleyWindworksBuilding_Text_ValleyWindworksUsesTurbines
    WaitButton
    CloseMessage
    ReleaseAll
    End

ValleyWindworksBuilding_Twin:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfGe VAR_VALLEY_WINDWORKS_TEAM_GALACTIC_STATE, 3, ValleyWindworksBuilding_BlowBalloonPokemonAway
    Message ValleyWindworksBuilding_Text_BalloonPokemonWillVisitAgain
    WaitButton
    CloseMessage
    ReleaseAll
    End

ValleyWindworksBuilding_BlowBalloonPokemonAway:
    Message ValleyWindworksBuilding_Text_BlowBalloonPokemonAway
    WaitButton
    CloseMessage
    ReleaseAll
    End

ValleyWindworksBuilding_PCWest:
    GoTo ValleyWindworksBuilding_PC
    End

ValleyWindworksBuilding_PCEast:
    GoTo ValleyWindworksBuilding_PC
    End

ValleyWindworksBuilding_PC:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    // Arc 2: the stock Galactic orders (14) are gone; the screen just shows numbers.
    GoTo ValleyWindworksBuilding_PCScreenFilledWithNumbers
    Message 14
    GoTo ValleyWindworksBuilding_PCEnd
    End

ValleyWindworksBuilding_PCScreenFilledWithNumbers:
    Message ValleyWindworksBuilding_Text_PCScreenFilledWithNumbers
    GoTo ValleyWindworksBuilding_PCEnd
    End

ValleyWindworksBuilding_PCEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0

ValleyWindworksBuilding_Arc2Worker:
    Message ValleyWindworksBuilding_Text_Arc2WorkerDarkCoats
    WaitABPadPress
    CloseMessage
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2AliceACall
    WaitABPadPress
    CloseMessage
    // Alice looks at Cyrus
    ApplyMovement LOCALID_ARC2_ALICE, ValleyWindworksBuilding_Movement_Arc2FaceEast
    ApplyMovement LOCALID_ARC2_CYRUS, ValleyWindworksBuilding_Movement_Arc2FaceWest
    WaitMovement
    WaitTime 15, VAR_RESULT
    Message ValleyWindworksBuilding_Text_Arc2CyrusSawLights
    WaitABPadPress
    CloseMessage
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2AliceCouldHaveWokenUs
    WaitABPadPress
    CloseMessage
    // ledger L1
    ApplyMovement LOCALID_ARC2_ALICE, ValleyWindworksBuilding_Movement_Arc2FaceNorth
    WaitMovement
    Call ValleyWindworksBuilding_Arc2PlayerFaceAlice
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2AliceWhoToldThem
    InitLocalTextMenu 31, 9, 0, VAR_RESULT
    SetMenuXOriginToRight
    AddMenuEntryImm ValleyWindworksBuilding_Text_Arc2LedgerCyrus, 0
    BufferRivalName 0
    AddMenuEntryImm ValleyWindworksBuilding_Text_Arc2LedgerGarius, 1
    BufferCounterpartName 7
    AddMenuEntryImm ValleyWindworksBuilding_Text_Arc2LedgerAlice, 2
    AddMenuEntryImm ValleyWindworksBuilding_Text_Arc2LedgerBadLuck, 3
    ShowMenu
    SetVar VAR_0x8008, VAR_RESULT
    AddVar VAR_ARC2_SUSPECT, 512
    GoToIfEq VAR_0x8008, 0, ValleyWindworksBuilding_Arc2PickCyrus
    GoToIfEq VAR_0x8008, 1, ValleyWindworksBuilding_Arc2PickGarius
    GoToIfEq VAR_0x8008, 2, ValleyWindworksBuilding_Arc2PickAlice
    GoTo ValleyWindworksBuilding_Arc2PickBadLuck
    End

// Alice is at (16,5), south-west of the worker (17,3), so she's south of the player from the west and north
// sides of him and west of them from his south and east sides.
ValleyWindworksBuilding_Arc2PlayerFaceAlice:
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8004, 16, ValleyWindworksBuilding_Arc2PlayerFaceAliceSouth
    GoToIfEq VAR_0x8005, 2, ValleyWindworksBuilding_Arc2PlayerFaceAliceSouth
    ApplyMovement LOCALID_PLAYER, ValleyWindworksBuilding_Movement_Arc2FaceWest
    WaitMovement
    Return

ValleyWindworksBuilding_Arc2PlayerFaceAliceSouth:
    ApplyMovement LOCALID_PLAYER, ValleyWindworksBuilding_Movement_Arc2FaceSouth
    WaitMovement
    Return

ValleyWindworksBuilding_Arc2PickCyrus:
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2ReactCyrus
    GoTo ValleyWindworksBuilding_Arc2LedgerDone
    End

ValleyWindworksBuilding_Arc2PickGarius:
    AddVar VAR_ARC2_SUSPECT, 4
    BufferRivalName 0
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2ReactGarius
    GoTo ValleyWindworksBuilding_Arc2LedgerDone
    End

ValleyWindworksBuilding_Arc2PickAlice:
    AddVar VAR_ARC2_SUSPECT, 8
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2ReactAlice
    GoTo ValleyWindworksBuilding_Arc2LedgerDone
    End

ValleyWindworksBuilding_Arc2PickBadLuck:
    AddVar VAR_ARC2_SUSPECT, 12
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2ReactBadLuck
    GoTo ValleyWindworksBuilding_Arc2LedgerDone
    End

ValleyWindworksBuilding_Arc2LedgerDone:
    WaitABPadPress
    CloseMessage
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2AliceEternaForestNext
    WaitABPadPress
    CloseMessage
    SetVar VAR_ARC2_PROGRESS, 22
    // stock bookkeeping: the Windworks trouble is over (Floaroma NPCs move on to their later lines)
    SetVar VAR_VALLEY_WINDWORKS_TEAM_GALACTIC_STATE, 3
    // Alice and Cyrus head out toward Eterna Forest
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_ARC2_ALICE
    RemoveObject LOCALID_ARC2_CYRUS
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

ValleyWindworksBuilding_Arc2Alice:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    BufferCounterpartName 7
    Message ValleyWindworksBuilding_Text_Arc2AliceLookAround
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

ValleyWindworksBuilding_Arc2Cyrus:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message ValleyWindworksBuilding_Text_Arc2CyrusEllipsis
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

// The Minun (local 10, at 13,3) beside its cage (local 11, at 14,3). It bolts for the loading shutter (9,4) south
// first and then west along the clear row at z 4, unless the player is standing in that row facing the Minun or the
// cage (13,4 or 14,4). Then north is its only way out -- the generator takes (11..12,2..3) and the cage is east of
// it -- so it runs round behind the cage and comes back west along the drag marks at z 5.
ValleyWindworksBuilding_Arc2Minun:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    GoToIfSet FLAG_ARC2_FLOAROMA_MINUN_FLED, ValleyWindworksBuilding_Arc2CageEmpty
    Message ValleyWindworksBuilding_Text_Arc2Cage
    WaitABPadPress
    CloseMessage
    PlayCry SPECIES_MINUN
    ApplyMovement LOCALID_ARC2_MINUN, ValleyWindworksBuilding_Movement_Arc2MinunStartle
    WaitMovement
    Message ValleyWindworksBuilding_Text_Arc2MinunCry
    WaitCry
    WaitABPadPress
    CloseMessage
    GetPlayerDir VAR_RESULT
    GoToIfEq VAR_RESULT, DIR_NORTH, ValleyWindworksBuilding_Arc2MinunRunRound
    ApplyMovement LOCALID_ARC2_MINUN, ValleyWindworksBuilding_Movement_Arc2MinunRunSouth
    WaitMovement
    GoTo ValleyWindworksBuilding_Arc2MinunGone
    End

ValleyWindworksBuilding_Arc2MinunRunRound:
    ApplyMovement LOCALID_ARC2_MINUN, ValleyWindworksBuilding_Movement_Arc2MinunRunRound
    WaitMovement
ValleyWindworksBuilding_Arc2MinunGone:
    RemoveObject LOCALID_ARC2_MINUN
    SetFlag FLAG_ARC2_FLOAROMA_MINUN_FLED
    Message ValleyWindworksBuilding_Text_Arc2MinunRanOut
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

ValleyWindworksBuilding_Arc2Cage:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    GoToIfUnset FLAG_ARC2_FLOAROMA_MINUN_FLED, ValleyWindworksBuilding_Arc2CageWithMinun
ValleyWindworksBuilding_Arc2CageEmpty:
    Message ValleyWindworksBuilding_Text_Arc2CageEmpty
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

ValleyWindworksBuilding_Arc2CageWithMinun:
    GoToIfLt VAR_ARC2_PROGRESS, 21, ValleyWindworksBuilding_Arc2CageEmpty
    GoTo ValleyWindworksBuilding_Arc2Minun
    End

ValleyWindworksBuilding_Arc2BoltHoles:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message ValleyWindworksBuilding_Text_Arc2BoltHoles
    WaitABPadPress
    CloseMessage
    Call ValleyWindworksBuilding_Echo
    ReleaseAll
    End

ValleyWindworksBuilding_Arc2Generator:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message ValleyWindworksBuilding_Text_Arc2Generator
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

ValleyWindworksBuilding_Arc2DragMarks:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message ValleyWindworksBuilding_Text_Arc2DragMarks
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
ValleyWindworksBuilding_Movement_Arc2FaceEast:
    FaceEast
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_Arc2FaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_Arc2FaceNorth:
    FaceNorth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_Arc2FaceSouth:
    FaceSouth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_Arc2MinunStartle:
    EmoteExclamationMark
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_Arc2MinunRunRound:
    WalkFastNorth
    WalkFastEast 2
    WalkFastSouth 3
    WalkFastWest 5
    WalkFastNorth
    WalkFastWest
    SetInvisible
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_Arc2MinunRunSouth:
    WalkFastSouth
    WalkFastWest 4
    SetInvisible
    EndMovement

// ------------------------------------------------------------------------------------------------ echo (S8)
// Called from the bolt holes (12,5) after their line; the player is beside them (any side).
ValleyWindworksBuilding_Echo:
    GoToIfUnset FLAG_TOTEM_VESPIQUEN_DEFEATED, ValleyWindworksBuilding_EchoReturn
    GoToIfSet FLAG_ARC2_ECHO_WINDWORKS, ValleyWindworksBuilding_EchoReturn
    CheckItem ITEM_RESONATOR, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, ValleyWindworksBuilding_EchoReturn
    Message ValleyWindworksBuilding_Text_EchoHum
    WaitABPadPress
    CloseMessage
    // The grunt stands west of the frame, already on the loading shutter's side of it, unless the player is
    // standing there; VAR_0x8004 keeps the player's tile, which picks the way out below
    SetObjectEventPos LOCALID_ECHO_GRUNT, 11, 5
    SetObjectEventDir LOCALID_ECHO_GRUNT, DIR_EAST
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    CallIfEq VAR_0x8004, 11, ValleyWindworksBuilding_EchoGruntEast
    // The echo starts: a white flash, then the frame, the Plusle and the grunt fade in
    PlaySE SEQ_SE_PL_SYUWA_sseq
    FadeScreenOut FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    SetVar VAR_MAP_LOCAL_0x05, 1
    ClearFlag FLAG_MAP_LOCAL_0x17
    AddObject LOCALID_ECHO_FRAME
    AddObject LOCALID_ECHO_PLUSLE
    AddObject LOCALID_ECHO_GRUNT
    FadeScreenIn FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    WaitSE SEQ_SE_PL_SYUWA_sseq
    Call ValleyWindworksBuilding_EchoFadeIn
    WaitTime 15, VAR_RESULT
    Call ValleyWindworksBuilding_EchoSpark
    Message ValleyWindworksBuilding_Text_EchoFrame
    WaitABPadPress
    CloseMessage
    Call ValleyWindworksBuilding_EchoSpark
    Message ValleyWindworksBuilding_Text_EchoSparks
    WaitABPadPress
    CloseMessage
    // The grunt hurries
    ApplyMovement LOCALID_ECHO_GRUNT, ValleyWindworksBuilding_Movement_EchoHurry
    WaitMovement
    Message ValleyWindworksBuilding_Text_EchoPacking
    WaitABPadPress
    CloseMessage
    // The echo skips: the frame is packed away, and the Minun is at the cage
    PlaySE SEQ_SE_PL_SYUWA_sseq
    FadeScreenOut FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    RemoveObject LOCALID_ECHO_FRAME
    ClearFlag FLAG_MAP_LOCAL_0x17 // RemoveObject set it again
    SetObjectEventPos LOCALID_ECHO_MINUN, 14, 4
    SetObjectEventDir LOCALID_ECHO_MINUN, DIR_WEST
    AddObject LOCALID_ECHO_MINUN
    FadeScreenIn FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    WaitSE SEQ_SE_PL_SYUWA_sseq
    Message ValleyWindworksBuilding_Text_EchoCarried
    WaitABPadPress
    CloseMessage
    // The grunt carries the Plusle out along the drag marks. A player standing on that line (11,5) is the one
    // side that needs the other way round them, through the clear row north of the holes.
    GoToIfEq VAR_0x8004, 11, ValleyWindworksBuilding_EchoCarryNorth
    ApplyMovement LOCALID_ECHO_GRUNT, ValleyWindworksBuilding_Movement_EchoGruntOut
    ApplyMovement LOCALID_ECHO_PLUSLE, ValleyWindworksBuilding_Movement_EchoPlusleOut
    WaitMovement
    GoTo ValleyWindworksBuilding_EchoMinunCalls
    End

ValleyWindworksBuilding_EchoCarryNorth:
    ApplyMovement LOCALID_ECHO_GRUNT, ValleyWindworksBuilding_Movement_EchoGruntOutNorth
    ApplyMovement LOCALID_ECHO_PLUSLE, ValleyWindworksBuilding_Movement_EchoPlusleOutNorth
    WaitMovement
ValleyWindworksBuilding_EchoMinunCalls:
    PlayCry SPECIES_MINUN
    ApplyMovement LOCALID_ECHO_MINUN, ValleyWindworksBuilding_Movement_EchoMinunCalls
    WaitMovement
    WaitCry
    Message ValleyWindworksBuilding_Text_EchoMinun
    WaitABPadPress
    CloseMessage
    // It fades; the ghosts go, and the opacity is back to 0 before the player moves again
    Call ValleyWindworksBuilding_EchoFadeOut
    RemoveObject LOCALID_ECHO_GRUNT
    RemoveObject LOCALID_ECHO_PLUSLE
    RemoveObject LOCALID_ECHO_MINUN
    SetFlag FLAG_MAP_LOCAL_0x17
    SetVar VAR_MAP_LOCAL_0x05, 0
    WaitTime 2, VAR_RESULT
    SetFlag FLAG_ARC2_ECHO_WINDWORKS
    Message ValleyWindworksBuilding_Text_EchoFade
    WaitABPadPress
    CloseMessage
ValleyWindworksBuilding_EchoReturn:
    Return

ValleyWindworksBuilding_EchoGruntEast:
    SetObjectEventPos LOCALID_ECHO_GRUNT, 13, 5
    SetObjectEventDir LOCALID_ECHO_GRUNT, DIR_WEST
    Return

// The Plusle sparks: its cry, a white flicker, a jolt
ValleyWindworksBuilding_EchoSpark:
    PlayCry SPECIES_PLUSLE
    ApplyMovement LOCALID_ECHO_PLUSLE, ValleyWindworksBuilding_Movement_EchoJolt
    FadeScreenOut FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    FadeScreenIn FADE_SCREEN_SPEED_FAST, COLOR_WHITE
    WaitFadeScreen
    ShakeCamera 4, 1
    WaitMovement
    WaitCry
    Return

ValleyWindworksBuilding_EchoFadeIn:
    AddVar VAR_MAP_LOCAL_0x05, 1
    WaitTime 1, VAR_RESULT
    GoToIfLt VAR_MAP_LOCAL_0x05, ECHO_OPACITY, ValleyWindworksBuilding_EchoFadeIn
    Return

ValleyWindworksBuilding_EchoFadeOut:
    SubVar VAR_MAP_LOCAL_0x05, 1
    WaitTime 1, VAR_RESULT
    GoToIfGt VAR_MAP_LOCAL_0x05, 1, ValleyWindworksBuilding_EchoFadeOut
    Return

    .balign 4, 0
ValleyWindworksBuilding_Movement_EchoJolt:
    JumpOnSpotFastSouth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_EchoHurry:
    WalkOnSpotFastSouth
    WalkOnSpotFastNorth
    WalkOnSpotFastSouth
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_EchoGruntOut:
    WalkFastWest
    WalkFastNorth
    WalkFastWest
    SetInvisible
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_EchoPlusleOut:
    Delay4
    WalkFastWest 2
    WalkFastNorth
    WalkFastWest
    SetInvisible
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_EchoGruntOutNorth:
    WalkFastNorth
    WalkFastWest 4
    SetInvisible
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_EchoPlusleOutNorth:
    Delay8 2
    WalkFastNorth
    WalkFastWest 3
    SetInvisible
    EndMovement

    .balign 4, 0
ValleyWindworksBuilding_Movement_EchoMinunCalls:
    JumpOnSpotFastWest
    Delay8
    JumpOnSpotFastWest
    EndMovement

// Arc 2, Rank 1: Eclipse Kahn boss battle ("I came back for it.") at VAR_ARC2_PROGRESS == 21. Kahn (19,4) is
// watching the cage in the control room, and the fight starts when the player steps through the room's only door
// (the coord event at 21,3..4, while VAR_MAP_LOCAL_0x03 is 1), so the player really is standing in his way out.
// He turns from the cage and comes a step east to meet them; Alice (16,5) and Cyrus (18,5) turn with him.
ValleyWindworksBuilding_Arc2KahnScene:
    LockAll
    SetVar VAR_MAP_LOCAL_0x03, 0
    BufferCounterpartName 7
    PlayCry SPECIES_MINUN
    WaitCry
    WaitTime 20, VAR_RESULT
    Message ValleyWindworksBuilding_Text_Arc2KahnEasy
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_KAHN, ValleyWindworksBuilding_Movement_Arc2KahnNoticePlayer
    ApplyMovement LOCALID_ARC2_ALICE, ValleyWindworksBuilding_Movement_Arc2FaceEast
    ApplyMovement LOCALID_ARC2_CYRUS, ValleyWindworksBuilding_Movement_Arc2FaceEast
    WaitMovement
    Message ValleyWindworksBuilding_Text_Arc2KahnBlocking
    WaitABPadPress
    CloseMessage
    PlayCry SPECIES_MINUN
    WaitCry
    Message ValleyWindworksBuilding_Text_Arc2KahnCameBack
    WaitABPadPress
    CloseMessage
    Message ValleyWindworksBuilding_Text_Arc2AliceEclipse
    WaitABPadPress
    CloseMessage
    Message ValleyWindworksBuilding_Text_Arc2KahnLeader
    WaitABPadPress
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_064
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, ValleyWindworksBuilding_Arc2KahnLost
    WaitTime 20, VAR_RESULT
    Message ValleyWindworksBuilding_Text_Arc2KahnAura
    WaitABPadPress
    CloseMessage
    PlayCry SPECIES_MINUN
    WaitCry
    ApplyMovement LOCALID_ARC2_KAHN, ValleyWindworksBuilding_Movement_Arc2FaceWest
    WaitMovement
    Message ValleyWindworksBuilding_Text_Arc2KahnSameCage
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_ARC2_KAHN, ValleyWindworksBuilding_Movement_Arc2FaceEast
    WaitMovement
    Message ValleyWindworksBuilding_Text_Arc2KahnDontPutBack
    WaitABPadPress
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_ARC2_KAHN
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetFlag FLAG_WINDWORKS_KAHN_DEFEATED
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

ValleyWindworksBuilding_Arc2KahnLost:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
ValleyWindworksBuilding_Movement_Arc2KahnNoticePlayer:
    EmoteExclamationMark
    WalkNormalEast
    EndMovement
