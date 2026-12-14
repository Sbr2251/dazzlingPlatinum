#include "macros/scrcmd.inc"
#include "res/text/bank/poketch_co_1f.h"
#include "res/field/maps/locals/poketch_co_1f.h"


    ScriptEntry PoketchCo1F_PoketchCoPresident
    ScriptEntry PoketchCo1F_ScientistM
    ScriptEntry PoketchCo1F_Receptionist
    ScriptEntry PoketchCo1F_Lass
    ScriptEntry PoketchCo1F_OnTransition
    ScriptEntryEnd

PoketchCo1F_OnTransition:
    CheckTVInterviewEligible TV_PROGRAM_SEGMENT_THE_POKETCH_WATCH, VAR_MAP_LOCAL_0x00
    GoToIfEq VAR_MAP_LOCAL_0x00, 0, PoketchCo1F_HideReporter
    GoToIfLt VAR_JUBILIFE_CITY_STATE, 2, PoketchCo1F_HideReporter
    ClearFlag FLAG_HIDE_POKETCH_CO_1F_REPORTER
    End

PoketchCo1F_HideReporter:
    SetFlag FLAG_HIDE_POKETCH_CO_1F_REPORTER
    End

PoketchCo1F_PoketchCoPresident:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_RECEIVED_POKETCH, PoketchCo1F_PresidentNormal
    GoToIfSet FLAG_UNK_0x091C, PoketchCo1F_AwardPoketchFromCase
PoketchCo1F_PresidentNormal:
    Message PoketchCo1F_Text_PresidentOfPoketchCompany
    CountBadgesAcquired VAR_0x8000
    GoToIfEq VAR_0x8000, 0, PoketchCo1F_NewAppWhenYouGetAGymBadge
    CheckPoketchAppRegistered POKETCH_APPID_MEMOPAD, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, PoketchCo1F_CheckBadgesForMemoPadApp
    CheckPoketchAppRegistered POKETCH_APPID_MARKINGMAP, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, PoketchCo1F_CheckBadgesForMarkingMapApp
    CheckPoketchAppRegistered POKETCH_APPID_LINKSEARCHER, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, PoketchCo1F_CheckBadgesForLinkSearcherApp
    CheckPoketchAppRegistered POKETCH_APPID_MOVETESTER, VAR_RESULT
    GoToIfEq VAR_RESULT, FALSE, PoketchCo1F_CheckBadgesForMoveTesterApp
    CheckItem ITEM_POKE_RADAR, 1, VAR_RESULT
    GoToIfEq VAR_RESULT, TRUE, PoketchCo1F_ShouldISolicitNewPoketchIdeas
    GoTo PoketchCo1F_AllSortsOfPeopleGivePoketchApps

PoketchCo1F_CheckBadgesForMemoPadApp:
    CountBadgesAcquired VAR_RESULT
    GoToIfGe VAR_RESULT, 1, PoketchCo1F_GiveMemoPadApp
    GoTo PoketchCo1F_NewAppWhenYouGetAGymBadge

PoketchCo1F_CheckBadgesForMarkingMapApp:
    CountBadgesAcquired VAR_RESULT
    GoToIfGe VAR_RESULT, 3, PoketchCo1F_GiveMarkingMapApp
    GoTo PoketchCo1F_NewAppWhenYouGetThreeBadges

PoketchCo1F_CheckBadgesForLinkSearcherApp:
    CountBadgesAcquired VAR_RESULT
    GoToIfGe VAR_RESULT, 5, PoketchCo1F_GiveLinkSearcherApp
    GoTo PoketchCo1F_NewAppWhenYouGetFiveBadges

PoketchCo1F_CheckBadgesForMoveTesterApp:
    CountBadgesAcquired VAR_RESULT
    GoToIfGe VAR_RESULT, 7, PoketchCo1F_GiveMoveTesterApp
    GoTo PoketchCo1F_NewAppWhenYouGetSevenBadges

PoketchCo1F_GiveMemoPadApp:
    Message PoketchCo1F_Text_IveDevelopedANewApp
    SetVar VAR_0x8004, POKETCH_APPID_MEMOPAD
    CallCommonScript CommonScript_ObtainPoketchApp
    Message PoketchCo1F_Text_ThatsTheMemoPad
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_GiveMarkingMapApp:
    Message PoketchCo1F_Text_IveDevelopedAnotherApp
    SetVar VAR_0x8004, POKETCH_APPID_MARKINGMAP
    CallCommonScript CommonScript_ObtainPoketchApp
    Message PoketchCo1F_Text_MapDisplayedIsConvenient
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_GiveLinkSearcherApp:
    Message PoketchCo1F_Text_IveDevelopedYetAnotherApp
    SetVar VAR_0x8004, POKETCH_APPID_LINKSEARCHER
    CallCommonScript CommonScript_ObtainPoketchApp
    Message PoketchCo1F_Text_KnowHowManyPeopleAreCommunicating
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_GiveMoveTesterApp:
    Message PoketchCo1F_Text_IveDevelopedStillYetAnotherApp
    SetVar VAR_0x8004, POKETCH_APPID_MOVETESTER
    CallCommonScript CommonScript_ObtainPoketchApp
    Message PoketchCo1F_Text_CheckTypeMatchups
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_NewAppWhenYouGetAGymBadge:
    Message PoketchCo1F_Text_NewAppWhenYouGetAGymBadge
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_NewAppWhenYouGetThreeBadges:
    Message PoketchCo1F_Text_NewAppWhenYouGetThreeBadges
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_NewAppWhenYouGetFiveBadges:
    Message PoketchCo1F_Text_NewAppWhenYouGetFiveBadges
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_NewAppWhenYouGetSevenBadges:
    Message PoketchCo1F_Text_NewAppWhenYouGetSevenBadges
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_AllSortsOfPeopleGivePoketchApps:
    Message PoketchCo1F_Text_AllSortsOfPeopleGivePoketchApps
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_ShouldISolicitNewPoketchIdeas:
    Message PoketchCo1F_Text_ShouldISolicitNewPoketchIdeas
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_ScientistM:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_SQ_JUBILIFE_SHINX_DONE, PoketchCo1F_ShinxQuestDone
    GoToIfUnset FLAG_SQ_JUBILIFE_SHINX_ACTIVE, PoketchCo1F_ShinxQuestOffer
    CheckPartyHasSpecies VAR_RESULT, SPECIES_SHINX
    GoToIfEq VAR_RESULT, TRUE, PoketchCo1F_ShinxQuestComplete
    Message PoketchCo1F_Text_ShinxQuestReminder
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_ShinxQuestOffer:
    SetFlag FLAG_SQ_JUBILIFE_SHINX_ACTIVE
    Message PoketchCo1F_Text_ShinxQuestOffer
    WaitButton
    CheckPartyHasSpecies VAR_RESULT, SPECIES_SHINX
    GoToIfEq VAR_RESULT, TRUE, PoketchCo1F_ShinxQuestComplete
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_ShinxQuestComplete:
    Message PoketchCo1F_Text_ShinxQuestComplete
    SetVar VAR_0x8004, ITEM_SILK_SCARF
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, PoketchCo1F_BagIsFull
    SetFlag FLAG_SQ_JUBILIFE_SHINX_DONE
    CallCommonScript CommonScript_AddItemQuantity
    Message PoketchCo1F_Text_ShinxQuestAfter
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_ShinxQuestDone:
    Message PoketchCo1F_Text_IWillKeepDeveloping
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_BagIsFull:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_Receptionist:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_RECEIVED_POKETCH, PoketchCo1F_ReceptionistNormal
    GoToIfSet FLAG_UNK_0x091C, PoketchCo1F_AwardPoketchFromCase
PoketchCo1F_ReceptionistNormal:
    Message PoketchCo1F_Text_WelcomeToThePoketchCompany
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_AwardPoketchFromCase:
    Message PoketchCo1F_Text_RecoveredCaseIndoor
    RemoveItem ITEM_COUPON_1, 1, VAR_RESULT
    RemoveItem ITEM_COUPON_2, 1, VAR_RESULT
    RemoveItem ITEM_COUPON_3, 1, VAR_RESULT
    EnablePoketch
    SetVar VAR_JUBILIFE_CITY_STATE, 2
    RegisterPoketchApp POKETCH_APPID_DIGITALWATCH
    RegisterPoketchApp POKETCH_APPID_CALCULATOR
    RegisterPoketchApp POKETCH_APPID_PEDOMETER
    RegisterPoketchApp POKETCH_APPID_PARTYSTATUS
    BufferPlayerName 0
    Message PoketchCo1F_Text_PlayerReceivedPoketch
    PlayFanfare SEQ_FANFA4_sseq
    WaitFanfare
    Message PoketchCo1F_Text_GiveBonusCoinToss
    SetVar VAR_0x8004, POKETCH_APPID_COINTOSS
    CallCommonScript CommonScript_ObtainPoketchApp
    SetFlag FLAG_RECEIVED_POKETCH
    SetFlag FLAG_HIDE_JUBILIFE_CITY_POKETCH_CO_PRESIDENT
    SetFlag FLAG_HIDE_JUBILIFE_CITY_LOOKER
    ClearFlag FLAG_HIDE_POKETCH_CO_1F_POKETCH_CO_PRESIDENT
    Message PoketchCo1F_Text_PoketchIndoorThanks
    WaitButton
    CloseMessage
    ReleaseAll
    End

PoketchCo1F_Lass:
    NPCMessage PoketchCo1F_Text_HeyDoYouWatchTV
    End
