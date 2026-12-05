// Route-entry strip under the map-name sign. See include/overlay005/route_dex_banner.h.

#include "overlay005/route_dex_banner.h"

#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "constants/graphics.h"

#include "gx_layers.h"
#include "heap.h"
#include "route_dex.h"
#include "route_dex_card.h"

#ifdef SDK_PORT
#include "port/sim_config_prj.h"
#endif

// Placement in the main-screen 2D (256x192; centred in the wide layout). The card box starts
// at x 4 like the sign's art; its panel top (box y + 18) sits just under the sign's frame and
// the count tab / 100% badge stand beside the sign.
#define BANNER_X           4
#define BANNER_REST_Y      20
// OBJ priority: while sliding, 1 = behind the sign (BG3, priority 0) so the strip comes out from
// under it, in front of the 3D map (BG0, priority 1). At rest, 0: the field's 3D actors (player,
// NPCs) are composited above priority-1 OBJs, and the resting strip never overlaps the sign.
#define BANNER_PRIO_MOVING 1
#define BANNER_PRIO_REST   0
// The sign (17 tiles from x 0) ends at x 132; keep the count tab and badge right of it.
#define BANNER_TAB_MIN_X   (140 - BANNER_X)
#define BANNER_SLIDE_TICKS 10 // at 30 Hz logic
#define BANNER_HOLD_TICKS  90 // ~3 s at 30 Hz logic

enum RouteDexBannerPhase {
    BANNER_PHASE_WAIT_SIGN = 0,
    BANNER_PHASE_SLIDE_IN,
    BANNER_PHASE_HOLD,
    BANNER_PHASE_DONE_HOLD,
    BANNER_PHASE_SLIDE_OUT,
};

struct RouteDexBanner {
    RouteDexCardView *view;
    RouteDexCardView *debugGrid; // SIM_ROUTE_DEX_DEBUG_GRID=oam|win: a Town Map style card too
    BOOL debugGridWindow;
    SaveData *saveData;
    u16 mapHeaderID;
    u8 phase;
    BOOL shown; // reached its rest position at least once
    BOOL objWasOn;
    int timer;
    int height;
    int slideY; // y when the sign started to slide out
};

static int TickScale(void)
{
#ifdef SDK_PORT
    if (SIM_Config_prj_DoubleStep()) {
        return 2;
    }
#endif

    return 1;
}

static BOOL BannerDebug(void)
{
    const char *env = getenv("SIM_ROUTE_DEX_DEBUG");
    return env != NULL && env[0] == '1';
}

// Dev aid for the Town Map integration: SIM_ROUTE_DEX_DEBUG_GRID=oam shows the same card as a
// GRID view (5 columns) with OAM chrome at the bottom left; =win puts its chrome in a BG Window
// on BG1 (raised to priority 0 while shown), exercising ROUTE_DEX_CARD_CHROME_WINDOW.
static void BannerDebugGrid(RouteDexBanner *banner, BgConfig *bgConfig, const RouteDexCard *card, enum HeapID heapID)
{
    const char *env = getenv("SIM_ROUTE_DEX_DEBUG_GRID");

    if (env == NULL || (strcmp(env, "oam") != 0 && strcmp(env, "win") != 0)) {
        return;
    }

    RouteDexCardViewTemplate tmpl;
    memset(&tmpl, 0, sizeof(tmpl));
    tmpl.layout = ROUTE_DEX_CARD_LAYOUT_GRID;
    tmpl.columns = 5;
    tmpl.screen = DS_SCREEN_MAIN;
    tmpl.oamPriority = 0;
    tmpl.objPlttSlot = -1;
    tmpl.heapID = heapID;

    if (strcmp(env, "win") == 0) {
        tmpl.chrome = ROUTE_DEX_CARD_CHROME_WINDOW;
        tmpl.bgLayer = BG_LAYER_MAIN_1;
        tmpl.bgPalette = 10;
        tmpl.bgBaseTile = 32;
        banner->debugGridWindow = TRUE;
        Bg_SetPriority(BG_LAYER_MAIN_1, 0);
        GXLayers_EngineAToggleLayers(GX_PLANEMASK_BG1, TRUE);
    } else {
        tmpl.chrome = ROUTE_DEX_CARD_CHROME_OAM;
    }

    banner->debugGrid = RouteDexCardView_New(&tmpl, bgConfig, card, NULL);

    if (banner->debugGrid != NULL) {
        int w, h;

        RouteDexCardView_GetSize(banner->debugGrid, &w, &h);
        RouteDexCardView_SetPosition(banner->debugGrid, 8, 184 - h);
        RouteDexCardView_SetVisible(banner->debugGrid, TRUE);
    }
}

// On by default. Headless/control runs keep it off unless SIM_ROUTE_DEX_BANNER=1 or a fake card
// is requested (SIM_ROUTE_DEX_FAKE), so existing golden screenshots taken right after a map
// load stay identical (same rule as the phenomena / wide camera). SIM_ROUTE_DEX_BANNER=0 turns
// it off everywhere.
static BOOL BannerEnabled(void)
{
    const char *env = getenv("SIM_ROUTE_DEX_BANNER");

    if (env != NULL && env[0] != '\0') {
        return env[0] != '0';
    }

    if (RouteDexCard_IsFakeEnabled()) {
        return TRUE;
    }

    const char *headless = getenv("SIM_HEADLESS");

    if ((headless != NULL && headless[0] != '\0' && headless[0] != '0') || getenv("SIM_CONTROL") != NULL) {
        return FALSE;
    }

    return TRUE;
}

RouteDexBanner *RouteDexBanner_New(BgConfig *bgConfig, SaveData *saveData, u16 mapHeaderID, enum HeapID heapID)
{
    RouteDexCard card;

    if (saveData == NULL || !BannerEnabled() || !RouteDexCard_ShouldShowOnEntry(saveData, mapHeaderID) || !RouteDexCard_Get(saveData, mapHeaderID, &card) || card.numTiles == 0) {
        return NULL;
    }

    RouteDexCardViewTemplate tmpl;
    memset(&tmpl, 0, sizeof(tmpl));
    tmpl.layout = ROUTE_DEX_CARD_LAYOUT_ROW;
    tmpl.columns = 0;
    tmpl.screen = DS_SCREEN_MAIN;
    tmpl.oamPriority = BANNER_PRIO_MOVING;
    tmpl.rowTabMinX = BANNER_TAB_MIN_X;
    tmpl.chrome = ROUTE_DEX_CARD_CHROME_OAM;
    tmpl.objPlttSlot = -1;
    tmpl.heapID = heapID;

    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    RouteDexCardView *view = RouteDexCardView_New(&tmpl, bgConfig, &card, NULL);
    clock_gettime(CLOCK_MONOTONIC, &t1);

    if (view == NULL) {
        if (BannerDebug()) {
            fprintf(stderr, "[routedex] banner: card view failed for map %d\n", mapHeaderID);
        }

        return NULL;
    }

    RouteDexBanner *banner = Heap_Alloc(heapID, sizeof(RouteDexBanner));
    memset(banner, 0, sizeof(*banner));
    banner->view = view;
    banner->saveData = saveData;
    banner->mapHeaderID = mapHeaderID;
    banner->phase = BANNER_PHASE_WAIT_SIGN;

    int w;
    RouteDexCardView_GetSize(view, &w, &banner->height);
    RouteDexCardView_SetPosition(view, BANNER_X, -banner->height);

    BannerDebugGrid(banner, bgConfig, &card, heapID);

    banner->objWasOn = (GXLayers_EngineAGetLayers() & GX_PLANEMASK_OBJ) != 0;
    GXLayers_EngineAToggleLayers(GX_PLANEMASK_OBJ, TRUE);

    if (BannerDebug()) {
        fprintf(stderr, "[routedex] banner: map %d tiles %d filled %d box %dx%d built in %.2f ms\n", mapHeaderID, card.numTiles, card.numFilled, w, banner->height, (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6);
    }

    return banner;
}

void RouteDexBanner_Tick(RouteDexBanner *banner, int signOffset, int signHiddenOffset, BOOL signResting)
{
    if (banner == NULL) {
        return;
    }

    int slideTicks = BANNER_SLIDE_TICKS * TickScale();
    int holdTicks = BANNER_HOLD_TICKS * TickScale();
    int hiddenY = -banner->height;
    int y = hiddenY;

    switch (banner->phase) {
    case BANNER_PHASE_WAIT_SIGN:
        if (signResting) {
            banner->phase = BANNER_PHASE_SLIDE_IN;
            banner->timer = 0;
            RouteDexCardView_SetVisible(banner->view, TRUE);
        }

        y = hiddenY;
        break;
    case BANNER_PHASE_SLIDE_IN:
        banner->timer++;
        y = hiddenY + (BANNER_REST_Y - hiddenY) * banner->timer / slideTicks;

        if (banner->timer >= slideTicks) {
            banner->phase = BANNER_PHASE_HOLD;
            banner->timer = 0;
            banner->shown = TRUE;
            y = BANNER_REST_Y;
        }

        break;
    case BANNER_PHASE_HOLD:
        if (++banner->timer >= holdTicks) {
            banner->phase = BANNER_PHASE_DONE_HOLD;
        }

        y = BANNER_REST_Y;
        break;
    case BANNER_PHASE_DONE_HOLD:
        y = BANNER_REST_Y;
        break;
    case BANNER_PHASE_SLIDE_OUT:
        break;
    }

    // The sign started sliding out (normally after the hold, or early when a new map name
    // replaces it): follow it out, scaled so both leave the screen together.
    if (!signResting && banner->phase != BANNER_PHASE_WAIT_SIGN) {
        if (banner->phase != BANNER_PHASE_SLIDE_OUT) {
            int x;

            RouteDexCardView_GetPosition(banner->view, &x, &banner->slideY);
            banner->phase = BANNER_PHASE_SLIDE_OUT;
        }

        int range = signHiddenOffset > 0 ? signHiddenOffset : 1;
        int off = signOffset < 0 ? 0 : (signOffset > range ? range : signOffset);

        y = banner->slideY - (banner->slideY - hiddenY) * off / range;
    }

    BOOL resting = banner->phase == BANNER_PHASE_HOLD || banner->phase == BANNER_PHASE_DONE_HOLD;

    RouteDexCardView_SetOamPriority(banner->view, resting ? BANNER_PRIO_REST : BANNER_PRIO_MOVING);
    RouteDexCardView_SetPosition(banner->view, BANNER_X, y);
    RouteDexCardView_SetVisible(banner->view, y > hiddenY);
    RouteDexCardView_Update(banner->view);
    RouteDexCardView_Update(banner->debugGrid);
}

BOOL RouteDexBanner_WantsHold(const RouteDexBanner *banner)
{
    if (banner == NULL) {
        return FALSE;
    }

    return banner->phase == BANNER_PHASE_WAIT_SIGN || banner->phase == BANNER_PHASE_SLIDE_IN || banner->phase == BANNER_PHASE_HOLD;
}

void RouteDexBanner_Free(RouteDexBanner *banner)
{
    if (banner == NULL) {
        return;
    }

    if (BannerDebug()) {
        fprintf(stderr, "[routedex] banner: free map %d shown %d phase %d\n", banner->mapHeaderID, banner->shown, banner->phase);
    }

    if (banner->shown) {
        RouteDexCard_MarkShownOnEntry(banner->saveData, banner->mapHeaderID);
    }

    RouteDexCardView_Free(banner->view);
    RouteDexCardView_Free(banner->debugGrid);

    if (banner->debugGridWindow) {
        Bg_SetPriority(BG_LAYER_MAIN_1, 3);
    }

    if (!banner->objWasOn) {
        GXLayers_EngineAToggleLayers(GX_PLANEMASK_OBJ, FALSE);
    }

    Heap_Free(banner);
}
