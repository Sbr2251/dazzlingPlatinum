#include "macros/scrcmd.inc"
#include "constants/alpha_pokemon.h"
#include "res/text/bank/route_218.h"
#include "res/field/maps/locals/route_218.h"


    ScriptEntry Route218_OnTransition
    ScriptEntry Route218_Researcher
    ScriptEntry Route218_ClefairyWest
    ScriptEntry Route218_ClefairyEast
    ScriptEntry Route218_RiftShrine
    ScriptEntry Route218_RivalScene
    ScriptEntry Route218_RivalTalk
    ScriptEntry Route218_SanctuarySign
    ScriptEntry Route218_GardevoirFountain
    ScriptEntry Route218_AlphaEncounter
    ScriptEntryEnd

Route218_OnTransition:
    // The sanctuary Alpha is back on every visit, and which species holds the spot rotates.
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    // Map-local save var, not VAR_0x8000: init scripts run without a script
    // manager, so the 0x8000 scratch vars do not exist here (headless asserts;
    // the app would write into the map-change task's memory).
    RollAlphaSlot ALPHA_SLOT_ROUTE_218, VAR_MAP_LOCAL_0x07
    GoToIfGe VAR_EVERSPRING_RIVAL_SCENE_STATE, 1, Route218_HideRival
    GoToIfLt VAR_ARC2_PROGRESS, 50, Route218_HideRival
    ClearFlag FLAG_HIDE_EVERSPRING_RIVAL
    End

Route218_HideRival:
    SetFlag FLAG_HIDE_EVERSPRING_RIVAL
    End

Route218_Researcher:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message 5
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route218_ClefairyWest:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    WaitSE SE_CONFIRM_sseq_3
    PlayCry SPECIES_CLEFAIRY
    Message 7
    WaitCry
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route218_ClefairyEast:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    WaitSE SE_CONFIRM_sseq_3
    PlayCry SPECIES_CLEFAIRY
    Message 7
    WaitCry
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route218_RiftShrine:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message 8
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route218_RivalScene:
    GoToIfLt VAR_ARC2_PROGRESS, 50, Route218_RivalScene_Defer
    LockAll
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8004, 88, Route218_RivalScene_FromWest
    // Entered from East Moonbridge (x=100, z=751..753): Garius is right ahead at (97, 749) facing the Rift Conduit.
    ApplyMovement LOCALID_PLAYER, Route218_Movement_FaceWest
    WaitMovement
    Message 0
    WaitABPadPress
    CloseMessage
    Message 1
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalNoticeEast
    WaitMovement
    CallCommonScript CommonScript_SetRivalBGM
    GoToIfEq VAR_0x8005, 751, Route218_RivalApproachEastZ751
    GoToIfEq VAR_0x8005, 752, Route218_RivalApproachEastZ752
    GoTo Route218_RivalApproachEastZ753

Route218_RivalApproachEastZ751:
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalApproachEastZ751
    WaitMovement
    Call Route218_RivalDialogueConfront
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalLeaveWestFromZ751
    WaitMovement
    GoTo Route218_RivalScene_Finish

Route218_RivalApproachEastZ752:
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalApproachEastZ752
    WaitMovement
    Call Route218_RivalDialogueConfront
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalLeaveWestFromZ752
    WaitMovement
    GoTo Route218_RivalScene_Finish

Route218_RivalApproachEastZ753:
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalApproachEastZ753
    WaitMovement
    Call Route218_RivalDialogueConfront
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalLeaveWestFromZ753
    WaitMovement
    GoTo Route218_RivalScene_Finish

Route218_RivalScene_FromWest:
    // Entered from West Moonbridge (x=88, z=751..753): pan camera over the Gardevoir Fountain to Garius at the Rift Conduit.
    ApplyMovement LOCALID_PLAYER, Route218_Movement_FaceEast
    WaitMovement
    AddFreeCamera VAR_0x8004, VAR_0x8005
    ApplyFreeCameraMovement Route218_Movement_CameraPanEast
    WaitMovement
    Message 0
    WaitABPadPress
    CloseMessage
    Message 1
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalNoticeWest
    WaitMovement
    CallCommonScript CommonScript_SetRivalBGM
    GoToIfEq VAR_0x8005, 751, Route218_RivalApproachWestZ751
    GoToIfEq VAR_0x8005, 752, Route218_RivalApproachWestZ752
    GoTo Route218_RivalApproachWestZ753

Route218_RivalApproachWestZ751:
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalApproachWestZ751
    ApplyFreeCameraMovement Route218_Movement_CameraPanWest
    WaitMovement
    RestoreCamera
    Call Route218_RivalDialogueConfront
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalLeaveEastFromZ751
    WaitMovement
    GoTo Route218_RivalScene_Finish

Route218_RivalApproachWestZ752:
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalApproachWestZ752
    ApplyFreeCameraMovement Route218_Movement_CameraPanWest
    WaitMovement
    RestoreCamera
    Call Route218_RivalDialogueConfront
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalLeaveEastFromZ752
    WaitMovement
    GoTo Route218_RivalScene_Finish

Route218_RivalApproachWestZ753:
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalApproachWestZ753
    ApplyFreeCameraMovement Route218_Movement_CameraPanWest
    WaitMovement
    RestoreCamera
    Call Route218_RivalDialogueConfront
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalLeaveEastFromZ753
    WaitMovement
    GoTo Route218_RivalScene_Finish

Route218_RivalDialogueConfront:
    Message 2
    WaitABPadPress
    CloseMessage
    Message 3
    WaitABPadPress
    CloseMessage
    Message 4
    WaitABPadPress
    CloseMessage
    Return

Route218_RivalScene_Finish:
    RemoveObject LOCALID_EVERSPRING_RIVAL
    SetFlag FLAG_HIDE_EVERSPRING_RIVAL
    SetVar VAR_EVERSPRING_RIVAL_SCENE_STATE, 1
    CallCommonScript CommonScript_FadeToDefaultMusic
    ReleaseAll
    End

Route218_RivalScene_Defer:
    End

Route218_RivalTalk:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message 0
    WaitABPadPress
    CloseMessage
    Message 1
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalExclaim
    WaitMovement
    FacePlayer
    CallCommonScript CommonScript_SetRivalBGM
    Call Route218_RivalDialogueConfront
    GetPlayerMapPos VAR_0x8004, VAR_0x8005
    GoToIfEq VAR_0x8005, 750, Route218_RivalTalk_LeaveAroundSouthPlayer
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalTalkLeaveWest
    WaitMovement
    GoTo Route218_RivalScene_Finish

Route218_RivalTalk_LeaveAroundSouthPlayer:
    ApplyMovement LOCALID_EVERSPRING_RIVAL, Route218_Movement_RivalTalkLeaveEast
    WaitMovement
    GoTo Route218_RivalScene_Finish

Route218_SanctuarySign:
    ShowScrollingSign 6
    End

Route218_GardevoirFountain:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    Message Route218_Text_GardevoirFountainPlaque
    WaitABPadPress
    Message Route218_Text_GardevoirFountainLegend1
    WaitABPadPress
    Message Route218_Text_GardevoirFountainLegend2
    WaitABPadPress
    PlaySE SEQ_SE_DP_KIRAKIRA_sseq
    Message Route218_Text_GardevoirFountainWarmth
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

// The rotating Alpha on the East Overlook Terrace (112, 747). No PlayCry here: RollAlphaSlot
// leaves the species in VAR_MAP_LOCAL_0x07 at transition time, and nothing guarantees
// a later script hasn't reused it, so the cry could name the wrong Pokemon.
Route218_AlphaEncounter:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    WaitSE SE_CONFIRM_sseq_3
    Message Route218_Text_AlphaGlares
    ShowYesNoMenu VAR_RESULT
    CloseMessage
    GoToIfEq VAR_RESULT, MENU_NO, Route218_AlphaDecline
    PlaySE SEQ_SE_DP_DODON_sseq
    ShakeCamera 12, 2
    StartAlphaBattle ALPHA_SLOT_ROUTE_218
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, Route218_AlphaBlackOut
    // Won or fled (CheckWonBattle is FALSE only on a loss or a draw): it's gone until you
    // leave and come back, when OnTransition clears the hide flag and rerolls the slot.
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    RemoveObject LOCALID_EVERSPRING_ALPHA
    Message Route218_Text_AlphaBackedOff
    WaitABPadPress
    CloseMessage
    AlphaPostWinAuraPulse VAR_RESULT
    GoToIfEq VAR_RESULT, 1, Route218_AlphaResonance
    GoToIfEq VAR_RESULT, 2, Route218_AlphaAuraUnlocked
    ReleaseAll
    End

Route218_AlphaResonance:
    Message Route218_Text_AlphaResonance
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route218_AlphaAuraUnlocked:
    PlayFanfare SEQ_FANFA4_sseq
    WaitFanfare
    Message Route218_Text_AlphaAuraUnlocked
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

Route218_AlphaDecline:
    ReleaseAll
    End

Route218_AlphaBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
Route218_Movement_FaceWest:
    FaceWest
    EndMovement

    .balign 4, 0
Route218_Movement_FaceEast:
    FaceEast
    EndMovement

    .balign 4, 0
Route218_Movement_RivalExclaim:
    EmoteExclamationMark
    Delay8
    EndMovement

    .balign 4, 0
Route218_Movement_RivalNoticeEast:
    EmoteExclamationMark
    Delay8
    FaceEast
    EndMovement

    .balign 4, 0
Route218_Movement_RivalNoticeWest:
    EmoteExclamationMark
    Delay8
    FaceSouth
    EndMovement

    .balign 4, 0
Route218_Movement_CameraPanEast:
    WalkNormalEast 6
    EndMovement

    .balign 4, 0
Route218_Movement_CameraPanWest:
    Delay32
    WalkNormalWest 6
    EndMovement

    .balign 4, 0
Route218_Movement_RivalApproachEastZ751:
    WalkNormalSouth 2
    WalkNormalEast 2
    EndMovement

    .balign 4, 0
Route218_Movement_RivalApproachEastZ752:
    WalkNormalSouth 3
    WalkNormalEast 2
    EndMovement

    .balign 4, 0
Route218_Movement_RivalApproachEastZ753:
    WalkNormalSouth 4
    WalkNormalEast 2
    EndMovement

    .balign 4, 0
Route218_Movement_RivalLeaveWestFromZ751:
    WalkFastSouth 2
    WalkFastWest 18
    EndMovement

    .balign 4, 0
Route218_Movement_RivalLeaveWestFromZ752:
    WalkFastSouth 1
    WalkFastWest 18
    EndMovement

    .balign 4, 0
Route218_Movement_RivalLeaveWestFromZ753:
    WalkFastWest 18
    EndMovement

    .balign 4, 0
Route218_Movement_RivalApproachWestZ751:
    WalkNormalSouth 4
    WalkNormalWest 8
    WalkNormalNorth 2
    FaceWest
    EndMovement

    .balign 4, 0
Route218_Movement_RivalApproachWestZ752:
    WalkNormalSouth 4
    WalkNormalWest 8
    WalkNormalNorth 1
    FaceWest
    EndMovement

    .balign 4, 0
Route218_Movement_RivalApproachWestZ753:
    WalkNormalSouth 4
    WalkNormalWest 8
    FaceWest
    EndMovement

    .balign 4, 0
Route218_Movement_RivalLeaveEastFromZ751:
    WalkFastSouth 2
    WalkFastEast 18
    EndMovement

    .balign 4, 0
Route218_Movement_RivalLeaveEastFromZ752:
    WalkFastSouth 1
    WalkFastEast 18
    EndMovement

    .balign 4, 0
Route218_Movement_RivalLeaveEastFromZ753:
    WalkFastEast 18
    EndMovement

    .balign 4, 0
Route218_Movement_RivalTalkLeaveWest:
    WalkFastSouth 4
    WalkFastWest 16
    EndMovement

    .balign 4, 0
Route218_Movement_RivalTalkLeaveEast:
    WalkFastEast 1
    WalkFastSouth 4
    WalkFastEast 15
    EndMovement
