#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_city_gym.h"


    ScriptEntry CanalaveGym_Init
    ScriptEntry CanalaveGym_Cheren
    ScriptEntry CanalaveGym_GymGuide
    ScriptEntry CanalaveGym_GymStatue
    ScriptEntryEnd

CanalaveGym_Init:
    InitPersistedMapFeaturesForCanalaveGym
    End

CanalaveGym_Cheren:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfBadgeAcquired BADGE_ID_COAL, CanalaveGym_CherenAfterBadge
    CreateJournalEvent LOCATION_EVENT_GYM_WAS_TOO_TOUGH, MAP_HEADER_CANALAVE_CITY_GYM
    Message CanalaveGym_Text_CherenIntro
    CloseMessage
    StartTrainerBattle TRAINER_LEADER_BYRON
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, CanalaveGym_LostBattle
    Message CanalaveGym_Text_BeatCheren
    BufferPlayerName 0
    Message CanalaveGym_Text_CherenReceiveBasicBadge
    PlayFanfare SEQ_BADGE_sseq
    WaitFanfare
    GiveBadge BADGE_ID_COAL
    IncrementTrainerScore2 TRAINER_SCORE_EVENT_BADGE_EARNED
    SetTrainerFlag TRAINER_WORKER_JACKSON
    SetTrainerFlag TRAINER_ACE_TRAINER_BREANNA
    SetTrainerFlag TRAINER_WORKER_GARY
    SetTrainerFlag TRAINER_ACE_TRAINER_CESAR
    CreateJournalEvent LOCATION_EVENT_BEAT_GYM_LEADER, MAP_HEADER_CANALAVE_CITY_GYM, TRAINER_LEADER_BYRON
    SetFlag FLAG_HIDE_POKECENTER_BASEMENT_BLOCKADE
    SetVar VAR_GTS_ACCESS_STATE, TRUE
    SetVar VAR_ARC1_PROGRESS, 15
    SetVar VAR_CANALAVE_CITY_STATE, 2
    ClearFlag FLAG_HIDE_CANALAVE_CITY_RIVAL_BRIDGE
    SetVar VAR_CANALAVE_LIBRARY_STATE, 1
    Message CanalaveGym_Text_CherenExplainBasicBadge
    GoTo CanalaveGym_CherenTryGiveTM83

CanalaveGym_CherenTryGiveTM83:
    SetVar VAR_0x8004, ITEM_TM83
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, CanalaveGym_CherenCannotGiveTM83
    CallCommonScript CommonScript_AddItemQuantity
    SetFlag FLAG_RECEIVED_BYRON_TM91
    BufferItemName 0, VAR_0x8004
    BufferTMHMMoveName 1, VAR_0x8004
    Message CanalaveGym_Text_CherenExplainTM83
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveGym_CherenCannotGiveTM83:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
    End

CanalaveGym_CherenAfterBadge:
    GoToIfUnset FLAG_RECEIVED_BYRON_TM91, CanalaveGym_CherenTryGiveTM83
    BufferRivalName 1
    Message CanalaveGym_Text_CherenAfterBadge
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveGym_LostBattle:
    BlackOutFromBattle
    ReleaseAll
    End

CanalaveGym_GymGuide:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfBadgeAcquired BADGE_ID_COAL, CanalaveGym_GymGuideAfterBadge
    Message CanalaveGym_Text_GymGuideBeforeBadge
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveGym_GymGuideAfterBadge:
    BufferPlayerName 0
    Message CanalaveGym_Text_GymGuideAfterBadge
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveGym_GymStatue:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    GoToIfBadgeAcquired BADGE_ID_COAL, CanalaveGym_GymStatueAfterBadge
    BufferRivalName 0
    BufferRivalName 1
    Message CanalaveGym_Text_GymStatueBeforeBadge
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveGym_GymStatueAfterBadge:
    BufferRivalName 0
    BufferPlayerName 1
    BufferRivalName 2
    Message CanalaveGym_Text_GymStatueAfterBadge
    WaitButton
    CloseMessage
    ReleaseAll
    End
