#ifndef POKEPLATINUM_TEXTURE_RESOURCE_MANAGER_H
#define POKEPLATINUM_TEXTURE_RESOURCE_MANAGER_H

#include <nnsys.h>

typedef struct FieldTextureManager_t FieldTextureManager;

FieldTextureManager *TextureResourceManager_Create(void);
int TextureResourceManager_LoadTexture(FieldTextureManager *textureManager, NNSG3dResTex *textureResource);
void TextureResourceManager_Free(FieldTextureManager *textureManager);
void TextureResourceManager_FreeSlot(FieldTextureManager *textureManager, int slotIndex);
void TextureResourceManager_FreeAllSlots(FieldTextureManager *textureManager);

// Plays another film on a moving texture: `film` names an entry of data/fldtanime.narc with the same picture size and
// colours as `texture`. Pass the texture's own name to go back. Reloading the map also goes back.
BOOL TextureResourceManager_SwapFilm(FieldTextureManager *textureManager, const char *texture, const char *film);
void TextureResourceManager_Destroy(FieldTextureManager *textureManager);

#endif // POKEPLATINUM_TEXTURE_RESOURCE_MANAGER_H
