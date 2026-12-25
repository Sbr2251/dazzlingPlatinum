/* Production member validators over shipped files. The Python driver names
 * each archive and the members its consumers can see; this program opens them
 * through the resident core and refuses to pass a single shipped file that a
 * validator rejects. */
#include "learnset_format.h"
#include "port/archive_members.h"
#include "port/narc_resident.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int failures;
static long checks;

static void Check(int ok, const char *kind, const char *path, long member, const char *error)
{
    checks++;
    if (!ok) {
        failures++;
        fprintf(stderr, "FAIL %s %s member %ld: %s\n", kind, path, member, error);
    }
}

int main(int argc, char **argv)
{
    FILE *manifest = argc > 1 ? fopen(argv[1], "r") : NULL;
    char line[1200];
    if (manifest == NULL) return 2;
    while (fgets(line, sizeof(line), manifest) != NULL) {
        char kind[32], path[900], error[320] = "";
        long first, last;
        if (sscanf(line, "%31s %899s %ld %ld", kind, path, &first, &last) != 4) continue;
        const char *paths[] = { path };
        NarcResidentIndex *entries[1] = { NULL };
        NarcResidentCache cache;
        NarcResidentCache_Init(&cache, paths, NULL, entries, 1, 1);
        NarcResidentIndex *index = NarcResidentCache_Acquire(&cache, 0, error, sizeof(error));
        if (index == NULL) {
            Check(0, kind, path, -1, error);
            continue;
        }
        if (last < 0) last = (long)index->memberCount - 1;
        for (long m = first; m <= last; m++) {
            const uint8_t *bytes;
            uint32_t size;
            error[0] = 0;
            if (!NarcResident_MemberView(index, m, &bytes, &size, error, sizeof(error))) {
                Check(0, kind, path, m, error);
                continue;
            }
            if (strcmp(kind, "message") == 0) {
                Check(MessageMember_Validate(bytes, size, error, sizeof(error)), kind, path, m, error);
            } else if (strcmp(kind, "script") == 0) {
                Check(ScriptMember_Validate(bytes, size, error, sizeof(error)), kind, path, m, error);
            } else if (strcmp(kind, "icon") == 0) {
                Check(NcgrIcon_Validate(bytes, size < 640 ? size : 640, 512), "icon-prefix", path, m, "prefix refused");
                Check(NcgrIcon_Validate(bytes, size, 1024), "icon-full", path, m, "full icon refused");
            } else if (strcmp(kind, "item") == 0) {
                Check(size == PACKED_ITEM_DATA_SIZE, kind, path, m, "wrong packed size");
            } else if (strcmp(kind, "learnset") == 0) {
                size_t count;
                Check(Learnset_Decode(bytes, size, (unsigned)atol(argv[2]), NULL, 0, &count, error, sizeof(error)), kind, path, m, error);
            }
        }
        NarcResident_Release(index);
        NarcResidentCache_Clear(&cache);
    }
    fclose(manifest);

    /* Boundaries the shipped files don't reach. */
    char error[320];
    uint8_t *bank = calloc(1, 4 + 8 + 131072);
    for (uint32_t length = 65535; length <= 65536; length++) {
        memset(bank, 0, 4 + 8 + length * 2);
        bank[0] = 1; /* one entry, seed zero */
        uint32_t off = 12;
        memcpy(bank + 4, &off, 4);
        memcpy(bank + 8, &length, 4);
        Check(MessageMember_Validate(bank, 12 + length * 2, error, sizeof(error)) == (length == 65535),
            "message-boundary", "", (long)length, error);
    }
    free(bank);
    uint8_t badSecond[] = { 6,0,0,0, 0xFF,0xFF,0,0, 0x13,0xFD,2,0,2,0 };
    Check(!ScriptMember_Validate(badSecond, sizeof(badSecond), error, sizeof(error)),
        "script-second", "", 0, "bad second target passed");
    printf("archive members: %ld checks, %d failure(s)\n", checks, failures);
    return failures != 0;
}
