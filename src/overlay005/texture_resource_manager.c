#include "overlay005/texture_resource_manager.h"

#include <nitro.h>
#include <string.h>

#include "billboard_vram_transfer.h"
#include "heap.h"
#include "narc.h"
#include "vram_transfer.h"

// The most moving textures one area's set may hold. The DS had room for 16; the city sets have more.
#define MAX_ANIMATED_TEXTURES 64

typedef struct {
    char name[16];
    u8 animationData[18][2];
} TextureAnimationData;

typedef struct {
    u8 *textureData;
    int textureSize;
    NNSG3dResTex *textureResource;
    void *narcData;
    void *replacedNarcData; // the film before this one, kept until its last transfer has run
    TextureAnimationData *animationData;
    int textureIndex; // the texture's own entry, whichever film is playing
    u16 currentFrame;
    u16 frameCounter;
} TextureSlot;

typedef struct {
    u32 textureCount;
    TextureAnimationData animationData[0];
} TextureDataHeader;

typedef struct FieldTextureManager_t {
    void *dataBuffer;
    TextureDataHeader *dataHeader;
    TextureSlot textureSlots[MAX_ANIMATED_TEXTURES];
} FieldTextureManager;

static int TextureResourceManager_LoadSingleTexture(FieldTextureManager *textureManager, NNSG3dResTex *textureResource, int textureIndex, NARC *narc);

FieldTextureManager *TextureResourceManager_Create(void)
{
    FieldTextureManager *textureManager = Heap_Alloc(HEAP_ID_FIELD1, sizeof(FieldTextureManager));

    GF_ASSERT(textureManager);

    for (int slotIndex = 0; slotIndex < MAX_ANIMATED_TEXTURES; slotIndex++) {
        textureManager->textureSlots[slotIndex].currentFrame = 0;
        textureManager->textureSlots[slotIndex].frameCounter = 0;
        textureManager->textureSlots[slotIndex].textureData = NULL;
        textureManager->textureSlots[slotIndex].textureResource = NULL;
        textureManager->textureSlots[slotIndex].animationData = NULL;
        textureManager->textureSlots[slotIndex].narcData = NULL;
        textureManager->textureSlots[slotIndex].replacedNarcData = NULL;
    }

    return textureManager;
}

int TextureResourceManager_LoadTexture(FieldTextureManager *textureManager, NNSG3dResTex *textureResource)
{
    int loadedCount = 0;
    NARC *narc = NARC_ctor(NARC_INDEX_DATA__FLDTANIME, HEAP_ID_FIELD1);

    textureManager->dataBuffer = NARC_AllocAndReadWholeMember(narc, 0, 4);
    textureManager->dataHeader = (TextureDataHeader *)textureManager->dataBuffer;

    for (int textureIndex = 0; textureIndex < textureManager->dataHeader->textureCount; textureIndex++) {
        if (TextureResourceManager_LoadSingleTexture(textureManager, textureResource, textureIndex, narc) >= 0) {
            loadedCount++;
        }
    }

    NARC_dtor(narc);

    return loadedCount;
}

static int TextureResourceManager_LoadSingleTexture(FieldTextureManager *textureManager, NNSG3dResTex *textureResource, int textureIndex, NARC *narc)
{
    int slotIndex;
    char debugString[40];

    if (textureManager == NULL) {
        return -1;
    }

    for (slotIndex = 0; slotIndex < MAX_ANIMATED_TEXTURES; slotIndex++) {
        if (textureManager->textureSlots[slotIndex].narcData == NULL) {
            break;
        }
    }

    if (slotIndex == MAX_ANIMATED_TEXTURES || textureResource == NULL) {
        return -1;
    }

    textureManager->textureSlots[slotIndex].textureData = GetTextureDataBufferFromResourceName(textureResource, textureManager->dataHeader->animationData[textureIndex].name);

    if (textureManager->textureSlots[slotIndex].textureData == NULL) {
        return -1;
    }

    textureManager->textureSlots[slotIndex].textureSize = CalcTextureDataSizeFromResourceName(textureResource, textureManager->dataHeader->animationData[textureIndex].name);
    sprintf(debugString, "data/fld_anime%d.bin", textureIndex);
    textureManager->textureSlots[slotIndex].textureIndex = textureIndex;
    textureManager->textureSlots[slotIndex].animationData = &(textureManager->dataHeader->animationData[textureIndex]);
    textureManager->textureSlots[slotIndex].narcData = NARC_AllocAndReadWholeMember(narc, textureIndex + 1, 4);
    textureManager->textureSlots[slotIndex].textureResource = NNS_G3dGetTex((NNSG3dResFileHeader *)textureManager->textureSlots[slotIndex].narcData);

    return slotIndex;
}

void TextureResourceManager_Free(FieldTextureManager *textureManager)
{
    if (textureManager == NULL) {
        return;
    }

    for (int slotIndex = 0; slotIndex < MAX_ANIMATED_TEXTURES; slotIndex++) {
        TextureSlot *textureSlot = &textureManager->textureSlots[slotIndex];

        if (textureSlot->replacedNarcData != NULL) {
            Heap_Free(textureSlot->replacedNarcData);
            textureSlot->replacedNarcData = NULL;
        }

        if (textureSlot->narcData == NULL || textureSlot->animationData == NULL) {
            continue;
        }

        if (textureSlot->animationData->animationData[textureSlot->currentFrame][1] <= textureSlot->frameCounter) {
            textureSlot->frameCounter = 0;
            textureSlot->currentFrame++;

            if (textureSlot->animationData->animationData[textureSlot->currentFrame][0] == 0xff) {
                textureSlot->currentFrame = 0;
            }

            VramTransfer_Request(NNS_GFD_DST_3D_TEX_VRAM, (u32)textureSlot->textureData, GetTextureDataVRAMBuffer(textureSlot->textureResource, textureSlot->animationData->animationData[textureSlot->currentFrame][0]), textureSlot->textureSize);
        } else {
            textureSlot->frameCounter++;
        }
    }
}

static int TextureResourceManager_FindEntry(const FieldTextureManager *textureManager, const char *name)
{
    for (int i = 0; i < (int)textureManager->dataHeader->textureCount; i++) {
        if (strncmp(textureManager->dataHeader->animationData[i].name, name, sizeof(textureManager->dataHeader->animationData[i].name)) == 0) {
            return i;
        }
    }

    return -1;
}

BOOL TextureResourceManager_SwapFilm(FieldTextureManager *textureManager, const char *texture, const char *film)
{
    if (textureManager == NULL) {
        return FALSE;
    }

    int textureIndex = TextureResourceManager_FindEntry(textureManager, texture);
    int filmIndex = TextureResourceManager_FindEntry(textureManager, film);

    if (textureIndex < 0 || filmIndex < 0) {
        return FALSE;
    }

    for (int slotIndex = 0; slotIndex < MAX_ANIMATED_TEXTURES; slotIndex++) {
        TextureSlot *textureSlot = &textureManager->textureSlots[slotIndex];

        if (textureSlot->narcData == NULL || textureSlot->animationData == NULL || textureSlot->textureIndex != textureIndex) {
            continue;
        }

        NARC *narc = NARC_ctor(NARC_INDEX_DATA__FLDTANIME, HEAP_ID_FIELD1);

        if (textureSlot->replacedNarcData != NULL) {
            Heap_Free(textureSlot->replacedNarcData);
        }

        textureSlot->replacedNarcData = textureSlot->narcData;
        textureSlot->narcData = NARC_AllocAndReadWholeMember(narc, filmIndex + 1, HEAP_ID_FIELD1);
        NARC_dtor(narc);

        textureSlot->textureResource = NNS_G3dGetTex((NNSG3dResFileHeader *)textureSlot->narcData);
        textureSlot->animationData = &textureManager->dataHeader->animationData[filmIndex];
        textureSlot->currentFrame = 0;
        textureSlot->frameCounter = 0;

        VramTransfer_Request(NNS_GFD_DST_3D_TEX_VRAM, (u32)textureSlot->textureData, GetTextureDataVRAMBuffer(textureSlot->textureResource, textureSlot->animationData->animationData[0][0]), textureSlot->textureSize);
        return TRUE;
    }

    return FALSE;
}

void TextureResourceManager_FreeSlot(FieldTextureManager *textureManager, int slotIndex)
{
    if (textureManager == NULL) {
        return;
    }

    if (textureManager->textureSlots[slotIndex].narcData) {
        Heap_Free(textureManager->textureSlots[slotIndex].narcData);
    }

    if (textureManager->textureSlots[slotIndex].replacedNarcData) {
        Heap_Free(textureManager->textureSlots[slotIndex].replacedNarcData);
        textureManager->textureSlots[slotIndex].replacedNarcData = NULL;
    }

    if (textureManager->textureSlots[slotIndex].animationData != NULL) {
        textureManager->textureSlots[slotIndex].animationData = NULL;
    }

    textureManager->textureSlots[slotIndex].currentFrame = 0;
    textureManager->textureSlots[slotIndex].frameCounter = 0;
}

void TextureResourceManager_FreeAllSlots(FieldTextureManager *textureManager)
{
    if (textureManager == NULL) {
        return;
    }

    for (int slotIndex = 0; slotIndex < MAX_ANIMATED_TEXTURES; slotIndex++) {
        TextureResourceManager_FreeSlot(textureManager, slotIndex);
    }

    Heap_Free(textureManager->dataBuffer);
}

void TextureResourceManager_Destroy(FieldTextureManager *textureManager)
{
    if (textureManager != NULL) {
        Heap_Free(textureManager);
        textureManager = NULL;
    }
}
