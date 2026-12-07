#include "overlay005/field_skybox.h"

#include <nitro.h>
#include <nnsys.h>

#include "constants/field/map.h"
#include "constants/rtc.h"

#include "field/field_system.h"
#include "overlay005/field_camera_zones.h"
#include "overlay005/fog_manager.h"

#include "camera.h"
#include "map_header.h"
#include "math_util.h"
#include "rtc.h"

#ifdef SDK_PORT
#include "port/sim_config_prj.h"
#endif

// Sky dome rendered as a camera-centered northern backdrop arc (azimuth -72..+72 deg)
// so EVERY vertex stays strictly in front of the camera (z_view < 0, 0 < w < 2047*FX32_ONE).
// Keeping w < 2047 avoids 24-bit W truncation in the DS/sim geometry engine while
// placing the sky strictly behind all world chunks and distant skyline props (d <= 1100).
#define SKY_RADIUS      FX16_CONST(1.8)
#define SKY_ARC_DEG     72
#define SKY_ARC_SEGS    24

typedef struct SkyPalette {
    GXRgb zenith;
    GXRgb upperSky;
    GXRgb midSky;
    GXRgb lowerSky;
    GXRgb horizonMist;
    GXRgb seaFar;
    GXRgb seaDeep;
    GXRgb cloudLit;
    GXRgb cloudShade;
    GXRgb sunMoon;
    GXRgb sunHalo;
    BOOL showSun;
    BOOL showMoonStars;
} SkyPalette;

static const SkyPalette sSkyPalettes[] = {
    [TIMEOFDAY_MORNING] = {
        .zenith = GX_RGB(10, 20, 30),
        .upperSky = GX_RGB(14, 24, 31),
        .midSky = GX_RGB(19, 27, 31),
        .lowerSky = GX_RGB(26, 29, 29),
        .horizonMist = GX_RGB(30, 28, 25),
        .seaFar = GX_RGB(16, 23, 28),
        .seaDeep = GX_RGB(7, 15, 24),
        .cloudLit = GX_RGB(31, 31, 30),
        .cloudShade = GX_RGB(24, 26, 29),
        .sunMoon = GX_RGB(31, 30, 22),
        .sunHalo = GX_RGB(31, 26, 18),
        .showSun = TRUE,
        .showMoonStars = FALSE,
    },
    [TIMEOFDAY_DAY] = {
        // Vibrant Pokemon Black & White Skyarrow Bridge cerulean sky
        .zenith = GX_RGB(6, 16, 30),
        .upperSky = GX_RGB(9, 20, 31),
        .midSky = GX_RGB(13, 23, 31),
        .lowerSky = GX_RGB(19, 27, 31),
        .horizonMist = GX_RGB(26, 30, 31),
        .seaFar = GX_RGB(11, 20, 29),
        .seaDeep = GX_RGB(4, 13, 24),
        .cloudLit = GX_RGB(31, 31, 31),
        .cloudShade = GX_RGB(23, 27, 30),
        .sunMoon = GX_RGB(31, 31, 28),
        .sunHalo = GX_RGB(28, 30, 31),
        .showSun = FALSE,
        .showMoonStars = FALSE,
    },
    [TIMEOFDAY_TWILIGHT] = {
        // Golden-hour Canalave sunset: violet zenith -> coral -> warm gold horizon
        .zenith = GX_RGB(8, 5, 15),
        .upperSky = GX_RGB(16, 8, 17),
        .midSky = GX_RGB(26, 12, 13),
        .lowerSky = GX_RGB(31, 19, 10),
        .horizonMist = GX_RGB(31, 25, 13),
        .seaFar = GX_RGB(25, 15, 10),
        .seaDeep = GX_RGB(12, 7, 12),
        .cloudLit = GX_RGB(31, 26, 15),
        .cloudShade = GX_RGB(21, 10, 14),
        .sunMoon = GX_RGB(31, 30, 20),
        .sunHalo = GX_RGB(31, 21, 10),
        .showSun = TRUE,
        .showMoonStars = FALSE,
    },
    [TIMEOFDAY_NIGHT] = {
        // Crisp starry harbor night: deep indigo + crescent moon + stars
        .zenith = GX_RGB(1, 2, 6),
        .upperSky = GX_RGB(2, 3, 9),
        .midSky = GX_RGB(3, 5, 13),
        .lowerSky = GX_RGB(5, 7, 16),
        .horizonMist = GX_RGB(7, 9, 17),
        .seaFar = GX_RGB(4, 6, 13),
        .seaDeep = GX_RGB(2, 3, 8),
        .cloudLit = GX_RGB(8, 10, 18),
        .cloudShade = GX_RGB(4, 5, 11),
        .sunMoon = GX_RGB(31, 30, 22),
        .sunHalo = GX_RGB(18, 19, 22),
        .showSun = FALSE,
        .showMoonStars = TRUE,
    },
    [TIMEOFDAY_LATE_NIGHT] = {
        .zenith = GX_RGB(1, 1, 5),
        .upperSky = GX_RGB(2, 2, 8),
        .midSky = GX_RGB(3, 4, 11),
        .lowerSky = GX_RGB(4, 6, 14),
        .horizonMist = GX_RGB(6, 8, 15),
        .seaFar = GX_RGB(3, 5, 11),
        .seaDeep = GX_RGB(1, 2, 7),
        .cloudLit = GX_RGB(7, 8, 15),
        .cloudShade = GX_RGB(3, 4, 9),
        .sunMoon = GX_RGB(31, 30, 22),
        .sunHalo = GX_RGB(16, 17, 20),
        .showSun = FALSE,
        .showMoonStars = TRUE,
    },
};

static u32 sSkyFrame = 0;

static u16 DegToAz(s32 deg)
{
    return (u16)((deg * 65536) / 360);
}

// Draws a horizontal sky gradient band strictly over the northern front arc
// centered on azCenter (-SKY_ARC_DEG .. +SKY_ARC_DEG) so no vertex ever goes behind the camera.
static void DrawFrontArcBand(u16 azCenter, fx16 yBottom, fx16 yTop, GXRgb colBottom, GXRgb colTop)
{
    int i;
    s32 startDeg = -SKY_ARC_DEG;
    s32 spanDeg = SKY_ARC_DEG * 2;

    G3_Begin(GX_BEGIN_QUADS);
    for (i = 0; i < SKY_ARC_SEGS; i++) {
        s32 d0 = startDeg + (spanDeg * i) / SKY_ARC_SEGS;
        s32 d1 = startDeg + (spanDeg * (i + 1)) / SKY_ARC_SEGS;
        u16 a0 = (u16)(azCenter + DegToAz(d0));
        u16 a1 = (u16)(azCenter + DegToAz(d1));
        fx16 x0 = (fx16)FX_Mul(FX_SinIdx(a0), SKY_RADIUS);
        fx16 z0 = (fx16)(-FX_Mul(FX_CosIdx(a0), SKY_RADIUS));
        fx16 x1 = (fx16)FX_Mul(FX_SinIdx(a1), SKY_RADIUS);
        fx16 z1 = (fx16)(-FX_Mul(FX_CosIdx(a1), SKY_RADIUS));

        G3_Color(colBottom);
        G3_Vtx(x0, yBottom, z0);
        G3_Vtx(x1, yBottom, z1);
        G3_Color(colTop);
        G3_Vtx(x1, yTop, z1);
        G3_Vtx(x0, yTop, z0);
    }
    G3_End();
}

static void DrawArcQuad(fx16 radius, u16 azCenter, u16 azHalfWidth, fx16 y0, fx16 y1, GXRgb colBottom, GXRgb colTop)
{
    u16 a0 = (u16)(azCenter - azHalfWidth);
    u16 a1 = (u16)(azCenter + azHalfWidth);
    fx16 x0 = (fx16)FX_Mul(FX_SinIdx(a0), radius);
    fx16 z0 = (fx16)(-FX_Mul(FX_CosIdx(a0), radius));
    fx16 x1 = (fx16)FX_Mul(FX_SinIdx(a1), radius);
    fx16 z1 = (fx16)(-FX_Mul(FX_CosIdx(a1), radius));

    G3_Begin(GX_BEGIN_QUADS);
    G3_Color(colBottom);
    G3_Vtx(x0, y0, z0);
    G3_Vtx(x1, y0, z1);
    G3_Color(colTop);
    G3_Vtx(x1, y1, z1);
    G3_Vtx(x0, y1, z0);
    G3_End();
}

// Crisp Gen 5 stepped-silhouette cloud bank (wide flat base + 2 stepped puffs + underside shade).
static void DrawSteppedCloud(fx16 radius, u16 azCenter, u16 halfWidth, fx16 yBase, fx16 height, GXRgb lit, GXRgb shade)
{
    fx16 shadeH = (fx16)(height / 3);
    fx16 midTop = (fx16)(yBase + (height * 2) / 3);
    fx16 peakTop = (fx16)(yBase + height);

    DrawArcQuad(radius, azCenter, halfWidth, yBase, (fx16)(yBase + shadeH), shade, shade);
    DrawArcQuad(radius, azCenter, (u16)((halfWidth * 9) / 10), (fx16)(yBase + shadeH), midTop, lit, lit);
    DrawArcQuad(radius, (u16)(azCenter - halfWidth / 5), (u16)((halfWidth * 5) / 10), midTop, peakTop, lit, lit);
    DrawArcQuad(radius, (u16)(azCenter + halfWidth / 3), (u16)((halfWidth * 3) / 10), midTop, (fx16)(midTop + (height / 5)), lit, lit);
}

static void DrawNightStarfield(fx16 radius, u32 frame)
{
    static const struct {
        s16 azDeg;
        s16 yMilli;
        u8 size;
        u8 phase;
    } sStars[] = {
        { -44, 150, 7,  0 }, { -38, 70,  6,  5 }, { -32, 220, 8,  2 },
        { -26, 120, 6,  7 }, { -21, 185, 9,  1 }, { -16, 45,  6,  4 },
        { -12, 240, 7,  6 }, { -7,  135, 8,  3 }, { -3,  65,  6,  8 },
        {  2,  205, 7,  2 }, {  6,  95,  6,  5 }, {  11, 250, 9,  0 },
        {  16, 155, 7,  7 }, {  21, 55,  6,  1 }, {  26, 210, 8,  4 },
        {  31, 105, 6,  6 }, {  36, 175, 7,  3 }, {  42, 70,  6,  8 },
        {  46, 225, 8,  2 }, {  50, 125, 6,  5 }, { -29, 25,  5,  3 },
        { -14, 30,  6,  6 }, {  10, 28,  5,  2 }, {  28, 32,  6,  4 },
    };
    int i;

    for (i = 0; i < (int)NELEMS(sStars); i++) {
        u16 az = DegToAz(sStars[i].azDeg);
        fx16 y = (fx16)((sStars[i].yMilli * FX16_ONE) / 1000);
        fx16 dy = (fx16)((sStars[i].size * FX16_ONE) / 1000);
        u16 daz = (u16)(sStars[i].size * 10);
        BOOL bright = (((frame >> 4) + sStars[i].phase) & 7) != 0;
        GXRgb col = bright ? GX_RGB(31, 30, 24) : GX_RGB(19, 20, 24);

        DrawArcQuad(radius, az, daz, (fx16)(y - dy), (fx16)(y + dy), col, col);
    }
}

static void DrawCrescentMoon(fx16 radius, GXRgb moonCol, GXRgb skyBg)
{
    // Draw crescent directly from clean stepped pixel quads (no background-colored cutout box).
    u16 az = DegToAz(-10);
    fx16 yc = FX16_CONST(0.14);
    (void)skyBg;

    // Right vertical arc of crescent
    DrawArcQuad(radius, (u16)(az + 160), 140, (fx16)(yc - FX16_CONST(0.036)), (fx16)(yc + FX16_CONST(0.036)), moonCol, moonCol);
    // Upper-right curved tip
    DrawArcQuad(radius, (u16)(az + 40), 170, (fx16)(yc + FX16_CONST(0.028)), (fx16)(yc + FX16_CONST(0.052)), moonCol, moonCol);
    // Lower-right curved tip
    DrawArcQuad(radius, (u16)(az + 40), 170, (fx16)(yc - FX16_CONST(0.052)), (fx16)(yc - FX16_CONST(0.028)), moonCol, moonCol);
    // Crisp inner crescent points
    DrawArcQuad(radius, (u16)(az - 120), 90, (fx16)(yc + FX16_CONST(0.042)), (fx16)(yc + FX16_CONST(0.056)), moonCol, moonCol);
    DrawArcQuad(radius, (u16)(az - 120), 90, (fx16)(yc - FX16_CONST(0.056)), (fx16)(yc - FX16_CONST(0.042)), moonCol, moonCol);
}

static void DrawSunsetSun(fx16 radius, GXRgb sunCol, GXRgb haloCol)
{
    u16 az = DegToAz(-6);
    fx16 yc = FX16_CONST(-0.07);

    DrawArcQuad(radius, az, 1150, (fx16)(yc - FX16_CONST(0.045)), (fx16)(yc + FX16_CONST(0.095)), haloCol, haloCol);
    DrawArcQuad((fx16)(radius - FX16_CONST(0.02)), az, 680, (fx16)(yc - FX16_CONST(0.025)), (fx16)(yc + FX16_CONST(0.070)), sunCol, sunCol);
    DrawArcQuad((fx16)(radius - FX16_CONST(0.03)), az, 440, (fx16)(yc - FX16_CONST(0.010)), (fx16)(yc + FX16_CONST(0.085)), sunCol, sunCol);
}

// Animated pixel-art Aurora Borealis curtains for Snowpoint City's Arctic night sky.
// Layered vertical luminous ribbons oscillating smoothly in emerald-teal, cyan, and violet.
static void DrawAuroraBorealis(fx16 radius, u32 frame)
{
    int i;
    const int segs = 28;
    const s32 startDeg = -56;
    const s32 spanDeg = 112;

    // Ribbon 1 (lower bright emerald -> cyan -> soft violet crown)
    G3_Begin(GX_BEGIN_QUADS);
    for (i = 0; i < segs; i++) {
        s32 d0 = startDeg + (spanDeg * i) / segs;
        s32 d1 = startDeg + (spanDeg * (i + 1)) / segs;
        u16 a0 = DegToAz(d0);
        u16 a1 = DegToAz(d1);
        fx16 x0 = (fx16)FX_Mul(FX_SinIdx(a0), radius);
        fx16 z0 = (fx16)(-FX_Mul(FX_CosIdx(a0), radius));
        fx16 x1 = (fx16)FX_Mul(FX_SinIdx(a1), radius);
        fx16 z1 = (fx16)(-FX_Mul(FX_CosIdx(a1), radius));

        u16 ph0 = (u16)((i * 2800 + frame * 180) & 0xFFFF);
        u16 ph1 = (u16)(((i + 1) * 2800 + frame * 180) & 0xFFFF);
        fx16 wave0 = (fx16)((FX_SinIdx(ph0) * 140) >> FX32_SHIFT);
        fx16 wave1 = (fx16)((FX_SinIdx(ph1) * 140) >> FX32_SHIFT);
        fx16 yb0 = (fx16)(FX16_CONST(0.06) + wave0);
        fx16 yb1 = (fx16)(FX16_CONST(0.06) + wave1);
        fx16 ym0 = (fx16)(yb0 + FX16_CONST(0.095));
        fx16 ym1 = (fx16)(yb1 + FX16_CONST(0.095));
        fx16 yt0 = (fx16)(ym0 + FX16_CONST(0.110));
        fx16 yt1 = (fx16)(ym1 + FX16_CONST(0.110));

        // Lower emerald-green glowing curtain edge -> cyan-teal body
        G3_Color(GX_RGB(4, 30, 18));
        G3_Vtx(x0, yb0, z0);
        G3_Vtx(x1, yb1, z1);
        G3_Color(GX_RGB(5, 24, 28));
        G3_Vtx(x1, ym1, z1);
        G3_Vtx(x0, ym0, z0);

        // Upper cyan-teal -> aurora violet-indigo fade
        G3_Color(GX_RGB(5, 24, 28));
        G3_Vtx(x0, ym0, z0);
        G3_Vtx(x1, ym1, z1);
        G3_Color(GX_RGB(14, 8, 22));
        G3_Vtx(x1, yt1, z1);
        G3_Vtx(x0, yt0, z0);
    }
    G3_End();

    // Ribbon 2 (higher secondary shimmering magenta-teal veil)
    G3_Begin(GX_BEGIN_QUADS);
    for (i = 0; i < segs; i++) {
        s32 d0 = startDeg + 8 + ((spanDeg - 16) * i) / segs;
        s32 d1 = startDeg + 8 + ((spanDeg - 16) * (i + 1)) / segs;
        u16 a0 = DegToAz(d0);
        u16 a1 = DegToAz(d1);
        fx16 r2 = (fx16)(radius - FX16_CONST(0.02));
        fx16 x0 = (fx16)FX_Mul(FX_SinIdx(a0), r2);
        fx16 z0 = (fx16)(-FX_Mul(FX_CosIdx(a0), r2));
        fx16 x1 = (fx16)FX_Mul(FX_SinIdx(a1), r2);
        fx16 z1 = (fx16)(-FX_Mul(FX_CosIdx(a1), r2));

        u16 ph0 = (u16)((i * 3600 - frame * 140 + 16384) & 0xFFFF);
        u16 ph1 = (u16)(((i + 1) * 3600 - frame * 140 + 16384) & 0xFFFF);
        fx16 wave0 = (fx16)((FX_SinIdx(ph0) * 110) >> FX32_SHIFT);
        fx16 wave1 = (fx16)((FX_SinIdx(ph1) * 110) >> FX32_SHIFT);
        fx16 yb0 = (fx16)(FX16_CONST(0.26) + wave0);
        fx16 yb1 = (fx16)(FX16_CONST(0.26) + wave1);
        fx16 yt0 = (fx16)(yb0 + FX16_CONST(0.095));
        fx16 yt1 = (fx16)(yb1 + FX16_CONST(0.095));

        G3_Color(GX_RGB(6, 28, 22));
        G3_Vtx(x0, yb0, z0);
        G3_Vtx(x1, yb1, z1);
        G3_Color(GX_RGB(18, 10, 26));
        G3_Vtx(x1, yt1, z1);
        G3_Vtx(x0, yt0, z0);
    }
    G3_End();
}

void FieldSkybox_Draw(FieldSystem *fieldSystem)
{
    fx32 blend;
    enum TimeOfDay tod;
    const SkyPalette *pal;
    fx32 farClip, skyScale;
    u16 azCenter;
    s32 driftSlow, driftFast;
    BOOL shouldRender = FALSE;
    BOOL isArctic = FALSE;
    BOOL restoreFog = FALSE;
    fx16 cloudR = (fx16)(SKY_RADIUS - FX16_CONST(0.05));
    fx16 celestR = (fx16)(SKY_RADIUS - FX16_CONST(0.09));

    if (fieldSystem == NULL || fieldSystem->camera == NULL || fieldSystem->location == NULL) {
        return;
    }

    if (fieldSystem->camera->projection != CAMERA_PROJECTION_PERSPECTIVE) {
        return;
    }

    blend = FieldCameraZones_GetHorizonBlend();
#ifdef SDK_PORT
    if (SIM_Config_prj_Gen5FieldCamera() && MapHeader_IsOutdoors(fieldSystem->location->mapHeaderID)) {
        s32 pitchIdx = (s32)fieldSystem->camera->angle.x;
        if (pitchIdx >= 32768) {
            pitchIdx -= 65536;
        }
        if (blend > 0 || pitchIdx > -F32_DEG_TO_IDX(35.0)) {
            shouldRender = TRUE;
        }
    } else
#endif
    if (blend > 0) {
        switch (fieldSystem->location->mapHeaderID) {
        case MAP_HEADER_CANALAVE_CITY:
        case MAP_HEADER_SUNYSHORE_CITY:
        case MAP_HEADER_SNOWPOINT_CITY:
            shouldRender = TRUE;
            break;
        default:
            break;
        }
    }

    if (!shouldRender) {
        return;
    }

    isArctic = (fieldSystem->location->mapHeaderID == MAP_HEADER_SNOWPOINT_CITY);

    sSkyFrame++;
    tod = GetTimeOfDay();
    if ((int)tod < 0 || (int)tod >= (int)NELEMS(sSkyPalettes)) {
        tod = TIMEOFDAY_DAY;
    }
    pal = &sSkyPalettes[tod];

    // Keep radius = 1.8 * skyScale strictly below 1950 (24-bit W limit is 2047)
    // and strictly inside active farClip, while staying behind all map chunks/skyline (<= 1100).
    farClip = fieldSystem->camera->perspective.farClip;
    skyScale = (farClip / 100) * 42;
    if (skyScale > FX32_CONST(950.0)) {
        skyScale = FX32_CONST(950.0);
    }
    if (skyScale < FX32_CONST(250.0)) {
        skyScale = FX32_CONST(250.0);
    }

    // Center the front sky arc on the camera's current yaw (looking north = -Z).
    azCenter = (u16)(-fieldSystem->camera->angle.y);

    // Temporarily disable global area fog (e.g. Snowpoint snow mist) while drawing
    // the distant sky dome, stars, moon, and Aurora Borealis so they stay vivid and crisp.
    if (fieldSystem->fogMan != NULL && FogManager_IsEnabled(fieldSystem->fogMan)) {
        G3X_SetFog(FALSE, GX_FOGBLEND_COLOR_ALPHA, GX_FOGSLOPE_0x8000, 0);
        restoreFog = TRUE;
    }

    G3_MtxMode(GX_MTXMODE_PROJECTION);
    G3_LoadMtx44(NNS_G3dGlbGetProjectionMtx());

    G3_MtxMode(GX_MTXMODE_POSITION_VECTOR);
    G3_PushMtx();
    {
        // Rotation-only camera matrix: sky stays centered on the camera with zero translation overflow.
        MtxFx43 skyView = *NNS_G3dGlbGetCameraMtx();
        skyView._30 = 0;
        skyView._31 = 0;
        skyView._32 = 0;
        G3_LoadMtx43(&skyView);
    }
    G3_Scale(skyScale, skyScale, skyScale);

    G3_TexImageParam(GX_TEXFMT_NONE, GX_TEXGEN_NONE, GX_TEXSIZE_S8, GX_TEXSIZE_T8, GX_TEXREPEAT_NONE, GX_TEXFLIP_NONE, GX_TEXPLTTCOLOR0_USE, 0);
    G3_MaterialColorDiffAmb(GX_RGB(31, 31, 31), GX_RGB(31, 31, 31), FALSE);
    G3_MaterialColorSpecEmi(GX_RGB(0, 0, 0), GX_RGB(0, 0, 0), FALSE);
    G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, 60, 31, GX_POLYGON_ATTR_MISC_NONE);

    // Horizon aligned to y = -0.14 (matches the far edge of the animated 3D ocean)
    DrawFrontArcBand(azCenter, FX16_CONST(-0.65), FX16_CONST(-0.24), pal->seaDeep,     pal->seaDeep);
    DrawFrontArcBand(azCenter, FX16_CONST(-0.24), FX16_CONST(-0.15), pal->seaDeep,     pal->seaFar);
    DrawFrontArcBand(azCenter, FX16_CONST(-0.15), FX16_CONST(-0.10), pal->seaFar,      pal->horizonMist);

    // Crisp Gen 5 sky gradient bands rising cleanly above the ocean horizon
    DrawFrontArcBand(azCenter, FX16_CONST(-0.10), FX16_CONST(-0.02), pal->horizonMist, pal->lowerSky);
    DrawFrontArcBand(azCenter, FX16_CONST(-0.02), FX16_CONST( 0.10), pal->lowerSky,    pal->midSky);
    DrawFrontArcBand(azCenter, FX16_CONST( 0.10), FX16_CONST( 0.28), pal->midSky,      pal->upperSky);
    DrawFrontArcBand(azCenter, FX16_CONST( 0.28), FX16_CONST( 0.90), pal->upperSky,    pal->zenith);

    // Celestial bodies (sun hovering above horizon at morning/sunset, crescent moon + stars at night)
    if (pal->showSun) {
        DrawSunsetSun(celestR, pal->sunMoon, pal->sunHalo);
    }
    if (pal->showMoonStars) {
        DrawNightStarfield(celestR, sSkyFrame);
        DrawCrescentMoon(celestR, pal->sunMoon, pal->upperSky);
        if (isArctic) {
            // Translucent glowing Aurora Borealis curtains shimmering over Snowpoint Temple
            G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, 61, 22, GX_POLYGON_ATTR_MISC_NONE);
            DrawAuroraBorealis((fx16)(celestR - FX16_CONST(0.02)), sSkyFrame);
            G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, 60, 31, GX_POLYGON_ATTR_MISC_NONE);
        }
    }

    // Layered drifting flat-shaded Gen 5 pixel cloud banks (omitted during Arctic Aurora night so aurora shines)
    if (!(isArctic && pal->showMoonStars)) {
        driftSlow = (s32)((sSkyFrame / 4) % 90) - 45;
        driftFast = (s32)((sSkyFrame / 2) % 90) - 45;

        DrawSteppedCloud(cloudR, DegToAz(-38 + (driftSlow / 4)), 1350, FX16_CONST(-0.04), FX16_CONST(0.055), pal->cloudLit, pal->cloudShade);
        DrawSteppedCloud(cloudR, DegToAz(-12 + (driftSlow / 4)), 1550, FX16_CONST(-0.03), FX16_CONST(0.065), pal->cloudLit, pal->cloudShade);
        DrawSteppedCloud(cloudR, DegToAz( 15 + (driftSlow / 4)), 1450, FX16_CONST(-0.04), FX16_CONST(0.055), pal->cloudLit, pal->cloudShade);
        DrawSteppedCloud(cloudR, DegToAz( 40 + (driftSlow / 4)), 1250, FX16_CONST(-0.03), FX16_CONST(0.050), pal->cloudLit, pal->cloudShade);

        // High thin Pokemon BW horizontal cloud ribbons across the upper sky
        DrawArcQuad(cloudR, DegToAz(-26 + (driftFast / 5)), 2100, FX16_CONST(0.07), FX16_CONST(0.092), pal->cloudLit, pal->cloudLit);
        DrawArcQuad(cloudR, DegToAz(  4 + (driftFast / 5)), 2400, FX16_CONST(0.12), FX16_CONST(0.142), pal->cloudLit, pal->cloudLit);
        DrawArcQuad(cloudR, DegToAz( 32 + (driftFast / 5)), 1900, FX16_CONST(0.06), FX16_CONST(0.080), pal->cloudLit, pal->cloudLit);
    }

    G3_PopMtx(1);
    G3_Color(GX_RGB(31, 31, 31));
    if (restoreFog) {
        FogManager_ApplyParameters(fieldSystem->fogMan, 0, FALSE, 0, 0, 0);
    }
}

void FieldSkybox_Render(FieldSystem *fieldSystem)
{
    FieldSkybox_Draw(fieldSystem);
}
