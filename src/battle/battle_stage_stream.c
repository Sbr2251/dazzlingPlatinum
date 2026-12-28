#include "battle/battle_stage_stream.h"

#include <nitro.h>
#include <nnsys.h>
#include <string.h>

#include "constants/graphics.h"
#include "constants/heap.h"
#include "constants/narc.h"

#include "battle/battle_gen5_mcss_anchor.h"
#include "battle_anim/ov12_022380BC.h"

#include "heap.h"
#include "narc.h"
#include "pokemon_mega_data.h"
#include "pokemon_sprite.h"
#include "vram_transfer.h"

#define STREAM_ROW_BYTES  64 // the texture is 128 wide, 4bpp
#define STREAM_TEX_BYTES  (STREAM_CANVAS_HEIGHT * STREAM_ROW_BYTES)
#define STREAM_TEX_ALLOC  (MAX_MON_SPRITES * STREAM_TEX_BYTES)
#define STREAM_VRAM_END   0x20000 // as the arena textures: bank B survives the menus
#define STREAM_HEAP_SPARE 0x20000 // battle heap left free after a load
#define STREAM_MAX_SKIP   60 // vblanks one frame may advance, after a pause
#define STREAM_NO_FRAME   0xFFFF
// Each battler's whole stream member is loaded into memory when the battle loads it, and
// frames decode straight from there. The DS-era machinery this replaces - one frame at a
// time through FS_ReadFileAsync, read/decode/upload budgets, stalls waiting on the card -
// only existed to fit 4 MB of RAM and a slow cartridge, neither of which the Mac has.

// A template with no member (a form or Spinda without B/W art in the NARC) gets a still member
// made here from its classic frame A, so it still stands on the Gen 5 billboard. The frame sits
// at the canvas's classic window, so at 1:1 it draws exactly where the classic sprite does.
// The LZ77 frame is all literals: a flag byte before every 8 bytes
#define CLASSIC_ROW_BYTES  (MON_SPRITE_FRAME_WIDTH / 2)
#define CLASSIC_RAW_BYTES  (CLASSIC_ROW_BYTES * MON_SPRITE_FRAME_HEIGHT)
#define CLASSIC_LZ_BYTES   (4 + CLASSIC_RAW_BYTES + (CLASSIC_RAW_BYTES + 7) / 8)
#define CLASSIC_HEAD_BYTES ((sizeof(MonStreamHeader) + sizeof(u32) + 2 + 3) & ~3)
#define CLASSIC_MEMBER     (CLASSIC_HEAD_BYTES + ((CLASSIC_LZ_BYTES + 3) & ~3))
#define NCGR_ROW_BYTES     0x50 // the classic sheet: two 80x80 frames side by side
#define CLASSIC_LZ77_TYPE  0x10

// A scaled member (a back) taller than BACK_ROOM frame pixels sinks by the rest, at most
// BACK_MAX_SINK, so its top clears the opponent's healthbar (OBJs, drawn over the 3D layer) and
// its feet go behind the textbox. Black/White have the 48 rows of the textbox above the touch
// screen; Platinum's sits on the top screen. Fronts and short backs stand on the ground
#define BACK_ROOM     100
#define BACK_MAX_SINK 40

typedef struct BattlerStream {
    u16 narcID; // the sprite template looked up last
    u16 character;
    MonStreamHeader *data; // the whole member; NULL: the template has no stream
    u32 size; // heap this battler holds
    u32 memberSize;
    const u8 *steps; // {frame, duration}
    u16 step;
    s16 left; // vblanks the step has left
    u16 rateLeft; // the part of a vblank (of STREAM_RATE_ONE) not counted yet at a slow rate
    u16 texFrame; // frame in the texture copy, STREAM_NO_FRAME before the first
    u16 shown; // frame in VRAM, STREAM_NO_FRAME when it has to be sent whole
    u16 queued; // frame queued for the next VBlank, STREAM_NO_FRAME if none
    u8 *texture; // STREAM_TEX_BYTES, what the VRAM block holds; zero outside the box
    u8 opaqueScanned;
    u8 opaqueTop;
    u8 opaqueBottom;
    u8 frontUnavailable; // keep the ordinary view until the next form or shot
    u16 member; // the loaded stream member, 0 for the classic frame
} BattlerStream;

typedef struct StageStream {
    PokemonSpriteManager *monSpriteMan;
    NNSGfdTexKey texKey;
    u32 texAddr;
    BOOL hasVram;
    u32 lastVBlank;
    u8 firstBattler; // updated first this frame
    u16 rate[MAX_MON_SPRITES]; // BattleStageStream_SetRate
    NARC *narc; // the header reads at a load, and the member table
    MonStreamIndexHeader *index; // all of member 0
    u32 indexEntries; // u16 entries in member 0
    BattlerStream battlers[MAX_MON_SPRITES];
} StageStream;

static StageStream sStageStream;
BattleStageStreamStats sSpriteStreamStats;
static u8 sFrameBuffer[STREAM_CANVAS_WIDTH * STREAM_CANVAS_HEIGHT / 2]; // one decompressed box

static void OpenFiles(void)
{
    sStageStream.narc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__MON_STREAM, HEAP_ID_BATTLE);

    if (sStageStream.narc == NULL) {
        return;
    }

    sStageStream.index = NARC_AllocAndReadWholeMember(sStageStream.narc, 0, HEAP_ID_BATTLE);

    if (sStageStream.index != NULL) {
        sStageStream.indexEntries = NARC_GetMemberSize(sStageStream.narc, 0) / sizeof(u16);
        sSpriteStreamStats.streamBytes += sStageStream.indexEntries * sizeof(u16) + sizeof(NARC);
        sSpriteStreamStats.indexVersion = sStageStream.index->version == 0 ? 1 : sStageStream.index->version;
    }
}

static void CloseFiles(void)
{
    if (sStageStream.index != NULL) {
        Heap_Free(sStageStream.index);
        sStageStream.index = NULL;
        sSpriteStreamStats.streamBytes -= sStageStream.indexEntries * sizeof(u16) + sizeof(NARC);
    }

    if (sStageStream.narc != NULL) {
        NARC_dtor(sStageStream.narc);
        sStageStream.narc = NULL;
    }
}

void BattleStageStream_Init(PokemonSpriteManager *monSpriteMan)
{
    int i;
    u32 addr;

    memset(&sStageStream, 0, sizeof(sStageStream));
    memset(&sSpriteStreamStats, 0, sizeof(sSpriteStreamStats));
    sStageStream.monSpriteMan = monSpriteMan;
    sStageStream.lastVBlank = OS_GetVBlankCount();

    for (i = 0; i < MAX_MON_SPRITES; i++) {
        sStageStream.battlers[i].texFrame = STREAM_NO_FRAME;
        sStageStream.battlers[i].opaqueScanned = 0;
        sStageStream.battlers[i].shown = STREAM_NO_FRAME;
        sStageStream.battlers[i].queued = STREAM_NO_FRAME;
        sStageStream.rate[i] = STREAM_RATE_ONE;
        sSpriteStreamStats.frame[i] = STREAM_NO_FRAME;
    }

    sStageStream.texKey = NNS_GfdAllocTexVram(STREAM_TEX_ALLOC, FALSE, 0);

    if (sStageStream.texKey == NNS_GFD_ALLOC_ERROR_TEXKEY) {
        return;
    }

    addr = NNS_GfdGetTexKeyAddr(sStageStream.texKey);

    if (addr + STREAM_TEX_ALLOC > STREAM_VRAM_END) {
        NNS_GfdFreeTexVram(sStageStream.texKey);
        return;
    }

    OpenFiles();

    if (sStageStream.index == NULL) {
        CloseFiles();
        NNS_GfdFreeTexVram(sStageStream.texKey);
        return;
    }

    sStageStream.texAddr = addr;
    sStageStream.hasVram = TRUE;
    sSpriteStreamStats.vramAddr = addr;
    sSpriteStreamStats.heapFreeMin = HeapExp_FndGetTotalFreeSize(HEAP_ID_BATTLE);
}

static void Unload(int index)
{
    BattlerStream *stream = &sStageStream.battlers[index];

    if (stream->data != NULL) {
        Heap_Free(stream->data);
        stream->data = NULL;
    }

    if (stream->texture != NULL) {
        Heap_Free(stream->texture);
        stream->texture = NULL;
    }

    sSpriteStreamStats.streamBytes -= stream->size;
    stream->size = 0;
    stream->texFrame = STREAM_NO_FRAME;
    stream->opaqueScanned = 0;
    stream->shown = STREAM_NO_FRAME;
    stream->queued = STREAM_NO_FRAME;
    sSpriteStreamStats.loadedMask &= ~(1 << index);
    sSpriteStreamStats.classicMask &= ~(1 << index);
    sSpriteStreamStats.frame[index] = STREAM_NO_FRAME;
    sSpriteStreamStats.member[index] = 0;
}

void BattleStageStream_Free(void)
{
    int i;

    for (i = 0; i < MAX_MON_SPRITES; i++) {
        Unload(i);
    }

    CloseFiles();

    if (sStageStream.hasVram) {
        NNS_GfdFreeTexVram(sStageStream.texKey);
        sStageStream.hasVram = FALSE;
    }

    sStageStream.monSpriteMan = NULL;
    sSpriteStreamStats.vramAddr = 0;
}

static u16 IndexEntry(u32 entry)
{
    return entry < sStageStream.indexEntries ? ((const u16 *)sStageStream.index)[entry] : 0;
}

static u16 FindMember(const PokemonSpriteTemplate *template)
{
    u32 entries[2];
    u16 member = 0;
    int i, count = MonStream_IndexEntries(sStageStream.index, template, entries);

    for (i = 0; i < count && member == 0; i++) {
        member = IndexEntry(entries[i]);
    }

    return member;
}

static BOOL IsSubstituteDoll(const PokemonSpriteTemplate *template)
{
    return template->narcID == NARC_INDEX_POKETOOL__POKEGRA__PL_OTHERPOKE
        && (template->character == SUBSTITUTE_BACK_NCGR || template->character == SUBSTITUTE_FRONT_NCGR);
}

// Takes what a loaded member would: the member, a texture copy and the heap spare
static BOOL AllocMember(BattlerStream *stream, u32 memberSize)
{
    if (HeapExp_FndGetTotalFreeSize(HEAP_ID_BATTLE) < memberSize + STREAM_TEX_BYTES + STREAM_HEAP_SPARE) {
        return FALSE;
    }

    stream->memberSize = memberSize;
    stream->data = Heap_Alloc(HEAP_ID_BATTLE, memberSize);
    stream->texture = Heap_Alloc(HEAP_ID_BATTLE, STREAM_TEX_BYTES);
    return stream->data != NULL && stream->texture != NULL;
}

static void FinishLoad(int index, u16 member)
{
    BattlerStream *stream = &sStageStream.battlers[index];

    stream->steps = (const u8 *)&stream->data->frameOffsets[stream->data->numFrames];
    memset(stream->texture, 0, STREAM_TEX_BYTES);
    stream->size = stream->memberSize + STREAM_TEX_BYTES;
    stream->step = 0;
    stream->left = stream->steps[1];
    stream->rateLeft = 0;
    stream->member = member;

    sSpriteStreamStats.loads++;
    sSpriteStreamStats.member[index] = member;
    sSpriteStreamStats.streamBytes += stream->size;
    sSpriteStreamStats.loadedMask |= 1 << index;
    sSpriteStreamStats.heapFree = HeapExp_FndGetTotalFreeSize(HEAP_ID_BATTLE);

    if (sSpriteStreamStats.heapFree < sSpriteStreamStats.heapFreeMin) {
        sSpriteStreamStats.heapFreeMin = sSpriteStreamStats.heapFree;
    }
}

// A still member from the template's classic frame A (Spinda's spots painted on), for the
// templates the NARC has no stream for. The Substitute doll stays classic.
static void LoadClassic(int index, const PokemonSpriteTemplate *template)
{
    BattlerStream *stream = &sStageStream.battlers[index];
    NNSG2dCharacterData *charData;
    MonStreamHeader *data;
    void *ncgr;
    const u8 *raw;
    u8 *steps, *out;
    int row, i;

    if (IsSubstituteDoll(template)) {
        return;
    }

    ncgr = NARC_AllocAndReadWholeMemberByIndexPair(template->narcID, template->character, HEAP_ID_BATTLE);

    if (ncgr == NULL) {
        sSpriteStreamStats.loadFailures++;
        return;
    }

    if (!NNS_G2dGetUnpackedCharacterData(ncgr, &charData) || charData->szByte < NCGR_ROW_BYTES * MON_SPRITE_FRAME_HEIGHT) {
        Heap_Free(ncgr);
        sSpriteStreamStats.loadFailures++;
        return;
    }

    if (!AllocMember(stream, CLASSIC_MEMBER)) {
        Heap_Free(ncgr);
        sSpriteStreamStats.loadFailures++;
        Unload(index);
        return;
    }

    raw = charData->pRawData;
    PokemonSprite_Decrypt(charData->pRawData, template->narcID);

    if (template->spindaSpots != 0) {
        PokemonSprite_DrawSpindaSpots(charData->pRawData, template->personality, TRUE);
    }

    memset(stream->data, 0, CLASSIC_MEMBER);
    data = stream->data;
    data->numFrames = 1;
    data->scale = MON_STREAM_SCALE_ONE;
    data->numSteps = 1;
    data->left = STREAM_CLASSIC_LEFT / 2;
    data->width = CLASSIC_ROW_BYTES;
    data->top = STREAM_CLASSIC_TOP;
    data->height = MON_SPRITE_FRAME_HEIGHT;
    data->frameOffsets[0] = CLASSIC_HEAD_BYTES;
    steps = (u8 *)&data->frameOffsets[1];
    steps[0] = 0;
    steps[1] = 255;

    out = (u8 *)data + CLASSIC_HEAD_BYTES;
    *out++ = CLASSIC_LZ77_TYPE;
    *out++ = CLASSIC_RAW_BYTES & 0xFF;
    *out++ = (CLASSIC_RAW_BYTES >> 8) & 0xFF;
    *out++ = (CLASSIC_RAW_BYTES >> 16) & 0xFF;

    for (row = 0; row < MON_SPRITE_FRAME_HEIGHT; row++) {
        for (i = 0; i < CLASSIC_ROW_BYTES; i++) {
            int n = row * CLASSIC_ROW_BYTES + i;

            if ((n & 7) == 0) {
                *out++ = 0; // the next 8 bytes are literals
            }

            *out++ = raw[row * NCGR_ROW_BYTES + i];
        }
    }

    Heap_Free(ncgr);

    if (!MonStream_IsValid(stream->data, stream->memberSize)) {
        sSpriteStreamStats.loadFailures++;
        Unload(index);
        return;
    }

    FinishLoad(index, 0);
    sSpriteStreamStats.classicMask |= 1 << index;
}

// Loads the battler's whole stream member into memory. The classic frame shows until the
// first frame decodes, which now happens on the next BeginFrame, not after a card read.
static void Load(int index, const PokemonSpriteTemplate *template)
{
    BattlerStream *stream = &sStageStream.battlers[index];
    NARC *narc = sStageStream.narc;
    MonStreamHeader head;
    u32 headerSize;
    u16 member;
    OSTick start;

    Unload(index);
    stream->narcID = template->narcID;
    stream->character = template->character;

    member = FindMember(template);

    if (member == 0 || member >= narc->numFiles) {
        LoadClassic(index, template);
        return;
    }

    start = OS_GetTick();

    stream->memberSize = NARC_GetMemberSize(narc, member);
    if (stream->memberSize < sizeof(head)
        || !NARC_ReadMemberAt(narc, member, 0, sizeof(head), &head)) {
        sSpriteStreamStats.loadFailures++;
        return;
    }
    headerSize = MonStream_HeaderSize(&head);

    if (headerSize > stream->memberSize) {
        sSpriteStreamStats.loadFailures++;
        return;
    }

    if (!AllocMember(stream, stream->memberSize)) {
        sSpriteStreamStats.loadFailures++;
        Unload(index);
        return;
    }

    // The header was already read above; read the rest of the member in right behind it
    *stream->data = head;

    if (!NARC_ReadMemberAt(narc, member, sizeof(head), stream->memberSize - sizeof(head), stream->data->frameOffsets)
        || !MonStream_IsValid(stream->data, stream->memberSize)) {
        sSpriteStreamStats.loadFailures++;
        Unload(index);
        return;
    }

    FinishLoad(index, member);

    if (OS_GetTick() - start > sSpriteStreamStats.loadTicksMax) {
        sSpriteStreamStats.loadTicksMax = OS_GetTick() - start;
    }
}

static u16 StepFrame(const BattlerStream *stream, int step)
{
    return stream->steps[step * 2];
}

// Moves on by the vblanks gone. Every frame is already in memory, so a step never waits.
static void Advance(BattlerStream *stream, u32 elapsed, BOOL frozen, u32 rate)
{
    int next;

    if (frozen) {
        stream->step = 0;
        stream->left = stream->steps[1];
        return;
    }

    // Below STREAM_RATE_ONE a vblank counts for less; at 0 the step holds
    if (rate == 0) {
        return;
    }

    elapsed = elapsed * rate + stream->rateLeft;
    stream->rateLeft = elapsed % STREAM_RATE_ONE;
    stream->left -= elapsed / STREAM_RATE_ONE;

    while (stream->left <= 0) {
        next = stream->step + 1 < stream->data->numSteps ? stream->step + 1 : 0;
        stream->step = next;
        stream->left += stream->steps[next * 2 + 1];
    }
}

// Decompresses a frame from the resident member into the battler's texture copy; a bad
// frame drops the stream
static BOOL DecodeFrame(int index, u16 frame)
{
    BattlerStream *stream = &sStageStream.battlers[index];
    const MonStreamHeader *data = stream->data;
    const u8 *packed = (const u8 *)data + data->frameOffsets[frame];
    OSTick start = OS_GetTick();
    int row;

    if (!MonStream_IsFrameValid(data, packed)) {
        sSpriteStreamStats.readFailures++;
        Unload(index);
        return FALSE;
    }

    MI_UncompressLZ8(packed, sFrameBuffer);

    for (row = 0; row < data->height; row++) {
        memcpy(stream->texture + (data->top + row) * STREAM_ROW_BYTES + data->left, sFrameBuffer + row * data->width, data->width);
    }

    if (!stream->opaqueScanned) {
        int minY = STREAM_CANVAS_HEIGHT;
        int maxY = -1;
        int sy, sx;
        for (sy = 0; sy < data->height; sy++) {
            int y = data->top + sy;
            const u8 *p = stream->texture + y * STREAM_ROW_BYTES + data->left;
            for (sx = 0; sx < data->width; sx++) {
                if (p[sx] != 0) {
                    if (y < minY) {
                        minY = y;
                    }
                    if (y > maxY) {
                        maxY = y;
                    }
                    break;
                }
            }
        }
        if (maxY >= minY) {
            stream->opaqueTop = (u8)minY;
            stream->opaqueBottom = (u8)maxY;
        } else {
            stream->opaqueTop = 0;
            stream->opaqueBottom = STREAM_CANVAS_HEIGHT - 1;
        }
        stream->opaqueScanned = 1;
    }

    stream->texFrame = frame;
    sSpriteStreamStats.decodeTicksThisFrame += OS_GetTick() - start;
    return TRUE;
}

// Queues the texture copy: the box rows, or the whole texture when VRAM may hold something else
static void SendFrame(int index)
{
    BattlerStream *stream = &sStageStream.battlers[index];
    const MonStreamHeader *data = stream->data;
    u32 addr = sStageStream.texAddr + index * STREAM_TEX_BYTES;
    u32 offset, size;

    if (stream->shown == STREAM_NO_FRAME) {
        offset = 0;
        size = STREAM_TEX_BYTES;
    } else {
        offset = data->top * STREAM_ROW_BYTES;
        size = data->height * STREAM_ROW_BYTES;
    }

    DC_FlushRange(stream->texture + offset, size);

    if (VramTransfer_Request(NNS_GFD_DST_3D_TEX_VRAM, addr + offset, stream->texture + offset, size)) {
        stream->queued = stream->texFrame;
        sSpriteStreamStats.uploads++;
        sSpriteStreamStats.bytesThisFrame += size;
    }
}

static void UpdateBattler(int index, u32 elapsed, BOOL visible, BOOL frozen)
{
    BattlerStream *stream = &sStageStream.battlers[index];
    u16 want;

    // Another screen may have used the texture VRAM while the arena was hidden; the texture
    // copy is still good
    if (!visible) {
        stream->shown = STREAM_NO_FRAME;
        return;
    }

    if (stream->texFrame != STREAM_NO_FRAME) {
        Advance(stream, elapsed, frozen, sStageStream.rate[index]);
    }

    want = StepFrame(stream, stream->step);

    if (want != stream->texFrame) {
        if (stream->texFrame == STREAM_NO_FRAME) {
            stream->left = stream->steps[stream->step * 2 + 1];
        }

        if (!DecodeFrame(index, want)) {
            return;
        }
    }

    if (stream->texFrame != stream->shown) {
        SendFrame(index);
    }
}

// Both views share a palette. Use the current template as the source of truth
// even under the shell, when the form changes before the sprite is visible.
static void SelectMegaFront(PokemonSpriteTemplate *view)
{
    if (view->narcID == NARC_INDEX_POKETOOL__POKEGRA__PL_POKEGRA && view->character % 6 < 2) {
        // Base art is laid out as back pair, front pair, palette pair.
        view->character += 2;
    } else if (view->narcID == NARC_INDEX_POKETOOL__POKEGRA__PL_OTHERPOKE) {
        for (int i = 0; i < sMegaEvolutionTableSize; i++) {
            if (view->character == sMegaEvolutionTable[i].spriteCharacter) {
                view->character++;
                break;
            }
        }
    }
}

void BattleStageStream_BeginFrame(BOOL visible, BOOL frozen, const PokemonSprite *frontSprite)
{
    u32 now, elapsed;
    int k;

    if (sStageStream.monSpriteMan == NULL) {
        return;
    }

    now = OS_GetVBlankCount();
    elapsed = now - sStageStream.lastVBlank;
    sStageStream.lastVBlank = now;

    if (elapsed > STREAM_MAX_SKIP) {
        elapsed = STREAM_MAX_SKIP;
    }

    sSpriteStreamStats.bytesThisFrame = 0;
    sSpriteStreamStats.decodeTicksThisFrame = 0;
    sSpriteStreamStats.drawnMask = 0;

    sStageStream.firstBattler = (sStageStream.firstBattler + 1) % MAX_MON_SPRITES;

    for (k = 0; k < MAX_MON_SPRITES; k++) {
        int i = (sStageStream.firstBattler + k) % MAX_MON_SPRITES;
        BattlerStream *stream = &sStageStream.battlers[i];
        const PokemonSprite *sprite = &sStageStream.monSpriteMan->sprites[i];

        // What was queued last frame went out at the VBlank
        if (stream->queued != STREAM_NO_FRAME) {
            stream->shown = stream->queued;
            stream->queued = STREAM_NO_FRAME;
            sSpriteStreamStats.frame[i] = stream->shown;
        }

        if (!sStageStream.hasVram || !sprite->active) {
            if (stream->data != NULL) {
                Unload(i);
            }

            stream->narcID = 0;
            stream->character = 0;
            stream->frontUnavailable = FALSE;
            continue;
        }

        PokemonSpriteTemplate view = sprite->template;
        if (sprite != frontSprite || view.narcID != stream->narcID || view.character != stream->character) {
            stream->frontUnavailable = FALSE;
        }
        if (sprite == frontSprite && !stream->frontUnavailable) {
            SelectMegaFront(&view);
        }
        if (view.narcID != stream->narcID || view.character != stream->character) {
            Load(i, &view);
            if (stream->data == NULL && view.character != sprite->template.character) {
                Load(i, &sprite->template);
                stream->frontUnavailable = TRUE;
            }
        }

        if (stream->data != NULL) {
            UpdateBattler(i, elapsed, visible, frozen);
        }
    }

    if (sSpriteStreamStats.bytesThisFrame > sSpriteStreamStats.maxBytesPerFrame) {
        sSpriteStreamStats.maxBytesPerFrame = sSpriteStreamStats.bytesThisFrame;
    }

    if (sSpriteStreamStats.decodeTicksThisFrame > sSpriteStreamStats.maxDecodeTicks) {
        sSpriteStreamStats.maxDecodeTicks = sSpriteStreamStats.decodeTicksThisFrame;
    }
}

// What is queued now goes to VRAM at the VBlank, before the hardware renders what is drawn now
BOOL BattleStageStream_Bind(int index)
{
    PokemonSpriteManager *monSpriteMan = sStageStream.monSpriteMan;

    if (monSpriteMan == NULL
        || index < 0
        || index >= MAX_MON_SPRITES
        || sStageStream.battlers[index].data == NULL
        || (sStageStream.battlers[index].shown == STREAM_NO_FRAME && sStageStream.battlers[index].queued == STREAM_NO_FRAME)
        || monSpriteMan->sprites[index].transforms.mosaicIntensity != 0) {
        return FALSE;
    }

    G3_TexImageParam(GX_TEXFMT_PLTT16, GX_TEXGEN_TEXCOORD, GX_TEXSIZE_S128, GX_TEXSIZE_T128, GX_TEXREPEAT_NONE, GX_TEXFLIP_NONE, monSpriteMan->imageProxy.attr.plttUse, sStageStream.texAddr + index * STREAM_TEX_BYTES);
    sSpriteStreamStats.drawnMask |= 1 << index;
    sSpriteStreamStats.drawnEver |= 1 << index;
    return TRUE;
}

void BattleStageStream_Unbind(void)
{
    PokemonSpriteManager *monSpriteMan = sStageStream.monSpriteMan;

    G3_TexImageParam(monSpriteMan->imageProxy.attr.fmt, GX_TEXGEN_TEXCOORD, monSpriteMan->imageProxy.attr.sizeS, monSpriteMan->imageProxy.attr.sizeT, GX_TEXREPEAT_NONE, GX_TEXFLIP_NONE, monSpriteMan->imageProxy.attr.plttUse, monSpriteMan->charBaseAddr);
}

void BattleStageStream_SetRate(int index, u32 rate)
{
    if (index >= 0 && index < MAX_MON_SPRITES) {
        sStageStream.rate[index] = rate > STREAM_RATE_ONE ? STREAM_RATE_ONE : rate;
    }
}

const u8 *BattleStageStream_GetFrame(int index)
{
    if (sStageStream.monSpriteMan == NULL
        || index < 0
        || index >= MAX_MON_SPRITES
        || sStageStream.battlers[index].data == NULL
        || sStageStream.battlers[index].texFrame == STREAM_NO_FRAME) {
        return NULL;
    }

    return sStageStream.battlers[index].texture;
}

int BattleStageStream_GetScale(int index)
{
    if (index < 0 || index >= MAX_MON_SPRITES || sStageStream.battlers[index].data == NULL) {
        return MON_STREAM_SCALE_ONE;
    }

    return MonStream_Scale(sStageStream.battlers[index].data);
}

BOOL BattleStageStream_GetOpaqueBounds(int index, int *outTop, int *outBottom, int *outTexHeight)
{
    const BattlerStream *stream;
    if (index < 0 || index >= MAX_MON_SPRITES) {
        return FALSE;
    }
    stream = &sStageStream.battlers[index];
    if (stream->data == NULL || !stream->opaqueScanned) {
        return FALSE;
    }
    *outTop = stream->opaqueTop;
    *outBottom = stream->opaqueBottom;
    *outTexHeight = STREAM_CANVAS_HEIGHT;
    return TRUE;
}

// Black 2's sprite origin in this battler's stream canvas (battle_gen5_mcss_anchor.h, made by
// tools/gen5_sprites/gen5_anchor.py from the pokebw2 decomp's MCSS data): FALSE for a classic frame,
// a form (PL_OTHERPOKE) or a face without Black 2 data. A female member takes the male anchor.
BOOL BattleStageStream_GetMcssAnchor(int index, int *outU, int *outV)
{
    const BattlerStream *stream;
    int species, file;
    const short *a;

    if (index < 0 || index >= MAX_MON_SPRITES) {
        return FALSE;
    }
    stream = &sStageStream.battlers[index];
    if (stream->data == NULL || stream->member == 0 || stream->narcID != NARC_INDEX_POKETOOL__POKEGRA__PL_POKEGRA) {
        return FALSE;
    }
    species = stream->character / 6;
    file = stream->character % 6;
    if (species >= GEN5_MCSS_ANCHOR_COUNT || file >= 4) {
        return FALSE;
    }
    a = &sGen5McssAnchor[species][(file >= 2) ? 2 : 0];
    if (a[0] == GEN5_MCSS_ANCHOR_NONE || a[1] == GEN5_MCSS_ANCHOR_NONE) {
        return FALSE;
    }
    *outU = a[0];
    *outV = a[1];
    return TRUE;
}

void BattleStageStream_CanvasRect(int index, const PokemonSpriteTransforms *transforms, const PokemonSpriteDrawRect *rect, BattleStageStreamRect *out)
{
    const MonStreamHeader *data = sStageStream.battlers[index].data;
    int scale = MonStream_Scale(data);
    int boxU0, boxV0, boxU1, boxV1; // what a side reaching the frame's edge extends to
    int frameX, frameY, frameW, frameH; // the classic frame on screen; flipped when negative
    int x0, x1, y0, y1; // the quad in the frame, in eighths of a pixel
    int sink = 0; // frame pixels

    // At 1:1 the whole canvas; scaled, the stream's box, as the canvas could pass the widest mesh
    if (scale == MON_STREAM_SCALE_ONE) {
        boxU0 = 0;
        boxV0 = 0;
        boxU1 = STREAM_CANVAS_WIDTH;
        boxV1 = STREAM_CANVAS_HEIGHT;
    } else {
        boxU0 = data->left * 2;
        boxV0 = data->top;
        boxU1 = (data->left + data->width) * 2;
        boxV1 = data->top + data->height;
        sink = (MON_STREAM_GROUND_V - data->top) * scale / MON_STREAM_SCALE_ONE - BACK_ROOM;
        sink = sink < 0 ? 0 : (sink > BACK_MAX_SINK ? BACK_MAX_SINK : sink);
    }

    if (!transforms->partialDraw) {
        frameX = rect->x;
        frameY = rect->y;
        frameW = rect->width;
        frameH = rect->height;
        out->u0 = boxU0;
        out->v0 = boxV0;
        out->u1 = boxU1;
        out->v1 = boxV1;
    } else {
        // The window [drawXOffset, + drawWidth) x [drawYOffset, + drawHeight) of the frame,
        // drawn 1:1
        frameX = rect->x - transforms->drawXOffset;
        frameY = rect->y - transforms->drawYOffset;
        frameW = MON_SPRITE_FRAME_WIDTH;
        frameH = MON_SPRITE_FRAME_HEIGHT;
        x1 = transforms->drawXOffset + transforms->drawWidth;
        y1 = transforms->drawYOffset + transforms->drawHeight;
        out->u0 = transforms->drawXOffset == 0 ? boxU0 : MON_STREAM_TEXEL_U(transforms->drawXOffset, scale);
        out->v0 = transforms->drawYOffset == 0 ? boxV0 : MON_STREAM_TEXEL_V(transforms->drawYOffset, scale);
        out->u1 = x1 >= MON_SPRITE_FRAME_WIDTH ? boxU1 : MON_STREAM_TEXEL_U(x1 - 1, scale) + 1;
        out->v1 = y1 >= MON_SPRITE_FRAME_HEIGHT ? boxV1 : MON_STREAM_TEXEL_V(y1 - 1, scale) + 1;
    }

    x0 = MON_STREAM_FRAME_X8(out->u0, scale);
    x1 = MON_STREAM_FRAME_X8(out->u1, scale);
    y0 = MON_STREAM_FRAME_Y8(out->v0, scale);
    y1 = MON_STREAM_FRAME_Y8(out->v1, scale);
    out->x = frameX + x0 * frameW / (MON_SPRITE_FRAME_WIDTH * MON_STREAM_SCALE_ONE);
    out->y = frameY + y0 * frameH / (MON_SPRITE_FRAME_HEIGHT * MON_STREAM_SCALE_ONE);
    out->width = x1 * frameW / (MON_SPRITE_FRAME_WIDTH * MON_STREAM_SCALE_ONE) - x0 * frameW / (MON_SPRITE_FRAME_WIDTH * MON_STREAM_SCALE_ONE);
    out->height = y1 * frameH / (MON_SPRITE_FRAME_HEIGHT * MON_STREAM_SCALE_ONE) - y0 * frameH / (MON_SPRITE_FRAME_HEIGHT * MON_STREAM_SCALE_ONE);
    out->centreX = frameX * FX32_ONE + (x0 + x1) * frameW * (FX32_ONE / 2 / MON_STREAM_SCALE_ONE) / MON_SPRITE_FRAME_WIDTH;
    out->centreY = frameY * FX32_ONE + (y0 + y1) * frameH * (FX32_ONE / 2 / MON_STREAM_SCALE_ONE) / MON_SPRITE_FRAME_HEIGHT;

    if (sink != 0) {
        sink = sink * frameH / MON_SPRITE_FRAME_HEIGHT;
        out->y += sink;
        out->centreY += sink * FX32_ONE;
    }
}
