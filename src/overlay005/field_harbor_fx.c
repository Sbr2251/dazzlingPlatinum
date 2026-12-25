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

// Distinct translucent polygon IDs (do not collide with map=0 or skybox=60..61).
#define POLY_ID_INN_OUTER   55
#define POLY_ID_INN_INNER   56

#ifdef SDK_PORT

static u32 sHarborFrame = 0;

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

    G3_PopMtx(1);
    G3_Color(GX_RGB(31, 31, 31));
    NNS_G3dGlbFlush();
#endif
}
