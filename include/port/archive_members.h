#ifndef POKEPLATINUM_PORT_ARCHIVE_MEMBERS_H
#define POKEPLATINUM_PORT_ARCHIVE_MEMBERS_H

#include <stddef.h>
#include <stdint.h>

/* Minimum structure checks for archive members whose consumers trust their
 * internal offsets. Dependency-free, so the game and the unit tests run the
 * same code. Packed item records are 34 bytes; the game struct adds two
 * bytes of alignment the archive doesn't carry. */
#define PACKED_ITEM_DATA_SIZE 34

int MessageMember_Validate(const uint8_t *bytes, uint32_t size, char *error, size_t errorSize);
int MessageMember_Entry(const uint8_t *bytes, uint32_t size, uint32_t entryID,
    uint32_t *offset, uint32_t *length, uint16_t *seed);
int ScriptMember_Validate(const uint8_t *bytes, uint32_t size, char *error, size_t errorSize);
int NcgrIcon_Validate(const uint8_t *bytes, uint32_t size, uint32_t payload);

#endif
