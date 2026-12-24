#include "field_data_validate.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "constants/init_script_types.h"

static BOOL FieldData_Fail(char *error, u32 errorSize, const char *format, ...)
{
    if (error != NULL && errorSize != 0) {
        va_list args;
        va_start(args, format);
        vsnprintf(error, errorSize, format, args);
        va_end(args);
    }

    return FALSE;
}

static u32 FieldData_Read16(const u8 *bytes)
{
    return (u32)bytes[0] | ((u32)bytes[1] << 8);
}

static u32 FieldData_Read32(const u8 *bytes)
{
    return (u32)bytes[0] | ((u32)bytes[1] << 8) | ((u32)bytes[2] << 16) | ((u32)bytes[3] << 24);
}

BOOL FieldData_ValidateMatrix(const u8 *bytes, u32 size, u32 maxWidth, u32 maxHeight, u32 maxCells, u32 maxPrefixLen, FieldDataMatrix *matrix, char *error, u32 errorSize)
{
    memset(matrix, 0, sizeof(*matrix));

    if (size < 5) {
        return FieldData_Fail(error, errorSize, "matrix member is %u bytes, too small for its 5-byte header", size);
    }

    matrix->width = bytes[0];
    matrix->height = bytes[1];
    matrix->hasMapHeaderIDs = bytes[2] != 0;
    matrix->hasAltitudes = bytes[3] != 0;
    matrix->modelNamePrefixLen = bytes[4];

    if (bytes[2] > 1 || bytes[3] > 1) {
        return FieldData_Fail(error, errorSize, "matrix section flags are %u and %u, not 0 or 1", bytes[2], bytes[3]);
    }
    if (matrix->width == 0 || matrix->height == 0) {
        return FieldData_Fail(error, errorSize, "matrix is %ux%u, and an empty grid is not a placeholder", matrix->width, matrix->height);
    }
    if (matrix->width > maxWidth || matrix->height > maxHeight) {
        return FieldData_Fail(error, errorSize, "matrix is %ux%u, past the %ux%u the runtime arrays hold", matrix->width, matrix->height, maxWidth, maxHeight);
    }

    matrix->cells = matrix->width * matrix->height;
    if (matrix->cells > maxCells) {
        return FieldData_Fail(error, errorSize, "matrix has %u cells, past the %u the runtime arrays hold", matrix->cells, maxCells);
    }
    if (matrix->modelNamePrefixLen > maxPrefixLen) {
        return FieldData_Fail(error, errorSize, "model name prefix is %u bytes, past its %u-byte field", matrix->modelNamePrefixLen, maxPrefixLen);
    }

    // Each optional section has to be present in full or absent in full, and
    // the land IDs end the member exactly. A truncated optional section
    // otherwise just shifts every later copy into the next archive member.
    u64 offset = 5 + (u64)matrix->modelNamePrefixLen;
    matrix->mapHeaderIDsOffset = (u32)offset;
    if (matrix->hasMapHeaderIDs) {
        offset += (u64)matrix->cells * 2;
    }
    matrix->altitudesOffset = (u32)offset;
    if (matrix->hasAltitudes) {
        offset += matrix->cells;
    }
    matrix->landDataIDsOffset = (u32)offset;
    offset += (u64)matrix->cells * 2;

    if (offset != size) {
        return FieldData_Fail(error, errorSize, "matrix sections end at %llu bytes, but the member is %u bytes", (unsigned long long)offset, size);
    }

    return TRUE;
}

BOOL FieldData_ValidateMainMatrix(const FieldDataMatrix *matrix, u32 width, u32 height, char *error, u32 errorSize)
{
    // The town map reader copies a whole grid of headers in one go and then
    // indexes it with the full width, so matrix 0 can't quietly shrink or
    // drop its header section the way an ordinary interior matrix can.
    if (matrix->width != width || matrix->height != height || !matrix->hasMapHeaderIDs) {
        return FieldData_Fail(error, errorSize, "main matrix is %ux%u with %s header section, not %ux%u with one", matrix->width, matrix->height, matrix->hasMapHeaderIDs ? "a" : "no", width, height);
    }

    return TRUE;
}

BOOL FieldData_MatrixCoordsFit(const FieldDataMatrix *matrix, const u32 (*coords)[2], u32 coordCount, char *error, u32 errorSize)
{
    for (u32 i = 0; i < coordCount; i++) {
        if (coords[i][0] >= matrix->width || coords[i][1] >= matrix->height) {
            return FieldData_Fail(error, errorSize, "reveal cell (%u, %u) is outside the %ux%u matrix", coords[i][0], coords[i][1], matrix->width, matrix->height);
        }
    }

    return TRUE;
}

BOOL FieldData_ValidateZoneEvents(const u8 *bytes, u32 size, u32 capacity, const u32 strides[4], u32 counts[4], u32 offsets[4], char *error, u32 errorSize)
{
    static const char *const names[4] = { "bg", "object", "warp", "coord" };

    if (size > capacity) {
        return FieldData_Fail(error, errorSize, "zone events are %u bytes, past the %u-byte buffer", size, capacity);
    }

    u64 offset = 0;
    for (u32 i = 0; i < 4; i++) {
        if (offset + 4 > size) {
            return FieldData_Fail(error, errorSize, "zone events end inside the %s event count", names[i]);
        }

        counts[i] = FieldData_Read32(bytes + offset);
        offset += 4;
        offsets[i] = (u32)offset;

        // A legal member size says nothing about the counts inside it, and a
        // forged count in the first section would walk the parser off the
        // end before it ever reached the other three.
        u64 span = (u64)counts[i] * strides[i];
        if (span > size - offset) {
            return FieldData_Fail(error, errorSize, "%u %s events need %llu bytes, but only %llu remain", counts[i], names[i], (unsigned long long)span, (unsigned long long)(size - offset));
        }
        offset += span;
    }

    if (offset != size) {
        return FieldData_Fail(error, errorSize, "zone event sections end at %llu bytes, but the member is %u bytes", (unsigned long long)offset, size);
    }

    return TRUE;
}

BOOL FieldData_ValidateInitScripts(const u8 *bytes, u32 size, u32 capacity, char *error, u32 errorSize)
{
    if (size > capacity) {
        return FieldData_Fail(error, errorSize, "init scripts are %u bytes, past the %u-byte buffer", size, capacity);
    }
    if (size == 0) {
        return FieldData_Fail(error, errorSize, "init scripts are empty, with no entry terminator");
    }

    // Entries are a type byte and four bytes of script ID or frame-table
    // offset, closed by a zero byte. The runtime walks this table on every
    // frame of input, so the terminator has to be inside the member itself
    // rather than in whatever the buffer happened to hold before.
    u32 offset = 0;

    while (TRUE) {
        if (offset >= size) {
            return FieldData_Fail(error, errorSize, "init script entries have no terminator inside %u bytes", size);
        }
        u8 type = bytes[offset];
        if (type == 0) {
            offset++;
            break;
        }
        if (type < INIT_SCRIPT_ON_FRAME_TABLE || type > INIT_SCRIPT_ON_LOAD) {
            return FieldData_Fail(error, errorSize, "init script entry at %u has unknown type %u", offset, type);
        }
        if (size - offset < 5) {
            return FieldData_Fail(error, errorSize, "init script entry at %u is cut short", offset);
        }
        if (type == INIT_SCRIPT_ON_FRAME_TABLE) {
            // FieldSystem_GetFrameTableInitScriptID reads this into a u32
            // and adds it to the pointer past the entry, so a small backward
            // displacement is four gigabytes forward to the game. Widen the
            // same unsigned value before adding anything.
            u32 tableOffset = FieldData_Read32(bytes + offset + 1);
            if (tableOffset == 0) {
                offset += 5;
                continue;
            }
            u64 table = (u64)offset + 5 + tableOffset;
            if (table >= size) {
                return FieldData_Fail(error, errorSize, "frame table for the entry at %u lands at %llu, outside %u bytes", offset, (unsigned long long)table, size);
            }
            u32 check = (u32)table;
            while (TRUE) {
                if (check >= size) {
                    return FieldData_Fail(error, errorSize, "frame table at %u has no terminator inside %u bytes", (u32)table, size);
                }
                if (bytes[check] == 0) {
                    break;
                }
                if (size - check < 6) {
                    return FieldData_Fail(error, errorSize, "frame table check at %u is cut short", check);
                }
                check += 6;
            }
        }
        offset += 5;
    }

    return TRUE;
}

BOOL FieldData_ValidatePropSection(s32 size, u32 recordSize, u32 maxRecords, u32 *recordCount, char *error, u32 errorSize)
{
    if (size < 0) {
        return FieldData_Fail(error, errorSize, "prop section size is %d", size);
    }
    if ((u32)size % recordSize != 0) {
        return FieldData_Fail(error, errorSize, "prop section is %d bytes, not a whole number of %u-byte records", size, recordSize);
    }

    *recordCount = (u32)size / recordSize;
    if (*recordCount > maxRecords) {
        return FieldData_Fail(error, errorSize, "prop section has %u records, past the %u the field holds", *recordCount, maxRecords);
    }

    return TRUE;
}

BOOL FieldData_ValidateLandHeader(u32 memberSize, u32 headerSize, const FieldDataLandSections *sections, u32 terrainAttributesSize, u32 propRecordSize, u32 maxProps, u32 modelCapacity, u32 bdhcHeaderSize, char *error, u32 errorSize)
{
    if (memberSize < headerSize) {
        return FieldData_Fail(error, errorSize, "land member is %u bytes, too small for its %u-byte header", memberSize, headerSize);
    }
    if (sections->terrainAttributesSize < 0 || sections->mapModelSize < 0 || sections->bdhcSize < 0) {
        return FieldData_Fail(error, errorSize, "land section sizes are %d, %d, %d and %d, and one is negative", sections->terrainAttributesSize, sections->mapPropsSize, sections->mapModelSize, sections->bdhcSize);
    }

    u32 propCount;
    if (!FieldData_ValidatePropSection(sections->mapPropsSize, propRecordSize, maxProps, &propCount, error, errorSize)) {
        return FALSE;
    }
    if ((u32)sections->terrainAttributesSize != terrainAttributesSize) {
        return FieldData_Fail(error, errorSize, "terrain attributes are %d bytes, not the %u every reader steps over", sections->terrainAttributesSize, terrainAttributesSize);
    }
    if (sections->mapModelSize < 4) {
        return FieldData_Fail(error, errorSize, "map model is %d bytes, too small to say what it is", sections->mapModelSize);
    }
    if ((u32)sections->mapModelSize > modelCapacity) {
        return FieldData_Fail(error, errorSize, "map model section is %d bytes, past the %u-byte model buffer", sections->mapModelSize, modelCapacity);
    }
    if ((u32)sections->bdhcSize < bdhcHeaderSize) {
        return FieldData_Fail(error, errorSize, "BDHC section is %d bytes, too small for its %u-byte header", sections->bdhcSize, bdhcHeaderSize);
    }

    u64 total = (u64)headerSize + (u32)sections->terrainAttributesSize + (u32)sections->mapPropsSize + (u32)sections->mapModelSize + (u32)sections->bdhcSize;
    if (total != memberSize) {
        return FieldData_Fail(error, errorSize, "land sections add up to %llu bytes, but the member is %u bytes", (unsigned long long)total, memberSize);
    }

    return TRUE;
}

BOOL FieldData_ValidateMapModelHeader(const u8 *bytes, u32 size, u32 capacity, BOOL *compressed, u32 *outputSize, char *error, u32 errorSize)
{
    if (size < 4) {
        return FieldData_Fail(error, errorSize, "map model is %u bytes, too small to say what it is", size);
    }
    if (size > capacity) {
        return FieldData_Fail(error, errorSize, "map model section is %u bytes, past the %u-byte model buffer", size, capacity);
    }

    if (memcmp(bytes, "BMD0", 4) == 0) {
        *compressed = FALSE;
        *outputSize = size;
        return TRUE;
    }
    if (bytes[0] != 0x10) {
        return FieldData_Fail(error, errorSize, "map model starts with %02x %02x %02x %02x, which is neither BMD0 nor LZ10", bytes[0], bytes[1], bytes[2], bytes[3]);
    }

    *compressed = TRUE;
    *outputSize = FieldData_Read32(bytes) >> 8;
    if (*outputSize < 4 || *outputSize > capacity) {
        return FieldData_Fail(error, errorSize, "LZ10 map model expands to %u bytes, outside 4..%u", *outputSize, capacity);
    }

    return TRUE;
}

BOOL FieldData_ValidateLZ10(const u8 *bytes, u32 size, u32 capacity, char *error, u32 errorSize)
{
    BOOL compressed;
    u32 outputSize;
    if (!FieldData_ValidateMapModelHeader(bytes, size, capacity, &compressed, &outputSize, error, errorSize)) {
        return FALSE;
    }
    if (!compressed) {
        return FieldData_Fail(error, errorSize, "map model is plain, not the LZ10 stream the loader expected");
    }

    // Walk the tokens the way MI_UncompressLZ8 does. That routine trusts the
    // stream completely, so the source span, every back-reference and the
    // exact output length all have to be settled before it runs.
    u32 source = 4;
    u32 output = 0;
    u32 margin = 0;

    while (output < outputSize) {
        if (source >= size) {
            return FieldData_Fail(error, errorSize, "LZ10 stream ends after %u of %u output bytes", output, outputSize);
        }
        u8 flags = bytes[source++];
        for (u32 bit = 0; bit < 8 && output < outputSize; bit++) {
            if (flags & (0x80 >> bit)) {
                if (size - source < 2) {
                    return FieldData_Fail(error, errorSize, "LZ10 back-reference at %u is cut short", source);
                }
                u32 length = (bytes[source] >> 4) + 3;
                u32 displacement = (((u32)(bytes[source] & 0xF) << 8) | bytes[source + 1]) + 1;
                source += 2;
                if (displacement > output) {
                    return FieldData_Fail(error, errorSize, "LZ10 back-reference reaches %u bytes back after only %u output bytes", displacement, output);
                }
                if (length > outputSize - output) {
                    return FieldData_Fail(error, errorSize, "LZ10 back-reference writes %u bytes past the %u-byte output", length - (outputSize - output), outputSize);
                }
                output += length;
            } else {
                if (source >= size) {
                    return FieldData_Fail(error, errorSize, "LZ10 stream ends after %u of %u output bytes", output, outputSize);
                }
                source++;
                output++;
            }

            // The in-place decompression is safe only while its writes stay
            // behind the bytes it has already read.
            if (output > source && output - source > margin) {
                margin = output - source;
            }
        }
    }

    if (size - source >= 4) {
        return FieldData_Fail(error, errorSize, "LZ10 stream leaves %u bytes unread, more than alignment padding", size - source);
    }
    for (u32 i = source; i < size; i++) {
        if (bytes[i] != 0) {
            return FieldData_Fail(error, errorSize, "LZ10 padding at %u is %02x, not zero", i, bytes[i]);
        }
    }
    if (capacity - size < margin) {
        return FieldData_Fail(error, errorSize, "LZ10 model needs a %u-byte in-place margin, but the buffer leaves %u", margin, capacity - size);
    }

    return TRUE;
}

// The BDHC file layout: six u16 counts after the magic, then the arrays in
// this order. BDHC_PrepareBuffers lays the same arrays out in its buffer.
static const u32 sBDHCStrides[6] = { 8, 12, 4, 8, 8, 2 };
static const char *const sBDHCNames[6] = { "points", "normals", "constants", "plates", "strips", "access list entries" };

BOOL FieldData_ValidateBDHCHeader(const u8 *bytes, u32 sectionSize, u32 capacity, FieldDataBDHC *bdhc, char *error, u32 errorSize)
{
    if (sectionSize < 16) {
        return FieldData_Fail(error, errorSize, "BDHC section is %u bytes, too small for its 16-byte header", sectionSize);
    }
    if (memcmp(bytes, "BDHC", 4) != 0) {
        return FieldData_Fail(error, errorSize, "BDHC section starts with %02x %02x %02x %02x, not BDHC", bytes[0], bytes[1], bytes[2], bytes[3]);
    }

    u64 expanded = 0;
    for (u32 i = 0; i < 6; i++) {
        bdhc->counts[i] = FieldData_Read16(bytes + 4 + i * 2);
        expanded += (u64)bdhc->counts[i] * sBDHCStrides[i];
    }
    bdhc->expandedSize = (u32)expanded;

    if (expanded > capacity) {
        return FieldData_Fail(error, errorSize, "BDHC arrays expand to %llu bytes, past the %u-byte buffer", (unsigned long long)expanded, capacity);
    }
    if (16 + expanded != sectionSize) {
        return FieldData_Fail(error, errorSize, "BDHC counts need %llu bytes, but the section is %u bytes", (unsigned long long)(16 + expanded), sectionSize);
    }

    return TRUE;
}

BOOL FieldData_ValidateBDHCIndices(const u8 *expanded, const FieldDataBDHC *bdhc, char *error, u32 errorSize)
{
    u32 offsets[6];
    u32 offset = 0;
    for (u32 i = 0; i < 6; i++) {
        offsets[i] = offset;
        offset += bdhc->counts[i] * sBDHCStrides[i];
    }

    // Height lookup follows strip -> access list -> plate -> point, normal
    // and constant without checking any of those indices, so a forged one is
    // a read outside the buffer on the first step onto the block.
    for (u32 i = 0; i < bdhc->counts[3]; i++) {
        const u8 *plate = expanded + offsets[3] + i * 8;
        const u32 targets[4] = { 0, 0, 1, 2 };
        for (u32 j = 0; j < 4; j++) {
            u32 index = FieldData_Read16(plate + j * 2);
            if (index >= bdhc->counts[targets[j]]) {
                return FieldData_Fail(error, errorSize, "BDHC plate %u points at %s %u of %u", i, sBDHCNames[targets[j]], index, bdhc->counts[targets[j]]);
            }
        }
    }
    for (u32 i = 0; i < bdhc->counts[4]; i++) {
        const u8 *strip = expanded + offsets[4] + i * 8;
        u32 count = FieldData_Read16(strip + 4);
        u32 start = FieldData_Read16(strip + 6);
        if (start > bdhc->counts[5] || count > bdhc->counts[5] - start) {
            return FieldData_Fail(error, errorSize, "BDHC strip %u reads access entries %u..%u of %u", i, start, start + count, bdhc->counts[5]);
        }
    }
    for (u32 i = 0; i < bdhc->counts[5]; i++) {
        u32 plate = FieldData_Read16(expanded + offsets[5] + i * 2);
        if (plate >= bdhc->counts[3]) {
            return FieldData_Fail(error, errorSize, "BDHC access entry %u points at plate %u of %u", i, plate, bdhc->counts[3]);
        }
    }

    return TRUE;
}

static BOOL FieldData_Span(u32 size, u64 offset, u64 length)
{
    return offset <= size && length <= size - offset;
}


static BOOL FieldData_Dict(const u8 *x, u32 size, u64 at, u64 end, u32 *count, u32 *entry, u32 *unit)
{
    if (!FieldData_Span(size, at, 8) || at + 8 > end) return FALSE;
    *count = x[at + 1];
    u64 dictSize = FieldData_Read16(x + at + 2);
    u64 e = at + FieldData_Read16(x + at + 6);
    if (!FieldData_Span(size, at, dictSize) || at + dictSize > end || !FieldData_Span(size, e, 4)) return FALSE;
    *unit = FieldData_Read16(x + e);
    u64 name = e + FieldData_Read16(x + e + 2);
    if (*unit < 4 || e + 4 + (u64)*unit * *count > at + dictSize || name + 16ULL * *count > at + dictSize) return FALSE;
    *entry = (u32)e;
    return TRUE;
}

static BOOL FieldData_ValidateInnerModel(const u8 *x, u32 size, char *error, u32 errorSize)
{
    if (size < 64) {
        return FieldData_Fail(error, errorSize, "inner map model is %u bytes, too small for its fixed header", size);
    }
    u32 sbc = FieldData_Read32(x + 4), mat = FieldData_Read32(x + 8);
    u32 shp = FieldData_Read32(x + 12), evp = FieldData_Read32(x + 16);
    if (!(64 <= sbc && sbc < mat && mat < shp && shp <= evp && evp <= size) || !x[23] || !x[24] || !x[25]) {
        return FieldData_Fail(error, errorSize, "inner map model sections %u/%u/%u/%u are outside its %u bytes", sbc, mat, shp, evp, size);
    }
    u32 count, entry, unit;
    if (!FieldData_Dict(x, size, 64, sbc, &count, &entry, &unit) || count != x[23]) goto bad;
    for (u32 i = 0; i < count; i++) {
        if (64ULL + FieldData_Read32(x + entry + 4 + i * unit) + 4 > sbc) goto bad;
    }
    if (mat + 4 > shp || !FieldData_Dict(x, size, mat + 4, shp, &count, &entry, &unit) || count != x[24]) goto bad;
    for (u32 i = 0; i < count; i++) {
        u64 a = (u64)mat + FieldData_Read32(x + entry + 4 + i * unit);
        if (!FieldData_Span(size, a, 40) || a + 40 > shp || FieldData_Read16(x + a + 2) < 40
            || a + FieldData_Read16(x + a + 2) > shp) goto bad;
    }
    for (u32 k = 0; k < 2; k++) {
        u64 dict = (u64)mat + FieldData_Read16(x + mat + k * 2);
        if (!FieldData_Dict(x, size, dict, shp, &count, &entry, &unit)) goto bad;
        for (u32 i = 0; i < count; i++) {
            const u8 *d = x + entry + 4 + i * unit;
            u64 list = (u64)mat + FieldData_Read16(d);
            if (list + d[2] > shp) goto bad;
            for (u32 j = 0; j < d[2]; j++) if (x[list + j] >= x[24]) goto bad;
        }
    }
    if (!FieldData_Dict(x, size, shp, evp, &count, &entry, &unit) || count != x[25]) goto bad;
    for (u32 i = 0; i < count; i++) {
        u64 a = (u64)shp + FieldData_Read32(x + entry + 4 + i * unit);
        if (!FieldData_Span(size, a, 16) || a + 16 > evp
            || a + FieldData_Read32(x + a + 8) + (u64)FieldData_Read32(x + a + 12) > evp) goto bad;
    }
    return TRUE;
bad:
    return FieldData_Fail(error, errorSize, "inner map model dictionary or section data is outside its %u bytes", size);
}

BOOL FieldData_ValidateNsbmd(const u8 *bytes, u32 size, char *error, u32 errorSize)
{
    // NNS_G3dGetMdlSet trusts headerSize and the first block offset on
    // sight, and texture binding follows them before anything else looks at
    // the model. The container therefore has to be whole against the real
    // plain or expanded span, never against its own declared length alone.
    if (size < 16 || memcmp(bytes, "BMD0", 4) != 0) {
        return FieldData_Fail(error, errorSize, "map model is %u bytes, too small for an NSBMD container", size);
    }
    if (FieldData_Read16(bytes + 4) != 0xFEFF || FieldData_Read16(bytes + 6) != 2) {
        return FieldData_Fail(error, errorSize, "map model has byte order %04x and version %u, not the NSBMD the binder reads", FieldData_Read16(bytes + 4), FieldData_Read16(bytes + 6));
    }
    u32 declared = FieldData_Read32(bytes + 8);
    if (declared != size) {
        return FieldData_Fail(error, errorSize, "map model declares %u bytes, but its span holds %u", declared, size);
    }
    u32 headerSize = FieldData_Read16(bytes + 12);
    u32 blocks = FieldData_Read16(bytes + 14);
    if (headerSize < 16 || blocks == 0 || !FieldData_Span(size, headerSize, (u64)blocks * 4)) {
        return FieldData_Fail(error, errorSize, "map model block table at %u with %u blocks is outside %u bytes", headerSize, blocks, size);
    }
    u32 modelSet = 0;
    for (u32 i = 0; i < blocks; i++) {
        u32 block = FieldData_Read32(bytes + headerSize + i * 4);
        if (!FieldData_Span(size, block, 8)) {
            return FieldData_Fail(error, errorSize, "map model block %u at %u is outside %u bytes", i, block, size);
        }
        u32 blockSize = FieldData_Read32(bytes + block + 4);
        if (blockSize < 8 || !FieldData_Span(size, block, blockSize)) {
            return FieldData_Fail(error, errorSize, "map model block %u needs %u bytes at %u, outside %u bytes", i, blockSize, block, size);
        }
        if (i == 0) {
            modelSet = block;
            if (memcmp(bytes + block, "MDL0", 4) != 0) {
                return FieldData_Fail(error, errorSize, "map model's first block is not MDL0");
            }
        }
    }

    u32 blockSize = FieldData_Read32(bytes + modelSet + 4);
    u64 dict = (u64)modelSet + 8;
    if (!FieldData_Span(size, dict, 8) || blockSize < 16) {
        return FieldData_Fail(error, errorSize, "map model MDL0 has no whole dictionary");
    }
    u32 entries = bytes[dict + 1];
    u32 dictSize = FieldData_Read16(bytes + dict + 2);
    u64 entry = dict + FieldData_Read16(bytes + dict + 6);
    if (entries != 1 || !FieldData_Span(size, dict, dictSize) || dict + dictSize > (u64)modelSet + blockSize
        || !FieldData_Span(size, entry, 4)) {
        return FieldData_Fail(error, errorSize, "map model dictionary holds %u entries in %u bytes, not one whole entry", entries, dictSize);
    }
    u32 unit = FieldData_Read16(bytes + entry);
    u64 name = entry + FieldData_Read16(bytes + entry + 2);
    if (unit < 4 || !FieldData_Span(size, entry + 4, unit) || !FieldData_Span(size, name, 16)
        || entry + 4 + unit > dict + dictSize || name + 16 > dict + dictSize) {
        return FieldData_Fail(error, errorSize, "map model dictionary entry or name is outside its dictionary");
    }
    u64 model = (u64)modelSet + FieldData_Read32(bytes + entry + 4);
    if (!FieldData_Span(size, model, 16)) {
        return FieldData_Fail(error, errorSize, "map model itself at %llu is outside %u bytes", (unsigned long long)model, size);
    }
    u32 modelSize = FieldData_Read32(bytes + model);
    if (modelSize < 16 || !FieldData_Span(size, model, modelSize) || model + modelSize > (u64)modelSet + blockSize) {
        return FieldData_Fail(error, errorSize, "map model itself needs %u bytes at %llu, outside its MDL0 block", modelSize, (unsigned long long)model);
    }
    return FieldData_ValidateInnerModel(bytes + model, modelSize, error, errorSize);
}

BOOL FieldData_ValidateSeparateTerrain(const u16 *landDataIDs, u32 cells, u32 expectedBlocks, u32 maxCells, u32 maxBlocks, u16 *distinct, u8 *blockIndices, char *error, u32 errorSize)
{
    // Only the modes that preload attributes pay this cap. Ordinary maps
    // stream their blocks and keep the full matrix limit.
    if (cells > maxCells) {
        return FieldData_Fail(error, errorSize, "separate terrain matrix has %u cells, past the %u its index holds", cells, maxCells);
    }
    if (expectedBlocks == 0 || expectedBlocks > maxBlocks) {
        return FieldData_Fail(error, errorSize, "separate terrain mode expects %u blocks, past the %u it holds", expectedBlocks, maxBlocks);
    }
    u32 count = 0;
    for (u32 i = 0; i < cells; i++) {
        u32 at = count;
        for (u32 j = 0; j < count; j++) {
            if (distinct[j] == landDataIDs[i]) {
                at = j;
                break;
            }
        }
        if (at == count) {
            if (count >= maxBlocks) {
                return FieldData_Fail(error, errorSize, "separate terrain matrix has more than %u distinct land blocks", maxBlocks);
            }
            distinct[count++] = landDataIDs[i];
        }
        blockIndices[i] = (u8)at;
    }
    if (count != expectedBlocks) {
        return FieldData_Fail(error, errorSize, "separate terrain matrix has %u distinct land blocks, but its mode reads %u", count, expectedBlocks);
    }
    return TRUE;
}
