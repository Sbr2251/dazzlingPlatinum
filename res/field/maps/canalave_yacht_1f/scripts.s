#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_yacht_1f.h"


    ScriptEntry CanalaveYacht1F_Steward
    ScriptEntry CanalaveYacht1F_Guest
    ScriptEntry CanalaveYacht1F_Piano
    ScriptEntry CanalaveYacht1F_Register
    ScriptEntryEnd

CanalaveYacht1F_Steward:
    NPCMessage CanalaveYacht1F_Text_Steward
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
