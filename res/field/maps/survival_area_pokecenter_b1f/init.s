#include "macros/scrcmd.inc"


    InitScriptEntry_OnLoad 0x23F3
    InitScriptEntry_OnTransition 0x23F6
    InitScriptEntry_OnFrameTable InitScriptFrameTable
    InitScriptEntryEnd

InitScriptFrameTable:
    InitScriptGoToIfEqual VAR_MAP_LOCAL_0x0F, 1, 0x23F0
    InitScriptGoToIfEqual VAR_ENTERED_WIFI_PLAZA, 1, 0x23F5
    InitScriptFrameTableEnd

    InitScriptEnd
