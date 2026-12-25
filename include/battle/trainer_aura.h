#ifndef POKEPLATINUM_BATTLE_TRAINER_AURA_H
#define POKEPLATINUM_BATTLE_TRAINER_AURA_H

#include <nitro/types.h>

typedef struct SaveData SaveData;
typedef struct BattleSystem BattleSystem;
typedef struct BattleContext BattleContext;

typedef enum TrainerAuraID {
    TRAINER_AURA_NONE = 0,
    // Player-unlockable Arc 1 Auras (equipable anytime outside battle)
    TRAINER_AURA_FOLLOW_THROUGH = 1,  // Floaroma Meadow: +10% direct dmg vs foes < 100% HP
    TRAINER_AURA_HIVE_GUARD = 2,      // Vespiquen Totem: -10% incoming physical dmg
    TRAINER_AURA_FIRST_STRIKE = 3,    // Jubilife Quick Claw SQ: +15% positive-priority dmg
    TRAINER_AURA_LAST_BLOOM = 4,      // Veteran Alden (Floaroma): +20% dmg at <= 33% HP or last mon
    TRAINER_AURA_EMPATHY = 5,         // Canalave Ralts SQ: -10% incoming special dmg
    TRAINER_AURA_BREAKTHROUGH = 6,    // Canalave Alpha SQ: +15% dmg vs full-HP foes (ignores full-HP dmg reduction)
    // Boss-exclusive Signature Auras
    TRAINER_AURA_CANOPY = 7,          // Gardenia (Gym 2 & Haven 3F partner): -20% direct dmg taken at full HP
    TRAINER_AURA_DOUBLE_TIME = 8,     // Garius (Arc 1/2 Eterna): +10% positive-priority dmg
    TRAINER_AURA_TWIN_ASCENSION = 9,  // Garius (Arc 3): 2 Mega Evolutions per battle
    TRAINER_AURA_SOVEREIGN_VEIL = 10, // Champion Cynthia: entire team immune to Fairy-type moves
    TRAINER_AURA_PERFECT_ORDER = 11,  // Cyrus (Arc 2): +10% dmg while free of major status
    TRAINER_AURA_UNBROKEN_SPIRIT = 12,// Cyrus (Arc 3): +20% dmg while <= 50% HP or statused
    TRAINER_AURA_MAX
} TrainerAuraID;

typedef struct TrainerAuraDef {
    TrainerAuraID id;
    const char *name;
    const char *shortTag;
    const char *summary;
    const char *unlockSource;
    BOOL playerUnlockable;
    u8 tier;              // 0 = starter awakening, 1 = Hitmonlee Totem Tier I, 2 = Vespiquen Totem Tier II, 3+ = Arc 2-3
    s8 alphaSlot;         // ALPHA_SLOT_* required to unlock, or -1 for starter/boss
    u16 badgeColorRgb555;
} TrainerAuraDef;

const TrainerAuraDef *TrainerAura_GetDef(TrainerAuraID id);
BOOL TrainerAura_IsSystemAwakened(SaveData *saveData);
int TrainerAura_GetUnlockedTier(SaveData *saveData);
BOOL TrainerAura_IsTierUnlocked(SaveData *saveData, u8 tier);
BOOL TrainerAura_IsUnlocked(SaveData *saveData, TrainerAuraID id);
int TrainerAura_GetUnlockedCount(SaveData *saveData);
void TrainerAura_FormatUnlockProgress(SaveData *saveData, TrainerAuraID id, char *outBuf, int bufSize);
TrainerAuraID TrainerAura_GetEquipped(SaveData *saveData);
void TrainerAura_SetEquipped(SaveData *saveData, TrainerAuraID id);

TrainerAuraID TrainerAura_ResolveForTrainerID(int trainerID);
void TrainerAura_InitBattle(BattleSystem *battleSys, BattleContext *battleCtx);
TrainerAuraID TrainerAura_GetBattlerAura(const BattleContext *battleCtx, int battler);
BOOL TrainerAura_IsConditionActiveForBattler(BattleSystem *battleSys, const BattleContext *battleCtx, int battler);

int TrainerAura_ApplyDamageModifier(
    BattleSystem *battleSys,
    const BattleContext *battleCtx,
    int attacker,
    int defender,
    int moveNo,
    int moveType,
    int moveClass,
    int damage);

BOOL TrainerAura_BlocksMoveByImmunity(
    BattleSystem *battleSys,
    const BattleContext *battleCtx,
    int attacker,
    int defender,
    int moveNo,
    int effectiveMoveType);

int TrainerAura_GetMaxMegaCount(const BattleContext *battleCtx, int battler);

void TrainerAura_FormatMovePreviewNote(
    BattleSystem *battleSys,
    const BattleContext *battleCtx,
    int attacker,
    int defender,
    int moveNo,
    int effectiveMoveType,
    char *outBuf,
    int bufSize);

#endif // POKEPLATINUM_BATTLE_TRAINER_AURA_H
