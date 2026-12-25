#ifndef POKEPLATINUM_TRAINER_AURA_MENU_H
#define POKEPLATINUM_TRAINER_AURA_MENU_H

#include <nitro/types.h>
#include "field/field_system_decl.h"

typedef struct FieldTask FieldTask;

// Opens the native pixel-art Trainer Auras selector overlay (switch equipped Aura anytime outside battle).
void FieldTask_OpenTrainerAuraMenu(FieldSystem *fieldSystem);
BOOL StartMenu_SelectTrainerAuras(FieldTask *task);

#endif // POKEPLATINUM_TRAINER_AURA_MENU_H
