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

// Verified Iron Island Lighthouse lantern crown coordinates from tools/canalave/build_canalave.py:
//   ix = 49.0, iz = 676.0 -> lx = 49.6, lz = 676.1
//   cn_lamp lantern box mesh_h = 4.55..5.15 -> center mesh_h = 4.85 -> world tileY = 5.85 (93.6 world units)
#define LIGHTHOUSE_WORLD_X TILE_TO_WORLD(49.6)
#define LIGHTHOUSE_WORLD_Y TILE_TO_WORLD(5.85)
#define LIGHTHOUSE_WORLD_Z TILE_TO_WORLD(676.1)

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
#define POLY_ID_GULL        50
#define POLY_ID_BEAM_OUTER  52
#define POLY_ID_BEAM_CORE   53
#define POLY_ID_BEAM_CROWN  54
#define POLY_ID_INN_OUTER   55
#define POLY_ID_INN_INNER   56
#define POLY_ID_FORGE_SPARK 57
#define POLY_ID_WATER_GLINT 58

#ifdef SDK_PORT

static u32 sHarborFrame = 0;

typedef struct GullOrbit {
    fx32 centerX;
    fx32 centerY;
    fx32 centerZ;
    fx32 radiusX;
    fx32 radiusZ;
    fx32 bobAmpY;
    u16 orbitSpeed;
    u16 flapSpeed;
    u16 phase;
    s8 dir; // +1 or -1
    fx32 scale;
} GullOrbit;

// 4 gulls soaring above Canalave Bay (x=42..56, z=682..710, y=11..15 tiles)
// + 2 gulls gliding along the Garius Canal (x=45..49, z=718..748, y=6..9 tiles).
static const GullOrbit sGullOrbits[6] = {
    {
        .centerX = TILE_TO_WORLD(49.0),
        .centerY = TILE_TO_WORLD(13.5),
        .centerZ = TILE_TO_WORLD(695.0),
        .radiusX = TILE_TO_WORLD(6.5),
        .radiusZ = TILE_TO_WORLD(12.0),
        .bobAmpY = TILE_TO_WORLD(0.8),
        .orbitSpeed = 140,
        .flapSpeed = 1300,
        .phase = 0,
        .dir = 1,
        .scale = FX32_CONST(11.0),
    },
    {
        .centerX = TILE_TO_WORLD(48.5),
        .centerY = TILE_TO_WORLD(14.4),
        .centerZ = TILE_TO_WORLD(691.0),
        .radiusX = TILE_TO_WORLD(5.5),
        .radiusZ = TILE_TO_WORLD(9.0),
        .bobAmpY = TILE_TO_WORLD(0.6),
        .orbitSpeed = 115,
        .flapSpeed = 1150,
        .phase = 18000,
        .dir = -1,
        .scale = FX32_CONST(10.2),
    },
    {
        .centerX = TILE_TO_WORLD(50.0),
        .centerY = TILE_TO_WORLD(11.8),
        .centerZ = TILE_TO_WORLD(701.0),
        .radiusX = TILE_TO_WORLD(5.8),
        .radiusZ = TILE_TO_WORLD(8.5),
        .bobAmpY = TILE_TO_WORLD(0.7),
        .orbitSpeed = 165,
        .flapSpeed = 1450,
        .phase = 36000,
        .dir = 1,
        .scale = FX32_CONST(10.0),
    },
    {
        .centerX = TILE_TO_WORLD(46.0),
        .centerY = TILE_TO_WORLD(12.6),
        .centerZ = TILE_TO_WORLD(697.0),
        .radiusX = TILE_TO_WORLD(4.2),
        .radiusZ = TILE_TO_WORLD(10.5),
        .bobAmpY = TILE_TO_WORLD(0.6),
        .orbitSpeed = 130,
        .flapSpeed = 1220,
        .phase = 51000,
        .dir = -1,
        .scale = FX32_CONST(9.6),
    },
    {
        .centerX = TILE_TO_WORLD(47.0),
        .centerY = TILE_TO_WORLD(7.6),
        .centerZ = TILE_TO_WORLD(728.0),
        .radiusX = TILE_TO_WORLD(2.0),
        .radiusZ = TILE_TO_WORLD(10.0),
        .bobAmpY = TILE_TO_WORLD(0.6),
        .orbitSpeed = 155,
        .flapSpeed = 1500,
        .phase = 9500,
        .dir = 1,
        .scale = FX32_CONST(9.0),
    },
    {
        .centerX = TILE_TO_WORLD(47.0),
        .centerY = TILE_TO_WORLD(8.2),
        .centerZ = TILE_TO_WORLD(736.0),
        .radiusX = TILE_TO_WORLD(2.1),
        .radiusZ = TILE_TO_WORLD(11.5),
        .bobAmpY = TILE_TO_WORLD(0.7),
        .orbitSpeed = 135,
        .flapSpeed = 1360,
        .phase = 42000,
        .dir = -1,
        .scale = FX32_CONST(9.2),
    },
};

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

static void DrawSeagulls(u32 frame, enum TimeOfDay tod)
{
    int i;
    GXRgb wingCol;
    GXRgb tipCol;

    switch (tod) {
    case TIMEOFDAY_TWILIGHT:
        wingCol = GX_RGB(31, 26, 20);
        tipCol = GX_RGB(11, 8, 12);
        break;
    case TIMEOFDAY_NIGHT:
    case TIMEOFDAY_LATE_NIGHT:
        wingCol = GX_RGB(21, 23, 28);
        tipCol = GX_RGB(6, 7, 11);
        break;
    default:
        wingCol = GX_RGB(31, 31, 31);
        tipCol = GX_RGB(8, 10, 14);
        break;
    }

    G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_GULL, 31, GX_POLYGON_ATTR_MISC_NONE);

    for (i = 0; i < (int)NELEMS(sGullOrbits); i++) {
        const GullOrbit *g = &sGullOrbits[i];
        u16 theta = (u16)((s32)g->dir * (s32)(frame * g->orbitSpeed) + g->phase);
        fx32 cosT = FX_CosIdx(theta);
        fx32 sinT = FX_SinIdx(theta);

        fx32 wx = g->centerX + FX_Mul(g->radiusX, cosT);
        fx32 wz = g->centerZ + FX_Mul(g->radiusZ, sinT);
        fx32 wy = g->centerY + FX_Mul(g->bobAmpY, FX_SinIdx((u16)(theta * 2 + g->phase)));

        // Velocity tangent along the ellipse: vx = -dir * rx * sin(theta), vz = dir * rz * cos(theta)
        fx32 vx = -g->dir * FX_Mul(g->radiusX, sinT);
        fx32 vz = g->dir * FX_Mul(g->radiusZ, cosT);

        // Normalize tangent into unit fx16 basis (fwdX, fwdZ) and perpendicular right = (-fwdZ, fwdX)
        fx32 vxS = vx >> 4;
        fx32 vzS = vz >> 4;
        fx32 lenSq = FX_Mul(vxS, vxS) + FX_Mul(vzS, vzS);
        fx32 fwdX = 0;
        fx32 fwdZ = -FX32_ONE;
        if (lenSq > 0) {
            fx32 invLen = FX_InvSqrt(lenSq);
            fwdX = FX_Mul(vxS, invLen);
            fwdZ = FX_Mul(vzS, invLen);
        }
        fx32 rightX = -fwdZ;
        fx32 rightZ = fwdX;

        // Smooth wing dihedral flap + roll banking into the turn
        u16 flapAngle = (u16)((frame * g->flapSpeed + g->phase) & 0xFFFF);
        fx16 flapY = (fx16)FX_Mul(FX_SinIdx(flapAngle), FX16_CONST(0.42));
        fx16 bankY = (fx16)(g->dir * FX16_CONST(0.18));

        // Gull body and V-wing keypoints in local gull space
        fx16 noseX = (fx16)FX_Mul(fwdX, FX16_CONST(0.42));
        fx16 noseZ = (fx16)FX_Mul(fwdZ, FX16_CONST(0.42));
        fx16 tailX = (fx16)(-FX_Mul(fwdX, FX16_CONST(0.36)));
        fx16 tailZ = (fx16)(-FX_Mul(fwdZ, FX16_CONST(0.36)));

        fx16 elbLX = (fx16)(-FX_Mul(rightX, FX16_CONST(0.52)) + FX_Mul(fwdX, FX16_CONST(0.08)));
        fx16 elbLZ = (fx16)(-FX_Mul(rightZ, FX16_CONST(0.52)) + FX_Mul(fwdZ, FX16_CONST(0.08)));
        fx16 elbLY = (fx16)((flapY * 2) / 3 + bankY / 2);

        fx16 elbRX = (fx16)(FX_Mul(rightX, FX16_CONST(0.52)) + FX_Mul(fwdX, FX16_CONST(0.08)));
        fx16 elbRZ = (fx16)(FX_Mul(rightZ, FX16_CONST(0.52)) + FX_Mul(fwdZ, FX16_CONST(0.08)));
        fx16 elbRY = (fx16)((flapY * 2) / 3 - bankY / 2);

        fx16 tipLX = (fx16)(-FX_Mul(rightX, FX16_CONST(0.98)) - FX_Mul(fwdX, FX16_CONST(0.16)));
        fx16 tipLZ = (fx16)(-FX_Mul(rightZ, FX16_CONST(0.98)) - FX_Mul(fwdZ, FX16_CONST(0.16)));
        fx16 tipLY = (fx16)(flapY + bankY);

        fx16 tipRX = (fx16)(FX_Mul(rightX, FX16_CONST(0.98)) - FX_Mul(fwdX, FX16_CONST(0.16)));
        fx16 tipRZ = (fx16)(FX_Mul(rightZ, FX16_CONST(0.98)) - FX_Mul(fwdZ, FX16_CONST(0.16)));
        fx16 tipRY = (fx16)(flapY - bankY);

        fx16 rearLX = (fx16)(-FX_Mul(rightX, FX16_CONST(0.46)) - FX_Mul(fwdX, FX16_CONST(0.24)));
        fx16 rearLZ = (fx16)(-FX_Mul(rightZ, FX16_CONST(0.46)) - FX_Mul(fwdZ, FX16_CONST(0.24)));
        fx16 rearRX = (fx16)(FX_Mul(rightX, FX16_CONST(0.46)) - FX_Mul(fwdX, FX16_CONST(0.24)));
        fx16 rearRZ = (fx16)(FX_Mul(rightZ, FX16_CONST(0.46)) - FX_Mul(fwdZ, FX16_CONST(0.24)));

        G3_PushMtx();
        G3_Translate(wx, wy, wz);
        G3_Scale(g->scale, g->scale, g->scale);

        G3_Begin(GX_BEGIN_TRIANGLES);
        // Crisp white V-wing pair (left + right inner wings)
        G3_Color(wingCol);
        G3_Vtx(noseX, FX16_CONST(0.03), noseZ);
        G3_Vtx(tailX, 0, tailZ);
        G3_Vtx(elbLX, elbLY, elbLZ);

        G3_Vtx(noseX, FX16_CONST(0.03), noseZ);
        G3_Vtx(elbRX, elbRY, elbRZ);
        G3_Vtx(tailX, 0, tailZ);

        // Dark charcoal wingtip accents
        G3_Color(tipCol);
        G3_Vtx(elbLX, elbLY, elbLZ);
        G3_Vtx(rearLX, (fx16)(elbLY / 2), rearLZ);
        G3_Vtx(tipLX, tipLY, tipLZ);

        G3_Vtx(elbRX, elbRY, elbRZ);
        G3_Vtx(tipRX, tipRY, tipRZ);
        G3_Vtx(rearRX, (fx16)(elbRY / 2), rearRZ);
        G3_End();

        G3_PopMtx(1);
    }
}

static void DrawBeamSidePair(fx32 dirX, fx32 dirZ, fx16 length, fx16 startHalf, fx16 endHalfW, fx16 endHalfH, fx16 endDropY, GXRgb colNear, GXRgb colFar)
{
    fx32 perpX = -dirZ;
    fx32 perpZ = dirX;
    int side;

    G3_Begin(GX_BEGIN_QUADS);
    for (side = -1; side <= 1; side += 2) {
        fx32 dx = dirX * side;
        fx32 dz = dirZ * side;
        fx16 endX = (fx16)FX_Mul(dx, length);
        fx16 endZ = (fx16)FX_Mul(dz, length);

        fx16 nOffX = (fx16)FX_Mul(perpX, startHalf);
        fx16 nOffZ = (fx16)FX_Mul(perpZ, startHalf);
        fx16 fOffX = (fx16)FX_Mul(perpX, endHalfW);
        fx16 fOffZ = (fx16)FX_Mul(perpZ, endHalfW);

        // Horizontal fan quad
        G3_Color(colNear);
        G3_Vtx((fx16)(-nOffX), 0, (fx16)(-nOffZ));
        G3_Vtx(nOffX, 0, nOffZ);
        G3_Color(colFar);
        G3_Vtx((fx16)(endX + fOffX), endDropY, (fx16)(endZ + fOffZ));
        G3_Vtx((fx16)(endX - fOffX), endDropY, (fx16)(endZ - fOffZ));

        // Vertical crossed fan quad (keeps the cone volumetric from low & high angles)
        G3_Color(colNear);
        G3_Vtx(0, (fx16)(-startHalf), 0);
        G3_Vtx(0, startHalf, 0);
        G3_Color(colFar);
        G3_Vtx(endX, (fx16)(endDropY + endHalfH), endZ);
        G3_Vtx(endX, (fx16)(endDropY - endHalfH), endZ);
    }
    G3_End();
}

static void DrawLighthouseBeam(u32 frame)
{
    u16 sweepAngle = (u16)((frame * 110) & 0xFFFF);
    fx32 dirX = FX_CosIdx(sweepAngle);
    fx32 dirZ = FX_SinIdx(sweepAngle);
    fx16 pulse = (fx16)FX_Mul(FX_SinIdx((u16)((frame * 340) & 0xFFFF)), FX16_CONST(0.05));

    G3_PushMtx();
    G3_Translate(LIGHTHOUSE_WORLD_X, LIGHTHOUSE_WORLD_Y, LIGHTHOUSE_WORLD_Z);
    // Scale 64.0 world units = 4.0 tiles per 1.0 in fx16: beam length 5.4 reaches 21.6 tiles across the bay & towers.
    G3_Scale(FX32_CONST(64.0), FX32_CONST(64.0), FX32_CONST(64.0));

    // Outer wide translucent golden-amber volumetric cone (alpha = 8, no depth write)
    G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_BEAM_OUTER, 8, GX_POLYGON_ATTR_MISC_NONE);
    DrawBeamSidePair(
        dirX, dirZ,
        FX16_CONST(5.4),
        FX16_CONST(0.09),
        FX16_CONST(0.88),
        FX16_CONST(0.62),
        FX16_CONST(-0.42),
        GX_RGB(31, 28, 14),
        GX_RGB(31, 20, 5));

    // Brighter inner core shaft (alpha = 11, distinct polygon ID so it layers cleanly over the outer cone)
    G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_BEAM_CORE, 11, GX_POLYGON_ATTR_MISC_NONE);
    DrawBeamSidePair(
        dirX, dirZ,
        FX16_CONST(3.6),
        FX16_CONST(0.05),
        FX16_CONST(0.40),
        FX16_CONST(0.28),
        FX16_CONST(-0.28),
        GX_RGB(31, 31, 22),
        GX_RGB(31, 25, 10));

    // Soft glowing crown halo right around the lantern lens
    G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_BEAM_CROWN, 10, GX_POLYGON_ATTR_MISC_NONE);
    DrawDiamond3D(
        (fx16)(FX16_CONST(0.28) + pulse),
        (fx16)(FX16_CONST(0.24) + pulse),
        (fx16)(FX16_CONST(0.28) + pulse),
        GX_RGB(31, 31, 24),
        GX_RGB(31, 22, 8));

    G3_PopMtx(1);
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

        int alpha = 13 + (int)((FX_SinIdx(ph0) * 4) >> FX32_SHIFT);
        if (alpha < 9) {
            alpha = 9;
        } else if (alpha > 18) {
            alpha = 18;
        }

        G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, POLY_ID_WATER_GLINT, alpha, GX_POLYGON_ATTR_MISC_NONE);
        G3_PushMtx();
        G3_Translate(ref->worldX, CANAL_REFLECT_WORLD_Y, ref->worldZ);
        G3_Scale(FX32_CONST(16.0), FX32_CONST(16.0), FX32_CONST(16.0));

        G3_Begin(GX_BEGIN_QUADS);
        // Primary center golden shimmer bar
        G3_Color(GX_RGB(31, 25, 11));
        G3_Vtx((fx16)(shift0 - hw0), 0, FX16_CONST(-0.11));
        G3_Vtx((fx16)(shift0 - hw0), 0, FX16_CONST( 0.11));
        G3_Vtx((fx16)(shift0 + hw0), 0, FX16_CONST( 0.11));
        G3_Vtx((fx16)(shift0 + hw0), 0, FX16_CONST(-0.11));

        // North & south secondary ripple reflection bars
        G3_Color(GX_RGB(30, 19, 6));
        G3_Vtx((fx16)(shift1 - hw1), 0, FX16_CONST(-0.46));
        G3_Vtx((fx16)(shift1 - hw1), 0, FX16_CONST(-0.28));
        G3_Vtx((fx16)(shift1 + hw1), 0, FX16_CONST(-0.28));
        G3_Vtx((fx16)(shift1 + hw1), 0, FX16_CONST(-0.46));

        G3_Vtx((fx16)(shift2 - hw2), 0, FX16_CONST( 0.28));
        G3_Vtx((fx16)(shift2 - hw2), 0, FX16_CONST( 0.44));
        G3_Vtx((fx16)(shift2 + hw2), 0, FX16_CONST( 0.44));
        G3_Vtx((fx16)(shift2 + hw2), 0, FX16_CONST( 0.28));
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
    enum TimeOfDay tod;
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
    tod = TimeOfDayForHour(rtcTime.hour);
    isDuskOrNight = (rtcTime.hour >= 17 || rtcTime.hour < 6);

    G3_MtxMode(GX_MTXMODE_PROJECTION);
    G3_LoadMtx44(NNS_G3dGlbGetProjectionMtx());

    G3_MtxMode(GX_MTXMODE_POSITION_VECTOR);
    G3_PushMtx();
    G3_LoadMtx43(NNS_G3dGlbGetCameraMtx());

    // Untextured unlit pixel-styled 3D geometry — zero extra texture VRAM required.
    G3_TexImageParam(GX_TEXFMT_NONE, GX_TEXGEN_NONE, GX_TEXSIZE_S8, GX_TEXSIZE_T8, GX_TEXREPEAT_NONE, GX_TEXFLIP_NONE, GX_TEXPLTTCOLOR0_USE, 0);
    G3_MaterialColorDiffAmb(GX_RGB(31, 31, 31), GX_RGB(31, 31, 31), FALSE);
    G3_MaterialColorSpecEmi(GX_RGB(0, 0, 0), GX_RGB(0, 0, 0), FALSE);

    // 1. Gliding Harbor Seagulls (always active over Canalave Bay & Garius Canal)
    DrawSeagulls(sHarborFrame, tod);

    // 2-4. Dusk & Night Living Harbor Atmosphere (hour >= 17 || hour < 6)
    if (isDuskOrNight) {
        DrawLighthouseBeam(sHarborFrame);
        DrawDarkraiInnGlow(sHarborFrame);
        DrawForgeEmbers(sHarborFrame);
        DrawCanalReflections(sHarborFrame);
    }

    G3_PopMtx(1);
    G3_Color(GX_RGB(31, 31, 31));
    NNS_G3dGlbFlush();
#endif
}
