#include "macros/scrcmd.inc"
#include "res/text/bank/old_chateau_side_rooms.h"


    ScriptEntry OldChateauSideRooms_Notebook
    ScriptEntry OldChateauSideRooms_SomethingMoves
    ScriptEntryEnd

OldChateauSideRooms_Notebook:
    EventMessage OldChateauSideRooms_Text_ItsAnOldNotebook
    End

// Half way through the library, the hall is rearranged. FLAG_OLD_CHATEAU_HALL_MOVED swaps
// its map for the second arrangement the next time it loads.
OldChateauSideRooms_SomethingMoves:
    SetVar VAR_MAP_LOCAL_0x02, 1
    GoToIfSet FLAG_OLD_CHATEAU_HALL_MOVED, OldChateauSideRooms_SomethingMovesEnd
    LockAll
    SetFlag FLAG_OLD_CHATEAU_HALL_MOVED
    PlaySE SEQ_SE_DP_GAGAGA_sseq
    ShakeCamera 24, 1
    WaitTime 40, VAR_RESULT
    PlaySE SEQ_SE_DP_GAGAGA_sseq
    ShakeCamera 24, 1
    WaitTime 40, VAR_RESULT
    PlaySE SEQ_SE_DP_DODON_sseq
    ShakeCamera 12, 2
    WaitTime 30, VAR_RESULT
    Message OldChateauSideRooms_Text_SomethingMoves
    WaitButton
    CloseMessage
    ReleaseAll
OldChateauSideRooms_SomethingMovesEnd:
    End

    .balign 4, 0
