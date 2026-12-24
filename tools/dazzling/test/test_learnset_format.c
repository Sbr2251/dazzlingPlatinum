/*
 * Unit tests for the counted learnset member (src/learnset_format.c), which
 * the packer and the game share. test_learnsets.py builds this and then
 * compares every built species against its JSON and the old archive.
 */
#include "learnset_format.h"

#include <stdio.h>
#include <string.h>

static int sChecks;
static int sFailures;

#define CHECK(cond, ...) do { \
    sChecks++; \
    if (!(cond)) { \
        sFailures++; \
        fprintf(stderr, "FAIL %s:%d: ", __FILE__, __LINE__); \
        fprintf(stderr, __VA_ARGS__); \
        fputc('\n', stderr); \
    } \
} while (0)

/* A synthetic registry bigger than today's moves, so ids past the old 9-bit
   field can prove themselves without inventing real moves. */
#define TEST_MOVES 700

static void Fill(SpeciesLearnsetEntry *entries, size_t count)
{
    for (size_t i = 0; i < count; i++) {
        entries[i].level = (uint16_t)(1 + (i * 37) % 100);
        entries[i].move = (uint16_t)(1 + (i * 91) % (TEST_MOVES - 1));
    }
}

static void RoundTrip(size_t count, const char *what)
{
    SpeciesLearnsetEntry entries[300], back[300];
    unsigned char bytes[8 + 300 * 4];
    char error[256] = { 0 };
    size_t size = 0, got = 999;

    Fill(entries, count);
    CHECK(Learnset_Encode(entries, count, TEST_MOVES, bytes, sizeof(bytes), &size, error, sizeof(error)),
        "%s: encode failed: %s", what, error);
    CHECK(size == 8 + count * 4, "%s: %zu bytes for %zu entries", what, size, count);
    CHECK(memcmp(bytes, "WOT2", 4) == 0 && bytes[4] == 1 && bytes[5] == 0, "%s: header is wrong", what);
    CHECK(Learnset_Decode(bytes, size, TEST_MOVES, NULL, 0, &got, error, sizeof(error)) && got == count,
        "%s: counting decode gave %zu", what, got);
    memset(back, 0xA5, sizeof(back));
    CHECK(Learnset_Decode(bytes, size, TEST_MOVES, back, count, &got, error, sizeof(error)),
        "%s: decode failed: %s", what, error);
    CHECK(memcmp(entries, back, count * sizeof(*entries)) == 0, "%s: entries changed in the round trip", what);
}

int main(void)
{
    char error[256];
    unsigned char bytes[8 + 300 * 4];
    SpeciesLearnsetEntry entries[300], back[300];
    size_t size = 0, count = 0;

    static const size_t counts[] = { 0, 1, 19, 20, 21, 22, 50, 51, 253, 254 };
    for (size_t i = 0; i < sizeof(counts) / sizeof(counts[0]); i++) {
        char what[32];
        snprintf(what, sizeof(what), "%zu entries", counts[i]);
        RoundTrip(counts[i], what);
    }

    Fill(entries, 255);
    CHECK(!Learnset_Encode(entries, 255, TEST_MOVES, bytes, sizeof(bytes), &size, error, sizeof(error)),
        "255 entries encoded, which would wrap the reminder's row count");
    CHECK(strstr(error, "254") != NULL, "the 255 error doesn't name the limit: %s", error);

    /* Order, duplicates, repeated levels and ids the old field couldn't hold. */
    SpeciesLearnsetEntry authored[] = {
        { 1, 511 }, { 1, 512 }, { 8, 44 }, { 5, 44 }, { 5, 512 }, { 100, 699 }, { 1, 1 },
    };
    CHECK(Learnset_Encode(authored, 7, TEST_MOVES, bytes, sizeof(bytes), &size, error, sizeof(error)),
        "authored order didn't encode: %s", error);
    CHECK(Learnset_Decode(bytes, size, TEST_MOVES, back, 7, &count, error, sizeof(error))
        && count == 7 && memcmp(authored, back, sizeof(authored)) == 0,
        "the codec resorted or deduplicated the entries");
    CHECK(bytes[8] == 1 && bytes[9] == 0 && bytes[10] == 0xFF && bytes[11] == 1,
        "an entry isn't little-endian level then move");

    static const struct { SpeciesLearnsetEntry entry; const char *what; } bad[] = {
        { { 0, 10 }, "level 0" },
        { { 101, 10 }, "level 101" },
        { { 0xFFFF, 10 }, "a huge level" },
        { { 10, 0 }, "MOVE_NONE" },
        { { 10, TEST_MOVES }, "a move at the registry end" },
        { { 10, 0xFFFE }, "the already-known return code" },
        { { 10, 0xFFFF }, "the all-slots-filled return code" },
    };
    for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
        entries[0] = bad[i].entry;
        CHECK(!Learnset_Encode(entries, 1, TEST_MOVES, bytes, sizeof(bytes), &size, error, sizeof(error)),
            "%s encoded", bad[i].what);
        /* And the same entry arriving in a member, past a good first entry. */
        entries[0] = (SpeciesLearnsetEntry){ 10, 10 };
        entries[1] = (SpeciesLearnsetEntry){ 20, 20 };
        Learnset_Encode(entries, 2, TEST_MOVES, bytes, sizeof(bytes), &size, error, sizeof(error));
        bytes[12] = (unsigned char)bad[i].entry.level;
        bytes[13] = (unsigned char)(bad[i].entry.level >> 8);
        bytes[14] = (unsigned char)bad[i].entry.move;
        bytes[15] = (unsigned char)(bad[i].entry.move >> 8);
        memset(back, 0xA5, sizeof(back));
        CHECK(!Learnset_Decode(bytes, size, TEST_MOVES, back, 2, &count, error, sizeof(error)),
            "%s decoded", bad[i].what);
        CHECK(back[0].level == 0xA5A5, "%s left a half-written learnset", bad[i].what);
    }

    Fill(entries, 4);
    Learnset_Encode(entries, 4, TEST_MOVES, bytes, sizeof(bytes), &size, error, sizeof(error));
    unsigned char good[sizeof(bytes)];
    memcpy(good, bytes, sizeof(good));
#define BAD_MEMBER(what, mutate, length) do { \
        memcpy(bytes, good, sizeof(bytes)); mutate; \
        CHECK(!Learnset_Decode(bytes, length, TEST_MOVES, back, 300, &count, error, sizeof(error)), \
            "%s decoded", what); \
    } while (0)
    BAD_MEMBER("an empty member", (void)0, 0);
    BAD_MEMBER("a short header", (void)0, 7);
    BAD_MEMBER("the old packed format", memcpy(bytes, "\x01\x02\x03\x04", 4), size);
    BAD_MEMBER("a future version", bytes[4] = 2, size);
    BAD_MEMBER("version zero", bytes[4] = 0, size);
    BAD_MEMBER("a truncated member", (void)0, size - 1);
    BAD_MEMBER("a trailing byte", (void)0, size + 1);
    BAD_MEMBER("archive padding inside the member", (void)0, size + 4);
    BAD_MEMBER("a count of 255", bytes[6] = 255, size);
    BAD_MEMBER("a count of 65535", bytes[6] = 0xFF; bytes[7] = 0xFF, size);
    BAD_MEMBER("a smaller count than the bytes", bytes[6] = 3, size);
    BAD_MEMBER("a larger count than the bytes", bytes[6] = 5, size);
#undef BAD_MEMBER
    memcpy(bytes, good, sizeof(bytes));
    CHECK(!Learnset_Decode(bytes, size, TEST_MOVES, back, 3, &count, error, sizeof(error)),
        "four entries fitted storage for three");
    CHECK(!Learnset_Encode(entries, 4, TEST_MOVES, bytes, size - 1, &size, error, sizeof(error)),
        "an encode overran its buffer");
    /* A registry that shrank under the data is an incompatible build. */
    SpeciesLearnsetEntry wide[] = { { 50, 512 } };
    Learnset_Encode(wide, 1, TEST_MOVES, bytes, sizeof(bytes), &size, error, sizeof(error));
    CHECK(!Learnset_Decode(bytes, size, 475, back, 1, &count, error, sizeof(error)),
        "move 512 decoded against a 475-move registry");

    printf("learnset format: %d checks, %d failure(s)\n", sChecks, sFailures);
    return sFailures ? 1 : 0;
}
