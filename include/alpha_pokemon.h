#ifndef POKEPLATINUM_ALPHA_POKEMON_H
#define POKEPLATINUM_ALPHA_POKEMON_H

#include "constants/alpha_pokemon.h"

#include "struct_decls/battle_system.h"
#include "struct_defs/pokemon_mega_data.h"

struct VarsFlags;

// Alpha Pokemon: one fierce, uncatchable wild Pokemon standing in the overworld on some
// routes, in the style of Legends: Z-A. Each slot owns a pool of species and rolls one of
// them on every map entry (never the one it rolled last time, when the pool allows it), so
// re-entering the route visibly changes which Alpha is waiting there. The overworld object,
// the battle and the Route Dex all read the same rolled entry, so they can't disagree.
//
// Beating a slot's Alpha for the first time pays trainer-equivalent experience (1.5x) and
// sets the slot's firstDefeatedFlag; every respawn after that pays plain wild experience.
// An entry marked rogueMega Mega Evolves on its own at the start of the battle, with no
// trainer and no Key Stone behind it.

// Allies an Alpha can call in over the course of a battle, matching TOTEM_MAX_ALLY_SUMMONS:
// encounter.c puts the Alpha in enemy party slot 0 and these in slots 1 and 2, and the battle
// is built as doubles so the 1v2 SOS layout has somewhere to put them.
#define ALPHA_MAX_ALLY_SUMMONS 2

typedef struct AlphaAllySpec {
    u16 species; // SPECIES_NONE: no ally in this slot
    u8 level;
} AlphaAllySpec;

typedef struct AlphaPokemonEntry {
    u16 species;
    u8 level;
    BOOL rogueMega; // TRUE: this Alpha Mega Evolves by itself on turn 1
    u16 megaStone; // the stone it holds when rogueMega; must match an sMegaEvolutionTable entry
    AlphaAllySpec allies[ALPHA_MAX_ALLY_SUMMONS]; // native route species it summons for help
} AlphaPokemonEntry;

typedef struct AlphaPokemonSlot {
    u16 firstDefeatedFlag; // set the first time the player beats this slot's Alpha
    u8 maskBitBase;        // starting bit in VAR_ALPHA_DEFEATED_MASK_A/B (one bit per pool species)
    u8 level;              // the slot's level; pool entries normally repeat it, but may differ
    u8 poolCount;
    const AlphaPokemonEntry *pool;
} AlphaPokemonSlot;

const AlphaPokemonSlot *AlphaPokemon_GetSlot(u8 slotId); // NULL for an unknown slot
int AlphaPokemon_GetRouteClearedCount(struct VarsFlags *varsFlags, u8 slotId);
BOOL AlphaPokemon_IsRouteCleared(struct VarsFlags *varsFlags, u8 slotId);

// Roll a fresh species for the slot and remember it as the current entry. The route's
// OnTransition init script calls this (RollAlphaSlot), and init scripts run before the map's
// objects are created, so a dynamic overworld sprite already sees the new species.
const AlphaPokemonEntry *AlphaPokemon_RollSlot(u8 slotId);

// The entry rolled for this visit; rolls one first if the slot hasn't rolled yet, which
// covers continuing a save inside the route (Continue skips the OnTransition init script).
const AlphaPokemonEntry *AlphaPokemon_GetCurrentEntry(u8 slotId);
u16 AlphaPokemon_GetCurrentSpecies(u8 slotId); // SPECIES_NONE for an unknown slot

// ---- The Alpha battle in progress (encounter.c owns the lifecycle) ----

// Snapshot the slot's current entry and whether this is its first clear, then return the
// entry for encounter.c to build the wild mon from. NULL for an unknown slot.
const AlphaPokemonEntry *AlphaBattle_Begin(struct VarsFlags *varsFlags, u8 slotId);

#define ALPHA_WIN_NONE           0
#define ALPHA_WIN_NEW_UNIQUE     1
#define ALPHA_WIN_ROUTE_COMPLETE 2

// Set the slot's firstDefeatedFlag on an outright win (fleeing, losing and drawing don't
// count) and clear the active battle either way.
void AlphaBattle_End(struct VarsFlags *varsFlags, int resultMask);
int AlphaBattle_ConsumeLastWinStatus(void);

BOOL AlphaBattle_IsActive(BattleSystem *battleSys);
// TRUE when the slot's firstDefeatedFlag wasn't set yet when this battle started
BOOL AlphaBattle_IsFirstClear(BattleSystem *battleSys);
// The Mega Evolution entry for a rogue Alpha battler, or NULL for everyone else
const MegaEvolutionData *AlphaBattle_GetRogueMegaData(BattleSystem *battleSys, int battler);

#endif // POKEPLATINUM_ALPHA_POKEMON_H
