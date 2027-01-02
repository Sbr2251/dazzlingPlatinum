// Game-side headless protocol handlers (docs/headless_protocol.md, step 3).
// Implements the weak HeadlessGame_Command / HeadlessGame_State hooks that the
// simulator's lockstep control (sim_headless_control.cpp) calls. Symbolic names
// come from the build-generated tables in headless_names.c (gen_headless_names.py).
#include <nitro.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/savedata/save_table.h"
#include "generated/movement_types.h"
#include "generated/object_events_gfx.h"
#include "generated/pokemon_data_params.h"
#include "headless_names.h"

#include "port/debug_field.h"
#include "port/headless_game.h"
#include "port/headless_battle.h"
#include "port/headless_play.h"
#include "port/live_reload.h"
#include "port/sim_config_prj.h"
#include "battle/battle_learn_move_wide.h"
#include "port/sim_wide.h"

#include "field/field_system.h"
#include "field_task.h"
#include "field/field_system_sub2_t.h"
#include "overlay005/field_phenomena.h"
#include "overlay005/follow_mon.h"
#include "overlay005/land_data.h"
#include "overlay005/map_name_popup.h"
#include "overlay005/save_info_window.h"
#include "field_map_change.h"
#include "field_overworld_state.h"
#include "camera.h"
#include "field_overworld_weather.h"
#include "fx_remaster.h"
#include "fx_weather.h"
#include "map_header_data.h"
#include "math_util.h"
#include "map_object.h"
#include "player_avatar.h"
#include "script_manager.h"
#include "terrain_collision_manager.h"

#include "bag.h"
#include "heap.h"
#include "item_use_pokemon.h"
#include "party.h"
#include "vram_stats.h"
#include "pokemon.h"
#include "constants/charcode.h"
#include "item.h"
#include "message.h"
#include "move_reminder_data.h"
#include "overlay005/daycare.h"
#include "poketch.h"
#include "save_player.h"
#include "savedata.h"
#include "savedata_misc.h"
#include "string_gf.h"
#include "trainer_info.h"
#include "vars_flags.h"

#include "battle/battle_controller_player.h"
#include "battle/battle_lib.h"
#include "battle/battle_system.h"
#include "battle/battle_events.h"

#include "gui_createitem_utils.h"
#include "gui_mapjump_utils.h"
#include "overlay005/ov5_021D5EB8.h"

// ---------------------------------------------------------------- registry

static BattleSystem *sBattleSys = NULL;
static int sOverlayId = -1;

void Headless_SetBattleSystem(BattleSystem *battleSys) { sBattleSys = battleSys; }
BattleSystem *Headless_GetBattleSystem(void) { return sBattleSys; }
void Headless_SetOverlay(int overlayId) { sOverlayId = overlayId; }
int Headless_GetOverlay(void) { return sOverlayId; } // dbg-inspect hook

// Injected press for `talk`: the control layer takes it after our reply.
static unsigned sInjectMask = 0;
static int sInjectFrames = 0;

int HeadlessGame_TakeInjectedPress(unsigned *mask, unsigned *xy, int *frames) {
    if (sInjectFrames <= 0) return 0;
    *mask = sInjectMask; *xy = 0; *frames = sInjectFrames;
    sInjectMask = 0; sInjectFrames = 0;
    return 1;
}

// ---------------------------------------------------------------- JSON in

static BOOL FindKey(const char *s, const char *key, const char **pos) {
    char pat[64];
    snprintf(pat, sizeof(pat), "\"%s\"", key);
    const char *p = strstr(s, pat);
    if (!p) return FALSE;
    p = strchr(p + strlen(pat), ':');
    if (!p) return FALSE;
    *pos = p + 1;
    return TRUE;
}
static BOOL JsonStr(const char *s, const char *key, char *out, size_t cap) {
    const char *p;
    if (!FindKey(s, key, &p)) return FALSE;
    while (*p == ' ' || *p == '\t') p++;
    if (*p != '"') return FALSE;
    const char *e = strchr(p + 1, '"');
    if (!e) return FALSE;
    size_t n = (size_t)(e - (p + 1));
    if (n >= cap) n = cap - 1;
    memcpy(out, p + 1, n); out[n] = 0;
    return TRUE;
}
static BOOL JsonLong(const char *s, const char *key, long *out) {
    const char *p;
    if (!FindKey(s, key, &p)) return FALSE;
    *out = strtol(p, NULL, 10);
    return TRUE;
}
static BOOL JsonBoolVal(const char *s, const char *key, BOOL *out) {
    const char *p;
    if (!FindKey(s, key, &p)) return FALSE;
    while (*p == ' ' || *p == '\t') p++;
    *out = strncmp(p, "true", 4) == 0;
    return TRUE;
}

// Extract a string array for a key ("vars":["VAR_X",...]) into out (NUL-separated list not needed:
// caller iterates with this helper by index).
static int JsonStrArrayItem(const char *s, const char *key, int index, char *out, size_t cap) {
    const char *p;
    if (!FindKey(s, key, &p)) return 0;
    p = strchr(p, '[');
    if (!p) return 0;
    for (int i = 0;; i++) {
        p = strchr(p, '"');
        if (!p) return 0;
        const char *e = strchr(p + 1, '"');
        if (!e) return 0;
        if (i == index) {
            size_t n = (size_t)(e - (p + 1));
            if (n >= cap) n = cap - 1;
            memcpy(out, p + 1, n); out[n] = 0;
            return 1;
        }
        p = e + 1;
        const char *comma = strchr(p, ',');
        const char *close = strchr(p, ']');
        if (close && (!comma || close < comma)) return 0;
    }
}

// ---------------------------------------------------------------- JSON out

typedef struct { char *buf; size_t cap; size_t len; } Out;
static void OutFmt(Out *o, const char *fmt, ...) {
    va_list ap; va_start(ap, fmt);
    if (o->len < o->cap) {
        int n = vsnprintf(o->buf + o->len, o->cap - o->len, fmt, ap);
        if (n > 0) o->len += (size_t)n;
    }
    va_end(ap);
}
static void ErrOut(char *reply, size_t cap, const char *msg) {
    snprintf(reply, cap, "{\"ok\":false,\"error\":\"%s\"}", msg);
}
static void OutJsonEscaped(Out *o, const char *s) {
    OutFmt(o, "\"");
    if (s != NULL) {
        for (const unsigned char *p = (const unsigned char *)s; *p != 0; p++) {
            if (*p == '"' || *p == '\\') OutFmt(o, "\\%c", (char)*p);
            else if (*p == '\n') OutFmt(o, "\\n");
            else if (*p >= 0x20) OutFmt(o, "%c", (char)*p);
        }
    }
    OutFmt(o, "\"");
}

// "memory": live + peak-ever heaps (lane heap) and VRAM manager usage.
// Only heaps with a live size or a recorded peak are emitted, so the reply
// stays small. VRAM totals/free are -1 when unknown (frame managers).
static void OutMemory(Out *o) {
    VramStats vram;
    VramStats_Get(&vram);
    OutFmt(o, "\"memory\":{\"heaps\":[");
    int first = 1;
    u32 n = Heap_GetNumHeaps();
    for (u32 i = 0; i < n; i++) {
        HeapStats st;
        if (!Heap_GetStats(i, &st) || (st.size == 0 && st.peak == 0)) continue;
        OutFmt(o, "%s{\"id\":%u,\"name\":", first ? "" : ",", st.id);
        if (st.name) OutFmt(o, "\"%s\"", st.name); else OutFmt(o, "null");
        OutFmt(o, ",\"size\":%u,\"used\":%u,\"peak\":%u,\"peak_size\":%u,\"blocks\":%u}",
            st.size, st.used, st.peak, st.peakSize, st.blocks);
        first = 0;
    }
    OutFmt(o, "],\"vram\":{\"tex_kind\":\"%s\",\"tex_total\":%ld,\"tex_free\":%ld,"
              "\"pltt_kind\":\"%s\",\"pltt_total\":%ld,\"pltt_free\":%ld,"
              "\"tex_oom\":%u,\"pltt_oom\":%u,\"pool_oom\":%u}}",
        vram.texKind,
        (long)(vram.texTotal == 0xFFFFFFFFu ? -1 : (long)vram.texTotal),
        (long)(vram.texFree == 0xFFFFFFFFu ? -1 : (long)vram.texFree),
        vram.plttKind,
        (long)(vram.plttTotal == 0xFFFFFFFFu ? -1 : (long)vram.plttTotal),
        (long)(vram.plttFree == 0xFFFFFFFFu ? -1 : (long)vram.plttFree),
        vram.texOomCount,
        vram.plttOomCount,
        vram.poolOomCount);
}

// ---------------------------------------------------------------- helpers

extern unsigned long long SIM_Headless_FrameCount(void);

static const char *DirName(int dir) {
    const char *n = Headless_NameOf(kHeadlessDirs, kHeadlessDirsCount, dir);
    return n ? n : "DIR_NONE";
}

static MapObject *FindObject(FieldSystem *fsys, int localId) {
    MapObject *obj = NULL;
    int idx = 0;
    while (MapObjectMan_FindObjectWithStatus(fsys->mapObjMan, &obj, &idx, MAP_OBJ_STATUS_0) == TRUE) {
        if ((int)MapObject_GetLocalID(obj) == localId) return obj;
    }
    return NULL;
}

// ---------------------------------------------------------------- commands

static void CmdWarp(const char *line, char *reply, size_t cap) {
    char name[128]; long x = 0, z = 0; char dirName[64] = "DIR_SOUTH";
    if (!JsonStr(line, "map", name, sizeof(name))) { ErrOut(reply, cap, "warp needs map"); return; }
    const HeadlessName *m = Headless_Lookup(kHeadlessMapHeaders, kHeadlessMapHeadersCount, name);
    if (!m) { ErrOut(reply, cap, "unknown map"); return; }
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys) { ErrOut(reply, cap, "not in the field"); return; }
    // Refuse while a field task (a running script, a map change, ...) is
    // active: FieldTask_StartMapChangeFly creates a new field task, whose
    // precondition is that none is running, and asserting there kills the
    // game. This is what bit a second warp into the Distortion World: the
    // first warp starts the map's OnFrame entry script, and a warp issued
    // while it is still running asserted in FieldSystem_CreateTask.
    // In-game this cannot happen (field input is only processed with no
    // task running), so refusing here matches the game; the caller waits
    // for the script to finish and retries.
    if (FieldSystem_IsRunningTask(fsys)) { ErrOut(reply, cap, "a field task is already running; warp deferred until it finishes"); return; }
    JsonLong(line, "x", &x); JsonLong(line, "z", &z);
    JsonStr(line, "dir", dirName, sizeof(dirName));
    const HeadlessName *d = Headless_Lookup(kHeadlessDirs, kHeadlessDirsCount, dirName);
    // Hide the map-name popup first: its task outlives the field BgConfig during map
    // teardown and would clear a window into freed memory (pre-existing race, hit when
    // warping while the popup is up - exactly what a test runner does after loading).
    if (fsys->unk_04 && fsys->unk_04->mapPopup) MapNamePopUp_Hide(fsys->unk_04->mapPopup);
    FieldTask_StartMapChangeFly(fsys, (enum MapHeaderID)m->id, -1, (int)x, (int)z, d ? d->id : DIR_SOUTH);
    snprintf(reply, cap, "{\"ok\":true}");
}

static void CmdSetVar(const char *line, char *reply, size_t cap) {
    char name[128]; long value = 0;
    if (!JsonStr(line, "name", name, sizeof(name)) || !JsonLong(line, "value", &value)) { ErrOut(reply, cap, "set_var needs name and value"); return; }
    const HeadlessName *v = Headless_Lookup(kHeadlessVars, kHeadlessVarsCount, name);
    if (!v) { ErrOut(reply, cap, "unknown var"); return; }
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (fsys) {
        u16 *ptr = FieldSystem_GetVarPointer(fsys, (u16)v->id);
        if (!ptr) { ErrOut(reply, cap, "var has no storage here"); return; }
        *ptr = (u16)value;
        HeadlessPlay_NoteVar(ptr);
    } else {
        SaveData *save = SaveData_Ptr();
        if (!save) { ErrOut(reply, cap, "no save data"); return; }
        u16 *ptr = VarsFlags_GetVarAddress(SaveData_GetVarsFlags(save), (u16)v->id);
        *ptr = (u16)value;
        HeadlessPlay_NoteVar(ptr);
    }
    snprintf(reply, cap, "{\"ok\":true}");
}

static void CmdSetFlag(const char *line, char *reply, size_t cap) {
    char name[160]; BOOL value = TRUE;
    if (!JsonStr(line, "name", name, sizeof(name))) { ErrOut(reply, cap, "set_flag needs name"); return; }
    JsonBoolVal(line, "value", &value);
    const HeadlessName *f = Headless_Lookup(kHeadlessFlags, kHeadlessFlagsCount, name);
    if (!f) { ErrOut(reply, cap, "unknown flag"); return; }
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (fsys) {
        if (value) FieldSystem_SetFlag(fsys, (u16)f->id); else FieldSystem_ClearFlag(fsys, (u16)f->id);
    } else {
        SaveData *save = SaveData_Ptr();
        if (!save) { ErrOut(reply, cap, "no save data"); return; }
        VarsFlags *vf = SaveData_GetVarsFlags(save);
        if (value) VarsFlags_SetFlag(vf, (u16)f->id); else VarsFlags_ClearFlag(vf, (u16)f->id);
    }
    snprintf(reply, cap, "{\"ok\":true}");
}

static void CmdGiveItem(const char *line, char *reply, size_t cap) {
    char name[128]; long qty = 1;
    if (!JsonStr(line, "item", name, sizeof(name))) { ErrOut(reply, cap, "give_item needs item"); return; }
    JsonLong(line, "qty", &qty);
    const HeadlessName *it = Headless_Lookup(kHeadlessItems, kHeadlessItemsCount, name);
    if (!it) { ErrOut(reply, cap, "unknown item"); return; }
    if (!SaveData_Ptr()) { ErrOut(reply, cap, "no save data"); return; }
    GUI_CreateItem_GenItems(it->id, (int)qty);
    snprintf(reply, cap, "{\"ok\":true}");
}

static void CmdRemoveItem(const char *line, char *reply, size_t cap) {
    char name[128]; long qty = 1;
    if (!JsonStr(line, "item", name, sizeof(name))) { ErrOut(reply, cap, "remove_item needs item"); return; }
    JsonLong(line, "qty", &qty);
    const HeadlessName *it = Headless_Lookup(kHeadlessItems, kHeadlessItemsCount, name);
    if (!it || qty < 1 || qty > 0xffff) { ErrOut(reply, cap, "unknown item or qty"); return; }
    SaveData *save = SaveData_Ptr();
    if (!save) { ErrOut(reply, cap, "no save data"); return; }
    BOOL ok = Bag_TryRemoveItem(SaveData_GetBag(save), (u16)it->id, (u16)qty, HEAP_ID_SYSTEM);
    snprintf(reply, cap, "{\"ok\":%s}", ok ? "true" : "false");
}

static void CmdTalk(const char *line, char *reply, size_t cap) {
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys || !fsys->playerAvatar) { ErrOut(reply, cap, "not in the field"); return; }
    long objNum = -1;
    int localId = -1;
    char locName[160];
    if (JsonLong(line, "object", &objNum)) {
        localId = (int)objNum;
    } else if (JsonStr(line, "localid", locName, sizeof(locName))) {
        int header = fsys->location ? fsys->location->mapHeaderID : -1;
        for (int i = 0; i < kHeadlessLocalsCount; i++)
            if (kHeadlessLocals[i].mapHeader == header && strcmp(kHeadlessLocals[i].name, locName) == 0) { localId = kHeadlessLocals[i].localId; break; }
        if (localId < 0) { ErrOut(reply, cap, "unknown localid on this map"); return; }
    } else { ErrOut(reply, cap, "talk needs localid or object"); return; }

    MapObject *obj = FindObject(fsys, localId);
    if (!obj) { ErrOut(reply, cap, "object not found"); return; }
    int ox = MapObject_GetX(obj), oz = MapObject_GetZ(obj);
    // Player goes on a free adjacent tile, facing the object; then A is pressed (injected).
    static const int dx[4] = {0, 0, -1, 1};   // from DIR_NORTH..DIR_EAST offsets to stand at
    static const int dz[4] = {-1, 1, 0, 0};
    static const int face[4] = {DIR_SOUTH, DIR_NORTH, DIR_EAST, DIR_WEST}; // facing back at the object
    for (int d = 0; d < 4; d++) {
        int px = ox + dx[d], pz = oz + dz[d];
        if (TerrainCollisionManager_CheckCollision(fsys, px, pz)) continue;
        if (!MapHeaderData_IsPosFreeOfObjectEvents(fsys, (u16)px, (u16)pz)) continue;
        PlayerAvatar_SetPosDirFromCoords(fsys->playerAvatar, px, pz, face[d]);
        // Match the object's elevation: interaction requires the same height level
        // (sub_0203C9B0), and the teleport otherwise leaves the player at Y=0.
        Player_SetYPos(fsys->playerAvatar, MapObject_GetPosY(obj));
        // Resync the map lazy loader's tracked position with the teleported player,
        // or its next tick asserts on a diagonal "move" (land_data.c).
        if (fsys->landDataMan) LandDataManager_TrackTarget(PlayerAvatar_GetPos(fsys->playerAvatar), fsys->landDataMan);
        // Start the object's script exactly as the A-button interaction does
        // (field_control.c: ScriptManager_Set with the object's script). Doing it
        // directly, rather than pressing A and hoping, makes talk deterministic:
        // a wandering NPC can step off the faced tile before a pressed A lands.
        {
            ScriptManager *sm = NULL;
            if (fsys->task) {
                void *env = FieldTask_GetEnv(fsys->task);
                if (env && ((ScriptManager *)env)->magic == SCRIPT_MANAGER_MAGIC_NUMBER) sm = env;
            }
            if (sm) { ErrOut(reply, cap, "a script is already running"); return; }
            // Push the script onto the field task stack (ScriptManager_Set would
            // assert: the field always has a current task while idling).
            if (fsys->task) ScriptManager_Start(fsys->task, MapObject_GetScript(obj), obj, NULL);
            else ScriptManager_Set(fsys, MapObject_GetScript(obj), obj);
        }
        snprintf(reply, cap, "{\"ok\":true,\"object\":{\"localid\":%d,\"x\":%d,\"z\":%d},\"player\":{\"x\":%d,\"z\":%d,\"dir\":\"%s\"}}",
                 localId, ox, oz, px, pz, DirName(face[d]));
        return;
    }
    ErrOut(reply, cap, "no free adjacent tile");
}

// dbg-inspect hook: live setup commands intentionally mutate only loaded save/field state.
// In-game save from the field (what the start menu's SAVE does, without the dialogue):
// player position and map objects, then the whole save. Refused while a field task runs.
static void CmdSave(char *reply, size_t cap) {
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys) { ErrOut(reply, cap, "not in the field"); return; }
    if (FieldSystem_IsRunningTask(fsys)) { ErrOut(reply, cap, "a field task is running; save deferred until it finishes"); return; }
    BOOL tooMany = fsys->mapObjMan
        && MapObjectMan_CountSaveEligible(fsys->mapObjMan) > FIELD_SAVED_MAP_OBJECT_COUNT;
    BOOL ok = FieldSystem_Save(fsys);
    if (!ok && tooMany) {
        snprintf(reply, cap, "{\"ok\":false,\"error\":\"save refused: too many map objects on this map\"}");
        return;
    }
    snprintf(reply, cap, "{\"ok\":%s}", ok ? "true" : "false");
}

static void CmdHealParty(char *reply, size_t cap) {
    SaveData *save = SaveData_Ptr();
    if (!save) { ErrOut(reply, cap, "no save data"); return; }
    Party_HealAllMembers(SaveData_GetParty(save));
    snprintf(reply, cap, "{\"ok\":true}");
}

static void CmdSetParty(const char *line, char *reply, size_t cap) {
    char speciesName[128], itemName[128] = "ITEM_NONE";
    long slot, level = 50;
    SaveData *save = SaveData_Ptr();
    if (!save) { ErrOut(reply, cap, "no save data"); return; }
    if (!JsonLong(line, "slot", &slot) || slot < 0 || slot >= MAX_PARTY_SIZE
        || !JsonStr(line, "species", speciesName, sizeof(speciesName))) {
        ErrOut(reply, cap, "set_party needs slot 0..5 and species"); return;
    }
    const HeadlessName *species = Headless_Lookup(kHeadlessSpecies, kHeadlessSpeciesCount, speciesName);
    if (!species) { ErrOut(reply, cap, "unknown species"); return; }
    JsonLong(line, "level", &level);
    if (level < 1 || level > 100) { ErrOut(reply, cap, "level must be 1..100"); return; }
    JsonStr(line, "item", itemName, sizeof(itemName));
    const HeadlessName *item = Headless_Lookup(kHeadlessItems, kHeadlessItemsCount, itemName);
    if (!item) { ErrOut(reply, cap, "unknown item"); return; }
    Party *party = SaveData_GetParty(save);
    int count = Party_GetCurrentCount(party);
    if (slot > count) { ErrOut(reply, cap, "slot would leave a party gap"); return; }
    Pokemon *mon = Pokemon_New(HEAP_ID_SYSTEM);
    if (!mon) { ErrOut(reply, cap, "could not allocate pokemon"); return; }
    Pokemon_Init(mon);
    Pokemon_InitWith(mon, species->id, (u8)level, INIT_IVS_RANDOM, FALSE, 0, OTID_NOT_SET, 0);
    TrainerInfo *ti = SaveData_GetTrainerInfo(save);
    if (ti != NULL && !TrainerInfo_HasNoName(ti) && TrainerInfo_Name(ti)[0] != CHAR_EOS) {
        String *otName = TrainerInfo_NameNewString(ti, HEAP_ID_SYSTEM);
        if (otName != NULL) {
            Pokemon_SetValue(mon, MON_DATA_OT_NAME_STRING, otName);
            String_Free(otName);
        }
        u32 otId = TrainerInfo_ID(ti);
        u8 otGender = (u8)TrainerInfo_Gender(ti);
        Pokemon_SetValue(mon, MON_DATA_OT_ID, &otId);
        Pokemon_SetValue(mon, MON_DATA_OT_GENDER, &otGender);
    } else {
        static const charcode_t kDefaultOtName[TRAINER_NAME_LEN + 1] = {
            CHAR_P, CHAR_l, CHAR_a, CHAR_y, CHAR_e, CHAR_r, CHAR_EOS, CHAR_EOS
        };
        Pokemon_SetValue(mon, MON_DATA_OT_NAME, kDefaultOtName);
    }
    u32 held = (u32)item->id;
    Pokemon_SetValue(mon, MON_DATA_HELD_ITEM, &held);
    BOOL ok = TRUE;
    if (slot == count) ok = Party_AddPokemon(party, mon);
    else Party_AddPokemonBySlotIndex(party, (int)slot, mon);
    Heap_Free(mon);
    if (!ok) { ErrOut(reply, cap, "party update failed"); return; }
    snprintf(reply, cap, "{\"ok\":true,\"slot\":%ld,\"species_id\":%d,\"level\":%ld,\"item_id\":%d}",
        slot, species->id, level, item->id);
}

static void CmdSetWeather(const char *line, char *reply, size_t cap) {
    long weather;
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys) { ErrOut(reply, cap, "not in the field"); return; }
    if (!JsonLong(line, "weather", &weather) || weather < 0 || weather > 0xffff) {
        ErrOut(reply, cap, "set_weather needs weather 0..65535"); return;
    }
    FieldOverworldState_SetWeather(SaveData_GetFieldOverworldState(fsys->saveData), (u16)weather);
    if (fsys->unk_04 && fsys->unk_04->unk_0C) ov5_021D5F24(fsys->unk_04->unk_0C, (int)weather);
    FxWeather_OnMapChange(fsys->location ? fsys->location->mapHeaderID : -1, (u16)weather);
    snprintf(reply, cap, "{\"ok\":true,\"weather\":%ld}", weather);
}

static void CmdRunScript(const char *line, char *reply, size_t cap) {
    long id;
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys) { ErrOut(reply, cap, "not in the field"); return; }
    if (!JsonLong(line, "id", &id) || id < 0 || id > 0xffff) { ErrOut(reply, cap, "run_script needs id 0..65535"); return; }
    if (FieldSystem_IsRunningTask(fsys)) { ErrOut(reply, cap, "a field task is already running"); return; }
    ScriptManager_Set(fsys, (u16)id, NULL);
    snprintf(reply, cap, "{\"ok\":true,\"script_id\":%ld}", id);
}

// Read-only: the map objects that exist right now (hidden objects are not created, so they are absent), with
// their local-id names on this map, graphics id and tile (kept short: the reply buffer is 4 KB). For visibility asserts in story tests.
static void CmdObjects(const char *line, char *reply, size_t cap) {
    (void)line;
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys || !fsys->mapObjMan) { ErrOut(reply, cap, "not in the field"); return; }
    int header = fsys->location ? fsys->location->mapHeaderID : -1;
    Out o = { reply, cap, 0 };
    OutFmt(&o, "{\"ok\":true,\"objects\":[");
    MapObject *obj = NULL;
    int idx = 0, first = 1;
    while (MapObjectMan_FindObjectWithStatus(fsys->mapObjMan, &obj, &idx, MAP_OBJ_STATUS_0) == TRUE) {
        if (MapObject_CheckStatusFlag(obj, MAP_OBJ_STATUS_AUTO_BORDER_CLONE)) {
            continue;
        }
        int lid = (int)MapObject_GetLocalID(obj);
        const char *name = NULL;
        for (int i = 0; i < kHeadlessLocalsCount; i++)
            if (kHeadlessLocals[i].mapHeader == header && kHeadlessLocals[i].localId == lid) { name = kHeadlessLocals[i].name; break; }
        OutFmt(&o, "%s{\"localid\":%d,\"name\":\"%s\",\"gfx\":%u,\"x\":%d,\"z\":%d}", first ? "" : ",",
               lid, name ? name : "", (unsigned)MapObject_GetGraphicsID(obj), MapObject_GetX(obj), MapObject_GetZ(obj));
        first = 0;
    }
    OutFmt(&o, "]}");
}

/* archive_probe: production archive readers, for the archive tests. The
 * actions build throwaway mons or hold one message loader across reloads;
 * they don't touch the save. */
static MessageLoader *sProbeLoader;
static Pokemon *ProbeMon(long species, long level, long form) {
    Pokemon *mon = Pokemon_New(HEAP_ID_SYSTEM);
    Pokemon_Init(mon);
    Pokemon_InitWith(mon, (int)species, (u8)level, 0, TRUE, 12345, OTID_NOT_SET, 0);
    u32 f = (u32)form, zero = 0;
    Pokemon_SetValue(mon, MON_DATA_FORM, &f);
    for (int i = 0; i < LEARNED_MOVES_MAX; i++) Pokemon_SetValue(mon, MON_DATA_MOVE1 + i, &zero);
    return mon;
}
static void ProbeMoves(Out *o, Pokemon *mon) {
    OutFmt(o, "[");
    for (int i = 0; i < LEARNED_MOVES_MAX; i++) OutFmt(o, "%s%u", i ? "," : "", Pokemon_GetValue(mon, MON_DATA_MOVE1 + i, NULL));
    OutFmt(o, "]");
}
static void CmdArchiveProbe(const char *line, char *reply, size_t cap) {
    char action[32] = "";
    long species = 0, level = 50, form = 0, move = 0, bank = 0, entry = 0;
    JsonStr(line, "action", action, sizeof(action));
    JsonLong(line, "species", &species); JsonLong(line, "level", &level);
    JsonLong(line, "form", &form); JsonLong(line, "move", &move);
    JsonLong(line, "bank", &bank); JsonLong(line, "entry", &entry);
    Out o = { reply, cap, 0 };
    if (strcmp(action, "poketch_history") == 0) {
        SaveData *save = SaveData_Ptr(); Poketch *poketch = SaveData_GetPoketch(save);
        Poketch_Enable(poketch); Poketch_RegisterApp(poketch, POKETCH_APPID_POKEMONHISTORY);
        poketch->appIndex = POKETCH_APPID_POKEMONHISTORY;
        Party *party = SaveData_GetParty(save);
        for (int i = 0; i < Party_GetCurrentCount(party); i++)
            Poketch_PokemonHistoryEnqueue(poketch, &Party_GetPokemonBySlotIndex(party, i)->box);
        OutFmt(&o, "{\"ok\":true,\"history\":%d}", Poketch_PokemonHistorySize(poketch)); return;
    }
    if (strcmp(action, "heap_poison") == 0) {
        static void *held[256]; int n = 0;
        for (int size = 8; size <= 1024 && n < 256; size += 8) {
            void *p = Heap_Alloc(HEAP_ID_FIELD3, size);
            if (p) { memset(p, 0xEE, size); held[n++] = p; }
        }
        OutFmt(&o, "{\"ok\":true,\"blocks\":%d}", n); return;
    }
    if (strcmp(action, "species_name") == 0) {
        charcode_t buf[13]; for (int i = 0; i < 13; i++) buf[i] = 0xBEEF;
        MessageLoader_GetSpeciesName((u32)species, HEAP_ID_SYSTEM, buf, 11);
        String *full = MessageLoader_GetSpeciesNameString((u32)species, HEAP_ID_SYSTEM);
        OutFmt(&o, "{\"ok\":true,\"raw\":[");
        for (int i = 0; i < 13; i++) OutFmt(&o, "%s%u", i ? "," : "", buf[i]);
        OutFmt(&o, "],\"full\":[");
        for (int i = 0; i <= full->size; i++) OutFmt(&o, "%s%u", i ? "," : "", full->data[i]);
        Pokemon *mon = ProbeMon(species, 25, 0);
        charcode_t saved[11] = { 0 };
        Pokemon_GetValue(mon, MON_DATA_NICKNAME, saved);
        OutFmt(&o, "],\"saved\":[");
        for (int i = 0; i < 11; i++) OutFmt(&o, "%s%u", i ? "," : "", saved[i]);
        OutFmt(&o, "],\"has_nickname\":%u", Pokemon_GetValue(mon, MON_DATA_HAS_NICKNAME, NULL));
        Pokemon_SetValue(mon, MON_DATA_NICKNAME_AND_FLAG, buf);
        OutFmt(&o, ",\"prefix_is_nickname\":%u}", Pokemon_GetValue(mon, MON_DATA_HAS_NICKNAME, NULL));
        Heap_Free(mon); String_Free(full); return;
    }
    if (strncmp(action, "message_", 8) == 0) {
        if (strcmp(action, "message_open") == 0) {
            MessageLoader_Free(sProbeLoader);
            sProbeLoader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, (u32)bank, HEAP_ID_SYSTEM);
            OutFmt(&o, "{\"ok\":%s}", sProbeLoader ? "true" : "false"); return;
        }
        if (strcmp(action, "message_close") == 0) { MessageLoader_Free(sProbeLoader); sProbeLoader = NULL; OutFmt(&o, "{\"ok\":true}"); return; }
        if (!sProbeLoader) { ErrOut(reply, cap, "no probe loader"); return; }
        charcode_t raw[64]; for (int i = 0; i < 64; i++) raw[i] = 0xBEEF;
        MessageLoader_Get(sProbeLoader, (u32)entry, raw, 32);
        String *str = MessageLoader_GetNewString(sProbeLoader, (u32)entry);
        OutFmt(&o, "{\"ok\":true,\"count\":%u,\"raw\":[", MessageLoader_MessageCount(sProbeLoader));
        for (int i = 0; i < 34; i++) OutFmt(&o, "%s%u", i ? "," : "", raw[i]);
        OutFmt(&o, "],\"string\":[");
        for (int i = 0; i <= str->size && i < 64; i++) OutFmt(&o, "%s%u", i ? "," : "", str->data[i]);
        OutFmt(&o, "]}"); String_Free(str); return;
    }
    Pokemon *mon = ProbeMon(species, level, form);
    if (strcmp(action, "levelup") == 0) {
        int index = 0; OutFmt(&o, "{\"ok\":true,\"learned\":[");
        for (int n = 0;; n++) { u16 id = 0; u16 r = Pokemon_LevelUpMove(mon, &index, &id); if (!r && !id) break; OutFmt(&o, "%s%u", n ? "," : "", id); if (n > 300) break; }
        OutFmt(&o, "],\"moves\":"); ProbeMoves(&o, mon); OutFmt(&o, "}");
    } else if (strcmp(action, "reminder") == 0) {
        u16 *moves = MoveReminderData_GetMoves(mon, HEAP_ID_SYSTEM); int n = 0;
        OutFmt(&o, "{\"ok\":true,\"moves\":[");
        while (moves[n] != LEVEL_UP_MOVESET_TERMINATOR && n < 300) { OutFmt(&o, "%s%u", n ? "," : "", moves[n]); n++; }
        OutFmt(&o, "],\"terminator\":%u}", moves[n]); Heap_Free(moves);
    } else if (strcmp(action, "inherit") == 0) {
        Pokemon *father = ProbeMon(species, 50, form), *mother = ProbeMon(species, 50, form);
        u32 m = (u32)move;
        Pokemon_SetValue(father, MON_DATA_MOVE1, &m); Pokemon_SetValue(mother, MON_DATA_MOVE1, &m);
        Daycare_BuildEggMoveset(mon, &father->box, &mother->box);
        OutFmt(&o, "{\"ok\":true,\"moves\":"); ProbeMoves(&o, mon); OutFmt(&o, "}");
        Heap_Free(father); Heap_Free(mother);
    } else if (strcmp(action, "item") == 0) {
        void *table = ItemTable_Load(HEAP_ID_SYSTEM); OutFmt(&o, "{\"ok\":%s}", table ? "true" : "false"); Heap_Free(table);
    } else ErrOut(reply, cap, "unknown archive_probe action");
    Heap_Free(mon);
}

// Debug setup for the save-capacity tests: invisible, scriptless objects
// on the player's tile, tagged with local ids the clear command can find
// again. Border clones use the real status flag, so they exercise the
// save predicate rather than a test-only copy of it.
#define DEBUG_MAP_OBJECT_LOCALID_BASE 0x80
static BOOL sDebugFollowerSpawned = FALSE;

static u32 DebugHashBytes(const u8 *data, int size) {
    u32 hash = 2166136261u;
    for (int i = 0; i < size; i++) {
        hash = (hash ^ data[i]) * 16777619u;
    }
    return hash;
}

static void CmdSaveObjectsState(char *reply, size_t cap) {
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys || !fsys->mapObjMan) { ErrOut(reply, cap, "not in the field"); return; }
    int overworld = SAVE_TABLE_ENTRY_FIELD_OVERWORLD_STATE;
    int underground = SAVE_TABLE_ENTRY_UNDERGROUND;
    u8 *snapshot = SaveData_SaveTable(fsys->saveData, overworld);
    int occupied = 0;
    for (int i = 0; i < FIELD_SAVED_MAP_OBJECT_COUNT; i++) {
        if (((FieldOverworldSave *)snapshot)->unk_00[i].status != 0) occupied++;
    }
    snprintf(reply, cap,
        "{\"ok\":true,\"eligible\":%d,\"capacity\":%d,\"refused\":%s,\"snapshot_occupied\":%d,"
        "\"snapshot_hash\":\"%08x\",\"underground_hash\":\"%08x\",\"extra_initialized\":%s}",
        MapObjectMan_CountSaveEligible(fsys->mapObjMan), FIELD_SAVED_MAP_OBJECT_COUNT,
        MapObjectMan_CountSaveEligible(fsys->mapObjMan) > FIELD_SAVED_MAP_OBJECT_COUNT ? "true" : "false", occupied,
        DebugHashBytes(snapshot, SaveTableEntry_BodySize(overworld)),
        DebugHashBytes(SaveData_SaveTable(fsys->saveData, underground), SaveTableEntry_BodySize(underground)),
        SaveData_MiscSaveBlock_InitFlag(fsys->saveData) ? "true" : "false");
}

static void CmdSpawnMapObjects(const char *line, char *reply, size_t cap) {
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys || !fsys->mapObjMan) { ErrOut(reply, cap, "not in the field"); return; }
    long eligible = 0, clones = 0, follower = 0;
    JsonLong(line, "eligible", &eligible);
    JsonLong(line, "border_clones", &clones);
    JsonLong(line, "follower", &follower);
    if (eligible < 0 || clones < 0 || follower < 0 || follower > 1 || eligible + clones > 96) {
        ErrOut(reply, cap, "spawn_map_objects needs eligible and border_clones totalling at most 96"); return;
    }
    int x = PlayerAvatar_GetXPos(fsys->playerAvatar);
    int z = PlayerAvatar_GetZPos(fsys->playerAvatar);
    for (long i = 0; i < eligible + clones; i++) {
        MapObject *obj = MapObjectMan_AddMapObject(fsys->mapObjMan, x, z, 0,
            OBJ_EVENT_GFX_INVISIBLE, MOVEMENT_TYPE_NONE, fsys->location->mapHeaderID);
        if (!obj) { ErrOut(reply, cap, "map object manager is full"); return; }
        MapObject_SetLocalID(obj, DEBUG_MAP_OBJECT_LOCALID_BASE + (int)i);
        if (i >= eligible) MapObject_SetStatusFlagOn(obj, MAP_OBJ_STATUS_AUTO_BORDER_CLONE);
    }
    if (follower) {
        // The follower archive is not in every build, but the save predicate
        // keys on the local id, so an invisible object carrying it exercises
        // exactly the exclusion the real follower gets.
        MapObject *obj = MapObjectMan_AddMapObject(fsys->mapObjMan, x, z, 0,
            OBJ_EVENT_GFX_INVISIBLE, MOVEMENT_TYPE_NONE, fsys->location->mapHeaderID);
        if (!obj) { ErrOut(reply, cap, "map object manager is full"); return; }
        MapObject_SetLocalID(obj, LOCALID_FOLLOW_MON);
        sDebugFollowerSpawned = TRUE;
    }
    CmdSaveObjectsState(reply, cap);
}

static void CmdClearSpawnedMapObjects(char *reply, size_t cap) {
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys || !fsys->mapObjMan) { ErrOut(reply, cap, "not in the field"); return; }
    MapObject *obj = NULL;
    int idx = 0;
    while (MapObjectMan_FindObjectWithStatus(fsys->mapObjMan, &obj, &idx, MAP_OBJ_STATUS_0) == TRUE) {
        int lid = (int)MapObject_GetLocalID(obj);
        if ((lid >= DEBUG_MAP_OBJECT_LOCALID_BASE && lid < 0xE0)
            || (sDebugFollowerSpawned && lid == LOCALID_FOLLOW_MON)) MapObject_Delete(obj);
    }
    sDebugFollowerSpawned = FALSE;
    CmdSaveObjectsState(reply, cap);
}

static void CmdReloadScripts(const char *line, char *reply, size_t cap) {
    (void)line;
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys) { ErrOut(reply, cap, "not in the field"); return; }
    DebugReloadResult r = DEBUG_ReloadMapScripts();
    if (r.scriptRunning) { ErrOut(reply, cap, "a script is running; reload deferred until it finishes"); return; }
    if (!r.ok) { ErrOut(reply, cap, "reload failed: current map script or text bank unreadable"); return; }
    const char *mapName = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount, r.mapHeader);
    snprintf(reply, cap, "{\"ok\":true,\"map\":\"%s\",\"map_id\":%d,\"script_archive\":%u,\"text_bank\":%u,\"script_bytes\":%u,\"text_bytes\":%u}",
             mapName ? mapName : "MAP_HEADER_?", r.mapHeader, r.scriptArchive, r.textBank, r.scriptBytes, r.textBytes);
}

static const char *PhenomenonTypeName(enum PhenomenonType type) {
    switch (type) {
    case PHENOMENON_GRASS:  return "grass";
    case PHENOMENON_DUST:   return "dust";
    case PHENOMENON_WATER:  return "water";
    case PHENOMENON_SHADOW: return "shadow";
    default:                return "none";
    }
}

static void CmdSpawnPhenomenon(const char *line, char *reply, size_t cap) {
    char typeStr[32] = { 0 };
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys) { ErrOut(reply, cap, "not in the field"); return; }
    if (!JsonStr(line, "type", typeStr, sizeof(typeStr))) {
        ErrOut(reply, cap, "spawn_phenomenon needs type"); return;
    }
    enum PhenomenonType ptype = PHENOMENON_NONE;
    if (strcmp(typeStr, "grass") == 0) ptype = PHENOMENON_GRASS;
    else if (strcmp(typeStr, "dust") == 0) ptype = PHENOMENON_DUST;
    else if (strcmp(typeStr, "water") == 0) ptype = PHENOMENON_WATER;
    else if (strcmp(typeStr, "shadow") == 0) ptype = PHENOMENON_SHADOW;
    else { ErrOut(reply, cap, "unknown phenomenon type"); return; }

    long tx = 0, tz = 0;
    BOOL hasX = JsonLong(line, "x", &tx);
    BOOL hasZ = JsonLong(line, "z", &tz);
    BOOL hasCoords = (hasX && hasZ);

    if (!FieldPhenomena_DebugForceSpawn(fsys, ptype, hasCoords, (int)tx, (int)tz)) {
        ErrOut(reply, cap, "spawn_phenomenon failed"); return;
    }

    BOOL active = FALSE;
    enum PhenomenonType outType = PHENOMENON_NONE;
    int mapId = 0, outX = 0, outZ = 0, steps = 0;
    FieldPhenomena_GetState(&active, &outType, &mapId, &outX, &outZ, &steps);
    snprintf(reply, cap,
        "{\"ok\":true,\"active\":%s,\"type\":\"%s\",\"map\":%d,\"x\":%d,\"z\":%d,\"steps\":%d}",
        active ? "true" : "false", PhenomenonTypeName(outType), mapId, outX, outZ, steps);
}

static void CmdPhenomenonState(const char *line, char *reply, size_t cap) {
    (void)line;
    BOOL active = FALSE;
    enum PhenomenonType outType = PHENOMENON_NONE;
    int mapId = 0, outX = 0, outZ = 0, steps = 0;
    FieldPhenomena_GetState(&active, &outType, &mapId, &outX, &outZ, &steps);
    snprintf(reply, cap,
        "{\"ok\":true,\"active\":%s,\"type\":\"%s\",\"map\":%d,\"x\":%d,\"z\":%d,\"steps\":%d}",
        active ? "true" : "false", PhenomenonTypeName(outType), mapId, outX, outZ, steps);
}

static const char *FollowMonEmoteName(int emote) {
    switch (emote) {
    case FOLLOW_MON_EMOTE_EXCLAMATION: return "exclamation";
    case FOLLOW_MON_EMOTE_QUESTION: return "question";
    case FOLLOW_MON_EMOTE_HEART: return "heart";
    case FOLLOW_MON_EMOTE_MUSIC: return "music";
    case FOLLOW_MON_EMOTE_HAPPY: return "happy";
    case FOLLOW_MON_EMOTE_SWEAT: return "sweat";
    case FOLLOW_MON_EMOTE_ANGRY: return "angry";
    case FOLLOW_MON_EMOTE_POISON: return "poison";
    case FOLLOW_MON_EMOTE_SLEEPY: return "sleepy";
    case FOLLOW_MON_EMOTE_SURPRISE: return "surprise";
    default: return "none";
    }
}

static void CmdFollowerState(const char *line, char *reply, size_t cap) {
    (void)line;
    int fx = 0, fz = 0, fdir = DIR_NONE;
    FollowMon_GetPosition(&fx, &fz, &fdir);
    int sp = FollowMon_GetSpecies();
    const char *spName = sp > 0 ? Headless_NameOf(kHeadlessSpecies, kHeadlessSpeciesCount, sp) : "SPECIES_NONE";
    Out o = { reply, cap, 0 };
    OutFmt(&o, "{\"ok\":true,\"available\":%s,\"active\":%s,\"species\":%d,\"species_name\":\"%s\","
               "\"shiny\":%s,\"large\":%s,\"x\":%d,\"z\":%d,\"dir\":\"%s\",\"mood\":%d,\"hidden\":%s,"
               "\"waiting_to_emerge\":%s,\"release_effect\":%s}",
           FollowMon_IsAvailable() ? "true" : "false",
           FollowMon_IsActive() ? "true" : "false",
           sp,
           spName ? spName : "SPECIES_NONE",
           FollowMon_IsShiny() ? "true" : "false",
           FollowMon_IsLarge() ? "true" : "false",
           fx, fz,
           DirName(fdir),
           FollowMon_GetMood(),
           FollowMon_IsHidden() ? "true" : "false",
           FollowMon_IsWaitingToEmerge() ? "true" : "false",
           FollowMon_EmergeHasReleaseEffect() ? "true" : "false");
}

static void CmdFollowerTalk(const char *line, char *reply, size_t cap) {
    (void)line;
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (!fsys) { ErrOut(reply, cap, "not in the field"); return; }
    int emote = FOLLOW_MON_EMOTE_NONE;
    int mood = 0;
    char msg[192];
    memset(msg, 0, sizeof(msg));
    if (!FollowMon_HeadlessTalk(fsys, &emote, &mood, msg, (int)sizeof(msg))) {
        ErrOut(reply, cap, "follower not active or hidden");
        return;
    }
    Out o = { reply, cap, 0 };
    OutFmt(&o, "{\"ok\":true,\"emote\":%d,\"emote_name\":\"%s\",\"mood\":%d,\"message\":",
           emote, FollowMonEmoteName(emote), mood);
    OutJsonEscaped(&o, msg);
    OutFmt(&o, "}");
}

static void CmdSetFollower(const char *line, char *reply, size_t cap) {
    BOOL enabled = TRUE;
    if (!JsonBoolVal(line, "enabled", &enabled)) {
        ErrOut(reply, cap, "set_follower needs enabled bool");
        return;
    }
    SIM_Config_prj_GetConfig()->followerEnabled = enabled;
    snprintf(reply, cap, "{\"ok\":true,\"enabled\":%s}", SIM_Config_prj_FollowerEnabled() ? "true" : "false");
}

static const char *AdminWinStatusName(enum BattleAdminWinStatus status) {
    switch (status) {
    case BATTLE_ADMIN_WIN_AVAILABLE: return "available";
    case BATTLE_ADMIN_WIN_PENDING: return "pending";
    case BATTLE_ADMIN_WIN_FINISHED: return "finished";
    case BATTLE_ADMIN_WIN_LINK: return "link";
    case BATTLE_ADMIN_WIN_PLAYBACK: return "playback";
    case BATTLE_ADMIN_WIN_NO_WINNER: return "no_winner";
    case BATTLE_ADMIN_WIN_NO_BATTLE:
    default: return "no_battle";
    }
}

int HeadlessGame_Command(const char *line, char *reply, size_t cap) {
    char cmd[64];
    if (!JsonStr(line, "cmd", cmd, sizeof(cmd))) return 0;
    if (strcmp(cmd, "inspect") == 0) return HeadlessInspect_Handle(line, reply, cap);
    else if (strcmp(cmd, "main_tap") == 0) {
        long x, y;
        if (!JsonLong(line, "x", &x) || !JsonLong(line, "y", &y)
            || x < 0 || x >= SIM_WIDE_2D_WIDTH || y < 0 || y >= 192
            || !SIM_Wide_QueueMainTap((int)x, (int)y)) {
            ErrOut(reply, cap, "main_tap needs a visible touch-enabled canvas, valid coordinates and no pending tap");
        } else {
            snprintf(reply, cap, "{\"ok\":true}");
        }
    }
    else if (strcmp(cmd, "wide_layout") == 0) {
        int scene = SIM_Wide_GetScene();
        BOOL wide = SIM_Wide_IsWideLayout();
        int width = SIM_Wide_GetWide2DWidth();
        const char *name = "unknown";
        switch (scene) {
        case SIM_WIDE_SCENE_FIELD: name = "field"; break;
        case SIM_WIDE_SCENE_BATTLE: name = "battle"; break;
        case SIM_WIDE_SCENE_MENU: name = "menu"; break;
        case SIM_WIDE_SCENE_MENU_SINGLE: name = "menu_single"; break;
        }
        BattleLearnMoveWideState learn;
        BattleLearnMoveWide_GetState(&learn);
        snprintf(reply, cap, "{\"ok\":true,\"wide\":%s,\"scene\":\"%s\",\"canvas_width\":%d,"
                 "\"dual_screen\":%s,\"main_touch\":%s,\"panel_open\":%s,"
                 "\"learn_active\":%s,\"learn_review\":%s,\"learn_slot\":%d,\"learn_focus\":%d,"
                 "\"learn_hm_blocked\":%s,\"learn_contest\":%s,\"learn_contest_unlocked\":%s,\"learn_move\":%d}",
                 wide ? "true" : "false", name, width > 0 ? width : SIM_WIDE_CLASSIC_2D_WIDTH,
                 wide && scene == SIM_WIDE_SCENE_MENU ? "true" : "false",
                 SIM_Wide_MainTouchEnabled() ? "true" : "false", SIM_Wide_IsPanelOpen() ? "true" : "false",
                 learn.active ? "true" : "false", learn.screen == BATTLE_LEARN_MOVE_WIDE_REVIEW ? "true" : "false",
                 learn.active ? learn.selectedMoveSlot : -1, learn.active ? learn.focus : -1,
                 learn.hmBlocked ? "true" : "false", learn.contest ? "true" : "false",
                 learn.contestUnlocked ? "true" : "false", learn.moveToLearn);
    }
    else if (strcmp(cmd, "warp") == 0) CmdWarp(line, reply, cap);
    else if (strcmp(cmd, "archive_probe") == 0) CmdArchiveProbe(line, reply, cap);
    else if (strcmp(cmd, "reload_scripts") == 0) CmdReloadScripts(line, reply, cap);
    else if (strcmp(cmd, "reload_map") == 0) LiveReload_Command(line, reply, cap);
    else if (strcmp(cmd, "heal_party") == 0) CmdHealParty(reply, cap);
    else if (strcmp(cmd, "save") == 0) CmdSave(reply, cap);
    else if (strcmp(cmd, "set_party") == 0) CmdSetParty(line, reply, cap);
    else if (strcmp(cmd, "set_weather") == 0) CmdSetWeather(line, reply, cap);
    else if (strcmp(cmd, "run_script") == 0) CmdRunScript(line, reply, cap);
    else if (strcmp(cmd, "set_var") == 0) CmdSetVar(line, reply, cap);
    else if (strcmp(cmd, "set_flag") == 0) CmdSetFlag(line, reply, cap);
    else if (strcmp(cmd, "give_item") == 0) CmdGiveItem(line, reply, cap);
    else if (strcmp(cmd, "remove_item") == 0) CmdRemoveItem(line, reply, cap);
    else if (strcmp(cmd, "talk") == 0) CmdTalk(line, reply, cap);
    else if (strcmp(cmd, "objects") == 0) CmdObjects(line, reply, cap);
    else if (strcmp(cmd, "save_objects_state") == 0) CmdSaveObjectsState(reply, cap);
    else if (strcmp(cmd, "set_terrain_culling") == 0) {
        BOOL enabled = TRUE;
        if (!JsonBoolVal(line, "enabled", &enabled)) ErrOut(reply, cap, "set_terrain_culling needs enabled bool");
        else {
            SIM_Config_prj_GetConfig()->fieldTerrainCulling = enabled;
            snprintf(reply, cap, "{\"ok\":true,\"enabled\":%s}", SIM_Config_prj_FieldTerrainCulling() ? "true" : "false");
        }
    }
    else if (strcmp(cmd, "swap_active_camera") == 0) {
        // A copy at a different address, the way the shop and shake install
        // their own camera without touching the field's pointer.
        static Camera other;
        FieldSystem *fsys = DEBUG_GetFieldSystem();
        BOOL swapped = FALSE;
        if (!fsys) ErrOut(reply, cap, "not in the field");
        else {
            JsonBoolVal(line, "swapped", &swapped);
            if (swapped) { other = *fsys->camera; other.history = NULL; other.targetPos = NULL; Camera_SetAsActive(&other); }
            else Camera_SetAsActive(fsys->camera);
            snprintf(reply, cap, "{\"ok\":true,\"swapped\":%s}", swapped ? "true" : "false");
        }
    }
    else if (strcmp(cmd, "set_shadow_sun") == 0) {
        long milli = -1000; JsonLong(line, "y_milli", &milli);
        FxRemaster_SetTestSunY(milli < 0 ? -1.0f : milli / 1000.0f);
        snprintf(reply, cap, "{\"ok\":true}");
    }
    else if (strcmp(cmd, "terrain_cull_state") == 0) {
        TerrainCullStats stats = LandDataManager_GetTerrainCullStats();
        snprintf(reply, cap, "{\"ok\":true,\"eligible\":%d,\"considered\":%d,\"drawn\":%d,\"culled\":%d,\"fallback\":%d,\"shadow_kept\":%d}",
            stats.eligible, stats.considered, stats.drawn, stats.culled, stats.fallback, stats.shadowKept);
    }
    else if (strcmp(cmd, "spawn_map_objects") == 0) CmdSpawnMapObjects(line, reply, cap);
    else if (strcmp(cmd, "clear_spawned_map_objects") == 0) CmdClearSpawnedMapObjects(reply, cap);
    else if (strcmp(cmd, "snapshot_field") == 0) {
        FieldSystem *fsys = DEBUG_GetFieldSystem();
        if (!fsys) ErrOut(reply, cap, "not in the field");
        else if (!FieldSystem_SaveStateIfCommunicationOff(fsys)) ErrOut(reply, cap, "save refused: too many map objects on this map");
        else CmdSaveObjectsState(reply, cap);
    }
    else if (strcmp(cmd, "spawn_phenomenon") == 0) CmdSpawnPhenomenon(line, reply, cap);
    else if (strcmp(cmd, "phenomenon_state") == 0) CmdPhenomenonState(line, reply, cap);
    else if (strcmp(cmd, "follower_state") == 0) CmdFollowerState(line, reply, cap);
    else if (strcmp(cmd, "follower_talk") == 0) CmdFollowerTalk(line, reply, cap);
    else if (strcmp(cmd, "set_follower") == 0) CmdSetFollower(line, reply, cap);
    else if (strcmp(cmd, "battle_decide") == 0) {
        BattleDecision d; memset(&d, 0, sizeof(d)); d.target = -1; d.moveSlot = -1; long v;
        if (JsonLong(line, "battler", &v)) d.battler = (int)v;
        char act[32] = "move"; JsonStr(line, "action", act, sizeof(act));
        if (strcmp(act, "switch") == 0) d.action = BATTLE_DECISION_SWITCH; else if (strcmp(act, "item") == 0) d.action = BATTLE_DECISION_ITEM; else if (strcmp(act, "run") == 0) d.action = BATTLE_DECISION_RUN; else d.action = BATTLE_DECISION_MOVE;
        char mv[128]; if (JsonStr(line, "move", mv, sizeof(mv))) { const HeadlessName *mn = Headless_Lookup(kHeadlessMoves, kHeadlessMovesCount, mv); if (mn) d.moveId = mn->id; else if (mv[0] >= '0' && mv[0] <= '9') d.moveSlot = atoi(mv); }
        if (JsonLong(line, "move_index", &v)) d.moveSlot = (int)v;
        if (JsonLong(line, "target", &v)) d.target = (int)v;
        if (JsonLong(line, "party_slot", &v)) d.partySlot = (int)v;
        char it[128]; if (JsonStr(line, "item", it, sizeof(it))) { const HeadlessName *inm = Headless_Lookup(kHeadlessItems, kHeadlessItemsCount, it); if (inm) d.itemId = inm->id; }
        if (JsonLong(line, "item_id", &v)) d.itemId = (int)v;
        BOOL mega = FALSE; if (JsonBoolVal(line, "mega", &mega)) d.mega = mega;
        if (strcmp(act, "clear") == 0) BattleDecisions_Clear(d.battler); else BattleDecisions_Push(&d);
        snprintf(reply, cap, "{\"ok\":true,\"queued\":%d}", BattleDecisions_Count(d.battler));
    }
    else if (strcmp(cmd, "win_current_battle") == 0) {
        // The Application window's button, for tests: queues the win on the
        // live battle and reports why when there is nothing to win.
        enum BattleAdminWinStatus status = DEBUG_WinCurrentBattle();
        snprintf(reply, cap, "{\"ok\":%s,\"status\":\"%s\"}",
                 status == BATTLE_ADMIN_WIN_PENDING ? "true" : "false", AdminWinStatusName(status));
    }
    else if (strcmp(cmd, "battle_events") == 0) { char ev[8192]; BattleEvents_TakePending(ev, sizeof(ev)); snprintf(reply, cap, "{\"ok\":true,\"events\":%s}", ev); }
    else if (strcmp(cmd, "memory") == 0) {
        Out o = { reply, cap, 0 };
        OutFmt(&o, "{\"ok\":true,\"frame\":%llu,", SIM_Headless_FrameCount());
        OutMemory(&o);
        OutFmt(&o, "}");
    }
    else if (strcmp(cmd, "path") == 0) return HeadlessPath_Command(line, reply, cap);
    else if (strcmp(cmd, "changes") == 0) return HeadlessChanges_Command(line, reply, cap);
    else if (strcmp(cmd, "sound") == 0) return HeadlessSound_Command(line, reply, cap);
    else if (strcmp(cmd, "start_battle") == 0) return HeadlessBattle_Start(line, reply, cap);
    else if (strcmp(cmd, "spawn_phenomenon") == 0) CmdSpawnPhenomenon(line, reply, cap);
    else if (strcmp(cmd, "phenomenon_state") == 0) CmdPhenomenonState(line, reply, cap);
    else return 0;
    return 1;
}

// ---------------------------------------------------------------- state

int HeadlessGame_State(const char *line, char *reply, size_t cap) {
    Out o = { reply, cap, 0 };
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    OutFmt(&o, "{\"ok\":true,\"frame\":%llu", SIM_Headless_FrameCount());
    OutFmt(&o, ",\"overlay\":%d", sOverlayId);
    if (sBattleSys) {
        BattleContext *ctx = BattleSystem_GetBattleContext(sBattleSys);
        OutFmt(&o, ",\"app\":\"battle\",\"battle\":{\"turn\":%d,\"waiting\":%s,\"command\":%d,\"result_mask\":%d,\"admin_win\":\"%s\",\"battlers\":[",
          ctx ? ctx->totalTurns : 0,
          (ctx && ctx->command == BATTLE_CONTROL_COMMAND_SELECTION_INPUT) ? "true" : "false",
          ctx ? ctx->command : -1, BattleSystem_GetResultMask(sBattleSys),
          AdminWinStatusName(DEBUG_WinCurrentBattleStatus()));
        int max = BattleSystem_GetMaxBattlers(sBattleSys);
        for (int i = 0; i < max; i++) {
            const BattleMon *mon = ctx ? &ctx->battleMons[i] : NULL;
            if (!mon || mon->species == 0) continue;
            const char *sp = Headless_NameOf(kHeadlessSpecies, kHeadlessSpeciesCount, mon->species);
            const char *held = Headless_NameOf(kHeadlessItems, kHeadlessItemsCount, mon->heldItem);
            OutFmt(&o, "%s{\"battler\":%d,\"species\":\"%s\",\"species_id\":%d,\"level\":%d,\"hp\":%d,\"max_hp\":%d,\"held_item\":\"%s\",\"status\":%u,\"exp\":%u,\"form\":%d,\"mega\":%s,\"can_mega\":%s}",
              i ? "," : "", i, sp ? sp : "SPECIES_?", mon->species, mon->level, mon->curHP, (int)mon->maxHP, held ? held : "ITEM_NONE",
              mon->status, mon->exp, mon->formNum, ctx->megaEvolutionUsed[i] ? "true" : "false",
              (sBattleSys && Battler_CanMegaEvolve(sBattleSys, ctx, i)) ? "true" : "false");
        }
        OutFmt(&o, "]}");
    } else if (fsys) {
        int header = fsys->location ? fsys->location->mapHeaderID : -1;
        const char *mapName = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount, header);
        OutFmt(&o, ",\"app\":\"field\",\"map\":\"%s\",\"map_id\":%d", mapName ? mapName : "MAP_HEADER_?", header);
        // field_ready: the map is running and no field task (script, battle return,
        // warp) is active, i.e. start_battle is accepted (headless_battle.c).
        OutFmt(&o, ",\"field_ready\":%s", (fsys->task == NULL && FieldSystem_IsRunningFieldMap(fsys)) ? "true" : "false");
        if (fsys->playerAvatar) {
            const VecFx32 *pos = PlayerAvatar_GetPos(fsys->playerAvatar);
            OutFmt(&o, ",\"player\":{\"x\":%d,\"z\":%d,\"dir\":\"%s\",\"pos_fx\":[%d,%d,%d]}",
              PlayerAvatar_GetXPos(fsys->playerAvatar), PlayerAvatar_GetZPos(fsys->playerAvatar),
              DirName(PlayerAvatar_GetFacingDir(fsys->playerAvatar)),
              pos ? pos->x : 0, pos ? pos->y : 0, pos ? pos->z : 0);
        }
        // Running script + message box, via the script manager if a script task is active.
        ScriptManager *sm = NULL;
        if (fsys->task) {
            void *env = FieldTask_GetEnv(fsys->task);
            if (env && ((ScriptManager *)env)->magic == SCRIPT_MANAGER_MAGIC_NUMBER) sm = env;
        }
        if (sm) {
            ScriptContext *ctx = sm->ctx[SCRIPT_CONTEXT_MAIN];
            long offset = -1;
            if (ctx && ctx->scripts && ctx->scriptPtr) offset = (long)(ctx->scriptPtr - ctx->scripts);
            OutFmt(&o, ",\"script\":{\"id\":%d,\"offset\":%ld}", sm->scriptID, offset);
            OutFmt(&o, ",\"message_waiting\":%s", sm->isMsgBoxOpen ? "true" : "false");
        } else {
            OutFmt(&o, ",\"script\":null,\"message_waiting\":false");
        }
        // Signpost dialogue (signboards, town maps, gym signs) does not use
        // the message box, so message_waiting stays false while it is on
        // screen and a scenario waiting on it would time out concluding
        // the talk opened nothing. Report the signpost window state too.
        OutFmt(&o, ",\"signpost_active\":%s", (fsys->signpost && fsys->signpost->active) ? "true" : "false");
    } else {
        OutFmt(&o, ",\"app\":\"other\"");
    }

    // Party: always reported (species, level, hp, held item).
    SaveData *save = SaveData_Ptr();
    if (save) {
        Party *party = SaveData_GetParty(save);
        OutFmt(&o, ",\"party\":[");
        int count = party ? Party_GetCurrentCount(party) : 0;
        for (int i = 0; i < count; i++) {
            Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);
            if (!mon) continue;
            u32 species = Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL);
            u32 level = Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL);
            u32 hp = Pokemon_GetValue(mon, MON_DATA_HP, NULL);
            u32 maxHp = Pokemon_GetValue(mon, MON_DATA_MAX_HP, NULL);
            u32 held = Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL);
            const char *sp = Headless_NameOf(kHeadlessSpecies, kHeadlessSpeciesCount, (int)species);
            const char *hi = Headless_NameOf(kHeadlessItems, kHeadlessItemsCount, (int)held);
            OutFmt(&o, "%s{\"species\":\"%s\",\"species_id\":%u,\"level\":%u,\"hp\":%u,\"max_hp\":%u,\"held_item\":\"%s\",\"form\":%u,\"moves\":[",
              i ? "," : "", sp ? sp : "SPECIES_?", species, level, hp, maxHp, hi ? hi : "ITEM_NONE",
              (u32)Pokemon_GetValue(mon, MON_DATA_FORM, NULL));
            for (int m = 0; m < 4; m++) {
                u32 move = Pokemon_GetValue(mon, MON_DATA_MOVE1 + m, NULL);
                const char *mv = Headless_NameOf(kHeadlessMoves, kHeadlessMovesCount, (int)move);
                OutFmt(&o, "%s\"%s\"", m ? "," : "", mv ? mv : "MOVE_NONE");
            }
            OutFmt(&o, "]}");
        }
        OutFmt(&o, "]");
    }

    // Requested vars/flags.
    char name[160];
    if (strstr(line, "\"vars\"")) {
        OutFmt(&o, ",\"vars\":{");
        int first = 1;
        for (int i = 0; JsonStrArrayItem(line, "vars", i, name, sizeof(name)); i++) {
            const HeadlessName *v = Headless_Lookup(kHeadlessVars, kHeadlessVarsCount, name);
            long val = -1;
            if (v && fsys) val = FieldSystem_TryGetVar(fsys, (u16)v->id);
            else if (v && save) val = *VarsFlags_GetVarAddress(SaveData_GetVarsFlags(save), (u16)v->id);
            OutFmt(&o, "%s\"%s\":%ld", first ? "" : ",", name, val);
            first = 0;
        }
        OutFmt(&o, "}");
    }
    if (strstr(line, "\"flags\"")) {
        OutFmt(&o, ",\"flags\":{");
        int first = 1;
        for (int i = 0; JsonStrArrayItem(line, "flags", i, name, sizeof(name)); i++) {
            const HeadlessName *f = Headless_Lookup(kHeadlessFlags, kHeadlessFlagsCount, name);
            BOOL val = FALSE;
            if (f && fsys) val = FieldSystem_CheckFlag(fsys, (u16)f->id);
            else if (f && save) val = VarsFlags_CheckFlag(SaveData_GetVarsFlags(save), (u16)f->id);
            OutFmt(&o, "%s\"%s\":%s", first ? "" : ",", name, val ? "true" : "false");
            first = 0;
        }
        OutFmt(&o, "}");
    }
    // Requested memory: {"memory":true} -> heaps (size/used/peak) + VRAM.
    if (strstr(line, "\"memory\"")) {
        OutFmt(&o, ",");
        OutMemory(&o);
    }
    // Requested random state, so a test can prove a rejected spec moved nothing.
    if (strstr(line, "\"seed\"")) {
        OutFmt(&o, ",\"seed\":{\"lcrng\":%u,\"battle_override\":%u}",
            LCRNG_GetSeed(), BattleEvents_GetSeedOverride());
    }
    // Requested bag counts: {"bag":["ITEM_X",...]}
    if (strstr(line, "\"bag\"")) {
        OutFmt(&o, ",\"bag\":{");
        int first = 1;
        Bag *bag = save ? SaveData_GetBag(save) : NULL;
        for (int i = 0; JsonStrArrayItem(line, "bag", i, name, sizeof(name)); i++) {
            const HeadlessName *it = Headless_Lookup(kHeadlessItems, kHeadlessItemsCount, name);
            long qty = (it && bag) ? Bag_GetItemQuantity(bag, (u16)it->id, HEAP_ID_SYSTEM) : -1;
            OutFmt(&o, "%s\"%s\":%ld", first ? "" : ",", name, qty);
            first = 0;
        }
        OutFmt(&o, "}");
    }
    OutFmt(&o, "}");
    return 1;
}
