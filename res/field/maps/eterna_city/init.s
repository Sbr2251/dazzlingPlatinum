#include "macros/scrcmd.inc"


    InitScriptEntry_OnTransition 21
    InitScriptEntry_OnFrameTable InitScriptFrameTable
    InitScriptEntryEnd

// Arc 2 (s-eterna): 31 = Garius waits at the Gym door; VAR_MAP_LOCAL_0x02 = 1 = just walked to the Haven trees (33);
// VAR_MAP_LOCAL_0x03 = 1 = Arc 1 finale Cynthia/Cyrus scene outside the Haven (39).
InitScriptFrameTable:
    InitScriptGoToIfEqual VAR_ARC2_PROGRESS, 31, 31
    InitScriptGoToIfEqual VAR_MAP_LOCAL_0x02, 1, 32
    InitScriptGoToIfEqual VAR_MAP_LOCAL_0x03, 1, 35
    InitScriptGoToIfEqual VAR_CINE_CITY_PENDING, 1, 34
    InitScriptFrameTableEnd

    InitScriptEnd
