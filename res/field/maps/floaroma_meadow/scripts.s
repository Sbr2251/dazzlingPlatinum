#include "macros/scrcmd.inc"
#include "constants/alpha_pokemon.h"
#include "res/text/bank/floaroma_meadow.h"
#include "res/field/maps/locals/floaroma_meadow.h"

#define FLAG_FLOAROMA_MEADOW_PAIR_DONE FLAG_ARC2_FLOAROMA_D

    ScriptEntry FloaromaMeadow_OnTransition
    ScriptEntry FloaromaMeadow_CoordEvent_Grunts
    ScriptEntry FloaromaMeadow_KeeperWest
    ScriptEntry FloaromaMeadow_KeeperEast
    ScriptEntry FloaromaMeadow_PokefanM
    ScriptEntry FloaromaMeadow_Dummy6
    ScriptEntry FloaromaMeadow_ItemWorksKey
    ScriptEntry FloaromaMeadow_AlphaEncounter
    ScriptEntryEnd

FloaromaMeadow_OnTransition:
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    RollAlphaSlot ALPHA_SLOT_FLOAROMA_MEADOW, VAR_MAP_LOCAL_0x07
    SetFlag FLAG_FIRST_ARRIVAL_FLOAROMA_MEADOW
    SetFlag FLAG_MAP_LOCAL_0x3F
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetVar VAR_MAP_LOCAL_0x01, 0
    GoToIfNe VAR_ARC2_PROGRESS, 19, FloaromaMeadow_OnTransitionEnd
    GoToIfSet FLAG_FLOAROMA_MEADOW_PAIR_DONE, FloaromaMeadow_OnTransitionEnd
    ClearFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    SetVar VAR_MAP_LOCAL_0x01, 1
FloaromaMeadow_OnTransitionEnd:
    End

FloaromaMeadow_CoordEvent_Grunts:
    LockAll
    ApplyMovement LOCALID_PLAYER, FloaromaMeadow_Movement_PlayerFaceNorth
    ApplyMovement LOCALID_MEADOW_KEEPER_WEST, FloaromaMeadow_Movement_KeeperNoticePlayer
    ApplyMovement LOCALID_MEADOW_KEEPER_EAST, FloaromaMeadow_Movement_KeeperNoticePlayer
    WaitMovement
    GoTo FloaromaMeadow_MeadowPairEncounter

FloaromaMeadow_KeeperWest:
FloaromaMeadow_KeeperEast:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoTo FloaromaMeadow_MeadowPairEncounter

FloaromaMeadow_MeadowPairEncounter:
    Message FloaromaMeadow_Text_BramIntro
    Message FloaromaMeadow_Text_FernIntro
    CloseMessage
    CheckHasTwoAliveMons VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, FloaromaMeadow_SingleMonFallback
    StartTrainerBattle TRAINER_DUMMY_061, TRAINER_DUMMY_062
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, FloaromaMeadow_BlackOut
    GoTo FloaromaMeadow_PostBattle

FloaromaMeadow_SingleMonFallback:
    StartTrainerBattle TRAINER_DUMMY_061
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, FloaromaMeadow_BlackOut
    HealParty
    StartTrainerBattle TRAINER_DUMMY_062
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, FloaromaMeadow_BlackOut

FloaromaMeadow_PostBattle:
    PlayCry SPECIES_HERDIER
    WaitCry
    WaitTime 15, VAR_RESULT
    PlayCry SPECIES_SKIDDO
    WaitCry
    Message FloaromaMeadow_Text_BramPostBattle
    PlaySE SEQ_SE_DP_BEEP_sseq
    WaitSE SEQ_SE_DP_BEEP_sseq
    Message FloaromaMeadow_Text_ReaderSteady
    PlaySE SEQ_SE_DP_KIRAKIRA_sseq
    WaitSE SEQ_SE_DP_KIRAKIRA_sseq
    Message FloaromaMeadow_Text_FernAwakenAura
    Message FloaromaMeadow_Text_BramAwakenAura
    SetVar VAR_TRAINER_AURA_EQUIPPED, 1
    PlayFanfare SEQ_FANFA4_sseq
    WaitFanfare
    Message FloaromaMeadow_Text_AwakenFollowThrough
    Message FloaromaMeadow_Text_FernPostBattle
    CanFitItem ITEM_HONEY, 3, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, FloaromaMeadow_KeepersBagFull
    SetVar VAR_0x8004, ITEM_HONEY
    SetVar VAR_0x8005, 3
    CallCommonScript CommonScript_AddItemQuantityNoLineFeed
    GoTo FloaromaMeadow_FinishKeepers

FloaromaMeadow_KeepersBagFull:
    Message FloaromaMeadow_Text_KeepersBagFull
    WaitButton

FloaromaMeadow_FinishKeepers:
    CloseMessage
    SetFlag FLAG_FLOAROMA_MEADOW_PAIR_DONE
    SetVar VAR_MAP_LOCAL_0x01, 0
    FadeScreenOut
    WaitFadeScreen
    RemoveObject LOCALID_MEADOW_KEEPER_WEST
    RemoveObject LOCALID_MEADOW_KEEPER_EAST
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_16
    FadeScreenIn
    WaitFadeScreen
    ReleaseAll
    End

FloaromaMeadow_BlackOut:
    BlackOutFromBattle
    ReleaseAll
    End

    .balign 4, 0
FloaromaMeadow_Movement_PlayerFaceNorth:
    FaceNorth
    EndMovement

    .balign 4, 0
FloaromaMeadow_Movement_KeeperNoticePlayer:
    WalkOnSpotNormalSouth
    EmoteExclamationMark
    EndMovement

FloaromaMeadow_PokefanM:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    Message FloaromaMeadow_Text_BuySomeHoney
    ShowMoney 20, 2
    GoTo FloaromaMeadow_ShowMenuHoney
    End

FloaromaMeadow_ShowMenuHoney:
    InitLocalTextMenu 30, 11, 0, VAR_RESULT
    SetMenuXOriginToRight
    AddMenuEntryImm FloaromaMeadow_Text_Times1, 0
    AddMenuEntryImm FloaromaMeadow_Text_Times10, 1
    AddMenuEntryImm FloaromaMeadow_Text_NoThanks, 2
    ShowMenu
    SetVar VAR_0x8008, VAR_RESULT
    GoToIfEq VAR_0x8008, 0, FloaromaMeadow_TryBuy1Honey
    GoToIfEq VAR_0x8008, 1, FloaromaMeadow_TryBuy10Honey
    GoToIfEq VAR_0x8008, 2, FloaromaMeadow_OopsyWellComeAgain
    GoTo FloaromaMeadow_OopsyWellComeAgain
    End

FloaromaMeadow_TryBuy1Honey:
    GoToIfNotEnoughMoney 100, FloaromaMeadow_NotEnoughMoney
    SetVar VAR_0x8005, 1
    SetVar VAR_0x8006, 100
    GoTo FloaromaMeadow_TryGiveHoney
    End

FloaromaMeadow_TryBuy10Honey:
    GoToIfNotEnoughMoney 1000, FloaromaMeadow_NotEnoughMoney
    SetVar VAR_0x8005, 10
    SetVar VAR_0x8006, 1000
    GoTo FloaromaMeadow_TryGiveHoney
    End

FloaromaMeadow_TryGiveHoney:
    SetVar VAR_0x8004, ITEM_HONEY
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, FloaromaMeadow_CantBuyHoneyBagIsFull
    RemoveMoney2 VAR_0x8006
    UpdateMoneyDisplay
    PlaySE SEQ_SE_DP_REGI_sseq
    WaitSE SEQ_SE_DP_REGI_sseq
    CallCommonScript CommonScript_AddItemQuantityNoLineFeed
    HideMoney
    CloseMessage
    ReleaseAll
    End

FloaromaMeadow_OopsyWellComeAgain:
    Message FloaromaMeadow_Text_OopsyWellComeAgain
    WaitButton
    HideMoney
    CloseMessage
    ReleaseAll
    End

FloaromaMeadow_CantBuyHoneyBagIsFull:
    Message FloaromaMeadow_Text_YourBagsFull
    WaitButton
    HideMoney
    CloseMessage
    ReleaseAll
    End

FloaromaMeadow_NotEnoughMoney:
    Message FloaromaMeadow_Text_NotEnoughMoney
    WaitButton
    HideMoney
    CloseMessage
    ReleaseAll
    End

FloaromaMeadow_Dummy6:
    ShowArrowSign FloaromaMeadow_Text_Dummy18
    End

FloaromaMeadow_ItemWorksKey:
    // Arc 2: no Works Key
    End
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    SetVar VAR_0x8004, ITEM_WORKS_KEY
    SetVar VAR_0x8005, 1
    CallCommonScript CommonScript_AddItemQuantity
    CloseMessage
    SetFlag FLAG_OBTAINED_FLOAROMA_MEADOW_WORKS_KEY
    RemoveObject LOCALID_ITEM_WORKS_KEY
    ReleaseAll
    End

FloaromaMeadow_AlphaEncounter:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    WaitSE SE_CONFIRM_sseq_3
    Message FloaromaMeadow_Text_AlphaGlares
    ShowYesNoMenu VAR_RESULT
    CloseMessage
    GoToIfEq VAR_RESULT, MENU_NO, FloaromaMeadow_AlphaDecline
    PlaySE SEQ_SE_DP_DODON_sseq
    ShakeCamera 12, 2
    StartAlphaBattle ALPHA_SLOT_FLOAROMA_MEADOW
    CheckWonBattle VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, FloaromaMeadow_AlphaBlackOut
    SetFlag FLAG_MAP_LOCAL_HIDE_OBSTACLE_1
    RemoveObject LOCALID_FLOAROMA_MEADOW_ALPHA
    Message FloaromaMeadow_Text_AlphaBackedOff
    WaitABPadPress
    CloseMessage
    AlphaPostWinAuraPulse VAR_RESULT
    GoToIfEq VAR_RESULT, 1, FloaromaMeadow_AlphaResonance
    GoToIfEq VAR_RESULT, 2, FloaromaMeadow_AlphaAuraUnlocked
    ReleaseAll
    End

FloaromaMeadow_AlphaResonance:
    Message FloaromaMeadow_Text_AlphaResonance
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

FloaromaMeadow_AlphaAuraUnlocked:
    PlayFanfare SEQ_FANFA4_sseq
    WaitFanfare
    Message FloaromaMeadow_Text_AlphaAuraUnlocked
    WaitABPadPress
    CloseMessage
    ReleaseAll
    End

FloaromaMeadow_AlphaDecline:
    ReleaseAll
    End

FloaromaMeadow_AlphaBlackOut:
    BlackOutFromBattle
    ReleaseAll
    End
