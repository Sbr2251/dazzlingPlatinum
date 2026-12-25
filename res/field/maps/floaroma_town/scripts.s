#include "macros/scrcmd.inc"
#include "res/text/bank/floaroma_town.h"
#include "res/field/maps/locals/floaroma_town.h"

#define FLAG_FLOAROMA_MEADOW_PAIR_DONE FLAG_ARC2_FLOAROMA_D

    ScriptEntry FloaromaTown_OnTransition
    ScriptEntry FloaromaTown_Grunts
    ScriptEntry FloaromaTown_SchoolKidM
    ScriptEntry FloaromaTown_LassWest
    ScriptEntry FloaromaTown_PokemonBreederF
    ScriptEntry FloaromaTown_LassEast
    ScriptEntry FloaromaTown_Camper
    ScriptEntry FloaromaTown_MapSignpost
    ScriptEntry FloaromaTown_SignboardFlowerShop
    ScriptEntry FloaromaTown_SignboardFloaromaMeadow
    ScriptEntry FloaromaTown_Beauty
    ScriptEntry FloaromaTown_Arc2EveningScene
    ScriptEntry FloaromaTown_CineCityEntry
    ScriptEntry FloaromaTown_Arc2WestGateCue
    ScriptEntry FloaromaTown_GrievingElder
    ScriptEntry FloaromaTown_SubtleGarius
    ScriptEntry FloaromaTown_SubtleGariusCue
    ScriptEntry FloaromaTown_Arc2AliceTalk
    ScriptEntry FloaromaTown_Arc2EastExitGuard
    ScriptEntryEnd

FloaromaTown_OnTransition:
    GoToIfSet FLAG_CINE_VISITED_FLOAROMA, FloaromaTown_OnTransition_SkipCine
    SetVar VAR_CINE_CITY_PENDING, 1
FloaromaTown_OnTransition_SkipCine:
    SetFlag FLAG_HIDE_FLOAROMA_TOWN_GRUNTS
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
    SetVar VAR_MAP_LOCAL_0x01, 0
    SetVar VAR_MAP_LOCAL_0x02, 0
    Call FloaromaTown_UpdateSubtleGarius
    GoToIfNe VAR_ARC2_PROGRESS, 19, FloaromaTown_Arc2TransitionEnd
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_17
    SetVar VAR_MAP_LOCAL_0x01, 1
    End

FloaromaTown_UpdateSubtleGarius:
    GoToIfSet FLAG_FLOAROMA_GARIUS_ELDER_SEEN, FloaromaTown_UpdateSubtleGariusEnd
    GoToIfLt VAR_ARC2_PROGRESS, 9, FloaromaTown_UpdateSubtleGariusEnd
    GoToIfGe VAR_ARC2_PROGRESS, 20, FloaromaTown_UpdateSubtleGariusEnd
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
    SetVar VAR_MAP_LOCAL_0x02, 1
FloaromaTown_UpdateSubtleGariusEnd:
    Return

FloaromaTown_Grunts:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    ApplyMovement LOCALID_GRUNT_M_WEST, FloaromaTown_Movement_WalkOnSpotEast
    WaitMovement
    Message FloaromaTown_Text_ThisDoesntSeemCool
    CloseMessage
    ApplyMovement LOCALID_GRUNT_M_EAST, FloaromaTown_Movement_WalkOnSpotWest
    WaitMovement
    Message FloaromaTown_Text_DontComplain
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
FloaromaTown_Movement_WalkOnSpotEast:
    WalkOnSpotNormalEast
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_WalkOnSpotWest:
    WalkOnSpotNormalWest
    EndMovement

FloaromaTown_SchoolKidM:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    // Arc 2: the stock Galactic meadow lines are gone; she always says her flower line.
    GoTo FloaromaTown_OddlyPleasantMood
    End

FloaromaTown_OddlyPleasantMood:
    Message FloaromaTown_Text_OddlyPleasantMood
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
FloaromaTown_Movement_SchoolKidMFaceNorth:
    FaceNorth
    Delay8 3
    EndMovement

FloaromaTown_LassWest:
    NPCMessage FloaromaTown_Text_ISimplyLoveItHere
    End

FloaromaTown_PokemonBreederF:
    NPCMessage FloaromaTown_Text_WelcomeToFloaroma
    End

FloaromaTown_LassEast:
    NPCMessage FloaromaTown_Text_BerriesCanBeFoodForPokemon
    End

FloaromaTown_Camper:
    NPCMessage FloaromaTown_Text_DrawnHereByHoney
    End

FloaromaTown_MapSignpost:
    ShowMapSign FloaromaTown_Text_MapSign
    End

FloaromaTown_SignboardFlowerShop:
    ShowLandmarkSign FloaromaTown_Text_SignFlowerShop
    End

FloaromaTown_SignboardFloaromaMeadow:
    ShowLandmarkSign FloaromaTown_Text_SignFlowerMeadow
    End

FloaromaTown_Beauty:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    FindPartySlotWithFatefulEncounterSpecies VAR_RESULT, SPECIES_SHAYMIN
    GoToIfEq VAR_RESULT, 0xFF, FloaromaTown_DoYouKnowGracideaFlowers
    CheckPartyHasSpecies VAR_RESULT, SPECIES_SHAYMIN
    GoToIfEq VAR_RESULT, FALSE, FloaromaTown_DoYouKnowGracideaFlowers
    CheckItem ITEM_GRACIDEA, 1, VAR_RESULT
    GoToIfNe VAR_RESULT, FALSE, FloaromaTown_GracideaFlowersBeenAroundLongTime
    Message FloaromaTown_Text_HaveGracideaFlowers
    SetVar VAR_0x8004, ITEM_GRACIDEA
    SetVar VAR_0x8005, 1
    CallCommonScript CommonScript_AddItemQuantityNoLineFeed
    CloseMessage
    ReleaseAll
    End

FloaromaTown_DoYouKnowGracideaFlowers:
    Message FloaromaTown_Text_DoYouKnowGracideaFlowers
    GoTo FloaromaTown_BeautyEnd
    End

FloaromaTown_GracideaFlowersBeenAroundLongTime:
    Message FloaromaTown_Text_GracideaFlowersBeenAroundLongTime
    GoTo FloaromaTown_BeautyEnd
    End

FloaromaTown_BeautyEnd:
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0

FloaromaTown_Arc2TransitionEnd:
    End

FloaromaTown_Arc2AliceTalk:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_FLOAROMA_MEADOW_PAIR_DONE, FloaromaTown_Arc2EveningFromTalk
    BufferCounterpartName 7
    Message FloaromaTown_Text_Arc2AliceMeadowRequest
    WaitButton
    CloseMessage
    ReleaseAll
    End

FloaromaTown_Arc2EveningFromTalk:
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8004, 171, FloaromaTown_Arc2AtAlice
    GoToIfEq VAR_0x8004, 173, FloaromaTown_Arc2EveningFromEast
    GoToIfEq VAR_0x8005, 664, FloaromaTown_Arc2EveningFromNorth
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FromSouthToWest
    WaitMovement
    GoTo FloaromaTown_Arc2AtAlice

FloaromaTown_Arc2EveningFromNorth:
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FromNorthToWest
    WaitMovement
    GoTo FloaromaTown_Arc2AtAlice

FloaromaTown_Arc2EveningFromEast:
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FromEastToWest
    WaitMovement
    GoTo FloaromaTown_Arc2AtAlice

FloaromaTown_Arc2EastExitGuard:
    LockAll
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FaceWest
    WaitMovement
    BufferCounterpartName 7
    GoToIfSet FLAG_FLOAROMA_MEADOW_PAIR_DONE, FloaromaTown_Arc2EastExitGuard_TalkAlice
    Message FloaromaTown_Text_Arc2EastGuardMeadow
    GoTo FloaromaTown_Arc2EastExitGuard_StepBack

FloaromaTown_Arc2EastExitGuard_TalkAlice:
    Message FloaromaTown_Text_Arc2EastGuardTalkAlice

FloaromaTown_Arc2EastExitGuard_StepBack:
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2StepWest
    WaitMovement
    ReleaseAll
    End

FloaromaTown_Arc2EveningScene:
    LockAll
    GoToIfSet FLAG_FLOAROMA_MEADOW_PAIR_DONE, FloaromaTown_Arc2EveningApproach
    ApplyMovement LOCALID_ARC2_ALICE, FloaromaTown_Movement_Arc2FaceSouth
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FaceNorth
    WaitMovement
    BufferCounterpartName 7
    Message FloaromaTown_Text_Arc2AliceMeadowRequest
    WaitButton
    CloseMessage
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2StepNorth
    WaitMovement
    ReleaseAll
    End

FloaromaTown_Arc2EveningApproach:
    // Walk the player north of the wooden floral archway into the open dirt-road clearing at (171,665), beside Alice (172,665).
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2StepNorth
    WaitMovement
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
FloaromaTown_Arc2WalkEastLoop:
    GoToIfGe VAR_0x8004, 171, FloaromaTown_Arc2WalkWestLoop
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2StepEast
    WaitMovement
    AddVar VAR_0x8004, 1
    GoTo FloaromaTown_Arc2WalkEastLoop

FloaromaTown_Arc2WalkWestLoop:
    GoToIfLe VAR_0x8004, 171, FloaromaTown_Arc2WalkNorthToAlice
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2StepWest
    WaitMovement
    SubVar VAR_0x8004, 1
    GoTo FloaromaTown_Arc2WalkWestLoop

FloaromaTown_Arc2WalkNorthToAlice:
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2WalkUp3
    WaitMovement

FloaromaTown_Arc2AtAlice:
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FaceEast
    ApplyMovement LOCALID_ARC2_ALICE, FloaromaTown_Movement_Arc2FaceWest
    WaitMovement
    BufferCounterpartName 7
    Message FloaromaTown_Text_Arc2AliceSignalRepeats
    WaitButton
    CloseMessage
    // Garius walks over from the Flower Shop so BOTH Garius and Cyrus hear the Windworks plan (Leak L1 fair-play order)
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    SetObjectEventPos LOCALID_ARC2_GARIUS, 180, 652
    SetObjectEventDir LOCALID_ARC2_GARIUS, DIR_SOUTH
    SetObjectEventMovementType LOCALID_ARC2_GARIUS, MOVEMENT_TYPE_LOOK_SOUTH
    AddObject LOCALID_ARC2_GARIUS
    ApplyMovement LOCALID_ARC2_GARIUS, FloaromaTown_Movement_Arc2GariusWalkOver
    WaitMovement
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FaceNorth
    ApplyMovement LOCALID_ARC2_ALICE, FloaromaTown_Movement_Arc2FaceNorth
    ApplyMovement LOCALID_ARC2_CYRUS, FloaromaTown_Movement_Arc2FaceWest
    WaitMovement
    BufferCounterpartName 7
    Message FloaromaTown_Text_Arc2AliceSomethingAtWindworks
    WaitButton
    CloseMessage
    BufferRivalName 0
    Message FloaromaTown_Text_Arc2GariusThroughTheForest
    WaitButton
    CloseMessage
    // he leaves north toward Eterna Forest (out the east road, Route 205)
    ApplyMovement LOCALID_ARC2_GARIUS, FloaromaTown_Movement_Arc2GariusLeave
    WaitMovement
    RemoveObject LOCALID_ARC2_GARIUS
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_18
    ApplyMovement LOCALID_ARC2_CYRUS, FloaromaTown_Movement_Arc2FaceWest
    ApplyMovement LOCALID_ARC2_ALICE, FloaromaTown_Movement_Arc2FaceEast
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FaceEast
    WaitMovement
    Message FloaromaTown_Text_Arc2CyrusScoutTheRoad
    WaitABPadPress
    BufferCounterpartName 7
    Message FloaromaTown_Text_Arc2AliceAlone
    WaitABPadPress
    Message FloaromaTown_Text_Arc2CyrusFewerVariables
    WaitButton
    CloseMessage
    // Cyrus walks off east into the dark; Alice watches him go
    ApplyMovement LOCALID_ARC2_CYRUS, FloaromaTown_Movement_Arc2CyrusLeave
    ApplyMovement LOCALID_ARC2_ALICE, FloaromaTown_Movement_Arc2FaceEast
    WaitMovement
    RemoveObject LOCALID_ARC2_CYRUS
    WaitTime 30, VAR_RESULT
    ApplyMovement LOCALID_ARC2_ALICE, FloaromaTown_Movement_Arc2FaceWest
    WaitMovement
    BufferCounterpartName 7
    Message FloaromaTown_Text_Arc2AliceGetSomeSleep
    WaitButton
    CloseMessage
    // night passes: heal, then morning at the Windworks gate (valley_windworks_outside runs the 20 scene)
    FadeScreenOut
    WaitFadeScreen
    HealParty
    SetVar VAR_ARC2_PROGRESS, 20
    SetVar VAR_MAP_LOCAL_0x01, 0
    Warp MAP_HEADER_VALLEY_WINDWORKS_OUTSIDE, 245, 658, DIR_NORTH
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

    .balign 4, 0
FloaromaTown_Movement_Arc2FromSouthToWest:
    WalkNormalWest
    WalkNormalNorth
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2FromNorthToWest:
    WalkNormalWest
    WalkNormalSouth
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2FromEastToWest:
    WalkNormalSouth
    WalkNormalWest 2
    WalkNormalNorth
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2StepNorth:
    WalkNormalNorth
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2StepEast:
    WalkNormalEast
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2StepWest:
    WalkNormalWest
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2WalkUp3:
    WalkNormalNorth 3
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2FaceNorth:
    FaceNorth
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2FaceSouth:
    FaceSouth
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2FaceEast:
    FaceEast
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2FaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2GariusWalkOver:
    WalkNormalSouth 10
    WalkNormalWest 8
    WalkNormalSouth
    FaceSouth
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2GariusLeave:
    WalkNormalNorth
    WalkNormalEast 12
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_Arc2CyrusLeave:
    WalkNormalNorth 2
    WalkNormalEast 11
    EndMovement

// City-entry cinematic (lane cine): on the first entry per save, a short
// pull-back and slow return while player input waits (LockAll). No-ops
// when OverworldCinematics is off.
FloaromaTown_CineCityEntry:
    SetVar VAR_CINE_CITY_PENDING, 0
    GoToIfSet FLAG_CINE_VISITED_FLOAROMA, FloaromaTown_CineCityEntryDone
    SetFlag FLAG_CINE_VISITED_FLOAROMA
    LockAll
    CineCamTo 0, 0, 700, 53, 0, 11, 80, 1
    CineWaitCamera
    CineCamReturn 70, 1
    CineWaitCamera
    ReleaseAll
FloaromaTown_CineCityEntryDone:
    End

// Disabled: the first Totem now lives at Canalave's Spiral Tower summit, so there's
// no Ravaged Path detour to cue here. The coord event is gone and OnTransition no
// longer arms VAR_MAP_LOCAL_0x01; the slot stays so script numbering doesn't shift.
// The evening Windworks scene above (VAR_ARC2_PROGRESS 19) is untouched.
FloaromaTown_Arc2WestGateCue:
    SetVar VAR_MAP_LOCAL_0x01, 0
    End

// Arc 2 subtle beat: Garius casually chatting with an elderly local by the western flower beds
// (reachable on arrival from Verity Bluffs at VAR_ARC2_PROGRESS == 19, and during early Arc 2 9..18).
// Zero defensiveness or flinching; plays straight as normal impatient rival banter.
FloaromaTown_GrievingElder:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_FLOAROMA_GARIUS_ELDER_SEEN, FloaromaTown_GrievingElder_Available
    GoToIfGe VAR_ARC2_PROGRESS, 20, FloaromaTown_GrievingElder_Available
    GoToIfLt VAR_ARC2_PROGRESS, 9, FloaromaTown_GrievingElder_Quiet
    Message FloaromaTown_Text_GrievingElderWithGarius
    GoTo FloaromaTown_GrievingElder_End

FloaromaTown_GrievingElder_Available:
    GoToIfDefeated TRAINER_DUMMY_052, FloaromaTown_GrievingElder_Defeated
    GoToIfSet FLAG_FLOAROMA_GARIUS_ELDER_SEEN, FloaromaTown_GrievingElder_IntroAfter
    Message FloaromaTown_Text_GrievingElderQuiet
    GoTo FloaromaTown_GrievingElder_OfferBattle

FloaromaTown_GrievingElder_IntroAfter:
    Message FloaromaTown_Text_GrievingElderAfter

FloaromaTown_GrievingElder_OfferBattle:
    WaitABPadPress
    Message FloaromaTown_Text_AldenUsedToBattleHere
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_FLOAROMA_GRIEVING_ELDER, FloaromaTown_Movement_AldenLookAtFlowers
    WaitMovement
    FacePlayer
    Message FloaromaTown_Text_AldenOneMoreSpring
    ShowYesNoMenu VAR_RESULT
    GoToIfEq VAR_RESULT, MENU_NO, FloaromaTown_GrievingElder_Declined
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_052
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, FloaromaTown_GrievingElder_Lost
    SetTrainerFlag TRAINER_DUMMY_052
    ApplyMovement LOCALID_FLOAROMA_GRIEVING_ELDER, FloaromaTown_Movement_Arc2FaceWest
    WaitMovement
    WaitTime 30, VAR_RESULT
    Message FloaromaTown_Text_AldenNearlyTurned
    WaitABPadPress
    CloseMessage
    WaitTime 20, VAR_RESULT
    FacePlayer
    Message FloaromaTown_Text_AldenThankYou
    WaitABPadPress
    CloseMessage
    GoToIfUnset FLAG_FLOAROMA_MEADOW_PAIR_DONE, FloaromaTown_GrievingElder_Done
    PlayFanfare SEQ_FANFA4_sseq
    WaitFanfare
    Message FloaromaTown_Text_UnlockLastBloom
    WaitABPadPress
    CloseMessage
FloaromaTown_GrievingElder_Done:
    ReleaseAll
    End

FloaromaTown_GrievingElder_Declined:
    Message FloaromaTown_Text_AldenDeclined
    GoTo FloaromaTown_GrievingElder_End

FloaromaTown_GrievingElder_Lost:
    BlackOutFromBattle
    ReleaseAll
    End

FloaromaTown_GrievingElder_Defeated:
    GoToIfSet FLAG_FLOAROMA_GARIUS_ELDER_SEEN, FloaromaTown_GrievingElder_DefeatedGarius
    Message FloaromaTown_Text_AldenAfterDefeatQuiet
    GoTo FloaromaTown_GrievingElder_End

FloaromaTown_GrievingElder_DefeatedGarius:
    Message FloaromaTown_Text_AldenAfterDefeatGarius
    GoTo FloaromaTown_GrievingElder_End

FloaromaTown_GrievingElder_Quiet:
    Message FloaromaTown_Text_GrievingElderQuiet

FloaromaTown_GrievingElder_End:
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
FloaromaTown_Movement_AldenLookAtFlowers:
    FaceEast
    Delay8 2
    FaceSouth
    Delay8 2
    EndMovement

FloaromaTown_SubtleGariusCue:
    LockAll
    GoToIfSet FLAG_FLOAROMA_GARIUS_ELDER_SEEN, FloaromaTown_SubtleGariusCueCancel
    ApplyMovement LOCALID_FLOAROMA_SUBTLE_GARIUS, FloaromaTown_Movement_Arc2FaceSouth
    ApplyMovement LOCALID_PLAYER, FloaromaTown_Movement_Arc2FaceNorth
    WaitMovement
    GoTo FloaromaTown_SubtleGariusDialogue

FloaromaTown_SubtleGariusCueCancel:
    SetVar VAR_MAP_LOCAL_0x02, 0
    ReleaseAll
    End

FloaromaTown_SubtleGarius:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer

FloaromaTown_SubtleGariusDialogue:
    BufferRivalName 0
    Message FloaromaTown_Text_SubtleGariusGreeting
    WaitButton
    CloseMessage
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8004, 166, FloaromaTown_SubtleGariusLeaveSouthEast
    ApplyMovement LOCALID_FLOAROMA_SUBTLE_GARIUS, FloaromaTown_Movement_SubtleGariusLeaveEast
    WaitMovement
    GoTo FloaromaTown_SubtleGariusFinish

FloaromaTown_SubtleGariusLeaveSouthEast:
    ApplyMovement LOCALID_FLOAROMA_SUBTLE_GARIUS, FloaromaTown_Movement_SubtleGariusLeaveAroundEast
    WaitMovement

FloaromaTown_SubtleGariusFinish:
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_FLOAROMA_SUBTLE_GARIUS
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_19
    SetFlag FLAG_FLOAROMA_GARIUS_ELDER_SEEN
    SetVar VAR_MAP_LOCAL_0x02, 0
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

    .balign 4, 0
FloaromaTown_Movement_SubtleGariusLeaveEast:
    WalkFastEast 5
    EndMovement

    .balign 4, 0
FloaromaTown_Movement_SubtleGariusLeaveAroundEast:
    WalkFastSouth
    WalkFastEast 5
    EndMovement
