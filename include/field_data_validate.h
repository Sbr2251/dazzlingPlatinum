#ifndef POKEPLATINUM_FIELD_DATA_VALIDATE_H
#define POKEPLATINUM_FIELD_DATA_VALIDATE_H

/*
 * Bounds checks for the field archives the game loads while a map comes up.
 * Each function reads only the bytes its caller says are there, works out
 * every span the data implies, and either accepts the whole thing or writes
 * one specific problem into the caller's buffer. Nothing here clamps a count
 * or repairs a section: a caller that gets FALSE stops the load, because
 * publishing half a map would be worse than not publishing it at all.
 *
 * The functions are pure so the host test can drive them with forged assets.
 */

#define FIELD_DATA_ERROR_SIZE 192

typedef struct FieldDataMatrix {
    u32 width;
    u32 height;
    u32 cells;
    BOOL hasMapHeaderIDs;
    BOOL hasAltitudes;
    u32 modelNamePrefixLen;
    u32 mapHeaderIDsOffset;
    u32 altitudesOffset;
    u32 landDataIDsOffset;
} FieldDataMatrix;

typedef struct FieldDataLandSections {
    s32 terrainAttributesSize;
    s32 mapPropsSize;
    s32 mapModelSize;
    s32 bdhcSize;
} FieldDataLandSections;

typedef struct FieldDataBDHC {
    u32 counts[6]; // points, normals, constants, plates, strips, access list
    u32 expandedSize;
} FieldDataBDHC;

BOOL FieldData_ValidateMatrix(const u8 *bytes, u32 size, u32 maxWidth, u32 maxHeight, u32 maxCells, u32 maxPrefixLen, FieldDataMatrix *matrix, char *error, u32 errorSize);
BOOL FieldData_ValidateMainMatrix(const FieldDataMatrix *matrix, u32 width, u32 height, char *error, u32 errorSize);
BOOL FieldData_MatrixCoordsFit(const FieldDataMatrix *matrix, const u32 (*coords)[2], u32 coordCount, char *error, u32 errorSize);
BOOL FieldData_ValidateZoneEvents(const u8 *bytes, u32 size, u32 capacity, const u32 strides[4], u32 counts[4], u32 offsets[4], char *error, u32 errorSize);
BOOL FieldData_ValidateInitScripts(const u8 *bytes, u32 size, u32 capacity, char *error, u32 errorSize);
BOOL FieldData_ValidatePropSection(s32 size, u32 recordSize, u32 maxRecords, u32 *recordCount, char *error, u32 errorSize);
BOOL FieldData_ValidateLandHeader(u32 memberSize, u32 headerSize, const FieldDataLandSections *sections, u32 terrainAttributesSize, u32 propRecordSize, u32 maxProps, u32 modelCapacity, u32 bdhcHeaderSize, char *error, u32 errorSize);
BOOL FieldData_ValidateMapModelHeader(const u8 *bytes, u32 size, u32 capacity, BOOL *compressed, u32 *outputSize, char *error, u32 errorSize);
BOOL FieldData_ValidateLZ10(const u8 *bytes, u32 size, u32 capacity, char *error, u32 errorSize);
BOOL FieldData_ValidateBDHCHeader(const u8 *bytes, u32 sectionSize, u32 capacity, FieldDataBDHC *bdhc, char *error, u32 errorSize);
BOOL FieldData_ValidateBDHCIndices(const u8 *expanded, const FieldDataBDHC *bdhc, char *error, u32 errorSize);

BOOL FieldData_ValidateNsbmd(const u8 *bytes, u32 size, char *error, u32 errorSize);
BOOL FieldData_ValidateSeparateTerrain(const u16 *landDataIDs, u32 cells, u32 expectedBlocks, u32 maxCells, u32 maxBlocks, u16 *distinct, u8 *blockIndices, char *error, u32 errorSize);

#endif // POKEPLATINUM_FIELD_DATA_VALIDATE_H
