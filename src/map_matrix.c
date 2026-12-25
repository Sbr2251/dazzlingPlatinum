#include "map_matrix.h"

#include <nitro.h>
#include <string.h>

#include "constants/field/map_matrix.h"
#include "constants/fieldmap.h"
#include "constants/heap.h"
#include "generated/vars_flags.h"

#include "error_handling.h"
#include "field_data_validate.h"
#include "heap.h"
#include "map_header.h"
#include "narc.h"
#include "vars_flags.h"

static u8 *MapMatrix_ReadMember(const u16 mapMatrixID, enum HeapID heapID, FieldDataMatrix *matrix)
{
    char error[FIELD_DATA_ERROR_SIZE];
    if (mapMatrixID >= NARC_GetMemberCountByIndexPair(NARC_INDEX_FIELDDATA__MAPMATRIX__MAP_MATRIX)) {
        ErrorHandling_ContentError("map_matrix", mapMatrixID, "archive does not hold this matrix");
        return NULL;
    }
    u32 size = NARC_GetMemberSizeByIndexPair(NARC_INDEX_FIELDDATA__MAPMATRIX__MAP_MATRIX, mapMatrixID);
    // A whole valid matrix fits its header, prefix and every section at the
    // cell cap. Settling that first keeps a forged member from exhausting
    // the field heap just by being read.
    const u32 maxSize = 5 + MAP_MATRIX_MAX_NAME_LENGTH + 5 * MAP_MATRIX_MAX_SIZE;
    if (size < 5 || size > maxSize) {
        ErrorHandling_ContentError("map_matrix", mapMatrixID, size < 5 ? "matrix member is too small for its 5-byte header" : "matrix member is larger than any valid matrix");
        return NULL;
    }

    u8 *buffer = NARC_AllocAtEndAndReadWholeMemberByIndexPair(NARC_INDEX_FIELDDATA__MAPMATRIX__MAP_MATRIX, mapMatrixID, heapID);
    if (buffer == NULL) {
        ErrorHandling_ContentError("map_matrix", mapMatrixID, "field heap could not hold the matrix member");
        return NULL;
    }
    if (!FieldData_ValidateMatrix(buffer, size, MAP_MATRIX_MAX_WIDTH, MAP_MATRIX_MAX_HEIGHT, MAP_MATRIX_MAX_SIZE, MAP_MATRIX_MAX_NAME_LENGTH, matrix, error, sizeof(error))) {
        ErrorHandling_ContentError("map_matrix", mapMatrixID, error);
        return NULL;
    }

    return buffer;
}

static void MapMatrixData_Load(MapMatrixData *mapMatrixData, const u16 mapMatrixID, int mapHeaderID)
{
    int i;

    mapMatrixData->width = 0;
    mapMatrixData->height = 0;

    for (i = 0; i < MAP_MATRIX_MAX_SIZE; i++) {
        mapMatrixData->mapHeaderIDs[i] = 0;
        mapMatrixData->altitudes[i] = 0;
        mapMatrixData->landDataIDs[i] = 0;
    }

    for (i = 0; i < MAP_MATRIX_MAX_NAME_LENGTH; i++) {
        mapMatrixData->modelNamePrefix[i] = 0;
    }

    FieldDataMatrix matrix;
    u8 *buffer = MapMatrix_ReadMember(mapMatrixID, HEAP_ID_FIELD2, &matrix);
    if (buffer == NULL) {
        return;
    }

    mapMatrixData->width = matrix.width;
    mapMatrixData->height = matrix.height;
    MI_CpuCopy8(buffer + 5, mapMatrixData->modelNamePrefix, matrix.modelNamePrefixLen);

    if (matrix.hasMapHeaderIDs) {
        MI_CpuCopy8(buffer + matrix.mapHeaderIDsOffset, mapMatrixData->mapHeaderIDs, matrix.cells * sizeof(u16));
    } else {
        MI_CpuFill16(mapMatrixData->mapHeaderIDs, mapHeaderID, matrix.cells * sizeof(u16));
    }

    if (matrix.hasAltitudes) {
        MI_CpuCopy8(buffer + matrix.altitudesOffset, mapMatrixData->altitudes, matrix.cells);
    }

    MI_CpuCopy8(buffer + matrix.landDataIDsOffset, mapMatrixData->landDataIDs, matrix.cells * sizeof(u16));
    Heap_Free(buffer);
}

MapMatrix *MapMatrix_New(void)
{
    return MapMatrix_NewWithHeapID(HEAP_ID_FIELD2);
}

MapMatrix *MapMatrix_NewWithHeapID(u32 heapID)
{
    MapMatrix *mapMatrix = Heap_Alloc(heapID, sizeof(MapMatrix));
    mapMatrix->width = 0;
    mapMatrix->height = 0;
    mapMatrix->matrixID = 0;

    return mapMatrix;
}

void MapMatrix_Copy(MapMatrix *src, MapMatrix *dest)
{
    GF_ASSERT(dest != NULL);
    GF_ASSERT(src != NULL);
    GF_ASSERT(src != dest);

    *dest = *src;
}

void MapMatrix_Load(const int mapHeaderID, MapMatrix *mapMatrix)
{
    u16 mapMatrixID = MapHeader_GetMapMatrixID(mapHeaderID);
    MapMatrixData_Load(&mapMatrix->data, mapMatrixID, mapHeaderID);

    mapMatrix->matrixID = mapMatrixID;
    mapMatrix->height = mapMatrix->data.height;
    mapMatrix->width = mapMatrix->data.width;
}

void MapMatrix_Free(MapMatrix *const mapMatrix)
{
    Heap_Free(mapMatrix);
}

u16 MapMatrix_GetLandDataIDByIndex2(int index, const MapMatrix *mapMatrix)
{
    GF_ASSERT(index < (mapMatrix->width * mapMatrix->height));
    return mapMatrix->data.landDataIDs[index];
}

int MapMatrix_GetWidth(const MapMatrix *mapMatrix)
{
    GF_ASSERT(mapMatrix != NULL);
    return mapMatrix->width;
}

int MapMatrix_GetHeight(const MapMatrix *mapMatrix)
{
    GF_ASSERT(mapMatrix != NULL);
    return mapMatrix->height;
}

u16 MapMatrix_GetMapHeaderIDAtCoords(const MapMatrix *mapMatrix, int x, int y)
{
    int mapMatrixWidth = mapMatrix->width;
    int mapMatrixHeight = mapMatrix->height;

    GF_ASSERT(0 <= x && x < mapMatrixWidth);
    GF_ASSERT(0 <= y && y < mapMatrixHeight);

    return mapMatrix->data.mapHeaderIDs[x + y * mapMatrixWidth];
}

u16 MapMatrix_GetMapHeaderIDAtIndex(const MapMatrix *mapMatrix, const int index)
{
    int mapSize = mapMatrix->width * mapMatrix->height;

    GF_ASSERT(0 <= index && index < mapSize);
    return mapMatrix->data.mapHeaderIDs[index];
}

u16 MapMatrix_GetMatrixID(const MapMatrix *mapMatrix)
{
    return mapMatrix->matrixID;
}

int MapMatrix_GetAltitudeAtCoords(const MapMatrix *mapMatrix, const int param1, const int x, const int y, const int width)
{
    GF_ASSERT(x < width);
    GF_ASSERT((x + y * width) < MAP_MATRIX_MAX_SIZE);

    return mapMatrix->data.altitudes[x + y * width];
}

MainMapMatrixData *MainMapMatrixData_Load(const u32 heapID)
{
    MainMapMatrixData *mainMapMatrixData = Heap_Alloc(heapID, sizeof(MainMapMatrixData));
    FieldDataMatrix matrix;
    u8 *buffer = MapMatrix_ReadMember(0, heapID, &matrix);
    char error[FIELD_DATA_ERROR_SIZE];

    if (buffer == NULL) {
        return mainMapMatrixData;
    }
    if (!FieldData_ValidateMainMatrix(&matrix, MAP_MATRIX_MAX_WIDTH, MAP_MATRIX_MAX_HEIGHT, error, sizeof(error))) {
        ErrorHandling_ContentError("map_matrix", 0, error);
        return mainMapMatrixData;
    }

    MI_CpuCopy8(buffer + matrix.mapHeaderIDsOffset, mainMapMatrixData->mapHeaderIDs, MAP_MATRIX_MAX_SIZE * sizeof(u16));
    Heap_Free(buffer);

    return mainMapMatrixData;
}

void MainMapMatrixData_Free(MainMapMatrixData *mainMapMatrixData)
{
    GF_ASSERT(mainMapMatrixData != NULL);
    Heap_Free(mainMapMatrixData);
}

int MainMapMatrixData_GetMapHeaderIDAtCoords(const MainMapMatrixData *mainMapMatrixData, const u32 x, const u32 y)
{
    return mainMapMatrixData->mapHeaderIDs[x + y * MAP_MATRIX_MAX_WIDTH];
}

int MapMatrixData_GetMapHeaderIDAtCoords(const int mapMatrixID, const u16 x, const u16 y)
{
    MapMatrixData mapMatrixData;
    MapMatrixData_Load(&mapMatrixData, mapMatrixID, 0);

    GF_ASSERT(x < mapMatrixData.width);
    GF_ASSERT(y < mapMatrixData.height);

    return mapMatrixData.mapHeaderIDs[y * mapMatrixData.width + x];
}

const u16 MapMatrix_GetLandDataIDByIndex(const int index, const MapMatrix *mapMatrix)
{
    GF_ASSERT(mapMatrix != NULL);
    return MapMatrix_GetLandDataIDByIndex2(index, mapMatrix);
}

void MapMatrix_RevealSpringPath(MapMatrix *mapMatrix)
{
    u16 *mapMatrixLandDataIDs = mapMatrix->data.landDataIDs;
    u8 *mapMatrixAltitudes = mapMatrix->data.altitudes;
    int mapMatrixHeight = mapMatrix->height;
    int mapMatrixWidth = mapMatrix->width;

    if (mapMatrix->matrixID != 0) {
        return;
    }

    static const u32 cells[][2] = { { 23, 21 }, { 24, 21 }, { 23, 22 }, { 24, 22 } };
    FieldDataMatrix matrix = { .width = mapMatrixWidth, .height = mapMatrixHeight };
    char error[FIELD_DATA_ERROR_SIZE];
    if (!FieldData_MatrixCoordsFit(&matrix, cells, NELEMS(cells), error, sizeof(error))) {
        ErrorHandling_ContentError("map_matrix", 0, error);
        return;
    }

    mapMatrixLandDataIDs[23 + mapMatrixWidth * 21] = 176;
    mapMatrixLandDataIDs[24 + mapMatrixWidth * 21] = 176;
    mapMatrixLandDataIDs[23 + mapMatrixWidth * 22] = 176;
    mapMatrixLandDataIDs[24 + mapMatrixWidth * 22] = 176;

    mapMatrixAltitudes[23 + mapMatrixWidth * 21] = 2;
    mapMatrixAltitudes[24 + mapMatrixWidth * 21] = 2;
    mapMatrixAltitudes[23 + mapMatrixWidth * 22] = 2;
    mapMatrixAltitudes[24 + mapMatrixWidth * 22] = 2;
}

void MapMatrix_RevealSeabreakPath(MapMatrix *mapMatrix)
{
    u16 *mapMatrixLandDataIDs = mapMatrix->data.landDataIDs;
    int mapMatrixHeight = mapMatrix->height;
    int mapMatrixWidth = mapMatrix->width;

    if (mapMatrix->matrixID != 0) {
        return;
    }

    static const u32 cells[][2] = { { 28, 15 }, { 27, 16 }, { 28, 16 }, { 27, 17 } };
    FieldDataMatrix matrix = { .width = mapMatrixWidth, .height = mapMatrixHeight };
    char error[FIELD_DATA_ERROR_SIZE];
    if (!FieldData_MatrixCoordsFit(&matrix, cells, NELEMS(cells), error, sizeof(error))) {
        ErrorHandling_ContentError("map_matrix", 0, error);
        return;
    }

    mapMatrixLandDataIDs[mapMatrixWidth * 15 + 28] = 119;
    mapMatrixLandDataIDs[mapMatrixWidth * 16 + 27] = 120;
    mapMatrixLandDataIDs[mapMatrixWidth * 16 + 28] = 121;
    mapMatrixLandDataIDs[mapMatrixWidth * 17 + 27] = 122;
}

void MapMatrix_MoveChateauFurniture(MapMatrix *mapMatrix, VarsFlags *varsFlags)
{
    static const struct {
        u16 mapID, movedMapID, flag;
    } sMoved[] = {
        { MAP_509, MAP_690, FLAG_OLD_CHATEAU_HALL_MOVED },
        { MAP_510, MAP_691, FLAG_OLD_CHATEAU_DINING_MOVED },
    };

    for (int i = 0; i < mapMatrix->width * mapMatrix->height; i++) {
        for (u32 j = 0; j < NELEMS(sMoved); j++) {
            if (mapMatrix->data.landDataIDs[i] == sMoved[j].mapID && VarsFlags_CheckFlag(varsFlags, sMoved[j].flag)) {
                mapMatrix->data.landDataIDs[i] = sMoved[j].movedMapID;
                break;
            }
        }
    }
}
