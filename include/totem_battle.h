#ifndef POKEPLATINUM_TOTEM_BATTLE_H
#define POKEPLATINUM_TOTEM_BATTLE_H

#include "constants/moves.h"
#include "constants/totem_battle.h"

#include "struct_decls/battle_system.h"

typedef struct BattleContext BattleContext;

typedef struct TotemPokemonConfig {
    u16 species;
    u8 level;
    u8 padding;
    u16 heldItem;
    u16 moves[LEARNED_MOVES_MAX];
} TotemPokemonConfig;

typedef struct TotemEncounterConfig {
    TotemPokemonConfig party[TOTEM_PARTY_SIZE];
    // TRUE: the Totem starts one stage higher in Attack and Defense than the aura alone gives
    // (BATTLE_STATUS_TOTEM_BOOSTED, read by subscript_totem_aura)
    BOOL boosted;
} TotemEncounterConfig;

const TotemEncounterConfig *TotemBattle_GetEncounterConfig(u8 encounterID);
BOOL TotemBattle_IsActive(BattleSystem *battleSys);
// TRUE for the shared 1v2 SOS layout (Totem or Alpha): one player battler against a boss that
// summons an ally. Gate layout, summoning, win and EXP rules on this, and gate anything that is
// really about Totems (the turn-1 aura and its stat boosts, Totem wording, no running) on
// TotemBattle_IsActive instead, so Alphas never pick those up.
BOOL TotemBattle_UsesSosLayout(BattleSystem *battleSys);
BOOL TotemBattle_IsPermanentlyInactiveBattler(BattleSystem *battleSys, int battler);
BOOL TotemBattle_IsInactiveBattler(BattleSystem *battleSys, BattleContext *battleCtx, int battler);

// While the Totem is alone it stands centre stage, where a wild single stands, and steps right
// to its doubles spot when it summons an ally. The offset is 0 outside SOS battles.
void TotemBattle_ResetLayout(BattleSystem *battleSys);
int TotemBattle_HomeOffsetX(int battlerType);
void TotemBattle_SetHomeOffsetX(int offset);
void TotemBattle_AdjustAnimTypes(u8 *types);

// The healthbars stay hidden from the Totem's aura flare until the first command menu, so the
// camera's push-in shows only the Totem powering up. Showing them all again waits until then.
void TotemBattle_HideHealthbars(BattleSystem *battleSys);
void TotemBattle_ShowHealthbars(BattleSystem *battleSys);
BOOL TotemBattle_AreHealthbarsHidden(void);

#endif // POKEPLATINUM_TOTEM_BATTLE_H
