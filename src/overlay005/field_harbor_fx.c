#include "overlay005/field_harbor_fx.h"

#include <nitro.h>
#include <nnsys.h>

#include "constants/field/map.h"
#include "constants/rtc.h"

#include "field/field_system.h"

#include "camera.h"
#include "rtc.h"

#ifdef SDK_PORT
#include "port/sim_config_prj.h"
#endif

// World-space unit conversion for Canalave City (chunk altitude = 0):
//   1 tile = MAP_OBJECT_TILE_SIZE = 16.0 world units.
//   In tools/canalave/build_canalave.py + tools/lake_verity/nsbmd.py:
//     worldX = tileX * 16.0
//     worldY = tileY * 16.0  (where ground = 1.0, sea/canal water = 0.5, mesh_h = tileY - 1.0)
//     worldZ = tileZ * 16.0
#define TILE_TO_WORLD(t) FX32_CONST((t) * 16.0)

// Verified Harbor Inn entrance coordinates from res/field/maps/canalave_city/events.json & map_data_048.bin:
//   warp at (58, 713), prop at (59.0, y=1.0, 712.5..713.3) -> lantern halo at (58.0, y=2.2, 713.6)
#define HARBOR_INN_WORLD_X TILE_TO_WORLD(58.0)
#define HARBOR_INN_WORLD_Y TILE_TO_WORLD(2.2)
#define HARBOR_INN_WORLD_Z TILE_TO_WORLD(713.6)

// Verified Canalave water surface height from map_data_048.bin & map_data_049.bin:
//   sea_lm37 / sea_lm39 mesh_h = -0.5 -> world tileY = 0.50 (8.0 world units).
//   Reflections hover at tileY = 0.56 (8.96 world units) to avoid z-fighting.
#define CANAL_REFLECT_WORLD_Y TILE_TO_WORLD(0.56)

// Distinct translucent polygon IDs (do not collide with map=0 or skybox=60..61).
#define POLY_ID_INN_OUTER   55
#define POLY_ID_INN_INNER   56
#define POLY_ID_FORGE_SPARK 57
#define POLY_ID_WATER_GLINT 58

#ifdef SDK_PORT

static u32 sHarborFrame = 0;

typedef struct ForgeSpark {
    fx32 baseX;
    fx32 baseZ;
    u16 period;
    u16 offset;
    u16 swaySpeed;
    u16 phase;
} ForgeSpark;

// 6 furnace sparks drifting upward above Byron's Steel-Forge Gym braziers
// flanking the Gym doorway at (39.5, 731.0): x in 37..41, y in 1.8..4.5, z = 731.5.
static const ForgeSpark sForgeSparks[6] = {
    { TILE_TO_WORLD(37.4), TILE_TO_WORLD(731.5), 104, 0,  620, 4000  },
    { TILE_TO_WORLD(37.9), TILE_TO_WORLD(731.4), 120, 38, 540, 19500 },
    { TILE_TO_WORLD(38.4), TILE_TO_WORLD(731.6), 96,  72, 710, 35000 },
    { TILE_TO_WORLD(40.5), TILE_TO_WORLD(731.5), 112, 18, 580, 12000 },
    { TILE_TO_WORLD(41.0), TILE_TO_WORLD(731.4), 128, 56, 650, 28000 },
    { TILE_TO_WORLD(41.5), TILE_TO_WORLD(731.6), 100, 84, 510, 49000 },
};

typedef struct CanalReflection {
    fx32 worldX;
    fx32 worldZ;
    fx16 halfWidth;
    u16 phase;
} CanalReflection;

// 12 warm golden-amber lantern reflection pools spaced along the Garius Canal
// (x = 45.5..48.5, z = 714..754), leaving a clean gap under the drawbridge (z = 723..726).
static const CanalReflection sCanalReflections[12] = {
    { TILE_TO_WORLD(45.8), TILE_TO_WORLD(715.0), FX16_CONST(0.75), 0     },
    { TILE_TO_WORLD(48.2), TILE_TO_WORLD(718.0), FX16_CONST(0.80), 5400  },
    { TILE_TO_WORLD(46.0), TILE_TO_WORLD(721.2), FX16_CONST(0.90), 11200 },
    { TILE_TO_WORLD(48.3), TILE_TO_WORLD(727.8), FX16_CONST(0.90), 17800 },
    { TILE_TO_WORLD(45.7), TILE_TO_WORLD(731.0), FX16_CONST(0.78), 23400 },
    { TILE_TO_WORLD(48.1), TILE_TO_WORLD(734.5), FX16_CONST(0.76), 29100 },
    { TILE_TO_WORLD(46.2), TILE_TO_WORLD(738.0), FX16_CONST(0.82), 34900 },
    { TILE_TO_WORLD(48.4), TILE_TO_WORLD(741.5), FX16_CONST(0.75), 40600 },
    { TILE_TO_WORLD(45.6), TILE_TO_WORLD(745.0), FX16_CONST(0.84), 46200 },
    { TILE_TO_WORLD(47.8), TILE_TO_WORLD(748.5), FX16_CONST(0.76), 52100 },
    { TILE_TO_WORLD(46.0), TILE_TO_WORLD(751.5), FX16_CONST(0.80), 57900 },
    { TILE_TO_WORLD(48.2), TILE_TO_WORLD(754.0), FX16_CONST(0.74), 61800 },
};

static void DrawDiamond3D(fx16 rx, fx16 ry, fx16 rz, GXRgb colCenter, GXRgb colOuter)
{
    // Three crossed orthogonal diamond quads so the glow reads cleanly from any angle.
    G3_Begin(GX_BEGIN_TRIANGLES);

    // XY plane diamond (4 triangles around center for radial brightness falloff)
    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(rx, 0, 0); G3_Vtx(0, ry, 0);

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(0, ry, 0); G3_Vtx((fx16)(-rx), 0, 0);

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx((fx16)(-rx), 0, 0); G3_Vtx(0, (fx16)(-ry), 0);

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(0, (fx16)(-ry), 0); G3_Vtx(rx, 0, 0);

    // ZY plane diamond
    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(0, 0, rz); G3_Vtx(0, ry, 0);

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(0, ry, 0); G3_Vtx(0, 0, (fx16)(-rz));

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(0, 0, (fx16)(-rz)); G3_Vtx(0, (fx16)(-ry), 0);

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(0, (fx16)(-ry), 0); G3_Vtx(0, 0, rz);

    // XZ horizontal diamond
    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(rx, 0, 0); G3_Vtx(0, 0, rz);

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(0, 0, rz); G3_Vtx((fx16)(-rx), 0, 0);

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx((fx16)(-rx), 0, 0); G3_Vtx(0, 0, (fx16)(-rz));

    G3_Color(colCenter); G3_Vtx(0, 0, 0);
    G3_Color(colOuter);  G3_Vtx(0, 0, (fx16)(-rz)); G3_Vtx(rx, 0, 0);

    G3_End();
}

static void DrawDarkraiInnGlow(u32 frame)
{
    // Irregular ghostly pulse combining two incommensurate sine waves
    fx32 w1 = FX_SinIdx((u16)((frame * 210) & 0xFFFF));
    fx32 w2 = FX_SinIdx((u16)((frame * 530 + 12345) & 0xFFFF));
    fx32 combined = (w1 * 3 + w2 * 2) / 5; // -FX32_ONE .. +FX32_ONE
    fx32 norm = (combined + FX32_ONE) >> 1; // 0 .. FX32_ONE

    fx16 outerR = (fx16)(FX16_CONST(0.44) + FX_Mul(norm, FX16_CONST(0.26)));
    fx16 innerR = (fx16)(FX16_CONST(0.18) + FX_Mul(norm, FX16_CONST(0.14)));
    int outerAlpha = 7 + (int)((norm * 5) >> FX32_SHIFT);
    int innerAlpha = 14 + (int)((norm * 8) >> FX32_SHIFT);

    G3_PushMtx();
    G3_Translate(HARBOR_INN_WORLD_X, HARBOR_INN_WORLD_Y, HARBOR_INN_WORLD_Z);
    G3_Scale(FX32_CONST(16.0), FX32_CONST(16.0), FX32_CONST(16.0));

    // Outer pale indigo aura diamond
    G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_INN_OUTER, outerAlpha, GX_POLYGON_ATTR_MISC_NONE);
    DrawDiamond3D(outerR, (fx16)(outerR + FX16_CONST(0.08)), outerR, GX_RGB(14, 22, 31), GX_RGB(8, 10, 26));

    // Inner eerie pale-cyan core diamond
    G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_INN_INNER, innerAlpha, GX_POLYGON_ATTR_MISC_NONE);
    DrawDiamond3D(innerR, (fx16)(innerR + FX16_CONST(0.04)), innerR, GX_RGB(24, 31, 31), GX_RGB(14, 26, 31));

    G3_PopMtx(1);
}

static void DrawForgeEmbers(u32 frame)
{
    int i;

    for (i = 0; i < (int)NELEMS(sForgeSparks); i++) {
        const ForgeSpark *s = &sForgeSparks[i];
        u32 life = (frame + s->offset) % s->period;
        fx32 t = (fx32)((life * FX32_ONE) / s->period); // 0 .. FX32_ONE

        // Rise from tile y = 1.8 to 4.5 (span = 2.7 tiles)
        fx32 wy = TILE_TO_WORLD(1.8) + FX_Mul(t, TILE_TO_WORLD(2.7));
        u16 swayA = (u16)((frame * s->swaySpeed + s->phase) & 0xFFFF);
        fx32 wx = s->baseX + FX_Mul(FX_SinIdx(swayA), TILE_TO_WORLD(0.32));
        fx32 wz = s->baseZ + FX_Mul(FX_CosIdx((u16)(swayA + 8192)), TILE_TO_WORLD(0.18));

        // Quick fade-in at brazier mouth, smooth fade-out near peak height
        int alpha;
        if (t < FX32_CONST(0.15)) {
            alpha = 6 + (int)((t * 22) / FX32_CONST(0.15));
        } else {
            fx32 rem = FX32_ONE - t;
            alpha = 4 + (int)((rem * 25) / FX32_CONST(0.85));
        }
        if (alpha < 4) {
            alpha = 4;
        } else if (alpha > 29) {
            alpha = 29;
        }

        GXRgb colCore = (t < FX32_CONST(0.40)) ? GX_RGB(31, 29, 14) : GX_RGB(31, 20, 5);
        GXRgb colEdge = (t < FX32_CONST(0.55)) ? GX_RGB(31, 15, 3) : GX_RGB(26, 7, 2);
        fx16 r = (fx16)(FX16_CONST(0.14) - FX_Mul(t, FX16_CONST(0.05)));

        G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_FORGE_SPARK, alpha, GX_POLYGON_ATTR_MISC_NONE);
        G3_PushMtx();
        G3_Translate(wx, wy, wz);
        G3_Scale(FX32_CONST(16.0), FX32_CONST(16.0), FX32_CONST(16.0));
        DrawDiamond3D(r, (fx16)(r + FX16_CONST(0.04)), r, colCore, colEdge);
        G3_PopMtx(1);
    }
}

static void DrawCanalReflections(u32 frame)
{
    int i;

    for (i = 0; i < (int)NELEMS(sCanalReflections); i++) {
        const CanalReflection *ref = &sCanalReflections[i];
        u16 ph0 = (u16)((frame * 420 + ref->phase) & 0xFFFF);
        u16 ph1 = (u16)((frame * 360 + ref->phase + 21845) & 0xFFFF);
        u16 ph2 = (u16)((frame * 480 + ref->phase + 43690) & 0xFFFF);

        fx16 shift0 = (fx16)FX_Mul(FX_SinIdx(ph0), FX16_CONST(0.20));
        fx16 shift1 = (fx16)FX_Mul(FX_SinIdx(ph1), FX16_CONST(0.24));
        fx16 shift2 = (fx16)FX_Mul(FX_SinIdx(ph2), FX16_CONST(0.18));

        fx16 hw0 = (fx16)(ref->halfWidth + FX_Mul(FX_CosIdx(ph0), FX16_CONST(0.16)));
        fx16 hw1 = (fx16)((ref->halfWidth * 3) / 4 + FX_Mul(FX_CosIdx(ph1), FX16_CONST(0.14)));
        fx16 hw2 = (fx16)((ref->halfWidth * 3) / 5 + FX_Mul(FX_CosIdx(ph2), FX16_CONST(0.12)));

        int alpha = 8 + (int)((FX_SinIdx(ph0) * 3) >> FX32_SHIFT);
        if (alpha < 5) {
            alpha = 5;
        } else if (alpha > 11) {
            alpha = 11;
        }

        G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_WATER_GLINT, alpha, GX_POLYGON_ATTR_MISC_NONE);
        G3_PushMtx();
        G3_Translate(ref->worldX, CANAL_REFLECT_WORLD_Y, ref->worldZ);
        G3_Scale(FX32_CONST(16.0), FX32_CONST(16.0), FX32_CONST(16.0));

        G3_Begin(GX_BEGIN_QUADS);
        // Primary center golden shimmer bar
        G3_Color(GX_RGB(31, 25, 12));
        G3_Vtx((fx16)(shift0 - hw0), 0, FX16_CONST(-0.08));
        G3_Vtx((fx16)(shift0 - hw0), 0, FX16_CONST( 0.08));
        G3_Vtx((fx16)(shift0 + hw0), 0, FX16_CONST( 0.08));
        G3_Vtx((fx16)(shift0 + hw0), 0, FX16_CONST(-0.08));

        // North & south secondary ripple reflection bars
        G3_Color(GX_RGB(29, 20, 8));
        G3_Vtx((fx16)(shift1 - hw1), 0, FX16_CONST(-0.42));
        G3_Vtx((fx16)(shift1 - hw1), 0, FX16_CONST(-0.30));
        G3_Vtx((fx16)(shift1 + hw1), 0, FX16_CONST(-0.30));
        G3_Vtx((fx16)(shift1 + hw1), 0, FX16_CONST(-0.42));

        G3_Vtx((fx16)(shift2 - hw2), 0, FX16_CONST( 0.30));
        G3_Vtx((fx16)(shift2 - hw2), 0, FX16_CONST( 0.42));
        G3_Vtx((fx16)(shift2 + hw2), 0, FX16_CONST( 0.42));
        G3_Vtx((fx16)(shift2 + hw2), 0, FX16_CONST( 0.30));
        G3_End();

        G3_PopMtx(1);
    }
}

#endif // SDK_PORT

void FieldHarborFx_Draw(FieldSystem *fieldSystem)
{
#ifndef SDK_PORT
    (void)fieldSystem;
    return;
#else
    RTCTime rtcTime;
    BOOL isDuskOrNight;

    if (fieldSystem == NULL || fieldSystem->camera == NULL || fieldSystem->location == NULL) {
        return;
    }

    if (!SIM_Config_prj_Gen5FieldCamera()) {
        return;
    }

    if (fieldSystem->location->mapHeaderID != MAP_HEADER_CANALAVE_CITY) {
        return;
    }

    if (fieldSystem->camera->projection != CAMERA_PROJECTION_PERSPECTIVE) {
        return;
    }

    sHarborFrame++;

    RTC_GetCurrentTime(&rtcTime);
    isDuskOrNight = (rtcTime.hour >= 17 || rtcTime.hour < 6);
    if (!isDuskOrNight) {
        return;
    }

    G3_MtxMode(GX_MTXMODE_PROJECTION);
    G3_LoadMtx44(NNS_G3dGlbGetProjectionMtx());

    G3_MtxMode(GX_MTXMODE_POSITION_VECTOR);
    G3_PushMtx();
    G3_LoadMtx43(NNS_G3dGlbGetCameraMtx());

    // Untextured unlit pixel-styled 3D geometry — zero extra texture VRAM required.
    G3_TexImageParam(GX_TEXFMT_NONE, GX_TEXGEN_NONE, GX_TEXSIZE_S8, GX_TEXSIZE_T8, GX_TEXREPEAT_NONE, GX_TEXFLIP_NONE, GX_TEXPLTTCOLOR0_USE, 0);
    G3_MaterialColorDiffAmb(GX_RGB(31, 31, 31), GX_RGB(31, 31, 31), FALSE);
    G3_MaterialColorSpecEmi(GX_RGB(0, 0, 0), GX_RGB(0, 0, 0), FALSE);

    // Dusk & Night Living Harbor Atmosphere (hour >= 17 || hour < 6)
    DrawDarkraiInnGlow(sHarborFrame);
    DrawForgeEmbers(sHarborFrame);
    DrawCanalReflections(sHarborFrame);

    G3_PopMtx(1);
    G3_Color(GX_RGB(31, 31, 31));
    NNS_G3dGlbFlush();
#endif
}
