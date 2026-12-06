#ifndef POKEPLATINUM_MAP_NAME_POPUP_H
#define POKEPLATINUM_MAP_NAME_POPUP_H

#include "field/field_system_decl.h"

#include "overlay005/route_dex_banner.h"

#include "bg_window.h"
#include "message.h"
#include "savedata.h"
#include "string_gf.h"
#include "sys_task_manager.h"

typedef struct MapNamePopUp {
    BOOL isInited;
    u8 state;
    SysTask *task;
    s32 yOffset;
    u16 timer;
    BOOL shouldSlideIn;
    u32 entryID;
    BgConfig *bgConfig;
    Window window;
    u8 xOffset;
    u8 windowID;
    NNSG2dCharacterData *charData;
    void *tiles;
    MessageLoader *msgLoader;
    String *string;
    RouteDexBanner *routeDex; // route-entry strip under the sign (NULL if none)
    SaveData *routeDexSaveData;
    u16 routeDexPendingMap; // map whose strip starts with the next sign slide-in
} MapNamePopUp;

MapNamePopUp *MapNamePopUp_Create(BgConfig *bgConfig);
void MapNamePopUp_Destroy(MapNamePopUp *mapPopUp);
void MapNamePopUp_Show(MapNamePopUp *mapPopUp, s32 mapLabelTextID, s32 mapLabelWindowID);
void MapNamePopUp_Hide(MapNamePopUp *mapPopUp);
// Route Dex: the next MapNamePopUp_Show for this map also shows the route-entry strip
void MapNamePopUp_SetRouteDexMap(MapNamePopUp *mapPopUp, SaveData *saveData, u16 mapHeaderID);
void FieldSystem_RequestLocationName(FieldSystem *fieldSystem);

#endif // POKEPLATINUM_MAP_NAME_POPUP_H
