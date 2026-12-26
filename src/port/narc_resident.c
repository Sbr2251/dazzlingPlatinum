#include "port/narc_resident.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#ifndef _WIN32
#include <sys/mman.h>
#endif
#include <unistd.h>

extern int fileno(FILE *stream);

#ifdef NARC_RESIDENT_TEST_HOOKS
int narcResidentTestFailAllocations;
int narcResidentTestSkipAllocations;
int narcResidentTestFailMap;
int narcResidentTestFailRead;
void (*narcResidentTestReadHook)(const char *path);
#endif

static void *NarcAlloc(size_t size, int zeroed)
{
#ifdef NARC_RESIDENT_TEST_HOOKS
    if (narcResidentTestSkipAllocations > 0) {
        narcResidentTestSkipAllocations--;
    } else if (narcResidentTestFailAllocations > 0) {
        narcResidentTestFailAllocations--;
        return NULL;
    }
#endif
    return zeroed ? calloc(1, size) : malloc(size);
}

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

static uint16_t ReadLE16(const uint8_t *p)
{
    return (uint16_t)(p[0] | (p[1] << 8));
}

static uint32_t ReadLE32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

void NarcResidentCache_Init(NarcResidentCache *cache, const char *const *paths,
    const unsigned char *snapshots, NarcResidentIndex **entries, size_t count, int forceHeap)
{
    pthread_mutex_init(&cache->lock, NULL);
    cache->paths = paths;
    cache->snapshots = snapshots;
    cache->entries = entries;
    cache->count = count;
    cache->liveGenerations = 0;
    cache->liveBytes = 0;
    cache->forceHeap = forceHeap;
}

static void DestroyIndex(NarcResidentIndex *index)
{
    if (index->bytes != NULL) {
#ifndef _WIN32
        if (index->mapped) {
            munmap((void *)(uintptr_t)index->bytes, index->length);
        } else
#endif
        {
            free((void *)(uintptr_t)index->bytes);
        }
    }
    free(index->members);
    free(index);
}

void NarcResident_Release(NarcResidentIndex *index)
{
    NarcResidentCache *cache;
    int destroy = 0;

    if (index == NULL) {
        return;
    }
    cache = index->cache;
    pthread_mutex_lock(&cache->lock);
    if (index->refs != 0) {
        index->refs--;
    }
    if (index->refs == 0) {
        cache->liveGenerations--;
        cache->liveBytes -= index->length;
        destroy = 1;
    }
    pthread_mutex_unlock(&cache->lock);
    if (destroy) {
        DestroyIndex(index);
    }
}

unsigned int NarcResidentCache_LiveGenerations(NarcResidentCache *cache)
{
    unsigned int live;
    pthread_mutex_lock(&cache->lock);
    live = cache->liveGenerations;
    pthread_mutex_unlock(&cache->lock);
    return live;
}

static NarcFileIdentity IdentityOf(const struct stat *st)
{
    NarcFileIdentity identity = { 0 };
    identity.device = (long long)st->st_dev;
    identity.inode = (long long)st->st_ino;
    identity.size = (long long)st->st_size;
    identity.modified = (long long)st->st_mtime;
    identity.changed = (long long)st->st_ctime;
#if defined(__APPLE__)
    identity.modifiedNs = st->st_mtimespec.tv_nsec;
    identity.changedNs = st->st_ctimespec.tv_nsec;
#elif !defined(_WIN32)
    identity.modifiedNs = st->st_mtim.tv_nsec;
    identity.changedNs = st->st_ctim.tv_nsec;
#endif
    return identity;
}

int NarcResident_SameIdentity(const NarcFileIdentity *a, const NarcFileIdentity *b)
{
    return a->device == b->device && a->inode == b->inode && a->size == b->size
        && a->modified == b->modified && a->changed == b->changed
        && a->modifiedNs == b->modifiedNs && a->changedNs == b->changedNs;
}

/*
 * Parse one archive image. Every extent check subtracts from a bound that an
 * earlier check already validated, so a hostile size field cannot wrap the
 * arithmetic. Member spans only have to run forwards inside the data section:
 * the sprite archives alias members, so spans are not monotonic as a set.
 */
static int ParseIndex(NarcResidentIndex *index, char *error, size_t errorSize)
{
    const uint8_t *bytes = index->bytes;
    size_t length = index->length;
    uint32_t fatbStart, fatbSize, memberCount, btnfStart, btnfSize, fimgStart, fimgSize, dataSize;

    if (length < 16 || memcmp(bytes, "NARC", 4) != 0 || ReadLE16(bytes + 4) != 0xFFFE) {
        return Fail(error, errorSize, "archive %d (%s): not a NARC file (%zu bytes)",
            index->id, index->path, length);
    }
    if ((size_t)ReadLE32(bytes + 8) != length) {
        return Fail(error, errorSize, "archive %d (%s): header says %u bytes, the file holds %zu",
            index->id, index->path, ReadLE32(bytes + 8), length);
    }
    fatbStart = ReadLE16(bytes + 12);
    if (ReadLE16(bytes + 14) != 3 || fatbStart < 16 || (size_t)fatbStart > length || length - fatbStart < 12
        || memcmp(bytes + fatbStart, "BTAF", 4) != 0) {
        return Fail(error, errorSize, "archive %d (%s): no member table at header offset %u of %zu bytes",
            index->id, index->path, fatbStart, length);
    }
    fatbSize = ReadLE32(bytes + fatbStart + 4);
    memberCount = ReadLE16(bytes + fatbStart + 8);
    if (fatbSize != 12 + memberCount * 8 || (size_t)fatbSize > length - fatbStart) {
        return Fail(error, errorSize,
            "archive %d (%s): member table of %u bytes does not hold its %u members inside %zu bytes",
            index->id, index->path, fatbSize, memberCount, length);
    }
    btnfStart = fatbStart + fatbSize;
    if (length - btnfStart < 8 || memcmp(bytes + btnfStart, "BTNF", 4) != 0) {
        return Fail(error, errorSize, "archive %d (%s): no name section at %u of %zu bytes",
            index->id, index->path, btnfStart, length);
    }
    btnfSize = ReadLE32(bytes + btnfStart + 4);
    if (btnfSize < 8 || (size_t)btnfSize > length - btnfStart) {
        return Fail(error, errorSize, "archive %d (%s): name section of %u bytes at %u leaves the %zu-byte file",
            index->id, index->path, btnfSize, btnfStart, length);
    }
    fimgStart = btnfStart + btnfSize;
    if (length - fimgStart < 8 || memcmp(bytes + fimgStart, "GMIF", 4) != 0) {
        return Fail(error, errorSize, "archive %d (%s): no data section at %u of %zu bytes",
            index->id, index->path, fimgStart, length);
    }
    fimgSize = ReadLE32(bytes + fimgStart + 4);
    if (fimgSize < 8 || (size_t)fimgSize != length - fimgStart) {
        return Fail(error, errorSize,
            "archive %d (%s): data section of %u bytes at %u does not end the %zu-byte file",
            index->id, index->path, fimgSize, fimgStart, length);
    }
    dataSize = fimgSize - 8;

    index->members = memberCount != 0
        ? NarcAlloc(sizeof(*index->members) * memberCount, 0)
        : NULL;
    if (memberCount != 0 && index->members == NULL) {
        return Fail(error, errorSize, "archive %d (%s): cannot allocate the %u-member index",
            index->id, index->path, memberCount);
    }
    for (uint32_t i = 0; i < memberCount; i++) {
        uint32_t start = ReadLE32(bytes + fatbStart + 12 + i * 8);
        uint32_t end = ReadLE32(bytes + fatbStart + 16 + i * 8);
        if (start > end || end > dataSize) {
            return Fail(error, errorSize,
                "archive %d (%s): member %u spans %u..%u, outside the %u-byte data section",
                index->id, index->path, i, start, end, dataSize);
        }
        index->members[i].offset = fimgStart + 8 + start;
        index->members[i].size = end - start;
    }
    index->fatbStart = fatbStart;
    index->fimgStart = fimgStart;
    index->memberCount = memberCount;
    return 1;
}

NarcResidentIndex *NarcResidentCache_Stage(NarcResidentCache *cache, int id, int snapshot,
    char *error, size_t errorSize)
{
    NarcResidentIndex *index;
    FILE *file;
    struct stat st;
    const char *path;
    int fd;

    if (id < 0 || (size_t)id >= cache->count || cache->paths[id] == NULL) {
        Fail(error, errorSize, "archive %d: no such archive in a table of %zu", id, cache->count);
        return NULL;
    }
    path = cache->paths[id];
    file = fopen(path, "rb");
    if (file == NULL) {
        Fail(error, errorSize, "archive %d (%s): cannot open the file", id, path);
        return NULL;
    }
    fd = fileno(file);
    if (fd < 0 || fstat(fd, &st) != 0) {
        fclose(file);
        Fail(error, errorSize, "archive %d (%s): cannot stat the file", id, path);
        return NULL;
    }
    if (st.st_size < 0 || (unsigned long long)st.st_size > 0xFFFFFFFFull) {
        fclose(file);
        Fail(error, errorSize, "archive %d (%s): %lld bytes cannot be a NARC", id, path, (long long)st.st_size);
        return NULL;
    }

    index = NarcAlloc(sizeof(*index), 1);
    if (index == NULL) {
        fclose(file);
        Fail(error, errorSize, "archive %d (%s): cannot allocate the archive index", id, path);
        return NULL;
    }
    index->cache = cache;
    index->id = id;
    index->path = path;
    index->length = (size_t)st.st_size;
    index->identity = IdentityOf(&st);
    index->refs = 1;

    // Reloadable archives and the Windows build read an owned copy. A mapping
    // onto a file that a rebuild truncates in place can fault on the next
    // touch, long before anyone asks for a reload.
    if (!snapshot && !cache->forceHeap && index->length != 0) {
#ifndef _WIN32
        void *mapped = NULL;
#ifdef NARC_RESIDENT_TEST_HOOKS
        if (!narcResidentTestFailMap)
#endif
        {
            mapped = mmap(NULL, index->length, PROT_READ, MAP_PRIVATE, fd, 0);
        }
        if (mapped != NULL && mapped != MAP_FAILED) {
            index->bytes = mapped;
            index->mapped = 1;
        }
#endif
    }
    if (index->bytes == NULL) {
        uint8_t *owned = NarcAlloc(index->length != 0 ? index->length : 1, 0);
        struct stat after;
        NarcFileIdentity afterIdentity;
        size_t read;

        if (owned == NULL) {
            fclose(file);
            Fail(error, errorSize, "archive %d (%s): cannot allocate %zu bytes for the file copy",
                id, path, index->length);
            free(index);
            return NULL;
        }
        read = 0;
        while (read < index->length) {
            size_t want = index->length - read > 65536 ? 65536 : index->length - read;
            size_t got = fread(owned + read, 1, want, file);
            if (got == 0) break;
            read += got;
#ifdef NARC_RESIDENT_TEST_HOOKS
            if (narcResidentTestReadHook != NULL) narcResidentTestReadHook(path);
#endif
        }
#ifdef NARC_RESIDENT_TEST_HOOKS
        if (narcResidentTestFailRead && read != 0) {
            read--;
        }
#endif
        // The copy only counts when the file stood still for the whole read:
        // a rebuilt file can otherwise splice two generations into one buffer.
        if (read != index->length || fstat(fd, &after) != 0
            || (afterIdentity = IdentityOf(&after), !NarcResident_SameIdentity(&index->identity, &afterIdentity))) {
            fclose(file);
            free(owned);
            Fail(error, errorSize, "archive %d (%s): read %zu of %zu bytes, or the file changed during the read",
                id, path, read, index->length);
            free(index);
            return NULL;
        }
        index->bytes = owned;
    }
    fclose(file);

    if (!ParseIndex(index, error, errorSize)) {
        DestroyIndex(index);
        return NULL;
    }
    pthread_mutex_lock(&cache->lock);
    cache->liveGenerations++;
    cache->liveBytes += index->length;
    pthread_mutex_unlock(&cache->lock);
    return index;
}

NarcResidentIndex *NarcResidentCache_Acquire(NarcResidentCache *cache, int id, char *error, size_t errorSize)
{
    NarcResidentIndex *index;
    NarcResidentIndex *staged;

    if (id < 0 || (size_t)id >= cache->count || cache->paths[id] == NULL) {
        Fail(error, errorSize, "archive %d: no such archive in a table of %zu", id, cache->count);
        return NULL;
    }
    pthread_mutex_lock(&cache->lock);
    index = cache->entries[id];
    if (index != NULL) {
        index->refs++;
    }
    pthread_mutex_unlock(&cache->lock);
    if (index != NULL) {
        return index;
    }

    // Load with no lock held. Another thread can publish first, and that
    // generation wins so every handle of an archive agrees on its bytes.
    staged = NarcResidentCache_Stage(cache, id,
        cache->snapshots != NULL && cache->snapshots[id] != 0, error, errorSize);
    if (staged == NULL) {
        return NULL;
    }
    pthread_mutex_lock(&cache->lock);
    index = cache->entries[id];
    if (index == NULL) {
        cache->entries[id] = staged;
        index = staged;
        staged = NULL;
    }
    index->refs++;
    pthread_mutex_unlock(&cache->lock);
    NarcResident_Release(staged);
    return index;
}

static const NarcMemberSpan *MemberSpan(const NarcResidentIndex *index, long long member,
    char *error, size_t errorSize)
{
    if (member < 0 || (unsigned long long)member >= index->memberCount) {
        Fail(error, errorSize, "archive %d (%s): member %lld is outside its %u members",
            index->id, index->path, member, index->memberCount);
        return NULL;
    }
    return &index->members[member];
}

int NarcResident_MemberSize(const NarcResidentIndex *index, long long member, uint32_t *size,
    char *error, size_t errorSize)
{
    const NarcMemberSpan *span = MemberSpan(index, member, error, errorSize);
    if (span == NULL) {
        return 0;
    }
    *size = span->size;
    return 1;
}

int NarcResident_MemberRange(const NarcResidentIndex *index, long long member, long long offset, long long bytes,
    int zeroMeansRest, uint32_t *sizeOut, uint32_t *endOut, char *error, size_t errorSize)
{
    const NarcMemberSpan *span = MemberSpan(index, member, error, errorSize);
    uint32_t size;

    if (span == NULL) {
        return 0;
    }
    if (offset < 0 || (unsigned long long)offset > span->size || bytes < 0
        || (unsigned long long)bytes > span->size) {
        return Fail(error, errorSize,
            "archive %d (%s): member %lld read at offset %lld for %lld bytes leaves its %u bytes",
            index->id, index->path, member, offset, bytes, span->size);
    }
    size = bytes != 0 || !zeroMeansRest ? (uint32_t)bytes : span->size - (uint32_t)offset;
    if (size > span->size - (uint32_t)offset) {
        return Fail(error, errorSize,
            "archive %d (%s): member %lld read at offset %lld for %lld bytes leaves its %u bytes",
            index->id, index->path, member, offset, bytes, span->size);
    }
    if (sizeOut != NULL) {
        *sizeOut = size;
    }
    if (endOut != NULL) {
        *endOut = span->offset + (uint32_t)offset + size;
    }
    return 1;
}

int NarcResident_ReadMember(const NarcResidentIndex *index, long long member, long long offset, long long bytes,
    int zeroMeansRest, void *dest, long long capacity, uint32_t *sizeOut, uint32_t *endOut,
    char *error, size_t errorSize)
{
    uint32_t size, end;

    if (!NarcResident_MemberRange(index, member, offset, bytes, zeroMeansRest, &size, &end, error, errorSize)) {
        return 0;
    }
    if (capacity >= 0 && (unsigned long long)capacity < size) {
        return Fail(error, errorSize,
            "archive %d (%s): member %lld read of %u bytes at offset %lld does not fit a %lld-byte buffer",
            index->id, index->path, member, size, offset, capacity);
    }
    if (dest == NULL && size != 0) {
        return Fail(error, errorSize, "archive %d (%s): member %lld read of %u bytes has no destination",
            index->id, index->path, member, size);
    }
    if (size != 0) {
        memcpy(dest, index->bytes + (end - size), size);
    }
    if (sizeOut != NULL) {
        *sizeOut = size;
    }
    if (endOut != NULL) {
        *endOut = end;
    }
    return 1;
}

int NarcResident_MemberView(const NarcResidentIndex *index, long long member, const uint8_t **bytes,
    uint32_t *size, char *error, size_t errorSize)
{
    const NarcMemberSpan *span = MemberSpan(index, member, error, errorSize);
    if (span == NULL) return 0;
    *bytes = index->bytes + span->offset;
    *size = span->size;
    return 1;
}

int NarcResident_ReadStream(const NarcResidentIndex *index, uint32_t cursor, long long bytes,
    void *dest, long long capacity, char *error, size_t errorSize)
{
    if ((size_t)cursor > index->length || bytes < 0
        || (unsigned long long)bytes > index->length - cursor) {
        return Fail(error, errorSize,
            "archive %d (%s): stream read of %lld bytes at %u leaves the %zu-byte archive",
            index->id, index->path, bytes, cursor, index->length);
    }
    if (capacity >= 0 && capacity < bytes) {
        return Fail(error, errorSize,
            "archive %d (%s): stream read of %lld bytes at %u does not fit a %lld-byte buffer",
            index->id, index->path, bytes, cursor, capacity);
    }
    if (dest == NULL && bytes != 0) {
        return Fail(error, errorSize, "archive %d (%s): stream read of %lld bytes has no destination",
            index->id, index->path, bytes);
    }
    if (bytes != 0) {
        memcpy(dest, index->bytes + cursor, (size_t)bytes);
    }
    return 1;
}

int NarcResident_Seek(const NarcResidentIndex *index, uint32_t cursor, long long delta, uint32_t *cursorOut,
    char *error, size_t errorSize)
{
    if ((size_t)cursor > index->length || delta < 0
        || (unsigned long long)delta > index->length - cursor) {
        return Fail(error, errorSize, "archive %d (%s): seek of %lld bytes at %u leaves the %zu-byte archive",
            index->id, index->path, delta, cursor, index->length);
    }
    *cursorOut = cursor + (uint32_t)delta;
    return 1;
}

int NarcResident_CheckCursor(const NarcResidentIndex *index, long long cursor, char *error, size_t errorSize)
{
    if (cursor < 0 || (unsigned long long)cursor > index->length) {
        return Fail(error, errorSize, "archive %d (%s): cursor %lld is outside the %zu-byte archive",
            index->id, index->path, cursor, index->length);
    }
    return 1;
}

void NarcResidentCache_Clear(NarcResidentCache *cache)
{
    // Drop the cache reference to every published generation. Pinned
    // generations stay alive for their handles, as they do after a reload.
    for (size_t i = 0; i < cache->count; i++) {
        NarcResidentIndex *index;
        pthread_mutex_lock(&cache->lock);
        index = cache->entries[i];
        cache->entries[i] = NULL;
        pthread_mutex_unlock(&cache->lock);
        NarcResident_Release(index);
    }
}

int NarcResident_VerifyOnDisk(NarcResidentIndex *index)
{
    // Identity alone can miss a same-length write in the timestamp's
    // resolution (Windows stat has no nanoseconds here), and it can't see a
    // read that spliced two writes. Comparing every byte against a fresh
    // open can: a torn snapshot doesn't match either finished file. When
    // anything looks off the reload simply refuses.
    FILE *file = fopen(index->path, "rb");
    struct stat st;
    uint8_t chunk[65536];
    size_t done = 0;
    int ok = 1;
    if (file == NULL) return 0;
    if (fstat(fileno(file), &st) != 0 || st.st_size < 0 || (size_t)st.st_size != index->length) ok = 0;
    while (ok && done < index->length) {
        size_t want = index->length - done > sizeof(chunk) ? sizeof(chunk) : index->length - done;
        if (fread(chunk, 1, want, file) != want || memcmp(chunk, index->bytes + done, want) != 0) ok = 0;
        else done += want;
    }
    if (ok && (fgetc(file) != EOF || fstat(fileno(file), &st) != 0)) ok = 0;
    if (ok) {
        NarcFileIdentity now = IdentityOf(&st);
        ok = NarcResident_SameIdentity(&index->identity, &now);
    }
    fclose(file);
    return ok;
}

int NarcResidentCache_ReloadPair(NarcResidentCache *cache, int idA, long long memberA,
    NarcResidentMemberValidator validateA, int idB, long long memberB,
    NarcResidentMemberValidator validateB, uint32_t *sizeA, uint32_t *sizeB, char *error, size_t errorSize)
{
    NarcResidentIndex *freshA = NULL, *freshB = NULL, *oldA, *oldB;
    uint32_t bytesA, bytesB;

    if (idA == idB) {
        return Fail(error, errorSize, "archive %d cannot reload as both halves of a pair", idA);
    }
    // Stage and validate both candidates before anything moves. The fresh
    // copies are always owned bytes, and each one must still be the file on
    // disk once its partner has been read, so the pair can't splice the two
    // sides of a rebuild that is still running.
    freshA = NarcResidentCache_Stage(cache, idA, 1, error, errorSize);
    if (freshA != NULL) {
        freshB = NarcResidentCache_Stage(cache, idB, 1, error, errorSize);
    }
    if (freshA == NULL || freshB == NULL
        || !NarcResident_MemberSize(freshA, memberA, &bytesA, error, errorSize)
        || !NarcResident_MemberSize(freshB, memberB, &bytesB, error, errorSize)) {
        NarcResident_Release(freshA);
        NarcResident_Release(freshB);
        return 0;
    }
    const uint8_t *viewA, *viewB;
    uint32_t viewSizeA, viewSizeB;
    NarcResident_MemberView(freshA, memberA, &viewA, &viewSizeA, error, errorSize);
    NarcResident_MemberView(freshB, memberB, &viewB, &viewSizeB, error, errorSize);
    if ((validateA != NULL && !validateA(viewA, viewSizeA, error, errorSize))
        || (validateB != NULL && !validateB(viewB, viewSizeB, error, errorSize))) {
        NarcResident_Release(freshA);
        NarcResident_Release(freshB);
        return 0;
    }
    if (bytesA == 0 || bytesB == 0) {
        Fail(error, errorSize,
            "archive %d (%s) member %lld holds %u bytes and archive %d (%s) member %lld holds %u; both must have content",
            idA, freshA->path, memberA, bytesA, idB, freshB->path, memberB, bytesB);
        NarcResident_Release(freshA);
        NarcResident_Release(freshB);
        return 0;
    }
    if (!NarcResident_VerifyOnDisk(freshA) || !NarcResident_VerifyOnDisk(freshB) || !NarcResident_VerifyOnDisk(freshA)) {
        Fail(error, errorSize,
            "archive %d (%s) and archive %d (%s) changed while the pair was being read; try again once the build finishes",
            idA, freshA->path, idB, freshB->path);
        NarcResident_Release(freshA);
        NarcResident_Release(freshB);
        return 0;
    }

    // One lock hold publishes both, so no reader can see half a generation.
    // The retired generations lose only the cache reference here; handles
    // that pinned them free them, through the allocator that made them, when
    // they let go.
    pthread_mutex_lock(&cache->lock);
    oldA = cache->entries[idA];
    oldB = cache->entries[idB];
    cache->entries[idA] = freshA;
    cache->entries[idB] = freshB;
    pthread_mutex_unlock(&cache->lock);
    NarcResident_Release(oldA);
    NarcResident_Release(oldB);
    if (sizeA != NULL) {
        *sizeA = bytesA;
    }
    if (sizeB != NULL) {
        *sizeB = bytesB;
    }
    return 1;
}

size_t NarcResidentCache_LiveBytes(NarcResidentCache *cache)
{
    size_t bytes;
    pthread_mutex_lock(&cache->lock);
    bytes = cache->liveBytes;
    pthread_mutex_unlock(&cache->lock);
    return bytes;
}

NarcResidentIndex *NarcResidentCache_Peek(NarcResidentCache *cache, int id)
{
    NarcResidentIndex *index = NULL;
    if (id < 0 || (size_t)id >= cache->count) {
        return NULL;
    }
    pthread_mutex_lock(&cache->lock);
    index = cache->entries[id];
    if (index != NULL) {
        index->refs++;
    }
    pthread_mutex_unlock(&cache->lock);
    return index;
}

void NarcResidentCache_Publish(NarcResidentCache *cache, NarcResidentIndex **candidates,
    NarcResidentIndex **retired, size_t count)
{
    // One lock hold for the whole set, so no reader can see half a
    // generation. Retired archives lose only the cache reference here. The
    // caller owns the retired array (its set is fixed), so publishing has
    // no allocation that could fail and leave the caller believing a
    // generation went in when none did.
    size_t retiredCount = 0;

    pthread_mutex_lock(&cache->lock);
    for (size_t i = 0; i < count; i++) {
        NarcResidentIndex *candidate = candidates[i];
        if (candidate == NULL) {
            continue;
        }
        retired[retiredCount++] = cache->entries[candidate->id];
        cache->entries[candidate->id] = candidate;
    }
    pthread_mutex_unlock(&cache->lock);
    for (size_t i = 0; i < retiredCount; i++) {
        NarcResident_Release(retired[i]);
    }
}

int NarcResident_FileIdentity(const char *path, NarcFileIdentity *identity)
{
    struct stat st;
    memset(identity, 0, sizeof(*identity));
    if (stat(path, &st) != 0) {
        return 0;
    }
    *identity = IdentityOf(&st);
    return 1;
}

int NarcResident_ReadFileSnapshot(const char *path, uint8_t **bytes, size_t *size,
    NarcFileIdentity *identity, char *error, size_t errorSize)
{
    FILE *file;
    struct stat st;
    uint8_t *owned;
    size_t length, read = 0;
    NarcFileIdentity before, after;

    *bytes = NULL;
    *size = 0;
    file = fopen(path, "rb");
    if (file == NULL) {
        return Fail(error, errorSize, "%s: cannot open the file", path);
    }
    if (fstat(fileno(file), &st) != 0 || st.st_size < 0 || (unsigned long long)st.st_size > 0xFFFFFFFFull) {
        fclose(file);
        return Fail(error, errorSize, "%s: cannot stat the file, or it is too large", path);
    }
    length = (size_t)st.st_size;
    before = IdentityOf(&st);
    owned = NarcAlloc(length != 0 ? length : 1, 0);
    if (owned == NULL) {
        fclose(file);
        return Fail(error, errorSize, "%s: cannot allocate %zu bytes for the file copy", path, length);
    }
    while (read < length) {
        size_t want = length - read > 65536 ? 65536 : length - read;
        size_t got = fread(owned + read, 1, want, file);
        if (got == 0) break;
        read += got;
#ifdef NARC_RESIDENT_TEST_HOOKS
        if (narcResidentTestReadHook != NULL) narcResidentTestReadHook(path);
#endif
    }
    if (read != length || fstat(fileno(file), &st) != 0
        || (after = IdentityOf(&st), !NarcResident_SameIdentity(&before, &after))) {
        fclose(file);
        free(owned);
        return Fail(error, errorSize, "%s: read %zu of %zu bytes, or the file changed during the read",
            path, read, length);
    }
    fclose(file);

    // The same torn-write check VerifyOnDisk makes for archives: compare
    // every byte against a fresh open, then the identity again.
    file = fopen(path, "rb");
    int ok = file != NULL && fstat(fileno(file), &st) == 0 && st.st_size >= 0
        && (size_t)st.st_size == length;
    size_t done = 0;
    uint8_t chunk[65536];
    while (ok && done < length) {
        size_t want = length - done > sizeof(chunk) ? sizeof(chunk) : length - done;
        if (fread(chunk, 1, want, file) != want || memcmp(chunk, owned + done, want) != 0) ok = 0;
        else done += want;
    }
    if (file != NULL) {
        if (ok && (fgetc(file) != EOF || fstat(fileno(file), &st) != 0)) ok = 0;
        if (ok) {
            after = IdentityOf(&st);
            ok = NarcResident_SameIdentity(&before, &after);
        }
        fclose(file);
    }
    if (!ok) {
        free(owned);
        return Fail(error, errorSize, "%s: changed while it was being read; try again once the build finishes", path);
    }
    *bytes = owned;
    *size = length;
    if (identity != NULL) {
        *identity = before;
    }
    return 1;
}
