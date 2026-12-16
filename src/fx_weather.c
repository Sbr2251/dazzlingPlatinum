#include "fx_weather.h"
#include <nitro.h>
#include <stdlib.h>
#include <string.h>
#include <simulator/sim_remaster.h>
#include <simulator/sim_weather.h>
#include "constants/fieldmap.h"
#include "constants/overworld_weather.h"
#include "map_header.h"
#include "port/sim_config_prj.h"
#include "rtc.h"

// Feature gates follow the arena lane pattern: under SIM_HEADLESS a
// feature is off unless SIM_FX_WEATHER / SIM_FX_WATER is "1"; otherwise
// the sim_config_prj.ini value decides.
static int EnvFlag(const char *name)
{
    const char *env = getenv(name);
    if (env == NULL || env[0] == 0) {
        return -1;
    }
    return env[0] != '0' ? 1 : 0;
}
static BOOL FxEnabled(int configValue, const char *envName)
{
    static int sHeadless = -1;
    int env;
    if (sHeadless < 0) {
        const char *headless = getenv("SIM_HEADLESS");
        const char *interactiveFx = getenv("SIM_HEADLESS_INTERACTIVE_FX");
        BOOL allowInteractive = (interactiveFx != NULL && interactiveFx[0] != 0 && interactiveFx[0] != '0');
        sHeadless = (!allowInteractive && headless != NULL && headless[0] != 0 && headless[0] != '0') ? 1 : 0;
    }
    env = EnvFlag(envName);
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
    return FxEnabled(SIM_Config_prj_GetConfig()->weatherFx, "SIM_FX_WEATHER");
}
BOOL FxWeather_WaterReflectionsEnabled(void)
{
    return FxEnabled(SIM_Config_prj_GetConfig()->waterReflections, "SIM_FX_WATER");
}

// The map mood FxWeather_OnMapChange picked, kept around so the per-frame
// remaster hook can tell a real storm from clear skies without the weather
// value in hand. It gets recorded whether or not the weather pass runs:
// under SIM_HEADLESS with only SIM_FX_REMASTER=1 the pass stays off, but a
// rainy map still has to suppress its night fireflies.
static int sBaseMap = -1;
static int sBaseKind = 0;
static float sBaseIntensity = 0.0f;
static u16 sBaseWeather = OVERWORLD_WEATHER_CLEAR;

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
    FxWeather_UpdateRemaster(mapHeaderID, GetTimeOfDay());
    // Dry / snow routes get no water pass: under night-indigo lighting their
    // snow and grass satisfy the generic blue-dominant water mask and would
    // reflect. Route 218 (Everspring), Canalave City, and Verity Bluffs already
    // have bespoke animated fldtanime.narc ocean/river/waterfall surfaces; under
    // the generic screen-space blue-hue water pass, Canalave's blue roofs,
    // doors, stone plazas, and Spiral Tower base ripple like water, and Verity
    // Bluffs' sandstone road and stone bridge turn into liquid ocean at night.
    BOOL dryRoute = mapHeaderID == MAP_HEADER_ROUTE_206 || mapHeaderID == MAP_HEADER_ROUTE_207
        || mapHeaderID == MAP_HEADER_ROUTE_216 || mapHeaderID == MAP_HEADER_ROUTE_217
        || mapHeaderID == MAP_HEADER_ROUTE_218 || mapHeaderID == MAP_HEADER_CANALAVE_CITY
        || mapHeaderID == MAP_HEADER_VERITY_BLUFFS
        || mapHeaderID == MAP_HEADER_JUBILIFE_CITY || mapHeaderID == MAP_HEADER_OREBURGH_CITY
        || mapHeaderID == MAP_HEADER_ETERNA_CITY || mapHeaderID == MAP_HEADER_HEARTHOME_CITY
        || mapHeaderID == MAP_HEADER_VEILSTONE_CITY;
    SIM_Water_Set((FxWeather_WaterReflectionsEnabled() && !dryRoute) ? 1 : 0);
}

// HD-2D remaster (fx_remaster lane). The game owns what the scene is -- the
// time of day, the biome, whether the player is under a roof -- and the GPU
// backend owns how that looks, so all this does is pick a preset and hand it
// over. Numbers are deliberately gentle: these passes sit on top of the
// original DS art, the Gen 5 camera, the skybox and the weather pass, and a
// grade that looks rich on its own turns to soup stacked on all four.

// MapHeader_IsOutdoors answers a gameplay question, not a visual one. Sinnoh
// files its lakes, its forests and Floaroma Meadow under MAP_TYPE_CAVE to get
// the escape-rope and encounter rules right, and taken literally that puts
// Eterna Forest indoors: no sun, no dapples, no fireflies. These maps are
// open to the sky, so the remaster treats them that way.
static BOOL RemasterIsOutdoors(int mapHeaderID)
{
    if (MapHeader_IsOutdoors((enum MapHeaderID)mapHeaderID)) {
        return TRUE;
    }

    switch (mapHeaderID) {
    case MAP_HEADER_ETERNA_FOREST:
    case MAP_HEADER_FULLMOON_ISLAND_FOREST:
    case MAP_HEADER_NEWMOON_ISLAND:
    case MAP_HEADER_NEWMOON_ISLAND_FOREST:
    case MAP_HEADER_FLOAROMA_MEADOW:
    case MAP_HEADER_LAKE_VERITY:
    case MAP_HEADER_LAKE_VERITY_LOW_WATER:
    case MAP_HEADER_LAKE_VALOR:
    case MAP_HEADER_LAKE_VALOR_DRAINED:
    case MAP_HEADER_LAKE_ACUITY:
    case MAP_HEADER_LAKE_ACUITY_LOW_WATER:
    case MAP_HEADER_SENDOFF_SPRING:
        return TRUE;
    default:
        return FALSE;
    }
}

// 0 normal/town/route, 1 forest, 2 coast/water, 3 snow. Only listed maps get
// a biome, and only outdoors, so a Snowpoint house never picks up snow
// sparkle and the inside of Iron Island never looks like a coastline.
static int RemasterBiome(int mapHeaderID, BOOL outdoors)
{
    if (!outdoors) {
        return 0;
    }

    switch (mapHeaderID) {
    case MAP_HEADER_ETERNA_FOREST:
    case MAP_HEADER_ETERNA_FOREST_OUTSIDE:
    case MAP_HEADER_VERITY_BLUFFS:
    case MAP_HEADER_FULLMOON_ISLAND_FOREST:
    case MAP_HEADER_NEWMOON_ISLAND_FOREST:
    case MAP_HEADER_FLOAROMA_MEADOW:
    case MAP_HEADER_TROPHY_GARDEN:
    case MAP_HEADER_AMITY_SQUARE:
    case MAP_HEADER_GREAT_MARSH_1:
    case MAP_HEADER_GREAT_MARSH_2:
    case MAP_HEADER_GREAT_MARSH_3:
    case MAP_HEADER_GREAT_MARSH_4:
    case MAP_HEADER_GREAT_MARSH_5:
    case MAP_HEADER_GREAT_MARSH_6:
    case MAP_HEADER_ROUTE_205_NORTH:
    case MAP_HEADER_ROUTE_210_SOUTH:
    case MAP_HEADER_ROUTE_210_NORTH:
    case MAP_HEADER_ROUTE_214:
        return 1;
    case MAP_HEADER_CANALAVE_CITY:
    case MAP_HEADER_SUNYSHORE_CITY:
    case MAP_HEADER_SANDGEM_TOWN:
    case MAP_HEADER_FIGHT_AREA:
    case MAP_HEADER_RESORT_AREA:
    case MAP_HEADER_IRON_ISLAND:
    case MAP_HEADER_FULLMOON_ISLAND:
    case MAP_HEADER_NEWMOON_ISLAND:
    case MAP_HEADER_LAKE_VERITY:
    case MAP_HEADER_LAKE_VERITY_LOW_WATER:
    case MAP_HEADER_LAKE_VALOR:
    case MAP_HEADER_LAKE_VALOR_DRAINED:
    case MAP_HEADER_VERITY_LAKEFRONT:
    case MAP_HEADER_VALOR_LAKEFRONT:
    case MAP_HEADER_SENDOFF_SPRING:
    case MAP_HEADER_SPRING_PATH:
    case MAP_HEADER_SEABREAK_PATH:
    case MAP_HEADER_ROUTE_213:
    case MAP_HEADER_ROUTE_218:
    case MAP_HEADER_ROUTE_219:
    case MAP_HEADER_ROUTE_220:
    case MAP_HEADER_ROUTE_221:
    case MAP_HEADER_ROUTE_222:
    case MAP_HEADER_ROUTE_223:
    case MAP_HEADER_ROUTE_226:
    case MAP_HEADER_ROUTE_229:
    case MAP_HEADER_ROUTE_230:
        return 2;
    case MAP_HEADER_SNOWPOINT_CITY:
    case MAP_HEADER_LAKE_ACUITY:
    case MAP_HEADER_LAKE_ACUITY_LOW_WATER:
    case MAP_HEADER_ACUITY_LAKEFRONT:
    case MAP_HEADER_MT_CORONET_OUTSIDE_NORTH:
    case MAP_HEADER_MT_CORONET_OUTSIDE_SOUTH:
    case MAP_HEADER_ROUTE_216:
    case MAP_HEADER_ROUTE_217:
        return 3;
    default:
        return 0;
    }
}

// Fireflies and dapples belong to the remaster rather than to the weather, so
// SIM_FX_REMASTER=1 brings them along in a headless shot that never asked for
// SIM_FX_WEATHER. An explicit WeatherFx=false or SIM_FX_WEATHER=0 still wins:
// turning the weather post effects off shouldn't leave motes drifting around.
static BOOL RemasterAmbientEnabled(void)
{
    int env = EnvFlag("SIM_FX_WEATHER");
    if (!SIM_Config_prj_Hd2dRemasterEnabled() || env == 0) {
        return FALSE;
    }
    return env == 1 || SIM_Config_prj_GetConfig()->weatherFx;
}

// Weather the stock game already draws itself picks kind 0 above, which would
// otherwise read as a clear night. Route 217 is the sharp case: it opts out of
// the SDL3 pass on purpose so Indra's lantern cuts through the blizzard, and
// fireflies in that blizzard would undo the whole point. The snow biome covers
// the same ground for a resumed save, where Continue never told us the weather.
static BOOL RemasterAmbientBlocked(int mapHeaderID, int biome, u16 weather)
{
    if (biome == 3 || mapHeaderID == MAP_HEADER_ROUTE_228
        || mapHeaderID == MAP_HEADER_SPEAR_PILLAR || mapHeaderID == MAP_HEADER_SPEAR_PILLAR_DISTORTED
        || mapHeaderID == MAP_HEADER_SPEAR_PILLAR_DIALGA || mapHeaderID == MAP_HEADER_SPEAR_PILLAR_PALKIA) {
        return TRUE;
    }

    switch (weather) {
    case OVERWORLD_WEATHER_SNOWING:
    case OVERWORLD_WEATHER_HEAVY_SNOW:
    case OVERWORLD_WEATHER_BLIZZARD:
    case OVERWORLD_WEATHER_HAILING:
    case OVERWORLD_WEATHER_SANDSTORM:
    case OVERWORLD_WEATHER_SLOW_ASHFALL:
    case OVERWORLD_WEATHER_SPIRITS:
    case OVERWORLD_WEATHER_DARK_FLASH:
    case OVERWORLD_WEATHER_RIFT_MIST:
        return TRUE;
    default:
        return FALSE;
    }
}

// One weather pass, so something has to win. Real weather keeps the pass
// whenever it has it -- fog, rain, a thunderstorm, heat haze, the rift and
// Everspring auras, the rain/snow motes -- and the ambient kinds only fill the
// clear skies those leave behind. Canopy shafts are ambient too, so they give
// way after dark instead of beaming sun through Eterna Forest at midnight.
static void RemasterApplyWeather(int mapHeaderID, int timeOfDay, BOOL outdoors, int biome)
{
    // A map FxWeather_OnMapChange never ran for (a resumed save, a Distortion
    // World zone change) inherits nothing from whatever map came before it.
    int baseKind = mapHeaderID == sBaseMap ? sBaseKind : 0;
    float baseIntensity = mapHeaderID == sBaseMap ? sBaseIntensity : 0.0f;
    u16 weather = mapHeaderID == sBaseMap ? sBaseWeather : OVERWORLD_WEATHER_CLEAR;
    int kind = 0;
    float intensity = 0.0f;

    if (FxWeather_WeatherFxEnabled()) {
        kind = baseKind;
        intensity = baseIntensity;
    }

    if (outdoors && RemasterAmbientEnabled() && (baseKind == 0 || baseKind == 4)
        && !RemasterAmbientBlocked(mapHeaderID, biome, weather)) {
        if (timeOfDay == TIMEOFDAY_NIGHT || timeOfDay == TIMEOFDAY_LATE_NIGHT) {
            kind = 9; // drifting fireflies, thickest under a canopy
            intensity = biome == 1 ? 0.75f : 0.60f;
        } else if (mapHeaderID == MAP_HEADER_VERITY_BLUFFS) {
            kind = 4; intensity = 0.30f; // gentle dapples through the bluff trees
        } else if (baseKind == 4) {
            // Eterna Forest keeps its tuned 0.10 (0.8 outside) rather than a
            // remaster-wide guess, including when only the remaster is on.
            kind = 4; intensity = baseIntensity;
        }
    }

    SIM_Weather_Set(kind, intensity);
}

void FxWeather_UpdateRemaster(int mapHeaderID, int timeOfDay)
{
    SIM_RemasterState state;
    BOOL outdoors;
    int biome;

    // The headless set_weather command can hand over -1, and
    // MapHeader_IDBoundsCheck only guards the top end, so a negative map would
    // read off the front of sMapHeaders.
    if (mapHeaderID < 0 || mapHeaderID >= MAP_HEADER_COUNT) {
        SIM_Remaster_Clear();
        RemasterApplyWeather(mapHeaderID, timeOfDay, FALSE, 0);
        return;
    }
    if (timeOfDay < TIMEOFDAY_MORNING || timeOfDay > TIMEOFDAY_LATE_NIGHT) {
        timeOfDay = TIMEOFDAY_DAY;
    }

    outdoors = RemasterIsOutdoors(mapHeaderID);
    biome = RemasterBiome(mapHeaderID, outdoors);

    if (!SIM_Config_prj_Hd2dRemasterEnabled()) {
        SIM_Remaster_Clear();
        RemasterApplyWeather(mapHeaderID, timeOfDay, outdoors, biome);
        return;
    }

    memset(&state, 0, sizeof(state));
    state.enabled = 1;
    state.outdoors = outdoors ? 1 : 0;
    state.timeOfDay = timeOfDay;
    state.biome = biome;

    if (!outdoors) {
        // No sun to march a shadow away from and no distance for haze to eat,
        // so an interior is mostly contact shading plus a little bloom on the
        // lamps. The tilt-shift stays near zero: a Pokemon Center is small
        // enough that edge blur reads as a dirty lens.
        state.sunDirX = 0.35f; state.sunDirY = -0.55f;
        state.shadowStrength = 0.16f;
        state.aoStrength = 0.36f;
        state.bloomStrength = 0.34f; state.bloomThreshold = 0.78f;
        state.dofStrength = 0.06f;
        state.hazeStrength = 0.04f;
        state.gradeWarmth = 0.06f;
        state.contrast = 1.04f; state.saturation = 1.05f;
        state.nightGlow = 0.15f;
        state.hazeR = 0.92f; state.hazeG = 0.90f; state.hazeB = 0.86f;
    } else {
        switch (timeOfDay) {
        case TIMEOFDAY_MORNING:
            // Low sun in the east, so shadows fall back to the west and the
            // haze is still cool rather than golden.
            state.sunDirX = -0.68f; state.sunDirY = -0.45f;
            state.shadowStrength = 0.44f;
            state.aoStrength = 0.46f;
            state.bloomStrength = 0.22f; state.bloomThreshold = 0.90f;
            state.dofStrength = 0.20f;
            state.hazeStrength = 0.16f;
            state.gradeWarmth = 0.18f;
            state.contrast = 1.05f; state.saturation = 1.06f;
            state.nightGlow = 0.0f;
            state.hazeR = 0.86f; state.hazeG = 0.92f; state.hazeB = 0.98f;
            break;
        case TIMEOFDAY_TWILIGHT:
            // The hour this whole lane exists for: the longest, softest
            // shadows of the day, amber distance, and the lamps starting to
            // come on before the sky has finished going out.
            state.sunDirX = 0.80f; state.sunDirY = -0.35f;
            state.shadowStrength = 0.50f;
            state.aoStrength = 0.48f;
            state.bloomStrength = 0.46f; state.bloomThreshold = 0.72f;
            state.dofStrength = 0.22f;
            state.hazeStrength = 0.22f;
            state.gradeWarmth = 0.55f;
            state.contrast = 1.07f; state.saturation = 1.08f;
            state.nightGlow = 0.45f;
            state.hazeR = 0.98f; state.hazeG = 0.68f; state.hazeB = 0.46f;
            break;
        case TIMEOFDAY_NIGHT:
        case TIMEOFDAY_LATE_NIGHT:
            // Moonlight doesn't cast much, so the contact shading carries the
            // depth and the bloom threshold drops far enough for windows and
            // street lamps to be the brightest things in frame.
            state.sunDirX = -0.40f; state.sunDirY = -0.58f;
            state.shadowStrength = 0.26f;
            state.aoStrength = 0.48f;
            state.bloomStrength = 0.68f; state.bloomThreshold = 0.58f;
            state.dofStrength = 0.20f;
            state.hazeStrength = 0.20f;
            state.gradeWarmth = -0.38f;
            state.contrast = 1.06f; state.saturation = 1.05f;
            state.nightGlow = 0.90f;
            state.hazeR = 0.14f; state.hazeG = 0.19f; state.hazeB = 0.36f;
            break;
        case TIMEOFDAY_DAY:
        default:
            // Platinum's daylight is flat noon. A slightly warm, slightly low
            // sun gives the diorama its modeling without pretending every
            // afternoon is a sunset.
            state.sunDirX = 0.52f; state.sunDirY = -0.62f;
            state.shadowStrength = 0.42f;
            state.aoStrength = 0.46f;
            state.bloomStrength = 0.22f; state.bloomThreshold = 0.91f;
            state.dofStrength = 0.18f;
            state.hazeStrength = 0.14f;
            state.gradeWarmth = 0.22f;
            state.contrast = 1.06f; state.saturation = 1.08f;
            state.nightGlow = 0.0f;
            state.hazeR = 0.88f; state.hazeG = 0.94f; state.hazeB = 1.00f;
            break;
        }
    }

    SIM_Remaster_Set(&state);
    RemasterApplyWeather(mapHeaderID, timeOfDay, outdoors, biome);
}
