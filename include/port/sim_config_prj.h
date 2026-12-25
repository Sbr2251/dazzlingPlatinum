#ifndef SIM_CONFIG_PRJ_H
#define SIM_CONFIG_PRJ_H

#include <nitro/types.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    BOOL enable60fps; // When true, unlock the framerate to 60fps
    BOOL enable60fpsSpeedFix; // When enabled, fixes things in the game that run at double speed due to being at 60fps
	BOOL enableAsserts; //Should asserts cause a communication error?
    BOOL breakDebuggerOnGfAssert; // When true, break the debugger when a GF_ASSERT fails
    BOOL megaCinematicShort; // Mega cinematic: false = full (~4.5s), true = short
    BOOL hiResText; // Hi-res dialogue text overlay prototype (hiresui); false = DS text only
    BOOL overworldCinematics; // Overworld cinematics (lane cine): scripted field-camera moves; true = on

	// Cheats section
	BOOL walkThroughWalls; // When enabled, allows the player to walk through walls
    BOOL disableRandomEncounters; // When enabled, all random encounters are turned off
    BOOL runFromTrainerBattles; // When enabled, allows running away from trainer battles
    BOOL battleInstantAnimations; // Battle Engine fast mode: skip text/gauge/move-animation waits (docs/battle_engine.md)
    BOOL battleFastPacing; // perf-game-cache hook: shorten non-link waits and update gauges at 60 Hz
    BOOL fieldFastRebuild; // fieldkeep: collapse already-ready FieldMap Init/Exit states into one frame (same teardown/rebuild, fewer idle frames)
    BOOL arenaContext; // Lane arena: battle arena takes the overworld time of day, weather and terrain as lighting/tint
    BOOL particleBoost; // Lane particles: GPU child sparkles for live SPL particles
    int particleBoostDensity; // Lane particles: child sparkles per live particle, 0-8
    BOOL weatherLightning; // Lane arena: lightning flashes in thunderstorm weather, field and battle
    BOOL sceneLights; // Lane lighting: per-pixel point lights in the G3 shader (move lights, ambient/key)
    BOOL spriteRimLight; // Lane lighting: thin bright edge on battle sprites from the key light
    BOOL fieldTerrainCulling; // skip verified terrain blocks the camera and shadows cannot reach; false draws the whole ring
    int fieldLoadRadius; // loaded land-block window width (2 = DS 2x2, 3 = 3x3, 5 = Gen 5 5x5); app default 5
    BOOL debugWideCamera; // fx-wide: 16:9 aspect, zoomed-out field camera so the extra loaded blocks are visible
    BOOL gen5FieldCamera; // Gen 5 depth field camera framing; app default TRUE, headless FALSE unless SIM_FX_GEN5_CAMERA=1
    BOOL battleHud; // battlehud: battle menus mirrored on the top screen; app default on, headless off unless SIM_FX_BATTLEHUD=1
    BOOL battleHudStyleHd; // bdsp-parity: BattleHudStyle=hd|pixel (TRUE = hd, FALSE = pixel); default hd when supported, headless pixel unless SIM_FX_HUDHD=1
    BOOL weatherFx; // Lane weather: fog/shafts/heat/rain/lightning post effects (GPU only)
    BOOL remasteredGraphics; // HD-2D remaster: field sun shadows, material water, night lights, tilt-shift; app default TRUE, headless FALSE unless SIM_FX_REMASTER=1
    BOOL waterReflections; // Lane weather: pixelated water reflections + shoreline foam (GPU only)
    BOOL battleSpriteSizingHeight; // BDSP per-species sprite height sizing; app default TRUE (height), headless FALSE unless SIM_FX_BDSP_SIZING=1
    BOOL followerEnabled; // Following Pokemon (HGSS): lead party Pokemon walks behind the player; app default TRUE, headless FALSE unless SIM_FX_FOLLOWER=1
    BOOL liveReload; // live reload: poll the map, camera, script and text files about once a second and rebuild the field in place when they change; off by default, SIM_LIVE_RELOAD=1 wins
    BOOL phenomenaEnabled; // BW2 Phenomena: rustling grass, dust clouds, rippling water, flying shadows; app default TRUE, headless FALSE unless SIM_FX_PHENOMENA=1
} SIM_Config_prj_type;

// True when the game runs logic at 60 Hz AND time-based quantities must be
// halved to keep real-time speed identical to 30 Hz logic (fps60 lane).
// This is the single predicate every 60 fps speed fix uses, so the two
// config flags are never re-checked ad-hoc at call sites.
BOOL SIM_Config_prj_DoubleStep(void);
BOOL SIM_Config_prj_BattleFastPacing(void); // perf-game-cache hook
// fx-wide / Gen 5 camera: effective values after the headless rule (under
// SIM_HEADLESS the load radius stays 2, the wide camera stays off, and the
// Gen 5 depth camera stays off unless SIM_FX_GEN5_CAMERA=1 / SIM_FX_WIDE=1 /
// SIM_FX_WIDE_CAMERA=1 is set, so existing golden screenshots stay identical).
BOOL SIM_Config_prj_FieldTerrainCulling(void);
int SIM_Config_prj_FieldLoadRadius(void);
BOOL SIM_Config_prj_DebugWideCamera(void);
BOOL SIM_Config_prj_Gen5FieldCamera(void);
BOOL SIM_Config_prj_FollowerEnabled(void);
BOOL SIM_Config_prj_PhenomenaEnabled(void);
// SIM_LIVE_RELOAD=1 or =0 wins over the file. Lockstep never polls, so a
// control run stays deterministic whatever this says; the reload_map
// command is how a test asks.
BOOL SIM_Config_prj_LiveReload(void);
// HD-2D remaster gate, cheap enough to ask every field frame: the
// environment is parsed once, while the config field itself stays live so
// the Options toggle lands on the first frame back in the field.
// SIM_FX_REMASTER=0 or =1 wins outright over the file and over headless.
// Headless without that exact =1 is always off, SIM_HEADLESS_INTERACTIVE_FX
// included, because the golden screenshots have to stay byte-identical.
BOOL SIM_Config_prj_RemasteredGraphics(void);
void SIM_Config_prj_LoadDefaults(SIM_Config_prj_type * aConfig);
BOOL SIM_Config_prj_LoadConfigFile(SIM_Config_prj_type * aConfig);
void SIM_Config_prj_SaveConfigFile(SIM_Config_prj_type * aConfig);
void SIM_Config_prj_init();
SIM_Config_prj_type * SIM_Config_prj_GetConfig();

#ifdef __cplusplus
}
#endif

#endif