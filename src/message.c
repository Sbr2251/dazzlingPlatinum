#include "message.h"

#include <nitro.h>
#include <stdio.h>
#include <string.h>

#include "constants/charcode.h"
#include "heap.h"
#include "narc.h"
#include "port/archive_members.h"
#include "string_gf.h"

#define KEY_START 596947
#define KEY_INC   18749

static void DecodeString(charcode_t *str, u32 len, u32 entryID)
{
    u32 key = (entryID + 1) * KEY_START;
    while (len--) {
        *str ^= key;
        str++;
        key += KEY_INC;
    }
}

/* One validated entry, copied with the destination's real size in hand. A
 * legal string can still be longer than a fixed save field -- Fletchinder
 * needs 12 charcodes and a nickname holds 11 -- so that case keeps what fits
 * and terminates it, rather than overrunning or aborting on a shipped name. */
static BOOL CopyEntry(const u8 *bytes, u32 size, u32 entryID, charcode_t *dst, u32 capacity)
{
    u32 offset, length;
    u16 seed;
    if (dst == NULL || capacity == 0 || !MessageMember_Entry(bytes, size, entryID, &offset, &length, &seed)) {
        if (dst != NULL && capacity != 0) dst[0] = CHAR_EOS;
        fprintf(stderr, "[message] entry %u doesn't fit its %u-byte bank\n", entryID, size);
        return FALSE;
    }
    u32 copied = length <= capacity ? length : capacity - 1;
    memcpy(dst, bytes + offset, copied * sizeof(charcode_t));
    DecodeString(dst, copied, entryID);
    if (copied < length) dst[copied] = CHAR_EOS;
    return TRUE;
}

static void FillString(const u8 *bytes, u32 size, u32 entryID, u32 heapID, String *string)
{
    u32 offset, length;
    u16 seed;
    if (!MessageMember_Entry(bytes, size, entryID, &offset, &length, &seed)) {
        String_Clear(string);
        return;
    }
    charcode_t *cstr = Heap_AllocAtEnd(heapID, length * sizeof(charcode_t));
    if (cstr == NULL) {
        String_Clear(string);
        return;
    }
    CopyEntry(bytes, size, entryID, cstr, length);
    u32 fitted = length <= string->maxSize ? length : string->maxSize;
    if (fitted == 0) { Heap_Free(cstr); String_Clear(string); return; }
    if (fitted < length && fitted != 0) cstr[fitted - 1] = CHAR_EOS;
    String_CopyNumChars(string, cstr, fitted);
    Heap_Free(cstr);
}

static String *NewString(const u8 *bytes, u32 size, u32 entryID, u32 heapID)
{
    u32 offset, length;
    u16 seed;
    if (!MessageMember_Entry(bytes, size, entryID, &offset, &length, &seed)) {
        return String_Init(4, heapID);
    }
    String *string = String_Init(length, heapID);
    if (string != NULL) FillString(bytes, size, entryID, heapID, string);
    return string;
}

static BOOL HandleView(NARC *narc, u32 bankID, const u8 **bytes, u32 *size)
{
    return narc != NULL && NARC_MemberView(narc, bankID, bytes, size);
}

MessageBank *MessageBank_Load(enum NarcID narcID, u32 bankID, u32 heapID, u32 *size)
{
    void *bank = NULL;
    *size = 0;
    NARC_TryAllocAndReadWholeMemberByIndexPair(narcID, bankID, heapID, &bank, size);
    return bank;
}

void MessageBank_Free(MessageBank *bank) { Heap_Free(bank); }

void MessageBank_Get(const MessageBank *bank, u32 bankSize, u32 entryID, charcode_t *dst, u32 capacity)
{
    CopyEntry((const u8 *)bank, bankSize, entryID, dst, capacity);
}

void MessageBank_GetFromNARC(enum NarcID narcID, u32 bankID, u32 entryID, u32 heapID, charcode_t *dst, u32 capacity)
{
    NARC *narc = NARC_ctor(narcID, heapID);
    const u8 *bytes;
    u32 size;
    if (HandleView(narc, bankID, &bytes, &size)) CopyEntry(bytes, size, entryID, dst, capacity);
    else if (capacity != 0) dst[0] = CHAR_EOS;
    NARC_dtor(narc);
}

void MessageBank_GetString(const MessageBank *bank, u32 bankSize, u32 entryID, String *string)
{
    FillString((const u8 *)bank, bankSize, entryID, HEAP_ID_SYSTEM, string);
}

String *MessageBank_GetNewString(const MessageBank *bank, u32 bankSize, u32 entryID, u32 heapID)
{
    return NewString((const u8 *)bank, bankSize, entryID, heapID);
}

void MessageBank_GetStringFromNARC(enum NarcID narcID, u32 bankID, u32 entryID, u32 heapID, String *string)
{
    NARC *narc = NARC_ctor(narcID, heapID);
    if (narc != NULL) MessageBank_GetStringFromHandle(narc, bankID, entryID, heapID, string);
    else String_Clear(string);
    NARC_dtor(narc);
}

void MessageBank_GetStringFromHandle(NARC *narc, u32 bankID, u32 entryID, u32 heapID, String *string)
{
    const u8 *bytes;
    u32 size;
    if (HandleView(narc, bankID, &bytes, &size)) FillString(bytes, size, entryID, heapID, string);
    else String_Clear(string);
}

String *MessageBank_GetNewStringFromNARC(enum NarcID narcID, u32 bankID, u32 entryID, u32 heapID)
{
    NARC *narc = NARC_ctor(narcID, heapID);
    String *string = narc != NULL ? MessageBank_GetNewStringFromHandle(narc, bankID, entryID, heapID) : String_Init(4, heapID);
    NARC_dtor(narc);
    return string;
}

String *MessageBank_GetNewStringFromHandle(NARC *narc, u32 bankID, u32 entryID, u32 heapID)
{
    const u8 *bytes;
    u32 size;
    return HandleView(narc, bankID, &bytes, &size) ? NewString(bytes, size, entryID, heapID) : String_Init(4, heapID);
}

u32 MessageBank_EntryCount(const MessageBank *bank, u32 bankSize)
{
    char error[128];
    return MessageMember_Validate((const u8 *)bank, bankSize, error, sizeof(error)) ? bank->count : 0;
}

u32 MessageBank_NARCEntryCount(enum NarcID narcID, u32 bankID)
{
    NARC *narc = NARC_ctor(narcID, HEAP_ID_SYSTEM);
    const u8 *bytes;
    u32 size = 0, count = 0;
    if (HandleView(narc, bankID, &bytes, &size)) count = MessageBank_EntryCount((const MessageBank *)bytes, size);
    NARC_dtor(narc);
    return count;
}

MessageLoader *MessageLoader_Init(enum MessageLoaderMode mode, enum NarcID narcID, u32 bankID, u32 heapID)
{
    MessageLoader *loader = Heap_AllocAtEnd(heapID, sizeof(MessageLoader));
    if (loader != NULL) {
        memset(loader, 0, sizeof(*loader));
        if (mode == MSG_LOADER_PRELOAD_ENTIRE_BANK) {
            loader->bank = MessageBank_Load(narcID, bankID, heapID, &loader->bankSize);
            if (loader->bank == NULL) {
                Heap_Free(loader);
                return NULL;
            }
        } else {
            loader->narc = NARC_ctor(narcID, heapID);
        }
        loader->mode = mode;
        loader->narcID = narcID;
        loader->bankID = bankID;
        loader->heapID = heapID;
    }
    return loader;
}

void MessageLoader_Free(MessageLoader *loader)
{
    if (loader != NULL) {
        if (loader->mode == MSG_LOADER_PRELOAD_ENTIRE_BANK) MessageBank_Free(loader->bank);
        else NARC_dtor(loader->narc);
        Heap_Free(loader);
    }
}

void MessageLoader_GetString(const MessageLoader *loader, u32 entryID, String *string)
{
    if (loader->mode == MSG_LOADER_PRELOAD_ENTIRE_BANK) FillString((const u8 *)loader->bank, loader->bankSize, entryID, loader->heapID, string);
    else MessageBank_GetStringFromHandle(loader->narc, loader->bankID, entryID, loader->heapID, string);
}

String *MessageLoader_GetNewString(const MessageLoader *loader, u32 entryID)
{
    return loader->mode == MSG_LOADER_PRELOAD_ENTIRE_BANK
        ? NewString((const u8 *)loader->bank, loader->bankSize, entryID, loader->heapID)
        : MessageBank_GetNewStringFromHandle(loader->narc, loader->bankID, entryID, loader->heapID);
}

u32 MessageLoader_MessageCount(const MessageLoader *loader)
{
    const u8 *bytes;
    u32 size;
    if (loader->mode == MSG_LOADER_PRELOAD_ENTIRE_BANK) return MessageBank_EntryCount(loader->bank, loader->bankSize);
    return HandleView(loader->narc, loader->bankID, &bytes, &size) ? MessageBank_EntryCount((const MessageBank *)bytes, size) : 0;
}

void MessageLoader_Get(const MessageLoader *loader, u32 entryID, charcode_t *dst, u32 capacity)
{
    const u8 *bytes;
    u32 size;
    if (loader->mode == MSG_LOADER_PRELOAD_ENTIRE_BANK) {
        CopyEntry((const u8 *)loader->bank, loader->bankSize, entryID, dst, capacity);
    } else if (HandleView(loader->narc, loader->bankID, &bytes, &size)) {
        CopyEntry(bytes, size, entryID, dst, capacity);
    } else if (capacity != 0) {
        dst[0] = CHAR_EOS;
    }
}

void MessageLoader_GetSpeciesName(u32 species, u32 heapID, charcode_t *dst, u32 capacity)
{
    MessageLoader *loader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_SPECIES_NAME, heapID);
    if (loader != NULL) MessageLoader_Get(loader, species, dst, capacity);
    else if (capacity != 0) dst[0] = CHAR_EOS;
    MessageLoader_Free(loader);
}

String *MessageLoader_GetSpeciesNameString(u32 species, u32 heapID)
{
    MessageLoader *loader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_SPECIES_NAME, heapID);
    String *string = loader != NULL ? MessageLoader_GetNewString(loader, species) : String_Init(4, heapID);
    MessageLoader_Free(loader);
    return string;
}
