#include "macros/scrcmd.inc"
#include "res/text/bank/route_211_west.h"


    ScriptEntry Route211West_Dummy1
    ScriptEntry Route211West_ArrowSignpostMtCoronet
    ScriptEntry Route211West_ArrowSignpostEternaCity
    ScriptEntry Route211West_CoordEvent_Arc2MtCoronetGate
    ScriptEntryEnd

Route211West_Dummy1:
    NPCMessage Route211West_Text_Dummy0
    End

Route211West_ArrowSignpostMtCoronet:
    ShowArrowSign Route211West_Text_SignMtCoronet
    End

Route211West_ArrowSignpostEternaCity:
    ShowArrowSign Route211West_Text_SignEternaCity
    End

Route211West_CoordEvent_Arc2MtCoronetGate:
    LockAll
    Message Route211West_Text_Arc2ComingSoon
    WaitABPadPress
    CloseMessage
    ApplyMovement LOCALID_PLAYER, Route211West_Movement_StepWest
    WaitMovement
    ReleaseAll
    End

    .balign 4, 0
Route211West_Movement_StepWest:
    WalkNormalWest
    EndMovement
