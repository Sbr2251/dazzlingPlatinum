#include "macros/scrcmd.inc"
#include "res/text/bank/verity_bluffs.h"
#include "res/field/maps/locals/verity_bluffs.h"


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
    ScriptEntryEnd

VerityBluffs_OnTransition:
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
