#include "applications/town_map/graphics.h"

#include "nitro/hw/common/lcd.h"
#include <nitro.h>
#include <string.h>

#include "constants/fieldmap.h"
#include "generated/genders.h"
#include "generated/hidden_locations.h"
#include "generated/signpost_types.h"

#include "applications/town_map/defs.h"
#include "applications/town_map/fly_locations.h"
#include "applications/town_map/main.h"
#include "applications/town_map/map_blocks.h"
#include "applications/town_map/route_card.h"

#include "bg_window.h"
#include "font.h"
#include "heap.h"
#include "map_header_util.h"
#include "map_matrix.h"
#include "message.h"
#include "render_window.h"
#include "screen_fade.h"
#include "sound_playback.h"
#include "sprite.h"
#include "sprite_system.h"
#include "string_gf.h"
#include "sys_task.h"
#include "sys_task_manager.h"
#include "system.h"
#include "text.h"
#include "touch_screen.h"

#include "res/graphics/sprite_templates/town_map.h"

#ifdef SDK_PORT
#include "port/sim_wide.h"
#endif

#define TOWN_MAP_RIGHT (1 << 0)
#define TOWN_MAP_LEFT  (1 << 1)
#define TOWN_MAP_DOWN  (1 << 2)
#define TOWN_MAP_UP    (1 << 3)

#define BLOCK_DESCRIPTION_HEIGHT (TEXT_LINES_TILES(3))

#define LOCATION_NAME_WINDOW_WIDTH         29
#define LOCATION_NAME_WINDOW_HEIGHT        3
#define SIGNPOST_NAME_1_WINDOW_WIDTH       21
#define SIGNPOST_NAME_1_WINDOW_HEIGHT      4
#define SIGNPOST_NAME_2_WINDOW_WIDTH       28
#define SIGNPOST_NAME_2_WINDOW_HEIGHT      4
#define LOCATION_DESC_WINDOW_WIDTH         28
#define LOCATION_DESC_WINDOW_HEIGHT        (2 * BLOCK_DESCRIPTION_HEIGHT + TEXT_LINES_TILES(1))
#define BOTTOM_SCREEN_HEADER_WINDOW_WIDTH  10
#define BOTTOM_SCREEN_HEADER_WINDOW_HEIGHT (TEXT_LINES_TILES(1))

#define BASE_TILE_LOCATION_NAME        (1023 - LOCATION_NAME_WINDOW_WIDTH * LOCATION_NAME_WINDOW_HEIGHT)
#define BASE_TILE_SIGNPOST_NAME_1      (1023 - SIGNPOST_NAME_1_WINDOW_WIDTH * SIGNPOST_NAME_1_WINDOW_HEIGHT)
#define BASE_TILE_SIGNPOST_NAME_2      (BASE_TILE_SIGNPOST_NAME_1 - SIGNPOST_NAME_2_WINDOW_WIDTH * SIGNPOST_NAME_2_WINDOW_HEIGHT)
#define BASE_TILE_LOCATION_DESCRIPTION (BASE_TILE_SIGNPOST_NAME_2 - LOCATION_DESC_WINDOW_WIDTH * LOCATION_DESC_WINDOW_HEIGHT)
#define BASE_TILE_BOTTOM_SCREEN_HEADER (BASE_TILE_LOCATION_DESCRIPTION - BOTTOM_SCREEN_HEADER_WINDOW_WIDTH * BOTTOM_SCREEN_HEADER_WINDOW_HEIGHT)
#define BASE_TILE_SIGNPOST_GRAPHIC     (BASE_TILE_BOTTOM_SCREEN_HEADER - 100)

typedef struct TownMapCoordsToHeader {
    u16 x;
    u16 z;
    enum MapHeaderID header;
} TownMapCoordsToHeader;

typedef struct TilemapRectCopyParams {
    u8 srcX;
    u8 srcY;
    u8 destX;
    u8 destY;
    u8 width;
    u8 height;
} TilemapRectCopyParams;

static void SetHoveredLocation(TownMapAppData *appData, TownMapBlock *mapBlock, enum MapHeaderID mapHeader);
static void EraseSignpost(TownMapAppData *appData);
static void PrintBottomScreenHeader(TownMapAppData *appData, Window *window);
static void MakeAppWindows(TownMapAppData *appData);
static void DeleteAppWindows(TownMapAppData *appData);
static void DrawZoomButton(TownMapAppData *appData, u8 state, u8 drawEntireScreen);
static void LoadMapGraphics(TownMapAppData *appData);
static void ClearBGLayers(TownMapAppData *appData);
static void CreateSprites(TownMapAppData *appData);
static void LoadLocationHistory(TownMapAppData *appData);
static void Task_UpdateShownLocationHistoryIdx(SysTask *sysTask, void *appData);
static void DeleteLocationHistorySprites(TownMapAppData *appData);
static void HandleInput(TownMapAppData *appData, int heldKeys);
static void LoadMapName(TownMapAppData *appData, enum MapHeaderID header, int x, int z);
static void PrintLocationName(TownMapAppData *appData, Window *window, enum MapHeaderID header, int x, int z);
static void PrintLocationDescription(TownMapAppData *appData, Window *window, TownMapBlock *mapBlock);
static void UpdateBottomScreenText(TownMapAppData *appData);
static void UpdateHoveredLocation(TownMapAppData *appData);
static void DoZoomedMapMvt(TownMapAppData *appData);
static void MoveZoomedInMap(TownMapAppData *appData, int x, int y);
static void SwitchBottomScreen(TownMapAppData *appData, BOOL isShowingZoomedInMap);
static void Task_SwitchBottomScreenToZoomedMap(SysTask *sysTask, void *appData);
static void Task_SwitchBottomScreenToZoomButton(SysTask *sysTask, void *appData);
static BOOL CanFlyToHoveredLocation(TownMapAppData *appData);

BOOL TownMap_CreateGraphicsMan(TownMapAppData *appData)
{
    appData->graphicsMan = Heap_Alloc(appData->heapID, sizeof(TownMapGraphicsManager));

    memset(appData->graphicsMan, 0, sizeof(TownMapGraphicsManager));

    return TRUE;
}

BOOL TownMap_FreeGraphics(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    ClearBGLayers(appData);

    if (appData->mode != TOWN_MAP_MODE_WALL_MAP) {
        DeleteLocationHistorySprites(appData);
    }

    TownMap_FreeFlyLocations(graphicsMan->flyLocations);
    TownMap_RouteCard_Free(appData);
    DeleteAppWindows(appData);
    Heap_Free(graphicsMan);

    return TRUE;
}

BOOL TownMap_LoadGraphics(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    switch (graphicsMan->graphicsLoadStage) {
    case 0:
        graphicsMan->cursorX = appData->initialCursorX;
        graphicsMan->cursorZ = appData->initialCursorZ;
        graphicsMan->hoveredLocationMapHeader = -1;
        graphicsMan->zoomButtonX = 13;
        graphicsMan->zoomButtonY = 10;
        TownMap_RouteCard_Init(appData);
        graphicsMan->zoomedInMapCoords.x = (graphicsMan->cursorX * 16 + 8) - 112;
        graphicsMan->zoomedInMapCoords.y = (graphicsMan->cursorZ * 16) - 96;

        MoveZoomedInMap(appData, graphicsMan->zoomedInMapCoords.x, graphicsMan->zoomedInMapCoords.y);
        MakeAppWindows(appData);

        if (appData->mode != TOWN_MAP_MODE_WALL_MAP) {
            LoadLocationHistory(appData);
        }
        break;
    case 1:
        LoadMapGraphics(appData);
        CreateSprites(appData);
        graphicsMan->flyLocations = TownMap_LoadFlyLocations(appData->spriteSystem, appData->spriteMan, appData->context->unlockedFlyLocations, 20, appData->heapID);
        if (appData->wideSingleScreen && graphicsMan->flyLocations != NULL) {
            int wideOffPx = TOWN_MAP_WIDE_OFFSET_PX_FOR(appData);
            for (short i = 0; i < graphicsMan->flyLocations->count; i++) {
                TownMapAppFlyLocation *flyDest = &graphicsMan->flyLocations->flyLocationsList[i];
                if (flyDest->sprite != NULL) {
                    Sprite_SetPositionXY(
                        flyDest->sprite,
                        flyDest->descriptor.spriteX + TOWN_MAP_GRID_X_OFFSET + wideOffPx,
                        flyDest->descriptor.spriteY + TOWN_MAP_GRID_Y_OFFSET);
                }
            }
        }
        UpdateHoveredLocation(appData);
        UpdateBottomScreenText(appData);
        TownMap_RouteCard_DrawBottomScreen(appData);
        graphicsMan->graphicsLoadStage = 0;
        return TRUE;
    }

    graphicsMan->graphicsLoadStage++;
    return FALSE;
}

BOOL TownMap_FadeInBothScreens(TownMapAppData *appData)
{
    if (appData->wideSingleScreen) {
        return TownMap_FadeInTopScreen(appData);
    }

    appData->dummy_14 = 0;

    StartScreenFade(FADE_MAIN_THEN_SUB, FADE_TYPE_CIRCLE_IN, FADE_TYPE_UNK_37, COLOR_BLACK, 6, 1, appData->heapID);
    Sound_PlayEffect(SEQ_SE_DP_MEKURU_sseq);
    ResetScreenMasterBrightness(DS_SCREEN_MAIN);
    ResetScreenMasterBrightness(DS_SCREEN_SUB);

    G2_SetBlendAlpha(GX_BLEND_PLANEMASK_BG2, GX_BLEND_PLANEMASK_BG3, 28, 4);
    return FALSE;
}

BOOL TownMap_FadeOutBothScreens(TownMapAppData *appData)
{
    if (appData->wideSingleScreen) {
        return TownMap_FadeOutTopScreen(appData);
    }

    appData->dummy_14 = 0;

    StartScreenFade(FADE_SUB_THEN_MAIN, FADE_TYPE_CIRCLE_OUT, FADE_TYPE_UNK_36, COLOR_BLACK, 6, 1, appData->heapID);
    Sound_PlayEffect(SEQ_SE_DP_MEKURU2_sseq);
    return FALSE;
}

BOOL TownMap_FadeInTopScreen(TownMapAppData *appData)
{
    appData->dummy_14 = 0;

    StartScreenFade(FADE_MAIN_ONLY, FADE_TYPE_CIRCLE_IN, FADE_TYPE_CIRCLE_IN, COLOR_BLACK, 6, 1, appData->heapID);
    Sound_PlayEffect(SEQ_SE_DP_MEKURU_sseq);
    ResetScreenMasterBrightness(DS_SCREEN_MAIN);

    G2_SetBlendAlpha(GX_BLEND_PLANEMASK_BG2, GX_BLEND_PLANEMASK_BG3, 28, 4);
    return FALSE;
}

BOOL TownMap_FadeOutTopScreen(TownMapAppData *appData)
{
    appData->dummy_14 = 0;

    StartScreenFade(FADE_MAIN_ONLY, FADE_TYPE_CIRCLE_OUT, FADE_TYPE_CIRCLE_OUT, COLOR_BLACK, 6, 1, appData->heapID);
    Sound_PlayEffect(SEQ_SE_DP_MEKURU2_sseq);

    return FALSE;
}

BOOL TownMap_HandleInput_Item(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (graphicsMan->zoomedInMapTransitionStage <= 1 &&
        (JOY_NEW(PAD_BUTTON_B) || (appData->wideSingleScreen && JOY_NEW(PAD_BUTTON_X)))) {
        Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
        return TRUE;
    }

    if (graphicsMan->zoomedInMapTransitionStage > 1) {
        return FALSE;
    }

#ifdef SDK_PORT
    if (appData->wideSingleScreen && graphicsMan->queuedMovement == 0) {
        int tx = 0, ty = 0;
        if (SIM_Wide_PollMainTouch(&tx, &ty)) {
            int relX = tx - TOWN_MAP_SCREEN_X(appData, 0);
            int relY = ty - TOWN_MAP_GRID_Y_OFFSET;
            if (relX >= 0 && relY >= 0 && ty < 168) {
                int gx = (relX + TOWN_MAP_GRID_SPACING / 2) / TOWN_MAP_GRID_SPACING;
                int gz = (relY + TOWN_MAP_GRID_SPACING / 2) / TOWN_MAP_GRID_SPACING;
                if (gx >= 2 && gx <= 28 && gz >= 6 && gz <= 28) {
                    TownMap_JumpCursor(appData, gx, gz);
                    TownMap_RouteCard_OnCursorMoved(appData);
                    Sound_PlayEffect(SEQ_SE_DP_SELECT5_sseq);
                    return FALSE;
                }
            }
        }
    }
#endif

    if (!appData->wideSingleScreen && graphicsMan->queuedMovement == 0 && TownMap_RouteCard_HandleInput(appData)) {
        return FALSE;
    }

    HandleInput(appData, gSystem.heldKeys);

    return FALSE;
}

BOOL TownMap_HandleInput_Fly(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (graphicsMan->zoomedInMapTransitionStage <= 1) {
        if (JOY_NEW(PAD_BUTTON_A)) {
            if (CanFlyToHoveredLocation(appData)) {
                Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
                return TRUE;
            }

            return FALSE;
        } else if (JOY_NEW(PAD_BUTTON_B)) {
            Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
            return TRUE;
        }

#ifdef SDK_PORT
        if (appData->wideSingleScreen && graphicsMan->queuedMovement == 0) {
            int tx = 0, ty = 0;
            if (SIM_Wide_PollMainTouch(&tx, &ty)) {
                // 1. Generous hit-test against all unlocked Fly destinations so clicking/tapping
                //    a city marker selects it, and clicking the selected destination again flies.
                int wideOffPx = TOWN_MAP_WIDE_OFFSET_PX_FOR(appData);
                TownMapAppFlyLocation *bestDest = NULL;
                int bestDistSq = 12 * 12;
                if (graphicsMan->flyLocations != NULL) {
                    for (short i = 0; i < graphicsMan->flyLocations->count; i++) {
                        TownMapAppFlyLocation *dest = &graphicsMan->flyLocations->flyLocationsList[i];
                        if (!dest->isUnlocked) {
                            continue;
                        }
                        int sx = (int)dest->descriptor.spriteX + TOWN_MAP_GRID_X_OFFSET + wideOffPx;
                        int sy = (int)dest->descriptor.spriteY + TOWN_MAP_GRID_Y_OFFSET;
                        int dx = tx - sx;
                        int dy = ty - sy;
                        int d2 = dx * dx + dy * dy;
                        if (d2 <= bestDistSq) {
                            bestDistSq = d2;
                            bestDest = dest;
                        }
                    }
                }

                if (bestDest != NULL) {
                    if (bestDest == graphicsMan->flyLocations->hovered && CanFlyToHoveredLocation(appData)) {
                        Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
                        return TRUE;
                    }
                    // Find a valid map grid cell matching this Fly destination
                    int approxX = ((int)bestDest->descriptor.spriteX + TOWN_MAP_GRID_SPACING / 2) / TOWN_MAP_GRID_SPACING;
                    int approxZ = ((int)bestDest->descriptor.spriteY + TOWN_MAP_GRID_SPACING / 2) / TOWN_MAP_GRID_SPACING;
                    int targetX = approxX;
                    int targetZ = approxZ;
                    BOOL foundCell = FALSE;
                    for (int dz = -2; dz <= 2 && !foundCell; dz++) {
                        for (int dx = -2; dx <= 2 && !foundCell; dx++) {
                            int gx = approxX + dx;
                            int gz = approxZ + dz;
                            if (gx < 1 || gx > 28 || gz < 6 || gz > 28) {
                                continue;
                            }
                            enum MapHeaderID mh = MainMapMatrixData_GetMapHeaderIDAtCoords(appData->mainMapMatrixData, gx, gz);
                            if (TownMap_GetFlyLocationAtPos(graphicsMan->flyLocations, mh, gx, gz) == bestDest) {
                                targetX = gx;
                                targetZ = gz;
                                foundCell = TRUE;
                            }
                        }
                    }
                    if (targetX < 1) targetX = 1;
                    if (targetX > 28) targetX = 28;
                    if (targetZ < 6) targetZ = 6;
                    if (targetZ > 28) targetZ = 28;
                    TownMap_JumpCursor(appData, targetX, targetZ);
                    Sound_PlayEffect(SEQ_SE_DP_SELECT5_sseq);
                    return FALSE;
                }

                // 2. Clicking anywhere else inside the Sinnoh map jumps the cursor there to inspect.
                int relX = tx - wideOffPx - TOWN_MAP_GRID_X_OFFSET;
                int relY = ty - TOWN_MAP_GRID_Y_OFFSET;
                if (relX >= 0 && relY >= 0 && ty < 168) {
                    int gx = (relX + TOWN_MAP_GRID_SPACING / 2) / TOWN_MAP_GRID_SPACING;
                    int gz = (relY + TOWN_MAP_GRID_SPACING / 2) / TOWN_MAP_GRID_SPACING;
                    if (gx >= 1 && gx <= 28 && gz >= 6 && gz <= 28) {
                        TownMap_JumpCursor(appData, gx, gz);
                        Sound_PlayEffect(SEQ_SE_DP_SELECT5_sseq);
                        return FALSE;
                    }
                }
            }
        }
#endif
    }

    if (graphicsMan->zoomedInMapTransitionStage > 1) {
        return FALSE;
    }

    HandleInput(appData, gSystem.heldKeys);
    return FALSE;
}

BOOL TownMap_HandleInput_WallMap(TownMapAppData *appData)
{
    if (JOY_NEW(PAD_BUTTON_B)) {
        Sound_PlayEffect(SEQ_SE_DP_DECIDE_sseq);
        return TRUE;
    }

    HandleInput(appData, gSystem.heldKeys);
    return FALSE;
}

BOOL TownMap_UpdateBottomScreen(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (graphicsMan->zoomedInMapMvtDone & TRUE) {
        if (graphicsMan->unk_15_0 >= 2) {
            UpdateBottomScreenText(appData);
            graphicsMan->zoomedInMapMvtDone = 0x0;
            graphicsMan->zoomedInMapMvtFrame = 0;
            graphicsMan->unk_15_0 = 0;
        }
    } else if (graphicsMan->showingZoomedInMap == TRUE && graphicsMan->zoomedInMapMvtFrame == 1) {
        SetHoveredLocation(appData, NULL, graphicsMan->hoveredLocationMapHeader);
    }

    DoZoomedMapMvt(appData);
    return FALSE;
}

BOOL TownMap_UpdateFlyLocationSprites(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    TownMap_BlinkHoveredFlyLocation(graphicsMan->flyLocations, appData->mode);
    TownMap_RouteCard_Update(appData);
    return FALSE;
}

BOOL TownMap_UpdateDisplayedLocationInfo(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    TownMapBlock *mapBlock = appData->hoveredMapBlock;
    enum MapHeaderID header = appData->hoveredMapHeader;

    if (!appData->locationChanged) {
        return FALSE;
    }

    appData->locationChanged = FALSE;

    if (mapBlock == NULL) {
        PrintLocationDescription(appData, &(graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_DESCRIPTION]), NULL);
        EraseSignpost(appData);
        return FALSE;
    }

    PrintLocationDescription(appData, &(graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_DESCRIPTION]), mapBlock);
    String_Clear(appData->hoveredMapName);
    LoadMapName(appData, header, graphicsMan->cursorX, graphicsMan->cursorZ);
    LoadSignpostContentGraphics(appData->bgConfig, BG_LAYER_SUB_0, BASE_TILE_SIGNPOST_GRAPHIC, 14, mapBlock->signpostType, mapBlock->signpostNARCMemberIdx, appData->heapID);

    Window *signpostWindow;
    if (mapBlock->signpostType == SIGNPOST_TYPE_MAP || mapBlock->signpostType == SIGNPOST_TYPE_ARROW) {
        signpostWindow = &graphicsMan->windows[TOWN_MAP_WINDOW_SIGNPOST_NAME_1];
    } else {
        signpostWindow = &graphicsMan->windows[TOWN_MAP_WINDOW_SIGNPOST_NAME_2];
    }

    graphicsMan->signpostWindow = signpostWindow;
    graphicsMan->signpostType = mapBlock->signpostType;

    Window_DrawSignpost(signpostWindow, 1, BASE_TILE_SIGNPOST_GRAPHIC, 14, mapBlock->signpostType);
    Window_FillTilemap(signpostWindow, 15);
    Text_AddPrinterWithParams(signpostWindow, FONT_MESSAGE, appData->hoveredMapName, 0, 0, TEXT_SPEED_NO_TRANSFER, NULL);
    Window_CopyToVRAM(signpostWindow);
    Window_CopyToVRAM(&graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_DESCRIPTION]);

    return FALSE;
}

static int GetTouchedZone(TownMapAppData *appData, BOOL isShowingZoomedInMap)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    // The zoom button rect follows the button (the route card layout moves it).
    const TouchScreenRect touchZones[] = {
        { 0, HW_LCD_HEIGHT - 1, 0, HW_LCD_WIDTH - 1 },
        { graphicsMan->zoomButtonY * 8, (graphicsMan->zoomButtonY + 7) * 8, graphicsMan->zoomButtonX * 8, (graphicsMan->zoomButtonX + 6) * 8 },
        { TOUCHSCREEN_TABLE_TERMINATOR, 0, 0, 0 }
    };

    int pressedRect = TouchScreen_CheckRectanglePressed(&(touchZones[1 - isShowingZoomedInMap]));

    if ((pressedRect == TOUCHSCREEN_INPUT_NONE) || (isShowingZoomedInMap == TRUE)) {
        return pressedRect;
    }

    u16 zoomButtonColorsMask = 0x0012;

    if (Bg_DoesPixelAtXYMatchVal(appData->bgConfig, BG_LAYER_SUB_1, gSystem.touchX, gSystem.touchY, &zoomButtonColorsMask) == FALSE) {
        return pressedRect;
    }

    return TOUCHSCREEN_INPUT_NONE;
}

static BOOL HandleTouchScreenInput(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (appData->context->townMapMode == TOWN_MAP_MODE_WALL_MAP || appData->wideSingleScreen) {
        return FALSE;
    }

    if (TouchScreen_Touched()) {
        if (graphicsMan->zoomedInMapTransitionStage == 0 && GetTouchedZone(appData, graphicsMan->showingZoomedInMap) != TOUCHSCREEN_INPUT_NONE) {
            SwitchBottomScreen(appData, graphicsMan->showingZoomedInMap);
            graphicsMan->zoomedInMapTransitionStage = 3;
            return TRUE;
        }
    } else if (graphicsMan->zoomedInMapTransitionStage == 3 || graphicsMan->zoomedInMapTransitionStage == 1) {
        graphicsMan->zoomedInMapTransitionStage--;
    }

    return FALSE;
}

static void HandleInput(TownMapAppData *appData, int heldKeys)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (graphicsMan->queuedMovement) {
        if (!(heldKeys & (PAD_KEY_UP | PAD_KEY_DOWN | PAD_KEY_RIGHT | PAD_KEY_LEFT))) {
            if (graphicsMan->unk_15_0 == 1) {
                ++graphicsMan->unk_15_0;
            }
        }

        return;
    }

    if (HandleTouchScreenInput(appData)) {
        return;
    }

    if (!(heldKeys & (PAD_KEY_UP | PAD_KEY_DOWN | PAD_KEY_RIGHT | PAD_KEY_LEFT))) {
        if (graphicsMan->unk_15_0 == 1) {
            ++graphicsMan->unk_15_0;
        }

        return;
    }

    if (heldKeys & PAD_KEY_UP) {
        if (graphicsMan->cursorZ >= 7) {
            graphicsMan->cursorZ -= 1;
            graphicsMan->queuedMovement |= TOWN_MAP_UP;
        }
    }

    if (heldKeys & PAD_KEY_DOWN) {
        if (graphicsMan->cursorZ <= 27) {
            graphicsMan->cursorZ += 1;
            graphicsMan->queuedMovement |= TOWN_MAP_DOWN;
        }
    }

    if (heldKeys & PAD_KEY_RIGHT) {
        if (graphicsMan->cursorX <= 27) {
            graphicsMan->cursorX += 1;
            graphicsMan->queuedMovement |= TOWN_MAP_RIGHT;
        }
    }

    if (heldKeys & PAD_KEY_LEFT) {
        if (graphicsMan->cursorX >= 2) {
            graphicsMan->cursorX -= 1;
            graphicsMan->queuedMovement |= TOWN_MAP_LEFT;
        }
    }

    graphicsMan->zoomedMapMvtStage = 3;
    graphicsMan->queuedMovement |= 0x80;

    if (graphicsMan->zoomedInMapMvtDone != 0) {
        graphicsMan->zoomedInMapMvtFrame++;
    } else {
        graphicsMan->zoomedInMapMvtFrame = 0;
    }

    graphicsMan->zoomedInMapMvtDone = 0;
    graphicsMan->unk_15_0 = 1;

    return;
}

static void UpdateBottomScreenText(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    PrintLocationName(appData, &(graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_NAME]), graphicsMan->hoveredLocationMapHeader, graphicsMan->cursorX, graphicsMan->cursorZ);
    TownMap_UpdateHoveredFlyLocation(graphicsMan->flyLocations, graphicsMan->hoveredLocationMapHeader, graphicsMan->cursorX, graphicsMan->cursorZ);

    if (graphicsMan->showingZoomedInMap == TRUE) {
        SetHoveredLocation(appData, graphicsMan->hoveredBlock, graphicsMan->hoveredLocationMapHeader);
        Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_0);
        Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_1);
    }
}

static void UpdateHoveredLocation(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    graphicsMan->prevLocationMapHeader = graphicsMan->hoveredLocationMapHeader;
    graphicsMan->hoveredLocationMapHeader = MainMapMatrixData_GetMapHeaderIDAtCoords(appData->mainMapMatrixData, graphicsMan->cursorX, graphicsMan->cursorZ);
    graphicsMan->hoveredBlock = TownMap_GetMapBlockAtPosition(appData->mapBlockList, graphicsMan->cursorX, graphicsMan->cursorZ, appData->unlockedHiddenLocations);
}

static void LoadMapName(TownMapAppData *appData, enum MapHeaderID header, int x, int z)
{
    static const TownMapCoordsToHeader notOnMainMatrix[] = {
        { .x = 11, .z = 19, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 11, .z = 20, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 11, .z = 21, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 11, .z = 22, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 12, .z = 12, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 12, .z = 13, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 12, .z = 14, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 12, .z = 15, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 12, .z = 16, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 12, .z = 17, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 12, .z = 18, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 12, .z = 19, .header = MAP_HEADER_MT_CORONET_1F_SOUTH },
        { .x = 20, .z = 12, .header = MAP_HEADER_BATTLE_FRONTIER_GATE_TO_FIGHT_AREA },
    };

    if (header != MAP_HEADER_EVERYWHERE) {
        MapHeader_LoadName(header, appData->heapID, appData->hoveredMapName);
        return;
    }

    for (int i = 0; i < NELEMS(notOnMainMatrix); i++) {
        if (notOnMainMatrix[i].x == x && notOnMainMatrix[i].z == z) {
            MapHeader_LoadName(notOnMainMatrix[i].header, appData->heapID, appData->hoveredMapName);
            return;
        }
    }

    MapHeader_LoadName(MAP_HEADER_EVERYWHERE, appData->heapID, appData->hoveredMapName);
    return;
}

static void PrintLocationName(TownMapAppData *appData, Window *window, enum MapHeaderID header, int x, int z)
{
    u32 xOffset;
    TextColor textColor;
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    String_Clear(appData->hoveredMapName);
    Window_FillTilemap(window, 0);

    textColor = TEXT_COLOR(1, 2, 0);

    if (graphicsMan->hoveredBlock != NULL) {
        LoadMapName(appData, header, x, z);

        if (appData->mode == TOWN_MAP_MODE_FLY) {
            // Left aligned, after the arrow graphics.
            xOffset = 15 * TILE_WIDTH_PIXELS + 2;
        } else if (appData->wideSingleScreen && appData->mode == TOWN_MAP_MODE_ITEM) {
            xOffset = 26 * TILE_WIDTH_PIXELS - Font_CalcStringWidth(FONT_SYSTEM, appData->hoveredMapName, 0);
            xOffset /= 2;
        } else {
            // Centered.
            xOffset = HW_LCD_WIDTH - 6 * TILE_WIDTH_PIXELS - Font_CalcStringWidth(FONT_SYSTEM, appData->hoveredMapName, 0);
            xOffset /= 2;
        }

        Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, appData->hoveredMapName, xOffset, 6, TEXT_SPEED_NO_TRANSFER, textColor, NULL);
    }

    if (appData->mode == TOWN_MAP_MODE_FLY) {
        String *string = MessageLoader_GetNewString(appData->townMapStrings, 0);

        Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, string, 0, 6, TEXT_SPEED_NO_TRANSFER, textColor, NULL);
        String_Free(string);
    }

    Window_CopyToVRAM(window);
}

static void PrintLocationDescription(TownMapAppData *appData, Window *window, TownMapBlock *mapBlock)
{
    if (mapBlock == NULL) {
        Window_FillTilemap(window, 0);
        Window_CopyToVRAM(window);
        Window_ClearAndCopyToVRAM(window);
        return;
    }

    TextColor color = TEXT_COLOR(1, 2, 0);
    Window_FillTilemap(window, 0);

    if ((mapBlock->areaDescString != 0xFFFF) && ((appData->context->descCheckResults[mapBlock->index].areaDescHasCheck == FALSE) || appData->context->descCheckResults[mapBlock->index].areaDescCheckResult)) {
        String *areaDescString = MessageLoader_GetNewString(appData->townMapStrings, mapBlock->areaDescString);
        Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, areaDescString, mapBlock->areaDescX, mapBlock->areaDescY, TEXT_SPEED_NO_TRANSFER, color, NULL);
        String_Free(areaDescString);
    }

    if ((mapBlock->landmarkDescString != 0xFFFF) && ((appData->context->descCheckResults[mapBlock->index].landmarkDescHasCheck == FALSE) || appData->context->descCheckResults[mapBlock->index].landmarkCheckResult)) {
        String *landmarkDescString = MessageLoader_GetNewString(appData->townMapStrings, mapBlock->landmarkDescString);
        Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, landmarkDescString, mapBlock->landmarkDescX, mapBlock->landmarkDescY, TEXT_SPEED_NO_TRANSFER, color, NULL);
        String_Free(landmarkDescString);
    }
}

static void DoZoomedMapMvt(TownMapAppData *appData)
{
    int zoomedInMapMoveSpeed = 5;
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (!graphicsMan->zoomedMapMvtStage) {
        return;
    }

    if (graphicsMan->zoomedMapMvtStage-- == 3) {
        Sprite_SetPositionXY(graphicsMan->cursorSprite, TOWN_MAP_SCREEN_X(appData, graphicsMan->cursorX), TOWN_MAP_GRID_Y(graphicsMan->cursorZ));
        Sprite_UpdateAnim(graphicsMan->cursorSprite, FX32_ONE);

        UpdateHoveredLocation(appData);
        PrintLocationName(appData, &(graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_NAME]), MainMapMatrixData_GetMapHeaderIDAtCoords(appData->mainMapMatrixData, graphicsMan->cursorX, graphicsMan->cursorZ), graphicsMan->cursorX, graphicsMan->cursorZ);
        zoomedInMapMoveSpeed += 1; // Move one extra pixel every third step to move in multiples of 16
    }

    if (graphicsMan->queuedMovement & TOWN_MAP_UP) {
        graphicsMan->zoomedInMapCoords.y -= zoomedInMapMoveSpeed;
    }

    if (graphicsMan->queuedMovement & TOWN_MAP_DOWN) {
        graphicsMan->zoomedInMapCoords.y += zoomedInMapMoveSpeed;
    }

    if (graphicsMan->queuedMovement & TOWN_MAP_RIGHT) {
        graphicsMan->zoomedInMapCoords.x += zoomedInMapMoveSpeed;
    }

    if (graphicsMan->queuedMovement & TOWN_MAP_LEFT) {
        graphicsMan->zoomedInMapCoords.x -= zoomedInMapMoveSpeed;
    }

    MoveZoomedInMap(appData, graphicsMan->zoomedInMapCoords.x, graphicsMan->zoomedInMapCoords.y);

    if (graphicsMan->zoomedMapMvtStage > 0) {
        return;
    }

    graphicsMan->zoomedInMapMvtDone = TRUE;
    graphicsMan->queuedMovement = 0;

    if (graphicsMan->prevLocationMapHeader != graphicsMan->hoveredLocationMapHeader) {
        TownMap_UpdateHoveredFlyLocation(graphicsMan->flyLocations, -1, 0, 0);
    }

    TownMap_RouteCard_OnCursorMoved(appData);
}

void TownMap_JumpCursor(TownMapAppData *appData, int x, int z)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    graphicsMan->cursorX = x;
    graphicsMan->cursorZ = z;
    graphicsMan->zoomedInMapCoords.x = (graphicsMan->cursorX * 16 + 8) - 112;
    graphicsMan->zoomedInMapCoords.y = (graphicsMan->cursorZ * 16) - 96;

    MoveZoomedInMap(appData, graphicsMan->zoomedInMapCoords.x, graphicsMan->zoomedInMapCoords.y);
    Sprite_SetPositionXY(graphicsMan->cursorSprite, TOWN_MAP_SCREEN_X(appData, graphicsMan->cursorX), TOWN_MAP_GRID_Y(graphicsMan->cursorZ));
    Sprite_UpdateAnim(graphicsMan->cursorSprite, FX32_ONE);

    UpdateHoveredLocation(appData);

    if (graphicsMan->prevLocationMapHeader != graphicsMan->hoveredLocationMapHeader) {
        TownMap_UpdateHoveredFlyLocation(graphicsMan->flyLocations, -1, 0, 0);
    }

    UpdateBottomScreenText(appData);
}

static void SetHoveredLocation(TownMapAppData *appData, TownMapBlock *block, enum MapHeaderID header)
{
    appData->hoveredMapHeader = header;
    appData->hoveredMapBlock = block;
    appData->locationChanged = TRUE;

    return;
}

static void EraseSignpost(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    Window *signpostWindow = graphicsMan->signpostWindow;
    graphicsMan->signpostWindow = NULL;

    if (signpostWindow == NULL) {
        return;
    }

    Window_FillTilemap(signpostWindow, 0);
    Window_ClearAndCopyToVRAM(signpostWindow);
    Window_EraseSignpost(signpostWindow, graphicsMan->signpostType, FALSE);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_0);
}

static void PrintBottomScreenHeader(TownMapAppData *appData, Window *window)
{
    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, 10, 0, 12, 2, appData->zoomButtonStates->rawData, 0, 7, appData->zoomButtonStates->screenWidth / 8, appData->zoomButtonStates->screenHeight / 8);

    String *string = MessageLoader_GetNewString(appData->townMapStrings, 1);
    u32 yOffset = (10 * 8) - Font_CalcStringWidth(FONT_SYSTEM, string, 0);
    yOffset /= 2;
    TextColor color = TEXT_COLOR(1, 2, 0);

    Window_FillTilemap(window, 0);
    Text_AddPrinterWithParamsAndColor(window, FONT_SYSTEM, string, yOffset, 0, TEXT_SPEED_NO_TRANSFER, color, NULL);
    Window_CopyToVRAM(window);
    String_Free(string);
}

static void MakeAppWindows(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    u8 locNameX = (appData->wideSingleScreen && appData->mode == TOWN_MAP_MODE_ITEM)
        ? 1
        : (u8)(3 + TOWN_MAP_WIDE_OFFSET_TILES_FOR(appData));
    u8 locNameW = (appData->wideSingleScreen && appData->mode == TOWN_MAP_MODE_ITEM)
        ? 26
        : LOCATION_NAME_WINDOW_WIDTH;

    Window_Add(appData->bgConfig, &graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_NAME], BG_LAYER_MAIN_1, locNameX, 21, locNameW, LOCATION_NAME_WINDOW_HEIGHT, 15, BASE_TILE_LOCATION_NAME);
    Window_Add(appData->bgConfig, &graphicsMan->windows[TOWN_MAP_WINDOW_SIGNPOST_NAME_1], BG_LAYER_SUB_0, 9, 3, SIGNPOST_NAME_1_WINDOW_WIDTH, SIGNPOST_NAME_1_WINDOW_HEIGHT, 14, BASE_TILE_SIGNPOST_NAME_1);
    Window_Add(appData->bgConfig, &graphicsMan->windows[TOWN_MAP_WINDOW_SIGNPOST_NAME_2], BG_LAYER_SUB_0, 2, 3, SIGNPOST_NAME_2_WINDOW_WIDTH, SIGNPOST_NAME_2_WINDOW_HEIGHT, 14, BASE_TILE_SIGNPOST_NAME_2);
    Window_Add(appData->bgConfig, &graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_DESCRIPTION], BG_LAYER_SUB_0, 1, 8, LOCATION_DESC_WINDOW_WIDTH, LOCATION_DESC_WINDOW_HEIGHT, 14, BASE_TILE_LOCATION_DESCRIPTION);
    Window_Add(appData->bgConfig, &graphicsMan->windows[TOWN_MAP_WINDOW_BOTTOM_SCREEN_HEADER], BG_LAYER_SUB_0, 11, 0, BOTTOM_SCREEN_HEADER_WINDOW_WIDTH, BOTTOM_SCREEN_HEADER_WINDOW_HEIGHT, 15, BASE_TILE_BOTTOM_SCREEN_HEADER);
    Window_FillTilemap(&(graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_NAME]), 0);
    Window_FillTilemap(&(graphicsMan->windows[TOWN_MAP_WINDOW_SIGNPOST_NAME_1]), 0);
    Window_FillTilemap(&(graphicsMan->windows[TOWN_MAP_WINDOW_SIGNPOST_NAME_2]), 0);
    Window_FillTilemap(&(graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_DESCRIPTION]), 0);
    Window_FillTilemap(&(graphicsMan->windows[TOWN_MAP_WINDOW_BOTTOM_SCREEN_HEADER]), 0);
    Window_CopyToVRAM(&graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_NAME]);
    Window_ClearAndCopyToVRAM(&graphicsMan->windows[TOWN_MAP_WINDOW_SIGNPOST_NAME_1]);
    Window_ClearAndCopyToVRAM(&graphicsMan->windows[TOWN_MAP_WINDOW_SIGNPOST_NAME_2]);
    Window_ClearAndCopyToVRAM(&graphicsMan->windows[TOWN_MAP_WINDOW_LOCATION_DESCRIPTION]);
    Window_ClearAndCopyToVRAM(&graphicsMan->windows[TOWN_MAP_WINDOW_BOTTOM_SCREEN_HEADER]);
}

static void DeleteAppWindows(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    for (u16 i = 0; i < NUM_TOWN_MAP_WINDOWS; i++) {
        Window_Remove(&graphicsMan->windows[i]);
    }
}

static void DrawZoomButton(TownMapAppData *appData, u8 state, u8 drawEntireScreen)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (drawEntireScreen) {
        Bg_CopyToTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, 0, 0, HW_LCD_WIDTH / TILE_WIDTH_PIXELS, HW_LCD_HEIGHT / TILE_HEIGHT_PIXELS, appData->zoomButtonScreen->rawData, 0, 0, appData->zoomButtonScreen->screenWidth / TILE_WIDTH_PIXELS, appData->zoomButtonScreen->screenHeight / TILE_HEIGHT_PIXELS);

        if (TownMap_RouteCard_IsEnabled(appData)) {
            TownMap_RouteCard_DrawLayoutBackground(appData);
        }
    }

    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, graphicsMan->zoomButtonX, graphicsMan->zoomButtonY, 6, 7, appData->zoomButtonStates->rawData, state * 6, 0, appData->zoomButtonStates->screenWidth / TILE_WIDTH_PIXELS, appData->zoomButtonStates->screenHeight / TILE_HEIGHT_PIXELS);
}

static void ShowHiddenLocation(TownMapAppData *appData, enum HiddenLocation location)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    static const TilemapRectCopyParams hiddenLocationGraphicsRects[HIDDEN_LOCATION_MAX][4] = {
        [HIDDEN_LOCATION_FULLMOON_ISLAND] = {
            { .srcX = 5, .srcY = 0, .destX = 3, .destY = 1, .width = 2, .height = 3 },
            { .srcX = 5, .srcY = 3, .destX = 3, .destY = 2, .width = 2, .height = 2 },
            { .srcX = 8, .srcY = 0, .destX = 3, .destY = 16, .width = 4, .height = 4 },
            { .srcX = 8, .srcY = 4, .destX = 3, .destY = 16, .width = 4, .height = 4 },
        },
        [HIDDEN_LOCATION_NEWMOON_ISLAND] = {
            { .srcX = 0, .srcY = 0, .destX = 6, .destY = 1, .width = 2, .height = 3 },
            { .srcX = 0, .srcY = 3, .destX = 6, .destY = 2, .width = 2, .height = 2 },
            { .srcX = 0, .srcY = 0, .destX = 8, .destY = 16, .width = 4, .height = 4 },
            { .srcX = 0, .srcY = 4, .destX = 8, .destY = 16, .width = 4, .height = 4 },
        },
        [HIDDEN_LOCATION_SPRING_PATH] = {
            { .srcX = 0, .srcY = 0, .destX = 0, .destY = 0, .width = 0, .height = 0 },
            { .srcX = 4, .srcY = 5, .destX = 22, .destY = 13, .width = 3, .height = 3 },
            { .srcX = 0, .srcY = 0, .destX = 0, .destY = 0, .width = 0, .height = 0 },
            { .srcX = 8, .srcY = 8, .destX = 48, .destY = 42, .width = 5, .height = 6 },
        },
        [HIDDEN_LOCATION_SEABREAK_PATH] = {
            { .srcX = 2, .srcY = 0, .destX = 26, .destY = 0, .width = 3, .height = 3 },
            { .srcX = 2, .srcY = 3, .destX = 27, .destY = 0, .width = 2, .height = 9 },
            { .srcX = 4, .srcY = 0, .destX = 57, .destY = 12, .width = 4, .height = 4 },
            { .srcX = 4, .srcY = 4, .destX = 57, .destY = 12, .width = 4, .height = 19 },
        },
    };

    // The kind of messy access here is necessary to match.
    const TilemapRectCopyParams *fullScreenMapBG = &((TilemapRectCopyParams *)hiddenLocationGraphicsRects)[location * 4 + 0];
    const TilemapRectCopyParams *fullScreenMap = &((TilemapRectCopyParams *)hiddenLocationGraphicsRects)[location * 4 + 1];
    const TilemapRectCopyParams *zoomedInMapBG = &((TilemapRectCopyParams *)hiddenLocationGraphicsRects)[location * 4 + 2];
    const TilemapRectCopyParams *zoomedInMap = &((TilemapRectCopyParams *)hiddenLocationGraphicsRects)[location * 4 + 3];

    int wideOff = TOWN_MAP_WIDE_OFFSET_TILES_FOR(appData);
    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_2, fullScreenMap->destX + wideOff, fullScreenMap->destY, fullScreenMap->width, fullScreenMap->height, appData->hiddenLocationsFullScreenMapGraphics->rawData, fullScreenMap->srcX, fullScreenMap->srcY, ((appData->hiddenLocationsFullScreenMapGraphics)->screenWidth / TILE_WIDTH_PIXELS), ((appData->hiddenLocationsFullScreenMapGraphics)->screenHeight / TILE_HEIGHT_PIXELS));
    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_SUB_2, zoomedInMap->destX, zoomedInMap->destY, zoomedInMap->width, zoomedInMap->height, appData->hiddenLocationsZoomedInMapGraphics->rawData, zoomedInMap->srcX, zoomedInMap->srcY, ((appData->hiddenLocationsZoomedInMapGraphics)->screenWidth / TILE_WIDTH_PIXELS), ((appData->hiddenLocationsZoomedInMapGraphics)->screenHeight / TILE_HEIGHT_PIXELS));

    if (location == HIDDEN_LOCATION_SPRING_PATH) {
        return;
    }

    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, fullScreenMapBG->destX + wideOff, fullScreenMapBG->destY, fullScreenMapBG->width, fullScreenMapBG->height, appData->hiddenLocationsFullScreenMapGraphics->rawData, fullScreenMapBG->srcX, fullScreenMapBG->srcY, ((appData->hiddenLocationsFullScreenMapGraphics)->screenWidth / TILE_WIDTH_PIXELS), ((appData->hiddenLocationsFullScreenMapGraphics)->screenHeight / TILE_HEIGHT_PIXELS));
    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_SUB_3, zoomedInMapBG->destX, zoomedInMapBG->destY, zoomedInMapBG->width, zoomedInMapBG->height, appData->hiddenLocationsZoomedInMapGraphics->rawData, zoomedInMapBG->srcX, zoomedInMapBG->srcY, ((appData->hiddenLocationsZoomedInMapGraphics)->screenWidth / TILE_WIDTH_PIXELS), ((appData->hiddenLocationsZoomedInMapGraphics)->screenHeight / TILE_HEIGHT_PIXELS));
}

static void LoadMapGraphics(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    u8 mapW = HW_LCD_WIDTH / TILE_WIDTH_PIXELS;
    u8 mapH = HW_LCD_HEIGHT / TILE_HEIGHT_PIXELS;
    u8 srcMapW = appData->fullScreenMap->screenWidth / TILE_WIDTH_PIXELS;
    u8 srcMapH = appData->fullScreenMap->screenHeight / TILE_HEIGHT_PIXELS;
    u8 srcBgW = appData->fullScreenBG->screenWidth / TILE_WIDTH_PIXELS;
    u8 srcBgH = appData->fullScreenBG->screenHeight / TILE_HEIGHT_PIXELS;

    if (appData->wideSingleScreen && appData->mode == TOWN_MAP_MODE_ITEM) {
        // Left-align Sinnoh map (src cols 2..29 -> dest cols 0..27, 224 px) and fill
        // the right panel area (cols 28..42, 118 px) with Platinum's outer green bezel.
        Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, 0, 0, 28, mapH, appData->fullScreenBG->rawData, 2, 0, srcBgW, srcBgH);
        for (u8 col = 28; col < 43; col++) {
            Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, col, 0, 1, 21, appData->fullScreenBG->rawData, 0, 0, srcBgW, srcBgH);
            Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, col, 21, 1, 3, appData->fullScreenBG->rawData, 0, 0, srcBgW, srcBgH);
        }
        Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_2, 0, 0, 28, mapH, appData->fullScreenMap->rawData, 2, 0, srcMapW, srcMapH);
        Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, 14, 21, 2, 3, appData->fullScreenBG->rawData, 0, 21, srcBgW, srcBgH);
    } else if (appData->wideSingleScreen) {
        u8 off = TOWN_MAP_WIDE_OFFSET_TILES;
        // Fill left & right widescreen margins (cols 0..4 and 37..42) seamlessly with
        // authentic Platinum outer bezel (rows 0..20) & bottom prompt bar (rows 21..23).
        for (u8 col = 0; col < off; col++) {
            Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, col, 0, 1, mapH, appData->fullScreenBG->rawData, 0, 0, srcBgW, srcBgH);
        }
        Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, off, 0, mapW, mapH, appData->fullScreenBG->rawData, 0, 0, srcBgW, srcBgH);
        for (u8 col = off + mapW; col < 43; col++) {
            Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, col, 0, 1, mapH, appData->fullScreenBG->rawData, mapW - 1, 0, srcBgW, srcBgH);
        }
        Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_2, off, 0, mapW, mapH, appData->fullScreenMap->rawData, 0, 0, srcMapW, srcMapH);

        if (appData->mode != TOWN_MAP_MODE_FLY) {
            Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, 16 + off, 21, 2, 3, appData->fullScreenBG->rawData, 0, 21, srcBgW, srcBgH);
        }
    } else {
        Bg_CopyToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_2, 0, 0, mapW, mapH, appData->fullScreenMap->rawData, 0, 0, srcMapW, srcMapH);
        Bg_CopyToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, 0, 0, mapW, mapH, appData->fullScreenBG->rawData, 0, 0, srcBgW, srcBgH);

        if (appData->mode != TOWN_MAP_MODE_FLY) { // The town map has an arrow between the "Fly to where?" text and the location name. This removes it.
            Bg_CopyToTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, 16, 21, 2, 3, appData->fullScreenBG->rawData, 0, 21, srcBgW, srcBgH);
        }
    }

    if (!appData->wideSingleScreen) {
        DrawZoomButton(appData, 0, TRUE);
    }

    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_SUB_2, 0, 0, 512 / TILE_WIDTH_PIXELS, 512 / TILE_HEIGHT_PIXELS, appData->zoomedInMap->rawData, 0, 0, appData->zoomedInMap->screenWidth / TILE_WIDTH_PIXELS, appData->zoomedInMap->screenHeight / TILE_HEIGHT_PIXELS);
    Bg_CopyRectToTilemapRect(appData->bgConfig, BG_LAYER_SUB_3, 0, 0, 512 / TILE_WIDTH_PIXELS, 512 / TILE_HEIGHT_PIXELS, appData->zoomedInBG->rawData, 0, 0, appData->zoomedInBG->screenWidth / TILE_WIDTH_PIXELS, appData->zoomedInBG->screenHeight / TILE_HEIGHT_PIXELS);

    if (appData->unlockedHiddenLocations & (1 << HIDDEN_LOCATION_FULLMOON_ISLAND)) {
        ShowHiddenLocation(appData, HIDDEN_LOCATION_FULLMOON_ISLAND);
    }

    if (appData->unlockedHiddenLocations & (1 << HIDDEN_LOCATION_NEWMOON_ISLAND)) {
        ShowHiddenLocation(appData, HIDDEN_LOCATION_NEWMOON_ISLAND);
    }

    if (appData->unlockedHiddenLocations & (1 << HIDDEN_LOCATION_SPRING_PATH)) {
        ShowHiddenLocation(appData, HIDDEN_LOCATION_SPRING_PATH);
    }

    if (appData->unlockedHiddenLocations & (1 << HIDDEN_LOCATION_SEABREAK_PATH)) {
        ShowHiddenLocation(appData, HIDDEN_LOCATION_SEABREAK_PATH);
    }

    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_MAIN_2);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_MAIN_3);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_1);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_2);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_3);
}

static void ClearBGLayers(TownMapAppData *appData)
{
    Bg_SetOffset(appData->bgConfig, BG_LAYER_SUB_2, BG_OFFSET_UPDATE_SET_Y, 0);
    Bg_SetOffset(appData->bgConfig, BG_LAYER_SUB_3, BG_OFFSET_UPDATE_SET_Y, 0);
    Bg_SetOffset(appData->bgConfig, BG_LAYER_SUB_2, BG_OFFSET_UPDATE_SET_X, 0);
    Bg_SetOffset(appData->bgConfig, BG_LAYER_SUB_3, BG_OFFSET_UPDATE_SET_X, 0);

    u8 mainW = appData->wideSingleScreen ? 64 : 32;
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_MAIN_0, 0x0, 0, 0, mainW, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_MAIN_1, 0x0, 0, 0, mainW, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_MAIN_2, 0x0, 0, 0, mainW, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_MAIN_3, 0x0, 0, 0, mainW, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_0, 0x0, 0, 0, 32, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, 0x0, 0, 0, 32, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_2, 0x0, 0, 0, 32, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
    Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_3, 0x0, 0, 0, 32, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);

    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_MAIN_0);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_MAIN_1);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_MAIN_2);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_MAIN_3);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_0);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_1);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_2);
    Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_3);
}

enum {
    SPRITE_TEMPLATE_ZOOM_BUTTON_SHOCKWAVE = 0,
    SPRITE_TEMPLATE_CURSOR,
    SPRITE_TEMPLATE_PLAYER_ICONS,
};

static const SpriteTemplateFromResourceHeader sTownMapSpriteTemplates[] = {
    [SPRITE_TEMPLATE_ZOOM_BUTTON_SHOCKWAVE] = {
        .resourceHeaderID = TownMap_Template_ZoomButtonShockwave,
        .x = 0,
        .y = 0,
        .z = 0,
        .animIdx = 0,
        .priority = 0,
        .plttIdx = 0,
        .vramType = NNS_G2D_VRAM_TYPE_2DSUB,
    },
    [SPRITE_TEMPLATE_CURSOR] = {
        .resourceHeaderID = TownMap_Template_Cursor,
        .x = 0,
        .y = 0,
        .z = 0,
        .animIdx = 0,
        .priority = 0,
        .plttIdx = 0,
        .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    },
    [SPRITE_TEMPLATE_PLAYER_ICONS] = {
        .resourceHeaderID = TownMap_Template_PlayerIcons,
        .x = 0,
        .y = 0,
        .z = 0,
        .animIdx = 0,
        .priority = 1,
        .plttIdx = 1,
        .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    },
};

static void CreateSprites(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    SpriteTemplateFromResourceHeader playerIconTemplate = sTownMapSpriteTemplates[SPRITE_TEMPLATE_PLAYER_ICONS];

    graphicsMan->zoomBtnShockwave = SpriteSystem_NewSpriteFromResourceHeader(appData->spriteSystem, appData->spriteMan, &sTownMapSpriteTemplates[SPRITE_TEMPLATE_ZOOM_BUTTON_SHOCKWAVE]);

    Sprite_SetDrawFlag(graphicsMan->zoomBtnShockwave, FALSE);
    Sprite_SetAnimSpeed(graphicsMan->zoomBtnShockwave, FX32_ONE);
    Sprite_SetPositionXY(graphicsMan->zoomBtnShockwave, graphicsMan->zoomButtonX * 8 + 24, graphicsMan->zoomButtonY * 8 + 28);

    graphicsMan->cursorSprite = SpriteSystem_NewSpriteFromResourceHeader(appData->spriteSystem, appData->spriteMan, &sTownMapSpriteTemplates[SPRITE_TEMPLATE_CURSOR]);

    Sprite_SetDrawFlag(graphicsMan->cursorSprite, TRUE);
    Sprite_SetAnimSpeed(graphicsMan->cursorSprite, FX32_CONST(2));
    Sprite_SetAnimateFlag(graphicsMan->cursorSprite, TRUE);
    Sprite_SetPositionXY(graphicsMan->cursorSprite, TOWN_MAP_SCREEN_X(appData, graphicsMan->cursorX), TOWN_MAP_GRID_Y(graphicsMan->cursorZ));

    if (appData->context->trainerGender == GENDER_MALE) {
        playerIconTemplate.plttIdx = 1;
    } else {
        playerIconTemplate.plttIdx = 0;
    }

    graphicsMan->playerSprite = SpriteSystem_NewSpriteFromResourceHeader(appData->spriteSystem, appData->spriteMan, &playerIconTemplate);

    Sprite_SetDrawFlag(graphicsMan->playerSprite, TRUE);
    Sprite_SetAnimFrame(graphicsMan->playerSprite, appData->context->trainerGender);
    Sprite_SetPositionXY(graphicsMan->playerSprite, TOWN_MAP_SCREEN_X(appData, graphicsMan->cursorX), TOWN_MAP_GRID_Y(graphicsMan->cursorZ));
}

static void MoveZoomedInMap(TownMapAppData *appData, int x, int y)
{
    if (x < 8) {
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_2, BG_OFFSET_UPDATE_SET_X, 8);
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_3, BG_OFFSET_UPDATE_SET_X, 8);
    } else if (x > 256 - 8) {
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_2, BG_OFFSET_UPDATE_SET_X, 256 - 8);
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_3, BG_OFFSET_UPDATE_SET_X, 256 - 8);
    } else {
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_2, BG_OFFSET_UPDATE_SET_X, x);
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_3, BG_OFFSET_UPDATE_SET_X, x);
    }

    if (y < (72 + 8)) {
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_2, BG_OFFSET_UPDATE_SET_Y, (72 + 8));
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_3, BG_OFFSET_UPDATE_SET_Y, (72 + 8));
    } else if (y > 240 + 72 - 8) {
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_2, BG_OFFSET_UPDATE_SET_Y, 240 + 72 - 8);
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_3, BG_OFFSET_UPDATE_SET_Y, 240 + 72 - 8);
    } else {
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_2, BG_OFFSET_UPDATE_SET_Y, y);
        Bg_ScheduleScroll(appData->bgConfig, BG_LAYER_SUB_3, BG_OFFSET_UPDATE_SET_Y, y);
    }
}

static int GetHistoryEntryForPos(TownMapLocationHistory *appData, int x, int y)
{
    for (int i = 0; i < appData->entryCount; i++) {
        if ((appData->entries[i].x == x) && (appData->entries[i].y == y)) {
            return i;
        }
    }

    return -1;
}

static void LoadLocationHistory(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    static const u16 directionMapping[4] = { 0, 2, 3, 1 };
    static const SpriteTemplateFromResourceHeader spriteTemplate = {
        .resourceHeaderID = TownMap_Template_LocationHistoryDot,
        .x = 0,
        .y = 0,
        .z = 0,
        .animIdx = 0,
        .priority = 2,
        .plttIdx = 2,
        .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    };

    MI_CpuClear8(&(graphicsMan->locationHistory), sizeof(TownMapLocationHistory));

    for (int i = 0; i < TOWN_MAP_HISTORY_LENGTH; i++) {
        TownMapLocationHistoryEntry *entry = &(appData->context->locationHistory[i]);

        if (entry->isSet == FALSE) {
            break;
        }

        if ((entry->x == appData->playerX) && (entry->z == appData->playerZ)) {
            continue;
        }

        int entryIdx = GetHistoryEntryForPos(&(graphicsMan->locationHistory), entry->x, entry->z);
        TownMapLocationHistoryEntryWithSprite *entryWithSprite;

        if (entryIdx < 0) {
            entryWithSprite = &(graphicsMan->locationHistory.entries[graphicsMan->locationHistory.entryCount++]);
        } else {
            entryWithSprite = &(graphicsMan->locationHistory.entries[entryIdx]);
        }

        entryWithSprite->x = entry->x;
        entryWithSprite->y = entry->z;

        if (entry->faceDirection > 3) {
            entryWithSprite->faceDirection = 0;
        } else {
            entryWithSprite->faceDirection = directionMapping[entry->faceDirection];
        }

        entryWithSprite->index = i;
        entryWithSprite->isSet = TRUE;

        entryWithSprite->sprite = SpriteSystem_NewSpriteFromResourceHeader(appData->spriteSystem, appData->spriteMan, &(spriteTemplate));

        Sprite_SetPositionXY(entryWithSprite->sprite, TOWN_MAP_SCREEN_X(appData, entryWithSprite->x), TOWN_MAP_GRID_Y(entryWithSprite->y));
        Sprite_SetPriority(entryWithSprite->sprite, 2);
        Sprite_SetDrawFlag(entryWithSprite->sprite, FALSE);
    }

    if (graphicsMan->locationHistory.entryCount == 0) {
        return;
    }

    graphicsMan->locationHistory.currentShownIdx = graphicsMan->locationHistory.entryCount - 1;
    graphicsMan->locationHistory.sysTask = SysTask_Start(Task_UpdateShownLocationHistoryIdx, &graphicsMan->locationHistory, 1);
}

static void Task_UpdateShownLocationHistoryIdx(SysTask *sysTask, void *_locationHistory)
{
    TownMapLocationHistory *locationHistory = (TownMapLocationHistory *)_locationHistory;

    if (locationHistory->frameCount++ % 26 > 0) {
        return;
    }

    Sprite_SetDrawFlag(locationHistory->entries[locationHistory->previousShownIdx].sprite, FALSE);
    Sprite_SetDrawFlag(locationHistory->entries[locationHistory->currentShownIdx].sprite, TRUE);

    locationHistory->previousShownIdx = locationHistory->currentShownIdx;
    locationHistory->currentShownIdx = (locationHistory->currentShownIdx + (locationHistory->entryCount - 1)) % locationHistory->entryCount;

    if (locationHistory->frameCount > 26 * 10) {
        locationHistory->frameCount = 1;
    }
}

static void DeleteLocationHistorySprites(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    if (graphicsMan->locationHistory.sysTask != NULL) {
        SysTask_Done(graphicsMan->locationHistory.sysTask);
    }

    for (int i = 0; i < graphicsMan->locationHistory.entryCount; i++) {
        TownMapLocationHistoryEntryWithSprite *historyEntry = &(graphicsMan->locationHistory.entries[i]);
        Sprite_Delete2(historyEntry->sprite);
    }
}

static void SwitchBottomScreen(TownMapAppData *appData, BOOL isShowingZoomedInMap)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    graphicsMan->taskState = 0;
    graphicsMan->taskFrameCount = 0;

    if (isShowingZoomedInMap == FALSE) {
        graphicsMan->sysTask = SysTask_Start(Task_SwitchBottomScreenToZoomedMap, appData, 0);
    } else {
        graphicsMan->sysTask = SysTask_Start(Task_SwitchBottomScreenToZoomButton, appData, 0);
    }
}

static void Task_SwitchBottomScreenToZoomedMap(SysTask *sysTask, void *_appData)
{
    TownMapAppData *appData = (TownMapAppData *)_appData;
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    static const u8 zoomBtnStateSequence[] = { 1, 2, 1, 0 };

    switch (graphicsMan->taskState) {
    case 0:
        Sprite_SetDrawFlag(graphicsMan->zoomBtnShockwave, TRUE);
        Sprite_SetAnimateFlag(graphicsMan->zoomBtnShockwave, 1);
        Sprite_SetAnimFrame(graphicsMan->zoomBtnShockwave, 1);
        Sound_PlayEffect(SEQ_SE_DP_BUTTON9_sseq);
        graphicsMan->taskState++;
        break;
    case 1:
        if (graphicsMan->taskFrameCount % 2) {
            DrawZoomButton(appData, zoomBtnStateSequence[graphicsMan->taskFrameCount / 2], FALSE);
            Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_1);
        }

        if (graphicsMan->taskFrameCount++ > 7) {
            graphicsMan->taskState++;
        }

        break;
    case 2:
        Sprite_SetDrawFlag(graphicsMan->zoomBtnShockwave, FALSE);
        Sprite_SetAnimateFlag(graphicsMan->zoomBtnShockwave, FALSE);

        appData->dummy_14 = 0;
        StartScreenFade(FADE_SUB_ONLY, FADE_TYPE_UNK_13, FADE_TYPE_DOWNWARD_OUT, COLOR_BLACK, 8, 1, appData->heapID);
        graphicsMan->taskState++;
        break;
    case 3:
        if (!IsScreenFadeDone()) {
            return;
        }

        graphicsMan->showingZoomedInMap = 1;

        Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_0, 0x0, 0, 0, 32, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
        Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_1, 0x0, 0, 0, 32, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);

        TownMap_RouteCard_Hide(appData);
        PrintBottomScreenHeader(appData, &(graphicsMan->windows[TOWN_MAP_WINDOW_BOTTOM_SCREEN_HEADER]));
        UpdateHoveredLocation(appData);
        UpdateBottomScreenText(appData);

        appData->dummy_14 = 0;
        StartScreenFade(FADE_SUB_ONLY, FADE_TYPE_UNK_13, FADE_TYPE_UNK_5, COLOR_BLACK, 8, 1, appData->heapID);
        graphicsMan->taskState++;
        break;
    case 4:
        if (!IsScreenFadeDone()) {
            return;
        }

        graphicsMan->taskFrameCount = 0;
        graphicsMan->taskState = 0;
        graphicsMan->zoomedInMapTransitionStage -= 2;

        SysTask_Done(sysTask);

        graphicsMan->sysTask = NULL;
        break;
    }
}

static void Task_SwitchBottomScreenToZoomButton(SysTask *sysTask, void *_appData)
{
    TownMapAppData *appData = (TownMapAppData *)_appData;
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;

    switch (graphicsMan->taskState) {
    case 0:
        appData->dummy_14 = 0;
        StartScreenFade(FADE_SUB_ONLY, FADE_TYPE_UNK_13, FADE_TYPE_DOWNWARD_OUT, COLOR_BLACK, 8, 1, appData->heapID);
        Sound_PlayEffect(SEQ_SE_DP_MEKURU3_sseq);
        graphicsMan->taskState++;
        break;
    case 1:
        if (!IsScreenFadeDone()) {
            return;
        }

        Bg_FillTilemapRect(appData->bgConfig, BG_LAYER_SUB_0, 0x0, 0, 0, 32, 32, TILEMAP_FILL_VAL_INCLUDES_PALETTE);
        DrawZoomButton(appData, 0, TRUE);
        TownMap_RouteCard_DrawBottomScreen(appData);
        Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_0);
        Bg_ScheduleTilemapTransfer(appData->bgConfig, BG_LAYER_SUB_1);
        appData->dummy_14 = 0;
        StartScreenFade(FADE_SUB_ONLY, FADE_TYPE_UNK_13, FADE_TYPE_UNK_5, COLOR_BLACK, 8, 1, appData->heapID);
        graphicsMan->taskState++;
        break;
    case 2:
        if (!IsScreenFadeDone()) {
            return;
        }

        graphicsMan->showingZoomedInMap = FALSE;
        graphicsMan->taskState = 0;
        graphicsMan->taskFrameCount = 0;
        graphicsMan->zoomedInMapTransitionStage -= 2;
        SysTask_Done(sysTask);
        graphicsMan->sysTask = NULL;
        return;
    }

    return;
}

static BOOL CanFlyToHoveredLocation(TownMapAppData *appData)
{
    TownMapGraphicsManager *graphicsMan = appData->graphicsMan;
    TownMapAppFlyLocation *flyLocation = NULL;

    if (graphicsMan->hoveredBlock == NULL) {
        return FALSE;
    }

    flyLocation = TownMap_GetFlyLocationAtPos(graphicsMan->flyLocations, graphicsMan->hoveredLocationMapHeader, graphicsMan->cursorX, graphicsMan->cursorZ);

    if ((flyLocation == NULL) || (flyLocation->isUnlocked == FALSE)) {
        return FALSE;
    }

    appData->context->flyLocationSelected = TRUE;
    appData->context->flyLocationX = graphicsMan->cursorX;
    appData->context->flyLocationZ = graphicsMan->cursorZ;
    appData->context->flyLocationMapHeader = graphicsMan->hoveredLocationMapHeader;

    return TRUE;
}
