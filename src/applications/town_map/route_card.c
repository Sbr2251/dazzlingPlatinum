#include "applications/town_map/route_card.h"

#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/charcode.h"
#include "constants/fieldmap.h"
#include "constants/graphics.h"
#include "constants/narc.h"
#include "constants/species.h"
#include "constants/string.h"

#include "applications/town_map/defs.h"
#include "applications/town_map/graphics.h"
#include "applications/town_map/main.h"
#include "applications/town_map/map_blocks.h"

#include "bg_window.h"
#include "char_transfer.h"
#include "font.h"
#include "graphics.h"
#include "heap.h"
#include "map_header_util.h"
#include "map_matrix.h"
#include "message.h"
#include "narc.h"
#include "pltt_transfer.h"
#include "pokemon_icon.h"
#include "render_oam.h"
#include "render_window.h"
#include "route_dex.h"
#include "route_dex_card.h"
#include "side_quests.h"
#include "sound_playback.h"
#include "string_gf.h"
#include "system.h"
#include "text.h"
#include "touch_screen.h"

#ifdef SDK_PORT
#include "port/sim_config_prj.h"
#endif

// Bottom-screen layout (tiles) while the cards are enabled. The card sits above the zoom button,
// which moves from the middle of the screen to the bottom; the L/R arrows flank the button.
#define CARD_AREA_HEIGHT   112 // pixels above the zoom button panel; the card is centred in it
#define CARD_COLUMNS       8 // tiles per row: up to 20 species -> 3 rows, 224 x 112 px
#define CARD_MAX_TILES_W   32 // the card window can take the whole width...
#define CARD_MAX_TILES_H   14 // ...and the whole card area
#define NAME_WINDOW_X      2 // no card here: a frame with the location name
#define NAME_WINDOW_Y      6
#define NAME_WINDOW_WIDTH  28
#define NAME_WINDOW_HEIGHT 2
#define CLASSIC_ZOOM_BUTTON_X 13
#define CLASSIC_ZOOM_BUTTON_Y 10
#define ZOOM_BUTTON_X      13
#define ZOOM_BUTTON_Y      15
#define ARROW_WINDOW_Y     17
#define ARROW_WINDOW_WIDTH 6
#define ARROW_WINDOW_HEIGHT 2
#define ARROW_L_WINDOW_X   3
#define ARROW_R_WINDOW_X   23

// Tiles on BG_LAYER_SUB_0, at the top of the range. The signpost/description windows of the
// zoomed-in bottom screen use the same tiles, but the card is only shown on the zoom-button
// screen and is redrawn whenever the bottom screen switches back to it.
#define BASE_TILE_CARD    (1023 - CARD_MAX_TILES_W * CARD_MAX_TILES_H)
#define BASE_TILE_NAME    (BASE_TILE_CARD - NAME_WINDOW_WIDTH * NAME_WINDOW_HEIGHT)
#define BASE_TILE_ARROW_L (BASE_TILE_NAME - ARROW_WINDOW_WIDTH * ARROW_WINDOW_HEIGHT)
#define BASE_TILE_ARROW_R (BASE_TILE_ARROW_L - ARROW_WINDOW_WIDTH * ARROW_WINDOW_HEIGHT)
#define BASE_TILE_FRAME   (BASE_TILE_ARROW_R - STANDARD_WINDOW_TILE_COUNT)
#define PLTT_CARD         12 // route dex card chrome (worker R2's renderer)
#define PLTT_FRAME        13
#define PLTT_TEXT         15

#define CARD_KEY_NONE   (-1)
#define CARD_KEY_NOCARD 0x10000 // + cursor cell, for the location-name-only frame

// Cursor limits of the Town Map (graphics.c HandleInput)
#define CURSOR_MIN_X 1
#define CURSOR_MAX_X 28
#define CURSOR_MIN_Z 6
#define CURSOR_MAX_Z 28

enum RouteArrow {
    ROUTE_ARROW_PREV = 0,
    ROUTE_ARROW_NEXT,
    NUM_ROUTE_ARROWS,
};

// Wide 16:9 single-screen Right Route Dex Panel (x = 224..342, cols 28..42, rows 0..23)
#define WIDE_PANEL_TILE_X 28
#define WIDE_PANEL_X_PX   (WIDE_PANEL_TILE_X * TILE_WIDTH_PIXELS)
#define WIDE_PANEL_TILES_W 15
#define WIDE_PANEL_TILES_H 24
#define WIDE_PANEL_CANVAS_W (WIDE_PANEL_TILES_W * TILE_WIDTH_PIXELS)
#define WIDE_PANEL_CANVAS_H (WIDE_PANEL_TILES_H * TILE_HEIGHT_PIXELS)
#define WIDE_CARD_W       116
#define WIDE_CARD_COLS    4
#define WIDE_RDC_TILE     24
#define WIDE_RDC_GAP      2
#define WIDE_RDC_FRAME    3
#define WIDE_RDC_PAD      4
#define WIDE_RDC_INSET    (WIDE_RDC_FRAME + WIDE_RDC_PAD)
#define WIDE_RDC_HEADER_H 14
#define WIDE_ICON_SIZE    32
#define WIDE_ICON_BYTES   (WIDE_ICON_SIZE * WIDE_ICON_SIZE / 2)
#define WIDE_PIP_SLOT     256
#define WIDE_PIP_BYTES    (2 * WIDE_PIP_SLOT)
#define WIDE_QUEST_MARKER_BYTES (2 * WIDE_PIP_SLOT)

typedef struct WideCardIcon {
    s16 x;
    s16 y;
    u8 palette;
    u8 *frames;
    u32 vramOffset;
    u16 charName;
} WideCardIcon;

typedef struct WideCardPip {
    s16 x;
    s16 y;
    u8 moon;
} WideCardPip;

struct TownMapRouteCards {
    BOOL fake;
    BOOL wideMode;
    int numRoutes;
    s8 *routeX; // Town Map cell of each route, -1 = not reachable on the map
    s8 *routeZ;
    int shownKey; // what the card window shows: a map header, CARD_KEY_NOCARD + cell, or CARD_KEY_NONE
    int overrideHeader; // card shown at the override cell instead of the cell's own map (caves, L/R)
    int overrideX;
    int overrideZ;
    RouteDexCardViewTemplate viewTemplate;
    RouteDexCardView *view; // NULL until the first card is drawn (or when VRAM ran out)
    CharTransferAllocation objVram; // icons and pips of the card (sub OBJ VRAM, or main OBJ VRAM in wideMode)
    BOOL nameShown;
    Window nameWindow;
    Window arrowWindows[NUM_ROUTE_ARROWS];
    RouteDexCard card;
    String *name;
    String *text;
    // Wide 16:9 single-screen right panel state
    Window wideWindow;
    BOOL hasWideWindow;
    BOOL ownsWidePltt;
    u32 widePlttResourceID;
    int widePlttSlot;
    NNSG2dPaletteData widePlttData;
    u16 widePltt[4 * 16];
    u16 widePipCharName;
    u16 wideQuestMarkerCharName;
    int numWideIcons;
    WideCardIcon wideIcons[ROUTE_DEX_MAX_SPECIES];
    int numWidePips;
    WideCardPip widePips[ROUTE_DEX_MAX_SPECIES];
    u16 wideAnimTimer;
    u8 wideAnimFrame;
};

typedef struct TownMapRouteCell {
    u16 mapHeader;
    u8 x;
    u8 z;
} TownMapRouteCell;

// Maps off the main matrix (caves, forests, buildings) have no Town Map cell of their own: they
// use the cell of their entrance on the main matrix. Generated by following each map's warps to
// the first main-matrix map; Mt. Coronet uses its own cells, the Great Marsh (tram only) the
// marsh's Pastoria entrance.
static const TownMapRouteCell sOffMatrixRouteCells[] = {
    { MAP_HEADER_ETERNA_FOREST, 6, 18 },
    { MAP_HEADER_GREAT_MARSH_1, 18, 25 }, // Great Marsh (tram only)
    { MAP_HEADER_GREAT_MARSH_2, 18, 25 }, // Great Marsh (tram only)
    { MAP_HEADER_GREAT_MARSH_3, 18, 25 }, // Great Marsh (tram only)
    { MAP_HEADER_GREAT_MARSH_4, 18, 25 }, // Great Marsh (tram only)
    { MAP_HEADER_GREAT_MARSH_5, 18, 25 }, // Great Marsh (tram only)
    { MAP_HEADER_GREAT_MARSH_6, 18, 25 },
    { MAP_HEADER_IRON_ISLAND_1F, 3, 15 },
    { MAP_HEADER_IRON_ISLAND_B1F_LEFT_ROOM, 3, 15 },
    { MAP_HEADER_IRON_ISLAND_B1F_RIGHT_ROOM, 3, 15 },
    { MAP_HEADER_IRON_ISLAND_B2F_LEFT_ROOM, 3, 15 },
    { MAP_HEADER_IRON_ISLAND_B2F_RIGHT_ROOM, 3, 15 },
    { MAP_HEADER_IRON_ISLAND_B3F, 3, 15 },
    { MAP_HEADER_LAKE_ACUITY, 9, 6 },
    { MAP_HEADER_LAKE_VALOR, 21, 23 },
    { MAP_HEADER_LAKE_VERITY, 1, 25 },
    { MAP_HEADER_LAKE_VERITY_LOW_WATER, 1, 25 },
    { MAP_HEADER_MANIAC_TUNNEL, 22, 20 },
    { MAP_HEADER_MT_CORONET_1F_NORTH_ROOM_1, 12, 14 },
    { MAP_HEADER_MT_CORONET_1F_NORTH_ROOM_2, 12, 14 },
    { MAP_HEADER_MT_CORONET_1F_SOUTH, 11, 21 },
    { MAP_HEADER_MT_CORONET_1F_TUNNEL_ROOM, 12, 14 },
    { MAP_HEADER_MT_CORONET_2F, 11, 21 },
    { MAP_HEADER_MT_CORONET_3F, 11, 21 },
    { MAP_HEADER_MT_CORONET_4F_ROOM_3, 12, 14 },
    { MAP_HEADER_MT_CORONET_4F_ROOMS_1_AND_2, 11, 21 },
    { MAP_HEADER_MT_CORONET_5F, 12, 14 },
    { MAP_HEADER_MT_CORONET_6F, 12, 14 },
    { MAP_HEADER_MT_CORONET_B1F, 12, 14 },
    { MAP_HEADER_MT_CORONET_OUTSIDE_NORTH, 12, 14 },
    { MAP_HEADER_MT_CORONET_OUTSIDE_SOUTH, 11, 21 },
    { MAP_HEADER_OLD_CHATEAU, 6, 18 },
    { MAP_HEADER_OLD_CHATEAU_BACK_EAST_ROOM, 6, 18 },
    { MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_EAST_ROOM, 6, 18 },
    { MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_ROOM, 6, 18 },
    { MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_WEST_ROOM, 6, 18 },
    { MAP_HEADER_OLD_CHATEAU_BACK_WEST_ROOM, 6, 18 },
    { MAP_HEADER_OLD_CHATEAU_CORRIDOR, 6, 18 },
    { MAP_HEADER_OLD_CHATEAU_DINING_AREA, 6, 18 },
    { MAP_HEADER_OLD_CHATEAU_SIDE_ROOMS, 6, 18 },
    { MAP_HEADER_OREBURGH_GATE_1F, 6, 23 },
    { MAP_HEADER_OREBURGH_GATE_B1F, 6, 23 },
    { MAP_HEADER_OREBURGH_MINE_B1F, 8, 23 },
    { MAP_HEADER_OREBURGH_MINE_B2F, 8, 23 },
    { MAP_HEADER_OREBURGH_MINE_SIDE_TUNNEL, 8, 23 },
    { MAP_HEADER_RAVAGED_PATH, 5, 22 },
    { MAP_HEADER_ROUTE_209_LOST_TOWER_1F, 17, 21 },
    { MAP_HEADER_ROUTE_209_LOST_TOWER_2F, 17, 21 },
    { MAP_HEADER_ROUTE_209_LOST_TOWER_3F, 17, 21 },
    { MAP_HEADER_ROUTE_209_LOST_TOWER_4F, 17, 21 },
    { MAP_HEADER_ROUTE_209_LOST_TOWER_5F, 17, 21 },
    { MAP_HEADER_RUIN_MANIAC_CAVE_LONG, 22, 20 },
    { MAP_HEADER_RUIN_MANIAC_CAVE_SHORT, 22, 20 },
    { MAP_HEADER_SENDOFF_SPRING, 23, 21 },
    { MAP_HEADER_SNOWPOINT_TEMPLE_1F, 11, 6 },
    { MAP_HEADER_SNOWPOINT_TEMPLE_B1F, 11, 6 },
    { MAP_HEADER_SNOWPOINT_TEMPLE_B2F, 11, 6 },
    { MAP_HEADER_SNOWPOINT_TEMPLE_B3F, 11, 6 },
    { MAP_HEADER_SNOWPOINT_TEMPLE_B4F, 11, 6 },
    { MAP_HEADER_SNOWPOINT_TEMPLE_B5F, 11, 6 },
    { MAP_HEADER_SOLACEON_RUINS_MANIAC_TUNNEL_ROOM, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_1_NORTHWEST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_1_SOUTHEAST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_2, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_2_NORTHEAST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_2_SOUTHEAST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_3, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_3_NORTHWEST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_3_SOUTHWEST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_4, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_4_SOUTHEAST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_5, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_5_SOUTHEAST_DEADEND, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_5_SOUTHWEST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_6, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_6_NORTHWEST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_6_SOUTHEAST_DEAD_END, 17, 20 },
    { MAP_HEADER_SOLACEON_RUINS_ROOM_7, 17, 20 },
    { MAP_HEADER_STARK_MOUNTAIN_ROOM_1, 23, 7 },
    { MAP_HEADER_STARK_MOUNTAIN_ROOM_2, 23, 7 },
    { MAP_HEADER_TROPHY_GARDEN, 14, 23 },
    { MAP_HEADER_TURNBACK_CAVE_ENTRANCE, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_GIRATINA_ROOM, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_1, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_2, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_3, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_4, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_5, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_6, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_1, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_2, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_3, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_4, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_5, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_6, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_1, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_2, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_3, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_4, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_5, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_6, 23, 21 },
    { MAP_HEADER_TURNBACK_CAVE_PILLAR_ROOM, 23, 21 },
    { MAP_HEADER_VICTORY_ROAD_1F, 26, 17 },
    { MAP_HEADER_VICTORY_ROAD_1F_ROOM_1, 26, 17 },
    { MAP_HEADER_VICTORY_ROAD_1F_ROOM_2, 28, 15 },
    { MAP_HEADER_VICTORY_ROAD_1F_ROOM_3, 28, 15 },
    { MAP_HEADER_VICTORY_ROAD_2F, 26, 17 },
    { MAP_HEADER_VICTORY_ROAD_B1F, 26, 17 },
    { MAP_HEADER_WAYWARD_CAVE_1F, 9, 18 },
    { MAP_HEADER_WAYWARD_CAVE_B1F, 9, 18 },
};

// ---- Backend access, with the SIM_ROUTE_DEX_FAKE=1 test override ----

typedef struct FakeRouteTile {
    u16 species;
    u8 state;
    u8 timeMark;
} FakeRouteTile;

typedef struct FakeRoute {
    u16 mapHeader;
    u8 visited;
    u8 numTiles;
    FakeRouteTile tiles[20];
} FakeRoute;

static const FakeRoute sFakeRoutes[] = {
    { MAP_HEADER_ROUTE_201, TRUE, 3, {
        { SPECIES_STARLY, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_BIDOOF, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_KRICKETOT, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_NIGHT },
    } },
    { MAP_HEADER_ROUTE_202, TRUE, 4, {
        { SPECIES_SHINX, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_STARLY, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_BIDOOF, ROUTE_DEX_TILE_HOLLOW, ROUTE_DEX_TIME_ANY },
        { SPECIES_KRICKETOT, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_NIGHT },
    } },
    { MAP_HEADER_JUBILIFE_CITY, TRUE, 2, {
        { SPECIES_MAGIKARP, ROUTE_DEX_TILE_HOLLOW, ROUTE_DEX_TIME_ANY },
        { SPECIES_TENTACOOL, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
    } },
    { MAP_HEADER_ROUTE_203, TRUE, 8, {
        { SPECIES_ABRA, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_ZUBAT, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
        { SPECIES_KRICKETOT, ROUTE_DEX_TILE_HOLLOW, ROUTE_DEX_TIME_NIGHT },
        { SPECIES_STARLY, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_DAY },
        { SPECIES_SHINX, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_BIDOOF, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_PSYDUCK, ROUTE_DEX_TILE_HOLLOW, ROUTE_DEX_TIME_ANY },
        { SPECIES_MAGIKARP, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
    } },
    { MAP_HEADER_ROUTE_204_SOUTH, TRUE, 7, {
        { SPECIES_BUDEW, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_WURMPLE, ROUTE_DEX_TILE_HOLLOW, ROUTE_DEX_TIME_ANY },
        { SPECIES_ZUBAT, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_NIGHT },
        { SPECIES_KRICKETOT, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
        { SPECIES_STARLY, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_BIDOOF, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_SHINX, ROUTE_DEX_TILE_HOLLOW, ROUTE_DEX_TIME_ANY },
    } },
    { MAP_HEADER_ROUTE_204_NORTH, TRUE, 5, {
        { SPECIES_BUDEW, ROUTE_DEX_TILE_HOLLOW, ROUTE_DEX_TIME_ANY },
        { SPECIES_WURMPLE, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_ZUBAT, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
        { SPECIES_SILCOON, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
        { SPECIES_CASCOON, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
    } },
    { MAP_HEADER_ROUTE_205_SOUTH, FALSE, 4, {
        { SPECIES_BUIZEL, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
        { SPECIES_PACHIRISU, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
        { SPECIES_SHELLOS, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_ANY },
        { SPECIES_HOOTHOOT, ROUTE_DEX_TILE_DARK, ROUTE_DEX_TIME_NIGHT },
    } },
    // Worst case for VRAM and heap: 20 tiles, all filled (20 different party icons), complete.
    { MAP_HEADER_ROUTE_206, TRUE, 20, {
        { SPECIES_GEODUDE, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_ZUBAT, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_MACHOP, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_PONYTA, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_BUDEW, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_KRICKETUNE, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_STARAVIA, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_BIBAREL, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_LUXIO, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_PSYDUCK, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_GOLDEEN, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_MAGIKARP, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_GYARADOS, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_SEAKING, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_TENTACOOL, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_SHELLOS, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_BUIZEL, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_PACHIRISU, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_ANY },
        { SPECIES_HOOTHOOT, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_NIGHT },
        { SPECIES_DRIFLOON, ROUTE_DEX_TILE_FILLED, ROUTE_DEX_TIME_NIGHT },
    } },
};

static BOOL FakeModeRequested(void)
{
    const char *env = getenv("SIM_ROUTE_DEX_FAKE");
    return env != NULL && env[0] != '\0' && env[0] != '0';
}

static int Cards_NumRoutes(const TownMapRouteCards *rc)
{
    return rc->fake ? (int)NELEMS(sFakeRoutes) : RouteDex_NumRoutes();
}

static u16 Cards_RouteMapHeader(const TownMapRouteCards *rc, int routeIndex)
{
    if (rc->fake) {
        return (routeIndex >= 0 && routeIndex < (int)NELEMS(sFakeRoutes)) ? sFakeRoutes[routeIndex].mapHeader : 0;
    }

    return RouteDex_RouteMapHeader(routeIndex);
}

static int Cards_RouteIndex(const TownMapRouteCards *rc, int mapHeader)
{
    if (mapHeader < 0) {
        return -1;
    }

    if (rc->fake) {
        for (int i = 0; i < (int)NELEMS(sFakeRoutes); i++) {
            if (sFakeRoutes[i].mapHeader == mapHeader) {
                return i;
            }
        }

        return -1;
    }

    return RouteDex_RouteIndex((u16)mapHeader);
}

static BOOL Cards_IsVisited(const TownMapRouteCards *rc, SaveData *saveData, u16 mapHeader)
{
    if (rc->fake) {
        int i = Cards_RouteIndex(rc, mapHeader);
        return i >= 0 && sFakeRoutes[i].visited;
    }

    return RouteDex_IsVisited(saveData, mapHeader);
}

static BOOL Cards_FillCard(const TownMapRouteCards *rc, SaveData *saveData, u16 mapHeader, RouteDexCard *out)
{
    if (!rc->fake) {
        return RouteDexCard_Get(saveData, mapHeader, out);
    }

    // Routes 201-203: worker R2's fake cards (the mock's Route 202 4/9 card, ...); the others ours.
    if ((mapHeader == MAP_HEADER_ROUTE_201 || mapHeader == MAP_HEADER_ROUTE_202 || mapHeader == MAP_HEADER_ROUTE_203) && RouteDexCard_Get(saveData, mapHeader, out)) {
        return TRUE;
    }

    memset(out, 0, sizeof(*out));
    out->mapHeaderID = mapHeader;

    int i = Cards_RouteIndex(rc, mapHeader);

    if (i < 0) {
        return FALSE;
    }

    const FakeRoute *route = &sFakeRoutes[i];

    out->visited = route->visited;
    out->numTiles = route->numTiles;

    for (int t = 0; t < route->numTiles; t++) {
        out->tiles[t].species = route->tiles[t].species;
        out->tiles[t].state = route->tiles[t].state;
        out->tiles[t].timeMark = route->tiles[t].timeMark;

        if (route->tiles[t].state == ROUTE_DEX_TILE_FILLED) {
            out->numFilled++;
        }
    }

    return TRUE;
}

// ---- Wide 16:9 single-screen Route Dex Panel (MAIN BG0 + MAIN OAM) ----

enum {
    WRDC_COL_NONE = 0,
    WRDC_COL_WHITE,
    WRDC_COL_MINT,
    WRDC_COL_TEAL,
    WRDC_COL_TEAL_DARK,
    WRDC_COL_NAVY,
    WRDC_COL_SLATE,
    WRDC_COL_GREY,
    WRDC_COL_DARK_TILE,
    WRDC_COL_SILHOUETTE,
    WRDC_COL_SUN,
    WRDC_COL_YELLOW,
    WRDC_COL_BADGE,
    WRDC_COL_LIME,
    WRDC_COL_GOLD,
    WRDC_COL_GOLD_DARK,
};

#define WRDC_RGB8(r, g, b) GX_RGB((r) >> 3, (g) >> 3, (b) >> 3)

static const u16 sWideChromePalette[16] = {
    WRDC_RGB8(0, 197, 0),
    WRDC_RGB8(255, 255, 255),
    WRDC_RGB8(222, 246, 238),
    WRDC_RGB8(164, 230, 222),
    WRDC_RGB8(98, 156, 156),
    WRDC_RGB8(49, 74, 98),
    WRDC_RGB8(74, 98, 123),
    WRDC_RGB8(172, 189, 197),
    WRDC_RGB8(66, 82, 106),
    WRDC_RGB8(24, 33, 49),
    WRDC_RGB8(246, 156, 41),
    WRDC_RGB8(255, 230, 115),
    WRDC_RGB8(41, 49, 74),
    WRDC_RGB8(189, 230, 90),
    WRDC_RGB8(246, 197, 49),
    WRDC_RGB8(189, 123, 24),
};

typedef struct WideCanvas {
    u8 *px;
    int w;
    int h;
} WideCanvas;

static inline void WidePlot(WideCanvas *c, int x, int y, u8 col)
{
    if (x >= 0 && y >= 0 && x < c->w && y < c->h) {
        c->px[y * c->w + x] = col;
    }
}

static int WideCornerCut(int d, int radius)
{
    static const u8 sCut3[] = { 3, 1, 1 };
    static const u8 sCut2[] = { 2, 1 };

    if (radius >= 3) {
        return d < 3 ? sCut3[d] : 0;
    }
    if (radius == 2) {
        return d < 2 ? sCut2[d] : 0;
    }
    return d < radius ? 1 : 0;
}

static void WideRoundedRect(WideCanvas *c, int x, int y, int w, int h, int radius, const u8 *ring, int ringLen, u8 fill)
{
    for (int j = 0; j < h; j++) {
        int dy = j < h - 1 - j ? j : h - 1 - j;
        for (int i = 0; i < w; i++) {
            int dx = i < w - 1 - i ? i : w - 1 - i;
            if (dx < radius && dy < radius) {
                int cut = WideCornerCut(dy, radius);
                if (dx < cut) {
                    continue;
                }
            }
            int d = dx < dy ? dx : dy;
            if (dx < radius && dy < radius) {
                int ddx = dx - WideCornerCut(dy, radius);
                int ddy = dy - WideCornerCut(dx, radius);
                d = ddx < ddy ? ddx : ddy;
            }
            u8 col = d < ringLen ? ring[d] : fill;
            WidePlot(c, x + i, y + j, col);
        }
    }
}

static void WideDrawFrame(WideCanvas *c, int x, int y, int w, int h)
{
    static const u8 sRing[] = { WRDC_COL_NAVY, WRDC_COL_TEAL, WRDC_COL_TEAL };
    WideRoundedRect(c, x, y, w, h, 3, sRing, NELEMS(sRing), WRDC_COL_MINT);
    WidePlot(c, x + 2, y + 2, WRDC_COL_TEAL_DARK);
    WidePlot(c, x + w - 3, y + 2, WRDC_COL_TEAL_DARK);
    WidePlot(c, x + 2, y + h - 3, WRDC_COL_TEAL_DARK);
    WidePlot(c, x + w - 3, y + h - 3, WRDC_COL_TEAL_DARK);
}

static void WideDrawTileBg(WideCanvas *c, int x, int y, BOOL dark)
{
    u8 ring = dark ? WRDC_COL_NAVY : WRDC_COL_GREY;
    WideRoundedRect(c, x, y, WIDE_RDC_TILE, WIDE_RDC_TILE, 2, &ring, 1, dark ? WRDC_COL_DARK_TILE : WRDC_COL_WHITE);
}

static inline u8 WideIconPixel(const u8 *chars, int x, int y)
{
    int tile = (y / 8) * 4 + (x / 8);
    u8 b = chars[tile * TILE_SIZE_4BPP + (y % 8) * 4 + (x % 8) / 2];
    return (x & 1) ? (b >> 4) : (b & 0xF);
}

static void WideDrawIconGlyph(WideCanvas *c, const u8 *chars, int tileX, int tileY, BOOL hollow)
{
    int ox = tileX - 4;
    int oy = tileY - 8;

    for (int y = 0; y < WIDE_ICON_SIZE; y++) {
        for (int x = 0; x < WIDE_ICON_SIZE; x++) {
            if (WideIconPixel(chars, x, y) == 0) {
                continue;
            }
            int cx = ox + x;
            int cy = oy + y;
            if (cx <= tileX || cy <= tileY || cx >= tileX + WIDE_RDC_TILE - 1 || cy >= tileY + WIDE_RDC_TILE - 1) {
                continue;
            }
            if (hollow) {
                BOOL edge = x == 0 || y == 0 || x == WIDE_ICON_SIZE - 1 || y == WIDE_ICON_SIZE - 1
                    || WideIconPixel(chars, x - 1, y) == 0 || WideIconPixel(chars, x + 1, y) == 0
                    || WideIconPixel(chars, x, y - 1) == 0 || WideIconPixel(chars, x, y + 1) == 0;
                if (edge) {
                    WidePlot(c, cx, cy, WRDC_COL_SLATE);
                }
            } else {
                WidePlot(c, cx, cy, WRDC_COL_SILHOUETTE);
            }
        }
    }
}

static void WideDrawTextColorCropped(WideCanvas *c, BgConfig *bgConfig, const String *str, int x, int y, int srcY, int maxW, int maxH, u8 fg, u8 shadow)
{
    Window win;
    int wTiles = (maxW + 7) / 8;
    int totalH = srcY + maxH;
    int hTiles = (totalH + 7) / 8;
    if (hTiles < 2) {
        hTiles = 2;
    }

    if (wTiles <= 0 || hTiles <= 0 || maxW <= 0 || maxH <= 0) {
        return;
    }

    Window_Init(&win);
    Window_AddToTopLeftCorner(bgConfig, &win, wTiles, hTiles, 0, 0);
    if (win.pixels == NULL) {
        return;
    }

    Text_AddPrinterWithParamsColorAndSpacing(&win, FONT_SYSTEM, str, 0, 0, TEXT_SPEED_NO_TRANSFER, TEXT_COLOR(fg, shadow, WRDC_COL_NONE), 0, 0, NULL);

    const u8 *pixels = win.pixels;
    int drawW = maxW < wTiles * 8 ? maxW : wTiles * 8;
    int maxSrcY = hTiles * 8;
    int drawH = maxH;
    if (srcY + drawH > maxSrcY) {
        drawH = maxSrcY - srcY;
    }

    for (int j = 0; j < drawH; j++) {
        int sy = srcY + j;
        if (sy < 0) {
            continue;
        }
        for (int i = 0; i < drawW; i++) {
            int tile = (sy / 8) * wTiles + (i / 8);
            u8 b = pixels[tile * TILE_SIZE_4BPP + (sy % 8) * 4 + (i % 8) / 2];
            u8 col = (i & 1) ? (b >> 4) : (b & 0xF);
            if (col != 0) {
                WidePlot(c, x + i, y + j, col);
            }
        }
    }

    Window_Remove(&win);
}

static void WideDrawTextColor(WideCanvas *c, BgConfig *bgConfig, const String *str, int x, int y, int maxW, int maxH, u8 fg, u8 shadow)
{
    WideDrawTextColorCropped(c, bgConfig, str, x, y, 0, maxW, maxH, fg, shadow);
}

static void WideDrawText(WideCanvas *c, BgConfig *bgConfig, const String *str, int x, int y, int maxW, int maxH)
{
    WideDrawTextColor(c, bgConfig, str, x, y, maxW, maxH, WRDC_COL_NAVY, WRDC_COL_GREY);
}

static void WideAsciiToString(String *dst, const char *ascii)
{
    String_Clear(dst);
    if (ascii == NULL) {
        return;
    }

    for (const char *p = ascii; *p != '\0'; p++) {
        unsigned char ch = (unsigned char)*p;
        charcode_t code = CHAR_SPACE;

        if (ch == 0xC3 && (unsigned char)p[1] == 0xA9) {
            code = CHAR_e_ACUTE;
            p++;
        } else if (ch == 0xC3 && (unsigned char)p[1] == 0x89) {
            code = CHAR_E_ACUTE;
            p++;
        } else if (ch >= 'A' && ch <= 'Z') {
            code = (charcode_t)(CHAR_A + (ch - 'A'));
        } else if (ch >= 'a' && ch <= 'z') {
            code = (charcode_t)(CHAR_a + (ch - 'a'));
        } else if (ch >= '0' && ch <= '9') {
            code = (charcode_t)(CHAR_0 + (ch - '0'));
        } else {
            switch (ch) {
            case ' ': code = CHAR_SPACE; break;
            case '?': code = CHAR_QUESTION; break;
            case '!': code = CHAR_EXCLAMATION; break;
            case ':': code = CHAR_COLON; break;
            case ';': code = CHAR_SEMICOLON; break;
            case '/': code = CHAR_SLASH; break;
            case '.': code = CHAR_PERIOD; break;
            case ',': code = CHAR_COMMA; break;
            case '\'': code = CHAR_SINGLE_QUOTE_CLOSE; break;
            case '-': code = CHAR_MINUS; break;
            case '+': code = CHAR_PLUS; break;
            case '*': code = CHAR_ASTERISK; break;
            case '(': code = CHAR_PAREN_OPEN; break;
            case ')': code = CHAR_PAREN_CLOSE; break;
            case '[': code = CHAR_DOUBLE_PAREN_OPEN; break;
            case ']': code = CHAR_DOUBLE_PAREN_CLOSE; break;
            case '|': code = CHAR_DOT; break;
            case '&': code = CHAR_AMPERSAND; break;
            case '#': code = CHAR_HASH; break;
            case '=': code = CHAR_EQUALS; break;
            case '%': code = CHAR_PERCENT; break;
            default: code = CHAR_SPACE; break;
            }
        }

        String_AppendChar(dst, code);
    }
}

static void WideBuildQuestMarkers(u8 out[2][64])
{
    static const char *const sMarkerArt[2][8] = {
        // 0: Hollow square marker (unlocked city with unenrolled side quests)
        {
            "nnnnnnnn",
            "nwwwwwwn",
            "nw....wn",
            "nw....wn",
            "nw....wn",
            "nw....wn",
            "nwwwwwwn",
            "nnnnnnnn",
        },
        // 1: Filled gold marker (unlocked city with active enrolled side quests)
        {
            ".nnnnnn.",
            "ngyyyygn",
            "ngyggggn",
            "nggggggn",
            "nggggggn",
            "ngggddgn",
            "ngddddgn",
            ".nnnnnn.",
        },
    };

    for (int m = 0; m < 2; m++) {
        for (int y = 0; y < 8; y++) {
            for (int x = 0; x < 8; x++) {
                char ch = sMarkerArt[m][y][x];
                u8 col = WRDC_COL_NONE;
                if (ch == 'n') {
                    col = WRDC_COL_NAVY;
                } else if (ch == 'w') {
                    col = WRDC_COL_WHITE;
                } else if (ch == 'g') {
                    col = WRDC_COL_GOLD;
                } else if (ch == 'y') {
                    col = WRDC_COL_YELLOW;
                } else if (ch == 'd') {
                    col = WRDC_COL_GOLD_DARK;
                }
                out[m][y * 8 + x] = col;
            }
        }
    }
}

static void WideDrawHollowQuestBox(WideCanvas *c, int x, int y, int w, int h)
{
    for (int j = 1; j < h - 1; j++) {
        for (int i = 1; i < w - 1; i++) {
            WidePlot(c, x + i, y + j, WRDC_COL_MINT);
        }
    }
    for (int i = 0; i < w; i++) {
        BOOL draw = (i < 2 || i >= w - 2 || ((i / 3) & 1) == 0);
        if (draw) {
            WidePlot(c, x + i, y, WRDC_COL_SLATE);
            WidePlot(c, x + i, y + h - 1, WRDC_COL_SLATE);
        }
    }
    for (int j = 0; j < h; j++) {
        BOOL draw = (j < 2 || j >= h - 2 || ((j / 3) & 1) == 0);
        if (draw) {
            WidePlot(c, x, y + j, WRDC_COL_SLATE);
            WidePlot(c, x + w - 1, y + j, WRDC_COL_SLATE);
        }
    }
}

static void WideDrawActiveQuestBox(WideCanvas *c, int x, int y, int w, int h)
{
    u8 ring = WRDC_COL_NAVY;
    WideRoundedRect(c, x, y, w, h, 2, &ring, 1, WRDC_COL_WHITE);
    for (int j = 2; j < h - 2; j++) {
        WidePlot(c, x + 1, y + j, WRDC_COL_GOLD);
        WidePlot(c, x + 2, y + j, WRDC_COL_GOLD);
    }
}

static void WideDrawDoneQuestBox(WideCanvas *c, int x, int y, int w, int h)
{
    u8 ring = WRDC_COL_TEAL_DARK;
    WideRoundedRect(c, x, y, w, h, 2, &ring, 1, WRDC_COL_MINT);
    for (int j = 3; j < h - 3; j++) {
        WidePlot(c, x + 2, y + j, WRDC_COL_GOLD);
        WidePlot(c, x + 3, y + j, WRDC_COL_GOLD);
    }
}

// Truncate an ASCII/UTF-8 string to fit within maxW pixels in FONT_SYSTEM, appending "..." ONLY when
// the full string exceeds maxW. Prefers a word boundary when it uses >= 70% of maxW so titles like
// "Duchess's Return" and "Alpha of the Glade" break cleanly instead of mid-word.
static void WideTruncateToWidth(String *dst, const char *ascii, int maxW)
{
    WideAsciiToString(dst, ascii);
    if (ascii == NULL || maxW <= 0 || (int)Font_CalcStringWidth(FONT_SYSTEM, dst, 0) <= maxW) {
        return;
    }

    int len = (int)strlen(ascii);
    char cand[96];
    char bestChar[96];
    char bestWord[96];
    int bestWordW = 0;
    bestChar[0] = '\0';
    bestWord[0] = '\0';

    for (int n = len - 1; n >= 1; n--) {
        // Never split a multi-byte UTF-8 character (continuation bytes are 0x80..0xBF).
        if (((unsigned char)ascii[n] & 0xC0) == 0x80) {
            continue;
        }
        int trim = n;
        while (trim > 0 && ascii[trim - 1] == ' ') {
            trim--;
        }
        if (trim <= 0 || trim + 4 > (int)sizeof(cand)) {
            continue;
        }
        memcpy(cand, ascii, (size_t)trim);
        cand[trim] = '.';
        cand[trim + 1] = '.';
        cand[trim + 2] = '.';
        cand[trim + 3] = '\0';

        WideAsciiToString(dst, cand);
        int w = (int)Font_CalcStringWidth(FONT_SYSTEM, dst, 0);
        if (w <= maxW) {
            if (bestChar[0] == '\0') {
                memcpy(bestChar, cand, (size_t)(trim + 4));
            }
            if (ascii[n] == ' ') {
                memcpy(bestWord, cand, (size_t)(trim + 4));
                bestWordW = w;
                break;
            }
        }
    }

    if (bestWord[0] != '\0' && bestWordW * 100 >= maxW * 70) {
        WideAsciiToString(dst, bestWord);
    } else if (bestChar[0] != '\0') {
        WideAsciiToString(dst, bestChar);
    } else {
        WideAsciiToString(dst, "...");
    }
}

static void WideFormatCompactBadge(String *tmpStr, const SideQuestStatus *q)
{
    char buf[32];
    if (q->target > 0) {
        snprintf(buf, sizeof(buf), "%u/%u", (unsigned)q->progress, (unsigned)q->target);
        WideAsciiToString(tmpStr, buf);
        return;
    }

    const char *reward = q->def->rewardName != NULL ? q->def->rewardName : "";
    WideAsciiToString(tmpStr, reward);
    if ((int)Font_CalcStringWidth(FONT_SYSTEM, tmpStr, 0) <= 38) {
        return;
    }

    int firstLen = 0;
    while (reward[firstLen] != '\0' && reward[firstLen] != ' ' && firstLen < (int)sizeof(buf) - 2) {
        firstLen++;
    }
    memcpy(buf, reward, (size_t)firstLen);
    buf[firstLen] = '\0';
    WideAsciiToString(tmpStr, buf);
    if ((int)Font_CalcStringWidth(FONT_SYSTEM, tmpStr, 0) <= 38) {
        return;
    }

    for (int n = firstLen - 1; n >= 1; n--) {
        if (((unsigned char)reward[n] & 0xC0) == 0x80) {
            continue;
        }
        memcpy(buf, reward, (size_t)n);
        buf[n] = '.';
        buf[n + 1] = '\0';
        WideAsciiToString(tmpStr, buf);
        if ((int)Font_CalcStringWidth(FONT_SYSTEM, tmpStr, 0) <= 36) {
            return;
        }
    }
}

static void WideDrawSideQuests(WideCanvas *canvas, TownMapAppData *appData, const SideQuestStatus *quests, int numQuests, int x, int y, int w, int maxH)
{
    if (numQuests <= 0 || maxH < 18) {
        return;
    }

    int fullHeight = 0;
    for (int i = 0; i < numQuests; i++) {
        if (quests[i].state == SIDE_QUEST_STATE_HOLLOW) {
            fullHeight += 27;
        } else if (quests[i].state == SIDE_QUEST_STATE_ACTIVE) {
            fullHeight += 38;
        } else {
            fullHeight += 17;
        }
        if (i + 1 < numQuests) {
            fullHeight += 2;
        }
    }

    int compactHeight = 0;
    for (int i = 0; i < numQuests; i++) {
        if (quests[i].state == SIDE_QUEST_STATE_HOLLOW) {
            compactHeight += 18;
        } else if (quests[i].state == SIDE_QUEST_STATE_ACTIVE) {
            compactHeight += 25;
        } else {
            compactHeight += 15;
        }
        if (i + 1 < numQuests) {
            compactHeight += 1;
        }
    }

    BOOL compact = (fullHeight > maxH);
    BOOL ultraCompact = (compactHeight > maxH);
    int ultraH = (numQuests * 14 + (numQuests - 1) <= maxH) ? 14 : 13;
    String *str = String_Init(96, appData->heapID);
    String *badgeStr = String_Init(32, appData->heapID);
    char buf[96];
    int curY = y;
    int endY = y + maxH;

    for (int i = 0; i < numQuests; i++) {
        const SideQuestStatus *q = &quests[i];
        const SideQuestDef *def = q->def;
        int cardH;

        if (q->state == SIDE_QUEST_STATE_HOLLOW) {
            cardH = ultraCompact ? ultraH : (compact ? 18 : 27);
            if (curY + cardH > endY) {
                break;
            }
            WideDrawHollowQuestBox(canvas, x, curY, w, cardH);
            if (ultraCompact) {
                snprintf(buf, sizeof(buf), "? %s", def->startLocation);
                WideTruncateToWidth(str, buf, w - 5);
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 3, curY + 1, 2, w - 5, cardH - 2, WRDC_COL_SLATE, WRDC_COL_WHITE);
            } else if (compact) {
                snprintf(buf, sizeof(buf), "? %s", def->startLocation);
                WideTruncateToWidth(str, buf, w - 5);
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 3, curY + 2, 2, w - 5, 13, WRDC_COL_SLATE, WRDC_COL_WHITE);
            } else {
                WideAsciiToString(str, "[?] Side Quest");
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 3, curY + 2, 2, w - 5, 12, WRDC_COL_SLATE, WRDC_COL_WHITE);
                WideTruncateToWidth(str, def->startLocation, w - 5);
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 3, curY + 13, 2, w - 5, 12, WRDC_COL_NAVY, WRDC_COL_GREY);
            }
        } else if (q->state == SIDE_QUEST_STATE_ACTIVE) {
            cardH = ultraCompact ? ultraH : (compact ? 25 : 38);
            if (curY + cardH > endY) {
                break;
            }
            WideDrawActiveQuestBox(canvas, x, curY, w, cardH);
            if (ultraCompact) {
                int innerLeft = x + 4;
                int innerRight = x + w - 2;
                int innerH = cardH - 2;
                int srcY = (innerH >= 12) ? 2 : 3;

                WideFormatCompactBadge(badgeStr, q);
                int badgeW = (int)Font_CalcStringWidth(FONT_SYSTEM, badgeStr, 0);
                int badgeX = innerRight - badgeW;
                int titleMaxW = badgeX - 3 - innerLeft;

                if (titleMaxW > 12) {
                    WideTruncateToWidth(str, def->title, titleMaxW);
                    WideDrawTextColorCropped(canvas, appData->bgConfig, str, innerLeft, curY + 1, srcY, titleMaxW, innerH, WRDC_COL_NAVY, WRDC_COL_GREY);
                }
                WideDrawTextColorCropped(canvas, appData->bgConfig, badgeStr, badgeX, curY + 1, srcY, badgeW, innerH, WRDC_COL_GOLD_DARK, WRDC_COL_GREY);
            } else if (compact) {
                int innerLeft = x + 5;
                int innerRight = x + w - 3;

                WideFormatCompactBadge(badgeStr, q);
                int badgeW = (int)Font_CalcStringWidth(FONT_SYSTEM, badgeStr, 0);
                int badgeX = innerRight - badgeW;
                int titleMaxW = badgeX - 3 - innerLeft;
                if (titleMaxW > 12) {
                    WideTruncateToWidth(str, def->title, titleMaxW);
                    WideDrawTextColorCropped(canvas, appData->bgConfig, str, innerLeft, curY + 1, 2, titleMaxW, 11, WRDC_COL_NAVY, WRDC_COL_GREY);
                }
                WideDrawTextColorCropped(canvas, appData->bgConfig, badgeStr, badgeX, curY + 1, 2, badgeW + 1, 11, WRDC_COL_GOLD_DARK, WRDC_COL_GREY);

                if (q->target > 0) {
                    snprintf(buf, sizeof(buf), "%s (%u/%u)", def->objective, (unsigned)q->progress, (unsigned)q->target);
                } else {
                    snprintf(buf, sizeof(buf), "%s", def->objective);
                }
                WideTruncateToWidth(str, buf, w - 8);
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, innerLeft, curY + 12, 3, w - 8, 11, WRDC_COL_SLATE, WRDC_COL_GREY);
            } else {
                WideTruncateToWidth(str, def->title, w - 7);
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 5, curY + 2, 2, w - 7, 12, WRDC_COL_NAVY, WRDC_COL_GREY);
                if (q->target > 0) {
                    snprintf(buf, sizeof(buf), "%s (%u/%u)", def->objective, (unsigned)q->progress, (unsigned)q->target);
                } else {
                    snprintf(buf, sizeof(buf), "%s", def->objective);
                }
                WideTruncateToWidth(str, buf, w - 7);
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 5, curY + 13, 2, w - 7, 12, WRDC_COL_SLATE, WRDC_COL_GREY);
                snprintf(buf, sizeof(buf), "Prize: %s", def->rewardName);
                WideTruncateToWidth(str, buf, w - 7);
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 5, curY + 24, 2, w - 7, 12, WRDC_COL_GOLD_DARK, WRDC_COL_GREY);
            }
        } else {
            cardH = ultraCompact ? ultraH : (compact ? 15 : 17);
            if (curY + cardH > endY) {
                break;
            }
            WideDrawDoneQuestBox(canvas, x, curY, w, cardH);
            snprintf(buf, sizeof(buf), "[OK] %s", def->title);
            WideTruncateToWidth(str, buf, w - 7);
            if (ultraCompact) {
                int innerH = cardH - 2;
                int srcY = (innerH >= 12) ? 2 : 3;
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 5, curY + 1, srcY, w - 7, innerH, WRDC_COL_TEAL_DARK, WRDC_COL_WHITE);
            } else {
                WideDrawTextColorCropped(canvas, appData->bgConfig, str, x + 5, curY + (compact ? 1 : 2), 2, w - 7, cardH - (compact ? 2 : 4), WRDC_COL_TEAL_DARK, WRDC_COL_WHITE);
            }
        }

        curY += cardH + (compact ? 1 : 2);
    }

    String_Free(badgeStr);
    String_Free(str);
}

static void WidePack4bppTile(const u8 *src, int stride, u8 *dst)
{
    for (int y = 0; y < 8; y++) {
        for (int x = 0; x < 8; x += 2) {
            u8 p0 = src[y * stride + x] & 0xF;
            u8 p1 = src[y * stride + x + 1] & 0xF;
            dst[y * 4 + x / 2] = p0 | (p1 << 4);
        }
    }
}

static void WideBuildPips(u8 out[2][64])
{
    static const char *const sPipArt[2][8] = {
        {
            "...oo...",
            ".oossoo.",
            ".osyyso.",
            "osyyysso",
            "ossyssso",
            ".osssso.",
            ".oossoo.",
            "...oo...",
        },
        {
            "..oooo..",
            ".oyyyo..",
            "oyyoo...",
            "oyyo....",
            "oyyo....",
            "oyyoo...",
            ".oyyyo..",
            "..oooo..",
        },
    };
    for (int p = 0; p < 2; p++) {
        for (int y = 0; y < 8; y++) {
            for (int x = 0; x < 8; x++) {
                char ch = sPipArt[p][y][x];
                u8 col = WRDC_COL_NONE;
                if (ch == 'o') {
                    col = WRDC_COL_GOLD_DARK;
                } else if (ch == 's') {
                    col = WRDC_COL_SUN;
                } else if (ch == 'y') {
                    col = WRDC_COL_YELLOW;
                }
                out[p][y * 8 + x] = col;
            }
        }
    }
}

static void WideFormatCount(String *dst, const RouteDexCard *card, enum HeapID heapID)
{
    String_Clear(dst);
    if (!card->visited) {
        String_AppendChar(dst, CHAR_QUESTION);
        String_AppendChar(dst, CHAR_QUESTION);
        String_AppendChar(dst, CHAR_QUESTION);
        return;
    }
    String *num = String_Init(8, heapID);
    String_FormatInt(num, card->numFilled, 2, PADDING_MODE_NONE, CHARSET_MODE_EN);
    String_Concat(dst, num);
    String_AppendChar(dst, CHAR_SLASH);
    String_FormatInt(num, card->numTiles, 2, PADDING_MODE_NONE, CHARSET_MODE_EN);
    String_Concat(dst, num);
    String_Free(num);
}

static void WideDrawBadge(WideCanvas *c, int bx, int by)
{
    static const char *const sBadgeGlyphs[3][5] = {
        { ".#.", "##.", ".#.", ".#.", "###" },
        { "###", "#.#", "#.#", "#.#", "###" },
        { "#.#", "..#", ".#.", "#..", "#.#" },
    };
    static const char *const sCrown[5] = {
        "#...#...#",
        "##.###.##",
        "#########",
        "#########",
        "sssssssss",
    };
    const int W = 23, H = 22;
    u8 mask[22][23];
    memset(mask, 0, sizeof(mask));
    for (int y = 0; y < H; y++) {
        int x0, x1;
        if (y <= 5) {
            x0 = W / 2 - 1 - 2 * y;
            x1 = W / 2 + 1 + 2 * y;
        } else {
            x0 = (y - 5) / 4;
            x1 = W - 1 - x0;
        }
        for (int x = (x0 < 0 ? 0 : x0); x <= x1 && x < W; x++) {
            mask[y][x] = 1;
        }
    }
    for (int y = 0; y < H; y++) {
        for (int x = 0; x < W; x++) {
            if (!mask[y][x]) {
                continue;
            }
            BOOL edge = x == 0 || y == 0 || x == W - 1 || y == H - 1 || !mask[y][x - 1] || !mask[y][x + 1] || !mask[y - 1][x] || !mask[y + 1][x];
            WidePlot(c, bx + x, by + y, edge ? WRDC_COL_LIME : WRDC_COL_BADGE);
        }
    }
    int crownX = bx + (W - 9) / 2;
    int crownY = by + 3;
    for (int y = 0; y < 5; y++) {
        for (int x = 0; x < 9; x++) {
            char ch = sCrown[y][x];
            if (ch == '#') {
                WidePlot(c, crownX + x, crownY + y, WRDC_COL_GOLD);
            } else if (ch == 's') {
                WidePlot(c, crownX + x, crownY + y, WRDC_COL_GOLD_DARK);
            }
        }
    }
    static const u8 sOrder[4] = { 0, 1, 1, 2 };
    int textX = bx + (W - 15) / 2;
    int textY = by + 11;
    for (int g = 0; g < 4; g++) {
        for (int y = 0; y < 5; y++) {
            for (int x = 0; x < 3; x++) {
                if (sBadgeGlyphs[sOrder[g]][y][x] == '#') {
                    WidePlot(c, textX + g * 4 + x, textY + y, WRDC_COL_LIME);
                }
            }
        }
    }
}

static void WideLoadObj(u32 vramOffset, const void *src, u32 size)
{
    DC_FlushRange((void *)src, size);
    GX_LoadOBJ(src, vramOffset, size);
}

static void WideFreeIcons(TownMapRouteCards *rc)
{
    for (int i = 0; i < rc->numWideIcons; i++) {
        if (rc->wideIcons[i].frames != NULL) {
            Heap_Free(rc->wideIcons[i].frames);
            rc->wideIcons[i].frames = NULL;
        }
    }
    rc->numWideIcons = 0;
    rc->numWidePips = 0;
}

static int WideDrawWrappedText(WideCanvas *canvas, BgConfig *bgConfig, const String *src, int x, int y, int maxW, int maxH, enum HeapID heapID)
{
    const charcode_t *data = String_GetData(src);
    u32 len = String_Length(src);
    if (data == NULL || len == 0 || maxH < 13) {
        return y;
    }

    String *line = String_Init(len + 4, heapID);
    String *word = String_Init(len + 4, heapID);
    String *cand = String_Init(len + 4, heapID);

    int curY = y;
    const int lineStep = 13;
    u32 pos = 0;

    while (pos < len && curY + 12 <= y + maxH) {
        while (pos < len && (data[pos] == CHAR_SPACE || data[pos] == CHAR_CR)) {
            pos++;
        }
        if (pos >= len) {
            break;
        }
        String_Clear(word);
        while (pos < len && data[pos] != CHAR_SPACE && data[pos] != CHAR_CR) {
            String_AppendChar(word, data[pos++]);
        }

        if (String_Length(line) == 0) {
            String_Copy(line, word);
        } else {
            String_Copy(cand, line);
            String_AppendChar(cand, CHAR_SPACE);
            String_Concat(cand, word);
            if (Font_CalcStringWidth(FONT_SYSTEM, cand, 0) <= maxW) {
                String_Copy(line, cand);
            } else {
                WideDrawText(canvas, bgConfig, line, x, curY, maxW, 16);
                curY += lineStep;
                if (curY + 12 > y + maxH) {
                    String_Clear(line);
                    break;
                }
                String_Copy(line, word);
            }
        }
    }

    if (String_Length(line) > 0 && curY + 12 <= y + maxH) {
        WideDrawText(canvas, bgConfig, line, x, curY, maxW, 16);
        curY += lineStep;
    }

    String_Free(cand);
    String_Free(word);
    String_Free(line);
    return curY;
}

static void WideDrawDescription(WideCanvas *canvas, TownMapAppData *appData, int x, int y, int maxW, int maxH)
{
    TownMapBlock *mapBlock = appData->graphicsMan->hoveredBlock;
    if (mapBlock == NULL || maxH < 14) {
        return;
    }

    int curY = y;
    BOOL drewArea = FALSE;
    if (mapBlock->areaDescString != 0xFFFF &&
        (appData->context->descCheckResults[mapBlock->index].areaDescHasCheck == FALSE ||
         appData->context->descCheckResults[mapBlock->index].areaDescCheckResult)) {
        String *areaStr = MessageLoader_GetNewString(appData->townMapStrings, mapBlock->areaDescString);
        curY = WideDrawWrappedText(canvas, appData->bgConfig, areaStr, x, curY, maxW, maxH, appData->heapID);
        String_Free(areaStr);
        drewArea = TRUE;
    }

    if (curY + 18 <= y + maxH &&
        mapBlock->landmarkDescString != 0xFFFF &&
        (appData->context->descCheckResults[mapBlock->index].landmarkDescHasCheck == FALSE ||
         appData->context->descCheckResults[mapBlock->index].landmarkCheckResult)) {
        if (drewArea) {
            curY += 3;
            for (int i = x; i < x + maxW; i++) {
                WidePlot(canvas, i, curY, WRDC_COL_TEAL_DARK);
            }
            curY += 5;
        }
        String *landStr = MessageLoader_GetNewString(appData->townMapStrings, mapBlock->landmarkDescString);
        WideDrawWrappedText(canvas, appData->bgConfig, landStr, x, curY, maxW, y + maxH - curY, appData->heapID);
        String_Free(landStr);
    }
}

static void WideDrawRightPanel(TownMapAppData *appData, TownMapRouteCards *rc, int mapHeader, const RouteDexCard *card)
{
    WideFreeIcons(rc);
    if (!rc->hasWideWindow) {
        return;
    }

    WideCanvas canvas;
    canvas.w = WIDE_PANEL_CANVAS_W;
    canvas.h = WIDE_PANEL_CANVAS_H;
    canvas.px = Heap_Alloc(appData->heapID, canvas.w * canvas.h);
    memset(canvas.px, 0, canvas.w * canvas.h);

    int cardBottom = 0;
    int hoveredHeader = appData->graphicsMan->hoveredLocationMapHeader;
    SideQuestStatus quests[8];
    int numQuests = SideQuests_GetForMap(appData->context->saveData, hoveredHeader, quests, NELEMS(quests));

    if (card != NULL) {
        int n = card->numTiles > 0 ? card->numTiles : 1;
        if (n > ROUTE_DEX_MAX_SPECIES) {
            n = ROUTE_DEX_MAX_SPECIES;
        }
        int rows = (n + WIDE_CARD_COLS - 1) / WIDE_CARD_COLS;
        int tilesH = rows * WIDE_RDC_TILE + (rows - 1) * WIDE_RDC_GAP;
        int panelH = 2 * WIDE_RDC_INSET + WIDE_RDC_HEADER_H + tilesH;
        int cardY = numQuests > 0 ? 0 : (rows >= 5 ? 2 : 8);
        BOOL badge = card->visited && card->numTiles > 0 && card->numFilled >= card->numTiles;

        WideDrawFrame(&canvas, 0, cardY, WIDE_CARD_W, panelH);
        cardBottom = cardY + panelH;

        MapHeader_LoadName(mapHeader, appData->heapID, rc->name);
        String *countStr = String_Init(16, appData->heapID);
        WideFormatCount(countStr, card, appData->heapID);
        int countW = Font_CalcStringWidth(FONT_SYSTEM, countStr, 0);
        int rightEdge = badge ? (WIDE_CARD_W - 23 + 2) : (WIDE_CARD_W - WIDE_RDC_INSET);
        int countX = rightEdge - countW;
        int titleX = WIDE_RDC_INSET;
        int titleMaxW = countX - 4 - titleX;

        if (titleMaxW > 8) {
            WideDrawText(&canvas, appData->bgConfig, rc->name, titleX, cardY + WIDE_RDC_FRAME + 1, titleMaxW, 16);
        }
        WideDrawText(&canvas, appData->bgConfig, countStr, countX, cardY + WIDE_RDC_FRAME + 1, countW + 2, 16);
        String_Free(countStr);

        if (badge) {
            WideDrawBadge(&canvas, WIDE_CARD_W + 2 - 23, cardY > 4 ? cardY - 6 : 0);
        }

        NARC *narc = NARC_ctor(NARC_INDEX_POKETOOL__ICONGRA__PL_POKE_ICON, appData->heapID);
        u32 unit = TILE_SIZE_4BPP * CharTransfer_GetBlockSize(GX_GetOBJVRamModeChar());
        u32 vramCursor = rc->objVram.offset + WIDE_PIP_BYTES + WIDE_QUEST_MARKER_BYTES;
        u32 vramEnd = rc->objVram.offset + rc->objVram.size;

        for (int i = 0; i < n; i++) {
            const RouteDexTile *tile = &card->tiles[i];
            int row = i / WIDE_CARD_COLS;
            int col = i % WIDE_CARD_COLS;
            int tx = WIDE_RDC_INSET + col * (WIDE_RDC_TILE + WIDE_RDC_GAP);
            int ty = cardY + WIDE_RDC_INSET + WIDE_RDC_HEADER_H + row * (WIDE_RDC_TILE + WIDE_RDC_GAP);
            BOOL dark = !card->visited || tile->state == ROUTE_DEX_TILE_DARK;

            WideDrawTileBg(&canvas, tx, ty, dark);

            if (!card->visited) {
                continue;
            }

            if (tile->timeMark == ROUTE_DEX_TIME_DAY || tile->timeMark == ROUTE_DEX_TIME_NIGHT) {
                WideCardPip *pip = &rc->widePips[rc->numWidePips++];
                pip->x = WIDE_PANEL_X_PX + tx + WIDE_RDC_TILE - 9;
                pip->y = ty + 1;
                pip->moon = (tile->timeMark == ROUTE_DEX_TIME_NIGHT) ? 1 : 0;
            }

            void *ncgr = LoadMemberFromOpenNARC(narc, PokeIconSpriteIndex(tile->species, FALSE, 0), FALSE, appData->heapID, TRUE);
            NNSG2dCharacterData *charData = NULL;
            if (ncgr != NULL) {
                if (NNS_G2dGetUnpackedCharacterData(ncgr, &charData) && charData->szByte >= WIDE_ICON_BYTES) {
                    const u8 *chars = charData->pRawData;
                    if (tile->state == ROUTE_DEX_TILE_FILLED && vramCursor + WIDE_ICON_BYTES <= vramEnd) {
                        WideCardIcon *icon = &rc->wideIcons[rc->numWideIcons++];
                        u32 frameBytes = charData->szByte >= 2 * WIDE_ICON_BYTES ? 2 * WIDE_ICON_BYTES : WIDE_ICON_BYTES;
                        icon->x = WIDE_PANEL_X_PX + tx - 4;
                        icon->y = ty - 8;
                        icon->palette = PokeIconPaletteIndex(tile->species, 0, FALSE);
                        icon->frames = Heap_Alloc(appData->heapID, 2 * WIDE_ICON_BYTES);
                        memcpy(icon->frames, chars, frameBytes);
                        if (frameBytes < 2 * WIDE_ICON_BYTES) {
                            memcpy(icon->frames + WIDE_ICON_BYTES, chars, WIDE_ICON_BYTES);
                        }
                        icon->vramOffset = vramCursor;
                        icon->charName = vramCursor / unit;
                        WideLoadObj(vramCursor, icon->frames + rc->wideAnimFrame * WIDE_ICON_BYTES, WIDE_ICON_BYTES);
                        vramCursor += WIDE_ICON_BYTES;
                    } else {
                        WideDrawIconGlyph(&canvas, chars, tx, ty, tile->state == ROUTE_DEX_TILE_HOLLOW);
                    }
                }
                Heap_Free(ncgr);
            }
        }
        NARC_dtor(narc);

        // If this location has side quests and there is room below the Route Dex Card, show them.
        // Otherwise show the location description if present.
        TownMapBlock *blk = appData->graphicsMan->hoveredBlock;
        if (numQuests > 0 && cardBottom + 36 <= WIDE_PANEL_CANVAS_H) {
            int qPanelY = cardBottom + 1;
            int qPanelH = WIDE_PANEL_CANVAS_H - qPanelY;
            int doneCount = 0;
            for (int i = 0; i < numQuests; i++) {
                if (quests[i].state == SIDE_QUEST_STATE_DONE) {
                    doneCount++;
                }
            }

            WideDrawFrame(&canvas, 0, qPanelY, WIDE_CARD_W, qPanelH);

            // Section header row: "SIDE QUESTS" on the left, "done/total" counter on the right.
            String *hdrStr = String_Init(24, appData->heapID);
            char countBuf[16];
            snprintf(countBuf, sizeof(countBuf), "%d/%d", doneCount, numQuests);
            WideAsciiToString(hdrStr, countBuf);
            int countW = (int)Font_CalcStringWidth(FONT_SYSTEM, hdrStr, 0);
            int countX = WIDE_CARD_W - 6 - countW;
            WideDrawTextColorCropped(&canvas, appData->bgConfig, hdrStr, countX, qPanelY + 3, 3, countW + 2, 10, WRDC_COL_GOLD_DARK, WRDC_COL_GREY);

            WideAsciiToString(hdrStr, "SIDE QUESTS");
            int hdrMaxW = countX - 4 - 5;
            if (hdrMaxW > 8) {
                WideDrawTextColorCropped(&canvas, appData->bgConfig, hdrStr, 5, qPanelY + 3, 3, hdrMaxW, 10, WRDC_COL_NAVY, WRDC_COL_GREY);
            }
            String_Free(hdrStr);

            int divY = qPanelY + 13;
            for (int i = 5; i < WIDE_CARD_W - 5; i++) {
                WidePlot(&canvas, i, divY, WRDC_COL_TEAL_DARK);
            }

            int listY = divY + 2;
            int listH = (qPanelY + qPanelH - 3) - listY;
            WideDrawSideQuests(&canvas, appData, quests, numQuests, 4, listY, WIDE_CARD_W - 8, listH);
        } else if (blk != NULL && cardBottom + 48 <= 188 &&
            (blk->areaDescString != 0xFFFF || blk->landmarkDescString != 0xFFFF)) {
            int descY = cardBottom + 4;
            int descH = 188 - descY;
            WideDrawFrame(&canvas, 0, descY, WIDE_CARD_W, descH);
            WideDrawDescription(&canvas, appData, WIDE_RDC_INSET, descY + WIDE_RDC_FRAME + 2, WIDE_CARD_W - 2 * WIDE_RDC_INSET, descH - 2 * WIDE_RDC_INSET);
        }
    } else if (appData->graphicsMan->hoveredBlock != NULL) {
        if (numQuests > 0) {
            int panelY = 2;
            int panelH = 188;
            int doneCount = 0;
            for (int i = 0; i < numQuests; i++) {
                if (quests[i].state == SIDE_QUEST_STATE_DONE) {
                    doneCount++;
                }
            }

            WideDrawFrame(&canvas, 0, panelY, WIDE_CARD_W, panelH);

            char countBuf[16];
            snprintf(countBuf, sizeof(countBuf), "%d/%d", doneCount, numQuests);
            String *countStr = String_Init(16, appData->heapID);
            WideAsciiToString(countStr, countBuf);
            int countW = Font_CalcStringWidth(FONT_SYSTEM, countStr, 0);
            int countX = WIDE_CARD_W - WIDE_RDC_INSET - countW;
            int titleMaxW = countX - 4 - WIDE_RDC_INSET;

            if (titleMaxW > 8) {
                WideDrawText(&canvas, appData->bgConfig, appData->hoveredMapName, WIDE_RDC_INSET, panelY + WIDE_RDC_FRAME + 1, titleMaxW, 16);
            }
            WideDrawTextColor(&canvas, appData->bgConfig, countStr, countX, panelY + WIDE_RDC_FRAME + 1, countW + 2, 16, WRDC_COL_GOLD_DARK, WRDC_COL_GREY);
            String_Free(countStr);

            for (int i = WIDE_RDC_INSET; i < WIDE_CARD_W - WIDE_RDC_INSET; i++) {
                WidePlot(&canvas, i, panelY + WIDE_RDC_FRAME + 16, WRDC_COL_TEAL_DARK);
            }
            WideDrawSideQuests(&canvas, appData, quests, numQuests, 4, panelY + WIDE_RDC_FRAME + 19, WIDE_CARD_W - 8, panelH - WIDE_RDC_FRAME - 23);
        } else {
            int panelY = 8;
            int panelH = 176;
            WideDrawFrame(&canvas, 0, panelY, WIDE_CARD_W, panelH);
            WideDrawText(&canvas, appData->bgConfig, appData->hoveredMapName, WIDE_RDC_INSET, panelY + WIDE_RDC_FRAME + 2, WIDE_CARD_W - 2 * WIDE_RDC_INSET, 16);
            for (int i = WIDE_RDC_INSET; i < WIDE_CARD_W - WIDE_RDC_INSET; i++) {
                WidePlot(&canvas, i, panelY + WIDE_RDC_FRAME + 19, WRDC_COL_TEAL_DARK);
            }
            WideDrawDescription(&canvas, appData, WIDE_RDC_INSET, panelY + WIDE_RDC_FRAME + 24, WIDE_CARD_W - 2 * WIDE_RDC_INSET, panelH - WIDE_RDC_FRAME - 28);
        }
    }

    u8 *dst = rc->wideWindow.pixels;
    for (int t = 0; t < WIDE_PANEL_TILES_W * WIDE_PANEL_TILES_H; t++) {
        WidePack4bppTile(&canvas.px[(t / WIDE_PANEL_TILES_W) * 8 * canvas.w + (t % WIDE_PANEL_TILES_W) * 8], canvas.w, dst + t * TILE_SIZE_4BPP);
    }

    Heap_Free(canvas.px);

    Window_LoadTiles(&rc->wideWindow);
    Window_PutToTilemap(&rc->wideWindow);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_MAIN_0);
}

// ---- Card drawing ----

static const TextColor sCardTextColor = TEXT_COLOR(1, 2, 15);

static void ShowNameWindow(TownMapAppData *appData, TownMapRouteCards *rc, BOOL show)
{
    Window *window = &rc->nameWindow;

    if (!show) {
        if (rc->nameShown) {
            Window_EraseStandardFrame(window, TRUE);
            Window_ClearTilemap(window);
            Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_0);
            rc->nameShown = FALSE;
        }

        return;
    }

    Window_DrawStandardFrame(window, TRUE, BASE_TILE_FRAME, PLTT_FRAME);
    Window_FillTilemap(window, 15);
    Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, appData->hoveredMapName, (NAME_WINDOW_WIDTH * TILE_WIDTH_PIXELS - Font_CalcStringWidth(FONT_SYSTEM, appData->hoveredMapName, 0)) / 2, 0, TEXT_SPEED_NO_TRANSFER, sCardTextColor, NULL);
    Window_CopyToVRAM(window);
    Window_PutToTilemap(window);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_0);
    rc->nameShown = TRUE;
}

// The card of mapHeader (worker R2's renderer: Platinum window chrome, party icons), centred
// above the zoom button. card == NULL: no route card here, a frame with the location name.
static void TownMap_DrawRouteCard(TownMapAppData *appData, TownMapRouteCards *rc, int mapHeader, const RouteDexCard *card)
{
    if (rc->wideMode) {
        WideDrawRightPanel(appData, rc, mapHeader, card);
        return;
    }

    BOOL drawn = FALSE;

    if (card != NULL) {
        MapHeader_LoadName(mapHeader, appData->heapID, rc->name);

        if (rc->view == NULL) {
            rc->view = RouteDexCardView_New(&rc->viewTemplate, appData->bgConfig, card, rc->name);
            drawn = rc->view != NULL;
        } else {
            // SetCard re-places the rebuilt window at the old position with the new size (and
            // clears that rect): park it hidden at the top first, so a taller card cannot wipe
            // the arrow buttons below the card area.
            RouteDexCardView_SetVisible(rc->view, FALSE);
            RouteDexCardView_SetPosition(rc->view, 0, 0);
            drawn = RouteDexCardView_SetCard(rc->view, card, rc->name);
        }
    }

    if (drawn) {
        int width, height;

        RouteDexCardView_GetSize(rc->view, &width, &height);
        ShowNameWindow(appData, rc, FALSE);
        RouteDexCardView_SetPosition(rc->view, (HW_LCD_WIDTH - width) / 2, height < CARD_AREA_HEIGHT ? (CARD_AREA_HEIGHT - height) / 2 : 0);
        RouteDexCardView_SetVisible(rc->view, TRUE);
    } else {
        if (rc->view != NULL) {
            RouteDexCardView_SetVisible(rc->view, FALSE);
        }

        ShowNameWindow(appData, rc, TRUE);
    }
}

static void DrawArrowWindow(TownMapAppData *appData, TownMapRouteCards *rc, enum RouteArrow arrow)
{
    // "← L" and "R →"
    static const charcode_t sArrowChars[NUM_ROUTE_ARROWS][4] = {
        [ROUTE_ARROW_PREV] = { 0x011B, 0x01DE, 0x0136, 0xFFFF },
        [ROUTE_ARROW_NEXT] = { 0x013C, 0x01DE, 0x011E, 0xFFFF },
    };
    Window *window = &rc->arrowWindows[arrow];

    String_CopyChars(rc->text, sArrowChars[arrow]);
    Window_DrawStandardFrame(window, TRUE, BASE_TILE_FRAME, PLTT_FRAME);
    Window_FillTilemap(window, 15);
    Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, rc->text, (ARROW_WINDOW_WIDTH * TILE_WIDTH_PIXELS - Font_CalcStringWidth(FONT_SYSTEM, rc->text, 0)) / 2, 0, TEXT_SPEED_NO_TRANSFER, sCardTextColor, NULL);
    Window_CopyToVRAM(window);
}

// The zoom button's tiles carry the region panel's background, so the moved button gets a small
// panel of its own (same border tiles as the classic screen's region panel).
static void DrawZoomButtonPanel(TownMapAppData *appData)
{
    const u16 *screen = (const u16 *)appData->zoomButtonScreen->rawData;
    const int screenWidth = HW_LCD_WIDTH / TILE_WIDTH_PIXELS;
    u16 corner = screen[6 * screenWidth + 8];
    u16 hEdge = screen[6 * screenWidth + 9];
    u16 vEdge = screen[7 * screenWidth + 8];
    int left = ZOOM_BUTTON_X - 2, right = ZOOM_BUTTON_X + 6 + 1;
    int top = ZOOM_BUTTON_Y - 1, bottom = ZOOM_BUTTON_Y + 7;

    // The panel's inside is the piece of the region silhouette around the classic button position.
    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, left + 1, top + 1, right - left - 1, bottom - top - 1, appData->zoomButtonScreen->rawData, CLASSIC_ZOOM_BUTTON_X - 1, CLASSIC_ZOOM_BUTTON_Y, screenWidth, HW_LCD_HEIGHT / TILE_HEIGHT_PIXELS);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, hEdge, left + 1, top, right - left - 1, 1, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, hEdge, left + 1, bottom, right - left - 1, 1, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, vEdge, left, top + 1, 1, bottom - top - 1, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, vEdge, right, top + 1, 1, bottom - top - 1, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, corner, left, top, 1, 1, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, corner, right, top, 1, 1, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, corner, left, bottom, 1, 1, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, corner, right, bottom, 1, 1, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
}

void TownMap_RouteCard_DrawLayoutBackground(TownMapAppData *appData)
{
    const u16 *screen = (const u16 *)appData->zoomButtonScreen->rawData;

    // Plain background (no region silhouette) between the stripes, and the button's own panel.
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, screen[4 * (HW_LCD_WIDTH / TILE_WIDTH_PIXELS)], 0, 2, HW_LCD_WIDTH / TILE_WIDTH_PIXELS, 20, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    DrawZoomButtonPanel(appData);
}

// ---- Cursor <-> route ----

static BOOL BottomScreenShowsCard(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    return graphicsMan->showingZoomedInMap == FALSE && graphicsMan->sysTask == NULL;
}

static void ComputeRouteCells(TownMapAppData *appData, TownMapRouteCards *rc)
{
    int n = rc->numRoutes;
    int *sumX = Heap_Alloc(appData->heapID, sizeof(int) * n * 4);
    int *sumZ = sumX + n;
    int *count = sumZ + n;
    int *bestKey = count + n;

    memset(sumX, 0, sizeof(int) * n * 4);

    for (int i = 0; i < n; i++) {
        rc->routeX[i] = -1;
        rc->routeZ[i] = -1;
        bestKey[i] = 0x7FFFFFFF;
    }

    for (int z = CURSOR_MIN_Z; z <= CURSOR_MAX_Z; z++) {
        for (int x = CURSOR_MIN_X; x <= CURSOR_MAX_X; x++) {
            int route = Cards_RouteIndex(rc, MainMapMatrixData_GetMapHeaderIDAtCoords(appData->mainMapMatrixData, x, z));

            if (route >= 0) {
                sumX[route] += x;
                sumZ[route] += z;
                count[route]++;
            }
        }
    }

    // The cell nearest the route's centre; cells with a Town Map block (a name) win.
    for (int z = CURSOR_MIN_Z; z <= CURSOR_MAX_Z; z++) {
        for (int x = CURSOR_MIN_X; x <= CURSOR_MAX_X; x++) {
            int route = Cards_RouteIndex(rc, MainMapMatrixData_GetMapHeaderIDAtCoords(appData->mainMapMatrixData, x, z));

            if (route < 0) {
                continue;
            }

            int dx = x * count[route] - sumX[route];
            int dz = z * count[route] - sumZ[route];
            int key = (dx * dx + dz * dz) / (count[route] * count[route]);

            if (TownMap_GetMapBlockAtPosition(appData->mapBlockList, x, z, appData->unlockedHiddenLocations) == NULL) {
                key += 0x100000;
            }

            if (key < bestKey[route]) {
                bestKey[route] = key;
                rc->routeX[route] = x;
                rc->routeZ[route] = z;
            }
        }
    }

    for (int i = 0; i < (int)NELEMS(sOffMatrixRouteCells); i++) {
        int route = Cards_RouteIndex(rc, sOffMatrixRouteCells[i].mapHeader);

        if (route >= 0 && rc->routeX[route] < 0) {
            rc->routeX[route] = sOffMatrixRouteCells[i].x;
            rc->routeZ[route] = sOffMatrixRouteCells[i].z;
        }
    }

    Heap_Free(sumX);
}

// The map whose card belongs at the cursor, or -1 for none.
static int CardMapHeaderAtCursor(TownMapAppData *appData, TownMapRouteCards *rc)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (rc->overrideHeader >= 0) {
        if (rc->overrideX == graphicsMan->cursorX && rc->overrideZ == graphicsMan->cursorZ) {
            return rc->overrideHeader;
        }

        rc->overrideHeader = -1;
    }

    if (graphicsMan->hoveredBlock == NULL) {
        return -1;
    }

    int mapHeader = MainMapMatrixData_GetMapHeaderIDAtCoords(appData->mainMapMatrixData, graphicsMan->cursorX, graphicsMan->cursorZ);
    return Cards_RouteIndex(rc, mapHeader) >= 0 ? mapHeader : -1;
}

static void UpdateCard(TownMapAppData *appData, TownMapRouteCards *rc, BOOL force)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    int mapHeader = CardMapHeaderAtCursor(appData, rc);
    int key = mapHeader >= 0 ? mapHeader : CARD_KEY_NOCARD + graphicsMan->cursorX * 64 + graphicsMan->cursorZ;

    if (!force && key == rc->shownKey) {
        return;
    }

    rc->shownKey = key;

    if (mapHeader >= 0 && Cards_FillCard(rc, appData->context->saveData, mapHeader, &rc->card)) {
        rc->card.visited = Cards_IsVisited(rc, appData->context->saveData, mapHeader);
        TownMap_DrawRouteCard(appData, rc, mapHeader, &rc->card);
    } else {
        TownMap_DrawRouteCard(appData, rc, -1, NULL);
    }
}

static int NextVisitedRoute(TownMapAppData *appData, TownMapRouteCards *rc, int current, int dir)
{
    int n = rc->numRoutes;
    int base = current >= 0 ? current : (dir > 0 ? -1 : n);

    for (int k = 1; k <= n; k++) {
        int route = ((base + dir * k) % n + n) % n;

        if (rc->routeX[route] >= 0 && Cards_IsVisited(rc, appData->context->saveData, Cards_RouteMapHeader(rc, route))) {
            return route;
        }
    }

    return -1;
}

// ---- Public ----

BOOL TownMap_RouteCard_IsEnabled(TownMapAppData *appData)
{
    return appData->routeCards != NULL;
}

void TownMap_RouteCard_Init(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    appData->routeCards = NULL;

    if (appData->mode != TOWN_MAP_MODE_ITEM || appData->context->saveData == NULL) {
        return;
    }

    TownMapRouteCards *rc = Heap_Alloc(appData->heapID, sizeof(TownMapRouteCards));
    memset(rc, 0, sizeof(TownMapRouteCards));

    rc->fake = FakeModeRequested();
    rc->numRoutes = Cards_NumRoutes(rc);

    if (rc->numRoutes <= 0) {
        // No route table (backend not available): keep the classic Town Map.
        Heap_Free(rc);
        return;
    }

    rc->routeX = Heap_Alloc(appData->heapID, rc->numRoutes);
    rc->routeZ = Heap_Alloc(appData->heapID, rc->numRoutes);
    rc->shownKey = CARD_KEY_NONE;
    rc->overrideHeader = -1;
    rc->name = String_Init(64, appData->heapID);
    rc->text = String_Init(32, appData->heapID);

    ComputeRouteCells(appData, rc);

    // Inside a cave or building the cursor starts on its entrance: show the player's own map.
    int currentMap = appData->context->currentMapHeader;

    if (Cards_RouteIndex(rc, currentMap) >= 0 && MainMapMatrixData_GetMapHeaderIDAtCoords(appData->mainMapMatrixData, appData->initialCursorX, appData->initialCursorZ) != currentMap) {
        rc->overrideHeader = currentMap;
        rc->overrideX = appData->initialCursorX;
        rc->overrideZ = appData->initialCursorZ;
    }

    rc->wideMode = (appData->wideSingleScreen && appData->mode == TOWN_MAP_MODE_ITEM);

    if (rc->wideMode) {
        Window_Init(&rc->wideWindow);
        Window_Add(appData->bgConfig, &rc->wideWindow, BG_LAYER_MAIN_0, WIDE_PANEL_TILE_X, 0, WIDE_PANEL_TILES_W, WIDE_PANEL_TILES_H, PLTT_CARD, 1);
        rc->hasWideWindow = TRUE;
        Bg_LoadPalette(BG_LAYER_MAIN_0, (void *)sWideChromePalette, sizeof(sWideChromePalette), PLTT_OFFSET(PLTT_CARD));

        u32 vramNeed = WIDE_PIP_BYTES + WIDE_QUEST_MARKER_BYTES + ROUTE_DEX_MAX_SPECIES * WIDE_ICON_BYTES;
        if (CharTransfer_AllocRange(vramNeed, FALSE, NNS_G2D_VRAM_TYPE_2DMAIN, &rc->objVram)) {
            u8 pips8[2][64];
            u8 pipChars[WIDE_PIP_BYTES];
            memset(pipChars, 0, sizeof(pipChars));
            WideBuildPips(pips8);
            WidePack4bppTile(pips8[0], 8, pipChars);
            WidePack4bppTile(pips8[1], 8, pipChars + WIDE_PIP_SLOT);
            WideLoadObj(rc->objVram.offset, pipChars, WIDE_PIP_BYTES);

            u8 qm8[2][64];
            u8 qmChars[WIDE_QUEST_MARKER_BYTES];
            memset(qmChars, 0, sizeof(qmChars));
            WideBuildQuestMarkers(qm8);
            WidePack4bppTile(qm8[0], 8, qmChars);
            WidePack4bppTile(qm8[1], 8, qmChars + WIDE_PIP_SLOT);
            WideLoadObj(rc->objVram.offset + WIDE_PIP_BYTES, qmChars, WIDE_QUEST_MARKER_BYTES);

            u32 unit = TILE_SIZE_4BPP * CharTransfer_GetBlockSize(GX_GetOBJVRamModeChar());
            rc->widePipCharName = rc->objVram.offset / unit;
            rc->wideQuestMarkerCharName = (rc->objVram.offset + WIDE_PIP_BYTES) / unit;
        } else {
            memset(&rc->objVram, 0, sizeof(rc->objVram));
        }

        memcpy(rc->widePltt, sWideChromePalette, sizeof(sWideChromePalette));
        NARC *iconNarc = NARC_ctor(NARC_INDEX_POKETOOL__ICONGRA__PL_POKE_ICON, appData->heapID);
        NNSG2dPaletteData *iconPltt = NULL;
        void *nclr = LoadMemberFromOpenNARC(iconNarc, PokeIconPalettesFileIndex(), FALSE, appData->heapID, TRUE);
        if (nclr != NULL && NNS_G2dGetUnpackedPaletteData(nclr, &iconPltt)) {
            u32 sz = iconPltt->szByte < 3 * PALETTE_SIZE_BYTES ? iconPltt->szByte : 3 * PALETTE_SIZE_BYTES;
            memcpy(&rc->widePltt[16], iconPltt->pRawData, sz);
        }
        if (nclr != NULL) {
            Heap_Free(nclr);
        }
        NARC_dtor(iconNarc);

        PlttTransferTaskTemplate ptmpl;
        rc->widePlttData.fmt = GX_TEXFMT_PLTT16;
        rc->widePlttData.bExtendedPlt = FALSE;
        rc->widePlttData.szByte = sizeof(rc->widePltt);
        rc->widePlttData.pRawData = rc->widePltt;
        rc->widePlttResourceID = 0x52447700;
        ptmpl.data = &rc->widePlttData;
        ptmpl.vramType = NNS_G2D_VRAM_TYPE_2DMAIN;
        ptmpl.plttIndex = 4;
        ptmpl.resourceID = rc->widePlttResourceID;
        if (PlttTransfer_RequestFreeSpace(&ptmpl)) {
            rc->ownsWidePltt = TRUE;
            rc->widePlttSlot = PlttTransfer_GetPlttOffset(PlttTransfer_GetPaletteProxy(rc->widePlttResourceID), NNS_G2D_VRAM_TYPE_2DMAIN);
        }

        appData->routeCards = rc;
        return;
    }

    Window_Add(appData->bgConfig, &rc->nameWindow, BG_LAYER_SUB_0, NAME_WINDOW_X, NAME_WINDOW_Y, NAME_WINDOW_WIDTH, NAME_WINDOW_HEIGHT, PLTT_TEXT, BASE_TILE_NAME);
    Window_Add(appData->bgConfig, &rc->arrowWindows[ROUTE_ARROW_PREV], BG_LAYER_SUB_0, ARROW_L_WINDOW_X, ARROW_WINDOW_Y, ARROW_WINDOW_WIDTH, ARROW_WINDOW_HEIGHT, PLTT_TEXT, BASE_TILE_ARROW_L);
    Window_Add(appData->bgConfig, &rc->arrowWindows[ROUTE_ARROW_NEXT], BG_LAYER_SUB_0, ARROW_R_WINDOW_X, ARROW_WINDOW_Y, ARROW_WINDOW_WIDTH, ARROW_WINDOW_HEIGHT, PLTT_TEXT, BASE_TILE_ARROW_R);

    RouteDexCardViewTemplate *tmpl = &rc->viewTemplate;

    tmpl->layout = ROUTE_DEX_CARD_LAYOUT_GRID;
    tmpl->columns = CARD_COLUMNS;
    tmpl->screen = DS_SCREEN_SUB;
    tmpl->oamPriority = 0;
    tmpl->chrome = ROUTE_DEX_CARD_CHROME_WINDOW;
    tmpl->bgLayer = BG_LAYER_SUB_0;
    tmpl->bgPalette = PLTT_CARD;
    tmpl->bgBaseTile = BASE_TILE_CARD;
    tmpl->objPlttSlot = -1;
    tmpl->heapID = appData->heapID;

    // A fixed OBJ VRAM range for the card's icons, reused by every card (sub OBJ VRAM, bank D).
    if (CharTransfer_AllocRange(RouteDexCardView_CalcObjVramSize(tmpl), FALSE, NNS_G2D_VRAM_TYPE_2DSUB, &rc->objVram)) {
        tmpl->objVramOffset = rc->objVram.offset;
        tmpl->objVramSize = rc->objVram.size;
    } else {
        memset(&rc->objVram, 0, sizeof(rc->objVram));
    }

    graphicsMan->zoomButtonX = ZOOM_BUTTON_X;
    graphicsMan->zoomButtonY = ZOOM_BUTTON_Y;
    appData->routeCards = rc;
}

void TownMap_RouteCard_Free(TownMapAppData *appData)
{
    TownMapRouteCards *rc = appData->routeCards;

    if (rc == NULL) {
        return;
    }

    if (rc->wideMode) {
        WideFreeIcons(rc);
        if (rc->hasWideWindow) {
            Window_ClearTilemap(&rc->wideWindow);
            Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_MAIN_0);
            Window_Remove(&rc->wideWindow);
            rc->hasWideWindow = FALSE;
        }
        if (rc->ownsWidePltt) {
            PlttTransfer_ResetTask(rc->widePlttResourceID);
            rc->ownsWidePltt = FALSE;
        }
        if (rc->objVram.size != 0) {
            CharTransfer_ClearRange(&rc->objVram);
        }
        String_Free(rc->text);
        String_Free(rc->name);
        Heap_Free(rc->routeZ);
        Heap_Free(rc->routeX);
        Heap_Free(rc);
        appData->routeCards = NULL;
        return;
    }

    RouteDexCardView_Free(rc->view);

    if (rc->objVram.size != 0) {
        CharTransfer_ClearRange(&rc->objVram);
    }

    Window_Remove(&rc->nameWindow);
    Window_Remove(&rc->arrowWindows[ROUTE_ARROW_PREV]);
    Window_Remove(&rc->arrowWindows[ROUTE_ARROW_NEXT]);
    String_Free(rc->text);
    String_Free(rc->name);
    Heap_Free(rc->routeZ);
    Heap_Free(rc->routeX);
    Heap_Free(rc);
    appData->routeCards = NULL;
}

void TownMap_RouteCard_DrawBottomScreen(TownMapAppData *appData)
{
    TownMapRouteCards *rc = appData->routeCards;

    if (rc == NULL) {
        return;
    }

    // Nothing of the zoomed-in screen may be printed over the card's tiles from now on.
    appData->locationChanged = FALSE;

    if (rc->wideMode) {
        UpdateCard(appData, rc, TRUE);
        return;
    }

    LoadStandardWindowGraphics(appData->bgConfig, BG_LAYER_SUB_0, BASE_TILE_FRAME, PLTT_FRAME, STANDARD_WINDOW_SYSTEM, appData->heapID);
    DrawArrowWindow(appData, rc, ROUTE_ARROW_PREV);
    DrawArrowWindow(appData, rc, ROUTE_ARROW_NEXT);
    rc->nameShown = FALSE;
    UpdateCard(appData, rc, TRUE);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_0);
}

void TownMap_RouteCard_Hide(TownMapAppData *appData)
{
    TownMapRouteCards *rc = appData->routeCards;

    if (rc == NULL) {
        return;
    }

    // The zoomed-in screen's windows take the card's tiles: everything is redrawn on return.
    rc->shownKey = CARD_KEY_NONE;
    rc->nameShown = FALSE;

    if (rc->view != NULL) {
        RouteDexCardView_SetVisible(rc->view, FALSE);
    }
}

void TownMap_RouteCard_Update(TownMapAppData *appData)
{
    TownMapRouteCards *rc = appData->routeCards;

    if (rc == NULL) {
        return;
    }

    if (rc->wideMode) {
#ifdef SDK_PORT
        int period = SIM_Config_prj_DoubleStep() ? 16 : 8;
#else
        int period = 8;
#endif
        if (++rc->wideAnimTimer >= period) {
            rc->wideAnimTimer = 0;
            rc->wideAnimFrame ^= 1;
            for (int i = 0; i < rc->numWideIcons; i++) {
                WideLoadObj(rc->wideIcons[i].vramOffset, rc->wideIcons[i].frames + rc->wideAnimFrame * WIDE_ICON_BYTES, WIDE_ICON_BYTES);
            }
        }

        if (!rc->ownsWidePltt) {
            return;
        }

        NNSG2dOamManagerInstance *oamMan = RenderOam_GetScreenOam(DS_SCREEN_MAIN);
        if (oamMan == NULL) {
            return;
        }

        u32 unit = TILE_SIZE_4BPP * CharTransfer_GetBlockSize(GX_GetOBJVRamModeChar());
        GXOamAttr oam;

        for (int i = 0; i < rc->numWidePips; i++) {
            G2_SetOBJAttr(&oam, rc->widePips[i].x & 0x1FF, rc->widePips[i].y & 0xFF, 0, GX_OAM_MODE_NORMAL, FALSE, GX_OAM_EFFECT_NONE, GX_OAM_SHAPE_8x8, GX_OAM_COLORMODE_16, rc->widePipCharName + rc->widePips[i].moon * (WIDE_PIP_SLOT / unit), rc->widePlttSlot, 0);
            NNS_G2dEntryOamManagerOam(oamMan, &oam, 1);
        }

        for (int i = 0; i < rc->numWideIcons; i++) {
            G2_SetOBJAttr(&oam, rc->wideIcons[i].x & 0x1FF, rc->wideIcons[i].y & 0xFF, 0, GX_OAM_MODE_NORMAL, FALSE, GX_OAM_EFFECT_NONE, GX_OAM_SHAPE_32x32, GX_OAM_COLORMODE_16, rc->wideIcons[i].charName, rc->widePlttSlot + 1 + rc->wideIcons[i].palette, 0);
            NNS_G2dEntryOamManagerOam(oamMan, &oam, 1);
        }

        if (appData->graphicsMan->flyLocations != NULL && appData->context->saveData != NULL && rc->objVram.size != 0) {
            int wideOffPx = TOWN_MAP_WIDE_OFFSET_PX_FOR(appData);
            for (short i = 0; i < appData->graphicsMan->flyLocations->count; i++) {
                const TownMapAppFlyLocation *flyDest = &appData->graphicsMan->flyLocations->flyLocationsList[i];
                int qStatus = SideQuests_HasOpenQuestAtMap(appData->context->saveData, flyDest->descriptor.mapHeader);
                if (qStatus <= 0) {
                    continue;
                }
                int mx = (int)flyDest->descriptor.spriteX + TOWN_MAP_GRID_X_OFFSET + wideOffPx + 1;
                int my = (int)flyDest->descriptor.spriteY + TOWN_MAP_GRID_Y_OFFSET - 7;
                if (my < 0) {
                    my = 0;
                }
                int tileIdx = (qStatus == 2) ? 1 : 0;
                G2_SetOBJAttr(&oam, mx & 0x1FF, my & 0xFF, 1, GX_OAM_MODE_NORMAL, FALSE, GX_OAM_EFFECT_NONE, GX_OAM_SHAPE_8x8, GX_OAM_COLORMODE_16, rc->wideQuestMarkerCharName + tileIdx * (WIDE_PIP_SLOT / unit), rc->widePlttSlot, 0);
                NNS_G2dEntryOamManagerOam(oamMan, &oam, 1);
            }
        }
        return;
    }

    RouteDexCardView_Update(rc->view);
}

void TownMap_RouteCard_OnCursorMoved(TownMapAppData *appData)
{
    TownMapRouteCards *rc = appData->routeCards;

    if (rc == NULL) {
        return;
    }

    if (!BottomScreenShowsCard(appData)) {
        CardMapHeaderAtCursor(appData, rc); // drops a stale override; the card is redrawn on return
        return;
    }

    UpdateCard(appData, rc, FALSE);
}

BOOL TownMap_RouteCard_HandleInput(TownMapAppData *appData)
{
    static const TouchScreenRect sArrowRects[] = {
        [ROUTE_ARROW_PREV] = { (ARROW_WINDOW_Y - 1) * 8, (ARROW_WINDOW_Y + ARROW_WINDOW_HEIGHT + 1) * 8 - 1, (ARROW_L_WINDOW_X - 1) * 8, (ARROW_L_WINDOW_X + ARROW_WINDOW_WIDTH + 1) * 8 - 1 },
        [ROUTE_ARROW_NEXT] = { (ARROW_WINDOW_Y - 1) * 8, (ARROW_WINDOW_Y + ARROW_WINDOW_HEIGHT + 1) * 8 - 1, (ARROW_R_WINDOW_X - 1) * 8, (ARROW_R_WINDOW_X + ARROW_WINDOW_WIDTH + 1) * 8 - 1 },
        { TOUCHSCREEN_TABLE_TERMINATOR, 0, 0, 0 },
    };
    TownMapRouteCards *rc = appData->routeCards;
    int dir = 0;

    if (rc == NULL) {
        return FALSE;
    }

    if (JOY_NEW(PAD_BUTTON_L)) {
        dir = -1;
    } else if (JOY_NEW(PAD_BUTTON_R)) {
        dir = 1;
    } else if (BottomScreenShowsCard(appData)) {
        int touched = TouchScreen_CheckRectanglePressed(sArrowRects);

        if (touched == ROUTE_ARROW_PREV) {
            dir = -1;
        } else if (touched == ROUTE_ARROW_NEXT) {
            dir = 1;
        }
    }

    if (dir == 0) {
        return FALSE;
    }

    int current = rc->overrideHeader >= 0 ? rc->overrideHeader : CardMapHeaderAtCursor(appData, rc);
    int route = NextVisitedRoute(appData, rc, Cards_RouteIndex(rc, current), dir);

    if (route < 0) {
        return TRUE;
    }

    u16 mapHeader = Cards_RouteMapHeader(rc, route);
    int x = rc->routeX[route];
    int z = rc->routeZ[route];

    Sound_PlayEffect(SEQ_SE_DP_SELECT5_sseq);
    TownMap_JumpCursor(appData, x, z);

    if (MainMapMatrixData_GetMapHeaderIDAtCoords(appData->mainMapMatrixData, x, z) != mapHeader || appData->graphicsMan->hoveredBlock == NULL) {
        rc->overrideHeader = mapHeader;
        rc->overrideX = x;
        rc->overrideZ = z;
    } else {
        rc->overrideHeader = -1;
    }

    TownMap_RouteCard_OnCursorMoved(appData);
    return TRUE;
}
