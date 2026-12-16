#ifndef POKEPLATINUM_CONSTANTS_ALPHA_POKEMON_H
#define POKEPLATINUM_CONSTANTS_ALPHA_POKEMON_H

#include "constants/battle.h"

// Alpha Pokemon slot IDs. Field scripts pass these to RollAlphaSlot / StartAlphaBattle,
// and a dynamic OBJ_EVENT_GFX_FOLLOW_MON object carries one in data[1] (with data[0] == 0),
// so this header must stay assembly-safe: #defines only, no types.
#define ALPHA_SLOT_ROUTE_218 0
#define ALPHA_SLOT_COUNT     1

// BATTLE_STATUS_ALPHA (1 << 10), the FieldBattleDTO / BattleSystem battleStatusMask bit for
// an Alpha battle, lives with the other BATTLE_STATUS_* bits in constants/battle.h, which
// this header includes above, so battle subscript .s files (via macros/btlcmd.inc) and C
// files see the same definition. Note that it is NOT battleCtx->battleStatusMask, which
// holds the unrelated SYSCTL_* bits.

#endif // POKEPLATINUM_CONSTANTS_ALPHA_POKEMON_H
