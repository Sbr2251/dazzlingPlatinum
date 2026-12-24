#include "port/archive_members.h"

#include <stdio.h>
#include <string.h>

static uint16_t LE16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static uint32_t LE32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int Fail(char *error, size_t errorSize, const char *what, uint32_t size)
{
    if (error != NULL && errorSize != 0) {
        snprintf(error, errorSize, "%s in a %u-byte member", what, size);
    }
    return 0;
}

int MessageMember_Entry(const uint8_t *bytes, uint32_t size, uint32_t entryID,
    uint32_t *offset, uint32_t *length, uint16_t *seed)
{
    uint32_t count, key, off, len;
    if (bytes == NULL || size < 4) return 0;
    count = LE16(bytes);
    if (count > (size - 4) / 8 || entryID >= count) return 0;
    *seed = LE16(bytes + 2);
    key = (*seed * 765u * (entryID + 1)) & 0xFFFF;
    key |= key << 16;
    off = LE32(bytes + 4 + entryID * 8) ^ key;
    len = LE32(bytes + 8 + entryID * 8) ^ key;
    // Length counts charcodes, and a game String counts them in a u16.
    // Check both before anyone multiplies or allocates anything.
    if (len == 0 || len > 65535 || off < 4 + count * 8 || off > size || len > (size - off) / 2) return 0;
    *offset = off;
    *length = len;
    return 1;
}

int MessageMember_Validate(const uint8_t *bytes, uint32_t size, char *error, size_t errorSize)
{
    uint32_t count, offset, length;
    uint16_t seed;
    if (bytes == NULL || size < 4) return Fail(error, errorSize, "message bank has no header", size);
    count = LE16(bytes);
    if (count == 0 || count > (size - 4) / 8) {
        return Fail(error, errorSize, "message bank entry table leaves the member", size);
    }
    for (uint32_t i = 0; i < count; i++) {
        if (!MessageMember_Entry(bytes, size, i, &offset, &length, &seed)) {
            return Fail(error, errorSize, "a message span leaves its bank", size);
        }
    }
    return 1;
}

int ScriptMember_Validate(const uint8_t *bytes, uint32_t size, char *error, size_t errorSize)
{
    uint32_t pos = 0, firstCode;
    if (bytes == NULL || size < 2) return Fail(error, errorSize, "script has no entry table", size);
    if (LE16(bytes) == 0xFD13) return 1; // a legitimately empty script
    firstCode = size;
    // Entries run until ScriptEntryEnd or, in maps that omit it, until the
    // table reaches the earliest code an entry points at.
    while (pos < firstCode) {
        int32_t relative;
        long long target;
        if (pos + 2 <= size && LE16(bytes + pos) == 0xFD13) return pos > 0;
        if (pos > size || size - pos < 4) return Fail(error, errorSize, "a script entry leaves the member", size);
        relative = (int32_t)LE32(bytes + pos);
        target = (long long)pos + 4 + relative;
        if (target < (long long)pos + 4 || target > (long long)size - 2) {
            return Fail(error, errorSize, "a script entry target leaves the member", size);
        }
        if ((uint32_t)target < firstCode) firstCode = (uint32_t)target;
        pos += 4;
    }
    if (pos == 0 || pos > firstCode) {
        return Fail(error, errorSize, "a script entry target leaves the member", size);
    }
    return 1;
}

/* NCGR byte order is 0xFEFF read little-endian, unlike NARC. */
int NcgrIcon_Validate(const uint8_t *bytes, uint32_t size, uint32_t payload)
{
    uint32_t pos, blocks;
    if (bytes == NULL || size < 16 || memcmp(bytes, "RGCN", 4) != 0 || LE16(bytes + 4) != 0xFEFF) return 0;
    pos = LE16(bytes + 12);
    blocks = LE16(bytes + 14);
    if (pos < 16 || blocks == 0) return 0;
    for (uint32_t i = 0; i < blocks; i++) {
        uint32_t blockSize;
        if (pos > size || size - pos < 8) return 0;
        blockSize = LE32(bytes + pos + 4);
        if (memcmp(bytes + pos, "RAHC", 4) == 0) {
            uint32_t data = pos + 8, szByte, raw;
            // The character header itself has to be present. A prefix read
            // may cut the block short, but never the payload it will upload.
            if (size - data < 24 || blockSize < 32) return 0;
            szByte = LE32(bytes + data + 16);
            raw = LE32(bytes + data + 20);
            return szByte >= payload && raw <= size - data && payload <= size - data - raw;
        }
        if (blockSize < 8 || blockSize > size - pos) return 0;
        pos += blockSize;
    }
    return 0;
}
