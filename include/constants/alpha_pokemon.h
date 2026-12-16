#ifndef POKEPLATINUM_CONSTANTS_ALPHA_POKEMON_H
#define POKEPLATINUM_CONSTANTS_ALPHA_POKEMON_H

// Alpha Pokemon slot IDs. Field scripts pass these to RollAlphaSlot / StartAlphaBattle,
// and a dynamic OBJ_EVENT_GFX_FOLLOW_MON object carries one in data[1] (with data[0] == 0),
// so this header must stay assembly-safe: #defines only, no types.
#define ALPHA_SLOT_ROUTE_218 0
#define ALPHA_SLOT_COUNT     1

// FieldBattleDTO / BattleSystem battleStatusMask bit for an Alpha battle. It belongs with
// the BATTLE_STATUS_* bits in constants/battle.h (which run from 1 << 0 to 1 << 9 for
// BATTLE_STATUS_TOTEM_BOOSTED); it lives here so the Alpha code owns its own constant, and
// 1 << 10 is the next free bit. Note that this is NOT battleCtx->battleStatusMask, which
// holds the unrelated SYSCTL_* bits.
#define BATTLE_STATUS_ALPHA (1 << 10)

#endif // POKEPLATINUM_CONSTANTS_ALPHA_POKEMON_H
