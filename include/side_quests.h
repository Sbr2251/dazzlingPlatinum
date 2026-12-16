#ifndef POKEPLATINUM_SIDE_QUESTS_H
#define POKEPLATINUM_SIDE_QUESTS_H

#include <nitro/types.h>

#include "savedata.h"

enum SideQuestType {
    SIDE_QUEST_TYPE_SHOW_SPECIES = 0,
    SIDE_QUEST_TYPE_SHOW_MOVE,
    SIDE_QUEST_TYPE_DEFEAT_SPECIES,
    SIDE_QUEST_TYPE_DUNGEON_PUZZLE,
    SIDE_QUEST_TYPE_RESCUE_DELIVERY,
};

enum SideQuestState {
    SIDE_QUEST_STATE_LOCKED = 0,
    SIDE_QUEST_STATE_HOLLOW,
    SIDE_QUEST_STATE_ACTIVE,
    SIDE_QUEST_STATE_DONE,
};

enum SideQuestID {
    SIDE_QUEST_JUBILIFE_QUICK_CLAW = 0,
    SIDE_QUEST_JUBILIFE_SHINX,
    SIDE_QUEST_JUBILIFE_BIDOOF,
    SIDE_QUEST_JUBILIFE_DUCHESS,
    SIDE_QUEST_CANALAVE_RALTS,
    SIDE_QUEST_CANALAVE_WINGULL,
    SIDE_QUEST_CANALAVE_COMPASS,
    SIDE_QUEST_CANALAVE_NOTES,
    SIDE_QUEST_CANALAVE_ALPHA,
    SIDE_QUEST_COUNT,
};

typedef struct SideQuestDef {
    u16 id;
    u16 mapHeader;
    u16 unlockFlag;
    u8 type;
    u8 targetCount;
    u16 targetSpecies;
    u16 targetMove;
    u16 activeFlag;
    u16 doneFlag;
    u16 progressVar;
    const char *startLocation;
    const char *title;
    const char *objective;
    const char *rewardName;
} SideQuestDef;

typedef struct SideQuestStatus {
    const SideQuestDef *def;
    enum SideQuestState state;
    u16 progress;
    u16 target;
} SideQuestStatus;

int SideQuests_GetForMap(SaveData *saveData, int mapHeader, SideQuestStatus *outList, int maxOut);
int SideQuests_HasOpenQuestAtMap(SaveData *saveData, int mapHeader);
void SideQuests_OnEnemyFainted(SaveData *saveData, u16 species);

#endif // POKEPLATINUM_SIDE_QUESTS_H
