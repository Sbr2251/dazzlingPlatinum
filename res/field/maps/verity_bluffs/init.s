#include "macros/scrcmd.inc"


    InitScriptEntry_OnTransition 1
    InitScriptEntry_OnFrameTable VerityBluffs_InitFrameTable
    InitScriptEntryEnd

// Arc 2: 15 (back from DW_RAVAGED_PATH, the Hitmonlee totem calmed) runs 2.8a (script 21), which same-map warps
// to the bridge at 16; that reload lands here again and runs the Resonator give (script 22).
VerityBluffs_InitFrameTable:
    InitScriptGoToIfEqual VAR_ARC2_PROGRESS, 15, 21
    InitScriptGoToIfEqual VAR_ARC2_PROGRESS, 16, 22
    InitScriptFrameTableEnd

    InitScriptEnd
