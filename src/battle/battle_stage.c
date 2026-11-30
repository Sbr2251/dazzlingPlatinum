#include "battle/battle_stage.h"
#include "battle/battle_bdsp_cam.h"
#include "battle/battle_gen5_cam.h"
#include "battle/battle_stage_stream.h"
#include "battle_anim/ov12_02235E94.h"
#include <stdio.h>
#include <stdlib.h>
#include "battle/battle_bdsp_seq.h"
#include "battle/battle_bdsp_trainer.h"
#include "battle/battle_bdsp_vfx.h"
#include "battle/battle_bdsp_capture.h"

#include <math.h>
#include <nitro.h>
#include <nnsys.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "config/battle_stage.h"
#include "constants/battle.h"
#include "constants/fieldmap.h"
#include "constants/graphics.h"
#include "constants/heap.h"
#include "constants/moves.h"
#include "constants/narc.h"
#include "constants/overworld_weather.h"

#include "battle/battle_context.h"
#include "battle/battle_stage_camera.h"
#include "battle/battle_stage_format.h"
#include "battle/battle_stage_sprites.h"
#include "battle/battle_system.h"
#include "battle/terrain.h"
#include "battle_anim/ov12_022380BC.h"

#include "bg_window.h"
#include "fx_arena.h"
#include "heap.h"
#include "move_table.h"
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
    BOOL any3dModelReady;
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
static void SubmitBdspFrame(void);
static void ResetBdspAnimState(void);
static void BdspDumpInit(void);
static void BdspDumpClose(void);

#define BDSP_ANIM_DT         (1.0f / 60.0f)
#define BDSP_ANIM_BLEND_DUR  0.15f
#define BDSP_ANIM_CRY_DUR    3.20f
#define BDSP_ANIM_ATTACK_DUR 2.35f
#define BDSP_ANIM_HIT_DUR    1.20f
#define BDSP_ANIM_FAINT_HOLD 1.65f

typedef struct BdspBattlerAnim {
    int species;
    int form;
    int isShiny;
    int partySlot;
    BOOL wasActive;
    BOOL wasHidden;
    BOOL wasVisible;
    BOOL hitFlickering;
    BOOL justTriggered;
    BOOL has3dCached;
    BOOL has3dModel;
    BOOL renderReady;
    BOOL hasBbox;
    float bboxMin[3];
    float bboxMax[3];
    int animState;
    float animTime;
    float animDuration; // 0.0f = looping (IDLE) or hold end frame (FAINT)
    int animNonce;
} BdspBattlerAnim;

static BattleStage sBattleStage;
static StageFog sStageFog;
static BdspBattlerAnim sBdspAnim[SIM_BATTLE3D_MAX_BATTLERS];

typedef struct BdspPendingSeqAttack {
    BOOL pending;
    int attacker;
    int defender;
    u16 move;
} BdspPendingSeqAttack;

static BdspPendingSeqAttack sBdspPendingSeqAttack;

#ifdef SDK_PORT
typedef struct BdspDumpSlot {
    int visible;
    int species;
    int form;
    int isShiny;
    int use3dModel;
    int animState;
    int animNonce;
    int postChangeFrames;
} BdspDumpSlot;

static FILE *sBdspDumpFile;
static BOOL sBdspDumpOpenedOnce;
static BdspDumpSlot sBdspDumpPrev[SIM_BATTLE3D_MAX_BATTLERS];
#endif

// Without an atmosphere LIT meshes render unlit white, as in format v1
static const BattleStageFileLighting sDefaultLighting = {
    .lightDir = { 0, -FX16_ONE + 1, 0 },
    .lightColor = GX_RGB(0, 0, 0),
    .diffuse = GX_RGB(0, 0, 0),
    .ambient = GX_RGB(0, 0, 0),
    .emission = GX_RGB(31, 31, 31),
};

void BattleStage_Init(BattleSystem *battleSys)
{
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
    SIM_Battle3D_LockBattleMode(TRUE);
    ResetBdspAnimState();
    BattleBdspTrainer_Prefetch(battleSys);
    BdspDumpInit();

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
    SIM_Battle3D_Reset();
    ResetBdspAnimState();
    BdspDumpClose();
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

void BattleStage_Draw(void)
{
    BOOL visible;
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
        if (visible && sBattleStage.fadePos > 0) {
            int alpha = STAGE_ALPHA_MAX * sBattleStage.fadePos / STAGE_FADE_STEPS;

            SubmitBdspFrame();
            DrawCurtain(alpha);
            FogOff();
            sBattleStage.compat.arenaAlpha = alpha;
        } else {
            SIM_Battle3D_Reset();
            BattleBdspSeq_Reset();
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

    UpdateFadeBlend(visible && sBattleStage.fadePos < STAGE_FADE_STEPS);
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

static u32 EffectiveSuppressed(void)
{
    u32 sup = sBattleStage.suppressed;
    // In BDSP 3D models mode, active ewNNN move sequences render their own 3D arena
    // backdrop tint (EffSpBackColSet), radial blur, and 3D VFX instead of dropping
    // back to legacy 2D DS BG3/BG2 move backdrops (e.g. Psychic, Surf, Hyper Beam).
    if (SIM_Battle3D_ModelsEnabled() && sBattleStage.inMoveAnim
        && (BattleBdspSeq_HasBackdropOverride() || sBdspPendingSeqAttack.pending)) {
        sup &= ~(BATTLE_STAGE_SUPPRESS_BG_SWITCH | BATTLE_STAGE_SUPPRESS_BG2_EFFECT);
    }
    return sup;
}

// TRUE when the arena goes at once: the debug toggle, the menu, or a reason set outside a
// move animation
static BOOL IsHiddenInstantly(void)
{
    u32 sup = EffectiveSuppressed();
    return !sBattleStage.enabled
        || (sup & STAGE_SUPPRESS_INSTANT) != 0
        || (sup != 0 && !sBattleStage.inMoveAnim && !sBattleStage.fadingOut);
}

BOOL BattleStage_IsVisible(void)
{
    if (sBattleStage.battleSys == NULL || sBattleStage.arena == NULL || IsHiddenInstantly()) {
        return FALSE;
    }

    // Still drawn while it fades out; back at once after an instant hide
    return sBattleStage.fadePos > 0 || (EffectiveSuppressed() == 0 && sBattleStage.instantHidden);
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
    } else if (EffectiveSuppressed() != 0) {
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


static u8 sGen5Rgba[128 * 96 * 4];
static u32 sGen5LastHash[SIM_BATTLE3D_MAX_BATTLERS];
static u16 sGen5PalCache[SIM_BATTLE3D_MAX_BATTLERS][16];
static u16 sGen5PalNarc[SIM_BATTLE3D_MAX_BATTLERS] = { 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF };
static u16 sGen5PalFile[SIM_BATTLE3D_MAX_BATTLERS] = { 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF };
static BOOL sGen5PalFailed[SIM_BATTLE3D_MAX_BATTLERS];
static BOOL sGen5SlotReady[SIM_BATTLE3D_MAX_BATTLERS];
static ManagedSprite *sGen5HiddenTrainerSpr[SIM_BATTLE3D_MAX_BATTLERS];
static ManagedSprite *sGen5HiddenBallSpr[SIM_BATTLE3D_MAX_BATTLERS];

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
        SIM_Battle3D_SubmitGen5Sprite(i, NULL, 0, 0, 0, 1.0f);
    }
}

static void ResetBdspAnimState(void)
{
    int i;
    memset(sBdspAnim, 0, sizeof(sBdspAnim));
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
        sBdspAnim[i].partySlot = -1;
    }
    BattleBdspCam_Reset();
    BattleGen5Cam_Reset();
    Gen5ResetCaches();
    BattleBdspSeq_Reset();
    BattleBdspTrainer_Reset();
    BattleBdspVfx_Reset();
    BattleBdspCapture_Reset();
    memset(&sBdspPendingSeqAttack, 0, sizeof(sBdspPendingSeqAttack));
}

static void SetBdspAnim(int battler, int animState, float duration)
{
    BdspBattlerAnim *st;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }

    st = &sBdspAnim[battler];
    st->animState = animState;
    st->animTime = 0.0f;
    st->animDuration = duration;
    st->animNonce++;
    st->justTriggered = TRUE;
}

void BattleStage_NotifyBdspCry(int battler)
{
    BdspBattlerAnim *st;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }

    st = &sBdspAnim[battler];
    if (st->animState == SIM_BATTLE3D_ANIM_FAINT) {
        return;
    }
    if (st->animState == SIM_BATTLE3D_ANIM_CRY) {
        return;
    }

    SetBdspAnim(battler, SIM_BATTLE3D_ANIM_CRY, BDSP_ANIM_CRY_DUR);
}

void BattleStage_NotifyBdspAttack(int attacker, int defender, u16 move)
{
    u32 moveClass;
    int state;

    if (attacker < 0 || attacker >= SIM_BATTLE3D_MAX_BATTLERS || move == MOVE_NONE) {
        return;
    }
    if (sBdspAnim[attacker].animState == SIM_BATTLE3D_ANIM_FAINT) {
        return;
    }

    moveClass = MoveTable_LoadParam(move, MOVEATTRIBUTE_CLASS);
    state = (moveClass == CLASS_PHYSICAL) ? SIM_BATTLE3D_ANIM_ATTACK_PHYS : SIM_BATTLE3D_ANIM_ATTACK_SPEC;
    SetBdspAnim(attacker, state, BDSP_ANIM_ATTACK_DUR);
    BattleBdspCam_NotifyAttack(attacker, defender, move);
    BattleGen5Cam_NotifyAttack(attacker, defender, move);
    BattleBdspVfx_NotifyAttack(attacker, defender, move);
    sBdspPendingSeqAttack.pending = TRUE;
    sBdspPendingSeqAttack.attacker = attacker;
    sBdspPendingSeqAttack.defender = defender;
    sBdspPendingSeqAttack.move = move;
}

void BattleStage_NotifyBdspHit(int battler)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }
    if (sBdspAnim[battler].animState == SIM_BATTLE3D_ANIM_FAINT) {
        return;
    }

    sBdspAnim[battler].hitFlickering = TRUE;
    SetBdspAnim(battler, SIM_BATTLE3D_ANIM_HIT, BDSP_ANIM_HIT_DUR);
    BattleBdspSeq_NotifyHit(battler);
    BattleBdspCam_NotifyHit(battler);
    BattleGen5Cam_NotifyHit(battler);
    BattleBdspVfx_NotifyHit(battler);
}

void BattleStage_NotifyBdspHitEnd(int battler)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }

    sBdspAnim[battler].hitFlickering = FALSE;
}

void BattleStage_NotifyBdspFaint(int battler)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }

    sBdspAnim[battler].hitFlickering = FALSE;
    SetBdspAnim(battler, SIM_BATTLE3D_ANIM_FAINT, 0.0f);
    BattleBdspSeq_NotifyFaint(battler);
    BattleBdspCam_NotifyFaint(battler);
    BattleGen5Cam_NotifyFaint(battler);
}

static BOOL BdspIsSubstituteDoll(const PokemonSprite *spr)
{
    return spr != NULL && spr->active
        && spr->template.narcID == NARC_INDEX_POKETOOL__POKEGRA__PL_OTHERPOKE
        && (spr->template.character == SUBSTITUTE_BACK_NCGR || spr->template.character == SUBSTITUTE_FRONT_NCGR);
}

static float BdspNormalizeModelScaleFromBBox(const float bmin[3], const float bmax[3], BOOL isSolo, float baseScale)
{
    float h = bmax[1] - bmin[1];
    float rx = (bmax[0] - bmin[0]) * 0.5f;
    float rz = (bmax[2] - bmin[2]) * 0.5f;
    float r = (rx > rz) ? rx : rz;
    float minH = isSolo ? 0.65f : 0.55f;
    float maxH = isSolo ? 2.45f : 1.95f;
    float maxR = isSolo ? 2.05f : 1.55f;
    float scale = baseScale;

    if (h > 0.01f) {
        float effH = h * scale;
        if (effH < minH) {
            scale = minH / h;
        } else if (effH > maxH) {
            scale = maxH / h;
        }
    }
    if (r > 0.01f && (r * scale) > maxR) {
        scale = maxR / r;
    }
    if (scale < 0.15f) {
        scale = 0.15f;
    } else if (scale > 3.5f) {
        scale = 3.5f;
    }
    return scale;
}

BOOL BattleStage_Any3DModelReady(void)
{
    return (SIM_Battle3D_ModelsEnabled() && BattleStage_IsVisible() && sBattleStage.any3dModelReady) ? TRUE : FALSE;
}

BOOL BattleStage_IsBattler3DModel(BattleSystem *battleSys, int battler)
{
    BattleContext *ctx;
    PokemonSpriteManager *monSpriteMan;
    BdspBattlerAnim *anim;
    int species, form, isShiny;

    if (battleSys == NULL || battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return FALSE;
    }
    if (SIM_Battle3D_Gen5Enabled()) {
        monSpriteMan = BattleSystem_GetPokemonSpriteManager(battleSys);
        if (monSpriteMan != NULL && battler < MAX_MON_SPRITES && BdspIsSubstituteDoll(&monSpriteMan->sprites[battler])) {
            return FALSE;
        }
        return sGen5SlotReady[battler];
    }
    if (!SIM_Battle3D_ModelsEnabled()) {
        return FALSE;
    }
    monSpriteMan = BattleSystem_GetPokemonSpriteManager(battleSys);
    if (monSpriteMan != NULL && battler < MAX_MON_SPRITES
        && BdspIsSubstituteDoll(&monSpriteMan->sprites[battler])) {
        return FALSE;
    }
    ctx = BattleSystem_GetBattleContext(battleSys);
    if (ctx == NULL) {
        return FALSE;
    }
    species = ctx->battleMons[battler].species;
    form = ctx->battleMons[battler].formNum;
    isShiny = ctx->battleMons[battler].isShiny;
    if (species <= 0) {
        return FALSE;
    }

    // Opus P10 / B3: Use cached per-slot probe while triggering async load via
    // HasModelLoaded and gating 2D sprite hiding strictly on IsModelRenderReady.
    anim = &sBdspAnim[battler];
    if (anim->has3dCached && anim->species == species && anim->form == form && anim->isShiny == isShiny) {
        if (!anim->has3dModel) {
            return FALSE;
        }
        // Codex P1-1: always revalidate O(1) GPU residency so an evicted or failed reload never hides the 2D sprite.
        anim->renderReady = SIM_Battle3D_IsModelRenderReady(species, form, isShiny);
        return anim->renderReady;
    }

    if (!SIM_Battle3D_HasModelLoaded(species, form, isShiny)) {
        return FALSE;
    }
    return SIM_Battle3D_IsModelRenderReady(species, form, isShiny);
}

static const char *BdspAnimStateName(int state)
{
    switch (state) {
    case SIM_BATTLE3D_ANIM_IDLE:
        return "IDLE";
    case SIM_BATTLE3D_ANIM_ATTACK_PHYS:
        return "ATTACK_PHYS";
    case SIM_BATTLE3D_ANIM_ATTACK_SPEC:
        return "ATTACK_SPEC";
    case SIM_BATTLE3D_ANIM_HIT:
        return "HIT";
    case SIM_BATTLE3D_ANIM_FAINT:
        return "FAINT";
    case SIM_BATTLE3D_ANIM_CRY:
        return "CRY";
    default:
        return "UNKNOWN";
    }
}

static void BdspDumpInit(void)
{
#ifdef SDK_PORT
    const char *path = getenv("SIM_BATTLE3D_DUMP");
    int i;

    if (sBdspDumpFile != NULL) {
        fclose(sBdspDumpFile);
        sBdspDumpFile = NULL;
    }

    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
        sBdspDumpPrev[i].visible = -1;
        sBdspDumpPrev[i].species = -1;
        sBdspDumpPrev[i].form = -1;
        sBdspDumpPrev[i].isShiny = -1;
        sBdspDumpPrev[i].use3dModel = -1;
        sBdspDumpPrev[i].animState = -1;
        sBdspDumpPrev[i].animNonce = -1;
        sBdspDumpPrev[i].postChangeFrames = 0;
    }

    if (path != NULL && path[0] != '\0') {
        sBdspDumpFile = fopen(path, sBdspDumpOpenedOnce ? "a" : "w");
        if (sBdspDumpFile != NULL) {
            sBdspDumpOpenedOnce = TRUE;
            fprintf(sBdspDumpFile, "# battle_init\n");
            fflush(sBdspDumpFile);
        }
    }
#endif
}

static void BdspDumpClose(void)
{
#ifdef SDK_PORT
    if (sBdspDumpFile != NULL) {
        fprintf(sBdspDumpFile, "# battle_free\n");
        fclose(sBdspDumpFile);
        sBdspDumpFile = NULL;
    }
#endif
}

static void BdspDumpFrame(u32 frameNum, const SIM_Battle3DFrame *frame, BattleSystem *battleSys, int maxBattlers)
{
#ifdef SDK_PORT
    int i;

    if (sBdspDumpFile == NULL || frame == NULL) {
        return;
    }

    for (i = 0; i < maxBattlers && i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
        const SIM_Battle3DBattler *b = &frame->battlers[i];
        BdspDumpSlot *prev = &sBdspDumpPrev[i];
        BOOL changed = (prev->visible != b->visible
            || prev->species != b->species
            || prev->form != b->form
            || prev->isShiny != b->isShiny
            || prev->use3dModel != b->use3dModel
            || prev->animState != b->animState
            || prev->animNonce != b->animNonce);

        if (changed || prev->postChangeFrames > 0) {
            int btype = BattleSystem_GetBattlerType(battleSys, i);
            fprintf(sBdspDumpFile,
                "frame=%u time=%.4f biome=%d slot=%d btype=%d vis=%d species=%d form=%d shiny=%d use3d=%d pos=(%.2f,%.2f,%.2f) yaw=%.1f scale=%.2f anim=%s(%d) animTime=%.4f nonce=%d\n",
                (unsigned)frameNum,
                frame->timeSec,
                frame->biome,
                i,
                btype,
                b->visible,
                b->species,
                b->form,
                b->isShiny,
                b->use3dModel,
                b->worldX,
                b->worldY,
                b->worldZ,
                b->yawDeg,
                b->modelScale,
                BdspAnimStateName(b->animState),
                b->animState,
                b->animTime,
                b->animNonce);
            fflush(sBdspDumpFile);

            if (changed) {
                prev->visible = b->visible;
                prev->species = b->species;
                prev->form = b->form;
                prev->isShiny = b->isShiny;
                prev->use3dModel = b->use3dModel;
                prev->animState = b->animState;
                prev->animNonce = b->animNonce;
                prev->postChangeFrames = b->visible ? 1 : 0;
            } else {
                prev->postChangeFrames--;
            }
        }
    }
#else
    (void)frameNum;
    (void)frame;
    (void)battleSys;
    (void)maxBattlers;
#endif
}

static int ResolveBdspArenaId(BattleSystem *battleSys)
{
    enum BattleBackground bg;
    enum BattleTerrain terrain;
    int mapHeader;

#ifdef SDK_PORT
    static int sForceInit = 0;
    static int sForceArenaId = 0;
    if (!sForceInit) {
        const char *env = getenv("SIM_BDSP_FORCE_ARENA_ID");
        if (env != NULL && env[0] != '\0') {
            char *endp = NULL;
            long forced = strtol(env, &endp, 10);
            if (endp != env && endp != NULL && *endp == '\0' && forced > 0 && forced <= 999) {
                sForceArenaId = (int)forced;
            }
        }
        sForceInit = 1;
    }
    if (sForceArenaId > 0) {
        return sForceArenaId;
    }
#endif

    if (battleSys == NULL) {
        return 0;
    }

    bg = BattleSystem_GetBackground(battleSys);
    terrain = BattleSystem_GetTerrain(battleSys);
    mapHeader = BattleSystem_GetMapHeaderID(battleSys);

    switch (bg) {
    case BACKGROUND_AARON:
        return 38;
    case BACKGROUND_BERTHA:
        return 39;
    case BACKGROUND_FLINT:
        return 40;
    case BACKGROUND_LUCIAN:
        return 41;
    case BACKGROUND_CYNTHIA:
        return 42;
    case BACKGROUND_DISTORTION_WORLD:
        return 36;
    case BACKGROUND_BATTLE_TOWER:
        return 43;
    case BACKGROUND_BATTLE_FACTORY:
    case BACKGROUND_BATTLE_ARCADE:
    case BACKGROUND_BATTLE_CASTLE:
    case BACKGROUND_BATTLE_HALL:
        return 46;
    default:
        break;
    }

    switch (mapHeader) {
    // Keep Eterna Forest on canonical forest.glb (g005) for 3D vertical slice parity
    case MAP_HEADER_ETERNA_FOREST:
        return 0;

    // All 8 Sinnoh Gyms (g024..g031)
    case MAP_HEADER_OREBURGH_CITY_GYM:
        return 24;
    case MAP_HEADER_ETERNA_CITY_GYM:
    case MAP_HEADER_ETERNA_CITY_DP_GYM:
        return 25;
    case MAP_HEADER_VEILSTONE_CITY_GYM:
        return 26;
    case MAP_HEADER_PASTORIA_CITY_GYM:
        return 27;
    case MAP_HEADER_HEARTHOME_CITY_GYM_ENTRANCE_ROOM:
    case MAP_HEADER_HEARTHOME_CITY_GYM_TRAINER_ROOM_1:
    case MAP_HEADER_HEARTHOME_CITY_GYM_TRAINER_ROOM_2:
    case MAP_HEADER_HEARTHOME_CITY_GYM_LEADER_ROOM:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_TRAINER_ROOM_1:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_ELEVATOR_ROOM_1:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_TRAINER_ROOM_2:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_ELEVATOR_ROOM_2:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_TRAINER_ROOM_3:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_TRAINER_ROOM_4:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_TRAINER_ROOM_5:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_TRAINER_ROOM_6:
    case MAP_HEADER_HEARTHOME_CITY_DP_GYM_LEADER_ROOM:
        return 28;
    case MAP_HEADER_CANALAVE_CITY_GYM:
        return 29;
    case MAP_HEADER_SNOWPOINT_CITY_GYM:
        return 30;
    case MAP_HEADER_SUNYSHORE_CITY_GYM_ROOM_1:
    case MAP_HEADER_SUNYSHORE_CITY_GYM_ROOM_2:
    case MAP_HEADER_SUNYSHORE_CITY_GYM_ROOM_3:
        return 31;

    // All 4 Elite Four Chambers + Champion Cynthia (g038..g042)
    case MAP_HEADER_POKEMON_LEAGUE_AARON_ROOM:
        return 38;
    case MAP_HEADER_POKEMON_LEAGUE_BERTHA_ROOM:
        return 39;
    case MAP_HEADER_POKEMON_LEAGUE_FLINT_ROOM:
        return 40;
    case MAP_HEADER_POKEMON_LEAGUE_LUCIAN_ROOM:
        return 41;
    case MAP_HEADER_POKEMON_LEAGUE_CHAMPION_ROOM:
        return 42;

    // Spear Pillar (g037 Summit, g069 Distorted) & Distortion World / Hall of Origin (g036)
    case MAP_HEADER_SPEAR_PILLAR:
        return 37;
    case MAP_HEADER_SPEAR_PILLAR_DISTORTED:
    case MAP_HEADER_SPEAR_PILLAR_DIALGA:
    case MAP_HEADER_SPEAR_PILLAR_PALKIA:
        return 69;
    case MAP_HEADER_HALL_OF_ORIGIN:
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
    case MAP_HEADER_DW_ROUTE_214:
    case MAP_HEADER_DW_ROUTE_213:
    case MAP_HEADER_DW_LOST_TOWER:
        return 36;

    // Battle Tower (g043) & Battle Frontier / Colosseum (g046)
    case MAP_HEADER_BATTLE_TOWER:
    case MAP_HEADER_BATTLE_TOWER_ELEVATOR:
    case MAP_HEADER_BATTLE_TOWER_CORRIDOR:
    case MAP_HEADER_BATTLE_TOWER_CORRIDOR_MULTI:
    case MAP_HEADER_BATTLE_TOWER_BATTLE_ROOM:
    case MAP_HEADER_BATTLE_TOWER_MULTI_BATTLE_ROOM:
    case MAP_HEADER_BATTLE_TOWER_BATTLE_SALON:
        return 43;
    case MAP_HEADER_BATTLE_FRONTIER:
    case MAP_HEADER_BATTLE_FACTORY:
    case MAP_HEADER_BATTLE_HALL:
    case MAP_HEADER_BATTLE_CASTLE:
    case MAP_HEADER_BATTLE_ARCADE:
    case MAP_HEADER_COMMUNICATION_CLUB_COLOSSEUM_2P:
    case MAP_HEADER_COMMUNICATION_CLUB_COLOSSEUM_4P:
    case MAP_HEADER_UNION_ROOM:
    case MAP_HEADER_BATTLEGROUND:
        return 46;

    // Team Galactic HQ Boss Rooms (g032) & Galactic Buildings / Labs (g016)
    case MAP_HEADER_GALACTIC_HQ_CONTROL_ROOM:
    case MAP_HEADER_GALACTIC_HQ_LABORATORY:
    case MAP_HEADER_GALACTIC_HQ_HALL:
        return 32;
    case MAP_HEADER_GALACTIC_HQ_1F:
    case MAP_HEADER_GALACTIC_HQ_2F:
    case MAP_HEADER_GALACTIC_HQ_3F:
    case MAP_HEADER_GALACTIC_HQ_4F:
    case MAP_HEADER_GALACTIC_HQ_B1F:
    case MAP_HEADER_GALACTIC_HQ_B2F:
    case MAP_HEADER_VEILSTONE_CITY_GALACTIC_WAREHOUSE:
    case MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_1F:
    case MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_2F:
    case MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_3F:
    case MAP_HEADER_TEAM_GALACTIC_ETERNA_BUILDING_4F:
        return 16;

    // Great Marsh & Pastoria Swamp (g020 = BDSP Swamp/Marsh)
    case MAP_HEADER_PASTORIA_CITY_DP_GREAT_MARSH:
    case MAP_HEADER_GREAT_MARSH_1:
    case MAP_HEADER_GREAT_MARSH_2:
    case MAP_HEADER_GREAT_MARSH_3:
    case MAP_HEADER_GREAT_MARSH_4:
    case MAP_HEADER_GREAT_MARSH_5:
    case MAP_HEADER_GREAT_MARSH_6:
    case MAP_HEADER_ROUTE_212_SOUTH:
        return (terrain == TERRAIN_WATER) ? 9 : 20;

    // Floaroma Flower Meadow & Gardens (g004)
    case MAP_HEADER_FLOAROMA_MEADOW:
    case MAP_HEADER_FLOAROMA_TOWN:
    case MAP_HEADER_FLOWER_PARADISE:
    case MAP_HEADER_TROPHY_GARDEN:
    case MAP_HEADER_AMITY_SQUARE:
        return 4;

    // Factory / Industrial (g002)
    case MAP_HEADER_VALLEY_WINDWORKS_BUILDING:
    case MAP_HEADER_FUEGO_IRONWORKS_BUILDING:
        return 2;

    // Old Chateau & Rotom's Room (g021)
    case MAP_HEADER_OLD_CHATEAU:
    case MAP_HEADER_OLD_CHATEAU_DINING_AREA:
    case MAP_HEADER_OLD_CHATEAU_SIDE_ROOMS:
    case MAP_HEADER_OLD_CHATEAU_CORRIDOR:
    case MAP_HEADER_OLD_CHATEAU_BACK_WEST_ROOM:
    case MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_WEST_ROOM:
    case MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_ROOM:
    case MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_EAST_ROOM:
    case MAP_HEADER_OLD_CHATEAU_BACK_EAST_ROOM:
    case MAP_HEADER_ROTOMS_ROOM:
        return 21;

    // Lost Tower (g022)
    case MAP_HEADER_ROUTE_209_LOST_TOWER_1F:
    case MAP_HEADER_ROUTE_209_LOST_TOWER_2F:
    case MAP_HEADER_ROUTE_209_LOST_TOWER_3F:
    case MAP_HEADER_ROUTE_209_LOST_TOWER_4F:
    case MAP_HEADER_ROUTE_209_LOST_TOWER_5F:
        return 22;

    // Snowpoint Temple (g018) & Iceberg Ruins (g055)
    case MAP_HEADER_SNOWPOINT_TEMPLE_1F:
    case MAP_HEADER_SNOWPOINT_TEMPLE_B1F:
    case MAP_HEADER_SNOWPOINT_TEMPLE_B2F:
    case MAP_HEADER_SNOWPOINT_TEMPLE_B3F:
    case MAP_HEADER_SNOWPOINT_TEMPLE_B4F:
    case MAP_HEADER_SNOWPOINT_TEMPLE_B5F:
        return 18;
    case MAP_HEADER_MT_CORONET_ICEBERG_RUINS:
    case MAP_HEADER_ICEBERG_RUINS:
        return 55;

    // Lake Guardians Caverns (g012 Verity, g013 Valor, g014 Acuity)
    case MAP_HEADER_VERITY_CAVERN:
        return 12;
    case MAP_HEADER_VALOR_CAVERN:
        return 13;
    case MAP_HEADER_ACUITY_CAVERN:
        return 14;

    // Lakes Verity, Valor & Sendoff Spring (g009 Freshwater Lake)
    case MAP_HEADER_LAKE_VERITY_LOW_WATER:
    case MAP_HEADER_LAKE_VERITY:
    case MAP_HEADER_VERITY_LAKEFRONT:
    case MAP_HEADER_LAKE_VALOR:
    case MAP_HEADER_VALOR_LAKEFRONT:
    case MAP_HEADER_SENDOFF_SPRING:
    case MAP_HEADER_SPRING_PATH:
        return 9;

    // Snow Routes, Lake Acuity, Snowpoint City & Mt. Coronet Snowy Exterior (g017 Snowfield)
    case MAP_HEADER_LAKE_ACUITY_LOW_WATER:
    case MAP_HEADER_LAKE_ACUITY:
        return (terrain == TERRAIN_WATER) ? 9 : 17;
    case MAP_HEADER_ACUITY_LAKEFRONT:
    case MAP_HEADER_SNOWPOINT_CITY:
    case MAP_HEADER_ROUTE_216:
    case MAP_HEADER_ROUTE_217:
    case MAP_HEADER_MT_CORONET_OUTSIDE_NORTH:
    case MAP_HEADER_MT_CORONET_OUTSIDE_SOUTH:
        return 17;

    // Mt. Coronet Caves (g070 Natural Cave, g052 Crystal B1F, g054 Snow Cave 6F, g007 Cave Water)
    case MAP_HEADER_MT_CORONET_B1F:
        return (terrain == TERRAIN_WATER) ? 7 : 52;
    case MAP_HEADER_MT_CORONET_6F:
        return 54;
    case MAP_HEADER_MT_CORONET_1F_SOUTH:
    case MAP_HEADER_MT_CORONET_2F:
    case MAP_HEADER_MT_CORONET_3F:
    case MAP_HEADER_MT_CORONET_4F_ROOMS_1_AND_2:
    case MAP_HEADER_MT_CORONET_4F_ROOM_3:
    case MAP_HEADER_MT_CORONET_5F:
    case MAP_HEADER_MT_CORONET_1F_TUNNEL_ROOM:
    case MAP_HEADER_MT_CORONET_1F_NORTH_ROOM_2:
    case MAP_HEADER_MT_CORONET_1F_NORTH_ROOM_1:
        return (terrain == TERRAIN_WATER) ? 7 : 70;

    // Stark Mountain (g008 Mountain outside, g051 Volcanic Magma Cave inside)
    case MAP_HEADER_STARK_MOUNTAIN_OUTSIDE:
    case MAP_HEADER_ROUTE_227:
        return 8;
    case MAP_HEADER_STARK_MOUNTAIN_ROOM_1:
    case MAP_HEADER_STARK_MOUNTAIN_ROOM_2:
    case MAP_HEADER_STARK_MOUNTAIN_ROOM_3:
        return 51;

    // Victory Road, Iron Island Interior, Wayward Cave & Turnback Cave (g056 Deep Cave, g007 Water)
    case MAP_HEADER_VICTORY_ROAD_1F:
    case MAP_HEADER_VICTORY_ROAD_2F:
    case MAP_HEADER_VICTORY_ROAD_B1F:
    case MAP_HEADER_VICTORY_ROAD_1F_ROOM_1:
    case MAP_HEADER_VICTORY_ROAD_1F_ROOM_2:
    case MAP_HEADER_VICTORY_ROAD_1F_ROOM_3:
    case MAP_HEADER_IRON_ISLAND_1F:
    case MAP_HEADER_IRON_ISLAND_B1F_LEFT_ROOM:
    case MAP_HEADER_IRON_ISLAND_B1F_RIGHT_ROOM:
    case MAP_HEADER_IRON_ISLAND_B2F_RIGHT_ROOM:
    case MAP_HEADER_IRON_ISLAND_B2F_LEFT_ROOM:
    case MAP_HEADER_IRON_ISLAND_B3F:
    case MAP_HEADER_IRON_ISLAND_IRON_RUINS:
    case MAP_HEADER_IRON_RUINS:
    case MAP_HEADER_WAYWARD_CAVE_1F:
    case MAP_HEADER_WAYWARD_CAVE_B1F:
    case MAP_HEADER_TURNBACK_CAVE_ENTRANCE:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_ROOM:
    case MAP_HEADER_TURNBACK_CAVE_GIRATINA_ROOM:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_1:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_2:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_3:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_4:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_5:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_1_ROOM_6:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_1:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_2:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_3:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_4:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_5:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_2_ROOM_6:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_1:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_2:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_3:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_4:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_5:
    case MAP_HEADER_TURNBACK_CAVE_PILLAR_3_ROOM_6:
        return (terrain == TERRAIN_WATER) ? 7 : 56;

    // Oreburgh Mine / Gate & Ravaged Path (g006 Standard Cave, g007 Cave Water)
    case MAP_HEADER_LAKE_VALOR_DRAINED:
    case MAP_HEADER_OREBURGH_MINE_B1F:
    case MAP_HEADER_OREBURGH_MINE_B2F:
    case MAP_HEADER_OREBURGH_MINE_SIDE_TUNNEL:
    case MAP_HEADER_OREBURGH_GATE_1F:
    case MAP_HEADER_OREBURGH_GATE_B1F:
    case MAP_HEADER_RAVAGED_PATH:
        return (terrain == TERRAIN_WATER) ? 7 : 6;

    // Solaceon Ruins, Ruin Maniac Cave, Celestic Cave & Rock Peak Ruins (g070 Natural Cave)
    case MAP_HEADER_SOLACEON_RUINS_MANIAC_TUNNEL_ROOM:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_1:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_2_NORTHEAST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_1_NORTHWEST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_2:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_1_SOUTHEAST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_3:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_2_SOUTHEAST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_6_SOUTHEAST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_5_SOUTHWEST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_3_NORTHWEST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_3_SOUTHWEST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_4:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_6:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_5:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_7:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_4_SOUTHEAST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_6_NORTHWEST_DEAD_END:
    case MAP_HEADER_SOLACEON_RUINS_ROOM_5_SOUTHEAST_DEADEND:
    case MAP_HEADER_RUIN_MANIAC_CAVE_SHORT:
    case MAP_HEADER_RUIN_MANIAC_CAVE_LONG:
    case MAP_HEADER_MANIAC_TUNNEL:
    case MAP_HEADER_CELESTIC_TOWN_CAVE:
    case MAP_HEADER_ROUTE_228_ROCK_PEAK_RUINS:
    case MAP_HEADER_ROCK_PEAK_RUINS:
    case MAP_HEADER_SOLACEON_SANCTUARY:
        return 70;

    // Coastal Beaches & Sea Routes (g011 Sandy Beach, g010 Seawater when surfing)
    case MAP_HEADER_SUNYSHORE_CITY:
    case MAP_HEADER_CANALAVE_CITY:
    case MAP_HEADER_ROUTE_213:
    case MAP_HEADER_ROUTE_218:
    case MAP_HEADER_ROUTE_219:
    case MAP_HEADER_ROUTE_221:
    case MAP_HEADER_ROUTE_222:
    case MAP_HEADER_ROUTE_224:
        return (terrain == TERRAIN_WATER) ? 10 : 11;
    case MAP_HEADER_ROUTE_220:
    case MAP_HEADER_ROUTE_223:
    case MAP_HEADER_ROUTE_226:
    case MAP_HEADER_ROUTE_230:
    case MAP_HEADER_SEABREAK_PATH:
        return (terrain == TERRAIN_WATER || bg == BACKGROUND_WATER) ? 10 : 11;
    case MAP_HEADER_IRON_ISLAND:
        return (terrain == TERRAIN_WATER) ? 10 : 8;

    // Mountain / Highland Routes (g008 Mountain)
    case MAP_HEADER_OREBURGH_CITY:
    case MAP_HEADER_ROUTE_206:
    case MAP_HEADER_ROUTE_207:
    case MAP_HEADER_ROUTE_210_NORTH:
    case MAP_HEADER_ROUTE_211_WEST:
    case MAP_HEADER_ROUTE_211_EAST:
    case MAP_HEADER_ROUTE_225:
    case MAP_HEADER_FIGHT_AREA:
    case MAP_HEADER_SURVIVAL_AREA:
        return 8;
    case MAP_HEADER_ROUTE_228:
        return (terrain == TERRAIN_SAND) ? 11 : 8;

    // Eastern Sinnoh Grass Routes (g067 Eastern Grass)
    case MAP_HEADER_ROUTE_208:
    case MAP_HEADER_ROUTE_209:
    case MAP_HEADER_ROUTE_210_SOUTH:
    case MAP_HEADER_ROUTE_212_NORTH:
    case MAP_HEADER_ROUTE_214:
    case MAP_HEADER_ROUTE_215:
    case MAP_HEADER_ROUTE_229:
    case MAP_HEADER_RESORT_AREA:
    case MAP_HEADER_VALLEY_WINDWORKS_OUTSIDE:
        return (terrain == TERRAIN_WATER) ? 9 : 67;

    // Newmoon Island (g058) & Fullmoon Island (g005)
    case MAP_HEADER_NEWMOON_ISLAND:
    case MAP_HEADER_NEWMOON_ISLAND_FOREST:
        return 58;
    case MAP_HEADER_FULLMOON_ISLAND:
    case MAP_HEADER_FULLMOON_ISLAND_FOREST:
        return 5;

    // Pal Park (g044)
    case MAP_HEADER_PAL_PARK:
    case MAP_HEADER_PAL_PARK_LOBBY:
        return 44;

    // Grand Underground (g047 Generic Base)
    case MAP_HEADER_UNDERGROUND:
        return 47;

    // Trainer's School (g023 Battle Base)
    case MAP_HEADER_TRAINERS_SCHOOL:
        return 23;

    // Wood-Floor Interiors (g015)
    case MAP_HEADER_POKEMON_MANSION:
    case MAP_HEADER_POKEMON_MANSION_MAIDS_ROOM:
    case MAP_HEADER_POKEMON_MANSION_OFFICE:
    case MAP_HEADER_CAFE:
    case MAP_HEADER_RESTAURANT:
    case MAP_HEADER_VILLA:
    case MAP_HEADER_CANALAVE_LIBRARY_1F:
    case MAP_HEADER_CANALAVE_LIBRARY_2F:
    case MAP_HEADER_CANALAVE_LIBRARY_3F:
    case MAP_HEADER_MINING_MUSEUM:
    case MAP_HEADER_POKEMON_DAY_CARE:
    case MAP_HEADER_POFFIN_HOUSE:
    case MAP_HEADER_SUNYSHORE_MARKET:
    case MAP_HEADER_VISTA_LIGHTHOUSE:
    case MAP_HEADER_VISTA_LIGHTHOUSE_ELEVATOR:
    case MAP_HEADER_RESORT_AREA_RIBBON_SYNDICATE_1F:
    case MAP_HEADER_RESORT_AREA_RIBBON_SYNDICATE_2F:
    case MAP_HEADER_VERITY_CASTLE_1F:
        return 15;

    // Pokemon Centers, Marts & Modern Tile Interiors (g016)
    case MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F:
    case MAP_HEADER_JUBILIFE_CITY_POKECENTER_2F:
    case MAP_HEADER_JUBILIFE_CITY_POKECENTER_B1F:
    case MAP_HEADER_CANALAVE_CITY_POKECENTER_1F:
    case MAP_HEADER_CANALAVE_CITY_POKECENTER_2F:
    case MAP_HEADER_CANALAVE_CITY_POKECENTER_B1F:
    case MAP_HEADER_OREBURGH_CITY_POKECENTER_1F:
    case MAP_HEADER_OREBURGH_CITY_POKECENTER_2F:
    case MAP_HEADER_OREBURGH_CITY_POKECENTER_B1F:
    case MAP_HEADER_ETERNA_CITY_POKECENTER_1F:
    case MAP_HEADER_ETERNA_CITY_POKECENTER_2F:
    case MAP_HEADER_ETERNA_CITY_POKECENTER_B1F:
    case MAP_HEADER_HEARTHOME_CITY_POKECENTER_1F:
    case MAP_HEADER_HEARTHOME_CITY_POKECENTER_2F:
    case MAP_HEADER_HEARTHOME_CITY_POKECENTER_B1F:
    case MAP_HEADER_PASTORIA_CITY_POKECENTER_1F:
    case MAP_HEADER_PASTORIA_CITY_POKECENTER_2F:
    case MAP_HEADER_PASTORIA_CITY_POKECENTER_B1F:
    case MAP_HEADER_VEILSTONE_CITY_POKECENTER_1F:
    case MAP_HEADER_VEILSTONE_CITY_POKECENTER_2F:
    case MAP_HEADER_VEILSTONE_CITY_POKECENTER_B1F:
    case MAP_HEADER_SUNYSHORE_CITY_POKECENTER_1F:
    case MAP_HEADER_SUNYSHORE_CITY_POKECENTER_2F:
    case MAP_HEADER_SUNYSHORE_CITY_POKECENTER_B1F:
    case MAP_HEADER_SNOWPOINT_CITY_POKECENTER_1F:
    case MAP_HEADER_SNOWPOINT_CITY_POKECENTER_2F:
    case MAP_HEADER_SNOWPOINT_CITY_POKECENTER_B1F:
    case MAP_HEADER_POKEMON_LEAGUE_SOUTH_POKECENTER_1F:
    case MAP_HEADER_POKEMON_LEAGUE_SOUTH_POKECENTER_2F:
    case MAP_HEADER_POKEMON_LEAGUE_SOUTH_POKECENTER_B1F:
    case MAP_HEADER_POKEMON_LEAGUE_NORTH_POKECENTER_1F:
    case MAP_HEADER_POKEMON_LEAGUE_NORTH_POKECENTER_2F:
    case MAP_HEADER_POKEMON_LEAGUE_NORTH_POKECENTER_B1F:
    case MAP_HEADER_FIGHT_AREA_POKECENTER_1F:
    case MAP_HEADER_FIGHT_AREA_POKECENTER_2F:
    case MAP_HEADER_FIGHT_AREA_POKECENTER_B1F:
    case MAP_HEADER_SANDGEM_TOWN_POKECENTER_1F:
    case MAP_HEADER_SANDGEM_TOWN_POKECENTER_2F:
    case MAP_HEADER_SANDGEM_TOWN_POKECENTER_B1F:
    case MAP_HEADER_FLOAROMA_TOWN_POKECENTER_1F:
    case MAP_HEADER_FLOAROMA_TOWN_POKECENTER_2F:
    case MAP_HEADER_FLOAROMA_TOWN_POKECENTER_B1F:
    case MAP_HEADER_SOLACEON_TOWN_POKECENTER_1F:
    case MAP_HEADER_SOLACEON_TOWN_POKECENTER_2F:
    case MAP_HEADER_SOLACEON_TOWN_POKECENTER_B1F:
    case MAP_HEADER_CELESTIC_TOWN_POKECENTER_1F:
    case MAP_HEADER_CELESTIC_TOWN_POKECENTER_2F:
    case MAP_HEADER_CELESTIC_TOWN_POKECENTER_B1F:
    case MAP_HEADER_SURVIVAL_AREA_POKECENTER_1F:
    case MAP_HEADER_SURVIVAL_AREA_POKECENTER_2F:
    case MAP_HEADER_SURVIVAL_AREA_POKECENTER_B1F:
    case MAP_HEADER_RESORT_AREA_POKECENTER_1F:
    case MAP_HEADER_RESORT_AREA_POKECENTER_2F:
    case MAP_HEADER_RESORT_AREA_POKECENTER_B1F:
    case MAP_HEADER_POKETCH_CO_1F:
    case MAP_HEADER_POKETCH_CO_2F:
    case MAP_HEADER_POKETCH_CO_3F:
    case MAP_HEADER_JUBILIFE_TV_1F:
    case MAP_HEADER_JUBILIFE_TV_2F:
    case MAP_HEADER_JUBILIFE_TV_3F:
    case MAP_HEADER_JUBILIFE_TV_4F:
    case MAP_HEADER_VEILSTONE_STORE_1F:
    case MAP_HEADER_VEILSTONE_STORE_2F:
    case MAP_HEADER_VEILSTONE_STORE_3F:
    case MAP_HEADER_VEILSTONE_STORE_4F:
    case MAP_HEADER_VEILSTONE_STORE_5F:
    case MAP_HEADER_VEILSTONE_STORE_B1F:
    case MAP_HEADER_GLOBAL_TERMINAL_1F:
    case MAP_HEADER_GLOBAL_TERMINAL_2F:
    case MAP_HEADER_GLOBAL_TERMINAL_3F:
    case MAP_HEADER_GAME_CORNER:
    case MAP_HEADER_CONTEST_HALL_LOBBY:
    case MAP_HEADER_POKEMON_LEAGUE_HALL_OF_FAME:
        return 16;

    default:
        break;
    }

    // Terrain & background fallbacks for all remaining Sinnoh interiors, caves, beaches, snow & water
    if (terrain == TERRAIN_WATER) {
        if (bg == BACKGROUND_CAVE_1 || bg == BACKGROUND_CAVE_2 || bg == BACKGROUND_CAVE_3) {
            return 7;
        }
        return 9;
    }
    if (terrain == TERRAIN_SAND) {
        return 11;
    }
    if (terrain == TERRAIN_GREAT_MARSH) {
        return 20;
    }
    if (terrain == TERRAIN_SNOW || terrain == TERRAIN_ICE) {
        return 17;
    }

    switch (bg) {
    case BACKGROUND_WATER:
        return 9;
    case BACKGROUND_MOUNTAIN:
        return 8;
    case BACKGROUND_SNOW:
        return 17;
    case BACKGROUND_INDOORS_1:
        return 15;
    case BACKGROUND_INDOORS_2:
    case BACKGROUND_INDOORS_3:
        return 16;
    case BACKGROUND_CAVE_1:
        return 6;
    case BACKGROUND_CAVE_2:
        return 56;
    case BACKGROUND_CAVE_3:
        return 70;
    default:
        return 0;
    }
}

static void SubmitBdspFrame(void)
{
    BattleSystem *battleSys = sBattleStage.battleSys;
    BattleContext *battleCtx;
    StageArena *arena = sBattleStage.arena;
    SIM_Battle3DFrame frame;
    float alpha;
    float timeSec;
    u32 frameNum;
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
    BOOL modelsEnabled = SIM_Battle3D_ModelsEnabled();
    BOOL slotHas3d[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL slotRenderReady[SIM_BATTLE3D_MAX_BATTLERS];
    int slotSpecies[SIM_BATTLE3D_MAX_BATTLERS];
    int slotForm[SIM_BATTLE3D_MAX_BATTLERS];
    int slotShiny[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL any3dModel = FALSE;
    float off[3];
    float target[3];
    float eye[3];
    float yawRad, pitchRad, cosY, sinY, cosP, sinP;
    PokemonSpriteManager *monSpriteMan;
    int maxBattlers;
    int i;

    if (battleSys == NULL || arena == NULL) {
        sBattleStage.any3dModelReady = FALSE;
        SIM_Battle3D_Reset();
        return;
    }

    alpha = (float)sBattleStage.fadePos / (float)STAGE_FADE_STEPS;
    if (alpha <= 0.0f) {
        BattleBdspTrainer_Prefetch(battleSys);
        BattleBdspVfx_DiscardPending();
        sBdspPendingSeqAttack.pending = FALSE;
        sBattleStage.any3dModelReady = FALSE;
        SIM_Battle3D_Reset();
        return;
    }
    if (alpha > 1.0f) {
        alpha = 1.0f;
    }

    battleCtx = BattleSystem_GetBattleContext(battleSys);
    monSpriteMan = BattleSystem_GetPokemonSpriteManager(battleSys);
    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > SIM_BATTLE3D_MAX_BATTLERS) {
        maxBattlers = SIM_BATTLE3D_MAX_BATTLERS;
    }

    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
        slotHas3d[i] = FALSE;
        slotRenderReady[i] = FALSE;
        slotSpecies[i] = 0;
        slotForm[i] = 0;
        slotShiny[i] = 0;
    }

    for (i = 0; i < maxBattlers; i++) {
        const PokemonSprite *spr = (monSpriteMan != NULL && i < MAX_MON_SPRITES) ? &monSpriteMan->sprites[i] : NULL;
        BdspBattlerAnim *anim = &sBdspAnim[i];
        int curPartySlot = -1;
        BOOL slotChanged;

        if (battleCtx != NULL) {
            slotSpecies[i] = battleCtx->battleMons[i].species;
            slotForm[i] = battleCtx->battleMons[i].formNum;
            slotShiny[i] = battleCtx->battleMons[i].isShiny;
            curPartySlot = (int)battleCtx->selectedPartySlot[i];
        }

        // Opus B7: Reset per-battler anim & probe state on species/form/shiny OR
        // selectedPartySlot change (handles same-species replacement during FAINT).
        slotChanged = (slotSpecies[i] != anim->species
            || slotForm[i] != anim->form
            || slotShiny[i] != anim->isShiny
            || (battleCtx != NULL && anim->partySlot >= 0 && curPartySlot != anim->partySlot));
        if (slotChanged) {
            int prevNonce = anim->animNonce;
            int prevSpecies = anim->species;
            memset(anim, 0, sizeof(*anim));
            anim->species = slotSpecies[i];
            anim->form = slotForm[i];
            anim->isShiny = slotShiny[i];
            anim->partySlot = (slotSpecies[i] > 0 && battleCtx != NULL) ? curPartySlot : -1;
            anim->animState = SIM_BATTLE3D_ANIM_IDLE;
            anim->animNonce = prevNonce;
            if (prevSpecies > 0 && slotSpecies[i] != prevSpecies) {
                BattleBdspSeq_Reset();
            }
        } else if (slotSpecies[i] > 0 && battleCtx != NULL && anim->partySlot < 0) {
            anim->partySlot = curPartySlot;
        }

        if (!modelsEnabled) {
            anim->has3dCached = FALSE;
            anim->has3dModel = FALSE;
            anim->renderReady = FALSE;
            anim->hasBbox = FALSE;
        } else if (slotSpecies[i] > 0 && !BdspIsSubstituteDoll(spr)) {
            // Opus P10 / B3: Cache per-slot model existence and refresh renderReady
            // only until GPU-ready; HasModelLoaded triggers async load.
            if (!anim->has3dCached) {
                anim->has3dModel = SIM_Battle3D_HasModelLoaded(slotSpecies[i], slotForm[i], slotShiny[i]);
                anim->has3dCached = TRUE;
                anim->renderReady = FALSE;
                anim->hasBbox = FALSE;
            }
            if (anim->has3dModel) {
                anim->renderReady = SIM_Battle3D_IsModelRenderReady(slotSpecies[i], slotForm[i], slotShiny[i]);
                if (!anim->renderReady) {
                    // Re-check terminal failure so failed loads stop holding close 3D framing.
                    anim->has3dModel = SIM_Battle3D_HasModelLoaded(slotSpecies[i], slotForm[i], slotShiny[i]);
                }
            }
            slotHas3d[i] = anim->has3dModel;
            slotRenderReady[i] = anim->renderReady;
            if (slotRenderReady[i]) {
                any3dModel = TRUE;
            }
        }
    }

    sBattleStage.any3dModelReady = any3dModel;
    memset(&frame, 0, sizeof(frame));
    frameNum = arena->frame;
    timeSec = (float)frameNum / 60.0f;
    arena->frame++;

    br = sBattleStage.brightness;
    if (sBattleStage.lightningBrightness > 0 && sBattleStage.lightningBrightness > br) {
        br = sBattleStage.lightningBrightness;
    }

    frame.active = 1;
    frame.modelsEnabled = modelsEnabled ? 1 : 0;
    frame.moveAnimActive = sBattleStage.inMoveAnim ? 1 : 0;
    frame.biome = SIM_Battle3D_BiomeFromBackground((int)BattleSystem_GetBackground(battleSys));
    frame.arenaId = modelsEnabled ? ResolveBdspArenaId(battleSys) : 0;
    frame.timeOfDay = BdspTimeOfDay(battleSys);
    frame.weather = BdspWeather(battleSys);
    frame.alpha = alpha;
    frame.timeSec = timeSec;
    frame.brightness = (float)br / 16.0f;

    if (heightSizing || any3dModel) {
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
    frame.camAspect = 16.0f / 9.0f;

    for (i = 0; i < maxBattlers; i++) {
        int btype = BattleSystem_GetBattlerType(battleSys, i);
        SIM_Battle3DBattler *dst = &frame.battlers[i];
        BdspBattlerAnim *anim = &sBdspAnim[i];
        BOOL has3d = slotHas3d[i];
        BOOL renderReady = slotRenderReady[i];
        BOOL use3dCoords = any3dModel;
        BOOL isSolo = (btype == BATTLER_TYPE_SOLO_PLAYER || btype == BATTLER_TYPE_SOLO_ENEMY);
        float baseScale = isSolo ? 1.40f : 1.25f;
        int species = slotSpecies[i];
        int form = slotForm[i];
        int isShiny = slotShiny[i];
        float wx = 0.0f;
        float wz = 0.0f;
        float oppX = 0.0f;
        float oppZ = 0.0f;
        float radius = 0.9f;
        float modelScale = 1.0f;
        float battlerYawDeg;
        int isPlayer = 0;
        int homeX = 128;

        // Opus B10: Whenever any slot uses a 3D model under the close 3D camera,
        // keep ALL slots (including Substitute dolls and 2D fallbacks) on 3D coords.
        switch (btype) {
        case BATTLER_TYPE_SOLO_PLAYER:
            if (use3dCoords) {
                wx = -2.15f;
                wz = 2.25f;
                oppX = 2.35f;
                oppZ = -2.15f;
            } else {
                wx = -2.95f;
                wz = 1.35f;
                oppX = 6.95f;
                oppZ = -7.80f;
            }
            radius = 1.25f;
            isPlayer = 1;
            homeX = 64;
            break;
        case BATTLER_TYPE_SOLO_ENEMY:
            if (use3dCoords) {
                wx = 2.35f;
                wz = -2.15f;
                oppX = -2.15f;
                oppZ = 2.25f;
            } else {
                wx = 6.95f;
                wz = -7.80f;
                oppX = -2.95f;
                oppZ = 1.35f;
            }
            radius = 1.45f;
            isPlayer = 0;
            homeX = 192;
            break;
        case BATTLER_TYPE_PLAYER_SIDE_SLOT_1:
            if (use3dCoords) {
                wx = -2.85f;
                wz = 1.15f;
                oppX = 1.675f;
                oppZ = -1.35f;
            } else {
                wx = -3.35f;
                wz = 0.70f;
                oppX = 8.825f;
                oppZ = -9.55f;
            }
            radius = 1.15f;
            isPlayer = 1;
            homeX = 40;
            break;
        case BATTLER_TYPE_PLAYER_SIDE_SLOT_2:
            if (use3dCoords) {
                wx = -0.35f;
                wz = 2.65f;
                oppX = 1.675f;
                oppZ = -1.35f;
            } else {
                wx = -2.25f;
                wz = 1.90f;
                oppX = 8.825f;
                oppZ = -9.55f;
            }
            radius = 1.15f;
            isPlayer = 1;
            homeX = 80;
            break;
        case BATTLER_TYPE_ENEMY_SIDE_SLOT_1:
            if (use3dCoords) {
                wx = 0.30f;
                wz = -1.75f;
                oppX = -1.60f;
                oppZ = 1.90f;
            } else {
                wx = 9.90f;
                wz = -7.75f;
                oppX = -2.80f;
                oppZ = 1.30f;
            }
            radius = 1.35f;
            isPlayer = 0;
            homeX = 216;
            break;
        case BATTLER_TYPE_ENEMY_SIDE_SLOT_2:
            if (use3dCoords) {
                wx = 3.05f;
                wz = -0.95f;
                oppX = -1.60f;
                oppZ = 1.90f;
            } else {
                wx = 7.75f;
                wz = -11.35f;
                oppX = -2.80f;
                oppZ = 1.30f;
            }
            radius = 1.35f;
            isPlayer = 0;
            homeX = 176;
            break;
        default:
            continue;
        }

        // Opus B3: Normalize 3D Pokemon modelScale from cached model bounding box.
        if (has3d) {
            if (!anim->hasBbox) {
                anim->hasBbox = SIM_Battle3D_GetModelBBox(species, form, isShiny, anim->bboxMin, anim->bboxMax);
            }
            modelScale = anim->hasBbox
                ? BdspNormalizeModelScaleFromBBox(anim->bboxMin, anim->bboxMax, isSolo, baseScale)
                : baseScale;
        }

        // Right-handed Y-up (+Z forward): yaw = atan2(dx, dz) turns +Z toward opponent
        battlerYawDeg = atan2f(oppX - wx, oppZ - wz) * (180.0f / 3.14159265f);

        dst->isPlayer = isPlayer;
        dst->worldX = wx;
        dst->worldY = 0.0f;
        dst->worldZ = wz;
        dst->shadowRadius = radius;
        dst->alpha = 0.0f;
        dst->visible = 0;
        dst->species = species;
        dst->form = SIM_Battle3D_NormalizeForm(species, form);
        dst->isShiny = isShiny;
        dst->yawDeg = battlerYawDeg;
        dst->modelScale = modelScale;
        dst->use3dModel = has3d ? 1 : 0;

        if (monSpriteMan != NULL && i < MAX_MON_SPRITES) {
            const PokemonSprite *spr = &monSpriteMan->sprites[i];
            const PokemonSpriteTransforms *tr = &spr->transforms;
            if (!spr->active) {
                anim->wasActive = FALSE;
                anim->wasHidden = TRUE;
                if (renderReady && anim->animState == SIM_BATTLE3D_ANIM_FAINT && species > 0) {
                    float clipDur = SIM_Battle3D_GetModelClipDuration(species, form, isShiny, SIM_BATTLE3D_ANIM_FAINT);
                    float faintTotal = (clipDur > 0.05f ? clipDur : (BDSP_ANIM_FAINT_HOLD - 0.35f)) + 0.35f;
                    if (anim->animTime < faintTotal) {
                        float fadeStart = faintTotal - 0.35f;
                        float fadeAlpha = (anim->animTime > fadeStart)
                            ? (1.0f - (anim->animTime - fadeStart) / 0.35f)
                            : 1.0f;
                        if (fadeAlpha < 0.0f) {
                            fadeAlpha = 0.0f;
                        }
                        dst->visible = 1;
                        dst->worldX = wx;
                        dst->worldY = 0.0f;
                        dst->worldZ = wz;
                        dst->alpha = fadeAlpha;
                    } else {
                        anim->wasVisible = FALSE;
                        anim->hitFlickering = FALSE;
                        anim->animState = SIM_BATTLE3D_ANIM_IDLE;
                        anim->animTime = 0.0f;
                        anim->animDuration = 0.0f;
                    }
                } else {
                    anim->wasVisible = FALSE;
                    anim->hitFlickering = FALSE;
                    if (anim->animState == SIM_BATTLE3D_ANIM_FAINT) {
                        anim->animState = SIM_BATTLE3D_ANIM_IDLE;
                        anim->animTime = 0.0f;
                        anim->animDuration = 0.0f;
                    }
                }
            } else {
                BOOL hidden = (tr->hide && !(renderReady && anim->hitFlickering)) || tr->hide2 || tr->alpha <= 0;
                if (hidden) {
                    anim->wasActive = TRUE;
                    anim->wasHidden = TRUE;
                    if (renderReady && anim->animState == SIM_BATTLE3D_ANIM_FAINT && species > 0) {
                        float clipDur = SIM_Battle3D_GetModelClipDuration(species, form, isShiny, SIM_BATTLE3D_ANIM_FAINT);
                        float faintTotal = (clipDur > 0.05f ? clipDur : (BDSP_ANIM_FAINT_HOLD - 0.35f)) + 0.35f;
                        if (anim->animTime < faintTotal) {
                            float fadeStart = faintTotal - 0.35f;
                            float fadeAlpha = (anim->animTime > fadeStart)
                                ? (1.0f - (anim->animTime - fadeStart) / 0.35f)
                                : 1.0f;
                            if (fadeAlpha < 0.0f) {
                                fadeAlpha = 0.0f;
                            }
                            dst->visible = 1;
                            dst->worldX = wx;
                            dst->worldY = 0.0f;
                            dst->worldZ = wz;
                            dst->alpha = fadeAlpha;
                        } else {
                            anim->wasVisible = FALSE;
                            anim->hitFlickering = FALSE;
                            anim->animState = SIM_BATTLE3D_ANIM_IDLE;
                            anim->animTime = 0.0f;
                            anim->animDuration = 0.0f;
                        }
                    }
                } else {
                    int dxPx = (tr->xCenter + tr->xOffset) - homeX;
                    int sc = tr->scaleX < 0 ? -tr->scaleX : tr->scaleX;
                    float elev = spr->shadow.height > 0 ? (float)spr->shadow.height * 0.04f : 0.0f;

                    // Opus B7: Coming back from !active or hidden into visible while still
                    // in FAINT means a same-species replacement arrived — reset FAINT cleanly.
                    if (anim->animState == SIM_BATTLE3D_ANIM_FAINT && (!anim->wasActive || anim->wasHidden)) {
                        anim->wasVisible = FALSE;
                        anim->hitFlickering = FALSE;
                        anim->animState = SIM_BATTLE3D_ANIM_IDLE;
                        anim->animTime = 0.0f;
                        anim->animDuration = 0.0f;
                    }
                    anim->wasActive = TRUE;
                    anim->wasHidden = FALSE;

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

                    if (!anim->wasVisible && species > 0) {
                        anim->wasVisible = TRUE;
                    }

                    if (heightSizing && !renderReady) {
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
                        if (has3d) {
                            dst->modelScale = modelScale * sf;
                        }
                        dst->shadowRadius = radius * sf;
                    }
                }
            }
        }

        // Deterministic frame-stepped (1/60s per frame) animation timer
        if (anim->wasVisible) {
            if (anim->justTriggered) {
                anim->justTriggered = FALSE;
            } else {
                anim->animTime += BDSP_ANIM_DT;
                if (anim->animState != SIM_BATTLE3D_ANIM_IDLE && anim->animState != SIM_BATTLE3D_ANIM_FAINT) {
                    float clipDur = has3d
                        ? SIM_Battle3D_GetModelClipDuration(species, form, isShiny, anim->animState)
                        : 0.0f;
                    float effDur = (clipDur > 0.05f)
                        ? (clipDur + BDSP_ANIM_BLEND_DUR + 0.05f)
                        : anim->animDuration;
                    if (effDur > 0.0f && anim->animTime >= effDur) {
                        // Match the renderer's post-blend idle phase so IDLE resumes with zero snap.
                        float resumeIdleT = (clipDur > 0.05f && anim->animTime > clipDur)
                            ? (anim->animTime - clipDur)
                            : 0.0f;
                        anim->animState = SIM_BATTLE3D_ANIM_IDLE;
                        anim->animTime = resumeIdleT;
                        anim->animDuration = 0.0f;
                        anim->animNonce++;
                    }
                } else if (anim->animState == SIM_BATTLE3D_ANIM_IDLE && anim->animTime >= 3600.0f) {
                    anim->animTime -= 3600.0f;
                }
            }
        }

        dst->animState = anim->animState;
        dst->animTime = anim->animTime;
        dst->animNonce = anim->animNonce;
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
                if (!spr->active || BdspIsSubstituteDoll(spr)) {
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
                    int oTop = 0, oBot = 84, oH = 96;
                    int bottomRow = 84;
                    int sScale = BattleStageStream_GetScale(sprIdx);
                    u32 h = 2166136261u;
                    int k;
                    if (BattleStageStream_GetOpaqueBounds(sprIdx, &oTop, &oBot, &oH) && oBot > 8) {
                        bottomRow = oBot;
                    }
                    for (k = 0; k < 16; ++k) { h ^= pal[k]; h *= 16777619u; }
                    h ^= (u32)bottomRow; h *= 16777619u;
                    h ^= (u32)sScale; h *= 16777619u;
                    for (k = 0; k < 96 * 64; ++k) { h ^= src4[k]; h *= 16777619u; }
                    if (h != sGen5LastHash[bi] || !sGen5SlotReady[bi]) {
                        int px, py;
                        for (py = 0; py < 96; ++py) {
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
                                        sGen5Rgba[oi + 0] = (u8)((c15 & 31) * 255 / 31);
                                        sGen5Rgba[oi + 1] = (u8)(((c15 >> 5) & 31) * 255 / 31);
                                        sGen5Rgba[oi + 2] = (u8)(((c15 >> 10) & 31) * 255 / 31);
                                        sGen5Rgba[oi + 3] = 255;
                                    }
                                }
                            }
                        }
                        {
                            float fScale = (sScale > 0) ? ((float)sScale / 8.0f) : 1.0f;
                            SIM_Battle3D_SubmitGen5Sprite(bi, sGen5Rgba, 128, 96, bottomRow, fScale);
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
            if (bg == BACKGROUND_WATER) frame.gen5ArenaKind = 5;
            else if (bg == BACKGROUND_MOUNTAIN) frame.gen5ArenaKind = 8;
            else if (bg == BACKGROUND_SNOW) frame.gen5ArenaKind = 9;
            else if (bg == BACKGROUND_DISTORTION_WORLD) frame.gen5ArenaKind = 12;
            else if (bg == BACKGROUND_AARON || bg == BACKGROUND_BERTHA ||
                     bg == BACKGROUND_FLINT || bg == BACKGROUND_LUCIAN) frame.gen5ArenaKind = 11;
            else if (bg == BACKGROUND_CYNTHIA) frame.gen5ArenaKind = 24;
            else if (mapId == MAP_HEADER_OREBURGH_CITY_GYM) frame.gen5ArenaKind = 16;
            else if (mapId == MAP_HEADER_ETERNA_CITY_GYM) frame.gen5ArenaKind = 17;
            else if (mapId == MAP_HEADER_VEILSTONE_CITY_GYM) frame.gen5ArenaKind = 18;
            else if (mapId == MAP_HEADER_PASTORIA_CITY_GYM) frame.gen5ArenaKind = 19;
            else if (mapId == MAP_HEADER_HEARTHOME_CITY_GYM_ENTRANCE_ROOM || mapId == MAP_HEADER_HEARTHOME_CITY_GYM_TRAINER_ROOM_1 || mapId == MAP_HEADER_HEARTHOME_CITY_GYM_TRAINER_ROOM_2 || mapId == MAP_HEADER_HEARTHOME_CITY_GYM_LEADER_ROOM) frame.gen5ArenaKind = 20;
            else if (mapId == MAP_HEADER_CANALAVE_CITY_GYM) frame.gen5ArenaKind = 21;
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
                    BOOL isPlayerSlot = (bi == 0 || bi == 2);
                    BOOL wantHideTr = isPlayerSlot ? hidePlayerTrainer : hideEnemyTrainer;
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

        SIM_Battle3D_SubmitFrame(&frame);
        return;
    }

    if (sBdspPendingSeqAttack.pending) {
        sBdspPendingSeqAttack.pending = FALSE;
        BattleBdspSeq_StartMove(battleSys, sBdspPendingSeqAttack.move,
                                sBdspPendingSeqAttack.attacker, sBdspPendingSeqAttack.defender, &frame);
    }
    BattleBdspSeq_Update(battleSys, &frame, BDSP_ANIM_DT);
    BattleBdspCapture_Update(battleSys, &frame);
    BattleBdspCam_Update(battleSys, &frame);
    BattleBdspTrainer_Update(battleSys, &frame);
    BattleBdspVfx_Update(battleSys, &frame);
    BdspDumpFrame(frameNum, &frame, battleSys, maxBattlers);
    SIM_Battle3D_SubmitFrame(&frame);
}
