#ifndef POKEPLATINUM_ROUTE_DEX_CARD_H
#define POKEPLATINUM_ROUTE_DEX_CARD_H

// Route Dex card renderer (worker R2), shared by the field route-entry strip and the Town Map
// (worker R3). Draws a RouteDexCard (include/route_dex.h) with Platinum's 2D hardware:
//
//   chrome  = window frame, rounded tiles, HOLLOW outlines, DARK silhouettes, title, count,
//             100% badge. All of it uses ONE 16-colour palette (Platinum window colours), so it
//             can live either in OAM (32x32 sprites; used by the field strip so it can slide and sit
//             between the map-name sign and the 3D) or in a BG Window (CHROME_WINDOW).
//   icons   = FILLED tiles: the authentic party icons (pl_poke_icon NARC, same palettes as the
//             party/PC screens), 32x32 OAM, animated with the icon's 2 frames.
//   pips    = 8x8 OAM sun/moon marks in the tile's top-right corner (drawn above the icons).
//
// All sprites are entered straight into the RenderOam manager (RenderOam_GetScreenOam) by
// RouteDexCardView_Update, so any app with RenderOam + CharTransfer + PlttTransfer works: the
// field (overlay005), and apps with a SpriteSystem (SpriteSystem_Init sets those up).
// Call RouteDexCardView_Update once per frame BEFORE the app's vblank RenderOam_Transfer /
// SpriteSystem_TransferOam; a frame without Update shows no card sprites.
//
// Geometry (pixels): tile 24x24, 2 px gaps, frame 3 px, padding 4 px.
//   ROW  (entry strip): one row of tiles (wraps into balanced rows past `columns`, default 9),
//        with a count tab ("4/9") on top of the panel's right end; 9 tiles = 246 px wide.
//   GRID (Town Map):    header row (title left, count right) above `columns` tiles per row.
// The 100% badge (crown pentagon) appears when numFilled == numTiles: next to the tab (ROW)
// or over the top-right corner (GRID). A card with visited == 0 draws "???" and empty dark tiles.
// RouteDexCardView_CalcSize gives the w x h box (multiples of 8) the whole card occupies,
// including the tab/badge; positions refer to the top-left of that box.

#include <nitro.h>

#include "constants/heap.h"

#include "bg_window.h"
#include "route_dex.h"
#include "savedata.h"
#include "string_gf.h"

enum RouteDexCardLayout {
    ROUTE_DEX_CARD_LAYOUT_ROW = 0, // route-entry strip
    ROUTE_DEX_CARD_LAYOUT_GRID, // Town Map card
};

enum RouteDexCardChrome {
    ROUTE_DEX_CARD_CHROME_OAM = 0, // chrome as 32x32 sprites (moves freely, layered by oamPriority)
    ROUTE_DEX_CARD_CHROME_WINDOW, // chrome in a BG Window on bgLayer (position snapped to 8 px)
};

typedef struct RouteDexCardViewTemplate {
    u8 layout; // enum RouteDexCardLayout
    u8 columns; // GRID: tiles per row (1..9, 0 = 5). ROW: max tiles per row (0 = 9)
    u8 screen; // DS_SCREEN_MAIN or DS_SCREEN_SUB: OAM, OBJ VRAM and OBJ palettes used
    u8 oamPriority; // OBJ priority (0..3) relative to BGs, for all of the card's sprites
    u8 chrome; // enum RouteDexCardChrome
    // CHROME_WINDOW only: the module adds (and removes) the Window itself.
    u8 bgLayer; // BG_LAYER_MAIN_x / BG_LAYER_SUB_x (4bpp text layer)
    u8 bgPalette; // BG palette slot (0..15) the chrome palette is loaded into
    u16 bgBaseTile; // first char of the window; needs (w / 8) * (h / 8) chars (CalcSize)
    // OBJ char VRAM. 0/0: allocate with CharTransfer_AllocRange(atEnd = TRUE) and free on
    // Free/SetCard (needs a CharTransfer "transfer" region big enough; the field has 32 KB).
    // Otherwise a byte range of OBJ VRAM the caller reserved (e.g. CharTransfer_AllocRange with
    // atEnd = FALSE once at app init); it is reused by SetCard. RouteDexCardView_CalcObjVramSize
    // gives the worst case for a template (24 tiles).
    u32 objVramOffset;
    u32 objVramSize;
    s8 objPlttSlot; // -1: PlttTransfer_RequestFreeSpace (4 slots); else first of 4 consecutive OBJ palette slots
    u8 rowTabMinX; // ROW: the count tab (and badge) start at least this many px right of the box's
                   // left edge; the panel widens to fit (field: keeps them clear of the map-name sign)
    u8 padding[2];
    enum HeapID heapID; // heap for the view, the canvas and the icon NARC reads
} RouteDexCardViewTemplate;

typedef struct RouteDexCardView RouteDexCardView;

// Card for a map, as the UI should show it: RouteDex_FillCard, or with SIM_ROUTE_DEX_FAKE set a
// built-in fake (1: Route 202 = 4/9 mock card, Route 201 = 4/4 complete, Route 203 = 14 tiles;
// 2: as 1 but Route 202 complete; 3: as 1 but Route 202 gets the 14-tile card). FALSE if the
// map has no card.
BOOL RouteDexCard_Get(SaveData *saveData, u16 mapHeaderID, RouteDexCard *out);
// RouteDex_ShouldShowOnEntry / RouteDex_MarkShownOnEntry with the same fake override
// (fake cards always show on entry and marking is a no-op).
BOOL RouteDexCard_ShouldShowOnEntry(SaveData *saveData, u16 mapHeaderID);
void RouteDexCard_MarkShownOnEntry(SaveData *saveData, u16 mapHeaderID);
// TRUE when SIM_ROUTE_DEX_FAKE is set (headless/dev override).
BOOL RouteDexCard_IsFakeEnabled(void);

// Box size in pixels (multiples of 8) the card takes for this template and card, with the default
// title (the map's location name; a longer custom title can widen a GRID card).
void RouteDexCardView_CalcSize(const RouteDexCardViewTemplate *tmpl, const RouteDexCard *card, int *width, int *height);
// Worst-case OBJ char bytes for the template (any card up to ROUTE_DEX_MAX_SPECIES tiles).
u32 RouteDexCardView_CalcObjVramSize(const RouteDexCardViewTemplate *tmpl);

// Builds the card graphics (icons, outlines, text) and uploads them. bgConfig is used for text
// rendering (its heap) and, for CHROME_WINDOW, for the window. title: shown by GRID; NULL = the
// map's location name. The view starts hidden at (0, 0). Returns NULL if VRAM/palettes ran out.
RouteDexCardView *RouteDexCardView_New(const RouteDexCardViewTemplate *tmpl, BgConfig *bgConfig, const RouteDexCard *card, const String *title);
// Re-renders for another card (Town Map cursor move), keeping position and visibility.
// Returns FALSE (view stays empty/hidden) if the new card does not fit the VRAM range.
BOOL RouteDexCardView_SetCard(RouteDexCardView *view, const RouteDexCard *card, const String *title);
// Top-left of the card box in screen pixels; may be partly or fully off-screen (OAM chrome).
// CHROME_WINDOW snaps x and y down to multiples of 8 and keeps them on the 32x24 tilemap.
void RouteDexCardView_SetPosition(RouteDexCardView *view, int x, int y);
void RouteDexCardView_GetPosition(const RouteDexCardView *view, int *x, int *y);
void RouteDexCardView_GetSize(const RouteDexCardView *view, int *width, int *height);
void RouteDexCardView_SetVisible(RouteDexCardView *view, BOOL visible);
// Changes the OBJ priority (0..3) of all the card's sprites from the next Update.
void RouteDexCardView_SetOamPriority(RouteDexCardView *view, u8 priority);
// Once per frame: advances the icon animation and enters this frame's OAM (if visible).
void RouteDexCardView_Update(RouteDexCardView *view);
// Frees VRAM/palette ranges, the window and the view. NULL is ignored.
void RouteDexCardView_Free(RouteDexCardView *view);

#endif // POKEPLATINUM_ROUTE_DEX_CARD_H
