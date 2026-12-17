#include "fx_remaster.h"

#include <math.h>
#include <nitro.h>
#include <string.h>

#include <simulator/sim_remaster.h>

#include "constants/fieldmap.h"
#include "constants/overworld_weather.h"
#include "constants/rtc.h"

#include "map_header.h"
#include "port/sim_config_prj.h"

// HD-2D remaster presets (fx_remaster lane). The game owns what the scene is
// -- the time of day, the biome, whether the player is under a roof, the
// weather -- and the GPU backend owns how that looks, so all this does is pick
// a preset and hand it over.
//
// The numbers are deliberately restrained. These passes sit on top of the
// original DS art, the Gen 5 camera, the skybox and the weather pass; the
// first remaster attempt (feat/hd2d-remaster-visuals) read washed-out and
// noisy because every pass was turned up at once. So: crisp contrast and
// saturation caps (<= 1.06 / <= 1.08), no outdoor haze except a faint touch
// at midday, bloom that only catches real highlights by day, and the sun
// placed so shadows fall away from the top-down camera (north-west by day)
// where they read as depth instead of dirt.

BOOL FxRemaster_Enabled(void)
{
    return SIM_Config_prj_RemasteredGraphicsEnabled();
}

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

enum RemasterBiome {
    BIOME_NORMAL = 0,
    BIOME_FOREST,
    BIOME_COAST,
    BIOME_SNOW,
};

// Only listed maps get a biome, and only outdoors, so a Snowpoint house never
// picks up snow sparkle and the inside of Iron Island never looks like a
// coastline.
static int RemasterBiome(int mapHeaderID, BOOL outdoors)
{
    if (!outdoors) {
        return BIOME_NORMAL;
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
        return BIOME_FOREST;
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
        return BIOME_COAST;
    case MAP_HEADER_SNOWPOINT_CITY:
    case MAP_HEADER_LAKE_ACUITY:
    case MAP_HEADER_LAKE_ACUITY_LOW_WATER:
    case MAP_HEADER_ACUITY_LAKEFRONT:
    case MAP_HEADER_MT_CORONET_OUTSIDE_NORTH:
    case MAP_HEADER_MT_CORONET_OUTSIDE_SOUTH:
    case MAP_HEADER_ROUTE_216:
    case MAP_HEADER_ROUTE_217:
        return BIOME_SNOW;
    default:
        return BIOME_NORMAL;
    }
}

// Maps where drifting pollen / fireflies would fight the set dressing: the
// Route 228 sandstorm and the Spear Pillar sequence.
static BOOL RemasterMotesBlockedOnMap(int mapHeaderID)
{
    switch (mapHeaderID) {
    case MAP_HEADER_ROUTE_228:
    case MAP_HEADER_SPEAR_PILLAR:
    case MAP_HEADER_SPEAR_PILLAR_DISTORTED:
    case MAP_HEADER_SPEAR_PILLAR_DIALGA:
    case MAP_HEADER_SPEAR_PILLAR_PALKIA:
        return TRUE;
    default:
        return FALSE;
    }
}

static void Set3(float *dst, float a, float b, float c)
{
    dst[0] = a;
    dst[1] = b;
    dst[2] = c;
}

// Unit vector toward the sun/moon. Elevation is degrees above the horizon;
// azimuth is a compass bearing in degrees (0 north, 90 east, 180 south, 270
// west). NNS world space: Y up, +X east, +Z south (the field camera sits to
// the south looking north and down).
static void SunDirection(float *dst, float elevationDeg, float azimuthDeg)
{
    const float degToRad = 3.14159265f / 180.0f;
    float el = elevationDeg * degToRad;
    float az = azimuthDeg * degToRad;
    float horiz = cosf(el);

    dst[0] = horiz * sinf(az);
    dst[1] = sinf(el);
    dst[2] = -horiz * cosf(az);
}

static void RemasterIndoorPreset(SIM_RemasterState *s)
{
    // No sun: shadowStrength 0 tells the renderer to skip the shadow pass.
    // An interior is contact shading plus a little bloom on the lamps; no
    // tilt-shift, because a Pokemon Center is small enough that edge blur
    // reads as a dirty lens.
    Set3(s->sunDirWorld, 0.0f, 1.0f, 0.0f);
    Set3(s->sunColor, 1.0f, 0.97f, 0.92f);
    s->shadowStrength = 0.0f;
    Set3(s->shadowTint, 0.42f, 0.48f, 0.62f);
    s->shadowSoftness = 2.0f;
    s->cloudShadow = 0.0f;
    s->canopyDapple = 0.0f;
    s->aoStrength = 0.35f;
    s->bloomStrength = 0.15f;
    s->bloomThreshold = 0.85f;
    s->dofStrength = 0.0f;
    s->nightGlow = 0.25f;
    s->waterStrength = 0.5f;
    s->motes = 0.0f;
    s->gradeWarmth = 0.04f;
    s->contrast = 1.03f;
    s->saturation = 1.03f;
    s->hazeStrength = 0.0f;
    Set3(s->hazeColor, 1.0f, 1.0f, 1.0f);
}

static void RemasterOutdoorPreset(SIM_RemasterState *s, int timeOfDay)
{
    Set3(s->shadowTint, 0.42f, 0.48f, 0.62f);
    Set3(s->hazeColor, 0.86f, 0.92f, 1.0f);
    s->hazeStrength = 0.0f;
    s->canopyDapple = 0.0f;
    s->dofStrength = 0.28f;

    switch (timeOfDay) {
    case TIMEOFDAY_MORNING:
        // Lower, warmer sun from the east; shadows fall back to the west.
        SunDirection(s->sunDirWorld, 28.0f, 105.0f);
        Set3(s->sunColor, 1.0f, 0.88f, 0.72f);
        s->shadowStrength = 0.36f;
        Set3(s->shadowTint, 0.44f, 0.50f, 0.66f);
        s->shadowSoftness = 2.25f;
        s->cloudShadow = 0.15f;
        s->aoStrength = 0.40f;
        s->bloomStrength = 0.16f;
        s->bloomThreshold = 0.88f;
        s->nightGlow = 0.0f;
        s->waterStrength = 0.75f;
        s->motes = 0.30f;
        s->gradeWarmth = 0.16f;
        s->contrast = 1.04f;
        s->saturation = 1.05f;
        break;
    case TIMEOFDAY_TWILIGHT:
        // Low amber sun from the west: the longest, softest shadows of the
        // day, and the lamps coming on before the sky has gone out.
        SunDirection(s->sunDirWorld, 14.0f, 255.0f);
        Set3(s->sunColor, 1.0f, 0.70f, 0.42f);
        s->shadowStrength = 0.34f;
        Set3(s->shadowTint, 0.40f, 0.40f, 0.62f);
        s->shadowSoftness = 3.0f;
        s->cloudShadow = 0.10f;
        s->aoStrength = 0.42f;
        s->bloomStrength = 0.30f;
        s->bloomThreshold = 0.78f;
        s->nightGlow = 0.55f;
        s->waterStrength = 0.70f;
        s->motes = 0.12f;
        s->gradeWarmth = 0.32f;
        s->contrast = 1.06f;
        s->saturation = 1.08f;
        break;
    case TIMEOFDAY_NIGHT:
    case TIMEOFDAY_LATE_NIGHT:
        // A high cool moon from the south: faint shadows, so the contact
        // shading carries the depth and the windows/lamps are the brightest
        // things in frame. Motes are fireflies at night.
        SunDirection(s->sunDirWorld, 55.0f, 160.0f);
        Set3(s->sunColor, 0.62f, 0.72f, 0.95f);
        s->shadowStrength = 0.22f;
        Set3(s->shadowTint, 0.30f, 0.36f, 0.55f);
        s->shadowSoftness = 2.5f;
        s->cloudShadow = 0.06f;
        s->aoStrength = 0.45f;
        s->bloomStrength = 0.45f;
        s->bloomThreshold = 0.66f;
        s->nightGlow = 1.0f;
        s->waterStrength = 0.60f;
        s->motes = 0.60f;
        s->gradeWarmth = timeOfDay == TIMEOFDAY_LATE_NIGHT ? -0.25f : -0.20f;
        s->contrast = 1.05f;
        s->saturation = 1.0f;
        break;
    case TIMEOFDAY_DAY:
    default:
        // Sun ~50 degrees up from the south-east, so shadows fall north-west
        // and read well under the top-down camera.
        SunDirection(s->sunDirWorld, 50.0f, 135.0f);
        Set3(s->sunColor, 1.0f, 0.97f, 0.90f);
        s->shadowStrength = 0.46f;
        s->shadowSoftness = 1.75f;
        s->cloudShadow = 0.18f;
        s->aoStrength = 0.40f;
        s->bloomStrength = 0.12f;
        s->bloomThreshold = 0.92f;
        s->nightGlow = 0.0f;
        s->waterStrength = 0.80f;
        s->motes = 0.25f;
        s->gradeWarmth = 0.08f;
        s->contrast = 1.05f;
        s->saturation = 1.06f;
        s->hazeStrength = 0.05f;
        break;
    }
}

static BOOL RemasterIsNight(int timeOfDay)
{
    return timeOfDay == TIMEOFDAY_NIGHT || timeOfDay == TIMEOFDAY_LATE_NIGHT;
}

static void RemasterApplyBiome(SIM_RemasterState *s, int biome, int timeOfDay)
{
    switch (biome) {
    case BIOME_FOREST:
        // The canopy breaks the sun into dapples; cloud shadows would just
        // muddy them. Fireflies are thickest under trees.
        s->cloudShadow = 0.0f;
        switch (timeOfDay) {
        case TIMEOFDAY_DAY:
            s->canopyDapple = 0.55f;
            break;
        case TIMEOFDAY_MORNING:
            s->canopyDapple = 0.45f;
            break;
        case TIMEOFDAY_TWILIGHT:
            s->canopyDapple = 0.30f;
            break;
        default:
            s->canopyDapple = 0.0f;
            break;
        }
        if (RemasterIsNight(timeOfDay)) {
            s->motes = 0.80f;
        }
        break;
    case BIOME_COAST:
        // Open water carries the scene: a touch more glint, fewer motes.
        s->waterStrength = s->waterStrength + 0.10f > 1.0f ? 1.0f : s->waterStrength + 0.10f;
        if (!RemasterIsNight(timeOfDay)) {
            s->motes *= 0.6f;
        }
        break;
    case BIOME_SNOW:
        // Snow shadows go blue; no pollen or fireflies in the cold.
        Set3(s->shadowTint, 0.48f, 0.56f, 0.74f);
        s->motes = 0.0f;
        s->waterStrength *= 0.6f;
        break;
    default:
        break;
    }
}

// Weather the stock game draws itself (rain, snow, fog, sandstorm...) means
// an overcast sky: no crisp sun shadows, no cloud shadows racing across the
// ground, no dapples, no pollen or fireflies.
static void RemasterApplyWeather(SIM_RemasterState *s, u16 weather)
{
    float shadowScale = 1.0f;
    BOOL overcast = TRUE;
    BOOL killMotes = TRUE;

    switch (weather) {
    case OVERWORLD_WEATHER_CLOUDY:
        shadowScale = 0.35f;
        killMotes = FALSE;
        break;
    case OVERWORLD_WEATHER_FOG:
    case OVERWORLD_WEATHER_DEEP_FOG:
    case OVERWORLD_WEATHER_RIFT_MIST:
        shadowScale = 0.30f;
        break;
    case OVERWORLD_WEATHER_RAINING:
    case OVERWORLD_WEATHER_HEAVY_RAIN:
    case OVERWORLD_WEATHER_THUNDERSTORM:
        shadowScale = 0.20f;
        break;
    case OVERWORLD_WEATHER_SNOWING:
    case OVERWORLD_WEATHER_HEAVY_SNOW:
    case OVERWORLD_WEATHER_BLIZZARD:
    case OVERWORLD_WEATHER_HAILING:
        shadowScale = 0.25f;
        break;
    case OVERWORLD_WEATHER_SANDSTORM:
    case OVERWORLD_WEATHER_SLOW_ASHFALL:
        shadowScale = 0.40f;
        break;
    case OVERWORLD_WEATHER_SPIRITS:
    case OVERWORLD_WEATHER_DARK_FLASH:
        shadowScale = 0.50f;
        break;
    default:
        overcast = FALSE;
        killMotes = FALSE;
        break;
    }

    if (!overcast) {
        return;
    }

    s->shadowStrength *= shadowScale;
    s->cloudShadow = 0.0f;
    s->canopyDapple *= 0.3f;
    s->hazeStrength = 0.0f;
    if (killMotes) {
        s->motes = 0.0f;
    } else {
        s->motes *= 0.4f;
    }
}

static void RemasterBuild(SIM_RemasterState *s, int mapHeaderID, int timeOfDay, u16 weather)
{
    BOOL outdoors = RemasterIsOutdoors(mapHeaderID);
    int biome = RemasterBiome(mapHeaderID, outdoors);

    memset(s, 0, sizeof(*s));
    s->enabled = 1;
    s->outdoors = outdoors ? 1 : 0;
    s->timeOfDay = timeOfDay;
    s->biome = biome;
    s->inBattle = 0;

    if (!outdoors) {
        RemasterIndoorPreset(s);
        return;
    }

    RemasterOutdoorPreset(s, timeOfDay);
    RemasterApplyBiome(s, biome, timeOfDay);
    RemasterApplyWeather(s, weather);

    if (RemasterMotesBlockedOnMap(mapHeaderID)) {
        s->motes = 0.0f;
    }
}

void FxRemaster_Update(int mapHeaderID, int timeOfDay, u16 weather)
{
    static BOOL sHaveLast = FALSE;
    static int sLastMap = -1;
    static int sLastTimeOfDay = -1;
    static u16 sLastWeather = 0;
    static BOOL sLastEnabled = FALSE;
    SIM_RemasterState state;
    BOOL enabled = FxRemaster_Enabled();

    // A headless set_weather command can hand over -1, and
    // MapHeader_IDBoundsCheck only guards the top end.
    if (mapHeaderID < 0 || mapHeaderID >= MAP_HEADER_COUNT) {
        enabled = FALSE;
    }
    if (timeOfDay < TIMEOFDAY_MORNING || timeOfDay > TIMEOFDAY_LATE_NIGHT) {
        timeOfDay = TIMEOFDAY_DAY;
    }

    if (sHaveLast && sLastEnabled == enabled && sLastMap == mapHeaderID
        && sLastTimeOfDay == timeOfDay && sLastWeather == weather) {
        return;
    }

    sHaveLast = TRUE;
    sLastEnabled = enabled;
    sLastMap = mapHeaderID;
    sLastTimeOfDay = timeOfDay;
    sLastWeather = weather;

    if (!enabled) {
        SIM_Remaster_Clear();
        return;
    }

    RemasterBuild(&state, mapHeaderID, timeOfDay, weather);
    SIM_Remaster_Set(&state);
}
