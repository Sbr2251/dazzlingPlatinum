#ifndef POKEPLATINUM_ROUTE_DEX_H
#define POKEPLATINUM_ROUTE_DEX_H

// Route Dex: per-route wild-encounter checklist (Legends Z-A style).
// Shared contract for the route-dex team. Backend (route_dex.c, save data, encounter hook,
// generated route table) is owned by worker R1; UI callers (route-entry banner, Town Map,
// start menu ROUTES entry) only use these functions.
//
// Tile states on a route card:
//   DARK   - species never encountered anywhere (not seen in the Pokedex)
//   HOLLOW - seen in the Pokedex, but no wild encounter with it on this route yet
//   FILLED - a wild encounter with it happened on this route
// Species come from the map's encounters.json: land (incl. day/night slots), the GBA-slot
// species (shown as normal tiles), surf and the three rods. Swarm and Poke Radar species are
// NOT listed. Only wild encounters fill a tile (not trainer battles).

#include "savedata.h"

#define ROUTE_DEX_MAX_SPECIES 24

enum RouteDexTileState {
    ROUTE_DEX_TILE_DARK = 0,
    ROUTE_DEX_TILE_HOLLOW,
    ROUTE_DEX_TILE_FILLED,
};

enum RouteDexTimeMark {
    ROUTE_DEX_TIME_ANY = 0,
    ROUTE_DEX_TIME_DAY,   // only in the day slots
    ROUTE_DEX_TIME_NIGHT, // only in the night slots
};

typedef struct RouteDexTile {
    u16 species;
    u8 state;    // enum RouteDexTileState
    u8 timeMark; // enum RouteDexTimeMark
} RouteDexTile;

typedef struct RouteDexCard {
    u16 mapHeaderID;
    u8 visited;
    u8 numTiles;
    u8 numFilled;
    RouteDexTile tiles[ROUTE_DEX_MAX_SPECIES];
} RouteDexCard;

// Routes = maps that have at least one listed species; ordered for prev/next browsing
int RouteDex_NumRoutes(void);
u16 RouteDex_RouteMapHeader(int routeIndex);
int RouteDex_RouteIndex(u16 mapHeaderID); // -1 if the map has no route card

// Progress (stored in the save)
void RouteDex_MarkVisited(SaveData *saveData, u16 mapHeaderID);
BOOL RouteDex_IsVisited(SaveData *saveData, u16 mapHeaderID);
void RouteDex_RecordWildEncounter(SaveData *saveData, u16 mapHeaderID, u16 species);
BOOL RouteDex_FillCard(SaveData *saveData, u16 mapHeaderID, RouteDexCard *out); // FALSE if no card

// Route-entry banner: show on the first visit and whenever numFilled changed since last shown
BOOL RouteDex_ShouldShowOnEntry(SaveData *saveData, u16 mapHeaderID);
void RouteDex_MarkShownOnEntry(SaveData *saveData, u16 mapHeaderID);

// Number of routes with a card that the player has visited
int RouteDex_NumVisited(SaveData *saveData);

// ---- Backend plumbing (R1): not for UI callers ----
struct FieldBattleDTO;

// Wild-encounter hook (encounter.c, at the start of every battle): records each wild battler
// on the map's card. Trainer, link, frontier, Pal Park and catching-tutorial battles are ignored,
// and so is any species the map's card does not list (scripted legendaries, swarms, radar...).
void RouteDex_OnBattleStart(SaveData *saveData, u16 mapHeaderID, const struct FieldBattleDTO *dto);

// Save block (savedata.c): kept outside the vanilla save blocks, see src/route_dex.c.
// SaveData_Erase wipes all 128 flash pages, so it needs no hook of its own.
void RouteDex_SaveData_Load(SaveData *saveData); // after the main save loaded
void RouteDex_SaveData_Clear(void); // new game / no save
BOOL RouteDex_SaveData_Write(SaveData *saveData); // with every save of the normal block
void RouteDex_SaveData_WriteImage(SaveData *saveData, u8 *image, u32 imageSize); // the same copies into a private flash image; the live counter does not move

#endif // POKEPLATINUM_ROUTE_DEX_H
