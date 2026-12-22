#include "macros/btlcmd.inc"


// The admin "Win Current Battle" ending, up to the result itself. A fought
// win reaches subscript_battle_won with the opponent's last Pokemon fainted
// and its healthbox gone, so a trainer's standing Pokemon are recalled here
// first, the same way subscript_battle_lost recalls them before the Frontier
// trainer slides in. A wild Pokemon just stands there while the battle fades,
// as it does when the player flees.
//
// Recording the result last matters: BattleContext_Main jumps to
// BATTLE_CONTROL_RESULT as soon as a result exists, so setting it any earlier
// would abandon the recalls halfway. The escape scripts end the same way.
_000:
    Wait
    CompareVarToValue OPCODE_FLAG_NOT, BTLVAR_BATTLE_TYPE, BATTLE_TYPE_TRAINER, RecordWin
    CompareMonDataToValue OPCODE_EQU, BTLSCR_ENEMY_SLOT_1, BATTLEMON_CUR_HP, 0, RecallEnemy2
    RecallPokemon BTLSCR_ENEMY_SLOT_1

RecallEnemy2:
    CompareVarToValue OPCODE_FLAG_NOT, BTLVAR_BATTLE_TYPE, BATTLE_TYPE_DOUBLES, HealthBoxesOut
    CompareMonDataToValue OPCODE_EQU, BTLSCR_ENEMY_SLOT_2, BATTLEMON_CUR_HP, 0, HealthBoxesOut
    RecallPokemon BTLSCR_ENEMY_SLOT_2

HealthBoxesOut:
    Wait
    HealthBoxSlideOut BTLSCR_ENEMY
    Wait

RecordWin:
    // FLAG_ON, not SET: BTLVAR_RESULT_MASK addresses a u8 through an int *,
    // so a whole-word set would also clear the fields after it. The server
    // only loads this script while the result is still BATTLE_IN_PROGRESS.
    UpdateVar OPCODE_FLAG_ON, BTLVAR_RESULT_MASK, BATTLE_RESULT_WIN
    End
