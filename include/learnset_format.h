#ifndef POKEPLATINUM_LEARNSET_FORMAT_H
#define POKEPLATINUM_LEARNSET_FORMAT_H

#include <stddef.h>
#include <stdint.h>

/*
 * The counted level-up learnset member, shared by the packer and the game.
 *
 *   offset 0  "WOT2"
 *   offset 4  u16 version, little-endian
 *   offset 6  u16 entry count
 *   offset 8  count entries of { u16 level, u16 move }, in source order
 *
 * The member length is exactly 8 + 4 * count, with no terminator and no
 * padding of its own. Entries keep the order and the duplicates the JSON
 * authored, because the readers don't all treat order the same way: default
 * moves stop at the first level that's too high, while the reminder skips it.
 * The archive also travels under a versioned name (wotbl2.narc), so a stale
 * build can't hand this decoder the packed bitfields it replaced.
 */

#define LEARNSET_FORMAT_VERSION 1
#define LEARNSET_HEADER_SIZE    8
#define LEARNSET_ENTRY_SIZE     4

/* The reminder list counts its rows in a byte, Cancel included. */
#define MAX_LEARNSET_ENTRIES 254

#define LEARNSET_MIN_LEVEL 1
#define LEARNSET_MAX_LEVEL 100

typedef struct SpeciesLearnsetEntry {
    uint16_t level;
    uint16_t move;
} SpeciesLearnsetEntry;

size_t Learnset_EncodedSize(size_t count);

/*
 * Both calls validate the same invariants: the count fits the reminder UI,
 * every level is a real level, and every move is a real move below maxMoves
 * rather than MOVE_NONE or a reserved return code (0xFFFE, 0xFFFF). A failure
 * fills error and writes nothing the caller can mistake for data.
 */
int Learnset_Encode(const SpeciesLearnsetEntry *entries, size_t count, unsigned int maxMoves,
    unsigned char *out, size_t capacity, size_t *size, char *error, size_t errorSize);

/* out may be NULL to validate and count a member before sizing storage. */
int Learnset_Decode(const unsigned char *bytes, size_t size, unsigned int maxMoves,
    SpeciesLearnsetEntry *out, size_t capacity, size_t *count, char *error, size_t errorSize);

#endif // POKEPLATINUM_LEARNSET_FORMAT_H
