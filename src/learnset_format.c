#include "learnset_format.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static int Fail(char *error, size_t errorSize, const char *fmt, ...)
{
    if (error != NULL && errorSize != 0) {
        va_list args;
        va_start(args, fmt);
        vsnprintf(error, errorSize, fmt, args);
        va_end(args);
    }
    return 0;
}

size_t Learnset_EncodedSize(size_t count)
{
    return LEARNSET_HEADER_SIZE + count * LEARNSET_ENTRY_SIZE;
}

static int CheckEntry(SpeciesLearnsetEntry entry, size_t i, unsigned int maxMoves, char *error, size_t errorSize)
{
    if (entry.level < LEARNSET_MIN_LEVEL || entry.level > LEARNSET_MAX_LEVEL) {
        return Fail(error, errorSize, "entry %zu learns at level %u, outside %d..%d",
            i, entry.level, LEARNSET_MIN_LEVEL, LEARNSET_MAX_LEVEL);
    }
    if (entry.move == 0 || entry.move >= 0xFFFE || entry.move >= maxMoves) {
        return Fail(error, errorSize, "entry %zu names move %u, which isn't a move below %u",
            i, entry.move, maxMoves);
    }
    return 1;
}

static int CheckCount(size_t count, char *error, size_t errorSize)
{
    if (count > MAX_LEARNSET_ENTRIES) {
        return Fail(error, errorSize,
            "%zu level-up moves don't fit: the reminder list counts its rows in a byte, Cancel included, so %d is the limit",
            count, MAX_LEARNSET_ENTRIES);
    }
    return 1;
}

int Learnset_Encode(const SpeciesLearnsetEntry *entries, size_t count, unsigned int maxMoves,
    unsigned char *out, size_t capacity, size_t *size, char *error, size_t errorSize)
{
    if (!CheckCount(count, error, errorSize)) {
        return 0;
    }
    for (size_t i = 0; i < count; i++) {
        if (!CheckEntry(entries[i], i, maxMoves, error, errorSize)) {
            return 0;
        }
    }
    if (capacity < Learnset_EncodedSize(count)) {
        return Fail(error, errorSize, "a %zu-entry learnset needs %zu bytes, not %zu",
            count, Learnset_EncodedSize(count), capacity);
    }
    memcpy(out, "WOT2", 4);
    out[4] = LEARNSET_FORMAT_VERSION;
    out[5] = LEARNSET_FORMAT_VERSION >> 8;
    out[6] = (unsigned char)count;
    out[7] = (unsigned char)(count >> 8);
    for (size_t i = 0; i < count; i++) {
        unsigned char *p = out + LEARNSET_HEADER_SIZE + i * LEARNSET_ENTRY_SIZE;
        p[0] = (unsigned char)entries[i].level;
        p[1] = (unsigned char)(entries[i].level >> 8);
        p[2] = (unsigned char)entries[i].move;
        p[3] = (unsigned char)(entries[i].move >> 8);
    }
    if (size != NULL) {
        *size = Learnset_EncodedSize(count);
    }
    return 1;
}

int Learnset_Decode(const unsigned char *bytes, size_t size, unsigned int maxMoves,
    SpeciesLearnsetEntry *out, size_t capacity, size_t *count, char *error, size_t errorSize)
{
    unsigned int version;
    size_t entries;

    if (size < LEARNSET_HEADER_SIZE || memcmp(bytes, "WOT2", 4) != 0) {
        return Fail(error, errorSize, "%zu bytes aren't a counted learnset member", size);
    }
    version = bytes[4] | (bytes[5] << 8);
    entries = bytes[6] | (bytes[7] << 8);
    if (version != LEARNSET_FORMAT_VERSION) {
        return Fail(error, errorSize, "learnset version %u in %zu bytes; this build reads version %d",
            version, size, LEARNSET_FORMAT_VERSION);
    }
    if (!CheckCount(entries, error, errorSize)) {
        return 0;
    }
    if (size != Learnset_EncodedSize(entries)) {
        return Fail(error, errorSize,
            "version %u member of %zu bytes doesn't match its %zu entries (%zu bytes exactly)",
            version, size, entries, Learnset_EncodedSize(entries));
    }
    if (out != NULL && capacity < entries) {
        return Fail(error, errorSize, "%zu entries don't fit storage for %zu", entries, capacity);
    }
    // Validate every entry before copying any of them, so a bad member can't
    // leave a half-written learnset behind.
    for (int pass = 0; pass < 2; pass++) {
        for (size_t i = 0; i < entries; i++) {
            const unsigned char *p = bytes + LEARNSET_HEADER_SIZE + i * LEARNSET_ENTRY_SIZE;
            SpeciesLearnsetEntry entry = {
                (uint16_t)(p[0] | (p[1] << 8)),
                (uint16_t)(p[2] | (p[3] << 8)),
            };
            if (pass == 0) {
                if (!CheckEntry(entry, i, maxMoves, error, errorSize)) {
                    return 0;
                }
            } else if (out != NULL) {
                out[i] = entry;
            }
        }
    }
    if (count != NULL) {
        *count = entries;
    }
    return 1;
}
