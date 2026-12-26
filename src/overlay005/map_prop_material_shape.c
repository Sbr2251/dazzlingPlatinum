#include "overlay005/map_prop_material_shape.h"

#include <nitro.h>
#include <string.h>

#include "constants/heap.h"

#include "heap.h"

#ifdef SDK_PORT
#include "port/live_reload.h"
#endif

MapPropMaterialShape *MapPropMaterialShape_Alloc(void)
{
    MapPropMaterialShape *propMatShp = Heap_Alloc(HEAP_ID_FIELD1, sizeof(MapPropMaterialShape));
    GF_ASSERT(propMatShp != NULL);

    return propMatShp;
}

void MapPropMaterialShape_Load(const char *path, MapPropMaterialShape *propMatShp)
{
#ifdef SDK_PORT
    // A live reload publishes the shapes it checked, and the rebuild reads
    // those bytes rather than a disk file that may have moved since.
    u32 publishedSize;
    const u8 *published = LiveReload_MaterialShapeBytes(&publishedSize);
    if (published != NULL) {
        u16 idsLocatorsCount = (u16)(published[0] | (published[1] << 8));
        u16 idsCount = (u16)(published[2] | (published[3] << 8));
        int idsLocatorsSize = sizeof(MapPropMaterialShapeIDsLocator) * idsLocatorsCount;
        int idsSize = sizeof(MapPropMaterialShapeIDs) * idsCount;
        GF_ASSERT(4 + idsLocatorsSize + idsSize <= (int)publishedSize);
        propMatShp->idsLocators = Heap_Alloc(HEAP_ID_FIELD1, idsLocatorsSize);
        propMatShp->ids = Heap_Alloc(HEAP_ID_FIELD1, idsSize);
        MI_CpuCopy8(published + 4, propMatShp->idsLocators, idsLocatorsSize);
        MI_CpuCopy8(published + 4 + idsLocatorsSize, propMatShp->ids, idsSize);
        return;
    }
#endif
    FSFile file;
    FS_InitFile(&file);

    if (FS_OpenFile(&file, path)) {
        u16 idsLocatorsCount;
        int readLength = FS_ReadFile(&file, &idsLocatorsCount, 2);
        GF_ASSERT(readLength >= 0);

        u16 idsCount;
        readLength = FS_ReadFile(&file, &idsCount, 2);
        GF_ASSERT(readLength >= 0);

        int idsLocatorsSize = sizeof(MapPropMaterialShapeIDsLocator) * idsLocatorsCount;
        int idsSize = sizeof(MapPropMaterialShapeIDs) * idsCount;

        propMatShp->idsLocators = Heap_Alloc(HEAP_ID_FIELD1, idsLocatorsSize);
        GF_ASSERT(propMatShp->idsLocators != NULL);

        propMatShp->ids = Heap_Alloc(HEAP_ID_FIELD1, idsSize);
        GF_ASSERT(propMatShp->ids != NULL);

        readLength = FS_ReadFile(&file, propMatShp->idsLocators, idsLocatorsSize);
        GF_ASSERT(readLength >= 0);

        readLength = FS_ReadFile(&file, propMatShp->ids, idsSize);
        GF_ASSERT(readLength >= 0);

        FS_CloseFile(&file);
    } else {
        GF_ASSERT(FALSE);
    }
}

void MapPropMaterialShape_Free(MapPropMaterialShape *propMatShp)
{
    Heap_Free(propMatShp->ids);
    Heap_Free(propMatShp->idsLocators);
    Heap_Free(propMatShp);
}

void MapProp_GetMaterialShapeIDsCount(const int modelID, const MapPropMaterialShape *propMatShp, u16 *idsCount)
{
    *idsCount = propMatShp->idsLocators[modelID].idsCount;
}

void MapProp_GetMaterialShapeIDsLocator(const int modelID, const MapPropMaterialShape *propMatShp, u16 *idsCount, u16 *idsIndex)
{
    *idsCount = propMatShp->idsLocators[modelID].idsCount;
    *idsIndex = propMatShp->idsLocators[modelID].idsIndex;
}

MapPropMaterialShapeIDs const *MapPropMaterialShape_GetMaterialShapeIDsAt(const u16 index, const MapPropMaterialShape *propMatShp)
{
    return &propMatShp->ids[index];
}
