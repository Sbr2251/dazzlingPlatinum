#include "macros/scrcmd.inc"
#include "res/text/bank/canalave_yacht_2f.h"


    ScriptEntry CanalaveYacht2F_Waitress
    ScriptEntry CanalaveYacht2F_Guest
    ScriptEntry CanalaveYacht2F_Menu
    ScriptEntry CanalaveYacht2F_Place
    ScriptEntryEnd

CanalaveYacht2F_Waitress:
    NPCMessage CanalaveYacht2F_Text_Waitress
    End

CanalaveYacht2F_Guest:
    NPCMessage CanalaveYacht2F_Text_Guest
    End

CanalaveYacht2F_Menu:
    EventMessage CanalaveYacht2F_Text_Menu
    End

CanalaveYacht2F_Place:
    EventMessage CanalaveYacht2F_Text_Place
    End
