#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_yacht_3f.h"
#include "res/field/maps/locals/canalave_yacht_3f.h"


    ScriptEntry CanalaveYacht3F_Captain
    ScriptEntry CanalaveYacht3F_Navigator
    ScriptEntry CanalaveYacht3F_Helm
    ScriptEntry CanalaveYacht3F_Chart
    ScriptEntry CanalaveYacht3F_EclipseBoss
    ScriptEntryEnd

CanalaveYacht3F_EclipseBoss:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message CanalaveYacht3F_Text_EclipseBossIntro
    WaitButton
    CloseMessage
    StartTrainerBattle TRAINER_DUMMY_008
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, CanalaveYacht3F_EclipseBlackOut
    Message CanalaveYacht3F_Text_EclipseBossFlee
    WaitButton
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_MISTRAL_3F_BOSS
    SetFlag FLAG_MISTRAL_ECLIPSE_CLEARED
    FadeScreenIn
    WaitFadeScreen
    Message CanalaveYacht3F_Text_CaptainEclipseCleared
    WaitButton
    SetVar VAR_0x8004, ITEM_SUPER_POTION
    SetVar VAR_0x8005, 3
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, CanalaveYacht3F_EclipseClearedSkipItem
    CallCommonScript CommonScript_AddItemQuantity
CanalaveYacht3F_EclipseClearedSkipItem:
    Message CanalaveYacht3F_Text_CaptainBridgeOpen
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_EclipseBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

CanalaveYacht3F_Captain:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfUnset FLAG_MISTRAL_ECLIPSE_CLEARED, CanalaveYacht3F_CaptainEclipseUrgent
    GoToIfSet FLAG_SQ_CANALAVE_NOTES_DONE, CanalaveYacht3F_CaptainFlavor
    GoToIfSet FLAG_SQ_CANALAVE_NOTES_REPLIED, CanalaveYacht3F_CaptainReplyReminder
    GoToIfSet FLAG_SQ_CANALAVE_NOTES_ACTIVE, CanalaveYacht3F_CaptainReply
    GoTo CanalaveYacht3F_CaptainFlavor
    End

CanalaveYacht3F_CaptainEclipseUrgent:
    Message CanalaveYacht3F_Text_CaptainEclipseUrgent
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_CaptainReply:
    SetFlag FLAG_SQ_CANALAVE_NOTES_REPLIED
    Message CanalaveYacht3F_Text_CaptainReply
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_CaptainReplyReminder:
    Message CanalaveYacht3F_Text_CaptainReplyReminder
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_CaptainFlavor:
    Message CanalaveYacht3F_Text_Captain
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_Navigator:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfUnset FLAG_MISTRAL_ECLIPSE_CLEARED, CanalaveYacht3F_NavigatorEclipseUrgent
    GoToIfSet FLAG_SQ_CANALAVE_COMPASS_DONE, CanalaveYacht3F_NavigatorDone
    GoToIfSet FLAG_SQ_CANALAVE_COMPASS_FOUND, CanalaveYacht3F_NavigatorComplete
    GoToIfSet FLAG_SQ_CANALAVE_COMPASS_ACTIVE, CanalaveYacht3F_NavigatorReminder
    SetFlag FLAG_SQ_CANALAVE_COMPASS_ACTIVE
    Message CanalaveYacht3F_Text_Navigator
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_NavigatorEclipseUrgent:
    Message CanalaveYacht3F_Text_NavigatorEclipseUrgent
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_NavigatorReminder:
    Message CanalaveYacht3F_Text_NavigatorReminder
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_NavigatorComplete:
    Message CanalaveYacht3F_Text_NavigatorComplete
    SetVar VAR_0x8004, ITEM_SOOTHE_BELL
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, CanalaveYacht3F_BagIsFull
    SetFlag FLAG_SQ_CANALAVE_COMPASS_DONE
    CallCommonScript CommonScript_AddItemQuantity
    Message CanalaveYacht3F_Text_NavigatorAfter
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_BagIsFull:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_NavigatorDone:
    Message CanalaveYacht3F_Text_NavigatorAfter
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht3F_Helm:
    EventMessage CanalaveYacht3F_Text_Helm
    End

CanalaveYacht3F_Chart:
    EventMessage CanalaveYacht3F_Text_Chart
    End
