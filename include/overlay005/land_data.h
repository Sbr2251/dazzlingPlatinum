#ifndef POKEPLATINUM_OV5_LAND_DATA_H
#define POKEPLATINUM_OV5_LAND_DATA_H

#include <nitro/fx/fx.h>
#include <nitro/types.h>

#include "constants/quadrant.h"

#include "field/field_system_decl.h"
#include "overlay005/area_data.h"
#include "overlay005/bdhc.h"
#include "overlay005/land_data_manager_decl.h"
#include "overlay005/map_prop.h"
#include "overlay005/map_prop_animation.h"
#include "overlay005/model_attributes.h"

#include "map_matrix.h"
#include "narc.h"

typedef void (*MapLoadedCallback)(void *, const int, MapPropManager *const);

// fx-wide extra loaded maps (up to 5x5 load radius on SDK_PORT, 3x3 otherwise)
// are indexed after the DS quadrants and QUADRANT_INVALID, so existing quadrant
// checks stay valid.
#ifdef SDK_PORT
#define LAND_DATA_EXTRA_MAP_COUNT 21
#else
#define LAND_DATA_EXTRA_MAP_COUNT 5
#endif
#define LAND_DATA_FIRST_EXTRA_INDEX (QUADRANT_INVALID + 1)
#define LAND_DATA_LOADED_MAP_COUNT (LAND_DATA_FIRST_EXTRA_INDEX + LAND_DATA_EXTRA_MAP_COUNT)

// Maximum number of tiles a LandDataManager can override the terrain attributes of.
#define MAX_TERRAIN_ATTRIBUTE_OVERRIDES 48

// Replaces the terrain attributes (collision bit + tile behavior) that a map chunk's land data has for one tile.
// tileX and tileZ are map matrix tile coordinates (the same as the player's tile position).
typedef struct TerrainAttributeOverride {
    u16 tileX;
    u16 tileZ;
    u16 attributes;
} TerrainAttributeOverride;

void LandDataManager_Tick(FieldSystem *fieldSystem, LandDataManager *landDataMan);
LandDataManager *LandDataManager_New(MapMatrix *mapMatrix, AreaDataManager *areaDataMan, MapPropAnimationManager *mapPropAnimMan, const BOOL skipAttributes);
void LandDataManager_InitialLoad(LandDataManager *landDataMan, const int playerTileX, const int playerTileZ);
void LandDataManager_CheckLazyLoadNextMapPair(const u8 trackedTargetDirection, LandDataManager *landDataMan);
// The field decides once a frame whether the camera is the ordinary one
// culling was proven against. Everything else draws the whole ring.
void LandDataManager_SetTerrainCullingEligible(LandDataManager *landDataMan, BOOL eligible);
typedef struct TerrainCullStats {
    int eligible;
    int considered;
    int drawn;
    int culled;
    int fallback;
    int shadowKept;
} TerrainCullStats;
TerrainCullStats LandDataManager_GetTerrainCullStats(void);
void LandDataManager_RenderLoadedMaps(const LandDataManager *landDataMan, ModelAttributes *const modelAttrs);
// Visits every visible chunk prop the renderer is about to draw, core
// quadrants and the extra load-radius ring alike, with the world position
// it draws at. LoadedMap stays private; this is the remaster's way to find
// Pokemon Center and Mart entrances without reaching into it.
typedef void (*LandDataLoadedPropCallback)(void *userData, int modelID, const VecFx32 *worldPosition);
void LandDataManager_ForEachLoadedProp(const LandDataManager *landDataMan, LandDataLoadedPropCallback callback, void *userData);
void LandData_ObjectPosToTilePos(fx32 objectPositionX, fx32 objectPositionZ, int *tileX, int *tileZ);
void LandDataManager_End(LandDataManager *landDataMan);
void LandDataManager_FreeNARCAndLoadedMapBuffers(LandDataManager *landDataMan);
BOOL LandDataManager_HasEnded(const LandDataManager *landDataMan);
void LandDataManager_TrackTarget(VecFx32 const *position, LandDataManager *landDataMan);
void LandDataManager_ForgetTrackedTarget(LandDataManager *landDataMan);
void LandDataManager_GetLoadedMapPropManager(const u8 index, const LandDataManager *landDataMan, MapPropManager **mapPropMan);
u8 LandDataManager_GetTrackedTargetLoadedMapsQuadrant(const LandDataManager *landDataMan);
u8 LandDataManager_CalculateMapQuadrantOfTile(const u32 tileIndex, const int mapMatrixWidthTiles);
u8 LandDataManager_GetRelativeLoadedMapsQuadrant(const int mapMatrixIndex, const u8 unused1, const LandDataManager *landDataMan);
// Every matrix cell the field holds right now, the DS quadrants and the
// extra load-radius ring alike. Returns how many were written.
int LandDataManager_GetLoadedMatrixIndexes(const LandDataManager *landDataMan, int *indexes, int capacity);
int LandDataManager_GetLoadedMapMatrixIndex(const LandDataManager *landDataMan, const u8 loadedMapIndex);
BOOL LandDataManager_GetRelativeLoadedMapsQuadrantOfTile(const LandDataManager *landDataMan, const int tileX, const int tileZ, u8 *result);
const BDHC *LandDataManager_GetLoadedMapBDHC(const LandDataManager *landDataMan, const u8 loadedMapIndex);
u16 const *LandDataManager_GetLoadedMapTerrainAttributes(const LandDataManager *landDataMan, const u8 loadedMapIndex);
void LandDataManager_SetMapLoadedCallback(LandDataManager *landDataMan, MapLoadedCallback mapLoadedCb, void *cbUserData);
void LandDataManager_SetHiddenMapPropModel(LandDataManager *landDataMan, int modelID);
void LandDataManager_SetTerrainAttributeOverrides(LandDataManager *landDataMan, const TerrainAttributeOverride *overrides, int count);
NARC *LandDataManager_GetLandDataNARC(LandDataManager *landDataMan);
void LandDataManager_SetInDistortionWorld(LandDataManager *landDataMan, BOOL inDistortionWorld);
int LandDataManager_GetOffsetTileX(const LandDataManager *landDataMan);
int LandDataManager_GetOffsetTileZ(const LandDataManager *landDataMan);
void LandDataManager_GetOffset(const LandDataManager *landDataMan, VecFx32 *offset);
void LandDataManager_SetSkipMapProps(LandDataManager *landDataMan, BOOL skipMapProps);
void LandDataManager_SetMapMatrix(LandDataManager *landDataMan, MapMatrix *mapMatrix);
void LandDataManager_SetLoadedMapValid(LandDataManager *landDataMan, int index, BOOL valid);

void LandDataManager_DistortionWorldNewLoadedMapsWithoutAttributesAndModel(LandDataManager *landDataMan);
LandDataManager *LandDataManager_DistortionWorldNew(MapMatrix *mapMatrix, AreaDataManager *areaDataMan, NARC *landDataNARC);
void LandDataManager_DistortionWorldInit(LandDataManager *landDataMan, MapMatrix *mapMatrix, AreaDataManager *areaDataMan, NARC *landDataNARC);
void LandDataManager_DistortionWorldEnd(LandDataManager *landDataMan);
void LandDataManager_DistortionWorldInitLoadedMapPropManagers(LandDataManager *landDataMan);
void LandDataManager_DistortionWorldFreeLoadedMapBuffers(LandDataManager *landDataMan);
void LandDataManager_DistortionWorldInitialLoad(LandDataManager *landDataMan, const int playerTileX, const int playerTileZ);
void LandDataManager_DistortionWorldInitLoadedMaps(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, int *loadedMapMatrixIndexes);
void LandDataManager_DistortionWorldLoadAndInvalidate(LandDataManager *landDataMan, int loadedMapIndex, int mapMatrixIndex);
void LandDataManager_DistortionWorldRenderInactiveFloor(const LandDataManager *landDataMan, const ModelAttributes *modelAttrs);
void LandDataManager_DistortionWorldEndWithoutFreeing(LandDataManager *landDataMan);
void LandDataManager_DistortionWorldPrepareNextFloor(MapMatrix *mapMatrix, AreaDataManager *areaDataMan, LandDataManager *src, LandDataManager *dest, const int trackedTargetTileX, const int trackedTargetTileZ);
void LandDataManager_DistortionWorldPreparePreviousFloor(LandDataManager *dest, LandDataManager *src);
void LandDataManager_DistortionWorldTick(FieldSystem *fieldSystem, LandDataManager *landDataMan);
void LandDataManager_DistortionWorldInitWithoutNARC(LandDataManager *landDataMan, MapMatrix *mapMatrix, AreaDataManager *areaDataMan);
void LandDataManager_DistortionWorldInvalidateLoadedMaps(LandDataManager *landDataMan, const int trackedTargetTileX, const int trackedTargetTileZ, int *loadedMapMatrixIndexes);
void LandDataManager_DistortionWorldLoadEntire(LandDataManager *landDataMan, int loadedMapIndex, int mapMatrixIndex);
void LandDataManager_DistortionWorldSetOffsets(LandDataManager *landDataMan, int offsetTileX, int offsetAltitude, int offsetTileZ);
void LandDataManager_DistortionWorldUpdateTrackedTargetValues(LandDataManager *landDataMan, int trackedTargetTileX, int trackedTargetTileZ);

#endif // POKEPLATINUM_OV5_LAND_DATA_H
