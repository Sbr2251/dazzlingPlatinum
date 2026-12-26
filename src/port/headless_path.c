// Walkable routes for the lockstep protocol (docs/headless_protocol.md).
//
// The search asks the game itself whether a step works. It places the
// player's own map object on a candidate tile, calls
// PlayerAvatar_CheckCollision and the height and bridge updates a real step
// makes, and puts every field back exactly as it found it before replying.
// Ledges, stairs, slopes, two-level bridges, water, people, dynamic gym
// furniture and directional tiles therefore behave here the way they behave
// under the player's feet, because no second copy of those rules exists to
// drift away from the first.
//
// Only loaded chunks are searched. A target beyond them returns the best
// partial route toward the edge, and the caller walks it, lets the game load
// more ground, and asks again.
#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/field/dynamic_map_features.h"
#include "constants/field/map.h"
#include "constants/map_object.h"
#include "constants/player_avatar.h"
#include "generated/vars_flags.h"
#include "headless_names.h"
#include "headless_play_internal.h"

#include "port/debug_field.h"
#include "port/headless_game.h"
#include "port/headless_play.h"
#include "port/sim_config_prj.h"

#include "field/field_system.h"
#include "field_task.h"
#include "map_header.h"
#include "map_header_data.h"
#include "map_matrix.h"
#include "map_object.h"
#include "map_object_move.h"
#include "map_tile_behavior.h"
#include "overlay005/land_data.h"
#include "persisted_map_features_init.h"
#include "player_avatar.h"
#include "player_move.h"
#include "script_manager.h"
#include "terrain_collision_manager.h"
#include "trainer_encounter.h"

extern unsigned long long SIM_Headless_FrameCount(void);

// Every chunk the game can load at once (5x5 on the port), every tile in
// them, and a node for each way of standing on one that the search keeps
// apart: four headings at each of two bridge
// levels, walking or surfing. Open sea while surfing
// is nearly all walkable, so anything smaller is a pool the sea can drain.
// The limit still gets reported when it's hit, because a door inherits its
// height and could in principle add a variant this doesn't count.
#define PATH_NODES (LAND_DATA_LOADED_MAP_COUNT * MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z * 16)
#define PATH_HASH 1048576

typedef enum { STEP_WALK, STEP_JUMP, STEP_DOOR, STEP_WARP } StepKind;

typedef struct {
    int x, z;
    fx32 yFx;
    int y;
    BOOL bridge;
    u8 behavior;
    int parent;
    int dir;              // direction taken from the parent
    StepKind kind;
    int cost;
    BOOL closed;
    BOOL grass;
    int trigger;          // script id, or -1
    int trainer;          // local id, or -1
    BOOL surfing;
    BOOL terminal;        // a warp tile: the game leaves, so nothing follows
} PathNode;

typedef struct {
    FieldSystem *field;
    MapObject *player;
    BOOL avoidGrass, avoidTrainers, avoidTriggers;
    int targetWarp;       // warp event index the route may use, or -1
    BOOL allowWarpTile;   // the target itself is a warp or door tile
    int warpX, warpZ;
    BOOL hitUnloaded;
    BOOL hitLimit;
    int nodeLimit;
    BOOL hitForced;
    int forcedX, forcedZ;
} Search;

static PathNode sNodes[PATH_NODES];
static int sNodeCount;
static int sHash[PATH_HASH];
static int sHeap[PATH_NODES * 2];
static int sHeapCount;

// ------------------------------------------------------------- probe player

typedef struct {
    u32 status;
    int x, y, z, xPrev, yPrev, zPrev, facing, moving;
    VecFx32 pos;
    u32 curr, prev;
    int avatarState;
} ProbeSave;

static void ProbeSaveAll(MapObject *obj, ProbeSave *save)
{
    save->status = MapObject_GetStatus(obj);
    save->x = MapObject_GetX(obj);
    save->y = MapObject_GetY(obj);
    save->z = MapObject_GetZ(obj);
    save->xPrev = MapObject_GetXPrev(obj);
    save->yPrev = MapObject_GetYPrev(obj);
    save->zPrev = MapObject_GetZPrev(obj);
    save->facing = MapObject_GetFacingDir(obj);
    save->moving = MapObject_GetMovingDir(obj);
    MapObject_GetPosPtr(obj, &save->pos);
    save->curr = MapObject_GetCurrTileBehavior(obj);
    save->prev = MapObject_GetPrevTileBehavior(obj);
    save->avatarState = PlayerAvatar_GetPlayerState(MapObject_FieldSystem(obj)->playerAvatar);
}

static void ProbeRestore(MapObject *obj, const ProbeSave *save)
{
    MapObject_SetStatus(obj, save->status);
    MapObject_SetX(obj, save->x);
    MapObject_SetY(obj, save->y);
    MapObject_SetZ(obj, save->z);
    MapObject_SetXPrev(obj, save->xPrev);
    MapObject_SetYPrev(obj, save->yPrev);
    MapObject_SetZPrev(obj, save->zPrev);
    // Nothing the search calls turns the player; this only fires if a
    // future collision rule starts to.
    if (MapObject_GetFacingDir(obj) != save->facing) MapObject_Face(obj, save->facing);
    if (MapObject_GetMovingDir(obj) != save->moving) MapObject_Turn(obj, save->moving);
    MapObject_SetPos(obj, &save->pos);
    MapObject_SetCurrTileBehavior(obj, save->curr);
    MapObject_SetPrevTileBehavior(obj, save->prev);
    PlayerAvatar_SetPlayerState(MapObject_FieldSystem(obj)->playerAvatar, save->avatarState);
}

static void ProbePlace(Search *s, int x, int z, fx32 yFx, int y, BOOL bridge, u8 behavior)
{
    MapObject *obj = s->player;
    MapObject_SetX(obj, x);
    MapObject_SetY(obj, y);
    MapObject_SetZ(obj, z);
    VecFx32 pos;
    VecFx32_SetPosFromMapCoords(x, z, &pos);
    pos.y = yFx;
    MapObject_SetPos(obj, &pos);
    MapObject_SetElevatedBridgeStatus(obj, bridge);
    MapObject_SetCurrTileBehavior(obj, behavior);
    MapObject_SetPrevTileBehavior(obj, behavior);
}

static void ProbePlaceNode(Search *s, const PathNode *node)
{
    ProbePlace(s, node->x, node->z, node->yFx, node->y, node->bridge, node->behavior);
    PlayerAvatar_SetPlayerState(s->field->playerAvatar,
                                node->surfing ? PLAYER_AVATAR_SURFING : PLAYER_AVATAR_WALKING);
    MapObject_SetXPrev(s->player, node->x);
    MapObject_SetYPrev(s->player, node->y);
    MapObject_SetZPrev(s->player, node->z);
}

// -------------------------------------------------------------- known ground

static BOOL TileInMatrix(Search *s, int x, int z)
{
    int fx = x - LandDataManager_GetOffsetTileX(s->field->landDataMan);
    int fz = z - LandDataManager_GetOffsetTileZ(s->field->landDataMan);
    return fx >= 0 && fz >= 0
        && fx < MapMatrix_GetWidth(s->field->mapMatrix) * MAP_TILES_COUNT_X
        && fz < MapMatrix_GetHeight(s->field->mapMatrix) * MAP_TILES_COUNT_Z;
}

// Terrain the game has not loaded reports no collision at all, and terrain
// outside the matrix asserts. Both have to be answered before any collision
// call, or a route would happily walk off the edge of the world.
static BOOL TileKnown(Search *s, int x, int z)
{
    if (!TileInMatrix(s, x, z)) return FALSE;
    if (s->field->mapLoadMode && s->field->mapLoadMode->useSimpleTerrainCollisions) return TRUE;
    return LandDataManager_GetRelativeLoadedMapsQuadrantOfTile(s->field->landDataMan, x, z, NULL);
}

static int HeaderAtTile(Search *s, int x, int z)
{
    if (!TileInMatrix(s, x, z)) return -1;
    int fx = x - LandDataManager_GetOffsetTileX(s->field->landDataMan);
    int fz = z - LandDataManager_GetOffsetTileZ(s->field->landDataMan);
    return MapMatrix_GetMapHeaderIDAtCoords(s->field->mapMatrix,
                                            fx / MAP_TILES_COUNT_X, fz / MAP_TILES_COUNT_Z);
}

static BOOL IsWarpBehavior(u8 b)
{
    return TileBehavior_IsDoor(b) || TileBehavior_IsWarpEntranceEast(b)
        || TileBehavior_IsWarpEntranceWest(b) || TileBehavior_IsWarpEntranceNorth(b)
        || TileBehavior_IsWarpEntranceSouth(b) || TileBehavior_IsWarpEast(b)
        || TileBehavior_IsWarpWest(b) || TileBehavior_IsWarpNorth(b)
        || TileBehavior_IsWarpSouth(b) || TileBehavior_IsWarpStairsEast(b)
        || TileBehavior_IsWarpStairsWest(b) || TileBehavior_IsWarpPanel(b)
        || TileBehavior_IsEscalator(b) || TileBehavior_IsEscalatorFlipFace(b);
}

// Tiles that take the player somewhere the keys did not ask for. A route
// through ice or a spinner would be a guess, so the search treats them as
// walls and says so when they were the only way it found.
static BOOL IsForcedBehavior(u8 b)
{
    return TileBehavior_IsIce(b) || TileBehavior_IsBikeSlope(b)
        || TileBehavior_IsBikeRampEastward(b) || TileBehavior_IsBikeRampWestward(b)
        || TileBehavior_IsSlideEastward(b) || TileBehavior_IsSlideWestward(b)
        || TileBehavior_IsSlideNorthward(b) || TileBehavior_IsSlideSouthward(b);
}

static BOOL IsGrass(u8 b)
{
    return TileBehavior_IsTallGrass(b) || TileBehavior_IsVeryTallGrass(b)
        || TileBehavior_IsMudWithGrass(b) || TileBehavior_IsDeepMudWithGrass(b);
}

static int WarpIndexAt(Search *s, int x, int z)
{
    return MapHeaderData_GetIndexOfWarpEventAtPos(s->field, x, z);
}

// The direction a player presses while standing on this warp to leave, or
// -1 when stepping on it is what leaves.
static int WarpExitDir(u8 b)
{
    if (TileBehavior_IsWarpEntranceSouth(b) || TileBehavior_IsWarpSouth(b)) return DIR_SOUTH;
    if (TileBehavior_IsWarpEntranceEast(b) || TileBehavior_IsWarpEast(b) || TileBehavior_IsWarpStairsEast(b)) return DIR_EAST;
    if (TileBehavior_IsWarpEntranceWest(b) || TileBehavior_IsWarpWest(b) || TileBehavior_IsWarpStairsWest(b)) return DIR_WEST;
    return -1;
}

static int TriggerAt(Search *s, int x, int z)
{
    // Coordinate events belong to the current map. The caller replans after
    // a zone change, when the next map's triggers are the loaded ones.
    if (HeaderAtTile(s, x, z) != s->field->location->mapHeaderID) return -1;
    const CoordEvent *events = MapHeaderData_GetCoordEvents(s->field);
    int count = MapHeaderData_GetNumCoordEvents(s->field);
    for (int i = 0; i < count; i++) {
        if (x >= events[i].x && x < events[i].x + events[i].width
            && z >= events[i].z && z < events[i].z + events[i].length
            && FieldSystem_TryGetVar(s->field, events[i].var) == events[i].value) {
            return events[i].script;
        }
    }
    return -1;
}

// ------------------------------------------------------------------- search

static unsigned NodeKey(int x, int z, BOOL bridge, int y, int dir, BOOL surfing)
{
    unsigned h = (unsigned)(x * 73856093) ^ (unsigned)(z * 19349663)
        ^ (unsigned)((bridge ? 1 : 0) * 83492791) ^ (unsigned)((y + 64) * 2971215073u)
        ^ (unsigned)((dir + 1) * 2654435761u) ^ (unsigned)((surfing ? 1 : 0) * 2246822519u);
    return h & (PATH_HASH - 1);
}

static int NodeFind(int x, int z, BOOL bridge, int y, int dir, BOOL surfing)
{
    unsigned at = NodeKey(x, z, bridge, y, dir, surfing);
    while (sHash[at] >= 0) {
        PathNode *n = &sNodes[sHash[at]];
        if (n->x == x && n->z == z && n->bridge == bridge && n->y == y && n->dir == dir && n->surfing == surfing) return sHash[at];
        at = (at + 1) & (PATH_HASH - 1);
    }
    return -1;
}

static void HeapPush(Search *s, int index)
{
    if (sHeapCount >= PATH_NODES * 2) { s->hitLimit = TRUE; return; }
    int at = sHeapCount++;
    sHeap[at] = index;
    while (at) {
        int parent = (at - 1) / 2;
        if (sNodes[sHeap[parent]].cost <= sNodes[sHeap[at]].cost) break;
        int t = sHeap[parent]; sHeap[parent] = sHeap[at]; sHeap[at] = t;
        at = parent;
    }
}

static int HeapPop(void)
{
    int index = sHeap[0];
    sHeap[0] = sHeap[--sHeapCount];
    int at = 0;
    for (;;) {
        int left = at * 2 + 1, right = left + 1, best = at;
        if (left < sHeapCount && sNodes[sHeap[left]].cost < sNodes[sHeap[best]].cost) best = left;
        if (right < sHeapCount && sNodes[sHeap[right]].cost < sNodes[sHeap[best]].cost) best = right;
        if (best == at) break;
        int t = sHeap[best]; sHeap[best] = sHeap[at]; sHeap[at] = t;
        at = best;
    }
    return index;
}

// Adds a tile, or improves one the search already has. Hazards are read
// once, with the probe standing on the tile, because a trainer's sight line
// depends on where and how high the player stands.
static int NodeAdd(Search *s, int x, int z, fx32 yFx, int y, BOOL bridge, u8 behavior,
                   int parent, int dir, StepKind kind, int baseCost, BOOL terminal, BOOL surfing)
{
    int existing = NodeFind(x, z, bridge, y, dir, surfing);
    BOOL grass;
    int trigger, trainer;
    if (existing >= 0) {
        grass = sNodes[existing].grass;
        trigger = sNodes[existing].trigger;
        trainer = sNodes[existing].trainer;
    } else {
        ProbePlace(s, x, z, yFx, y, bridge, behavior);
        grass = IsGrass(behavior);
        trigger = TriggerAt(s, x, z);
        MapObject *seen = TrainerEncounter_TrainerInSight(s->field);
        trainer = seen ? (int)MapObject_GetLocalID(seen) : -1;
    }
    int cost = baseCost;
    // A turn costs the player frames too, and it keeps ties from zigzagging.
    if (parent >= 0 && sNodes[parent].dir != dir) cost += 2;
    if (parent >= 0) {
        if (s->avoidGrass && grass) cost += 25;
        if (s->avoidTrainers && trainer >= 0) cost += 4000;
        if (s->avoidTriggers && trigger >= 0) cost += 4000;
    }
    if (existing >= 0) {
        if (sNodes[existing].closed || cost >= sNodes[existing].cost) return existing;
        sNodes[existing].parent = parent;
        sNodes[existing].dir = dir;
        sNodes[existing].kind = kind;
        sNodes[existing].cost = cost;
        sNodes[existing].yFx = yFx;
        HeapPush(s, existing);
        return existing;
    }
    if (sNodeCount >= s->nodeLimit) { s->hitLimit = TRUE; return -1; }
    int index = sNodeCount++;
    PathNode *n = &sNodes[index];
    memset(n, 0, sizeof(*n));
    n->x = x; n->z = z; n->yFx = yFx; n->y = y; n->bridge = bridge;
    n->behavior = behavior; n->parent = parent; n->dir = dir; n->kind = kind;
    n->cost = cost; n->grass = grass; n->trigger = trigger; n->trainer = trainer;
    n->surfing = surfing;
    n->terminal = terminal;
    unsigned at = NodeKey(x, z, bridge, y, dir, surfing);
    while (sHash[at] >= 0) at = (at + 1) & (PATH_HASH - 1);
    sHash[at] = index;
    HeapPush(s, index);
    return index;
}

// Where a step onto (x,z) leaves the player's height and bridge level, by
// the updates the game itself makes at the start of a step.
static void StepLanding(Search *s, const PathNode *from, int x, int z,
                        fx32 *yFx, int *y, BOOL *bridge, u8 *behavior)
{
    ProbePlace(s, x, z, from->yFx, from->y, from->bridge,
               TerrainCollisionManager_GetTileBehavior(s->field, x, z));
    MapObject_SetXPrev(s->player, from->x);
    MapObject_SetYPrev(s->player, from->y);
    MapObject_SetZPrev(s->player, from->z);
    MapObject_SetTileBehaviors(s->player);
    *behavior = (u8)MapObject_GetCurrTileBehavior(s->player);
    MapObject_UpdateElevatedBridgeStatus(s->player, *behavior);
    MapObject_RecalculateObjectHeight(s->player);
    *yFx = MapObject_GetPosY(s->player);
    *y = MapObject_GetY(s->player);
    *bridge = MapObject_IsStatusOnElevatedBridge(s->player);
}

static BOOL WarpAllowed(Search *s, int x, int z)
{
    if (s->allowWarpTile && x == s->warpX && z == s->warpZ) return TRUE;
    return s->targetWarp >= 0 && WarpIndexAt(s, x, z) == s->targetWarp;
}

static void Expand(Search *s, int index)
{
    PathNode node = sNodes[index];
    if (node.terminal) return;
    BOOL surfing = node.surfing;
    for (int dir = DIR_NORTH; dir <= DIR_EAST; dir++) {
        int dx = MapObject_GetDxFromDir(dir);
        int dz = MapObject_GetDzFromDir(dir);
        int x = node.x + dx;
        int z = node.z + dz;
        if (!TileKnown(s, x, z)) {
            if (TileInMatrix(s, x, z)) s->hitUnloaded = TRUE;
            continue;
        }
        ProbePlaceNode(s, &node);
        u32 collision = PlayerAvatar_CheckCollision(s->field->playerAvatar, s->player, dir);
        u8 behavior = TerrainCollisionManager_GetTileBehavior(s->field, x, z);

        if (!surfing && (collision & (PLAYER_COLLISION_JUMP | PLAYER_COLLISION_JUMP_TWICE))) {
            // A ledge is one direction and more than one tile. The game
            // jumps whatever else the collision says, so the landing is
            // checked on its own: someone standing there, a wall, or a
            // warp the caller did not ask for all refuse the hop.
            int tiles = (collision & PLAYER_COLLISION_JUMP) ? 2 : 3;
            int lx = node.x + dx * tiles;
            int lz = node.z + dz * tiles;
            if (!TileKnown(s, lx, lz)) {
                if (TileInMatrix(s, lx, lz)) s->hitUnloaded = TRUE;
                continue;
            }
            fx32 yFx; int y; BOOL bridge; u8 landed;
            StepLanding(s, &node, lx, lz, &yFx, &y, &bridge, &landed);
            if (TileBehavior_IsNull(landed)) continue;
            if (IsForcedBehavior(landed)) { s->hitForced = TRUE; s->forcedX = lx; s->forcedZ = lz; continue; }
            BOOL warp = IsWarpBehavior(landed);
            if (warp && !WarpAllowed(s, lx, lz)) continue;
            ProbePlace(s, lx, lz, yFx, y, bridge, landed);
            VecFx32 pos;
            MapObject_GetPosPtr(s->player, &pos);
            s8 vertical;
            if (TerrainCollisionManager_WillPlayerCollide(s->field, &pos, lx, lz, &vertical)) continue;
            if (sub_02063F00(s->player, lx, y, lz)) continue;
            if (!surfing && MapObject_IsOnWater(s->player, landed)) continue;
            NodeAdd(s, lx, lz, yFx, y, bridge, landed, index, dir, STEP_JUMP,
                    node.cost + 10 * tiles, warp, FALSE);
            continue;
        }

        if (TileBehavior_IsDoor(behavior)) {
            // Doors collide; pressing into one is the transition. A route
            // uses a door only when the door is where it is going.
            if (!WarpAllowed(s, x, z)) continue;
            NodeAdd(s, x, z, node.yFx, node.y, node.bridge, behavior, index, dir,
                    STEP_DOOR, node.cost + 10, TRUE, FALSE);
            continue;
        }
        BOOL free = collision == PLAYER_COLLISION_NONE
            || (surfing && collision == PLAYER_COLLISION_WATER);
        if (!free) continue;
        if (TileBehavior_IsNull(behavior)) continue;
        if (IsForcedBehavior(behavior)) {
            s->hitForced = TRUE;
            s->forcedX = x;
            s->forcedZ = z;
            continue;
        }
        BOOL warp = IsWarpBehavior(behavior);
        if (warp && !WarpAllowed(s, x, z)) continue;
        // An escalator entered from the north or south asserts in the field,
        // so it is only ever stepped on along its own axis.
        if ((TileBehavior_IsEscalator(behavior) || TileBehavior_IsEscalatorFlipFace(behavior))
            && dir != DIR_WEST && dir != DIR_EAST) continue;
        fx32 yFx; int y; BOOL bridge; u8 landed;
        StepLanding(s, &node, x, z, &yFx, &y, &bridge, &landed);
        // The game's collision says whether the step stayed on water.
        // Stepping onto a beach dismounts, so a route that cuts across
        // one and back into the sea isn't a route at all.
        NodeAdd(s, x, z, yFx, y, bridge, landed, index, dir,
                warp ? STEP_WARP : STEP_WALK, node.cost + 10, warp,
                surfing && collision == PLAYER_COLLISION_WATER);
    }
}

// ------------------------------------------------------------------ targets

typedef enum { TARGET_TILE, TARGET_OBJECT, TARGET_WARP, TARGET_MAP } TargetKind;

typedef struct {
    TargetKind kind;
    int x, z;                 // tile, object, or warp
    int map;                  // wanted header, or -1
    int warp;                 // warp event index, or -1
    int localId;
    int objectY;              // height bucket an interaction needs
    BOOL bridgeWanted;
    BOOL bridgeSet;
    char name[160];
} Target;

static const char *DirKey(int dir)
{
    static const char *const keys[] = { "UP", "DOWN", "LEFT", "RIGHT" };
    return dir >= 0 && dir < 4 ? keys[dir] : "UP";
}

// The direction the player faces to use what they walked to, or -1.
static int GoalFace(Search *s, const Target *target, const PathNode *node)
{
    if (target->kind != TARGET_OBJECT) return -1;
    int dx = target->x - node->x;
    int dz = target->z - node->z;
    (void)s;
    if (dz < 0 && dx == 0) return DIR_NORTH;
    if (dz > 0 && dx == 0) return DIR_SOUTH;
    if (dx < 0 && dz == 0) return DIR_WEST;
    if (dx > 0 && dz == 0) return DIR_EAST;
    return -1;
}

static BOOL IsGoal(Search *s, const Target *target, const PathNode *node)
{
    switch (target->kind) {
    case TARGET_TILE:
        return node->x == target->x && node->z == target->z
            && (!target->bridgeSet || node->bridge == target->bridgeWanted);
    case TARGET_WARP:
        return node->x == target->x && node->z == target->z;
    case TARGET_MAP:
        return HeaderAtTile(s, node->x, node->z) == target->map;
    case TARGET_OBJECT: {
        int dx = target->x - node->x;
        int dz = target->z - node->z;
        int dist = abs(dx) + abs(dz);
        if (dx && dz) return FALSE;
        // An interaction needs the same height level, which is why a route
        // under a bridge never counts as arriving at someone on it.
        if (((node->yFx >> 3) / FX32_ONE) != target->objectY) return FALSE;
        if (dist == 1) return TRUE;
        if (dist != 2) return FALSE;
        // The game's own reach: a counter or table between the two still
        // lets the player talk across it.
        int mx = (node->x + target->x) / 2;
        int mz = (node->z + target->z) / 2;
        return TileKnown(s, mx, mz)
            && TileBehavior_IsTable(TerrainCollisionManager_GetTileBehavior(s->field, mx, mz));
    }
    }
    return FALSE;
}

static int GoalDistance(Search *s, const Target *target, int x, int z)
{
    if (target->kind == TARGET_MAP) {
        int best = 100000;
        int width = MapMatrix_GetWidth(s->field->mapMatrix);
        int height = MapMatrix_GetHeight(s->field->mapMatrix);
        for (int cz = 0; cz < height; cz++) {
            for (int cx = 0; cx < width; cx++) {
                if (MapMatrix_GetMapHeaderIDAtCoords(s->field->mapMatrix, cx, cz) != target->map) continue;
                int x0 = cx * MAP_TILES_COUNT_X + LandDataManager_GetOffsetTileX(s->field->landDataMan);
                int z0 = cz * MAP_TILES_COUNT_Z + LandDataManager_GetOffsetTileZ(s->field->landDataMan);
                int dx = x < x0 ? x0 - x : (x >= x0 + MAP_TILES_COUNT_X ? x - x0 - MAP_TILES_COUNT_X + 1 : 0);
                int dz = z < z0 ? z0 - z : (z >= z0 + MAP_TILES_COUNT_Z ? z - z0 - MAP_TILES_COUNT_Z + 1 : 0);
                if (dx + dz < best) best = dx + dz;
            }
        }
        return best;
    }
    return abs(target->x - x) + abs(target->z - z);
}

static void OutWarp(PlayOut *out, Search *s, int index)
{
    const WarpEvent *warp = MapHeaderData_GetWarpEventByIndex(s->field, index);
    u8 behavior = TileKnown(s, warp->x, warp->z)
        ? TerrainCollisionManager_GetTileBehavior(s->field, warp->x, warp->z) : 0xFF;
    const char *dest = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount, warp->destHeaderID);
    PlayOut_Fmt(out, "{\"index\":%d,\"x\":%d,\"z\":%d,\"kind\":\"%s\",\"to\":\"%s\",\"to_id\":%d,\"dest_warp\":%d}",
                index, warp->x, warp->z,
                TileBehavior_IsDoor(behavior) ? "door"
                    : (TileBehavior_IsEscalator(behavior) || TileBehavior_IsEscalatorFlipFace(behavior)) ? "escalator"
                    : TileBehavior_IsWarpPanel(behavior) ? "panel" : "exit",
                dest ? dest : "MAP_HEADER_?", warp->destHeaderID, warp->destWarpID);
}

static void OutExits(PlayOut *out, Search *s, int reserve)
{
    PlayOut_Put(out, "\"exits\":[");
    int count = s->field->mapHeaderData ? (int)s->field->mapHeaderData->numWarpEvents : 0;
    int emitted = 0;
    for (int i = 0; i < count; i++) {
        if (!PlayOut_Fits(out, 220, reserve)) {
            out->dropped++;
            break;
        }
        if (emitted) PlayOut_Put(out, ",");
        OutWarp(out, s, i);
        emitted++;
    }
    PlayOut_Put(out, "]");
}

// Why the target tile itself cannot be stood on, when that is the story.
static const char *TargetBlocker(Search *s, const Target *target, char *detail, size_t cap)
{
    detail[0] = 0;
    if (target->kind == TARGET_MAP) return "no_gap";
    int x = target->x;
    int z = target->z;
    if (!TileInMatrix(s, x, z)) {
        snprintf(detail, cap, "(%d,%d) is outside this map matrix", x, z);
        return "outside";
    }
    if (!TileKnown(s, x, z)) {
        snprintf(detail, cap, "the chunks around (%d,%d) aren't loaded yet", x, z);
        return "unloaded";
    }
    if (target->kind == TARGET_OBJECT) {
        snprintf(detail, cap, "no free tile next to %s can be reached", target->name);
        return "surrounded";
    }
    u8 behavior = TerrainCollisionManager_GetTileBehavior(s->field, x, z);
    if (IsForcedBehavior(behavior)) {
        snprintf(detail, cap, "(%d,%d) slides or throws the player, so a route there would be a guess", x, z);
        return "forced_tile";
    }
    MapObject *obj = NULL;
    int idx = 0;
    while (MapObjectMan_FindObjectWithStatus(s->field->mapObjMan, &obj, &idx, MAP_OBJ_STATUS_0) == TRUE) {
        if (obj != s->player && MapObject_GetX(obj) == x && MapObject_GetZ(obj) == z) {
            snprintf(detail, cap, "someone is standing on (%d,%d) (local id %d)", x, z,
                     (int)MapObject_GetLocalID(obj));
            return "object";
        }
    }
    if (TileBehavior_IsSurfable(behavior)) {
        if (PlayerAvatar_GetPlayerState(s->field->playerAvatar) != PLAYER_AVATAR_SURFING) {
            snprintf(detail, cap, "(%d,%d) is water and the player isn't surfing", x, z);
            return "water";
        }
    }
    if (!IsWarpBehavior(behavior) && TerrainCollisionManager_CheckCollision(s->field, x, z)) {
        snprintf(detail, cap, "(%d,%d) is inside a wall or another solid tile", x, z);
        return "wall";
    }
    return "no_gap";
}

static void OutRoute(PlayOut *out, Search *s, const Target *target, int goal, BOOL complete)
{
    int steps[4096];
    int count = 0;
    for (int at = goal; at > 0 && count < 4096; at = sNodes[at].parent) {
        if (sNodes[at].parent < 0) break;
        steps[count++] = at;
    }
    PlayOut_Put(out, "\"steps\":[");
    int shown = 0;
    BOOL stepsCut = FALSE;
    for (int i = count - 1; i >= 0; i--) {
        PathNode *n = &sNodes[steps[i]];
        char piece[96];
        snprintf(piece, sizeof(piece), "%s[\"%s\",%d,%d,\"%s\"]", shown ? "," : "",
                 DirKey(n->dir), n->x, n->z,
                 n->kind == STEP_JUMP ? "jump" : n->kind == STEP_DOOR ? "door"
                     : n->kind == STEP_WARP ? "warp" : "walk");
        if (!PlayOut_Fits(out, strlen(piece), 900)) {
            out->dropped++;
            stepsCut = TRUE;
            break;
        }
        PlayOut_Put(out, piece);
        shown++;
    }
    // Standing on a south, east or west exit isn't leaving yet: the game
    // wants one press toward the outside.
    PathNode *end = &sNodes[goal];
    int exitDir = -1;
    if (complete && (target->kind == TARGET_WARP || (target->kind == TARGET_TILE && s->allowWarpTile))) {
        exitDir = WarpExitDir(end->behavior);
        if (exitDir >= 0 && end->kind != STEP_DOOR) {
            PlayOut_Fmt(out, "%s[\"%s\",%d,%d,\"exit\"]", shown ? "," : "", DirKey(exitDir),
                        end->x + MapObject_GetDxFromDir(exitDir),
                        end->z + MapObject_GetDzFromDir(exitDir));
            shown++;
        }
    }
    PlayOut_Put(out, "],\"hazards\":{\"grass\":[");
    int emitted = 0;
    for (int pass = 0; pass < 3; pass++) {
        emitted = 0;
        for (int i = count - 1; i >= 0; i--) {
            PathNode *n = &sNodes[steps[i]];
            char piece[192] = "";
            if (pass == 0 && n->grass) {
                snprintf(piece, sizeof(piece), "%s[%d,%d]", emitted ? "," : "", n->x, n->z);
            } else if (pass == 1 && n->trainer >= 0) {
                const char *name = NULL;
                for (int k = 0; k < kHeadlessLocalsCount; k++) {
                    if (kHeadlessLocals[k].mapHeader == s->field->location->mapHeaderID
                        && kHeadlessLocals[k].localId == n->trainer) name = kHeadlessLocals[k].name;
                }
                snprintf(piece, sizeof(piece), "%s{\"tile\":[%d,%d],\"localid\":%d,\"name\":\"%s\"}",
                         emitted ? "," : "", n->x, n->z, n->trainer, name ? name : "");
            } else if (pass == 2 && n->trigger >= 0) {
                snprintf(piece, sizeof(piece), "%s{\"tile\":[%d,%d],\"script\":%d}",
                         emitted ? "," : "", n->x, n->z, n->trigger);
            }
            if (!piece[0]) continue;
            if (!PlayOut_Fits(out, strlen(piece), 360)) {
                out->dropped++;
                continue;
            }
            PlayOut_Put(out, piece);
            emitted++;
        }
        PlayOut_Put(out, pass == 0 ? "],\"trainers\":[" : pass == 1 ? "],\"triggers\":[" : "]");
    }
    PlayOut_Fmt(out, "},\"step_count\":%d,\"steps_truncated\":%s", shown,
                stepsCut ? "true" : "false");
}

static const char *UnsupportedPuzzle(FieldSystem *field)
{
    // Eterna's clock, Pastoria's water and the Villa's furniture sit still
    // between scripts, and their dynamic collision is already part of the
    // game's own answer. Platforms, gears, punching bags and the Distortion
    // World move on their own clocks or change gravity, so a route through
    // them would be a guess dressed up as a promise.
    if (PersistedMapFeatures_IsCurrentDynamicMap(field, DYNAMIC_MAP_FEATURES_DISTORTION_WORLD)) {
        return "the Distortion World changes gravity and moves its platforms, so path won't guess a route there";
    }
    if (PersistedMapFeatures_IsCurrentDynamicMap(field, DYNAMIC_MAP_FEATURES_CANALAVE_GYM)) {
        return "Canalave Gym's platforms move on their own, so path won't guess a route there";
    }
    if (PersistedMapFeatures_IsCurrentDynamicMap(field, DYNAMIC_MAP_FEATURES_SUNYSHORE_GYM)) {
        return "Sunyshore Gym's gears turn under the player, so path won't guess a route there";
    }
    if (PersistedMapFeatures_IsCurrentDynamicMap(field, DYNAMIC_MAP_FEATURES_VEILSTONE_GYM)) {
        return "Veilstone Gym's punching bags slide when they're hit, so path won't guess a route there";
    }
    if (PersistedMapFeatures_IsCurrentDynamicMap(field, DYNAMIC_MAP_FEATURES_PLATFORM_LIFT_ROOM)) {
        return "this room's lift moves the player itself, so path won't guess a route there";
    }
    return NULL;
}

static BOOL ParseName(const PlayJson *value, const HeadlessName *table, int count,
                      const char *what, int *id, char *error, size_t cap)
{
    const char *name;
    if (!PlayJson_IsStr(value, &name)) {
        snprintf(error, cap, "\"%s\" wants a name", what);
        return FALSE;
    }
    const char *closest = NULL;
    const HeadlessName *found = PlayLookup(table, count, name, &closest);
    if (!found) {
        snprintf(error, cap, "unknown %s \"%s\"; the closest valid name is \"%s\"",
                 what, name, closest ? closest : "?");
        return FALSE;
    }
    *id = found->id;
    return TRUE;
}

int HeadlessPath_Command(const char *line, char *reply, size_t cap)
{
    char error[512] = "";
    const PlayJson *root = PlayJson_Parse(line, error, sizeof(error));
    if (!root) {
        PlayError(reply, cap, "bad command JSON: %s", error);
        return 1;
    }
    FieldSystem *field = DEBUG_GetFieldSystem();
    if (!field || !field->playerAvatar || !field->location || !field->landDataMan || !field->mapMatrix) {
        PlayError(reply, cap, "not in the field, so there's nowhere to walk");
        return 1;
    }
    if (Headless_GetBattleSystem()) {
        PlayError(reply, cap, "in a battle, so there's nowhere to walk");
        return 1;
    }
    if (!FieldSystem_IsRunningFieldMap(field)) {
        PlayError(reply, cap, "the map is still changing; wait for player_free and ask again");
        return 1;
    }
    Search s;
    memset(&s, 0, sizeof(s));
    s.field = field;
    s.player = PlayerAvatar_GetMapObject(field->playerAvatar);
    s.avoidGrass = s.avoidTrainers = s.avoidTriggers = TRUE;
    s.targetWarp = -1;
    s.nodeLimit = PATH_NODES;
    long nodeLimit;
    if (PlayJson_IsNum(PlayJson_Get(root, "node_limit"), &nodeLimit)) {
        if (nodeLimit < 1 || nodeLimit > PATH_NODES) {
            PlayError(reply, cap, "node_limit wants 1..%d", PATH_NODES);
            return 1;
        }
        s.nodeLimit = (int)nodeLimit;
    }
    const PlayJson *avoid = PlayJson_Get(root, "avoid");
    if (avoid && avoid->type == PLAY_JSON_BOOL && !avoid->num) {
        s.avoidGrass = s.avoidTrainers = s.avoidTriggers = FALSE;
    } else if (avoid && avoid->type == PLAY_JSON_ARR) {
        s.avoidGrass = s.avoidTrainers = s.avoidTriggers = FALSE;
        for (const PlayJson *item = avoid->child; item; item = item->next) {
            const char *name = item->type == PLAY_JSON_STR ? item->str : "";
            if (strcmp(name, "grass") == 0) s.avoidGrass = TRUE;
            else if (strcmp(name, "trainers") == 0) s.avoidTrainers = TRUE;
            else if (strcmp(name, "triggers") == 0) s.avoidTriggers = TRUE;
            else {
                PlayError(reply, cap, "unknown thing to avoid \"%s\"; use grass, trainers or triggers", name);
                return 1;
            }
        }
    }
    BOOL exits = FALSE;
    PlayJson_IsBool(PlayJson_Get(root, "exits"), &exits);
    if (exits) {
        PlayOut out;
        PlayOut_Init(&out, reply, cap);
        const char *map = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount,
                                          field->location->mapHeaderID);
        PlayOut_Fmt(&out, "{\"ok\":true,\"frame\":%llu,\"map\":\"%s\",",
                    SIM_Headless_FrameCount(), map ? map : "MAP_HEADER_?");
        OutExits(&out, &s, 60);
        PlayOut_Fmt(&out, ",\"truncated\":%s}", out.dropped ? "true" : "false");
        return 1;
    }
    const char *puzzle = UnsupportedPuzzle(field);
    if (puzzle) {
        PlayError(reply, cap, "%s", puzzle);
        return 1;
    }
    if (PlayerAvatar_DistortionGravityChanged(field->playerAvatar)) {
        PlayError(reply, cap, "gravity isn't pointing down here, so path won't guess a route");
        return 1;
    }
    int state = PlayerAvatar_GetPlayerState(field->playerAvatar);
    if (state == PLAYER_AVATAR_CYCLING) {
        PlayError(reply, cap, "the player is cycling, and gears, slopes and ramps don't walk like feet do; get off the bike first");
        return 1;
    }
    if (state != PLAYER_AVATAR_WALKING && state != PLAYER_AVATAR_SURFING) {
        PlayError(reply, cap, "the player isn't walking or surfing right now (state %d)", state);
        return 1;
    }
    if (SIM_Config_prj_GetConfig()->walkThroughWalls) {
        PlayError(reply, cap, "walk-through-walls is on, so the game's collision has nothing honest to say");
        return 1;
    }

    Target target;
    memset(&target, 0, sizeof(target));
    target.map = -1;
    target.warp = -1;
    target.localId = -1;
    long number, x, z;
    BOOL hasTile = PlayJson_IsNum(PlayJson_Get(root, "x"), &x) && PlayJson_IsNum(PlayJson_Get(root, "z"), &z);
    const PlayJson *mapValue = PlayJson_Get(root, "map");
    if (mapValue && !ParseName(mapValue, kHeadlessMapHeaders, kHeadlessMapHeadersCount,
                               "map", &target.map, error, sizeof(error))) {
        PlayError(reply, cap, "%s", error);
        return 1;
    }
    const PlayJson *warpValue = PlayJson_Get(root, "warp");
    if (!warpValue) warpValue = PlayJson_Get(root, "door");
    if (!warpValue) warpValue = PlayJson_Get(root, "exit");
    const char *localName = NULL;
    if (PlayJson_IsStr(PlayJson_Get(root, "localid"), &localName)
        || PlayJson_Get(root, "object")) {
        target.kind = TARGET_OBJECT;
        if (localName) {
            snprintf(target.name, sizeof(target.name), "%s", localName);
            const char *closest = NULL;
            int best = 1000;
            for (int i = 0; i < kHeadlessLocalsCount; i++) {
                if (kHeadlessLocals[i].mapHeader == field->location->mapHeaderID
                    && strcmp(kHeadlessLocals[i].name, localName) == 0) {
                    target.localId = kHeadlessLocals[i].localId;
                }
                if (kHeadlessLocals[i].mapHeader == field->location->mapHeaderID) {
                    // Closest on this map, because that's the name a retry can use.
                    int d = PlayEditDistance(localName, kHeadlessLocals[i].name);
                    if (d < best) { best = d; closest = kHeadlessLocals[i].name; }
                }
            }
            if (target.localId < 0) {
                PlayError(reply, cap, "no one called \"%s\" belongs to this map; the closest name here is \"%s\"",
                          localName, closest ? closest : "?");
                return 1;
            }
        } else if (PlayJson_IsNum(PlayJson_Get(root, "object"), &number)) {
            target.localId = (int)number;
            snprintf(target.name, sizeof(target.name), "local id %ld", number);
        } else {
            PlayError(reply, cap, "\"object\" wants a local id, or use \"localid\" with a name");
            return 1;
        }
        MapObject *obj = NULL, *found = NULL;
        int idx = 0;
        while (MapObjectMan_FindObjectWithStatus(field->mapObjMan, &obj, &idx, MAP_OBJ_STATUS_0) == TRUE) {
            if ((int)MapObject_GetLocalID(obj) == target.localId
                && !MapObject_CheckStatusFlag(obj, MAP_OBJ_STATUS_AUTO_BORDER_CLONE)) found = obj;
        }
        if (!found) {
            PlayError(reply, cap, "%s isn't here right now; hidden people and objects aren't created at all",
                      target.name);
            return 1;
        }
        target.x = MapObject_GetX(found);
        target.z = MapObject_GetZ(found);
        target.objectY = sub_020630DC(found);
    } else if (warpValue) {
        if (!PlayJson_IsNum(warpValue, &number)) {
            PlayError(reply, cap, "\"warp\" wants an exit index; {\"cmd\":\"path\",\"exits\":true} lists them");
            return 1;
        }
        int count = field->mapHeaderData ? (int)field->mapHeaderData->numWarpEvents : 0;
        if (number < 0 || number >= count) {
            PlayError(reply, cap, "this map has %d exits, so exit %ld doesn't exist", count, number);
            return 1;
        }
        target.kind = TARGET_WARP;
        target.warp = (int)number;
    } else if (hasTile) {
        target.kind = TARGET_TILE;
        target.x = (int)x;
        target.z = (int)z;
        BOOL bridge;
        if (PlayJson_IsBool(PlayJson_Get(root, "bridge"), &bridge)) {
            target.bridgeSet = TRUE;
            target.bridgeWanted = bridge;
        }
    } else if (target.map >= 0) {
        target.kind = TARGET_MAP;
    } else {
        PlayError(reply, cap, "path needs a tile (\"x\" and \"z\"), a \"localid\", a \"warp\" index, a \"map\", or \"exits\":true");
        return 1;
    }

    // A map the player can't reach on foot from this matrix is answered
    // with the exits, not with a search that was never going to find it.
    if (target.map >= 0 && target.map != field->location->mapHeaderID
        && (target.kind == TARGET_TILE || target.kind == TARGET_MAP)) {
        BOOL inMatrix = FALSE;
        int width = MapMatrix_GetWidth(field->mapMatrix);
        int height = MapMatrix_GetHeight(field->mapMatrix);
        for (int cz = 0; cz < height && !inMatrix; cz++) {
            for (int cx = 0; cx < width; cx++) {
                if (MapMatrix_GetMapHeaderIDAtCoords(field->mapMatrix, cx, cz) == target.map) inMatrix = TRUE;
            }
        }
        if (target.kind == TARGET_TILE && inMatrix && HeaderAtTile(&s, target.x, target.z) != target.map) {
            inMatrix = FALSE;   // coordinates that belong to some other map
            if (TileInMatrix(&s, target.x, target.z)) {
                const char *actual = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount,
                                                     HeaderAtTile(&s, target.x, target.z));
                PlayError(reply, cap, "(%d,%d) is in %s, not the map you named",
                          target.x, target.z, actual ? actual : "another map");
                return 1;
            }
        }
        if (!inMatrix) {
            int via = -1;
            int count = field->mapHeaderData ? (int)field->mapHeaderData->numWarpEvents : 0;
            for (int i = 0; i < count; i++) {
                if (MapHeaderData_GetWarpEventByIndex(field, i)->destHeaderID == target.map) via = i;
            }
            if (target.kind == TARGET_MAP && via >= 0) {
                target.kind = TARGET_WARP;
                target.warp = via;
            } else {
                PlayOut out;
                PlayOut_Init(&out, reply, cap);
                const char *name = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount, target.map);
                PlayOut_Fmt(&out, "{\"ok\":true,\"frame\":%llu,\"found\":false,\"complete\":false,"
                                  "\"reason\":\"other_map\",\"message\":", SIM_Headless_FrameCount());
                char message[320];
                snprintf(message, sizeof(message), via >= 0
                         ? "%s isn't on this matrix; exit %d leads there, so go through it and ask again"
                         : "%s isn't on this matrix and no exit here leads there",
                         name ? name : "that map", via);
                PlayOut_Str(&out, message);
                PlayOut_Fmt(&out, ",\"via\":%d,", via);
                OutExits(&out, &s, 80);
                PlayOut_Fmt(&out, ",\"steps\":[],\"truncated\":%s}", out.dropped ? "true" : "false");
                return 1;
            }
        }
    }
    if (target.kind == TARGET_WARP) {
        const WarpEvent *warp = MapHeaderData_GetWarpEventByIndex(field, target.warp);
        target.x = warp->x;
        target.z = warp->z;
        s.targetWarp = target.warp;
        s.allowWarpTile = TRUE;
        s.warpX = target.x;
        s.warpZ = target.z;
    } else if (target.kind == TARGET_TILE && TileKnown(&s, target.x, target.z)
               && IsWarpBehavior(TerrainCollisionManager_GetTileBehavior(field, target.x, target.z))) {
        s.allowWarpTile = TRUE;
        s.warpX = target.x;
        s.warpZ = target.z;
        target.warp = WarpIndexAt(&s, target.x, target.z);
        s.targetWarp = target.warp;
    }

    ProbeSave save;
    ProbeSaveAll(s.player, &save);
    sNodeCount = 0;
    sHeapCount = 0;
    for (int i = 0; i < PATH_HASH; i++) sHash[i] = -1;
    int startX = MapObject_GetX(s.player);
    int startZ = MapObject_GetZ(s.player);
    NodeAdd(&s, startX, startZ, MapObject_GetPosY(s.player), MapObject_GetY(s.player),
            MapObject_IsStatusOnElevatedBridge(s.player),
            (u8)MapObject_GetCurrTileBehavior(s.player), -1,
            MapObject_GetFacingDir(s.player), STEP_WALK, 0, FALSE,
            PlayerAvatar_GetPlayerState(field->playerAvatar) == PLAYER_AVATAR_SURFING);
    int goal = -1;
    int best = 0;
    int bestSurfing = -1;
    int bestSurfingDistance = 0;
    int bestDistance = GoalDistance(&s, &target, startX, startZ);
    while (sHeapCount) {
        int index = HeapPop();
        if (sNodes[index].closed) continue;
        sNodes[index].closed = TRUE;
        int distance = GoalDistance(&s, &target, sNodes[index].x, sNodes[index].z);
        if (distance < bestDistance
            || (distance == bestDistance && sNodes[index].cost < sNodes[best].cost)) {
            best = index;
            bestDistance = distance;
        }
        if (sNodes[index].surfing && (bestSurfing < 0 || distance < bestSurfingDistance
            || (distance == bestSurfingDistance && sNodes[index].cost < sNodes[bestSurfing].cost))) {
            bestSurfing = index;
            bestSurfingDistance = distance;
        }
        if (IsGoal(&s, &target, &sNodes[index])) {
            goal = index;
            break;
        }
        Expand(&s, index);
    }
    ProbeRestore(s.player, &save);

    PlayOut out;
    PlayOut_Init(&out, reply, cap);
    const char *mapName = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount,
                                          field->location->mapHeaderID);
    if (goal >= 0) {
        PlayOut_Fmt(&out, "{\"ok\":true,\"frame\":%llu,\"found\":true,\"complete\":true,"
                          "\"map\":\"%s\",\"from\":[%d,%d],\"cost\":%d,\"visited\":%d,",
                    SIM_Headless_FrameCount(), mapName ? mapName : "?", startX, startZ,
                    sNodes[goal].cost, sNodeCount);
        OutRoute(&out, &s, &target, goal, TRUE);
        int face = GoalFace(&s, &target, &sNodes[goal]);
        if (face >= 0) PlayOut_Fmt(&out, ",\"face\":\"%s\"", DirKey(face));
        if (target.kind == TARGET_OBJECT) {
            PlayOut_Fmt(&out, ",\"object\":{\"localid\":%d,\"name\":\"%s\",\"x\":%d,\"z\":%d}",
                        target.localId, target.name, target.x, target.z);
        }
        if (target.warp >= 0 && (target.kind == TARGET_WARP || s.allowWarpTile)) {
            PlayOut_Put(&out, ",\"warp\":");
            OutWarp(&out, &s, target.warp);
        }
        PlayOut_Fmt(&out, ",\"truncated\":%s}", out.dropped ? "true" : "false");
        return 1;
    }
    // A partial route toward unloaded sea has to stay on the water. The
    // closest tile is often a beach, and stepping onto it dismounts the
    // player where the next search can do nothing.
    if (s.hitUnloaded && sNodes[0].surfing && bestSurfing >= 0) {
        best = bestSurfing;
        bestDistance = bestSurfingDistance;
    }
    char detail[256];
    const char *reason = TargetBlocker(&s, &target, detail, sizeof(detail));
    // A search that ran out of room hasn't proved anything about walls, so
    // it says so instead of borrowing the blocker's wording. Only a target
    // that can't be stood on at all keeps its own, firmer reason.
    if (s.hitLimit && (strcmp(reason, "no_gap") == 0 || strcmp(reason, "unloaded") == 0
                       || strcmp(reason, "surrounded") == 0)) {
        reason = "search_limit";
        detail[0] = 0;
    } else if (strcmp(reason, "no_gap") == 0) {
        if (s.hitUnloaded) reason = "unloaded";
        else if (s.hitForced) reason = "forced_tile";
    }
    char message[512];
    if (detail[0]) {
        snprintf(message, sizeof(message), "%s", detail);
    } else if (strcmp(reason, "search_limit") == 0) {
        snprintf(message, sizeof(message),
                 "the search ran out of room after %d nodes, so it can't say whether there's a way; it reached (%d,%d), %d tiles short",
                 s.nodeLimit, sNodes[best].x, sNodes[best].z, bestDistance);
    } else if (strcmp(reason, "unloaded") == 0) {
        snprintf(message, sizeof(message),
                 "no route in the loaded chunks; the search reached (%d,%d), %d tiles short, and more ground loads as the player walks",
                 sNodes[best].x, sNodes[best].z, bestDistance);
    } else if (strcmp(reason, "forced_tile") == 0) {
        snprintf(message, sizeof(message),
                 "the only ground the search found onward slides or throws the player (for example (%d,%d)), so it won't guess",
                 s.forcedX, s.forcedZ);
    } else if (target.kind == TARGET_MAP) {
        // Hearthome and its neighbours are walled cities: the matrix holds
        // both maps, but the only way between them is a gate building.
        const char *wanted = Headless_NameOf(kHeadlessMapHeaders, kHeadlessMapHeadersCount, target.map);
        snprintf(message, sizeof(message),
                 "no way on foot from here to %s in the loaded chunks, and the search closed without finding a gap, so a gate or door is probably the way on; {\"cmd\":\"path\",\"exits\":true} lists this map's exits",
                 wanted ? wanted : "that map");
    } else {
        snprintf(message, sizeof(message),
                 "no way there in the loaded chunks; the search reached (%d,%d), %d tiles short",
                 sNodes[best].x, sNodes[best].z, bestDistance);
    }
    PlayOut_Fmt(&out, "{\"ok\":true,\"frame\":%llu,\"found\":false,\"complete\":false,"
                      "\"reason\":\"%s\",\"map\":\"%s\",\"from\":[%d,%d],\"closest\":[%d,%d],"
                      "\"distance\":%d,\"visited\":%d,\"message\":",
                SIM_Headless_FrameCount(), reason, mapName ? mapName : "?", startX, startZ,
                sNodes[best].x, sNodes[best].z, bestDistance, sNodeCount);
    PlayOut_Str(&out, message);
    PlayOut_Put(&out, ",");
    if (target.kind == TARGET_MAP && strcmp(reason, "no_gap") == 0) {
        OutExits(&out, &s, 1200);
        PlayOut_Put(&out, ",");
    }
    OutRoute(&out, &s, &target, best, FALSE);
    PlayOut_Fmt(&out, ",\"truncated\":%s}", out.dropped ? "true" : "false");
    return 1;
}
