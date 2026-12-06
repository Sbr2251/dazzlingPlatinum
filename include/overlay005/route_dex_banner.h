#ifndef POKEPLATINUM_ROUTE_DEX_BANNER_H
#define POKEPLATINUM_ROUTE_DEX_BANNER_H

// Route-entry strip (Route Dex): the route's tiles slide down under the map-name sign once it
// is in, hold ~3 s with it, and slide out with it. Driven by the map-name popup
// (overlay005/map_name_popup.c), which owns its lifetime, so the strip is cancelled with the
// sign (A press, menu, scripts, battles, warps) and freed with it on map teardown.
// Uses route_dex_card.h with OAM chrome on the main screen, behind the sign (BG3) and in front
// of the 3D field. Never touches input.

#include "constants/heap.h"

#include "bg_window.h"
#include "savedata.h"

typedef struct RouteDexBanner RouteDexBanner;

// NULL when the map has no card, the banner is disabled (headless default: see SIM_ROUTE_DEX_BANNER
// in route_dex_banner.c) or RouteDex_ShouldShowOnEntry is FALSE (or VRAM ran out).
RouteDexBanner *RouteDexBanner_New(BgConfig *bgConfig, SaveData *saveData, u16 mapHeaderID, enum HeapID heapID);
// Once per frame from the sign's task. signOffset: the sign's BG Y offset (0 = fully in,
// signHiddenOffset = out of view); signResting: TRUE while the sign holds (fully in).
void RouteDexBanner_Tick(RouteDexBanner *banner, int signOffset, int signHiddenOffset, BOOL signResting);
// TRUE while the sign should keep holding for the strip (slide-in + ~3 s hold not finished).
BOOL RouteDexBanner_WantsHold(const RouteDexBanner *banner);
// Frees everything; calls RouteDex_MarkShownOnEntry if the strip was fully shown. NULL ignored.
void RouteDexBanner_Free(RouteDexBanner *banner);

#endif // POKEPLATINUM_ROUTE_DEX_BANNER_H
