#include "render_text.h"

#include <nitro.h>
#include <string.h>

#include "constants/charcode.h"

#include "battle/battle_gen5_dialogue.h"
#include "bg_window.h"
#include "charcode.h"
#include "font.h"
#include "port/hirestext.h"
#include "render_text.h"
#include "sound_playback.h"
#include "system.h"
#include "text.h"

#define SPEED_UP_ON_TOUCH_PRESS (gSystem.touchPressed && sRenderControlFlags.speedUpOnTouch)
#define SPEED_UP_ON_TOUCH_HOLD  (gSystem.touchHeld && sRenderControlFlags.speedUpOnTouch)

typedef struct RenderControlFlags {
    u8 canABSpeedUpPrint : 1;
    u8 pressFinishesPage : 1; // port: a press fast-forwards to the end of the page (battle)
    u8 autoScroll : 1;
    u8 : 1;
    u8 speedUpOnTouch : 1;
    u8 speedUpAutoScroll : 1;
    u8 speedUpBattle : 1;
    u8 waitBattle : 1;
} RenderControlFlags;

static RenderControlFlags sRenderControlFlags;

// ---- Hi-res text prototype (hiresui): report dialogue glyphs to the
// simulator overlay. The DS tile rendering below is untouched; this only
// mirrors it. Scope: FONT_MESSAGE on a wide main-screen window (the field
// and battle dialogue box). BG scroll offsets are assumed 0 (true for the
// dialogue BGs); the 200% glyph-table scale mode is not mirrored.
static BOOL HiRes_IsDialogueWindow(TextPrinter *printer)
{
    Window *window = printer->template.window;

    if (!HiResText_IsEnabled() || window == NULL) {
        return FALSE;
    }
    if (BattleGen5Dialogue_ShouldSuppressWindow(window)) {
        return FALSE;
    }
    if (printer->template.fontID != FONT_MESSAGE) {
        return FALSE;
    }
    if (window->bgLayer > BG_LAYER_MAIN_3 || window->width < 16) {
        return FALSE;
    }
    return TRUE;
}

static void HiRes_WindowRect(TextPrinter *printer, int *x, int *y, int *w, int *h)
{
    Window *window = printer->template.window;

    *x = window->tilemapLeft * 8;
    *y = window->tilemapTop * 8;
    *w = window->width * 8;
    *h = window->height * 8;
}

static void HiRes_ClearWindow(TextPrinter *printer)
{
    int x, y, w, h;

    if (!HiRes_IsDialogueWindow(printer)) {
        return;
    }
    HiRes_WindowRect(printer, &x, &y, &w, &h);
    HiResText_ClearRect(0, x, y, w, h);
}

enum RenderState {
    RENDER_STATE_HANDLE_CHAR = 0,
    RENDER_STATE_WAIT,
    RENDER_STATE_CLEAR,
    RENDER_STATE_START_SCROLL,
    RENDER_STATE_SCROLL,
    RENDER_STATE_DUMMY,
    RENDER_STATE_PAUSE,
};

enum RenderResult RenderText(TextPrinter *printer)
{
    TextPrinterSubstruct *substruct = (TextPrinterSubstruct *)printer->substruct;
    charcode_t currChar;

    switch (printer->state) {
    case RENDER_STATE_HANDLE_CHAR:
#ifdef SDK_PORT
        // On the DS the print tasks run twice per 30 Hz logic frame, so a press always
        // reached a call with a non-zero delay. With 60 Hz logic they run once per
        // frame and a press on the frame the delay ran out was dropped: take it here.
        // The press that started this message (it continued the last one) does not count.
        if (!JOY_NEW(PAD_BUTTON_A | PAD_BUTTON_B) && !gSystem.touchPressed) {
            substruct->pressAtStart = FALSE;
        }
        if (printer->textSpeedBottom != 0
            && sRenderControlFlags.canABSpeedUpPrint
            && !substruct->pressAtStart
            && (JOY_NEW(PAD_BUTTON_A | PAD_BUTTON_B) || SPEED_UP_ON_TOUCH_PRESS)) {
            substruct->speedUp = TRUE;
            if (sRenderControlFlags.pressFinishesPage) {
                substruct->fastForward = TRUE;
            }
        }
#endif

        if ((JOY_HELD(PAD_BUTTON_A | PAD_BUTTON_B) && substruct->speedUp) || SPEED_UP_ON_TOUCH_HOLD
#ifdef SDK_PORT
            || substruct->fastForward
#endif
        ) {
            printer->delayCounter = 0;

            if (printer->textSpeedBottom != 0) {
                sRenderControlFlags.speedUpBattle = TRUE;
            }
        }

        if (printer->delayCounter && printer->textSpeedBottom) {
            printer->delayCounter--;

            if (sRenderControlFlags.canABSpeedUpPrint
                && (JOY_NEW(PAD_BUTTON_A | PAD_BUTTON_B) || SPEED_UP_ON_TOUCH_PRESS)) {
                substruct->speedUp = TRUE;
                printer->delayCounter = 0;
            }

            return RENDER_UPDATE;
        }

        printer->delayCounter = printer->textSpeedBottom;
        currChar = *printer->template.toPrint.raw;
        printer->template.toPrint.raw++;

        GF_ASSERT(currChar != CHAR_COMPRESSED_MARK);

        switch (currChar) {
        case CHAR_EOS:
            HiRes_ClearWindow(printer);
            return RENDER_FINISH;

        case CHAR_CR:
            printer->template.currX = printer->template.x;
            printer->template.currY += Font_GetAttribute(printer->template.fontID, 1) + printer->template.lineSpacing;
            return RENDER_REPEAT;

        case CHAR_PLACEHOLDER_BEGIN:
            printer->template.toPrint.raw++;
            return RENDER_REPEAT;

        case CHAR_FORMAT_ARG:
            printer->template.toPrint.raw--;
            currChar = CharCode_FormatArgType(printer->template.toPrint.raw);

            switch (currChar) {
            case CHAR_CONTROL_SET_COLOR: {
                u16 color = CharCode_FormatArgParam(printer->template.toPrint.raw, 0);

                if (color == CHAR_CONTROL_SET_COLOR_FROM_CACHE) {
                    u8 cacheColor = printer->template.cacheColor;

                    printer->template.cacheColor = (printer->template.fgColor - 1) / 2 + COLOR_CACHE_OFFSET;

                    if (!COLOR_CACHE_IS_VALID(cacheColor)) {
                        break;
                    }

                    color = cacheColor - COLOR_CACHE_OFFSET;
                } else if (color >= COLOR_CACHE_OFFSET) {
                    printer->template.cacheColor = color;
                    break;
                }

                printer->template.fgColor = color * 2 + 1;
                printer->template.shadowColor = color * 2 + 2;

                Text_GenerateFontHalfRowLookupTable(printer->template.fgColor, printer->template.bgColor, printer->template.shadowColor);
            } break;

            case CHAR_CONTROL_SCREEN_INDICATOR: {
                // 0 -> touch the bottom screen
                // 1 -> look at the bottom screen
                // 2 -> respond to the top screen
                // 3 -> look at the top screen
                u16 screen = CharCode_FormatArgParam(printer->template.toPrint.raw, 0);
                Text_RenderScreenIndicator(printer, printer->template.currX, printer->template.currY, screen);

                if (printer->textSpeedTop != 0
                    && !BattleGen5Dialogue_ShouldSuppressWindow(printer->template.window)) {
                    Window_CopyToVRAM(printer->template.window);
                }
            } break;

            case CHAR_CONTROL_PAUSE: {
                printer->delayCounter = CharCode_FormatArgParam(printer->template.toPrint.raw, 0);
                printer->template.toPrint.raw = CharCode_SkipFormatArg(printer->template.toPrint.raw);
                printer->state = RENDER_STATE_PAUSE;
                return RENDER_UPDATE;
            } break;

            case CHAR_CONTROL_CALLBACK:
                printer->callbackParam = CharCode_FormatArgParam(printer->template.toPrint.raw, 0);
                printer->template.toPrint.raw = CharCode_SkipFormatArg(printer->template.toPrint.raw);
                return RENDER_UPDATE;

            case CHAR_CONTROL_CURSOR_X:
                printer->template.currX = CharCode_FormatArgParam(printer->template.toPrint.raw, 0);
                break;

            case CHAR_CONTROL_CURSOR_Y:
                printer->template.currY = CharCode_FormatArgParam(printer->template.toPrint.raw, 0);
                break;

            case CHAR_CONTROL_SET_SIZE: {
                u16 percentScale = CharCode_FormatArgParam(printer->template.toPrint.raw, 0);

                switch (percentScale) {
                case 100:
                    printer->template.glyphTable = 0;
                    printer->template.dummy1A = 0;
                    break;
                case 200:
                    printer->template.glyphTable = 0xfffc;
                    printer->template.dummy1A = 0;
                    break;
                }
            } break;

            case CHAR_CONTROL_MOVE: {
                u16 param = CharCode_FormatArgParam(printer->template.toPrint.raw, 0);

                switch (param) {
                case 0xFE01: // wait to scroll
                    printer->state = RENDER_STATE_CLEAR;
                    TextPrinter_InitScrollArrowAnim(printer);
                    printer->template.toPrint.raw = CharCode_SkipFormatArg(printer->template.toPrint.raw);
                    return RENDER_UPDATE;
                case 0xFE00: // scroll
                    printer->state = RENDER_STATE_START_SCROLL;
                    TextPrinter_InitScrollArrowAnim(printer);
                    printer->template.toPrint.raw = CharCode_SkipFormatArg(printer->template.toPrint.raw);
                    return RENDER_UPDATE;
                }
            } break;
            }

            printer->template.toPrint.raw = CharCode_SkipFormatArg(printer->template.toPrint.raw);
            return RENDER_REPEAT;

        case CHAR_CONTROL_CLEAR:
            printer->state = RENDER_STATE_CLEAR;
            TextPrinter_InitScrollArrowAnim(printer);
            return RENDER_UPDATE;

        case CHAR_CONTROL_SCROLL:
            printer->state = RENDER_STATE_START_SCROLL;
            TextPrinter_InitScrollArrowAnim(printer);
            return RENDER_UPDATE;
        }

        const TextGlyph *glyph = Font_TryLoadGlyph(substruct->fontID, currChar);
        Window_CopyGlyph(printer->template.window,
            glyph->gfx,
            glyph->width,
            glyph->height,
            printer->template.currX,
            printer->template.currY,
            printer->template.glyphTable);

        if (HiRes_IsDialogueWindow(printer)) {
            Window *window = printer->template.window;

            HiResText_Glyph(0,
                window->tilemapLeft * 8 + printer->template.currX,
                window->tilemapTop * 8 + printer->template.currY,
                glyph->width,
                glyph->height,
                glyph->gfx,
                window->palette,
                printer->template.fgColor,
                printer->template.shadowColor);
        }

        printer->template.currX += glyph->width + printer->template.letterSpacing;
        return RENDER_PRINT;

    case RENDER_STATE_WAIT:
        if (TextPrinter_Wait(printer)) {
            TextPrinter_ClearScrollArrow(printer);
            printer->state = RENDER_STATE_HANDLE_CHAR;
        }

        return RENDER_UPDATE;

    case RENDER_STATE_CLEAR:
        if (TextPrinter_WaitWithScrollArrow(printer)) {
            substruct->fastForward = FALSE; // the next page prints at its own speed
            TextPrinter_ClearScrollArrow(printer);
            HiRes_ClearWindow(printer);
            Window_FillTilemap(printer->template.window, printer->template.bgColor);

            printer->template.currX = printer->template.x;
            printer->template.currY = printer->template.y;
            printer->state = RENDER_STATE_HANDLE_CHAR;
        }

        return RENDER_UPDATE;

    case RENDER_STATE_START_SCROLL:
        if (TextPrinter_WaitWithScrollArrow(printer)) {
            substruct->fastForward = FALSE;
            TextPrinter_ClearScrollArrow(printer);

            printer->scrollDistance = (Font_GetAttribute(printer->template.fontID, 1) + printer->template.lineSpacing);
            printer->template.currX = printer->template.x;
            printer->state = RENDER_STATE_SCROLL;
        }

        return RENDER_UPDATE;

    case RENDER_STATE_SCROLL:
        if (printer->scrollDistance) {
            // This cast here is ugly, but is necessary to match without declaring a separate variable just for 4.
            if ((int)printer->scrollDistance < 4) {
                u8 dist = printer->scrollDistance;

                Window_Scroll(printer->template.window, 0, dist, (printer->template.bgColor << 4) | printer->template.bgColor);
                if (HiRes_IsDialogueWindow(printer)) {
                    int x, y, w, h;

                    HiRes_WindowRect(printer, &x, &y, &w, &h);
                    HiResText_ScrollRectUp(0, x, y, w, h, dist);
                }
                printer->scrollDistance = 0;
            } else {
                Window_Scroll(printer->template.window, 0, 4, (printer->template.bgColor << 4) | printer->template.bgColor);
                if (HiRes_IsDialogueWindow(printer)) {
                    int x, y, w, h;

                    HiRes_WindowRect(printer, &x, &y, &w, &h);
                    HiResText_ScrollRectUp(0, x, y, w, h, 4);
                }
                printer->scrollDistance -= 4;
            }

            if (!BattleGen5Dialogue_ShouldSuppressWindow(printer->template.window)) {
                Window_CopyToVRAM(printer->template.window);
            }
        } else {
            printer->state = RENDER_STATE_HANDLE_CHAR;
        }

        return RENDER_UPDATE;

    case RENDER_STATE_DUMMY:
        printer->state = RENDER_STATE_HANDLE_CHAR;
        return RENDER_UPDATE;

    case RENDER_STATE_PAUSE:
        if (printer->delayCounter) {
            printer->delayCounter--;
        } else {
            printer->state = RENDER_STATE_HANDLE_CHAR;
        }

        return RENDER_UPDATE;
    }

    return RENDER_FINISH;
}

static u16 sScrollArrowBaseTile = 0;

void TextPrinter_SetScrollArrowBaseTile(u16 tile)
{
    sScrollArrowBaseTile = tile;
}

void TextPrinter_InitScrollArrowAnim(TextPrinter *printer)
{
    TextPrinterSubstruct *substruct = (TextPrinterSubstruct *)printer->substruct;

    if (sRenderControlFlags.autoScroll) {
        substruct->autoScrollDelay = 0;
    } else {
        substruct->scrollArrowYPosIdx = 0;
        substruct->scrollArrowDelay = 0;
    }
}

static const u8 sScrollArrowTileOffsets[] = { 0, 1, 2, 1 };

void TextPrinter_DrawScrollArrow(TextPrinter *printer)
{
    TextPrinterSubstruct *substruct = (TextPrinterSubstruct *)printer->substruct;

    if (sRenderControlFlags.autoScroll || BattleGen5Dialogue_ShouldSuppressWindow(printer->template.window)) {
        return;
    }

    if (substruct->scrollArrowDelay) {
        substruct->scrollArrowDelay--;
        return;
    }

    u8 bgID = Window_GetBgLayer(printer->template.window);
    u8 x = Window_GetXPos(printer->template.window);
    u8 y = Window_GetYPos(printer->template.window);
    u8 width = Window_GetWidth(printer->template.window);
    u16 baseTile = sScrollArrowBaseTile;

    Bg_FillTilemapRect(printer->template.window->bgConfig,
        bgID,
        baseTile + 18 + (sScrollArrowTileOffsets[substruct->scrollArrowYPosIdx] * 4),
        x + width + 1,
        y + 2,
        1,
        1,
        16);
    Bg_FillTilemapRect(printer->template.window->bgConfig,
        bgID,
        baseTile + 19 + (sScrollArrowTileOffsets[substruct->scrollArrowYPosIdx] * 4),
        x + width + 2,
        y + 2,
        1,
        1,
        16);
    Bg_FillTilemapRect(printer->template.window->bgConfig,
        bgID,
        baseTile + 20 + (sScrollArrowTileOffsets[substruct->scrollArrowYPosIdx] * 4),
        x + width + 1,
        y + 3,
        1,
        1,
        16);
    Bg_FillTilemapRect(printer->template.window->bgConfig,
        bgID,
        baseTile + 21 + (sScrollArrowTileOffsets[substruct->scrollArrowYPosIdx] * 4),
        x + width + 2,
        y + 3,
        1,
        1,
        16);

    Bg_CopyTilemapBufferToVRAM(printer->template.window->bgConfig, bgID);
    substruct->scrollArrowDelay = 8;
    substruct->scrollArrowYPosIdx++;
}

void TextPrinter_ClearScrollArrow(TextPrinter *printer)
{
    if (BattleGen5Dialogue_ShouldSuppressWindow(printer->template.window)) {
        return;
    }

    u8 bgID = Window_GetBgLayer(printer->template.window);
    u8 x = Window_GetXPos(printer->template.window);
    u8 y = Window_GetYPos(printer->template.window);
    u8 width = Window_GetWidth(printer->template.window);
    u16 baseTile = sScrollArrowBaseTile;

    Bg_FillTilemapRect(printer->template.window->bgConfig,
        bgID,
        baseTile + 10,
        x + width + 1,
        y + 2,
        1,
        2,
        16);
    Bg_FillTilemapRect(printer->template.window->bgConfig,
        bgID,
        baseTile + 11,
        x + width + 2,
        y + 2,
        1,
        2,
        16);
    Bg_CopyTilemapBufferToVRAM(printer->template.window->bgConfig, bgID);
}

static BOOL TextPrinter_Continue(TextPrinter *printer)
{
    if (JOY_NEW(PAD_BUTTON_A | PAD_BUTTON_B)
        || (gSystem.touchPressed && sRenderControlFlags.speedUpOnTouch)) {
        Sound_PlayEffect(SE_CONFIRM_sseq_3);
        sRenderControlFlags.waitBattle = TRUE;
        return TRUE;
    }

    return FALSE;
}

BOOL TextPrinter_WaitAutoMode(TextPrinter *printer)
{
    TextPrinterSubstruct *substruct = (TextPrinterSubstruct *)printer->substruct;
    if (substruct->autoScrollDelay == 100) {
        return TRUE;
    }

    substruct->autoScrollDelay++;
    if (sRenderControlFlags.speedUpAutoScroll) {
        return TextPrinter_Continue(printer);
    }

    return FALSE;
}

BOOL TextPrinter_WaitWithScrollArrow(TextPrinter *printer)
{
    if (sRenderControlFlags.autoScroll) {
        return TextPrinter_WaitAutoMode(printer);
    }

    TextPrinter_DrawScrollArrow(printer);
    return TextPrinter_Continue(printer);
}

BOOL TextPrinter_Wait(TextPrinter *printer)
{
    // Ugly casts here are necessary to match. GF moment.
    if (sRenderControlFlags.autoScroll) {
        return (u8)TextPrinter_WaitAutoMode(printer);
    }

    return (u8)TextPrinter_Continue(printer);
}

void RenderControlFlags_SetCanABSpeedUpPrint(BOOL val)
{
    sRenderControlFlags.canABSpeedUpPrint = val;
}

void RenderControlFlags_SetAutoScrollFlags(int flags)
{
    sRenderControlFlags.autoScroll = flags & 1;
    sRenderControlFlags.speedUpAutoScroll = (flags >> 1) & 1;
}

void RenderControlFlags_SetSpeedUpOnTouch(BOOL val)
{
    sRenderControlFlags.speedUpOnTouch = val;
}

void RenderControlFlags_SetPressFinishesPage(BOOL val)
{
    sRenderControlFlags.pressFinishesPage = val;
}

u8 RenderControlFlags_GetSpeedUpBattle()
{
    return sRenderControlFlags.speedUpBattle;
}

void RenderControlFlags_ZeroSpeedUpBattle()
{
    sRenderControlFlags.speedUpBattle = FALSE;
}

u8 RenderControlFlags_GetWaitBattle()
{
    return sRenderControlFlags.waitBattle;
}

void RenderControlFlags_ZeroWaitBattle()
{
    sRenderControlFlags.waitBattle = FALSE;
}
