#include "overlay005/area_data.h"

#include <nitro.h>
#include <string.h>

#include "constants/graphics.h"
#include "constants/heap.h"

#include "overlay005/map_prop_animation.h"
#include "overlay005/map_prop_material_shape.h"

#include "easy3d.h"
#include "heap.h"
#include "narc.h"
#include "vram_stats.h"

static const GXRgb sIndoorsEdgeMarkings[8] = {
    COLOR_BLACK,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY
};

static const GXRgb sOutdoorsEdgeMarkings[8] = {
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY,
    COLOR_DARK_GRAY
};

static void AreaData_StripTextureData(void *resourceFile, NNSG3dResTex *texture)
{
    u8 *textureData = (u8 *)texture + texture->texInfo.ofsTex;
    u32 strippedTextureDataSize = (u32)(textureData - (u8 *)resourceFile);

    Heap_Realloc(resourceFile, strippedTextureDataSize);
}

AreaDataManager *AreaDataManager_Alloc(const int areaDataArchiveID, MapPropAnimationManager *mapPropAnimMan)
{
    AreaDataManager *areaDataManager = Heap_Alloc(HEAP_ID_FIELD1, sizeof(AreaDataManager));
#ifdef SDK_PORT
    MI_CpuClear8(areaDataManager, sizeof(AreaDataManager));
    areaDataManager->areaDataArchiveID = areaDataArchiveID;
#endif

    areaDataManager->loadData = Heap_AllocAtEnd(HEAP_ID_FIELD1, sizeof(AreaDataManagerLoadData));
    areaDataManager->loadData->areaDataArchiveID = areaDataArchiveID;
    areaDataManager->loadData->mapPropAnimMan = mapPropAnimMan;
    areaDataManager->loadData->dummy0C = 0;

    return areaDataManager;
}

void AreaDataManager_Load(AreaDataManager *areaDataManager)
{
    AreaDataManagerLoadData *loadData = areaDataManager->loadData;

    NARC_ReadWholeMemberByIndexPair(&areaDataManager->areaData, NARC_INDEX_FIELDDATA__AREADATA__AREA_DATA, loadData->areaDataArchiveID);

    areaDataManager->mapPropModelIDs = NARC_AllocAndReadWholeMemberByIndexPair(NARC_INDEX_FIELDDATA__AREADATA__AREA_BUILD_MODEL__AREA_BUILD, areaDataManager->areaData.mapPropArchivesID, HEAP_ID_FIELD1);
    loadData->mapPropModelIDsCount = areaDataManager->mapPropModelIDs[0];

    GF_ASSERT(loadData->mapPropModelIDsCount < MAX_MAP_PROP_MODEL_FILES);

    areaDataManager->mapTexture = NULL;
    areaDataManager->mapTextureFile = NARC_AllocAndReadWholeMemberByIndexPair(NARC_INDEX_FIELDDATA__AREADATA__AREA_MAP_TEX__MAP_TEX_SET, areaDataManager->areaData.mapTextureArchiveID, HEAP_ID_FIELD1);
    areaDataManager->mapPropTextureFile = NARC_AllocAndReadWholeMemberByIndexPair(NARC_INDEX_FIELDDATA__AREADATA__AREA_BUILD_MODEL__AREABM_TEXSET, areaDataManager->areaData.mapPropArchivesID, HEAP_ID_FIELD1);
    areaDataManager->mapTexture = NNS_G3dGetTex((NNSG3dResFileHeader *)areaDataManager->mapTextureFile);

    if (loadData->mapPropModelIDsCount != 0) {
        areaDataManager->mapPropTexture = NNS_G3dGetTex((NNSG3dResFileHeader *)areaDataManager->mapPropTextureFile);
    } else {
        areaDataManager->mapPropTexture = NULL;
    }

    BOOL textureUploaded = Easy3D_UploadTextureToVRAM(areaDataManager->mapTexture);
    GF_ASSERT(textureUploaded);

    AreaData_StripTextureData(areaDataManager->mapTextureFile, areaDataManager->mapTexture);

    if (areaDataManager->mapPropTexture != NULL) {
        BOOL textureUploaded = Easy3D_UploadTextureToVRAM(areaDataManager->mapPropTexture);
        GF_ASSERT(textureUploaded);

        AreaData_StripTextureData(areaDataManager->mapPropTextureFile, areaDataManager->mapPropTexture);
    }

    for (int i = 0; i < MAX_MAP_PROP_MODEL_FILES; i++) {
        areaDataManager->mapPropModelFiles[i] = NULL;
    }

    areaDataManager->mapPropMatShp = NULL;

    NARC *narc = NARC_ctor(NARC_INDEX_FIELDDATA__BUILD_MODEL__BUILD_MODEL, HEAP_ID_FIELD1);

    int i;
    int mapPropModelAnimeListNARCFileCount = MapPropAnimationManager_GetAnimeListNARCFileCount(loadData->mapPropAnimMan);

    for (i = 0; i < loadData->mapPropModelIDsCount; i++) {
        u16 mapPropModelID = areaDataManager->mapPropModelIDs[i + 1];

        GF_ASSERT(areaDataManager->mapPropModelFiles[mapPropModelID] == NULL);
        areaDataManager->mapPropModelFiles[mapPropModelID] = NARC_AllocAndReadWholeMember(narc, mapPropModelID, HEAP_ID_FIELD1);

        if (mapPropModelID < mapPropModelAnimeListNARCFileCount) {
            NNSG3dResMdl *mapPropModel = NNS_G3dGetMdlByIdx(NNS_G3dGetMdlSet(areaDataManager->mapPropModelFiles[mapPropModelID]), 0);
            MapPropAnimationManager_LoadPropAnimations(mapPropModelID, mapPropModel, areaDataManager->mapPropTexture, loadData->mapPropAnimMan);
        }

        BOOL textureBound = Easy3D_BindTextureToResource(areaDataManager->mapPropModelFiles[mapPropModelID], areaDataManager->mapPropTexture);
        GF_ASSERT(textureBound);
    }

    // Make sure the dummy box ("dmybox00") model is always loaded
    if (areaDataManager->mapPropModelFiles[0] == NULL) {
        areaDataManager->mapPropModelFiles[0] = NARC_AllocAndReadWholeMember(narc, 0, HEAP_ID_FIELD1);
        NNSG3dResTex *texture = NNS_G3dGetTex(areaDataManager->mapPropModelFiles[0]);

        if (texture != NULL) {
            BOOL res = Easy3D_UploadTextureToVRAM(texture);
            GF_ASSERT(res);

            res = Easy3D_BindTextureToResource(areaDataManager->mapPropModelFiles[0], texture);
            GF_ASSERT(res);
        }
    }

    NARC_dtor(narc);
    G3X_EdgeMarking(TRUE);

    if (!AreaDataManager_IsOutdoorsLighting(areaDataManager)) {
        G3X_SetEdgeColorTable(sIndoorsEdgeMarkings);
    } else {
        G3X_SetEdgeColorTable(sOutdoorsEdgeMarkings);
    }

    char mapPropMaterialShapeFilePath[256];

    areaDataManager->mapPropMatShp = MapPropMaterialShape_Alloc();
    sprintf(mapPropMaterialShapeFilePath, "fielddata/build_model/build_model_matshp.dat");
    MapPropMaterialShape_Load(mapPropMaterialShapeFilePath, areaDataManager->mapPropMatShp);

    Heap_Free(areaDataManager->loadData);
    areaDataManager->loadData = NULL;
}

NNSG3dResFileHeader **AreaDataManager_GetMapPropModelFile(const int mapPropModelID, AreaDataManager *const areaDataManager)
{
    GF_ASSERT(areaDataManager != NULL);

    if (areaDataManager->mapPropModelFiles[mapPropModelID] == NULL) {
        // Return the dummy box model if the requested one is not loaded
        GF_ASSERT(areaDataManager->mapPropModelFiles[0] != NULL);
        return &areaDataManager->mapPropModelFiles[0];
    }

    return &areaDataManager->mapPropModelFiles[mapPropModelID];
}

#ifdef SDK_PORT
static void AreaData_FreeNeighborCacheEntry(NeighborMapTextureCacheEntry *entry)
{
    if (entry->texAnimMan != NULL) {
        TextureResourceManager_FreeAllSlots(entry->texAnimMan);
        TextureResourceManager_Destroy(entry->texAnimMan);
        entry->texAnimMan = NULL;
    }

    if (entry->mapTexture != NULL) {
        NNSG3dTexKey texKey = 0;
        NNSG3dTexKey tex4x4Key = 0;
        NNSG3dPlttKey plttKey;

        NNS_G3dTexReleaseTexKey(entry->mapTexture, &texKey, &tex4x4Key);
        if (texKey != 0 && texKey != NNS_GFD_ALLOC_ERROR_TEXKEY) {
            NNS_GfdFreeTexVram(texKey);
        }
        if (tex4x4Key != 0 && tex4x4Key != NNS_GFD_ALLOC_ERROR_TEXKEY) {
            NNS_GfdFreeTexVram(tex4x4Key);
        }

        plttKey = NNS_G3dPlttReleasePlttKey(entry->mapTexture);
        if (plttKey != 0 && plttKey != NNS_GFD_ALLOC_ERROR_PLTTKEY) {
            NNS_GfdFreePlttVram(plttKey);
        }
    }

    if (entry->mapTextureFile != NULL) {
        Heap_Free(entry->mapTextureFile);
    }

    MI_CpuClear8(entry, sizeof(*entry));
}

static BOOL AreaData_EvictLRUNeighborTexture(AreaDataManager *areaDataManager)
{
    int lruIndex = -1;
    u32 oldestTick = 0;

    for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
        if (areaDataManager->neighborTexCache[i].mapTextureFile != NULL && !areaDataManager->neighborTexCache[i].inUse) {
            if (lruIndex < 0 || areaDataManager->neighborTexCache[i].lastUsedTick < oldestTick) {
                lruIndex = i;
                oldestTick = areaDataManager->neighborTexCache[i].lastUsedTick;
            }
        }
    }

    if (lruIndex < 0) {
        return FALSE;
    }

    AreaData_FreeNeighborCacheEntry(&areaDataManager->neighborTexCache[lruIndex]);
    return TRUE;
}

static BOOL AreaData_TryUploadTextureToVRAM(NNSG3dResTex *texture)
{
    if (texture == NULL) {
        return FALSE;
    }

    texture->texInfo.vramKey = 0;

    u32 texRequiredSize = NNS_G3dTexGetRequiredSize(texture);
    u32 tex4x4RequiredSize = NNS_G3dTex4x4GetRequiredSize(texture);
    u32 paletteRequiredSize = NNS_G3dPlttGetRequiredSize(texture);

    NNSG3dTexKey texKey = 0;
    NNSG3dTexKey tex4x4Key = 0;
    NNSG3dPlttKey paletteKey = 0;

    if (texRequiredSize > 0) {
        texKey = NNS_GfdAllocTexVram(texRequiredSize, FALSE, 0);
        if (texKey == NNS_GFD_ALLOC_ERROR_TEXKEY) {
            return FALSE;
        }
    }

    if (tex4x4RequiredSize > 0) {
        tex4x4Key = NNS_GfdAllocTexVram(tex4x4RequiredSize, TRUE, 0);
        if (tex4x4Key == NNS_GFD_ALLOC_ERROR_TEXKEY) {
            if (texKey != 0) {
                NNS_GfdFreeTexVram(texKey);
            }
            return FALSE;
        }
    }

    if (paletteRequiredSize > 0) {
        paletteKey = NNS_GfdAllocPlttVram(paletteRequiredSize, texture->tex4x4Info.flag & NNS_G3D_RESPLTT_USEPLTT4, 0);
        if (paletteKey == NNS_GFD_ALLOC_ERROR_PLTTKEY) {
            if (texKey != 0) {
                NNS_GfdFreeTexVram(texKey);
            }
            if (tex4x4Key != 0) {
                NNS_GfdFreeTexVram(tex4x4Key);
            }
            return FALSE;
        }
    }

    NNS_G3dTexSetTexKey(texture, texKey, tex4x4Key);
    NNS_G3dPlttSetPlttKey(texture, paletteKey);

    DC_FlushRange(texture, texture->header.size);

    NNS_G3dTexLoad(texture, TRUE);
    NNS_G3dPlttLoad(texture, TRUE);
    Easy3D_RegisterTexPackNames(texture);

    return TRUE;
}

// Which texture set each area draws with, kept from loading it: several areas share one.
#define AREA_DATA_SET_MEMO_COUNT 256
static u16 sAreaMapTextureSet[AREA_DATA_SET_MEMO_COUNT]; // the set's archive ID plus 1, 0 while unknown

// People and effects take their pictures from the same memory, so this much stays free
// for them as long as there are sets nothing in view uses.
#define AREA_DATA_SPRITE_TEX_RESERVE (160 * 1024)

NNSG3dResTex *AreaDataManager_GetNeighborMapTexture(AreaDataManager *areaDataManager, int areaDataArchiveID)
{
    if (areaDataManager == NULL || areaDataArchiveID < 0 || areaDataArchiveID == areaDataManager->areaDataArchiveID) {
        return NULL;
    }

    AreaDataFile neighborAreaData;
    NARC_ReadWholeMemberByIndexPair(&neighborAreaData, NARC_INDEX_FIELDDATA__AREADATA__AREA_DATA, areaDataArchiveID);

    if (areaDataArchiveID < AREA_DATA_SET_MEMO_COUNT) {
        sAreaMapTextureSet[areaDataArchiveID] = neighborAreaData.mapTextureArchiveID + 1;
    }

    if (neighborAreaData.mapTextureArchiveID == areaDataManager->areaData.mapTextureArchiveID) {
        return NULL;
    }

    for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
        NeighborMapTextureCacheEntry *entry = &areaDataManager->neighborTexCache[i];
        if (entry->mapTextureFile != NULL && entry->mapTextureArchiveID == neighborAreaData.mapTextureArchiveID) {
            entry->lastUsedTick = ++areaDataManager->neighborTexCacheTick;
            entry->inUse = TRUE;
            return entry->mapTexture;
        }
    }

    void *texFile = NARC_AllocAndReadWholeMemberByIndexPair(NARC_INDEX_FIELDDATA__AREADATA__AREA_MAP_TEX__MAP_TEX_SET, neighborAreaData.mapTextureArchiveID, HEAP_ID_FIELD1);
    if (texFile == NULL) {
        return NULL;
    }

    NNSG3dResTex *tex = NNS_G3dGetTex((NNSG3dResFileHeader *)texFile);
    if (tex == NULL) {
        Heap_Free(texFile);
        return NULL;
    }

    while (!AreaData_TryUploadTextureToVRAM(tex)) {
        if (!AreaData_EvictLRUNeighborTexture(areaDataManager)) {
            Heap_Free(texFile);
            return NULL;
        }
    }

    AreaData_StripTextureData(texFile, tex);

    int slotIndex = -1;
    for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
        if (areaDataManager->neighborTexCache[i].mapTextureFile == NULL) {
            slotIndex = i;
            break;
        }
    }

    if (slotIndex < 0) {
        AreaData_EvictLRUNeighborTexture(areaDataManager);
        for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
            if (areaDataManager->neighborTexCache[i].mapTextureFile == NULL) {
                slotIndex = i;
                break;
            }
        }
    }

    if (slotIndex < 0) {
        // Should never happen, but clean up safely if it does.
        NeighborMapTextureCacheEntry temp = {
            .areaDataArchiveID = areaDataArchiveID,
            .mapTextureArchiveID = neighborAreaData.mapTextureArchiveID,
            .mapTextureFile = texFile,
            .mapTexture = tex,
            .lastUsedTick = 0,
        };
        AreaData_FreeNeighborCacheEntry(&temp);
        return NULL;
    }

    FieldTextureManager *texAnimMan = TextureResourceManager_Create();
    if (texAnimMan != NULL) {
        if (TextureResourceManager_LoadTexture(texAnimMan, tex) <= 0) {
            TextureResourceManager_FreeAllSlots(texAnimMan);
            TextureResourceManager_Destroy(texAnimMan);
            texAnimMan = NULL;
        }
    }

    areaDataManager->neighborTexCache[slotIndex].areaDataArchiveID = areaDataArchiveID;
    areaDataManager->neighborTexCache[slotIndex].mapTextureArchiveID = neighborAreaData.mapTextureArchiveID;
    areaDataManager->neighborTexCache[slotIndex].mapTextureFile = texFile;
    areaDataManager->neighborTexCache[slotIndex].mapTexture = tex;
    areaDataManager->neighborTexCache[slotIndex].texAnimMan = texAnimMan;
    areaDataManager->neighborTexCache[slotIndex].lastUsedTick = ++areaDataManager->neighborTexCacheTick;
    areaDataManager->neighborTexCache[slotIndex].inUse = TRUE;

    return tex;
}

void AreaDataManager_BeginNeighborTextureUse(AreaDataManager *areaDataManager)
{
    for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
        areaDataManager->neighborTexCache[i].inUse = FALSE;
    }
}

void AreaDataManager_MarkNeighborTextureInUse(AreaDataManager *areaDataManager, int areaDataArchiveID)
{
    if (areaDataArchiveID < 0 || areaDataArchiveID >= AREA_DATA_SET_MEMO_COUNT || sAreaMapTextureSet[areaDataArchiveID] == 0) {
        return;
    }

    for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
        if (areaDataManager->neighborTexCache[i].mapTextureFile != NULL && areaDataManager->neighborTexCache[i].mapTextureArchiveID + 1 == sAreaMapTextureSet[areaDataArchiveID]) {
            areaDataManager->neighborTexCache[i].inUse = TRUE;
        }
    }
}

void AreaDataManager_EndNeighborTextureUse(AreaDataManager *areaDataManager)
{
    BOOL idle = FALSE;
    for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
        idle = idle || (areaDataManager->neighborTexCache[i].mapTextureFile != NULL && !areaDataManager->neighborTexCache[i].inUse);
    }

    while (idle) {
        VramStats vram;
        VramStats_GetFull(&vram);
        if (vram.texFree >= AREA_DATA_SPRITE_TEX_RESERVE) { // also when the amount isn't known
            return;
        }
        idle = AreaData_EvictLRUNeighborTexture(areaDataManager);
    }
}

void AreaDataManager_TickNeighborTextureAnimations(AreaDataManager *areaDataManager)
{
    if (areaDataManager == NULL) {
        return;
    }

    for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
        if (areaDataManager->neighborTexCache[i].texAnimMan != NULL) {
            TextureResourceManager_Free(areaDataManager->neighborTexCache[i].texAnimMan);
        }
    }
}
#endif

void AreaDataManager_Free(AreaDataManager **areaDataManager)
{
#ifdef SDK_PORT
    for (int i = 0; i < AREA_DATA_NEIGHBOR_TEX_CACHE_SIZE; i++) {
        if ((*areaDataManager)->neighborTexCache[i].mapTextureFile != NULL) {
            AreaData_FreeNeighborCacheEntry(&(*areaDataManager)->neighborTexCache[i]);
        }
    }
#endif
    if ((*areaDataManager)->mapPropMatShp != NULL) {
        MapPropMaterialShape_Free((*areaDataManager)->mapPropMatShp);
    }

    for (int i = 0; i < MAX_MAP_PROP_MODEL_FILES; i++) {
        if ((*areaDataManager)->mapPropModelFiles[i] != NULL) {
            Heap_Free((*areaDataManager)->mapPropModelFiles[i]);
        }
    }

    Heap_Free((*areaDataManager)->mapPropModelIDs);
    Heap_Free((*areaDataManager)->mapTextureFile);

    (*areaDataManager)->mapTextureFile = NULL;
    Heap_Free((*areaDataManager)->mapPropTextureFile);

    (*areaDataManager)->mapPropTextureFile = NULL;
    Heap_Free(*areaDataManager);

    (*areaDataManager) = NULL;
}

NNSG3dResTex *AreaDataManager_GetMapTexture(const AreaDataManager *areaDataManager)
{
    GF_ASSERT(areaDataManager != NULL);
    return areaDataManager->mapTexture;
}

NNSG3dResTex *AreaDataManager_GetMapPropTexture(const AreaDataManager *areaDataManager)
{
    GF_ASSERT(areaDataManager != NULL);
    return areaDataManager->mapPropTexture;
}

const MapPropMaterialShape *AreaDataManager_GetMapPropMaterialShape(const AreaDataManager *areaDataManager)
{
    return areaDataManager->mapPropMatShp;
}

BOOL AreaDataManager_IsOutdoorsLighting(const AreaDataManager *areaDataManager)
{
    if ((areaDataManager->areaData.areaLightArchiveID == 0) || (areaDataManager->areaData.areaLightArchiveID == 3)) {
        return TRUE;
    } else {
        return FALSE;
    }
}

u8 AreaDataManager_GetAreaLightArchiveID(const AreaDataManager *areaDataManager)
{
    return areaDataManager->areaData.areaLightArchiveID;
}

int AreaDataManager_GetMapPropModelID(const AreaDataManager *areaDataManager, const int index)
{
    return areaDataManager->mapPropModelIDs[index];
}

BOOL AreaDataManager_HasMapPropModelFile(const AreaDataManager *areaDataManager, const int mapPropModelID)
{
    return areaDataManager->mapPropModelFiles[mapPropModelID] != NULL;
}
