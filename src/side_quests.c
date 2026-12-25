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
        .objective = "Knows Quick Attack",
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
        .startLocation = "Pokétch Co. 1F",
        .title = "Static Sensor",
        .objective = "Show a Shinx",
        .rewardName = "TM34",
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
        .objective = "KO 3 Bidoof",
        .rewardName = "TM46",
    },
    [SIDE_QUEST_JUBILIFE_DUCHESS] = {
        .id = SIDE_QUEST_JUBILIFE_DUCHESS,
        .mapHeader = MAP_HEADER_JUBILIFE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_JUBILIFE_CITY,
        .type = SIDE_QUEST_TYPE_RESCUE_DELIVERY,
        .targetCount = 0,
        .targetSpecies = SPECIES_CLEFAIRY,
        .targetMove = MOVE_NONE,
        // FLAG_QUESTS_DUCHESS_ACTIVE (set on talking to Old Man in Jubilife Plaza);
        // FLAG_ARC2_LEAD_B (Duchess carried from Haven 2F) also counts as active in EvaluateQuestState.
        .activeFlag = FLAG_UNK_0x0A0E,
        .doneFlag = FLAG_ARC2_LEAD_C,
        .progressVar = 0,
        .startLocation = "Jubilife Plaza",
        .title = "Duchess's Return",
        .objective = "Rescue Clefairy",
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
        .objective = "KO 3 Wingull",
        .rewardName = "Shell Bell",
    },
    [SIDE_QUEST_CANALAVE_COMPASS] = {
        .id = SIDE_QUEST_CANALAVE_COMPASS,
        .mapHeader = MAP_HEADER_CANALAVE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_CANALAVE_CITY,
        .type = SIDE_QUEST_TYPE_RESCUE_DELIVERY,
        .targetCount = 0,
        .targetSpecies = SPECIES_NONE,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_SQ_CANALAVE_COMPASS_ACTIVE,
        .doneFlag = FLAG_SQ_CANALAVE_COMPASS_DONE,
        .progressVar = 0,
        .startLocation = "Mistral 3F",
        .title = "The Champion's Chart",
        .objective = "Chart for Cynthia",
        .rewardName = "Soothe Bell",
    },
    [SIDE_QUEST_CANALAVE_NOTES] = {
        .id = SIDE_QUEST_CANALAVE_NOTES,
        .mapHeader = MAP_HEADER_CANALAVE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_CANALAVE_CITY,
        .type = SIDE_QUEST_TYPE_RESCUE_DELIVERY,
        .targetCount = 0,
        .targetSpecies = SPECIES_NONE,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_SQ_CANALAVE_NOTES_ACTIVE,
        .doneFlag = FLAG_SQ_CANALAVE_NOTES_DONE,
        .progressVar = 0,
        .startLocation = "North Canalave",
        .title = "Three Notes Home",
        .objective = "Deliver sailor's note",
        .rewardName = "Metronome",
    },
    // RESCUE_DELIVERY, not DEFEAT_SPECIES: the Route 218 Alpha rotates species, so the florist's
    // script drives active -> done (off FLAG_ALPHA_ROUTE_218_FIRST_DEFEATED) instead of a count.
    [SIDE_QUEST_CANALAVE_ALPHA] = {
        .id = SIDE_QUEST_CANALAVE_ALPHA,
        .mapHeader = MAP_HEADER_CANALAVE_CITY,
        .unlockFlag = FLAG_FIRST_ARRIVAL_CANALAVE_CITY,
        .type = SIDE_QUEST_TYPE_RESCUE_DELIVERY,
        .targetCount = 0,
        .targetSpecies = SPECIES_NONE,
        .targetMove = MOVE_NONE,
        .activeFlag = FLAG_SQ_CANALAVE_ALPHA_ACTIVE,
        .doneFlag = FLAG_SQ_CANALAVE_ALPHA_DONE,
        .progressVar = 0,
        .startLocation = "Flower Stall",
        .title = "Alpha of the Glade",
        .objective = "Defeat R218 Alpha",
        .rewardName = "TM31",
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
    if (def->id == SIDE_QUEST_JUBILIFE_DUCHESS) {
        if (VarsFlags_CheckFlag(varsFlags, FLAG_ARC2_LEAD_B)) {
            return SIDE_QUEST_STATE_ACTIVE;
        }
        // Old Man only spawns in Jubilife Plaza once Arc 1 is complete and Arc 2 has reached step 9
        // (matching JubilifeCity_QuestsOnTransition); keep Duchess's Return locked before then.
        u16 *arc1Ptr = VarsFlags_GetVarAddress(varsFlags, VAR_ARC1_PROGRESS);
        u16 *arc2Ptr = VarsFlags_GetVarAddress(varsFlags, VAR_ARC2_PROGRESS);
        if (arc1Ptr == NULL || *arc1Ptr < 16 || arc2Ptr == NULL || *arc2Ptr < 9) {
            return SIDE_QUEST_STATE_LOCKED;
        }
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

    if (outList != NULL && count > maxOut) {
        return maxOut;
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
