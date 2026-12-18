#include "fx_weather.h"
#include <nitro.h>
#include <stdlib.h>
#include <simulator/sim_weather.h>
#include "constants/fieldmap.h"
#include "constants/overworld_weather.h"
#include "port/sim_config_prj.h"

// Feature gates follow the arena lane pattern: under SIM_HEADLESS a
// feature is off unless SIM_FX_WEATHER / SIM_FX_WATER is "1"; otherwise
// the sim_config_prj.ini value decides. The environment half is cached
// because the field asks every frame now; the config fields stay live so
// Options toggles take effect on return to the field.
static int EnvFlag(const char *name)
{
    const char *env = getenv(name);
    if (env == NULL || env[0] == 0) {
        return -1;
    }
    return env[0] != '0' ? 1 : 0;
}
static BOOL FxEnabled(int configValue, int env)
{
    static int sHeadless = -1;
    if (sHeadless < 0) {
        const char *headless = getenv("SIM_HEADLESS");
        const char *interactiveFx = getenv("SIM_HEADLESS_INTERACTIVE_FX");
        BOOL allowInteractive = (interactiveFx != NULL && interactiveFx[0] != 0 && interactiveFx[0] != '0');
        sHeadless = (!allowInteractive && headless != NULL && headless[0] != 0 && headless[0] != '0') ? 1 : 0;
    }
    if (sHeadless) {
        return env == 1 ? TRUE : FALSE;
    }
    if (env >= 0) {
        return env == 1 ? TRUE : FALSE;
    }
    return configValue ? TRUE : FALSE;
}
BOOL FxWeather_WeatherFxEnabled(void)
{
    static int sEnv = -2;
    if (sEnv == -2) {
        sEnv = EnvFlag("SIM_FX_WEATHER");
    }
    return FxEnabled(SIM_Config_prj_GetConfig()->weatherFx, sEnv);
}
BOOL FxWeather_WaterReflectionsEnabled(void)
{
    static int sEnv = -2;
    if (sEnv == -2) {
        sEnv = EnvFlag("SIM_FX_WATER");
    }
    return FxEnabled(SIM_Config_prj_GetConfig()->waterReflections, sEnv);
}

// The map mood FxWeather_OnMapChange picked, kept around for the remaster.
// It gets recorded whether or not the weather pass runs: under
// SIM_HEADLESS with only SIM_FX_REMASTER=1 the pass stays off, but a rainy
// map still has to suppress its night fireflies.
static int sBaseMap = -1;
static int sBaseKind = 0;
static float sBaseIntensity = 0.0f;
static u16 sBaseWeather = OVERWORLD_WEATHER_CLEAR;

// The feature gates the last arbitration was applied under, so a per-frame
// sync only talks to the simulator when something actually moved.
static int sAppliedGates = -1;
// Whether a remaster frame will actually render on this map, as the
// field last told the sync. The config flag alone isn't that: the
// Distortion World never arms, GL has no scene passes, and the GPU
// backend bypasses above internal scale 6, and none of those should
// lose the colour-mask water or canopy shafts to a replacement that
// isn't running. Map changes reuse the last field frame's answer;
// the next sync, before any draw, corrects it.
static BOOL sRemasterActive = FALSE;

static void FxWeather_ApplyArbitration(void)
{
    BOOL remaster = sRemasterActive;
    BOOL weatherFx = FxWeather_WeatherFxEnabled();
    BOOL water = FxWeather_WaterReflectionsEnabled();
    int kind = 0;
    float intensity = 0.0f;

    sAppliedGates = (remaster ? 1 : 0) | (weatherFx ? 2 : 0) | (water ? 4 : 0);

    if (weatherFx) {
        kind = sBaseKind;
        intensity = sBaseIntensity;
    }

    // Kind 4 is the screen-space canopy shaft pass. With the remaster on,
    // dapples and fireflies are world-space scene passes instead, so the
    // shafts would just beam a second, pasted-on canopy over the real one.
    // Real weather and the bespoke route auras (kinds 1-3, 5-8) stay: the
    // remaster modifies its own preset around them rather than replacing
    // fog, rain, heat haze, or the rift and Everspring moods.
    if (remaster && kind == 4) {
        kind = 0;
        intensity = 0.0f;
    }
    SIM_Weather_Set(kind, intensity);

    // The remaster shades water from an exact material mask, which is the
    // thing the generic blue-colour mask always wanted to be. Running both
    // would ripple Canalave's blue roofs and Jubilife's night streets on
    // top of correct water, so the colour pass stays off while it runs.
    //
    // Dry / snow routes get no colour water pass either: under night-indigo
    // lighting their snow and grass satisfy the generic blue-dominant water
    // mask and would reflect. Route 218 (Everspring), Canalave City, and
    // Verity Bluffs already have bespoke animated fldtanime.narc
    // ocean/river/waterfall surfaces; under the generic screen-space
    // blue-hue water pass, Canalave's blue roofs, doors, stone plazas, and
    // Spiral Tower base ripple like water, and Verity Bluffs' sandstone
    // road and stone bridge turn into liquid ocean at night.
    BOOL dryRoute = sBaseMap == MAP_HEADER_ROUTE_206 || sBaseMap == MAP_HEADER_ROUTE_207
        || sBaseMap == MAP_HEADER_ROUTE_216 || sBaseMap == MAP_HEADER_ROUTE_217
        || sBaseMap == MAP_HEADER_ROUTE_218 || sBaseMap == MAP_HEADER_CANALAVE_CITY
        || sBaseMap == MAP_HEADER_VERITY_BLUFFS;
    SIM_Water_Set((water && !remaster && !dryRoute) ? 1 : 0);
}

void FxWeather_OnMapChange(int mapHeaderID, u16 weather)
{
    int kind = 0;
    float intensity = 0.0f;
    // Map mood first: Eterna Forest gets canopy light shafts on a
    // clear day, Route 218 (Everspring Sanctuary) gets bioluminescent
    // fairy spores & subtle twilight aura, Routes 222/223 get the violet
    // rift aura (kind 7), Routes 215/216 get light rain / snow motes
    // (kind 8), Route 217 keeps only its stock blizzard, Stark Mountain /
    // ashfall areas get heat haze.
    if (mapHeaderID == MAP_HEADER_ETERNA_FOREST) {
        // The forest now has a modeled canopy. Limit the additive shafts
        // to 6% peak brightness over the path (shader multiplier 0.6).
        kind = 4; intensity = 0.10f;
    } else if (mapHeaderID == MAP_HEADER_ETERNA_FOREST_OUTSIDE) {
        kind = 4; intensity = 0.8f;
    } else if (mapHeaderID == MAP_HEADER_ROUTE_218) {
        kind = 6; intensity = 0.75f;
    } else if (mapHeaderID == MAP_HEADER_ROUTE_223) {
        // Violet Rift Coast & Sea-Sky Aura: full strength at the rift sea.
        kind = 7; intensity = 0.80f;
    } else if (mapHeaderID == MAP_HEADER_ROUTE_222) {
        // Violet-lit coast: the rift glow cast westward, gentler.
        kind = 7; intensity = 0.55f;
    } else if (mapHeaderID == MAP_HEADER_ROUTE_215) {
        // Flooded lowland: light rain streaks + gentle cool vignette,
        // capped so the lowland stays crisp and moody, never grey-green.
        kind = 8; intensity = 0.30f;
    } else if (mapHeaderID == MAP_HEADER_ROUTE_216) {
        // Teo's Memorial Ridge: very gentle snow motes so the ridge stays
        // razor-sharp by day and night.
        kind = 8; intensity = 0.25f;
    } else if (mapHeaderID == MAP_HEADER_ROUTE_217) {
        // Indra's camp: Platinum's stock heavy blizzard already runs here;
        // stacking kind 8 on top whited the screen out. No SDL3 pass, so
        // the dark-violet tent and lantern cut crisply through the snow.
        kind = 0; intensity = 0.0f;
    } else if (mapHeaderID == MAP_HEADER_STARK_MOUNTAIN_OUTSIDE || mapHeaderID == MAP_HEADER_STARK_MOUNTAIN_ROOM_1
        || mapHeaderID == MAP_HEADER_STARK_MOUNTAIN_ROOM_2 || mapHeaderID == MAP_HEADER_STARK_MOUNTAIN_ROOM_3
        || weather == OVERWORLD_WEATHER_SLOW_ASHFALL) {
        kind = 5; intensity = 0.75f;
    } else if (weather == OVERWORLD_WEATHER_THUNDERSTORM) {
        kind = 3; intensity = 0.9f;
    } else if (weather == OVERWORLD_WEATHER_RAINING || weather == OVERWORLD_WEATHER_HEAVY_RAIN) {
        kind = 2; intensity = weather == OVERWORLD_WEATHER_HEAVY_RAIN ? 0.9f : 0.65f;
    } else if (weather == OVERWORLD_WEATHER_FOG || weather == OVERWORLD_WEATHER_DEEP_FOG) {
        kind = 1; intensity = weather == OVERWORLD_WEATHER_DEEP_FOG ? 0.9f : 0.6f;
    } else if (weather == OVERWORLD_WEATHER_CLOUDY) {
        kind = 1; intensity = 0.3f;
    }
    sBaseMap = mapHeaderID;
    sBaseKind = kind;
    sBaseIntensity = intensity;
    sBaseWeather = weather;
    FxWeather_ApplyArbitration();
}

void FxWeather_SyncMap(int mapHeaderID, u16 weather, BOOL remasterActive)
{
    int gates;

    sRemasterActive = remasterActive;

    if (mapHeaderID != sBaseMap || weather != sBaseWeather) {
        FxWeather_OnMapChange(mapHeaderID, weather);
        return;
    }

    gates = (sRemasterActive ? 1 : 0)
        | (FxWeather_WeatherFxEnabled() ? 2 : 0)
        | (FxWeather_WaterReflectionsEnabled() ? 4 : 0);
    if (gates != sAppliedGates) {
        FxWeather_ApplyArbitration();
    }
}

void FxWeather_GetBaseMood(int *kind, float *intensity)
{
    *kind = sBaseKind;
    *intensity = sBaseIntensity;
}
