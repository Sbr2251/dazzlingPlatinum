#include "macros/scrcmd.inc"
#include "res/text/bank/jubilife_city_condominiums_1f.h"


    ScriptEntry JubilifeCityCondominiums1F_ExpertF
    ScriptEntry JubilifeCityCondominiums1F_Pikachu
    ScriptEntry JubilifeCityCondominiums1F_Pachirisu
    ScriptEntry JubilifeCityCondominiums1F_Beauty
    ScriptEntryEnd

JubilifeCityCondominiums1F_ExpertF:
    NPCMessage JubilifeCityCondominiums1F_Text_IsntMyPoketchQuiteFetching
    End

JubilifeCityCondominiums1F_Pikachu:
    PokemonCryAndMessage SPECIES_PIKACHU, JubilifeCityCondominiums1F_Text_PikachuCry
    End

JubilifeCityCondominiums1F_Pachirisu:
    PokemonCryAndMessage SPECIES_PACHIRISU, JubilifeCityCondominiums1F_Text_PachirisuCry
    End

JubilifeCityCondominiums1F_Beauty:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_SQ_JUBILIFE_BIDOOF_DONE, JubilifeCityCondominiums1F_BidoofQuestDone
    GoToIfSet FLAG_SQ_JUBILIFE_BIDOOF_ACTIVE, JubilifeCityCondominiums1F_BidoofQuestCheck
    SetFlag FLAG_SQ_JUBILIFE_BIDOOF_ACTIVE
    Message JubilifeCityCondominiums1F_Text_BidoofQuestOffer
    WaitButton
    CloseMessage
    ReleaseAll
    End

JubilifeCityCondominiums1F_BidoofQuestCheck:
    GoToIfGe VAR_SQ_BIDOOF_DEFEATED, 3, JubilifeCityCondominiums1F_BidoofQuestComplete
    BufferNumber 0, VAR_SQ_BIDOOF_DEFEATED
    Message JubilifeCityCondominiums1F_Text_BidoofQuestProgress
    WaitButton
    CloseMessage
    ReleaseAll
    End

JubilifeCityCondominiums1F_BidoofQuestComplete:
    Message JubilifeCityCondominiums1F_Text_BidoofQuestComplete
    SetVar VAR_0x8004, ITEM_GREAT_BALL
    SetVar VAR_0x8005, 3
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, JubilifeCityCondominiums1F_BagIsFull
    SetFlag FLAG_SQ_JUBILIFE_BIDOOF_DONE
    CallCommonScript CommonScript_AddItemQuantity
    Message JubilifeCityCondominiums1F_Text_BidoofQuestThanks
    WaitButton
    CloseMessage
    ReleaseAll
    End

JubilifeCityCondominiums1F_BagIsFull:
    CallCommonScript CommonScript_BagIsFull
    CloseMessage
    ReleaseAll
    End

JubilifeCityCondominiums1F_BidoofQuestDone:
    Message JubilifeCityCondominiums1F_Text_BidoofQuestThanks
    WaitButton
    CloseMessage
    ReleaseAll
    End

    .balign 4, 0
