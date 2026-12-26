#include "trainer_aura_menu.h"

#include <nitro.h>
#include <stdio.h>
#include <string.h>

#include "constants/charcode.h"
#include "constants/field/window.h"
#include "constants/field_base_tiles.h"
#include "constants/graphics.h"
#include "constants/heap.h"

#include "battle/trainer_aura.h"
#include "field/field_system.h"
#include "port/sim_wide.h"

#include "bg_window.h"
#include "field_task.h"
#include "font.h"
#include "heap.h"
#include "map_object.h"
#include "render_window.h"
#include "sound_playback.h"
#include "string_gf.h"
#include "system.h"
#include "text.h"

#define AURA_MENU_WIDE_WIDTH_PX 342
#define AURA_MENU_PALETTE_SLOT  14
#define AURA_MENU_BASE_TILE     1

// Wide (16:9, 342x192) side-by-side Platinum windows on BG_LAYER_MAIN_3:
// Left list:  17x16 tiles = 272 tiles (tiles 1..272),   frame x=1..19,  y=3..20
// Right info: 18x16 tiles = 288 tiles (tiles 273..560), frame x=21..40, y=3..20
// Total = 560 tiles (< BASE_TILE_MESSAGE_WINDOW = 567).
#define AURA_WIDE_LIST_X   2
#define AURA_WIDE_LIST_Y   4
#define AURA_WIDE_LIST_W   17
#define AURA_WIDE_LIST_H   16
#define AURA_WIDE_DETAIL_X 22
#define AURA_WIDE_DETAIL_Y 4
#define AURA_WIDE_DETAIL_W 18
#define AURA_WIDE_DETAIL_H 16

// Classic (4:3, 256x192) stacked Platinum windows on BG_LAYER_MAIN_3:
// Top list:    28x12 tiles = 336 tiles (tiles 1..336),   frame x=1..30, y=1..14
// Bottom info: 28x7  tiles = 196 tiles (tiles 337..532), frame x=1..30, y=15..23
// Total = 532 tiles (< BASE_TILE_YES_NO_MENU = 543 < BASE_TILE_MESSAGE_WINDOW = 567).
#define AURA_STD_LIST_X   2
#define AURA_STD_LIST_Y   2
#define AURA_STD_LIST_W   28
#define AURA_STD_LIST_H   12
#define AURA_STD_DETAIL_X 2
#define AURA_STD_DETAIL_Y 16
#define AURA_STD_DETAIL_W 28
#define AURA_STD_DETAIL_H 7

#define AURA_RGB8(r, g, b) GX_RGB((r) >> 3, (g) >> 3, (b) >> 3)

enum AuraMenuColor {
    AURA_COL_TRANS = 0,
    AURA_COL_TEXT_DARK = 1,
    AURA_COL_TEXT_SHADOW = 2,
    AURA_COL_HEADER_BG = 3,
    AURA_COL_HEADER_FG = 4,
    AURA_COL_HEADER_SH = 5,
    AURA_COL_ROW_SEL = 6,
    AURA_COL_ROW_SEL_BDR = 7,
    AURA_COL_EQUIP_BG = 8,
    AURA_COL_GOLD = 9,
    AURA_COL_GOLD_DARK = 10,
    AURA_COL_MUTED = 11,
    AURA_COL_DIVIDER = 12,
    AURA_COL_BADGE_CUR = 13,
    AURA_COL_BADGE_EQ = 14,
    AURA_COL_BG = 15,
};

static const u16 sBasePalette[SLOTS_PER_PALETTE] = {
    [AURA_COL_TRANS] = AURA_RGB8(0, 192, 0),
    [AURA_COL_TEXT_DARK] = AURA_RGB8(48, 56, 72),
    [AURA_COL_TEXT_SHADOW] = AURA_RGB8(184, 196, 204),
    [AURA_COL_HEADER_BG] = AURA_RGB8(48, 80, 104),
    [AURA_COL_HEADER_FG] = AURA_RGB8(248, 248, 248),
    [AURA_COL_HEADER_SH] = AURA_RGB8(24, 40, 56),
    [AURA_COL_ROW_SEL] = AURA_RGB8(216, 240, 232),
    [AURA_COL_ROW_SEL_BDR] = AURA_RGB8(96, 168, 160),
    [AURA_COL_EQUIP_BG] = AURA_RGB8(40, 136, 104),
    [AURA_COL_GOLD] = AURA_RGB8(240, 184, 48),
    [AURA_COL_GOLD_DARK] = AURA_RGB8(168, 112, 24),
    [AURA_COL_MUTED] = AURA_RGB8(120, 136, 152),
    [AURA_COL_DIVIDER] = AURA_RGB8(176, 200, 196),
    [AURA_COL_BADGE_CUR] = AURA_RGB8(64, 176, 160),
    [AURA_COL_BADGE_EQ] = AURA_RGB8(240, 184, 48),
    [AURA_COL_BG] = AURA_RGB8(248, 248, 240),
};

static const TrainerAuraID sArc1PlayerAuras[] = {
    TRAINER_AURA_FOLLOW_THROUGH, // Tier 0 (Starter awakening)
    TRAINER_AURA_EMPATHY,        // Tier 1 (Route 202 Alphas)
    TRAINER_AURA_BREAKTHROUGH,   // Tier 1 (Route 218 Alphas)
    TRAINER_AURA_FIRST_STRIKE,   // Tier 1 (Route 205 S. Alphas)
    TRAINER_AURA_HIVE_GUARD,     // Tier 2 (Eterna Forest Alphas)
    TRAINER_AURA_LAST_BLOOM,     // Tier 2 (Floaroma Mdw Alphas)
};

#define ARC1_PLAYER_AURA_COUNT ((int)(sizeof(sArc1PlayerAuras) / sizeof(sArc1PlayerAuras[0])))

static const char *const sFallbackUnlockHints[ARC1_PLAYER_AURA_COUNT] = {
    "Floaroma Meadow",
    "Route 202 Alphas",
    "Route 218 Alphas",
    "Route 205 S. Alphas",
    "Eterna Forest Alphas",
    "Floaroma Mdw Alphas",
};

static const char *const sFallbackNames[ARC1_PLAYER_AURA_COUNT] = {
    "Follow Through",
    "Empathy",
    "Breakthrough",
    "First Strike",
    "Hive Guard",
    "Last Bloom",
};

enum TrainerAuraMenuState {
    AURA_MENU_STATE_INIT = 0,
    AURA_MENU_STATE_INPUT,
    AURA_MENU_STATE_CLOSE,
};

typedef struct TrainerAuraMenuEnv {
    Window listWindow;
    Window detailWindow;
    BOOL windowsAdded;
    BOOL wideMode;
    BOOL ownsMovementPause;
    int state;
    int cursor;
} TrainerAuraMenuEnv;

static void AppendAsciiToString(String *dst, const char *ascii)
{
    String_Clear(dst);
    if (ascii == NULL) {
        return;
    }

    for (const char *p = ascii; *p != '\0'; p++) {
        if (dst->size + 2 >= dst->maxSize) {
            break;
        }

        unsigned char ch = (unsigned char)*p;
        charcode_t code = CHAR_SPACE;

        if (ch == 0xC3 && (unsigned char)p[1] == 0xA9) {
            code = CHAR_e_ACUTE;
            p++;
        } else if (ch == 0xC3 && (unsigned char)p[1] == 0x89) {
            code = CHAR_E_ACUTE;
            p++;
        } else if (ch == 0xE2 && (unsigned char)p[1] == 0x89 && (unsigned char)p[2] == 0xA4) {
            String_AppendChar(dst, CHAR_ARROW_LEFT);
            String_AppendChar(dst, CHAR_EQUALS);
            p += 2;
            continue;
        } else if (ch == 0xE2 && (unsigned char)p[1] == 0x80 && ((unsigned char)p[2] == 0x93 || (unsigned char)p[2] == 0x94)) {
            code = CHAR_MINUS;
            p += 2;
        } else if (ch >= 'A' && ch <= 'Z') {
            code = (charcode_t)(CHAR_A + (ch - 'A'));
        } else if (ch >= 'a' && ch <= 'z') {
            code = (charcode_t)(CHAR_a + (ch - 'a'));
        } else if (ch >= '0' && ch <= '9') {
            code = (charcode_t)(CHAR_0 + (ch - '0'));
        } else {
            switch (ch) {
            case ' ':
                code = CHAR_SPACE;
                break;
            case '\n':
                code = CHAR_CR;
                break;
            case '?':
                code = CHAR_QUESTION;
                break;
            case '!':
                code = CHAR_EXCLAMATION;
                break;
            case ':':
                code = CHAR_COLON;
                break;
            case ';':
                code = CHAR_SEMICOLON;
                break;
            case '/':
                code = CHAR_SLASH;
                break;
            case '.':
                code = CHAR_PERIOD;
                break;
            case ',':
                code = CHAR_COMMA;
                break;
            case '\'':
                code = CHAR_SINGLE_QUOTE_CLOSE;
                break;
            case '"':
                code = CHAR_DOUBLE_QUOTE_CLOSE;
                break;
            case '-':
                code = CHAR_MINUS;
                break;
            case '+':
                code = CHAR_PLUS;
                break;
            case '*':
                code = CHAR_ASTERISK;
                break;
            case '(':
                code = CHAR_PAREN_OPEN;
                break;
            case ')':
                code = CHAR_PAREN_CLOSE;
                break;
            case '[':
                code = CHAR_DOUBLE_PAREN_OPEN;
                break;
            case ']':
                code = CHAR_DOUBLE_PAREN_CLOSE;
                break;
            case '<':
                code = CHAR_ARROW_LEFT;
                break;
            case '>':
                code = CHAR_ARROW_RIGHT;
                break;
            case '=':
                code = CHAR_EQUALS;
                break;
            case '&':
                code = CHAR_AMPERSAND;
                break;
            case '#':
                code = CHAR_HASH;
                break;
            case '%':
                code = CHAR_PERCENT;
                break;
            case '_':
                code = CHAR_UNDERSCORE;
                break;
            default:
                code = CHAR_SPACE;
                break;
            }
        }

        String_AppendChar(dst, code);
    }
}

static u32 MeasureAsciiWidth(const char *ascii, enum HeapID heapID)
{
    String *str = String_Init(160, heapID);
    AppendAsciiToString(str, ascii);
    u32 width = Font_CalcStringWidth(FONT_SYSTEM, str, 0);
    String_Free(str);
    return width;
}

static void PrintAscii(Window *window, const char *ascii, u16 x, u16 y, TextColor color, enum HeapID heapID)
{
    String *str = String_Init(160, heapID);
    AppendAsciiToString(str, ascii);
    Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, str, x, y, TEXT_SPEED_NO_TRANSFER, color, NULL);
    String_Free(str);
}

static void PrintAsciiRightAligned(Window *window, const char *ascii, u16 rightX, u16 y, TextColor color, enum HeapID heapID)
{
    String *str = String_Init(96, heapID);
    AppendAsciiToString(str, ascii);
    u32 width = Font_CalcStringWidth(FONT_SYSTEM, str, 0);
    u16 x = (width < rightX) ? (u16)(rightX - width) : 0;
    Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, str, x, y, TEXT_SPEED_NO_TRANSFER, color, NULL);
    String_Free(str);
}

static void PrintAsciiWrapped(Window *window, const char *text, u16 x, u16 y, u16 maxWidthPx, u16 linePitchPx, int maxLines, TextColor color, enum HeapID heapID)
{
    if (text == NULL || text[0] == '\0' || maxLines <= 0) {
        return;
    }

    char lineBuf[128];
    char candBuf[128];
    String *str = String_Init(128, heapID);
    int lineIdx = 0;
    const char *p = text;

    while (*p != '\0' && lineIdx < maxLines) {
        lineBuf[0] = '\0';
        size_t lineLen = 0;

        while (*p == ' ') {
            p++;
        }

        while (*p != '\0' && *p != '\n') {
            const char *wordStart = p;
            while (*p != '\0' && *p != ' ' && *p != '\n') {
                p++;
            }

            size_t wordLen = (size_t)(p - wordStart);
            if (wordLen == 0) {
                break;
            }

            if (wordLen > sizeof(candBuf) - 2) {
                wordLen = sizeof(candBuf) - 2;
            }

            size_t candLen = 0;
            if (lineLen > 0) {
                if (lineLen + 1 + wordLen >= sizeof(candBuf)) {
                    p = wordStart;
                    break;
                }
                memcpy(candBuf, lineBuf, lineLen);
                candBuf[lineLen] = ' ';
                memcpy(candBuf + lineLen + 1, wordStart, wordLen);
                candLen = lineLen + 1 + wordLen;
            } else {
                memcpy(candBuf, wordStart, wordLen);
                candLen = wordLen;
            }
            candBuf[candLen] = '\0';

            AppendAsciiToString(str, candBuf);
            u32 candWidth = Font_CalcStringWidth(FONT_SYSTEM, str, 0);

            if (candWidth <= maxWidthPx || lineLen == 0) {
                memcpy(lineBuf, candBuf, candLen + 1);
                lineLen = candLen;
                while (*p == ' ') {
                    p++;
                }
            } else {
                p = wordStart;
                break;
            }
        }

        if (*p == '\n') {
            p++;
        }

        if (lineLen > 0) {
            AppendAsciiToString(str, lineBuf);
            Text_AddPrinterWithParamsAndColor(
                window,
                FONT_SYSTEM,
                str,
                x,
                (u16)(y + lineIdx * linePitchPx),
                TEXT_SPEED_NO_TRANSFER,
                color,
                NULL);
            lineIdx++;
        }
    }

    String_Free(str);
}

// Draws a crisp 5x7 Platinum pixel-art '>' selection arrow.
static void DrawCursorArrow(Window *window, u16 x, u16 y, u8 fgColor, u8 shadowColor)
{
    static const u8 sWidths[7] = { 1, 2, 3, 4, 3, 2, 1 };

    for (u16 row = 0; row < 7; row++) {
        Window_FillRectWithColor(window, shadowColor, (u16)(x + 1), (u16)(y + row + 1), sWidths[row], 1);
    }

    for (u16 row = 0; row < 7; row++) {
        Window_FillRectWithColor(window, fgColor, x, (u16)(y + row), sWidths[row], 1);
    }
}

// Draws a crisp 5x5 gold equipped star pip.
static void DrawStarPip(Window *window, u16 x, u16 y)
{
    Window_FillRectWithColor(window, AURA_COL_GOLD_DARK, (u16)(x + 2), y, 1, 5);
    Window_FillRectWithColor(window, AURA_COL_GOLD_DARK, x, (u16)(y + 2), 5, 1);
    Window_FillRectWithColor(window, AURA_COL_GOLD, (u16)(x + 2), (u16)(y + 1), 1, 3);
    Window_FillRectWithColor(window, AURA_COL_GOLD, (u16)(x + 1), (u16)(y + 2), 3, 1);
    Window_FillRectWithColor(window, AURA_COL_HEADER_FG, (u16)(x + 2), (u16)(y + 2), 1, 1);
}

// Draws a 9x9 pixel-art Aura crystal emblem tinted with fillColor.
static void DrawAuraEmblem(Window *window, u16 x, u16 y, u8 fillColor, BOOL unlocked)
{
    static const u8 sOuterSpan[9] = { 1, 3, 5, 7, 9, 7, 5, 3, 1 };
    static const u8 sInnerSpan[7] = { 1, 3, 5, 7, 5, 3, 1 };

    for (u16 row = 0; row < 9; row++) {
        u16 w = sOuterSpan[row];
        u16 ox = (u16)(x + (9 - w) / 2);
        Window_FillRectWithColor(window, AURA_COL_HEADER_SH, ox, (u16)(y + row), w, 1);
    }

    for (u16 row = 0; row < 7; row++) {
        u16 w = sInnerSpan[row];
        u16 ox = (u16)(x + (9 - w) / 2);
        Window_FillRectWithColor(window, fillColor, ox, (u16)(y + 1 + row), w, 1);
    }

    if (unlocked) {
        Window_FillRectWithColor(window, AURA_COL_HEADER_FG, (u16)(x + 3), (u16)(y + 3), 2, 1);
        Window_FillRectWithColor(window, AURA_COL_HEADER_FG, (u16)(x + 3), (u16)(y + 4), 1, 1);
    }
}

static const char *GetAuraDisplayName(int index, const TrainerAuraDef *def)
{
    if (def != NULL && def->name != NULL && def->name[0] != '\0') {
        return def->name;
    }

    return sFallbackNames[index];
}

static const char *GetAuraUnlockHint(int index, const TrainerAuraDef *def)
{
    if (def != NULL && def->unlockSource != NULL && def->unlockSource[0] != '\0') {
        return def->unlockSource;
    }

    return sFallbackUnlockHints[index];
}

static void LoadAuraMenuPalette(FieldSystem *fieldSystem, TrainerAuraID selectedID, TrainerAuraID equippedID)
{
    u16 palette[SLOTS_PER_PALETTE];
    memcpy(palette, sBasePalette, sizeof(palette));

    const TrainerAuraDef *selDef = TrainerAura_GetDef(selectedID);
    if (selDef != NULL && selDef->badgeColorRgb555 != 0) {
        palette[AURA_COL_BADGE_CUR] = selDef->badgeColorRgb555;
    }

    const TrainerAuraDef *eqDef = TrainerAura_GetDef(equippedID);
    if (eqDef != NULL && eqDef->badgeColorRgb555 != 0) {
        palette[AURA_COL_BADGE_EQ] = eqDef->badgeColorRgb555;
    }

    Bg_LoadPalette(BG_LAYER_MAIN_3, palette, sizeof(palette), PLTT_OFFSET(AURA_MENU_PALETTE_SLOT));
    (void)fieldSystem;
}

static void RedrawListWindow(FieldSystem *fieldSystem, TrainerAuraMenuEnv *env)
{
    SaveData *saveData = fieldSystem->saveData;
    TrainerAuraID equippedID = TrainerAura_GetEquipped(saveData);
    int unlockedTier = TrainerAura_GetUnlockedTier(saveData);
    int unlockedCount = TrainerAura_GetUnlockedCount(saveData);
    if (unlockedTier < 0) {
        unlockedTier = 0;
    }
    if (unlockedCount < 0) {
        unlockedCount = 0;
    }
    if (unlockedCount > ARC1_PLAYER_AURA_COUNT) {
        unlockedCount = ARC1_PLAYER_AURA_COUNT;
    }

    Window *win = &env->listWindow;
    u16 winW = (u16)(Window_GetWidth(win) * TILE_WIDTH_PIXELS);
    Window_FillTilemap(win, AURA_COL_BG);

    TextColor colHeaderWhite = TEXT_COLOR(AURA_COL_HEADER_FG, AURA_COL_HEADER_SH, AURA_COL_TRANS);
    TextColor colHeaderGold = TEXT_COLOR(AURA_COL_GOLD, AURA_COL_HEADER_SH, AURA_COL_TRANS);
    TextColor colBody = TEXT_COLOR(AURA_COL_TEXT_DARK, AURA_COL_TEXT_SHADOW, AURA_COL_TRANS);
    TextColor colMuted = TEXT_COLOR(AURA_COL_MUTED, AURA_COL_TEXT_SHADOW, AURA_COL_TRANS);
    TextColor colPill = TEXT_COLOR(AURA_COL_HEADER_FG, AURA_COL_HEADER_SH, AURA_COL_TRANS);

    u16 headerH = env->wideMode ? 18 : 15;
    u16 headerTextY = env->wideMode ? 2 : 0;
    Window_FillRectWithColor(win, AURA_COL_HEADER_BG, 0, 0, winW, headerH);
    Window_FillRectWithColor(win, AURA_COL_ROW_SEL_BDR, 0, (u16)(headerH - 1), winW, 1);

    char countBuf[32];
    if (env->wideMode) {
        PrintAscii(win, "AURAS", 5, headerTextY, colHeaderWhite, HEAP_ID_FIELD2);
        snprintf(countBuf, sizeof(countBuf), "T%d %d/%d", unlockedTier, unlockedCount, ARC1_PLAYER_AURA_COUNT);
    } else {
        PrintAscii(win, "TRAINER AURAS", 5, headerTextY, colHeaderWhite, HEAP_ID_FIELD2);
        snprintf(countBuf, sizeof(countBuf), "T%d  %d/%d UNLOCKED", unlockedTier, unlockedCount, ARC1_PLAYER_AURA_COUNT);
    }
    PrintAsciiRightAligned(win, countBuf, (u16)(winW - 4), headerTextY, colHeaderGold, HEAP_ID_FIELD2);

    u16 startY = env->wideMode ? 20 : 17;
    u16 rowPitch = env->wideMode ? 18 : 13;
    u16 rowBoxH = env->wideMode ? 17 : 13;

    for (int i = 0; i < ARC1_PLAYER_AURA_COUNT; i++) {
        TrainerAuraID id = sArc1PlayerAuras[i];
        const TrainerAuraDef *def = TrainerAura_GetDef(id);
        BOOL unlocked = TrainerAura_IsUnlocked(saveData, id);
        BOOL equipped = unlocked && (id == equippedID);
        BOOL selected = (i == env->cursor);
        u16 rowY = (u16)(startY + i * rowPitch);

        if (selected) {
            Window_FillRectWithColor(win, AURA_COL_ROW_SEL_BDR, 1, rowY, (u16)(winW - 2), rowBoxH);
            Window_FillRectWithColor(win, AURA_COL_ROW_SEL, 2, (u16)(rowY + 1), (u16)(winW - 4), (u16)(rowBoxH - 2));
            DrawCursorArrow(win, 4, (u16)(rowY + (env->wideMode ? 5 : 3)), AURA_COL_HEADER_BG, AURA_COL_TEXT_SHADOW);
        }

        const char *label = unlocked ? GetAuraDisplayName(i, def) : "???";
        u16 textY = env->wideMode ? (u16)(rowY + 1) : (u16)(rowY - 1);
        PrintAscii(win, label, 13, textY, unlocked ? colBody : colMuted, HEAP_ID_FIELD2);

        if (equipped) {
            u16 pillW = 22;
            u16 pillH = env->wideMode ? 13 : 11;
            u16 pillX = (u16)(winW - pillW - 4);
            u16 pillY = (u16)(rowY + (rowBoxH - pillH) / 2);

            DrawStarPip(win, (u16)(pillX - 7), (u16)(rowY + (rowBoxH - 5) / 2));
            Window_FillRectWithColor(win, AURA_COL_EQUIP_BG, pillX, pillY, pillW, pillH);

            u32 onW = MeasureAsciiWidth("ON", HEAP_ID_FIELD2);
            u16 onX = (u16)(pillX + (onW < pillW ? (pillW - onW) / 2 : 2));
            u16 onY = env->wideMode ? (u16)(pillY - 1) : (u16)(pillY - 2);
            PrintAscii(win, "ON", onX, onY, colPill, HEAP_ID_FIELD2);
        } else if (!unlocked && def != NULL && def->tier > 0) {
            char tierTag[8];
            snprintf(tierTag, sizeof(tierTag), "T%u", (unsigned)def->tier);
            PrintAsciiRightAligned(win, tierTag, (u16)(winW - 5), textY, colMuted, HEAP_ID_FIELD2);
        }
    }

    Window_ScheduleCopyToVRAM(win);
}

static void RedrawDetailWindow(FieldSystem *fieldSystem, TrainerAuraMenuEnv *env)
{
    SaveData *saveData = fieldSystem->saveData;
    TrainerAuraID id = sArc1PlayerAuras[env->cursor];
    TrainerAuraID equippedID = TrainerAura_GetEquipped(saveData);
    const TrainerAuraDef *def = TrainerAura_GetDef(id);
    BOOL unlocked = TrainerAura_IsUnlocked(saveData, id);
    BOOL equipped = unlocked && (id == equippedID);
    BOOL tierOpen = (def != NULL) && TrainerAura_IsTierUnlocked(saveData, def->tier);

    Window *win = &env->detailWindow;
    u16 winW = (u16)(Window_GetWidth(win) * TILE_WIDTH_PIXELS);
    u16 winH = (u16)(Window_GetHeight(win) * TILE_HEIGHT_PIXELS);
    Window_FillTilemap(win, AURA_COL_BG);

    TextColor colHeaderWhite = TEXT_COLOR(AURA_COL_HEADER_FG, AURA_COL_HEADER_SH, AURA_COL_TRANS);
    TextColor colHeaderGold = TEXT_COLOR(AURA_COL_GOLD, AURA_COL_HEADER_SH, AURA_COL_TRANS);
    TextColor colHeaderMint = TEXT_COLOR(AURA_COL_ROW_SEL, AURA_COL_HEADER_SH, AURA_COL_TRANS);
    TextColor colLabel = TEXT_COLOR(AURA_COL_HEADER_BG, AURA_COL_TEXT_SHADOW, AURA_COL_TRANS);
    TextColor colBody = TEXT_COLOR(AURA_COL_TEXT_DARK, AURA_COL_TEXT_SHADOW, AURA_COL_TRANS);
    TextColor colMuted = TEXT_COLOR(AURA_COL_MUTED, AURA_COL_TEXT_SHADOW, AURA_COL_TRANS);

    const char *title = unlocked ? GetAuraDisplayName(env->cursor, def) : "???";
    char progressBuf[96];
    TrainerAura_FormatUnlockProgress(saveData, id, progressBuf, (int)sizeof(progressBuf));
    const char *unlockText = (progressBuf[0] != '\0') ? progressBuf : GetAuraUnlockHint(env->cursor, def);
    const char *summary = (def != NULL && def->summary != NULL && def->summary[0] != '\0')
        ? def->summary
        : "Passive Trainer Aura bonus active in battle.";

    if (env->wideMode) {
        Window_FillRectWithColor(win, AURA_COL_HEADER_BG, 0, 0, winW, 18);
        Window_FillRectWithColor(win, AURA_COL_ROW_SEL_BDR, 0, 17, winW, 1);

        DrawAuraEmblem(win, 4, 4, unlocked ? AURA_COL_BADGE_CUR : AURA_COL_MUTED, unlocked);
        PrintAscii(win, title, 16, 2, colHeaderWhite, HEAP_ID_FIELD2);

        if (equipped) {
            PrintAsciiRightAligned(win, "ON", (u16)(winW - 4), 2, colHeaderGold, HEAP_ID_FIELD2);
        } else if (!unlocked) {
            PrintAsciiRightAligned(win, "LOCKED", (u16)(winW - 4), 2, colHeaderMint, HEAP_ID_FIELD2);
        }

        if (unlocked) {
            PrintAscii(win, "EFFECT", 4, 19, colLabel, HEAP_ID_FIELD2);
            PrintAsciiWrapped(win, summary, 4, 32, (u16)(winW - 8), 13, 3, colBody, HEAP_ID_FIELD2);
        } else {
            char lockHeader[32];
            if (def != NULL && def->tier > 0) {
                snprintf(lockHeader, sizeof(lockHeader), "TIER %u AURA", (unsigned)def->tier);
            } else {
                snprintf(lockHeader, sizeof(lockHeader), "LOCKED AURA");
            }
            PrintAscii(win, lockHeader, 4, 19, colMuted, HEAP_ID_FIELD2);
            PrintAsciiWrapped(
                win,
                "Unlock this Aura to equip it in battle.",
                4,
                32,
                (u16)(winW - 8),
                12,
                2,
                colMuted,
                HEAP_ID_FIELD2);
        }

        Window_FillRectWithColor(win, AURA_COL_DIVIDER, 4, 72, (u16)(winW - 8), 1);

        const char *progressHeader = unlocked
            ? "UNLOCKED VIA"
            : (tierOpen ? "ALPHA PROGRESS" : "TIER LOCKED");
        PrintAscii(win, progressHeader, 4, 74, colLabel, HEAP_ID_FIELD2);
        PrintAsciiWrapped(win, unlockText, 4, 86, (u16)(winW - 8), 12, 2, colBody, HEAP_ID_FIELD2);

        // Footer controls strip
        Window_FillRectWithColor(win, AURA_COL_DIVIDER, 0, (u16)(winH - 14), winW, 1);
        Window_FillRectWithColor(win, AURA_COL_ROW_SEL, 0, (u16)(winH - 13), winW, 13);

        const char *leftHint = !unlocked ? "Locked" : (equipped ? "Equipped" : "A:Equip");
        PrintAscii(win, leftHint, 5, (u16)(winH - 14), unlocked ? colLabel : colMuted, HEAP_ID_FIELD2);
        PrintAsciiRightAligned(win, "B/X:Close", (u16)(winW - 4), (u16)(winH - 14), colBody, HEAP_ID_FIELD2);
    } else {
        // 4:3 compact bottom detail panel (224x56 px)
        Window_FillRectWithColor(win, AURA_COL_HEADER_BG, 0, 0, winW, 15);
        Window_FillRectWithColor(win, AURA_COL_ROW_SEL_BDR, 0, 14, winW, 1);

        DrawAuraEmblem(win, 4, 3, unlocked ? AURA_COL_BADGE_CUR : AURA_COL_MUTED, unlocked);
        PrintAscii(win, unlocked ? title : "??? (Locked)", 17, 0, colHeaderWhite, HEAP_ID_FIELD2);

        if (equipped) {
            PrintAsciiRightAligned(win, "EQUIPPED", (u16)(winW - 4), 0, colHeaderGold, HEAP_ID_FIELD2);
        } else if (unlocked) {
            PrintAsciiRightAligned(win, "A:Equip", (u16)(winW - 4), 0, colHeaderMint, HEAP_ID_FIELD2);
        } else if (def != NULL && def->tier > 0) {
            char tierLock[16];
            snprintf(tierLock, sizeof(tierLock), "T%u LOCKED", (unsigned)def->tier);
            PrintAsciiRightAligned(win, tierLock, (u16)(winW - 4), 0, colHeaderMint, HEAP_ID_FIELD2);
        } else {
            PrintAsciiRightAligned(win, "LOCKED", (u16)(winW - 4), 0, colHeaderMint, HEAP_ID_FIELD2);
        }

        if (unlocked) {
            PrintAsciiWrapped(win, summary, 4, 16, (u16)(winW - 8), 13, 2, colBody, HEAP_ID_FIELD2);
        } else {
            PrintAsciiWrapped(win, unlockText, 4, 16, (u16)(winW - 8), 13, 2, colBody, HEAP_ID_FIELD2);
        }

        Window_FillRectWithColor(win, AURA_COL_DIVIDER, 0, 42, winW, 1);
        Window_FillRectWithColor(win, AURA_COL_ROW_SEL, 0, 43, winW, 13);

        if (unlocked) {
            PrintAsciiWrapped(win, unlockText, 4, 42, (u16)(winW - 68), 13, 1, colMuted, HEAP_ID_FIELD2);
        } else {
            PrintAscii(win, "Unlock to equip", 4, 42, colMuted, HEAP_ID_FIELD2);
        }
        PrintAsciiRightAligned(win, "B/X:Close", (u16)(winW - 4), 42, colBody, HEAP_ID_FIELD2);
    }

    Window_ScheduleCopyToVRAM(win);
}

static void RedrawAll(FieldSystem *fieldSystem, TrainerAuraMenuEnv *env)
{
    TrainerAuraID selectedID = sArc1PlayerAuras[env->cursor];
    TrainerAuraID equippedID = TrainerAura_GetEquipped(fieldSystem->saveData);

    LoadAuraMenuPalette(fieldSystem, selectedID, equippedID);
    RedrawListWindow(fieldSystem, env);
    RedrawDetailWindow(fieldSystem, env);
}

static void TryEquipSelected(FieldSystem *fieldSystem, TrainerAuraMenuEnv *env)
{
    TrainerAuraID id = sArc1PlayerAuras[env->cursor];
    if (TrainerAura_IsUnlocked(fieldSystem->saveData, id)) {
        TrainerAura_SetEquipped(fieldSystem->saveData, id);
        Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
        RedrawAll(fieldSystem, env);
    } else {
        Sound_PlayEffect(SEQ_SE_DP_BOX03_sseq);
    }
}

static void InitWindows(FieldSystem *fieldSystem, TrainerAuraMenuEnv *env)
{
    BOOL bgIsWide = (fieldSystem->bgConfig->bgs[BG_LAYER_MAIN_3].screenSize == BG_SCREEN_SIZE_512x256);
    env->wideMode = SIM_Wide_IsWideLayout() && bgIsWide;

    if (env->wideMode) {
        int dummyX = 0;
        int dummyY = 0;
        SIM_Wide_SetWide2DWidth(AURA_MENU_WIDE_WIDTH_PX);
        SIM_Wide_SetMainTouchEnabled(1);
        while (SIM_Wide_PollMainTouch(&dummyX, &dummyY)) {
        }
    }

    Window_Init(&env->listWindow);
    Window_Init(&env->detailWindow);

    if (env->wideMode) {
        u16 detailBase = AURA_MENU_BASE_TILE + (AURA_WIDE_LIST_W * AURA_WIDE_LIST_H);
        Window_Add(
            fieldSystem->bgConfig,
            &env->listWindow,
            BG_LAYER_MAIN_3,
            AURA_WIDE_LIST_X,
            AURA_WIDE_LIST_Y,
            AURA_WIDE_LIST_W,
            AURA_WIDE_LIST_H,
            AURA_MENU_PALETTE_SLOT,
            AURA_MENU_BASE_TILE);
        Window_Add(
            fieldSystem->bgConfig,
            &env->detailWindow,
            BG_LAYER_MAIN_3,
            AURA_WIDE_DETAIL_X,
            AURA_WIDE_DETAIL_Y,
            AURA_WIDE_DETAIL_W,
            AURA_WIDE_DETAIL_H,
            AURA_MENU_PALETTE_SLOT,
            detailBase);
    } else {
        u16 detailBase = AURA_MENU_BASE_TILE + (AURA_STD_LIST_W * AURA_STD_LIST_H);
        Window_Add(
            fieldSystem->bgConfig,
            &env->listWindow,
            BG_LAYER_MAIN_3,
            AURA_STD_LIST_X,
            AURA_STD_LIST_Y,
            AURA_STD_LIST_W,
            AURA_STD_LIST_H,
            AURA_MENU_PALETTE_SLOT,
            AURA_MENU_BASE_TILE);
        Window_Add(
            fieldSystem->bgConfig,
            &env->detailWindow,
            BG_LAYER_MAIN_3,
            AURA_STD_DETAIL_X,
            AURA_STD_DETAIL_Y,
            AURA_STD_DETAIL_W,
            AURA_STD_DETAIL_H,
            AURA_MENU_PALETTE_SLOT,
            detailBase);
    }

    env->windowsAdded = TRUE;

    LoadStandardWindowGraphics(
        fieldSystem->bgConfig,
        BG_LAYER_MAIN_3,
        BASE_TILE_STANDARD_WINDOW_FRAME,
        FIELD_WINDOW_PALETTE_INDEX,
        STANDARD_WINDOW_FIELD,
        HEAP_ID_FIELD2);
    Window_DrawStandardFrame(&env->listWindow, TRUE, BASE_TILE_STANDARD_WINDOW_FRAME, FIELD_WINDOW_PALETTE_INDEX);
    Window_DrawStandardFrame(&env->detailWindow, TRUE, BASE_TILE_STANDARD_WINDOW_FRAME, FIELD_WINDOW_PALETTE_INDEX);

    // Default cursor to currently equipped Aura (or first unlocked Aura).
    TrainerAuraID equippedID = TrainerAura_GetEquipped(fieldSystem->saveData);
    env->cursor = 0;
    BOOL foundEquipped = FALSE;

    for (int i = 0; i < ARC1_PLAYER_AURA_COUNT; i++) {
        if (sArc1PlayerAuras[i] == equippedID && TrainerAura_IsUnlocked(fieldSystem->saveData, equippedID)) {
            env->cursor = i;
            foundEquipped = TRUE;
            break;
        }
    }

    if (!foundEquipped) {
        for (int i = 0; i < ARC1_PLAYER_AURA_COUNT; i++) {
            if (TrainerAura_IsUnlocked(fieldSystem->saveData, sArc1PlayerAuras[i])) {
                env->cursor = i;
                break;
            }
        }
    }

    RedrawAll(fieldSystem, env);
}

static void CloseWindows(FieldSystem *fieldSystem, TrainerAuraMenuEnv *env)
{
    if (env->windowsAdded) {
        Window_EraseStandardFrame(&env->listWindow, TRUE);
        Window_Remove(&env->listWindow);
        Window_EraseStandardFrame(&env->detailWindow, TRUE);
        Window_Remove(&env->detailWindow);
        Bg_ScheduleTilemapTransfer(fieldSystem->bgConfig, BG_LAYER_MAIN_3);
        env->windowsAdded = FALSE;
    }

    if (env->wideMode) {
        SIM_Wide_SetMainTouchEnabled(0);
        SIM_Wide_SetWide2DWidth(0);
        env->wideMode = FALSE;
    }
}

static BOOL HandleWideTouch(FieldSystem *fieldSystem, TrainerAuraMenuEnv *env)
{
    if (!env->wideMode) {
        return FALSE;
    }

    int tx = 0;
    int ty = 0;
    if (!SIM_Wide_PollMainTouch(&tx, &ty)) {
        return FALSE;
    }

    int listLeft = AURA_WIDE_LIST_X * TILE_WIDTH_PIXELS;
    int listTop = AURA_WIDE_LIST_Y * TILE_HEIGHT_PIXELS;
    int listW = AURA_WIDE_LIST_W * TILE_WIDTH_PIXELS;
    int listH = AURA_WIDE_LIST_H * TILE_HEIGHT_PIXELS;

    int detailLeft = AURA_WIDE_DETAIL_X * TILE_WIDTH_PIXELS;
    int detailTop = AURA_WIDE_DETAIL_Y * TILE_HEIGHT_PIXELS;
    int detailW = AURA_WIDE_DETAIL_W * TILE_WIDTH_PIXELS;
    int detailH = AURA_WIDE_DETAIL_H * TILE_HEIGHT_PIXELS;

    // Click inside Aura list rows
    if (tx >= listLeft && tx < listLeft + listW && ty >= listTop + 20 && ty < listTop + 20 + ARC1_PLAYER_AURA_COUNT * 18) {
        int hit = (ty - (listTop + 20)) / 18;
        if (hit >= 0 && hit < ARC1_PLAYER_AURA_COUNT) {
            if (hit != env->cursor) {
                env->cursor = hit;
                Sound_PlayEffect(SEQ_SE_DP_SELECT78_sseq);
                RedrawAll(fieldSystem, env);
            } else {
                TryEquipSelected(fieldSystem, env);
            }
        }
        return FALSE;
    }

    // Click on bottom footer strip of detail window
    if (tx >= detailLeft && tx < detailLeft + detailW && ty >= detailTop + detailH - 14 && ty < detailTop + detailH) {
        if (tx >= detailLeft + detailW / 2) {
            Sound_PlayEffect(SE_CONFIRM_sseq_3);
            return TRUE;
        }
        TryEquipSelected(fieldSystem, env);
        return FALSE;
    }

    // Click completely outside both framed panels closes the modal
    BOOL inListFrame = (tx >= listLeft - 8 && tx < listLeft + listW + 8 && ty >= listTop - 8 && ty < listTop + listH + 8);
    BOOL inDetailFrame = (tx >= detailLeft - 8 && tx < detailLeft + detailW + 8 && ty >= detailTop - 8 && ty < detailTop + detailH + 8);
    if (!inListFrame && !inDetailFrame) {
        Sound_PlayEffect(SE_CONFIRM_sseq_3);
        return TRUE;
    }

    return FALSE;
}

static BOOL FieldTask_TrainerAuraMenuMain(FieldTask *task)
{
    FieldSystem *fieldSystem = FieldTask_GetFieldSystem(task);
    TrainerAuraMenuEnv *env = FieldTask_GetEnv(task);

    switch (env->state) {
    case AURA_MENU_STATE_INIT:
        InitWindows(fieldSystem, env);
        env->state = AURA_MENU_STATE_INPUT;
        return FALSE;

    case AURA_MENU_STATE_INPUT:
        if (JOY_NEW(PAD_BUTTON_B | PAD_BUTTON_X)) {
            Sound_PlayEffect(SE_CONFIRM_sseq_3);
            env->state = AURA_MENU_STATE_CLOSE;
            break;
        }

        if (JOY_REPEAT(PAD_KEY_UP)) {
            env->cursor = (env->cursor + ARC1_PLAYER_AURA_COUNT - 1) % ARC1_PLAYER_AURA_COUNT;
            Sound_PlayEffect(SEQ_SE_DP_SELECT78_sseq);
            RedrawAll(fieldSystem, env);
            return FALSE;
        }

        if (JOY_REPEAT(PAD_KEY_DOWN)) {
            env->cursor = (env->cursor + 1) % ARC1_PLAYER_AURA_COUNT;
            Sound_PlayEffect(SEQ_SE_DP_SELECT78_sseq);
            RedrawAll(fieldSystem, env);
            return FALSE;
        }

        if (JOY_NEW(PAD_BUTTON_A)) {
            TryEquipSelected(fieldSystem, env);
            return FALSE;
        }

        if (HandleWideTouch(fieldSystem, env)) {
            env->state = AURA_MENU_STATE_CLOSE;
            break;
        }

        return FALSE;

    case AURA_MENU_STATE_CLOSE:
        break;
    }

    CloseWindows(fieldSystem, env);

    BOOL unpause = env->ownsMovementPause;
    Heap_Free(env);

    if (unpause) {
        MapObjectMan_UnpauseAllMovement(fieldSystem->mapObjMan);
    }

    return TRUE;
}

void FieldTask_OpenTrainerAuraMenu(FieldSystem *fieldSystem)
{
    TrainerAuraMenuEnv *env = Heap_Alloc(HEAP_ID_FIELD2, sizeof(TrainerAuraMenuEnv));
    memset(env, 0, sizeof(*env));
    env->state = AURA_MENU_STATE_INIT;

    if (fieldSystem->task != NULL) {
        env->ownsMovementPause = FALSE;
        FieldTask_InitCall(fieldSystem->task, FieldTask_TrainerAuraMenuMain, env);
    } else {
        env->ownsMovementPause = TRUE;
        MapObjectMan_PauseAllMovement(fieldSystem->mapObjMan);
        Sound_PlayEffect(SEQ_SE_DP_WIN_OPEN_sseq);
        FieldSystem_CreateTask(fieldSystem, FieldTask_TrainerAuraMenuMain, env);
    }
}
