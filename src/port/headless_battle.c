// start_battle for the headless protocol: builds a battle directly from a
// JSON battle spec (docs/battle_engine.md), from any field state.
// The player's party/bag are set from the spec for the battle, then the real ones are
// restored when it ends (no blackout on a loss), then a custom FieldBattleDTO is
// handed to Encounter_NewHeadlessBattle, i.e. the normal encounter/battle
// code path used by wild/trainer battles.
// That path (FieldTask_Encounter) only restarts the field map after a win: on a
// loss a story trainer script blacks out and warps, which loads a map. A lost spec
// battle has no such script, so this task restarts the map and fades in itself.
#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "generated/pokemon_data_params.h"
#include "headless_names.h"

#include "port/debug_field.h"
#include "port/headless_battle.h"

#include "config/battle_stage.h"
#include "constants/battle.h"
#include "constants/heap.h"
#include "generated/items.h"
#include "generated/moves.h"

#include "field/field_system.h"
#include "field/field_system_sub2_t.h"
#include "overlay005/map_name_popup.h"

#include "bag.h"
#include "encounter.h"
#include "field_battle_data_transfer.h"
#include "field_task.h"
#include "field_transition.h"
#include "game_options.h"
#include "heap.h"
#include "map_object.h"
#include "math_util.h"
#include "narc.h"
#include "party.h"
#include "rtc.h"
#include "pokemon.h"
#include "savedata.h"
#include "trainer_data.h"
#include "trainer_info.h"
#include "battle/battle_events.h"
#include "save_player.h"
#include "unk_020528D0.h"

// ------------------------------------------------------------ tiny JSON
static const char *FindKey(const char *s, const char *e, const char *key) {
    char pat[64]; snprintf(pat, sizeof(pat), "\"%s\"", key);
    size_t kl = strlen(pat);
    for (const char *p = s; p + kl <= e; p++) {
        if (strncmp(p, pat, kl) == 0) {
            const char *c = strchr(p + kl, ':');
            if (c && c < e) return c + 1;
        }
    }
    return NULL;
}
static int JsonStr(const char *s, const char *e, const char *key, char *out, size_t cap) {
    const char *p = FindKey(s, e, key); if (!p) return 0;
    while (p < e && (*p == ' ' || *p == '\t')) p++;
    if (p >= e || *p != '"') return 0;
    const char *q = p + 1; while (q < e && *q != '"') q++;
    size_t n = (size_t)(q - (p + 1)); if (n >= cap) n = cap - 1;
    memcpy(out, p + 1, n); out[n] = 0; return 1;
}
static int JsonLong(const char *s, const char *e, const char *key, long *out) {
    const char *p = FindKey(s, e, key); if (!p) return 0;
    *out = strtol(p, NULL, 10); return 1;
}
static int JsonBool(const char *s, const char *e, const char *key, int *out) {
    const char *p = FindKey(s, e, key); if (!p) return 0;
    while (p < e && (*p == ' ')) p++;
    *out = (p + 4 <= e && strncmp(p, "true", 4) == 0); return 1;
}
// nth string in the array at key; returns 1 if present.
static int JsonArrStr(const char *s, const char *e, const char *key, int idx, char *out, size_t cap) {
    const char *p = FindKey(s, e, key); if (!p) return 0;
    p = strchr(p, '['); if (!p || p >= e) return 0;
    for (int i = 0;; i++) {
        const char *q = p; while (q < e && *q != '"' && *q != ']') q++;
        if (q >= e || *q == ']') return 0;
        const char *r = q + 1; while (r < e && *r != '"') r++;
        if (i == idx) { size_t n = (size_t)(r - (q + 1)); if (n >= cap) n = cap - 1; memcpy(out, q + 1, n); out[n] = 0; return 1; }
        p = r + 1;
    }
}
static int JsonArrLong(const char *s, const char *e, const char *key, int idx, long *out) {
    const char *p = FindKey(s, e, key); if (!p) return 0;
    p = strchr(p, '['); if (!p || p >= e) return 0;
    for (int i = 0; i <= idx; i++) {
        while (p < e && (*p == ' ' || *p == ',' || *p == '[')) p++;
        if (p >= e || *p == ']') return 0;
        char *end = NULL; long v = strtol(p, &end, 10); if (end == p) return 0;
        if (i == idx) { *out = v; return 1; }
        p = end;
    }
    return 0;
}
static const HeadlessName *Lookup(const HeadlessName *t, int c, const char *name, const char *prefix) {
    const HeadlessName *r = Headless_Lookup(t, c, name);
    if (r) return r;
    if (strncmp(name, prefix, strlen(prefix)) != 0) {
        char buf[160]; snprintf(buf, sizeof(buf), "%s%s", prefix, name);
        return Headless_Lookup(t, c, buf);
    }
    return NULL;
}

// ------------------------------------------------------------ mon build
typedef struct { char text[65536]; } SpecBuf;

static Pokemon *BuildMon(const char *s, const char *e, FieldSystem *fsys) {
    char name[96];
    if (!JsonStr(s, e, "species", name, sizeof(name))) return NULL;
    const HeadlessName *sp = Lookup(kHeadlessSpecies, kHeadlessSpeciesCount, name, "SPECIES_");
    if (!sp) { fprintf(stderr, "start_battle: unknown species %s\n", name); return NULL; }
    long level = 50; JsonLong(s, e, "level", &level);
    int isShiny = 0; JsonBool(s, e, "shiny", &isShiny);
    int targetNature = -1;
    if (JsonStr(s, e, "nature", name, sizeof(name))) {
        const HeadlessName *nat = Lookup(kHeadlessNatures, kHeadlessNaturesCount, name, "NATURE_");
        if (nat) targetNature = nat->id;
    }
    BOOL usePers = FALSE;
    u32 pers = 0;
    int otidSrc = OTID_NOT_SET;
    u32 otid = 0;
    if (isShiny) {
        otid = TrainerInfo_ID(SaveData_GetTrainerInfo(fsys->saveData));
        otidSrc = OTID_SET;
        u16 tidXor = (u16)((otid & 0xFFFF) ^ (otid >> 16));
        u16 pidLo = 0;
        if (targetNature >= 0) {
            for (u16 cand = 0; cand < 100; cand++) {
                u32 p = ((u32)(tidXor ^ cand) << 16) | cand;
                if ((int)(p % 25) == targetNature) { pidLo = cand; break; }
            }
        }
        pers = ((u32)(tidXor ^ pidLo) << 16) | pidLo;
        usePers = TRUE;
    } else if (targetNature >= 0) {
        pers = (u32)targetNature;
        usePers = TRUE;
    }
    Pokemon *mon = Pokemon_New(HEAP_ID_FIELD3);
    Pokemon_Init(mon);
    Pokemon_InitWith(mon, sp->id, (int)level, INIT_IVS_RANDOM, usePers, pers, otidSrc, otid);
    Pokemon_SetCatchData(mon, SaveData_GetTrainerInfo(fsys->saveData), ITEM_POKE_BALL, 0, TERRAIN_MAX, HEAP_ID_FIELD3);
    long v;
    // IVs / EVs as [hp,atk,def,speed,spatk,spdef]
    static const int ivIds[6] = { MON_DATA_HP_IV, MON_DATA_ATK_IV, MON_DATA_DEF_IV, MON_DATA_SPEED_IV, MON_DATA_SPATK_IV, MON_DATA_SPDEF_IV };
    static const int evIds[6] = { MON_DATA_HP_EV, MON_DATA_ATK_EV, MON_DATA_DEF_EV, MON_DATA_SPEED_EV, MON_DATA_SPATK_EV, MON_DATA_SPDEF_EV };
    for (int i = 0; i < 6; i++) {
        if (JsonArrLong(s, e, "ivs", i, &v)) { u32 x = (u32)v; Pokemon_SetValue(mon, ivIds[i], &x); }
        if (JsonArrLong(s, e, "evs", i, &v)) { u32 x = (u32)v; Pokemon_SetValue(mon, evIds[i], &x); }
    }
    if (JsonStr(s, e, "ability", name, sizeof(name))) {
        const HeadlessName *ab = Lookup(kHeadlessAbilities, kHeadlessAbilitiesCount, name, "ABILITY_");
        if (ab) { u32 x = (u32)ab->id; Pokemon_SetValue(mon, MON_DATA_ABILITY, &x); }
    }
    if (JsonStr(s, e, "held_item", name, sizeof(name))) {
        const HeadlessName *it = Lookup(kHeadlessItems, kHeadlessItemsCount, name, "ITEM_");
        if (it) { u32 x = (u32)it->id; Pokemon_SetValue(mon, MON_DATA_HELD_ITEM, &x); }
    }
    if (JsonLong(s, e, "form", &v)) { u32 x = (u32)v; Pokemon_SetValue(mon, MON_DATA_FORM, &x); }
    if (FindKey(s, e, "moves")) {
        for (int i = 0; i < 4; i++) {
            if (JsonArrStr(s, e, "moves", i, name, sizeof(name))) {
                const HeadlessName *mv = Lookup(kHeadlessMoves, kHeadlessMovesCount, name, "MOVE_");
                if (mv) Pokemon_ResetMoveSlot(mon, (u16)mv->id, (u8)i);
            } else {
                // The spec's move list is the whole moveset: clear default
                // learnset moves in unlisted slots or the AI uses them.
                Pokemon_ResetMoveSlot(mon, MOVE_NONE, (u8)i);
            }
        }
    }
    Pokemon_CalcLevelAndStats(mon);
    { u32 hp = Pokemon_GetValue(mon, MON_DATA_MAX_HP, NULL); Pokemon_SetValue(mon, MON_DATA_HP, &hp); }
    return mon;
}

// Iterate objects in the array at key, calling fn for each object slice.
static int ForEachMon(const char *s, const char *e, const char *key, FieldSystem *fsys, Party *party) {
    const char *p = FindKey(s, e, key); if (!p) return 0;
    p = strchr(p, '['); if (!p) return 0;
    int count = 0;
    while (p < e) {
        while (p < e && *p != '{' && *p != ']') p++;
        if (p >= e || *p == ']') break;
        const char *q = p; int depth = 0;
        do { if (*q == '{') depth++; else if (*q == '}') depth--; q++; } while (q < e && depth > 0);
        Pokemon *mon = BuildMon(p, q, fsys);
        if (mon) { Party_AddPokemon(party, mon); Heap_Free(mon); count++; }
        p = q;
    }
    return count;
}

// ------------------------------------------------------------ validation
// Everything a spec needs is checked here, before the task exists, so a bad
// spec can't touch the live party, the bag, the LCRNG or the battle seed
// override. The battle itself asserts on an empty slot, and Battle Lab runs
// on the owner's own save, so "reject it with a message" is the only safe
// answer to an incomplete double.

static int SpecEligibleCount(const char *s, const char *e, const char *key) {
    const char *p = FindKey(s, e, key); if (!p) return 0;
    p = strchr(p, '['); if (!p || p >= e) return 0;
    int count = 0;
    while (p < e) {
        while (p < e && *p != '{' && *p != ']') p++;
        if (p >= e || *p == ']') break;
        const char *q = p; int depth = 0;
        do { if (*q == '{') depth++; else if (*q == '}') depth--; q++; } while (q < e && depth > 0);
        char name[96];
        const HeadlessName *sp = JsonStr(p, q, "species", name, sizeof(name))
            ? Lookup(kHeadlessSpecies, kHeadlessSpeciesCount, name, "SPECIES_") : NULL;
        // BuildMon drops an unknown species, and an egg can't battle.
        if (sp && sp->id != 0 && strcmp(sp->name, "SPECIES_EGG") && strcmp(sp->name, "SPECIES_BAD_EGG")) count++;
        p = q;
    }
    return count > MAX_PARTY_SIZE ? MAX_PARTY_SIZE : count;
}

static int SpecPartyCount(const char *s, const char *e, const char *key, const char *alias) {
    int count = SpecEligibleCount(s, e, key);
    return count ? count : SpecEligibleCount(s, e, alias);
}

typedef struct {
    char type[32];
    u32 battleType;      // final type, trainer record included
    int totem;
    int trainerIDs[4];   // by battler, 0 where the shape reads no record
    int slotParty[4];    // DTO party that owns each battler slot, -1 inactive
    int partyCount[4];   // eligible mons each DTO party will really hold
    const char *partyName[4];
    int realParties;     // trainer parties stay real instead of coming from the spec
    int partnerWild;
} ResolvedSpec;

// Work out the battle the game will really run, once. The checker and the
// launch both use this result, because the names in a spec aren't enough: a
// trainer record can turn a plain trainer battle into a double, a redundant
// double flag changes nothing, and only battle_main.c's branches say which
// party owns each slot. Returns NULL, or one clear message.
static const char *ResolveSpec(const char *s, ResolvedSpec *out, char *message, size_t cap) {
    const char *e = s + strlen(s);
    memset(out, 0, sizeof(*out));
    strcpy(out->type, "wild"); JsonStr(s, e, "battle_type", out->type, sizeof(out->type));
    const char *type = out->type;
    int b = 0;
    int wild = !strcmp(type, "wild"), trainer = !strcmp(type, "trainer");
    int dblName = !strcmp(type, "double"), totemName = !strcmp(type, "totem");
    int trainerDouble = !strcmp(type, "trainer_double"), tag = !strcmp(type, "tag");
    int partner = !strcmp(type, "partner"), partnerTrainer = !strcmp(type, "partner_trainer");
    if (!wild && !trainer && !dblName && !totemName && !trainerDouble && !tag && !partner && !partnerTrainer) {
        snprintf(message, cap, "start_battle: unknown battle_type %s", type); return message;
    }
    out->totem = totemName || (JsonBool(s, e, "totem", &b) && b);
    int dbl = dblName || (JsonBool(s, e, "double", &b) && b);
    if (out->totem && !wild && !dblName && !totemName) {
        snprintf(message, cap, "start_battle: totem has no meaning with %s", type); return message;
    }
    // Which records the shape reads. Singles keep their documented default.
    long ids[3] = {0, 0, 0}; int present[3];
    const char *names[3] = {"trainer_id", "trainer_id2", "partner_id"};
    for (int i = 0; i < 3; i++) present[i] = JsonLong(s, e, names[i], &ids[i]);
    int reads[3] = {trainer || trainerDouble || tag || partnerTrainer,
                    tag || partnerTrainer, partner || partnerTrainer};
    int records = (int)NARC_GetMemberCountByIndexPair(NARC_INDEX_POKETOOL__TRAINER__TRDATA);
    for (int i = 0; i < 3; i++) {
        if (!reads[i]) continue;
        if (!present[i] && !(trainer && i == 0)) {
            snprintf(message, cap, "start_battle: %s needs %s", type, names[i]); return message;
        }
        if (!present[i]) ids[i] = 1;
        if (ids[i] < 1 || (records && ids[i] >= records)) {
            snprintf(message, cap, "start_battle: %s %ld isn't a trainer record (1-%d)",
                     names[i], ids[i], records - 1); return message;
        }
    }
    if (reads[0]) out->trainerIDs[BATTLER_ENEMY_1] = (int)ids[0];
    if (trainerDouble) out->trainerIDs[BATTLER_ENEMY_2] = (int)ids[0];
    if (reads[1]) out->trainerIDs[BATTLER_ENEMY_2] = (int)ids[1];
    if (reads[2]) out->trainerIDs[BATTLER_PLAYER_2] = (int)ids[2];

    // The launch type, then Trainer_Encounter's own addition: it ORs in the
    // battle type of the last record it reads, in battler order.
    out->battleType = trainer ? BATTLE_TYPE_TRAINER : BATTLE_TYPE_WILD_MON;
    if (dbl || out->totem) out->battleType |= BATTLE_TYPE_DOUBLES;
    if (trainerDouble) out->battleType = BATTLE_TYPE_TRAINER_DOUBLES;
    if (tag) out->battleType = BATTLE_TYPE_TAG_DOUBLES;
    if (partner) out->battleType = BATTLE_TYPE_AI_PARTNER;
    if (partnerTrainer) out->battleType = BATTLE_TYPE_TRAINER_WITH_AI_PARTNER;
    int last = 0;
    for (int i = 0; i < 4; i++) if (out->trainerIDs[i]) last = out->trainerIDs[i];
    if (last) out->battleType |= Trainer_LoadParam(last, TRDATA_BATTLE_TYPE);

    out->realParties = trainerDouble || tag || partnerTrainer;
    out->partnerWild = partner;
    out->partyCount[0] = SpecPartyCount(s, e, "player", "player_party");
    out->partyName[0] = "player";
    out->partyCount[1] = SpecPartyCount(s, e, "opponent", "opponent_party");
    out->partyName[1] = "opponent";
    out->partyCount[3] = SpecEligibleCount(s, e, "opponent2");
    out->partyName[3] = "opponent2";
    out->partyName[2] = "partner_id";
    for (int i = 1; i < 4; i++) {
        if (out->trainerIDs[i] && (out->realParties || i == BATTLER_PLAYER_2)) {
            out->partyCount[i] = (int)Trainer_LoadParam(out->trainerIDs[i], TRDATA_PARTY_SIZE);
            out->partyName[i] = i == BATTLER_PLAYER_2 ? "partner_id"
                : i == BATTLER_ENEMY_2 && !trainerDouble ? "trainer_id2" : "trainer_id";
        }
    }

    // battle_main.c's branches, in its order.
    for (int i = 0; i < 4; i++) out->slotParty[i] = -1;
    if (out->battleType & BATTLE_TYPE_TAG) {
        out->slotParty[0] = 0; out->slotParty[1] = 1; out->slotParty[2] = 0; out->slotParty[3] = 3;
    } else if (out->battleType & BATTLE_TYPE_2vs2) {
        for (int i = 0; i < 4; i++) out->slotParty[i] = i;
    } else if (out->battleType & BATTLE_TYPE_DOUBLES) {
        for (int i = 0; i < 4; i++) out->slotParty[i] = i & 1;
        if (out->totem) out->slotParty[BATTLER_PLAYER_2] = -1;
    } else {
        out->slotParty[0] = 0; out->slotParty[1] = 1;
    }
    int need[4] = {0, 0, 0, 0};
    for (int i = 0; i < 4; i++) if (out->slotParty[i] >= 0) need[out->slotParty[i]]++;
    for (int i = 0; i < 4; i++) {
        if (out->partyCount[i] < need[i]) {
            snprintf(message, cap, "start_battle: %s needs %d eligible %s mons, and it has %d",
                     type, need[i], out->partyName[i], out->partyCount[i]);
            return message;
        }
    }
    return NULL;
}

// ------------------------------------------------------------ task
typedef struct {
    int state;
    int result;
    FieldBattleDTO *dto;
    char *spec;
    Party *savedParty; // the player's real party/bag, restored after the lab battle
    Bag *savedBag;
    u32 fieldLcrng; // the game's LCRNG state, put back after the battle
    BOOL seededLcrng;
} HeadlessBattleTask;

static BOOL FieldTask_HeadlessBattle(FieldTask *task) {
    FieldSystem *fsys = FieldTask_GetFieldSystem(task);
    HeadlessBattleTask *env = FieldTask_GetEnv(task);
    switch (env->state) {
    case 0: {
        const char *s = env->spec; const char *e = s + strlen(s);
        ResolvedSpec resolved; char problem[256]; int b = 0;
        if (ResolveSpec(s, &resolved, problem, sizeof(problem))) {
            // HeadlessBattle_Start already said this clearly; nothing can
            // have changed between there and here, so this is only a guard.
            fprintf(stderr, "%s\n", problem); free(env->spec); Heap_Free(env); return TRUE;
        }
        // Player party + bag from spec. The real ones are backed up first and
        // restored when the battle ends (Battle Lab runs on the owner's own save).
        Party *party = SaveData_GetParty(fsys->saveData);
        Bag *realBag = SaveData_GetBag(fsys->saveData);
        // "restore_party": false keeps the spec party afterwards (tests that check
        // the post-battle party, e.g. the Mega form reverting).
        int restore = 1; if (JsonBool(s, e, "restore_party", &b) && !b) restore = 0;
        env->savedParty = restore ? malloc((size_t)Party_SaveSize()) : NULL;
        env->savedBag = restore ? malloc((size_t)Bag_SaveSize()) : NULL;
        if (env->savedParty) Party_Copy(party, env->savedParty);
        if (env->savedBag) Bag_Copy(realBag, env->savedBag);
        // Spec mons get random IVs and personality from the global LCRNG, whose state depends on
        // everything the process did before (earlier battles, field frames): seed it from the
        // spec while the parties are built, so a spec battle is the same battle in any process
        // (soak replays, suite reruns), then put the game's own sequence back.
        u32 savedLcrng = LCRNG_GetSeed();
        { long seed = 0; if (JsonLong(s, e, "seed", &seed)) LCRNG_SetSeed((u32)seed * 2654435761u + 0x5eedu); }
        Party_Init(party);
        if (ForEachMon(s, e, "player", fsys, party) == 0) ForEachMon(s, e, "player_party", fsys, party);
        Bag *bag = SaveData_GetBag(fsys->saveData);
        char itemName[96];
        // bag: [{"item":"ITEM_X","qty":N}, ...]
        {
            const char *p = FindKey(s, e, "bag");
            if (p) { const char *arr = strchr(p, '['); if (arr && arr < e) {
                const char *q = arr;
                while (q < e) { while (q < e && *q != '{' && *q != ']') q++; if (q >= e || *q == ']') break;
                    const char *r = q; int d = 0; do { if (*r == '{') d++; else if (*r == '}') d--; r++; } while (r < e && d > 0);
                    if (JsonStr(q, r, "item", itemName, sizeof(itemName))) {
                        const HeadlessName *it = Lookup(kHeadlessItems, kHeadlessItemsCount, itemName, "ITEM_");
                        long qty = 1; JsonLong(q, r, "qty", &qty);
                        if (it) Bag_TryAddItem(bag, (u16)it->id, (u16)qty, HEAP_ID_FIELD3);
                    }
                    q = r; }
            } }
        }
        if (JsonBool(s, e, "key_stone", &b) && b) Bag_TryAddItem(bag, ITEM_KEY_STONE, 1, HEAP_ID_FIELD3);
        // DTO, with the final type the checker resolved
        u32 battleType = resolved.battleType;
        FieldBattleDTO *dto = FieldBattleDTO_New(HEAP_ID_FIELD2, battleType);
        FieldBattleDTO_Init(dto, fsys);
        // Settings-matrix overrides of the save's Options, for this battle only (the save is
        // untouched): "text_speed" slow|mid|fast, "battle_scene" on|off (move animations),
        // "battle_style" shift|set.
        { char opt[16];
          if (JsonStr(s, e, "text_speed", opt, sizeof(opt))) {
              Options_SetTextSpeed(dto->options, strcmp(opt, "slow") == 0 ? OPTIONS_TEXT_SPEED_SLOW
                  : strcmp(opt, "fast") == 0 ? OPTIONS_TEXT_SPEED_FAST : OPTIONS_TEXT_SPEED_NORMAL);
          }
          if (JsonStr(s, e, "battle_scene", opt, sizeof(opt))) {
              Options_SetBattleScene(dto->options, strcmp(opt, "off") == 0 ? OPTIONS_BATTLE_SCENE_OFF : OPTIONS_BATTLE_SCENE_ON);
          }
          if (JsonStr(s, e, "battle_style", opt, sizeof(opt))) {
              Options_SetBattleStyle(dto->options, strcmp(opt, "set") == 0 ? OPTIONS_BATTLE_STYLE_SET : OPTIONS_BATTLE_STYLE_SHIFT);
          }
        }
        // Lab overrides for the arena lane's goldens: "hour" (0-23) shifts
        // the battle's exact clock (and its time-of-day bucket);
        // "field_weather" is an OVERWORLD_WEATHER_* value (e.g. 2 rain,
        // 4 thunderstorm) for the battle's weather context.
        { long hour = -1; if (JsonLong(s, e, "hour", &hour) && hour >= 0 && hour < 24) {
            dto->fieldHour = (int)hour; dto->fieldMinute = 0; dto->timeOfDay = TimeOfDayForHour((int)hour);
        } }
        { long weather = -1; if (JsonLong(s, e, "field_weather", &weather) && weather >= 0) { dto->fieldWeather = (int)weather; } }
        // "background": a BACKGROUND_* value (1 water: the lake arena in the Gen 5 mode) instead of
        // the field map's, with the water terrain on the water background; "terrain": a TERRAIN_*
        // value
        { long bg = -1; if (JsonLong(s, e, "background", &bg) && bg >= 0 && bg < BACKGROUND_MAX) {
            dto->background = (enum BattleBackground)bg;
            if (bg == BACKGROUND_WATER) FieldBattleDTO_SetWaterTerrain(dto);
        } }
        { long terrain = -1; if (JsonLong(s, e, "terrain", &terrain) && terrain >= 0 && terrain < TERRAIN_MAX) {
            dto->terrain = (enum BattleTerrain)terrain;
        } }
        // Seed the battle RNG from the spec, not from elapsed field frames:
        // the same spec+seed+decisions must be deterministic (see docs).
        { long seed = 0; if (JsonLong(s, e, "seed", &seed)) { dto->seed = (u32)seed; BattleEvents_SetSeedOverride((u32)seed); } }
        int anyTrainer = 0;
        for (int i = 0; i < 4; i++) {
            dto->trainerIDs[i] = resolved.trainerIDs[i];
            anyTrainer |= resolved.trainerIDs[i] != 0;
        }
        if (anyTrainer) Trainer_Encounter(dto, fsys->saveData, HEAP_ID_FIELD2);
        int opp = 1;
        if (resolved.partnerWild) {
            // A partner wild encounter puts one wild mon in each enemy party.
            opp = ForEachMon(s, e, "opponent", fsys, dto->parties[BATTLER_ENEMY_1]);
            if (opp == 0) opp = ForEachMon(s, e, "opponent_party", fsys, dto->parties[BATTLER_ENEMY_1]);
            opp += ForEachMon(s, e, "opponent2", fsys, dto->parties[BATTLER_ENEMY_2]);
        } else if (!resolved.realParties) {
            Party_Init(dto->parties[BATTLER_ENEMY_1]);
            opp = ForEachMon(s, e, "opponent", fsys, dto->parties[BATTLER_ENEMY_1]);
            if (opp == 0) opp = ForEachMon(s, e, "opponent_party", fsys, dto->parties[BATTLER_ENEMY_1]);
        }
        if (opp == 0) {
            fprintf(stderr, "start_battle: no opponent mons\n"); FieldBattleDTO_Free(dto); LCRNG_SetSeed(savedLcrng);
            if (env->savedParty) { Party_Copy(env->savedParty, party); free(env->savedParty); }
            if (env->savedBag) { Bag_Copy(env->savedBag, bag); free(env->savedBag); }
            free(env->spec); Heap_Free(env); return TRUE;
        }
        if (resolved.totem) {
            dto->battleStatusMask |= BATTLE_STATUS_LEGENDARY | BATTLE_STATUS_TOTEM | BATTLE_STATUS_NO_RUNNING;
            if (JsonBool(s, e, "totem_boosted", &b) && b) dto->battleStatusMask |= BATTLE_STATUS_TOTEM_BOOSTED;
        }
        LCRNG_SetSeed(savedLcrng);
        // The battle itself draws from the LCRNG too (move animation particles, the touch
        // screen): with a spec seed, run it on its own seeded sequence so the battle replays
        // frame for frame in any process, and put the field's sequence back afterwards.
        { long seed = 0; if (JsonLong(s, e, "seed", &seed)) {
            env->fieldLcrng = savedLcrng; env->seededLcrng = TRUE;
            LCRNG_SetSeed((u32)seed * 2246822519u + 0xba77u);
        } }
        env->dto = dto;
        Encounter_NewHeadlessBattle(task, dto, &env->result);
        env->state = 1;
        return FALSE;
    }
    case 1:
        env->state = 2;
        if (env->seededLcrng) { LCRNG_SetSeed(env->fieldLcrng); env->seededLcrng = FALSE; }
        // Lab battle over: give back the player's real party and bag. No blackout on a
        // loss (the spec party was a loaner; the real one is untouched).
        if (env->savedParty) { Party_Copy(env->savedParty, SaveData_GetParty(fsys->saveData)); free(env->savedParty); env->savedParty = NULL; }
        if (env->savedBag) { Bag_Copy(env->savedBag, SaveData_GetBag(fsys->saveData)); free(env->savedBag); env->savedBag = NULL; }
        // A loss (or a draw: Explosion fainting both sides) returns from FieldTask_Encounter
        // with the map torn down and the screen faded to black: nothing would draw, and the
        // next start_battle would read the unloaded land data (FieldBattleDTO_Init ->
        // GetTileAttributes). Bring the field back at the same spot, as after a win.
        if (!FieldSystem_IsRunningFieldMap(fsys)) {
            env->state = 3;
            FieldTransition_StartMap(task);
        }
        return FALSE;
    case 3:
        // The field map is running again (FieldTask_Encounter paused the map objects
        // before the battle and only unpauses them on a win).
        MapObjectMan_UnpauseAllMovement(fsys->mapObjMan);
        FieldTransition_FadeIn(task);
        env->state = 2;
        return FALSE;
    default:
        free(env->spec); Heap_Free(env); return TRUE;
    }
}

int HeadlessBattle_Start(const char *line, char *reply, size_t cap) {
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys) { snprintf(reply, cap, "{\"ok\":false,\"error\":\"not in the field\"}"); return 1; }
    // Only from the idle, running field: while another field task runs (a script, the
    // previous battle's return to the field) or the map is not loaded yet, building the
    // DTO reads unloaded land data and a second task would trip FieldSystem_CreateTask.
    if (fsys->task != NULL || !FieldSystem_IsRunningFieldMap(fsys)) {
        snprintf(reply, cap, "{\"ok\":false,\"error\":\"field busy (a field task is running or the map is not loaded); retry\"}");
        return 1;
    }
    char path[512];
    char *spec = NULL;
    const char *lend = line + strlen(line);
    if (JsonStr(line, lend, "spec_path", path, sizeof(path))) {
        FILE *f = fopen(path, "rb");
        if (!f) { snprintf(reply, cap, "{\"ok\":false,\"error\":\"cannot open spec_path\"}"); return 1; }
        fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
        if (n <= 0 || n > 60000) { fclose(f); snprintf(reply, cap, "{\"ok\":false,\"error\":\"bad spec size\"}"); return 1; }
        spec = malloc((size_t)n + 1);
        if (fread(spec, 1, (size_t)n, f) != (size_t)n) { /* best effort */ }
        spec[n] = 0; fclose(f);
    } else {
        // Inline: the whole command line carries the spec fields.
        spec = malloc(strlen(line) + 1); strcpy(spec, line);
    }
    char problem[256];
    ResolvedSpec resolved;
    if (ResolveSpec(spec, &resolved, problem, sizeof(problem))) {
        // One clear message, and nothing has moved: no task, no party or bag
        // swap, no LCRNG seeding and no battle seed override.
        fprintf(stderr, "%s\n", problem);
        snprintf(reply, cap, "{\"ok\":false,\"error\":\"%s\"}", problem);
        free(spec);
        return 1;
    }
    // Like the field's own event start (FieldInput_Process): close the map-name
    // popup first, or its task keeps running while the field tears down and
    // crashes (MapNamePopUp_Hide on freed state).
    if (fsys->unk_04 != NULL && fsys->unk_04->mapPopup != NULL) MapNamePopUp_Hide(fsys->unk_04->mapPopup);
    HeadlessBattleTask *env = Heap_AllocAtEnd(HEAP_ID_FIELD3, sizeof(HeadlessBattleTask));
    memset(env, 0, sizeof(*env)); env->spec = spec; env->result = 0;
    FieldSystem_CreateTask(fsys, FieldTask_HeadlessBattle, env);
    snprintf(reply, cap, "{\"ok\":true}");
    return 1;
}
