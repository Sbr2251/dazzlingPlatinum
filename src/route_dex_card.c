// Route Dex card renderer. See include/route_dex_card.h.
//
// Everything is composed on the CPU into an 8bpp canvas whose values are indices into one
// 16-colour chrome palette (Platinum window colours), then uploaded as 32x32 OBJ pieces or into
// a BG Window. FILLED tiles are separate 32x32 sprites with the authentic party icon tiles and
// icon palettes (pl_poke_icon NARC, as the party/PC screens use); HOLLOW outlines and DARK
// silhouettes are derived at runtime from the same icon's opaque mask and baked into the canvas.
// Sun/moon pips are 8x8 sprites drawn above the icons.

#include "route_dex_card.h"

#include <nitro.h>
#include <stdlib.h>
#include <string.h>

#include "constants/charcode.h"
#include "constants/graphics.h"
#include "constants/narc.h"
#include "constants/species.h"
#include "constants/string.h"
#include "generated/text_banks.h"

#include "bg_window.h"
#include "char_transfer.h"
#include "font.h"
#include "graphics.h"
#include "heap.h"
#include "map_header.h"
#include "map_header_util.h"
#include "message.h"
#include "narc.h"
#include "pltt_transfer.h"
#include "pokemon_icon.h"
#include "render_oam.h"
#include "string_gf.h"
#include "text.h"

#ifdef SDK_PORT
#include "port/sim_config_prj.h"
#endif

// --- geometry -----------------------------------------------------------------------------
#define RDC_TILE        24
#define RDC_GAP         2
#define RDC_FRAME       3 // navy line + 2 px teal band
#define RDC_PAD         4
#define RDC_INSET       (RDC_FRAME + RDC_PAD)
#define RDC_HEADER_H    14 // GRID title/count row
#define RDC_ROW_TOP     18 // ROW: space above the panel for the count tab / badge
#define RDC_TAB_H       16 // ROW: tab height above the panel top
#define RDC_BADGE_W     23
#define RDC_BADGE_H     22
#define RDC_GRID_TOP    8 // GRID: badge overhang above the panel
#define RDC_GRID_RIGHT  4 // GRID: badge overhang right of the panel
#define RDC_ICON_SIZE   32
#define RDC_ICON_BYTES  (RDC_ICON_SIZE * RDC_ICON_SIZE / 2)
#define RDC_ICON_DX     (-4) // icon sprite position relative to its tile
#define RDC_ICON_DY     (-8)
#define RDC_PIECE       32
#define RDC_PIECE_BYTES (RDC_PIECE * RDC_PIECE / 2)
#define RDC_PIP_SLOT    256 // each 8x8 pip sits on its own char-name boundary (any 1D mode)
#define RDC_PIP_BYTES   (2 * RDC_PIP_SLOT) // sun, moon
#define RDC_MAX_W       256
#define RDC_MAX_H       192
#define RDC_MAX_PIECES  ((RDC_MAX_W / RDC_PIECE) * (RDC_MAX_H / RDC_PIECE))
#define RDC_NUM_PLTTS   4 // chrome + the 3 shared icon palettes
#define RDC_TEXT_W      128

// --- chrome palette indices -----------------------------------------------------------------
enum {
    RDC_COL_NONE = 0,
    RDC_COL_WHITE, // light tile fill
    RDC_COL_MINT, // panel interior
    RDC_COL_TEAL, // frame band
    RDC_COL_TEAL_DARK, // frame band corners
    RDC_COL_NAVY, // frame line, text
    RDC_COL_SLATE, // hollow outline, moon outline
    RDC_COL_GREY, // light tile border, text shadow
    RDC_COL_DARK_TILE, // dark tile fill
    RDC_COL_SILHOUETTE, // dark silhouette
    RDC_COL_SUN, // sun
    RDC_COL_YELLOW, // moon, sun highlight
    RDC_COL_BADGE, // badge fill
    RDC_COL_LIME, // badge outline and text
    RDC_COL_GOLD, // crown
    RDC_COL_GOLD_DARK, // crown shade, sun outline
};

#define RGB8(r, g, b) GX_RGB((r) >> 3, (g) >> 3, (b) >> 3)

// Platinum's standard field window frame colours (res/graphics/windows/standard_field.png)
// plus the tile/badge/pip colours in the same family.
static const u16 sChromePalette[16] = {
    RGB8(0, 197, 0),
    RGB8(255, 255, 255),
    RGB8(222, 246, 238),
    RGB8(164, 230, 222),
    RGB8(98, 156, 156),
    RGB8(49, 74, 98),
    RGB8(74, 98, 123),
    RGB8(172, 189, 197),
    RGB8(66, 82, 106),
    RGB8(24, 33, 49),
    RGB8(246, 156, 41),
    RGB8(255, 230, 115),
    RGB8(41, 49, 74),
    RGB8(189, 230, 90),
    RGB8(246, 197, 49),
    RGB8(189, 123, 24),
};

typedef struct RouteDexCardLayoutInfo {
    int cols;
    int rows;
    int w; // box, multiple of 8
    int h;
    int panelX;
    int panelY;
    int panelW;
    int panelH;
    int tilesX;
    int tilesY;
    int tabX; // ROW
    int tabY;
    int tabW;
    int countX;
    int countY;
    int titleX;
    int titleY;
    int titleMaxW;
    int badgeX;
    int badgeY;
    BOOL badge;
} RouteDexCardLayoutInfo;

typedef struct RouteDexCardPiece {
    s16 x;
    s16 y;
    u16 charName;
} RouteDexCardPiece;

typedef struct RouteDexCardIcon {
    s16 x;
    s16 y;
    u8 palette; // 0..2 icon palette
    u8 *frames; // 2 * RDC_ICON_BYTES, 1D char order
    u32 vramOffset;
    u16 charName;
} RouteDexCardIcon;

typedef struct RouteDexCardPip {
    s16 x;
    s16 y;
    u8 moon;
} RouteDexCardPip;

struct RouteDexCardView {
    RouteDexCardViewTemplate tmpl;
    BgConfig *bgConfig;
    int x;
    int y;
    int w;
    int h;
    BOOL visible;
    BOOL built;
    NNS_G2D_VRAM_TYPE vramType;
    u32 blockBytes;

    BOOL ownsVram;
    CharTransferAllocation alloc;
    u32 vramOffset;
    u32 vramSize;

    BOOL ownsPltt;
    u32 plttResourceID;
    int plttSlot;
    NNSG2dPaletteData plttData;
    u16 pltt[RDC_NUM_PLTTS * 16];

    BOOL hasWindow;
    Window window;

    int numPieces;
    RouteDexCardPiece pieces[RDC_MAX_PIECES];
    int numIcons;
    RouteDexCardIcon icons[ROUTE_DEX_MAX_SPECIES];
    int numPips;
    RouteDexCardPip pips[ROUTE_DEX_MAX_SPECIES];
    u16 pipCharName;

    u16 animTimer;
    u8 animFrame;
};

static u32 sNextPlttResourceID = 0x52440000;

// =============================================================================================
// Fake cards (SIM_ROUTE_DEX_FAKE) and fake-aware backend wrappers
// =============================================================================================

static int FakeLevel(void)
{
    const char *env = getenv("SIM_ROUTE_DEX_FAKE");

    if (env == NULL || env[0] == '\0' || env[0] == '0') {
        return 0;
    }

    return atoi(env) > 0 ? atoi(env) : 1;
}

BOOL RouteDexCard_IsFakeEnabled(void)
{
    return FakeLevel() > 0;
}

typedef struct FakeTile {
    u16 species;
    u8 state;
    u8 timeMark;
} FakeTile;

#define FT(sp, st, tm) { SPECIES_##sp, ROUTE_DEX_TILE_##st, ROUTE_DEX_TIME_##tm }

static const FakeTile sFakeRoute202[] = {
    FT(STARLY, FILLED, ANY),
    FT(BIDOOF, FILLED, ANY),
    FT(SHINX, FILLED, ANY),
    FT(KRICKETOT, FILLED, ANY),
    FT(TAILLOW, HOLLOW, ANY),
    FT(PIDOVE, HOLLOW, ANY),
    FT(GROWLITHE, HOLLOW, ANY),
    FT(PURRLOIN, HOLLOW, NIGHT),
    FT(POOCHYENA, DARK, NIGHT),
};

static const FakeTile sFakeRoute201[] = {
    FT(STARLY, FILLED, ANY),
    FT(BIDOOF, FILLED, ANY),
    FT(KRICKETOT, FILLED, ANY),
    FT(SHINX, FILLED, DAY),
};

static const FakeTile sFakeRoute203[] = {
    FT(STARLY, FILLED, ANY),
    FT(BIDOOF, FILLED, ANY),
    FT(ABRA, HOLLOW, ANY),
    FT(SHINX, FILLED, ANY),
    FT(KRICKETOT, HOLLOW, DAY),
    FT(ZUBAT, DARK, NIGHT),
    FT(MACHOP, HOLLOW, ANY),
    FT(PONYTA, DARK, ANY),
    FT(PSYDUCK, FILLED, ANY),
    FT(MAGIKARP, FILLED, ANY),
    FT(GOLDEEN, HOLLOW, ANY),
    FT(GYARADOS, DARK, ANY),
    FT(KRICKETUNE, HOLLOW, NIGHT),
    FT(HOOTHOOT, DARK, NIGHT),
};

#undef FT

static BOOL FakeCard(u16 mapHeaderID, RouteDexCard *out)
{
    const FakeTile *tiles;
    int count;
    int level = FakeLevel();

    switch (mapHeaderID) {
    case MAP_HEADER_ROUTE_201:
        tiles = sFakeRoute201;
        count = NELEMS(sFakeRoute201);
        break;
    case MAP_HEADER_ROUTE_202:
        tiles = level == 3 ? sFakeRoute203 : sFakeRoute202;
        count = level == 3 ? NELEMS(sFakeRoute203) : NELEMS(sFakeRoute202);
        break;
    case MAP_HEADER_ROUTE_203:
        tiles = sFakeRoute203;
        count = NELEMS(sFakeRoute203);
        break;
    default:
        return FALSE;
    }

    memset(out, 0, sizeof(*out));
    out->mapHeaderID = mapHeaderID;
    out->visited = TRUE;
    out->numTiles = count;

    for (int i = 0; i < count; i++) {
        out->tiles[i].species = tiles[i].species;
        out->tiles[i].state = tiles[i].state;
        out->tiles[i].timeMark = tiles[i].timeMark;

        if (level == 2 && mapHeaderID == MAP_HEADER_ROUTE_202) {
            out->tiles[i].state = ROUTE_DEX_TILE_FILLED;
        }

        if (out->tiles[i].state == ROUTE_DEX_TILE_FILLED) {
            out->numFilled++;
        }
    }

    return TRUE;
}

BOOL RouteDexCard_Get(SaveData *saveData, u16 mapHeaderID, RouteDexCard *out)
{
    if (FakeLevel() > 0 && FakeCard(mapHeaderID, out)) {
        return TRUE;
    }

    return RouteDex_FillCard(saveData, mapHeaderID, out);
}

BOOL RouteDexCard_ShouldShowOnEntry(SaveData *saveData, u16 mapHeaderID)
{
    RouteDexCard card;

    if (FakeLevel() > 0 && FakeCard(mapHeaderID, &card)) {
        return TRUE;
    }

    return RouteDex_ShouldShowOnEntry(saveData, mapHeaderID);
}

void RouteDexCard_MarkShownOnEntry(SaveData *saveData, u16 mapHeaderID)
{
    RouteDexCard card;

    if (FakeLevel() > 0 && FakeCard(mapHeaderID, &card)) {
        return;
    }

    RouteDex_MarkShownOnEntry(saveData, mapHeaderID);
}

// =============================================================================================
// Text and layout
// =============================================================================================

static void FormatCount(String *dst, const RouteDexCard *card, enum HeapID heapID)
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

static String *LoadTitle(const RouteDexCard *card, const String *title, enum HeapID heapID)
{
    String *str = String_Init(64, heapID);

    if (title != NULL) {
        String_Copy(str, title);
        return str;
    }

    MessageLoader *loader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_LOCATION_NAMES, heapID);
    MapHeader_LoadString(loader, MapHeader_GetMapLabelTextID(card->mapHeaderID), str);
    MessageLoader_Free(loader);

    return str;
}

static BOOL IsComplete(const RouteDexCard *card)
{
    return card->visited && card->numTiles > 0 && card->numFilled >= card->numTiles;
}

static int RoundUp8(int v)
{
    return (v + 7) & ~7;
}

static void CalcLayout(const RouteDexCardViewTemplate *tmpl, const RouteDexCard *card, int countW, int titleW, RouteDexCardLayoutInfo *L)
{
    int n = card->numTiles > 0 ? card->numTiles : 1;

    memset(L, 0, sizeof(*L));
    L->badge = IsComplete(card);

    if (tmpl->layout == ROUTE_DEX_CARD_LAYOUT_ROW) {
        int maxCols = tmpl->columns ? tmpl->columns : 9;

        L->rows = (n + maxCols - 1) / maxCols;
        L->cols = (n + L->rows - 1) / L->rows;
    } else {
        int cols = tmpl->columns ? tmpl->columns : 5;

        L->cols = n < cols ? n : cols;
        L->rows = (n + L->cols - 1) / L->cols;
    }

    int tilesW = L->cols * RDC_TILE + (L->cols - 1) * RDC_GAP;
    int tilesH = L->rows * RDC_TILE + (L->rows - 1) * RDC_GAP;

    if (tmpl->layout == ROUTE_DEX_CARD_LAYOUT_ROW) {
        L->panelX = 0;
        L->panelY = RDC_ROW_TOP;
        L->panelW = tilesW + 2 * RDC_INSET;
        L->panelH = tilesH + 2 * RDC_INSET;
        L->tabW = countW + 2 * (RDC_FRAME + 3);
        L->tabX = L->panelX + L->panelW - L->tabW - 4;
        L->tabY = L->panelY - RDC_TAB_H;
        L->countX = L->tabX + RDC_FRAME + 3;
        L->countY = L->tabY + RDC_FRAME - 1;
        L->badgeX = L->tabX - RDC_BADGE_W - 1;
        L->badgeY = L->panelY + 4 - RDC_BADGE_H;

        int leftmost = L->badge ? L->badgeX : L->tabX;

        if (leftmost < tmpl->rowTabMinX) {
            int shift = tmpl->rowTabMinX - leftmost;

            L->panelW += shift;
            L->tabX += shift;
            L->countX += shift;
            L->badgeX += shift;
        }

        L->w = RoundUp8(L->panelW);
    } else {
        int headerW = titleW + 8 + countW + (L->badge ? RDC_BADGE_W - RDC_GRID_RIGHT : 0);

        L->panelX = 0;
        L->panelY = RDC_GRID_TOP;
        L->panelW = tilesW + 2 * RDC_INSET;

        if (L->panelW < headerW + 2 * RDC_INSET) {
            L->panelW = headerW + 2 * RDC_INSET;
        }

        L->panelH = 2 * RDC_INSET + RDC_HEADER_H + tilesH;
        L->titleX = L->panelX + RDC_INSET;
        L->titleY = L->panelY + RDC_FRAME + 1;
        L->badgeX = L->panelX + L->panelW + RDC_GRID_RIGHT - RDC_BADGE_W;
        L->badgeY = 0;
        L->countX = (L->badge ? L->badgeX - 2 : L->panelX + L->panelW - RDC_INSET) - countW;
        L->countY = L->titleY;
        L->titleMaxW = L->countX - 6 - L->titleX;
        L->w = RoundUp8(L->panelW + RDC_GRID_RIGHT);
    }

    // ROW: tiles from the left; GRID: centred (the panel may be wider than its tiles).
    if (tmpl->layout == ROUTE_DEX_CARD_LAYOUT_ROW) {
        L->tilesX = L->panelX + RDC_INSET;
    } else {
        L->tilesX = L->panelX + (L->panelW - tilesW) / 2;
    }
    L->tilesY = L->panelY + RDC_INSET + (tmpl->layout == ROUTE_DEX_CARD_LAYOUT_GRID ? RDC_HEADER_H : 0);
    L->h = RoundUp8(L->panelY + L->panelH);
}

static void TileOrigin(const RouteDexCardLayoutInfo *L, int i, int numTiles, int *x, int *y)
{
    int row = i / L->cols;
    int col = i % L->cols;

    *x = L->tilesX + col * (RDC_TILE + RDC_GAP);
    *y = L->tilesY + row * (RDC_TILE + RDC_GAP);
    (void)numTiles;
}

static void MeasureTexts(const RouteDexCardViewTemplate *tmpl, const RouteDexCard *card, const String *title, int *countW, int *titleW)
{
    String *count = String_Init(16, tmpl->heapID);

    FormatCount(count, card, tmpl->heapID);
    *countW = Font_CalcStringWidth(FONT_SYSTEM, count, 0);
    String_Free(count);

    *titleW = 0;

    if (tmpl->layout == ROUTE_DEX_CARD_LAYOUT_GRID) {
        String *str = LoadTitle(card, title, tmpl->heapID);

        *titleW = Font_CalcStringWidth(FONT_SYSTEM, str, 0);

        if (*titleW > RDC_TEXT_W) {
            *titleW = RDC_TEXT_W;
        }

        String_Free(str);
    }
}

void RouteDexCardView_CalcSize(const RouteDexCardViewTemplate *tmpl, const RouteDexCard *card, int *width, int *height)
{
    RouteDexCardLayoutInfo L;
    int countW, titleW;

    MeasureTexts(tmpl, card, NULL, &countW, &titleW);
    CalcLayout(tmpl, card, countW, titleW, &L);
    *width = L.w;
    *height = L.h;
}

u32 RouteDexCardView_CalcObjVramSize(const RouteDexCardViewTemplate *tmpl)
{
    u32 size = ROUTE_DEX_MAX_SPECIES * RDC_ICON_BYTES + RDC_PIP_BYTES;

    if (tmpl->chrome == ROUTE_DEX_CARD_CHROME_OAM) {
        RouteDexCard card;
        RouteDexCardLayoutInfo L;

        memset(&card, 0, sizeof(card));
        card.visited = TRUE;
        card.numTiles = ROUTE_DEX_MAX_SPECIES;
        card.numFilled = ROUTE_DEX_MAX_SPECIES;
        CalcLayout(tmpl, &card, 40, RDC_TEXT_W, &L);
        size += ((L.w + RDC_PIECE - 1) / RDC_PIECE) * ((L.h + RDC_PIECE - 1) / RDC_PIECE) * RDC_PIECE_BYTES;
    }

    return size;
}

// =============================================================================================
// Canvas drawing
// =============================================================================================

typedef struct Canvas {
    u8 *px;
    int w;
    int h;
} Canvas;

static inline void Plot(Canvas *c, int x, int y, u8 col)
{
    if (x >= 0 && y >= 0 && x < c->w && y < c->h) {
        c->px[y * c->w + x] = col;
    }
}

static inline u8 Peek(const Canvas *c, int x, int y)
{
    if (x >= 0 && y >= 0 && x < c->w && y < c->h) {
        return c->px[y * c->w + x];
    }

    return 0;
}

static void FillRect(Canvas *c, int x, int y, int w, int h, u8 col)
{
    for (int j = y; j < y + h; j++) {
        for (int i = x; i < x + w; i++) {
            Plot(c, i, j, col);
        }
    }
}

// Corner cut for a rounded rectangle: how many pixels of row `d` (0 = outermost) are outside.
static int CornerCut(int d, int radius)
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

// Rounded rectangle: `ring` = colours from the outside in, then `fill` for the interior.
static void RoundedRect(Canvas *c, int x, int y, int w, int h, int radius, const u8 *ring, int ringLen, u8 fill)
{
    for (int j = 0; j < h; j++) {
        int dy = j < h - 1 - j ? j : h - 1 - j;

        for (int i = 0; i < w; i++) {
            int dx = i < w - 1 - i ? i : w - 1 - i;
            int cut = 0;

            if (dx < radius && dy < radius) {
                cut = CornerCut(dy, radius);

                if (dx < cut) {
                    continue;
                }
            }

            // distance to the (rounded) edge, in rings
            int d = dx < dy ? dx : dy;

            if (dx < radius && dy < radius) {
                int ddx = dx - CornerCut(dy, radius);
                int ddy = dy - CornerCut(dx, radius);

                d = ddx < ddy ? ddx : ddy;
            }

            u8 col = d < ringLen ? ring[d] : fill;
            Plot(c, x + i, y + j, col);
        }
    }
}

static void DrawFrame(Canvas *c, int x, int y, int w, int h)
{
    static const u8 sRing[] = { RDC_COL_NAVY, RDC_COL_TEAL, RDC_COL_TEAL };

    RoundedRect(c, x, y, w, h, 3, sRing, NELEMS(sRing), RDC_COL_MINT);

    // shaded inner corners of the teal band, as on the standard window frame
    Plot(c, x + 2, y + 2, RDC_COL_TEAL_DARK);
    Plot(c, x + w - 3, y + 2, RDC_COL_TEAL_DARK);
    Plot(c, x + 2, y + h - 3, RDC_COL_TEAL_DARK);
    Plot(c, x + w - 3, y + h - 3, RDC_COL_TEAL_DARK);
}

static void DrawTileBg(Canvas *c, int x, int y, BOOL dark)
{
    u8 ring = dark ? RDC_COL_NAVY : RDC_COL_GREY;

    RoundedRect(c, x, y, RDC_TILE, RDC_TILE, 2, &ring, 1, dark ? RDC_COL_DARK_TILE : RDC_COL_WHITE);
}

// Icon pixel (0 = transparent) from 1D 4bpp char data of a 32-pixel-wide icon.
static inline u8 IconPixel(const u8 *chars, int x, int y)
{
    int tile = (y / 8) * 4 + (x / 8);
    u8 b = chars[tile * TILE_SIZE_4BPP + (y % 8) * 4 + (x % 8) / 2];

    return (x & 1) ? (b >> 4) : (b & 0xF);
}

// HOLLOW: the icon's outer contour (opaque pixels with a transparent 4-neighbour);
// DARK: the whole opaque mask. Clipped to the tile interior.
static void DrawIconGlyph(Canvas *c, const u8 *chars, int tileX, int tileY, BOOL hollow)
{
    int ox = tileX + RDC_ICON_DX;
    int oy = tileY + RDC_ICON_DY;

    for (int y = 0; y < RDC_ICON_SIZE; y++) {
        for (int x = 0; x < RDC_ICON_SIZE; x++) {
            if (IconPixel(chars, x, y) == 0) {
                continue;
            }

            int cx = ox + x;
            int cy = oy + y;

            if (cx <= tileX || cy <= tileY || cx >= tileX + RDC_TILE - 1 || cy >= tileY + RDC_TILE - 1) {
                continue;
            }

            if (hollow) {
                BOOL edge = x == 0 || y == 0 || x == RDC_ICON_SIZE - 1 || y == RDC_ICON_SIZE - 1
                    || IconPixel(chars, x - 1, y) == 0 || IconPixel(chars, x + 1, y) == 0
                    || IconPixel(chars, x, y - 1) == 0 || IconPixel(chars, x, y + 1) == 0;

                if (edge) {
                    Plot(c, cx, cy, RDC_COL_SLATE);
                }
            } else {
                Plot(c, cx, cy, RDC_COL_SILHOUETTE);
            }
        }
    }
}

static void DrawText(Canvas *c, BgConfig *bgConfig, const String *str, int x, int y, int maxW)
{
    Window win;
    int wTiles = RDC_TEXT_W / 8;

    Window_Init(&win);
    Window_AddToTopLeftCorner(bgConfig, &win, wTiles, 2, 0, 0);

    if (win.pixels == NULL) {
        return;
    }

    Text_AddPrinterWithParamsColorAndSpacing(&win, FONT_SYSTEM, str, 0, 0, TEXT_SPEED_NO_TRANSFER, TEXT_COLOR(RDC_COL_NAVY, RDC_COL_GREY, RDC_COL_NONE), 0, 0, NULL);

    const u8 *pixels = win.pixels;

    if (maxW > RDC_TEXT_W) {
        maxW = RDC_TEXT_W;
    }

    for (int j = 0; j < 16; j++) {
        for (int i = 0; i < maxW; i++) {
            int tile = (j / 8) * wTiles + (i / 8);
            u8 b = pixels[tile * TILE_SIZE_4BPP + (j % 8) * 4 + (i % 8) / 2];
            u8 col = (i & 1) ? (b >> 4) : (b & 0xF);

            if (col != 0) {
                Plot(c, x + i, y + j, col);
            }
        }
    }

    Window_Remove(&win);
}

// 3x5 digits for the badge's "100%".
static const char *const sBadgeGlyphs[3][5] = {
    { ".#.", "##.", ".#.", ".#.", "###" }, // 1
    { "###", "#.#", "#.#", "#.#", "###" }, // 0
    { "#.#", "..#", ".#.", "#..", "#.#" }, // %
};

static const char *const sCrown[5] = {
    "#...#...#",
    "##.###.##",
    "#########",
    "#########",
    "sssssssss",
};

// Crown pentagon "100%" badge, pixel art in the chrome palette.
static void DrawBadge(Canvas *c, int bx, int by)
{
    // pentagon: apex at the top centre, shoulders at y=7, flat bottom inset by 3
    const int W = RDC_BADGE_W, H = RDC_BADGE_H;
    u8 mask[RDC_BADGE_H][RDC_BADGE_W];

    memset(mask, 0, sizeof(mask));

    for (int y = 0; y < H; y++) {
        float half;

        if (y < 7) {
            half = 1.0f + (W / 2 - 1) * (y / 7.0f);
        } else {
            half = W / 2 - 2.0f * ((y - 7) / (float)(H - 1 - 7));
        }

        for (int x = 0; x < W; x++) {
            float dx = (x + 0.5f) - W / 2.0f;

            if (dx < 0) {
                dx = -dx;
            }

            if (dx <= half) {
                mask[y][x] = 1;
            }
        }
    }

    for (int y = 0; y < H; y++) {
        for (int x = 0; x < W; x++) {
            if (!mask[y][x]) {
                continue;
            }

            BOOL edge = x == 0 || y == 0 || x == W - 1 || y == H - 1 || !mask[y][x - 1] || !mask[y][x + 1] || !mask[y - 1][x] || !mask[y + 1][x];

            Plot(c, bx + x, by + y, edge ? RDC_COL_LIME : RDC_COL_BADGE);
        }
    }

    // crown
    int crownX = bx + (W - 9) / 2;
    int crownY = by + 4;

    for (int y = 0; y < 5; y++) {
        for (int x = 0; x < 9; x++) {
            char ch = sCrown[y][x];

            if (ch == '#') {
                Plot(c, crownX + x, crownY + y, RDC_COL_GOLD);
            } else if (ch == 's') {
                Plot(c, crownX + x, crownY + y, RDC_COL_GOLD_DARK);
            }
        }
    }

    // "100%"
    static const u8 sOrder[4] = { 0, 1, 1, 2 };
    int textX = bx + (W - 15) / 2;
    int textY = by + 11;

    for (int g = 0; g < 4; g++) {
        for (int y = 0; y < 5; y++) {
            for (int x = 0; x < 3; x++) {
                if (sBadgeGlyphs[sOrder[g]][y][x] == '#') {
                    Plot(c, textX + g * 4 + x, textY + y, RDC_COL_LIME);
                }
            }
        }
    }
}

// 8x8 pips, pixel art in the chrome palette: o = dark gold rim, s = sun orange, y = yellow.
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

// [0] sun, [1] moon as 8bpp chrome-palette pixels (packed to 4bpp on upload).
static void BuildPips(u8 out[2][64])
{
    for (int p = 0; p < 2; p++) {
        for (int y = 0; y < 8; y++) {
            for (int x = 0; x < 8; x++) {
                char ch = sPipArt[p][y][x];
                u8 col = RDC_COL_NONE;

                if (ch == 'o') {
                    col = RDC_COL_GOLD_DARK;
                } else if (ch == 's') {
                    col = RDC_COL_SUN;
                } else if (ch == 'y') {
                    col = RDC_COL_YELLOW;
                }

                out[p][y * 8 + x] = col;
            }
        }
    }
}

static void Pack4bppTile(const u8 *src, int stride, u8 *dst)
{
    for (int y = 0; y < 8; y++) {
        for (int x = 0; x < 8; x += 2) {
            dst[y * 4 + x / 2] = (src[y * stride + x] & 0xF) | ((src[y * stride + x + 1] & 0xF) << 4);
        }
    }
}

// =============================================================================================
// VRAM
// =============================================================================================

static void LoadObj(RouteDexCardView *view, const void *src, u32 offset, u32 size)
{
    DC_FlushRange((void *)src, size);

    if (view->tmpl.screen == DS_SCREEN_MAIN) {
        GX_LoadOBJ(src, offset, size);
    } else {
        GXS_LoadOBJ(src, offset, size);
    }
}

static void FreeVram(RouteDexCardView *view)
{
    if (view->ownsVram) {
        CharTransfer_ClearRange(&view->alloc);
        view->ownsVram = FALSE;
    }

    view->vramOffset = 0;
    view->vramSize = 0;
}

static BOOL AllocVram(RouteDexCardView *view, u32 size)
{
    if (view->tmpl.objVramSize != 0) {
        if (size > view->tmpl.objVramSize) {
            return FALSE;
        }

        view->vramOffset = view->tmpl.objVramOffset;
        view->vramSize = view->tmpl.objVramSize;
        return TRUE;
    }

    if (view->ownsVram && view->vramSize >= size) {
        return TRUE;
    }

    FreeVram(view);

    if (!CharTransfer_AllocRange(size, TRUE, view->vramType, &view->alloc)) {
        return FALSE;
    }

    view->ownsVram = TRUE;
    view->vramOffset = view->alloc.offset;
    view->vramSize = view->alloc.size;
    return TRUE;
}

static BOOL LoadPalettes(RouteDexCardView *view, NARC *iconNarc)
{
    memcpy(view->pltt, sChromePalette, sizeof(sChromePalette));

    NNSG2dPaletteData *iconPltt;
    void *nclr = LoadMemberFromOpenNARC(iconNarc, PokeIconPalettesFileIndex(), FALSE, view->tmpl.heapID, TRUE);

    if (nclr != NULL && NNS_G2dGetUnpackedPaletteData(nclr, &iconPltt)) {
        u32 size = iconPltt->szByte < 3 * PALETTE_SIZE_BYTES ? iconPltt->szByte : 3 * PALETTE_SIZE_BYTES;
        memcpy(&view->pltt[16], iconPltt->pRawData, size);
    }

    if (nclr != NULL) {
        Heap_Free(nclr);
    }

    if (view->tmpl.objPlttSlot >= 0) {
        view->plttSlot = view->tmpl.objPlttSlot;
        DC_FlushRange(view->pltt, sizeof(view->pltt));

        if (view->tmpl.screen == DS_SCREEN_MAIN) {
            GX_LoadOBJPltt(view->pltt, PLTT_OFFSET(view->plttSlot), sizeof(view->pltt));
        } else {
            GXS_LoadOBJPltt(view->pltt, PLTT_OFFSET(view->plttSlot), sizeof(view->pltt));
        }

        return TRUE;
    }

    if (!view->ownsPltt) {
        PlttTransferTaskTemplate template;

        view->plttData.fmt = GX_TEXFMT_PLTT16;
        view->plttData.bExtendedPlt = FALSE;
        view->plttData.szByte = sizeof(view->pltt);
        view->plttData.pRawData = view->pltt;
        view->plttResourceID = sNextPlttResourceID++;

        template.data = &view->plttData;
        template.vramType = view->vramType;
        template.plttIndex = RDC_NUM_PLTTS;
        template.resourceID = view->plttResourceID;

        if (!PlttTransfer_RequestFreeSpace(&template)) {
            return FALSE;
        }

        view->ownsPltt = TRUE;
        view->plttSlot = PlttTransfer_GetPlttOffset(PlttTransfer_GetPaletteProxy(view->plttResourceID), view->vramType);
    }

    return TRUE;
}

// =============================================================================================
// Build
// =============================================================================================

static void FreeContents(RouteDexCardView *view)
{
    for (int i = 0; i < view->numIcons; i++) {
        if (view->icons[i].frames != NULL) {
            Heap_Free(view->icons[i].frames);
            view->icons[i].frames = NULL;
        }
    }

    view->numIcons = 0;
    view->numPieces = 0;
    view->numPips = 0;
    view->built = FALSE;

    if (view->hasWindow) {
        Window_ClearTilemap(&view->window);
        Bg_ScheduleTilemapTransfer(view->bgConfig, view->window.bgLayer);
        Window_Remove(&view->window);
        view->hasWindow = FALSE;
    }
}

static void PutWindow(RouteDexCardView *view)
{
    if (!view->hasWindow) {
        return;
    }

    Window_ClearTilemap(&view->window);

    int tx = view->x / 8, ty = view->y / 8;

    if (tx < 0) {
        tx = 0;
    }

    if (ty < 0) {
        ty = 0;
    }

    if (tx + view->window.width > 32) {
        tx = 32 - view->window.width;
    }

    if (ty + view->window.height > 24) {
        ty = 24 - view->window.height;
    }

    view->window.tilemapLeft = tx;
    view->window.tilemapTop = ty;

    if (view->visible) {
        Window_PutToTilemap(&view->window);
    }

    Bg_ScheduleTilemapTransfer(view->bgConfig, view->window.bgLayer);
}

static BOOL Build(RouteDexCardView *view, const RouteDexCard *card, const String *title)
{
    const RouteDexCardViewTemplate *tmpl = &view->tmpl;
    enum HeapID heapID = tmpl->heapID;
    RouteDexCardLayoutInfo L;
    int countW, titleW;
    BOOL ok = FALSE;

    MeasureTexts(tmpl, card, title, &countW, &titleW);
    CalcLayout(tmpl, card, countW, titleW, &L);

    if (L.w > RDC_MAX_W || L.h > RDC_MAX_H) {
        return FALSE;
    }

    view->w = L.w;
    view->h = L.h;

    Canvas canvas;
    canvas.w = L.w;
    canvas.h = L.h;
    canvas.px = Heap_Alloc(heapID, L.w * L.h);
    memset(canvas.px, 0, L.w * L.h);

    NARC *narc = NARC_ctor(NARC_INDEX_POKETOOL__ICONGRA__PL_POKE_ICON, heapID);

    if (!LoadPalettes(view, narc)) {
        goto cleanup;
    }

    // panel (+ tab)
    DrawFrame(&canvas, L.panelX, L.panelY, L.panelW, L.panelH);

    if (tmpl->layout == ROUTE_DEX_CARD_LAYOUT_ROW) {
        int P = L.panelY;
        int right = L.tabX + L.tabW - 1;

        // tab whose bottom frame lies on the panel's top frame, then open the joint
        DrawFrame(&canvas, L.tabX, L.tabY, L.tabW, RDC_TAB_H + RDC_FRAME);
        FillRect(&canvas, L.tabX + RDC_FRAME, P - 1, L.tabW - 2 * RDC_FRAME, RDC_FRAME + 1, RDC_COL_MINT);

        for (int j = 0; j < RDC_FRAME; j++) {
            for (int i = 0; i < RDC_FRAME; i++) {
                u8 col = (i == 0 && j == 0) ? RDC_COL_NAVY : RDC_COL_TEAL;

                Plot(&canvas, L.tabX + i, P + j, col);
                Plot(&canvas, right - i, P + j, col);
            }
        }
    }

    // tiles
    int numTiles = card->numTiles;

    if (numTiles > ROUTE_DEX_MAX_SPECIES) {
        numTiles = ROUTE_DEX_MAX_SPECIES;
    }

    for (int i = 0; i < numTiles; i++) {
        const RouteDexTile *tile = &card->tiles[i];
        int tx, ty;
        BOOL dark = !card->visited || tile->state == ROUTE_DEX_TILE_DARK;

        TileOrigin(&L, i, numTiles, &tx, &ty);
        DrawTileBg(&canvas, tx, ty, dark);
    }

    for (int i = 0; i < numTiles; i++) {
        const RouteDexTile *tile = &card->tiles[i];
        int tx, ty;

        TileOrigin(&L, i, numTiles, &tx, &ty);

        if (!card->visited) {
            continue;
        }

        if (tile->timeMark == ROUTE_DEX_TIME_DAY || tile->timeMark == ROUTE_DEX_TIME_NIGHT) {
            RouteDexCardPip *pip = &view->pips[view->numPips++];

            pip->x = tx + RDC_TILE - 9;
            pip->y = ty + 1;
            pip->moon = tile->timeMark == ROUTE_DEX_TIME_NIGHT;
        }

        void *ncgr = LoadMemberFromOpenNARC(narc, PokeIconSpriteIndex(tile->species, FALSE, 0), FALSE, heapID, TRUE);
        NNSG2dCharacterData *charData;

        if (ncgr == NULL) {
            continue;
        }

        if (NNS_G2dGetUnpackedCharacterData(ncgr, &charData) && charData->szByte >= RDC_ICON_BYTES) {
            const u8 *chars = charData->pRawData;

            if (tile->state == ROUTE_DEX_TILE_FILLED) {
                RouteDexCardIcon *icon = &view->icons[view->numIcons++];
                u32 frameBytes = charData->szByte >= 2 * RDC_ICON_BYTES ? 2 * RDC_ICON_BYTES : RDC_ICON_BYTES;

                icon->x = tx + RDC_ICON_DX;
                icon->y = ty + RDC_ICON_DY;
                icon->palette = PokeIconPaletteIndex(tile->species, 0, FALSE);
                icon->frames = Heap_Alloc(heapID, 2 * RDC_ICON_BYTES);
                memcpy(icon->frames, chars, frameBytes);

                if (frameBytes < 2 * RDC_ICON_BYTES) {
                    memcpy(icon->frames + RDC_ICON_BYTES, chars, RDC_ICON_BYTES);
                }
            } else {
                DrawIconGlyph(&canvas, chars, tx, ty, tile->state == ROUTE_DEX_TILE_HOLLOW);
            }
        }

        Heap_Free(ncgr);
    }

    // text
    String *count = String_Init(16, heapID);
    FormatCount(count, card, heapID);
    DrawText(&canvas, view->bgConfig, count, L.countX, L.countY, countW + 2);
    String_Free(count);

    if (tmpl->layout == ROUTE_DEX_CARD_LAYOUT_GRID) {
        String *str = LoadTitle(card, title, heapID);
        DrawText(&canvas, view->bgConfig, str, L.titleX, L.titleY, L.titleMaxW);
        String_Free(str);
    }

    if (L.badge) {
        DrawBadge(&canvas, L.badgeX, L.badgeY);
    }

    // pieces (OAM chrome): 32x32 blocks, skipping fully transparent ones
    u8 *pieceChars = NULL;

    if (tmpl->chrome == ROUTE_DEX_CARD_CHROME_OAM) {
        pieceChars = Heap_Alloc(heapID, RDC_MAX_PIECES * RDC_PIECE_BYTES);

        for (int py = 0; py < L.h; py += RDC_PIECE) {
            for (int px = 0; px < L.w; px += RDC_PIECE) {
                BOOL any = FALSE;

                for (int y = py; y < py + RDC_PIECE && !any; y++) {
                    for (int x = px; x < px + RDC_PIECE; x++) {
                        if (Peek(&canvas, x, y)) {
                            any = TRUE;
                            break;
                        }
                    }
                }

                if (!any) {
                    continue;
                }

                u8 block[RDC_PIECE * RDC_PIECE];

                for (int y = 0; y < RDC_PIECE; y++) {
                    for (int x = 0; x < RDC_PIECE; x++) {
                        block[y * RDC_PIECE + x] = Peek(&canvas, px + x, py + y);
                    }
                }

                u8 *dst = pieceChars + view->numPieces * RDC_PIECE_BYTES;

                for (int t = 0; t < 16; t++) {
                    Pack4bppTile(&block[(t / 4) * 8 * RDC_PIECE + (t % 4) * 8], RDC_PIECE, dst + t * TILE_SIZE_4BPP);
                }

                view->pieces[view->numPieces].x = px;
                view->pieces[view->numPieces].y = py;
                view->numPieces++;
            }
        }
    } else {
        Window_Init(&view->window);
        Window_Add(view->bgConfig, &view->window, tmpl->bgLayer, 0, 0, L.w / 8, L.h / 8, tmpl->bgPalette, tmpl->bgBaseTile);
        view->hasWindow = TRUE;

        u8 *dst = view->window.pixels;
        int wTiles = L.w / 8;

        for (int t = 0; t < wTiles * (L.h / 8); t++) {
            Pack4bppTile(&canvas.px[(t / wTiles) * 8 * L.w + (t % wTiles) * 8], L.w, dst + t * TILE_SIZE_4BPP);
        }

        Bg_LoadPalette(tmpl->bgLayer, (void *)sChromePalette, sizeof(sChromePalette), PLTT_OFFSET(tmpl->bgPalette));
        Window_LoadTiles(&view->window);
        PutWindow(view);
    }

    // VRAM: [pieces][icons][pips]
    u32 size = view->numPieces * RDC_PIECE_BYTES + view->numIcons * RDC_ICON_BYTES + RDC_PIP_BYTES;

    if (!AllocVram(view, size)) {
        if (pieceChars != NULL) {
            Heap_Free(pieceChars);
        }

        goto cleanup;
    }

    u32 offset = view->vramOffset;
    u32 unit = view->blockBytes;

    if (view->numPieces > 0) {
        LoadObj(view, pieceChars, offset, view->numPieces * RDC_PIECE_BYTES);

        for (int i = 0; i < view->numPieces; i++) {
            view->pieces[i].charName = (offset + i * RDC_PIECE_BYTES) / unit;
        }

        offset += view->numPieces * RDC_PIECE_BYTES;
    }

    if (pieceChars != NULL) {
        Heap_Free(pieceChars);
    }

    for (int i = 0; i < view->numIcons; i++) {
        view->icons[i].vramOffset = offset;
        view->icons[i].charName = offset / unit;
        LoadObj(view, view->icons[i].frames + view->animFrame * RDC_ICON_BYTES, offset, RDC_ICON_BYTES);
        offset += RDC_ICON_BYTES;
    }

    {
        u8 pips8[2][64];
        u8 pipChars[RDC_PIP_BYTES];

        memset(pipChars, 0, sizeof(pipChars));
        BuildPips(pips8);
        Pack4bppTile(pips8[0], 8, pipChars);
        Pack4bppTile(pips8[1], 8, pipChars + RDC_PIP_SLOT);
        LoadObj(view, pipChars, offset, RDC_PIP_BYTES);
        view->pipCharName = offset / unit;
    }

    view->built = TRUE;
    ok = TRUE;

cleanup:
    NARC_dtor(narc);
    Heap_Free(canvas.px);

    if (!ok) {
        FreeContents(view);
    }

    return ok;
}

// =============================================================================================
// Public API
// =============================================================================================

RouteDexCardView *RouteDexCardView_New(const RouteDexCardViewTemplate *tmpl, BgConfig *bgConfig, const RouteDexCard *card, const String *title)
{
    RouteDexCardView *view = Heap_Alloc(tmpl->heapID, sizeof(RouteDexCardView));

    memset(view, 0, sizeof(*view));
    view->tmpl = *tmpl;
    view->bgConfig = bgConfig;
    view->vramType = tmpl->screen == DS_SCREEN_MAIN ? NNS_G2D_VRAM_TYPE_2DMAIN : NNS_G2D_VRAM_TYPE_2DSUB;
    view->blockBytes = TILE_SIZE_4BPP * CharTransfer_GetBlockSize(tmpl->screen == DS_SCREEN_MAIN ? GX_GetOBJVRamModeChar() : GXS_GetOBJVRamModeChar());
    view->plttSlot = -1;

    if (!Build(view, card, title)) {
        RouteDexCardView_Free(view);
        return NULL;
    }

    return view;
}

BOOL RouteDexCardView_SetCard(RouteDexCardView *view, const RouteDexCard *card, const String *title)
{
    FreeContents(view);
    return Build(view, card, title);
}

void RouteDexCardView_SetPosition(RouteDexCardView *view, int x, int y)
{
    if (view->hasWindow) {
        x &= ~7;
        y &= ~7;
    }

    view->x = x;
    view->y = y;
    PutWindow(view);
}

void RouteDexCardView_GetPosition(const RouteDexCardView *view, int *x, int *y)
{
    *x = view->x;
    *y = view->y;
}

void RouteDexCardView_GetSize(const RouteDexCardView *view, int *width, int *height)
{
    *width = view->w;
    *height = view->h;
}

void RouteDexCardView_SetOamPriority(RouteDexCardView *view, u8 priority)
{
    view->tmpl.oamPriority = priority & 3;
}

void RouteDexCardView_SetVisible(RouteDexCardView *view, BOOL visible)
{
    if (view->visible == visible) {
        return;
    }

    view->visible = visible;
    PutWindow(view);
}

static int IconAnimPeriod(void)
{
#ifdef SDK_PORT
    if (SIM_Config_prj_DoubleStep()) {
        return 16;
    }
#endif

    return 8;
}

static BOOL EnterOam(NNSG2dOamManagerInstance *oamMan, int x, int y, int size, GXOamShape shape, int charName, int palette, int priority)
{
    GXOamAttr oam;

    if (x <= -size || y <= -size || x >= HW_LCD_WIDTH || y >= HW_LCD_HEIGHT) {
        return TRUE;
    }

    G2_SetOBJAttr(&oam, x & 0x1FF, y & 0xFF, priority, GX_OAM_MODE_NORMAL, FALSE, GX_OAM_EFFECT_NONE, shape, GX_OAM_COLORMODE_16, charName, palette, 0);
    return NNS_G2dEntryOamManagerOam(oamMan, &oam, 1);
}

void RouteDexCardView_Update(RouteDexCardView *view)
{
    if (view == NULL || !view->built) {
        return;
    }

    if (++view->animTimer >= IconAnimPeriod()) {
        view->animTimer = 0;
        view->animFrame ^= 1;

        for (int i = 0; i < view->numIcons; i++) {
            LoadObj(view, view->icons[i].frames + view->animFrame * RDC_ICON_BYTES, view->icons[i].vramOffset, RDC_ICON_BYTES);
        }
    }

    if (!view->visible) {
        return;
    }

    NNSG2dOamManagerInstance *oamMan = RenderOam_GetScreenOam(view->tmpl.screen == DS_SCREEN_MAIN ? DS_SCREEN_MAIN : DS_SCREEN_SUB);
    int prio = view->tmpl.oamPriority;

    if (oamMan == NULL) {
        return;
    }

    // front to back: pips, icons, chrome
    for (int i = 0; i < view->numPips; i++) {
        EnterOam(oamMan, view->x + view->pips[i].x, view->y + view->pips[i].y, 8, GX_OAM_SHAPE_8x8, view->pipCharName + view->pips[i].moon * (RDC_PIP_SLOT / view->blockBytes), view->plttSlot, prio);
    }

    for (int i = 0; i < view->numIcons; i++) {
        EnterOam(oamMan, view->x + view->icons[i].x, view->y + view->icons[i].y, RDC_ICON_SIZE, GX_OAM_SHAPE_32x32, view->icons[i].charName, view->plttSlot + 1 + view->icons[i].palette, prio);
    }

    for (int i = 0; i < view->numPieces; i++) {
        EnterOam(oamMan, view->x + view->pieces[i].x, view->y + view->pieces[i].y, RDC_PIECE, GX_OAM_SHAPE_32x32, view->pieces[i].charName, view->plttSlot, prio);
    }
}

void RouteDexCardView_Free(RouteDexCardView *view)
{
    if (view == NULL) {
        return;
    }

    FreeContents(view);
    FreeVram(view);

    if (view->ownsPltt) {
        PlttTransfer_ResetTask(view->plttResourceID);
        view->ownsPltt = FALSE;
    }

    Heap_Free(view);
}
