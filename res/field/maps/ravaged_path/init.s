#include "macros/scrcmd.inc"


    // Script 2 is RavagedPath_OnTransition (slot 1 keeps the old stock stub), which hides
    // every Arc 2 object. There's no frame table any more: the return from the Distortion
    // World now lands at the Spiral Tower summit, not here.
    InitScriptEntry_OnTransition 2
    InitScriptEntryEnd

    InitScriptEnd
