/*
 * Unit tests for the resident NARC core (src/port/narc_resident.c).
 * test_narc_resident.py builds and runs this; it also passes real built
 * archives, which must all parse through the same code the game uses.
 */
#include "port/archive_members.h"
#include "port/narc_resident.h"

#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int sChecks;
static int sFailures;
static char sDir[512];

#define CHECK(cond, ...) do { \
    sChecks++; \
    if (!(cond)) { \
        sFailures++; \
        fprintf(stderr, "FAIL %s:%d: ", __FILE__, __LINE__); \
        fprintf(stderr, __VA_ARGS__); \
        fputc('\n', stderr); \
    } \
} while (0)

static void Put16(uint8_t *p, unsigned v) { p[0] = v; p[1] = v >> 8; }
static void Put32(uint8_t *p, uint32_t v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }

/* A well-formed archive holding the given members, padded the way nitroarc pads. */
static size_t BuildArchive(uint8_t *out, const char *const *members, const size_t *sizes, size_t count)
{
    size_t fatb = 16, fatbSize = 12 + count * 8, btnf = fatb + fatbSize, fimg = btnf + 16, data = 0;

    memset(out, 0, 4096);
    memcpy(out, "NARC", 4);
    Put16(out + 4, 0xFFFE);
    Put16(out + 6, 0x0100);
    Put16(out + 12, 16);
    Put16(out + 14, 3);
    memcpy(out + fatb, "BTAF", 4);
    Put32(out + fatb + 4, (uint32_t)fatbSize);
    Put16(out + fatb + 8, (unsigned)count);
    memcpy(out + btnf, "BTNF", 4);
    Put32(out + btnf + 4, 16);
    memcpy(out + fimg, "GMIF", 4);
    for (size_t i = 0; i < count; i++) {
        Put32(out + fatb + 12 + i * 8, (uint32_t)data);
        memcpy(out + fimg + 8 + data, members[i], sizes[i]);
        data += sizes[i];
        Put32(out + fatb + 16 + i * 8, (uint32_t)data);
        while (data % 4 != 0) {
            out[fimg + 8 + data++] = 0xFF;
        }
    }
    Put32(out + fimg + 4, (uint32_t)(8 + data));
    Put32(out + 8, (uint32_t)(fimg + 8 + data));
    return fimg + 8 + data;
}

static void WriteFile(const char *path, const uint8_t *bytes, size_t size)
{
    FILE *f = fopen(path, "wb");
    if (f == NULL || (size != 0 && fwrite(bytes, 1, size, f) != size) || fclose(f) != 0) {
        fprintf(stderr, "cannot write %s\n", path);
        exit(2);
    }
}

static const char *const kMembers[] = { "alpha", "", "gamma-member", "d" };
static const size_t kSizes[] = { 5, 0, 12, 1 };

typedef struct OneCache {
    NarcResidentCache cache;
    NarcResidentIndex *entries[2];
    const char *paths[2];
    unsigned char snapshots[2];
    char path[600];
    char path2[600];
} OneCache;

static void MakeCache(OneCache *one, const char *name, int snapshot, int forceHeap)
{
    memset(one, 0, sizeof(*one));
    snprintf(one->path, sizeof(one->path), "%s/%s.narc", sDir, name);
    snprintf(one->path2, sizeof(one->path2), "%s/%s-b.narc", sDir, name);
    one->paths[0] = one->path;
    one->paths[1] = one->path2;
    one->snapshots[0] = (unsigned char)snapshot;
    one->snapshots[1] = (unsigned char)snapshot;
    NarcResidentCache_Init(&one->cache, one->paths, one->snapshots, one->entries, 2, forceHeap);
}

static void WriteValid(const char *path)
{
    uint8_t bytes[4096];
    WriteFile(path, bytes, BuildArchive(bytes, kMembers, kSizes, 4));
}

/* One malformed image: the load fails, nothing leaks, and the fixed file opens. */
static void CheckMalformed(const char *name, const uint8_t *bytes, size_t size)
{
    OneCache one;
    char error[NARC_RESIDENT_ERROR_SIZE] = { 0 };

    MakeCache(&one, name, 1, 0);
    if (bytes != NULL) {
        WriteFile(one.path, bytes, size);
    } else {
        remove(one.path);
    }
    CHECK(NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error)) == NULL,
        "%s: malformed archive loaded", name);
    CHECK(error[0] != 0 && strstr(error, name) != NULL, "%s: error does not name the file: %s", name, error);
    CHECK(NarcResidentCache_LiveGenerations(&one.cache) == 0, "%s: a generation leaked", name);
    WriteValid(one.path);
    NarcResidentIndex *index = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
    CHECK(index != NULL && index->memberCount == 4, "%s: the fixed file did not open: %s", name, error);
    NarcResident_Release(index);
    NarcResidentCache_Clear(&one.cache);
    CHECK(NarcResidentCache_LiveGenerations(&one.cache) == 0, "%s: clearing left a generation", name);
}

static void TestMalformed(void)
{
    uint8_t good[4096], bad[4096];
    size_t size = BuildArchive(good, kMembers, kSizes, 4);
    size_t fatb = 16, btnf = fatb + 12 + 4 * 8, fimg = btnf + 16;

#define MALFORMED(name, mutate, length) do { memcpy(bad, good, sizeof(bad)); mutate; CheckMalformed(name, bad, length); } while (0)
    CheckMalformed("missing", NULL, 0);
    CheckMalformed("empty", good, 0);
    CheckMalformed("short", good, 10);
    CheckMalformed("truncated", good, size - 3);
    MALFORMED("magic", memcpy(bad, "XXXX", 4), size);
    MALFORMED("endian", Put16(bad + 4, 0xFEFF), size);
    MALFORMED("total-huge", Put32(bad + 8, 0xFFFFFFFFu), size);
    MALFORMED("total-small", Put32(bad + 8, 16), size);
    MALFORMED("header-past-end", Put16(bad + 12, 0xFFF0), size);
    MALFORMED("header-inside", Put16(bad + 12, 8), size);
    MALFORMED("sections", Put16(bad + 14, 2), size);
    MALFORMED("fatb-magic", memcpy(bad + fatb, "XXXX", 4), size);
    MALFORMED("fatb-huge", Put32(bad + fatb + 4, 0xFFFFFFF0u), size);
    MALFORMED("fatb-count", Put16(bad + fatb + 8, 4000), size);
    MALFORMED("fatb-count-small", Put16(bad + fatb + 8, 2), size);
    MALFORMED("btnf-magic", memcpy(bad + btnf, "XXXX", 4), size);
    MALFORMED("btnf-zero", Put32(bad + btnf + 4, 0), size);
    MALFORMED("btnf-huge", Put32(bad + btnf + 4, 0xFFFFFFF0u), size);
    MALFORMED("fimg-magic", memcpy(bad + fimg, "XXXX", 4), size);
    MALFORMED("fimg-short", Put32(bad + fimg + 4, 8), size);
    MALFORMED("fimg-huge", Put32(bad + fimg + 4, 0xFFFFFFF0u), size);
    MALFORMED("span-reversed", Put32(bad + fatb + 12 + 2 * 8, 21), size);
    MALFORMED("span-past-data", Put32(bad + fatb + 16 + 3 * 8, 0xFFFFFFF0u), size);
    MALFORMED("span-at-limit-plus-one", Put32(bad + fatb + 16 + 3 * 8, (uint32_t)(size - fimg - 8 + 1)), size);
#undef MALFORMED

    OneCache one;
    char error[NARC_RESIDENT_ERROR_SIZE];
    MakeCache(&one, "ids", 1, 0);
    WriteValid(one.path);
    CHECK(NarcResidentCache_Acquire(&one.cache, -1, error, sizeof(error)) == NULL, "negative archive id loaded");
    CHECK(NarcResidentCache_Acquire(&one.cache, 99, error, sizeof(error)) == NULL, "huge archive id loaded");
    NarcResidentCache_Clear(&one.cache);
}

static void TestRanges(void)
{
    OneCache one;
    char error[NARC_RESIDENT_ERROR_SIZE];
    uint8_t dest[64];
    uint32_t size = 0, end = 0, cursor = 0;

    MakeCache(&one, "ranges", 1, 0);
    WriteValid(one.path);
    NarcResidentIndex *index = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
    CHECK(index != NULL, "ranges archive did not open: %s", error);
    if (index == NULL) {
        return;
    }

    CHECK(NarcResident_ReadMember(index, 0, 0, 0, 1, dest, sizeof(dest), &size, &end, error, sizeof(error))
        && size == 5 && memcmp(dest, "alpha", 5) == 0, "zero count did not mean the rest");
    CHECK(NarcResident_ReadMember(index, 0, 3, 0, 1, dest, sizeof(dest), &size, NULL, error, sizeof(error))
        && size == 2 && memcmp(dest, "ha", 2) == 0, "zero count at an offset is wrong");
    memset(dest, 0xA5, sizeof(dest));
    CHECK(NarcResident_ReadMember(index, 0, 3, 0, 0, dest, sizeof(dest), &size, NULL, error, sizeof(error))
        && size == 0 && dest[0] == 0xA5, "an exact zero read touched the buffer");
    CHECK(NarcResident_ReadMember(index, 1, 0, 0, 1, dest, sizeof(dest), &size, NULL, error, sizeof(error))
        && size == 0, "the empty member did not read as empty");
    CHECK(NarcResident_ReadMember(index, 0, 5, 0, 0, dest, 0, &size, NULL, error, sizeof(error)),
        "a zero read at the member end failed");

    static const struct { long long member, offset, bytes, capacity; int rest; const char *what; } bad[] = {
        { -1, 0, 1, 64, 0, "negative member" },
        { 4, 0, 1, 64, 0, "member past the end" },
        { 0, -1, 1, 64, 0, "negative offset" },
        { 0, 6, 0, 64, 1, "offset past the member" },
        { 0, 0, -1, 64, 0, "negative count" },
        { 0, 0, 6, 64, 0, "read across the member boundary" },
        { 0, 4, 2, 64, 0, "read past the member end" },
        { 0, 0, 0x100000000LL, 64, 0, "count that wraps 32 bits" },
        { 0, 0x100000000LL, 1, 64, 0, "offset that wraps 32 bits" },
        { 2, 0, 12, 11, 0, "buffer one byte small" },
        { 2, 0, 0, 11, 1, "whole member in a small buffer" },
        { 1, 0, 1, 64, 0, "one byte from an empty member" },
    };
    for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
        memset(dest, 0xA5, sizeof(dest));
        error[0] = 0;
        CHECK(!NarcResident_ReadMember(index, bad[i].member, bad[i].offset, bad[i].bytes, bad[i].rest,
                dest, bad[i].capacity, NULL, NULL, error, sizeof(error)), "%s was allowed", bad[i].what);
        int untouched = 1;
        for (size_t j = 0; j < sizeof(dest); j++) {
            untouched &= dest[j] == 0xA5;
        }
        CHECK(untouched, "%s touched the destination", bad[i].what);
        CHECK(strstr(error, "ranges") != NULL, "%s: error does not name the archive: %s", bad[i].what, error);
    }
    CHECK(!NarcResident_ReadMember(index, 0, 0, 5, 0, NULL, 64, NULL, NULL, error, sizeof(error)),
        "a read with no destination was allowed");
    CHECK(!NarcResident_MemberSize(index, -1, &size, error, sizeof(error)), "negative member size was allowed");

    /* The stream walks the whole archive, members and padding included. */
    uint32_t first = index->members[0].offset;
    CHECK(NarcResident_ReadStream(index, first, 9, dest, sizeof(dest), error, sizeof(error))
        && memcmp(dest, "alpha\xFF\xFF\xFF", 8) == 0, "the stream did not cross members");
    CHECK(NarcResident_ReadStream(index, (uint32_t)index->length, 0, dest, 0, error, sizeof(error)),
        "a zero stream read at the end failed");
    CHECK(NarcResident_Seek(index, first, 5, &cursor, error, sizeof(error)) && cursor == first + 5,
        "a plain seek failed");
    CHECK(NarcResident_CheckCursor(index, (long long)index->length, error, sizeof(error)),
        "the end cursor was refused");
    static const struct { long long cursor, bytes; const char *what; } badStream[] = {
        { 0, -1, "negative stream count" },
        { 0, 0x100000000LL, "stream count that wraps 32 bits" },
    };
    for (size_t i = 0; i < sizeof(badStream) / sizeof(badStream[0]); i++) {
        memset(dest, 0xA5, sizeof(dest));
        CHECK(!NarcResident_ReadStream(index, (uint32_t)badStream[i].cursor, badStream[i].bytes,
                dest, sizeof(dest), error, sizeof(error)) && dest[0] == 0xA5,
            "%s was allowed or touched the buffer", badStream[i].what);
    }
    memset(dest, 0xA5, sizeof(dest));
    CHECK(!NarcResident_ReadStream(index, (uint32_t)index->length - 2, 3, dest, sizeof(dest), error, sizeof(error))
        && dest[0] == 0xA5, "a stream read past the archive was allowed");
    CHECK(!NarcResident_ReadStream(index, (uint32_t)index->length + 1, 0, dest, sizeof(dest), error, sizeof(error)),
        "a cursor past the archive was allowed");
    CHECK(!NarcResident_ReadStream(index, 0, 16, dest, 15, error, sizeof(error)),
        "a stream read into a small buffer was allowed");
    CHECK(!NarcResident_Seek(index, (uint32_t)index->length, 1, &cursor, error, sizeof(error)),
        "a seek past the end was allowed");
    CHECK(!NarcResident_Seek(index, 0, -1, &cursor, error, sizeof(error)), "a negative seek was allowed");
    CHECK(!NarcResident_Seek(index, 16, 0x100000000LL, &cursor, error, sizeof(error)),
        "a wrapping seek was allowed");
    CHECK(!NarcResident_CheckCursor(index, -1, error, sizeof(error)), "a negative cursor was allowed");
    CHECK(!NarcResident_CheckCursor(index, (long long)index->length + 1, error, sizeof(error)),
        "a cursor past the end was allowed");
    NarcResident_Release(index);
    NarcResidentCache_Clear(&one.cache);
}

static void TestFailures(void)
{
    char error[NARC_RESIDENT_ERROR_SIZE];

#ifdef NARC_RESIDENT_TEST_HOOKS
    /* Every allocation point, then the same archive loads cleanly. */
    for (int skip = 0; skip < 3; skip++) {
        OneCache one;
        char name[32];
        snprintf(name, sizeof(name), "alloc%d", skip);
        MakeCache(&one, name, 1, 0);
        WriteValid(one.path);
        narcResidentTestSkipAllocations = skip;
        narcResidentTestFailAllocations = 1;
        CHECK(NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error)) == NULL,
            "allocation %d failing still loaded", skip);
        CHECK(NarcResidentCache_LiveGenerations(&one.cache) == 0, "allocation %d leaked a generation", skip);
        NarcResidentIndex *index = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
        CHECK(index != NULL, "the archive did not load after allocation %d failed: %s", skip, error);
        NarcResident_Release(index);
        NarcResidentCache_Clear(&one.cache);
    }
    {
        OneCache one;
        MakeCache(&one, "shortread", 1, 0);
        WriteValid(one.path);
        narcResidentTestFailRead = 1;
        CHECK(NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error)) == NULL,
            "a short fallback read loaded");
        narcResidentTestFailRead = 0;
        NarcResidentIndex *index = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
        CHECK(index != NULL && !index->mapped, "the archive did not load after a short read: %s", error);
        NarcResident_Release(index);
        NarcResidentCache_Clear(&one.cache);
    }
#ifndef _WIN32
    {
        OneCache one;
        MakeCache(&one, "mapfail", 0, 0);
        WriteValid(one.path);
        narcResidentTestFailMap = 1;
        NarcResidentIndex *index = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
        narcResidentTestFailMap = 0;
        CHECK(index != NULL && !index->mapped, "a failed mapping did not fall back to the heap: %s", error);
        uint8_t dest[8];
        CHECK(index != NULL && NarcResident_ReadMember(index, 2, 0, 5, 0, dest, sizeof(dest), NULL, NULL, error, sizeof(error))
            && memcmp(dest, "gamma", 5) == 0, "the heap fallback holds the wrong bytes");
        NarcResident_Release(index);
        NarcResidentCache_Clear(&one.cache);

        OneCache mapped;
        MakeCache(&mapped, "mapped", 0, 0);
        WriteValid(mapped.path);
        index = NarcResidentCache_Acquire(&mapped.cache, 0, error, sizeof(error));
        CHECK(index != NULL && index->mapped, "an ordinary archive did not take the mapping fast path");
        NarcResident_Release(index);
        NarcResidentCache_Clear(&mapped.cache);

        OneCache heap;
        MakeCache(&heap, "heap", 0, 1);
        WriteValid(heap.path);
        index = NarcResidentCache_Acquire(&heap.cache, 0, error, sizeof(error));
        CHECK(index != NULL && !index->mapped, "the Windows-style heap path mapped anyway");
        NarcResident_Release(index);
        NarcResidentCache_Clear(&heap.cache);
    }
#endif
#endif
}

static OneCache sShared;
static NarcResidentIndex *sSeen[8];

static void *AcquireThread(void *arg)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    sSeen[(long)(size_t)arg] = NarcResidentCache_Acquire(&sShared.cache, 0, error, sizeof(error));
    return NULL;
}

static void TestConcurrentFirstLoad(void)
{
    pthread_t threads[8];

    MakeCache(&sShared, "shared", 1, 0);
    WriteValid(sShared.path);
    for (size_t i = 0; i < 8; i++) {
        pthread_create(&threads[i], NULL, AcquireThread, (void *)i);
    }
    for (size_t i = 0; i < 8; i++) {
        pthread_join(threads[i], NULL);
    }
    for (size_t i = 0; i < 8; i++) {
        CHECK(sSeen[i] != NULL && sSeen[i] == sSeen[0], "thread %zu got a different generation", i);
        NarcResident_Release(sSeen[i]);
    }
    CHECK(NarcResidentCache_LiveGenerations(&sShared.cache) == 1,
        "concurrent first loads left %u generations", NarcResidentCache_LiveGenerations(&sShared.cache));
    NarcResidentCache_Clear(&sShared.cache);
}


static void WritePair(OneCache *one, const char *a, const char *b)
{
    uint8_t bytes[4096];
    const char *ma[] = { a, "other" };
    const char *mb[] = { b, "other" };
    size_t sa[] = { strlen(a), 5 };
    size_t sb[] = { strlen(b), 5 };
    WriteFile(one->path, bytes, BuildArchive(bytes, ma, sa, 2));
    WriteFile(one->path2, bytes, BuildArchive(bytes, mb, sb, 2));
}

static int MemberIs(NarcResidentIndex *index, const char *want)
{
    uint8_t dest[128];
    uint32_t size = 0;
    char error[NARC_RESIDENT_ERROR_SIZE];
    return index != NULL
        && NarcResident_ReadMember(index, 0, 0, 0, 1, dest, sizeof(dest), &size, NULL, error, sizeof(error))
        && size == strlen(want) && memcmp(dest, want, size) == 0;
}

static OneCache sReload;
static atomic_int sStopReaders;
static atomic_int sReaderFailures;
static atomic_long sReaderReads;

static void *ReaderThread(void *arg)
{
    (void)arg;
    while (!atomic_load(&sStopReaders)) {
        char error[NARC_RESIDENT_ERROR_SIZE];
        for (int id = 0; id < 2; id++) {
            NarcResidentIndex *index = NarcResidentCache_Acquire(&sReload.cache, id, error, sizeof(error));
            uint8_t dest[64];
            uint32_t size = 0;
            if (index == NULL
                || !NarcResident_ReadMember(index, 0, 0, 0, 1, dest, sizeof(dest), &size, NULL, error, sizeof(error))
                || size != 32) {
                atomic_fetch_add(&sReaderFailures, 1);
            } else {
                /* Each generation fills the member with one letter, so a torn
                   or stale-partial read shows up as a mix. */
                for (uint32_t i = 1; i < size; i++) {
                    if (dest[i] != dest[0]) {
                        atomic_fetch_add(&sReaderFailures, 1);
                        break;
                    }
                }
            }
            NarcResident_Release(index);
            atomic_fetch_add(&sReaderReads, 1);
        }
    }
    return NULL;
}

static void TestReload(void)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    uint32_t sizeA = 0, sizeB = 0;
    OneCache one;

    MakeCache(&one, "reload", 1, 0);
    WritePair(&one, "script-one", "text-one");
    NarcResidentIndex *oldA = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
    NarcResidentIndex *oldB = NarcResidentCache_Acquire(&one.cache, 1, error, sizeof(error));
    CHECK(oldA != NULL && !oldA->mapped && oldB != NULL && !oldB->mapped,
        "reloadable archives did not read owned copies from the first load");

    /* Truncating a snapshot in place can't fault the pinned copy. */
    WriteFile(one.path, (const uint8_t *)"NA", 2);
    CHECK(MemberIs(oldA, "script-one"), "an in-place truncation reached the owned copy");
    CHECK(!NarcResidentCache_ReloadPair(&one.cache, 0, 0, NULL, 1, 0, NULL, &sizeA, &sizeB, error, sizeof(error)),
        "a truncated candidate reloaded");

    /* Same sizes, new content: the reload reports the fresh sizes anyway. */
    WritePair(&one, "script-two", "text-two");
    CHECK(NarcResidentCache_ReloadPair(&one.cache, 0, 0, NULL, 1, 0, NULL, &sizeA, &sizeB, error, sizeof(error))
        && sizeA == 10 && sizeB == 8, "the same-size reload failed: %s", error);
    CHECK(MemberIs(oldA, "script-one") && MemberIs(oldB, "text-one"),
        "handles opened before the reload lost their generation");
    NarcResidentIndex *freshA = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
    NarcResidentIndex *freshB = NarcResidentCache_Acquire(&one.cache, 1, error, sizeof(error));
    CHECK(MemberIs(freshA, "script-two") && MemberIs(freshB, "text-two"), "the fresh generation is stale");
    NarcResident_Release(freshA);
    NarcResident_Release(freshB);
    NarcResident_Release(oldA);
    NarcResident_Release(oldB);
    CHECK(NarcResidentCache_LiveGenerations(&one.cache) == 2,
        "retired generations outlived their handles: %u", NarcResidentCache_LiveGenerations(&one.cache));

    /* Changed sizes, then each side on its own. */
    WritePair(&one, "a much longer script", "t");
    CHECK(NarcResidentCache_ReloadPair(&one.cache, 0, 0, NULL, 1, 0, NULL, &sizeA, &sizeB, error, sizeof(error))
        && sizeA == 20 && sizeB == 1, "the resized reload failed: %s", error);
    WritePair(&one, "script only", "t");
    CHECK(NarcResidentCache_ReloadPair(&one.cache, 0, 0, NULL, 1, 0, NULL, &sizeA, &sizeB, error, sizeof(error)),
        "the script-only reload failed: %s", error);
    WritePair(&one, "script only", "text only now");
    CHECK(NarcResidentCache_ReloadPair(&one.cache, 0, 0, NULL, 1, 0, NULL, &sizeA, &sizeB, error, sizeof(error)),
        "the text-only reload failed: %s", error);
    freshA = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
    freshB = NarcResidentCache_Acquire(&one.cache, 1, error, sizeof(error));
    CHECK(MemberIs(freshA, "script only") && MemberIs(freshB, "text only now"),
        "a one-sided edit moved the other archive's content");

    /* Every failure leaves both entries on the generation they had. */
    uint8_t bytes[4096];
    const char *good[] = { "must not land", "other" };
    size_t goodSizes[] = { 13, 5 };
    size_t goodSize = BuildArchive(bytes, good, goodSizes, 2);
    for (int kind = 0; kind < 5; kind++) {
        WriteFile(one.path, bytes, goodSize);
        if (kind == 0) {
            remove(one.path2);
        } else if (kind == 1) {
            WriteFile(one.path2, bytes, 10);
        } else if (kind == 2) {
            uint8_t bad[4096];
            memcpy(bad, bytes, sizeof(bad));
            Put32(bad + 16 + 16, 0xFFFFFFF0u); /* first member past the data */
            WriteFile(one.path2, bad, goodSize);
        } else if (kind == 3) {
            const char *empty[] = { "", "other" };
            size_t emptySizes[] = { 0, 5 };
            WriteFile(one.path2, bytes, BuildArchive(bytes, empty, emptySizes, 2));
            goodSize = BuildArchive(bytes, good, goodSizes, 2);
        } else {
            WriteFile(one.path2, bytes, goodSize); /* valid pair, bad member below */
        }
        long long member = kind == 4 ? 9 : 0;
        CHECK(!NarcResidentCache_ReloadPair(&one.cache, 0, 0, NULL, 1, member, NULL, &sizeA, &sizeB, error, sizeof(error)),
            "bad candidate %d reloaded", kind);
        NarcResidentIndex *stillA = NarcResidentCache_Acquire(&one.cache, 0, error, sizeof(error));
        NarcResidentIndex *stillB = NarcResidentCache_Acquire(&one.cache, 1, error, sizeof(error));
        CHECK(stillA == freshA && stillB == freshB, "bad candidate %d advanced an archive", kind);
        NarcResident_Release(stillA);
        NarcResident_Release(stillB);
        CHECK(NarcResidentCache_LiveGenerations(&one.cache) == 2,
            "bad candidate %d leaked: %u", kind, NarcResidentCache_LiveGenerations(&one.cache));
    }
    NarcResident_Release(freshA);
    NarcResident_Release(freshB);

    /* Repeated reloads keep a stable number of generations. */
    for (int i = 0; i < 50; i++) {
        char a[32], b[32];
        snprintf(a, sizeof(a), "script %d", i);
        snprintf(b, sizeof(b), "text %d", i);
        WritePair(&one, a, b);
        if (!NarcResidentCache_ReloadPair(&one.cache, 0, 0, NULL, 1, 0, NULL, &sizeA, &sizeB, error, sizeof(error))) {
            CHECK(0, "reload %d failed: %s", i, error);
            break;
        }
    }
    CHECK(NarcResidentCache_LiveGenerations(&one.cache) == 2,
        "50 reloads left %u generations", NarcResidentCache_LiveGenerations(&one.cache));
    NarcResidentCache_Clear(&one.cache);

    /* A mapped generation retires through munmap, a heap one through free. */
    for (int heap = 0; heap < 2; heap++) {
        OneCache other;
        MakeCache(&other, heap ? "reload-heap" : "reload-mapped", 0, heap);
        WritePair(&other, "before", "before");
        NarcResidentIndex *pinned = NarcResidentCache_Acquire(&other.cache, 0, error, sizeof(error));
        NarcResidentIndex *pinnedB = NarcResidentCache_Acquire(&other.cache, 1, error, sizeof(error));
        CHECK(pinned != NULL && pinned->mapped != heap, "heap=%d took the wrong backing", heap);
        WritePair(&other, "after!", "after!");
        CHECK(NarcResidentCache_ReloadPair(&other.cache, 0, 0, NULL, 1, 0, NULL, &sizeA, &sizeB, error, sizeof(error)),
            "heap=%d reload failed: %s", heap, error);
        /* Only the owned copy keeps its bytes through an in-place rewrite,
           which is why the reloadable archives snapshot from the first load.
           The mapped case still has to retire through munmap, not free. */
        CHECK(!heap || MemberIs(pinned, "before"), "the heap pinned generation changed");
        CHECK(NarcResidentCache_LiveGenerations(&other.cache) == 4,
            "heap=%d retired a pinned generation early", heap);
        NarcResident_Release(pinned);
        NarcResident_Release(pinnedB);
        CHECK(NarcResidentCache_LiveGenerations(&other.cache) == 2, "heap=%d leaked", heap);
        NarcResidentCache_Clear(&other.cache);
    }

    /* Readers run straight through repeated replacements. */
    MakeCache(&sReload, "reload-concurrent", 1, 0);
    char fillA[33], fillB[33];
    memset(fillA, 'A', 32); fillA[32] = 0;
    memset(fillB, 'B', 32); fillB[32] = 0;
    WritePair(&sReload, fillA, fillA);
    NarcResidentIndex *primeA = NarcResidentCache_Acquire(&sReload.cache, 0, error, sizeof(error));
    NarcResidentIndex *primeB = NarcResidentCache_Acquire(&sReload.cache, 1, error, sizeof(error));
    NarcResident_Release(primeA);
    NarcResident_Release(primeB);
    pthread_t threads[4];
    atomic_store(&sStopReaders, 0); atomic_store(&sReaderFailures, 0); atomic_store(&sReaderReads, 0);
    for (size_t i = 0; i < 4; i++) {
        pthread_create(&threads[i], NULL, ReaderThread, NULL);
    }
    for (int i = 0; i < 40; i++) {
        WritePair(&sReload, i % 2 ? fillA : fillB, i % 2 ? fillA : fillB);
        if (!NarcResidentCache_ReloadPair(&sReload.cache, 0, 0, NULL, 1, 0, NULL, &sizeA, &sizeB, error, sizeof(error))) {
            CHECK(0, "concurrent reload %d failed: %s", i, error);
            break;
        }
    }
    atomic_store(&sStopReaders, 1);
    for (size_t i = 0; i < 4; i++) {
        pthread_join(threads[i], NULL);
    }
    CHECK(atomic_load(&sReaderReads) > 100, "readers did no work: %ld", atomic_load(&sReaderReads));
    CHECK(atomic_load(&sReaderFailures) == 0, "%d concurrent reads saw a torn or missing generation", atomic_load(&sReaderFailures));
    CHECK(NarcResidentCache_LiveGenerations(&sReload.cache) == 2,
        "concurrent reloads left %u generations", NarcResidentCache_LiveGenerations(&sReload.cache));
    NarcResidentCache_Clear(&sReload.cache);
}

static OneCache *sTorn;
static int sTornDone;
static void RewriteByte(const char *path, long offset, int byte) {
    FILE *f = fopen(path, "r+b");
    fseek(f, offset, SEEK_SET); fputc(byte, f); fclose(f);
}
static void TornHook(const char *path) {
    if (sTornDone || strcmp(path, sTorn->path2) != 0) return;
    sTornDone = 1;
    /* Mid-read, same lengths: A changes entirely, then B's first and last
       payload bytes. The staged B splices X..Y, which never existed. */
    RewriteByte(sTorn->path, 100, 'Z');
    RewriteByte(sTorn->path2, 60, 'Y');
    RewriteByte(sTorn->path2, 60 + 200000 - 1, 'Y');
}
static void TestTornAndMembers(void) {
    char error[NARC_RESIDENT_ERROR_SIZE]; uint32_t a,b;
    OneCache one; MakeCache(&one, "torn", 1, 0);
    WritePair(&one, "old-a", "old-b");
    NarcResidentIndex *oldA = NarcResidentCache_Acquire(&one.cache,0,error,sizeof(error));
    NarcResidentIndex *oldB = NarcResidentCache_Acquire(&one.cache,1,error,sizeof(error));
    char *big = malloc(200001); memset(big,'X',200000); big[200000]=0;
    uint8_t *bytes = calloc(1,300000); const char *m[]={big}; size_t z[]={200000};
    size_t n=BuildArchive(bytes,m,z,1); WriteFile(one.path,bytes,n); WriteFile(one.path2,bytes,n);
    sTorn=&one; sTornDone=0; narcResidentTestReadHook=TornHook;
    CHECK(!NarcResidentCache_ReloadPair(&one.cache,0,0,NULL,1,0,NULL,&a,&b,error,sizeof(error)),
          "a torn same-length pair published");
    narcResidentTestReadHook=NULL;
    NarcResidentIndex *still=NarcResidentCache_Acquire(&one.cache,0,error,sizeof(error));
    CHECK(still==oldA && MemberIs(oldB,"old-b"), "torn refusal moved the old pair");
    NarcResident_Release(still); NarcResident_Release(oldA); NarcResident_Release(oldB);
    NarcResidentCache_Clear(&one.cache); free(big); free(bytes);

    /* Short members with valid outer archives, through the validators the
       reload actually passes. */
    uint8_t oneByte=1;
    CHECK(!ScriptMember_Validate(&oneByte,1,error,sizeof(error)), "one-byte script passed");
    CHECK(!MessageMember_Validate(&oneByte,1,error,sizeof(error)), "one-byte bank passed");
    uint8_t emptyScript[]={0x13,0xFD};
    uint8_t endScript[]={2,0,0,0,0x13,0xFD,2,0};
    uint8_t noMarker[]={4,0,0,0,0,0,0,0,2,0};
    uint8_t badTarget[]={0xFF,0xFF,0,0,0x13,0xFD};
    CHECK(ScriptMember_Validate(emptyScript,2,error,sizeof(error)), "empty marker refused");
    CHECK(ScriptMember_Validate(endScript,8,error,sizeof(error)), "End script refused");
    CHECK(ScriptMember_Validate(noMarker,10,error,sizeof(error)), "markerless script refused: %s",error);
    CHECK(!ScriptMember_Validate(badTarget,6,error,sizeof(error)), "bad script target passed");
    /* Icons: real layout, prefix and full, plus truncations. */
    uint8_t icon[1072]; memset(icon,0,sizeof(icon));
    memcpy(icon,"RGCN",4); Put16(icon+4,0xFEFF); Put16(icon+12,16); Put16(icon+14,1);
    memcpy(icon+16,"RAHC",4); Put32(icon+20,1056); Put32(icon+40,1024); Put32(icon+44,24);
    CHECK(NcgrIcon_Validate(icon,1072,1024), "full icon refused");
    CHECK(NcgrIcon_Validate(icon,640,512), "icon prefix refused");
    CHECK(!NcgrIcon_Validate(icon,1,512) && !NcgrIcon_Validate(icon,500,512)
          && !NcgrIcon_Validate(icon,1071,1024), "truncated icon passed");
    memcpy(icon+16,"XXXX",4);
    CHECK(!NcgrIcon_Validate(icon,1072,1024), "missing NCGR block passed");
    CHECK(PACKED_ITEM_DATA_SIZE==34, "packed item size moved");
}

/* Real built archives: every one parses, mapped and as an owned copy. */
static void TestRealArchives(int count, char **paths)
{
    if (count == 0) {
        return;
    }
    for (int heap = 0; heap < 2; heap++) {
        NarcResidentCache cache;
        NarcResidentIndex **entries = calloc((size_t)count, sizeof(*entries));
        char error[NARC_RESIDENT_ERROR_SIZE];
        long members = 0, empty = 0;

        NarcResidentCache_Init(&cache, (const char *const *)paths, NULL, entries, (size_t)count, heap);
        for (int i = 0; i < count; i++) {
            NarcResidentIndex *index = NarcResidentCache_Acquire(&cache, i, error, sizeof(error));
            CHECK(index != NULL, "real archive failed: %s", error);
            if (index == NULL) {
                continue;
            }
            members += index->memberCount;
            for (uint32_t m = 0; m < index->memberCount; m++) {
                empty += index->members[m].size == 0;
                uint32_t size;
                if (!NarcResident_MemberRange(index, m, 0, 0, 1, &size, NULL, error, sizeof(error))) {
                    CHECK(0, "real member range failed: %s", error);
                    break;
                }
            }
            NarcResident_Release(index);
        }
        printf("real archives (%s): %d files, %ld members, %ld of them empty\n",
            heap ? "heap" : "mapped", count, members, empty);
        NarcResidentCache_Clear(&cache);
        CHECK(NarcResidentCache_LiveGenerations(&cache) == 0, "real archives left generations behind");
        free(entries);
    }
}

int main(int argc, char **argv)
{
    if (argc < 2) {
        fprintf(stderr, "usage: test_narc_resident <scratch dir> [archive...]\n");
        return 2;
    }
    snprintf(sDir, sizeof(sDir), "%s", argv[1]);
    TestMalformed();
    TestRanges();
    TestFailures();
    TestConcurrentFirstLoad();
    TestReload();
    TestTornAndMembers();
    TestRealArchives(argc - 2, argv + 2);
    printf("narc resident: %d checks, %d failure(s)\n", sChecks, sFailures);
    return sFailures ? 1 : 0;
}
