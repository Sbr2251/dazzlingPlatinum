#include "terrain_attributes.h"

#include <nitro.h>
#include <string.h>

#include "constants/field/map.h"

#include "field/field_system.h"

#include "error_handling.h"
#include "field_data_load.h"
#include "heap.h"
#include "map_matrix.h"
#include "narc.h"

static void TerrainAttributes_Load(MapMatrix *mapMatrix, TerrainAttributes *terrainAttributes, const u8 blockCount);

void TerrainAttributes_New(FieldSystem *fieldSystem, const u8 blockCount)
{
    if (fieldSystem->terrainAttributes == NULL) {
        fieldSystem->terrainAttributes = Heap_Alloc(HEAP_ID_FIELD2, sizeof(TerrainAttributes));
        TerrainAttributes_Load(fieldSystem->mapMatrix, fieldSystem->terrainAttributes, blockCount);
    }
}

void TerrainAttributes_Free(FieldSystem *fieldSystem)
{
    if (fieldSystem->terrainAttributes != NULL) {
        Heap_Free(fieldSystem->terrainAttributes);
        fieldSystem->terrainAttributes = NULL;
    }
}

const u16 *TerrainAttributes_Get(const u32 mapMatrixIndex, const TerrainAttributes *terrainAttributes)
{
    u8 blockIndex = terrainAttributes->mapMatrixIndexToBlockIndex[mapMatrixIndex];
    return &terrainAttributes->terrainAttributes[MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z * blockIndex];
}

static void TerrainAttributes_Load(MapMatrix *mapMatrix, TerrainAttributes *terrainAttributes, const u8 blockCount)
{
    u16 blockIndexToLandDataID[TERRAIN_ATTRIBUTES_MAX_BLOCK_COUNT];
    u16 landDataIDs[TERRAIN_ATTRIBUTES_MAP_MATRIX_COUNT];
    char error[FIELD_DATA_ERROR_SIZE];
    int cells = MapMatrix_GetWidth(mapMatrix) * MapMatrix_GetHeight(mapMatrix);

    // The validator settles the cell count before this copy can pass the
    // stack array, then the distinct blocks before any index is written.
    if (cells < 0 || cells > TERRAIN_ATTRIBUTES_MAP_MATRIX_COUNT) {
        ErrorHandling_ContentError("map_matrix", MapMatrix_GetMatrixID(mapMatrix), "separate terrain matrix is past the 225 cells its index holds");
        return;
    }
    for (int i = 0; i < cells; i++) {
        landDataIDs[i] = MapMatrix_GetLandDataIDByIndex2(i, mapMatrix);
    }
    if (!FieldData_ValidateSeparateTerrain(landDataIDs, cells, blockCount, TERRAIN_ATTRIBUTES_MAP_MATRIX_COUNT, TERRAIN_ATTRIBUTES_MAX_BLOCK_COUNT, blockIndexToLandDataID, terrainAttributes->mapMatrixIndexToBlockIndex, error, sizeof(error))) {
        ErrorHandling_ContentError("map_matrix", MapMatrix_GetMatrixID(mapMatrix), error);
        return;
    }

    NARC *landDataNARC = NARC_ctor(NARC_INDEX_FIELDDATA__LAND_DATA__LAND_DATA, HEAP_ID_FIELD2);

    for (int i = 0; i < blockCount; i++) {
        FieldDataLandSections sections;
        FieldData_LoadLandHeader(landDataNARC, blockIndexToLandDataID[i], &sections);
        void *terrainAttributesBlock = &terrainAttributes->terrainAttributes[MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z * i];
        NARC_ReadFromMember(landDataNARC, blockIndexToLandDataID[i], TERRAIN_ATTRIBUTES_OFFSET, TERRAIN_ATTRIBUTES_SIZE, terrainAttributesBlock);
    }

    NARC_dtor(landDataNARC);
}
