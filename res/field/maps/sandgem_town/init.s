#include "macros/scrcmd.inc"


    InitScriptEntry_OnTransition 1
    InitScriptEntry_OnFrameTable InitScriptFrameTable
    InitScriptEntryEnd

InitScriptFrameTable:
    InitScriptGoToIfEqual VAR_MAP_LOCAL_0x0F, 1, 3
    InitScriptGoToIfEqual VAR_CINE_CITY_PENDING, 1, 14
    InitScriptFrameTableEnd

    InitScriptEnd
