#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_yacht_1f.h"


    ScriptEntry CanalaveYacht1F_Steward
    ScriptEntry CanalaveYacht1F_Guest
    ScriptEntry CanalaveYacht1F_Piano
    ScriptEntry CanalaveYacht1F_Register
    ScriptEntryEnd

CanalaveYacht1F_Steward:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_MISTRAL_ECLIPSE_CLEARED, CanalaveYacht1F_StewardNormal
    Message CanalaveYacht1F_Text_StewardEclipseAlert
    WaitButton
    CloseMessage
    FadeScreenOut
    WaitFadeScreen
    HealParty
    PlayFanfare SEQ_ASA_sseq
    WaitFanfare
    FadeScreenIn
    WaitFadeScreen
    Message CanalaveYacht1F_Text_StewardHealed
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht1F_StewardNormal:
    Message CanalaveYacht1F_Text_Steward
    WaitButton
    CloseMessage
    ReleaseAll
    End

CanalaveYacht1F_Guest:
    NPCMessage CanalaveYacht1F_Text_Guest
    End

CanalaveYacht1F_Piano:
    EventMessage CanalaveYacht1F_Text_Piano
    End

CanalaveYacht1F_Register:
    EventMessage CanalaveYacht1F_Text_Register
    End
