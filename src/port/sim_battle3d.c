// Game-side bridge to the Metal BDSP HD-2D 3D battle arena renderer.
// See include/port/sim_battle3d.h and subprojects/libntr/include/simulator/sim_battle3d.h.

#include "port/sim_battle3d.h"

#include <stdlib.h>

#ifdef SDK_PORT
#include <simulator/sim_headless.h>
#endif

#include "constants/battle/backgrounds.h"

#include "battle/battle_hud.h"
#include "port/sim_wide.h"

#ifdef SDK_PORT
extern void SIM_Battle3D_SetFrame(const SIM_Battle3DFrame *frame) __attribute__((weak));
extern void SIM_Battle3D_Clear(void) __attribute__((weak));
extern int SIM_Battle3D_IsSupported(void) __attribute__((weak));
#endif

BOOL SIM_Battle3D_IsEnabled(void)
{
    if (!SIM_Battle3D_IsSupported() || !SIM_Wide_IsWideLayout()) {
        return FALSE;
    }
    if (!BattleHud_IsEnabled()) {
        return FALSE;
    }
    return SIM_Battle3D_Gen5Enabled();
}

void SIM_Battle3D_SubmitFrame(const SIM_Battle3DFrame *frame)
{
#ifdef SDK_PORT
    if (frame == NULL || !SIM_Battle3D_IsEnabled()) {
        return;
    }
    if (SIM_Battle3D_SetFrame != NULL) {
        SIM_Battle3D_SetFrame(frame);
    }
#else
    (void)frame;
#endif
}

void SIM_Battle3D_Reset(void)
{
#ifdef SDK_PORT
    if (SIM_Battle3D_Clear != NULL) {
        SIM_Battle3D_Clear();
    }
#endif
}

int SIM_Battle3D_BiomeFromBackground(int background)
{
    switch (background) {
    case BACKGROUND_PLAIN:
        return SIM_BATTLE3D_BIOME_PLAIN;
    case BACKGROUND_FOREST:
        return SIM_BATTLE3D_BIOME_FOREST;
    case BACKGROUND_WATER:
        return SIM_BATTLE3D_BIOME_WATER;
    case BACKGROUND_MOUNTAIN:
    case BACKGROUND_CAVE_1:
    case BACKGROUND_CAVE_2:
    case BACKGROUND_CAVE_3:
        return SIM_BATTLE3D_BIOME_CAVE;
    case BACKGROUND_SNOW:
        return SIM_BATTLE3D_BIOME_SNOW;
    case BACKGROUND_CITY:
        return SIM_BATTLE3D_BIOME_CITY;
    case BACKGROUND_INDOORS_1:
    case BACKGROUND_INDOORS_2:
    case BACKGROUND_INDOORS_3:
    case BACKGROUND_AARON:
    case BACKGROUND_BERTHA:
    case BACKGROUND_FLINT:
    case BACKGROUND_LUCIAN:
    case BACKGROUND_CYNTHIA:
    case BACKGROUND_BATTLE_TOWER:
    case BACKGROUND_BATTLE_FACTORY:
    case BACKGROUND_BATTLE_ARCADE:
    case BACKGROUND_BATTLE_CASTLE:
    case BACKGROUND_BATTLE_HALL:
        return SIM_BATTLE3D_BIOME_INDOORS;
    case BACKGROUND_DISTORTION_WORLD:
        return SIM_BATTLE3D_BIOME_DISTORTION;
    default:
        return SIM_BATTLE3D_BIOME_PLAIN;
    }
}


#ifdef SDK_PORT
static BOOL sGen5ModeLocked = FALSE;
static BOOL sGen5ModeLockedValue = FALSE;

static BOOL Gen5HasAssets(void)
{
    return (SIM_Battle3D_Gen5AssetExists("manifest.json")
        && SIM_Battle3D_Gen5AssetExists("stages/plain_route.glb")) ? TRUE : FALSE;
}

static BOOL ComputeGen5Enabled(void)
{
    const char *env;
    if (!SIM_Battle3D_IsSupported() || !SIM_Wide_IsWideLayout()) {
        return FALSE;
    }
    env = getenv("SIM_GEN5_BATTLE");
    if (env != NULL && env[0] == '0') {
        return FALSE;
    }
    return Gen5HasAssets();
}

void SIM_Battle3D_LockBattleMode(void)
{
    sGen5ModeLockedValue = ComputeGen5Enabled();
    sGen5ModeLocked = TRUE;
}

void SIM_Battle3D_UnlockBattleMode(void)
{
    sGen5ModeLocked = FALSE;
}

BOOL SIM_Battle3D_Gen5Enabled(void)
{
    if (sGen5ModeLocked) {
        return sGen5ModeLockedValue;
    }
    return ComputeGen5Enabled();
}
#else
BOOL SIM_Battle3D_Gen5Enabled(void) { return FALSE; }
void SIM_Battle3D_LockBattleMode(void) {}
void SIM_Battle3D_UnlockBattleMode(void) {}
#endif
