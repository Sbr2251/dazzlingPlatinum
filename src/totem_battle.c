#include "totem_battle.h"

#include "constants/battle.h"
#include "constants/pokemon.h"
#include "generated/items.h"
#include "generated/moves.h"
#include "generated/species.h"

#include "alpha_pokemon.h"
#include "battle/battle_context.h"
#include "battle/battle_system.h"

// The lone Totem's x offset from its doubles home: 192 (the wild single spot) against 216
#define TOTEM_ALONE_OFFSET_X (192 - 216)

static int sTotemHomeOffsetX;
static BOOL sHealthbarsHidden;

static const TotemEncounterConfig sTotemEncounterTable[TOTEM_ENCOUNTER_COUNT] = {
    [TOTEM_ENCOUNTER_HITMONLEE] = {
        .party = {
            {
                .species = SPECIES_HITMONLEE,
                .level = 18,
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_BRICK_BREAK, MOVE_ROCK_TOMB, MOVE_KNOCK_OFF, MOVE_ROLLING_KICK },
            },
            {
                .species = SPECIES_MEDITITE,
                .level = 16,
                .heldItem = ITEM_ORAN_BERRY,
                .moves = { MOVE_FORCE_PALM, MOVE_FAKE_OUT, MOVE_CONFUSION, MOVE_DETECT },
            },
            {
                .species = SPECIES_MACHOP,
                .level = 16,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_KARATE_CHOP, MOVE_ROCK_TOMB, MOVE_BULLET_PUNCH, MOVE_LOW_KICK },
            },
        },
    },
    [TOTEM_ENCOUNTER_VESPIQUEN] = {
        .party = {
            {
                .species = SPECIES_VESPIQUEN,
                .level = 25,
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_ATTACK_ORDER, MOVE_AIR_CUTTER, MOVE_DEFEND_ORDER, MOVE_HEAL_ORDER },
            },
            {
                .species = SPECIES_DUSTOX,
                .level = 22,
                .heldItem = ITEM_ORAN_BERRY,
                .moves = { MOVE_SILVER_WIND, MOVE_PSYBEAM, MOVE_PROTECT, MOVE_MOONLIGHT },
            },
            {
                .species = SPECIES_BEAUTIFLY,
                .level = 22,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_SILVER_WIND, MOVE_AIR_CUTTER, MOVE_STUN_SPORE, MOVE_MORNING_SUN },
            },
        },
    },
    [TOTEM_ENCOUNTER_SPIRITOMB] = {
        .party = {
            {
                .species = SPECIES_SPIRITOMB,
                .level = 40, // Arc 2 D14: 40 (end of Arc 2, after Fantina), allies 2 below
                .heldItem = ITEM_LEFTOVERS,
                .moves = { MOVE_SHADOW_BALL, MOVE_DARK_PULSE, MOVE_WILL_O_WISP, MOVE_SUCKER_PUNCH },
            },
            {
                .species = SPECIES_MISDREAVUS,
                .level = 38,
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_SHADOW_BALL, MOVE_POWER_GEM, MOVE_CONFUSE_RAY, MOVE_PAIN_SPLIT },
            },
            {
                .species = SPECIES_HAUNTER,
                .level = 38,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_SHADOW_BALL, MOVE_SLUDGE_BOMB, MOVE_THUNDERBOLT, MOVE_HYPNOSIS },
            },
        },
    },
    [TOTEM_ENCOUNTER_SKARMORY] = {
        .party = {
            {
                .species = SPECIES_SKARMORY,
                .level = 32, // Arc 2 D14: 32 (Maylene's ace is 31), allies 2 below
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_STEEL_WING, MOVE_DRILL_PECK, MOVE_NIGHT_SLASH, MOVE_ROOST },
            },
            {
                .species = SPECIES_GLIGAR,
                .level = 30,
                .heldItem = ITEM_ORAN_BERRY,
                .moves = { MOVE_EARTHQUAKE, MOVE_AERIAL_ACE, MOVE_X_SCISSOR, MOVE_KNOCK_OFF },
            },
            {
                .species = SPECIES_MAGNETON,
                .level = 30,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_THUNDERBOLT, MOVE_FLASH_CANNON, MOVE_THUNDER_WAVE, MOVE_SIGNAL_BEAM },
            },
        },
    },
    // Arc 2 2.18: the same Skarmory, still fed by the boost shard (the player left it in the frame)
    [TOTEM_ENCOUNTER_SKARMORY_BOOSTED] = {
        .party = {
            {
                .species = SPECIES_SKARMORY,
                .level = 32,
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_STEEL_WING, MOVE_DRILL_PECK, MOVE_NIGHT_SLASH, MOVE_ROOST },
            },
            {
                .species = SPECIES_GLIGAR,
                .level = 30,
                .heldItem = ITEM_ORAN_BERRY,
                .moves = { MOVE_EARTHQUAKE, MOVE_AERIAL_ACE, MOVE_X_SCISSOR, MOVE_KNOCK_OFF },
            },
            {
                .species = SPECIES_MAGNETON,
                .level = 30,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_THUNDERBOLT, MOVE_FLASH_CANNON, MOVE_THUNDER_WAVE, MOVE_SIGNAL_BEAM },
            },
        },
        .boosted = TRUE,
    },
    [TOTEM_ENCOUNTER_LAPRAS] = {
        .party = {
            {
                .species = SPECIES_LAPRAS,
                .level = 36,
                .heldItem = ITEM_LEFTOVERS,
                .moves = { MOVE_WATER_PULSE, MOVE_ICE_BEAM, MOVE_THUNDERBOLT, MOVE_BODY_SLAM },
            },
            {
                .species = SPECIES_MANTYKE,
                .level = 34,
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_WATER_PULSE, MOVE_AIR_SLASH, MOVE_ICY_WIND, MOVE_PROTECT },
            },
            {
                .species = SPECIES_SHELLOS,
                .level = 34,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_WATER_PULSE, MOVE_MUD_BOMB, MOVE_ANCIENT_POWER, MOVE_RECOVER },
            },
        },
    },
    [TOTEM_ENCOUNTER_AGGRON] = {
        .party = {
            {
                .species = SPECIES_AGGRON,
                .level = 42,
                .heldItem = ITEM_EXPERT_BELT,
                .moves = { MOVE_IRON_HEAD, MOVE_ROCK_SLIDE, MOVE_BRICK_BREAK, MOVE_AQUA_TAIL },
            },
            {
                .species = SPECIES_LAIRON,
                .level = 40,
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_IRON_HEAD, MOVE_ROCK_TOMB, MOVE_HEADBUTT, MOVE_PROTECT },
            },
            {
                .species = SPECIES_GRAVELER,
                .level = 40,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_ROCK_SLIDE, MOVE_EARTH_POWER, MOVE_BRICK_BREAK, MOVE_SUCKER_PUNCH },
            },
        },
    },
    [TOTEM_ENCOUNTER_MAMOSWINE] = {
        .party = {
            {
                .species = SPECIES_MAMOSWINE,
                .level = 44,
                .heldItem = ITEM_LUM_BERRY,
                .moves = { MOVE_ICE_FANG, MOVE_EARTHQUAKE, MOVE_ICE_SHARD, MOVE_ROCK_SLIDE },
            },
            {
                .species = SPECIES_SNOVER,
                .level = 42,
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_BLIZZARD, MOVE_ENERGY_BALL, MOVE_ICE_SHARD, MOVE_PROTECT },
            },
            {
                .species = SPECIES_SNEASEL,
                .level = 42,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_ICE_PUNCH, MOVE_NIGHT_SLASH, MOVE_FAKE_OUT, MOVE_BRICK_BREAK },
            },
        },
    },
    [TOTEM_ENCOUNTER_KINGDRA] = {
        .party = {
            {
                .species = SPECIES_KINGDRA,
                .level = 50,
                .heldItem = ITEM_LUM_BERRY,
                .moves = { MOVE_HYDRO_PUMP, MOVE_DRAGON_PULSE, MOVE_ICE_BEAM, MOVE_RAIN_DANCE },
            },
            {
                .species = SPECIES_SEADRA,
                .level = 48,
                .heldItem = ITEM_SITRUS_BERRY,
                .moves = { MOVE_BRINE, MOVE_DRAGON_PULSE, MOVE_ICY_WIND, MOVE_PROTECT },
            },
            {
                .species = SPECIES_LANTURN,
                .level = 48,
                .heldItem = ITEM_NONE,
                .moves = { MOVE_THUNDERBOLT, MOVE_WATER_PULSE, MOVE_ICE_BEAM, MOVE_THUNDER_WAVE },
            },
        },
    },
};

const TotemEncounterConfig *TotemBattle_GetEncounterConfig(u8 encounterID)
{
    if (encounterID >= TOTEM_ENCOUNTER_COUNT) {
        return NULL;
    }

    return &sTotemEncounterTable[encounterID];
}

BOOL TotemBattle_IsActive(BattleSystem *battleSys)
{
    return (BattleSystem_GetBattleStatusMask(battleSys) & BATTLE_STATUS_TOTEM) != 0;
}

BOOL TotemBattle_UsesSosLayout(BattleSystem *battleSys)
{
    return TotemBattle_IsActive(battleSys) || AlphaBattle_IsActive(battleSys);
}

BOOL TotemBattle_IsPermanentlyInactiveBattler(BattleSystem *battleSys, int battler)
{
    return TotemBattle_UsesSosLayout(battleSys) && battler == BATTLER_PLAYER_2;
}

BOOL TotemBattle_IsInactiveBattler(BattleSystem *battleSys, BattleContext *battleCtx, int battler)
{
    if (TotemBattle_IsPermanentlyInactiveBattler(battleSys, battler)) {
        return TRUE;
    }

    return TotemBattle_UsesSosLayout(battleSys)
        && battler == BATTLER_ENEMY_2
        && battleCtx->selectedPartySlot[battler] == MAX_PARTY_SIZE;
}

void TotemBattle_ResetLayout(BattleSystem *battleSys)
{
    sTotemHomeOffsetX = (battleSys != NULL && TotemBattle_UsesSosLayout(battleSys)) ? TOTEM_ALONE_OFFSET_X : 0;
    sHealthbarsHidden = FALSE;
}

int TotemBattle_HomeOffsetX(int battlerType)
{
    return battlerType == BATTLER_TYPE_ENEMY_SIDE_SLOT_1 ? sTotemHomeOffsetX : 0;
}

void TotemBattle_SetHomeOffsetX(int offset)
{
    sTotemHomeOffsetX = offset;
}

// Move animations aim at the lone Totem as if it were a wild single, so they land centre stage
void TotemBattle_AdjustAnimTypes(u8 *types)
{
    if (sTotemHomeOffsetX != 0 && types[BATTLER_ENEMY_1] == BATTLER_TYPE_ENEMY_SIDE_SLOT_1) {
        types[BATTLER_ENEMY_1] = BATTLER_TYPE_SOLO_ENEMY;
    }
}

void TotemBattle_HideHealthbars(BattleSystem *battleSys)
{
    sHealthbarsHidden = TRUE;
    BattleSystem_HideHealthboxes(battleSys);
}

void TotemBattle_ShowHealthbars(BattleSystem *battleSys)
{
    if (!sHealthbarsHidden) {
        return;
    }

    sHealthbarsHidden = FALSE;
    BattleSystem_ShowHealthboxes(battleSys);
}

BOOL TotemBattle_AreHealthbarsHidden(void)
{
    return sHealthbarsHidden;
}
