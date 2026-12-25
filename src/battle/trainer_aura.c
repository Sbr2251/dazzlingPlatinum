#include "battle/trainer_aura.h"

#include <nitro.h>
#include <stdio.h>

#include "constants/battle.h"
#include "constants/moves.h"
#include "constants/pokemon.h"
#include "constants/savedata/vars_flags.h"
#include "constants/species.h"
#include "generated/trainers.h"

#include "struct_defs/battle_system.h"

#include "battle/battle_context.h"
#include "battle/battle_system.h"

#include "alpha_pokemon.h"
#include "move_table.h"
#include "party.h"
#include "pokemon.h"
#include "savedata.h"
#include "vars_flags.h"

static const TrainerAuraDef sTrainerAuraDefs[TRAINER_AURA_MAX] = {
    [TRAINER_AURA_NONE] = {
        .id = TRAINER_AURA_NONE,
        .name = "None",
        .shortTag = "",
        .summary = "No Trainer Aura is currently active.",
        .unlockSource = "",
        .playerUnlockable = FALSE,
        .tier = 0,
        .alphaSlot = -1,
        .badgeColorRgb555 = GX_RGB(16, 16, 18),
    },
    [TRAINER_AURA_FOLLOW_THROUGH] = {
        .id = TRAINER_AURA_FOLLOW_THROUGH,
        .name = "Follow Through",
        .shortTag = "FOLLOW",
        .summary = "Deals +10% direct damage against foes below full HP.",
        .unlockSource = "Floaroma Meadow",
        .playerUnlockable = TRUE,
        .tier = 0,
        .alphaSlot = -1,
        .badgeColorRgb555 = GX_RGB(30, 14, 6),
    },
    [TRAINER_AURA_HIVE_GUARD] = {
        .id = TRAINER_AURA_HIVE_GUARD,
        .name = "Hive Guard",
        .shortTag = "HIVE",
        .summary = "Reduces incoming physical damage taken by 10%.",
        .unlockSource = "Eterna Forest Alphas",
        .playerUnlockable = TRUE,
        .tier = 2,
        .alphaSlot = ALPHA_SLOT_ETERNA_FOREST,
        .badgeColorRgb555 = GX_RGB(29, 23, 5),
    },
    [TRAINER_AURA_FIRST_STRIKE] = {
        .id = TRAINER_AURA_FIRST_STRIKE,
        .name = "First Strike",
        .shortTag = "STRIKE",
        .summary = "Boosts damage of positive-priority moves by 15%.",
        .unlockSource = "Route 205 S. Alphas",
        .playerUnlockable = TRUE,
        .tier = 1,
        .alphaSlot = ALPHA_SLOT_ROUTE_205_SOUTH,
        .badgeColorRgb555 = GX_RGB(8, 26, 30),
    },
    [TRAINER_AURA_LAST_BLOOM] = {
        .id = TRAINER_AURA_LAST_BLOOM,
        .name = "Last Bloom",
        .shortTag = "BLOOM",
        .summary = "Boosts damage by 20% at 1/3 HP or less, or on your last Pokemon.",
        .unlockSource = "Floaroma Mdw Alphas",
        .playerUnlockable = TRUE,
        .tier = 2,
        .alphaSlot = ALPHA_SLOT_FLOAROMA_MEADOW,
        .badgeColorRgb555 = GX_RGB(29, 10, 18),
    },
    [TRAINER_AURA_EMPATHY] = {
        .id = TRAINER_AURA_EMPATHY,
        .name = "Empathy",
        .shortTag = "EMPATHY",
        .summary = "Reduces incoming special damage taken by 10%.",
        .unlockSource = "Route 202 Alphas",
        .playerUnlockable = TRUE,
        .tier = 1,
        .alphaSlot = ALPHA_SLOT_ROUTE_202,
        .badgeColorRgb555 = GX_RGB(20, 14, 30),
    },
    [TRAINER_AURA_BREAKTHROUGH] = {
        .id = TRAINER_AURA_BREAKTHROUGH,
        .name = "Breakthrough",
        .shortTag = "BREAK",
        .summary = "Deals +15% damage to full-HP foes and bypasses full-HP reductions.",
        .unlockSource = "Route 218 Alphas",
        .playerUnlockable = TRUE,
        .tier = 1,
        .alphaSlot = ALPHA_SLOT_ROUTE_218,
        .badgeColorRgb555 = GX_RGB(30, 8, 8),
    },
    [TRAINER_AURA_CANOPY] = {
        .id = TRAINER_AURA_CANOPY,
        .name = "Canopy",
        .shortTag = "CANOPY",
        .summary = "Reduces direct damage taken by 20% while at full HP.",
        .unlockSource = "Gym Leader Gardenia",
        .playerUnlockable = FALSE,
        .tier = 0,
        .alphaSlot = -1,
        .badgeColorRgb555 = GX_RGB(8, 25, 11),
    },
    [TRAINER_AURA_DOUBLE_TIME] = {
        .id = TRAINER_AURA_DOUBLE_TIME,
        .name = "Double Time",
        .shortTag = "DTIME",
        .summary = "Boosts damage of positive-priority moves by 10%.",
        .unlockSource = "Rival Garius",
        .playerUnlockable = FALSE,
        .tier = 0,
        .alphaSlot = -1,
        .badgeColorRgb555 = GX_RGB(30, 18, 4),
    },
    [TRAINER_AURA_TWIN_ASCENSION] = {
        .id = TRAINER_AURA_TWIN_ASCENSION,
        .name = "Twin Ascension",
        .shortTag = "2xMEGA",
        .summary = "Allows up to two Mega Evolutions in a single battle.",
        .unlockSource = "Rival Garius",
        .playerUnlockable = FALSE,
        .tier = 0,
        .alphaSlot = -1,
        .badgeColorRgb555 = GX_RGB(28, 8, 28),
    },
    [TRAINER_AURA_SOVEREIGN_VEIL] = {
        .id = TRAINER_AURA_SOVEREIGN_VEIL,
        .name = "Sovereign Veil",
        .shortTag = "VEIL",
        .summary = "Grants the entire team immunity to Fairy-type moves.",
        .unlockSource = "Champion Cynthia",
        .playerUnlockable = FALSE,
        .tier = 0,
        .alphaSlot = -1,
        .badgeColorRgb555 = GX_RGB(26, 22, 10),
    },
    [TRAINER_AURA_PERFECT_ORDER] = {
        .id = TRAINER_AURA_PERFECT_ORDER,
        .name = "Perfect Order",
        .shortTag = "ORDER",
        .summary = "Boosts damage by 10% while free of major status conditions.",
        .unlockSource = "Galactic Boss Cyrus",
        .playerUnlockable = FALSE,
        .tier = 0,
        .alphaSlot = -1,
        .badgeColorRgb555 = GX_RGB(10, 17, 29),
    },
    [TRAINER_AURA_UNBROKEN_SPIRIT] = {
        .id = TRAINER_AURA_UNBROKEN_SPIRIT,
        .name = "Unbroken Spirit",
        .shortTag = "SPIRIT",
        .summary = "Boosts damage by 20% while at half HP or less, or statused.",
        .unlockSource = "Galactic Boss Cyrus",
        .playerUnlockable = FALSE,
        .tier = 0,
        .alphaSlot = -1,
        .badgeColorRgb555 = GX_RGB(22, 7, 27),
    },
};

static int ScaleDamage(int damage, int num, int den)
{
    int scaled = (damage * num) / den;
    return (scaled < 1) ? 1 : scaled;
}

static int CountAliveMonsForTrainer(BattleSystem *battleSys, const BattleContext *battleCtx, int battler)
{
    Party *party = BattleSystem_GetParty(battleSys, battler);
    if (party == NULL) {
        return 0;
    }

    int count = Party_GetCurrentCount(party);
    int maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > MAX_BATTLERS) {
        maxBattlers = MAX_BATTLERS;
    }

    int alive = 0;

    for (int slot = 0; slot < count; slot++) {
        BOOL matchedActive = FALSE;

        for (int b = 0; b < maxBattlers; b++) {
            if (BattleSystem_GetParty(battleSys, b) == party
                && battleCtx->selectedPartySlot[b] == slot
                && battleCtx->battleMons[b].species != SPECIES_NONE) {
                if (battleCtx->battleMons[b].curHP > 0) {
                    alive++;
                }
                matchedActive = TRUE;
                break;
            }
        }

        if (!matchedActive) {
            Pokemon *mon = Party_GetPokemonBySlotIndex(party, slot);
            if (mon != NULL
                && Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL) != SPECIES_NONE
                && Pokemon_GetValue(mon, MON_DATA_IS_EGG, NULL) == FALSE
                && Pokemon_GetValue(mon, MON_DATA_HP, NULL) > 0) {
                alive++;
            }
        }
    }

    return alive;
}

static s8 GetMovePriority(const BattleContext *battleCtx, int moveNo)
{
    if (battleCtx == NULL || battleCtx->aiContext.moveTable == NULL) {
        return 0;
    }

    if (moveNo <= MOVE_NONE || moveNo >= MAX_MOVES) {
        return 0;
    }

    return battleCtx->aiContext.moveTable[moveNo].priority;
}

const TrainerAuraDef *TrainerAura_GetDef(TrainerAuraID id)
{
    if ((int)id < TRAINER_AURA_NONE || (int)id >= TRAINER_AURA_MAX) {
        return &sTrainerAuraDefs[TRAINER_AURA_NONE];
    }

    return &sTrainerAuraDefs[id];
}

BOOL TrainerAura_IsSystemAwakened(SaveData *saveData)
{
    if (saveData == NULL) {
        return FALSE;
    }

    VarsFlags *vf = SaveData_GetVarsFlags(saveData);
    if (vf == NULL) {
        return FALSE;
    }

    return VarsFlags_CheckFlag(vf, FLAG_ARC2_FLOAROMA_D);
}

int TrainerAura_GetUnlockedTier(SaveData *saveData)
{
    if (!TrainerAura_IsSystemAwakened(saveData)) {
        return 0;
    }

    VarsFlags *vf = SaveData_GetVarsFlags(saveData);
    if (vf == NULL) {
        return 0;
    }

    int tier = 0;
    if (VarsFlags_CheckFlag(vf, FLAG_TOTEM_HITMONLEE_DEFEATED)) {
        tier = 1;
    }
    if (VarsFlags_CheckFlag(vf, FLAG_TOTEM_VESPIQUEN_DEFEATED)) {
        tier = 2;
    }
    if (VarsFlags_CheckFlag(vf, FLAG_TOTEM_SKARMORY_DEFEATED)) {
        tier = 3;
    }

    return tier;
}

BOOL TrainerAura_IsTierUnlocked(SaveData *saveData, u8 tier)
{
    if (tier == 0) {
        return TrainerAura_IsSystemAwakened(saveData);
    }

    return TrainerAura_GetUnlockedTier(saveData) >= (int)tier;
}

BOOL TrainerAura_IsUnlocked(SaveData *saveData, TrainerAuraID id)
{
    const TrainerAuraDef *def = TrainerAura_GetDef(id);
    if (def == NULL || !def->playerUnlockable) {
        return FALSE;
    }

    if (!TrainerAura_IsTierUnlocked(saveData, def->tier)) {
        return FALSE;
    }

    if (def->alphaSlot < 0) {
        return TrainerAura_IsSystemAwakened(saveData);
    }

    VarsFlags *vf = SaveData_GetVarsFlags(saveData);
    if (vf == NULL) {
        return FALSE;
    }

    return AlphaPokemon_IsRouteCleared(vf, (u8)def->alphaSlot);
}

int TrainerAura_GetUnlockedCount(SaveData *saveData)
{
    if (!TrainerAura_IsSystemAwakened(saveData)) {
        return 0;
    }

    int count = 0;
    for (int id = TRAINER_AURA_FOLLOW_THROUGH; id < TRAINER_AURA_MAX; id++) {
        if (TrainerAura_IsUnlocked(saveData, (TrainerAuraID)id)) {
            count++;
        }
    }

    return count;
}

void TrainerAura_FormatUnlockProgress(SaveData *saveData, TrainerAuraID id, char *outBuf, int bufSize)
{
    if (outBuf == NULL || bufSize <= 0) {
        return;
    }

    outBuf[0] = '\0';

    const TrainerAuraDef *def = TrainerAura_GetDef(id);
    if (def == NULL || !def->playerUnlockable) {
        return;
    }

    if (TrainerAura_IsUnlocked(saveData, id)) {
        if (def->alphaSlot < 0) {
            snprintf(outBuf, (size_t)bufSize, "%s", def->unlockSource);
        } else {
            snprintf(outBuf, (size_t)bufSize, "Cleared: %s", def->unlockSource);
        }
        return;
    }

    if (!TrainerAura_IsTierUnlocked(saveData, def->tier)) {
        if (def->tier == 0) {
            snprintf(outBuf, (size_t)bufSize, "Awaken in %s", def->unlockSource);
        } else if (def->tier == 1) {
            snprintf(outBuf, (size_t)bufSize, "Calm Hitmonlee Totem (Tier I)");
        } else if (def->tier == 2) {
            snprintf(outBuf, (size_t)bufSize, "Calm Vespiquen Totem (Tier II)");
        } else {
            snprintf(outBuf, (size_t)bufSize, "Calm more Totems (Tier III+)");
        }
        return;
    }

    if (def->alphaSlot >= 0) {
        VarsFlags *vf = (saveData != NULL) ? SaveData_GetVarsFlags(saveData) : NULL;
        const AlphaPokemonSlot *slot = AlphaPokemon_GetSlot((u8)def->alphaSlot);
        int cleared = (vf != NULL) ? AlphaPokemon_GetRouteClearedCount(vf, (u8)def->alphaSlot) : 0;
        int total = (slot != NULL) ? (int)slot->poolCount : 0;
        snprintf(outBuf, (size_t)bufSize, "%s: %d/%d beaten", def->unlockSource, cleared, total);
        return;
    }

    snprintf(outBuf, (size_t)bufSize, "%s", def->unlockSource);
}

TrainerAuraID TrainerAura_GetEquipped(SaveData *saveData)
{
    if (!TrainerAura_IsSystemAwakened(saveData)) {
        return TRAINER_AURA_NONE;
    }

    VarsFlags *vf = SaveData_GetVarsFlags(saveData);
    if (vf == NULL) {
        return TRAINER_AURA_FOLLOW_THROUGH;
    }

    u16 *varPtr = VarsFlags_GetVarAddress(vf, VAR_TRAINER_AURA_EQUIPPED);
    if (varPtr == NULL) {
        return TRAINER_AURA_FOLLOW_THROUGH;
    }

    TrainerAuraID equipped = (TrainerAuraID)(*varPtr);
    if (equipped == TRAINER_AURA_NONE || !TrainerAura_IsUnlocked(saveData, equipped)) {
        *varPtr = (u16)TRAINER_AURA_FOLLOW_THROUGH;
        return TRAINER_AURA_FOLLOW_THROUGH;
    }

    return equipped;
}

void TrainerAura_SetEquipped(SaveData *saveData, TrainerAuraID id)
{
    if (saveData == NULL) {
        return;
    }

    if (id != TRAINER_AURA_NONE && !TrainerAura_IsUnlocked(saveData, id)) {
        return;
    }

    VarsFlags *vf = SaveData_GetVarsFlags(saveData);
    if (vf == NULL) {
        return;
    }

    u16 *varPtr = VarsFlags_GetVarAddress(vf, VAR_TRAINER_AURA_EQUIPPED);
    if (varPtr != NULL) {
        *varPtr = (u16)id;
    }
}

TrainerAuraID TrainerAura_ResolveForTrainerID(int trainerID)
{
    switch (trainerID) {
    case TRAINER_LEADER_GARDENIA:
    case TRAINER_LEADER_GARDENIA_REMATCH:
        return TRAINER_AURA_CANOPY;

    case TRAINER_GARIUS_ARC2_ETERNA_TURTWIG:
    case TRAINER_GARIUS_ARC2_ETERNA_CHIMCHAR:
    case TRAINER_GARIUS_ARC2_ETERNA_PIPLUP:
    case TRAINER_GARIUS_ARC2_HEARTHOME_TURTWIG:
    case TRAINER_GARIUS_ARC2_HEARTHOME_CHIMCHAR:
    case TRAINER_GARIUS_ARC2_HEARTHOME_PIPLUP:
        return TRAINER_AURA_DOUBLE_TIME;

    case TRAINER_CHAMPION_CYNTHIA:
    case TRAINER_CHAMPION_CYNTHIA_REMATCH:
        return TRAINER_AURA_SOVEREIGN_VEIL;

    // Canalave Cyrus (TRAINER_CYRUS_ARC2_1_*) and Windworks Kahn (TRAINER_DUMMY_064) stay Aura-free.
    case TRAINER_CYRUS_ARC2_2_TURTWIG:
    case TRAINER_CYRUS_ARC2_2_CHIMCHAR:
    case TRAINER_CYRUS_ARC2_2_PIPLUP:
    case TRAINER_CYRUS_ARC2_3_TURTWIG:
    case TRAINER_CYRUS_ARC2_3_CHIMCHAR:
    case TRAINER_CYRUS_ARC2_3_PIPLUP:
    case TRAINER_GALACTIC_BOSS_CYRUS_CELESTIC_TOWN_RUINS:
    case TRAINER_GALACTIC_BOSS_CYRUS_GALACTIC_HQ:
        return TRAINER_AURA_PERFECT_ORDER;

    case TRAINER_GALACTIC_BOSS_CYRUS_DISTORTION_WORLD:
        return TRAINER_AURA_UNBROKEN_SPIRIT;

    default:
        return TRAINER_AURA_NONE;
    }
}

void TrainerAura_InitBattle(BattleSystem *battleSys, BattleContext *battleCtx)
{
    if (battleSys == NULL || battleCtx == NULL) {
        return;
    }

    for (int i = 0; i < MAX_BATTLERS; i++) {
        battleCtx->trainerAura[i] = TRAINER_AURA_NONE;
        battleCtx->megaEvolutionCount[i] = 0;
    }

    u32 battleType = BattleSystem_GetBattleType(battleSys);
    BOOL hasAiPartner = ((battleType & BATTLE_TYPE_AI_PARTNER) == BATTLE_TYPE_AI_PARTNER);
    int maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > MAX_BATTLERS) {
        maxBattlers = MAX_BATTLERS;
    }

    SaveData *saveData = battleSys->saveData;
    if (saveData == NULL) {
        saveData = SaveData_Ptr();
    }

    for (int b = 0; b < maxBattlers; b++) {
        if (battleSys->battlers[b] == NULL) {
            continue;
        }

        u8 battlerType = BattleSystem_GetBattlerType(battleSys, b);
        if (battlerType == BATTLER_TYPE_SOLO_PLAYER
            || battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_1
            || (battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_2 && !hasAiPartner)) {
            battleCtx->trainerAura[b] = (u8)TrainerAura_GetEquipped(saveData);
        } else if ((battleType & BATTLE_TYPE_TRAINER)
            || (battlerType == BATTLER_TYPE_PLAYER_SIDE_SLOT_2 && hasAiPartner)) {
            int tid = Battler_GetTrainerID(battleSys, b);
            battleCtx->trainerAura[b] = (u8)TrainerAura_ResolveForTrainerID(tid);
        }
    }
}

TrainerAuraID TrainerAura_GetBattlerAura(const BattleContext *battleCtx, int battler)
{
    if (battleCtx == NULL || battler < 0 || battler >= MAX_BATTLERS) {
        return TRAINER_AURA_NONE;
    }

    TrainerAuraID aura = (TrainerAuraID)battleCtx->trainerAura[battler];
    if ((int)aura < TRAINER_AURA_NONE || (int)aura >= TRAINER_AURA_MAX) {
        return TRAINER_AURA_NONE;
    }

    return aura;
}

BOOL TrainerAura_IsConditionActiveForBattler(BattleSystem *battleSys, const BattleContext *battleCtx, int battler)
{
    if (battleSys == NULL || battleCtx == NULL || battler < 0 || battler >= MAX_BATTLERS) {
        return FALSE;
    }

    TrainerAuraID aura = TrainerAura_GetBattlerAura(battleCtx, battler);
    if (aura == TRAINER_AURA_NONE) {
        return FALSE;
    }

    const BattleMon *mon = &battleCtx->battleMons[battler];
    if (mon->species == SPECIES_NONE || mon->curHP <= 0 || mon->maxHP == 0) {
        return FALSE;
    }

    int maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > MAX_BATTLERS) {
        maxBattlers = MAX_BATTLERS;
    }

    switch (aura) {
    case TRAINER_AURA_CANOPY:
        return (u32)mon->curHP >= mon->maxHP;

    case TRAINER_AURA_FOLLOW_THROUGH: {
        u8 mySide = BattleSystem_GetBattlerSide(battleSys, battler);
        for (int b = 0; b < maxBattlers; b++) {
            if (BattleSystem_GetBattlerSide(battleSys, b) != mySide) {
                const BattleMon *opp = &battleCtx->battleMons[b];
                if (opp->species != SPECIES_NONE && opp->curHP > 0 && (u32)opp->curHP < opp->maxHP) {
                    return TRUE;
                }
            }
        }
        return FALSE;
    }

    case TRAINER_AURA_BREAKTHROUGH: {
        u8 mySide = BattleSystem_GetBattlerSide(battleSys, battler);
        for (int b = 0; b < maxBattlers; b++) {
            if (BattleSystem_GetBattlerSide(battleSys, b) != mySide) {
                const BattleMon *opp = &battleCtx->battleMons[b];
                if (opp->species != SPECIES_NONE && opp->curHP > 0 && opp->maxHP > 0 && (u32)opp->curHP >= opp->maxHP) {
                    return TRUE;
                }
            }
        }
        return FALSE;
    }

    case TRAINER_AURA_LAST_BLOOM:
        if ((u32)mon->curHP * 3 <= mon->maxHP) {
            return TRUE;
        }
        return CountAliveMonsForTrainer(battleSys, battleCtx, battler) == 1;

    case TRAINER_AURA_PERFECT_ORDER:
        return mon->status == MON_CONDITION_NONE;

    case TRAINER_AURA_UNBROKEN_SPIRIT:
        return ((u32)mon->curHP * 2 <= mon->maxHP) || (mon->status != MON_CONDITION_NONE);

    case TRAINER_AURA_HIVE_GUARD:
    case TRAINER_AURA_EMPATHY:
    case TRAINER_AURA_FIRST_STRIKE:
    case TRAINER_AURA_DOUBLE_TIME:
    case TRAINER_AURA_SOVEREIGN_VEIL:
    case TRAINER_AURA_TWIN_ASCENSION:
        return TRUE;

    default:
        return FALSE;
    }
}

int TrainerAura_ApplyDamageModifier(
    BattleSystem *battleSys,
    const BattleContext *battleCtx,
    int attacker,
    int defender,
    int moveNo,
    int moveType,
    int moveClass,
    int damage)
{
    (void)moveType;

    if (damage <= 0 || battleSys == NULL || battleCtx == NULL) {
        return damage;
    }

    if (attacker < 0 || attacker >= MAX_BATTLERS || defender < 0 || defender >= MAX_BATTLERS) {
        return damage;
    }

    TrainerAuraID atkAura = TrainerAura_GetBattlerAura(battleCtx, attacker);
    TrainerAuraID defAura = TrainerAura_GetBattlerAura(battleCtx, defender);
    const BattleMon *atkMon = &battleCtx->battleMons[attacker];
    const BattleMon *defMon = &battleCtx->battleMons[defender];
    s8 priority = GetMovePriority(battleCtx, moveNo);
    BOOL ignoreFullHpReduction = FALSE;

    switch (atkAura) {
    case TRAINER_AURA_FOLLOW_THROUGH:
        if (defMon->maxHP > 0 && defMon->curHP > 0 && (u32)defMon->curHP < defMon->maxHP) {
            damage = ScaleDamage(damage, 110, 100);
        }
        break;

    case TRAINER_AURA_FIRST_STRIKE:
        if (priority > 0) {
            damage = ScaleDamage(damage, 115, 100);
        }
        break;

    case TRAINER_AURA_DOUBLE_TIME:
        if (priority > 0) {
            damage = ScaleDamage(damage, 110, 100);
        }
        break;

    case TRAINER_AURA_LAST_BLOOM:
        if ((atkMon->maxHP > 0 && atkMon->curHP > 0 && (u32)atkMon->curHP * 3 <= atkMon->maxHP)
            || CountAliveMonsForTrainer(battleSys, battleCtx, attacker) == 1) {
            damage = ScaleDamage(damage, 120, 100);
        }
        break;

    case TRAINER_AURA_BREAKTHROUGH:
        if (defMon->maxHP > 0 && defMon->curHP > 0 && (u32)defMon->curHP >= defMon->maxHP) {
            damage = ScaleDamage(damage, 115, 100);
            ignoreFullHpReduction = TRUE;
        }
        break;

    case TRAINER_AURA_PERFECT_ORDER:
        if (atkMon->status == MON_CONDITION_NONE) {
            damage = ScaleDamage(damage, 110, 100);
        }
        break;

    case TRAINER_AURA_UNBROKEN_SPIRIT:
        if ((atkMon->maxHP > 0 && atkMon->curHP > 0 && (u32)atkMon->curHP * 2 <= atkMon->maxHP)
            || (atkMon->status != MON_CONDITION_NONE)) {
            damage = ScaleDamage(damage, 120, 100);
        }
        break;

    default:
        break;
    }

    switch (defAura) {
    case TRAINER_AURA_CANOPY:
        if (!ignoreFullHpReduction
            && defMon->maxHP > 0
            && defMon->curHP > 0
            && (u32)defMon->curHP >= defMon->maxHP) {
            damage = ScaleDamage(damage, 80, 100);
        }
        break;

    case TRAINER_AURA_HIVE_GUARD:
        if (moveClass == CLASS_PHYSICAL) {
            damage = ScaleDamage(damage, 90, 100);
        }
        break;

    case TRAINER_AURA_EMPATHY:
        if (moveClass == CLASS_SPECIAL) {
            damage = ScaleDamage(damage, 90, 100);
        }
        break;

    default:
        break;
    }

    return damage;
}

BOOL TrainerAura_BlocksMoveByImmunity(
    BattleSystem *battleSys,
    const BattleContext *battleCtx,
    int attacker,
    int defender,
    int moveNo,
    int effectiveMoveType)
{
    (void)battleSys;
    (void)moveNo;

    if (battleCtx == NULL || attacker < 0 || attacker >= MAX_BATTLERS || defender < 0 || defender >= MAX_BATTLERS) {
        return FALSE;
    }

    if (attacker == defender) {
        return FALSE;
    }

    if (TrainerAura_GetBattlerAura(battleCtx, defender) == TRAINER_AURA_SOVEREIGN_VEIL
        && effectiveMoveType == TYPE_FAIRY) {
        return TRUE;
    }

    return FALSE;
}

int TrainerAura_GetMaxMegaCount(const BattleContext *battleCtx, int battler)
{
    if (TrainerAura_GetBattlerAura(battleCtx, battler) == TRAINER_AURA_TWIN_ASCENSION) {
        return 2;
    }

    return 1;
}

void TrainerAura_FormatMovePreviewNote(
    BattleSystem *battleSys,
    const BattleContext *battleCtx,
    int attacker,
    int defender,
    int moveNo,
    int effectiveMoveType,
    char *outBuf,
    int bufSize)
{
    if (outBuf == NULL || bufSize <= 0) {
        return;
    }

    outBuf[0] = '\0';

    if (battleSys == NULL || battleCtx == NULL
        || attacker < 0 || attacker >= MAX_BATTLERS
        || defender < 0 || defender >= MAX_BATTLERS
        || moveNo <= MOVE_NONE || moveNo >= MAX_MOVES) {
        return;
    }

    if (TrainerAura_BlocksMoveByImmunity(battleSys, battleCtx, attacker, defender, moveNo, effectiveMoveType)) {
        snprintf(outBuf, (size_t)bufSize, "IMMUNE: Sovereign Veil");
        return;
    }

    if (battleCtx->aiContext.moveTable == NULL) {
        return;
    }

    u8 moveClass = battleCtx->aiContext.moveTable[moveNo].class;
    if (moveClass == CLASS_STATUS) {
        return;
    }

    TrainerAuraID atkAura = TrainerAura_GetBattlerAura(battleCtx, attacker);
    TrainerAuraID defAura = TrainerAura_GetBattlerAura(battleCtx, defender);
    const BattleMon *atkMon = &battleCtx->battleMons[attacker];
    const BattleMon *defMon = &battleCtx->battleMons[defender];
    s8 priority = GetMovePriority(battleCtx, moveNo);
    BOOL ignoreFullHpReduction = FALSE;

    const char *atkNote = NULL;
    const char *defNote = NULL;

    switch (atkAura) {
    case TRAINER_AURA_FOLLOW_THROUGH:
        if (defMon->maxHP > 0 && defMon->curHP > 0 && (u32)defMon->curHP < defMon->maxHP) {
            atkNote = "Follow Through +10%";
        }
        break;

    case TRAINER_AURA_FIRST_STRIKE:
        if (priority > 0) {
            atkNote = "First Strike +15%";
        }
        break;

    case TRAINER_AURA_DOUBLE_TIME:
        if (priority > 0) {
            atkNote = "Double Time +10%";
        }
        break;

    case TRAINER_AURA_LAST_BLOOM:
        if ((atkMon->maxHP > 0 && atkMon->curHP > 0 && (u32)atkMon->curHP * 3 <= atkMon->maxHP)
            || CountAliveMonsForTrainer(battleSys, battleCtx, attacker) == 1) {
            atkNote = "Last Bloom +20%";
        }
        break;

    case TRAINER_AURA_BREAKTHROUGH:
        if (defMon->maxHP > 0 && defMon->curHP > 0 && (u32)defMon->curHP >= defMon->maxHP) {
            atkNote = "Breakthrough +15%";
            ignoreFullHpReduction = TRUE;
        }
        break;

    case TRAINER_AURA_PERFECT_ORDER:
        if (atkMon->status == MON_CONDITION_NONE) {
            atkNote = "Perfect Order +10%";
        }
        break;

    case TRAINER_AURA_UNBROKEN_SPIRIT:
        if ((atkMon->maxHP > 0 && atkMon->curHP > 0 && (u32)atkMon->curHP * 2 <= atkMon->maxHP)
            || (atkMon->status != MON_CONDITION_NONE)) {
            atkNote = "Unbroken Spirit +20%";
        }
        break;

    default:
        break;
    }

    switch (defAura) {
    case TRAINER_AURA_CANOPY:
        if (!ignoreFullHpReduction
            && defMon->maxHP > 0
            && defMon->curHP > 0
            && (u32)defMon->curHP >= defMon->maxHP) {
            defNote = "Canopy -20%";
        }
        break;

    case TRAINER_AURA_HIVE_GUARD:
        if (moveClass == CLASS_PHYSICAL) {
            defNote = "Hive Guard -10%";
        }
        break;

    case TRAINER_AURA_EMPATHY:
        if (moveClass == CLASS_SPECIAL) {
            defNote = "Empathy -10%";
        }
        break;

    default:
        break;
    }

    if (atkNote != NULL && defNote != NULL) {
        snprintf(outBuf, (size_t)bufSize, "%s / %s", atkNote, defNote);
    } else if (atkNote != NULL) {
        snprintf(outBuf, (size_t)bufSize, "%s", atkNote);
    } else if (defNote != NULL) {
        snprintf(outBuf, (size_t)bufSize, "%s", defNote);
    }
}
