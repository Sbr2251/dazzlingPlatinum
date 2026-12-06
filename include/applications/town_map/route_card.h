#ifndef POKEPLATINUM_APPLICATIONS_TOWN_MAP_ROUTE_CARD_H
#define POKEPLATINUM_APPLICATIONS_TOWN_MAP_ROUTE_CARD_H

#include "applications/town_map/defs.h"

// Route Dex cards on the Town Map (Town Map item and start menu ROUTES; not Fly or the wall map).
// The card of the route under the cursor is drawn on the bottom screen (the right-hand panel in
// the wide layout), so it never covers the map cursor. L/R and the on-screen arrows jump the
// cursor to the previous/next visited route in RouteDex route order.
// SIM_ROUTE_DEX_FAKE=1 replaces the backend with fake visited routes for testing.

void TownMap_RouteCard_Init(TownMapAppData *appData);
void TownMap_RouteCard_Free(TownMapAppData *appData);
BOOL TownMap_RouteCard_IsEnabled(TownMapAppData *appData);
void TownMap_RouteCard_DrawLayoutBackground(TownMapAppData *appData);
void TownMap_RouteCard_DrawBottomScreen(TownMapAppData *appData);
void TownMap_RouteCard_Hide(TownMapAppData *appData);
void TownMap_RouteCard_Update(TownMapAppData *appData); // every frame, before the OAM transfer
void TownMap_RouteCard_OnCursorMoved(TownMapAppData *appData);
BOOL TownMap_RouteCard_HandleInput(TownMapAppData *appData);

#endif // POKEPLATINUM_APPLICATIONS_TOWN_MAP_ROUTE_CARD_H
