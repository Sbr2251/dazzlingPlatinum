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
// route's own fairy-tale natives at Lv 13, three levels under the Alpha itself.
static const AlphaPokemonEntry sAlphaPoolRoute218[] = {
    { SPECIES_MAWILE, 16, FALSE, ITEM_NONE, { { SPECIES_SNUBBULL, 13 }, { SPECIES_CLEFAIRY, 13 } } },
    { SPECIES_CLEFABLE, 16, FALSE, ITEM_NONE, { { SPECIES_CLEFAIRY, 13 }, { SPECIES_JIGGLYPUFF, 13 } } },
    { SPECIES_KIRLIA, 16, FALSE, ITEM_NONE, { { SPECIES_RALTS, 13 }, { SPECIES_MARILL, 13 } } },
};

static const AlphaPokemonEntry sAlphaPoolRoute202[] = {
    { SPECIES_HERDIER, 11, FALSE, ITEM_NONE, { { SPECIES_LILLIPUP, 8 }, { SPECIES_STARLY, 8 } } },
    { SPECIES_STARAVIA, 11, FALSE, ITEM_NONE, { { SPECIES_FLETCHLING, 8 }, { SPECIES_PIDOVE, 8 } } },
    { SPECIES_LUXIO, 11, FALSE, ITEM_NONE, { { SPECIES_SHINX, 8 }, { SPECIES_BIDOOF, 8 } } },
};

static const AlphaPokemonEntry sAlphaPoolRoute205South[] = {
    { SPECIES_FLOATZEL, 19, FALSE, ITEM_NONE, { { SPECIES_BUIZEL, 16 }, { SPECIES_SHELLOS, 16 } } },
    { SPECIES_LUXIO, 19, FALSE, ITEM_NONE, { { SPECIES_PACHIRISU, 16 }, { SPECIES_SHINX, 16 } } },
    { SPECIES_SKIDDO, 19, FALSE, ITEM_NONE, { { SPECIES_BIDOOF, 16 }, { SPECIES_BUIZEL, 16 } } },
};

static const AlphaPokemonEntry sAlphaPoolEternaForest[] = {
    { SPECIES_LEAVANNY, 22, FALSE, ITEM_NONE, { { SPECIES_SEWADDLE, 19 }, { SPECIES_BEAUTIFLY, 19 } } },
    { SPECIES_PINSIR, 22, FALSE, ITEM_NONE, { { SPECIES_KRICKETOT, 19 }, { SPECIES_BUDEW, 19 } } },
    { SPECIES_PANCHAM, 22, FALSE, ITEM_NONE, { { SPECIES_BUNEARY, 19 }, { SPECIES_MURKROW, 19 } } },
};

static const AlphaPokemonEntry sAlphaPoolFloaromaMeadow[] = {
    { SPECIES_ROSELIA, 21, FALSE, ITEM_NONE, { { SPECIES_BUDEW, 18 }, { SPECIES_CHERUBI, 18 } } },
    { SPECIES_VESPIQUEN, 21, FALSE, ITEM_NONE, { { SPECIES_COMBEE, 18 }, { SPECIES_BEAUTIFLY, 18 } } },
    { SPECIES_SWADLOON, 21, FALSE, ITEM_NONE, { { SPECIES_SEWADDLE, 18 }, { SPECIES_PACHIRISU, 18 } } },
};

// The Old Chateau, at the head of the dining table. The violet candles are its doing.
static const AlphaPokemonEntry sAlphaPoolOldChateau[] = {
    { SPECIES_CHANDELURE, 26, FALSE, ITEM_NONE, { { SPECIES_LITWICK, 23 }, { SPECIES_GASTLY, 23 } } },
    { SPECIES_GENGAR, 26, FALSE, ITEM_NONE, { { SPECIES_GASTLY, 23 }, { SPECIES_SHUPPET, 23 } } },
    { SPECIES_MISMAGIUS, 26, FALSE, ITEM_NONE, { { SPECIES_SHUPPET, 23 }, { SPECIES_GASTLY, 23 } } },
};

static const AlphaPokemonSlot sAlphaSlotTable[ALPHA_SLOT_COUNT] = {
    [ALPHA_SLOT_ROUTE_218] = {
        .firstDefeatedFlag = FLAG_ALPHA_ROUTE_218_FIRST_DEFEATED,
        .maskBitBase = 0,
        .level = 16,
        .poolCount = NELEMS(sAlphaPoolRoute218),
        .pool = sAlphaPoolRoute218,
    },
    [ALPHA_SLOT_ROUTE_202] = {
        .firstDefeatedFlag = FLAG_ALPHA_ROUTE_202_FIRST_DEFEATED,
        .maskBitBase = 3,
        .level = 11,
        .poolCount = NELEMS(sAlphaPoolRoute202),
        .pool = sAlphaPoolRoute202,
    },
    [ALPHA_SLOT_ROUTE_205_SOUTH] = {
        .firstDefeatedFlag = FLAG_ALPHA_ROUTE_205_SOUTH_FIRST_DEFEATED,
        .maskBitBase = 6,
        .level = 19,
        .poolCount = NELEMS(sAlphaPoolRoute205South),
        .pool = sAlphaPoolRoute205South,
    },
    [ALPHA_SLOT_ETERNA_FOREST] = {
        .firstDefeatedFlag = FLAG_ALPHA_ETERNA_FOREST_FIRST_DEFEATED,
        .maskBitBase = 9,
        .level = 22,
        .poolCount = NELEMS(sAlphaPoolEternaForest),
        .pool = sAlphaPoolEternaForest,
    },
    [ALPHA_SLOT_FLOAROMA_MEADOW] = {
        .firstDefeatedFlag = FLAG_ALPHA_FLOAROMA_MEADOW_FIRST_DEFEATED,
        .maskBitBase = 12,
        .level = 21,
        .poolCount = NELEMS(sAlphaPoolFloaromaMeadow),
        .pool = sAlphaPoolFloaromaMeadow,
    },
    [ALPHA_SLOT_OLD_CHATEAU] = {
        .firstDefeatedFlag = FLAG_ALPHA_OLD_CHATEAU_FIRST_DEFEATED,
        .maskBitBase = 15,
        .level = 26,
        .poolCount = NELEMS(sAlphaPoolOldChateau),
        .pool = sAlphaPoolOldChateau,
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
    u8 entryIndex;
    BOOL firstClear;
    AlphaPokemonEntry entry;
} sActiveBattle;

static u8 sLastAlphaWinStatus = ALPHA_WIN_NONE;

static u16 *GetDefeatedMaskVar(struct VarsFlags *varsFlags, u8 bitIndex, u8 *outLocalBit)
{
    if (varsFlags == NULL || bitIndex >= 32) {
        return NULL;
    }

    if (bitIndex < 16) {
        *outLocalBit = bitIndex;
        return VarsFlags_GetVarAddress(varsFlags, VAR_ALPHA_DEFEATED_MASK_A);
    }

    *outLocalBit = (u8)(bitIndex - 16);
    return VarsFlags_GetVarAddress(varsFlags, VAR_ALPHA_DEFEATED_MASK_B);
}

const AlphaPokemonSlot *AlphaPokemon_GetSlot(u8 slotId)
{
    if (slotId >= ALPHA_SLOT_COUNT) {
        return NULL;
    }

    return &sAlphaSlotTable[slotId];
}

int AlphaPokemon_GetRouteClearedCount(struct VarsFlags *varsFlags, u8 slotId)
{
    const AlphaPokemonSlot *slot = AlphaPokemon_GetSlot(slotId);
    if (varsFlags == NULL || slot == NULL || slot->poolCount == 0) {
        return 0;
    }

    int cleared = 0;

    for (u8 i = 0; i < slot->poolCount; i++) {
        u8 bitIndex = (u8)(slot->maskBitBase + i);
        u8 localBit = 0;
        u16 *maskVar = GetDefeatedMaskVar(varsFlags, bitIndex, &localBit);

        if (maskVar != NULL && ((*maskVar & (u16)(1u << localBit)) != 0)) {
            cleared++;
        }
    }

    return cleared;
}

BOOL AlphaPokemon_IsRouteCleared(struct VarsFlags *varsFlags, u8 slotId)
{
    const AlphaPokemonSlot *slot = AlphaPokemon_GetSlot(slotId);
    if (varsFlags == NULL || slot == NULL || slot->poolCount == 0) {
        return FALSE;
    }

    return AlphaPokemon_GetRouteClearedCount(varsFlags, slotId) >= (int)slot->poolCount;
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
    sLastAlphaWinStatus = ALPHA_WIN_NONE;

    const AlphaPokemonSlot *slot = AlphaPokemon_GetSlot(slotId);
    const AlphaPokemonEntry *entry = AlphaPokemon_GetCurrentEntry(slotId);

    if (slot == NULL || entry == NULL) {
        return NULL;
    }

    u8 entryIndex = 0;
    if (entry >= slot->pool && entry < slot->pool + slot->poolCount) {
        entryIndex = (u8)(entry - slot->pool);
    }

    sActiveBattle.valid = TRUE;
    sActiveBattle.slotId = slotId;
    sActiveBattle.entryIndex = entryIndex;
    sActiveBattle.firstClear = varsFlags == NULL || VarsFlags_CheckFlag(varsFlags, slot->firstDefeatedFlag) == FALSE;
    sActiveBattle.entry = *entry;

    return entry;
}

void AlphaBattle_End(struct VarsFlags *varsFlags, int resultMask)
{
    sLastAlphaWinStatus = ALPHA_WIN_NONE;

    if (sActiveBattle.valid && varsFlags != NULL && resultMask == BATTLE_RESULT_WIN) {
        // Exactly a win: fleeing is BATTLE_RESULT_PLAYER_FLED (which carries the win bit),
        // and a draw carries both, so testing the bit would credit both of them.
        const AlphaPokemonSlot *slot = AlphaPokemon_GetSlot(sActiveBattle.slotId);

        if (slot != NULL) {
            VarsFlags_SetFlag(varsFlags, slot->firstDefeatedFlag);

            if (sActiveBattle.entryIndex < slot->poolCount) {
                u8 bitIndex = (u8)(slot->maskBitBase + sActiveBattle.entryIndex);
                u8 localBit = 0;
                u16 *maskVar = GetDefeatedMaskVar(varsFlags, bitIndex, &localBit);

                if (maskVar != NULL) {
                    u16 bitMask = (u16)(1u << localBit);
                    BOOL isNewUnique = ((*maskVar & bitMask) == 0) ? TRUE : FALSE;

                    *maskVar = (u16)(*maskVar | bitMask);

                    if (isNewUnique) {
                        if (AlphaPokemon_IsRouteCleared(varsFlags, sActiveBattle.slotId)) {
                            sLastAlphaWinStatus = ALPHA_WIN_ROUTE_COMPLETE;
                        } else {
                            sLastAlphaWinStatus = ALPHA_WIN_NEW_UNIQUE;
                        }
                    }
                }
            }
        }
    }

    sActiveBattle.valid = FALSE;
    sActiveBattle.entryIndex = 0;
    sActiveBattle.firstClear = FALSE;
}

int AlphaBattle_ConsumeLastWinStatus(void)
{
    int status = (int)sLastAlphaWinStatus;
    sLastAlphaWinStatus = ALPHA_WIN_NONE;
    return status;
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
