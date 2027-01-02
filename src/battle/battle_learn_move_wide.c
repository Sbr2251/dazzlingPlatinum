// The in-battle move learning screen for the native wide layout: the four
// known moves and the incoming one beside comparison cards, then an
// explicit review before anything is forgotten. See
// include/battle/battle_learn_move_wide.h.
//
// Why this screen exists at all: the classic choice lives in the sub-engine
// BattleParty app, and BattleSystem_EnterSubMenu asks the wide compositor
// for the side-by-side MENU scene because that is the only scene that shows
// the bottom screen next to the battle. No scene value fixes that --
// MENU_SINGLE would show the battle with the choice missing -- so in wide
// mode Task_ForgetMove runs this main-engine screen on the 342 px canvas
// while the scene stays BATTLE. The battle's graphics are taken over the way
// the post-capture Pokedex entry takes them over, with one difference that
// matters: a capture ends the battle and this screen usually doesn't, so
// restore brings back the 3D stage, the healthboxes and the exact BG
// palette it found, and it has to survive several learns in one battle.
//
// The art is Platinum's own, loaded by reference at runtime. The header,
// striped field, move buttons, contest pentagon, appeal hearts and the
// confirm and cancel buttons are tile rects from PL_B_PLIST_GRA's
// learn-move and confirm tilemaps; the buttons keep their caps and gloss and
// lose repeated middle columns, because two original 16-tile columns fill
// 256 px on their own and would leave no room for the cards. The cards are
// pixel-drawn in a palette assembled from that same archive, as the battle
// HUD draws its buttons, since the original panel's tile borders eat most
// of a card this size. The Pokemon icon, type and category badges, contest
// dots and keypad cursor are the original sprites on the main engine. No
// asset is imported, and classic mode never reaches any of this.

#include "battle/battle_learn_move_wide.h"

#include <nitro.h>
#include <string.h>

#include "constants/charcode.h"
#include "constants/contests.h"
#include "constants/heap.h"
#include "constants/moves.h"
#include "constants/narc.h"
#include "constants/sound.h"
#include "generated/pokemon_types.h"

#include "applications/party_menu/main.h"
#include "battle/battle_gen5_dialogue.h"
#include "battle/battle_hud.h"
#include "battle/battle_main.h"
#include "battle/battle_stage.h"
#include "battle/battle_system.h"
#include "battle/battle_textbox.h"
#include "port/sim_wide.h"

#include "bg_window.h"
#include "font.h"
#include "graphics.h"
#include "gx_layers.h"
#include "heap.h"
#include "item.h"
#include "message.h"
#include "move_table.h"
#include "narc.h"
#include "palette.h"
#include "party.h"
#include "pokemon.h"
#include "pokemon_icon.h"
#include "sound_playback.h"
#include "sprite.h"
#include "sprite_system.h"
#include "string_gf.h"
#include "string_template.h"
#include "sys_task_manager.h"
#include "system.h"
#include "text.h"
#include "type_icon.h"
#include "unk_0201567C.h"
#include "unk_0208C098.h"
#include "unk_02094EDC.h"

#include "res/text/bank/battle_party.h"

// PL_B_PLIST_GRA members, as battle_party.c loads them: the learn-move and
// confirm tilemaps come in back/front pairs, then the shared tiles and
// palette and the contest-dot sprite.
#define PLIST_LEARN_BACK         10
#define PLIST_LEARN_FRONT        11
#define PLIST_LEARN_CONTEST_BACK 12
#define PLIST_CONFIRM_BACK       14
#define PLIST_CONFIRM_FRONT      15
#define PLIST_TILES              22
#define PLIST_PALETTE            23
#define PLIST_CONTEST_ANIM       24
#define PLIST_CONTEST_CELL       25
#define PLIST_CONTEST_CHAR       26
#define PLIST_CONTEST_PLTT       27
#define PLIST_TILEMAP_W          32

// BG palette slots. The tilemaps use 6, 8, 10, 11 and 12, the button text
// uses 9 and the font palette takes 13, exactly as in the classic app, so
// the cards and the prompt strip take slots nothing else references.
#define PAL_CARD        0
#define PAL_STRIP       1
#define PAL_BUTTON_TEXT 9
#define PAL_FONT        13

// Card palette indices: Platinum's confirm-panel palette (slot 8) with its
// unused purples replaced by the move buttons' greens and reds, so the
// appeal hearts blitted from the same tiles keep their own colours.
#define CARD_TEXT       1
#define CARD_SHADOW     2
#define CARD_CREAM      3
#define CARD_PALE       4
#define CARD_GOLD       6
#define CARD_DARK_GOLD  7
#define CARD_GREEN      9
#define CARD_GREEN_DARK 10
#define CARD_RED        11
#define CARD_RED_DARK   12
#define CARD_WHITE      15

// The opaque Gen 5 message strip's colours (battle_textbox.c), so the
// prompt reads as the battle's own strip in every wide mode.
static const u16 sStripPalette[16] = {
    GX_RGB(0, 0, 0),
    GX_RGB(31, 31, 31), // 1: text
    GX_RGB(9, 12, 11), // 2: text shadow
    GX_RGB(31, 10, 8),
    GX_RGB(10, 2, 2),
    GX_RGB(8, 18, 31),
    GX_RGB(1, 5, 12),
    GX_RGB(10, 26, 10),
    GX_RGB(2, 8, 2),
    GX_RGB(30, 26, 26),
    GX_RGB(8, 6, 6),
    GX_RGB(31, 31, 31),
    GX_RGB(8, 4, 6),
    GX_RGB(27, 27, 27),
    GX_RGB(10, 14, 13), // 14: the strip's edge line
    GX_RGB(2, 6, 5), // 15: the strip's fill
};

typedef struct WideRect {
    s16 x, y, w, h;
} WideRect;

// One layout table drives both the drawing and the touch hit test, so the
// bounds a click lands in can't drift from the art. Coordinates are pixels
// on the 342x192 canvas: the purple header (0..23), the field, then the
// prompt strip (168..191). Buttons keep the original tile grid; the cards
// sit in the width the narrower buttons freed.
static const WideRect sMoveButtons[5] = {
    { 0, 40, 80, 40 },
    { 80, 40, 80, 40 },
    { 0, 80, 80, 40 },
    { 80, 80, 80, 40 },
    { 80, 120, 80, 40 },
};
static const WideRect sSelectCards[2] = {
    { 162, 25, 178, 70 },
    { 162, 97, 178, 70 },
};
static const WideRect sContestChip = { 186, 4, 68, 16 }; // in the header, where the classic contest button sits
static const WideRect sHintA = { 218, 168, 62, 24 };
static const WideRect sHintB = { 284, 168, 58, 24 };

static const WideRect sReviewCards[2] = {
    { 3, 25, 166, 110 },
    { 173, 25, 166, 110 },
};
static const WideRect sReviewSingleCard = { 80, 25, 182, 110 };
static const WideRect sReviewContest = { 4, 146, 76, 20 };
static const WideRect sReviewConfirm = { 88, 144, 160, 24 };
static const WideRect sReviewBack = { 256, 144, 80, 24 };

#define MAX_WINDOWS  16
#define TYPE_SPRITES 9 // the Pokemon's two types, five move badges, two card badges

typedef struct WideMove {
    u16 move;
    u8 type;
    u8 moveClass;
    u8 contestType;
    u16 currentPP;
    u16 maxPP;
    u16 power;
    u16 accuracy;
} WideMove;

struct BattleLearnMoveWide {
    BattleSystem *battleSys;
    Pokemon *mon;
    int battler;
    int partySlot;
    u16 moveToLearn;
    WideMove moves[5];

    u8 screen;
    u8 focus;
    u8 selectedMoveSlot;
    u8 comparisonMoveSlot;
    BOOL contest;
    BOOL contestUnlocked;
    BOOL hmBlocked;
    BOOL done;
    int result;
    int inputDelay;

    MessageLoader *messageLoader;
    StringTemplate *stringTemplate;
    void *tilemapBuffers[5];
    u16 *tilemaps[5];
    void *charBuffer;
    NNSG2dCharacterData *charData;

    Window windows[MAX_WINDOWS];
    int numWindows;
    int nextTile;

    SpriteManager *spriteManager;
    ManagedSprite *iconSprite;
    ManagedSprite *heldSprites[2];
    ManagedSprite *typeSprites[TYPE_SPRITES];
    ManagedSprite *categorySprites[2];
    ManagedSprite *contestSprites[5];
    ManagedSprite *cursorSprites[4];
    s16 loadedTypes[TYPE_SPRITES];
    s16 loadedClasses[2];

    u16 savedBgPalette[256];
    u16 savedBgPaletteMask;
    GXOBJVRamModeChar savedObjMapping;
    u16 savedObjPalette[16 * 16];
    u16 savedObjPaletteMask;
};

enum TilemapIndex {
    MAP_LEARN_BACK = 0,
    MAP_LEARN_FRONT,
    MAP_LEARN_CONTEST_BACK,
    MAP_CONFIRM_BACK,
    MAP_CONFIRM_FRONT,
};

// Sprite resource IDs, clear of the battle's (20000s), the subscreen's and
// the classic party app's (45063..45080), since the transfer tasks are
// global and this screen keeps the subscreen alive underneath it.
#define RES_ICON_CHAR     45100
#define RES_ICON_PLTT     45101
#define RES_ICON_CELL     45102
#define RES_TYPE_PLTT     45103
#define RES_TYPE_CELL     45104
#define RES_TYPE_CHAR     45110 // + TYPE_SPRITES
#define RES_CATEGORY_CHAR 45120 // + 2
#define RES_CURSOR_CHAR   45130
#define RES_CURSOR_PLTT   45131
#define RES_CURSOR_CELL   45132
#define RES_CONTEST_CHAR  45133
#define RES_CONTEST_PLTT  45134
#define RES_CONTEST_CELL  45135
#define RES_HELD_CHAR     45136
#define RES_HELD_PLTT     45137
#define RES_HELD_CELL     45138

static BattleLearnMoveWide *sActive;

static void DrawScreen(BattleLearnMoveWide *screen);
static void RestoreBattle(BattleLearnMoveWide *screen);

// ---------------------------------------------------------------- text

static String *Text_String(BattleLearnMoveWide *screen, u32 id)
{
    return MessageLoader_GetNewString(screen->messageLoader, id);
}

static void Text_Print(Window *window, enum Font font, const String *string, int x, int y, TextColor color)
{
    if (x < 0) {
        x = 0;
    }
    if (y < 0) {
        y = 0;
    }
    Text_AddPrinterWithParamsAndColor(window, font, string, (u32)x, (u32)y, TEXT_SPEED_NO_TRANSFER, color, NULL);
}

static int Text_PrintMsg(BattleLearnMoveWide *screen, Window *window, enum Font font, u32 id, int x, int y, TextColor color)
{
    String *string = Text_String(screen, id);
    int width = Font_CalcStringWidth(font, string, 0);

    Text_Print(window, font, string, x, y, color);
    String_Free(string);
    return width;
}

static int Text_MsgWidth(BattleLearnMoveWide *screen, enum Font font, u32 id)
{
    String *string = Text_String(screen, id);
    int width = Font_CalcStringWidth(font, string, 0);

    String_Free(string);
    return width;
}

static void Text_PrintCentered(Window *window, enum Font font, const String *string, int x, int w, int y, TextColor color)
{
    int width = Font_CalcStringWidth(font, string, 0);

    Text_Print(window, font, string, x + (w - width) / 2, y, color);
}

static int Text_PrintNumber(Window *window, int value, int x, int y, TextColor color)
{
    String *string = String_Init(8, HEAP_ID_BATTLE);
    int width;

    String_FormatInt(string, value, 3, PADDING_MODE_NONE, CHARSET_MODE_EN);
    width = Font_CalcStringWidth(FONT_SYSTEM, string, 0);
    Text_Print(window, FONT_SYSTEM, string, x, y, color);
    String_Free(string);
    return width;
}

static String *Text_MoveName(BattleLearnMoveWide *screen, u16 move)
{
    String *format = Text_String(screen, BattleParty_Text_Move1Name);
    String *out = String_Init(24, HEAP_ID_BATTLE);

    StringTemplate_SetMoveName(screen->stringTemplate, 0, move);
    StringTemplate_Format(screen->stringTemplate, out, format);
    String_Free(format);
    return out;
}

// Move descriptions arrive pre-wrapped for the classic 15-tile window, five
// narrow lines that no card here can hold. This reflows the same text to
// the card's width: words are the runs between spaces and line breaks, and
// control sequences are skipped rather than printed.
#define WRAP_MAX_LINES  6
#define WRAP_LINE_CHARS 64

static int Text_Wrap(const String *string, enum Font font, int maxWidth, charcode_t lines[WRAP_MAX_LINES][WRAP_LINE_CHARS])
{
    const charcode_t *data = String_GetData(string);
    u32 length = String_Length(string);
    charcode_t spaceBuf[2] = { CHAR_SPACE, CHAR_EOS };
    int spaceWidth = Font_CalcCharArrayWidth(font, spaceBuf, 0);
    int numLines = 0;
    int lineWidth = 0;
    int lineChars = 0;
    u32 i = 0;

    memset(lines, 0, sizeof(charcode_t) * WRAP_MAX_LINES * WRAP_LINE_CHARS);

    while (i < length && data[i] != CHAR_EOS && numLines < WRAP_MAX_LINES) {
        charcode_t word[WRAP_LINE_CHARS];
        int wordChars = 0;
        int wordWidth;

        while (i < length && (data[i] == CHAR_SPACE || data[i] == CHAR_CR || data[i] == CHAR_WIDE_SPACE)) {
            i++;
        }
        while (i < length && data[i] != CHAR_EOS && data[i] != CHAR_SPACE && data[i] != CHAR_CR && data[i] != CHAR_WIDE_SPACE) {
            charcode_t c = data[i];

            if (c == CHAR_FORMAT_ARG) {
                i += (i + 2 < length) ? 3 + data[i + 2] : 1;
                continue;
            }
            if (c == CHAR_PLACEHOLDER_BEGIN) {
                i += 2;
                continue;
            }
            if (c >= CHAR_CONTROL_SCREEN_INDICATOR) {
                i++;
                continue;
            }
            if (wordChars < WRAP_LINE_CHARS - 1) {
                word[wordChars++] = c;
            }
            i++;
        }
        if (wordChars == 0) {
            continue;
        }
        word[wordChars] = CHAR_EOS;
        wordWidth = Font_CalcCharArrayWidth(font, word, 0);

        if (lineChars > 0 && lineWidth + spaceWidth + wordWidth > maxWidth) {
            lines[numLines][lineChars] = CHAR_EOS;
            numLines++;
            lineChars = 0;
            lineWidth = 0;
            if (numLines >= WRAP_MAX_LINES) {
                break;
            }
        }
        if (lineChars > 0 && lineChars < WRAP_LINE_CHARS - 1) {
            lines[numLines][lineChars++] = CHAR_SPACE;
            lineWidth += spaceWidth;
        }
        for (int j = 0; j < wordChars && lineChars < WRAP_LINE_CHARS - 1; j++) {
            lines[numLines][lineChars++] = word[j];
        }
        lineWidth += wordWidth;
    }
    if (lineChars > 0 && numLines < WRAP_MAX_LINES) {
        lines[numLines][lineChars] = CHAR_EOS;
        numLines++;
    }
    return numLines;
}

// Prints wrapped text, at most maxLines of it. Text that doesn't fit ends
// with Platinum's ellipsis glyph on a whole word, rather than running into
// the card's frame: the select cards show three lines this way and the
// review cards, which have the height for five, show every description
// whole. Spacing tightens only as the line count needs it.
static void Text_PrintWrapped(Window *window, const String *string, int x, int y, int w, int maxLines, TextColor color)
{
    charcode_t lines[WRAP_MAX_LINES][WRAP_LINE_CHARS];
    int numLines = Text_Wrap(string, FONT_SYSTEM, w, lines);
    BOOL truncated = numLines > maxLines;
    int spacing;

    if (truncated) {
        numLines = maxLines;
    }
    spacing = numLines >= 5 ? 10 : (numLines == 4 || maxLines == 2) ? 11
                                                                    : 12;

    if (truncated && numLines > 0) {
        charcode_t *line = lines[numLines - 1];
        charcode_t ellipsis[2] = { CHAR_ELLIPSIS, CHAR_EOS };
        int ellipsisWidth = Font_CalcCharArrayWidth(FONT_SYSTEM, ellipsis, 0);
        int length = 0;

        while (line[length] != CHAR_EOS) {
            length++;
        }
        // Drop whole words until the ellipsis fits inside the card.
        while (length > 0 && Font_CalcCharArrayWidth(FONT_SYSTEM, line, 0) + ellipsisWidth > w) {
            while (length > 0 && line[length - 1] != CHAR_SPACE) {
                line[--length] = CHAR_EOS;
            }
            while (length > 0 && line[length - 1] == CHAR_SPACE) {
                line[--length] = CHAR_EOS;
            }
        }
        if (length < WRAP_LINE_CHARS - 1) {
            line[length++] = CHAR_ELLIPSIS;
            line[length] = CHAR_EOS;
        }
    }
    for (int i = 0; i < numLines; i++) {
        String *line = String_Init(WRAP_LINE_CHARS, HEAP_ID_BATTLE);

        String_CopyChars(line, lines[i]);
        Text_Print(window, FONT_SYSTEM, line, x, y + i * spacing, color);
        String_Free(line);
    }
}

// ---------------------------------------------------------------- windows

// Windows are rebuilt for each screen from tile 1, in non-overlapping tile
// regions that stay inside the layer's 1024 chars (select uses 1012).
static Window *AddWindow(BattleLearnMoveWide *screen, int tileX, int tileY, int tileW, int tileH, int palette)
{
    Window *window;

    if (screen->numWindows >= MAX_WINDOWS) {
        return NULL;
    }
    window = &screen->windows[screen->numWindows++];
    Window_Add(BattleSystem_GetBgConfig(screen->battleSys), window, BG_LAYER_MAIN_1, (u8)tileX, (u8)tileY, (u8)tileW, (u8)tileH, (u8)palette, (u16)screen->nextTile);
    screen->nextTile += tileW * tileH;
    Window_FillTilemap(window, 0);
    Window_PutToTilemap(window);
    return window;
}

static void ClearWindows(BattleLearnMoveWide *screen)
{
    for (int i = 0; i < screen->numWindows; i++) {
        if (screen->windows[i].pixels != NULL) {
            Window_Remove(&screen->windows[i]);
        }
    }
    screen->numWindows = 0;
    screen->nextTile = 1; // tile 0 stays transparent
}

static void FillRect(Window *window, int color, int x, int y, int w, int h)
{
    if (w <= 0 || h <= 0) {
        return;
    }
    Window_FillRectWithColor(window, (u8)color, (u16)x, (u16)y, (u16)w, (u16)h);
}

// ---------------------------------------------------------------- tile art

static u16 TileAt(BattleLearnMoveWide *screen, int map, int x, int y)
{
    return screen->tilemaps[map][y * PLIST_TILEMAP_W + x];
}

static void PutTiles(BattleLearnMoveWide *screen, const u16 *tiles, int dx, int dy, int dw, int dh)
{
    Bg_LoadToTilemapRect(BattleSystem_GetBgConfig(screen->battleSys), BG_LAYER_MAIN_2, tiles, (u8)dx, (u8)dy, (u8)dw, (u8)dh);
}

// A tile rect from an original tilemap, resized the way the art allows: the
// two cap columns at each end are kept and the middle repeats, while the
// caller names the source rows it wants (dropping body rows shortens a
// button without touching its gloss or its bottom shade).
static void BlitTiles(BattleLearnMoveWide *screen, int map, int sx, int sy, int sw, int dx, int dy, int dw, const s8 *rows, int numRows, int palette)
{
    u16 tiles[64 * 8];

    for (int y = 0; y < numRows; y++) {
        for (int x = 0; x < dw; x++) {
            int col;

            if (x < 2) {
                col = x;
            } else if (x >= dw - 2) {
                col = sw - (dw - x);
            } else {
                col = 2;
            }
            tiles[y * dw + x] = TileAt(screen, map, sx + col, sy + rows[y]);
            if (palette >= 0) {
                tiles[y * dw + x] = (u16)((tiles[y * dw + x] & 0x0FFF) | (palette << 12));
            }
        }
    }
    PutTiles(screen, tiles, dx, dy, dw, numRows);
}

static void BlitExact(BattleLearnMoveWide *screen, int map, int sx, int sy, int dx, int dy, int w, int h)
{
    u16 tiles[64];

    for (int y = 0; y < h; y++) {
        for (int x = 0; x < w; x++) {
            tiles[y * w + x] = TileAt(screen, map, sx + x, sy + y);
        }
    }
    PutTiles(screen, tiles, dx, dy, w, h);
}

static void DrawField(BattleLearnMoveWide *screen)
{
    static const s8 sHeaderRows[3] = { 0, 1, 5 };
    u16 row[SIM_WIDE_2D_TILE_COLS];

    for (int y = 0; y < 24; y++) {
        int sourceY;

        if (y < 3) {
            sourceY = sHeaderRows[y];
        } else if (y < 18) {
            sourceY = 6;
        } else if (y == 18) {
            sourceY = 18;
        } else {
            sourceY = 19;
        }
        for (int x = 0; x < SIM_WIDE_2D_TILE_COLS; x++) {
            row[x] = TileAt(screen, MAP_LEARN_BACK, 0, sourceY);
        }
        PutTiles(screen, row, 0, y, SIM_WIDE_2D_TILE_COLS, 1);
    }
}

// The appeal hearts are tiles, not sprites, and they carry their own striped
// background, so a row of them reads as the original contest band. They're
// blitted into the card window pixel by pixel because the card lives on a
// different BG layer from the shared tileset.
static void DrawHeart(BattleLearnMoveWide *screen, Window *window, int x, int y, BOOL filled)
{
    static const u16 sFilled[4] = { 320, 321, 352, 353 };
    static const u16 sEmpty[4] = { 293, 294, 325, 326 };
    const u16 *tileIds = filled ? sFilled : sEmpty;
    const u8 *tiles = screen->charData->pRawData;

    for (int t = 0; t < 4; t++) {
        const u8 *tile = tiles + tileIds[t] * 32;
        int originX = x + (t % 2) * 8;
        int originY = y + (t / 2) * 8;

        for (int py = 0; py < 8; py++) {
            int runStart = 0;
            int runColor = -1;

            for (int px = 0; px <= 8; px++) {
                int color = -1;

                if (px < 8) {
                    u8 byte = tile[py * 4 + px / 2];
                    color = (px & 1) ? byte >> 4 : byte & 0x0F;
                }
                if (color != runColor) {
                    if (runColor > 0) {
                        FillRect(window, runColor, originX + runStart, originY + py, px - runStart, 1);
                    }
                    runStart = px;
                    runColor = color;
                }
            }
        }
    }
}

// ---------------------------------------------------------------- sprites

static ManagedSprite *NewSprite(BattleLearnMoveWide *screen, u32 charID, u32 plttID, u32 cellID, int priority)
{
    SpriteTemplate template;

    memset(&template, 0, sizeof(template));
    template.x = 0;
    template.y = 0;
    template.z = 0;
    template.animIdx = 0;
    template.priority = priority;
    template.plttIdx = 0;
    template.vramType = NNS_G2D_VRAM_TYPE_2DMAIN;
    template.resources[SPRITE_RESOURCE_CHAR] = charID;
    template.resources[SPRITE_RESOURCE_PLTT] = plttID;
    template.resources[SPRITE_RESOURCE_CELL] = cellID;
    template.resources[SPRITE_RESOURCE_ANIM] = cellID;
    template.resources[4] = 0xFFFFFFFF;
    template.resources[5] = 0xFFFFFFFF;
    template.bgPriority = 0;
    template.vramTransfer = FALSE;

    ManagedSprite *sprite = SpriteSystem_NewSprite(BattleSystem_GetSpriteSystem(screen->battleSys), screen->spriteManager, &template);

    ManagedSprite_SetDrawFlag(sprite, FALSE);
    return sprite;
}

static void LoadSprites(BattleLearnMoveWide *screen)
{
    SpriteSystem *spriteSys = BattleSystem_GetSpriteSystem(screen->battleSys);
    PaletteData *paletteData = BattleSystem_GetPaletteData(screen->battleSys);
    SpriteResourceCapacities capacities = { .asArray[SPRITE_RESOURCE_CHAR] = 18, .asArray[SPRITE_RESOURCE_PLTT] = 6, .asArray[SPRITE_RESOURCE_CELL] = 6, .asArray[SPRITE_RESOURCE_ANIM] = 6, .asArray[SPRITE_RESOURCE_MULTI_CELL] = 0, .asArray[SPRITE_RESOURCE_MULTI_ANIM] = 0 };
    NARC *narc;

    screen->spriteManager = SpriteManager_New(spriteSys);
    SpriteSystem_InitSprites(spriteSys, screen->spriteManager, 32);
    SpriteSystem_InitManagerWithCapacities(spriteSys, screen->spriteManager, &capacities);

    // The Pokemon's party icon, with the 32K cells and animation. The 64K
    // pair the level-up icon uses won't do here: libntr keeps the OBJ char
    // mapping mode globally and every sprite asset load rewrites it, so the
    // 32K badges and cursor loaded after a 64K icon left it drawn with the
    // wrong mapping -- clipped, with its second frame ghosting below. The
    // battle arcade loads main-engine icons from the 32K pair this way.
    narc = NARC_ctor(NARC_INDEX_POKETOOL__ICONGRA__PL_POKE_ICON, HEAP_ID_BATTLE);
    SpriteSystem_LoadPaletteBufferFromOpenNarc(paletteData, PLTTBUF_MAIN_OBJ, spriteSys, screen->spriteManager, narc, PokeIconPalettesFileIndex(), FALSE, 3, NNS_G2D_VRAM_TYPE_2DMAIN, RES_ICON_PLTT);
    SpriteSystem_LoadCellResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, PokeIcon32KCellsFileIndex(), FALSE, RES_ICON_CELL);
    SpriteSystem_LoadAnimResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, PokeIcon32KAnimationFileIndex(), FALSE, RES_ICON_CELL);
    SpriteSystem_LoadCharResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, Pokemon_IconSpriteIndex(screen->mon), FALSE, NNS_G2D_VRAM_TYPE_2DMAIN, RES_ICON_CHAR);
    NARC_dtor(narc);
    screen->iconSprite = NewSprite(screen, RES_ICON_CHAR, RES_ICON_PLTT, RES_ICON_CELL, 1);
    Sprite_SetExplicitPaletteOffsetAutoAdjust(screen->iconSprite->sprite, Pokemon_IconPaletteIndex(screen->mon));

    TypeIcon_LoadPltt(paletteData, PLTTBUF_MAIN_OBJ, spriteSys, screen->spriteManager, NNS_G2D_VRAM_TYPE_2DMAIN, RES_TYPE_PLTT);
    TypeIcon_LoadAnim(spriteSys, screen->spriteManager, RES_TYPE_CELL, RES_TYPE_CELL);
    for (int i = 0; i < TYPE_SPRITES; i++) {
        TypeIcon_LoadChar(spriteSys, screen->spriteManager, NNS_G2D_VRAM_TYPE_2DMAIN, TYPE_NORMAL, RES_TYPE_CHAR + i);
        screen->typeSprites[i] = NewSprite(screen, RES_TYPE_CHAR + i, RES_TYPE_PLTT, RES_TYPE_CELL, 0);
        screen->loadedTypes[i] = -1;
    }
    for (int i = 0; i < 2; i++) {
        CategoryIcon_LoadChar(spriteSys, screen->spriteManager, NNS_G2D_VRAM_TYPE_2DMAIN, CLASS_PHYSICAL, RES_CATEGORY_CHAR + i);
        screen->categorySprites[i] = NewSprite(screen, RES_CATEGORY_CHAR + i, RES_TYPE_PLTT, RES_TYPE_CELL, 0);
        screen->loadedClasses[i] = -1;
    }

    // Platinum's keypad cursor (cursor_renderer.c loads the same members for
    // the sub screen; this screen needs them on the main engine).
    narc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);
    SpriteSystem_LoadPaletteBufferFromOpenNarc(paletteData, PLTTBUF_MAIN_OBJ, spriteSys, screen->spriteManager, narc, 80, FALSE, 1, NNS_G2D_VRAM_TYPE_2DMAIN, RES_CURSOR_PLTT);
    SpriteSystem_LoadCharResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, 250, TRUE, NNS_G2D_VRAM_TYPE_2DMAIN, RES_CURSOR_CHAR);
    SpriteSystem_LoadCellResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, 251, TRUE, RES_CURSOR_CELL);
    SpriteSystem_LoadAnimResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, 252, TRUE, RES_CURSOR_CELL);
    NARC_dtor(narc);
    for (int i = 0; i < 4; i++) {
        screen->cursorSprites[i] = NewSprite(screen, RES_CURSOR_CHAR, RES_CURSOR_PLTT, RES_CURSOR_CELL, 0);
        ManagedSprite_SetAnim(screen->cursorSprites[i], i);
    }

    SpriteSystem_LoadPaletteBuffer(paletteData, PLTTBUF_MAIN_OBJ, spriteSys, screen->spriteManager, NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA, PLIST_CONTEST_PLTT, FALSE, 1, NNS_G2D_VRAM_TYPE_2DMAIN, RES_CONTEST_PLTT);
    SpriteSystem_LoadCellResObj(spriteSys, screen->spriteManager, NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA, PLIST_CONTEST_CELL, FALSE, RES_CONTEST_CELL);
    SpriteSystem_LoadAnimResObj(spriteSys, screen->spriteManager, NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA, PLIST_CONTEST_ANIM, FALSE, RES_CONTEST_CELL);
    SpriteSystem_LoadCharResObj(spriteSys, screen->spriteManager, NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA, PLIST_CONTEST_CHAR, FALSE, NNS_G2D_VRAM_TYPE_2DMAIN, RES_CONTEST_CHAR);
    for (int i = 0; i < 5; i++) {
        screen->contestSprites[i] = NewSprite(screen, RES_CONTEST_CHAR, RES_CONTEST_PLTT, RES_CONTEST_CELL, 0);
    }

    narc = NARC_ctor(NARC_INDEX_GRAPHIC__PL_PLIST_GRA, HEAP_ID_BATTLE);
    SpriteSystem_LoadPaletteBufferFromOpenNarc(paletteData, PLTTBUF_MAIN_OBJ, spriteSys, screen->spriteManager, narc, sub_02081934(), FALSE, 1, NNS_G2D_VRAM_TYPE_2DMAIN, RES_HELD_PLTT);
    SpriteSystem_LoadCellResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, sub_02081938(), FALSE, RES_HELD_CELL);
    SpriteSystem_LoadAnimResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, sub_0208193C(), FALSE, RES_HELD_CELL);
    SpriteSystem_LoadCharResObjFromOpenNarc(spriteSys, screen->spriteManager, narc, sub_02081930(), FALSE, NNS_G2D_VRAM_TYPE_2DMAIN, RES_HELD_CHAR);
    NARC_dtor(narc);
    for (int i = 0; i < 2; i++) {
        screen->heldSprites[i] = NewSprite(screen, RES_HELD_CHAR, RES_HELD_PLTT, RES_HELD_CELL, 0);
    }
}

static void FreeSprites(BattleLearnMoveWide *screen)
{
    ManagedSprite **all[] = { &screen->iconSprite, screen->heldSprites, screen->typeSprites, screen->categorySprites, screen->contestSprites, screen->cursorSprites };
    static const int sCounts[] = { 1, 2, TYPE_SPRITES, 2, 5, 4 };

    if (screen->spriteManager == NULL) {
        return;
    }
    for (int g = 0; g < 6; g++) {
        for (int i = 0; i < sCounts[g]; i++) {
            if (all[g][i] != NULL) {
                Sprite_DeleteAndFreeResources(all[g][i]);
                all[g][i] = NULL;
            }
        }
    }
    SpriteSystem_FreeResourcesAndManager(BattleSystem_GetSpriteSystem(screen->battleSys), screen->spriteManager);
    screen->spriteManager = NULL;
}

static void HideSprites(BattleLearnMoveWide *screen)
{
    ManagedSprite **all[] = { screen->typeSprites, screen->categorySprites, screen->contestSprites, screen->cursorSprites };
    static const int sCounts[] = { TYPE_SPRITES, 2, 5, 4 };

    for (int g = 0; g < 4; g++) {
        for (int i = 0; i < sCounts[g]; i++) {
            ManagedSprite_SetDrawFlag(all[g][i], FALSE);
        }
    }
}

static void ShowSprite(ManagedSprite *sprite, int x, int y)
{
    ManagedSprite_SetDrawFlag(sprite, TRUE);
    ManagedSprite_SetPositionXY(sprite, (s16)x, (s16)y);
}

// A type or contest-type badge, centred on (x, y) as the cell is drawn.
// The palette offset comes from the allocator rather than the classic app's
// hardcoded +4, because the battle already owns main-OBJ palettes here.
static void ShowTypeBadge(BattleLearnMoveWide *screen, int index, int type, int x, int y)
{
    if (screen->loadedTypes[index] != type) {
        SpriteSystem_ReplaceCharResObj(BattleSystem_GetSpriteSystem(screen->battleSys), screen->spriteManager, TypeIcon_GetNARC(), TypeIcon_GetChar(type), TRUE, RES_TYPE_CHAR + index);
        screen->loadedTypes[index] = (s16)type;
    }
    ManagedSprite_SetExplicitPalette(screen->typeSprites[index],
        (int)SpriteManager_FindPlttResourceOffset(screen->spriteManager, RES_TYPE_PLTT, NNS_G2D_VRAM_TYPE_2DMAIN) + TypeIcon_GetPltt(type));
    ShowSprite(screen->typeSprites[index], x, y);
}

static void ShowCategoryBadge(BattleLearnMoveWide *screen, int index, int moveClass, int x, int y)
{
    if (screen->loadedClasses[index] != moveClass) {
        SpriteSystem_ReplaceCharResObj(BattleSystem_GetSpriteSystem(screen->battleSys), screen->spriteManager, CategoryIcon_GetNARC(), CategoryIcon_GetChar(moveClass), TRUE, RES_CATEGORY_CHAR + index);
        screen->loadedClasses[index] = (s16)moveClass;
    }
    ManagedSprite_SetExplicitPalette(screen->categorySprites[index],
        (int)SpriteManager_FindPlttResourceOffset(screen->spriteManager, RES_TYPE_PLTT, NNS_G2D_VRAM_TYPE_2DMAIN) + CategoryIcon_GetPltt(moveClass));
    ShowSprite(screen->categorySprites[index], x, y);
}

static void DrawCursor(BattleLearnMoveWide *screen, const WideRect *rect)
{
    int x1 = rect->x + 6;
    int x2 = rect->x + rect->w - 6;
    int y1 = rect->y + 6;
    int y2 = rect->y + rect->h - 6;

    ShowSprite(screen->cursorSprites[0], x1, y1);
    ShowSprite(screen->cursorSprites[1], x2, y1);
    ShowSprite(screen->cursorSprites[2], x1, y2);
    ShowSprite(screen->cursorSprites[3], x2, y2);
}

// ---------------------------------------------------------------- cards

static void DrawCardFrame(Window *window, int x, int y, const WideRect *rect, BOOL isNew)
{
    // Platinum's cream panel with its gold edge, and the move button's own
    // green or red across the top so a card says which move it is at a glance.
    FillRect(window, CARD_DARK_GOLD, x + 2, y, rect->w - 4, rect->h);
    FillRect(window, CARD_DARK_GOLD, x, y + 2, rect->w, rect->h - 4);
    FillRect(window, CARD_GOLD, x + 2, y + 1, rect->w - 4, rect->h - 2);
    FillRect(window, CARD_GOLD, x + 1, y + 2, rect->w - 2, rect->h - 4);
    FillRect(window, CARD_CREAM, x + 3, y + 3, rect->w - 6, rect->h - 6);
    FillRect(window, isNew ? CARD_RED : CARD_GREEN, x + 3, y + 3, rect->w - 6, 14);
    FillRect(window, isNew ? CARD_RED_DARK : CARD_GREEN_DARK, x + 3, y + 15, rect->w - 6, 2);
}

static String *MoveDescription(u16 move)
{
    MessageLoader *loader = MessageLoader_Init(MSG_LOADER_LOAD_ON_DEMAND, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_MOVE_DESCRIPTIONS, HEAP_ID_BATTLE);
    String *string = MessageLoader_GetNewString(loader, move);

    MessageLoader_Free(loader);
    return string;
}

static String *ContestEffect(u16 move)
{
    MessageLoader *loader = MessageLoader_Init(MSG_LOADER_PRELOAD_ENTIRE_BANK, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_CONTEST_EFFECTS, HEAP_ID_BATTLE);
    String *string = MessageLoader_GetNewString(loader, sub_0209577C(MoveTable_LoadParam(move, MOVEATTRIBUTE_CONTEST_EFFECT)));

    MessageLoader_Free(loader);
    return string;
}

// "POWER 50" and friends, with the original dashes where a move has no
// value. Returns the x just past what it printed.
static int DrawStat(BattleLearnMoveWide *screen, Window *window, u32 labelID, int value, int x, int y)
{
    x += Text_PrintMsg(screen, window, FONT_SYSTEM, labelID, x, y, TEXT_COLOR(CARD_DARK_GOLD, CARD_PALE, 0)) + 3;
    if (value < 0) {
        x += Text_PrintMsg(screen, window, FONT_SYSTEM, BattleParty_Text_MoveStatNoValue, x, y, TEXT_COLOR(CARD_TEXT, CARD_SHADOW, 0));
    } else {
        x += Text_PrintNumber(window, value, x, y, TEXT_COLOR(CARD_TEXT, CARD_SHADOW, 0));
    }
    return x;
}

// The buttons pass no label: at 80 px a badge plus "PP 34/35" ran into the
// frame and under the cursor brackets, and the fraction reads clearly on
// its own beside the type. The review cards keep the label.
static void DrawPP(BattleLearnMoveWide *screen, Window *window, const WideMove *move, int x, int y, TextColor color, BOOL label)
{
    if (label) {
        x += Text_PrintMsg(screen, window, FONT_SYSTEM, BattleParty_Text_MovePPLabel, x, y, color) + 3;
    }
    x += Text_PrintNumber(window, move->currentPP, x, y, color);
    x += Text_PrintMsg(screen, window, FONT_SYSTEM, BattleParty_Text_MovePPDivider, x, y, color);
    Text_PrintNumber(window, move->maxPP, x, y, color);
}

// One comparison or review card. `detailed` is the review screen's taller
// card, which has room for the type badge, PP and the category spelled out
// beside its icon; the select card keeps the same facts in one stats line
// so the description gets three clean lines.
static void DrawMoveCard(BattleLearnMoveWide *screen, Window *window, const WideRect *rect, int originX, int originY, int slot, int cardIndex, BOOL detailed)
{
    const WideMove *move = &screen->moves[slot];
    BOOL isNew = slot == 4;
    int x = rect->x - originX;
    int y = rect->y - originY;
    int textX = x + 7;
    int textW = rect->w - 14;
    String *name = Text_MoveName(screen, move->move);
    u32 tagID = isNew ? BattleParty_Text_WideNew : BattleParty_Text_WideSelected;
    int tagWidth = Text_MsgWidth(screen, FONT_SYSTEM, tagID);
    String *body;

    DrawCardFrame(window, x, y, rect, isNew);
    Text_Print(window, FONT_SYSTEM, name, textX, y + 2, TEXT_COLOR(CARD_WHITE, CARD_TEXT, 0));
    String_Free(name);
    Text_PrintMsg(screen, window, FONT_SYSTEM, tagID, x + rect->w - 7 - tagWidth, y + 2, TEXT_COLOR(CARD_WHITE, CARD_TEXT, 0));

    if (screen->contest) {
        int hearts = sub_02095734(MoveTable_LoadParam(move->move, MOVEATTRIBUTE_CONTEST_EFFECT)) / POINTS_PER_APPEAL_HEART;
        int statsY = y + (detailed ? 22 : 15);

        ShowTypeBadge(screen, 7 + cardIndex, NUM_POKEMON_TYPES + move->contestType, rect->x + 23, rect->y + (detailed ? 28 : 21));
        Text_PrintMsg(screen, window, FONT_SYSTEM, BattleParty_Text_AppealPtsLabel, textX + 40, statsY, TEXT_COLOR(CARD_DARK_GOLD, CARD_PALE, 0));
        for (int i = 0; i < MAX_APPEAL_HEARTS; i++) {
            DrawHeart(screen, window, x + 7 + i * 16, y + (detailed ? 40 : 28), i < hearts);
        }
        if (detailed) {
            DrawPP(screen, window, move, textX + 108, statsY, TEXT_COLOR(CARD_TEXT, CARD_SHADOW, 0), TRUE);
        }
        body = ContestEffect(move->move);
        Text_PrintWrapped(window, body, textX, y + (detailed ? 60 : 43), textW, detailed ? 3 : 2, TEXT_COLOR(CARD_TEXT, CARD_SHADOW, 0));
        String_Free(body);
        return;
    }

    if (detailed) {
        static const u32 sCategoryIDs[3] = {
            BattleParty_Text_MoveCategoryPhysical,
            BattleParty_Text_MoveCategorySpecial,
            BattleParty_Text_MoveCategoryStatus,
        };
        int statsX;

        ShowTypeBadge(screen, 7 + cardIndex, move->type, rect->x + 23, rect->y + 28);
        ShowCategoryBadge(screen, cardIndex, move->moveClass, rect->x + 59, rect->y + 28);
        DrawPP(screen, window, move, textX + 84, y + 22, TEXT_COLOR(CARD_TEXT, CARD_SHADOW, 0), TRUE);
        statsX = textX;
        statsX += Text_PrintMsg(screen, window, FONT_SYSTEM, sCategoryIDs[move->moveClass % 3], statsX, y + 38, TEXT_COLOR(CARD_TEXT, CARD_SHADOW, 0)) + 6;
        statsX = DrawStat(screen, window, BattleParty_Text_MovePowerLabel, move->power <= 1 ? -1 : move->power, statsX, y + 38) + 6;
        DrawStat(screen, window, BattleParty_Text_AccuracyShort, move->accuracy == 0 ? -1 : move->accuracy, statsX, y + 38);
        body = MoveDescription(move->move);
        Text_PrintWrapped(window, body, textX, y + 52, textW, 5, TEXT_COLOR(CARD_TEXT, CARD_SHADOW, 0));
        String_Free(body);
        return;
    }

    ShowCategoryBadge(screen, cardIndex, move->moveClass, rect->x + 23, rect->y + 22);
    {
        int statsX = DrawStat(screen, window, BattleParty_Text_MovePowerLabel, move->power <= 1 ? -1 : move->power, textX + 38, y + 16) + 10;

        DrawStat(screen, window, BattleParty_Text_AccuracyShort, move->accuracy == 0 ? -1 : move->accuracy, statsX, y + 16);
    }
    body = MoveDescription(move->move);
    Text_PrintWrapped(window, body, textX, y + 27, textW, 3, TEXT_COLOR(CARD_TEXT, CARD_SHADOW, 0));
    String_Free(body);
}

// ---------------------------------------------------------------- chrome

static void DrawHeader(BattleLearnMoveWide *screen)
{
    Window *window = AddWindow(screen, 0, 0, SIM_WIDE_2D_TILE_COLS, 3, PAL_FONT);
    String *format = Text_String(screen, BattleParty_Text_PartyPokemon1Name);
    String *name = String_Init(16, HEAP_ID_BATTLE);
    int nameWidth;
    int type1 = Pokemon_GetValue(screen->mon, MON_DATA_TYPE_1, NULL);
    int type2 = Pokemon_GetValue(screen->mon, MON_DATA_TYPE_2, NULL);
    int titleWidth = Text_MsgWidth(screen, FONT_SYSTEM, BattleParty_Text_LearnAMove);

    StringTemplate_SetNickname(screen->stringTemplate, 0, Pokemon_GetBoxPokemon(screen->mon));
    StringTemplate_Format(screen->stringTemplate, name, format);
    String_Free(format);
    nameWidth = Font_CalcStringWidth(FONT_SYSTEM, name, 0);
    Text_Print(window, FONT_SYSTEM, name, 36, 5, TEXT_COLOR(15, 14, 0));
    String_Free(name);

    if (Pokemon_GetValue(screen->mon, MON_DATA_PRINT_GENDER, NULL)) {
        int gender = Pokemon_GetGender(screen->mon);

        if (gender == GENDER_MALE) {
            Text_PrintMsg(screen, window, FONT_SYSTEM, BattleParty_Text_MaleIcon, 38 + nameWidth, 5, TEXT_COLOR(7, 8, 0));
        } else if (gender == GENDER_FEMALE) {
            Text_PrintMsg(screen, window, FONT_SYSTEM, BattleParty_Text_FemaleIcon, 38 + nameWidth, 5, TEXT_COLOR(3, 4, 0));
        }
    }

    ShowSprite(screen->iconSprite, 18, 13);
    if (Pokemon_GetValue(screen->mon, MON_DATA_HELD_ITEM, NULL) != ITEM_NONE) {
        ManagedSprite_SetAnim(screen->heldSprites[0], Item_IsMail(Pokemon_GetValue(screen->mon, MON_DATA_HELD_ITEM, NULL)) ? 1 : 0);
        ShowSprite(screen->heldSprites[0], 26, 21);
    } else {
        ManagedSprite_SetDrawFlag(screen->heldSprites[0], FALSE);
    }
    if (Pokemon_GetValue(screen->mon, MON_DATA_BALL_CAPSULE_ID, NULL) != 0) {
        ManagedSprite_SetAnim(screen->heldSprites[1], 2);
        ShowSprite(screen->heldSprites[1], 34, 21);
    } else {
        ManagedSprite_SetDrawFlag(screen->heldSprites[1], FALSE);
    }

    // The contest pentagon takes the types' place in the classic header; at
    // this header's height it lives in the field instead, so the types stay.
    ShowTypeBadge(screen, 0, type1, 124, 12);
    if (type2 != type1) {
        ShowTypeBadge(screen, 1, type2, 158, 12);
    }
    // The port's speed badge owns the top-right corner, so the title ends
    // clear of it; on the select screen with contests unlocked the toggle
    // needs that width instead, and the title gives way.
    if (!(screen->contestUnlocked && screen->screen == BATTLE_LEARN_MOVE_WIDE_SELECT)) {
        Text_PrintMsg(screen, window, FONT_SYSTEM, BattleParty_Text_LearnAMove, 300 - titleWidth, 5, TEXT_COLOR(15, 14, 0));
    }

    if (screen->contestUnlocked && screen->screen == BATTLE_LEARN_MOVE_WIDE_SELECT) {
        String *label = Text_String(screen, screen->contest ? BattleParty_Text_Battle : BattleParty_Text_Contest);

        FillRect(window, 14, sContestChip.x + 2, sContestChip.y, sContestChip.w - 4, sContestChip.h);
        FillRect(window, 14, sContestChip.x, sContestChip.y + 2, sContestChip.w, sContestChip.h - 4);
        FillRect(window, 15, sContestChip.x + 2, sContestChip.y + 2, sContestChip.w - 4, sContestChip.h - 4);
        Text_PrintCentered(window, FONT_SYSTEM, label, sContestChip.x, sContestChip.w, sContestChip.y + 1, TEXT_COLOR(1, 2, 0));
        String_Free(label);
    }
}

static void DrawHint(BattleLearnMoveWide *screen, Window *window, const WideRect *rect, u32 keyID, u32 labelID)
{
    int x = rect->x;
    int y = rect->y - 168;

    // The corner HUD's keycap: the DS button in dark on a white cap.
    FillRect(window, 1, x + 1, y + 4, 12, 16);
    FillRect(window, 1, x, y + 5, 14, 14);
    Text_PrintMsg(screen, window, FONT_SYSTEM, keyID, x + 4, y + 5, TEXT_COLOR(15, 1, 0));
    Text_PrintMsg(screen, window, FONT_SYSTEM, labelID, x + 18, y + 5, TEXT_COLOR(1, 2, 0));
}

static void DrawStrip(BattleLearnMoveWide *screen, u32 promptID, u32 hintAID)
{
    Window *window = AddWindow(screen, 0, 21, SIM_WIDE_2D_TILE_COLS, 3, PAL_STRIP);

    FillRect(window, 15, 0, 0, SIM_WIDE_2D_TILE_COLS * 8, 24);
    FillRect(window, 14, 0, 0, SIM_WIDE_2D_TILE_COLS * 8, 1);
    FillRect(window, 2, 0, 1, SIM_WIDE_2D_TILE_COLS * 8, 1);
    Text_PrintMsg(screen, window, FONT_MESSAGE, promptID, 8, 5, TEXT_COLOR(1, 2, 0));
    DrawHint(screen, window, &sHintA, BattleParty_Text_KeyA, hintAID);
    DrawHint(screen, window, &sHintB, BattleParty_Text_KeyB, BattleParty_Text_Back);
}

// The Pokemon's contest condition, where the classic screen puts it under
// the pentagon. Coordinates are the original sprite positions moved to the
// free slot beside the incoming move.
static int ContestCoord(int value, int end, int start)
{
    int scaled;

    value += 44;
    if (start > end) {
        scaled = (int)(((u32)(start - end) * (u32)value << 16) / 300 >> 16);
        return start - scaled;
    }
    scaled = (int)(((u32)(end - start) * (u32)value << 16) / 300 >> 16);
    return start + scaled;
}

static void DrawPentagon(BattleLearnMoveWide *screen)
{
    static const u8 sAnims[5] = { 0, 1, 3, 4, 2 };
    static const s16 sEnds[5][2] = { { 144, 2 }, { 164, 16 }, { 156, 41 }, { 131, 41 }, { 123, 16 } };
    static const s16 sStarts[5][2] = { { 144, 24 }, { 144, 24 }, { 144, 24 }, { 143, 24 }, { 143, 24 } };
    static const u16 sParams[5] = { MON_DATA_COOL, MON_DATA_BEAUTY, MON_DATA_CUTE, MON_DATA_SMART, MON_DATA_TOUGH };
    int offsetX = -104; // the classic pentagon sits at x 120..167
    int offsetY = 118;

    BlitExact(screen, MAP_LEARN_CONTEST_BACK, 15, 0, 2, 15, 6, 5);
    for (int i = 0; i < 5; i++) {
        int value = Pokemon_GetValue(screen->mon, sParams[i], NULL);

        ManagedSprite_SetAnim(screen->contestSprites[i], sAnims[i]);
        ShowSprite(screen->contestSprites[i],
            ContestCoord(value, sEnds[i][0], sStarts[i][0]) + offsetX,
            ContestCoord(value, sEnds[i][1], sStarts[i][1]) + offsetY);
    }
}

// ---------------------------------------------------------------- screens

// A move button's name. Platinum's subscreen font where it fits, the system
// font where it doesn't, and two lines for the handful of long names
// ("Disarming Voice") that no 80 px button holds on one.
static void DrawMoveButtonName(BattleLearnMoveWide *screen, Window *window, u16 move)
{
    String *name = Text_MoveName(screen, move);

    // The frame and the cursor brackets sit inside the 80 px, so a name
    // gets 68 px in the subscreen font (BubbleBeam fits) before it drops a
    // size, and Draining Kiss at 74 px wraps rather than touching the edge.
    if (Font_CalcStringWidth(FONT_SUBSCREEN, name, 0) <= 68) {
        Text_PrintCentered(window, FONT_SUBSCREEN, name, 0, 80, 4, TEXT_COLOR(7, 8, 9));
    } else if (Font_CalcStringWidth(FONT_SYSTEM, name, 0) <= 72) {
        Text_PrintCentered(window, FONT_SYSTEM, name, 0, 80, 5, TEXT_COLOR(7, 14, 0));
    } else {
        charcode_t lines[WRAP_MAX_LINES][WRAP_LINE_CHARS];
        int numLines = Text_Wrap(name, FONT_SYSTEM, 76, lines);

        for (int i = 0; i < numLines && i < 2; i++) {
            String *line = String_Init(WRAP_LINE_CHARS, HEAP_ID_BATTLE);

            String_CopyChars(line, lines[i]);
            Text_PrintCentered(window, FONT_SYSTEM, line, 0, 80, i * 9, TEXT_COLOR(7, 14, 0));
            String_Free(line);
        }
    }
    String_Free(name);
}

static void DrawSelect(BattleLearnMoveWide *screen)
{
    static const s8 sButtonRows[5] = { 0, 1, 2, 4, 5 };
    Window *labels = AddWindow(screen, 0, 3, 20, 2, PAL_FONT);
    Window *newLabel = AddWindow(screen, 0, 15, 10, 5, PAL_FONT);
    Text_PrintMsg(screen, labels, FONT_SYSTEM, BattleParty_Text_KnownMoves, 4, 1, TEXT_COLOR(1, 2, 0));

    for (int i = 0; i < 5; i++) {
        const WideRect *rect = &sMoveButtons[i];
        Window *window = AddWindow(screen, rect->x / 8, rect->y / 8, rect->w / 8, rect->h / 8, PAL_BUTTON_TEXT);
        int type = screen->contest ? NUM_POKEMON_TYPES + screen->moves[i].contestType : screen->moves[i].type;

        if (i < 4) {
            BlitTiles(screen, MAP_LEARN_FRONT, 0, 6, 16, rect->x / 8, rect->y / 8, 10, sButtonRows, 5, -1);
        } else {
            BlitTiles(screen, MAP_LEARN_FRONT, 8, 18, 16, rect->x / 8, rect->y / 8, 10, sButtonRows, 5, -1);
        }
        DrawMoveButtonName(screen, window, screen->moves[i].move);
        ShowTypeBadge(screen, 2 + i, type, rect->x + 18, rect->y + 29);
        DrawPP(screen, window, &screen->moves[i], 38, 23, TEXT_COLOR(15, 14, 0), FALSE);
    }

    if (screen->contest) {
        DrawPentagon(screen);
    } else {
        // Just the heading, in the same dark ink as KNOWN MOVES. The move's
        // name already sits on its button and its card, and printing it
        // again here only clipped against the window's edge.
        Text_PrintMsg(screen, newLabel, FONT_SYSTEM, BattleParty_Text_NewMove, 4, 2, TEXT_COLOR(1, 2, 0));
    }

    for (int i = 0; i < 2; i++) {
        const WideRect *rect = &sSelectCards[i];
        Window *window = AddWindow(screen, 20, i == 0 ? 3 : 12, 23, 9, PAL_CARD);

        DrawMoveCard(screen, window, rect, 160, i == 0 ? 24 : 96, i == 0 ? screen->comparisonMoveSlot : 4, i, FALSE);
    }

    if (screen->focus < 5) {
        DrawCursor(screen, &sMoveButtons[screen->focus]);
    } else {
        DrawCursor(screen, &sContestChip);
    }
    DrawStrip(screen, BattleParty_Text_WhichMoveShouldBeForgottenWide, BattleParty_Text_Review);
}

static void DrawReview(BattleLearnMoveWide *screen)
{
    static const s8 sButtonRows[3] = { 0, 2, 4 };
    BOOL isNew = screen->selectedMoveSlot == 4;
    Window *buttons;
    String *label;

    if (isNew) {
        Window *window = AddWindow(screen, 10, 3, 23, 14, PAL_CARD);

        DrawMoveCard(screen, window, &sReviewSingleCard, 80, 24, 4, 0, TRUE);
    } else {
        for (int i = 0; i < 2; i++) {
            Window *window = AddWindow(screen, i == 0 ? 0 : 21, 3, i == 0 ? 21 : 22, 14, PAL_CARD);

            DrawMoveCard(screen, window, &sReviewCards[i], i == 0 ? 0 : 168, 24, i == 0 ? screen->selectedMoveSlot : 4, i, TRUE);
        }
    }

    // The original confirm button in red and a move button in the cancel
    // button's blue, both cropped to three tile rows.
    BlitTiles(screen, MAP_CONFIRM_FRONT, 0, 19, 26, sReviewConfirm.x / 8, sReviewConfirm.y / 8, 20, sButtonRows, 3, -1);
    BlitTiles(screen, MAP_LEARN_FRONT, 0, 6, 16, sReviewBack.x / 8, sReviewBack.y / 8, 10, sButtonRows, 3, 11);

    buttons = AddWindow(screen, 0, 18, SIM_WIDE_2D_TILE_COLS, 3, PAL_BUTTON_TEXT);
    label = Text_String(screen, isNew ? BattleParty_Text_CancelMoveButton : BattleParty_Text_ForgetMoveButton);
    Text_PrintCentered(buttons, FONT_SUBSCREEN, label, sReviewConfirm.x, sReviewConfirm.w, 4, TEXT_COLOR(7, 8, 9));
    String_Free(label);
    label = Text_String(screen, BattleParty_Text_Back);
    Text_PrintCentered(buttons, FONT_SUBSCREEN, label, sReviewBack.x, sReviewBack.w, 4, TEXT_COLOR(7, 8, 9));
    String_Free(label);

    if (screen->contestUnlocked) {
        // The contest chip shares the button row's window, so it's drawn in
        // that palette's slate and white rather than the card's cream.
        label = Text_String(screen, screen->contest ? BattleParty_Text_Battle : BattleParty_Text_Contest);
        FillRect(buttons, 14, sReviewContest.x + 2, 2, sReviewContest.w - 4, sReviewContest.h);
        FillRect(buttons, 14, sReviewContest.x, 4, sReviewContest.w, sReviewContest.h - 4);
        FillRect(buttons, 7, sReviewContest.x + 2, 4, sReviewContest.w - 4, sReviewContest.h - 4);
        Text_PrintCentered(buttons, FONT_SYSTEM, label, sReviewContest.x, sReviewContest.w, 6, TEXT_COLOR(14, 8, 0));
        String_Free(label);
    }

    if (screen->focus == BATTLE_LEARN_MOVE_WIDE_FOCUS_CONFIRM) {
        DrawCursor(screen, &sReviewConfirm);
    } else if (screen->focus == BATTLE_LEARN_MOVE_WIDE_FOCUS_BACK) {
        DrawCursor(screen, &sReviewBack);
    } else {
        DrawCursor(screen, &sReviewContest);
    }

    DrawStrip(screen,
        screen->hmBlocked ? BattleParty_Text_HMMovesCantBeForgottenWide
            : isNew       ? BattleParty_Text_KeepOldMovesWide
                          : BattleParty_Text_ForgetThisMove,
        BattleParty_Text_Confirm);
}

static void DrawScreen(BattleLearnMoveWide *screen)
{
    BgConfig *bgConfig = BattleSystem_GetBgConfig(screen->battleSys);

    ClearWindows(screen);
    Bg_ClearTilemap(bgConfig, BG_LAYER_MAIN_1);
    HideSprites(screen);
    DrawField(screen);
    DrawHeader(screen);
    if (screen->screen == BATTLE_LEARN_MOVE_WIDE_SELECT) {
        DrawSelect(screen);
    } else {
        DrawReview(screen);
    }
    for (int i = 0; i < screen->numWindows; i++) {
        Window_PutToTilemap(&screen->windows[i]);
        Window_ScheduleCopyToVRAM(&screen->windows[i]);
    }
    Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_1);
    Bg_ScheduleTilemapTransfer(bgConfig, BG_LAYER_MAIN_2);
}

// ---------------------------------------------------------------- input

static BOOL Hit(const WideRect *rect, int x, int y)
{
    return x >= rect->x && x < rect->x + rect->w && y >= rect->y && y < rect->y + rect->h;
}

static void OpenReview(BattleLearnMoveWide *screen, int slot)
{
    screen->selectedMoveSlot = (u8)slot;
    screen->screen = BATTLE_LEARN_MOVE_WIDE_REVIEW;
    screen->focus = BATTLE_LEARN_MOVE_WIDE_FOCUS_CONFIRM;
    screen->hmBlocked = FALSE;
    Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
    DrawScreen(screen);
}

static void BackToSelect(BattleLearnMoveWide *screen)
{
    screen->screen = BATTLE_LEARN_MOVE_WIDE_SELECT;
    screen->focus = screen->selectedMoveSlot;
    screen->hmBlocked = FALSE;
    Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
    DrawScreen(screen);
}

static void ToggleContest(BattleLearnMoveWide *screen)
{
    screen->contest = !screen->contest;
    Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
    DrawScreen(screen);
}

static void Finish(BattleLearnMoveWide *screen, int result)
{
    screen->result = result;
    screen->done = TRUE;
}

// Confirm keeps the classic rules exactly: an HM can't be forgotten and the
// screen stays on the review with the message up, whether the HM is the
// known move or the incoming one.
static void Confirm(BattleLearnMoveWide *screen)
{
    Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
    if (Item_IsHMMove(screen->moves[screen->selectedMoveSlot].move)) {
        screen->hmBlocked = TRUE;
        DrawScreen(screen);
        return;
    }
    Finish(screen, screen->selectedMoveSlot);
}

static void FocusMove(BattleLearnMoveWide *screen, int focus)
{
    if (focus == screen->focus) {
        return;
    }
    screen->focus = (u8)focus;
    if (focus < 4) {
        screen->comparisonMoveSlot = (u8)focus;
        screen->selectedMoveSlot = (u8)focus;
    } else if (focus == 4) {
        // The comparison keeps the last known move it showed: two cards for
        // the incoming move would say nothing.
        screen->selectedMoveSlot = 4;
    }
    Sound_PlayEffect(SE_CONFIRM_sseq_3);
    DrawScreen(screen);
}

static void SelectInput(BattleLearnMoveWide *screen)
{
    // Up, down, left, right from each focus, with the contest toggle in
    // the header as the classic screen has it.
    static const s8 sNav[6][4] = {
        { 5, 2, 0, 1 },
        { 5, 3, 0, 1 },
        { 0, 4, 2, 3 },
        { 1, 4, 2, 3 },
        { 3, 4, 4, 4 },
        { 5, 1, 0, 1 },
    };
    int touchX, touchY;
    int direction = -1;

    if (SIM_Wide_PollMainTouch(&touchX, &touchY)) {
        for (int i = 0; i < 5; i++) {
            if (Hit(&sMoveButtons[i], touchX, touchY)) {
                if (screen->focus == i) {
                    OpenReview(screen, i);
                } else {
                    FocusMove(screen, i);
                }
                return;
            }
        }
        if (Hit(&sHintA, touchX, touchY)) {
            OpenReview(screen, screen->focus < 5 ? screen->focus : screen->selectedMoveSlot);
        } else if (screen->contestUnlocked && Hit(&sContestChip, touchX, touchY)) {
            ToggleContest(screen);
        } else if (Hit(&sHintB, touchX, touchY)) {
            Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
            Finish(screen, 4);
        }
        return;
    }

    if (gSystem.pressedKeys & PAD_KEY_UP) {
        direction = 0;
    } else if (gSystem.pressedKeys & PAD_KEY_DOWN) {
        direction = 1;
    } else if (gSystem.pressedKeys & PAD_KEY_LEFT) {
        direction = 2;
    } else if (gSystem.pressedKeys & PAD_KEY_RIGHT) {
        direction = 3;
    }

    if (direction >= 0) {
        int next = sNav[screen->focus][direction];

        if (next == 5 && !screen->contestUnlocked) {
            next = screen->focus;
        }
        FocusMove(screen, next);
    } else if (gSystem.pressedKeys & PAD_BUTTON_A) {
        if (screen->focus == 5) {
            ToggleContest(screen);
        } else {
            OpenReview(screen, screen->focus);
        }
    } else if (gSystem.pressedKeys & PAD_BUTTON_B) {
        Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
        Finish(screen, 4);
    }
}

static void ReviewInput(BattleLearnMoveWide *screen)
{
    int touchX, touchY;
    int focus = screen->focus;

    if (SIM_Wide_PollMainTouch(&touchX, &touchY)) {
        if (Hit(&sReviewConfirm, touchX, touchY) || Hit(&sHintA, touchX, touchY)) {
            Confirm(screen);
        } else if (Hit(&sReviewBack, touchX, touchY) || Hit(&sHintB, touchX, touchY)) {
            BackToSelect(screen);
        } else if (screen->contestUnlocked && Hit(&sReviewContest, touchX, touchY)) {
            ToggleContest(screen);
        }
        return;
    }

    if (gSystem.pressedKeys & PAD_KEY_LEFT) {
        focus = focus == BATTLE_LEARN_MOVE_WIDE_FOCUS_BACK ? BATTLE_LEARN_MOVE_WIDE_FOCUS_CONFIRM
            : screen->contestUnlocked                      ? BATTLE_LEARN_MOVE_WIDE_FOCUS_REVIEW_CONTEST
                                                           : BATTLE_LEARN_MOVE_WIDE_FOCUS_CONFIRM;
    } else if (gSystem.pressedKeys & PAD_KEY_RIGHT) {
        focus = focus == BATTLE_LEARN_MOVE_WIDE_FOCUS_REVIEW_CONTEST ? BATTLE_LEARN_MOVE_WIDE_FOCUS_CONFIRM
                                                                     : BATTLE_LEARN_MOVE_WIDE_FOCUS_BACK;
    } else if (gSystem.pressedKeys & PAD_BUTTON_A) {
        if (focus == BATTLE_LEARN_MOVE_WIDE_FOCUS_CONFIRM) {
            Confirm(screen);
        } else if (focus == BATTLE_LEARN_MOVE_WIDE_FOCUS_BACK) {
            BackToSelect(screen);
        } else {
            ToggleContest(screen);
        }
        return;
    } else if (gSystem.pressedKeys & PAD_BUTTON_B) {
        BackToSelect(screen);
        return;
    }

    if (focus != screen->focus) {
        screen->focus = (u8)focus;
        Sound_PlayEffect(SE_CONFIRM_sseq_3);
        DrawScreen(screen);
    }
}

// ---------------------------------------------------------------- takeover

static void LoadGraphics(BattleLearnMoveWide *screen)
{
    BgConfig *bgConfig = BattleSystem_GetBgConfig(screen->battleSys);
    PaletteData *paletteData = BattleSystem_GetPaletteData(screen->battleSys);
    static const u8 sMembers[5] = { PLIST_LEARN_BACK, PLIST_LEARN_FRONT, PLIST_LEARN_CONTEST_BACK, PLIST_CONFIRM_BACK, PLIST_CONFIRM_FRONT };
    BgTemplate templates[2] = {
        {
            .x = 0,
            .y = 0,
            .bufferSize = 0x1000,
            .baseTile = 0,
            .screenSize = BG_SCREEN_SIZE_512x256,
            .colorMode = GX_BG_COLORMODE_16,
            .screenBase = GX_BG_SCRBASE_0x0000,
            .charBase = GX_BG_CHARBASE_0x0c000,
            .bgExtPltt = GX_BG_EXTPLTT_01,
            .priority = 0,
            .areaOver = 0,
            .mosaic = FALSE,
        },
        {
            .x = 0,
            .y = 0,
            .bufferSize = 0x1000,
            .baseTile = 0,
            .screenSize = BG_SCREEN_SIZE_512x256,
            .colorMode = GX_BG_COLORMODE_16,
            .screenBase = GX_BG_SCRBASE_0x1000,
            // The shared tileset is the full 1024 tiles, so it gets the
            // 32 KiB below the text layer's chars.
            .charBase = GX_BG_CHARBASE_0x04000,
            .bgExtPltt = GX_BG_EXTPLTT_01,
            .priority = 1,
            .areaOver = 0,
            .mosaic = FALSE,
        },
    };

    Bg_InitFromTemplate(bgConfig, BG_LAYER_MAIN_1, &templates[0], BG_TYPE_STATIC);
    Bg_ClearTilemap(bgConfig, BG_LAYER_MAIN_1);
    Bg_InitFromTemplate(bgConfig, BG_LAYER_MAIN_2, &templates[1], BG_TYPE_STATIC);
    Bg_ClearTilemap(bgConfig, BG_LAYER_MAIN_2);
    Bg_ClearTilesRange(BG_LAYER_MAIN_1, PALETTE_SIZE_BYTES, 0, HEAP_ID_BATTLE);

    Graphics_LoadTilesToBgLayer(NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA, PLIST_TILES, bgConfig, BG_LAYER_MAIN_2, 0, 0, FALSE, HEAP_ID_BATTLE);
    screen->charBuffer = Graphics_GetCharData(NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA, PLIST_TILES, FALSE, &screen->charData, HEAP_ID_BATTLE);
    PaletteData_LoadBufferFromFileStart(paletteData, NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA, PLIST_PALETTE, HEAP_ID_BATTLE, PLTTBUF_MAIN_BG, PALETTE_SIZE_BYTES * 16, PLTT_DEST(0));

    // The classic app's font palette, with its gender colours taken from the
    // button palette (battle_party.c LoadGraphicsData).
    PaletteData_LoadBufferFromFileStart(paletteData, NARC_INDEX_GRAPHIC__PL_FONT, 6, HEAP_ID_BATTLE, PLTTBUF_MAIN_BG, PALETTE_SIZE_BYTES, PLTT_DEST(PAL_FONT));
    {
        u16 *raw = PaletteData_GetUnfadedBuffer(paletteData, PLTTBUF_MAIN_BG);
        u16 font[16];
        u16 card[16];

        memcpy(font, &raw[PAL_FONT * 16], sizeof(font));
        memcpy(&font[7], &raw[154], 4);
        memcpy(&font[3], &raw[156], 4);
        PaletteData_LoadBuffer(paletteData, font, PLTTBUF_MAIN_BG, PLTT_DEST(PAL_FONT), sizeof(font));

        memcpy(card, &raw[8 * 16], sizeof(card));
        // Slot 0 colour 0 is the DS backdrop, and it's what shows through
        // the transparent corners of Platinum's button tiles, which the
        // classic app composites over its own back layer. This screen has
        // one tile layer, so the backdrop takes the field's yellow and the
        // corners blend into it instead of sitting on grey squares. The
        // battle's palette snapshot puts the original back on exit.
        card[0] = raw[8 * 16 + 5];
        card[CARD_TEXT] = font[1];
        card[CARD_SHADOW] = font[2];
        card[CARD_GREEN] = raw[12 * 16 + 15];
        card[CARD_GREEN_DARK] = raw[12 * 16 + 7];
        card[CARD_RED] = raw[10 * 16 + 15];
        card[CARD_RED_DARK] = raw[10 * 16 + 7];
        card[CARD_WHITE] = font[15];
        PaletteData_LoadBuffer(paletteData, card, PLTTBUF_MAIN_BG, PLTT_DEST(PAL_CARD), sizeof(card));
        PaletteData_LoadBuffer(paletteData, sStripPalette, PLTTBUF_MAIN_BG, PLTT_DEST(PAL_STRIP), sizeof(sStripPalette));
    }

    for (int i = 0; i < 5; i++) {
        NNSG2dScreenData *screenData;

        screen->tilemapBuffers[i] = NARC_AllocAndReadWholeMemberByIndexPair(NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA, sMembers[i], HEAP_ID_BATTLE);
        NNS_G2dGetUnpackedScreenData(screen->tilemapBuffers[i], &screenData);
        screen->tilemaps[i] = (u16 *)screenData->rawData;
    }

    G2_BlendNone();
    GX_SetVisibleWnd(GX_WNDMASK_NONE);
    GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG0 | GX_PLANEMASK_BG3, FALSE);
    GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG1 | GX_PLANEMASK_BG2 | GX_PLANEMASK_OBJ, TRUE);
}

static void TakeOverBattle(BattleLearnMoveWide *screen)
{
    BattleSystem *battleSys = screen->battleSys;
    PaletteData *paletteData = BattleSystem_GetPaletteData(battleSys);

    memcpy(screen->savedBgPalette, PaletteData_GetUnfadedBuffer(paletteData, PLTTBUF_MAIN_BG), sizeof(screen->savedBgPalette));
    screen->savedBgPaletteMask = PaletteData_GetLoadedMask(paletteData, PLTTBUF_MAIN_BG);
    screen->savedObjMapping = GX_GetOBJVRamModeChar();
    screen->savedObjPaletteMask = PaletteData_GetLoadedMask(paletteData, PLTTBUF_MAIN_OBJ);
    memcpy(screen->savedObjPalette, PaletteData_GetUnfadedBuffer(paletteData, PLTTBUF_MAIN_OBJ),
        paletteData->buffers[PLTTBUF_MAIN_OBJ].size);

    BattleHud_Hide(BattleSystem_GetBattleSubscreen(battleSys));
    BattleHud_Reset();
    sub_02015738(BattleSystem_GetPaletteAnimator(battleSys), 1);
    BattleGen5Dialogue_Suspend();
    // Hides the 3D stage and the healthboxes, suspends the message strip,
    // drops window 0 and frees the main BG tilemaps. It also drops the wide
    // canvas, which this screen puts straight back.
    BattleSystem_HideBattleScreen(battleSys);
    BattleSystem_SetRenderMode(battleSys, 1); // the draw task leaves the scene alone
    SIM_Wide_SetWide2DWidth(SIM_WIDE_2D_WIDTH);
    SIM_Wide_SetBattleTouchNeeded(0);
    SIM_Wide_SetMainTouchEnabled(1);

    LoadGraphics(screen);
    LoadSprites(screen);
}

static void RestoreBattle(BattleLearnMoveWide *screen)
{
    BattleSystem *battleSys = screen->battleSys;
    BgConfig *bgConfig = BattleSystem_GetBgConfig(battleSys);
    PaletteData *paletteData = BattleSystem_GetPaletteData(battleSys);

    FreeSprites(screen);
    ClearWindows(screen);
    GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG1 | GX_PLANEMASK_BG2, FALSE);
    Bg_FreeTilemapBuffer(bgConfig, BG_LAYER_MAIN_1);
    Bg_FreeTilemapBuffer(bgConfig, BG_LAYER_MAIN_2);
    for (int i = 0; i < 5; i++) {
        Heap_Free(screen->tilemapBuffers[i]);
        screen->tilemapBuffers[i] = NULL;
    }
    Heap_Free(screen->charBuffer);
    screen->charBuffer = NULL;

    // Loading a party sprite can change the whole engine's OBJ mapping.
    // Restore it before the first battle draw (not just the next send-out).
    GX_SetOBJVRamModeChar(screen->savedObjMapping);
    PaletteData_LoadBuffer(paletteData, screen->savedObjPalette, PLTTBUF_MAIN_OBJ, PLTT_DEST(0),
        paletteData->buffers[PLTTBUF_MAIN_OBJ].size);
    paletteData->buffers[PLTTBUF_MAIN_OBJ].loadedMask = screen->savedObjPaletteMask;
    SIM_Wide_SetMainTouchEnabled(0);
    SIM_Wide_SetWide2DWidth(0);
    BattleSystem_SetupBattleScreen(battleSys);
    // Setup reloads background colours over the platform's palette row.
    PaletteData_LoadBuffer(paletteData, screen->savedBgPalette, PLTTBUF_MAIN_BG, PLTT_DEST(0), sizeof(screen->savedBgPalette));
    paletteData->buffers[PLTTBUF_MAIN_BG].loadedMask = screen->savedBgPaletteMask;

    // A capture ends the battle, so the Pokedex flow never does this part.
    // A learned move usually doesn't: the stage, the healthboxes, the draw
    // task and the palette animator all have to come back, every time.
    BattleStage_Suppress(BATTLE_STAGE_SUPPRESS_MENU, FALSE);
    BattleSystem_ShowHealthboxes(battleSys);
    BattleSystem_SetRenderMode(battleSys, 0);
    sub_02015738(BattleSystem_GetPaletteAnimator(battleSys), 0);
}

// ---------------------------------------------------------------- lifecycle

static void Task_LearnMoveWide(SysTask *task, void *data)
{
    BattleLearnMoveWide *screen = data;

    if (screen->inputDelay > 0) {
        // The classic app's fade covers this: the press that advanced
        // "Which move should be forgotten?" must not land on this screen.
        int touchX, touchY;

        SIM_Wide_PollMainTouch(&touchX, &touchY);
        screen->inputDelay--;
    } else if (screen->screen == BATTLE_LEARN_MOVE_WIDE_SELECT) {
        SelectInput(screen);
    } else {
        ReviewInput(screen);
    }

    if (screen->done) {
        RestoreBattle(screen);
        sActive = NULL;
        SysTask_Done(task);
        return;
    }

    ManagedSprite_TickNFrames(screen->iconSprite, FX32_ONE);
    for (int i = 0; i < 4; i++) {
        if (ManagedSprite_GetDrawFlag(screen->cursorSprites[i])) {
            ManagedSprite_TickFrame(screen->cursorSprites[i]);
        }
    }
    SpriteSystem_DrawSprites(screen->spriteManager);
    SpriteSystem_UpdateTransfer();
}

BattleLearnMoveWide *BattleLearnMoveWide_Start(BattleSystem *battleSys, int battler, int partySlot, u16 moveToLearn)
{
    BattleLearnMoveWide *screen = Heap_Alloc(HEAP_ID_BATTLE, sizeof(BattleLearnMoveWide));

    memset(screen, 0, sizeof(*screen));
    screen->battleSys = battleSys;
    screen->battler = battler;
    screen->partySlot = partySlot;
    screen->moveToLearn = moveToLearn;
    screen->mon = Party_GetPokemonBySlotIndex(BattleSystem_GetParty(battleSys, battler), partySlot);
    screen->screen = BATTLE_LEARN_MOVE_WIDE_SELECT;
    screen->focus = 0;
    screen->selectedMoveSlot = 0;
    screen->comparisonMoveSlot = 0;
    screen->contestUnlocked = BattleSystem_GetVisitedContestHall(battleSys) != 0;
    screen->result = 4;
    screen->inputDelay = 8;
    screen->messageLoader = MessageLoader_Init(MSG_LOADER_PRELOAD_ENTIRE_BANK, NARC_INDEX_MSGDATA__PL_MSG, TEXT_BANK_BATTLE_PARTY, HEAP_ID_BATTLE);
    screen->stringTemplate = StringTemplate_Default(HEAP_ID_BATTLE);

    for (int i = 0; i < 5; i++) {
        WideMove *move = &screen->moves[i];

        move->move = i < 4 ? (u16)Pokemon_GetValue(screen->mon, MON_DATA_MOVE1 + i, NULL) : moveToLearn;
        move->type = (u8)MoveTable_LoadParam(move->move, MOVEATTRIBUTE_TYPE);
        move->moveClass = (u8)MoveTable_LoadParam(move->move, MOVEATTRIBUTE_CLASS);
        move->contestType = (u8)MoveTable_LoadParam(move->move, MOVEATTRIBUTE_CONTEST_TYPE);
        move->power = (u16)MoveTable_LoadParam(move->move, MOVEATTRIBUTE_POWER);
        move->accuracy = (u16)MoveTable_LoadParam(move->move, MOVEATTRIBUTE_ACCURACY);
        if (i < 4) {
            move->currentPP = (u16)Pokemon_GetValue(screen->mon, MON_DATA_MOVE1_PP + i, NULL);
            move->maxPP = MoveTable_CalcMaxPP(move->move, (u8)Pokemon_GetValue(screen->mon, MON_DATA_MOVE1_PP_UPS + i, NULL));
        } else {
            move->currentPP = (u16)MoveTable_LoadParam(move->move, MOVEATTRIBUTE_PP);
            move->maxPP = move->currentPP;
        }
    }

    TakeOverBattle(screen);
    {
        int curHP = Pokemon_GetValue(screen->mon, MON_DATA_HP, NULL);
        int maxHP = Pokemon_GetValue(screen->mon, MON_DATA_MAX_HP, NULL);
        int anim = 0;

        switch (HealthBar_Color(curHP, maxHP, 48)) {
        case BARCOLOR_MAX:
            anim = 1;
            break;
        case BARCOLOR_GREEN:
            anim = 2;
            break;
        case BARCOLOR_YELLOW:
            anim = 3;
            break;
        case BARCOLOR_RED:
            anim = 4;
            break;
        }
        ManagedSprite_SetAnim(screen->iconSprite, curHP == 0 ? 0 : anim);
    }
    DrawScreen(screen);
    sActive = screen;
    SysTask_Start(Task_LearnMoveWide, screen, 0);
    return screen;
}

BOOL BattleLearnMoveWide_IsDone(const BattleLearnMoveWide *screen)
{
    return screen->done && sActive != screen;
}

int BattleLearnMoveWide_Result(const BattleLearnMoveWide *screen)
{
    return screen->result;
}

void BattleLearnMoveWide_Free(BattleLearnMoveWide *screen)
{
    MessageLoader_Free(screen->messageLoader);
    StringTemplate_Free(screen->stringTemplate);
    Heap_Free(screen);
}

BOOL BattleLearnMoveWide_IsActive(void)
{
    return sActive != NULL;
}

void BattleLearnMoveWide_GetState(BattleLearnMoveWideState *outState)
{
    memset(outState, 0, sizeof(*outState));
    if (sActive == NULL) {
        outState->screen = BATTLE_LEARN_MOVE_WIDE_INACTIVE;
        return;
    }
    outState->active = TRUE;
    outState->screen = sActive->screen;
    outState->focus = sActive->focus;
    outState->selectedMoveSlot = sActive->selectedMoveSlot;
    outState->comparisonMoveSlot = sActive->comparisonMoveSlot;
    outState->contest = sActive->contest;
    outState->contestUnlocked = sActive->contestUnlocked;
    outState->hmBlocked = sActive->hmBlocked;
    outState->moveToLearn = sActive->moveToLearn;
    outState->partySlot = (u8)sActive->partySlot;
}
