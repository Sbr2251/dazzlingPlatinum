#include "side_quests.h"

#include <nitro.h>

#include "constants/fieldmap.h"
#include "constants/moves.h"
#include "constants/savedata/vars_flags.h"
#include "constants/species.h"

#include "vars_flags.h"

static const SideQuestDef sSideQuests[SIDE_QUEST_COUNT] = {
    [SIDE_QUEST_JUBILIFE_QUICK_CLAW] = {
        .id = SIDE_QUEST_JUBILIFE_QUICK_CLAW,
        .mapHeader = MAP_HEADER_JUBILIFE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_JUBILIFE_CITY,
        .type = SIDE_QUEST_TYPE_SHOW_MOVE,
        .targetCount = 0,
        .targetSpecies = SPECIES_NONE,
        .targetMove = MOVE_QUICK_ATTACK,
        .activeFlag = FLAG_SQ_JUBILIFE_QUICK_CLAW_ACTIVE,
        .doneFlag = FLAG_SQ_JUBILIFE_QUICK_CLAW_DONE,
        .progressVar = 0,
        .startLocation = "Trainers' School",
        .title = "First Strike",
        .objective = "Show mon w/ Quick Attack",
        .rewardName = "Quick Claw",
    },
    [SIDE_QUEST_JUBILIFE_SHINX] = {
        .id = SIDE_QUEST_JUBILIFE_SHINX,
        .mapHeader = MAP_HEADER_JUBILIFE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_JUBILIFE_CITY,
        .type = SIDE_QUEST_TYPE_SHOW_SPECIES,
        .targetCount = 0,
        .targetSpecies = SPECIES_SHINX,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_SQ_JUBILIFE_SHINX_ACTIVE,
        .doneFlag = FLAG_SQ_JUBILIFE_SHINX_DONE,
        .progressVar = 0,
        .startLocation = "Poketch Co. 1F",
        .title = "Static Sensor",
        .objective = "Show a Shinx",
        .rewardName = "Silk Scarf",
    },
    [SIDE_QUEST_JUBILIFE_BIDOOF] = {
        .id = SIDE_QUEST_JUBILIFE_BIDOOF,
        .mapHeader = MAP_HEADER_JUBILIFE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_JUBILIFE_CITY,
        .type = SIDE_QUEST_TYPE_DEFEAT_SPECIES,
        .targetCount = 3,
        .targetSpecies = SPECIES_BIDOOF,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_SQ_JUBILIFE_BIDOOF_ACTIVE,
        .doneFlag = FLAG_SQ_JUBILIFE_BIDOOF_DONE,
        .progressVar = VAR_SQ_BIDOOF_DEFEATED,
        .startLocation = "Condos 1F",
        .title = "Garden Pests",
        .objective = "Defeat 3 Bidoof",
        .rewardName = "3x Great Ball",
    },
    [SIDE_QUEST_JUBILIFE_DUCHESS] = {
        .id = SIDE_QUEST_JUBILIFE_DUCHESS,
        .mapHeader = MAP_HEADER_JUBILIFE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_JUBILIFE_CITY,
        .type = SIDE_QUEST_TYPE_RESCUE_DELIVERY,
        .targetCount = 0,
        .targetSpecies = SPECIES_CLEFAIRY,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_ARC2_LEAD_B,
        .doneFlag = FLAG_ARC2_LEAD_C,
        .progressVar = 0,
        .startLocation = "Jubilife Plaza",
        .title = "Duchess's Return",
        .objective = "Rescue Clefairy (Haven)",
        .rewardName = "Moon Stone",
    },
    [SIDE_QUEST_CANALAVE_RALTS] = {
        .id = SIDE_QUEST_CANALAVE_RALTS,
        .mapHeader = MAP_HEADER_CANALAVE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_CANALAVE_CITY,
        .type = SIDE_QUEST_TYPE_SHOW_SPECIES,
        .targetCount = 0,
        .targetSpecies = SPECIES_RALTS,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_SQ_CANALAVE_RALTS_ACTIVE,
        .doneFlag = FLAG_SQ_CANALAVE_RALTS_DONE,
        .progressVar = 0,
        .startLocation = "Library 1F",
        .title = "Everspring Lore",
        .objective = "Show a Ralts",
        .rewardName = "Wise Glasses",
    },
    [SIDE_QUEST_CANALAVE_WINGULL] = {
        .id = SIDE_QUEST_CANALAVE_WINGULL,
        .mapHeader = MAP_HEADER_CANALAVE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_CANALAVE_CITY,
        .type = SIDE_QUEST_TYPE_DEFEAT_SPECIES,
        .targetCount = 3,
        .targetSpecies = SPECIES_WINGULL,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_SQ_CANALAVE_WINGULL_ACTIVE,
        .doneFlag = FLAG_SQ_CANALAVE_WINGULL_DONE,
        .progressVar = VAR_SQ_WINGULL_DEFEATED,
        .startLocation = "Sailor's House",
        .title = "Harbor Raiders",
        .objective = "Defeat 3 Wingull",
        .rewardName = "Shell Bell",
    },
    [SIDE_QUEST_CANALAVE_COMPASS] = {
        .id = SIDE_QUEST_CANALAVE_COMPASS,
        .mapHeader = MAP_HEADER_CANALAVE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_CANALAVE_CITY,
        .type = SIDE_QUEST_TYPE_DUNGEON_PUZZLE,
        .targetCount = 0,
        .targetSpecies = SPECIES_NONE,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_SQ_CANALAVE_COMPASS_ACTIVE,
        .doneFlag = FLAG_SQ_CANALAVE_COMPASS_DONE,
        .progressVar = 0,
        .startLocation = "Harbor Inn",
        .title = "Lost Compass",
        .objective = "Solve Ravaged Path puzzle",
        .rewardName = "Soothe Bell",
    },
};

static enum SideQuestState EvaluateQuestState(VarsFlags *varsFlags, const SideQuestDef *def)
{
    if (VarsFlags_CheckFlag(varsFlags, def->doneFlag)) {
        return SIDE_QUEST_STATE_DONE;
    }
    if (VarsFlags_CheckFlag(varsFlags, def->activeFlag)) {
        return SIDE_QUEST_STATE_ACTIVE;
    }
    if (def->unlockFlag == 0 || VarsFlags_CheckFlag(varsFlags, def->unlockFlag)) {
        return SIDE_QUEST_STATE_HOLLOW;
    }
    return SIDE_QUEST_STATE_LOCKED;
}

int SideQuests_GetForMap(SaveData *saveData, int mapHeader, SideQuestStatus *outList, int maxOut)
{
    if (saveData == NULL || mapHeader < 0) {
        return 0;
    }

    VarsFlags *varsFlags = SaveData_GetVarsFlags(saveData);
    if (varsFlags == NULL) {
        return 0;
    }

    int count = 0;

    for (int i = 0; i < SIDE_QUEST_COUNT; i++) {
        const SideQuestDef *def = &sSideQuests[i];
        if (def->mapHeader != (u16)mapHeader) {
            continue;
        }

        enum SideQuestState state = EvaluateQuestState(varsFlags, def);
        if (state == SIDE_QUEST_STATE_LOCKED) {
            continue;
        }

        if (outList != NULL && count < maxOut) {
            u16 progress = 0;
            if (def->progressVar != 0) {
                u16 *varPtr = VarsFlags_GetVarAddress(varsFlags, def->progressVar);
                if (varPtr != NULL) {
                    progress = *varPtr;
                    if (def->targetCount > 0 && progress > def->targetCount) {
                        progress = def->targetCount;
                    }
                }
            }
            outList[count].def = def;
            outList[count].state = state;
            outList[count].progress = progress;
            outList[count].target = def->targetCount;
        }
        count++;
    }

    return count;
}

int SideQuests_HasOpenQuestAtMap(SaveData *saveData, int mapHeader)
{
    if (saveData == NULL || mapHeader < 0) {
        return 0;
    }

    VarsFlags *varsFlags = SaveData_GetVarsFlags(saveData);
    if (varsFlags == NULL) {
        return 0;
    }

    int result = 0;

    for (int i = 0; i < SIDE_QUEST_COUNT; i++) {
        const SideQuestDef *def = &sSideQuests[i];
        if (def->mapHeader != (u16)mapHeader) {
            continue;
        }

        enum SideQuestState state = EvaluateQuestState(varsFlags, def);
        if (state == SIDE_QUEST_STATE_ACTIVE) {
            return 2;
        }
        if (state == SIDE_QUEST_STATE_HOLLOW) {
            result = 1;
        }
    }

    return result;
}

void SideQuests_OnEnemyFainted(SaveData *saveData, u16 species)
{
    if (saveData == NULL || species == SPECIES_NONE) {
        return;
    }

    VarsFlags *varsFlags = SaveData_GetVarsFlags(saveData);
    if (varsFlags == NULL) {
        return;
    }

    for (int i = 0; i < SIDE_QUEST_COUNT; i++) {
        const SideQuestDef *def = &sSideQuests[i];
        if (def->type != SIDE_QUEST_TYPE_DEFEAT_SPECIES) {
            continue;
        }
        if (def->targetSpecies != species || def->progressVar == 0) {
            continue;
        }
        if (!VarsFlags_CheckFlag(varsFlags, def->activeFlag) || VarsFlags_CheckFlag(varsFlags, def->doneFlag)) {
            continue;
        }

        u16 *varPtr = VarsFlags_GetVarAddress(varsFlags, def->progressVar);
        if (varPtr != NULL && *varPtr < def->targetCount) {
            (*varPtr)++;
        }
    }
}
