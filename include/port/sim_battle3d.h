#ifndef PORT_SIM_BATTLE3D_H
#define PORT_SIM_BATTLE3D_H

#include <nitro/types.h>
#include <stdint.h>

#ifdef SDK_PORT
#include <simulator/sim_battle3d.h>
#else
enum SIM_Battle3DBiome {
    SIM_BATTLE3D_BIOME_PLAIN = 0,
    SIM_BATTLE3D_BIOME_FOREST = 1,
    SIM_BATTLE3D_BIOME_WATER = 2,
    SIM_BATTLE3D_BIOME_CAVE = 3,
    SIM_BATTLE3D_BIOME_SNOW = 4,
    SIM_BATTLE3D_BIOME_CITY = 5,
    SIM_BATTLE3D_BIOME_INDOORS = 6,
    SIM_BATTLE3D_BIOME_DISTORTION = 7,
    SIM_BATTLE3D_BIOME_COUNT = 8
};
enum SIM_Battle3DTimeOfDay {
    SIM_BATTLE3D_TOD_MORNING = 0,
    SIM_BATTLE3D_TOD_DAY = 1,
    SIM_BATTLE3D_TOD_EVENING = 2,
    SIM_BATTLE3D_TOD_NIGHT = 3
};
enum SIM_Battle3DWeather {
    SIM_BATTLE3D_WEATHER_CLEAR = 0,
    SIM_BATTLE3D_WEATHER_RAIN = 1,
    SIM_BATTLE3D_WEATHER_SUN = 2,
    SIM_BATTLE3D_WEATHER_HAIL = 3,
    SIM_BATTLE3D_WEATHER_SAND = 4,
    SIM_BATTLE3D_WEATHER_FOG = 5
};
#define SIM_BATTLE3D_MAX_BATTLERS 4
enum SIM_Battle3DAnimState {
    SIM_BATTLE3D_ANIM_IDLE = 0,
    SIM_BATTLE3D_ANIM_ATTACK_PHYS = 1,
    SIM_BATTLE3D_ANIM_ATTACK_SPEC = 2,
    SIM_BATTLE3D_ANIM_HIT = 3,
    SIM_BATTLE3D_ANIM_FAINT = 4,
    SIM_BATTLE3D_ANIM_CRY = 5
};
typedef struct SIM_Battle3DBattler {
    int visible;
    int isPlayer;
    float worldX;
    float worldY;
    float worldZ;
    float shadowRadius;
    float alpha;
    int species;
    int form;
    int isShiny;
    float yawDeg;
    float modelScale;
    int animState;
    float animTime;
    int animNonce;
    int use3dModel;
    float flashAmount;
    int statusCondition;
    float hitFlash;
    float lungeOffset[3];
    float hitTintColor[3]; // Wave 3: BDSP PokemonShaderCol elemental hit glow RGB
    float hitTintAmount;   // Wave 3: 0..1 elemental hit tint strength
    float seqOffset[3];    // Wave 10: BDSP PokemonMoveRelativePoke + PokemonSpMoveShake world offset
    float seqAnimSpeed;    // Wave 10: BDSP PokemonSetMotionSpeed (<0 = normal 1.0, 0.0 = freeze hitstop, 0.5 = slow-mo)
    int seqHidden;         // Wave 10: BDSP PokemonVisible / PokemonVisibleOther Shot-1/2 isolation hide flag
    float silhouetteAmount;// Gen 5 (BW2): 0..1 black silhouette fade (wild/trainer appear)
} SIM_Battle3DBattler;
typedef struct SIM_Battle3DFrame {
    int active;
    int biome;
    int timeOfDay;
    int weather;
    float alpha;
    float timeSec;
    float brightness;
    float camEye[3];
    float camTarget[3];
    float camFovDeg;
    float camAspect;
    SIM_Battle3DBattler battlers[SIM_BATTLE3D_MAX_BATTLERS];
    struct SIM_Battle3DActor {
        int visible;
        int kind;
        float worldX;
        float worldY;
        float worldZ;
        float yawDeg;
        float pitchDeg;
        float rollDeg;
        float scale;
        float alpha;
        int animState;
        float animTime;
        int animNonce;
        int attachActorIdx;
        int attachBoneKind;
        float attachOffset[3];
        int trainerId;
        int ballVariant;
        float silhouetteAmount;
        int trainerClass;
        int frameIndex;
    } actors[6];
    struct SIM_Battle3DBurst {
        int active;
        float worldX;
        float worldY;
        float worldZ;
        float progress;
        float radius;
        float color[3];
    } burst;
    int modelsEnabled;
    struct SIM_Battle3DVfx {
        int active;
        int kind;
        int moveType;
        float progress;
        float src[3];
        float dst[3];
        float color[3];
        float scale;
    } vfx[4];
    int moveAnimActive;    // Wave 3: 1 while a battle move animation script is running
    float bgTintColor[3];    // Wave 6: BDSP EffSpBackColSet arena/sky tint RGB
    float bgTintAmount;      // Wave 6: 0..1 backdrop tint blend
    float radialBlurAmount;  // Wave 6: 0..1 BDSP PostEffectRadialBlurSet radial blur
    int arenaId;             // Wave 7: 0 = default biome (0..7), >0 = specialized BDSP arena g<NNN>.glb
    struct SIM_Battle3DShuriken {
        int active;
        char prefab[48];     // Wave 9: exact BDSP prefab stem (e.g. "ew053_fire_ran", "ew085_beam01")
        float elapsed;       // seconds since ParticleCreate StartFrame
        float duration;      // seconds (EndFrame - StartFrame) / 30.0f
        float worldPos[3];   // world-space spawn position (or relative offset if attachBattler >= 0)
        float dir[3];        // normalized facing/travel direction (attacker -> defender)
        float scale;         // ParticleScale multiplier
        int attachBattler;   // 0..3 to follow live battler socket, -1 for worldPos
        int attachNode;      // 0=origin/feet, 2=mouth/jaw, 5=center/chest
        float startPos[3];   // Wave 10: spawn anchor at t0 (for world-space particle wakes along p0->p1)
        float endPos[3];     // Wave 10: spawn anchor at t1 (for world-space particle wakes along p0->p1)
    } shuriken[8];
    int gen5Mode;          // Gen 5 (BW2 / Platinum Reforged) battle mode active
    int gen5ArenaKind;     // Gen 5 BW2 arena kind (0=from biome, 1..24=specific stage)
} SIM_Battle3DFrame;
#define SIM_BATTLE3D_MAX_SHURIKEN 8
#define SIM_BATTLE3D_MAX_VFX 4
typedef struct SIM_Battle3DVfx SIM_Battle3DVfx;
enum SIM_Battle3DVfxKind {
    SIM_BATTLE3D_VFX_NONE = 0,
    SIM_BATTLE3D_VFX_PROJECTILE = 1,
    SIM_BATTLE3D_VFX_IMPACT = 2,
    SIM_BATTLE3D_VFX_STAT_UP = 3,
    SIM_BATTLE3D_VFX_STAT_DOWN = 4,
    SIM_BATTLE3D_VFX_SHINY_SPARKLE = 5,
    SIM_BATTLE3D_VFX_ABSORB_BEAM = 6,
    SIM_BATTLE3D_VFX_CATCH_STARS = 7
};
#define SIM_BATTLE3D_MAX_ACTORS 6
typedef struct SIM_Battle3DActor SIM_Battle3DActor;
enum SIM_Battle3DActorKind {
    SIM_BATTLE3D_ACTOR_NONE = 0,
    SIM_BATTLE3D_ACTOR_TRAINER_LUCAS = 1,
    SIM_BATTLE3D_ACTOR_TRAINER_DAWN = 2,
    SIM_BATTLE3D_ACTOR_POKEBALL = 3,
    SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER = 4
};
enum SIM_Battle3DTrainerAnim {
    SIM_BATTLE3D_TRANIM_WAIT = 0,
    SIM_BATTLE3D_TRANIM_THROW = 1,
    SIM_BATTLE3D_TRANIM_ADVENT = 2,
    SIM_BATTLE3D_TRANIM_LOSE = 3
};
#endif

#ifdef __cplusplus
extern "C" {
#endif

// TRUE when the BDSP HD-2D 3D battle scene is active (GPU wide layout,
// interactive run OR headless opt-in via SIM_FX_BDSP_BATTLE=1 or
// SIM_HEADLESS_INTERACTIVE_FX=1). Existing goldens stay byte-identical.
BOOL SIM_Battle3D_IsEnabled(void);

// Forward frame parameters to the Metal 3D battle arena renderer (no-op if disabled).
void SIM_Battle3D_SubmitFrame(const SIM_Battle3DFrame *frame);

// Clear the active 3D battle frame (call on battle teardown / sub-menu entry).
void SIM_Battle3D_Reset(void);

// Map Platinum BACKGROUND_* enum to enum SIM_Battle3DBiome.
int SIM_Battle3D_BiomeFromBackground(int background);

// TRUE when extracted BDSP 3D Pokemon models/arenas are allowed to render
// (app default ON when SIM_Battle3D_IsEnabled(); headless OFF unless SIM_FX_BDSP_MODELS=1).
BOOL SIM_Battle3D_ModelsEnabled(void);

// TRUE when a 3D .glb model is available for this species/form/shiny and models are enabled.
BOOL SIM_Battle3D_HasModelLoaded(int species, int form, int isShiny);

// TRUE when an extracted 3D .glb arena is available for this biome and models are enabled.
BOOL SIM_Battle3D_HasArenaLoaded(int biome);

// TRUE when an extracted 3D trainer/ball actor .glb is available and models are enabled.
BOOL SIM_Battle3D_HasActorLoaded(int kind);
BOOL SIM_Battle3D_GetActorHandPos(int actorIdx, int boneKind, float outPos[3]);
BOOL SIM_Battle3D_GetModelBBox(int species, int form, int isShiny, float outMin[3], float outMax[3]);
BOOL SIM_Battle3D_IsModelRenderReady(int species, int form, int isShiny);
int SIM_Battle3D_NormalizeForm(int species, int form);
BOOL SIM_Battle3D_HasOpponentTrainerReady(int trainerModelId);
BOOL SIM_Battle3D_GetActorSocketWorldPos(int actorIdx, int boneKind, int expectedNonce,
                                         float minAnimTime, const float localOffset[3],
                                         float outPos[3]);
float SIM_Battle3D_GetModelClipDuration(int species, int form, int isShiny, int animState);
BOOL SIM_Battle3D_Gen5Enabled(void);
void SIM_Battle3D_LockBattleMode(BOOL enteringBattle);
void SIM_Battle3D_SubmitGen5Sprite(int slot, const uint8_t *rgba, int w, int h, int footRow, float spriteScale);

#ifdef __cplusplus
}
#endif

#endif // PORT_SIM_BATTLE3D_H
