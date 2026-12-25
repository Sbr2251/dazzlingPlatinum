#include "move_reminder_data.h"

#include <nitro.h>
#include <string.h>

#include "heap.h"
#include "pokemon.h"

MoveReminderData *MoveReminderData_Alloc(enum HeapID heapID)
{
    MoveReminderData *data = Heap_Alloc(heapID, sizeof(MoveReminderData));
    memset(data, 0, sizeof(MoveReminderData));
    return data;
}

void MoveReminderData_Free(MoveReminderData *data)
{
    if (data != NULL) {
        Heap_Free(data->moves);
        Heap_Free(data);
    }
}

u16 *MoveReminderData_GetMoves(Pokemon *mon, enum HeapID heapID)
{
    u16 species = Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL);
    u8 form = Pokemon_GetValue(mon, MON_DATA_FORM, NULL);
    u8 level = Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL);

    u16 currentMoves[LEARNED_MOVES_MAX];
    for (int i = 0; i < LEARNED_MOVES_MAX; i++) {
        currentMoves[i] = Pokemon_GetValue(mon, MON_DATA_MOVE1 + i, NULL);
    }

    int count;
    SpeciesLearnsetEntry *learnset = Pokemon_LoadLevelUpMovesOf(species, form, heapID, &count);

    // Sized from the learnset itself, with the terminator the list menu reads
    // reserved up front. The decoder caps the count so the menu's byte-sized
    // row count still has room for Cancel.
    u16 *reminderMoves = Heap_Alloc(heapID, (count + 1) * sizeof(u16));
    int j = 0;

    for (int i = 0; i < count; i++) {
        if (learnset[i].level > level) {
            continue;
        }
        int h;
        for (h = 0; h < LEARNED_MOVES_MAX; h++) {
            if (learnset[i].move == currentMoves[h]) {
                break;
            }
        }
        if (h != LEARNED_MOVES_MAX) {
            continue;
        }
        for (h = 0; h < j; h++) {
            if (reminderMoves[h] == learnset[i].move) {
                break;
            }
        }
        if (h == j) {
            reminderMoves[j++] = learnset[i].move;
        }
    }
    reminderMoves[j] = LEVEL_UP_MOVESET_TERMINATOR;

    Heap_Free(learnset);
    return reminderMoves;
}

BOOL MoveReminderData_HasMoves(u16 *moves)
{
    return moves[0] != LEVEL_UP_MOVESET_TERMINATOR;
}
