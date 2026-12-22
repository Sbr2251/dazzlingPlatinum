#include "field_message.h"

#include <nitro.h>
#include <string.h>

#include "constants/field/window.h"
#include "constants/field_base_tiles.h"
#include "generated/signpost_types.h"

#include "port/sim_wide.h"

#include "bg_window.h"
#include "font.h"
#include "game_options.h"
#include "render_text.h"
#include "render_window.h"
#include "string_gf.h"
#include "text.h"

// The wide save context: see FieldMessage_BeginWideSave in the header.
static struct {
    BOOL active;
    int previousWide2DWidth;
    int previousBg3XOffset;
} sWideSave;

void FieldMessage_BeginWideSave(BgConfig *bgConfig)
{
    // The layout can change after the field allocated its tilemap. Don't
    // write columns 32..42 until BG3 actually has a second screen block.
    const Background *bg = &bgConfig->bgs[BG_LAYER_MAIN_3];
    if (sWideSave.active || !SIM_Wide_IsWideLayout()
        || bg->screenSize != BG_SCREEN_SIZE_512x256 || bg->bufferSize < 0x1000) {
        return;
    }

    // The field normally leaves its 2D classic, so the compositor centres
    // the save windows over the wide 3D view. The Distortion World is the
    // exception: its sky already opted the field into the wide canvas and
    // scrolled BG3 by -SIM_WIDE_2D_CENTER_OFFSET_PX to keep classic UI
    // centred there. Save both values rather than assuming either, then
    // put BG3 at the canvas origin so tile columns mean screen columns.
    sWideSave.previousWide2DWidth = SIM_Wide_GetWide2DWidth();
    sWideSave.previousBg3XOffset = Bg_GetXOffset(bgConfig, BG_LAYER_MAIN_3);
    sWideSave.active = TRUE;
    SIM_Wide_SetWide2DWidth(SIM_WIDE_2D_WIDTH);
    Bg_SetOffset(bgConfig, BG_LAYER_MAIN_3, BG_OFFSET_UPDATE_SET_X, 0);
}

void FieldMessage_EndWideSave(BgConfig *bgConfig)
{
    if (!sWideSave.active) {
        return;
    }

    sWideSave.active = FALSE;
    Bg_SetOffset(bgConfig, BG_LAYER_MAIN_3, BG_OFFSET_UPDATE_SET_X, sWideSave.previousBg3XOffset);
    SIM_Wide_SetWide2DWidth(sWideSave.previousWide2DWidth);
}

BOOL FieldMessage_IsWideSaveActive(void)
{
    return sWideSave.active;
}

void FieldMessage_LoadTextPalettes(enum PaletteLoadLocation palLocation, u32 resetPrinters)
{
    if (resetPrinters == TRUE) {
        Text_ResetAllPrinters();
    }

    Font_LoadTextPalette(palLocation, PLTT_OFFSET(FIELD_MESSAGE_PALETTE_INDEX), HEAP_ID_FIELD1);
    Font_LoadScreenIndicatorsPalette(palLocation, PLTT_OFFSET(12), HEAP_ID_FIELD1);
}

void FieldMessage_AddWindow(BgConfig *bgConfig, Window *window, u32 bgLayer)
{
    if (bgLayer == BG_LAYER_MAIN_3) {
        // The classic frame is flush with both edges (two frame columns on
        // the left, three on the right), so the wide save box only grows by
        // the canvas's extra columns and keeps its classic left column. The
        // original frame tiles repeat across the wider interior, and the
        // scroll arrow and saving dial already derive their columns from
        // the window width, so they follow the right edge on their own. The
        // wider window's characters run past the classic message allocation
        // into part of the signpost's, which is safe here: no signpost can
        // be up during a save, Signpost_Draw reloads its graphics every
        // time, and the window still stops short of the map-name dropdown.
        int width = MESSAGE_WINDOW_TILE_W + (sWideSave.active ? SIM_WIDE_2D_EXTRA_TILE_COLS : 0);

        Window_Add(bgConfig, window, BG_LAYER_MAIN_3, 2, 19, width, MESSAGE_WINDOW_TILE_H, 12, BASE_TILE_MESSAGE_WINDOW);
    } else {
        Window_Add(bgConfig, window, BG_LAYER_SUB_3, 2, 19, 27, 4, 12, (512 - (27 * 4)));
    }
}

void FieldMessage_DrawWindow(Window *window, const Options *options)
{
    LoadMessageBoxGraphics(window->bgConfig, Window_GetBgLayer(window), 1024 - (18 + 12), 10, Options_Frame(options), HEAP_ID_FIELD1);
    FieldMessage_ClearWindow(window);
    Window_DrawMessageBoxWithScrollCursor(window, FALSE, 1024 - (18 + 12), 10);
}

void FieldMessage_ClearWindow(Window *window)
{
    Window_FillTilemap(window, 15);
}

u8 FieldMessage_Print(Window *window, String *string, const Options *options, u8 canSkipDelay)
{
    RenderControlFlags_SetCanABSpeedUpPrint(canSkipDelay);
    RenderControlFlags_SetAutoScrollFlags(AUTO_SCROLL_DISABLED);
    RenderControlFlags_SetSpeedUpOnTouch(FALSE);

    return Text_AddPrinterWithParams(window, FONT_MESSAGE, string, 0, 0, Options_TextFrameDelay(options), NULL);
}

// used only in one instance
u8 FieldMessage_PrintWithParams(Window *window, String *string, int fontID, int renderDelay, u8 canSkipDelay, BOOL autoScroll)
{
    RenderControlFlags_SetCanABSpeedUpPrint(canSkipDelay);
    RenderControlFlags_SetAutoScrollFlags(autoScroll);
    RenderControlFlags_SetSpeedUpOnTouch(FALSE);

    return Text_AddPrinterWithParams(window, fontID, string, 0, 0, renderDelay, NULL);
}

u8 FieldMessage_FinishedPrinting(u8 printerID)
{
    if (Text_IsPrinterActive(printerID) == FALSE) {
        return TRUE;
    }

    return FALSE;
}

// used only in one instance
void FieldMessage_AddSignpostWindow(BgConfig *bgConfig, Window *window, u16 signpostType, u16 bgLayer)
{
    u16 tilemapLeft, width;

    if (signpostType == SIGNPOST_TYPE_MAP || signpostType == SIGNPOST_TYPE_ARROW) {
        tilemapLeft = 9;
        width = 20;
    } else {
        tilemapLeft = 2;
        width = 27;
    }

    if (bgLayer == BG_LAYER_MAIN_3) {
        Window_Add(bgConfig, window, BG_LAYER_MAIN_3, tilemapLeft, 19, width, 4, 9, (((1024 - (18 + 12) - 9 - (32 * 8)) - (18 + 12 + 24)) - (27 * 4)));
    } else {
        Window_Add(bgConfig, window, BG_LAYER_SUB_3, tilemapLeft, 19, width, 4, 9, (512 - (27 * 4)));
    }
}

// used only in one instance, together with FieldMessage_AddSignpostWindow
void FieldMessage_LoadAndDrawSignpost(Window *window, u16 signpostType, u16 signpostNARCMemberIdx)
{
    LoadSignpostContentGraphics(window->bgConfig, Window_GetBgLayer(window), ((1024 - (18 + 12) - 9 - (32 * 8)) - (18 + 12 + 24)), 9, signpostType, signpostNARCMemberIdx, HEAP_ID_FIELD1);
    Window_FillTilemap(window, 15);
    Window_DrawSignpost(window, FALSE, ((1024 - (18 + 12) - 9 - (32 * 8)) - (18 + 12 + 24)), 9, signpostType);
}
