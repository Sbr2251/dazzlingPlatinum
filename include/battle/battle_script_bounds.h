#ifndef POKEPLATINUM_BATTLE_BATTLE_SCRIPT_BOUNDS_H
#define POKEPLATINUM_BATTLE_BATTLE_SCRIPT_BOUNDS_H

// Word arithmetic for the battle script buffer, shared by the loader in
// battle_lib.c and the interpreter in battle_script.c so the two can't drift
// apart. Everything here judges a script against the words that were loaded,
// never against the spare capacity behind them.

static inline int BattleScript_WordCount(unsigned int sizeBytes, unsigned int capacityWords, int *words)
{
    if (sizeBytes == 0 || sizeBytes % 4 != 0 || sizeBytes / 4 > capacityWords) {
        return 0;
    }
    *words = (int)(sizeBytes / 4);
    return 1;
}

// A cursor that may sit one past the last word: a move script can end with the
// command that jumps to its effect script, and the jump replaces the buffer
// before anything fetches from that cursor.
static inline int BattleScript_StepTarget(int cursor, int offset, int words, int allowEnd, int *target)
{
    long long result = (long long)cursor + (long long)offset;

    if (words <= 0 || result < 0 || result > words || (!allowEnd && result == words)) {
        return 0;
    }
    *target = (int)result;
    return 1;
}

static inline int BattleScript_CursorInScript(int cursor, int words)
{
    return words > 0 && cursor >= 0 && cursor < words;
}

#endif // POKEPLATINUM_BATTLE_BATTLE_SCRIPT_BOUNDS_H
