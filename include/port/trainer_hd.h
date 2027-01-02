#ifndef POKEPLATINUM_PORT_TRAINER_HD_H
#define POKEPLATINUM_PORT_TRAINER_HD_H

#include "sprite.h"

void TrainerHD_Attach(Sprite *sprite, int trainerClass);
BOOL TrainerHD_Draw(const Sprite *sprite);
void TrainerHD_Hide(const Sprite *sprite);
void TrainerHD_Detach(const Sprite *sprite);

#endif
