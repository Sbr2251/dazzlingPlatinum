#include "overlay005/land_data.h"
#include "overlay005/field_camera_zones.h"

#include <math.h>
#include <nitro.h>
#include <nnsys.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/field/bdhc.h"
#include "constants/communication/comm_error.h"
#include "constants/field/map.h"
#include "constants/heap.h"
#include "constants/quadrant.h"

#include "field/field_system.h"
#include "overlay005/area_data.h"
#include "overlay005/area_light.h"
#include "overlay005/bdhc.h"
#include "overlay005/loaded_map_buffers.h"
#include "overlay005/map_prop.h"
#include "overlay005/map_prop_animation.h"
#include "overlay005/model_attributes.h"

#include "comm_manager.h"
#include "easy3d.h"
#include "error_handling.h"
#include "field_data_load.h"
#include "field_data_validate.h"
#include "fx_remaster.h"
#include "terrain_bounds.h"
#include "heap.h"
#include "map_header.h"
#include "map_matrix.h"
#include "narc.h"
#include "player_avatar.h"
#include "sys_task.h"
#include "sys_task_manager.h"
#include "system.h"

#ifdef SDK_PORT
#include "port/sim_config_prj.h"
#include <stdlib.h>
#endif

#define MAP_LAZY_LOADER_SLOT_COUNT            2

// fx-wide: with FieldLoadRadius=3 (3x3) or FieldLoadRadius=5 (5x5 on SDK_PORT),
// the field keeps the surrounding square of land blocks centred on the tracked
// target's block loaded. The DS 2x2 window stays in loadedMaps[QUADRANT_COUNT]
// and keeps its quadrant/lazy-load behaviour; the remaining blocks live in
// extraMaps, are loaded synchronously when the centre block changes, and only
// add rendering, map props and terrain/BDHC lookups further out. At radius 2 no
// extra map is allocated and every path below is the DS one.
#ifdef SDK_PORT
#define LAND_DATA_EXTRA_MAP_COUNT_LOCAL       21
#define MAP_MODEL_LAZY_LOADER_DATA_CHUNK_SIZE MAP_MODEL_FILE_SIZE
#else
#define LAND_DATA_EXTRA_MAP_COUNT_LOCAL       5
#define MAP_MODEL_LAZY_LOADER_DATA_CHUNK_SIZE 0xE000
#endif
#define MAP_LAZY_LOADER_MANAGER_COUNT         2

// The map model section of a land data file is either a plain NSBMD file or,
// in this hack, an LZ10 stream (see tools/scripts/compress_land_data.py).
#define MAP_MODEL_NSBMD_MAGIC    ('B' | ('M' << 8) | ('D' << 16) | ('0' << 24))

#define LAND_DATA_LOADER_ASSERT_MAP_MATRIX_INDEX(index, matrixWidth, matrixHeight) \
    if (index < 0 || index >= matrixWidth * matrixHeight) {                        \
        return;                                                                    \
    }

#define LAND_DATA_LOADER_ASSERT_LAND_DATA_ID(id) \
    if (id == INVALID_LAND_DATA_ID) {            \
        return;                                  \
    }

typedef struct MapLoadTasksState {
    BOOL mapModelTaskRunning;
    BOOL bdhcTaskRunning;
} MapLoadTasksState;

typedef struct TerrainCullContext TerrainCullContext;

typedef struct LoadedMap {
    u16 terrainAttributes[TERRAIN_ATTRIBUTES_COUNT];
    NNSG3dRenderObj mapRenderObj;
    NNSG3dResFileHeader *mapModelFile;
    u8 *bdhcFile;
    BDHC *bdhc;
    int mapMatrixIndex;
    BOOL valid;
    MapPropManager *mapPropManager;
    u32 mapModelOutputSize;
    TerrainBounds bounds;
    int boundsMatrixIndex;
    const void *boundsModel;
    BOOL boundsCached;
    BOOL boundsVerified;
} LoadedMap;

static void LoadedMap_ClearTerrainBounds(LoadedMap *loadedMap)
{
    loadedMap->mapModelOutputSize = 0;
    memset(&loadedMap->bounds, 0, sizeof(loadedMap->bounds));
    loadedMap->boundsMatrixIndex = -1;
    loadedMap->boundsModel = NULL;
    loadedMap->boundsCached = FALSE;
    loadedMap->boundsVerified = FALSE;
}

typedef struct MapLazyLoader {
    LoadedMap *loadSlots[MAP_LAZY_LOADER_SLOT_COUNT];
    SysTask *mapModelLoadSysTask;
    SysTask *bdhcLoadSysTask;
    MapLoadTasksState mapLoadTasksState;
    int mapMatrixIndexes[MAP_LAZY_LOADER_SLOT_COUNT];
    u8 quadrants[MAP_LAZY_LOADER_SLOT_COUNT];
    u8 nextIndexToLoad;
    BOOL available;
} MapLazyLoader;

typedef void (*InitialLoadMapsFn)(LandDataManager *, const int, const int, const int, const int, const int);
typedef void (*LazyLoadMapsFn)(const u8, AreaDataManager *const, const MapMatrix *, const int, const int, LandDataManager *, MapLazyLoader *);

typedef struct MapLoadFunctions {
    InitialLoadMapsFn initialLoad;
    LazyLoadMapsFn lazyLoad;
} MapLoadFunctions;

typedef struct MapLazyLoaderManager {
    MapLazyLoader loader;
    BOOL loading;
    u8 loadDirection;
} MapLazyLoaderManager;

typedef struct MapLazyLoaderPending {
    LoadedMap *loadSlots[MAP_LAZY_LOADER_SLOT_COUNT];
    BOOL pending;
    u8 trackedTargetDirection;
    int mapMatrixIndexes[MAP_LAZY_LOADER_SLOT_COUNT];
    u8 quadrants[MAP_LAZY_LOADER_SLOT_COUNT];
} MapLazyLoaderPending;

typedef struct MapLazyLoaderTrackedTarget {
    VecFx32 prevPosition;
    VecFx32 const *position;
    fx32 const *higherMovementCoord;
    fx32 const *lowerMovementCoord;
    BOOL moving;
    u8 movingDirection;
    BOOL tracking;
} MapLazyLoaderTrackedTarget;

struct LandDataManager {
    LoadedMapBuffers *loadedMapBufs;
    MapLazyLoaderManager mapLazyLoaderMan[MAP_LAZY_LOADER_MANAGER_COUNT];
    MapLazyLoaderPending lazyLoaderPending;
    BOOL mapQuadrantsToCancelLazyLoad[QUADRANT_COUNT];
    LoadedMap *loadedMaps[QUADRANT_COUNT];
    LoadedMap *extraMaps[LAND_DATA_EXTRA_MAP_COUNT_LOCAL];
    int loadRadius;
    u8 runningLazyLoaderManCount;
    u8 nextLazyLoaderManIndex;
    u8 activeLazyLoaderManIndex;
    u32 trackedTargetMapMatrixIndex;
    u32 trackedTargetTileIndex;
    u8 trackedTargetLoadedMapsQuadrant;
    u8 trackedTargetMapQuadrant;
    BOOL ending;
    int lazyLoaderSubTask;
    AreaDataManager *areaDataMan;
    MapMatrix *mapMatrix;
    int mapMatrixWidth;
    int mapMatrixHeight;
    int mapMatrixWidthTiles;
    MapLazyLoaderTrackedTarget lazyLoaderTrackedTarget;
    MapPropAnimationManager *mapPropAnimMan;
    MapLoadFunctions const *mapLoadFns;
    NARC *landDataNARC;
    MapLoadedCallback mapLoadedCb;
    void *mapLoadedCbUserData;
    BOOL inDistortionWorld;
    BOOL terrainCullingEligible;
    BOOL skipMapProps;
    int hiddenMapPropModelID;
    const TerrainAttributeOverride *terrainAttrOverrides;
    int terrainAttrOverrideCount;
    u16 terrainAttrOverrideOriginals[MAX_TERRAIN_ATTRIBUTE_OVERRIDES];
    int offsetTileX;
    int offsetAltitude;
    int offsetTileZ;
    VecFx32 offset;
};

typedef struct LandDataHeader {
    int terrainAttributesSize;
    int mapModelSize;
    int bdhcSize;
    int mapPropsSize;
} LandDataHeader;

typedef struct MapModelLoaderTaskContext {
    NARC *landDataNARC;
    int landDataID;
    int mapModelDataSize;
    LoadedMap *loadedMap;
    NNSG3dResTex *mapTexture;
#ifdef SDK_PORT
    AreaDataManager *areaDataMan;
    int neighborAreaDataID;
#endif
    u8 currentSubTask;
    BOOL killLoadTask;
    int *loadTaskRunning;
    u32 bytesRead;
    u8 *mapModelStream;
    BOOL mapModelCompressed;
} MapModelLoaderTaskContext;

enum LazyLoaderSubTask {
    LAZY_LOADER_SUBTASK_LOAD_MAP,
    LAZY_LOADER_SUBTASK_FINISH_MAP_LOAD,
    LAZY_LOADER_SUBTASK_IDLE,
    LAZY_LOADER_SUBTASK_GRACEFUL_SHUTDOWN
};

enum MapModelLoadSubTask {
    MAP_MODEL_LOADER_SUBTASK_FIRST_FILE_READ,
    MAP_MODEL_LOADER_SUBTASK_FILE_READ,
    MAP_MODEL_LOADER_SUBTASK_BIND_TEXTURE,
    MAP_MODEL_LOADER_SUBTASK_INIT_RENDER_OBJ,
    MAP_MODEL_LOADER_SUBTASK_DECOMPRESS,
    MAP_MODEL_LOADER_SUBTASK_END_TASK
};

enum Direction {
    DIRECTION_INVALID,
    DIRECTION_EAST,
    DIRECTION_SOUTH,
    DIRECTION_WEST,
    DIRECTION_NORTH
};

#ifdef SDK_PORT
static SysTask *LandDataManager_LazyLoadMapModel(NARC *landDataNARC, const int landDataID, const int mapModelDataSize, LoadedMap *loadedMap, NNSG3dResTex *mapTexture, AreaDataManager *areaDataMan, int neighborAreaDataID, BOOL *loadTaskRunning);
static NNSG3dResMdl *LandDataManager_LoadMapModel(NARC *landDataNARC, const int landDataID, const int mapModelFileSize, LoadedMap *loadedMap, NNSG3dResTex *mapTexture, AreaDataManager *areaDataMan, int neighborAreaDataID);
#else
static SysTask *LandDataManager_LazyLoadMapModel(NARC *landDataNARC, const int landDataID, const int mapModelDataSize, LoadedMap *loadedMap, NNSG3dResTex *mapTexture, BOOL *loadTaskRunning);
static NNSG3dResMdl *LandDataManager_LoadMapModel(NARC *landDataNARC, const int landDataID, const int mapModelFileSize, LoadedMap *loadedMap, NNSG3dResTex *mapTexture);
#endif
static void LandDataManager_KillLoadMapModel(SysTask *sysTask);
static void LandDataManager_InitMapLazyLoader(LandDataManager *landDataMan);
static void LandDataManager_InitAndLoad(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, const int offsetTileX, const int offsetTileZ, const int mapMatrixWidthTiles);
static void LandDataManager_InitAndLoadWithoutAttributes(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, const int offsetTileX, const int offsetTileZ, const int mapMatrixWidthTiles);
static void LandDataManager_NewLoadedMaps(LandDataManager *landDataMan);
static void LandDataManager_NewLoadedMapsWithoutAttributes(LandDataManager *landDataMan);
static void LandDataManager_KillLoadTasks(LandDataManager *landDataMan, const u8 index);
static BOOL LandDataManager_SetMapsToLazyLoaderManager(LandDataManager *landDataMan, const int firstMapMatrixIndex, const int secondMapMatrixIndex, const u8 firstQuadrantToLoad, const u8 secondQuadrantToLoad, const u8 lazyLoaderManIndex, const u8 trackedTargetDirection);
static void LandDataHeader_Load(NARC *landDataNARC, const int landDataID, LandDataHeader *landDataHeader);
static void LandDataManager_LazyLoad(const u8 index, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, LandDataManager *landDataMan, MapLazyLoader *loader);
static void LandDataManager_LazyLoadWithoutAttributes(const u8 index, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, LandDataManager *landDataMan, MapLazyLoader *loader);
static void LandDataManager_LazyLoadWithoutAttributesAndProps(const u8 index, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, LandDataManager *landDataMan, MapLazyLoader *loader);
static void LandDataManager_Load(const int mapMatrixIndex, const u8 loadedMapIndex, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan);
static void LandDataManager_LoadIntoMap(LoadedMap *loadedMap, const int mapMatrixIndex, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan);
static void LandDataManager_NewExtraMaps(LandDataManager *landDataMan);
static void LandDataManager_RefreshExtraMaps(LandDataManager *landDataMan, const int centreMapMatrixIndex, u8 loadBudget);
static void LandDataManager_RenderLoadedMapPtr(LoadedMap *loadedMap, const LandDataManager *landDataMan, ModelAttributes *const modelAttrs, const TerrainCullContext *cull);
static void LandDataManager_LoadWithoutAttributes(const int mapMatrixIndex, const u8 loadedMapIndex, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan);
static void LandDataManager_LoadWithoutModel(const int mapMatrixIndex, const u8 loadedMapIndex, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan);
static void LandDataManager_QueueLazyLoadNextMapPair(const int trackedTargetMapMatrixIndex, const u8 trackedTargetDirection, LandDataManager *landDataMan);
static void LandDataManager_PrepareLoadingNextMapPair(const u8 firstResetLoadedMap, const u8 secondResetLoadedMap, const u8 firstKeptLoadedMap, const u8 secondKeptLoadedMap, LandDataManager *landDataMan);
static void LandDataManager_ResetLoadedMap(const u8 index, LandDataManager *landDataMan);
static void LandDataManager_RenderLoadedMap(const u8 index, const LandDataManager *landDataMan, ModelAttributes *const modelAttrs, const TerrainCullContext *cull);
static BOOL LandDataManager_FindCancellableLazyLoaderManager(const u8 trackedTargetDirection, const LandDataManager *landDataMan, u8 *managerIndex);
static BOOL LandDataManager_SetPendingMapsToNextLazyLoaderManager(LandDataManager *landDataMan);
static BOOL LandDataManager_IsActiveLazyLoaderAvailable(const LandDataManager *landDataMan);
static void LandDataManager_ResetMapQuadrantsToCancelLazyLoad(LandDataManager *landDataMan);
static void LandDataManager_CancelMapQuadrantsToLazyLoad(const u8 trackedTargetDirection, LandDataManager *landDataMan);
static u8 LandData_GetOppositeQuadrant(const u8 quadrant);
static u32 LandData_CalculateNextTileIndex(const u8 trackedTargetDirection, const int mapMatrixHeight, const int mapMatrixWidthTiles, const int trackedTargetTileIndex);
static u8 LandData_CalculateNextQuadrant(const u8 direction, const int quadrant);
static void LandData_CalculateNextOppositeQuadrant(const u8 direction, const int quadrant, u8 *oppositeQuadrant);
static void LandDataManager_QueueLazyLoadMapPair(const int firstMapMatrixIndex, const int secondMapMatrixIndex, const u8 firstQuadrantToLoad, const u8 secondQuadrantToLoad, const u8 trackedTargetDirection, LandDataManager *landDataMan);
static int LandData_CalculateTileIndex(const int tileX, const int tileZ, const int offsetTileX, const int offsetTileZ, const int mapMatrixWidthTiles);
static void LandDataManager_QueueLazyLoadPendingMaps(LandDataManager *landDataMan);
static void LandDataManager_UpdateTrackedTargetValues(const int trackedTargetTileX, const int trackedTargetTileZ, const int offsetTileX, const int offsetTileZ, LandDataManager *landDataMan);
static void LandDataManager_CalculateRenderingPosition(const int mapMatrixIndex, const int mapMatrixWidth, const MapMatrix *mapMatrix, VecFx32 *position);
static void LandDataManager_DistortionWorldInitAndLoad(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, const int unused3, const int unused4, const int mapMatrixWidthTiles);
static void LandDataManager_DistortionWorldLoad(const int mapMatrixIndex, const u8 loadedMapIndex, const AreaDataManager *areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan);
static void LandDataManager_DistortionWorldRenderNextFloorMap(const u8 index, const LandDataManager *landDataMan, const ModelAttributes *modelAttrs);
static void LandDataManager_HideMapProps(const LandDataManager *landDataMan, MapPropManager *mapPropManager);
static void LandDataManager_ApplyTerrainAttributeOverrides(LandDataManager *landDataMan, u16 *terrainAttributes, const int mapMatrixIndex);

static const MapLoadFunctions sMapLoadFns = {
    LandDataManager_InitAndLoad,
    LandDataManager_LazyLoad
};

static const MapLoadFunctions sMapLoadWithoutAttributesFns = {
    LandDataManager_InitAndLoadWithoutAttributes,
    LandDataManager_LazyLoadWithoutAttributes
};

#ifdef SDK_PORT
static u8 sExtraMapModelFiles[LAND_DATA_EXTRA_MAP_COUNT_LOCAL][MAP_MODEL_FILE_SIZE];
static u8 sExtraMapBdhcFiles[LAND_DATA_EXTRA_MAP_COUNT_LOCAL][BDHC_BUFFER_SIZE];
#endif

static BOOL LandData_AreMapsInSameColumn(const int lhsX, const int rhsX, const int mapMatrixWidth)
{
    return lhsX % mapMatrixWidth == rhsX % mapMatrixWidth;
}

static BOOL LandData_AreMapsInSameLine(const int lhsY, const int rhsY, const int mapMatrixWidth)
{
    return lhsY / mapMatrixWidth == rhsY / mapMatrixWidth;
}

static void LandDataManager_KillLoadTasks(LandDataManager *landDataMan, const u8 index)
{
    if (landDataMan->mapLazyLoaderMan[index].loader.mapLoadTasksState.mapModelTaskRunning != FALSE) {
        LandDataManager_KillLoadMapModel(landDataMan->mapLazyLoaderMan[index].loader.mapModelLoadSysTask);
    }

    if (landDataMan->mapLazyLoaderMan[index].loader.mapLoadTasksState.bdhcTaskRunning != FALSE) {
        BDHC_KillLoad(landDataMan->mapLazyLoaderMan[index].loader.bdhcLoadSysTask);
    }

    landDataMan->mapLazyLoaderMan[index].loader.available = TRUE;
}

static void MapLazyLoader_KillTasks(MapLazyLoader *loader)
{
    if (loader->mapLoadTasksState.mapModelTaskRunning != FALSE) {
        LandDataManager_KillLoadMapModel(loader->mapModelLoadSysTask);
    }

    if (loader->mapLoadTasksState.bdhcTaskRunning != FALSE) {
        BDHC_KillLoad(loader->bdhcLoadSysTask);
    }

    loader->mapLoadTasksState.mapModelTaskRunning = FALSE;
    loader->mapLoadTasksState.bdhcTaskRunning = FALSE;
}

static void LandData_CalculateLoadedMapMatrixIndexes(const BOOL inDistortionWorld, const int trackedTargetTileX, const int trackedTargetTileZ, const int offsetTileX, const int offsetTileZ, const int mapMatrixWidth, const int mapMatrixHeight, const int mapMatrixWidthTiles, int *loadedMapMatrixIndexes)
{
    if (inDistortionWorld == TRUE) {
        for (int i = 0; i < QUADRANT_COUNT; i++) {
            loadedMapMatrixIndexes[i] = INVALID_MAP_MATRIX_INDEX;
        }

        if (mapMatrixWidth == 1) {
            if (mapMatrixHeight == 1) {
                // 1x1 map
                // loadedMapMatrixIndexes = [ 0 -1]
                //                          [-1 -1]
                loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = 0;
            } else {
                // 1xH map
                // loadedMapMatrixIndexes = [ 0 -1]
                //                          [ 1 -1]
                loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = 0;
                loadedMapMatrixIndexes[QUADRANT_BOTTOM_LEFT] = 1;
            }
        } else {
            // WxH map
            // loadedMapMatrixIndexes = [ 0  1]
            //                          [-1 -1]
            loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = 0;
            loadedMapMatrixIndexes[QUADRANT_TOP_RIGHT] = 1;

            if (mapMatrixWidth >= 2) {
                // loadedMapMatrixIndexes = [ 0  1]
                //                          [ 2  3]
                loadedMapMatrixIndexes[QUADRANT_BOTTOM_LEFT] = 2;
                loadedMapMatrixIndexes[QUADRANT_BOTTOM_RIGHT] = 3;
            }
        }

        return;
    }

    GF_ASSERT(trackedTargetTileX >= offsetTileX);
    GF_ASSERT(trackedTargetTileZ >= offsetTileZ);

    int mapMatrixX = (trackedTargetTileX - offsetTileX) / MAP_TILES_COUNT_X;
    int mapMatrixZ = (trackedTargetTileZ - offsetTileZ) / MAP_TILES_COUNT_Z;
    int trackedTargetTileIndex = LandData_CalculateTileIndex(trackedTargetTileX, trackedTargetTileZ, offsetTileX, offsetTileZ, mapMatrixWidthTiles);
    u8 trackedTargetMapQuadrant = LandDataManager_CalculateMapQuadrantOfTile(trackedTargetTileIndex, mapMatrixWidthTiles);
    int mapMatrixIndex = (mapMatrixZ * mapMatrixWidth) + mapMatrixX;

    switch (trackedTargetMapQuadrant) {
    case QUADRANT_TOP_LEFT:
        loadedMapMatrixIndexes[QUADRANT_BOTTOM_RIGHT] = mapMatrixIndex;
        loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = mapMatrixIndex - mapMatrixWidth - 1;
        loadedMapMatrixIndexes[QUADRANT_TOP_RIGHT] = mapMatrixIndex - mapMatrixWidth;
        loadedMapMatrixIndexes[QUADRANT_BOTTOM_LEFT] = mapMatrixIndex - 1;

        if (mapMatrixX - 1 < 0) {
            loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = INVALID_MAP_MATRIX_INDEX;
            loadedMapMatrixIndexes[QUADRANT_BOTTOM_LEFT] = INVALID_MAP_MATRIX_INDEX;
        }

        if (mapMatrixZ - 1 < 0) {
            loadedMapMatrixIndexes[QUADRANT_TOP_RIGHT] = INVALID_MAP_MATRIX_INDEX;
        }

        break;

    case QUADRANT_TOP_RIGHT:
        loadedMapMatrixIndexes[QUADRANT_BOTTOM_LEFT] = mapMatrixIndex;
        loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = mapMatrixIndex - mapMatrixWidth;
        loadedMapMatrixIndexes[QUADRANT_TOP_RIGHT] = mapMatrixIndex - mapMatrixWidth + 1;
        loadedMapMatrixIndexes[QUADRANT_BOTTOM_RIGHT] = mapMatrixIndex + 1;

        if (mapMatrixX + 1 >= mapMatrixWidth) {
            loadedMapMatrixIndexes[QUADRANT_TOP_RIGHT] = INVALID_MAP_MATRIX_INDEX;
            loadedMapMatrixIndexes[QUADRANT_BOTTOM_RIGHT] = INVALID_MAP_MATRIX_INDEX;
        }

        if (mapMatrixZ - 1 < 0) {
            loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = INVALID_MAP_MATRIX_INDEX;
        }

        break;

    case QUADRANT_BOTTOM_LEFT:
        loadedMapMatrixIndexes[QUADRANT_TOP_RIGHT] = mapMatrixIndex;
        loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = mapMatrixIndex - 1;
        loadedMapMatrixIndexes[QUADRANT_BOTTOM_LEFT] = mapMatrixIndex + mapMatrixWidth - 1;
        loadedMapMatrixIndexes[QUADRANT_BOTTOM_RIGHT] = mapMatrixIndex + mapMatrixWidth;

        if (mapMatrixX - 1 < 0) {
            loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = INVALID_MAP_MATRIX_INDEX;
            loadedMapMatrixIndexes[QUADRANT_BOTTOM_LEFT] = INVALID_MAP_MATRIX_INDEX;
        }

        if (mapMatrixZ + 1 > mapMatrixHeight) {
            loadedMapMatrixIndexes[QUADRANT_BOTTOM_RIGHT] = INVALID_MAP_MATRIX_INDEX;
        }

        break;

    case QUADRANT_BOTTOM_RIGHT:
        loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = mapMatrixIndex;
        loadedMapMatrixIndexes[QUADRANT_TOP_RIGHT] = mapMatrixIndex + 1;
        loadedMapMatrixIndexes[QUADRANT_BOTTOM_LEFT] = mapMatrixIndex + mapMatrixWidth;
        loadedMapMatrixIndexes[QUADRANT_BOTTOM_RIGHT] = mapMatrixIndex + mapMatrixWidth + 1;

        if (mapMatrixX + 1 >= mapMatrixWidth) {
            loadedMapMatrixIndexes[QUADRANT_TOP_RIGHT] = INVALID_MAP_MATRIX_INDEX;
            loadedMapMatrixIndexes[QUADRANT_BOTTOM_RIGHT] = INVALID_MAP_MATRIX_INDEX;
        }

        if (mapMatrixZ + 1 > mapMatrixHeight) {
            loadedMapMatrixIndexes[QUADRANT_TOP_LEFT] = INVALID_MAP_MATRIX_INDEX;
        }

        break;

    default:
        GF_ASSERT(FALSE);
    }
}

static void LandDataManager_NewLoadedMaps(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        LoadedMap *loadedMap = Heap_Alloc(HEAP_ID_FIELD1, sizeof(LoadedMap));
        memset(loadedMap, 0, sizeof(*loadedMap));
        LoadedMap_ClearTerrainBounds(loadedMap);
        landDataMan->loadedMaps[i] = loadedMap;
        landDataMan->loadedMaps[i]->valid = FALSE;

        LoadedMapBuffers_GetMapModelFileBufPtr(i, landDataMan->loadedMapBufs, (void **)&landDataMan->loadedMaps[i]->mapModelFile);
        LoadedMapBuffers_GetBDHCFileBufPtr(i, landDataMan->loadedMapBufs, (void **)&landDataMan->loadedMaps[i]->bdhcFile);

        if (landDataMan->skipMapProps == FALSE) {
            landDataMan->loadedMaps[i]->mapPropManager = MapPropManager_New(HEAP_ID_FIELD1);
        } else {
            landDataMan->loadedMaps[i]->mapPropManager = NULL;
        }

        landDataMan->loadedMaps[i]->mapMatrixIndex = INVALID_MAP_MATRIX_INDEX;
        MI_CpuFillFast(landDataMan->loadedMaps[i]->terrainAttributes, INVALID_TERRAIN_ATTRIBUTES, sizeof(u16) * MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z);
    }
}

void LandDataManager_DistortionWorldNewLoadedMapsWithoutAttributesAndModel(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        LoadedMap *loadedMap = Heap_Alloc(HEAP_ID_FIELD1, sizeof(LoadedMap));
        memset(loadedMap, 0, sizeof(*loadedMap));
        LoadedMap_ClearTerrainBounds(loadedMap);
        landDataMan->loadedMaps[i] = loadedMap;
        landDataMan->loadedMaps[i]->valid = FALSE;

        if (landDataMan->skipMapProps == FALSE) {
            landDataMan->loadedMaps[i]->mapPropManager = MapPropManager_New(HEAP_ID_FIELD1);
        } else {
            landDataMan->loadedMaps[i]->mapPropManager = NULL;
        }

        landDataMan->loadedMaps[i]->mapMatrixIndex = INVALID_MAP_MATRIX_INDEX;
    }
}

static void LandDataManager_NewLoadedMapsWithoutAttributes(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        LoadedMap *loadedMap = Heap_Alloc(HEAP_ID_FIELD1, sizeof(LoadedMap));
        memset(loadedMap, 0, sizeof(*loadedMap));
        LoadedMap_ClearTerrainBounds(loadedMap);
        landDataMan->loadedMaps[i] = loadedMap;
        landDataMan->loadedMaps[i]->valid = FALSE;

        LoadedMapBuffers_GetMapModelFileBufPtr(i, landDataMan->loadedMapBufs, (void **)&landDataMan->loadedMaps[i]->mapModelFile);

        if (landDataMan->skipMapProps == FALSE) {
            landDataMan->loadedMaps[i]->mapPropManager = MapPropManager_New(HEAP_ID_FIELD1);
        } else {
            landDataMan->loadedMaps[i]->mapPropManager = NULL;
        }

        landDataMan->loadedMaps[i]->mapMatrixIndex = INVALID_MAP_MATRIX_INDEX;
    }
}

static void LandDataManager_InitLoadedMapsWithoutAttributes(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->valid = FALSE;
        LoadedMap_ClearTerrainBounds(landDataMan->loadedMaps[i]);
        LoadedMapBuffers_GetMapModelFileBufPtr(i, landDataMan->loadedMapBufs, (void **)&landDataMan->loadedMaps[i]->mapModelFile);

        if (landDataMan->loadedMaps[i]->mapPropManager != NULL) {
            MapPropManager_Init(landDataMan->loadedMaps[i]->mapPropManager);
        }

        landDataMan->loadedMaps[i]->mapMatrixIndex = INVALID_MAP_MATRIX_INDEX;
    }
}

static void LandDataHeader_Load(NARC *landDataNARC, const int landDataID, LandDataHeader *landDataHeader)
{
    FieldDataLandSections sections;
    FieldData_LoadLandHeader(landDataNARC, landDataID, &sections);
    landDataHeader->terrainAttributesSize = sections.terrainAttributesSize;
    landDataHeader->mapPropsSize = sections.mapPropsSize;
    landDataHeader->mapModelSize = sections.mapModelSize;
    landDataHeader->bdhcSize = sections.bdhcSize;
}

#ifdef SDK_PORT
static int LandDataManager_GetChunkAreaDataID(const MapMatrix *mapMatrix, int mapMatrixIndex)
{
    if (mapMatrix == NULL || mapMatrixIndex < 0 || mapMatrixIndex >= mapMatrix->width * mapMatrix->height) {
        return -1;
    }

    u16 mapHeaderID = MapMatrix_GetMapHeaderIDAtIndex(mapMatrix, mapMatrixIndex);
    return (int)MapHeader_GetAreaDataArchiveID(mapHeaderID);
}

static void LandDataManager_BindMapModelTextures(NNSG3dResFileHeader *mapModelFile, NNSG3dResTex *mapTexture, AreaDataManager *areaDataMan, int neighborAreaDataID)
{
    if (mapTexture == NULL || Easy3D_IsTextureUploadedToVRAM(mapTexture) != TRUE) {
        return;
    }

    NNSG3dResMdlSet *modelSet = NNS_G3dGetMdlSet(mapModelFile);
    NNS_G3D_NULL_ASSERT(modelSet);

    BOOL allBound = NNS_G3dBindMdlSet(modelSet, mapTexture);
    if (!allBound && areaDataMan != NULL && neighborAreaDataID >= 0) {
        NNSG3dResTex *neighborTex = AreaDataManager_GetNeighborMapTexture(areaDataMan, neighborAreaDataID);
        if (neighborTex != NULL && Easy3D_IsTextureUploadedToVRAM(neighborTex) == TRUE) {
            NNS_G3dBindMdlSet(modelSet, neighborTex);
        }
    }
}
#endif

static void LandDataManager_LazyLoad(const u8 index, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, LandDataManager *landDataMan, MapLazyLoader *loader)
{
    int mapMatrixIndex = loader->mapMatrixIndexes[index];
    LAND_DATA_LOADER_ASSERT_MAP_MATRIX_INDEX(mapMatrixIndex, mapMatrixWidth, mapMatrixHeight);

    int landDataID = MapMatrix_GetLandDataIDByIndex(mapMatrixIndex, mapMatrix);
    LAND_DATA_LOADER_ASSERT_LAND_DATA_ID(landDataID);

    LandDataHeader landDataHeader;
    LandDataHeader_Load(landDataMan->landDataNARC, landDataID, &landDataHeader);

    void *terrainAttributes = &loader->loadSlots[index]->terrainAttributes;
    NARC_ReadFile(landDataMan->landDataNARC, landDataHeader.terrainAttributesSize, terrainAttributes);
    LandDataManager_ApplyTerrainAttributeOverrides(landDataMan, loader->loadSlots[index]->terrainAttributes, mapMatrixIndex);

    if (loader->loadSlots[index]->mapPropManager != NULL) {
        MapPropManager_Load(landDataMan->landDataNARC, landDataID, landDataHeader.mapPropsSize, areaDataMan, loader->loadSlots[index]->mapPropManager, landDataMan->mapPropAnimMan);
        LandDataManager_HideMapProps(landDataMan, loader->loadSlots[index]->mapPropManager);
    }

    loader->mapLoadTasksState.mapModelTaskRunning++;
#ifdef SDK_PORT
    loader->mapModelLoadSysTask = LandDataManager_LazyLoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, loader->loadSlots[index], AreaDataManager_GetMapTexture(areaDataMan), areaDataMan, LandDataManager_GetChunkAreaDataID(mapMatrix, mapMatrixIndex), &loader->mapLoadTasksState.mapModelTaskRunning);
#else
    loader->mapModelLoadSysTask = LandDataManager_LazyLoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, loader->loadSlots[index], AreaDataManager_GetMapTexture(areaDataMan), &loader->mapLoadTasksState.mapModelTaskRunning);
#endif

    loader->mapLoadTasksState.bdhcTaskRunning++;
    loader->bdhcLoadSysTask = BDHC_LazyLoad(landDataMan->landDataNARC, landDataID, landDataHeader.bdhcSize, loader->loadSlots[index]->bdhc, &loader->mapLoadTasksState.bdhcTaskRunning, &loader->loadSlots[index]->bdhcFile, &loader->mapLoadTasksState.mapModelTaskRunning);
}

static void LandDataManager_LazyLoadWithoutAttributes(const u8 index, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, LandDataManager *landDataMan, MapLazyLoader *loader)
{
    int mapMatrixIndex = loader->mapMatrixIndexes[index];
    LAND_DATA_LOADER_ASSERT_MAP_MATRIX_INDEX(mapMatrixIndex, mapMatrixWidth, mapMatrixHeight);

    int landDataID = MapMatrix_GetLandDataIDByIndex(mapMatrixIndex, mapMatrix);
    LAND_DATA_LOADER_ASSERT_LAND_DATA_ID(landDataID);

    LandDataHeader landDataHeader;
    LandDataHeader_Load(landDataMan->landDataNARC, landDataID, &landDataHeader);

    u8 terrainAttributes[TERRAIN_ATTRIBUTES_SIZE];
    NARC_ReadFile(landDataMan->landDataNARC, TERRAIN_ATTRIBUTES_SIZE, terrainAttributes);

    if (loader->loadSlots[index]->mapPropManager != NULL) {
        MapPropManager_Load(landDataMan->landDataNARC, landDataID, landDataHeader.mapPropsSize, areaDataMan, loader->loadSlots[index]->mapPropManager, landDataMan->mapPropAnimMan);
        LandDataManager_HideMapProps(landDataMan, loader->loadSlots[index]->mapPropManager);
    }

    loader->mapLoadTasksState.mapModelTaskRunning++;
#ifdef SDK_PORT
    loader->mapModelLoadSysTask = LandDataManager_LazyLoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, loader->loadSlots[index], AreaDataManager_GetMapTexture(areaDataMan), areaDataMan, LandDataManager_GetChunkAreaDataID(mapMatrix, mapMatrixIndex), &loader->mapLoadTasksState.mapModelTaskRunning);
#else
    loader->mapModelLoadSysTask = LandDataManager_LazyLoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, loader->loadSlots[index], AreaDataManager_GetMapTexture(areaDataMan), &loader->mapLoadTasksState.mapModelTaskRunning);
#endif
}

static void LandDataManager_LazyLoadWithoutAttributesAndProps(const u8 index, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, LandDataManager *landDataMan, MapLazyLoader *loader)
{
    int mapMatrixIndex = loader->mapMatrixIndexes[index];
    LAND_DATA_LOADER_ASSERT_MAP_MATRIX_INDEX(mapMatrixIndex, mapMatrixWidth, mapMatrixHeight);

    int landDataID = MapMatrix_GetLandDataIDByIndex(mapMatrixIndex, mapMatrix);
    LAND_DATA_LOADER_ASSERT_LAND_DATA_ID(landDataID);

    LandDataHeader landDataHeader;
    LandDataHeader_Load(landDataMan->landDataNARC, landDataID, &landDataHeader);

    NARC_Seek(landDataMan->landDataNARC, TERRAIN_ATTRIBUTES_SIZE);
    NARC_Seek(landDataMan->landDataNARC, landDataHeader.mapPropsSize);

    loader->mapLoadTasksState.mapModelTaskRunning++;
#ifdef SDK_PORT
    loader->mapModelLoadSysTask = LandDataManager_LazyLoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, loader->loadSlots[index], AreaDataManager_GetMapTexture(areaDataMan), areaDataMan, LandDataManager_GetChunkAreaDataID(mapMatrix, mapMatrixIndex), &loader->mapLoadTasksState.mapModelTaskRunning);
#else
    loader->mapModelLoadSysTask = LandDataManager_LazyLoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, loader->loadSlots[index], AreaDataManager_GetMapTexture(areaDataMan), &loader->mapLoadTasksState.mapModelTaskRunning);
#endif
}

static void LandDataManager_LoadIntoMap(LoadedMap *loadedMap, const int mapMatrixIndex, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan)
{
    LAND_DATA_LOADER_ASSERT_MAP_MATRIX_INDEX(mapMatrixIndex, mapMatrixWidth, mapMatrixHeight);

    int landDataID = MapMatrix_GetLandDataIDByIndex(mapMatrixIndex, mapMatrix);
    LAND_DATA_LOADER_ASSERT_LAND_DATA_ID(landDataID);

    LandDataHeader landDataHeader;
    LandDataHeader_Load(landDataMan->landDataNARC, landDataID, &landDataHeader);

    void *terrainAttributes = loadedMap->terrainAttributes;
    NARC_ReadFile(landDataMan->landDataNARC, landDataHeader.terrainAttributesSize, terrainAttributes);
    LandDataManager_ApplyTerrainAttributeOverrides(landDataMan, loadedMap->terrainAttributes, mapMatrixIndex);

    if (loadedMap->mapPropManager != NULL) {
        MapPropManager_Load(landDataMan->landDataNARC, landDataID, landDataHeader.mapPropsSize, areaDataMan, loadedMap->mapPropManager, landDataMan->mapPropAnimMan);
        LandDataManager_HideMapProps(landDataMan, loadedMap->mapPropManager);
    }

#ifdef SDK_PORT
    NNSG3dResMdl *mapModel = LandDataManager_LoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, loadedMap, AreaDataManager_GetMapTexture(areaDataMan), areaDataMan, LandDataManager_GetChunkAreaDataID(mapMatrix, mapMatrixIndex));
#else
    NNSG3dResMdl *mapModel = LandDataManager_LoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, loadedMap, AreaDataManager_GetMapTexture(areaDataMan));
#endif

    if (isOutdoorsLighting == TRUE) {
        AreaLight_UseGlobalModelAttributes(mapModel);
    }

    loadedMap->valid = TRUE;

    BDHC_Load(landDataMan->landDataNARC, landDataID, landDataHeader.bdhcSize, loadedMap->bdhc, loadedMap->bdhcFile);

    loadedMap->mapMatrixIndex = mapMatrixIndex;

    if (landDataMan->mapLoadedCb != NULL) {
        landDataMan->mapLoadedCb(landDataMan->mapLoadedCbUserData, mapMatrixIndex, loadedMap->mapPropManager);
    }
}


static void LandDataManager_Load(const int mapMatrixIndex, const u8 loadedMapIndex, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan)
{
    LandDataManager_LoadIntoMap(landDataMan->loadedMaps[loadedMapIndex], mapMatrixIndex, areaDataMan, mapMatrix, mapMatrixWidth, mapMatrixHeight, isOutdoorsLighting, landDataMan);
}

static void LandDataManager_LoadWithoutAttributes(const int mapMatrixIndex, const u8 loadedMapIndex, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan)
{
    LAND_DATA_LOADER_ASSERT_MAP_MATRIX_INDEX(mapMatrixIndex, mapMatrixWidth, mapMatrixHeight);

    int landDataID = MapMatrix_GetLandDataIDByIndex(mapMatrixIndex, mapMatrix);
    LAND_DATA_LOADER_ASSERT_LAND_DATA_ID(landDataID);

    LandDataHeader landDataHeader;
    LandDataHeader_Load(landDataMan->landDataNARC, landDataID, &landDataHeader);

    u8 terrainAttributes[TERRAIN_ATTRIBUTES_SIZE];
    NARC_ReadFile(landDataMan->landDataNARC, TERRAIN_ATTRIBUTES_SIZE, terrainAttributes);

    if (landDataMan->loadedMaps[loadedMapIndex]->mapPropManager != NULL) {
        MapPropManager_Load(landDataMan->landDataNARC, landDataID, landDataHeader.mapPropsSize, areaDataMan, landDataMan->loadedMaps[loadedMapIndex]->mapPropManager, landDataMan->mapPropAnimMan);
        LandDataManager_HideMapProps(landDataMan, landDataMan->loadedMaps[loadedMapIndex]->mapPropManager);
    }

#ifdef SDK_PORT
    NNSG3dResMdl *mapModel = LandDataManager_LoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, landDataMan->loadedMaps[loadedMapIndex], AreaDataManager_GetMapTexture(areaDataMan), areaDataMan, LandDataManager_GetChunkAreaDataID(mapMatrix, mapMatrixIndex));
#else
    NNSG3dResMdl *mapModel = LandDataManager_LoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, landDataMan->loadedMaps[loadedMapIndex], AreaDataManager_GetMapTexture(areaDataMan));
#endif

    if (isOutdoorsLighting == TRUE) {
        AreaLight_UseGlobalModelAttributes(mapModel);
    }

    landDataMan->loadedMaps[loadedMapIndex]->valid = TRUE;
    landDataMan->loadedMaps[loadedMapIndex]->mapMatrixIndex = mapMatrixIndex;
}

static void LandDataManager_LoadWithoutModel(const int mapMatrixIndex, const u8 loadedMapIndex, AreaDataManager *const areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan)
{
    LAND_DATA_LOADER_ASSERT_MAP_MATRIX_INDEX(mapMatrixIndex, mapMatrixWidth, mapMatrixHeight);

    int landDataID = MapMatrix_GetLandDataIDByIndex(mapMatrixIndex, mapMatrix);
    LAND_DATA_LOADER_ASSERT_LAND_DATA_ID(landDataID);

    LandDataHeader landDataHeader;
    LandDataHeader_Load(landDataMan->landDataNARC, landDataID, &landDataHeader);

    void *terrainAttributes = landDataMan->loadedMaps[loadedMapIndex]->terrainAttributes;
    NARC_ReadFile(landDataMan->landDataNARC, landDataHeader.terrainAttributesSize, terrainAttributes);
    LandDataManager_ApplyTerrainAttributeOverrides(landDataMan, landDataMan->loadedMaps[loadedMapIndex]->terrainAttributes, mapMatrixIndex);

    if (landDataMan->loadedMaps[loadedMapIndex]->mapPropManager != NULL) {
        MapPropManager_Load(landDataMan->landDataNARC, landDataID, landDataHeader.mapPropsSize, areaDataMan, landDataMan->loadedMaps[loadedMapIndex]->mapPropManager, landDataMan->mapPropAnimMan);
        LandDataManager_HideMapProps(landDataMan, landDataMan->loadedMaps[loadedMapIndex]->mapPropManager);
    }

    NARC_Seek(landDataMan->landDataNARC, landDataHeader.mapModelSize);

    BDHC_Load(landDataMan->landDataNARC, landDataID, landDataHeader.bdhcSize, landDataMan->loadedMaps[loadedMapIndex]->bdhc, landDataMan->loadedMaps[loadedMapIndex]->bdhcFile);

    landDataMan->loadedMaps[loadedMapIndex]->mapMatrixIndex = mapMatrixIndex;

    if (landDataMan->mapLoadedCb != NULL) {
        landDataMan->mapLoadedCb(landDataMan->mapLoadedCbUserData, mapMatrixIndex, landDataMan->loadedMaps[loadedMapIndex]->mapPropManager);
    }
}

static BOOL LandDataManager_LazyLoadFinished(const MapLoadTasksState *tasksState)
{
    return tasksState->mapModelTaskRunning == FALSE && tasksState->bdhcTaskRunning == FALSE;
}

static BOOL LandDataManager_SetMapsToLazyLoaderManager(LandDataManager *landDataMan, const int firstMapMatrixIndex, const int secondMapMatrixIndex, const u8 firstQuadrantToLoad, const u8 secondQuadrantToLoad, const u8 lazyLoaderManIndex, const u8 trackedTargetDirection)
{
    GF_ASSERT(landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loading == FALSE);

    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loading = TRUE;
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loadDirection = trackedTargetDirection;
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loader.mapMatrixIndexes[0] = firstMapMatrixIndex;
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loader.mapMatrixIndexes[1] = secondMapMatrixIndex;
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loader.quadrants[0] = firstQuadrantToLoad;
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loader.quadrants[1] = secondQuadrantToLoad;
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loader.loadSlots[0] = landDataMan->loadedMaps[firstQuadrantToLoad];
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loader.loadSlots[1] = landDataMan->loadedMaps[secondQuadrantToLoad];
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loader.nextIndexToLoad = 0;
    landDataMan->mapLazyLoaderMan[lazyLoaderManIndex].loader.available = FALSE;

    if (landDataMan->runningLazyLoaderManCount == 0) {
        landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_LOAD_MAP;
    }

    landDataMan->loadedMaps[firstQuadrantToLoad]->mapMatrixIndex = firstMapMatrixIndex;
    landDataMan->loadedMaps[secondQuadrantToLoad]->mapMatrixIndex = secondMapMatrixIndex;
    landDataMan->runningLazyLoaderManCount++;
    landDataMan->nextLazyLoaderManIndex = (landDataMan->nextLazyLoaderManIndex + 1) % MAP_LAZY_LOADER_MANAGER_COUNT;

    return TRUE;
}

// A bridge people can also walk under hides them completely for a step or two.
// While the player is beneath one its planks turn see-through. Everything that
// should fade shares one material in the chunk that holds the bridge.
typedef struct OverpassFade {
    u16 mapHeaderID;
    u16 mapID;
    char material[16];
    s16 x0, z0, x1, z1; // tiles, inclusive: where the planks can cover someone
    fx32 belowY;        // only people standing lower than this are under it
} OverpassFade;

static const OverpassFade sOverpassFades[] = {
    { MAP_HEADER_ETERNA_FOREST, MAP_342, "ef_deck", 38, 40, 53, 47, FX32_CONST(9 * 16) },
};

#define OVERPASS_ALPHA_SOLID 31
#define OVERPASS_ALPHA_FADED 14

static BOOL LandDataManager_IsCoreMapMatrixIndex(const LandDataManager *landDataMan, const int mapMatrixIndex);

static void LandDataManager_FadeOverpass(FieldSystem *fieldSystem, LoadedMap *loadedMap, const LandDataManager *landDataMan)
{
    // The chunk comes back solid whenever it's read again, so the state kept
    // here is only what the last draw showed.
    static int sAlpha = OVERPASS_ALPHA_SOLID;
    NNSG3dResMdl *model;

    if (loadedMap == NULL || !loadedMap->valid || fieldSystem->playerAvatar == NULL || (model = loadedMap->mapRenderObj.resMdl) == NULL) {
        return;
    }

    for (u32 i = 0; i < NELEMS(sOverpassFades); i++) {
        const OverpassFade *fade = &sOverpassFades[i];
        NNSG3dResName name;
        int material, target;
        const VecFx32 *pos;
        s32 x, z;

        if (fieldSystem->location->mapHeaderID != fade->mapHeaderID
            || MapMatrix_GetLandDataIDByIndex(loadedMap->mapMatrixIndex, landDataMan->mapMatrix) != fade->mapID) {
            continue;
        }

        memcpy(name.name, fade->material, sizeof(name.name));
        material = NNS_G3dGetMatIdxByName(NNS_G3dGetMat(model), &name);
        if (material < 0) {
            continue;
        }

        pos = PlayerAvatar_GetPos(fieldSystem->playerAvatar);
        x = pos->x / MAP_OBJECT_TILE_SIZE;
        z = pos->z / MAP_OBJECT_TILE_SIZE;
        target = pos->y < fade->belowY && x >= fade->x0 && x <= fade->x1 && z >= fade->z0 && z <= fade->z1 ? OVERPASS_ALPHA_FADED : OVERPASS_ALPHA_SOLID;

        if (sAlpha < target) {
            sAlpha = sAlpha + 2 < target ? sAlpha + 2 : target;
        } else if (sAlpha > target) {
            sAlpha = sAlpha - 2 > target ? sAlpha - 2 : target;
        }

        NNS_G3dMdlSetMdlAlpha(model, material, sAlpha);
    }
}

static void LandDataManager_FadeOverpasses(FieldSystem *fieldSystem, LandDataManager *landDataMan)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX) {
            LandDataManager_FadeOverpass(fieldSystem, landDataMan->loadedMaps[i], landDataMan);
        }
    }

    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        if (landDataMan->extraMaps[i] != NULL && landDataMan->extraMaps[i]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX
            && !LandDataManager_IsCoreMapMatrixIndex(landDataMan, landDataMan->extraMaps[i]->mapMatrixIndex)) {
            LandDataManager_FadeOverpass(fieldSystem, landDataMan->extraMaps[i], landDataMan);
        }
    }
}

#ifdef SDK_PORT
// Tells the area data which neighbouring texture sets the maps in memory are drawn with.
static void LandDataManager_MarkTexturesInUse(LandDataManager *landDataMan)
{
    // Once the field has ended its maps are gone, but this still ticks until the loader stops.
    if (landDataMan->areaDataMan == NULL || landDataMan->ending) {
        return;
    }

    AreaDataManager_BeginNeighborTextureUse(landDataMan->areaDataMan);

    for (int i = 0; i < QUADRANT_COUNT; i++) {
        AreaDataManager_MarkNeighborTextureInUse(landDataMan->areaDataMan, LandDataManager_GetChunkAreaDataID(landDataMan->mapMatrix, landDataMan->loadedMaps[i]->mapMatrixIndex));
    }

    for (int i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        if (landDataMan->extraMaps[i] != NULL && landDataMan->extraMaps[i]->valid) {
            AreaDataManager_MarkNeighborTextureInUse(landDataMan->areaDataMan, LandDataManager_GetChunkAreaDataID(landDataMan->mapMatrix, landDataMan->extraMaps[i]->mapMatrixIndex));
        }
    }

    for (int i = 0; i < MAP_LAZY_LOADER_MANAGER_COUNT; i++) {
        if (landDataMan->mapLazyLoaderMan[i].loading) {
            for (int slot = 0; slot < MAP_LAZY_LOADER_SLOT_COUNT; slot++) {
                AreaDataManager_MarkNeighborTextureInUse(landDataMan->areaDataMan, LandDataManager_GetChunkAreaDataID(landDataMan->mapMatrix, landDataMan->mapLazyLoaderMan[i].loader.mapMatrixIndexes[slot]));
            }
        }
    }

    AreaDataManager_EndNeighborTextureUse(landDataMan->areaDataMan);
}
#endif

void LandDataManager_Tick(FieldSystem *fieldSystem, LandDataManager *landDataMan)
{
#ifdef SDK_PORT
    LandDataManager_MarkTexturesInUse(landDataMan);
#endif

    LandDataManager_FadeOverpasses(fieldSystem, landDataMan);

    // mmap-backed positional NARC reads do not disturb the core loader cursor;
    // admit up to two nearest pending radius blocks per frame to keep 5x5
    // chunk-boundary crossings smooth at 60fps.
    LandDataManager_RefreshExtraMaps(landDataMan, (int)landDataMan->trackedTargetMapMatrixIndex, 2);

    MapLazyLoader *activeLazyLoader = &landDataMan->mapLazyLoaderMan[landDataMan->activeLazyLoaderManIndex].loader;
    MapLazyLoaderTrackedTarget *trackedTarget = &landDataMan->lazyLoaderTrackedTarget;

    // Here, we check for movements from the tracked target and start lazy loading maps if necessary.
    if (landDataMan->inDistortionWorld == FALSE && trackedTarget->tracking == TRUE) {
        if (trackedTarget->moving) {
            GF_ASSERT(*trackedTarget->lowerMovementCoord <= *trackedTarget->higherMovementCoord);

            if (*trackedTarget->higherMovementCoord - *trackedTarget->lowerMovementCoord >= MAP_OBJECT_TILE_SIZE) {
                // The tracked target has finished moving a tile.
                int trackedTargetTileX, trackedTargetTileZ;

#ifdef SDK_PORT
                // A script can put the player down on a tile that differs both ways. That
                // counts as two moves, east or west first, so each loads its own maps.
                if (trackedTarget->movingDirection == DIRECTION_WEST || trackedTarget->movingDirection == DIRECTION_EAST) {
                    trackedTarget->prevPosition.x = trackedTarget->position->x;
                    trackedTarget->prevPosition.y = trackedTarget->position->y;
                } else {
                    trackedTarget->prevPosition = *trackedTarget->position;
                }

                LandData_ObjectPosToTilePos(trackedTarget->prevPosition.x, trackedTarget->prevPosition.z, &trackedTargetTileX, &trackedTargetTileZ);
                LandDataManager_UpdateTrackedTargetValues(trackedTargetTileX, trackedTargetTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan);
#else
                LandData_ObjectPosToTilePos(trackedTarget->position->x, trackedTarget->position->z, &trackedTargetTileX, &trackedTargetTileZ);
                LandDataManager_UpdateTrackedTargetValues(trackedTargetTileX, trackedTargetTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan);

                trackedTarget->prevPosition = *trackedTarget->position;
#endif

                if (trackedTarget->prevPosition.z % (MAP_OBJECT_TILE_SIZE / 2) != 0) {
                    if (CommManager_SetCommError(COMM_ERROR_RESET_SAVEPOINT)) {
                        return;
                    }
                }

                GF_ASSERT(trackedTarget->prevPosition.z % (MAP_OBJECT_TILE_SIZE / 2) == 0);

                trackedTarget->moving = FALSE;
                trackedTarget->higherMovementCoord = NULL;
                trackedTarget->lowerMovementCoord = NULL;
            }
        } else {
#ifndef SDK_PORT
            if (trackedTarget->prevPosition.x != trackedTarget->position->x && trackedTarget->prevPosition.z != trackedTarget->position->z) {
                GF_ASSERT(FALSE);
            } else
#endif
            if (trackedTarget->prevPosition.x != trackedTarget->position->x || trackedTarget->prevPosition.z != trackedTarget->position->z) {
                // The tracked target has started moving: check in which direction it is moving,
                // and start lazy loading the next maps in that direction if necessary.
                trackedTarget->moving = TRUE;

                if (trackedTarget->prevPosition.x != trackedTarget->position->x) {
                    if (trackedTarget->prevPosition.x > trackedTarget->position->x) {
                        trackedTarget->higherMovementCoord = &trackedTarget->prevPosition.x;
                        trackedTarget->lowerMovementCoord = &trackedTarget->position->x;
                        trackedTarget->movingDirection = DIRECTION_WEST;
                    } else {
                        trackedTarget->higherMovementCoord = &trackedTarget->position->x;
                        trackedTarget->lowerMovementCoord = &trackedTarget->prevPosition.x;
                        trackedTarget->movingDirection = DIRECTION_EAST;
                    }

                    if (trackedTarget->prevPosition.x % (MAP_OBJECT_TILE_SIZE / 2) != 0) {
                        if (CommManager_SetCommError(COMM_ERROR_RESET_SAVEPOINT)) {
                            return;
                        }
                    }

                    GF_ASSERT(trackedTarget->prevPosition.x % (MAP_OBJECT_TILE_SIZE / 2) == 0);
                } else {
                    if (landDataMan->lazyLoaderTrackedTarget.prevPosition.z > landDataMan->lazyLoaderTrackedTarget.position->z) {
                        trackedTarget->higherMovementCoord = &trackedTarget->prevPosition.z;
                        trackedTarget->lowerMovementCoord = &trackedTarget->position->z;
                        trackedTarget->movingDirection = DIRECTION_NORTH;
                    } else {
                        trackedTarget->higherMovementCoord = &trackedTarget->position->z;
                        trackedTarget->lowerMovementCoord = &trackedTarget->prevPosition.z;
                        trackedTarget->movingDirection = DIRECTION_SOUTH;
                    }

                    if (trackedTarget->prevPosition.z % (MAP_OBJECT_TILE_SIZE / 2) != 0) {
                        if (CommManager_SetCommError(COMM_ERROR_RESET_SAVEPOINT)) {
                            return;
                        }
                    }

                    GF_ASSERT(trackedTarget->prevPosition.z % (MAP_OBJECT_TILE_SIZE / 2) == 0);
                }

                LandDataManager_CheckLazyLoadNextMapPair(trackedTarget->movingDirection, landDataMan);
            }
        }
    }

    // Here, we run the logic for lazy loading maps.
    switch (landDataMan->lazyLoaderSubTask) {
    case LAZY_LOADER_SUBTASK_LOAD_MAP:
        if (landDataMan->mapQuadrantsToCancelLazyLoad[activeLazyLoader->quadrants[activeLazyLoader->nextIndexToLoad]] != TRUE) {
            landDataMan->mapLoadFns->lazyLoad(activeLazyLoader->nextIndexToLoad, landDataMan->areaDataMan, landDataMan->mapMatrix, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, landDataMan, activeLazyLoader);
        }

        activeLazyLoader->nextIndexToLoad++;
        landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_FINISH_MAP_LOAD;

        break;

    case LAZY_LOADER_SUBTASK_FINISH_MAP_LOAD:
        if (landDataMan->mapQuadrantsToCancelLazyLoad[activeLazyLoader->quadrants[activeLazyLoader->nextIndexToLoad - 1]] == TRUE) {
            MapLazyLoader_KillTasks(activeLazyLoader);
            landDataMan->mapQuadrantsToCancelLazyLoad[activeLazyLoader->quadrants[activeLazyLoader->nextIndexToLoad - 1]] = FALSE;
        }

        if (activeLazyLoader->nextIndexToLoad <= MAP_LAZY_LOADER_SLOT_COUNT && LandDataManager_LazyLoadFinished(&activeLazyLoader->mapLoadTasksState) == TRUE) {
            if (activeLazyLoader->nextIndexToLoad >= MAP_LAZY_LOADER_SLOT_COUNT) {
                activeLazyLoader->available = TRUE;
            } else {
                landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_LOAD_MAP;
            }

            if (activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->valid == TRUE) {
                NNSG3dResMdlSet *mapModelSet = NNS_G3dGetMdlSet(activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->mapModelFile);
                NNSG3dResMdl *mapModel = NNS_G3dGetMdlByIdx(mapModelSet, 0);

                if (AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan) == TRUE) {
                    AreaLight_UseGlobalModelAttributes(mapModel);
                }
            }

            const int loadedMapMatrixIndex = activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->mapMatrixIndex;

            if (0 <= loadedMapMatrixIndex && loadedMapMatrixIndex < landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight && landDataMan->mapLoadedCb != NULL) {
                landDataMan->mapLoadedCb(landDataMan->mapLoadedCbUserData, activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->mapMatrixIndex, activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->mapPropManager);
            }
        }

        break;

    case LAZY_LOADER_SUBTASK_IDLE:
        break;

    case LAZY_LOADER_SUBTASK_GRACEFUL_SHUTDOWN:
        if (LandDataManager_LazyLoadFinished(&activeLazyLoader->mapLoadTasksState) == TRUE) {
            landDataMan->runningLazyLoaderManCount = 0;
        }

        break;
    }

    if (landDataMan->runningLazyLoaderManCount == 0) {
        landDataMan->activeLazyLoaderManIndex = 0;
        landDataMan->nextLazyLoaderManIndex = 0;
        landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_IDLE;
        return;
    }

    // Here, we retire the active lazy loader if it has finished loading maps.
    if (LandDataManager_IsActiveLazyLoaderAvailable(landDataMan) == TRUE) {
        landDataMan->mapLazyLoaderMan[landDataMan->activeLazyLoaderManIndex].loading = FALSE;

        LandDataManager_ResetMapQuadrantsToCancelLazyLoad(landDataMan);

        landDataMan->runningLazyLoaderManCount--;
        landDataMan->activeLazyLoaderManIndex = (landDataMan->activeLazyLoaderManIndex + 1) % MAP_LAZY_LOADER_MANAGER_COUNT;

        if (landDataMan->runningLazyLoaderManCount != 0) {
            landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_LOAD_MAP;
        } else {
            landDataMan->activeLazyLoaderManIndex = 0;
            landDataMan->nextLazyLoaderManIndex = 0;
            landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_IDLE;
        }

        if (landDataMan->lazyLoaderPending.pending == TRUE) {
            landDataMan->lazyLoaderPending.pending = FALSE;

            LandDataManager_CancelMapQuadrantsToLazyLoad(landDataMan->lazyLoaderPending.trackedTargetDirection, landDataMan);
            LandDataManager_QueueLazyLoadPendingMaps(landDataMan);
        }
    }
}

static void LandDataManager_QueueLazyLoadMapPair(const int firstMapMatrixIndex, const int secondMapMatrixIndex, const u8 firstQuadrantToLoad, const u8 secondQuadrantToLoad, const u8 trackedTargetDirection, LandDataManager *landDataMan)
{
    u8 managerIndex;
    BOOL res;

    GF_ASSERT(landDataMan->lazyLoaderPending.pending != TRUE);

    if (LandDataManager_FindCancellableLazyLoaderManager(trackedTargetDirection, landDataMan, &managerIndex) == TRUE) {
        LandDataManager_KillLoadTasks(landDataMan, managerIndex);

        if (landDataMan->runningLazyLoaderManCount >= MAP_LAZY_LOADER_MANAGER_COUNT) {
            landDataMan->lazyLoaderPending.pending = TRUE;
            landDataMan->lazyLoaderPending.mapMatrixIndexes[0] = firstMapMatrixIndex;
            landDataMan->lazyLoaderPending.mapMatrixIndexes[1] = secondMapMatrixIndex;
            landDataMan->lazyLoaderPending.quadrants[0] = firstQuadrantToLoad;
            landDataMan->lazyLoaderPending.quadrants[1] = secondQuadrantToLoad;
            landDataMan->lazyLoaderPending.loadSlots[0] = landDataMan->loadedMaps[firstQuadrantToLoad];
            landDataMan->lazyLoaderPending.loadSlots[1] = landDataMan->loadedMaps[secondQuadrantToLoad];
            landDataMan->lazyLoaderPending.trackedTargetDirection = trackedTargetDirection;
            landDataMan->loadedMaps[firstQuadrantToLoad]->mapMatrixIndex = firstMapMatrixIndex;
            landDataMan->loadedMaps[secondQuadrantToLoad]->mapMatrixIndex = secondMapMatrixIndex;
        } else {
            res = LandDataManager_SetMapsToLazyLoaderManager(landDataMan, firstMapMatrixIndex, secondMapMatrixIndex, firstQuadrantToLoad, secondQuadrantToLoad, landDataMan->nextLazyLoaderManIndex, trackedTargetDirection);
        }
    } else {
        res = LandDataManager_SetMapsToLazyLoaderManager(landDataMan, firstMapMatrixIndex, secondMapMatrixIndex, firstQuadrantToLoad, secondQuadrantToLoad, landDataMan->nextLazyLoaderManIndex, trackedTargetDirection);
        GF_ASSERT(res == TRUE);
    }
}

static void LandDataManager_ResetLoadedMap(const u8 index, LandDataManager *landDataMan)
{
    landDataMan->loadedMaps[index]->valid = FALSE;
    LoadedMap_ClearTerrainBounds(landDataMan->loadedMaps[index]);
    BDHC_Reset(landDataMan->loadedMaps[index]->bdhc);

    if (landDataMan->loadedMaps[index]->mapPropManager != NULL) {
        MapPropManager_Init(landDataMan->loadedMaps[index]->mapPropManager);
    }

    landDataMan->loadedMaps[index]->mapMatrixIndex = INVALID_MAP_MATRIX_INDEX;
    MI_CpuFillFast(landDataMan->loadedMaps[index]->terrainAttributes, INVALID_TERRAIN_ATTRIBUTES, sizeof(u16) * MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z);
    landDataMan->mapQuadrantsToCancelLazyLoad[index] = TRUE;
}

static void LandDataManager_PrepareLoadingNextMapPair(const u8 firstResetLoadedMap, const u8 secondResetLoadedMap, const u8 firstKeptLoadedMap, const u8 secondKeptLoadedMap, LandDataManager *landDataMan)
{
    LoadedMap *tmp[MAP_LAZY_LOADER_SLOT_COUNT];

    LandDataManager_ResetLoadedMap(firstResetLoadedMap, landDataMan);
    LandDataManager_ResetLoadedMap(secondResetLoadedMap, landDataMan);

    tmp[0] = landDataMan->loadedMaps[firstResetLoadedMap];
    tmp[1] = landDataMan->loadedMaps[secondResetLoadedMap];

    landDataMan->loadedMaps[firstResetLoadedMap] = landDataMan->loadedMaps[firstKeptLoadedMap];
    landDataMan->loadedMaps[secondResetLoadedMap] = landDataMan->loadedMaps[secondKeptLoadedMap];

    landDataMan->loadedMaps[firstKeptLoadedMap] = tmp[0];
    landDataMan->loadedMaps[secondKeptLoadedMap] = tmp[1];

#ifdef SDK_PORT
    // Synchronously repopulate the 2 just-dropped neighbour chunks into extraMaps on this
    // same frame so walking across a chunk's midline never flickers the outer chunks to black.
    if (landDataMan->extraMaps[0] != NULL) {
        LandDataManager_RefreshExtraMaps(landDataMan, (int)landDataMan->trackedTargetMapMatrixIndex, LAND_DATA_EXTRA_MAP_COUNT_LOCAL);
    }
#endif
}

static void LandDataManager_QueueLazyLoadNextMapPair(const int trackedTargetMapMatrixIndex, const u8 trackedTargetDirection, LandDataManager *landDataMan)
{
    int firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad;
    int firstQuadrantToLoad, secondQuadrantToLoad;

    switch (trackedTargetDirection) {
    case DIRECTION_NORTH:
        // The tracked target is going north, and is currently in one of the bottom quadrants within its map,
        // which means that it will end up in the top quadrants of its map.
        //
        // In this configuration, the map pair to load is the one that is above the current map pair.
        //
        // 1) First, we "push down" the top map pair.
        //
        // loadedMaps = [1 2] ==> [X X]
        //              [3 4]     [1 2]
        LandDataManager_PrepareLoadingNextMapPair(QUADRANT_BOTTOM_LEFT, QUADRANT_BOTTOM_RIGHT, QUADRANT_TOP_LEFT, QUADRANT_TOP_RIGHT, landDataMan);

        if (landDataMan->trackedTargetMapQuadrant == QUADRANT_BOTTOM_LEFT) {
            // The tracked target is in the bottom left quadrant of its map, which means that it will end up
            // in the top left quadrant.
            //
            // In this configuration, the maps to load are the ones that are above, to the left,
            // and to the top-left of the map that the tracked target is currently in.
            //
            // loadedMaps = [ X  X ]
            //              [ 1 (2)]
            // (between parentheses is the loaded map that the tracked target is currently in)
            //
            // 2) Then, we only need to load the map above (a.k.a. the map on the "top-right" of the loaded maps quadrant),
            // and the map to the top-left (a.k.a. the map on the "top-left" of the loaded maps quadrant) of the map that
            // the tracked target is currently in.
            // The map on the left is already loaded.
            firstMapMatrixIndexToLoad = trackedTargetMapMatrixIndex - landDataMan->mapMatrixWidth;
            secondMapMatrixIndexToLoad = trackedTargetMapMatrixIndex - landDataMan->mapMatrixWidth - 1;

            firstQuadrantToLoad = QUADRANT_TOP_RIGHT;
            secondQuadrantToLoad = QUADRANT_TOP_LEFT;

            if (firstMapMatrixIndexToLoad < 0) {
                firstMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            } else if (secondMapMatrixIndexToLoad < 0 || !LandData_AreMapsInSameLine(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, landDataMan->mapMatrixWidth)) {
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }
        } else if (landDataMan->trackedTargetMapQuadrant == QUADRANT_BOTTOM_RIGHT) {
            // The tracked target is in the bottom right quadrant of its map, which means that it will end up
            // in the top right quadrant.
            //
            // In this configuration, the maps to load are the ones that are above, to the right,
            // and to the top-right of the map that the tracked target is currently in.
            //
            // loadedMaps = [ X  X ]
            //              [(1) 2 ]
            // (between parentheses is the loaded map that the tracked target is currently in)
            //
            // 2) Then, we only need to load the map above (a.k.a. the map on the "top-left" of the loaded maps quadrant),
            // and the map to the top-right (a.k.a. the map on the "top-right" of the loaded maps quadrant) of the map that
            // the tracked target is currently in.
            // The map on the right is already loaded.
            firstMapMatrixIndexToLoad = trackedTargetMapMatrixIndex - landDataMan->mapMatrixWidth;
            secondMapMatrixIndexToLoad = trackedTargetMapMatrixIndex - landDataMan->mapMatrixWidth + 1;

            firstQuadrantToLoad = QUADRANT_TOP_LEFT;
            secondQuadrantToLoad = QUADRANT_TOP_RIGHT;

            if (firstMapMatrixIndexToLoad < 0) {
                firstMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            } else if (!LandData_AreMapsInSameLine(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, landDataMan->mapMatrixWidth)) {
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }
        } else {
            GF_ASSERT(FALSE);
        }

        LandDataManager_QueueLazyLoadMapPair(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, firstQuadrantToLoad, secondQuadrantToLoad, trackedTargetDirection, landDataMan);
        break;

    case DIRECTION_WEST:
        // The tracked target is going west, and is currently in one of the right quadrants within its map,
        // which means that it will end up in the left quadrants of its map.
        //
        // In this configuration, the map pair to load is the one that is on the left of the current map pair.
        //
        // 1) First, we "push right" the top map pair.
        //
        // loadedMaps = [1 2] ==> [X 1]
        //              [3 4]     [X 3]
        LandDataManager_PrepareLoadingNextMapPair(QUADRANT_TOP_RIGHT, QUADRANT_BOTTOM_RIGHT, QUADRANT_TOP_LEFT, QUADRANT_BOTTOM_LEFT, landDataMan);

        if (landDataMan->trackedTargetMapQuadrant == QUADRANT_TOP_RIGHT) {
            // The tracked target is in the top right quadrant of its map, which means that it will end up
            // in the top left quadrant.
            //
            // In this configuration, the maps to load are the ones that are above, to the left,
            // and to the top-left of the map that the tracked target is currently in.
            //
            // loadedMaps = [ X  1 ]
            //              [ X (3)]
            // (between parentheses is the loaded map that the tracked target is currently in)
            //
            // 2) Then, we only need to load the map to the left (a.k.a. the map on the "bottom-left" of the loaded maps quadrant),
            // and the map to the top-left (a.k.a. the map on the "top-left" of the loaded maps quadrant) of the map that
            // the tracked target is currently in.
            // The map above is already loaded.
            firstMapMatrixIndexToLoad = trackedTargetMapMatrixIndex - 1;
            secondMapMatrixIndexToLoad = trackedTargetMapMatrixIndex - landDataMan->mapMatrixWidth - 1;

            firstQuadrantToLoad = QUADRANT_BOTTOM_LEFT;
            secondQuadrantToLoad = QUADRANT_TOP_LEFT;

            if (firstMapMatrixIndexToLoad < 0 || !LandData_AreMapsInSameLine(firstMapMatrixIndexToLoad, trackedTargetMapMatrixIndex, landDataMan->mapMatrixWidth)) {
                firstMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }

            if (secondMapMatrixIndexToLoad < 0 || !LandData_AreMapsInSameColumn(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, landDataMan->mapMatrixWidth)) {
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }
        } else if (landDataMan->trackedTargetMapQuadrant == QUADRANT_BOTTOM_RIGHT) {
            // The tracked target is in the bottom right quadrant of its map, which means that it will end up
            // in the bottom left quadrant.
            //
            // In this configuration, the maps to load are the ones that are below, to the left,
            // and to the bottom-left of the map that the tracked target is currently in.
            //
            // loadedMaps = [ X (1)]
            //              [ X  3 ]
            // (between parentheses is the loaded map that the tracked target is currently in)
            //
            // 2) Then, we only need to load the map to the left (a.k.a. the map on the "top-left" of the loaded maps quadrant),
            // and the map to the bottom-left (a.k.a. the map on the "bottom-left" of the loaded maps quadrant) of the map that
            // the tracked target is currently in.
            // The map below is already loaded.
            firstMapMatrixIndexToLoad = trackedTargetMapMatrixIndex - 1;
            secondMapMatrixIndexToLoad = trackedTargetMapMatrixIndex + landDataMan->mapMatrixWidth - 1;

            firstQuadrantToLoad = QUADRANT_TOP_LEFT;
            secondQuadrantToLoad = QUADRANT_BOTTOM_LEFT;

            if (firstMapMatrixIndexToLoad < 0 || !LandData_AreMapsInSameLine(firstMapMatrixIndexToLoad, trackedTargetMapMatrixIndex, landDataMan->mapMatrixWidth)) {
                firstMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }

            if (landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight <= secondMapMatrixIndexToLoad || !LandData_AreMapsInSameColumn(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, landDataMan->mapMatrixWidth)) {
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }
        } else {
            GF_ASSERT(FALSE);
        }

        LandDataManager_QueueLazyLoadMapPair(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, firstQuadrantToLoad, secondQuadrantToLoad, trackedTargetDirection, landDataMan);
        break;

    case DIRECTION_EAST:
        // The tracked target is going east, and is currently in one of the left quadrants within its map,
        // which means that it will end up in the right quadrants of its map.
        //
        // In this configuration, the map pair to load is the one that is on the right of the current map pair.
        //
        // 1) First, we "push left" the top map pair.
        //
        // loadedMaps = [1 2] ==> [2 X]
        //              [3 4]     [4 X]
        LandDataManager_PrepareLoadingNextMapPair(QUADRANT_TOP_LEFT, QUADRANT_BOTTOM_LEFT, QUADRANT_TOP_RIGHT, QUADRANT_BOTTOM_RIGHT, landDataMan);

        if (landDataMan->trackedTargetMapQuadrant == QUADRANT_TOP_LEFT) {
            // The tracked target is in the top left quadrant of its map, which means that it will end up
            // in the top right quadrant.
            //
            // In this configuration, the maps to load are the ones that are above, to the right,
            // and to the top-right of the map that the tracked target is currently in.
            //
            // loadedMaps = [ 2  X ]
            //              [(4) X ]
            // (between parentheses is the loaded map that the tracked target is currently in)
            //
            // 2) Then, we only need to load the map to the right (a.k.a. the map on the "bottom-right" of the loaded maps quadrant),
            // and the map to the top-right (a.k.a. the map on the "top-right" of the loaded maps quadrant) of the map that
            // the tracked target is currently in.
            // The map above is already loaded.
            firstMapMatrixIndexToLoad = trackedTargetMapMatrixIndex + 1;
            secondMapMatrixIndexToLoad = trackedTargetMapMatrixIndex - landDataMan->mapMatrixWidth + 1;

            firstQuadrantToLoad = QUADRANT_BOTTOM_RIGHT;
            secondQuadrantToLoad = QUADRANT_TOP_RIGHT;

            if (landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight <= firstMapMatrixIndexToLoad || !LandData_AreMapsInSameLine(firstMapMatrixIndexToLoad, trackedTargetMapMatrixIndex, landDataMan->mapMatrixWidth)) {
                firstMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }

            if (landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight <= secondMapMatrixIndexToLoad || !LandData_AreMapsInSameColumn(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, landDataMan->mapMatrixWidth)) {
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }
        } else if (landDataMan->trackedTargetMapQuadrant == QUADRANT_BOTTOM_LEFT) {
            // The tracked target is in the botton left quadrant of its map, which means that it will end up
            // in the bottom right quadrant.
            //
            // In this configuration, the maps to load are the ones that are below, to the right,
            // and to the bottom-right of the map that the tracked target is currently in.
            //
            // loadedMaps = [(2) X ]
            //              [ 4  X ]
            // (between parentheses is the loaded map that the tracked target is currently in)
            //
            // 2) Then, we only need to load the map to the right (a.k.a. the map on the "top-right" of the loaded maps quadrant),
            // and the map to the bottom-right (a.k.a. the map on the "bottom-right" of the loaded maps quadrant) of the map that
            // the tracked target is currently in.
            // The map below is already loaded.
            firstMapMatrixIndexToLoad = trackedTargetMapMatrixIndex + 1;
            secondMapMatrixIndexToLoad = trackedTargetMapMatrixIndex + landDataMan->mapMatrixWidth + 1;

            firstQuadrantToLoad = QUADRANT_TOP_RIGHT;
            secondQuadrantToLoad = QUADRANT_BOTTOM_RIGHT;

            if (landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight <= firstMapMatrixIndexToLoad || !LandData_AreMapsInSameLine(firstMapMatrixIndexToLoad, trackedTargetMapMatrixIndex, landDataMan->mapMatrixWidth)) {
                firstMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }

            if (secondMapMatrixIndexToLoad < 0 || !LandData_AreMapsInSameColumn(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, landDataMan->mapMatrixWidth)) {
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }
        }

        LandDataManager_QueueLazyLoadMapPair(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, firstQuadrantToLoad, secondQuadrantToLoad, trackedTargetDirection, landDataMan);
        break;

    case DIRECTION_SOUTH:
        // The tracked target is going south, and is currently in one of the top quadrants within its map,
        // which means that it will end up in the bottom quadrants of its map.
        //
        // In this configuration, the map pair to load is the one that is on the bottom of the current map pair.
        //
        // 1) First, we "push up" the top map pair.
        //
        // loadedMaps = [1 2] ==> [3 4]
        //              [3 4]     [X X]
        LandDataManager_PrepareLoadingNextMapPair(QUADRANT_TOP_LEFT, QUADRANT_TOP_RIGHT, QUADRANT_BOTTOM_LEFT, QUADRANT_BOTTOM_RIGHT, landDataMan);

        if (landDataMan->trackedTargetMapQuadrant == QUADRANT_TOP_LEFT) {
            // The tracked target is in the top left quadrant of its map, which means that it will end up
            // in the bottom left quadrant.
            //
            // In this configuration, the maps to load are the ones that are below, to the left,
            // and to the bottom-left of the map that the tracked target is currently in.
            //
            // loadedMaps = [ 3 (4)]
            //              [ X  X ]
            // (between parentheses is the loaded map that the tracked target is currently in)
            //
            // 2) Then, we only need to load the map below (a.k.a. the map on the "bottom-right" of the loaded maps quadrant),
            // and the map to the bottom-left (a.k.a. the map on the "bottom-left" of the loaded maps quadrant) of the map that
            // the tracked target is currently in.
            // The map on the left is already loaded.
            firstMapMatrixIndexToLoad = trackedTargetMapMatrixIndex + landDataMan->mapMatrixWidth;
            secondMapMatrixIndexToLoad = trackedTargetMapMatrixIndex + landDataMan->mapMatrixWidth - 1;

            firstQuadrantToLoad = QUADRANT_BOTTOM_RIGHT;
            secondQuadrantToLoad = QUADRANT_BOTTOM_LEFT;

            if (landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight <= firstMapMatrixIndexToLoad) {
                firstMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            } else if (!LandData_AreMapsInSameLine(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, landDataMan->mapMatrixWidth)) {
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }
        } else if (landDataMan->trackedTargetMapQuadrant == QUADRANT_TOP_RIGHT) {
            // The tracked target is in the top right quadrant of its map, which means that it will end up
            // in the bottom right quadrant.
            //
            // In this configuration, the maps to load are the ones that are below, to the right,
            // and to the bottom-right of the map that the tracked target is currently in.
            //
            // loadedMaps = [(3) 4 ]
            //              [ X  X ]
            // (between parentheses is the loaded map that the tracked target is currently in)
            //
            // 2) Then, we only need to load the map below (a.k.a. the map on the "bottom-left" of the loaded maps quadrant),
            // and the map to the bottom-right (a.k.a. the map on the "bottom-right" of the loaded maps quadrant) of the map that
            // the tracked target is currently in.
            // The map on the right is already loaded.
            firstMapMatrixIndexToLoad = trackedTargetMapMatrixIndex + landDataMan->mapMatrixWidth;
            secondMapMatrixIndexToLoad = trackedTargetMapMatrixIndex + landDataMan->mapMatrixWidth + 1;

            firstQuadrantToLoad = QUADRANT_BOTTOM_LEFT;
            secondQuadrantToLoad = QUADRANT_BOTTOM_RIGHT;

            if (landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight <= firstMapMatrixIndexToLoad) {
                firstMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            } else if (landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight <= secondMapMatrixIndexToLoad || !LandData_AreMapsInSameLine(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, landDataMan->mapMatrixWidth)) {
                secondMapMatrixIndexToLoad = INVALID_MAP_MATRIX_INDEX;
            }
        } else {
            GF_ASSERT(FALSE);
        }

        LandDataManager_QueueLazyLoadMapPair(firstMapMatrixIndexToLoad, secondMapMatrixIndexToLoad, firstQuadrantToLoad, secondQuadrantToLoad, trackedTargetDirection, landDataMan);
        break;

    default:
        GF_ASSERT(FALSE);
    }
}

// Fills the position a loaded chunk draws at, or answers FALSE when the
// chunk doesn't draw this frame. The remaster's prop scan shares this with
// the renderer so a building the horizon cull dropped can't still leave its
// entrance light hanging over the street.
static BOOL LandDataManager_LoadedMapDrawPosition(const LoadedMap *loadedMap, const LandDataManager *landDataMan, VecFx32 *position)
{
    *position = (VecFx32) { 0, 0, 0 };

    // Spiral Tower connects two map heights by warp. The summit has its own
    // turret and ocean. Drawing the harbor facade behind the player here
    // would put the lower city's roof between the camera and the exit.
    if (loadedMap->valid
        && MapMatrix_GetLandDataIDByIndex(loadedMap->mapMatrixIndex, landDataMan->mapMatrix) == MAP_681
        && landDataMan->trackedTargetMapMatrixIndex < landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight
        && MapMatrix_GetMapHeaderIDAtIndex(landDataMan->mapMatrix, landDataMan->trackedTargetMapMatrixIndex) == MAP_HEADER_VERITY_BLUFFS) {
        return FALSE;
    }

    LandDataManager_CalculateRenderingPosition(loadedMap->mapMatrixIndex, landDataMan->mapMatrixWidth, landDataMan->mapMatrix, position);

    position->x += landDataMan->offset.x;
    position->y += landDataMan->offset.y;
    position->z += landDataMan->offset.z;

    {
        fx32 cullZ;
        if (FieldCameraZones_GetHorizonCullZ(&cullZ) && (position->z - FX32_CONST(256.0)) > cullZ) {
            return FALSE;
        }
    }

    return TRUE;
}

// Terrain culling. The loaded ring is much larger than the picture, and
// the CPU decodes every block it draws again each frame, so a block the
// camera and the shadows provably cannot reach is pure waste. Every doubt
// draws: an unverified model, an unfamiliar projection, an ambiguous W,
// or a sun too low to bound. Props keep their own admission test either
// way, and the next draw always sets its own base transform, so skipping
// the terrain draw cannot leak state into them.

struct TerrainCullContext {
    BOOL eligible;
    BOOL shadow;
    double view[4][3];
    double proj[4][4];
    double sun[3];
    double sunRight[3];
    double sunUp[3];
    double shadowCentre[3];
    MtxFx43 rawView;
    MtxFx44 rawProj;
    double shadowPad;
};

static TerrainCullStats sTerrainCullStats;

void LandDataManager_SetTerrainCullingEligible(LandDataManager *landDataMan, BOOL eligible)
{
    landDataMan->terrainCullingEligible = eligible;
}

TerrainCullStats LandDataManager_GetTerrainCullStats(void)
{
    return sTerrainCullStats;
}

static BOOL TerrainCull_ProjectionKnown(const MtxFx44 *p)
{
    BOOL diagonal = p->_01 == 0 && p->_02 == 0 && p->_03 == 0 && p->_10 == 0 && p->_12 == 0
        && p->_13 == 0 && p->_20 == 0 && p->_21 == 0 && p->_00 > 0 && p->_11 > 0 && p->_22 < 0;
    if (!diagonal) {
        return FALSE;
    }
    // MTX_PerspectiveW and MTX_OrthoW at scale 1, which are the only two
    // projections the field camera builds. There is deliberately no far
    // plane test below: the simulator clamps depth rather than rejecting
    // far geometry, so inventing one would change the picture.
    return (p->_23 == -FX32_ONE && p->_30 == 0 && p->_31 == 0 && p->_33 == 0)
        || (p->_23 == 0 && p->_33 == FX32_ONE);
}

static BOOL TerrainCull_OutsideFrustum(const TerrainCullContext *ctx, double points[][3], int count)
{
    int out[4] = { 0, 0, 0, 0 };
    int inFront = 0;
    BOOL sideTestSafe = TRUE;
    for (int i = 0; i < count; i++) {
        double w[4] = { points[i][0], points[i][1], points[i][2], 1.0 };
        double v[4] = { 0.0, 0.0, 0.0, 1.0 };
        double c[4] = { 0.0, 0.0, 0.0, 0.0 };
        for (int j = 0; j < 3; j++) {
            for (int r = 0; r < 4; r++) {
                v[j] += w[r] * ctx->view[r][j];
            }
        }
        for (int j = 0; j < 4; j++) {
            for (int r = 0; r < 4; r++) {
                c[j] += v[r] * ctx->proj[r][j];
            }
        }
        for (int j = 0; j < 4; j++) {
            if (!(c[j] > -1e12 && c[j] < 1e12)) {
                return FALSE;
            }
        }
        if (c[3] > 0.0 && c[2] + c[3] >= 0.0) {
            inFront++;
        }
        // The simulator masks W to 24 bits, so a perspective W near 4,096
        // world units wraps instead of staying honest. Sides only count
        // well inside that, and never for a point behind the camera.
        if (c[3] <= 0.0 || c[3] >= 4000.0) {
            sideTestSafe = FALSE;
        }
        out[0] += c[0] > c[3];
        out[1] += c[0] < -c[3];
        out[2] += c[1] > c[3];
        out[3] += c[1] < -c[3];
    }
    if (inFront == 0) {
        return TRUE;
    }
    return sideTestSafe && (out[0] == count || out[1] == count || out[2] == count || out[3] == count);
}

static void TerrainCull_Corners(const double lo[3], const double hi[3], double points[8][3])
{
    for (int i = 0; i < 8; i++) {
        points[i][0] = (i & 1) ? hi[0] : lo[0];
        points[i][1] = (i & 2) ? hi[1] : lo[1];
        points[i][2] = (i & 4) ? hi[2] : lo[2];
    }
}

static BOOL TerrainCull_ShadowCanReach(const TerrainCullContext *ctx, const double lo[3], const double hi[3])
{
    if (!ctx->shadow) {
        return FALSE;
    }
    double corners[8][3];
    TerrainCull_Corners(lo, hi, corners);

    // The renderer only records a caster whose bounds meet its fixed
    // shadow volume, so a block wholly outside that volume cannot cast
    // however far its shadow would run in principle. The padding covers
    // the renderer's own margin, texel snapping and the filter.
    const double *axes[3] = { ctx->sunRight, ctx->sunUp, ctx->sun };
    double limits[3] = { 640.0 + ctx->shadowPad, 640.0 + ctx->shadowPad, 900.0 + ctx->shadowPad };
    for (int a = 0; a < 3; a++) {
        BOOL below = TRUE, above = TRUE;
        for (int i = 0; i < 8; i++) {
            double d = 0.0;
            for (int j = 0; j < 3; j++) {
                d += (corners[i][j] - ctx->shadowCentre[j]) * axes[a][j];
            }
            below = below && d < -limits[a];
            above = above && d > limits[a];
        }
        if (below || above) {
            return FALSE;
        }
    }

    // The lighting shader gives up outside this same fixed volume, which
    // makes the volume itself the proven receiver bound. Sweeping each
    // caster corner away from the sun to the volume's far depth therefore
    // covers a receiver however deep or transformed it is, with no floor
    // guessed from headers or origins. One separating plane still has to
    // exclude that whole hull, not just its two ends on different planes.
    double points[16][3];
    for (int i = 0; i < 8; i++) {
        memcpy(points[i], corners[i], sizeof(points[i]));
        double depth = 0.0;
        for (int j = 0; j < 3; j++) {
            depth += (corners[i][j] - ctx->shadowCentre[j]) * ctx->sun[j];
        }
        double t = depth + 900.0 + ctx->shadowPad;
        if (t < 0.0) {
            t = 0.0;
        }
        for (int j = 0; j < 3; j++) {
            points[8 + i][j] = corners[i][j] - ctx->sun[j] * t;
        }
    }
    return !TerrainCull_OutsideFrustum(ctx, points, 16);
}

static BOOL TerrainCull_Bounds(LoadedMap *loadedMap)
{
    const NNSG3dResMdl *model = loadedMap->mapRenderObj.resMdl;
    if (loadedMap->boundsCached && loadedMap->boundsMatrixIndex == loadedMap->mapMatrixIndex
        && loadedMap->boundsModel == (const void *)model) {
        return loadedMap->boundsVerified;
    }
    loadedMap->boundsCached = TRUE;
    loadedMap->boundsVerified = FALSE;
    loadedMap->boundsMatrixIndex = loadedMap->mapMatrixIndex;
    loadedMap->boundsModel = (const void *)model;
    memset(&loadedMap->bounds, 0, sizeof(loadedMap->bounds));
    if (model == NULL || loadedMap->mapModelFile == NULL
        || loadedMap->mapRenderObj.anmJnt != NULL || loadedMap->mapRenderObj.anmVis != NULL
        || loadedMap->mapRenderObj.cbFunc != NULL || loadedMap->mapRenderObj.ptrUserSbc != NULL) {
        return FALSE;
    }
    uPtr base = (uPtr)loadedMap->mapModelFile;
    uPtr at = (uPtr)model;
    u32 fileSize = loadedMap->mapModelOutputSize;
    if (at < base || at - base >= fileSize) {
        return FALSE;
    }
    loadedMap->boundsVerified = TerrainBounds_Compute((const u8 *)model, fileSize - (u32)(at - base), &loadedMap->bounds);
    return loadedMap->boundsVerified;
}

static TerrainCullContext TerrainCull_Begin(const LandDataManager *landDataMan)
{
    TerrainCullContext ctx;
    memset(&ctx, 0, sizeof(ctx));
    memset(&sTerrainCullStats, 0, sizeof(sTerrainCullStats));
    const MtxFx43 *view = NNS_G3dGlbGetCameraMtx();
    const MtxFx44 *proj = NNS_G3dGlbGetProjectionMtx();
    if (!landDataMan->terrainCullingEligible || landDataMan->inDistortionWorld
        || view == NULL || proj == NULL || !TerrainCull_ProjectionKnown(proj)) {
        return ctx;
    }
    ctx.eligible = TRUE;
    sTerrainCullStats.eligible = 1;
    ctx.rawView = *view;
    ctx.rawProj = *proj;
    for (int r = 0; r < 4; r++) {
        for (int j = 0; j < 3; j++) {
            ctx.view[r][j] = (double)view->m[r][j] / 4096.0;
        }
        for (int j = 0; j < 4; j++) {
            ctx.proj[r][j] = (double)proj->m[r][j] / 4096.0;
        }
    }

    FxRemasterShadowFrame frame;
    if (!FxRemaster_CurrentShadowFrame(&frame)) {
        return ctx;
    }
    if (!(frame.sunDir[1] > 0.2f)) {
        // A live shadow frame with a sun this low isn't a frame without
        // shadows. When the sweep isn't sure, the whole ring draws.
        ctx.eligible = FALSE;
        sTerrainCullStats.eligible = 0;
        return ctx;
    }
    double sunLength = sqrt((double)frame.sunDir[0] * frame.sunDir[0]
        + (double)frame.sunDir[1] * frame.sunDir[1] + (double)frame.sunDir[2] * frame.sunDir[2]);
    if (!(sunLength > 0.9 && sunLength < 1.1)) {
        // An unbound sun is a doubt, and doubts draw everything.
        ctx.eligible = FALSE;
        sTerrainCullStats.eligible = 0;
        return ctx;
    }
    for (int i = 0; i < 3; i++) {
        ctx.sun[i] = frame.sunDir[i] / sunLength;
    }
    double right[3] = { -ctx.sun[2], 0.0, ctx.sun[0] };
    double rightLength = sqrt(right[0] * right[0] + right[2] * right[2]);
    if (rightLength < 1e-6) {
        ctx.eligible = FALSE;
        sTerrainCullStats.eligible = 0;
        return ctx;
    }
    for (int i = 0; i < 3; i++) {
        ctx.sunRight[i] = right[i] / rightLength;
    }
    ctx.sunUp[0] = ctx.sunRight[1] * ctx.sun[2] - ctx.sunRight[2] * ctx.sun[1];
    ctx.sunUp[1] = ctx.sunRight[2] * ctx.sun[0] - ctx.sunRight[0] * ctx.sun[2];
    ctx.sunUp[2] = ctx.sunRight[0] * ctx.sun[1] - ctx.sunRight[1] * ctx.sun[0];

    double fx = -frame.back[0], fz = -frame.back[2];
    double forward = sqrt(fx * fx + fz * fz);
    if (forward < 1e-6) {
        fx = 0.0; fz = -1.0;
    } else {
        fx /= forward; fz /= forward;
    }
    ctx.shadowCentre[0] = frame.target[0] + fx * 96.0;
    ctx.shadowCentre[1] = frame.target[1];
    ctx.shadowCentre[2] = frame.target[2] + fz * 96.0;
    ctx.shadowPad = 16.0 + frame.penumbraUnits;
    ctx.shadow = TRUE;

    return ctx;
}

static BOOL TerrainCull_DrawTerrain(LoadedMap *loadedMap, const TerrainCullContext *ctx, const VecFx32 *position)
{
    if (!ctx->eligible) {
        return TRUE;
    }
    const MtxFx43 *view = NNS_G3dGlbGetCameraMtx();
    const MtxFx44 *proj = NNS_G3dGlbGetProjectionMtx();
    if (view == NULL || proj == NULL || memcmp(view, &ctx->rawView, sizeof(*view)) != 0
        || memcmp(proj, &ctx->rawProj, sizeof(*proj)) != 0) {
        // The sampled frustum no longer describes this draw.
        return TRUE;
    }
    sTerrainCullStats.considered++;
    if (!TerrainCull_Bounds(loadedMap)) {
        sTerrainCullStats.fallback++;
        sTerrainCullStats.drawn++;
        return TRUE;
    }
    // Four world units cover the header shortfall this parser already
    // removed, fixed-point rounding in both matrix chains, and the
    // simulator's own clipping arithmetic, with plenty left over.
    const double pad = 4.0;
    double origin[3] = { position->x / 4096.0, position->y / 4096.0, position->z / 4096.0 };
    double lo[3], hi[3], casterLo[3], casterHi[3];
    for (int i = 0; i < 3; i++) {
        lo[i] = origin[i] + loadedMap->bounds.lo[i] - pad;
        hi[i] = origin[i] + loadedMap->bounds.hi[i] + pad;
        casterLo[i] = origin[i] + loadedMap->bounds.casterLo[i] - pad - ctx->shadowPad;
        casterHi[i] = origin[i] + loadedMap->bounds.casterHi[i] + pad + ctx->shadowPad;
    }
    double corners[8][3];
    TerrainCull_Corners(lo, hi, corners);
    if (!TerrainCull_OutsideFrustum(ctx, corners, 8)) {
        sTerrainCullStats.drawn++;
        return TRUE;
    }
    if (TerrainCull_ShadowCanReach(ctx, casterLo, casterHi)) {
        sTerrainCullStats.shadowKept++;
        sTerrainCullStats.drawn++;
        return TRUE;
    }
    sTerrainCullStats.culled++;
    return FALSE;
}

static void LandDataManager_RenderLoadedMapPtr(LoadedMap *loadedMap, const LandDataManager *landDataMan, ModelAttributes *const modelAttrs, const TerrainCullContext *cull)
{
    VecFx32 position;

    if (!LandDataManager_LoadedMapDrawPosition(loadedMap, landDataMan, &position)) {
        return;
    }

    if (loadedMap->valid == TRUE && TerrainCull_DrawTerrain(loadedMap, cull, &position)) {
        VecFx32 scale = { FX32_ONE, FX32_ONE, FX32_ONE };
        MtxFx33 rotationMatrix = { FX32_ONE, 0, 0, 0, FX32_ONE, 0, 0, 0, FX32_ONE };

        Easy3D_DrawRenderObj(&loadedMap->mapRenderObj, &position, &rotationMatrix, &scale);
    }

    if (loadedMap->valid == TRUE && loadedMap->mapPropManager != NULL) {
        MapPropManager_Render(&position, landDataMan->areaDataMan, AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan), modelAttrs, loadedMap->mapPropManager);
    }
}


static void LandDataManager_RenderLoadedMap(const u8 index, const LandDataManager *landDataMan, ModelAttributes *const modelAttrs, const TerrainCullContext *cull)
{
    LandDataManager_RenderLoadedMapPtr(landDataMan->loadedMaps[index], landDataMan, modelAttrs, cull);
}

static int LandData_CalculateMapMatrixIndex(const u32 tileIndex, const int mapMatrixWidth, const int mapMatrixWidthTiles)
{
    u32 tileX = tileIndex % mapMatrixWidthTiles;
    u32 tileZ = tileIndex / mapMatrixWidthTiles;
    u32 mapMatrixX = tileX / MAP_TILES_COUNT_X;
    u32 mapMatrixZ = tileZ / MAP_TILES_COUNT_Z;

    return mapMatrixX + mapMatrixZ * mapMatrixWidth;
}

static int LandData_CalculateTileIndex(const int tileX, const int tileZ, const int offsetTileX, const int offsetTileZ, const int mapMatrixWidthTiles)
{
    return (tileX - offsetTileX) + ((tileZ - offsetTileZ) * mapMatrixWidthTiles);
}

static u32 LandData_CalculateMapMatrixIndexU32(const u32 tileIndex, const int mapMatrixWidth, const int mapMatrixWidthTiles)
{
    u32 tileX = tileIndex % mapMatrixWidthTiles;
    u32 tileZ = tileIndex / mapMatrixWidthTiles;
    u32 mapMatrixX = tileX / MAP_TILES_COUNT_X;
    u32 mapMatrixZ = tileZ / MAP_TILES_COUNT_Z;

    return mapMatrixX + mapMatrixZ * mapMatrixWidth;
}

static u8 LandData_GetOppositeQuadrant(const u8 quadrant)
{
    if (quadrant == QUADRANT_TOP_LEFT) {
        return QUADRANT_BOTTOM_RIGHT;
    } else if (quadrant == QUADRANT_TOP_RIGHT) {
        return QUADRANT_BOTTOM_LEFT;
    } else if (quadrant == QUADRANT_BOTTOM_LEFT) {
        return QUADRANT_TOP_RIGHT;
    } else if (quadrant == QUADRANT_BOTTOM_RIGHT) {
        return QUADRANT_TOP_LEFT;
    } else {
        GF_ASSERT(FALSE);
    }

    return QUADRANT_TOP_LEFT;
}

static u32 LandData_CalculateNextTileIndex(const u8 trackedTargetDirection, const int mapMatrixHeight, const int mapMatrixWidthTiles, const int trackedTargetTileIndex)
{
    u32 nextTileIndex;
    int nextTileIndexCandidate;

    switch (trackedTargetDirection) {
    case DIRECTION_EAST:
        nextTileIndexCandidate = (trackedTargetTileIndex % mapMatrixWidthTiles) + 1;

        if (nextTileIndexCandidate >= mapMatrixWidthTiles) {
            return trackedTargetTileIndex;
        }

        nextTileIndex = trackedTargetTileIndex + 1;
        break;

    case DIRECTION_SOUTH:
        nextTileIndexCandidate = trackedTargetTileIndex + mapMatrixWidthTiles;

        if (nextTileIndexCandidate >= mapMatrixHeight * MAP_TILES_COUNT_Z * mapMatrixWidthTiles) {
            return trackedTargetTileIndex;
        }

        nextTileIndex = trackedTargetTileIndex + mapMatrixWidthTiles;
        break;

    case DIRECTION_WEST:
        nextTileIndexCandidate = (trackedTargetTileIndex % mapMatrixWidthTiles) - 1;

        if (nextTileIndexCandidate < 0) {
            return trackedTargetTileIndex;
        }

        nextTileIndex = trackedTargetTileIndex - 1;
        break;

    case DIRECTION_NORTH:
        nextTileIndexCandidate = trackedTargetTileIndex - mapMatrixWidthTiles;

        if (nextTileIndexCandidate < 0) {
            return trackedTargetTileIndex;
        }

        nextTileIndex = trackedTargetTileIndex - mapMatrixWidthTiles;
        break;

    default:
        GF_ASSERT(FALSE);
        return 0;
    }

    return nextTileIndex;
}

static u8 LandData_CalculateNextQuadrant(const u8 direction, const int quadrant)
{
    switch (direction) {
    case DIRECTION_NORTH:
        return QUADRANT_GO_TOP(quadrant);

    case DIRECTION_SOUTH:
        return QUADRANT_GO_BOTTOM(quadrant);

    case DIRECTION_WEST:
        return QUADRANT_GO_LEFT(quadrant);

    case DIRECTION_EAST:
        return QUADRANT_GO_RIGHT(quadrant);
    }
}

static void LandData_CalculateNextOppositeQuadrant(const u8 direction, const int quadrant, u8 *oppositeQuadrant)
{
    u8 nextQuadrant = LandData_CalculateNextQuadrant(direction, quadrant);
    u8 nextOppositeQuadrant;

    if (quadrant < nextQuadrant) {
        if (nextQuadrant - quadrant == 1) {
            // nextQuadrant = QUADRANT_GO_RIGHT(quadrant)
            nextOppositeQuadrant = QUADRANT_GO_LEFT(*oppositeQuadrant);
        } else if (nextQuadrant - quadrant == 2) {
            // nextQuadrant = QUADRANT_GO_BOTTOM(quadrant)
            nextOppositeQuadrant = QUADRANT_GO_TOP(*oppositeQuadrant);
        } else {
            GF_ASSERT(FALSE);
        }
    } else if (quadrant > nextQuadrant) {
        if (quadrant - nextQuadrant == 1) {
            // nextQuadrant = QUADRANT_GO_LEFT(quadrant)
            nextOppositeQuadrant = QUADRANT_GO_RIGHT(*oppositeQuadrant);
        } else if (quadrant - nextQuadrant == 2) {
            // nextQuadrant = QUADRANT_GO_TOP(quadrant)
            nextOppositeQuadrant = QUADRANT_GO_BOTTOM(*oppositeQuadrant);
        } else {
            GF_ASSERT(FALSE);
        }
    } else {
        GF_ASSERT(FALSE);
    }

    (*oppositeQuadrant) = nextOppositeQuadrant;
}

static u8 LandData_GetOppositeDirection(const u8 direction)
{
    switch (direction) {
    case DIRECTION_NORTH:
        return DIRECTION_SOUTH;

    case DIRECTION_SOUTH:
        return DIRECTION_NORTH;

    case DIRECTION_EAST:
        return DIRECTION_WEST;

    case DIRECTION_WEST:
        return DIRECTION_EAST;

    default:
        GF_ASSERT(FALSE);
        return DIRECTION_INVALID;
    }
}

static BOOL LandDataManager_FindCancellableLazyLoaderManager(const u8 trackedTargetDirection, const LandDataManager *landDataMan, u8 *managerIndex)
{
    for (int i = 0; i < MAP_LAZY_LOADER_MANAGER_COUNT; i++) {
        if (landDataMan->mapLazyLoaderMan[i].loading == TRUE && LandData_GetOppositeDirection(trackedTargetDirection) == landDataMan->mapLazyLoaderMan[i].loadDirection) {
            *managerIndex = i;
            return TRUE;
        }
    }

    return FALSE;
}

static BOOL LandDataManager_SetPendingMapsToNextLazyLoaderManager(LandDataManager *landDataMan)
{
    MapLazyLoaderPending *lazyLoaderPending = &landDataMan->lazyLoaderPending;

    if (landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loading != FALSE) {
        GF_ASSERT(FALSE);
    }

    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loading = TRUE;
    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loadDirection = lazyLoaderPending->trackedTargetDirection;

    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loader.mapMatrixIndexes[0] = lazyLoaderPending->mapMatrixIndexes[0];
    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loader.mapMatrixIndexes[1] = lazyLoaderPending->mapMatrixIndexes[1];

    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loader.quadrants[0] = lazyLoaderPending->quadrants[0];
    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loader.quadrants[1] = lazyLoaderPending->quadrants[1];

    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loader.loadSlots[0] = lazyLoaderPending->loadSlots[0];
    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loader.loadSlots[1] = lazyLoaderPending->loadSlots[1];

    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loader.nextIndexToLoad = 0;
    landDataMan->mapLazyLoaderMan[landDataMan->nextLazyLoaderManIndex].loader.available = FALSE;

    return TRUE;
}

static void LandDataManager_QueueLazyLoadPendingMaps(LandDataManager *landDataMan)
{
    MapLazyLoaderPending *lazyLoaderPending = &landDataMan->lazyLoaderPending;

    if (landDataMan->runningLazyLoaderManCount >= MAP_LAZY_LOADER_MANAGER_COUNT) {
        GF_ASSERT(FALSE);
    }

    BOOL res = LandDataManager_SetPendingMapsToNextLazyLoaderManager(landDataMan);
    GF_ASSERT(res == TRUE);

    lazyLoaderPending->loadSlots[0]->mapMatrixIndex = lazyLoaderPending->mapMatrixIndexes[0];
    lazyLoaderPending->loadSlots[1]->mapMatrixIndex = lazyLoaderPending->mapMatrixIndexes[1];

    landDataMan->runningLazyLoaderManCount++;
    landDataMan->nextLazyLoaderManIndex = (landDataMan->nextLazyLoaderManIndex + 1) % MAP_LAZY_LOADER_MANAGER_COUNT;
}

static BOOL LandDataManager_IsActiveLazyLoaderAvailable(const LandDataManager *landDataMan)
{
    return landDataMan->mapLazyLoaderMan[landDataMan->activeLazyLoaderManIndex].loader.available;
}

static void LandDataManager_ResetMapQuadrantsToCancelLazyLoad(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->mapQuadrantsToCancelLazyLoad[i] = FALSE;
    }
}

static void LandDataManager_CancelMapQuadrantsToLazyLoad(const u8 trackedTargetDirection, LandDataManager *landDataMan)
{
    switch (trackedTargetDirection) {
    case DIRECTION_NORTH:
        landDataMan->mapQuadrantsToCancelLazyLoad[QUADRANT_BOTTOM_LEFT] = TRUE;
        landDataMan->mapQuadrantsToCancelLazyLoad[QUADRANT_BOTTOM_RIGHT] = TRUE;

        break;

    case DIRECTION_EAST:
        landDataMan->mapQuadrantsToCancelLazyLoad[QUADRANT_TOP_LEFT] = TRUE;
        landDataMan->mapQuadrantsToCancelLazyLoad[QUADRANT_BOTTOM_LEFT] = TRUE;

        break;

    case DIRECTION_SOUTH:
        landDataMan->mapQuadrantsToCancelLazyLoad[QUADRANT_TOP_LEFT] = TRUE;
        landDataMan->mapQuadrantsToCancelLazyLoad[QUADRANT_TOP_RIGHT] = TRUE;

        break;

    case DIRECTION_WEST:
        landDataMan->mapQuadrantsToCancelLazyLoad[QUADRANT_TOP_RIGHT] = TRUE;
        landDataMan->mapQuadrantsToCancelLazyLoad[QUADRANT_BOTTOM_RIGHT] = TRUE;

        break;
    }
}

static BOOL LandDataManager_IsCoreMapMatrixIndex(const LandDataManager *landDataMan, const int mapMatrixIndex)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        // Only treat a core slot as covering mapMatrixIndex once it has finished loading
        // (valid == TRUE). While a core quadrant is async lazy-loading, extraMaps keeps
        // rendering the already-loaded copy seamlessly instead of flashing black.
        if (landDataMan->loadedMaps[i] != NULL
            && landDataMan->loadedMaps[i]->valid == TRUE
            && landDataMan->loadedMaps[i]->mapMatrixIndex == mapMatrixIndex) {
            return TRUE;
        }
    }

    return FALSE;
}

static void LandDataManager_ResetExtraMap(LoadedMap *loadedMap, LandDataManager *landDataMan)
{
    (void)landDataMan;
    loadedMap->valid = FALSE;
    LoadedMap_ClearTerrainBounds(loadedMap);

    if (loadedMap->bdhc != NULL) {
        BDHC_Reset(loadedMap->bdhc);
    }

    if (loadedMap->mapPropManager != NULL) {
        MapPropManager_Init(loadedMap->mapPropManager);
    }

    loadedMap->mapMatrixIndex = INVALID_MAP_MATRIX_INDEX;
    MI_CpuFillFast(loadedMap->terrainAttributes, INVALID_TERRAIN_ATTRIBUTES, sizeof(u16) * MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z);
}

static void LandDataManager_NewExtraMaps(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        LoadedMap *loadedMap = Heap_Alloc(HEAP_ID_FIELD1, sizeof(LoadedMap));
        memset(loadedMap, 0, sizeof(*loadedMap));
        LoadedMap_ClearTerrainBounds(loadedMap);
        landDataMan->extraMaps[i] = loadedMap;
        loadedMap->valid = FALSE;
#ifdef SDK_PORT
        // Back extra chunk buffers in static BSS so 5x5 streaming does not
        // pressure the 32 MB emulated heap (HEAP_ID_FIELD1).
        loadedMap->mapModelFile = (NNSG3dResFileHeader *)sExtraMapModelFiles[i];
        loadedMap->bdhcFile = sExtraMapBdhcFiles[i];
        MI_CpuClear8(loadedMap->mapModelFile, MAP_MODEL_FILE_SIZE);
        MI_CpuClear8(loadedMap->bdhcFile, BDHC_BUFFER_SIZE);
#else
        // The four static model buffers belong to the DS window; extras own
        // heap buffers (MAP_MODEL_FILE_SIZE / BDHC_BUFFER_SIZE each).
        loadedMap->mapModelFile = Heap_Alloc(HEAP_ID_FIELD1, MAP_MODEL_FILE_SIZE);
        loadedMap->bdhcFile = Heap_Alloc(HEAP_ID_FIELD1, BDHC_BUFFER_SIZE);
#endif
        if (landDataMan->skipMapProps == FALSE) {
            loadedMap->mapPropManager = MapPropManager_New(HEAP_ID_FIELD1);
        } else {
            loadedMap->mapPropManager = NULL;
        }

        loadedMap->bdhc = BDHC_New();
        BDHC_MarkNotLoaded(loadedMap->bdhc);
        loadedMap->mapMatrixIndex = INVALID_MAP_MATRIX_INDEX;
        MI_CpuFillFast(loadedMap->terrainAttributes, INVALID_TERRAIN_ATTRIBUTES, sizeof(u16) * MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z);
    }
}

static void LandDataManager_RefreshExtraMaps(LandDataManager *landDataMan, const int centreMapMatrixIndex, u8 loadBudget)
{
    u8 loadedThisTick = 0;
#ifdef SDK_PORT
    int emptyCells = 0;
    int loadedIndexes[LAND_DATA_EXTRA_MAP_COUNT_LOCAL];
    const char *fxDebug = getenv("SIM_FX_WIDE_DEBUG");
    BOOL trace = fxDebug != NULL && fxDebug[0] == '1';
#endif

    if (landDataMan->extraMaps[0] == NULL || centreMapMatrixIndex == INVALID_MAP_MATRIX_INDEX) {
        return;
    }

    if (centreMapMatrixIndex < 0 || centreMapMatrixIndex >= landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight) {
        return;
    }

    int half = (landDataMan->loadRadius >= 5) ? 2 : 1;
    int maxDist = half * 2;
    // The camera always looks north, so a second row of maps to the south is never seen. Leaving it
    // out keeps its area's pictures out of texture memory, which the people nearby need.
    int south = 1;
    int centreX = centreMapMatrixIndex % landDataMan->mapMatrixWidth;
    int centreZ = centreMapMatrixIndex / landDataMan->mapMatrixWidth;

    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        LoadedMap *loadedMap = landDataMan->extraMaps[i];
        int index = loadedMap->mapMatrixIndex;

        if (index == INVALID_MAP_MATRIX_INDEX) {
            continue;
        }

        int x = index % landDataMan->mapMatrixWidth;
        int z = index / landDataMan->mapMatrixWidth;

        if (x < centreX - half || x > centreX + half || z < centreZ - half || z > centreZ + south || LandDataManager_IsCoreMapMatrixIndex(landDataMan, index)) {
            LandDataManager_ResetExtraMap(loadedMap, landDataMan);
        }
    }

    for (int distance = 0; distance <= maxDist && loadedThisTick < loadBudget; distance++) {
        for (int dz = -half; dz <= south && loadedThisTick < loadBudget; dz++) {
            for (int dx = -half; dx <= half && loadedThisTick < loadBudget; dx++) {
                if (abs(dx) + abs(dz) != distance) {
                    continue;
                }
                int x = centreX + dx;
                int z = centreZ + dz;

                if (x < 0 || x >= landDataMan->mapMatrixWidth || z < 0 || z >= landDataMan->mapMatrixHeight) {
                    continue;
                }

                int mapMatrixIndex = z * landDataMan->mapMatrixWidth + x;

                // An empty cell never claims a slot, so it comes back every
                // tick. Passing it to the loader spent a load credit each
                // time, and two of them near Twinleaf ate the whole budget
                // while real blocks waited for the next midline. Rechecking
                // the matrix value leaves the cell discoverable if the map
                // changes under us.
                if (MapMatrix_GetLandDataIDByIndex(mapMatrixIndex, landDataMan->mapMatrix) == INVALID_LAND_DATA_ID) {
#ifdef SDK_PORT
                    emptyCells++;
#endif
                    continue;
                }

                if (LandDataManager_IsCoreMapMatrixIndex(landDataMan, mapMatrixIndex)) {
                    continue;
                }

                BOOL alreadyLoaded = FALSE;

                for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
                    if (landDataMan->extraMaps[i]->mapMatrixIndex == mapMatrixIndex) {
                        alreadyLoaded = TRUE;
                        break;
                    }
                }

                if (alreadyLoaded) {
                    continue;
                }

                for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
                    if (landDataMan->extraMaps[i]->mapMatrixIndex == INVALID_MAP_MATRIX_INDEX) {
                        u32 coreLoaderCursor = NARC_GetCursor(landDataMan->landDataNARC);
                        LandDataManager_LoadIntoMap(landDataMan->extraMaps[i], mapMatrixIndex, landDataMan->areaDataMan, landDataMan->mapMatrix, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan), landDataMan);
                        NARC_SetCursor(landDataMan->landDataNARC, coreLoaderCursor);
#ifdef SDK_PORT
                        if (trace) {
                            fprintf(stderr, "[fx-wide] extra map loaded: centre=%d index=%d slot=%d\n", centreMapMatrixIndex, mapMatrixIndex, i);
                            loadedIndexes[loadedThisTick] = mapMatrixIndex;
                        }
#endif
                        loadedThisTick++;
                        break;
                    }
                }
            }
        }
    }

#ifdef SDK_PORT
    if (trace && (loadedThisTick > 0 || emptyCells > 0)) {
        int occupied = 0;
        for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
            if (landDataMan->extraMaps[i]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX) {
                occupied++;
            }
        }
        fprintf(stderr, "[fx-wide] refresh centre=%d budget=%d empty=%d loaded=%d occupied=%d indexes=",
            centreMapMatrixIndex, loadBudget, emptyCells, loadedThisTick, occupied);
        for (u8 i = 0; i < loadedThisTick; i++) {
            fprintf(stderr, "%s%d", i ? "," : "", loadedIndexes[i]);
        }
        fprintf(stderr, "\n");
    }
#endif
}

static void LandDataManager_InitAndLoad(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, const int offsetTileX, const int offsetTileZ, const int mapMatrixWidthTiles)
{
    int loadedMapMatrixIndexes[QUADRANT_COUNT];

    LandDataManager_NewLoadedMaps(landDataMan);
    LandData_CalculateLoadedMapMatrixIndexes(landDataMan->inDistortionWorld, trackedTargetTileX, trackedTargetTileZ, offsetTileX, offsetTileZ, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, mapMatrixWidthTiles, loadedMapMatrixIndexes);

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->bdhc = BDHC_New();

        BDHC_MarkNotLoaded(landDataMan->loadedMaps[i]->bdhc);
        LandDataManager_Load(loadedMapMatrixIndexes[i], i, landDataMan->areaDataMan, landDataMan->mapMatrix, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan), landDataMan);
    }

    if (landDataMan->loadRadius >= 3) {
        int centreX = (trackedTargetTileX - offsetTileX) / MAP_TILES_COUNT_X;
        int centreZ = (trackedTargetTileZ - offsetTileZ) / MAP_TILES_COUNT_Z;
        LandDataManager_NewExtraMaps(landDataMan);
        LandDataManager_RefreshExtraMaps(landDataMan, centreZ * landDataMan->mapMatrixWidth + centreX, LAND_DATA_EXTRA_MAP_COUNT_LOCAL);
    }
}

static void LandDataManager_InitAndLoadWithoutAttributes(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, const int offsetTileX, const int offsetTileZ, const int mapMatrixWidthTiles)
{
    int loadedMapMatrixIndexes[QUADRANT_COUNT];

    LandDataManager_NewLoadedMapsWithoutAttributes(landDataMan);
    LandData_CalculateLoadedMapMatrixIndexes(landDataMan->inDistortionWorld, trackedTargetTileX, trackedTargetTileZ, offsetTileX, offsetTileZ, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, mapMatrixWidthTiles, loadedMapMatrixIndexes);

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->bdhc = NULL;
        LandDataManager_LoadWithoutAttributes(loadedMapMatrixIndexes[i], i, landDataMan->areaDataMan, landDataMan->mapMatrix, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan), landDataMan);
    }
}

static void LandDataManager_InitMapLazyLoader(LandDataManager *landDataMan)
{
    landDataMan->activeLazyLoaderManIndex = 0;
    landDataMan->nextLazyLoaderManIndex = 0;
    landDataMan->runningLazyLoaderManCount = 0;

    for (int i = 0; i < MAP_LAZY_LOADER_MANAGER_COUNT; i++) {
        landDataMan->mapLazyLoaderMan[i].loading = FALSE;
        landDataMan->mapLazyLoaderMan[i].loader.available = TRUE;
    }

    LandDataManager_ResetMapQuadrantsToCancelLazyLoad(landDataMan);
}

static void LandDataManager_UpdateTrackedTargetValues(const int trackedTargetTileX, const int trackedTargetTileZ, const int offsetTileX, const int offsetTileZ, LandDataManager *landDataMan)
{
    int fixedTrackedTargetTileX = trackedTargetTileX, fixedTrackedTargetTileZ = trackedTargetTileZ;

    if (landDataMan->inDistortionWorld == TRUE) {
        if (landDataMan->mapMatrixWidth > 1) {
            fixedTrackedTargetTileX = offsetTileX + 31;
        } else {
            fixedTrackedTargetTileX = offsetTileX + 16;
        }

        if (landDataMan->mapMatrixHeight > 1) {
            fixedTrackedTargetTileZ = offsetTileZ + 31;
        } else {
            fixedTrackedTargetTileZ = offsetTileZ + 16;
        }
    }

    landDataMan->trackedTargetTileIndex = LandData_CalculateTileIndex(fixedTrackedTargetTileX, fixedTrackedTargetTileZ, offsetTileX, offsetTileZ, landDataMan->mapMatrixWidthTiles);
    landDataMan->trackedTargetMapQuadrant = LandDataManager_CalculateMapQuadrantOfTile(landDataMan->trackedTargetTileIndex, landDataMan->mapMatrixWidthTiles);
    landDataMan->trackedTargetLoadedMapsQuadrant = LandData_GetOppositeQuadrant(landDataMan->trackedTargetMapQuadrant);
    landDataMan->trackedTargetMapMatrixIndex = LandData_CalculateMapMatrixIndexU32(landDataMan->trackedTargetTileIndex, landDataMan->mapMatrixWidth, landDataMan->mapMatrixWidthTiles);
}

static void LandDataManager_CalculateRenderingPosition(const int mapMatrixIndex, const int mapMatrixWidth, const MapMatrix *mapMatrix, VecFx32 *position)
{
    position->x = (MAP_TILES_COUNT_X / 2) * MAP_OBJECT_TILE_SIZE;
    position->z = (MAP_TILES_COUNT_Z / 2) * MAP_OBJECT_TILE_SIZE;

    if (mapMatrixIndex == INVALID_MAP_MATRIX_INDEX) {
        return;
    }

    u16 mapMatrixX = mapMatrixIndex % mapMatrixWidth;
    u16 mapMatrixZ = mapMatrixIndex / mapMatrixWidth;

    int mapMatrixWidth2 = MapMatrix_GetWidth(mapMatrix);
    u16 mapMatrixID = MapMatrix_GetMatrixID(mapMatrix);
    int altitude = MapMatrix_GetAltitudeAtCoords(mapMatrix, mapMatrixID, mapMatrixX, mapMatrixZ, mapMatrixWidth2);
    position->y = altitude * (MAP_OBJECT_TILE_SIZE / 2);

    position->x += mapMatrixX * MAP_TILES_COUNT_X * MAP_OBJECT_TILE_SIZE;
    position->z += mapMatrixZ * MAP_TILES_COUNT_Z * MAP_OBJECT_TILE_SIZE;
}

LandDataManager *LandDataManager_New(MapMatrix *mapMatrix, AreaDataManager *areaDataMan, MapPropAnimationManager *mapPropAnimMan, const BOOL skipAttributes)
{
    BOOL allocBDHCFiles;

    LandDataManager *landDataMan = Heap_Alloc(HEAP_ID_FIELD1, sizeof(LandDataManager));
    MI_CpuClear8(landDataMan, sizeof(LandDataManager));

    if (skipAttributes == FALSE) {
        landDataMan->mapLoadFns = &sMapLoadFns;
        allocBDHCFiles = TRUE;
    } else if (skipAttributes == TRUE) {
        landDataMan->mapLoadFns = &sMapLoadWithoutAttributesFns;
        allocBDHCFiles = FALSE;
    } else {
        GF_ASSERT(FALSE);
    }

#ifdef SDK_PORT
    landDataMan->loadRadius = SIM_Config_prj_FieldLoadRadius();
#else
    landDataMan->loadRadius = 2;
#endif
    landDataMan->loadedMapBufs = LoadedMapBuffers_New(allocBDHCFiles);
    landDataMan->areaDataMan = areaDataMan;
    landDataMan->mapMatrix = mapMatrix;
    landDataMan->mapMatrixWidth = MapMatrix_GetWidth(mapMatrix);
    landDataMan->mapMatrixHeight = MapMatrix_GetHeight(mapMatrix);
    landDataMan->mapMatrixWidthTiles = landDataMan->mapMatrixWidth * MAP_TILES_COUNT_X;
    landDataMan->mapPropAnimMan = mapPropAnimMan;
    landDataMan->lazyLoaderTrackedTarget.tracking = TRUE;

    LandDataManager_InitMapLazyLoader(landDataMan);

    landDataMan->ending = FALSE;
    landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_IDLE;
    landDataMan->landDataNARC = NARC_ctor(NARC_INDEX_FIELDDATA__LAND_DATA__LAND_DATA, HEAP_ID_FIELD1);
    landDataMan->mapLoadedCb = NULL;

    return landDataMan;
}

void LandDataManager_InitialLoad(LandDataManager *landDataMan, const int playerTileX, const int playerTileZ)
{
    landDataMan->mapLoadFns->initialLoad(landDataMan, playerTileX, playerTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan->mapMatrixWidthTiles);
    LandDataManager_UpdateTrackedTargetValues(playerTileX, playerTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan);
}

void LandDataManager_CheckLazyLoadNextMapPair(const u8 trackedTargetDirection, LandDataManager *landDataMan)
{
    u32 nextTrackedTargetTileIndex = LandData_CalculateNextTileIndex(trackedTargetDirection, landDataMan->mapMatrixHeight, landDataMan->mapMatrixWidthTiles, landDataMan->trackedTargetTileIndex);
    int nextTrackedTargetMapMatrixIndex = LandData_CalculateMapMatrixIndex(nextTrackedTargetTileIndex, landDataMan->mapMatrixWidth, landDataMan->mapMatrixWidthTiles);
    u8 nextTrackedTargetMapQuadrant = LandDataManager_CalculateMapQuadrantOfTile(nextTrackedTargetTileIndex, landDataMan->mapMatrixWidthTiles);

    if (landDataMan->trackedTargetMapMatrixIndex != nextTrackedTargetMapMatrixIndex) {
        // If the tracked target is about to change maps, don't do anything: the tracked target will change
        // quadrant within the same map, and change quadrant within the loaded maps, but the loaded maps
        // themselves are still the expected ones in the expected order.
        return;
    } else if (landDataMan->trackedTargetMapQuadrant != nextTrackedTargetMapQuadrant) {
        // If the tracked target is about to change quadrant within the same map, queue the next map pair to load.
        LandDataManager_QueueLazyLoadNextMapPair(nextTrackedTargetMapMatrixIndex, trackedTargetDirection, landDataMan);
        LandData_CalculateNextOppositeQuadrant(trackedTargetDirection, landDataMan->trackedTargetMapQuadrant, &landDataMan->trackedTargetLoadedMapsQuadrant);
    }
}

void LandDataManager_RenderLoadedMaps(const LandDataManager *landDataMan, ModelAttributes *const modelAttrs)
{
    TerrainCullContext cull = TerrainCull_Begin(landDataMan);

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX) {
            LandDataManager_RenderLoadedMap(i, landDataMan, modelAttrs, &cull);
        }
    }

    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        if (landDataMan->extraMaps[i] != NULL
            && landDataMan->extraMaps[i]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX
            && !LandDataManager_IsCoreMapMatrixIndex(landDataMan, landDataMan->extraMaps[i]->mapMatrixIndex)) {
            LandDataManager_RenderLoadedMapPtr(landDataMan->extraMaps[i], landDataMan, modelAttrs, &cull);
        }
    }
}

static void LandDataManager_VisitLoadedMapProps(const LoadedMap *loadedMap, const LandDataManager *landDataMan, LandDataLoadedPropCallback callback, void *userData)
{
    VecFx32 position;

    if (!loadedMap->valid || loadedMap->mapPropManager == NULL
        || !LandDataManager_LoadedMapDrawPosition(loadedMap, landDataMan, &position)) {
        return;
    }

    for (u8 i = 0; i < loadedMap->mapPropManager->activeCount; i++) {
        const MapProp *prop = &loadedMap->mapPropManager->loadedProps[loadedMap->mapPropManager->activeIndices[i]];
        VecFx32 worldPosition;

        if (prop->hidden) {
            continue;
        }

        // MapPropManager_Render offsets X and Z only; a prop's Y already
        // carries its map's altitude, so mirror that exactly here.
        worldPosition = prop->position;
        worldPosition.x += position.x;
        worldPosition.z += position.z;
        callback(userData, prop->modelID, &worldPosition);
    }
}

void LandDataManager_ForEachLoadedProp(const LandDataManager *landDataMan, LandDataLoadedPropCallback callback, void *userData)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX) {
            LandDataManager_VisitLoadedMapProps(landDataMan->loadedMaps[i], landDataMan, callback, userData);
        }
    }

    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        if (landDataMan->extraMaps[i] != NULL
            && landDataMan->extraMaps[i]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX
            && !LandDataManager_IsCoreMapMatrixIndex(landDataMan, landDataMan->extraMaps[i]->mapMatrixIndex)) {
            LandDataManager_VisitLoadedMapProps(landDataMan->extraMaps[i], landDataMan, callback, userData);
        }
    }
}

void LandData_ObjectPosToTilePos(fx32 objectPositionX, fx32 objectPositionZ, int *tileX, int *tileZ)
{
    *tileX = objectPositionX / MAP_OBJECT_TILE_SIZE;
    *tileZ = objectPositionZ / MAP_OBJECT_TILE_SIZE;
}

void LandDataManager_End(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        if (landDataMan->extraMaps[i] != NULL) {
            landDataMan->extraMaps[i]->valid = FALSE;
            BDHC_Free(landDataMan->extraMaps[i]->bdhc);

            if (landDataMan->extraMaps[i]->mapPropManager != NULL) {
                MapPropManager_Free(landDataMan->extraMaps[i]->mapPropManager);
            }

#ifndef SDK_PORT
            Heap_Free(landDataMan->extraMaps[i]->mapModelFile);
            Heap_Free(landDataMan->extraMaps[i]->bdhcFile);
#endif
            Heap_Free(landDataMan->extraMaps[i]);
            landDataMan->extraMaps[i] = NULL;
        }
    }

    ClearUnusedSystemCache();

    NNS_GfdResetLnkTexVramState();
    NNS_GfdResetLnkPlttVramState();

    for (u8 i = 0; i < MAP_LAZY_LOADER_MANAGER_COUNT; i++) {
        MapLazyLoader_KillTasks(&landDataMan->mapLazyLoaderMan[i].loader);
    }

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->valid = FALSE;

        BDHC_Free(landDataMan->loadedMaps[i]->bdhc);

        if (landDataMan->loadedMaps[i]->mapPropManager != NULL) {
            MapPropManager_Free(landDataMan->loadedMaps[i]->mapPropManager);
        }

        Heap_Free(landDataMan->loadedMaps[i]);
        landDataMan->loadedMaps[i] = NULL;
    }

    landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_GRACEFUL_SHUTDOWN;
    landDataMan->ending = TRUE;
    landDataMan->lazyLoaderTrackedTarget.tracking = FALSE;
}

void LandDataManager_FreeNARCAndLoadedMapBuffers(LandDataManager *landDataMan)
{
    NARC_dtor(landDataMan->landDataNARC);
    LoadedMapBuffers_Free(landDataMan->loadedMapBufs);
    Heap_Free(&landDataMan->loadedMapBufs);
}

BOOL LandDataManager_HasEnded(const LandDataManager *landDataMan)
{
    return landDataMan->ending == TRUE && landDataMan->runningLazyLoaderManCount == 0;
}

void LandDataManager_TrackTarget(VecFx32 const *position, LandDataManager *landDataMan)
{
    landDataMan->lazyLoaderTrackedTarget.prevPosition = *position;
    landDataMan->lazyLoaderTrackedTarget.position = position;
    landDataMan->lazyLoaderTrackedTarget.moving = FALSE;
    landDataMan->lazyLoaderTrackedTarget.higherMovementCoord = NULL;
    landDataMan->lazyLoaderTrackedTarget.lowerMovementCoord = NULL;

    if (landDataMan->mapMatrixWidth == 1 && landDataMan->mapMatrixHeight == 1
        && landDataMan->inDistortionWorld == FALSE
        && landDataMan->runningLazyLoaderManCount == 0) {
        int tileX, tileZ;
        LandData_ObjectPosToTilePos(position->x, position->z, &tileX, &tileZ);
        u8 oldSlot = landDataMan->trackedTargetLoadedMapsQuadrant;
        LandDataManager_UpdateTrackedTargetValues(tileX, tileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan);
        u8 newSlot = landDataMan->trackedTargetLoadedMapsQuadrant;
        if (oldSlot != newSlot && oldSlot < QUADRANT_COUNT && newSlot < QUADRANT_COUNT
            && landDataMan->loadedMaps[oldSlot] != NULL && landDataMan->loadedMaps[newSlot] != NULL
            && landDataMan->loadedMaps[oldSlot]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX
            && landDataMan->loadedMaps[newSlot]->mapMatrixIndex == INVALID_MAP_MATRIX_INDEX) {
            LoadedMap *tmp = landDataMan->loadedMaps[newSlot];
            landDataMan->loadedMaps[newSlot] = landDataMan->loadedMaps[oldSlot];
            landDataMan->loadedMaps[oldSlot] = tmp;
        }
    }
}

void LandDataManager_ForgetTrackedTarget(LandDataManager *landDataMan)
{
    landDataMan->lazyLoaderTrackedTarget.position = NULL;
}

void LandDataManager_GetLoadedMapPropManager(const u8 index, const LandDataManager *landDataMan, MapPropManager **mapPropMan)
{
    *mapPropMan = landDataMan->loadedMaps[index]->mapPropManager;
}

u8 LandDataManager_GetTrackedTargetLoadedMapsQuadrant(const LandDataManager *landDataMan)
{
    return landDataMan->trackedTargetLoadedMapsQuadrant;
}

u8 LandDataManager_CalculateMapQuadrantOfTile(const u32 tileIndex, const int mapMatrixWidthTiles)
{
    u8 mapQuadrant;

    int tileX = tileIndex % MAP_TILES_COUNT_X;
    int tileZ = tileIndex / mapMatrixWidthTiles;
    int tileZMod = tileZ % MAP_TILES_COUNT_Z;

    if (tileX < MAP_TILES_COUNT_X / 2) {
        if (tileZMod < MAP_TILES_COUNT_Z / 2) {
            mapQuadrant = QUADRANT_TOP_LEFT;
        } else {
            mapQuadrant = QUADRANT_BOTTOM_LEFT;
        }
    } else {
        if (tileZMod < MAP_TILES_COUNT_Z / 2) {
            mapQuadrant = QUADRANT_TOP_RIGHT;
        } else {
            mapQuadrant = QUADRANT_BOTTOM_RIGHT;
        }
    }

    return mapQuadrant;
}

u8 LandDataManager_GetRelativeLoadedMapsQuadrant(const int mapMatrixIndex, const u8 unused1, const LandDataManager *landDataMan)
{
    u8 mapMatrixIndexQuadrant;

    if (landDataMan->trackedTargetMapMatrixIndex == mapMatrixIndex) {
        return landDataMan->trackedTargetLoadedMapsQuadrant;
    }

    GF_ASSERT(mapMatrixIndex != INVALID_MAP_MATRIX_INDEX);

    switch (landDataMan->trackedTargetLoadedMapsQuadrant) {
    case QUADRANT_TOP_LEFT:
        if (mapMatrixIndex - landDataMan->trackedTargetMapMatrixIndex == landDataMan->mapMatrixWidth) {
            mapMatrixIndexQuadrant = QUADRANT_GO_BOTTOM(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else if (mapMatrixIndex - landDataMan->trackedTargetMapMatrixIndex == 1 && LandData_AreMapsInSameLine(landDataMan->trackedTargetMapMatrixIndex, mapMatrixIndex, landDataMan->mapMatrixWidth)) {
            mapMatrixIndexQuadrant = QUADRANT_GO_RIGHT(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else if (mapMatrixIndex - landDataMan->trackedTargetMapMatrixIndex == landDataMan->mapMatrixWidth + 1 && !LandData_AreMapsInSameLine(landDataMan->trackedTargetMapMatrixIndex, mapMatrixIndex, landDataMan->mapMatrixWidth)) {
            mapMatrixIndexQuadrant = QUADRANT_GO_BOTTOM_RIGHT(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else {
            mapMatrixIndexQuadrant = QUADRANT_INVALID;
        }

        break;

    case QUADRANT_TOP_RIGHT:
        if (mapMatrixIndex - landDataMan->trackedTargetMapMatrixIndex == landDataMan->mapMatrixWidth) {
            mapMatrixIndexQuadrant = QUADRANT_GO_BOTTOM(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else if (landDataMan->trackedTargetMapMatrixIndex - mapMatrixIndex == 1 && LandData_AreMapsInSameLine(landDataMan->trackedTargetMapMatrixIndex, mapMatrixIndex, landDataMan->mapMatrixWidth)) {
            mapMatrixIndexQuadrant = QUADRANT_GO_LEFT(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else if (mapMatrixIndex - landDataMan->trackedTargetMapMatrixIndex == landDataMan->mapMatrixWidth - 1 && !LandData_AreMapsInSameLine(landDataMan->trackedTargetMapMatrixIndex, mapMatrixIndex, landDataMan->mapMatrixWidth)) {
            mapMatrixIndexQuadrant = QUADRANT_GO_BOTTOM_LEFT(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else {
            mapMatrixIndexQuadrant = QUADRANT_INVALID;
        }

        break;

    case QUADRANT_BOTTOM_LEFT:
        if (landDataMan->trackedTargetMapMatrixIndex - mapMatrixIndex == landDataMan->mapMatrixWidth) {
            mapMatrixIndexQuadrant = QUADRANT_GO_TOP(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else if (landDataMan->trackedTargetMapMatrixIndex - mapMatrixIndex == landDataMan->mapMatrixWidth - 1 && !LandData_AreMapsInSameLine(landDataMan->trackedTargetMapMatrixIndex, mapMatrixIndex, landDataMan->mapMatrixWidth)) {
            mapMatrixIndexQuadrant = QUADRANT_GO_TOP_RIGHT(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else if (mapMatrixIndex - landDataMan->trackedTargetMapMatrixIndex == 1 && LandData_AreMapsInSameLine(landDataMan->trackedTargetMapMatrixIndex, mapMatrixIndex, landDataMan->mapMatrixWidth)) {
            mapMatrixIndexQuadrant = QUADRANT_GO_RIGHT(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else {
            mapMatrixIndexQuadrant = QUADRANT_INVALID;
        }

        break;

    case QUADRANT_BOTTOM_RIGHT:
        if (landDataMan->trackedTargetMapMatrixIndex - mapMatrixIndex == landDataMan->mapMatrixWidth) {
            mapMatrixIndexQuadrant = QUADRANT_GO_TOP(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else if (landDataMan->trackedTargetMapMatrixIndex - mapMatrixIndex == landDataMan->mapMatrixWidth + 1 && !LandData_AreMapsInSameLine(landDataMan->trackedTargetMapMatrixIndex, mapMatrixIndex, landDataMan->mapMatrixWidth)) {
            mapMatrixIndexQuadrant = QUADRANT_GO_TOP_LEFT(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else if (landDataMan->trackedTargetMapMatrixIndex - mapMatrixIndex == 1 && LandData_AreMapsInSameLine(landDataMan->trackedTargetMapMatrixIndex, mapMatrixIndex, landDataMan->mapMatrixWidth)) {
            mapMatrixIndexQuadrant = QUADRANT_GO_LEFT(landDataMan->trackedTargetLoadedMapsQuadrant);
        } else {
            mapMatrixIndexQuadrant = QUADRANT_INVALID;
        }

        break;

    default:
        mapMatrixIndexQuadrant = QUADRANT_INVALID;
    }

    if (mapMatrixIndexQuadrant == QUADRANT_INVALID) {
        for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
            if (landDataMan->extraMaps[i] != NULL && landDataMan->extraMaps[i]->mapMatrixIndex == mapMatrixIndex) {
                return LAND_DATA_FIRST_EXTRA_INDEX + i;
            }
        }
    }

    return mapMatrixIndexQuadrant;
}

int LandDataManager_GetLoadedMapMatrixIndex(const LandDataManager *landDataMan, const u8 loadedMapIndex)
{
    GF_ASSERT(loadedMapIndex < QUADRANT_COUNT);
    return landDataMan->loadedMaps[loadedMapIndex]->mapMatrixIndex;
}

BOOL LandDataManager_GetRelativeLoadedMapsQuadrantOfTile(const LandDataManager *landDataMan, const int tileX, const int tileZ, u8 *result)
{
    int fixedTileX = tileX - landDataMan->offsetTileX;
    int fixedTileZ = tileZ - landDataMan->offsetTileZ;
    u32 mapMatrixX = fixedTileX / MAP_TILES_COUNT_X;
    u32 mapMatrixZ = fixedTileZ / MAP_TILES_COUNT_Z;
    u32 mapMatrixIndex = mapMatrixX + (mapMatrixZ * landDataMan->mapMatrixWidth);

    if (mapMatrixIndex >= landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight) {
        if (CommManager_SetCommError(COMM_ERROR_RESET_SAVEPOINT)) {
            return FALSE;
        }
    }

    GF_ASSERT(mapMatrixIndex < landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight);

    u32 tileIndex = fixedTileX + (fixedTileZ * landDataMan->mapMatrixWidthTiles);
    u8 tileMapQuadrant = LandDataManager_CalculateMapQuadrantOfTile(tileIndex, landDataMan->mapMatrixWidthTiles);
    u32 loadedMapsQuadrant = LandDataManager_GetRelativeLoadedMapsQuadrant(mapMatrixIndex, tileMapQuadrant, landDataMan);

    if (result != NULL) {
        *result = loadedMapsQuadrant;
    }

    if (loadedMapsQuadrant == QUADRANT_INVALID) {
        return FALSE;
    } else {
        return TRUE;
    }
}

const BDHC *LandDataManager_GetLoadedMapBDHC(const LandDataManager *landDataMan, const u8 loadedMapIndex)
{
    if (loadedMapIndex >= LAND_DATA_FIRST_EXTRA_INDEX) {
        GF_ASSERT(loadedMapIndex < LAND_DATA_LOADED_MAP_COUNT);
        return landDataMan->extraMaps[loadedMapIndex - LAND_DATA_FIRST_EXTRA_INDEX]->bdhc;
    }

    return landDataMan->loadedMaps[loadedMapIndex]->bdhc;
}

u16 const *LandDataManager_GetLoadedMapTerrainAttributes(const LandDataManager *landDataMan, const u8 loadedMapIndex)
{
    if (loadedMapIndex >= LAND_DATA_FIRST_EXTRA_INDEX) {
        GF_ASSERT(loadedMapIndex < LAND_DATA_LOADED_MAP_COUNT);
        return landDataMan->extraMaps[loadedMapIndex - LAND_DATA_FIRST_EXTRA_INDEX]->terrainAttributes;
    }

    return landDataMan->loadedMaps[loadedMapIndex]->terrainAttributes;
}

void LandDataManager_SetMapLoadedCallback(LandDataManager *landDataMan, MapLoadedCallback mapLoadedCb, void *cbUserData)
{
    landDataMan->mapLoadedCb = mapLoadedCb;
    landDataMan->mapLoadedCbUserData = cbUserData;
}

// Hides every loaded prop of the hidden model (if any) in a map's prop manager. Called right after
// a map's props are loaded, before the map can be drawn, so a hidden prop never shows for a frame.
static void LandDataManager_HideMapProps(const LandDataManager *landDataMan, MapPropManager *mapPropManager)
{
    if (landDataMan->hiddenMapPropModelID == 0 || mapPropManager == NULL) {
        return;
    }

    for (u8 i = 0; i < MAX_LOADED_MAP_PROPS; i++) {
        MapProp *mapProp = MapPropManager_GetLoadedProp(mapPropManager, i);

        if (mapProp->loaded && MapProp_GetModelID(mapProp) == landDataMan->hiddenMapPropModelID) {
            MapProp_SetHidden(mapProp, TRUE);
        }
    }
}

// Hides all props with the given model ID, in the maps already loaded and in every map loaded
// from now on (initial load and lazy loading as the camera moves), until this manager is freed.
// Pass 0 to show them again. Only one model can be hidden at a time.
void LandDataManager_SetHiddenMapPropModel(LandDataManager *landDataMan, int modelID)
{
    int prevModelID = landDataMan->hiddenMapPropModelID;

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i] == NULL || prevModelID == 0) {
            continue;
        }

        MapPropManager *mapPropManager = landDataMan->loadedMaps[i]->mapPropManager;

        if (mapPropManager == NULL) {
            continue;
        }

        for (u8 j = 0; j < MAX_LOADED_MAP_PROPS; j++) {
            MapProp *mapProp = MapPropManager_GetLoadedProp(mapPropManager, j);

            if (mapProp->loaded && MapProp_GetModelID(mapProp) == prevModelID) {
                MapProp_SetHidden(mapProp, FALSE);
            }
        }
    }

    landDataMan->hiddenMapPropModelID = modelID;

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i] != NULL) {
            LandDataManager_HideMapProps(landDataMan, landDataMan->loadedMaps[i]->mapPropManager);
        }
    }

    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        if (landDataMan->extraMaps[i] != NULL) {
            if (prevModelID != 0 && landDataMan->extraMaps[i]->mapPropManager != NULL) {
                for (u8 j = 0; j < MAX_LOADED_MAP_PROPS; j++) {
                    MapProp *mapProp = MapPropManager_GetLoadedProp(landDataMan->extraMaps[i]->mapPropManager, j);

                    if (mapProp->loaded && MapProp_GetModelID(mapProp) == prevModelID) {
                        MapProp_SetHidden(mapProp, FALSE);
                    }
                }
            }

            LandDataManager_HideMapProps(landDataMan, landDataMan->extraMaps[i]->mapPropManager);
        }
    }
}

// Returns the index in a map chunk's terrain attributes of an override's tile if the tile is in the chunk at
// mapMatrixIndex, or -1 otherwise.
static int LandDataManager_GetTerrainAttributeOverrideTileIndex(const LandDataManager *landDataMan, const TerrainAttributeOverride *override, const int mapMatrixIndex)
{
    int overrideMapMatrixIndex = (override->tileZ / MAP_TILES_COUNT_Z) * landDataMan->mapMatrixWidth + override->tileX / MAP_TILES_COUNT_X;

    if (mapMatrixIndex < 0 || overrideMapMatrixIndex != mapMatrixIndex) {
        return -1;
    }

    return (override->tileZ % MAP_TILES_COUNT_Z) * MAP_TILES_COUNT_X + override->tileX % MAP_TILES_COUNT_X;
}

// Writes the overridden attributes of the tiles in the chunk at mapMatrixIndex into its terrain attributes buffer,
// saving the values they replace. Called right after the buffer is read from the land data, before any collision
// check can see it.
static void LandDataManager_ApplyTerrainAttributeOverrides(LandDataManager *landDataMan, u16 *terrainAttributes, const int mapMatrixIndex)
{
    for (int i = 0; i < landDataMan->terrainAttrOverrideCount; i++) {
        const TerrainAttributeOverride *override = &landDataMan->terrainAttrOverrides[i];
        int tileIndex = LandDataManager_GetTerrainAttributeOverrideTileIndex(landDataMan, override, mapMatrixIndex);

        if (tileIndex >= 0) {
            landDataMan->terrainAttrOverrideOriginals[i] = terrainAttributes[tileIndex];
            terrainAttributes[tileIndex] = override->attributes;
        }
    }
}

// Puts back the values saved by LandDataManager_ApplyTerrainAttributeOverrides.
static void LandDataManager_RevertTerrainAttributeOverrides(LandDataManager *landDataMan, u16 *terrainAttributes, const int mapMatrixIndex)
{
    for (int i = 0; i < landDataMan->terrainAttrOverrideCount; i++) {
        const TerrainAttributeOverride *override = &landDataMan->terrainAttrOverrides[i];
        int tileIndex = LandDataManager_GetTerrainAttributeOverrideTileIndex(landDataMan, override, mapMatrixIndex);

        if (tileIndex >= 0) {
            terrainAttributes[tileIndex] = landDataMan->terrainAttrOverrideOriginals[i];
        }
    }
}

// Overrides the terrain attributes of the given tiles, in the maps already loaded and in every map loaded from now
// on (initial load and lazy loading), until this manager is freed. The previous overrides, if any, are reverted to
// the land data's values first. Pass NULL / 0 to remove all overrides. The array must stay valid while it is set.
void LandDataManager_SetTerrainAttributeOverrides(LandDataManager *landDataMan, const TerrainAttributeOverride *overrides, int count)
{
    GF_ASSERT(count >= 0 && count <= MAX_TERRAIN_ATTRIBUTE_OVERRIDES);

    if (overrides == landDataMan->terrainAttrOverrides && count == landDataMan->terrainAttrOverrideCount) {
        return;
    }

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i] != NULL) {
            LandDataManager_RevertTerrainAttributeOverrides(landDataMan, landDataMan->loadedMaps[i]->terrainAttributes, landDataMan->loadedMaps[i]->mapMatrixIndex);
        }
    }

    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        if (landDataMan->extraMaps[i] != NULL) {
            LandDataManager_RevertTerrainAttributeOverrides(landDataMan, landDataMan->extraMaps[i]->terrainAttributes, landDataMan->extraMaps[i]->mapMatrixIndex);
        }
    }

    landDataMan->terrainAttrOverrides = overrides;
    landDataMan->terrainAttrOverrideCount = overrides != NULL ? count : 0;

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i] != NULL) {
            LandDataManager_ApplyTerrainAttributeOverrides(landDataMan, landDataMan->loadedMaps[i]->terrainAttributes, landDataMan->loadedMaps[i]->mapMatrixIndex);
        }
    }

    for (u8 i = 0; i < LAND_DATA_EXTRA_MAP_COUNT_LOCAL; i++) {
        if (landDataMan->extraMaps[i] != NULL) {
            LandDataManager_ApplyTerrainAttributeOverrides(landDataMan, landDataMan->extraMaps[i]->terrainAttributes, landDataMan->extraMaps[i]->mapMatrixIndex);
        }
    }
}

/*
 * Reads the first word of a map model section to tell a plain NSBMD file from an
 * LZ10 stream, and returns where the whole section must be read to. The first
 * word has already been stored there, so the caller reads the remaining
 * mapModelDataSize - sizeof(u32) bytes right after it.
 *
 * A plain model is read straight into the model buffer. A compressed one is read
 * into the tail of the buffer, so that it ends at the end of the buffer, and
 * LandData_FinishMapModelRead decompresses it in place to the start of the
 * buffer. The build tool only compresses a model if that overlap is safe,
 * and LandData_FinishMapModelRead checks the stream again before trusting
 * a hand-made archive with the decompressor.
 */
static u8 *LandData_BeginMapModelRead(NARC *landDataNARC, const int landDataID, const int mapModelDataSize, void *mapModelFile, BOOL *compressed)
{
    u8 header[4];
    char error[FIELD_DATA_ERROR_SIZE];
    u32 outputSize;

    if (mapModelDataSize < 4) {
        ErrorHandling_ContentError("land_data", landDataID, "map model is too small to say what it is");
        return mapModelFile;
    }

    NARC_ReadFile(landDataNARC, sizeof(header), header);
    if (!FieldData_ValidateMapModelHeader(header, mapModelDataSize, MAP_MODEL_FILE_SIZE, compressed, &outputSize, error, sizeof(error))) {
        ErrorHandling_ContentError("land_data", landDataID, error);
        return mapModelFile;
    }

    u8 *stream = *compressed ? (u8 *)mapModelFile + MAP_MODEL_FILE_SIZE - mapModelDataSize : mapModelFile;
    MI_CpuCopy8(header, stream, sizeof(header));
    return stream;
}

static void LandData_FinishMapModelRead(const int landDataID, const int mapModelDataSize, LoadedMap *loadedMap, const u8 *stream, const BOOL compressed)
{
    char error[FIELD_DATA_ERROR_SIZE];
    u32 outputSize = mapModelDataSize;

    if (compressed) {
        if (!FieldData_ValidateLZ10(stream, mapModelDataSize, MAP_MODEL_FILE_SIZE, error, sizeof(error))) {
            ErrorHandling_ContentError("land_data", landDataID, error);
            return;
        }
        // The decompressed data overwrites the stream, so read its size first.
        outputSize = MI_GetUncompressedSize(stream);
        MI_UncompressLZ8(stream, loadedMap->mapModelFile);
        DC_FlushRange(loadedMap->mapModelFile, outputSize);
    }

    // Plain and expanded models meet the same container check before the
    // binder follows a single offset, and the slot remembers the real span
    // so culling never has to trust the file's own length.
    if (!FieldData_ValidateNsbmd((const u8 *)loadedMap->mapModelFile, outputSize, error, sizeof(error))) {
        ErrorHandling_ContentError("land_data", landDataID, error);
        return;
    }
    loadedMap->mapModelOutputSize = outputSize;
}

static void LandDataManager_KillLoadMapModel(SysTask *sysTask)
{
    MapModelLoaderTaskContext *ctx = SysTask_GetParam(sysTask);
    ctx->killLoadTask = TRUE;
}

static void LandDataManager_LazyLoadMapModelTask(SysTask *sysTask, void *sysTaskParam)
{
    MapModelLoaderTaskContext *ctx = (MapModelLoaderTaskContext *)sysTaskParam;

    if (ctx->killLoadTask == TRUE) {
        ctx->currentSubTask = MAP_MODEL_LOADER_SUBTASK_END_TASK;
    }

    switch (ctx->currentSubTask) {
    case MAP_MODEL_LOADER_SUBTASK_FIRST_FILE_READ: {
        int bytesToRead;

        ctx->mapModelStream = LandData_BeginMapModelRead(ctx->landDataNARC, ctx->landDataID, ctx->mapModelDataSize, ctx->loadedMap->mapModelFile, &ctx->mapModelCompressed);
        ctx->bytesRead = sizeof(u32);

        if (ctx->mapModelDataSize <= MAP_MODEL_LAZY_LOADER_DATA_CHUNK_SIZE) {
            bytesToRead = ctx->mapModelDataSize - ctx->bytesRead;
            ctx->currentSubTask = MAP_MODEL_LOADER_SUBTASK_DECOMPRESS;
        } else {
            bytesToRead = MAP_MODEL_LAZY_LOADER_DATA_CHUNK_SIZE - ctx->bytesRead;
            ctx->currentSubTask = MAP_MODEL_LOADER_SUBTASK_FILE_READ;
        }

        void *buffer = &ctx->mapModelStream[ctx->bytesRead];
        NARC_ReadFile(ctx->landDataNARC, bytesToRead, buffer);
        ctx->bytesRead += bytesToRead;

        break;
    }

    case MAP_MODEL_LOADER_SUBTASK_FILE_READ: {
        BOOL finishedReading;
        int bytesToRead = ctx->mapModelDataSize - ctx->bytesRead;

        if (bytesToRead > MAP_MODEL_LAZY_LOADER_DATA_CHUNK_SIZE) {
            bytesToRead = MAP_MODEL_LAZY_LOADER_DATA_CHUNK_SIZE;
            finishedReading = FALSE;
        } else {
            finishedReading = TRUE;
        }

        void *buffer = &ctx->mapModelStream[ctx->bytesRead];
        NARC_ReadFile(ctx->landDataNARC, bytesToRead, buffer);

        if (finishedReading) {
            ctx->currentSubTask = MAP_MODEL_LOADER_SUBTASK_DECOMPRESS;
        } else {
            ctx->bytesRead += bytesToRead;
        }

        break;
    }

    case MAP_MODEL_LOADER_SUBTASK_DECOMPRESS: {
        LandData_FinishMapModelRead(ctx->landDataID, ctx->mapModelDataSize, ctx->loadedMap, ctx->mapModelStream, ctx->mapModelCompressed);
        ctx->currentSubTask = MAP_MODEL_LOADER_SUBTASK_BIND_TEXTURE;

        break;
    }

    case MAP_MODEL_LOADER_SUBTASK_BIND_TEXTURE: {
#ifdef SDK_PORT
        LandDataManager_BindMapModelTextures(ctx->loadedMap->mapModelFile, ctx->mapTexture, ctx->areaDataMan, ctx->neighborAreaDataID);
#else
        if (ctx->mapTexture != NULL) {
            if (Easy3D_IsTextureUploadedToVRAM(ctx->mapTexture) == TRUE) {
                BOOL textureBound = Easy3D_BindTextureToResource(ctx->loadedMap->mapModelFile, ctx->mapTexture);
            }
        }
#endif

        ctx->currentSubTask = MAP_MODEL_LOADER_SUBTASK_INIT_RENDER_OBJ;

        break;
    }

    case MAP_MODEL_LOADER_SUBTASK_INIT_RENDER_OBJ: {
        NNSG3dResMdlSet *mapModelSet = NNS_G3dGetMdlSet(ctx->loadedMap->mapModelFile);
        NNSG3dResMdl *mapModel;

        GF_ASSERT(mapModelSet->dict.numEntry == 1);

        mapModel = NNS_G3dGetMdlByIdx(mapModelSet, 0);
        GF_ASSERT(mapModel);

        NNS_G3dRenderObjInit(&ctx->loadedMap->mapRenderObj, mapModel);

        ctx->loadedMap->valid = TRUE;
        ctx->currentSubTask = MAP_MODEL_LOADER_SUBTASK_END_TASK;

        break;
    }

    case MAP_MODEL_LOADER_SUBTASK_END_TASK: {
        *ctx->loadTaskRunning = FALSE;
        Heap_Free(sysTaskParam);
        SysTask_Done(sysTask);

        return;
    }
    }
}

#ifdef SDK_PORT
SysTask *LandDataManager_LazyLoadMapModel(NARC *landDataNARC, const int landDataID, const int mapModelDataSize, LoadedMap *loadedMap, NNSG3dResTex *mapTexture, AreaDataManager *areaDataMan, int neighborAreaDataID, BOOL *loadTaskRunning)
#else
SysTask *LandDataManager_LazyLoadMapModel(NARC *landDataNARC, const int landDataID, const int mapModelDataSize, LoadedMap *loadedMap, NNSG3dResTex *mapTexture, BOOL *loadTaskRunning)
#endif
{
    MapModelLoaderTaskContext *ctx = Heap_AllocAtEnd(HEAP_ID_FIELD1, sizeof(MapModelLoaderTaskContext));

    ctx->landDataNARC = landDataNARC;
    ctx->landDataID = landDataID;
    ctx->mapModelDataSize = mapModelDataSize;
    ctx->loadedMap = loadedMap;
    ctx->mapTexture = mapTexture;
#ifdef SDK_PORT
    ctx->areaDataMan = areaDataMan;
    ctx->neighborAreaDataID = neighborAreaDataID;
#endif
    ctx->currentSubTask = MAP_MODEL_LOADER_SUBTASK_FIRST_FILE_READ;
    LoadedMap_ClearTerrainBounds(loadedMap);
    loadedMap->valid = FALSE;
    ctx->loadTaskRunning = loadTaskRunning;
    ctx->killLoadTask = FALSE;
    ctx->bytesRead = 0;
    ctx->mapModelStream = NULL;
    ctx->mapModelCompressed = FALSE;

    return SysTask_Start(LandDataManager_LazyLoadMapModelTask, ctx, 1);
}

#ifdef SDK_PORT
NNSG3dResMdl *LandDataManager_LoadMapModel(NARC *landDataNARC, const int landDataID, const int mapModelFileSize, LoadedMap *loadedMap, NNSG3dResTex *mapTexture, AreaDataManager *areaDataMan, int neighborAreaDataID)
#else
NNSG3dResMdl *LandDataManager_LoadMapModel(NARC *landDataNARC, const int landDataID, const int mapModelFileSize, LoadedMap *loadedMap, NNSG3dResTex *mapTexture)
#endif
{
    LoadedMap_ClearTerrainBounds(loadedMap);
    BOOL compressed;
    u8 *stream = LandData_BeginMapModelRead(landDataNARC, landDataID, mapModelFileSize, loadedMap->mapModelFile, &compressed);

    NARC_ReadFile(landDataNARC, mapModelFileSize - sizeof(u32), stream + sizeof(u32));
    LandData_FinishMapModelRead(landDataID, mapModelFileSize, loadedMap, stream, compressed);

#ifdef SDK_PORT
    LandDataManager_BindMapModelTextures(loadedMap->mapModelFile, mapTexture, areaDataMan, neighborAreaDataID);
#else
    if (mapTexture != NULL) {
        if (Easy3D_IsTextureUploadedToVRAM(mapTexture) == TRUE) {
            BOOL textureBound = Easy3D_BindTextureToResource(loadedMap->mapModelFile, mapTexture);
            GF_ASSERT(textureBound);
        }
    }
#endif

    NNSG3dResMdlSet *mapResMdlSet = NNS_G3dGetMdlSet(loadedMap->mapModelFile);

    GF_ASSERT(mapResMdlSet->dict.numEntry == 1);
    NNSG3dResMdl *mapModel = NNS_G3dGetMdlByIdx(NNS_G3dGetMdlSet(loadedMap->mapModelFile), 0);

    GF_ASSERT(mapModel);
    NNS_G3dRenderObjInit(&loadedMap->mapRenderObj, mapModel);

    return mapModel;
}

NARC *LandDataManager_GetLandDataNARC(LandDataManager *landDataMan)
{
    return landDataMan->landDataNARC;
}

LandDataManager *LandDataManager_DistortionWorldNew(MapMatrix *mapMatrix, AreaDataManager *areaDataMan, NARC *landDataNARC)
{
    LandDataManager *landDataMan = Heap_Alloc(HEAP_ID_FIELD1, sizeof(LandDataManager));
    MI_CpuClear8(landDataMan, sizeof(LandDataManager));

    landDataMan->loadedMapBufs = LoadedMapBuffers_NewWithHeapMapModelFiles(FALSE);
    landDataMan->areaDataMan = areaDataMan;
    landDataMan->mapMatrix = mapMatrix;

    if (mapMatrix != NULL) {
        landDataMan->mapMatrixWidth = MapMatrix_GetWidth(mapMatrix);
        landDataMan->mapMatrixHeight = MapMatrix_GetHeight(mapMatrix);
        landDataMan->mapMatrixWidthTiles = landDataMan->mapMatrixWidth * MAP_TILES_COUNT_X;
    }

    landDataMan->lazyLoaderTrackedTarget.tracking = FALSE;
    LandDataManager_InitMapLazyLoader(landDataMan);
    landDataMan->ending = FALSE;
    landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_IDLE;
    landDataMan->landDataNARC = landDataNARC;

    if (landDataNARC == NULL) {
        landDataMan->landDataNARC = NARC_ctor(NARC_INDEX_FIELDDATA__LAND_DATA__LAND_DATA, HEAP_ID_FIELD1);
    }

    return landDataMan;
}

void LandDataManager_DistortionWorldInit(LandDataManager *landDataMan, MapMatrix *mapMatrix, AreaDataManager *areaDataMan, NARC *landDataNARC)
{
    landDataMan->areaDataMan = areaDataMan;
    landDataMan->mapMatrix = mapMatrix;
    landDataMan->mapMatrixWidth = MapMatrix_GetWidth(mapMatrix);
    landDataMan->mapMatrixHeight = MapMatrix_GetHeight(mapMatrix);
    landDataMan->mapMatrixWidthTiles = landDataMan->mapMatrixWidth * MAP_TILES_COUNT_X;
    landDataMan->lazyLoaderTrackedTarget.tracking = FALSE;

    LandDataManager_InitMapLazyLoader(landDataMan);

    landDataMan->ending = FALSE;
    landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_IDLE;
    landDataMan->landDataNARC = landDataNARC;

    if (landDataNARC == NULL) {
        landDataMan->landDataNARC = NARC_ctor(NARC_INDEX_FIELDDATA__LAND_DATA__LAND_DATA, HEAP_ID_FIELD1);
    }
}

void LandDataManager_DistortionWorldEnd(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->valid = FALSE;

        if (landDataMan->loadedMaps[i]->mapPropManager != NULL) {
            MapPropManager_Free(landDataMan->loadedMaps[i]->mapPropManager);
        }

        Heap_Free(landDataMan->loadedMaps[i]);
        landDataMan->loadedMaps[i] = NULL;
    }

    landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_GRACEFUL_SHUTDOWN;
    landDataMan->ending = TRUE;
    landDataMan->lazyLoaderTrackedTarget.tracking = FALSE;
}

void LandDataManager_DistortionWorldInitLoadedMapPropManagers(LandDataManager *landDataMan)
{
    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i]->mapPropManager != NULL) {
            MapPropManager_Init(landDataMan->loadedMaps[i]->mapPropManager);
        }
    }
}

void LandDataManager_DistortionWorldFreeLoadedMapBuffers(LandDataManager *landDataMan)
{
    LoadedMapBuffers_Free(landDataMan->loadedMapBufs);
    Heap_Free(&landDataMan->loadedMapBufs);
}

void LandDataManager_DistortionWorldInitialLoad(LandDataManager *landDataMan, const int playerTileX, const int playerTileZ)
{
    LandDataManager_DistortionWorldInitAndLoad(landDataMan, playerTileX, playerTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan->mapMatrixWidthTiles);
    LandDataManager_UpdateTrackedTargetValues(playerTileX, playerTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan);
}

static void LandDataManager_DistortionWorldInitAndLoad(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, const int unused3, const int unused4, const int mapMatrixWidthTiles)
{
    int loadedMapMatrixIndexes[QUADRANT_COUNT];

    LandDataManager_NewLoadedMapsWithoutAttributes(landDataMan);
    LandData_CalculateLoadedMapMatrixIndexes(landDataMan->inDistortionWorld, trackedTargetTileX, trackedTargetTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, mapMatrixWidthTiles, loadedMapMatrixIndexes);

    for (u8 i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->bdhc = NULL;
        LandDataManager_DistortionWorldLoad(loadedMapMatrixIndexes[i], i, landDataMan->areaDataMan, landDataMan->mapMatrix, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan), landDataMan);
    }
}

void LandDataManager_DistortionWorldInitLoadedMaps(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, int *loadedMapMatrixIndexes)
{
    LandDataManager_InitLoadedMapsWithoutAttributes(landDataMan);
    LandData_CalculateLoadedMapMatrixIndexes(landDataMan->inDistortionWorld, trackedTargetTileX, trackedTargetTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, landDataMan->mapMatrixWidthTiles, loadedMapMatrixIndexes);

    for (int i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->valid = FALSE;
    }
}

void LandDataManager_DistortionWorldLoadAndInvalidate(LandDataManager *landDataMan, int loadedMapIndex, int mapMatrixIndex)
{
    landDataMan->loadedMaps[loadedMapIndex]->bdhc = NULL;
    LandDataManager_DistortionWorldLoad(mapMatrixIndex, loadedMapIndex, landDataMan->areaDataMan, landDataMan->mapMatrix, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan), landDataMan);
    landDataMan->loadedMaps[loadedMapIndex]->valid = FALSE;
}

static void LandDataManager_DistortionWorldLoad(const int mapMatrixIndex, const u8 loadedMapIndex, const AreaDataManager *areaDataMan, const MapMatrix *mapMatrix, const int mapMatrixWidth, const int mapMatrixHeight, const BOOL isOutdoorsLighting, LandDataManager *landDataMan)
{
    LAND_DATA_LOADER_ASSERT_MAP_MATRIX_INDEX(mapMatrixIndex, mapMatrixWidth, mapMatrixHeight);

    int landDataID = MapMatrix_GetLandDataIDByIndex(mapMatrixIndex, mapMatrix);
    LAND_DATA_LOADER_ASSERT_LAND_DATA_ID(landDataID);

    LandDataHeader landDataHeader;
    LandDataHeader_Load(landDataMan->landDataNARC, landDataID, &landDataHeader);

    int bytesToSkip = TERRAIN_ATTRIBUTES_SIZE + landDataHeader.mapPropsSize;
    NARC_Seek(landDataMan->landDataNARC, bytesToSkip);

    // A compressed model is read into the tail of the buffer, so flush all of it.
    DC_FlushRange(landDataMan->loadedMaps[loadedMapIndex]->mapModelFile, MAP_MODEL_FILE_SIZE);
#ifdef SDK_PORT
    NNSG3dResMdl *mapModel = LandDataManager_LoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, landDataMan->loadedMaps[loadedMapIndex], AreaDataManager_GetMapTexture(areaDataMan), NULL, -1);
#else
    NNSG3dResMdl *mapModel = LandDataManager_LoadMapModel(landDataMan->landDataNARC, landDataID, landDataHeader.mapModelSize, landDataMan->loadedMaps[loadedMapIndex], AreaDataManager_GetMapTexture(areaDataMan));
#endif

    if (isOutdoorsLighting == TRUE) {
        AreaLight_UseGlobalModelAttributes(mapModel);
    }

    landDataMan->loadedMaps[loadedMapIndex]->valid = TRUE;
    landDataMan->loadedMaps[loadedMapIndex]->mapMatrixIndex = mapMatrixIndex;
}

void LandDataManager_DistortionWorldRenderInactiveFloor(const LandDataManager *landDataMan, const ModelAttributes *modelAttrs)
{
    for (int i = 0; i < QUADRANT_COUNT; i++) {
        if (landDataMan->loadedMaps[i]->mapMatrixIndex != INVALID_MAP_MATRIX_INDEX) {
            LandDataManager_DistortionWorldRenderNextFloorMap(i, landDataMan, modelAttrs);
        }
    }
}

static void LandDataManager_DistortionWorldRenderNextFloorMap(const u8 index, const LandDataManager *landDataMan, const ModelAttributes *modelAttrs)
{
    VecFx32 position = { 0, 0, 0 };
    VecFx32 scale = { FX32_ONE, FX32_ONE, FX32_ONE };
    MtxFx33 rotationMatrix = { FX32_ONE, 0, 0, 0, FX32_ONE, 0, 0, 0, FX32_ONE };

    LandDataManager_CalculateRenderingPosition(landDataMan->loadedMaps[index]->mapMatrixIndex, landDataMan->mapMatrixWidth, landDataMan->mapMatrix, &position);

    position.x += landDataMan->offset.x;
    position.y += landDataMan->offset.y;
    position.z += landDataMan->offset.z;

    if (landDataMan->loadedMaps[index]->valid == TRUE) {
        Easy3D_DrawRenderObj(&landDataMan->loadedMaps[index]->mapRenderObj, &position, &rotationMatrix, &scale);
    }
}

void LandDataManager_DistortionWorldEndWithoutFreeing(LandDataManager *landDataMan)
{
    int i;

    for (i = 0; i < MAP_LAZY_LOADER_MANAGER_COUNT; i++) {
        MapLazyLoader_KillTasks(&landDataMan->mapLazyLoaderMan[i].loader);
    }

    for (i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->valid = FALSE;
    }

    landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_GRACEFUL_SHUTDOWN;
    landDataMan->ending = TRUE;
    landDataMan->lazyLoaderTrackedTarget.tracking = FALSE;

    for (i = 0; i < QUADRANT_COUNT; i++) {
        MI_CpuFillFast(landDataMan->loadedMaps[i]->terrainAttributes, INVALID_TERRAIN_ATTRIBUTES, sizeof(u16) * MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z);
    }
}

void LandDataManager_DistortionWorldPrepareNextFloor(MapMatrix *mapMatrix, AreaDataManager *areaDataMan, LandDataManager *src, LandDataManager *dest, const int trackedTargetTileX, const int trackedTargetTileZ)
{
    int i;
    int mapMatrixIndexes[QUADRANT_COUNT];

    LoadedMapBuffers_SwapMapModelData(src->loadedMapBufs, dest->loadedMapBufs);
    MapMatrix_Copy(mapMatrix, dest->mapMatrix);

    for (i = 0; i < MAP_LAZY_LOADER_MANAGER_COUNT; i++) {
        dest->mapLazyLoaderMan[i] = src->mapLazyLoaderMan[i];
    }

    for (i = 0; i < QUADRANT_COUNT; i++) {
        dest->mapQuadrantsToCancelLazyLoad[i] = src->mapQuadrantsToCancelLazyLoad[i];
    }

    dest->runningLazyLoaderManCount = src->runningLazyLoaderManCount;
    dest->nextLazyLoaderManIndex = src->nextLazyLoaderManIndex;
    dest->activeLazyLoaderManIndex = src->activeLazyLoaderManIndex;
    dest->trackedTargetMapMatrixIndex = src->trackedTargetMapMatrixIndex;
    dest->trackedTargetTileIndex = src->trackedTargetTileIndex;
    dest->trackedTargetLoadedMapsQuadrant = src->trackedTargetLoadedMapsQuadrant;
    dest->trackedTargetMapQuadrant = src->trackedTargetMapQuadrant;

    for (i = 0; i < QUADRANT_COUNT; i++) {
        LoadedMap_ClearTerrainBounds(dest->loadedMaps[i]);
        dest->loadedMaps[i]->mapRenderObj = src->loadedMaps[i]->mapRenderObj;
        dest->loadedMaps[i]->mapModelFile = src->loadedMaps[i]->mapModelFile;
        dest->loadedMaps[i]->mapModelOutputSize = src->loadedMaps[i]->mapModelOutputSize;
        dest->loadedMaps[i]->valid = src->loadedMaps[i]->valid;
        dest->loadedMaps[i]->mapMatrixIndex = src->loadedMaps[i]->mapMatrixIndex;
    }

    dest->areaDataMan = areaDataMan;
    dest->mapMatrixWidth = src->mapMatrixWidth;
    dest->mapMatrixHeight = src->mapMatrixHeight;
    dest->mapMatrixWidthTiles = src->mapMatrixWidth * MAP_TILES_COUNT_X;
    dest->lazyLoaderTrackedTarget = src->lazyLoaderTrackedTarget;
    dest->inDistortionWorld = src->inDistortionWorld;
    dest->offsetTileX = src->offsetTileX;
    dest->offsetAltitude = src->offsetAltitude;
    dest->offsetTileZ = src->offsetTileZ;
    dest->offset = src->offset;

    LandDataManager_UpdateTrackedTargetValues(trackedTargetTileX, trackedTargetTileZ, dest->offsetTileX, dest->offsetTileZ, dest);

    dest->ending = FALSE;
    dest->lazyLoaderSubTask = src->lazyLoaderSubTask;

    for (i = 0; i < QUADRANT_COUNT; i++) {
        mapMatrixIndexes[i] = dest->loadedMaps[i]->mapMatrixIndex;
        BDHC_MarkNotLoaded(dest->loadedMaps[i]->bdhc);
    }

    for (i = 0; i < QUADRANT_COUNT; i++) {
        LandDataManager_LoadWithoutModel(mapMatrixIndexes[i], i, dest->areaDataMan, dest->mapMatrix, dest->mapMatrixWidth, dest->mapMatrixHeight, AreaDataManager_IsOutdoorsLighting(dest->areaDataMan), dest);
    }
}

void LandDataManager_DistortionWorldPreparePreviousFloor(LandDataManager *dest, LandDataManager *src)
{
    int i;

    LoadedMapBuffers_SwapMapModelData(src->loadedMapBufs, dest->loadedMapBufs);
    MapMatrix_Copy(src->mapMatrix, dest->mapMatrix);

    for (i = 0; i < MAP_LAZY_LOADER_MANAGER_COUNT; i++) {
        dest->mapLazyLoaderMan[i] = src->mapLazyLoaderMan[i];
    }

    for (i = 0; i < QUADRANT_COUNT; i++) {
        dest->mapQuadrantsToCancelLazyLoad[i] = src->mapQuadrantsToCancelLazyLoad[i];
    }

    dest->runningLazyLoaderManCount = src->runningLazyLoaderManCount;
    dest->nextLazyLoaderManIndex = src->nextLazyLoaderManIndex;
    dest->activeLazyLoaderManIndex = src->activeLazyLoaderManIndex;
    dest->trackedTargetMapMatrixIndex = src->trackedTargetMapMatrixIndex;
    dest->trackedTargetTileIndex = src->trackedTargetTileIndex;
    dest->trackedTargetLoadedMapsQuadrant = src->trackedTargetLoadedMapsQuadrant;
    dest->trackedTargetMapQuadrant = src->trackedTargetMapQuadrant;

    for (i = 0; i < QUADRANT_COUNT; i++) {
        LoadedMap_ClearTerrainBounds(dest->loadedMaps[i]);
        dest->loadedMaps[i]->mapRenderObj = src->loadedMaps[i]->mapRenderObj;
        dest->loadedMaps[i]->mapModelFile = src->loadedMaps[i]->mapModelFile;
        dest->loadedMaps[i]->mapModelOutputSize = src->loadedMaps[i]->mapModelOutputSize;
        dest->loadedMaps[i]->valid = src->loadedMaps[i]->valid;
        dest->loadedMaps[i]->mapMatrixIndex = src->loadedMaps[i]->mapMatrixIndex;
    }

    dest->areaDataMan = src->areaDataMan;
    dest->mapMatrixWidth = src->mapMatrixWidth;
    dest->mapMatrixHeight = src->mapMatrixHeight;
    dest->mapMatrixWidthTiles = src->mapMatrixWidth * MAP_TILES_COUNT_X;
    dest->lazyLoaderTrackedTarget = src->lazyLoaderTrackedTarget;
    dest->inDistortionWorld = src->inDistortionWorld;
    dest->offsetTileX = src->offsetTileX;
    dest->offsetAltitude = src->offsetAltitude;
    dest->offsetTileZ = src->offsetTileZ;
    dest->offset = src->offset;
    dest->ending = FALSE;
    dest->lazyLoaderSubTask = src->lazyLoaderSubTask;
}

void LandDataManager_DistortionWorldTick(FieldSystem *fieldSystem, LandDataManager *landDataMan)
{
    MapLazyLoader *activeLazyLoader = &landDataMan->mapLazyLoaderMan[landDataMan->activeLazyLoaderManIndex].loader;
    MapLazyLoaderTrackedTarget *trackedTarget = &landDataMan->lazyLoaderTrackedTarget;

    if (landDataMan->inDistortionWorld == FALSE && trackedTarget->tracking == TRUE) {
        if (trackedTarget->moving) {
            GF_ASSERT(*trackedTarget->lowerMovementCoord <= *trackedTarget->higherMovementCoord);

            if (*trackedTarget->higherMovementCoord - *trackedTarget->lowerMovementCoord >= MAP_OBJECT_TILE_SIZE) {
                int trackedTargetTileX, trackedTargetTileZ;

#ifdef SDK_PORT
                // A script can put the player down on a tile that differs both ways. That
                // counts as two moves, east or west first, so each loads its own maps.
                if (trackedTarget->movingDirection == DIRECTION_WEST || trackedTarget->movingDirection == DIRECTION_EAST) {
                    trackedTarget->prevPosition.x = trackedTarget->position->x;
                    trackedTarget->prevPosition.y = trackedTarget->position->y;
                } else {
                    trackedTarget->prevPosition = *trackedTarget->position;
                }

                LandData_ObjectPosToTilePos(trackedTarget->prevPosition.x, trackedTarget->prevPosition.z, &trackedTargetTileX, &trackedTargetTileZ);
                LandDataManager_UpdateTrackedTargetValues(trackedTargetTileX, trackedTargetTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan);
#else
                LandData_ObjectPosToTilePos(trackedTarget->position->x, trackedTarget->position->z, &trackedTargetTileX, &trackedTargetTileZ);
                LandDataManager_UpdateTrackedTargetValues(trackedTargetTileX, trackedTargetTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan);

                trackedTarget->prevPosition = *trackedTarget->position;
#endif

                if (trackedTarget->prevPosition.z % (MAP_OBJECT_TILE_SIZE / 2) != 0) {
                    if (CommManager_SetCommError(COMM_ERROR_RESET_SAVEPOINT)) {
                        return;
                    }
                }

                GF_ASSERT(trackedTarget->prevPosition.z % (MAP_OBJECT_TILE_SIZE / 2) == 0);

                trackedTarget->moving = FALSE;
                trackedTarget->higherMovementCoord = NULL;
                trackedTarget->lowerMovementCoord = NULL;
            }
        } else {
#ifndef SDK_PORT
            if (trackedTarget->prevPosition.x != trackedTarget->position->x && trackedTarget->prevPosition.z != trackedTarget->position->z) {
                GF_ASSERT(FALSE);
            } else
#endif
            if (trackedTarget->prevPosition.x != trackedTarget->position->x || trackedTarget->prevPosition.z != trackedTarget->position->z) {
                trackedTarget->moving = TRUE;

                if (trackedTarget->prevPosition.x != trackedTarget->position->x) {
                    if (trackedTarget->prevPosition.x > trackedTarget->position->x) {
                        trackedTarget->higherMovementCoord = &trackedTarget->prevPosition.x;
                        trackedTarget->lowerMovementCoord = &trackedTarget->position->x;
                        trackedTarget->movingDirection = DIRECTION_WEST;
                    } else {
                        trackedTarget->higherMovementCoord = &trackedTarget->position->x;
                        trackedTarget->lowerMovementCoord = &trackedTarget->prevPosition.x;
                        trackedTarget->movingDirection = DIRECTION_EAST;
                    }

                    if (trackedTarget->prevPosition.x % (MAP_OBJECT_TILE_SIZE / 2) != 0) {
                        if (CommManager_SetCommError(COMM_ERROR_RESET_SAVEPOINT)) {
                            return;
                        }
                    }

                    GF_ASSERT(trackedTarget->prevPosition.x % (MAP_OBJECT_TILE_SIZE / 2) == 0);
                } else {
                    if (landDataMan->lazyLoaderTrackedTarget.prevPosition.z > landDataMan->lazyLoaderTrackedTarget.position->z) {
                        trackedTarget->higherMovementCoord = &trackedTarget->prevPosition.z;
                        trackedTarget->lowerMovementCoord = &trackedTarget->position->z;
                        trackedTarget->movingDirection = DIRECTION_NORTH;
                    } else {
                        trackedTarget->higherMovementCoord = &trackedTarget->position->z;
                        trackedTarget->lowerMovementCoord = &trackedTarget->prevPosition.z;
                        trackedTarget->movingDirection = DIRECTION_SOUTH;
                    }

                    if (trackedTarget->prevPosition.z % (MAP_OBJECT_TILE_SIZE / 2) != 0) {
                        if (CommManager_SetCommError(COMM_ERROR_RESET_SAVEPOINT)) {
                            return;
                        }
                    }

                    GF_ASSERT(trackedTarget->prevPosition.z % (MAP_OBJECT_TILE_SIZE / 2) == 0);
                }

                LandDataManager_CheckLazyLoadNextMapPair(trackedTarget->movingDirection, landDataMan);
            }
        }
    }

    switch (landDataMan->lazyLoaderSubTask) {
    case LAZY_LOADER_SUBTASK_LOAD_MAP:
        if (landDataMan->mapQuadrantsToCancelLazyLoad[activeLazyLoader->quadrants[activeLazyLoader->nextIndexToLoad]] != TRUE) {
            LandDataManager_LazyLoadWithoutAttributesAndProps(activeLazyLoader->nextIndexToLoad, landDataMan->areaDataMan, landDataMan->mapMatrix, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, landDataMan, activeLazyLoader);
        }

        activeLazyLoader->nextIndexToLoad++;
        landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_FINISH_MAP_LOAD;

        break;

    case LAZY_LOADER_SUBTASK_FINISH_MAP_LOAD:
        if (landDataMan->mapQuadrantsToCancelLazyLoad[activeLazyLoader->quadrants[activeLazyLoader->nextIndexToLoad - 1]] == TRUE) {
            MapLazyLoader_KillTasks(activeLazyLoader);
            landDataMan->mapQuadrantsToCancelLazyLoad[activeLazyLoader->quadrants[activeLazyLoader->nextIndexToLoad - 1]] = FALSE;
        }

        if (activeLazyLoader->nextIndexToLoad <= MAP_LAZY_LOADER_SLOT_COUNT && LandDataManager_LazyLoadFinished(&activeLazyLoader->mapLoadTasksState) == TRUE) {
            if (activeLazyLoader->nextIndexToLoad >= MAP_LAZY_LOADER_SLOT_COUNT) {
                activeLazyLoader->available = TRUE;
            } else {
                landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_LOAD_MAP;
            }

            if (activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->valid == TRUE) {
                NNSG3dResMdlSet *mapModelSet = NNS_G3dGetMdlSet(activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->mapModelFile);
                NNSG3dResMdl *mapModel = NNS_G3dGetMdlByIdx(mapModelSet, 0);

                if (AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan) == TRUE) {
                    AreaLight_UseGlobalModelAttributes(mapModel);
                }
            }

            if (landDataMan->mapLoadedCb != NULL) {
                const int loadedMapMatrixIndex = activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->mapMatrixIndex;

                if (0 <= loadedMapMatrixIndex && loadedMapMatrixIndex < landDataMan->mapMatrixWidth * landDataMan->mapMatrixHeight) {
                    landDataMan->mapLoadedCb(landDataMan->mapLoadedCbUserData, activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->mapMatrixIndex, activeLazyLoader->loadSlots[activeLazyLoader->nextIndexToLoad - 1]->mapPropManager);
                }
            }
        }

        break;

    case LAZY_LOADER_SUBTASK_IDLE:
        break;

    case LAZY_LOADER_SUBTASK_GRACEFUL_SHUTDOWN:
        if (LandDataManager_LazyLoadFinished(&activeLazyLoader->mapLoadTasksState) == TRUE) {
            landDataMan->runningLazyLoaderManCount = 0;
        }

        break;
    }

    if (landDataMan->runningLazyLoaderManCount == 0) {
        landDataMan->activeLazyLoaderManIndex = 0;
        landDataMan->nextLazyLoaderManIndex = 0;
        landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_IDLE;
        return;
    }

    if (LandDataManager_IsActiveLazyLoaderAvailable(landDataMan) == TRUE) {
        landDataMan->mapLazyLoaderMan[landDataMan->activeLazyLoaderManIndex].loading = FALSE;

        LandDataManager_ResetMapQuadrantsToCancelLazyLoad(landDataMan);

        landDataMan->runningLazyLoaderManCount--;
        landDataMan->activeLazyLoaderManIndex = (landDataMan->activeLazyLoaderManIndex + 1) % MAP_LAZY_LOADER_MANAGER_COUNT;

        if (landDataMan->runningLazyLoaderManCount != 0) {
            landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_LOAD_MAP;
        } else {
            landDataMan->activeLazyLoaderManIndex = 0;
            landDataMan->nextLazyLoaderManIndex = 0;
            landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_IDLE;
        }

        if (landDataMan->lazyLoaderPending.pending == TRUE) {
            landDataMan->lazyLoaderPending.pending = FALSE;

            LandDataManager_CancelMapQuadrantsToLazyLoad(landDataMan->lazyLoaderPending.trackedTargetDirection, landDataMan);
            LandDataManager_QueueLazyLoadPendingMaps(landDataMan);
        }
    }
}

void LandDataManager_DistortionWorldInitWithoutNARC(LandDataManager *landDataMan, MapMatrix *mapMatrix, AreaDataManager *areaDataMan)
{
    landDataMan->areaDataMan = areaDataMan;
    landDataMan->mapMatrix = mapMatrix;
    landDataMan->mapMatrixWidth = MapMatrix_GetWidth(mapMatrix);
    landDataMan->mapMatrixHeight = MapMatrix_GetHeight(mapMatrix);
    landDataMan->mapMatrixWidthTiles = landDataMan->mapMatrixWidth * MAP_TILES_COUNT_X;

    LandDataManager_InitMapLazyLoader(landDataMan);

    landDataMan->ending = FALSE;
    landDataMan->lazyLoaderSubTask = LAZY_LOADER_SUBTASK_IDLE;
}

void LandDataManager_DistortionWorldInvalidateLoadedMaps(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, int *loadedMapMatrixIndexes)
{
    LandData_CalculateLoadedMapMatrixIndexes(landDataMan->inDistortionWorld, trackedTargetTileX, trackedTargetTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, landDataMan->mapMatrixWidthTiles, loadedMapMatrixIndexes);

    for (int i = 0; i < QUADRANT_COUNT; i++) {
        landDataMan->loadedMaps[i]->valid = FALSE;
    }
}

void LandDataManager_DistortionWorldLoadEntire(LandDataManager *landDataMan, int loadedMapIndex, int mapMatrixIndex)
{
    landDataMan->loadedMaps[loadedMapIndex]->valid = FALSE;
    LoadedMap_ClearTerrainBounds(landDataMan->loadedMaps[loadedMapIndex]);
    LoadedMapBuffers_GetMapModelFileBufPtr(loadedMapIndex, landDataMan->loadedMapBufs, (void **)&landDataMan->loadedMaps[loadedMapIndex]->mapModelFile);
    LoadedMapBuffers_GetBDHCFileBufPtr(loadedMapIndex, landDataMan->loadedMapBufs, (void **)&landDataMan->loadedMaps[loadedMapIndex]->bdhcFile);
    landDataMan->loadedMaps[loadedMapIndex]->mapMatrixIndex = INVALID_MAP_MATRIX_INDEX;

    MI_CpuFillFast(landDataMan->loadedMaps[loadedMapIndex]->terrainAttributes, INVALID_TERRAIN_ATTRIBUTES, sizeof(u16) * MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z);

    BDHC_MarkNotLoaded(landDataMan->loadedMaps[loadedMapIndex]->bdhc);
    LandDataManager_Load(mapMatrixIndex, loadedMapIndex, landDataMan->areaDataMan, landDataMan->mapMatrix, landDataMan->mapMatrixWidth, landDataMan->mapMatrixHeight, AreaDataManager_IsOutdoorsLighting(landDataMan->areaDataMan), landDataMan);
}

void LandDataManager_DistortionWorldSetOffsets(LandDataManager *landDataMan, int offsetTileX, int offsetAltitude, int offsetTileZ)
{
    landDataMan->offsetTileX = offsetTileX;
    landDataMan->offsetAltitude = offsetAltitude;
    landDataMan->offsetTileZ = offsetTileZ;
    landDataMan->offset.x = offsetTileX * MAP_OBJECT_TILE_SIZE;
    landDataMan->offset.y = offsetAltitude * MAP_OBJECT_TILE_SIZE;
    landDataMan->offset.z = offsetTileZ * MAP_OBJECT_TILE_SIZE;
}

void LandDataManager_SetInDistortionWorld(LandDataManager *landDataMan, BOOL inDistortionWorld)
{
    landDataMan->inDistortionWorld = inDistortionWorld;
}

int LandDataManager_GetOffsetTileX(const LandDataManager *landDataMan)
{
    return landDataMan->offsetTileX;
}

int LandDataManager_GetOffsetTileZ(const LandDataManager *landDataMan)
{
    return landDataMan->offsetTileZ;
}

void LandDataManager_GetOffset(const LandDataManager *landDataMan, VecFx32 *offset)
{
    *offset = landDataMan->offset;
}

void LandDataManager_SetSkipMapProps(LandDataManager *landDataMan, BOOL skipMapProps)
{
    landDataMan->skipMapProps = skipMapProps;
}

void LandDataManager_SetMapMatrix(LandDataManager *landDataMan, MapMatrix *mapMatrix)
{
    landDataMan->mapMatrix = mapMatrix;
}

void LandDataManager_SetLoadedMapValid(LandDataManager *landDataMan, int index, BOOL valid)
{
    landDataMan->loadedMaps[index]->valid = valid;
}

void LandDataManager_DistortionWorldUpdateTrackedTargetValues(LandDataManager *landDataMan, int trackedTargetTileX, int trackedTargetTileZ)
{
    LandDataManager_UpdateTrackedTargetValues(trackedTargetTileX, trackedTargetTileZ, landDataMan->offsetTileX, landDataMan->offsetTileZ, landDataMan);
}
