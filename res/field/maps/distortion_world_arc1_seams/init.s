#include "macros/scrcmd.inc"


    InitScriptEntry_OnTransition 1
    InitScriptEntry_OnFrameTable InitScriptFrameTable
    InitScriptEntryEnd

InitScriptFrameTable:
    InitScriptGoToIfEqual VAR_ARC1_DW_FALLS, 0, 3
    InitScriptGoToIfEqual VAR_MAP_LOCAL_0x03, 1, 2
    InitScriptFrameTableEnd

    InitScriptEnd
