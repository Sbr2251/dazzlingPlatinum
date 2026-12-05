// Route Dex backend. CONTRACT STUB: worker R1 replaces this with the generated route table,
// the save-data block and the encounter hook. Until then no map has a card.
#include "route_dex.h"

#include <string.h>

int RouteDex_NumRoutes(void)
{
    return 0;
}

u16 RouteDex_RouteMapHeader(int routeIndex)
{
    (void)routeIndex;
    return 0;
}

int RouteDex_RouteIndex(u16 mapHeaderID)
{
    (void)mapHeaderID;
    return -1;
}

void RouteDex_MarkVisited(SaveData *saveData, u16 mapHeaderID)
{
    (void)saveData;
    (void)mapHeaderID;
}

BOOL RouteDex_IsVisited(SaveData *saveData, u16 mapHeaderID)
{
    (void)saveData;
    (void)mapHeaderID;
    return FALSE;
}

void RouteDex_RecordWildEncounter(SaveData *saveData, u16 mapHeaderID, u16 species)
{
    (void)saveData;
    (void)mapHeaderID;
    (void)species;
}

BOOL RouteDex_FillCard(SaveData *saveData, u16 mapHeaderID, RouteDexCard *out)
{
    (void)saveData;
    memset(out, 0, sizeof(*out));
    out->mapHeaderID = mapHeaderID;
    return FALSE;
}

BOOL RouteDex_ShouldShowOnEntry(SaveData *saveData, u16 mapHeaderID)
{
    (void)saveData;
    (void)mapHeaderID;
    return FALSE;
}

void RouteDex_MarkShownOnEntry(SaveData *saveData, u16 mapHeaderID)
{
    (void)saveData;
    (void)mapHeaderID;
}
