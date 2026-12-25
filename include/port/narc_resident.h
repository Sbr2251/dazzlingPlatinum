#ifndef POKEPLATINUM_PORT_NARC_RESIDENT_H
#define POKEPLATINUM_PORT_NARC_RESIDENT_H

#include <pthread.h>
#include <stddef.h>
#include <stdint.h>

/*
 * The resident NARC core owns archive parsing, range checks and generation
 * lifetime for the native port. It has no game dependencies, so its bounds
 * and concurrency rules run in a small unit test as well as in the game.
 *
 * A NarcResidentIndex is one immutable generation of one archive. The cache
 * holds one reference to the published generation, and every acquire adds a
 * pin that the caller releases when it has finished copying. Retiring a
 * generation only drops the cache reference: handles that pinned it keep the
 * bytes, whether mapped or heap-owned, until their own release. The cache
 * lock protects the entries and every reference count, and it is never held
 * across file I/O or parsing.
 */

typedef struct NarcMemberSpan {
    uint32_t offset; // absolute offset in the archive
    uint32_t size;
} NarcMemberSpan;

typedef struct NarcFileIdentity {
    long long device;
    long long inode;
    long long size;
    long long modified;
    long long changed;
    long long modifiedNs;
    long long changedNs;
} NarcFileIdentity;

typedef struct NarcResidentCache NarcResidentCache;

typedef struct NarcResidentIndex {
    NarcResidentCache *cache;
    const char *path;
    const uint8_t *bytes;
    NarcMemberSpan *members;
    NarcFileIdentity identity;
    size_t length;
    uint32_t fatbStart;
    uint32_t fimgStart;
    uint32_t memberCount;
    unsigned int refs;
    int id;
    int mapped;
} NarcResidentIndex;

struct NarcResidentCache {
    pthread_mutex_t lock;
    const char *const *paths;
    const unsigned char *snapshots; // per archive: always read an owned copy, never map
    NarcResidentIndex **entries;
    size_t count;
    unsigned int liveGenerations;
    size_t liveBytes; // archive bytes across every live generation, mapped or owned
    int forceHeap; // read every archive into heap memory, as the Windows build does
};

#define NARC_RESIDENT_ERROR_SIZE 320

void NarcResidentCache_Init(NarcResidentCache *cache, const char *const *paths,
    const unsigned char *snapshots, NarcResidentIndex **entries, size_t count, int forceHeap);

// Pin the published generation, loading and publishing it first when the
// entry is empty. A failed load publishes nothing, so a later call can retry
// once the file is fixed. Returns NULL and fills error on failure.
NarcResidentIndex *NarcResidentCache_Acquire(NarcResidentCache *cache, int id, char *error, size_t errorSize);

// Read and validate one fresh generation without publishing it. The caller
// owns the single reference. snapshot forces an owned byte copy.
NarcResidentIndex *NarcResidentCache_Stage(NarcResidentCache *cache, int id, int snapshot,
    char *error, size_t errorSize);

void NarcResident_Release(NarcResidentIndex *index);
void NarcResidentCache_Clear(NarcResidentCache *cache);

// Stage fresh owned copies of two archives, validate them and the named
// members, then publish both in one lock hold. Any failure keeps both old
// entries exactly as they were and reports why.
typedef int (*NarcResidentMemberValidator)(const uint8_t *bytes, uint32_t size, char *error, size_t errorSize);
int NarcResidentCache_ReloadPair(NarcResidentCache *cache, int idA, long long memberA,
    NarcResidentMemberValidator validateA, int idB, long long memberB,
    NarcResidentMemberValidator validateB, uint32_t *sizeA, uint32_t *sizeB, char *error, size_t errorSize);
// A view into a pinned generation; the pin, not a copy, keeps it alive.
int NarcResident_MemberView(const NarcResidentIndex *index, long long member, const uint8_t **bytes,
    uint32_t *size, char *error, size_t errorSize);
unsigned int NarcResidentCache_LiveGenerations(NarcResidentCache *cache);
size_t NarcResidentCache_LiveBytes(NarcResidentCache *cache);

// The set-sized form of the pair reload, for live reload: stage and check
// every candidate first (Stage above), verify each one still matches the
// file on disk, then publish the whole set in one lock hold. Peek pins the
// published generation without loading a missing one, which is what a
// reload compares its candidates against. Publish takes the caller's
// reference to each candidate and drops only the cache reference to the
// generations they replace, so open handles keep their old bytes.
NarcResidentIndex *NarcResidentCache_Peek(NarcResidentCache *cache, int id);
int NarcResident_VerifyOnDisk(NarcResidentIndex *index);
// retired is caller-owned scratch with room for count entries, so this
// can't fail halfway through a generation.
void NarcResidentCache_Publish(NarcResidentCache *cache, NarcResidentIndex **candidates,
    NarcResidentIndex **retired, size_t count);
int NarcResident_SameIdentity(const NarcFileIdentity *a, const NarcFileIdentity *b);
int NarcResident_FileIdentity(const char *path, NarcFileIdentity *identity);

// One loose file (the camera table, the prop material shapes) read the way
// a snapshot archive is: an owned copy that only counts when the file stood
// still for the whole read and still matches a fresh open afterwards. The
// caller frees the bytes. Returns 0 and fills error on any trouble.
int NarcResident_ReadFileSnapshot(const char *path, uint8_t **bytes, size_t *size,
    NarcFileIdentity *identity, char *error, size_t errorSize);

// Range checks never touch the destination. capacity is a byte count, or -1
// when the caller cannot name one. Member reads stay inside their member;
// stream reads stay inside the whole validated archive, because the cursor
// API is a file stream rather than a member reader. With zeroMeansRest, a
// byte count of zero reads from the offset to the end of the member, which is
// the convention of the index-pair APIs.
int NarcResident_MemberSize(const NarcResidentIndex *index, long long member, uint32_t *size,
    char *error, size_t errorSize);
int NarcResident_MemberRange(const NarcResidentIndex *index, long long member, long long offset, long long bytes,
    int zeroMeansRest, uint32_t *sizeOut, uint32_t *endOut, char *error, size_t errorSize);
int NarcResident_ReadMember(const NarcResidentIndex *index, long long member, long long offset, long long bytes,
    int zeroMeansRest, void *dest, long long capacity, uint32_t *sizeOut, uint32_t *endOut,
    char *error, size_t errorSize);
int NarcResident_ReadStream(const NarcResidentIndex *index, uint32_t cursor, long long bytes,
    void *dest, long long capacity, char *error, size_t errorSize);
int NarcResident_Seek(const NarcResidentIndex *index, uint32_t cursor, long long delta, uint32_t *cursorOut,
    char *error, size_t errorSize);
int NarcResident_CheckCursor(const NarcResidentIndex *index, long long cursor, char *error, size_t errorSize);

#ifdef NARC_RESIDENT_TEST_HOOKS
// Test builds can fail one allocation, mapping or read at a chosen point.
extern int narcResidentTestFailAllocations; // fail this many allocations from now, after the skip
extern int narcResidentTestSkipAllocations;
extern int narcResidentTestFailMap;
extern int narcResidentTestFailRead;
extern void (*narcResidentTestReadHook)(const char *path);
#endif

#endif // POKEPLATINUM_PORT_NARC_RESIDENT_H
