#include "field_data_load.h"

#include <nitro.h>

#include "constants/field/bdhc.h"
#include "constants/field/field_data.h"
#include "constants/field/map.h"

#include "error_handling.h"

void FieldData_LoadLandHeader(NARC *landDataNARC, int landDataID, FieldDataLandSections *sections)
{
    char error[FIELD_DATA_ERROR_SIZE];

    if (landDataNARC == NULL || landDataID < 0 || landDataID >= NARC_GetFileCount(landDataNARC)) {
        ErrorHandling_ContentError("land_data", landDataID, "matrix names a land member the archive does not hold");
        return;
    }

    u32 memberSize = NARC_GetMemberSize(landDataNARC, landDataID);
    if (memberSize < 16) {
        ErrorHandling_ContentError("land_data", landDataID, "land member is too small for its 16-byte header");
        return;
    }

    int buffer[4];
    NARC_ReadFromMember(landDataNARC, landDataID, 0, sizeof(buffer), buffer);
    sections->terrainAttributesSize = buffer[0];
    sections->mapPropsSize = buffer[1];
    sections->mapModelSize = buffer[2];
    sections->bdhcSize = buffer[3];

    if (!FieldData_ValidateLandHeader(memberSize, sizeof(buffer), sections, TERRAIN_ATTRIBUTES_SIZE, FIELD_MAP_PROP_FILE_SIZE, FIELD_MAX_LOADED_MAP_PROPS, FIELD_MAP_MODEL_FILE_SIZE, BDHC_HEADER_SIZE, error, sizeof(error))) {
        ErrorHandling_ContentError("land_data", landDataID, error);
        return;
    }

    // Peek at both headers without moving the cursor. Every variant then
    // stops on the same malformed member, including readers that only copy
    // attributes or skip props, and it stops before terrain reaches a slot.
    u32 modelOffset = sizeof(buffer) + sections->terrainAttributesSize + sections->mapPropsSize;
    u32 cursor = NARC_GetCursor(landDataNARC);
    u8 modelHeader[4];
    u8 bdhcHeader[BDHC_HEADER_SIZE];
    NARC_ReadFromMember(landDataNARC, landDataID, modelOffset, sizeof(modelHeader), modelHeader);
    NARC_ReadFromMember(landDataNARC, landDataID, modelOffset + sections->mapModelSize, sizeof(bdhcHeader), bdhcHeader);
    NARC_SetCursor(landDataNARC, cursor);

    BOOL compressed;
    u32 modelOutputSize;
    FieldDataBDHC bdhc;
    if (!FieldData_ValidateMapModelHeader(modelHeader, sections->mapModelSize, FIELD_MAP_MODEL_FILE_SIZE, &compressed, &modelOutputSize, error, sizeof(error))
        || !FieldData_ValidateBDHCHeader(bdhcHeader, sections->bdhcSize, BDHC_BUFFER_SIZE, &bdhc, error, sizeof(error))) {
        ErrorHandling_ContentError("land_data", landDataID, error);
    }
}
