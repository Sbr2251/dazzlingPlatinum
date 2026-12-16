#include "alpha_pokemon.h"

#include "constants/battle.h"
#include "constants/items.h"
#include "constants/species.h"
#include "generated/vars_flags.h"

#include "battle/battle_system.h"
#include "battle/mega_evolution.h"

#include "math_util.h"
#include "vars_flags.h"

// Everspring Sanctuary, Route 218: the first Alpha the player can meet, just after Canalave.
// None of them Mega Evolves here -- a rogue Mega belongs to a later route, and only needs
// rogueMega = TRUE plus that species' stone in its entry. Each one calls in two of the
// route's own fairy-tale natives at Lv 15, three levels under the Alpha itself.
static const AlphaPokemonEntry sAlphaPoolRoute218[] = {
    { SPECIES_MAWILE, 18, FALSE, ITEM_NONE, { { SPECIES_SNUBBULL, 15 }, { SPECIES_CLEFAIRY, 15 } } },
    { SPECIES_CLEFABLE, 18, FALSE, ITEM_NONE, { { SPECIES_CLEFAIRY, 15 }, { SPECIES_JIGGLYPUFF, 15 } } },
    { SPECIES_KIRLIA, 18, FALSE, ITEM_NONE, { { SPECIES_RALTS, 15 }, { SPECIES_MARILL, 15 } } },
};

static const AlphaPokemonSlot sAlphaSlotTable[ALPHA_SLOT_COUNT] = {
    [ALPHA_SLOT_ROUTE_218] = {
        .firstDefeatedFlag = FLAG_ALPHA_ROUTE_218_FIRST_DEFEATED,
        .level = 18,
        .poolCount = NELEMS(sAlphaPoolRoute218),
        .pool = sAlphaPoolRoute218,
    },
};

// What each slot rolled for the current visit (NULL until it first rolls). Plain RAM on
// purpose: the whole point is that leaving and coming back rerolls, and a save made on the
// route simply rolls again when it's continued.
static const AlphaPokemonEntry *sCurrentEntry[ALPHA_SLOT_COUNT];

// The battle in progress, snapshotted when it starts. BATTLE_STATUS_ALPHA on the
// BattleSystem says a battle IS an Alpha battle (the same way Totem battles work); this
// says which slot and entry it's for, and whether the player had beaten it before. The
// snapshot matters for the experience rule: the first-clear flag is only set once the
// battle is over, so reading the flag mid-battle would work today and break the moment
// someone sets it earlier.
static struct {
    BOOL valid;
    u8 slotId;
    BOOL firstClear;
    AlphaPokemonEntry entry;
} sActiveBattle;

const AlphaPokemonSlot *AlphaPokemon_GetSlot(u8 slotId)
{
    if (slotId >= ALPHA_SLOT_COUNT) {
        return NULL;
    }

    return &sAlphaSlotTable[slotId];
}

const AlphaPokemonEntry *AlphaPokemon_RollSlot(u8 slotId)
{
    const AlphaPokemonSlot *slot = AlphaPokemon_GetSlot(slotId);

    if (slot == NULL || slot->poolCount == 0) {
        return NULL;
    }

    // Don't roll the species that's already standing there, as long as the pool holds
    // another one: coming back to the route should show a different Alpha. Picking from the
    // eligible entries directly (rather than rerolling until one fits) keeps a pool of
    // repeated species from spinning.
    u16 lastSpecies = sCurrentEntry[slotId] != NULL ? sCurrentEntry[slotId]->species : SPECIES_NONE;
    int eligible = 0;

    for (int i = 0; i < slot->poolCount; i++) {
        if (slot->pool[i].species != lastSpecies) {
            eligible++;
        }
    }

    int pick;
    int index = 0;

    if (eligible == 0) {
        index = LCRNG_Next() % slot->poolCount;
    } else {
        pick = LCRNG_Next() % eligible;

        for (int i = 0; i < slot->poolCount; i++) {
            if (slot->pool[i].species == lastSpecies) {
                continue;
            }

            if (pick == 0) {
                index = i;
                break;
            }

            pick--;
        }
    }

    sCurrentEntry[slotId] = &slot->pool[index];

    return sCurrentEntry[slotId];
}

const AlphaPokemonEntry *AlphaPokemon_GetCurrentEntry(u8 slotId)
{
    if (AlphaPokemon_GetSlot(slotId) == NULL) {
        return NULL;
    }

    if (sCurrentEntry[slotId] == NULL) {
        return AlphaPokemon_RollSlot(slotId);
    }

    return sCurrentEntry[slotId];
}

u16 AlphaPokemon_GetCurrentSpecies(u8 slotId)
{
    const AlphaPokemonEntry *entry = AlphaPokemon_GetCurrentEntry(slotId);

    return entry != NULL ? entry->species : SPECIES_NONE;
}

const AlphaPokemonEntry *AlphaBattle_Begin(struct VarsFlags *varsFlags, u8 slotId)
{
    const AlphaPokemonSlot *slot = AlphaPokemon_GetSlot(slotId);
    const AlphaPokemonEntry *entry = AlphaPokemon_GetCurrentEntry(slotId);

    if (slot == NULL || entry == NULL) {
        return NULL;
    }

    sActiveBattle.valid = TRUE;
    sActiveBattle.slotId = slotId;
    sActiveBattle.firstClear = varsFlags == NULL || VarsFlags_CheckFlag(varsFlags, slot->firstDefeatedFlag) == FALSE;
    sActiveBattle.entry = *entry;

    return entry;
}

void AlphaBattle_End(struct VarsFlags *varsFlags, int resultMask)
{
    if (sActiveBattle.valid && varsFlags != NULL && resultMask == BATTLE_RESULT_WIN) {
        // Exactly a win: fleeing is BATTLE_RESULT_PLAYER_FLED (which carries the win bit),
        // and a draw carries both, so testing the bit would credit both of them.
        const AlphaPokemonSlot *slot = AlphaPokemon_GetSlot(sActiveBattle.slotId);

        if (slot != NULL) {
            VarsFlags_SetFlag(varsFlags, slot->firstDefeatedFlag);
        }
    }

    sActiveBattle.valid = FALSE;
    sActiveBattle.firstClear = FALSE;
}

BOOL AlphaBattle_IsActive(BattleSystem *battleSys)
{
    return battleSys != NULL && (BattleSystem_GetBattleStatusMask(battleSys) & BATTLE_STATUS_ALPHA) != 0;
}

BOOL AlphaBattle_IsFirstClear(BattleSystem *battleSys)
{
    return AlphaBattle_IsActive(battleSys) && sActiveBattle.valid && sActiveBattle.firstClear;
}

const MegaEvolutionData *AlphaBattle_GetRogueMegaData(BattleSystem *battleSys, int battler)
{
    if (AlphaBattle_IsActive(battleSys) == FALSE
        || sActiveBattle.valid == FALSE
        || battler != BATTLER_ENEMY_1
        || sActiveBattle.entry.rogueMega == FALSE) {
        return NULL;
    }

    // NULL when the entry's species and stone don't match an sMegaEvolutionTable row, which
    // leaves the Alpha a plain (if fierce) wild Pokemon instead of breaking the battle.
    return GetMegaEvolutionData(sActiveBattle.entry.species, sActiveBattle.entry.megaStone);
}
