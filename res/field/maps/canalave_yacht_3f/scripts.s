#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_yacht_3f.h"


    ScriptEntry CanalaveYacht3F_Captain
    ScriptEntry CanalaveYacht3F_Navigator
    ScriptEntry CanalaveYacht3F_Helm
    ScriptEntry CanalaveYacht3F_Chart
    ScriptEntryEnd

CanalaveYacht3F_Captain:
    NPCMessage CanalaveYacht3F_Text_Captain
    End

CanalaveYacht3F_Navigator:
    NPCMessage CanalaveYacht3F_Text_Navigator
    End

CanalaveYacht3F_Helm:
    EventMessage CanalaveYacht3F_Text_Helm
    End

CanalaveYacht3F_Chart:
    EventMessage CanalaveYacht3F_Text_Chart
    End
