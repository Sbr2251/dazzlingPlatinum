// "Mark this moment", game side. The simulator (sim_mark.cpp) owns the
// key, the picture, the input ring and the files; this file owns the two
// questions only the game can answer: what is happening now, and what
// save would put an agent back in this place.
//
// A save is only honest while the player can walk freely, so the game
// keeps that moment in memory. It takes one when a field task, a child
// application or a screen fade is about to start from a free field, and
// one when the field becomes free again; a mark in the Bag or a battle
// therefore carries the moment just before the menu or the battle, not a
// periodic guess. The per-frame work is a few pointer checks, and the
// snapshot itself (a copy of the flat save data, the map objects, a copy
// of the flash and the block checksums) is measured into every mark.
//
// Nothing here writes save.bin or touches live state. The image comes
// from SaveData_BuildImageCopy on private copies, the map objects go
// into the copy rather than the live save data, and the Poketch save
// event an in-game save sends is skipped on purpose: its only listener is
// the Dot Artist, and running it would change the save data in memory.
#include <nitro.h>
#include <SDL3/SDL_timer.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <simulator/sim_headless.h>
#include <simulator/sim_mark.h>

#include "constants/savedata/save_table.h"
#include "generated/pokemon_data_params.h"
#include "headless_names.h"

#include "port/debug_field.h"
#include "port/headless_game.h"
#include "port/mark_game.h"
#include "port/sim_config_prj.h"

#include "bag.h"
#include "brightness_controller.h"
#include "field/field_system.h"
#include "field_overworld_state.h"
#include "field_system.h"
#include "field_task.h"
#include "game_options.h"
#include "location.h"
#include "map_header.h"
#include "map_object.h"
#include "math_util.h"
#include "overlay005/follow_mon.h"
#include "overlay_manager.h"
#include "party.h"
#include "play_time.h"
#include "player_avatar.h"
#include "pokemon.h"
#include "rtc.h"
#include "save_player.h"
#include "savedata.h"
#include "screen_fade.h"
#include "script_manager.h"
#include "trainer_info.h"
#include "vars_flags.h"

#include "battle/battle_controller_player.h"
#include "battle/battle_context.h"
#include "battle/battle_system.h"

// Overlay ids are all zero in the port, so an application is named by the
// functions in its template. Only the ones a player can mark are listed.
extern BOOL BagApplication_Main(ApplicationManager *, int *);
extern BOOL JournalController_Main(ApplicationManager *, int *);
extern BOOL BoxAppMan_Main(ApplicationManager *, int *);
extern BOOL TownMap_Main(ApplicationManager *, int *);
extern BOOL OptionsMenu_Main(ApplicationManager *, int *);
extern BOOL TrainerCaseApp_Main(ApplicationManager *, int *);
extern BOOL PokedexMain_Main(ApplicationManager *, int *);
extern const ApplicationManagerTemplate gPokemonPartyAppTemplate;
extern const ApplicationManagerTemplate gPokemonSummaryScreenApp;
extern const ApplicationManagerTemplate gBattleApplicationTemplate;
extern const ApplicationManagerTemplate gTitleScreenAppTemplate;
extern const ApplicationManagerTemplate gOpeningCutsceneAppTemplate;
extern const ApplicationManagerTemplate gMainMenuAppTemplate;
extern const ApplicationManagerTemplate gGameStartLoadSaveAppTemplate;
extern const ApplicationManagerTemplate gGameStartNewSaveAppTemplate;
extern const ApplicationManagerTemplate gGameStartRowanIntroAppTemplate;
extern const ApplicationManagerTemplate gFieldSystemNewGameTemplate;
extern const ApplicationManagerTemplate gFieldSystemContinueTemplate;
static const ApplicationManagerTemplate *sTopApplication;
void MarkGame_SetTopApplication(const void *template) { sTopApplication = template; }


#define MARK_FLASH_SIZE (512 * 1024)

// ------------------------------------------------------------------ buffer

typedef struct {
    char *buf;
    size_t cap, len;
} Out;

static void Put(Out *o, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    va_list measure;
    va_copy(measure, ap);
    int n = vsnprintf(NULL, 0, fmt, measure);
    va_end(measure);
    if (n < 0) {
        va_end(ap);
        return;
    }
    if (o->len + (size_t)n + 1 > o->cap) {
        size_t cap = o->cap ? o->cap : 8192;
        while (o->len + (size_t)n + 1 > cap) cap *= 2;
        char *next = realloc(o->buf, cap);
        if (!next) {
            va_end(ap);
            return;
        }
        o->buf = next;
        o->cap = cap;
    }
    vsnprintf(o->buf + o->len, o->cap - o->len, fmt, ap);
    va_end(ap);
    o->len += (size_t)n;
}

static void PutEscaped(Out *o, const char *s)
{
    Put(o, "\"");
    for (const unsigned char *p = (const unsigned char *)(s ? s : ""); *p; p++) {
        if (*p == '"' || *p == '\\') Put(o, "\\%c", (char)*p);
        else if (*p == '\n') Put(o, "\\n");
        else if (*p >= 0x20) Put(o, "%c", (char)*p);
    }
    Put(o, "\"");
}

static const char *Bool(int v) { return v ? "true" : "false"; }
static const char *DirName(int dir)
{
    const char *n = Headless_NameOf(kHeadlessDirs, kHeadlessDirsCount, dir);
    return n ? n : "DIR_NONE";
}
static const char *MapName(int header)
{
    const char *n = header >= 0 ? Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount, header) : NULL;
    return n ? n : "MAP_HEADER_?";
}
static double NowMs(void) { return (double)SDL_GetTicksNS() / 1e6; }

// ---------------------------------------------------------------- snapshot

typedef struct {
    BOOL valid;
    unsigned long long frame;
    int map, x, z, dir;
    char reason[40];
    char clock[32];
    double ms;
    SaveData *copy;     // the save data the image was built from
    u8 *image;
} Snapshot;

static Snapshot sSnapshot;
static FieldSystem *sSeenField;
static BOOL sWasFree;
static unsigned long long sSnapshotAttempts;

static void ClockNow(char *out, size_t cap)
{
    RTCDate date;
    RTCTime time;
    GetCurrentDateTime(&date, &time);
    snprintf(out, cap, "%04u-%02u-%02uT%02u:%02u:%02u",
             date.year + 2000, date.month, date.day, time.hour, time.minute, time.second);
}

// The player can walk freely, or the plain reason they cannot. This is
// the game's own input condition (HandleFieldInput) plus the things that
// make a save dishonest even though input still runs: a fade, a signpost,
// a battle, and the communication maps an in-game save skips.
static const char *BusyReason(FieldSystem *fsys)
{
    if (Headless_GetBattleSystem()) return "battle";
    if (!fsys) return "no field";
    if (!fsys->playerAvatar || !fsys->location || !fsys->mapObjMan || !fsys->saveData) return "field starting";
    switch (fsys->location->mapHeaderID) {
    case MAP_HEADER_UNION_ROOM:
    case MAP_HEADER_COMMUNICATION_CLUB_COLOSSEUM_2P:
    case MAP_HEADER_COMMUNICATION_CLUB_COLOSSEUM_4P:
        return "communication map";
    default:
        break;
    }
    if (FieldSystem_HasChildProcess(fsys)) return "menu or application";
    if (!FieldSystem_IsRunningFieldMap(fsys)) return "map change";
    if (fsys->task) return "field task";
    if (fsys->processManager && fsys->processManager->pause) return "field paused";
    if (fsys->signpost && fsys->signpost->active) return "signpost";
    if (!IsScreenFadeDone() || !BrightnessController_IsTransitionComplete(BRIGHTNESS_BOTH_SCREENS)) return "fade";
    return NULL;
}

static void ClearSnapshot(void)
{
    free(sSnapshot.copy);
    free(sSnapshot.image);
    memset(&sSnapshot, 0, sizeof(sSnapshot));
}

static BOOL TakeSnapshot(FieldSystem *fsys, const char *reason)
{
    if (!SIM_Mark_Enabled() || BusyReason(fsys)) return FALSE;
    sSnapshotAttempts++;
    if (getenv("SIM_DEBUG_MARK_SNAPSHOT_FAIL")) return FALSE;   // the unsaveable-map test
    double t0 = NowMs();
    SaveData *copy = malloc(sizeof(SaveData));
    u8 *image = malloc(MARK_FLASH_SIZE);
    if (!copy || !image) {
        free(copy);
        free(image);
        return FALSE;
    }
    *copy = *fsys->saveData;    // flat: no pointers anywhere in SaveData

    // What FieldSystem_SaveObjectsAndLocation records, into the copy. A
    // map with more objects than the save holds keeps the older snapshot,
    // because the game itself refuses to save there.
    int count = 0;
    MapObjectSave *objects = ((FieldOverworldSave *)SaveData_GetFieldOverworldSave(copy))->unk_00;
    if (!MapObjectMan_SaveAll(fsys, fsys->mapObjMan, objects, FIELD_SAVED_MAP_OBJECT_COUNT, &count)) {
        free(copy);
        free(image);
        return FALSE;
    }
    Location *location = FieldOverworldState_GetPlayerLocation(SaveData_GetFieldOverworldState(copy));
    location->x = PlayerAvatar_GetXPos(fsys->playerAvatar);
    location->z = PlayerAvatar_GetZPos(fsys->playerAvatar);
    location->warpId = WARP_ID_NONE;
    location->faceDirection = PlayerAvatar_GetFacingDir(fsys->playerAvatar);

    if (!SIM_SaveFlash_Read(0, image, MARK_FLASH_SIZE)
        || !SaveData_BuildImageCopy(copy, image, MARK_FLASH_SIZE)) {
        free(copy);
        free(image);
        return FALSE;
    }
    ClearSnapshot();
    sSnapshot.valid = TRUE;
    sSnapshot.frame = SIM_Headless_FrameCount();
    sSnapshot.map = fsys->location->mapHeaderID;
    sSnapshot.x = location->x;
    sSnapshot.z = location->z;
    sSnapshot.dir = location->faceDirection;
    snprintf(sSnapshot.reason, sizeof(sSnapshot.reason), "%s", reason);
    ClockNow(sSnapshot.clock, sizeof(sSnapshot.clock));
    sSnapshot.copy = copy;
    sSnapshot.image = image;
    sSnapshot.ms = NowMs() - t0;
    return TRUE;
}

void MarkGame_BeforeFieldTask(FieldSystem *fieldSystem)
{
    if (fieldSystem == sSeenField || !sSeenField) TakeSnapshot(fieldSystem, "before field task");
}
void MarkGame_BeforeChildProcess(FieldSystem *fieldSystem)
{
    if (fieldSystem == sSeenField || !sSeenField) TakeSnapshot(fieldSystem, "before menu or battle");
}
void MarkGame_BeforeScreenFade(void)
{
    TakeSnapshot(DEBUG_GetFieldSystem(), "before fade");
}

void MarkGame_FrameHook(void)
{
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    if (fsys != sSeenField) {
        // A new field is a new game or a Continue: the old game's free
        // moment must never turn up in this one's marks.
        sSeenField = fsys;
        sWasFree = FALSE;
        if (fsys) ClearSnapshot();
    }
    BOOL freeNow = fsys && !BusyReason(fsys);
    // Once per free transition, even when it fails: a map with more
    // objects than a save holds must not pay for a copy every frame.
    // The next task, menu or fade hook tries again.
    if (freeNow && !sWasFree) TakeSnapshot(fsys, "field became free");
    sWasFree = freeNow;
}

// -------------------------------------------------------------------- state

static ScriptManager *ActiveScript(FieldSystem *fsys)
{
    // The whole task chain: a script can be waiting below a map change or
    // a battle it called, and it is still the script that is running.
    for (FieldTask *task = fsys ? fsys->task : NULL; task; task = task->prev) {
        void *env = FieldTask_GetEnv(task);
        if (env && ((ScriptManager *)env)->magic == SCRIPT_MANAGER_MAGIC_NUMBER) return env;
    }
    return NULL;
}

static const char *ChildAppName(FieldSystem *fsys)
{
    if (!fsys || !fsys->processManager || !fsys->processManager->child) return NULL;
    OverlayFunc main = fsys->processManager->child->template.main;
    if (main == BagApplication_Main) return "bag";
    if (main == gPokemonPartyAppTemplate.main) return "party";
    if (main == gPokemonSummaryScreenApp.main) return "pokemon_summary";
    if (main == gBattleApplicationTemplate.main) return "battle";
    if (main == JournalController_Main) return "journal";
    if (main == BoxAppMan_Main) return "pc_boxes";
    if (main == TownMap_Main) return "town_map";
    if (main == OptionsMenu_Main) return "options";
    if (main == TrainerCaseApp_Main) return "trainer_case";
    if (main == PokedexMain_Main) return "pokedex";
    return "application";
}

static const char *TopAppName(void)
{
    if (sTopApplication == &gTitleScreenAppTemplate) return "title";
    if (sTopApplication == &gOpeningCutsceneAppTemplate) return "opening_cutscene";
    if (sTopApplication == &gMainMenuAppTemplate) return "main_menu";
    if (sTopApplication == &gGameStartLoadSaveAppTemplate) return "loading_save";
    if (sTopApplication == &gGameStartNewSaveAppTemplate) return "new_game";
    if (sTopApplication == &gGameStartRowanIntroAppTemplate) return "rowan_intro";
    if (sTopApplication == &gFieldSystemNewGameTemplate) return "field_new_game";
    if (sTopApplication == &gFieldSystemContinueTemplate) return "field_continue";
    return NULL;
}

static void PutParty(Out *o, SaveData *save)
{
    Party *party = save ? SaveData_GetParty(save) : NULL;
    int count = party ? Party_GetCurrentCount(party) : 0;
    Put(o, "[");
    for (int i = 0; i < count; i++) {
        Pokemon *mon = Party_GetPokemonBySlotIndex(party, i);
        if (!mon) continue;
        u32 species = Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL);
        const char *sp = Headless_NameOf(kHeadlessSpecies, kHeadlessSpeciesCount, (int)species);
        const char *held = Headless_NameOf(kHeadlessItems, kHeadlessItemsCount,
                                           (int)Pokemon_GetValue(mon, MON_DATA_HELD_ITEM, NULL));
        Put(o, "%s{\"species\":\"%s\",\"species_id\":%u,\"level\":%u,\"hp\":%u,\"max_hp\":%u,"
               "\"held_item\":\"%s\",\"form\":%u,\"status\":%u,\"exp\":%u,\"moves\":[",
            i ? "," : "", sp ? sp : "SPECIES_?", species,
            (u32)Pokemon_GetValue(mon, MON_DATA_LEVEL, NULL),
            (u32)Pokemon_GetValue(mon, MON_DATA_HP, NULL),
            (u32)Pokemon_GetValue(mon, MON_DATA_MAX_HP, NULL),
            held ? held : "ITEM_NONE",
            (u32)Pokemon_GetValue(mon, MON_DATA_FORM, NULL),
            (u32)Pokemon_GetValue(mon, MON_DATA_STATUS, NULL),
            (u32)Pokemon_GetValue(mon, MON_DATA_EXPERIENCE, NULL));
        for (int m = 0; m < 4; m++) {
            const char *mv = Headless_NameOf(kHeadlessMoves, kHeadlessMovesCount,
                                             (int)Pokemon_GetValue(mon, MON_DATA_MOVE1 + m, NULL));
            Put(o, "%s\"%s\"", m ? "," : "", mv ? mv : "MOVE_NONE");
        }
        Put(o, "]}");
    }
    Put(o, "]");
}

// Story variables and flags that are set, by name. Aliases share an id, so
// the first name for an id wins and the folder never lists a flag twice.
static void PutVarsFlags(Out *o, FieldSystem *fsys, SaveData *save)
{
    VarsFlags *vf = SaveData_GetVarsFlags(save);
    Put(o, "\"vars\":{");
    int first = 1, lastId = -1;
    for (int i = 0; i < kHeadlessVarsCount; i++) {
        int id = kHeadlessVars[i].id;
        if (id == lastId) continue;
        lastId = id;
        long value;
        if (id >= VARS_START && id < VARS_END) value = *VarsFlags_GetVarAddress(vf, (u16)id);
        else if (fsys && ActiveScript(fsys) && id >= SCRIPT_LOCAL_VARS_START && id <= SCRIPT_LOCAL_VARS_END)
            value = FieldSystem_TryGetVar(fsys, (u16)id);
        else continue;
        if (!value) continue;
        Put(o, "%s\"%s\":%ld", first ? "" : ",", kHeadlessVars[i].name, value);
        first = 0;
    }
    Put(o, "},\"flags\":[");
    first = 1;
    lastId = -1;
    for (int i = 0; i < kHeadlessFlagsCount; i++) {
        int id = kHeadlessFlags[i].id;
        if (id == lastId) continue;
        lastId = id;
        if (id <= 0 || id >= NUM_FLAGS || !VarsFlags_CheckFlag(vf, (u16)id)) continue;
        Put(o, "%s\"%s\"", first ? "" : ",", kHeadlessFlags[i].name);
        first = 0;
    }
    Put(o, "]");
}

static void PutBag(Out *o, SaveData *save)
{
    Bag *bag = SaveData_GetBag(save);
    const BagItem *pockets[] = { bag->items, bag->keyItems, bag->tmHms, bag->mail,
                                 bag->medicine, bag->berries, bag->pokeballs, bag->battleItems };
    const int sizes[] = { ITEM_POCKET_SIZE, KEY_ITEM_POCKET_SIZE, TMHM_POCKET_SIZE, MAIL_POCKET_SIZE,
                          MEDICINE_POCKET_SIZE, BERRY_POCKET_SIZE, POKEBALL_POCKET_SIZE, BATTLE_ITEM_POCKET_SIZE };
    Put(o, "{");
    int first = 1;
    for (size_t p = 0; p < sizeof(pockets) / sizeof(pockets[0]); p++)
        for (int i = 0; i < sizes[p]; i++) {
            if (!pockets[p][i].item || !pockets[p][i].quantity) continue;
            const char *name = Headless_NameOf(kHeadlessItems, kHeadlessItemsCount, pockets[p][i].item);
            Put(o, "%s\"%s\":%u", first ? "" : ",", name ? name : "ITEM_?", pockets[p][i].quantity);
            first = 0;
        }
    Put(o, "}");
}

static void PutSettings(Out *o, SaveData *save)
{
    SIM_Config_prj_type *c = SIM_Config_prj_GetConfig();
    Put(o, "\"project_settings\":{"
           "\"60Fps\":%s,\"60FpsSpeedFix\":%s,\"BattleInstantAnimations\":%s,\"BattleFastPacing\":%s,"
           "\"FieldFastRebuild\":%s,\"MegaCinematicShort\":%s,\"HiResText\":%s,\"ArenaContext\":%s,"
           "\"WeatherLightning\":%s,\"SceneLights\":%s,\"SpriteRimLight\":%s,\"OverworldCinematics\":%s,"
           "\"WeatherFx\":%s,\"WaterReflections\":%s,\"RemasteredGraphics\":%s,\"ParticleBoost\":%s,"
           "\"ParticleBoostDensity\":%d,\"FieldTerrainCulling\":%s,\"FieldLoadRadius\":%d,"
           "\"DebugWideCamera\":%s,\"Gen5FieldCamera\":%s,\"BattleHud\":%s,\"BattleHudStyle\":\"%s\","
           "\"BattleSpriteSizing\":\"%s\",\"FollowerEnabled\":%s,\"PhenomenaEnabled\":%s,"
           "\"WalkThroughWalls\":%s,\"DisableRandomEncounters\":%s,\"RunFromTrainerBattles\":%s},"
           "\"effective\":{\"follower\":%s,\"gen5_field_camera\":%s,\"remastered_graphics\":%s,"
           "\"field_load_radius\":%d,\"debug_wide_camera\":%s,\"battle_fast_pacing\":%s,"
           "\"field_terrain_culling\":%s,\"double_step\":%s}",
        Bool(c->enable60fps), Bool(c->enable60fpsSpeedFix), Bool(c->battleInstantAnimations),
        Bool(c->battleFastPacing), Bool(c->fieldFastRebuild), Bool(c->megaCinematicShort),
        Bool(c->hiResText), Bool(c->arenaContext), Bool(c->weatherLightning), Bool(c->sceneLights),
        Bool(c->spriteRimLight), Bool(c->overworldCinematics), Bool(c->weatherFx),
        Bool(c->waterReflections), Bool(c->remasteredGraphics), Bool(c->particleBoost),
        c->particleBoostDensity, Bool(c->fieldTerrainCulling), c->fieldLoadRadius,
        Bool(c->debugWideCamera), Bool(c->gen5FieldCamera), Bool(c->battleHud),
        c->battleHudStyleHd ? "hd" : "pixel",
        c->battleSpriteSizingHeight ? "height" : "classic",
        Bool(c->followerEnabled), Bool(c->phenomenaEnabled), Bool(c->walkThroughWalls),
        Bool(c->disableRandomEncounters), Bool(c->runFromTrainerBattles),
        Bool(SIM_Config_prj_FollowerEnabled()), Bool(SIM_Config_prj_Gen5FieldCamera()),
        Bool(SIM_Config_prj_RemasteredGraphics()), SIM_Config_prj_FieldLoadRadius(),
        Bool(SIM_Config_prj_DebugWideCamera()), Bool(SIM_Config_prj_BattleFastPacing()),
        Bool(SIM_Config_prj_FieldTerrainCulling()), Bool(SIM_Config_prj_DoubleStep()));
    if (save) {
        Options *opt = SaveData_GetOptions(save);
        Put(o, ",\"options\":{\"text_speed\":%d,\"battle_scene\":%d,\"battle_style\":%d,"
               "\"button_mode\":%d,\"frame\":%d,\"sound_mode\":%d}",
            Options_TextSpeed(opt), Options_BattleScene(opt), Options_BattleStyle(opt),
            Options_ButtonMode(opt), Options_Frame(opt), Options_SoundMode(opt));
    }
}

int MarkGame_Capture(SimMarkGameCapture *out)
{
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    BattleSystem *battle = Headless_GetBattleSystem();
    SaveData *save = fsys && fsys->saveData ? fsys->saveData : SaveData_Ptr();
    unsigned long long frame = SIM_Headless_FrameCount();
    const char *busy = BusyReason(fsys);

    // A free field saves this exact frame. Anything else keeps the free
    // moment the game already holds, however long ago it was.
    BOOL exact = !busy && TakeSnapshot(fsys, "the marked frame");
    if (sSnapshot.valid) {
        out->save = malloc(MARK_FLASH_SIZE);
        if (out->save) {
            memcpy(out->save, sSnapshot.image, MARK_FLASH_SIZE);
            out->saveSize = MARK_FLASH_SIZE;
        }
        out->exact = exact;
        out->saveFrame = sSnapshot.frame;
        out->snapshotMs = sSnapshot.ms;
    }

    int childOverlay = -1;
    if (fsys && fsys->processManager && fsys->processManager->child)
        childOverlay = (int)fsys->processManager->child->template.overlayID;
    const char *child = ChildAppName(fsys);
    const char *detail = battle ? "battle" : child ? child : fsys ? NULL : TopAppName();
    const char *app = battle ? "battle" : child ? "menu" : fsys ? "field" : "other";
    snprintf(out->app, sizeof(out->app), "%s", app);

    int header = fsys && fsys->location ? fsys->location->mapHeaderID : -1;
    if (fsys && fsys->playerAvatar)
        snprintf(out->where, sizeof(out->where), "%s (%d, %d)%s%s", MapName(header),
                 PlayerAvatar_GetXPos(fsys->playerAvatar), PlayerAvatar_GetZPos(fsys->playerAvatar),
                 battle ? ", in a battle" : detail ? ", in the " : "", detail && !battle ? detail : "");
    else
        snprintf(out->where, sizeof(out->where), "%s", detail ? detail : app);

    char clock[32];
    ClockNow(clock, sizeof(clock));
    Out o = { NULL, 0, 0 };
    Put(&o, "{\"app\":\"%s\",\"app_detail\":", app);
    if (detail) PutEscaped(&o, detail); else Put(&o, "null");
    Put(&o, ",\"overlay\":%d,\"child_overlay\":%d,\"clock\":\"%s\",\"time_of_day\":%d,\"snapshot_attempts\":%llu,"
            "\"busy\":", Headless_GetOverlay(), childOverlay, clock, (int)GetTimeOfDay(), sSnapshotAttempts);
    if (busy) PutEscaped(&o, busy); else Put(&o, "null");
    Put(&o, ",\"fade_active\":%s,\"rng\":{\"lcrng\":%u},", Bool(!IsScreenFadeDone() || !BrightnessController_IsTransitionComplete(BRIGHTNESS_BOTH_SCREENS)), LCRNG_GetSeed());
    PutSettings(&o, fsys || battle ? save : NULL);

    // The save, said plainly. An agent must never have to guess whether
    // save.sav is the picture or the moment before it.
    Put(&o, ",\"save\":");
    if (!sSnapshot.valid) {
        Put(&o, "{\"present\":false,\"exact\":false,\"why\":\"no moment could be saved yet: "
                "the player has not stood in the field with control of the character\"}");
    } else {
        Put(&o, "{\"present\":true,\"exact\":%s,\"frame\":%llu,\"frames_earlier\":%llu,"
                "\"map\":\"%s\",\"map_id\":%d,\"x\":%d,\"z\":%d,\"dir\":\"%s\",\"clock\":\"%s\","
                "\"taken\":\"%s\",\"why\":",
            Bool(exact), sSnapshot.frame,
            frame > sSnapshot.frame ? frame - sSnapshot.frame : 0,
            MapName(sSnapshot.map), sSnapshot.map, sSnapshot.x, sSnapshot.z,
            DirName(sSnapshot.dir), sSnapshot.clock, sSnapshot.reason);
        if (exact && fsys && fsys->playerAvatar && PlayerAvatar_GetMoveState(fsys->playerAvatar))
            PutEscaped(&o, "the player could walk freely, so the save is the marked frame; "
                           "a save holds whole tiles, so it stands on the tile the step was "
                           "walking onto while the picture shows the step itself");
        else if (exact) PutEscaped(&o, "the player could walk freely, so the save is the marked frame");
        else {
            char why[256];
            snprintf(why, sizeof(why), busy
                     ? "the game cannot be saved during %s, so the save is the last moment "
                       "the player could walk freely, %llu frames earlier"
                     : "this map has more objects than a save holds%s, so the save is the last "
                       "moment the game could record, %llu frames earlier",
                     busy ? busy : "", frame > sSnapshot.frame ? frame - sSnapshot.frame : 0);
            PutEscaped(&o, why);
        }
        Put(&o, ",\"party\":");
        PutParty(&o, sSnapshot.copy);
        Put(&o, ",");
        PutVarsFlags(&o, NULL, sSnapshot.copy);
        Put(&o, "}");
    }

    Put(&o, ",\"state\":{");
    if (fsys && fsys->location) {
        Put(&o, "\"map\":\"%s\",\"map_id\":%d,\"field_ready\":%s,\"weather\":%d,\"map_weather\":%u",
            MapName(header), header, Bool(!busy),
            fsys->saveData ? FieldOverworldState_GetWeather(SaveData_GetFieldOverworldState(fsys->saveData)) : -1,
            header >= 0 ? MapHeader_GetWeatherType((enum MapHeaderID)header) : 0);
        if (fsys->playerAvatar) {
            const VecFx32 *pos = PlayerAvatar_GetPos(fsys->playerAvatar);
            Put(&o, ",\"player\":{\"x\":%d,\"z\":%d,\"dir\":\"%s\",\"moving_dir\":\"%s\","
                    "\"pos_fx\":[%d,%d,%d],\"move_state\":%d,\"player_move_state\":%d,\"speed\":%d}",
                PlayerAvatar_GetXPos(fsys->playerAvatar), PlayerAvatar_GetZPos(fsys->playerAvatar),
                DirName(PlayerAvatar_GetFacingDir(fsys->playerAvatar)),
                DirName(PlayerAvatar_GetMovingDir(fsys->playerAvatar)),
                pos ? pos->x : 0, pos ? pos->y : 0, pos ? pos->z : 0,
                PlayerAvatar_GetMoveState(fsys->playerAvatar),
                PlayerAvatar_GetPlayerMoveState(fsys->playerAvatar),
                PlayerAvatar_GetSpeed(fsys->playerAvatar));
        }
        ScriptManager *sm = ActiveScript(fsys);
        Put(&o, ",\"script\":");
        if (sm) {
            ScriptContext *ctx = sm->ctx[SCRIPT_CONTEXT_MAIN];
            long offset = ctx && ctx->scripts && ctx->scriptPtr ? (long)(ctx->scriptPtr - ctx->scripts) : -1;
            Put(&o, "{\"id\":%d,\"offset\":%ld,\"message_waiting\":%s}", sm->scriptID, offset,
                Bool(sm->isMsgBoxOpen));
        } else Put(&o, "null");
        Put(&o, ",\"signpost_active\":%s", Bool(fsys->signpost && fsys->signpost->active));
        int fx = 0, fz = 0, fdir = 0;
        FollowMon_GetPosition(&fx, &fz, &fdir);
        const char *fsp = Headless_NameOf(kHeadlessSpecies, kHeadlessSpeciesCount, FollowMon_GetSpecies());
        Put(&o, ",\"follower\":{\"active\":%s,\"hidden\":%s,\"species\":\"%s\",\"x\":%d,\"z\":%d,"
                "\"dir\":\"%s\",\"mood\":%d}",
            Bool(FollowMon_IsActive()), Bool(FollowMon_IsHidden()),
            fsp ? fsp : "SPECIES_NONE", fx, fz, DirName(fdir), FollowMon_GetMood());
        Put(&o, ",\"objects\":[");
        if (fsys->mapObjMan) {
            MapObject *obj = NULL;
            int idx = 0, first = 1, shown = 0;
            while (shown < 96 && MapObjectMan_FindObjectWithStatus(fsys->mapObjMan, &obj, &idx, MAP_OBJ_STATUS_0) == TRUE) {
                const char *name = "";
                for (int i = 0; i < kHeadlessLocalsCount; i++)
                    if (kHeadlessLocals[i].mapHeader == header
                        && kHeadlessLocals[i].localId == (int)MapObject_GetLocalID(obj)) {
                        name = kHeadlessLocals[i].name;
                        break;
                    }
                Put(&o, "%s{\"localid\":%d,\"name\":\"%s\",\"gfx\":%d,\"x\":%d,\"z\":%d,\"dir\":\"%s\"}",
                    first ? "" : ",", (int)MapObject_GetLocalID(obj), name,
                    MapObject_GetGraphicsID(obj), MapObject_GetX(obj), MapObject_GetZ(obj),
                    DirName(MapObject_GetFacingDir(obj)));
                first = 0;
                shown++;
            }
        }
        Put(&o, "]");
    } else {
        Put(&o, "\"map\":null,\"player\":null,\"script\":null");
    }

    char text[4096];
    HeadlessInspect_TextJson(text, sizeof(text));
    Put(&o, ",\"text\":%s", text[0] ? text : "null");

    Put(&o, ",\"battle\":");
    if (battle) {
        BattleContext *ctx = BattleSystem_GetBattleContext(battle);
        Put(&o, "{\"turn\":%d,\"waiting\":%s,\"command\":%d,\"result_mask\":%d,\"battle_type\":%u,"
                "\"script\":{\"file\":%d,\"cursor\":%d},\"message\":{\"id\":%u,\"command\":%u,\"battler\":%d},"
                "\"attacker\":%d,\"defender\":%d,\"battlers\":[",
            ctx ? ctx->totalTurns : 0,
            Bool(ctx && ctx->command == BATTLE_CONTROL_COMMAND_SELECTION_INPUT),
            ctx ? ctx->command : -1, BattleSystem_GetResultMask(battle),
            BattleSystem_GetBattleType(battle),
            ctx ? ctx->scriptFile : -1, ctx ? ctx->scriptCursor : -1,
            ctx ? ctx->msgBuffer.id : 0, ctx ? ctx->msgBuffer.commandCode : 0,
            ctx ? ctx->msgBuffer.battler : -1,
            ctx ? ctx->attacker : -1, ctx ? ctx->defender : -1);
        int first = 1;
        for (int i = 0; ctx && i < BattleSystem_GetMaxBattlers(battle); i++) {
            const BattleMon *mon = &ctx->battleMons[i];
            if (!mon->species) continue;
            const char *sp = Headless_NameOf(kHeadlessSpecies, kHeadlessSpeciesCount, mon->species);
            const char *held = Headless_NameOf(kHeadlessItems, kHeadlessItemsCount, mon->heldItem);
            const char *ability = Headless_NameOf(kHeadlessAbilities, kHeadlessAbilitiesCount, mon->ability);
            Put(&o, "%s{\"battler\":%d,\"species\":\"%s\",\"species_id\":%d,\"level\":%d,\"hp\":%d,"
                    "\"max_hp\":%d,\"held_item\":\"%s\",\"ability\":\"%s\",\"status\":%u,\"form\":%d,"
                    "\"mega\":%s,\"moves\":[",
                first ? "" : ",", i, sp ? sp : "SPECIES_?", mon->species, mon->level, mon->curHP,
                (int)mon->maxHP, held ? held : "ITEM_NONE", ability ? ability : "ABILITY_NONE",
                mon->status, mon->formNum, Bool(ctx->megaEvolutionUsed[i]));
            first = 0;
            for (int m = 0; m < 4; m++) {
                const char *mv = Headless_NameOf(kHeadlessMoves, kHeadlessMovesCount, mon->moves[m]);
                Put(&o, "%s\"%s\"", m ? "," : "", mv ? mv : "MOVE_NONE");
            }
            Put(&o, "]}");
        }
        Put(&o, "]}");
    } else Put(&o, "null");

    if ((fsys || battle) && save) {
        TrainerInfo *info = SaveData_GetTrainerInfo(save);
        PlayTime *play = SaveData_GetPlayTime(save);
        Put(&o, ",\"trainer\":{\"badges\":%d,\"money\":%u,\"gender\":%u},"
                "\"play_time\":{\"hours\":%u,\"minutes\":%u,\"seconds\":%u},\"party\":",
            TrainerInfo_BadgeCount(info), TrainerInfo_Money(info), TrainerInfo_Gender(info),
            PlayTime_GetHours(play), PlayTime_GetMinutes(play), PlayTime_GetSeconds(play));
        PutParty(&o, save);
        Put(&o, ",\"bag\":");
        PutBag(&o, save);
        Put(&o, ",");
        PutVarsFlags(&o, fsys, save);
    } else {
        // The title screen has a save in memory, but nobody is playing it.
        // Listing its party would tell an agent a story that did not happen.
        Put(&o, ",\"party\":null,\"bag\":null,\"vars\":{},\"flags\":[]");
    }
    Put(&o, "},\"save_data\":{\"data_exists\":%s,\"is_new_game\":%s,\"full_save_required\":%s}}",
        Bool(save && SaveData_DataExists(save)), Bool(save && SaveData_IsNewGameData(save)),
        Bool(save && SaveData_FullSaveRequired(save)));
    out->json = o.buf;
    return 1;
}
