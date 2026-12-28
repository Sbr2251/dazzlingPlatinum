#include "battle/battle_gen5_cam.h"
#include "battle/battle_stage.h"
#include "battle/battle_stage_stream.h"
#include "battle_anim/ov12_02235E94.h"
#include "battle_anim/ov12_022380BC.h"

#include <math.h>
#include <nitro.h>
#include <nnsys.h>
#include <string.h>

#include "config/battle_stage.h"
#include "constants/battle.h"
#include "constants/graphics.h"
#include "constants/heap.h"
#include "constants/narc.h"
#include "constants/overworld_weather.h"

#include "battle/battle_context.h"
#include "battle/pokemon_sprite_data.h"
#include "battle/battle_stage_camera.h"
#include "battle/battle_stage_format.h"
#include "battle/battle_stage_sprites.h"
#include "battle/battle_system.h"
#include "battle/terrain.h"

#include "bg_window.h"
#include "fx_arena.h"
#include "heap.h"
#include "narc.h"
#include "palette.h"
#include "pokemon_sprite.h"
#include "port/postfx.h"
#include "port/sim_battle3d.h"
#ifdef SDK_PORT
#include "port/sim_wide.h"
#endif
#include "vram_transfer.h"

extern void BattleStageCamera_GetBdspDeltas(float *yawDeg, float *pitchDeg, float *distScale, float *fovScale, float *shakeX, float *shakeY, int *isIdle);

#define STAGE_MAX_TEXTURES 8
#define STAGE_MAX_MESHES   64
#define STAGE_NUM_VIEWS    4

// Bank B; the bag and party menus unmap the texture banks above it
#define STAGE_TEX_VRAM_END 0x20000

// NDC depth range of the arena (fx32). The sprites land at 0..0.625, the shadows at 0.977
// and the particles near -1; the clear depth is 1.
#define STAGE_DEPTH_NEAR 4010
#define STAGE_DEPTH_FAR  4094

// ov16_0223EF8C keeps a copy of the platform palette in this BG row
#define STAGE_PLATFORM_BG_ROW 7

// F6 (compat.md): the arena fades out and in over this many drawn frames when a move hides it
#define STAGE_FADE_STEPS SCREEN_FRAMES(8)
#define STAGE_ALPHA_MAX  31
// Polygon IDs of the arena meshes while they are translucent: one per mesh, so an arena mesh
// still draws over another (a translucent polygon skips pixels of its own ID), and clear
// of the mons' low IDs and the shadows' 62
#define STAGE_FADE_POLYGON_ID_BASE  32
#define STAGE_FADE_POLYGON_ID_COUNT 30
// The layers under BG0 that the translucent arena blends with (2nd targets)
#define STAGE_FADE_BLEND_TARGETS (GX_BLEND_PLANEMASK_BG2 | GX_BLEND_PLANEMASK_BG3 | GX_BLEND_PLANEMASK_OBJ | GX_BLEND_PLANEMASK_BD)
// Draws after a fade ends before the added blend targets go: the last translucent frame
// stays on screen until the next geometry swap
#define STAGE_FADE_BLEND_HOLD 2
// Reasons that always hide at once: a screen that owns VRAM
#define STAGE_SUPPRESS_INSTANT BATTLE_STAGE_SUPPRESS_MENU
// Gen 5: a move's own backdrop takes the arena's place (BattleStage_IsGen5SceneKept)
#define STAGE_SUPPRESS_GEN5_BACKDROP (BATTLE_STAGE_SUPPRESS_BG_SWITCH | BATTLE_STAGE_SUPPRESS_BG2_EFFECT | BATTLE_STAGE_SUPPRESS_WINDOW)
// BattleStage_SetCurtain: the bars lie in front of the arena and the shadows (0.977) and
// behind the sprites (0.625 at most); their own polygon ID, clear of the shadows' 62
#define STAGE_CURTAIN_DEPTH       FX16_CONST(0.95)
#define STAGE_CURTAIN_POLYGON_ID  63

enum StagePaletteSlot {
    SLOT_BG = 0,
    SLOT_PLATFORM_PLAYER,
    SLOT_PLATFORM_ENEMY,
    SLOT_EMBEDDED, // one per texture from here
    SLOT_MAX = SLOT_EMBEDDED + STAGE_MAX_TEXTURES,
};

typedef struct StagePalette {
    u32 offset;
    u16 numColors; // 0 when unused
    u16 dirty;
    u16 colors[256];
} StagePalette;

typedef struct StageMesh {
    u32 dlOffset;
    u32 dlSize;
    fx32 vertexScale;
    u16 flags;
    u8 scrollAmplitude[2];
    u16 scrollPeriod;
    u16 attrIndex; // word of the POLYGON_ATTR parameter in the mesh's DL, 0 when not found
    u16 alpha; // the mesh's own polygon alpha
    u32 attr; // its POLYGON_ATTR parameter as built
} StageMesh;

typedef struct StageArena {
    NNSGfdTexKey texKey;
    NNSGfdPlttKey plttKey;
    u32 plttAddr;
    u32 *dl;
    int numMeshes;
    StageMesh meshes[STAGE_MAX_MESHES];
    StagePalette palettes[SLOT_MAX];
    VecFx32 camPos;
    VecFx32 camTarget;
    fx32 fovySin;
    fx32 fovyCos;
    fx32 nearClip;
    fx32 farClip;
    VecFx32 platformStep[2];
    MtxFx44 projection; // home
    MtxFx43 view; // home
    BOOL hasTexMtxMesh; // FOLLOW_BG3_SCROLL or SCROLL
    BOOL hasLitMesh;
    BOOL hasAtmosphere;
    u32 frame; // drawn frames, for SCROLL
    int dlAlpha; // arena alpha the DL's POLYGON_ATTR words are patched for
    BattleStageFileAtmosphere atmosphere;
} StageArena;

typedef struct BattleStage {
    BattleSystem *battleSys;
    StageArena *arena;
    BOOL enabled;
    u32 suppressed;
    int debugView;
    BOOL wasVisible;
    BOOL platformsHidden;
    int brightness; // BattleStage_SetBrightness; the Mega critic reads it from RAM at +28
    BattleStageSpriteFields sprites; // +32..+48, read and written by the critic (sprites.md)
    BattleStageCameraFields camera; // +52..+95, read by the critic (camera.md)
    BattleStageCompatFields compat; // +96..+119, read by the critic (compat.md)
    BattleStageCutGuardFields cutGuard; // +120..+139, read by the critic (cut_guard.md)
    BOOL inMoveAnim; // BattleStage_SetInMoveAnim: suppressions fade instead of popping
    int fadePos; // 0 (hidden) .. STAGE_FADE_STEPS (opaque)
    BOOL fadingOut;
    BOOL instantHidden; // hidden without a fade, so it comes back without one
    u16 blendAdded; // BLDCNT 2nd-target bits the fade added
    u16 blendWritten; // BLDCNT as the fade last left it
    int blendHold;
    u16 backdropFadeColor; // BattleStage_SetBackdropFade
    int backdropFadeAlpha; // 0..16
    BOOL backdropGrayscale; // BattleStage_SetBackdropGrayscale
    BOOL curtainOn; // BattleStage_SetCurtain
    int curtainLeft;
    int curtainRight;
    // Lane arena: per-channel arena tint (1/256) and the atmosphere lighting
    // with it applied. Feature off: 256, 256, 256 and the lighting copy is
    // the atmosphere lighting unchanged. After every other field, so the
    // critic's offsets above do not move.
    int arenaTint[3];
    BattleStageFileLighting tintedLighting;
    // Lane arena: this frame's lightning flash brightness, 0..16, separate
    // from brightness (the Mega pulse channel the critic reads). UpdateFog
    // uses the larger of the two, so a flash whitens the arena without
    // clobbering a Mega pulse's value.
    int lightningBrightness;
} BattleStage;

// What was last written to the fog registers
typedef struct StageFog {
    BOOL on;
    BOOL tableValid;
    u32 table[8]; // 32 densities, as G3X_SetFogTable takes them
} StageFog;

static StageArena *LoadArena(BattleSystem *battleSys);
static void FreeArena(StageArena *arena);
static void UpdatePlatforms(BOOL visible);
static void SyncPalettes(StageArena *arena);
static void DrawArena(StageArena *arena, const MtxFx43 *view, const MtxFx44 *projection);
static const BattleStageFileLighting *CurrentLighting(StageArena *arena);
static void UpdateArenaTint(void);
static void UpdateBattleLightning(void);
static const BattleStageFileLighting *DayLighting(StageArena *arena);
static void UpdateFog(StageArena *arena);
static void FogOff(void);
static void UpdateFade(void);
static void PatchArenaAlpha(StageArena *arena, int alpha);
static void UpdateFadeBlend(BOOL translucent);
static void DrawCurtain(int alpha);
static BOOL Gen5IsSubstituteDoll(const PokemonSprite *spr)
{
    if (spr == NULL) return FALSE;
    // Character 0 is Deoxys's back; the doll sits just before the shadows
    return (spr->template.narcID == NARC_INDEX_POKETOOL__POKEGRA__PL_OTHERPOKE
        && (spr->template.character == SUBSTITUTE_BACK_NCGR || spr->template.character == SUBSTITUTE_FRONT_NCGR)) ? TRUE : FALSE;
}

static u8 sGen5Rgba[128 * STREAM_CANVAS_HEIGHT * 4];
static u32 sGen5LastHash[SIM_BATTLE3D_MAX_BATTLERS];
static u16 sGen5PalCache[SIM_BATTLE3D_MAX_BATTLERS][16];
static u16 sGen5PalNarc[SIM_BATTLE3D_MAX_BATTLERS] = { 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF };
static u16 sGen5PalFile[SIM_BATTLE3D_MAX_BATTLERS] = { 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF };
static BOOL sGen5PalFailed[SIM_BATTLE3D_MAX_BATTLERS];
static BOOL sGen5SlotReady[SIM_BATTLE3D_MAX_BATTLERS];
static ManagedSprite *sGen5HiddenTrainerSpr[SIM_BATTLE3D_MAX_BATTLERS];
static ManagedSprite *sGen5HiddenBallSpr[SIM_BATTLE3D_MAX_BATTLERS];
static s8 sGen5MonAltitude[SIM_BATTLE3D_MAX_BATTLERS]; // BattleStage_SetMonAltitude
static s8 sGen5PictureStandIn = -1; // BattleStage_SetGen5PictureStandIn

typedef struct Gen5BattlerNdc {
    BOOL valid;
    float nx;
    float ny;
} Gen5BattlerNdc;

static Gen5BattlerNdc sGen5BattlerNdc[SIM_BATTLE3D_MAX_BATTLERS];
static int sGen5OpaqueTop[SIM_BATTLE3D_MAX_BATTLERS];
static int sGen5OpaqueBot[SIM_BATTLE3D_MAX_BATTLERS];
static int sGen5FootRow[SIM_BATTLE3D_MAX_BATTLERS];
static float sGen5SpriteScale[SIM_BATTLE3D_MAX_BATTLERS];

// Change only the upload copy. The resident frame and palette stay intact for
// an immediate cut back to gameplay, including a skip in the middle of a wipe.
static void Gen5MegaReveal(int line)
{
    const int stride = STREAM_CANVAS_WIDTH * 4;

    for (int y = 0; y < STREAM_CANVAS_HEIGHT && y <= line + 1; y++) {
        for (int x = 0; x < STREAM_CANVAS_WIDTH; x++) {
            u8 *pixel = &sGen5Rgba[y * stride + x * 4];
            if (pixel[3] == 0) {
                continue;
            }
            if (y == line || y == line + 1) {
                pixel[0] = y == line ? 255 : 154;
                pixel[1] = 242;
                pixel[2] = 255;
            } else {
                // The inner rim follows transparent holes as well as the outline.
                BOOL rim = x == 0 || x == STREAM_CANVAS_WIDTH - 1 || y == 0 || y == STREAM_CANVAS_HEIGHT - 1
                    || pixel[3 - 4] == 0 || pixel[3 + 4] == 0
                    || pixel[3 - stride] == 0 || pixel[3 + stride] == 0;
                pixel[0] = rim ? 235 : 21;
                pixel[1] = rim ? 186 : 15;
                pixel[2] = rim ? 255 : 48;
            }
        }
    }
}

// Cross through a narrow, edge-on view at the same canvas origin the Gen 5
// camera uses. Nearest sampling keeps the sprite's original pixel edges.
static void Gen5MegaTurn(int width, int origin)
{
    u8 row[STREAM_CANVAS_WIDTH * 4];
    int sourceX[STREAM_CANVAS_WIDTH];
    for (int x = 0; x < STREAM_CANVAS_WIDTH; x++) {
        sourceX[x] = origin + ((x - origin) * STREAM_CANVAS_WIDTH) / width;
    }
    for (int y = 0; y < STREAM_CANVAS_HEIGHT; y++) {
        u8 *dst = &sGen5Rgba[y * sizeof(row)];
        memcpy(row, dst, sizeof(row));
        memset(dst, 0, sizeof(row));
        for (int x = 0; x < STREAM_CANVAS_WIDTH; x++) {
            if (sourceX[x] >= 0 && sourceX[x] < STREAM_CANVAS_WIDTH) {
                memcpy(dst + x * 4, row + sourceX[x] * 4, 4);
            }
        }
    }
}

BOOL BattleStage_GetGen5BattlerNdc(int battler, float *outNx, float *outNy);

BOOL BattleStage_GetGen5BattlerNdc(int battler, float *outNx, float *outNy)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS || !sGen5BattlerNdc[battler].valid) {
        return FALSE;
    }
    if (outNx != NULL) {
        *outNx = sGen5BattlerNdc[battler].nx;
    }
    if (outNy != NULL) {
        *outNy = sGen5BattlerNdc[battler].ny;
    }
    return TRUE;
}

static BOOL IsDistortionWorldMap(int mapId)
{
    switch (mapId) {
    case MAP_HEADER_DISTORTION_WORLD_1F:
    case MAP_HEADER_DISTORTION_WORLD_B1F:
    case MAP_HEADER_DISTORTION_WORLD_B2F:
    case MAP_HEADER_DISTORTION_WORLD_B3F:
    case MAP_HEADER_DISTORTION_WORLD_B4F:
    case MAP_HEADER_DISTORTION_WORLD_B5F:
    case MAP_HEADER_DISTORTION_WORLD_B6F:
    case MAP_HEADER_DISTORTION_WORLD_B7F:
    case MAP_HEADER_DISTORTION_WORLD_GIRATINA_ROOM:
    case MAP_HEADER_DISTORTION_WORLD_TURNBACK_CAVE_ROOM:
    case MAP_HEADER_DISTORTION_WORLD_ARC1_SEAMS:
    case MAP_HEADER_DW_RAVAGED_PATH:
    case MAP_HEADER_DW_ETERNA_FOREST:
    case MAP_HEADER_DW_ROUTE_213:
    case MAP_HEADER_DW_ROUTE_214:
    case MAP_HEADER_DW_LOST_TOWER:
        return TRUE;
    default:
        return FALSE;
    }
}

static void Gen5UpdateBattlerNdc(const SIM_Battle3DFrame *frame)
{
    float fxv = frame->camTarget[0] - frame->camEye[0];
    float fyv = frame->camTarget[1] - frame->camEye[1];
    float fzv = frame->camTarget[2] - frame->camEye[2];
    float fl = sqrtf(fxv * fxv + fyv * fyv + fzv * fzv);
    float rx, rz, rl;
    float ux, uy, uz;
    float tanHalf, fy, aspect, projXScale, fx;
    int i;

    if (fl < 1e-5f) {
        fxv = 0.0f;
        fyv = 0.0f;
        fzv = -1.0f;
        fl = 1.0f;
    }
    fxv /= fl;
    fyv /= fl;
    fzv /= fl;

    rx = -fzv;
    rz = fxv;
    rl = sqrtf(rx * rx + rz * rz);
    if (rl < 1e-5f) {
        rx = 1.0f;
        rz = 0.0f;
        rl = 1.0f;
    }
    rx /= rl;
    rz /= rl;

    ux = -rz * fyv;
    uy = rz * fxv - rx * fzv;
    uz = rx * fyv;

    tanHalf = tanf(frame->camFovDeg * 0.5f * (3.14159265f / 180.0f));
    if (tanHalf < 1e-4f) {
        tanHalf = 1e-4f;
    }
    fy = 1.0f / tanHalf;
    aspect = (frame->camAspect > 0.25f) ? frame->camAspect : (4.0f / 3.0f);
    projXScale = (frame->camProjXScale > 0.5f && frame->camProjXScale < 1.5f) ? frame->camProjXScale : 1.0f;
    fx = (fy / aspect) * projXScale;

    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        const SIM_Battle3DBattler *b = &frame->battlers[i];
        float dx, dy, dz, depth;
        float texW = 128.0f;
        float texH = (float)STREAM_CANVAS_HEIGHT;
        float quadH, quadW;
        BOOL flat;
        float anchorV, anchorU, footDrop, sideShift;
        float bbUx, bbUy, bbUz;
        float posX, posY, posZ;
        float midV, cv;
        float cx, cy, cz;
        float cdx, cdy, cdz, vx, vy, vz;

        if (!b->visible && !sGen5SlotReady[i]) {
            sGen5BattlerNdc[i].valid = FALSE;
            continue;
        }

        dx = b->worldX - frame->camEye[0];
        dy = b->worldY - frame->camEye[1];
        dz = b->worldZ - frame->camEye[2];
        depth = dx * fxv + dy * fyv + dz * fzv;
        if (depth < 1.0f) {
            sGen5BattlerNdc[i].valid = FALSE;
            continue;
        }

        flat = (b->flatPx > 0.01f || b->texelWorld > 1e-4f) ? TRUE : FALSE;
        if (b->flatPx > 0.01f) {
            float worldPerPx = 2.0f * depth * tanHalf / 192.0f;
            quadH = texH * b->flatPx * worldPerPx;
            quadW = texW * b->flatPx * worldPerPx / projXScale;
        } else if (b->texelWorld > 1e-4f) {
            quadH = texH * b->texelWorld;
            quadW = texW * b->texelWorld;
        } else {
            float sc = b->modelScale * (b->isPlayer ? 1.06f : 0.94f);
            float spSc = sGen5SpriteScale[i];
            if (spSc < 0.75f) {
                spSc = 0.75f;
            } else if (spSc > 1.25f) {
                spSc = 1.25f;
            }
            quadH = 4.45f * sc * spSc;
            quadW = quadH * (texW / texH);
        }

        if (b->anchorV > 0.0f) {
            anchorV = b->anchorV;
            anchorU = b->anchorU;
        } else {
            int fr = sGen5FootRow[i];
            if (fr < 1) {
                fr = 84;
            } else if (fr > STREAM_CANVAS_HEIGHT) {
                fr = STREAM_CANVAS_HEIGHT;
            }
            anchorV = (float)fr;
            anchorU = texW * 0.5f;
        }

        footDrop = (1.0f - anchorV / texH) * quadH;
        sideShift = (anchorU / texW - 0.5f) * quadW;

        if (flat) {
            bbUx = ux;
            bbUy = uy;
            bbUz = uz;
        } else {
            float bl;
            bbUx = ux * 0.15f;
            bbUy = 0.85f + uy * 0.15f;
            bbUz = uz * 0.15f;
            bl = sqrtf(bbUx * bbUx + bbUy * bbUy + bbUz * bbUz);
            if (bl > 1e-4f) {
                bbUx /= bl;
                bbUy /= bl;
                bbUz /= bl;
            }
        }

        posX = b->worldX - rx * sideShift - (flat ? bbUx * footDrop : 0.0f);
        posY = b->worldY - (flat ? bbUy * footDrop : footDrop);
        posZ = b->worldZ - rz * sideShift - (flat ? bbUz * footDrop : 0.0f);

        if (sGen5OpaqueBot[i] > sGen5OpaqueTop[i]) {
            midV = 0.5f * (float)(sGen5OpaqueTop[i] + sGen5OpaqueBot[i]) / texH;
        } else {
            midV = 0.5f;
        }
        cv = 1.0f - midV;

        cx = posX + bbUx * (quadH * cv);
        cy = posY + bbUy * (quadH * cv);
        cz = posZ + bbUz * (quadH * cv);

        cdx = cx - frame->camEye[0];
        cdy = cy - frame->camEye[1];
        cdz = cz - frame->camEye[2];
        vx = cdx * rx + cdz * rz;
        vy = cdx * ux + cdy * uy + cdz * uz;
        vz = cdx * fxv + cdy * fyv + cdz * fzv;
        if (vz < 1.0f) {
            sGen5BattlerNdc[i].valid = FALSE;
            continue;
        }

        sGen5BattlerNdc[i].nx = vx * fx / vz + frame->camShiftX;
        sGen5BattlerNdc[i].ny = vy * fy / vz;
        sGen5BattlerNdc[i].valid = TRUE;
    }
}

static BOOL Gen5ReadSafeNclr16(u16 narcId, u16 fileIdx, enum HeapID heapID, u16 outPal[16])
{
    u32 memberSize = NARC_GetMemberSizeByIndexPair(narcId, fileIdx);
    u8 *buf;
    u32 off, bsize, dataSz, pOffset;
    if (memberSize < 48 || memberSize > 65536) {
        return FALSE;
    }
    buf = (u8 *)NARC_AllocAndReadWholeMemberByIndexPair(narcId, fileIdx, heapID);
    if (buf == NULL) {
        return FALSE;
    }
    if (buf[0] != 'R' || buf[1] != 'L' || buf[2] != 'C' || buf[3] != 'N') {
        Heap_Free(buf);
        return FALSE;
    }
    off = (u32)buf[12] | ((u32)buf[13] << 8);
    if (off < 16 || off + 24 > memberSize) {
        Heap_Free(buf);
        return FALSE;
    }
    if (buf[off] != 'T' || buf[off + 1] != 'T' || buf[off + 2] != 'L' || buf[off + 3] != 'P') {
        Heap_Free(buf);
        return FALSE;
    }
    bsize = (u32)buf[off + 4] | ((u32)buf[off + 5] << 8) | ((u32)buf[off + 6] << 16) | ((u32)buf[off + 7] << 24);
    dataSz = (u32)buf[off + 16] | ((u32)buf[off + 17] << 8) | ((u32)buf[off + 18] << 16) | ((u32)buf[off + 19] << 24);
    pOffset = (u32)buf[off + 20] | ((u32)buf[off + 21] << 8) | ((u32)buf[off + 22] << 16) | ((u32)buf[off + 23] << 24);
    if (bsize < 24 || dataSz < 32 || pOffset > memberSize || off + 8 + pOffset + 32 > memberSize) {
        Heap_Free(buf);
        return FALSE;
    }
    memcpy(outPal, buf + off + 8 + pOffset, 32);
    Heap_Free(buf);
    return TRUE;
}

static void Gen5ResetCaches(void)
{
    int i;
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        sGen5LastHash[i] = 0;
        sGen5PalNarc[i] = 0xFFFF;
        sGen5PalFile[i] = 0xFFFF;
        sGen5PalFailed[i] = FALSE;
        sGen5SlotReady[i] = FALSE;
        sGen5HiddenTrainerSpr[i] = NULL;
        sGen5HiddenBallSpr[i] = NULL;
        sGen5MonAltitude[i] = 0;
        sGen5BattlerNdc[i].valid = FALSE;
        sGen5BattlerNdc[i].nx = 0.0f;
        sGen5BattlerNdc[i].ny = 0.0f;
        sGen5OpaqueTop[i] = 0;
        sGen5OpaqueBot[i] = 84;
        sGen5FootRow[i] = 84;
        sGen5SpriteScale[i] = 1.0f;
        BattleGen5Cam_SetElevation(i, 0);
        SIM_Battle3D_SubmitGen5Sprite(i, NULL, 0, 0, 0, 1.0f);
    }
    sGen5PictureStandIn = -1;
    SIM_Battle3D_ResetGen5Sprites();
}

void BattleStage_NotifyGen5Attack(int attacker, int defender, u16 move, int effectChance)
{
    BattleGen5Cam_NotifyAttack(attacker, defender, move, effectChance);
}

void BattleStage_NotifyGen5SubAnim(int battler)
{
    BattleGen5Cam_NotifySubAnim(battler);
}

void BattleStage_NotifyGen5Hit(int battler)
{
    BattleGen5Cam_NotifyHit(battler);
}

void BattleStage_NotifyGen5Faint(int battler)
{
    BattleGen5Cam_NotifyFaint(battler);
}

void BattleStage_SetMonAltitude(int battler, int altitude)
{
    if (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) {
        sGen5MonAltitude[battler] = (s8)altitude;
    }
}

// A battler's hover in sprite pixels. The foe's sprite carries its altitude in the shadow
// height (the 2D sprite is drawn that much higher, and move animations raise or lower it);
// Platinum's back sprites have none, so the player side adds the species altitude to it.
static int Gen5ElevationPx(int battler, const PokemonSprite *spr, int isPlayer)
{
    int px = spr->shadow.height;

    if (isPlayer && battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) {
        px += sGen5MonAltitude[battler];
    }
    return px > 0 ? px : 0;
}

BOOL BattleStage_IsBattlerGen5Sprite(BattleSystem *battleSys, int battler)
{
    (void)battleSys;
    if (!SIM_Battle3D_Gen5Enabled() || battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return FALSE;
    }
    return sGen5SlotReady[battler];
}

static void SubmitBdspFrame(void);

static BattleStage sBattleStage;
static StageFog sStageFog;

// Without an atmosphere LIT meshes render unlit white, as in format v1
static const BattleStageFileLighting sDefaultLighting = {
    .lightDir = { 0, -FX16_ONE + 1, 0 },
    .lightColor = GX_RGB(0, 0, 0),
    .diffuse = GX_RGB(0, 0, 0),
    .ambient = GX_RGB(0, 0, 0),
    .emission = GX_RGB(31, 31, 31),
};

static void Gen5ResetCaches(void);

void BattleStage_Init(BattleSystem *battleSys)
{
    SIM_Battle3D_LockBattleMode();
    BattleGen5Cam_Reset();
    Gen5ResetCaches();
    sBattleStage.battleSys = battleSys;
    sBattleStage.arena = NULL;
    sBattleStage.enabled = BATTLE_STAGE_3D;
    sBattleStage.suppressed = 0;
    sBattleStage.debugView = 0;
    sBattleStage.wasVisible = FALSE;
    sBattleStage.platformsHidden = FALSE;
    sBattleStage.brightness = 0;
    sBattleStage.curtainOn = FALSE;
    memset(&sBattleStage.compat, 0, sizeof(sBattleStage.compat));
    sBattleStage.inMoveAnim = FALSE;
    sBattleStage.fadePos = STAGE_FADE_STEPS;
    sBattleStage.fadingOut = FALSE;
    sBattleStage.instantHidden = FALSE;
    sBattleStage.blendAdded = 0;
    sBattleStage.blendWritten = 0;
    sBattleStage.blendHold = 0;
    sBattleStage.lightningBrightness = 0;
    sBattleStage.backdropFadeColor = 0;
    sBattleStage.backdropFadeAlpha = 0;
    sBattleStage.backdropGrayscale = FALSE;
    sStageFog.on = TRUE; // unknown, so FogOff writes it
    sStageFog.tableValid = FALSE;
    FogOff();

    if (BATTLE_STAGE_3D) {
        sBattleStage.arena = LoadArena(battleSys);
    }

    // Resets the sprite fields and hooks the battle's sprites when there is an arena
    if (sBattleStage.arena != NULL) {
        BattleStageSpriteCamera camera;

        camera.camPos = sBattleStage.arena->camPos;
        camera.camTarget = sBattleStage.arena->camTarget;
        camera.fovySin = sBattleStage.arena->fovySin;
        camera.fovyCos = sBattleStage.arena->fovyCos;
        BattleStageSprites_Init(battleSys, &sBattleStage.sprites, &camera);
    } else {
        BattleStageSprites_Init(battleSys, &sBattleStage.sprites, NULL);
    }

    // Resets the camera fields and hooks the particles when there is an arena
    if (sBattleStage.arena != NULL) {
        BattleStageCameraHome home;

        home.camPos = sBattleStage.arena->camPos;
        home.camTarget = sBattleStage.arena->camTarget;
        home.fovySin = sBattleStage.arena->fovySin;
        home.fovyCos = sBattleStage.arena->fovyCos;
        home.nearClip = sBattleStage.arena->nearClip;
        home.farClip = sBattleStage.arena->farClip;
        home.view = &sBattleStage.arena->view;
        home.projection = &sBattleStage.arena->projection;
        BattleStageCamera_Init(battleSys, &sBattleStage.camera, &sBattleStage.cutGuard, &home, &sBattleStage.sprites.debugFlags);
    } else {
        BattleStageCamera_Init(battleSys, &sBattleStage.camera, &sBattleStage.cutGuard, NULL, &sBattleStage.sprites.debugFlags);
    }

    UpdateArenaTint();

    // Lightning restarts with each battle, seeded from the battle's own
    // context (clock, weather, place), so the flashes are deterministic for
    // the same battle.
    if (FxArena_WeatherLightningEnabled() && sBattleStage.battleSys != NULL) {
        u32 seed = (u32)(BattleSystem_GetFieldHour(battleSys) * 3600 + BattleSystem_GetFieldMinute(battleSys) * 60)
            + (u32)BattleSystem_GetFieldWeather(battleSys) * 1000003u
            + (u32)BattleSystem_GetBackground(battleSys) * 9176u
            + (u32)BattleSystem_GetTerrain(battleSys) * 131u;
        FxArena_LightningReset(seed);
    }

}

void BattleStage_Free(void)
{
    BattleGen5Cam_Reset();
    Gen5ResetCaches();
    SIM_Battle3D_UnlockBattleMode();
    SIM_Battle3D_Reset();
    BattleStageCamera_Free();
    BattleStageSprites_Free();

    if (sBattleStage.arena != NULL) {
        FreeArena(sBattleStage.arena);
        sBattleStage.arena = NULL;
    }

    // Takes back the blend targets of a fade in progress
    sBattleStage.blendHold = 0;
    UpdateFadeBlend(FALSE);
    sBattleStage.inMoveAnim = FALSE;
    sBattleStage.battleSys = NULL;
    sBattleStage.debugView = 0;
    sBattleStage.brightness = 0;
    sBattleStage.lightningBrightness = 0;
    sBattleStage.backdropFadeAlpha = 0;
    sBattleStage.backdropGrayscale = FALSE;
    sBattleStage.curtainOn = FALSE;
    FogOff();
}

// Gen 5: a move that puts its own backdrop where the arena is (a switched or scrolled BG3
// picture, a BG2 effect, a window on the backdrop) fades only the arena and its shadows, so the
// picture shows behind the battlers as on the DS. The battlers stay on their billboards and the
// camera keeps driving, so the move's effects stay remapped onto them (the legacy 2D battlers
// at their DS places would otherwise take over for the move).
static BOOL Gen5KeepsBattlers(void)
{
    return SIM_Battle3D_Gen5Enabled() && sBattleStage.battleSys != NULL && sBattleStage.arena != NULL
        && sBattleStage.enabled && (sBattleStage.suppressed & ~STAGE_SUPPRESS_GEN5_BACKDROP) == 0;
}

BOOL BattleStage_IsGen5SceneKept(void)
{
    return Gen5KeepsBattlers() && !BattleStage_IsVisible();
}

// Gen 5: a legacy 2D picture of a battler on BG2 (LoadPokemonSpriteIntoBg) can't be drawn at the
// billboard, so it stays hidden and the battler's billboard stands in for it, shown even while
// the animation hides the battler's sprite behind the picture. -1 for none.
void BattleStage_SetGen5PictureStandIn(int battler)
{
    sGen5PictureStandIn = (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) ? (s8)battler : -1;
}

void BattleStage_Draw(void)
{
    BOOL visible, gen5Kept;
    const MtxFx43 *view;
    const MtxFx44 *projection;

    if (sBattleStage.battleSys != NULL) {
        UpdateArenaTint();
        UpdateBattleLightning();
    }

    if (sBattleStage.battleSys == NULL || sBattleStage.arena == NULL) {
        SIM_Battle3D_Reset();
        BattleStageSprites_BeginFrame(FALSE, NULL, NULL, NULL);
        return;
    }

    UpdateFade();
    visible = BattleStage_IsVisible();
    gen5Kept = Gen5KeepsBattlers();

    // Home draws with the arena's own matrices, exactly as before the camera
    BattleStageCamera_Advance(visible, sBattleStage.debugView);

    if (BattleStageCamera_IsHome()) {
        view = &sBattleStage.arena->view;
        projection = &sBattleStage.arena->projection;
    } else {
        view = BattleStageCamera_View();
        projection = BattleStageCamera_Projection();
    }

    BattleStageSprites_BeginFrame(visible, &sBattleStage.tintedLighting, DayLighting(sBattleStage.arena), view);
    UpdatePlatforms(visible);

    if (SIM_Battle3D_IsEnabled()) {
        if ((visible && sBattleStage.fadePos > 0) || gen5Kept) {
            int alpha = STAGE_ALPHA_MAX * sBattleStage.fadePos / STAGE_FADE_STEPS;

            SubmitBdspFrame();
            DrawCurtain(alpha);
            FogOff();
            sBattleStage.compat.arenaAlpha = alpha;
        } else {
            SIM_Battle3D_Reset();
            FogOff();
            sBattleStage.compat.arenaAlpha = 0;

            if (sBattleStage.enabled) {
                sBattleStage.compat.hiddenFrames++;
            }
        }
    } else if (visible) {
        int alpha = STAGE_ALPHA_MAX * sBattleStage.fadePos / STAGE_FADE_STEPS;

        SyncPalettes(sBattleStage.arena);
        PatchArenaAlpha(sBattleStage.arena, alpha);
        DrawArena(sBattleStage.arena, view, projection);
        DrawCurtain(alpha);
        UpdateFog(sBattleStage.arena);
        sBattleStage.compat.arenaAlpha = alpha;
    } else {
        FogOff();
        sBattleStage.compat.arenaAlpha = 0;

        if (sBattleStage.enabled) {
            sBattleStage.compat.hiddenFrames++;
        }
    }

    UpdateFadeBlend((visible || gen5Kept) && sBattleStage.fadePos < STAGE_FADE_STEPS);
    sBattleStage.wasVisible = visible;
}

void BattleStage_SetEnabled(BOOL enabled)
{
    sBattleStage.enabled = BATTLE_STAGE_3D && enabled;
}

BOOL BattleStage_IsEnabled(void)
{
    return sBattleStage.enabled;
}

void BattleStage_Suppress(u32 reasons, BOOL suppress)
{
    if (suppress) {
        sBattleStage.suppressed |= reasons;

        // A screen that takes over the scene hides the platforms itself; don't show them
        // again under it when the arena goes away
        if (reasons & BATTLE_STAGE_SUPPRESS_MENU) {
            sBattleStage.platformsHidden = FALSE;
            SIM_Battle3D_Reset();
        }
    } else {
        sBattleStage.suppressed &= ~reasons;
    }
}

BOOL BattleStage_HasArena(void)
{
    return sBattleStage.battleSys != NULL && sBattleStage.arena != NULL;
}

// TRUE when the arena goes at once: the debug toggle, the menu, or a reason set outside a
// move animation
static BOOL IsHiddenInstantly(void)
{
    return !sBattleStage.enabled
        || (sBattleStage.suppressed & STAGE_SUPPRESS_INSTANT) != 0
        || (sBattleStage.suppressed != 0 && !sBattleStage.inMoveAnim && !sBattleStage.fadingOut);
}

BOOL BattleStage_IsVisible(void)
{
    if (sBattleStage.battleSys == NULL || sBattleStage.arena == NULL || IsHiddenInstantly()) {
        return FALSE;
    }

    // Still drawn while it fades out; back at once after an instant hide
    return sBattleStage.fadePos > 0 || (sBattleStage.suppressed == 0 && sBattleStage.instantHidden);
}

BOOL BattleStage_KeepsTextureVram(void)
{
    return sBattleStage.battleSys != NULL
        && sBattleStage.arena != NULL
        && (sBattleStage.suppressed & BATTLE_STAGE_SUPPRESS_MENU) == 0;
}

BOOL BattleStage_IsFading(void)
{
    return BattleStage_IsVisible() && sBattleStage.fadePos < STAGE_FADE_STEPS && !sBattleStage.instantHidden;
}

void BattleStage_SetInMoveAnim(BOOL inMoveAnim)
{
    sBattleStage.inMoveAnim = inMoveAnim;
}

// Once per drawn frame, before the arena draws: steps the fade toward the suppression state
static void UpdateFade(void)
{
    BattleStageCompatFields *compat = &sBattleStage.compat;

    if (IsHiddenInstantly()) {
        // A pop during a move animation; the toggle and the menu outside one aren't counted
        if (sBattleStage.fadePos > 0 && !sBattleStage.instantHidden && sBattleStage.inMoveAnim) {
            compat->hardPops++;
        }

        sBattleStage.fadePos = 0;
        sBattleStage.instantHidden = TRUE;
        sBattleStage.fadingOut = FALSE;
    } else if (sBattleStage.suppressed != 0) {
        if (sBattleStage.instantHidden) {
            sBattleStage.fadePos = 0;
        } else if (sBattleStage.fadePos > 0) {
            if (!sBattleStage.fadingOut) {
                compat->fades++;
            }

            sBattleStage.fadingOut = TRUE;
            sBattleStage.fadePos--;
        }
    } else {
        sBattleStage.fadingOut = FALSE;

        if (sBattleStage.instantHidden) {
            sBattleStage.fadePos = STAGE_FADE_STEPS;
            sBattleStage.instantHidden = FALSE;
        } else if (sBattleStage.fadePos < STAGE_FADE_STEPS) {
            sBattleStage.fadePos++;
        }
    }
}

// Rewrites the alpha (and, while translucent, the polygon ID and depth update) of every
// mesh's POLYGON_ATTR in the DL; at STAGE_ALPHA_MAX the DL is exactly as built
static void PatchArenaAlpha(StageArena *arena, int alpha)
{
    int i;

    if (arena->dlAlpha == alpha) {
        return;
    }

    for (i = 0; i < arena->numMeshes; i++) {
        StageMesh *mesh = &arena->meshes[i];
        u32 *word = arena->dl + mesh->dlOffset / 4 + mesh->attrIndex;
        u32 attr = mesh->attr;

        if (mesh->attrIndex == 0) {
            continue;
        }

        if (alpha < STAGE_ALPHA_MAX && mesh->alpha != 0) {
            int meshAlpha = mesh->alpha * alpha / STAGE_ALPHA_MAX;

            // 0 would draw wireframe
            if (meshAlpha < 1) {
                meshAlpha = 1;
            }

            attr &= ~(REG_G3_POLYGON_ATTR_ALPHA_MASK | REG_G3_POLYGON_ATTR_ID_MASK);
            attr |= (u32)meshAlpha << REG_G3_POLYGON_ATTR_ALPHA_SHIFT;
            attr |= (u32)(STAGE_FADE_POLYGON_ID_BASE + i % STAGE_FADE_POLYGON_ID_COUNT) << REG_G3_POLYGON_ATTR_ID_SHIFT;

            // An opaque mesh keeps writing depth, so the fog and the shadows see the same depth
            if (mesh->alpha == STAGE_ALPHA_MAX) {
                attr |= REG_G3_POLYGON_ATTR_XL_MASK;
            }
        }

        *word = attr;
        DC_FlushRange(word, sizeof(u32));
    }

    arena->dlAlpha = alpha;
}

// A translucent 3D pixel only blends with the layer under it when that layer is a 2nd target
// in BLDCNT. The fade adds the targets it needs and takes them back once it is done, unless
// something else wrote BLDCNT in between.
static void UpdateFadeBlend(BOOL translucent)
{
    u16 bldcnt;

    if (translucent) {
        u16 targets = STAGE_FADE_BLEND_TARGETS << REG_G2_BLDCNT_PLANE2_SHIFT;

        bldcnt = reg_G2_BLDCNT;

        if ((bldcnt & targets) != targets) {
            sBattleStage.blendAdded |= targets & ~bldcnt;
            bldcnt |= targets;
            reg_G2_BLDCNT = bldcnt;
        }

        sBattleStage.blendWritten = bldcnt;
        sBattleStage.blendHold = STAGE_FADE_BLEND_HOLD;
        return;
    }

    if (sBattleStage.blendAdded == 0) {
        return;
    }

    if (sBattleStage.blendHold > 0) {
        sBattleStage.blendHold--;
        return;
    }

    bldcnt = reg_G2_BLDCNT;

    if (bldcnt == sBattleStage.blendWritten) {
        reg_G2_BLDCNT = bldcnt & ~sBattleStage.blendAdded;
    }

    sBattleStage.blendAdded = 0;
}

BattleStageCompatFields *BattleStage_CompatFields(void)
{
    return &sBattleStage.compat;
}

void BattleStage_SetDebugView(int view)
{
    if (view < 0 || view >= STAGE_NUM_VIEWS) {
        view = 0;
    }

    sBattleStage.debugView = view;
}

int BattleStage_GetDebugView(void)
{
    return sBattleStage.debugView;
}

void BattleStage_SetBrightness(int brightness)
{
    if (brightness < -16) {
        brightness = -16;
    } else if (brightness > 16) {
        brightness = 16;
    }

    sBattleStage.brightness = brightness;
}

void BattleStage_SetBackdropFade(u16 color, int alpha)
{
    if (alpha < 0) {
        alpha = 0;
    } else if (alpha > 16) {
        alpha = 16;
    }

    sBattleStage.backdropFadeColor = color & 0x7FFF;
    sBattleStage.backdropFadeAlpha = alpha;
}

void BattleStage_SetBackdropGrayscale(BOOL grayscale)
{
    sBattleStage.backdropGrayscale = grayscale;
}

// The brightness wins over the backdrop fade, as it does in 2D where it applies last
static BOOL BackdropFadeActive(void)
{
    return sBattleStage.brightness == 0 && (sBattleStage.backdropFadeAlpha != 0 || sBattleStage.backdropGrayscale);
}

// A colour of the arena as the backdrop fade shows it: grayed as SetBgGrayscale grays the
// BG palette, then blended as PaletteData_StartFade blends it
static GXRgb BackdropFadeColor(GXRgb color)
{
    int r = ColorR(color);
    int g = ColorG(color);
    int b = ColorB(color);
    int target = sBattleStage.backdropFadeColor;

    if (sBattleStage.backdropGrayscale) {
        r = g = b = RGB_TO_GRAYSCALE(r, g, b);
    }

    r = BlendColor(r, ColorR(target), sBattleStage.backdropFadeAlpha);
    g = BlendColor(g, ColorG(target), sBattleStage.backdropFadeAlpha);
    b = BlendColor(b, ColorB(target), sBattleStage.backdropFadeAlpha);

    return GX_RGB(r, g, b);
}

// The emission of the LIT meshes under the backdrop fade. The faded texture is modulated
// by the light, so a dim (twilight, night) light would keep a fade towards white or a
// colour from reaching it: each channel's light rises towards full by as much as the fade
// target has of that channel, so a full fade shows the flat colour and a fade to black
// leaves the light alone
static GXRgb BackdropFadeEmission(GXRgb emission)
{
    int channel[3] = { ColorR(emission), ColorG(emission), ColorB(emission) };
    int target[3] = { ColorR(sBattleStage.backdropFadeColor), ColorG(sBattleStage.backdropFadeColor), ColorB(sBattleStage.backdropFadeColor) };
    int i;

    if (sBattleStage.backdropGrayscale) {
        channel[0] = channel[1] = channel[2] = RGB_TO_GRAYSCALE(channel[0], channel[1], channel[2]);
    }

    for (i = 0; i < 3; i++) {
        channel[i] += (31 - channel[i]) * target[i] * sBattleStage.backdropFadeAlpha / (31 * 16);
    }

    return GX_RGB(channel[0], channel[1], channel[2]);
}

// The light of the LIT meshes, grayed along with the backdrop
static GXRgb BackdropGrayColor(GXRgb color)
{
    int y;

    if (!sBattleStage.backdropGrayscale) {
        return color;
    }

    y = RGB_TO_GRAYSCALE(ColorR(color), ColorG(color), ColorB(color));
    return GX_RGB(y, y, y);
}

void BattleStage_SetCurtain(int left, int right)
{
    sBattleStage.curtainOn = TRUE;
    sBattleStage.curtainLeft = left < 0 ? 0 : (left > HW_LCD_WIDTH ? HW_LCD_WIDTH : left);
    sBattleStage.curtainRight = right < sBattleStage.curtainLeft ? sBattleStage.curtainLeft : (right > HW_LCD_WIDTH ? HW_LCD_WIDTH : right);
}

void BattleStage_ClearCurtain(void)
{
    sBattleStage.curtainOn = FALSE;
}

static const void *PieceData(const BattleStageFileHeader *piece, u32 offset)
{
    return (const u8 *)piece + offset;
}

static BOOL IsRangeValid(u32 offset, u32 size, u32 pieceSize)
{
    return (offset & 3) == 0 && offset <= pieceSize && size <= pieceSize - offset;
}

// GX_TEXSIZE_S*/T* for a power of two in 8..1024, or -1
static int TexSizeParam(u16 size)
{
    int i;

    for (i = GX_TEXSIZE_S8; i <= GX_TEXSIZE_S1024; i++) {
        if (size == (8 << i)) {
            return i;
        }
    }

    return -1;
}

static u32 TextureBytes(const BattleStageFileTexture *texture)
{
    u32 texels = texture->width * texture->height;

    return texture->format == GX_TEXFMT_PLTT16 ? texels / 2 : texels;
}

static BOOL IsAtmosphereValid(const BattleStageFileAtmosphere *atmosphere)
{
    int i;

    if (atmosphere->fogShift > GX_FOGSLOPE_0x0020 || atmosphere->fogOffset > 0x7FFF) {
        return FALSE;
    }

    for (i = 0; i < 32; i++) {
        if (atmosphere->fogTable[i] > 127) {
            return FALSE;
        }
    }

    for (i = 0; i < 3; i++) {
        if (atmosphere->lighting[i].fogAlpha > 31) {
            return FALSE;
        }
    }

    return TRUE;
}

// The atmosphere is only read from the backdrop piece; a platform piece's is ignored
static BOOL IsPieceValid(const BattleStageFileHeader *piece, u32 size, BOOL isBackdrop)
{
    const BattleStageFileTexture *textures;
    const BattleStageFileMesh *meshes;
    int i;

    if (piece->magic != BATTLE_STAGE_MAGIC || piece->version != BATTLE_STAGE_VERSION || piece->numMeshes == 0) {
        return FALSE;
    }

    if (!IsRangeValid(piece->texturesOffset, piece->numTextures * sizeof(BattleStageFileTexture), size)
        || !IsRangeValid(piece->meshesOffset, piece->numMeshes * sizeof(BattleStageFileMesh), size)) {
        return FALSE;
    }

    textures = PieceData(piece, piece->texturesOffset);

    for (i = 0; i < piece->numTextures; i++) {
        const BattleStageFileTexture *texture = &textures[i];

        if (TexSizeParam(texture->width) < 0 || TexSizeParam(texture->height) < 0) {
            return FALSE;
        }

        if (texture->format != GX_TEXFMT_PLTT16 && texture->format != GX_TEXFMT_PLTT256) {
            return FALSE;
        }

        if (texture->paletteSource > BATTLE_STAGE_PALETTE_EMBEDDED
            || (texture->paletteSource == BATTLE_STAGE_PALETTE_PLATFORM_OBJ && texture->format != GX_TEXFMT_PLTT16)) {
            return FALSE;
        }

        if (texture->dataSize < TextureBytes(texture)
            || !IsRangeValid(texture->dataOffset, texture->dataSize, size)
            || !IsRangeValid(texture->paletteOffset, texture->paletteSize, size)) {
            return FALSE;
        }
    }

    meshes = PieceData(piece, piece->meshesOffset);

    for (i = 0; i < piece->numMeshes; i++) {
        const BattleStageFileMesh *mesh = &meshes[i];

        if (mesh->textureIndex >= piece->numTextures || mesh->primitive > GX_BEGIN_QUAD_STRIP || mesh->numVertices == 0 || mesh->alpha > 31) {
            return FALSE;
        }

        if (!IsRangeValid(mesh->vertexOffset, mesh->numVertices * sizeof(BattleStageFileVertex), size)) {
            return FALSE;
        }

        if ((mesh->flags & BATTLE_STAGE_MESH_SCROLL) && mesh->scrollPeriod == 0) {
            return FALSE;
        }
    }

    if (isBackdrop && piece->atmosphereOffset != 0) {
        if (!IsRangeValid(piece->atmosphereOffset, sizeof(BattleStageFileAtmosphere), size)
            || !IsAtmosphereValid(PieceData(piece, piece->atmosphereOffset))) {
            return FALSE;
        }
    }

    return TRUE;
}

static BattleStageFileHeader *LoadPiece(NARC *narc, u32 memberIndex, BOOL isBackdrop, u32 *outSize)
{
    BattleStageFileHeader *piece;
    u32 size;

    if (memberIndex >= NARC_GetFileCount(narc)) {
        return NULL;
    }

    size = NARC_GetMemberSize(narc, memberIndex);

    if (size < sizeof(BattleStageFileHeader)) {
        return NULL;
    }

    piece = Heap_AllocAtEnd(HEAP_ID_BATTLE, size);

    if (piece == NULL) {
        return NULL;
    }

    NARC_ReadWholeMember(narc, memberIndex, piece);

    if (!IsPieceValid(piece, size, isBackdrop)) {
        Heap_Free(piece);
        return NULL;
    }

    *outSize = size;
    return piece;
}

static int PaletteSlot(const BattleStageFileTexture *texture, const BattleStageFileMesh *mesh, int textureSlot)
{
    switch (texture->paletteSource) {
    case BATTLE_STAGE_PALETTE_BG:
        return SLOT_BG;
    case BATTLE_STAGE_PALETTE_PLATFORM_OBJ:
        return (mesh->flags & BATTLE_STAGE_MESH_FOLLOW_PLATFORM_ENEMY) ? SLOT_PLATFORM_ENEMY : SLOT_PLATFORM_PLAYER;
    default:
        return textureSlot;
    }
}

// Upper bound of the display list size for a mesh, in bytes
static u32 MeshDLBound(const BattleStageFileMesh *mesh)
{
    u32 numCommands = 5 + 3 * mesh->numVertices;
    u32 numParams = 4 + 4 * mesh->numVertices;

    return 4 * (numParams + (numCommands + 3) / 4 + 2);
}

static u32 BuildMeshDL(u32 *dest, u32 capacity, const BattleStageFileHeader *piece, const BattleStageFileMesh *mesh, const BattleStageFileTexture *texture, u32 texAddr, u32 plttAddr, u32 *outAttr)
{
    GXDLInfo info;
    const BattleStageFileVertex *vertices = PieceData(piece, mesh->vertexOffset);
    GXTexGen texGen = (mesh->flags & (BATTLE_STAGE_MESH_FOLLOW_BG3_SCROLL | BATTLE_STAGE_MESH_SCROLL)) ? GX_TEXGEN_TEXCOORD : GX_TEXGEN_NONE;
    GXTexPlttColor0 color0 = (mesh->flags & BATTLE_STAGE_MESH_COLOR0_TRANSPARENT) ? GX_TEXPLTTCOLOR0_TRNS : GX_TEXPLTTCOLOR0_USE;
    BOOL lit = (mesh->flags & BATTLE_STAGE_MESH_LIT) != 0;
    int misc = GX_POLYGON_ATTR_MISC_FAR_CLIPPING;
    int i;

    if (mesh->flags & BATTLE_STAGE_MESH_FOG) {
        misc |= GX_POLYGON_ATTR_MISC_FOG;
    }

    G3_BeginMakeDL(&info, dest, capacity);
    G3C_TexImageParam(&info,
        (GXTexFmt)texture->format,
        texGen,
        (GXTexSizeS)TexSizeParam(texture->width),
        (GXTexSizeT)TexSizeParam(texture->height),
        (GXTexRepeat)((mesh->flags >> 4) & GX_TEXREPEAT_ST),
        (GXTexFlip)((mesh->flags >> 6) & GX_TEXFLIP_ST),
        color0,
        texAddr);
    G3C_TexPlttBase(&info, plttAddr, (GXTexFmt)texture->format);
    *outAttr = GX_PACK_POLYGONATTR_PARAM(lit ? GX_LIGHTMASK_0 : GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, 0, mesh->alpha, misc);
    G3C_PolygonAttr(&info, lit ? GX_LIGHTMASK_0 : GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, 0, mesh->alpha, misc);
    G3C_Begin(&info, (GXBegin)mesh->primitive);

    for (i = 0; i < mesh->numVertices; i++) {
        const BattleStageFileVertex *vertex = &vertices[i];

        // A normal command lights the vertex with the material and light 0; the packed
        // normal is sent as is (G3C_Normal would take it apart and pack it again)
        if (lit) {
            if (i == 0 || vertex->normal != vertices[i - 1].normal) {
                G3C_Direct1(&info, G3OP_NORMAL, vertex->normal);
            }
        } else if (i == 0 || vertex->color != vertices[i - 1].color) {
            G3C_Color(&info, vertex->color);
        }

        G3C_TexCoord(&info, vertex->texCoord[0] * 256, vertex->texCoord[1] * 256);
        G3C_Vtx(&info, vertex->pos[0], vertex->pos[1], vertex->pos[2]);
    }

    G3C_End(&info);
    return G3_EndMakeDL(&info);
}

// The packed DL starts with one opcode word (TEXIMAGE_PARAM, PLTT_BASE, POLYGON_ATTR,
// BEGIN_VTXS), then their parameters, so POLYGON_ATTR's is word 3. Checked, so a changed
// layout only turns the fade off for that mesh (it then hides while fading).
static u16 FindAttrWord(const u32 *dl, u32 words, u32 attr)
{
    if (words > 4 && dl[3] == attr && ((dl[0] >> 16) & 0xFF) == G3OP_POLYGON_ATTR) {
        return 3;
    }

    return 0;
}

void BattleStage_BuildProjection(fx32 fovySin, fx32 fovyCos, fx32 nearClip, fx32 farClip, MtxFx44 *m)
{
    fx32 a = (STAGE_DEPTH_FAR - STAGE_DEPTH_NEAR) / 2;
    fx32 b = (STAGE_DEPTH_FAR + STAGE_DEPTH_NEAR) / 2;
    int farUnits = farClip >> FX32_SHIFT;
    int scaleW = farUnits > 0 ? 1024 / farUnits : 16;

    // A larger W keeps more bits in the squeezed depth; it doesn't move anything on screen
    if (scaleW < 1) {
        scaleW = 1;
    } else if (scaleW > 16) {
        scaleW = 16;
    }

    // Wide layout (wide-OUT/API.md): the battle arena renders at the wide
    // aspect; battler sprite anchors are projected through this same
    // matrix (battle_stage_camera.c), so sprites stay on their platforms.
    // Not wide: exactly the classic 4/3, byte-identical at the home pose.
    fx32 aspect = FX32_ONE * 4 / 3;
#ifdef SDK_PORT
    aspect = SIM_Wide_AspectRatio();
#endif
    MTX_PerspectiveW(fovySin, fovyCos, aspect, nearClip, farClip, scaleW * FX32_ONE, m);

    // z' = a * z + b * w, so NDC z lands in [STAGE_DEPTH_NEAR, STAGE_DEPTH_FAR]
    m->_02 = FX_Mul(a, m->_02) + FX_Mul(b, m->_03);
    m->_12 = FX_Mul(a, m->_12) + FX_Mul(b, m->_13);
    m->_22 = FX_Mul(a, m->_22) + FX_Mul(b, m->_23);
    m->_32 = FX_Mul(a, m->_32) + FX_Mul(b, m->_33);
}

// The home view; the debug views are poses of the stage camera
static void BuildView(StageArena *arena)
{
    VecFx32 up = { 0, FX32_ONE, 0 };

    MTX_LookAt(&arena->camPos, &up, &arena->camTarget, &arena->view);
}

static void BuildCamera(StageArena *arena, const BattleStageFileHeader *backdrop, const BattleStageFileHeader *platforms)
{
    VecFx32 up = { 0, FX32_ONE, 0 };
    VecFx32 look, right;
    int side;

    arena->camPos.x = backdrop->camPos[0];
    arena->camPos.y = backdrop->camPos[1];
    arena->camPos.z = backdrop->camPos[2];
    arena->camTarget.x = backdrop->camTarget[0];
    arena->camTarget.y = backdrop->camTarget[1];
    arena->camTarget.z = backdrop->camTarget[2];
    arena->fovySin = backdrop->fovySin;
    arena->fovyCos = backdrop->fovyCos;
    arena->nearClip = backdrop->nearClip;
    arena->farClip = backdrop->farClip;

    BattleStage_BuildProjection(arena->fovySin, arena->fovyCos, arena->nearClip, arena->farClip, &arena->projection);
    BuildView(arena);

    // Camera-right of the home camera, as in MTX_LookAt
    VEC_Subtract(&arena->camPos, &arena->camTarget, &look);
    VEC_CrossProduct(&up, &look, &right);
    VEC_Normalize(&right, &right);

    for (side = 0; side < 2; side++) {
        fx32 pixelToWorld = platforms->platformPixelToWorld[side];

        if (pixelToWorld == 0) {
            pixelToWorld = backdrop->platformPixelToWorld[side];
        }

        arena->platformStep[side].x = FX_Mul(right.x, pixelToWorld);
        arena->platformStep[side].y = FX_Mul(right.y, pixelToWorld);
        arena->platformStep[side].z = FX_Mul(right.z, pixelToWorld);
    }
}

static StageArena *BuildArena(BattleStageFileHeader **pieces, const u32 *sizes)
{
    StageArena *arena;
    u32 texOffsets[STAGE_MAX_TEXTURES];
    int textureBase[2];
    u32 texBytes = 0, dlBytes = 0, plttBytes = 0, texAddr;
    int numTextures = 0, numMeshes = 0;
    int p, i;

    for (p = 0; p < 2; p++) {
        const BattleStageFileTexture *textures = PieceData(pieces[p], pieces[p]->texturesOffset);
        const BattleStageFileMesh *meshes = PieceData(pieces[p], pieces[p]->meshesOffset);

        textureBase[p] = numTextures;

        if (numTextures + pieces[p]->numTextures > STAGE_MAX_TEXTURES || numMeshes + pieces[p]->numMeshes > STAGE_MAX_MESHES) {
            return NULL;
        }

        for (i = 0; i < pieces[p]->numTextures; i++) {
            texOffsets[numTextures++] = texBytes;
            texBytes += (TextureBytes(&textures[i]) + 7) & ~7;
        }

        for (i = 0; i < pieces[p]->numMeshes; i++) {
            dlBytes += MeshDLBound(&meshes[i]);
        }

        numMeshes += pieces[p]->numMeshes;
    }

    arena = Heap_Alloc(HEAP_ID_BATTLE, sizeof(StageArena));

    if (arena == NULL) {
        return NULL;
    }

    memset(arena, 0, sizeof(StageArena));
    arena->dlAlpha = STAGE_ALPHA_MAX;
    arena->dl = Heap_Alloc(HEAP_ID_BATTLE, dlBytes);

    if (arena->dl == NULL) {
        Heap_Free(arena);
        return NULL;
    }

    arena->texKey = NNS_GfdAllocTexVram(texBytes, FALSE, 0);
    texAddr = NNS_GfdGetTexKeyAddr(arena->texKey);
    GF_ASSERT(arena->texKey != NNS_GFD_ALLOC_ERROR_TEXKEY && texAddr + texBytes <= STAGE_TEX_VRAM_END);

    if (arena->texKey == NNS_GFD_ALLOC_ERROR_TEXKEY || texAddr + texBytes > STAGE_TEX_VRAM_END) {
        if (arena->texKey != NNS_GFD_ALLOC_ERROR_TEXKEY) {
            NNS_GfdFreeTexVram(arena->texKey);
        }

        Heap_Free(arena->dl);
        Heap_Free(arena);
        return NULL;
    }

    // Palette slots, seeded with the embedded palettes; the live ones are synced in Draw
    for (p = 0; p < 2; p++) {
        const BattleStageFileTexture *textures = PieceData(pieces[p], pieces[p]->texturesOffset);
        const BattleStageFileMesh *meshes = PieceData(pieces[p], pieces[p]->meshesOffset);

        for (i = 0; i < pieces[p]->numMeshes; i++) {
            const BattleStageFileTexture *texture = &textures[meshes[i].textureIndex];
            StagePalette *slot = &arena->palettes[PaletteSlot(texture, &meshes[i], SLOT_EMBEDDED + textureBase[p] + meshes[i].textureIndex)];
            u32 size;

            if (slot->numColors != 0) {
                continue;
            }

            slot->numColors = (slot == &arena->palettes[SLOT_BG] || texture->format == GX_TEXFMT_PLTT256) ? 256 : 16;
            slot->offset = plttBytes;
            plttBytes += slot->numColors * sizeof(u16);

            size = texture->paletteSize;

            if (size > slot->numColors * sizeof(u16)) {
                size = slot->numColors * sizeof(u16);
            }

            memcpy(slot->colors, PieceData(pieces[p], texture->paletteOffset), size);
        }
    }

    arena->plttKey = NNS_GfdAllocPlttVram(plttBytes, FALSE, 0);

    if (arena->plttKey == NNS_GFD_ALLOC_ERROR_PLTTKEY) {
        NNS_GfdFreeTexVram(arena->texKey);
        Heap_Free(arena->dl);
        Heap_Free(arena);
        return NULL;
    }

    arena->plttAddr = NNS_GfdGetPlttKeyAddr(arena->plttKey);

    GX_BeginLoadTex();

    for (p = 0; p < 2; p++) {
        const BattleStageFileTexture *textures = PieceData(pieces[p], pieces[p]->texturesOffset);

        DC_FlushRange(pieces[p], sizes[p]);

        for (i = 0; i < pieces[p]->numTextures; i++) {
            GX_LoadTex(PieceData(pieces[p], textures[i].dataOffset), texAddr + texOffsets[textureBase[p] + i], TextureBytes(&textures[i]));
        }
    }

    GX_EndLoadTex();

    DC_FlushRange(arena->palettes, sizeof(arena->palettes));
    GX_BeginLoadTexPltt();

    for (i = 0; i < SLOT_MAX; i++) {
        if (arena->palettes[i].numColors != 0) {
            GX_LoadTexPltt(arena->palettes[i].colors, arena->plttAddr + arena->palettes[i].offset, arena->palettes[i].numColors * sizeof(u16));
        }
    }

    GX_EndLoadTexPltt();

    dlBytes = 0;

    for (p = 0; p < 2; p++) {
        const BattleStageFileTexture *textures = PieceData(pieces[p], pieces[p]->texturesOffset);
        const BattleStageFileMesh *meshes = PieceData(pieces[p], pieces[p]->meshesOffset);

        for (i = 0; i < pieces[p]->numMeshes; i++) {
            const BattleStageFileMesh *mesh = &meshes[i];
            const BattleStageFileTexture *texture = &textures[mesh->textureIndex];
            int textureIndex = textureBase[p] + mesh->textureIndex;
            StageMesh *stageMesh = &arena->meshes[arena->numMeshes++];
            StagePalette *slot = &arena->palettes[PaletteSlot(texture, mesh, SLOT_EMBEDDED + textureIndex)];

            stageMesh->dlOffset = dlBytes;
            stageMesh->dlSize = BuildMeshDL(arena->dl + dlBytes / 4, MeshDLBound(mesh), pieces[p], mesh, texture, texAddr + texOffsets[textureIndex], arena->plttAddr + slot->offset, &stageMesh->attr);
            stageMesh->alpha = mesh->alpha;
            stageMesh->attrIndex = FindAttrWord(arena->dl + dlBytes / 4, stageMesh->dlSize / 4, stageMesh->attr);
            stageMesh->vertexScale = pieces[p]->vertexScale;
            stageMesh->flags = mesh->flags;
            stageMesh->scrollAmplitude[0] = mesh->scrollAmplitude[0];
            stageMesh->scrollAmplitude[1] = mesh->scrollAmplitude[1];
            stageMesh->scrollPeriod = mesh->scrollPeriod;
            dlBytes += stageMesh->dlSize;

            if (mesh->flags & (BATTLE_STAGE_MESH_FOLLOW_BG3_SCROLL | BATTLE_STAGE_MESH_SCROLL)) {
                arena->hasTexMtxMesh = TRUE;
            }

            if (mesh->flags & BATTLE_STAGE_MESH_LIT) {
                arena->hasLitMesh = TRUE;
            }
        }
    }

    DC_FlushRange(arena->dl, dlBytes);
    BuildCamera(arena, pieces[0], pieces[1]);

    // Copied, as the pieces are freed after the arena is built
    if (pieces[0]->atmosphereOffset != 0) {
        arena->hasAtmosphere = TRUE;
        arena->atmosphere = *(const BattleStageFileAtmosphere *)PieceData(pieces[0], pieces[0]->atmosphereOffset);
    }

    return arena;
}

static StageArena *LoadArena(BattleSystem *battleSys)
{
    enum BattleBackground background = BattleSystem_GetBackground(battleSys);
    enum BattleTerrain terrain = BattleSystem_GetTerrain(battleSys);
    BattleStageFileHeader *pieces[2];
    u32 sizes[2];
    StageArena *arena = NULL;
    NARC *narc;

    if ((u32)background >= BACKGROUND_MAX || (u32)terrain >= TERRAIN_MAX) {
        return NULL;
    }

    narc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__BATTLE_STAGE, HEAP_ID_BATTLE);
    pieces[0] = LoadPiece(narc, background, TRUE, &sizes[0]);
    pieces[1] = LoadPiece(narc, BACKGROUND_MAX + terrain, FALSE, &sizes[1]);
    NARC_dtor(narc);

    if (pieces[0] != NULL && pieces[1] != NULL) {
        arena = BuildArena(pieces, sizes);
    }

    if (pieces[1] != NULL) {
        Heap_Free(pieces[1]);
    }

    if (pieces[0] != NULL) {
        Heap_Free(pieces[0]);
    }

    return arena;
}

static void FreeArena(StageArena *arena)
{
    NNS_GfdFreePlttVram(arena->plttKey);
    NNS_GfdFreeTexVram(arena->texKey);
    Heap_Free(arena->dl);
    Heap_Free(arena);
}

static void UpdatePlatforms(BOOL visible)
{
    int side;

    // Hidden every frame while the arena draws them, as the OBJs are created after Init
    // and some battle scripts toggle them; shown once when the arena goes away
    if (visible || sBattleStage.platformsHidden) {
        for (side = 0; side < 2; side++) {
            Terrain_SetVisibility(BattleSystem_GetTerrainForSide(sBattleStage.battleSys, side), !visible);
        }
    }

    sBattleStage.platformsHidden = visible;
}

static void SyncPalette(StageArena *arena, StagePalette *slot, const u16 *source)
{
    u32 size = slot->numColors * sizeof(u16);

    if (size == 0) {
        return;
    }

    if (source != NULL && memcmp(slot->colors, source, size) != 0) {
        memcpy(slot->colors, source, size);
        slot->dirty = TRUE;
    }

    if (slot->dirty) {
        slot->dirty = !VramTransfer_Request(NNS_GFD_DST_3D_TEX_PLTT, arena->plttAddr + slot->offset, slot->colors, size);
    }
}

static const u16 *PlatformPalette(PaletteData *paletteSys, int side)
{
    int row = BattlePlatform_GetPaletteRow(BattleSystem_GetTerrainForSide(sBattleStage.battleSys, side));
    u16 *colors;

    if (row >= 0 && row < 16) {
        colors = PaletteData_GetFadedBuffer(paletteSys, PLTTBUF_MAIN_OBJ);

        if (colors != NULL) {
            return colors + row * 16;
        }
    }

    colors = PaletteData_GetFadedBuffer(paletteSys, PLTTBUF_MAIN_BG);
    return colors != NULL ? colors + STAGE_PLATFORM_BG_ROW * 16 : NULL;
}

static void SyncPalettes(StageArena *arena)
{
    PaletteData *paletteSys = BattleSystem_GetPaletteData(sBattleStage.battleSys);
    int i;

    // Another screen may have used the palette VRAM while the arena was hidden
    if (!sBattleStage.wasVisible) {
        for (i = 0; i < SLOT_MAX; i++) {
            arena->palettes[i].dirty = TRUE;
        }
    }

    SyncPalette(arena, &arena->palettes[SLOT_BG], PaletteData_GetFadedBuffer(paletteSys, PLTTBUF_MAIN_BG));
    SyncPalette(arena, &arena->palettes[SLOT_PLATFORM_PLAYER], PlatformPalette(paletteSys, 0));
    SyncPalette(arena, &arena->palettes[SLOT_PLATFORM_ENEMY], PlatformPalette(paletteSys, 1));

    for (i = SLOT_EMBEDDED; i < SLOT_MAX; i++) {
        SyncPalette(arena, &arena->palettes[i], NULL);
    }
}

// Signed BG scroll in -period/2..period/2-1
static int WrapScroll(int offset, int period)
{
    offset &= period - 1;
    return offset >= period / 2 ? offset - period : offset;
}

static void SendDL(const u32 *dl, u32 size)
{
    if (GX_DMAID != GX_DMA_NOT_USE) {
        MI_SendGXCommand(GX_DMAID, dl, size);
    } else {
        MI_CpuSend32(dl, &reg_G3X_GXFIFO, size);
    }
}

// A GX_RGB colour with each channel scaled by tint[c] / 256, clamped to 31
static u16 TintColor(u16 color, const int tint[3])
{
    int r = ((color >> 0) & 31) * tint[0] / 256;
    int g = ((color >> 5) & 31) * tint[1] / 256;
    int b = ((color >> 10) & 31) * tint[2] / 256;

    if (r > 31) {
        r = 31;
    }
    if (g > 31) {
        g = 31;
    }
    if (b > 31) {
        b = 31;
    }

    return (u16)GX_RGB(r, g, b);
}

// Lane arena: the arena lighting with the exact-time / weather / terrain
// tint applied (battle_stage.h, BattleStage_GetSpriteTint follows it, so 2D
// copies get the same tint). With the feature off the tint is neutral and
// the copy is the atmosphere lighting unchanged.
static void UpdateArenaTint(void)
{
    const BattleStageFileLighting *base;
    BattleSystem *battleSys = sBattleStage.battleSys;

    if (sBattleStage.arena != NULL) {
        base = CurrentLighting(sBattleStage.arena);
    } else {
        base = &sDefaultLighting;
    }

    sBattleStage.tintedLighting = *base;

    if (battleSys != NULL && FxArena_ArenaContextEnabled()) {
        FxArena_ArenaTint(BattleSystem_GetFieldHour(battleSys), BattleSystem_GetFieldMinute(battleSys),
            BattleSystem_GetFieldWeather(battleSys), BattleSystem_GetTerrain(battleSys),
            BattleSystem_GetBackground(battleSys), &sBattleStage.arenaTint[0], &sBattleStage.arenaTint[1], &sBattleStage.arenaTint[2]);
    } else {
        sBattleStage.arenaTint[0] = 256;
        sBattleStage.arenaTint[1] = 256;
        sBattleStage.arenaTint[2] = 256;
    }

    sBattleStage.tintedLighting.lightColor = TintColor(base->lightColor, sBattleStage.arenaTint);
    sBattleStage.tintedLighting.diffuse = TintColor(base->diffuse, sBattleStage.arenaTint);
    sBattleStage.tintedLighting.ambient = TintColor(base->ambient, sBattleStage.arenaTint);
    sBattleStage.tintedLighting.emission = TintColor(base->emission, sBattleStage.arenaTint);
    sBattleStage.tintedLighting.fogColor = TintColor(base->fogColor, sBattleStage.arenaTint);
}

// Lane arena: one lightning-scheduler step per drawn frame. The flash is a
// PostFX glow, so it needs no simulator change and never touches the Mega
// pulse's BattleStage_SetBrightness.
static void UpdateBattleLightning(void)
{
    int strength;

    if (!FxArena_WeatherLightningEnabled() || sBattleStage.battleSys == NULL) {
        return;
    }

    strength = FxArena_LightningUpdate(BattleSystem_GetFieldWeather(sBattleStage.battleSys));

    // The arena fog flash (UpdateFog reads this) is the part the player
    // sees: PostFX glow alone only lifts pixels above 0.55, nearly
    // invisible in a dark storm scene.
    // Max 10/16: a full-white arena for a frame reads as a camera flash,
    // not lightning, and strobes. 10/16 is a strong but readable flash.
    sBattleStage.lightningBrightness = strength * 10 / 256;

    if (strength > 0) {
        PostFX_Glow((float)strength / 256.0f * 0.9f, 2);
        PostFX_Vignette(1.0f, 1.0f, 1.0f, (float)strength / 256.0f * 0.35f, 2);
    }
}

// Time-of-day column of the atmosphere: 0 day, 1 twilight, 2 night
static int LightingColumn(void)
{
    int column = BattleSystem_GetBackgroundTimeOffset(sBattleStage.battleSys);

    if (column < 0) {
        column = 0;
    } else if (column > 2) {
        column = 2;
    }

    return column;
}

// Material and light 0 of the LIT meshes (and the stage sprites) for the time of day
static const BattleStageFileLighting *CurrentLighting(StageArena *arena)
{
    return arena->hasAtmosphere ? &arena->atmosphere.lighting[LightingColumn()] : &sDefaultLighting;
}

// The same at day, whatever the time
static const BattleStageFileLighting *DayLighting(StageArena *arena)
{
    return arena->hasAtmosphere ? &arena->atmosphere.lighting[0] : &sDefaultLighting;
}

static void SetLight(StageArena *arena)
{
    const BattleStageFileLighting *lighting = &sBattleStage.tintedLighting;

    // Transformed by the current vector matrix (the view), so lightDir is in world space
    G3_LightVector(GX_LIGHTID_0, lighting->lightDir[0], lighting->lightDir[1], lighting->lightDir[2]);

    if (BackdropFadeActive()) {
        G3_LightColor(GX_LIGHTID_0, BackdropGrayColor(lighting->lightColor));
        G3_MaterialColorDiffAmb(BackdropGrayColor(lighting->diffuse), BackdropGrayColor(lighting->ambient), FALSE);
        G3_MaterialColorSpecEmi(GX_RGB(0, 0, 0), BackdropFadeEmission(lighting->emission), FALSE);
        return;
    }

    G3_LightColor(GX_LIGHTID_0, lighting->lightColor);
    G3_MaterialColorDiffAmb(lighting->diffuse, lighting->ambient, FALSE);
    G3_MaterialColorSpecEmi(GX_RGB(0, 0, 0), lighting->emission, FALSE);
}

// Texture matrix of a FOLLOW_BG3_SCROLL and/or SCROLL mesh, in texels << 16
static void SetTexMtx(StageArena *arena, const StageMesh *mesh, int bg3X, int bg3Y)
{
    fx32 s = 0, t = 0;

    // Texel (s, t) shows at the screen pixel BG3 would show it at
    if (mesh->flags & BATTLE_STAGE_MESH_FOLLOW_BG3_SCROLL) {
        s = (fx32)((u32)bg3X << 16);
        t = (fx32)((u32)bg3Y << 16);
    }

    if (mesh->flags & BATTLE_STAGE_MESH_SCROLL) {
        u16 index = (u32)(arena->frame % mesh->scrollPeriod) * 0x10000 / mesh->scrollPeriod;

        s += mesh->scrollAmplitude[0] * FX_SinIdx(index) * 16;
        t += mesh->scrollAmplitude[1] * FX_SinIdx((u16)(index * 2)) * 16;
    }

    G3_MtxMode(GX_MTXMODE_TEXTURE);
    G3_Identity();
    G3_Translate(s, t, 0);
    G3_MtxMode(GX_MTXMODE_POSITION_VECTOR);
}

static void DrawArena(StageArena *arena, const MtxFx43 *view, const MtxFx44 *projection)
{
    int platformOffset[2];
    int bg3X = 0, bg3Y = 0;
    int side, i;

    for (side = 0; side < 2; side++) {
        platformOffset[side] = BattlePlatform_GetOffsetX(BattleSystem_GetTerrainForSide(sBattleStage.battleSys, side));
    }

    NNS_G3dGeFlushBuffer();

    G3_MtxMode(GX_MTXMODE_PROJECTION);
    G3_PushMtx();
    G3_LoadMtx44(projection);

    if (arena->hasTexMtxMesh) {
        BgConfig *bgConfig = BattleSystem_GetBgConfig(sBattleStage.battleSys);

        bg3X = WrapScroll(Bg_GetXOffset(bgConfig, BG_LAYER_MAIN_3), 512);
        bg3Y = WrapScroll(Bg_GetYOffset(bgConfig, BG_LAYER_MAIN_3), 256);

        G3_MtxMode(GX_MTXMODE_TEXTURE);
        G3_PushMtx();
    }

    G3_MtxMode(GX_MTXMODE_POSITION_VECTOR);
    G3_PushMtx();
    G3_LoadMtx43(view);

    if (arena->hasLitMesh) {
        SetLight(arena);
    }

    for (i = 0; i < arena->numMeshes; i++) {
        StageMesh *mesh = &arena->meshes[i];

        // A mesh whose alpha can't be patched sits the fade out
        if (arena->dlAlpha < STAGE_ALPHA_MAX && mesh->attrIndex == 0) {
            continue;
        }

        if (mesh->flags & (BATTLE_STAGE_MESH_FOLLOW_BG3_SCROLL | BATTLE_STAGE_MESH_SCROLL)) {
            SetTexMtx(arena, mesh, bg3X, bg3Y);
        }

        G3_PushMtx();

        if (mesh->flags & (BATTLE_STAGE_MESH_FOLLOW_PLATFORM_PLAYER | BATTLE_STAGE_MESH_FOLLOW_PLATFORM_ENEMY)) {
            side = (mesh->flags & BATTLE_STAGE_MESH_FOLLOW_PLATFORM_PLAYER) ? 0 : 1;
            G3_Translate(arena->platformStep[side].x * platformOffset[side], arena->platformStep[side].y * platformOffset[side], arena->platformStep[side].z * platformOffset[side]);
        }

        // The scale only goes to the position matrix, so the normals stay unit length
        G3_Scale(mesh->vertexScale, mesh->vertexScale, mesh->vertexScale);
        SendDL(arena->dl + mesh->dlOffset / 4, mesh->dlSize);
        G3_PopMtx(1);
    }

    // With the view still loaded
    BattleStageSprites_DrawBlobs(projection);
    G3_PopMtx(1);

    if (arena->hasTexMtxMesh) {
        G3_MtxMode(GX_MTXMODE_TEXTURE);
        G3_PopMtx(1);
    }

    G3_MtxMode(GX_MTXMODE_PROJECTION);
    G3_PopMtx(1);
    G3_MtxMode(GX_MTXMODE_POSITION);
    G3_Color(GX_RGB(31, 31, 31));

    arena->frame++;
}

// NDC x of the left edge of screen column x
static fx16 CurtainX(int x)
{
    return (fx16)(x * FX16_ONE * 2 / HW_LCD_WIDTH - FX16_ONE);
}

static void DrawCurtainBar(int left, int right)
{
    if (left >= right) {
        return;
    }

    G3_Vtx(CurtainX(left), FX16_ONE, STAGE_CURTAIN_DEPTH);
    G3_Vtx(CurtainX(left), -FX16_ONE, STAGE_CURTAIN_DEPTH);
    G3_Vtx(CurtainX(right), -FX16_ONE, STAGE_CURTAIN_DEPTH);
    G3_Vtx(CurtainX(right), FX16_ONE, STAGE_CURTAIN_DEPTH);
}

// After the arena, before the sprites: the curtain bars cover the arena outside
// curtainLeft..curtainRight with a flat colour, under the mons, as the classic Fake Out
// window cuts BG3 to the backdrop colour around them. The colour is read from BG palette
// VRAM each frame, so it follows a palette fade as the 2D backdrop does; no fog, so it is
// exact. It fades with the arena (alpha 0 would draw a wireframe).
static void DrawCurtain(int alpha)
{
    if (!sBattleStage.curtainOn || alpha == 0 || (sBattleStage.curtainLeft == 0 && sBattleStage.curtainRight == HW_LCD_WIDTH)) {
        return;
    }

    G3_MtxMode(GX_MTXMODE_PROJECTION);
    G3_PushMtx();
    G3_Identity();
    G3_MtxMode(GX_MTXMODE_POSITION_VECTOR);
    G3_PushMtx();
    G3_Identity();

    G3_TexImageParam(GX_TEXFMT_NONE, GX_TEXGEN_NONE, GX_TEXSIZE_S8, GX_TEXSIZE_T8, GX_TEXREPEAT_NONE, GX_TEXFLIP_NONE, GX_TEXPLTTCOLOR0_USE, 0);
    G3_PolygonAttr(GX_LIGHTMASK_NONE, GX_POLYGONMODE_MODULATE, GX_CULL_NONE, STAGE_CURTAIN_POLYGON_ID, alpha, 0);
    G3_Color(*(const u16 *)HW_BG_PLTT & GX_RGB(31, 31, 31));
    G3_Begin(GX_BEGIN_QUADS);
    DrawCurtainBar(0, sBattleStage.curtainLeft);
    DrawCurtainBar(sBattleStage.curtainRight, HW_LCD_WIDTH);
    G3_End();

    G3_PopMtx(1);
    G3_MtxMode(GX_MTXMODE_PROJECTION);
    G3_PopMtx(1);
    G3_MtxMode(GX_MTXMODE_POSITION);
    G3_Color(GX_RGB(31, 31, 31));
}

static void FogOff(void)
{
    if (sStageFog.on) {
        G3X_SetFog(FALSE, GX_FOGBLEND_COLOR_ALPHA, GX_FOGSLOPE_0x8000, 0);
        sStageFog.on = FALSE;
    }
}

// Written from the main loop like the rest of the 3D state (as the field fog does), right
// after the arena's geometry; the 2D brightness blend that the brightness follows is also
// written from the main loop, so both change on the same frame
static void UpdateFog(StageArena *arena)
{
    u32 table[8];
    GXRgb color;
    int alpha, shift, offset;

    // A lightning flash whitens the arena through the fog, like the
    // Mega pulse does, without touching the pulse's own brightness value:
    // the larger of the two wins for this frame.
    if (sBattleStage.brightness != 0 || sBattleStage.lightningBrightness != 0) {
        int brightness = sBattleStage.brightness;
        int magnitude;
        u32 density;
        int i;

        // Only while a flash is active: lightning 0 must never cancel a
        // Mega dim (a negative brightness).
        if (sBattleStage.lightningBrightness > 0 && sBattleStage.lightningBrightness > brightness) {
            brightness = sBattleStage.lightningBrightness;
        }

        magnitude = brightness < 0 ? -brightness : brightness;
        density = magnitude * 8 > 127 ? 127 : magnitude * 8;

        // (fog * d + pixel * (128 - d)) / 128 is the 2D brightness formula at d = |b| * 8
        color = brightness < 0 ? GX_RGB(0, 0, 0) : GX_RGB(31, 31, 31);
        alpha = 31;
        shift = GX_FOGSLOPE_0x8000;
        offset = 0;

        for (i = 0; i < 8; i++) {
            table[i] = density * 0x01010101;
        }
    } else if (arena->hasAtmosphere && arena->atmosphere.fogEnabled) {
        const BattleStageFileLighting *lighting = &sBattleStage.tintedLighting;

        // The fog stands for the backdrop's distance, so it fades with the backdrop
        color = BackdropFadeActive() ? BackdropFadeColor(lighting->fogColor) : lighting->fogColor;
        alpha = lighting->fogAlpha;
        shift = arena->atmosphere.fogShift;
        offset = arena->atmosphere.fogOffset;
        memcpy(table, arena->atmosphere.fogTable, sizeof(table));
    } else {
        FogOff();
        return;
    }

    // Another screen may have used the fog table while the arena was hidden
    if (!sBattleStage.wasVisible) {
        sStageFog.tableValid = FALSE;
    }

    G3X_SetFog(TRUE, GX_FOGBLEND_COLOR_ALPHA, (GXFogSlope)shift, offset);
    G3X_SetFogColor(color, alpha);

    if (!sStageFog.tableValid || memcmp(sStageFog.table, table, sizeof(table)) != 0) {
        memcpy(sStageFog.table, table, sizeof(table));
        G3X_SetFogTable(sStageFog.table);
        sStageFog.tableValid = TRUE;
    }

    sStageFog.on = TRUE;
}

static int BdspTimeOfDay(BattleSystem *battleSys)
{
    int offset = BattleSystem_GetBackgroundTimeOffset(battleSys);

    if (offset <= 0) {
        int hour = BattleSystem_GetFieldHour(battleSys);
        if (hour >= 4 && hour < 10) {
            return SIM_BATTLE3D_TOD_MORNING;
        }
        return SIM_BATTLE3D_TOD_DAY;
    }
    if (offset == 1) {
        return SIM_BATTLE3D_TOD_EVENING;
    }
    return SIM_BATTLE3D_TOD_NIGHT;
}

static int BdspWeather(BattleSystem *battleSys)
{
    BattleContext *battleCtx = BattleSystem_GetBattleContext(battleSys);
    int fieldWeather;

    if (battleCtx != NULL) {
        u32 cond = battleCtx->fieldConditionsMask;
        if (cond & FIELD_CONDITION_RAINING) {
            return SIM_BATTLE3D_WEATHER_RAIN;
        }
        if (cond & FIELD_CONDITION_SUNNY) {
            return SIM_BATTLE3D_WEATHER_SUN;
        }
        if (cond & FIELD_CONDITION_HAILING) {
            return SIM_BATTLE3D_WEATHER_HAIL;
        }
        if (cond & FIELD_CONDITION_SANDSTORM) {
            return SIM_BATTLE3D_WEATHER_SAND;
        }
        if (cond & FIELD_CONDITION_DEEP_FOG) {
            return SIM_BATTLE3D_WEATHER_FOG;
        }
    }

    fieldWeather = BattleSystem_GetFieldWeather(battleSys);
    switch (fieldWeather) {
    case OVERWORLD_WEATHER_RAINING:
    case OVERWORLD_WEATHER_HEAVY_RAIN:
    case OVERWORLD_WEATHER_THUNDERSTORM:
        return SIM_BATTLE3D_WEATHER_RAIN;
    case OVERWORLD_WEATHER_HARSH_SUN:
        return SIM_BATTLE3D_WEATHER_SUN;
    case OVERWORLD_WEATHER_SNOWING:
    case OVERWORLD_WEATHER_HEAVY_SNOW:
    case OVERWORLD_WEATHER_BLIZZARD:
    case OVERWORLD_WEATHER_HAILING:
        return SIM_BATTLE3D_WEATHER_HAIL;
    case OVERWORLD_WEATHER_SANDSTORM:
        return SIM_BATTLE3D_WEATHER_SAND;
    case OVERWORLD_WEATHER_FOG:
    case OVERWORLD_WEATHER_DEEP_FOG:
    case OVERWORLD_WEATHER_RIFT_MIST:
        return SIM_BATTLE3D_WEATHER_FOG;
    default:
        return SIM_BATTLE3D_WEATHER_CLEAR;
    }
}

static void SubmitBdspFrame(void)
{
    BattleSystem *battleSys = sBattleStage.battleSys;
    StageArena *arena = sBattleStage.arena;
    SIM_Battle3DFrame frame;
    float alpha;
    float stageHide = 0.0f;
    float timeSec;
    float yawDeg = 0.0f;
    float pitchDeg = 0.0f;
    float distScale = 1.0f;
    float fovScale = 1.0f;
    float shakeX = 0.0f;
    float shakeY = 0.0f;
    int isIdle = 1;
    int br;
    float baseEye[3] = { -3.6f, 2.35f, 8.4f };
    float baseTarget[3] = { 0.5f, 1.35f, -1.8f };
    float baseFov = 36.0f;
    BOOL heightSizing = BattleStageSprites_IsHeightSizingEnabled();
    float off[3];
    float target[3];
    float eye[3];
    float yawRad, pitchRad, cosY, sinY, cosP, sinP;
    PokemonSpriteManager *monSpriteMan;
    int maxBattlers;
    int i;

    if (battleSys == NULL || arena == NULL) {
        SIM_Battle3D_Reset();
        return;
    }

    alpha = (float)sBattleStage.fadePos / (float)STAGE_FADE_STEPS;
    if (alpha > 1.0f) {
        alpha = 1.0f;
    }
    if (Gen5KeepsBattlers()) {
        // Only the arena fades (Gen5KeepsBattlers)
        stageHide = 1.0f - (alpha > 0.0f ? alpha : 0.0f);
        alpha = 1.0f;
    }
    if (alpha <= 0.0f) {
        SIM_Battle3D_Reset();
        return;
    }

    memset(&frame, 0, sizeof(frame));
    timeSec = (float)arena->frame / 60.0f;
    arena->frame++;

    br = sBattleStage.brightness;
    if (sBattleStage.lightningBrightness > 0 && sBattleStage.lightningBrightness > br) {
        br = sBattleStage.lightningBrightness;
    }

    frame.active = 1;
    frame.moveAnimActive = sBattleStage.inMoveAnim ? 1 : 0;
    frame.biome = IsDistortionWorldMap(BattleSystem_GetMapHeaderID(battleSys))
        ? SIM_BATTLE3D_BIOME_DISTORTION
        : SIM_Battle3D_BiomeFromBackground((int)BattleSystem_GetBackground(battleSys));
    frame.timeOfDay = BdspTimeOfDay(battleSys);
    frame.weather = BdspWeather(battleSys);
    frame.alpha = alpha;
    frame.stageHide = stageHide;
    frame.timeSec = timeSec;
    frame.brightness = (float)br / 16.0f;

    if (heightSizing) {
        baseEye[0] = -3.6f;
        baseEye[1] = 2.55f;
        baseEye[2] = 8.8f;
        baseTarget[0] = 0.6f;
        baseTarget[1] = 1.45f;
        baseTarget[2] = -2.0f;
        baseFov = 38.0f;
    }

    BattleStageCamera_GetBdspDeltas(&yawDeg, &pitchDeg, &distScale, &fovScale, &shakeX, &shakeY, &isIdle);

    // Subtle, alive BDSP over-the-shoulder camera sway combined with
    // BattleStageCamera intro/idle/cinematic/shake deltas.
    target[0] = baseTarget[0];
    target[1] = baseTarget[1];
    target[2] = baseTarget[2];

    if (isIdle) {
        yawDeg = yawDeg * 0.55f + 1.5f * sinf(timeSec * 0.42f);
        pitchDeg = pitchDeg * 0.55f + 0.4f * sinf(timeSec * 0.65f);
        target[0] += 0.12f * sinf(timeSec * 0.35f);
        target[1] += 0.04f * cosf(timeSec * 0.52f);
    } else {
        yawDeg *= 0.65f;
        pitchDeg *= 0.65f;
    }

    if (distScale < 0.65f) {
        distScale = 0.65f;
    } else if (distScale > 1.25f) {
        distScale = 1.25f;
    }

    off[0] = baseEye[0] - baseTarget[0];
    off[1] = baseEye[1] - baseTarget[1];
    off[2] = baseEye[2] - baseTarget[2];

    // Pitch around camera-right (same convention as BattleStageCamera PoseCamera)
    pitchRad = pitchDeg * 0.0174532925f;
    if (pitchRad != 0.0f) {
        float rx = off[2];
        float rz = -off[0];
        float rlen = sqrtf(rx * rx + rz * rz);
        if (rlen > 0.0001f) {
            float lx, ly, lz;
            rx /= rlen;
            rz /= rlen;
            // lift = cross(off, right) where right = (rx, 0, rz)
            lx = off[1] * rz;
            ly = off[2] * rx - off[0] * rz;
            lz = -off[1] * rx;
            cosP = cosf(pitchRad);
            sinP = sinf(pitchRad);
            off[0] = off[0] * cosP + lx * sinP;
            off[1] = off[1] * cosP + ly * sinP;
            off[2] = off[2] * cosP + lz * sinP;
        }
    }

    // Yaw around world +Y
    yawRad = yawDeg * 0.0174532925f;
    if (yawRad != 0.0f) {
        float ox = off[0];
        cosY = cosf(yawRad);
        sinY = sinf(yawRad);
        off[0] = ox * cosY + off[2] * sinY;
        off[2] = off[2] * cosY - ox * sinY;
    }

    off[0] *= distScale;
    off[1] *= distScale;
    off[2] *= distScale;

    eye[0] = target[0] + off[0];
    eye[1] = target[1] + off[1];
    eye[2] = target[2] + off[2];

    if (shakeX != 0.0f || shakeY != 0.0f) {
        float rx = off[2];
        float rz = -off[0];
        float rlen = sqrtf(rx * rx + rz * rz);
        float sx = shakeX * 0.045f;
        float sy = shakeY * 0.045f;
        if (rlen > 0.0001f) {
            rx /= rlen;
            rz /= rlen;
            eye[0] += rx * sx;
            eye[2] += rz * sx;
            target[0] += rx * sx;
            target[2] += rz * sx;
        }
        eye[1] += sy;
        target[1] += sy;
    }

    if (eye[1] < 0.85f) {
        eye[1] = 0.85f;
    }

    frame.camEye[0] = eye[0];
    frame.camEye[1] = eye[1];
    frame.camEye[2] = eye[2];
    frame.camTarget[0] = target[0];
    frame.camTarget[1] = target[1];
    frame.camTarget[2] = target[2];

    frame.camFovDeg = baseFov * fovScale;
    if (frame.camFovDeg < 18.0f) {
        frame.camFovDeg = 18.0f;
    } else if (frame.camFovDeg > 56.0f) {
        frame.camFovDeg = 56.0f;
    }
    // The display aspect (the Scene3D target is stretched to it): 16:9 in the wide layout
#ifdef SDK_PORT
    frame.camAspect = (float)SIM_Wide_AspectRatio() / (float)FX32_ONE;
#else
    frame.camAspect = 4.0f / 3.0f;
#endif

    monSpriteMan = BattleSystem_GetPokemonSpriteManager(battleSys);
    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > SIM_BATTLE3D_MAX_BATTLERS) {
        maxBattlers = SIM_BATTLE3D_MAX_BATTLERS;
    }

    for (i = 0; i < maxBattlers; i++) {
        int btype = BattleSystem_GetBattlerType(battleSys, i);
        SIM_Battle3DBattler *dst = &frame.battlers[i];
        float wx = 0.0f;
        float wz = 0.0f;
        float radius = 0.9f;
        int isPlayer = 0;
        int homeX = 128;

        switch (btype) {
        case BATTLER_TYPE_SOLO_PLAYER:
            wx = -2.95f;
            wz = 1.35f;
            radius = 1.25f;
            isPlayer = 1;
            homeX = 64;
            break;
        case BATTLER_TYPE_SOLO_ENEMY:
            wx = 6.95f;
            wz = -7.80f;
            radius = 1.45f;
            isPlayer = 0;
            homeX = 192;
            break;
        case BATTLER_TYPE_PLAYER_SIDE_SLOT_1:
            wx = -3.35f;
            wz = 0.70f;
            radius = 1.15f;
            isPlayer = 1;
            homeX = 40;
            break;
        case BATTLER_TYPE_PLAYER_SIDE_SLOT_2:
            wx = -2.25f;
            wz = 1.90f;
            radius = 1.15f;
            isPlayer = 1;
            homeX = 80;
            break;
        case BATTLER_TYPE_ENEMY_SIDE_SLOT_1:
            wx = 9.90f;
            wz = -7.75f;
            radius = 1.35f;
            isPlayer = 0;
            homeX = 216;
            break;
        case BATTLER_TYPE_ENEMY_SIDE_SLOT_2:
            wx = 7.75f;
            wz = -11.35f;
            radius = 1.35f;
            isPlayer = 0;
            homeX = 176;
            break;
        default:
            continue;
        }

        dst->isPlayer = isPlayer;
        dst->worldX = wx;
        dst->worldY = 0.0f;
        dst->worldZ = wz;
        dst->shadowRadius = radius;
        dst->alpha = 0.0f;
        dst->visible = 0;

        if (monSpriteMan != NULL && i < MAX_MON_SPRITES) {
            const PokemonSprite *spr = &monSpriteMan->sprites[i];
            const PokemonSpriteTransforms *tr = &spr->transforms;
            // Gen 5: the hit flicker's hidden frames stay drawn (as a black blink, battle.gif f699)
            BOOL blinkHidden = (SIM_Battle3D_Gen5Enabled() && spr->active && tr->hide && !tr->hide2 && tr->alpha > 0
                                   && i < SIM_BATTLE3D_MAX_BATTLERS && BattleGen5Cam_IsHitBlinking(i))
                ? TRUE
                : FALSE;
            if (i < SIM_BATTLE3D_MAX_BATTLERS) {
                BattleGen5Cam_SetBlinkHidden(i, blinkHidden);
            }
            // Gen 5: the legacy sprite's move-animation offset from its resting place moves the
            // billboard (BattleGen5Cam_SetLegacyOffset, singles)
            if (SIM_Battle3D_Gen5Enabled() && i < SIM_BATTLE3D_MAX_BATTLERS) {
                if ((btype == BATTLER_TYPE_SOLO_PLAYER || btype == BATTLER_TYPE_SOLO_ENEMY) && spr->active) {
                    // Where the sprite rests (battle_display.c: the encounter X, Y + species offset)
                    const PokemonSpriteData *psd = BattleSystem_GetPokemonSpriteData(battleSys);
                    int restX = ov12_022384CC(btype, 0);
                    int restY = ov12_022384CC(btype, 1) + ((psd != NULL) ? psd[i].yOffset : 0);

                    BattleGen5Cam_SetLegacyOffset(i, (tr->xCenter + tr->xOffset) - restX, (tr->yCenter + tr->yOffset) - restY);
                } else {
                    BattleGen5Cam_SetLegacyOffset(i, 0, 0);
                }
            }
            // Gen 5: a battler whose BG2 picture is hidden stays on its billboard (SetGen5PictureStandIn)
            BOOL standIn = (SIM_Battle3D_Gen5Enabled() && i == sGen5PictureStandIn) ? TRUE : FALSE;
            if (spr->active && (!tr->hide || blinkHidden || standIn) && !tr->hide2 && tr->alpha > 0) {
                int dxPx = (tr->xCenter + tr->xOffset) - homeX;
                int sc = tr->scaleX < 0 ? -tr->scaleX : tr->scaleX;
                float elev = spr->shadow.height > 0 ? (float)spr->shadow.height * 0.04f : 0.0f;

                if (dxPx < -96) {
                    dxPx = -96;
                } else if (dxPx > 96) {
                    dxPx = 96;
                }

                dst->visible = 1;
                dst->worldX = wx + (float)dxPx * 0.032f;
                dst->worldY = elev;
                dst->worldZ = wz;
                dst->alpha = (float)tr->alpha / 31.0f;

                if (heightSizing) {
                    float spScale = BattleStageSprites_GetSpeciesScale(i);
                    float refBase = isPlayer ? 1.0f : 0.45f;
                    float ratio = spScale / refBase;
                    if (ratio < 0.65f) {
                        ratio = 0.65f;
                    } else if (ratio > 2.2f) {
                        ratio = 2.2f;
                    }
                    dst->shadowRadius *= ratio;
                }

                if (sc < MON_AFFINE_SCALE(1)) {
                    float sf = (float)sc / (float)MON_AFFINE_SCALE(1);
                    if (sf < 0.0f) {
                        sf = 0.0f;
                    }
                    dst->shadowRadius = radius * sf;
                }
            }
        }
    }

    if (SIM_Battle3D_Gen5Enabled()) {
        // 1. Upload live 60fps animated 128x96 Gen 5 Pokémon sprites from BattleStageStream
        //    with bounds-checked NCLR palette decoding, full-frame hash, and per-slot invalidation!
        if (monSpriteMan != NULL) {
            int bi;
            for (bi = 0; bi < maxBattlers && bi < SIM_BATTLE3D_MAX_BATTLERS; ++bi) {
                if (!frame.battlers[bi].visible) {
                    if (sGen5SlotReady[bi]) {
                        sGen5SlotReady[bi] = FALSE;
                        sGen5LastHash[bi] = 0;
                        SIM_Battle3D_SubmitGen5Sprite(bi, NULL, 0, 0, 0, 1.0f);
                    }
                    continue;
                }
                int sprIdx = bi;
                if (battleSys != NULL) {
                    BattlerData *bd = BattleSystem_GetBattlerData(battleSys, bi);
                    if (bd != NULL && bd->monSprite != NULL) {
                        int k;
                        for (k = 0; k < MAX_MON_SPRITES; ++k) {
                            if (&monSpriteMan->sprites[k] == bd->monSprite) {
                                sprIdx = k;
                                break;
                            }
                        }
                    }
                }
                const PokemonSprite *spr = &monSpriteMan->sprites[sprIdx];
                if (!spr->active || Gen5IsSubstituteDoll(spr)) {
                    if (sGen5SlotReady[bi]) {
                        sGen5SlotReady[bi] = FALSE;
                        sGen5LastHash[bi] = 0;
                        SIM_Battle3D_SubmitGen5Sprite(bi, NULL, 0, 0, 0, 1.0f);
                    }
                    continue;
                }
                if (sGen5PalNarc[bi] != spr->template.narcID || sGen5PalFile[bi] != spr->template.palette) {
                    sGen5PalFailed[bi] = FALSE;
                    if (Gen5ReadSafeNclr16(spr->template.narcID, spr->template.palette,
                                           monSpriteMan->heapID, sGen5PalCache[bi])) {
                        sGen5PalNarc[bi] = spr->template.narcID;
                        sGen5PalFile[bi] = spr->template.palette;
                    } else {
                        sGen5PalNarc[bi] = spr->template.narcID;
                        sGen5PalFile[bi] = spr->template.palette;
                        sGen5PalFailed[bi] = TRUE;
                    }
                }
                const u8 *src4 = BattleStageStream_GetFrame(sprIdx);
                if (src4 != NULL && !sGen5PalFailed[bi] && sGen5PalNarc[bi] != 0xFFFF) {
                    const u16 *pal = sGen5PalCache[bi];
                    int oTop = 0, oBot = 84, oH = STREAM_CANVAS_HEIGHT;
                    int bottomRow = 84;
                    int sScale = BattleStageStream_GetScale(sprIdx);
                    int turnOrigin = STREAM_CANVAS_WIDTH / 2;
                    int turnWidth = (int)(BattleGen5Cam_GetMegaWidth(bi) * STREAM_CANVAS_WIDTH + 0.5f);
                    BOOL turning = turnWidth > 0 && turnWidth < STREAM_CANVAS_WIDTH;
                    int reveal = BattleGen5Cam_GetMegaReveal(bi);
                    int wipeLine = -1;
                    u32 h = 2166136261u;
                    int k;
                    if (BattleStageStream_GetOpaqueBounds(sprIdx, &oTop, &oBot, &oH) && oBot > 8) {
                        bottomRow = oBot;
                    }
                    sGen5OpaqueTop[bi] = oTop;
                    sGen5OpaqueBot[bi] = bottomRow;
                    sGen5FootRow[bi] = bottomRow;
                    sGen5SpriteScale[bi] = (sScale > 0) ? ((float)sScale / 8.0f) : 1.0f;
                    if (battleSys != NULL) {
                        const PokemonSpriteData *psd = BattleSystem_GetPokemonSpriteData(battleSys);
                        BattleGen5Cam_SetSpriteRef(bi, bottomRow, (sScale > 0) ? ((float)sScale / 8.0f) : 1.0f,
                            psd != NULL ? psd[bi].yOffset : 0);
                        BattleGen5Cam_SetSpriteBounds(bi, oTop, bottomRow);
                    }
                    BattleGen5Cam_SetElevation(bi, Gen5ElevationPx(bi, spr, frame.battlers[bi].isPlayer));
                    {
                        // Black 2's sprite origin stands on the pad (gen5_anchor.py), when known
                        int au = 0, av = 0;
                        if (!BattleStageStream_GetMcssAnchor(sprIdx, &au, &av)) {
                            au = 0;
                            av = 0;
                        } else {
                            turnOrigin = au;
                        }
                        BattleGen5Cam_SetMcssAnchor(bi, au, av);
                    }
                    const u8 *fxTex4 = NULL;
                    const u16 *fxPal = NULL;
                    int fxScrollY = 0, fxAlpha = 0;
                    BOOL fxActive = BattleStage_GetGen5StatEffect(bi, &fxTex4, &fxPal, &fxScrollY, &fxAlpha);
                    for (k = 0; k < 16; ++k) { h ^= pal[k]; h *= 16777619u; }
                    h ^= (u32)bottomRow; h *= 16777619u;
                    h ^= (u32)sScale; h *= 16777619u;
                    // Re-upload on each visible change even if the idle animation
                    // is holding the same frame. Restore the ordinary hash on exit.
                    if (reveal >= -5 && reveal < 34) {
                        // Hold the rimmed silhouette until the wipe rises from
                        // the feet at burst + 25, clearing the head at +34.
                        wipeLine = reveal < 25 ? STREAM_CANVAS_HEIGHT : bottomRow - (bottomRow - oTop + 1) * (reveal - 25) / 9;
                        h ^= 0xA4100000u + (u32)wipeLine;
                        h *= 16777619u;
                    }
                    if (turning) {
                        h ^= 0xA4200000u + ((u32)turnOrigin << 8) + (u32)turnWidth;
                        h *= 16777619u;
                    }
                    if (fxActive) {
                        h ^= 0x5A7F0001u ^ (u32)fxScrollY ^ ((u32)fxAlpha << 8) ^ ((u32)fxPal[1] << 16);
                        h *= 16777619u;
                    }
                    for (k = 0; k < STREAM_CANVAS_HEIGHT * 64; ++k) { h ^= src4[k]; h *= 16777619u; }
                    if (h != sGen5LastHash[bi] || !sGen5SlotReady[bi]) {
                        int px, py;
                        for (py = 0; py < STREAM_CANVAS_HEIGHT; ++py) {
                            int fxY = (py + fxScrollY) & 63;
                            for (px = 0; px < 128; px += 2) {
                                u8 byte = src4[py * 64 + (px >> 1)];
                                int nb;
                                for (nb = 0; nb < 2; ++nb) {
                                    u8 ci = (nb == 0) ? (byte & 0xF) : (byte >> 4);
                                    int oi = (py * 128 + px + nb) * 4;
                                    if (ci == 0) {
                                        sGen5Rgba[oi] = sGen5Rgba[oi + 1] = sGen5Rgba[oi + 2] = sGen5Rgba[oi + 3] = 0;
                                    } else {
                                        u16 c15 = pal[ci];
                                        int r = (c15 & 31) * 255 / 31;
                                        int g = ((c15 >> 5) & 31) * 255 / 31;
                                        int b = ((c15 >> 10) & 31) * 255 / 31;
                                        if (fxActive && fxAlpha > 0) {
                                            int fxX = (px + nb) & 63;
                                            u8 fxCi = (fxTex4[(fxY * 64 + fxX) >> 1] >> ((fxX & 1) * 4)) & 0xF;
                                            if (fxCi != 0) {
                                                u16 f15 = fxPal[fxCi];
                                                int fr = (f15 & 31) * 255 / 31;
                                                int fg = ((f15 >> 5) & 31) * 255 / 31;
                                                int fb = ((f15 >> 10) & 31) * 255 / 31;
                                                int inv = 31 - fxAlpha;
                                                r = (r * inv + fr * fxAlpha) / 31;
                                                g = (g * inv + fg * fxAlpha) / 31;
                                                b = (b * inv + fb * fxAlpha) / 31;
                                            }
                                        }
                                        sGen5Rgba[oi + 0] = (u8)r;
                                        sGen5Rgba[oi + 1] = (u8)g;
                                        sGen5Rgba[oi + 2] = (u8)b;
                                        sGen5Rgba[oi + 3] = 255;
                                    }
                                }
                            }
                        }
                        {
                            float fScale = (sScale > 0) ? ((float)sScale / 8.0f) : 1.0f;
                            if (wipeLine >= 0) {
                                Gen5MegaReveal(wipeLine);
                            }
                            if (turning) {
                                Gen5MegaTurn(turnWidth, turnOrigin);
                            }
                            SIM_Battle3D_SubmitGen5Sprite(bi, sGen5Rgba, 128, STREAM_CANVAS_HEIGHT, bottomRow, fScale);
                        }
                        sGen5LastHash[bi] = h;
                        sGen5SlotReady[bi] = TRUE;
                    }
                } else if (sGen5SlotReady[bi]) {
                    sGen5SlotReady[bi] = FALSE;
                    sGen5LastHash[bi] = 0;
                    SIM_Battle3D_SubmitGen5Sprite(bi, NULL, 0, 0, 0, 1.0f);
                }
            }
        }

        // 2. Resolve BW2 3D arena kind using BattleSystem_GetMapHeaderID() (real map header ID!)
        frame.gen5Mode = 1;
        frame.gen5ArenaKind = 0;
        if (battleSys != NULL) {
            int mapId = BattleSystem_GetMapHeaderID(battleSys);
            int bg = (int)BattleSystem_GetBackground(battleSys);
            if (bg == BACKGROUND_DISTORTION_WORLD || IsDistortionWorldMap(mapId)) frame.gen5ArenaKind = 12;
            else if (bg == BACKGROUND_WATER) frame.gen5ArenaKind = 5;
            else if (bg == BACKGROUND_MOUNTAIN) frame.gen5ArenaKind = 8;
            else if (bg == BACKGROUND_SNOW) frame.gen5ArenaKind = 9;
            else if (bg == BACKGROUND_AARON || bg == BACKGROUND_BERTHA ||
                     bg == BACKGROUND_FLINT || bg == BACKGROUND_LUCIAN) frame.gen5ArenaKind = 11;
            else if (bg == BACKGROUND_CYNTHIA) frame.gen5ArenaKind = 24;
            else if (mapId == MAP_HEADER_OREBURGH_CITY_GYM) frame.gen5ArenaKind = 16;
            else if (mapId == MAP_HEADER_ETERNA_CITY_GYM) frame.gen5ArenaKind = 17;
            else if (mapId == MAP_HEADER_VEILSTONE_CITY_GYM) frame.gen5ArenaKind = 18;
            else if (mapId == MAP_HEADER_PASTORIA_CITY_GYM) frame.gen5ArenaKind = 19;
            else if (mapId == MAP_HEADER_HEARTHOME_CITY_GYM_ENTRANCE_ROOM || mapId == MAP_HEADER_HEARTHOME_CITY_GYM_TRAINER_ROOM_1 || mapId == MAP_HEADER_HEARTHOME_CITY_GYM_TRAINER_ROOM_2 || mapId == MAP_HEADER_HEARTHOME_CITY_GYM_LEADER_ROOM) frame.gen5ArenaKind = 20;
            else if (mapId == MAP_HEADER_CANALAVE_CITY_GYM || mapId == MAP_HEADER_VALLEY_WINDWORKS_BUILDING || mapId == MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_1F || mapId == MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_2F || mapId == MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_3F || mapId == MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_4F) frame.gen5ArenaKind = 21;
            else if (mapId == MAP_HEADER_CANALAVE_YACHT_1F || mapId == MAP_HEADER_CANALAVE_YACHT_2F || mapId == MAP_HEADER_CANALAVE_YACHT_3F) frame.gen5ArenaKind = 14;
            else if (mapId == MAP_HEADER_SNOWPOINT_CITY_GYM) frame.gen5ArenaKind = 22;
            else if (mapId == MAP_HEADER_SUNYSHORE_CITY_GYM_ROOM_1 || mapId == MAP_HEADER_SUNYSHORE_CITY_GYM_ROOM_2 || mapId == MAP_HEADER_SUNYSHORE_CITY_GYM_ROOM_3) frame.gen5ArenaKind = 23;
        }

        // 3. Drive exact pokebw2 camera, Dawn/Lucas 5-frame throw, starburst & idle camera drift!
        {
            int pGender = 0;
            int enemyTrClass = 2;
            if (battleSys != NULL) {
                TrainerInfo *ti = BattleSystem_GetTrainerInfo(battleSys, 0);
                if (ti != NULL) pGender = TrainerInfo_Gender(ti);
                const Trainer *etr = BattleSystem_GetTrainer(battleSys, 1);
                if (etr != NULL) enemyTrClass = etr->header.trainerType;
            }
            BattleGen5Cam_Update(battleSys, &frame, pGender, enemyTrClass);
            Gen5UpdateBattlerNdc(&frame);
        }

        // 4. Suppress legacy 2D trainer/ball sprites ONLY while Gen 5 actors actively replace them,
        //    restoring draw flags cleanly afterward so captures & post-battle defeated trainers work!
        if (battleSys != NULL) {
            BOOL introActive = BattleGen5Cam_IsIntroActive();
            BOOL hideEnemyTrainer = introActive, hidePlayerTrainer = introActive, hideBall = introActive;
            int ai;
            for (ai = 0; ai < SIM_BATTLE3D_MAX_ACTORS; ++ai) {
                if (!frame.actors[ai].visible) continue;
                if (frame.actors[ai].kind == SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER) hideEnemyTrainer = TRUE;
                if (frame.actors[ai].kind == SIM_BATTLE3D_ACTOR_TRAINER_DAWN || frame.actors[ai].kind == SIM_BATTLE3D_ACTOR_TRAINER_LUCAS) hidePlayerTrainer = TRUE;
                if (frame.actors[ai].kind == SIM_BATTLE3D_ACTOR_POKEBALL) hideBall = TRUE;
            }
            {
                int bi;
                for (bi = 0; bi < maxBattlers && bi < SIM_BATTLE3D_MAX_BATTLERS; ++bi) {
                    BattlerData *bd = BattleSystem_GetBattlerData(battleSys, bi);
                    BOOL isEnemy = (bd != NULL) ? ((bd->battlerType & 1) != 0) : ((bi & 1) != 0);
                    BOOL wantHideTr = isEnemy ? hideEnemyTrainer : hidePlayerTrainer;
                    ManagedSprite *trSpr = (bd != NULL) ? bd->managedSprite : NULL;
                    ManagedSprite *bSpr = (bd != NULL && bd->ballRotation != NULL) ? BallRotation_GetSprite(bd->ballRotation) : NULL;
                    if (wantHideTr && trSpr != NULL) {
                        ManagedSprite_SetDrawFlag(trSpr, FALSE);
                        sGen5HiddenTrainerSpr[bi] = trSpr;
                    } else if (sGen5HiddenTrainerSpr[bi] != NULL) {
                        if (sGen5HiddenTrainerSpr[bi] == trSpr) {
                            ManagedSprite_SetDrawFlag(trSpr, TRUE);
                        }
                        sGen5HiddenTrainerSpr[bi] = NULL;
                    }
                    if (hideBall && bSpr != NULL) {
                        ManagedSprite_SetDrawFlag(bSpr, FALSE);
                        sGen5HiddenBallSpr[bi] = bSpr;
                    } else if (sGen5HiddenBallSpr[bi] != NULL) {
                        if (sGen5HiddenBallSpr[bi] == bSpr) {
                            ManagedSprite_SetDrawFlag(bSpr, TRUE);
                        }
                        sGen5HiddenBallSpr[bi] = NULL;
                    }
                }
            }
        }

        } else {
            for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
                sGen5BattlerNdc[i].valid = FALSE;
            }
        }
    SIM_Battle3D_SubmitFrame(&frame);
}
