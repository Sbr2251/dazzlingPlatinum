#include "port/trainer_hd.h"

#include <stdlib.h>

#include "generated/trainer_classes.h"

// The simulator returns false on renderers without the HD OBJ sampler.
extern int SIM_G2_SetTrainer(const u8 *pixels, int x, int y, int priority, int palette);

typedef struct TrainerSheet {
    int trainerClass;
    int cells;
    const u8 (*frames)[160 * 160];
} TrainerSheet;

#include "trainer_hd_data.h"

static const Sprite *sOpponent;
static const TrainerSheet *sSheet;

void TrainerHD_Attach(Sprite *sprite, int trainerClass)
{
    const char *enabled = getenv("SIM_TRAINER_HD");
    if (enabled && enabled[0] == '0') {
        return;
    }

    for (int i = 0; i < NELEMS(sSheets); i++) {
        if (sSheets[i].trainerClass == trainerClass) {
            sOpponent = sprite;
            sSheet = &sSheets[i];
            return;
        }
    }
}

void TrainerHD_Hide(const Sprite *sprite)
{
    if (sprite == sOpponent) {
        SIM_G2_SetTrainer(NULL, 0, 0, 0, 0);
    }
}

void TrainerHD_Detach(const Sprite *sprite)
{
    if (sprite == sOpponent) {
        TrainerHD_Hide(sprite);
        sOpponent = NULL;
        sSheet = NULL;
    }
}

BOOL TrainerHD_Draw(const Sprite *sprite)
{
    if (sprite != sOpponent) {
        return FALSE;
    }

    // Use the cell selected by the original animation controller. This also
    // handles repeated cells and sequence changes during a trainer entrance.
    if ((sprite->type == CELL_ANIM_TYPE_CELL || sprite->type == CELL_ANIM_TYPE_VRAM_CELL)
        && sprite->affineOverwriteMode == NNS_G2D_RND_AFFINE_OVERWRITE_NONE && !sprite->flip) {
        const CellAnimationData *cell = (const CellAnimationData *)&sprite->animData;
        for (int i = 0; i < sSheet->cells && i < cell->cellBank->numCells; i++) {
            if (NNS_G2dGetCellDataByIdx(cell->cellBank, i) == cell->anim.pCurrentCell) {
                return SIM_G2_SetTrainer(sSheet->frames[i],
                    (sprite->position.x >> FX32_SHIFT) - 40,
                    (sprite->position.y >> FX32_SHIFT) - 40,
                    sprite->explicitPriority, sprite->explicitPaletteOffset);
            }
        }
    }
    TrainerHD_Hide(sprite);
    return FALSE;
}
