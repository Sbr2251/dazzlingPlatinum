#ifndef POKEPLATINUM_OV5_AREA_DATA_H
#define POKEPLATINUM_OV5_AREA_DATA_H

#include <nnsys.h>

#include "overlay005/map_prop_animation.h"
#include "overlay005/map_prop_material_shape.h"
#include "overlay005/texture_resource_manager.h"

#ifdef SDK_PORT
#define MAX_MAP_PROP_MODEL_FILES 1024
// Texture sets of neighbouring areas held at once. Must cover every area around the player: at Floaroma that is six.
#define AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE 12

typedef struct NeighborMapTextureCacheEntry {
    int areaDataArchiveID;
    u16 mapTextureArchiveID;
    void *mapTextureFile;
    NNSG3dResTex *mapTexture;
    FieldTextureManager *texAnimMan;
    u32 lastUsedTick;
    BOOL inUse; // a loaded map is drawn with it, so it can't be evicted
} NeighborMapTextureCacheEntry;
#else
#define MAX_MAP_PROP_MODEL_FILES 768
#endif

typedef struct AreaDataManagerLoadData {
    int areaDataArchiveID;
    MapPropAnimationManager *mapPropAnimMan;
    u16 mapPropModelIDsCount;
    int dummy0C;
} AreaDataManagerLoadData;

typedef struct AreaDataFile {
    u16 mapPropArchivesID;
    u16 mapTextureArchiveID;
    // The value of this changes in the NARC, but is unused in the code
    u16 dummy04;
    u16 areaLightArchiveID;
} AreaDataFile;

typedef struct AreaDataManager {
    int dummy00;
    NNSG3dResFileHeader *mapPropModelFiles[MAX_MAP_PROP_MODEL_FILES];
    void *mapTextureFile;
    void *mapPropTextureFile;
    NNSG3dResTex *mapTexture;
    NNSG3dResTex *mapPropTexture;
    MapPropMaterialShape *mapPropMatShp;
    AreaDataFile areaData;
    AreaDataManagerLoadData *loadData;
    // Note: the first element is the size of this array
    u16 *mapPropModelIDs;
#ifdef SDK_PORT
    int areaDataArchiveID;
    u32 neighborTexCacheTick;
    NeighborMapTextureCacheEntry neighborTexCache[AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE];
#endif
} AreaDataManager;

AreaDataManager *AreaDataManager_Alloc(int areaDataArchiveID, MapPropAnimationManager *mapPropAnimMan);
void AreaDataManager_Load(AreaDataManager *areaDataManager);
NNSG3dResFileHeader **AreaDataManager_GetMapPropModelFile(const int mapPropModelID, AreaDataManager *const areaDataManager);
void AreaDataManager_Free(AreaDataManager **areaDataManager);
NNSG3dResTex *AreaDataManager_GetMapTexture(const AreaDataManager *areaDataManager);
NNSG3dResTex *AreaDataManager_GetMapPropTexture(const AreaDataManager *areaDataManager);
const MapPropMaterialShape *AreaDataManager_GetMapPropMaterialShape(const AreaDataManager *areaDataManager);
BOOL AreaDataManager_IsOutdoorsLighting(const AreaDataManager *areaDataManager);
u8 AreaDataManager_GetAreaLightArchiveID(const AreaDataManager *areaDataManager);
int AreaDataManager_GetMapPropModelID(const AreaDataManager *areaDataManager, const int index);
BOOL AreaDataManager_HasMapPropModelFile(const AreaDataManager *areaDataManager, const int mapPropModelID);
#ifdef SDK_PORT
NNSG3dResTex *AreaDataManager_GetNeighborMapTexture(AreaDataManager *areaDataManager, int areaDataArchiveID);
// Call Begin, then Mark for every loaded map's area: only unmarked sets make room for new ones.
void AreaDataManager_BeginNeighborTextureUse(AreaDataManager *areaDataManager);
void AreaDataManager_MarkNeighborTextureInUse(AreaDataManager *areaDataManager, int areaDataArchiveID);
void AreaDataManager_EndNeighborTextureUse(AreaDataManager *areaDataManager);
void AreaDataManager_TickNeighborTextureAnimations(AreaDataManager *areaDataManager);
#endif

#endif // POKEPLATINUM_OV5_AREA_DATA_H
