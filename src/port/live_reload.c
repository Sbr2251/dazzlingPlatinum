/*
 * Live reload for maps and cameras.
 *
 * A map is spread over seventeen archives, the camera table's data file
 * and the prop material shapes, and a redesign usually touches several of
 * them at once. This file treats them as one generation. It reads every
 * changed file into an owned copy, checks the changed members with the
 * validators the loaders themselves use, settles the references between
 * archives, and only then publishes the set in one lock hold. Anything
 * short of that -- a torn file, a model past its buffer, a map count this
 * binary wasn't built for -- leaves the running game exactly as it was,
 * because nothing has moved yet.
 *
 * Showing the result reuses the field's own rebuild. Finishing the field
 * map and starting it again is what returning from a battle or a
 * full-screen menu does, so the player, the follower, the people, the
 * music and the story state stay where they were while the land, textures,
 * props, light and camera come back from the new data. The matrix is the
 * one piece that cycle doesn't reread, so the reload refreshes it between
 * the two halves. Object events need the real thing, and they get it: a
 * change to this map's events, or an explicit reenter, runs the ordinary
 * map-change task back into the same tile.
 */
#include <nitro.h>

#include <pthread.h>
#include <stdatomic.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <simulator/sim_headless.h>

#include "constants/field/bdhc.h"
#include "constants/field/dynamic_map_features.h"
#include "constants/field/field_data.h"
#include "constants/field/map.h"
#include "constants/field/map_matrix.h"
#include "constants/fieldmap.h"
#include "constants/heap.h"
#include "constants/map_object.h"
#include "constants/player_avatar.h"
#include "constants/species.h"
#include "generated/signpost_commands.h"
#include "headless_names.h"

#include "field/field_system.h"
#include "field/field_system_sub2_t.h"
#include "overlay005/area_data.h"
#include "overlay005/field_camera_zones.h"
#include "overlay005/field_cinematics.h"
#include "overlay005/follow_mon.h"
#include "overlay005/land_data.h"
#include "overlay005/map_name_popup.h"
#include "overlay005/map_prop_animation.h"
#include "overlay005/signpost.h"

#include "field_data_validate.h"
#include "field_map_change.h"
#include "field_overworld_state.h"
#include "field_system.h"
#include "field_task.h"
#include "field_transition.h"
#include "heap.h"
#include "map_header.h"
#include "map_header_data.h"
#include "map_matrix.h"
#include "map_object.h"
#include "map_object_move.h"
#include "map_tile_behavior.h"
#include "narc.h"
#include "persisted_map_features.h"
#include "player_avatar.h"
#include "port/archive_members.h"
#include "port/debug_field.h"
#include "port/live_reload.h"
#include "port/narc_resident.h"
#include "port/sim_config_prj.h"
#include "savedata_misc.h"
#include "screen_fade.h"
#include "script_manager.h"
#include "terrain_attributes.h"
#include "terrain_collision_manager.h"

#define CAMERA_PATH "fielddata/camera_zones.dat"
#define MATSHP_PATH "fielddata/build_model/build_model_matshp.dat"
#define REQUEST_PATH ".live_reload_request"
#define STATUS_PATH ".live_reload_status.json"

// ---------------------------------------------------------------- the set

enum LiveKind {
    LIVE_LAND,
    LIVE_MATRIX,
    LIVE_AREA,
    LIVE_AREA_BUILD,
    LIVE_MAP_TEX,
    LIVE_PROP_TEX,
    LIVE_BUILD_MODEL,
    LIVE_AREALIGHT,
    LIVE_FLDTANIME,
    LIVE_BM_ANIME,
    LIVE_BM_LIST,
    LIVE_EVENTS,
    LIVE_ENC,
    LIVE_ENC_EX,
    LIVE_MM_LIST,
    LIVE_SCRIPT,
    LIVE_MSG,
};

typedef struct {
    int id;
    const char *name;
    enum LiveKind kind;
    // The compiled map headers index these archives, so a different member
    // count means the binary's headers no longer describe the data.
    BOOL headerIndexed;
} LiveArchive;

static const LiveArchive sArchives[] = {
    { NARC_INDEX_FIELDDATA__LAND_DATA__LAND_DATA, "land_data", LIVE_LAND, FALSE },
    { NARC_INDEX_FIELDDATA__MAPMATRIX__MAP_MATRIX, "map_matrix", LIVE_MATRIX, TRUE },
    { NARC_INDEX_FIELDDATA__AREADATA__AREA_DATA, "area_data", LIVE_AREA, TRUE },
    { NARC_INDEX_FIELDDATA__AREADATA__AREA_BUILD_MODEL__AREA_BUILD, "area_build", LIVE_AREA_BUILD, FALSE },
    { NARC_INDEX_FIELDDATA__AREADATA__AREA_MAP_TEX__MAP_TEX_SET, "map_tex_set", LIVE_MAP_TEX, FALSE },
    { NARC_INDEX_FIELDDATA__AREADATA__AREA_BUILD_MODEL__AREABM_TEXSET, "areabm_texset", LIVE_PROP_TEX, FALSE },
    { NARC_INDEX_FIELDDATA__BUILD_MODEL__BUILD_MODEL, "build_model", LIVE_BUILD_MODEL, FALSE },
    { NARC_INDEX_DATA__AREALIGHT, "arealight", LIVE_AREALIGHT, FALSE },
    { NARC_INDEX_DATA__FLDTANIME, "fldtanime", LIVE_FLDTANIME, FALSE },
    { NARC_INDEX_ARC__BM_ANIME, "bm_anime", LIVE_BM_ANIME, FALSE },
    { NARC_INDEX_ARC__BM_ANIME_LIST, "bm_anime_list", LIVE_BM_LIST, FALSE },
    { NARC_INDEX_FIELDDATA__EVENTDATA__ZONE_EVENT, "zone_event", LIVE_EVENTS, TRUE },
    { NARC_INDEX_FIELDDATA__ENCOUNTDATA__PL_ENC_DATA, "pl_enc_data", LIVE_ENC, TRUE },
    { NARC_INDEX_ARC__ENCDATA_EX, "encdata_ex", LIVE_ENC_EX, TRUE },
    { NARC_INDEX_FIELDDATA__MM_LIST__MOVE_MODEL_LIST, "move_model_list", LIVE_MM_LIST, TRUE },
    { NARC_INDEX_FIELDDATA__SCRIPT__SCR_SEQ, "scr_seq", LIVE_SCRIPT, TRUE },
    { NARC_INDEX_MSGDATA__PL_MSG, "pl_msg", LIVE_MSG, TRUE },
};

#define LIVE_ARCHIVE_COUNT ((int)(sizeof(sArchives) / sizeof(sArchives[0])))

const int *LiveReload_ArchiveIDs(int *count)
{
    static int ids[sizeof(sArchives) / sizeof(sArchives[0])];
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        ids[i] = sArchives[i].id;
    }
    *count = LIVE_ARCHIVE_COUNT;
    return ids;
}

static int SpecOf(enum LiveKind kind)
{
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        if (sArchives[i].kind == kind) {
            return i;
        }
    }
    return -1;
}

// ---------------------------------------------------------------- small bits

static u32 Read16(const u8 *p) { return (u32)p[0] | ((u32)p[1] << 8); }
static u32 Read32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static double NowMs(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec * 1000.0 + (double)t.tv_nsec / 1e6;
}

static BOOL Member(const NarcResidentIndex *index, int member, const u8 **bytes, u32 *size)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    return index != NULL
        && NarcResident_MemberView(index, member, bytes, size, error, sizeof(error));
}

static BOOL Fail(char *error, size_t errorSize, const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    vsnprintf(error, errorSize, fmt, args);
    va_end(args);
    return FALSE;
}

// ---------------------------------------------------------------- the result

#define LIVE_MAX_REASONS 16
#define LIVE_MAX_LISTED_MEMBERS 32

typedef struct {
    char name[24];
    BOOL changed;
    int changedMembers;
    int listed[LIVE_MAX_LISTED_MEMBERS];
    int listedCount;
    u32 members;
    u32 bytes;
} LiveArchiveResult;

typedef struct {
    char status[24]; // idle, deferred, rebuilding, done, refused
    char action[24]; // none, data, rebuild, reenter
    char message[512];
    char error[512];
    char request[128];
    int sequence;
    int mapID;
    BOOL ok;
    BOOL cameraChanged;
    BOOL materialShapesChanged;
    BOOL reentered;
    double stageMs;
    double rebuildMs;
    int playerFromX, playerFromZ, playerToX, playerToZ;
    BOOL playerMoved;
    char playerWhy[128];
    LiveArchiveResult archives[sizeof(sArchives) / sizeof(sArchives[0])];
    char reasons[LIVE_MAX_REASONS][72];
    int reasonCount;
} LiveResult;

static LiveResult sResult = { .status = "idle", .action = "none", .mapID = -1 };
static pthread_mutex_t sLock = PTHREAD_MUTEX_INITIALIZER;
static atomic_int sRequested;
static char sLastMessage[512];

static void AddReason(LiveResult *result, const char *reason)
{
    for (int i = 0; i < result->reasonCount; i++) {
        if (strcmp(result->reasons[i], reason) == 0) {
            return;
        }
    }
    if (result->reasonCount < LIVE_MAX_REASONS) {
        snprintf(result->reasons[result->reasonCount++], 72, "%s", reason);
    }
}

static BOOL HasReason(const LiveResult *result, const char *reason)
{
    for (int i = 0; i < result->reasonCount; i++) {
        if (strcmp(result->reasons[i], reason) == 0) {
            return TRUE;
        }
    }
    return FALSE;
}

static void PrettyMapName(int mapID, char *out, size_t cap)
{
    const char *name = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount, mapID);
    if (name == NULL) {
        snprintf(out, cap, "map %d", mapID);
        return;
    }
    if (strncmp(name, "MAP_HEADER_", 11) == 0) {
        name += 11;
    }
    size_t at = 0;
    BOOL wordStart = TRUE;
    for (const char *p = name; *p != '\0' && at + 1 < cap; p++) {
        if (*p == '_') {
            out[at++] = ' ';
            wordStart = TRUE;
        } else if (*p >= '0' && *p <= '9') {
            // Route201 reads better as Route 201, which is how the game says it.
            if (at != 0 && out[at - 1] != ' ' && (p == name || p[-1] < '0' || p[-1] > '9')
                && at + 2 < cap) {
                out[at++] = ' ';
            }
            out[at++] = *p;
            wordStart = FALSE;
        } else {
            out[at++] = wordStart ? *p : (char)(*p >= 'A' && *p <= 'Z' ? *p + 32 : *p);
            wordStart = FALSE;
        }
    }
    out[at] = '\0';
}

void LiveReload_Request(void)
{
    atomic_store(&sRequested, TRUE);
}

// The simulator's Cmd+R / Ctrl+R hook (sim_headless.h).
void SIM_LiveReload_Request(void)
{
    LiveReload_Request();
}

void LiveReload_LastMessage(char *out, size_t cap)
{
    pthread_mutex_lock(&sLock);
    snprintf(out, cap, "%s", sLastMessage);
    pthread_mutex_unlock(&sLock);
}

static void SetMessage(const char *message, BOOL toast)
{
    pthread_mutex_lock(&sLock);
    snprintf(sLastMessage, sizeof(sLastMessage), "%s", message);
    pthread_mutex_unlock(&sLock);
    if (toast && !SIM_Control_Enabled()) {
        SIM_Toast(message, 4.0);
    }
    fprintf(stderr, "[live] %s\n", message);
}

// ---------------------------------------------------------------- candidates

typedef struct {
    NarcResidentIndex *fresh; // staged, or NULL when the file hadn't moved
    NarcResidentIndex *old;   // the published generation, pinned
    int *changed;
    int changedCount;
    BOOL fileChanged;
    BOOL publish;
} LiveCandidate;

typedef struct {
    LiveCandidate archives[sizeof(sArchives) / sizeof(sArchives[0])];
    u8 *cameraBytes;
    size_t cameraSize;
    CameraZoneData *camera;
    BOOL cameraChanged;
    NarcFileIdentity cameraIdentity;
    BOOL cameraIdentityValid;
    u8 *matshpBytes;
    size_t matshpSize;
    BOOL matshpChanged;
    NarcFileIdentity matshpIdentity;
    BOOL matshpIdentityValid;
    NarcFileIdentity identities[sizeof(sArchives) / sizeof(sArchives[0])];
    BOOL identityValid[sizeof(sArchives) / sizeof(sArchives[0])];
} LiveGeneration;

// What the game holds for the loose files. The camera table itself lives in
// field_camera_zones.c; these bytes are the material shapes, plus the
// identities that tell polling whether anything moved.
static u8 *sMatshpBytes;
static u32 sMatshpSize;
static NarcFileIdentity sSeen[sizeof(sArchives) / sizeof(sArchives[0])];
static BOOL sSeenValid[sizeof(sArchives) / sizeof(sArchives[0])];
static NarcFileIdentity sCameraSeen, sMatshpSeen;
static BOOL sCameraSeenValid, sMatshpSeenValid;
static char sRequestSeen[128];
static BOOL sRequestSeenValid;

const u8 *LiveReload_MaterialShapeBytes(u32 *size)
{
    *size = sMatshpSize;
    return sMatshpBytes;
}

// The archive a check should read: the candidate when one was staged, and
// the published generation otherwise.
static const NarcResidentIndex *Effective(const LiveGeneration *gen, enum LiveKind kind)
{
    const LiveCandidate *c = &gen->archives[SpecOf(kind)];
    return c->publish ? c->fresh : c->old;
}

static BOOL MemberChanged(const LiveGeneration *gen, enum LiveKind kind, int member)
{
    const LiveCandidate *c = &gen->archives[SpecOf(kind)];
    for (int i = 0; i < c->changedCount; i++) {
        if (c->changed[i] == member) {
            return TRUE;
        }
    }
    return FALSE;
}

static void FreeGeneration(LiveGeneration *gen, BOOL keepPublished)
{
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        if (!keepPublished || !gen->archives[i].publish) {
            NarcResident_Release(gen->archives[i].fresh);
        }
        NarcResident_Release(gen->archives[i].old);
        free(gen->archives[i].changed);
    }
    free(gen->cameraBytes);
    if (!keepPublished) {
        FieldCameraZones_FreeData(gen->camera);
        free(gen->matshpBytes);
    }
    memset(gen, 0, sizeof(*gen));
}

// ---------------------------------------------------------------- checks
//
// One function per kind of member, each settling what its loader trusts.
// Where a loader already has a validator, that's the one that runs here, so
// a reload can't accept something the rebuild would then refuse with a
// content error. Only changed members get this treatment: the rest of an
// archive is byte for byte the data the game has been playing.

static BOOL Span(u32 size, u64 offset, u64 length)
{
    return offset <= size && length <= size - offset;
}

// A Nitro resource container (BTX0, BMD0, BTA0 and friends): the accessors
// follow the block table on sight, so the table and every block have to be
// inside the member, and the block the caller wants has to be there.
static BOOL CheckContainer(const u8 *bytes, u32 size, const char *magic, const char *block,
    u32 *blockAt, char *error, size_t errorSize)
{
    if (size < 16 || memcmp(bytes, magic, 4) != 0 || Read16(bytes + 4) != 0xFEFF) {
        return Fail(error, errorSize, "is %u bytes starting %02x %02x %02x %02x, not a %s file",
            size, size > 0 ? bytes[0] : 0, size > 1 ? bytes[1] : 0,
            size > 2 ? bytes[2] : 0, size > 3 ? bytes[3] : 0, magic);
    }
    if (Read32(bytes + 8) != size) {
        return Fail(error, errorSize, "declares %u bytes, but the member holds %u", Read32(bytes + 8), size);
    }
    u32 headerSize = Read16(bytes + 12);
    u32 blocks = Read16(bytes + 14);
    if (headerSize < 16 || blocks == 0 || blocks > 8 || !Span(size, headerSize, (u64)blocks * 4)) {
        return Fail(error, errorSize, "has a block table at %u with %u blocks, outside %u bytes",
            headerSize, blocks, size);
    }
    *blockAt = 0;
    for (u32 i = 0; i < blocks; i++) {
        u32 at = Read32(bytes + headerSize + i * 4);
        if (!Span(size, at, 8) || Read32(bytes + at + 4) < 8 || !Span(size, at, Read32(bytes + at + 4))) {
            return Fail(error, errorSize, "block %u at %u is outside %u bytes", i, at, size);
        }
        if (memcmp(bytes + at, block, 4) == 0) {
            *blockAt = at;
        }
    }
    if (*blockAt == 0) {
        return Fail(error, errorSize, "has no %s block", block);
    }
    return TRUE;
}

// The TEX0 inside a texture set. Easy3D_UploadTextureToVRAM copies
// sizeTex<<3 bytes from ofsTex and the palette the same way, and the binder
// walks both dictionaries, so all four spans have to be settled first.
static BOOL CheckTextureSet(const u8 *bytes, u32 size, u32 *texBytes, u32 *plttBytes,
    char *error, size_t errorSize)
{
    u32 tex;
    if (!CheckContainer(bytes, size, "BTX0", "TEX0", &tex, error, errorSize)) {
        return FALSE;
    }
    u32 blockSize = Read32(bytes + tex + 4);
    if (blockSize < 60) {
        return Fail(error, errorSize, "TEX0 is %u bytes, too small for its three info records", blockSize);
    }
    const u8 *t = bytes + tex + 8;       // NNSG3dResTexInfo
    const u8 *x = t + 16;                // NNSG3dResTex4x4Info
    const u8 *p = x + 20;                // NNSG3dResPlttInfo
    *texBytes = (Read16(t + 4) << 3) + (Read16(x + 4) << 3);
    *plttBytes = Read16(p + 4) << 3;
    struct {
        const char *what;
        u32 at, length;
    } spans[] = {
        { "texture data", Read32(t + 12), Read16(t + 4) << 3 },
        { "texture dictionary", Read16(t + 6), 8 },
        { "4x4 texture data", Read32(x + 12), Read16(x + 4) << 3 },
        { "palette data", Read32(p + 12), Read16(p + 4) << 3 },
        { "palette dictionary", Read16(p + 8), 8 },
    };
    for (size_t i = 0; i < sizeof(spans) / sizeof(spans[0]); i++) {
        if (spans[i].length != 0 && !Span(blockSize, spans[i].at, spans[i].length)) {
            return Fail(error, errorSize, "%s needs %u bytes at %u, outside the %u-byte TEX0",
                spans[i].what, spans[i].length, spans[i].at, blockSize);
        }
    }
    // Both dictionaries, the way NNS_G3dResDict accessors walk them.
    u32 dicts[2] = { Read16(t + 6), Read16(p + 8) };
    for (int i = 0; i < 2; i++) {
        u32 at = dicts[i];
        if (at == 0) {
            continue;
        }
        if (!Span(blockSize, at, 8)) {
            return Fail(error, errorSize, "a dictionary at %u is outside the %u-byte TEX0", at, blockSize);
        }
        const u8 *d = bytes + tex + at;
        u32 entries = d[1];
        u32 dictSize = Read16(d + 2);
        u64 entry = (u64)at + Read16(d + 6);
        if (!Span(blockSize, at, dictSize) || !Span(blockSize, entry, 4)) {
            return Fail(error, errorSize, "a dictionary of %u bytes at %u leaves the TEX0", dictSize, at);
        }
        u32 unit = Read16(bytes + tex + entry);
        u64 names = entry + Read16(bytes + tex + entry + 2);
        if (entries != 0 && (unit < 4 || entry + 4 + (u64)unit * entries > (u64)at + dictSize
                || names + 16ULL * entries > (u64)at + dictSize)) {
            return Fail(error, errorSize, "a dictionary's %u entries or names leave its %u bytes",
                entries, dictSize);
        }
    }
    return TRUE;
}

static BOOL CheckLand(const u8 *bytes, u32 size, char *error, size_t errorSize)
{
    char problem[FIELD_DATA_ERROR_SIZE];
    if (size < 16) {
        return Fail(error, errorSize, "is %u bytes, too small for a land header", size);
    }
    FieldDataLandSections sections = {
        (s32)Read32(bytes), (s32)Read32(bytes + 4), (s32)Read32(bytes + 8), (s32)Read32(bytes + 12)
    };
    if (!FieldData_ValidateLandHeader(size, 16, &sections, TERRAIN_ATTRIBUTES_SIZE,
            FIELD_MAP_PROP_FILE_SIZE, FIELD_MAX_LOADED_MAP_PROPS, FIELD_MAP_MODEL_FILE_SIZE,
            BDHC_HEADER_SIZE, problem, sizeof(problem))) {
        return Fail(error, errorSize, "%s", problem);
    }
    // A prop record names a model by number, and the area manager indexes
    // its model array with it before anything checks the range.
    u32 propsAt = 16 + sections.terrainAttributesSize;
    for (s32 i = 0; i < sections.mapPropsSize / FIELD_MAP_PROP_FILE_SIZE; i++) {
        s32 modelID = (s32)Read32(bytes + propsAt + i * FIELD_MAP_PROP_FILE_SIZE);
        if (modelID < 0 || modelID >= MAX_MAP_PROP_MODEL_FILES) {
            return Fail(error, errorSize, "prop %d names model %d, past the %d the area holds",
                i, modelID, MAX_MAP_PROP_MODEL_FILES);
        }
    }
    u32 modelAt = propsAt + sections.mapPropsSize;
    BOOL compressed;
    u32 outputSize;
    if (!FieldData_ValidateMapModelHeader(bytes + modelAt, sections.mapModelSize,
            FIELD_MAP_MODEL_FILE_SIZE, &compressed, &outputSize, problem, sizeof(problem))) {
        return Fail(error, errorSize, "%s", problem);
    }
    if (compressed) {
        if (!FieldData_ValidateLZ10(bytes + modelAt, sections.mapModelSize,
                FIELD_MAP_MODEL_FILE_SIZE, problem, sizeof(problem))) {
            return Fail(error, errorSize, "%s", problem);
        }
        u8 *expanded = malloc(outputSize);
        if (expanded == NULL) {
            return Fail(error, errorSize, "cannot allocate %u bytes to check the model", outputSize);
        }
        MI_UncompressLZ8(bytes + modelAt, expanded);
        BOOL ok = FieldData_ValidateNsbmd(expanded, outputSize, problem, sizeof(problem));
        free(expanded);
        if (!ok) {
            return Fail(error, errorSize, "%s", problem);
        }
    } else if (!FieldData_ValidateNsbmd(bytes + modelAt, sections.mapModelSize, problem, sizeof(problem))) {
        return Fail(error, errorSize, "%s", problem);
    }
    u32 bdhcAt = modelAt + sections.mapModelSize;
    FieldDataBDHC bdhc;
    if (!FieldData_ValidateBDHCHeader(bytes + bdhcAt, sections.bdhcSize, BDHC_BUFFER_SIZE,
            &bdhc, problem, sizeof(problem))
        || !FieldData_ValidateBDHCIndices(bytes + bdhcAt + BDHC_HEADER_SIZE, &bdhc,
            problem, sizeof(problem))) {
        return Fail(error, errorSize, "%s", problem);
    }
    return TRUE;
}

// Area light is text the loader walks with a 256-byte line buffer and no
// length of its own, so the shape has to be settled here: whole templates
// of ten short lines, numbers where the parser reads numbers, then EOF.
static BOOL CheckAreaLight(const u8 *bytes, u32 size, char *error, size_t errorSize)
{
    u32 at = 0;
    int line = 0;
    while (TRUE) {
        u32 start = at;
        while (at < size && bytes[at] != '\r') at++;
        BOOL last = at >= size;
        u32 length = at - start;
        if (length >= 256) {
            return Fail(error, errorSize, "light line %d is %u bytes, past the loader's buffer", line, length);
        }
        if (length >= 3 && memcmp(bytes + start, "EOF", 3) == 0) {
            if (line == 0 || line % 10 != 0) {
                return Fail(error, errorSize, "light templates end after %d lines, not whole tens", line);
            }
            return TRUE;
        }
        if (last) {
            return Fail(error, errorSize, "light text has no EOF after %d lines", line);
        }
        // Lines 0..8 of a template carry comma-separated numbers; 9 is blank.
        if (line % 10 != 9) {
            int commas = 0;
            for (u32 i = start; i < at; i++) {
                u8 c = bytes[i];
                if (c == ',') commas++;
                else if (!((c >= '0' && c <= '9') || c == '-' || c == ' ')) {
                    return Fail(error, errorSize, "light line %d holds %02x where a number belongs", line, c);
                }
            }
            int want = line % 10 == 0 ? 1 : (line % 10 <= 4 ? 7 : 3);
            if (commas < want) {
                return Fail(error, errorSize, "light line %d has %d commas, not the %d its fields need",
                    line, commas, want);
            }
        }
        at++; // the \r
        if (at < size && bytes[at] == '\n') at++;
        line++;
    }
}

static BOOL CheckMember(LiveGeneration *gen, int spec, int member, const u8 *bytes, u32 size,
    char *error, size_t errorSize)
{
    char problem[FIELD_DATA_ERROR_SIZE];
    u32 a, b;
    (void)gen;
    switch (sArchives[spec].kind) {
    case LIVE_LAND:
        return CheckLand(bytes, size, error, errorSize);
    case LIVE_MATRIX: {
        FieldDataMatrix matrix;
        if (!FieldData_ValidateMatrix(bytes, size, MAP_MATRIX_MAX_WIDTH, MAP_MATRIX_MAX_HEIGHT,
                MAP_MATRIX_MAX_SIZE, MAP_MATRIX_MAX_NAME_LENGTH, &matrix, problem, sizeof(problem))) {
            return Fail(error, errorSize, "%s", problem);
        }
        if (member == 0 && !FieldData_ValidateMainMatrix(&matrix, MAP_MATRIX_MAX_WIDTH,
                MAP_MATRIX_MAX_HEIGHT, problem, sizeof(problem))) {
            return Fail(error, errorSize, "%s", problem);
        }
        return TRUE;
    }
    case LIVE_AREA:
        return size == sizeof(AreaDataFile)
            || Fail(error, errorSize, "is %u bytes, not the %u an area record holds",
                size, (u32)sizeof(AreaDataFile));
    case LIVE_AREA_BUILD: {
        if (size < 2 || size != 2 + 2 * Read16(bytes)) {
            return Fail(error, errorSize, "lists %u prop models in %u bytes", size >= 2 ? Read16(bytes) : 0, size);
        }
        if (Read16(bytes) >= MAX_MAP_PROP_MODEL_FILES) {
            return Fail(error, errorSize, "lists %u prop models, past the %d the area holds",
                Read16(bytes), MAX_MAP_PROP_MODEL_FILES);
        }
        for (u32 i = 0; i < Read16(bytes); i++) {
            u32 id = Read16(bytes + 2 + i * 2);
            if (id >= MAX_MAP_PROP_MODEL_FILES) {
                return Fail(error, errorSize, "prop model %u is past the %d the area holds",
                    id, MAX_MAP_PROP_MODEL_FILES);
            }
            for (u32 j = 0; j < i; j++) {
                if (Read16(bytes + 2 + j * 2) == id) {
                    return Fail(error, errorSize, "lists prop model %u twice, which the loader asserts on", id);
                }
            }
        }
        return TRUE;
    }
    case LIVE_MAP_TEX:
    case LIVE_PROP_TEX:
        return CheckTextureSet(bytes, size, &a, &b, error, errorSize);
    case LIVE_BUILD_MODEL:
        // The land validator's model check, which is stricter than the
        // binder: one model, whole dictionaries, sections inside the file.
        return FieldData_ValidateNsbmd(bytes, size, problem, sizeof(problem))
            || Fail(error, errorSize, "%s", problem);
    case LIVE_AREALIGHT:
        return CheckAreaLight(bytes, size, error, errorSize);
    case LIVE_FLDTANIME:
        if (member == 0) {
            return size >= 4 && size == 4 + Read32(bytes) * 52
                ? TRUE : Fail(error, errorSize, "animation table says %u textures in %u bytes",
                    size >= 4 ? Read32(bytes) : 0, size);
        }
        return CheckTextureSet(bytes, size, &a, &b, error, errorSize);
    case LIVE_BM_ANIME: {
        // SRT, joint and pattern animations; the accessor wants one entry.
        static const char *const magics[3] = { "BTA0", "BCA0", "BTP0" };
        static const char *const blocks[3] = { "SRT0", "JNT0", "PAT0" };
        for (int i = 0; i < 3; i++) {
            if (size >= 4 && memcmp(bytes, magics[i], 4) == 0) {
                return CheckContainer(bytes, size, magics[i], blocks[i], &a, error, errorSize);
            }
        }
        return Fail(error, errorSize, "is %u bytes, not a BTA0, BCA0 or BTP0 animation", size);
    }
    case LIVE_BM_LIST:
        // Read straight into a stack struct with no capacity, so the size
        // has to be exact rather than merely large enough.
        return size == sizeof(MapPropAnimeListFile)
            || Fail(error, errorSize, "is %u bytes, not the %u the animation list struct holds",
                size, (u32)sizeof(MapPropAnimeListFile));
    case LIVE_EVENTS: {
        u32 counts[4], offsets[4];
        static const u32 strides[4] = { sizeof(BgEvent), sizeof(ObjectEvent), sizeof(WarpEvent), sizeof(CoordEvent) };
        if (!FieldData_ValidateZoneEvents(bytes, size, ZONE_EVENTS_BUFFER_SIZE, strides,
                counts, offsets, problem, sizeof(problem))) {
            return Fail(error, errorSize, "%s", problem);
        }
        if (counts[1] > 120) {
            return Fail(error, errorSize, "has %u object events, past what the object manager holds", counts[1]);
        }
        for (u32 i = 0; i < counts[2]; i++) {
            u32 dest = Read16(bytes + offsets[2] + i * sizeof(WarpEvent) + 4);
            if (dest >= MAP_HEADER_COUNT && dest != MAP_HEADER_DYNAMIC) {
                return Fail(error, errorSize, "warp %u goes to map %u, which this game doesn't have", i, dest);
            }
        }
        return TRUE;
    }
    case LIVE_ENC: {
        if (size != sizeof(WildEncounters)) {
            return Fail(error, errorSize, "is %u bytes, not the %u an encounter table holds",
                size, (u32)sizeof(WildEncounters));
        }
        return TRUE;
    }
    case LIVE_ENC_EX:
        if (member == 1) {
            // Feebas: a count, that many group sizes, then u16 tiles. The
            // reader divides the tiles into four groups without checking.
            if (size < 4) {
                return Fail(error, errorSize, "Feebas table is %u bytes", size);
            }
            u32 groups = Read32(bytes);
            if (groups == 0 || groups > 64 || !Span(size, 4, (u64)groups * 4)) {
                return Fail(error, errorSize, "Feebas table names %u groups in %u bytes", groups, size);
            }
            u64 tiles = 0;
            for (u32 i = 0; i < groups; i++) tiles += Read32(bytes + 4 + i * 4);
            if (tiles < 4 || !Span(size, 4 + (u64)groups * 4, tiles * 2)) {
                return Fail(error, errorSize, "Feebas table names %llu tiles in %u bytes",
                    (unsigned long long)tiles, size);
            }
            return TRUE;
        }
        return size != 0 && size % 4 == 0
            ? TRUE : Fail(error, errorSize, "is %u bytes, not whole 4-byte entries", size);
    case LIVE_MM_LIST: {
        // The preload reader walks u16s until the sentinel, at most 24.
        if (size % 2 != 0) {
            return Fail(error, errorSize, "preload list is %u bytes, not whole u16s", size);
        }
        for (u32 i = 0; i < MAX_MAP_OBJECTS_TO_PRELOAD && i < size / 2; i++) {
            if (Read16(bytes + i * 2) == MAP_OBJECT_PRELOAD_SENTINEL) {
                return TRUE;
            }
        }
        return Fail(error, errorSize, "preload list has no sentinel inside %u bytes", size);
    }
    case LIVE_SCRIPT: {
        // Init scripts share the archive with ordinary scripts, and the
        // headers say which members are which.
        BOOL init = FALSE;
        for (int i = 0; i < MAP_HEADER_COUNT; i++) {
            if ((int)MapHeader_GetInitScriptsArchiveID(i) == member) {
                init = TRUE;
                break;
            }
        }
        if (init) {
            return FieldData_ValidateInitScripts(bytes, size, INIT_SCRIPTS_BUFFER_SIZE,
                problem, sizeof(problem)) || Fail(error, errorSize, "%s", problem);
        }
        return ScriptMember_Validate(bytes, size, problem, sizeof(problem))
            || Fail(error, errorSize, "%s", problem);
    }
    case LIVE_MSG:
        return MessageMember_Validate(bytes, size, problem, sizeof(problem))
            || Fail(error, errorSize, "%s", problem);
    }
    return TRUE;
}

// ---------------------------------------------------------------- references

typedef struct {
    int width, height;
    u16 headers[MAP_MATRIX_MAX_SIZE];
    u8 altitudes[MAP_MATRIX_MAX_SIZE];
    u16 lands[MAP_MATRIX_MAX_SIZE];
    BOOL valid;
} LiveMatrix;

static BOOL ParseMatrix(const NarcResidentIndex *index, int member, int fallbackHeader, LiveMatrix *out)
{
    const u8 *bytes;
    u32 size;
    char problem[FIELD_DATA_ERROR_SIZE];
    FieldDataMatrix matrix;

    memset(out, 0, sizeof(*out));
    if (!Member(index, member, &bytes, &size)
        || !FieldData_ValidateMatrix(bytes, size, MAP_MATRIX_MAX_WIDTH, MAP_MATRIX_MAX_HEIGHT,
            MAP_MATRIX_MAX_SIZE, MAP_MATRIX_MAX_NAME_LENGTH, &matrix, problem, sizeof(problem))) {
        return FALSE;
    }
    out->width = matrix.width;
    out->height = matrix.height;
    for (u32 i = 0; i < matrix.cells; i++) {
        out->headers[i] = matrix.hasMapHeaderIDs
            ? (u16)Read16(bytes + matrix.mapHeaderIDsOffset + i * 2) : (u16)fallbackHeader;
        out->altitudes[i] = matrix.hasAltitudes ? bytes[matrix.altitudesOffset + i] : 0;
        out->lands[i] = (u16)Read16(bytes + matrix.landDataIDsOffset + i * 2);
    }
    out->valid = TRUE;
    return TRUE;
}

static BOOL AreaRecord(const NarcResidentIndex *index, int area, u16 fields[4])
{
    const u8 *bytes;
    u32 size;
    if (!Member(index, area, &bytes, &size) || size < 8) {
        return FALSE;
    }
    for (int i = 0; i < 4; i++) {
        fields[i] = (u16)Read16(bytes + i * 2);
    }
    return TRUE;
}

// What the archives say about each other. A member can be perfectly formed
// and still name a texture set, a prop model or a land block that isn't
// there, and the loaders assert or index past an array when that happens.
static BOOL CheckReferences(LiveGeneration *gen, FieldSystem *fsys, char *error, size_t errorSize)
{
    const NarcResidentIndex *land = Effective(gen, LIVE_LAND);
    const NarcResidentIndex *matrix = Effective(gen, LIVE_MATRIX);
    const NarcResidentIndex *area = Effective(gen, LIVE_AREA);
    const NarcResidentIndex *areaBuild = Effective(gen, LIVE_AREA_BUILD);
    const NarcResidentIndex *mapTex = Effective(gen, LIVE_MAP_TEX);
    const NarcResidentIndex *propTex = Effective(gen, LIVE_PROP_TEX);
    const NarcResidentIndex *buildModel = Effective(gen, LIVE_BUILD_MODEL);
    const NarcResidentIndex *light = Effective(gen, LIVE_AREALIGHT);
    const NarcResidentIndex *fld = Effective(gen, LIVE_FLDTANIME);
    const NarcResidentIndex *anime = Effective(gen, LIVE_BM_ANIME);
    const NarcResidentIndex *animeList = Effective(gen, LIVE_BM_LIST);
    const u8 *bytes;
    u32 size;

    if (land == NULL || matrix == NULL || area == NULL || areaBuild == NULL || mapTex == NULL
        || propTex == NULL || buildModel == NULL || light == NULL) {
        return Fail(error, errorSize, "a map archive isn't loaded and couldn't be staged");
    }
    if (areaBuild->memberCount != propTex->memberCount) {
        return Fail(error, errorSize,
            "area_build has %u prop sets and areabm_texset has %u texture sets; they move together",
            areaBuild->memberCount, propTex->memberCount);
    }
    if (fld != NULL && Member(fld, 0, &bytes, &size) && size >= 4
        && Read32(bytes) + 1 != fld->memberCount) {
        return Fail(error, errorSize, "fldtanime lists %u animated textures for %u members",
            Read32(bytes), fld->memberCount);
    }

    // This map's header in full. The header-indexed archives can't change
    // member count, so every other header names exactly what it named when
    // the game started -- including a few unused maps whose preload lists
    // were already out of range, which isn't this reload's doing.
    {
        int i = fsys->location->mapHeaderID;
        struct { const char *what; u32 id; const NarcResidentIndex *in; } refs[] = {
            { "area", MapHeader_GetAreaDataArchiveID(i), area },
            { "matrix", MapHeader_GetMapMatrixID(i), matrix },
            { "events", MapHeader_GetEventsArchiveID(i), Effective(gen, LIVE_EVENTS) },
            { "scripts", MapHeader_GetScriptsArchiveID(i), Effective(gen, LIVE_SCRIPT) },
            { "init scripts", MapHeader_GetInitScriptsArchiveID(i), Effective(gen, LIVE_SCRIPT) },
            { "text bank", MapHeader_GetMsgArchiveID(i), Effective(gen, LIVE_MSG) },
            { "preload list", MapHeader_GetPreloadedMapObjectsArchiveID(i), Effective(gen, LIVE_MM_LIST) },
        };
        for (size_t j = 0; j < sizeof(refs) / sizeof(refs[0]); j++) {
            if (refs[j].in != NULL && refs[j].id >= refs[j].in->memberCount) {
                char name[96];
                PrettyMapName(i, name, sizeof(name));
                return Fail(error, errorSize, "%s names %s %u, past the %u in the archive",
                    name, refs[j].what, refs[j].id, refs[j].in->memberCount);
            }
        }
        if (MapHeader_HasWildEncounters(i) && Effective(gen, LIVE_ENC) != NULL
            && MapHeader_GetWildEncountersArchiveID(i) >= Effective(gen, LIVE_ENC)->memberCount) {
            return Fail(error, errorSize, "map %d names encounter table %u, past the archive", i,
                MapHeader_GetWildEncountersArchiveID(i));
        }
    }
    for (u32 i = 0; i < area->memberCount; i++) {
        u16 fields[4];
        if (!AreaRecord(area, i, fields)) {
            return Fail(error, errorSize, "area_data member %u isn't an area record", i);
        }
        if (fields[0] >= areaBuild->memberCount || fields[1] >= mapTex->memberCount
            || fields[3] >= light->memberCount || fields[3] >= 13) {
            return Fail(error, errorSize,
                "area %u names prop set %u, texture set %u and light %u, and one of those isn't there",
                i, fields[0], fields[1], fields[3]);
        }
    }

    // Changed matrices and changed animation lists carry the references a
    // member check can't see on its own. When a referenced archive shrank,
    // every referencing member has to be rechecked, not only the changed ones.
    LiveCandidate *landCand = &gen->archives[SpecOf(LIVE_LAND)];
    BOOL landShrank = landCand->old != NULL && land->memberCount < landCand->old->memberCount;
    LiveCandidate *matrices = &gen->archives[SpecOf(LIVE_MATRIX)];
    u32 matrixChecks = landShrank ? matrix->memberCount : (u32)matrices->changedCount;
    for (u32 i = 0; i < matrixChecks; i++) {
        int member = landShrank ? (int)i : matrices->changed[i];
        LiveMatrix parsed;
        if (!ParseMatrix(matrix, member, 0, &parsed)) {
            return Fail(error, errorSize, "map_matrix member %d doesn't parse", member);
        }
        for (int cell = 0; cell < parsed.width * parsed.height; cell++) {
            if (parsed.lands[cell] != INVALID_LAND_DATA_ID && parsed.lands[cell] >= land->memberCount) {
                return Fail(error, errorSize, "map_matrix %d cell %d names land %u, past the %u in land_data",
                    member, cell, parsed.lands[cell], land->memberCount);
            }
            if (parsed.headers[cell] >= MAP_HEADER_COUNT) {
                return Fail(error, errorSize, "map_matrix %d cell %d names map %u, which this game doesn't have",
                    member, cell, parsed.headers[cell]);
            }
        }
    }
    LiveCandidate *animeCand = &gen->archives[SpecOf(LIVE_BM_ANIME)];
    BOOL animeShrank = anime != NULL && animeCand->old != NULL && anime->memberCount < animeCand->old->memberCount;
    LiveCandidate *lists = &gen->archives[SpecOf(LIVE_BM_LIST)];
    u32 listChecks = (anime != NULL && animeList != NULL)
        ? (animeShrank ? animeList->memberCount : (u32)lists->changedCount)
        : 0;
    for (u32 i = 0; i < listChecks; i++) {
        int member = animeShrank ? (int)i : lists->changed[i];
        if (Member(animeList, member, &bytes, &size)
            && size >= 4 + MAP_PROP_ANIME_LIST_FILE_ARCHIVE_IDS_COUNT * 4) {
            for (int j = 0; j < MAP_PROP_ANIME_LIST_FILE_ARCHIVE_IDS_COUNT; j++) {
                s32 id = (s32)Read32(bytes + 4 + j * 4);
                if (id < -1 || id >= (s32)anime->memberCount) {
                    return Fail(error, errorSize, "bm_anime_list %d names animation %d, past the %u there",
                        member, id, anime->memberCount);
                }
            }
        }
    }
    LiveCandidate *buildModelCand = &gen->archives[SpecOf(LIVE_BUILD_MODEL)];
    BOOL buildModelShrank = buildModelCand->old != NULL && buildModel->memberCount < buildModelCand->old->memberCount;
    LiveCandidate *sets = &gen->archives[SpecOf(LIVE_AREA_BUILD)];
    u32 setChecks = buildModelShrank ? areaBuild->memberCount : (u32)sets->changedCount;
    for (u32 i = 0; i < setChecks; i++) {
        int member = buildModelShrank ? (int)i : sets->changed[i];
        if (Member(areaBuild, member, &bytes, &size) && size >= 2) {
            u32 count = Read16(bytes);
            for (u32 j = 0; j < count && 2 + j * 2 + 2 <= size; j++) {
                u32 modelID = Read16(bytes + 2 + j * 2);
                if (modelID >= buildModel->memberCount) {
                    return Fail(error, errorSize, "area_build %d names prop model %u, past the %u in build_model",
                        member, modelID, buildModel->memberCount);
                }
            }
        }
    }
    // The special encounter tables are indexed by saved slots, so a table
    // that shrank would read past itself for a save that already chose.
    LiveCandidate *ex = &gen->archives[SpecOf(LIVE_ENC_EX)];
    for (int i = 0; i < ex->changedCount && ex->old != NULL; i++) {
        const u8 *oldBytes;
        u32 oldSize;
        if (Member(ex->old, ex->changed[i], &oldBytes, &oldSize)
            && Member(Effective(gen, LIVE_ENC_EX), ex->changed[i], &bytes, &size) && size < oldSize) {
            return Fail(error, errorSize, "encdata_ex %d shrank from %u to %u bytes, and saves index it by slot",
                ex->changed[i], oldSize, size);
        }
    }

    // The current area has to fit texture VRAM with room for the people and
    // the cached neighbour sets. The largest shipped area uses about a
    // third of this, so the bound catches a runaway export, not an artist.
    u16 fields[4];
    int currentArea = MapHeader_GetAreaDataArchiveID(fsys->location->mapHeaderID);
    if (AreaRecord(area, currentArea, fields)) {
        u32 texA = 0, plttA = 0, texB = 0, plttB = 0;
        char problem[256];
        if (Member(mapTex, fields[1], &bytes, &size)) {
            CheckTextureSet(bytes, size, &texA, &plttA, problem, sizeof(problem));
        }
        if (Member(propTex, fields[0], &bytes, &size)) {
            CheckTextureSet(bytes, size, &texB, &plttB, problem, sizeof(problem));
        }
        if (texA + texB > 384 * 1024 || plttA + plttB > 32 * 1024) {
            return Fail(error, errorSize,
                "this area's textures need %u bytes of texture VRAM and %u of palette, which leaves no room for people or neighbours",
                texA + texB, plttA + plttB);
        }
        // Prop models the area loads also index the material shapes.
        if (gen->matshpBytes != NULL && gen->matshpSize >= 4
            && Member(areaBuild, fields[0], &bytes, &size)) {
            u32 locators = Read16(gen->matshpBytes);
            for (u32 i = 0; i < Read16(bytes); i++) {
                if (Read16(bytes + 2 + i * 2) >= locators) {
                    return Fail(error, errorSize,
                        "prop model %u has no material shapes; build_model_matshp.dat covers %u models and needs a full asset build",
                        Read16(bytes + 2 + i * 2), locators);
                }
            }
        }
    }

    // Modes that preload terrain attributes apart from the land blocks read
    // an exact number of distinct blocks out of the current matrix.
    if (fsys->mapLoadMode != NULL && fsys->mapLoadMode->useSeparateTerrainAttributes) {
        LiveMatrix parsed;
        int member = MapHeader_GetMapMatrixID(fsys->location->mapHeaderID);
        if (ParseMatrix(matrix, member, fsys->location->mapHeaderID, &parsed)) {
            u16 distinct[TERRAIN_ATTRIBUTES_MAX_BLOCK_COUNT];
            u8 indexes[TERRAIN_ATTRIBUTES_MAP_MATRIX_COUNT];
            char problem[FIELD_DATA_ERROR_SIZE];
            if (!FieldData_ValidateSeparateTerrain(parsed.lands, parsed.width * parsed.height,
                    fsys->mapLoadMode->separateTerrainAttributesBlockCount,
                    TERRAIN_ATTRIBUTES_MAP_MATRIX_COUNT, TERRAIN_ATTRIBUTES_MAX_BLOCK_COUNT,
                    distinct, indexes, problem, sizeof(problem))) {
                return Fail(error, errorSize, "map_matrix %d: %s", member, problem);
            }
        }
    }
    return TRUE;
}

static BOOL CheckMaterialShapes(const u8 *bytes, size_t size, char *error, size_t errorSize)
{
    if (size < 4) {
        return Fail(error, errorSize, "%s is %zu bytes, too small for its counts", MATSHP_PATH, size);
    }
    u32 locators = Read16(bytes);
    u32 ids = Read16(bytes + 2);
    if (4 + (u64)locators * 4 + (u64)ids * 4 != size) {
        return Fail(error, errorSize, "%s lists %u locators and %u shapes in %zu bytes",
            MATSHP_PATH, locators, ids, size);
    }
    for (u32 i = 0; i < locators; i++) {
        u32 count = Read16(bytes + 4 + i * 4);
        u32 at = Read16(bytes + 6 + i * 4);
        if (count != 0 && (at > ids || count > ids - at)) { // empty locators carry 0xFFFF
            return Fail(error, errorSize, "%s locator %u reads shapes %u..%u of %u",
                MATSHP_PATH, i, at, at + count, ids);
        }
    }
    return TRUE;
}

// ---------------------------------------------------------------- what's affected

typedef struct {
    BOOL rebuild;
    BOOL reenter;
    BOOL encounters;
    BOOL initScripts;
    BOOL anyChange;
} LivePlan;

static BOOL InList(const int *list, int count, int value)
{
    for (int i = 0; i < count; i++) {
        if (list[i] == value) {
            return TRUE;
        }
    }
    return FALSE;
}

static void AddUnique(int *list, int *count, int capacity, int value)
{
    if (value >= 0 && !InList(list, *count, value) && *count < capacity) {
        list[(*count)++] = value;
    }
}

// Which part of a land block moved, in the words a toast wants.
static void LandReasons(LiveGeneration *gen, int landID, LiveResult *result)
{
    LiveCandidate *c = &gen->archives[SpecOf(LIVE_LAND)];
    const u8 *fresh, *old;
    u32 freshSize, oldSize;
    if (!Member(c->fresh, landID, &fresh, &freshSize)) {
        return;
    }
    if (!Member(c->old, landID, &old, &oldSize) || oldSize < 16 || freshSize < 16) {
        AddReason(result, "model");
        return;
    }
    s32 f[4], o[4];
    for (int i = 0; i < 4; i++) {
        f[i] = (s32)Read32(fresh + i * 4);
        o[i] = (s32)Read32(old + i * 4);
    }
    u32 fAt = 16, oAt = 16;
    const char *names[4] = { "collision", "props", "model", "heights" };
    for (int i = 0; i < 4; i++) {
        if (f[i] != o[i] || (f[i] > 0 && memcmp(fresh + fAt, old + oAt, f[i]) != 0)) {
            AddReason(result, names[i]);
        }
        fAt += f[i] > 0 ? f[i] : 0;
        oAt += o[i] > 0 ? o[i] : 0;
    }
}

static LivePlan PlanReload(LiveGeneration *gen, FieldSystem *fsys, LiveResult *result,
    BOOL askedReenter)
{
    LivePlan plan = { 0 };
    int mapID = fsys->location->mapHeaderID;
    int matrixID = MapHeader_GetMapMatrixID(mapID);
    int cells[64];
    int cellCount = LandDataManager_GetLoadedMatrixIndexes(fsys->landDataMan, cells, 64);
    LiveMatrix oldMatrix, newMatrix;
    BOOL haveOld = ParseMatrix(gen->archives[SpecOf(LIVE_MATRIX)].old, matrixID, mapID, &oldMatrix);
    BOOL haveNew = ParseMatrix(Effective(gen, LIVE_MATRIX), matrixID, mapID, &newMatrix);
    int lands[128], landCount = 0;
    int headers[64], headerCount = 0;
    int areas[64], areaCount = 0;

    AddUnique(headers, &headerCount, 64, mapID);
    if (fsys->mapMatrix != NULL) {
        for (int i = 0; i < cellCount; i++) {
            if (cells[i] >= 0 && cells[i] < MAP_MATRIX_MAX_SIZE) {
                AddUnique(lands, &landCount, 128, fsys->mapMatrix->data.landDataIDs[cells[i]]);
                AddUnique(headers, &headerCount, 64, fsys->mapMatrix->data.mapHeaderIDs[cells[i]]);
            }
        }
    }
    if (haveNew) {
        for (int i = 0; i < cellCount; i++) {
            if (cells[i] >= 0 && cells[i] < newMatrix.width * newMatrix.height) {
                AddUnique(lands, &landCount, 128, newMatrix.lands[cells[i]]);
                AddUnique(headers, &headerCount, 64, newMatrix.headers[cells[i]]);
            }
        }
    }
    for (int i = 0; i < headerCount; i++) {
        if (headers[i] >= 0 && headers[i] < MAP_HEADER_COUNT) {
            AddUnique(areas, &areaCount, 64, MapHeader_GetAreaDataArchiveID(headers[i]));
        }
    }

    // The matrix itself: only the cells the field holds, unless the grid
    // changed shape or this mode preloads attributes for all of it.
    if (MemberChanged(gen, LIVE_MATRIX, matrixID) && haveOld && haveNew) {
        BOOL shape = oldMatrix.width != newMatrix.width || oldMatrix.height != newMatrix.height;
        BOOL separate = fsys->mapLoadMode != NULL && fsys->mapLoadMode->useSeparateTerrainAttributes;
        if (shape || separate) {
            plan.rebuild = TRUE;
            AddReason(result, "matrix");
        } else {
            for (int i = 0; i < cellCount; i++) {
                int cell = cells[i];
                if (cell >= 0 && cell < newMatrix.width * newMatrix.height
                    && (oldMatrix.lands[cell] != newMatrix.lands[cell]
                        || oldMatrix.headers[cell] != newMatrix.headers[cell]
                        || oldMatrix.altitudes[cell] != newMatrix.altitudes[cell])) {
                    plan.rebuild = TRUE;
                    AddReason(result, "matrix");
                }
            }
        }
    }
    for (int i = 0; i < landCount; i++) {
        if (lands[i] != INVALID_LAND_DATA_ID && MemberChanged(gen, LIVE_LAND, lands[i])) {
            plan.rebuild = TRUE;
            LandReasons(gen, lands[i], result);
        }
    }

    // Areas: the current one supplies props and light, and a neighbour's
    // map texture set is cached beside it, so both kinds count.
    int currentArea = MapHeader_GetAreaDataArchiveID(mapID);
    u16 current[4] = { 0, 0, 0, 0 }, currentOld[4] = { 0, 0, 0, 0 };
    AreaRecord(Effective(gen, LIVE_AREA), currentArea, current);
    if (!AreaRecord(gen->archives[SpecOf(LIVE_AREA)].old, currentArea, currentOld)) {
        memcpy(currentOld, current, sizeof(current));
    }
    for (int i = 0; i < areaCount; i++) {
        if (MemberChanged(gen, LIVE_AREA, areas[i])) {
            plan.rebuild = TRUE;
            AddReason(result, areas[i] == currentArea ? "area" : "neighbour textures");
        }
        u16 fields[4], was[4];
        if (AreaRecord(Effective(gen, LIVE_AREA), areas[i], fields)) {
            if (!AreaRecord(gen->archives[SpecOf(LIVE_AREA)].old, areas[i], was)) {
                memcpy(was, fields, sizeof(fields));
            }
            if (MemberChanged(gen, LIVE_MAP_TEX, fields[1]) || MemberChanged(gen, LIVE_MAP_TEX, was[1])) {
                plan.rebuild = TRUE;
                AddReason(result, areas[i] == currentArea ? "textures" : "neighbour textures");
            }
        }
    }
    if (MemberChanged(gen, LIVE_AREA_BUILD, current[0]) || MemberChanged(gen, LIVE_AREA_BUILD, currentOld[0])
        || MemberChanged(gen, LIVE_PROP_TEX, current[0]) || MemberChanged(gen, LIVE_PROP_TEX, currentOld[0])) {
        plan.rebuild = TRUE;
        AddReason(result, "props");
    }
    if (MemberChanged(gen, LIVE_AREALIGHT, current[3]) || MemberChanged(gen, LIVE_AREALIGHT, currentOld[3])) {
        plan.rebuild = TRUE;
        AddReason(result, "light");
    }
    if (MemberChanged(gen, LIVE_MM_LIST, MapHeader_GetPreloadedMapObjectsArchiveID(mapID))) {
        plan.rebuild = TRUE;
        AddReason(result, "people");
    }
    // Animated textures are matched by name against whichever set is up,
    // and the material shapes index every prop, so neither can be narrowed
    // to this map without reading the sets back.
    if (gen->archives[SpecOf(LIVE_FLDTANIME)].changedCount != 0) {
        plan.rebuild = TRUE;
        AddReason(result, "texture animation");
    }
    if (gen->matshpChanged) {
        plan.rebuild = TRUE;
        AddReason(result, "props");
    }

    // Prop models and their animations, for the set this area loads.
    int propIDs[MAX_MAP_PROP_MODEL_FILES];
    int propCount = 0;
    AddUnique(propIDs, &propCount, MAX_MAP_PROP_MODEL_FILES, 0);
    for (int side = 0; side < 2; side++) {
        const NarcResidentIndex *index = side == 0 ? Effective(gen, LIVE_AREA_BUILD)
                                                    : gen->archives[SpecOf(LIVE_AREA_BUILD)].old;
        int set = side == 0 ? current[0] : currentOld[0];
        const u8 *bytes;
        u32 size;
        if (Member(index, set, &bytes, &size) && size >= 2) {
            for (u32 i = 0; i < Read16(bytes) && 2 + i * 2 + 2 <= size; i++) {
                AddUnique(propIDs, &propCount, MAX_MAP_PROP_MODEL_FILES, Read16(bytes + 2 + i * 2));
            }
        }
    }
    for (int i = 0; i < propCount; i++) {
        if (MemberChanged(gen, LIVE_BUILD_MODEL, propIDs[i])
            || MemberChanged(gen, LIVE_BM_LIST, propIDs[i])) {
            plan.rebuild = TRUE;
            AddReason(result, "props");
        }
        for (int side = 0; side < 2; side++) {
            const NarcResidentIndex *index = side == 0 ? Effective(gen, LIVE_BM_LIST)
                                                        : gen->archives[SpecOf(LIVE_BM_LIST)].old;
            const u8 *bytes;
            u32 size;
            if (Member(index, propIDs[i], &bytes, &size) && size >= 20) {
                for (int j = 0; j < MAP_PROP_ANIME_LIST_FILE_ARCHIVE_IDS_COUNT; j++) {
                    s32 id = (s32)Read32(bytes + 4 + j * 4);
                    if (id >= 0 && MemberChanged(gen, LIVE_BM_ANIME, id)) {
                        plan.rebuild = TRUE;
                        AddReason(result, "prop animation");
                    }
                }
            }
        }
    }

    // Events are the one thing a rebuild can't show. This map's own events
    // mean a real re-entry; a neighbour's will be there when the player
    // crosses into it, because the zone change reads them then.
    if (MemberChanged(gen, LIVE_EVENTS, MapHeader_GetEventsArchiveID(mapID))) {
        plan.reenter = TRUE;
        AddReason(result, "events");
    }
    if (askedReenter) {
        plan.reenter = TRUE;
    }
    if (MapHeader_HasWildEncounters(mapID)
        && MemberChanged(gen, LIVE_ENC, MapHeader_GetWildEncountersArchiveID(mapID))) {
        plan.encounters = TRUE;
        AddReason(result, "encounters");
    }
    if (MemberChanged(gen, LIVE_SCRIPT, MapHeader_GetInitScriptsArchiveID(mapID))) {
        plan.initScripts = TRUE;
    }
    if (MemberChanged(gen, LIVE_SCRIPT, MapHeader_GetScriptsArchiveID(mapID)) || plan.initScripts) {
        AddReason(result, "scripts");
    }
    if (MemberChanged(gen, LIVE_MSG, MapHeader_GetMsgArchiveID(mapID))) {
        AddReason(result, "text");
    }
    if (gen->cameraChanged && gen->camera != NULL
        && FieldCameraZones_DataChangesMap(gen->camera, mapID)) {
        AddReason(result, "camera");
    }
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        plan.anyChange = plan.anyChange || gen->archives[i].changedCount != 0;
    }
    plan.anyChange = plan.anyChange || gen->cameraChanged || gen->matshpChanged;
    return plan;
}

// ---------------------------------------------------------------- staging

static BOOL StageGeneration(LiveGeneration *gen, FieldSystem *fsys, BOOL force,
    char *error, size_t errorSize)
{
    NarcResidentCache *cache = NARC_ResidentCache();
    memset(gen, 0, sizeof(*gen));

    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        LiveCandidate *c = &gen->archives[i];
        c->old = NarcResidentCache_Peek(cache, sArchives[i].id);
        NarcFileIdentity identity;
        BOOL exists = NarcResident_FileIdentity(NARC_Path(sArchives[i].id), &identity);
        if (!exists) {
            memset(&gen->identities[i], 0, sizeof(gen->identities[i]));
            gen->identities[i].size = -1;
            gen->identityValid[i] = TRUE;
            return Fail(error, errorSize, "%s is missing; build the data with tools/dazzling/live.py build",
                NARC_Path(sArchives[i].id));
        }
        gen->identities[i] = identity;
        gen->identityValid[i] = TRUE;
        // Against what's published, never against what polling last
        // reported. A refusal marks the broken file and the good one
        // beside it as seen, so staging from the seen record would lose
        // the good edit once the broken file got repaired.
        c->fileChanged = force || c->old == NULL
            || !NarcResident_SameIdentity(&c->old->identity, &identity);
        if (!c->fileChanged) {
            continue;
        }
        char problem[NARC_RESIDENT_ERROR_SIZE];
        c->fresh = NarcResidentCache_Stage(cache, sArchives[i].id, 1, problem, sizeof(problem));
        if (c->fresh == NULL) {
            return Fail(error, errorSize, "%s", problem);
        }
        if (c->old != NULL && sArchives[i].headerIndexed
            && c->fresh->memberCount != c->old->memberCount) {
            return Fail(error, errorSize,
                "%s now has %u members where this game was built for %u, so the map headers no longer match it; a full build is needed",
                NARC_Path(sArchives[i].id), c->fresh->memberCount, c->old->memberCount);
        }
        // Changed members, by bytes. A rebuilt archive often holds the same
        // members in a new order of offsets, and this is what keeps a
        // one-tile edit from looking like a whole new world.
        c->changed = calloc(c->fresh->memberCount != 0 ? c->fresh->memberCount : 1, sizeof(int));
        if (c->changed == NULL) {
            return Fail(error, errorSize, "cannot allocate the changed-member list");
        }
        for (u32 member = 0; member < c->fresh->memberCount; member++) {
            const u8 *fresh, *old;
            u32 freshSize, oldSize;
            Member(c->fresh, member, &fresh, &freshSize);
            if (c->old == NULL) {
                // Nothing has read this archive yet, so publishing it can't
                // change anything on screen. Its members still get checked
                // below, through the same list, then the list is cleared.
                c->changed[c->changedCount++] = member;
            } else if (!Member(c->old, member, &old, &oldSize) || oldSize != freshSize
                || memcmp(fresh, old, freshSize) != 0) {
                c->changed[c->changedCount++] = member;
            }
        }
        BOOL countMoved = c->old != NULL && c->fresh->memberCount != c->old->memberCount;
        for (int j = 0; j < c->changedCount; j++) {
            const u8 *bytes;
            u32 size;
            char memberProblem[384];
            Member(c->fresh, c->changed[j], &bytes, &size);
            if (!CheckMember(gen, i, c->changed[j], bytes, size, memberProblem, sizeof(memberProblem))) {
                return Fail(error, errorSize, "%s member %d %s",
                    NARC_Path(sArchives[i].id), c->changed[j], memberProblem);
            }
        }
        if (c->old == NULL) {
            c->changedCount = 0;
            c->publish = TRUE;
        } else {
            c->publish = c->changedCount != 0 || countMoved;
        }
    }

    // The two loose files. Both read as snapshots whether or not they moved,
    // because the material shapes are what a later rebuild must use and the
    // camera file is small; that also means a missing one is said out loud.
    char problem[NARC_RESIDENT_ERROR_SIZE];
    if (!NarcResident_ReadFileSnapshot(CAMERA_PATH, &gen->cameraBytes, &gen->cameraSize,
            &gen->cameraIdentity, problem, sizeof(problem))) {
        if (!NarcResident_FileIdentity(CAMERA_PATH, &gen->cameraIdentity)) {
            memset(&gen->cameraIdentity, 0, sizeof(gen->cameraIdentity));
            gen->cameraIdentity.size = -1;
        }
        gen->cameraIdentityValid = TRUE;
        return Fail(error, errorSize, "%s; build it with tools/dazzling/live.py build", problem);
    }
    gen->cameraIdentityValid = TRUE;
    gen->camera = FieldCameraZones_ParseData(gen->cameraBytes, gen->cameraSize, problem, sizeof(problem));
    if (gen->camera == NULL) {
        return Fail(error, errorSize, "%s", problem);
    }
    gen->cameraChanged = FieldCameraZones_DataDigest(gen->camera) != FieldCameraZones_CurrentDigest()
        || FieldCameraZones_DataCount(gen->camera) != FieldCameraZones_CurrentCount();

    if (!NarcResident_ReadFileSnapshot(MATSHP_PATH, &gen->matshpBytes, &gen->matshpSize,
            &gen->matshpIdentity, problem, sizeof(problem))) {
        if (!NarcResident_FileIdentity(MATSHP_PATH, &gen->matshpIdentity)) {
            memset(&gen->matshpIdentity, 0, sizeof(gen->matshpIdentity));
            gen->matshpIdentity.size = -1;
        }
        gen->matshpIdentityValid = TRUE;
        return Fail(error, errorSize, "%s", problem);
    }
    gen->matshpIdentityValid = TRUE;
    if (!CheckMaterialShapes(gen->matshpBytes, gen->matshpSize, error, errorSize)) {
        return FALSE;
    }
    gen->matshpChanged = sMatshpBytes != NULL
        && (gen->matshpSize != sMatshpSize || memcmp(gen->matshpBytes, sMatshpBytes, gen->matshpSize) != 0);

    if (!CheckReferences(gen, fsys, error, errorSize)) {
        return FALSE;
    }

    // Last, every staged archive still has to be the file on disk, and the
    // first one gets asked again. A build that was still running when the
    // reload started would otherwise splice two of its outputs together.
    int first = -1;
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        if (gen->archives[i].fresh != NULL) {
            if (first < 0) first = i;
            if (!NarcResident_VerifyOnDisk(gen->archives[i].fresh)) {
                return Fail(error, errorSize,
                    "%s changed while the reload was reading it; try again once the build finishes",
                    NARC_Path(sArchives[i].id));
            }
        }
    }
    if (first >= 0 && !NarcResident_VerifyOnDisk(gen->archives[first].fresh)) {
        return Fail(error, errorSize,
            "%s changed while the reload was reading it; try again once the build finishes",
            NARC_Path(sArchives[first].id));
    }
    return TRUE;
}

static void NoteSeen(LiveGeneration *gen)
{
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        if (gen->identityValid[i]) {
            sSeen[i] = gen->identities[i];
        } else if (!NarcResident_FileIdentity(NARC_Path(sArchives[i].id), &sSeen[i])) {
            memset(&sSeen[i], 0, sizeof(sSeen[i]));
            sSeen[i].size = -1;
        }
        sSeenValid[i] = TRUE;
    }
    if (gen->cameraIdentityValid) {
        sCameraSeen = gen->cameraIdentity;
    } else if (!NarcResident_FileIdentity(CAMERA_PATH, &sCameraSeen)) {
        memset(&sCameraSeen, 0, sizeof(sCameraSeen));
        sCameraSeen.size = -1;
    }
    sCameraSeenValid = TRUE;
    if (gen->matshpIdentityValid) {
        sMatshpSeen = gen->matshpIdentity;
    } else if (!NarcResident_FileIdentity(MATSHP_PATH, &sMatshpSeen)) {
        memset(&sMatshpSeen, 0, sizeof(sMatshpSeen));
        sMatshpSeen.size = -1;
    }
    sMatshpSeenValid = TRUE;
}

static void PublishGeneration(LiveGeneration *gen)
{
    NarcResidentIndex *candidates[sizeof(sArchives) / sizeof(sArchives[0])];
    NarcResidentIndex *retired[sizeof(sArchives) / sizeof(sArchives[0])];
    int count = 0;
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        if (gen->archives[i].publish && gen->archives[i].fresh != NULL) {
            candidates[count++] = gen->archives[i].fresh;
        }
    }
    NarcResidentCache_Publish(NARC_ResidentCache(), candidates, retired, count);
    if (gen->camera != NULL) {
        FieldCameraZones_InstallData(gen->camera);
        gen->camera = NULL;
    }
    free(sMatshpBytes);
    sMatshpBytes = gen->matshpBytes;
    sMatshpSize = gen->matshpSize;
    gen->matshpBytes = NULL;
}

static void FillArchiveResults(LiveGeneration *gen, LiveResult *result)
{
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        LiveArchiveResult *out = &result->archives[i];
        LiveCandidate *c = &gen->archives[i];
        const NarcResidentIndex *index = Effective(gen, sArchives[i].kind);
        snprintf(out->name, sizeof(out->name), "%s", sArchives[i].name);
        out->changed = c->changedCount != 0;
        out->changedMembers = c->changedCount;
        out->listedCount = c->changedCount < LIVE_MAX_LISTED_MEMBERS
            ? c->changedCount : LIVE_MAX_LISTED_MEMBERS;
        for (int j = 0; j < out->listedCount; j++) {
            out->listed[j] = c->changed[j];
        }
        out->members = index != NULL ? index->memberCount : 0;
        out->bytes = index != NULL ? (u32)index->length : 0;
    }
    result->cameraChanged = gen->cameraChanged;
    result->materialShapesChanged = gen->matshpChanged;
}

// ---------------------------------------------------------------- when it's safe

static const char *BusyReason(FieldSystem *fsys)
{
    if (fsys == NULL || fsys->location == NULL) {
        return "the field isn't up yet";
    }
    if (PersistedMapFeatures_GetID(MiscSaveBlock_GetPersistedMapFeatures(fsys->saveData))
        == DYNAMIC_MAP_FEATURES_DISTORTION_WORLD) {
        return "the Distortion World keeps its own archives, and live reload leaves those out";
    }
    if (FieldSystem_HasChildProcess(fsys)) {
        return "a battle or a full-screen menu is running";
    }
    if (!FieldSystem_IsRunningFieldMap(fsys)) {
        // The field map's heap is gone here (a battle or menu took over),
        // so nothing below may touch the avatar, the signpost or the land.
        return "the field map isn't running";
    }
    if (ScriptManager_IsScriptRunning(fsys)) {
        return "a script is running";
    }
    if (FieldSystem_IsRunningTask(fsys)) {
        return "a menu, map change or cutscene task is running";
    }
    if (fsys->processManager->pause) {
        return "the field is paused";
    }
    if (!IsScreenFadeDone()) {
        return "the screen is fading";
    }
    if (FieldCinematics_HoldsCamera()) {
        return "a cinematic holds the camera";
    }
    if (fsys->signpost != NULL && fsys->signpost->active) {
        return "a signpost is open";
    }
    if (MapObject_IsMoving(PlayerAvatar_GetMapObject(fsys->playerAvatar))) {
        return "the player is mid-step";
    }
    return NULL;
}

static BOOL InDistortionWorld(FieldSystem *fsys)
{
    return fsys != NULL && fsys->saveData != NULL
        && PersistedMapFeatures_GetID(MiscSaveBlock_GetPersistedMapFeatures(fsys->saveData))
            == DYNAMIC_MAP_FEATURES_DISTORTION_WORLD;
}

// ---------------------------------------------------------------- the rebuild

typedef struct {
    int state;
    BOOL reenter;
    BOOL encounters;
    BOOL initScripts;
    Location location;
    double startedMs;
    int sequence;
} LiveTaskData;

static BOOL TileStands(FieldSystem *fsys, int x, int z, fx32 fromY, fx32 *height)
{
    if (x < 0 || z < 0) {
        return FALSE;
    }
    if (fsys->mapMatrix != NULL) {
        int maxX = MapMatrix_GetWidth(fsys->mapMatrix) * MAP_TILES_COUNT_X;
        int maxZ = MapMatrix_GetHeight(fsys->mapMatrix) * MAP_TILES_COUNT_Z;
        if (x >= maxX || z >= maxZ) {
            return FALSE;
        }
    }
    if (TerrainCollisionManager_CheckCollision(fsys, x, z)) {
        return FALSE;
    }
    // A tile outside the loaded blocks reports no attributes and no
    // collision, so the height is what settles whether there's ground.
    u8 source;
    fx32 y = TerrainCollisionManager_GetHeight(fsys, fromY,
        x * MAP_OBJECT_TILE_SIZE + MAP_OBJECT_TILE_SIZE / 2,
        z * MAP_OBJECT_TILE_SIZE + MAP_OBJECT_TILE_SIZE / 2, &source);
    if (source == CALCULATED_HEIGHT_SOURCE_NONE) {
        return FALSE;
    }
    if (height != NULL) {
        *height = y;
    }
    return TRUE;
}

static BOOL TileFreeOfPeople(FieldSystem *fsys, int x, int z)
{
    MapObject *obj = NULL;
    int index = 0;
    while (MapObjectMan_FindObjectWithStatus(fsys->mapObjMan, &obj, &index, MAP_OBJ_STATUS_0) == TRUE) {
        u32 localID = MapObject_GetLocalID(obj);
        if (localID != 0xFF && localID != LOCALID_FOLLOW_MON
            && MapObject_GetX(obj) == x && MapObject_GetZ(obj) == z) {
            return FALSE;
        }
    }
    return TRUE;
}

// After the rebuild the ground may have moved under everyone. Heights come
// from the new blocks, with each object's old height as the hint that picks
// a bridge deck over the water below it. The player gets more: a tile
// that's now a wall, or has no ground at all, moves them to the nearest
// tile they can stand on, and the result says where they went.
static void RescuePlayer(FieldSystem *fsys, LiveResult *result, BOOL arrival)
{
    int index = 0;

    int x = PlayerAvatar_GetXPos(fsys->playerAvatar);
    int z = PlayerAvatar_GetZPos(fsys->playerAvatar);
    const VecFx32 *pos = PlayerAvatar_GetPos(fsys->playerAvatar);
    fx32 height;
    result->playerFromX = x;
    result->playerFromZ = z;
    result->playerToX = x;
    result->playerToZ = z;
    if (TileStands(fsys, x, z, pos->y, &height)) {
        return;
    }
    BOOL wall = x >= 0 && z >= 0 && TerrainCollisionManager_CheckCollision(fsys, x, z);
    BOOL surfing = PlayerAvatar_GetPlayerState(fsys->playerAvatar) == PLAYER_AVATAR_SURFING;

    // Rings outward, in a fixed order, so the same edit always lands the
    // player on the same tile. A surfer wants water first; anyone else
    // wants a tile that isn't water, and either will take what there is
    // rather than stay inside a hill.
    int bestX = x, bestZ = z;
    fx32 bestHeight = pos->y;
    BOOL found = FALSE;
    for (int pass = 0; pass < 2 && !found; pass++) {
        for (int radius = 1; radius <= 24 && !found; radius++) {
            for (int dz = -radius; dz <= radius && !found; dz++) {
                for (int dx = -radius; dx <= radius; dx++) {
                    if (dx != -radius && dx != radius && dz != -radius && dz != radius) {
                        continue;
                    }
                    int tx = x + dx, tz = z + dz;
                    if (tx < 0 || tz < 0 || !TileStands(fsys, tx, tz, pos->y, &height)
                        || !TileFreeOfPeople(fsys, tx, tz)) {
                        continue;
                    }
                    if (pass == 0) {
                        BOOL water = TileBehavior_IsSurfable(
                            TerrainCollisionManager_GetTileBehavior(fsys, tx, tz));
                        if (water != surfing) {
                            continue;
                        }
                    }
                    bestX = tx;
                    bestZ = tz;
                    bestHeight = height;
                    found = TRUE;
                    break;
                }
            }
        }
    }
    if (!found) {
        snprintf(result->playerWhy, sizeof(result->playerWhy),
            "the player is %s and no walkable tile is within 24 tiles",
            wall ? "inside a wall" : "over empty ground");
        return;
    }
    MapObject_SetPosDirFromCoords(PlayerAvatar_GetMapObject(fsys->playerAvatar),
        bestX, 0, bestZ, PlayerAvatar_GetFacingDir(fsys->playerAvatar));
    Player_SetYPos(fsys->playerAvatar, bestHeight);
    fsys->location->x = bestX;
    fsys->location->z = bestZ;
    // The lazy loader reads a diagonal jump as broken movement, so it
    // starts tracking again from the rescue tile.
    LandDataManager_TrackTarget(PlayerAvatar_GetPos(fsys->playerAvatar), fsys->landDataMan);
    result->playerMoved = TRUE;
    result->playerToX = bestX;
    result->playerToZ = bestZ;
    snprintf(result->playerWhy, sizeof(result->playerWhy),
        arrival ? "that tile is %s, so the player moved to the nearest walkable tile"
                : "the player's tile became %s, so they moved to the nearest walkable tile",
        wall ? "a wall" : "empty air");

    // The follower spawned beside the old tile while the field came up.
    MapObject *follower = NULL;
    index = 0;
    while (MapObjectMan_FindObjectWithStatus(fsys->mapObjMan, &follower, &index, MAP_OBJ_STATUS_0) == TRUE) {
        if (MapObject_GetLocalID(follower) == LOCALID_FOLLOW_MON) {
            MapObject_SetPosDirFromCoords(follower, bestX, 0, bestZ,
                PlayerAvatar_GetFacingDir(fsys->playerAvatar));
            MapObject_RecalculateObjectHeight(follower);
        }
    }
}

static void SettlePeople(FieldSystem *fsys, LiveResult *result)
{
    MapObject *obj = NULL;
    int index = 0;
    while (MapObjectMan_FindObjectWithStatus(fsys->mapObjMan, &obj, &index, MAP_OBJ_STATUS_0) == TRUE) {
        MapObject_RecalculateObjectHeight(obj);
    }
    RescuePlayer(fsys, result, FALSE);
}

static void FinishMessage(LiveResult *result);
static void WriteStatusFile(void);

static BOOL LiveReloadTask(FieldTask *task)
{
    FieldSystem *fsys = FieldTask_GetFieldSystem(task);
    LiveTaskData *data = FieldTask_GetEnv(task);

    switch (data->state) {
    case 0:
        if (fsys->unk_04 != NULL && fsys->unk_04->mapPopup != NULL) {
            MapNamePopUp_Hide(fsys->unk_04->mapPopup);
        }
        Signpost_DoCommand(fsys, SIGNPOST_CMD_REMOVE);
        FieldTransition_FinishMap(task);
        data->state++;
        break;
    case 1:
        if (data->reenter) {
            // The ordinary map change, back into the same tile: objects,
            // matrix, weather, local flags and the transition script all
            // come up the way an arrival brings them up.
            FieldTask_ChangeMapByLocation(task, &data->location);
        } else {
            FieldMapChange_ReloadMapMatrix(fsys);
        }
        data->state++;
        break;
    case 2:
        if (!data->reenter) {
            if (data->encounters) {
                MapHeaderData_LoadWildEncounters(&fsys->mapHeaderData->wildEncounters,
                    fsys->location->mapHeaderID);
            }
            if (data->initScripts) {
                MapHeaderData_ReloadInitScripts(fsys);
            }
        }
        FieldTransition_StartMap(task);
        data->state++;
        break;
    case 3:
        SettlePeople(fsys, &sResult);
        sResult.rebuildMs = NowMs() - data->startedMs;
        snprintf(sResult.status, sizeof(sResult.status), "done");
        FinishMessage(&sResult);
        SetMessage(sResult.message, TRUE);
        WriteStatusFile();
        Heap_Free(data);
        return TRUE;
    }
    return FALSE;
}

static void ReasonsText(LiveResult *result, char *out, size_t cap)
{
    out[0] = '\0';
    for (int i = 0; i < result->reasonCount; i++) {
        size_t used = strlen(out);
        if (used + 2 < cap) {
            snprintf(out + used, cap - used, "%s%s", i != 0 ? ", " : "", result->reasons[i]);
        }
    }
}

static void FinishMessage(LiveResult *result)
{
    char name[96], reasons[384];
    PrettyMapName(result->mapID, name, sizeof(name));
    ReasonsText(result, reasons, sizeof(reasons));
    if (strcmp(result->status, "refused") == 0) {
        snprintf(result->message, sizeof(result->message), "Live reload refused: %s", result->error);
    } else if (HasReason(result, "the change is loaded, and it isn't on this map")) {
        snprintf(result->message, sizeof(result->message),
            "Live reload: the change is loaded, and it isn't on %s", name);
    } else if (strcmp(result->action, "none") == 0) {
        snprintf(result->message, sizeof(result->message),
            "Live reload: %s", reasons[0] != '\0' ? reasons : "nothing changed here");
    } else if (result->reentered) {
        snprintf(result->message, sizeof(result->message), "Reloaded %s and re-entered it: %s",
            name, reasons[0] != '\0' ? reasons : "events");
    } else {
        snprintf(result->message, sizeof(result->message), "Reloaded %s: %s",
            name, reasons[0] != '\0' ? reasons : "map");
    }
    if (result->playerMoved) {
        size_t used = strlen(result->message);
        snprintf(result->message + used, sizeof(result->message) - used,
            ". Moved the player to %d, %d", result->playerToX, result->playerToZ);
    } else if (result->playerWhy[0] != '\0' && strcmp(result->action, "none") != 0) {
        size_t used = strlen(result->message);
        snprintf(result->message + used, sizeof(result->message) - used, ". %s", result->playerWhy);
    }
}

// ---------------------------------------------------------------- applying

static BOOL sPending;
static BOOL sPendingReenter;
static BOOL sPendingForce;
static char sPendingRequest[128];
static BOOL sPendingToast;
static BOOL sPendingAsked; // a person or a token asked, not just polling

static void ApplyReload(FieldSystem *fsys, BOOL askedReenter, BOOL force, BOOL toast, BOOL asked)
{
    LiveGeneration gen;
    char error[512] = "";
    LiveResult *result = &sResult;
    int sequence = result->sequence + 1;
    char request[128];
    snprintf(request, sizeof(request), "%s", sPendingRequest);
    memset(result, 0, sizeof(*result));
    result->sequence = sequence;
    result->mapID = fsys->location != NULL ? fsys->location->mapHeaderID : -1;
    snprintf(result->request, sizeof(result->request), "%s", request);
    snprintf(result->action, sizeof(result->action), "none");

    if (InDistortionWorld(fsys)) {
        snprintf(result->status, sizeof(result->status), "refused");
        snprintf(result->error, sizeof(result->error),
            "the Distortion World keeps its own archives (tw_arc, tw_arc_attr, tw_arc_etc), and live reload leaves those out; nothing was published, so leave it and reload there");
        FinishMessage(result);
        SetMessage(result->message, toast);
        WriteStatusFile();
        return;
    }

    double started = NowMs();
    if (!StageGeneration(&gen, fsys, force, error, sizeof(error))) {
        NoteSeen(&gen);
        FillArchiveResults(&gen, result);
        FreeGeneration(&gen, FALSE);
        result->stageMs = NowMs() - started;
        snprintf(result->status, sizeof(result->status), "refused");
        snprintf(result->error, sizeof(result->error), "%s. Nothing changed", error);
        FinishMessage(result);
        SetMessage(result->message, toast);
        WriteStatusFile();
        return;
    }
    result->stageMs = NowMs() - started;
    NoteSeen(&gen);
    FillArchiveResults(&gen, result);
    LivePlan plan = PlanReload(&gen, fsys, result, askedReenter);
    PublishGeneration(&gen);
    FreeGeneration(&gen, TRUE);
    result->ok = TRUE;

    if (!plan.rebuild && !plan.reenter) {
        // Scripts, text, encounters and the camera need no field rebuild.
        // The camera eases to its new zones from the offsets it has already
        // applied, which is both nicer and where a fresh start ends up.
        if (plan.encounters) {
            MapHeaderData_LoadWildEncounters(&fsys->mapHeaderData->wildEncounters,
                fsys->location->mapHeaderID);
        }
        if (plan.initScripts) {
            MapHeaderData_ReloadInitScripts(fsys);
        }
        snprintf(result->status, sizeof(result->status), "done");
        snprintf(result->action, sizeof(result->action), "%s", plan.anyChange ? "data" : "none");
        if (!plan.anyChange) {
            AddReason(result, "nothing changed on disk");
        } else if (result->reasonCount == 0) {
            AddReason(result, "the change is loaded, and it isn't on this map");
        }
        FinishMessage(result);
        // Polling also adopts the loose files once at boot, and that
        // round changes nothing. Only say so when somebody asked.
        if (plan.anyChange || asked) {
            SetMessage(result->message, toast);
        }
        WriteStatusFile();
        return;
    }

    LiveTaskData *data = Heap_AllocAtEnd(HEAP_ID_FIELD3, sizeof(*data));
    memset(data, 0, sizeof(*data));
    data->reenter = plan.reenter;
    data->encounters = plan.encounters;
    data->initScripts = plan.initScripts;
    data->startedMs = NowMs();
    data->sequence = sequence;
    Location_Set(&data->location, fsys->location->mapHeaderID, WARP_ID_NONE,
        PlayerAvatar_GetXPos(fsys->playerAvatar), PlayerAvatar_GetZPos(fsys->playerAvatar),
        PlayerAvatar_GetFacingDir(fsys->playerAvatar));
    result->reentered = plan.reenter;
    snprintf(result->status, sizeof(result->status), "rebuilding");
    snprintf(result->action, sizeof(result->action), "%s", plan.reenter ? "reenter" : "rebuild");
    if (result->reasonCount == 0) {
        AddReason(result, plan.reenter ? "asked to re-enter" : "map");
    }
    FinishMessage(result);
    FieldSystem_CreateTask(fsys, LiveReloadTask, data);
}

static BOOL QueueReload(BOOL reenter, BOOL force, BOOL toast, const char *request, BOOL asked)
{
    BOOL wasPending = sPending;
    sPending = TRUE;
    sPendingReenter = sPendingReenter || reenter;
    sPendingForce = sPendingForce || force;
    sPendingToast = sPendingToast || toast;
    sPendingAsked = sPendingAsked || asked;
    if (request != NULL && request[0] != '\0') {
        snprintf(sPendingRequest, sizeof(sPendingRequest), "%s", request);
    }
    return wasPending;
}

static BOOL TakePending(FieldSystem *fsys)
{
    if (!sPending || BusyReason(fsys) != NULL) {
        return FALSE;
    }
    BOOL reenter = sPendingReenter, force = sPendingForce, toast = sPendingToast;
    BOOL asked = sPendingAsked;
    sPending = sPendingReenter = sPendingForce = sPendingToast = sPendingAsked = FALSE;
    ApplyReload(fsys, reenter, force, toast, asked);
    sPendingRequest[0] = '\0';
    return TRUE;
}

// A changed file, or a new token from live.py, which writes one after it
// lays a build out. The token matters on Windows, where stat has a second
// of resolution and a quick same-size edit can look like nothing happened.
static BOOL PollChanged(BOOL *force, char *request, size_t requestCap, BOOL *adopting)
{
    *force = FALSE;
    *adopting = FALSE;
    request[0] = '\0';
    FILE *file = fopen(REQUEST_PATH, "rb");
    if (file != NULL) {
        char token[128] = "";
        size_t read = fread(token, 1, sizeof(token) - 1, file);
        fclose(file);
        token[read] = '\0';
        for (char *p = token; *p != '\0'; p++) {
            if (*p == '\n' || *p == '\r') *p = '\0';
        }
        if (!sRequestSeenValid) {
            snprintf(sRequestSeen, sizeof(sRequestSeen), "%s", token);
            sRequestSeenValid = TRUE;
        } else if (token[0] != '\0' && strcmp(token, sRequestSeen) != 0) {
            snprintf(sRequestSeen, sizeof(sRequestSeen), "%s", token);
            snprintf(request, requestCap, "%s", token);
            *force = TRUE;
            return TRUE;
        }
    } else if (!sRequestSeenValid) {
        sRequestSeen[0] = '\0';
        sRequestSeenValid = TRUE;
    }

    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        NarcFileIdentity identity;
        if (!NarcResident_FileIdentity(NARC_Path(sArchives[i].id), &identity)) {
            // Worth saying once. A size of -1 is the seen record for a
            // missing file, as it is for the loose files below, so polling
            // waits quietly until the archive comes back.
            if (sSeenValid[i] && sSeen[i].size != -1) {
                memset(&sSeen[i], 0, sizeof(sSeen[i]));
                sSeen[i].size = -1;
                return TRUE;
            }
            continue;
        }
        if (!sSeenValid[i]) {
            // First sight: the published generation came from this file, or
            // nothing has read it yet. Either way it isn't an edit.
            NarcResidentIndex *old = NarcResidentCache_Peek(NARC_ResidentCache(), sArchives[i].id);
            sSeen[i] = old != NULL ? old->identity : identity;
            sSeenValid[i] = TRUE;
            NarcResident_Release(old);
            if (!NarcResident_SameIdentity(&sSeen[i], &identity)) {
                return TRUE;
            }
            continue;
        }
        if (!NarcResident_SameIdentity(&sSeen[i], &identity)) {
            return TRUE;
        }
    }
    if (!sCameraSeenValid || !sMatshpSeenValid) {
        *adopting = TRUE;
        return TRUE; // adopt the loose files once, camera included, silently
    }
    // A missing file keeps a size of -1 as its seen identity, so polling
    // says it once and then waits for the file to come back.
    NarcFileIdentity *seens[2] = { &sCameraSeen, &sMatshpSeen };
    const char *paths[2] = { CAMERA_PATH, MATSHP_PATH };
    for (int i = 0; i < 2; i++) {
        NarcFileIdentity identity;
        if (!NarcResident_FileIdentity(paths[i], &identity)) {
            if (seens[i]->size != -1) {
                memset(seens[i], 0, sizeof(*seens[i]));
                seens[i]->size = -1;
                return TRUE;
            }
            continue;
        }
        if (!NarcResident_SameIdentity(seens[i], &identity)) {
            return TRUE;
        }
    }
    return FALSE;
}

// live.py run --map: warp once, as soon as the field is free to take it,
// then settle the player once the arrival is done. Events only get the
// tile close -- south of a warp is a doorstep from outside and outside the
// room from indoors -- so the same ring search that rescues a reload
// decides where the player can actually stand, typed tile or chosen one.
static void MaybeStartWarp(FieldSystem *fsys)
{
    static int state; // 0 waiting to warp, 1 waiting to arrive, 2 done
    static int targetMap = -1, targetX, targetZ;
    static const char *spec;
    static BOOL specRead;
    if (!specRead) {
        spec = getenv("SIM_LIVE_WARP");
        specRead = TRUE;
    }
    if (state == 2 || spec == NULL || spec[0] == '\0' || fsys == NULL) {
        return;
    }
    if (state == 1) {
        // An arrival script gets to finish first: it may move the player
        // somewhere better than any search would.
        if (fsys->location == NULL || fsys->location->mapHeaderID != targetMap || BusyReason(fsys) != NULL) {
            return;
        }
        state = 2;
        LiveResult *result = &sResult;
        result->mapID = targetMap;
        result->playerMoved = FALSE;
        result->playerWhy[0] = '\0';
        RescuePlayer(fsys, result, TRUE);
        if (result->playerMoved || result->playerWhy[0] != '\0') {
            char name[96], message[512];
            PrettyMapName(targetMap, name, sizeof(name));
            if (result->playerMoved) {
                snprintf(message, sizeof(message), "%s %d, %d: %s, at %d, %d",
                    name, targetX, targetZ, result->playerWhy,
                    result->playerToX, result->playerToZ);
            } else {
                snprintf(message, sizeof(message), "%s %d, %d: %s",
                    name, targetX, targetZ, result->playerWhy);
            }
            SetMessage(message, TRUE);
        }
        WriteStatusFile();
        return;
    }
    char name[128];
    int x = 0, z = 0;
    if (sscanf(spec, "%127[^:]:%d,%d", name, &x, &z) < 1) {
        state = 2;
        return;
    }
    const HeadlessName *map = Headless_Lookup(kHeadlessMapHeaders, kHeadlessMapHeadersCount, name);
    if (map == NULL) {
        fprintf(stderr, "[live] SIM_LIVE_WARP names %s, which isn't a map\n", name);
        state = 2;
        return;
    }
    if (BusyReason(fsys) == NULL && DEBUG_WarpToCoords(map->id, x, z, DIR_SOUTH)) {
        targetMap = map->id;
        targetX = x;
        targetZ = z;
        state = 1;
    }
}

void LiveReload_FieldFrame(FieldSystem *fieldSystem)
{
    static double nextPollMs;
    BOOL requested;

    requested = atomic_exchange(&sRequested, FALSE);
    if (requested && fieldSystem != NULL && InDistortionWorld(fieldSystem)) {
        SetMessage("Live reload leaves the Distortion World's own archives out; "
            "leave it and reload there", TRUE);
        requested = FALSE;
    }
    if (requested) {
        BOOL wasPending = QueueReload(FALSE, TRUE, TRUE, NULL, TRUE);
        const char *busy = fieldSystem != NULL ? BusyReason(fieldSystem) : NULL;
        if (busy != NULL && !wasPending) {
            char message[512];
            snprintf(message, sizeof(message),
                "Live reload is waiting: %s. It'll apply as soon as you're free", busy);
            SetMessage(message, TRUE);
        }
    }
    if (fieldSystem == NULL) {
        return;
    }
    MaybeStartWarp(fieldSystem);
    if (TakePending(fieldSystem)) {
        return;
    }

    // Off means off: no stat, no file, no cost. Lockstep doesn't poll even
    // when it's on, because a run that reloads on a wall clock isn't a run
    // anyone can repeat.
    if (!SIM_Config_prj_LiveReload() || SIM_Control_Enabled() || InDistortionWorld(fieldSystem)) {
        return;
    }
    double now = NowMs();
    if (now < nextPollMs) {
        return;
    }
    nextPollMs = now + 1000.0;
    if (sPending) {
        return; // one reload is already waiting; don't ask the disk again
    }
    BOOL force, adopting;
    char request[128];
    if (PollChanged(&force, request, sizeof(request), &adopting)) {
        // A token means live.py built on purpose, so its round gets an
        // answer even when nothing moved. A bare file change only speaks
        // when something really changed or refused.
        BOOL wasPending = QueueReload(FALSE, force, TRUE, request, force);
        const char *busy = BusyReason(fieldSystem);
        if (busy != NULL && !wasPending && !adopting) {
            char message[512];
            snprintf(message, sizeof(message),
                "Live reload is waiting: %s. It'll apply as soon as you're free", busy);
            SetMessage(message, TRUE);
        }
        TakePending(fieldSystem);
    }
}

// ---------------------------------------------------------------- reporting

typedef struct {
    char *buf;
    size_t cap;
    size_t len;
} LiveOut;

static void OutFmt(LiveOut *o, const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    if (o->len < o->cap) {
        int n = vsnprintf(o->buf + o->len, o->cap - o->len, fmt, args);
        if (n > 0) {
            o->len += (size_t)n;
        }
    }
    va_end(args);
}

static void OutString(LiveOut *o, const char *s)
{
    OutFmt(o, "\"");
    for (const unsigned char *p = (const unsigned char *)s; *p != '\0'; p++) {
        if (*p == '"' || *p == '\\') OutFmt(o, "\\%c", *p);
        else if (*p == '\n') OutFmt(o, "\\n");
        else if (*p >= 0x20) OutFmt(o, "%c", *p);
    }
    OutFmt(o, "\"");
}

static void ResultJson(LiveOut *o, FieldSystem *fsys, const LiveResult *r)
{
    const char *busy = fsys != NULL ? BusyReason(fsys) : "the field isn't up yet";
    const char *mapName = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount, r->mapID);
    NarcResidentCache *cache = NARC_ResidentCache();

    OutFmt(o, "{\"ok\":%s,\"status\":\"%s\",\"action\":\"%s\",\"sequence\":%d",
        r->ok || strcmp(r->status, "deferred") == 0 || strcmp(r->status, "idle") == 0 ? "true" : "false",
        r->status, r->action, r->sequence);
    OutFmt(o, ",\"map\":");
    OutString(o, mapName != NULL ? mapName : "MAP_HEADER_?");
    OutFmt(o, ",\"map_id\":%d,\"pending\":%s,\"busy\":", r->mapID, sPending ? "true" : "false");
    if (busy != NULL) OutString(o, busy); else OutFmt(o, "null");
    OutFmt(o, ",\"message\":");
    OutString(o, r->message);
    OutFmt(o, ",\"error\":");
    if (r->error[0] != '\0') OutString(o, r->error); else OutFmt(o, "null");
    OutFmt(o, ",\"request\":");
    OutString(o, r->request);
    OutFmt(o, ",\"rebuilt\":%s,\"reentered\":%s,\"stage_ms\":%.2f,\"rebuild_ms\":%.2f",
        strcmp(r->action, "rebuild") == 0 || strcmp(r->action, "reenter") == 0 ? "true" : "false",
        r->reentered ? "true" : "false", r->stageMs, r->rebuildMs);
    OutFmt(o, ",\"changed\":[");
    for (int i = 0; i < r->reasonCount; i++) {
        OutFmt(o, "%s", i != 0 ? "," : "");
        OutString(o, r->reasons[i]);
    }
    OutFmt(o, "],\"refused\":[");
    if (strcmp(r->status, "refused") == 0 && r->error[0] != '\0') {
        OutString(o, r->error);
    }
    OutFmt(o, "],\"archives\":[");
    for (int i = 0; i < LIVE_ARCHIVE_COUNT; i++) {
        const LiveArchiveResult *a = &r->archives[i];
        OutFmt(o, "%s{\"name\":\"%s\",\"path\":", i != 0 ? "," : "",
            a->name[0] != '\0' ? a->name : sArchives[i].name);
        OutString(o, NARC_Path(sArchives[i].id));
        OutFmt(o, ",\"changed\":%s,\"changed_members\":%d,\"members\":%u,\"bytes\":%u,\"member_ids\":[",
            a->changed ? "true" : "false", a->changedMembers, a->members, a->bytes);
        for (int j = 0; j < a->listedCount; j++) {
            OutFmt(o, "%s%d", j != 0 ? "," : "", a->listed[j]);
        }
        OutFmt(o, "]}");
    }
    OutFmt(o, "],\"camera\":{\"changed\":%s,\"zones\":%u,\"digest\":%u,\"compiled_zones\":%u,"
        "\"compiled_digest\":%u,\"from_file\":%s}",
        r->cameraChanged ? "true" : "false", FieldCameraZones_CurrentCount(),
        FieldCameraZones_CurrentDigest(), FieldCameraZones_CompiledCount(),
        FieldCameraZones_CompiledDigest(), FieldCameraZones_UsingDataFile() ? "true" : "false");
    OutFmt(o, ",\"material_shapes_changed\":%s", r->materialShapesChanged ? "true" : "false");
    OutFmt(o, ",\"player_moved\":");
    if (r->playerMoved || r->playerWhy[0] != '\0') {
        OutFmt(o, "{\"moved\":%s,\"from\":[%d,%d],\"to\":[%d,%d],\"why\":",
            r->playerMoved ? "true" : "false", r->playerFromX, r->playerFromZ,
            r->playerToX, r->playerToZ);
        OutString(o, r->playerWhy);
        OutFmt(o, "}");
    } else {
        OutFmt(o, "null");
    }
    if (fsys != NULL && fsys->location != NULL && FieldSystem_IsRunningFieldMap(fsys)) {
        int mapID = fsys->location->mapHeaderID;
        int cells[64];
        int cellCount = fsys->landDataMan != NULL
            ? LandDataManager_GetLoadedMatrixIndexes(fsys->landDataMan, cells, 64) : 0;
        OutFmt(o, ",\"ids\":{\"area\":%u,\"matrix\":%u,\"events\":%u,\"scripts\":%u,"
            "\"init_scripts\":%u,\"text\":%u,\"encounters\":%d,\"preload\":%u,\"loaded_cells\":[",
            MapHeader_GetAreaDataArchiveID(mapID), MapHeader_GetMapMatrixID(mapID),
            MapHeader_GetEventsArchiveID(mapID), MapHeader_GetScriptsArchiveID(mapID),
            MapHeader_GetInitScriptsArchiveID(mapID), MapHeader_GetMsgArchiveID(mapID),
            MapHeader_HasWildEncounters(mapID) ? (int)MapHeader_GetWildEncountersArchiveID(mapID) : -1,
            MapHeader_GetPreloadedMapObjectsArchiveID(mapID));
        for (int i = 0; i < cellCount; i++) {
            OutFmt(o, "%s%d", i != 0 ? "," : "", cells[i]);
        }
        OutFmt(o, "],\"land_ids\":[");
        for (int i = 0; i < cellCount; i++) {
            OutFmt(o, "%s%u", i != 0 ? "," : "",
                fsys->mapMatrix != NULL && cells[i] >= 0 && cells[i] < MAP_MATRIX_MAX_SIZE
                    ? fsys->mapMatrix->data.landDataIDs[cells[i]] : 0);
        }
        OutFmt(o, "],\"player\":[%d,%d],\"player_state\":%d}",
            fsys->playerAvatar != NULL ? PlayerAvatar_GetXPos(fsys->playerAvatar) : -1,
            fsys->playerAvatar != NULL ? PlayerAvatar_GetZPos(fsys->playerAvatar) : -1,
            fsys->playerAvatar != NULL ? PlayerAvatar_GetPlayerState(fsys->playerAvatar) : -1);
        OutFmt(o, ",\"weather\":%u",
            FieldOverworldState_GetWeather(SaveData_GetFieldOverworldState(fsys->saveData)));
    }
    OutFmt(o, ",\"live_generations\":%u,\"resident_bytes\":%zu,\"live_reload\":%s}",
        NarcResidentCache_LiveGenerations(cache), NarcResidentCache_LiveBytes(cache),
        SIM_Config_prj_LiveReload() ? "true" : "false");
}

// live.py watch reads this to print what the game answered. Lockstep has a
// reply of its own and doesn't write files it wasn't asked for.
static void WriteStatusFile(void)
{
    if (SIM_Control_Enabled()) {
        return;
    }
    char json[16384];
    LiveOut out = { json, sizeof(json), 0 };
    ResultJson(&out, DEBUG_GetFieldSystem(), &sResult);
    char tmp[128];
    snprintf(tmp, sizeof(tmp), "%s.tmp", STATUS_PATH);
    FILE *file = fopen(tmp, "wb");
    if (file == NULL) {
        return;
    }
    fwrite(json, 1, strlen(json), file);
    fputc('\n', file);
    fclose(file);
    remove(STATUS_PATH);
    rename(tmp, STATUS_PATH);
}

static BOOL JsonFlag(const char *line, const char *key)
{
    char pattern[64];
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    const char *p = strstr(line, pattern);
    if (p == NULL) {
        return FALSE;
    }
    p = strchr(p + strlen(pattern), ':');
    if (p == NULL) {
        return FALSE;
    }
    p++;
    while (*p == ' ' || *p == '\t') p++;
    return strncmp(p, "true", 4) == 0;
}

void LiveReload_Command(const char *line, char *reply, size_t cap)
{
    FieldSystem *fsys = DEBUG_GetFieldSystem();
    LiveOut out = { reply, cap, 0 };

    if (fsys == NULL) {
        snprintf(reply, cap, "{\"ok\":false,\"status\":\"refused\",\"error\":\"not in the field; "
            "load a save first, then reload\"}");
        return;
    }
    if (JsonFlag(line, "status")) {
        if (sResult.mapID < 0 && fsys->location != NULL) {
            sResult.mapID = fsys->location->mapHeaderID;
        }
        ResultJson(&out, fsys, &sResult);
        return;
    }
    BOOL askedReenter = JsonFlag(line, "reenter");
    const char *busy = BusyReason(fsys);
    if (busy != NULL && !InDistortionWorld(fsys)) {
        // Queued, not dropped: the field frame applies it as soon as the
        // script, battle, menu or map change lets go.
        QueueReload(askedReenter, TRUE, FALSE, NULL, TRUE);
        LiveResult deferred;
        memset(&deferred, 0, sizeof(deferred));
        deferred.sequence = sResult.sequence;
        deferred.mapID = fsys->location != NULL ? fsys->location->mapHeaderID : -1;
        deferred.ok = TRUE;
        snprintf(deferred.status, sizeof(deferred.status), "deferred");
        snprintf(deferred.action, sizeof(deferred.action), "none");
        snprintf(deferred.message, sizeof(deferred.message),
            "Live reload deferred: %s. It'll apply as soon as the player is free", busy);
        if (strcmp(sResult.status, "rebuilding") != 0) {
            sResult = deferred;
        }
        ResultJson(&out, fsys, &deferred);
        return;
    }
    sPending = sPendingReenter = sPendingForce = sPendingToast = sPendingAsked = FALSE;
    ApplyReload(fsys, askedReenter, TRUE, FALSE, TRUE);
    ResultJson(&out, fsys, &sResult);
}
