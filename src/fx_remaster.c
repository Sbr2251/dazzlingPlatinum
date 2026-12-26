#include "fx_remaster.h"

#include <math.h>
#include <nitro.h>
#include <simulator/sim_remaster.h>
#include <stdlib.h>
#include <string.h>

#include "constants/fieldmap.h"
#include "constants/overworld_weather.h"

#include "field/field_system.h"
#include "overlay005/land_data.h"
#include "port/sim_config_prj.h"

#include "field_overworld_state.h"
#include "fx_weather.h"
#include "map_header.h"
#include "player_avatar.h"
#include "rtc.h"

// HD-2D remaster (fx_remaster lane), game side.
//
// Platinum has already done most of the time-of-day work: fifteen area
// lighting templates, a skybox with its own dawn and dusk palettes, blob
// shadows that change alpha through the day. So this lane doesn't grade
// over the top of that. It adds what the DS couldn't -- a sun that casts,
// water that knows where it is, contact under walls, and warm pools under
// lamps after dark -- and the numbers here stay gentle because they're
// sitting on finished art.
//
// The sun deliberately sits in the northern half of the sky. The camera
// looks north, and a southern sun would drop nearly every building and
// tree shadow behind its caster, where nobody can see the main selling
// point of the renderer. The stock skybox supports the fiction anyway: it
// draws both its sun and its crescent moon close to north.

#define REMASTER_PI                3.14159265358979f
#define REMASTER_TILE_UNITS        16.0f
#define REMASTER_ANIM_WRAP_SECONDS 32768

enum {
    REMASTER_BIOME_NORMAL = 0,
    REMASTER_BIOME_FOREST = 1,
    REMASTER_BIOME_COAST = 2,
    REMASTER_BIOME_SNOW = 3,
};

typedef struct RemasterPreset {
    float azimuthDeg;
    float elevationDeg;
    float penumbraUnits;
    float shadowTint[3]; // multiplier for a fully shadowed ground pixel
    float shadow, aoMax, cloudMax;
    float dapple, caustic, glint, foam;
    float emissive, pointLights;
    float dof, hazeMax, haze[3];
    float motes, fireflies;
    float whiteBalance[3], saturation, contrast;
} RemasterPreset;

// Display-referred values on the scene target's existing palette, not
// linear-light quantities: converting this art to linear and back would
// change every tuned relationship for no visual gain. A full ground shadow
// lands near (0.64, 0.70, 0.85) at midday: the shallower tint this started
// with read on pale pavement and vanished on grass and asphalt. The day
// sun also sits well east of north now, because a nearly overhead
// northern sun drops character shadows straight toward the camera, where
// foreshortening and the stock contact blob swallow them. Night gets a
// small blue correction rather than another tint, since Platinum's night
// already clips its blue channel.
//
// Foam and caustics fall away faster than the ambient does. Foam mixes
// toward near-white after the shadow multiply, so holding its day share
// into dusk made the shoreline the brightest thing on twilight water.
// clang-format off
static const RemasterPreset sPresetPreDawn  = {  16, 40, 6.0f, { 0.84f, 0.86f, 0.94f }, 0.28f, 0.18f, 0.04f, 0.25f, 0.35f, 0.55f, 0.45f, 0.62f, 0.50f, 0.68f, 0.12f, { 0.52f, 0.56f, 0.64f }, 0.30f, 0.40f, { 1.018f, 1.000f, 0.975f }, 0.99f, 1.00f };
static const RemasterPreset sPresetMorning  = {  48, 36, 4.0f, { 0.70f, 0.75f, 0.88f }, 1.00f, 0.20f, 0.10f, 0.80f, 0.80f, 0.85f, 0.85f, 0.20f, 0.00f, 0.68f, 0.12f, { 0.88f, 0.90f, 0.88f }, 0.70f, 0.00f, { 1.015f, 1.000f, 0.990f }, 1.03f, 1.01f };
static const RemasterPreset sPresetDay      = {  38, 47, 4.5f, { 0.64f, 0.70f, 0.85f }, 1.00f, 0.20f, 0.15f, 1.00f, 1.00f, 1.00f, 1.00f, 0.03f, 0.00f, 0.55f, 0.08f, { 0.78f, 0.88f, 0.96f }, 0.25f, 0.00f, { 1.010f, 1.000f, 0.995f }, 1.03f, 1.02f };
static const RemasterPreset sPresetTwilight = { -42, 30, 4.5f, { 0.74f, 0.73f, 0.86f }, 0.95f, 0.19f, 0.05f, 0.45f, 0.55f, 1.00f, 0.45f, 0.80f, 0.75f, 0.74f, 0.20f, { 0.92f, 0.70f, 0.55f }, 0.35f, 0.25f, { 1.020f, 0.995f, 0.975f }, 1.02f, 1.01f };
static const RemasterPreset sPresetPostDusk = { -30, 38, 6.0f, { 0.84f, 0.84f, 0.93f }, 0.28f, 0.17f, 0.02f, 0.15f, 0.22f, 0.58f, 0.30f, 0.92f, 0.90f, 0.70f, 0.16f, { 0.42f, 0.38f, 0.44f }, 0.12f, 0.70f, { 1.020f, 0.998f, 0.968f }, 0.98f, 1.00f };
static const RemasterPreset sPresetNight    = { -18, 48, 4.0f, { 0.89f, 0.91f, 0.97f }, 0.85f, 0.16f, 0.00f, 0.00f, 0.08f, 0.35f, 0.22f, 1.00f, 1.00f, 0.68f, 0.12f, { 0.16f, 0.20f, 0.34f }, 0.00f, 1.00f, { 1.020f, 1.000f, 0.960f }, 0.96f, 1.00f };
// No roof or cave shell can cast a sensible shadow, so interiors and caves
// get no shadow map, clouds, dapples, fireflies, or tilt-shift at all. What
// they're left with is contact shading, a little bloom on the screens and
// lamps, cave dust, and a gentle grade.
static const RemasterPreset sPresetIndoor   = {   0,  0, 0.0f, { 1, 1, 1 },                0.00f, 0.22f, 0.00f, 0.00f, 0.30f, 0.25f, 0.00f, 0.35f, 0.00f, 0.00f, 0.00f, { 0, 0, 0 },                0.15f, 0.00f, { 1.010f, 1.000f, 0.990f }, 1.02f, 1.01f };
static const RemasterPreset sPresetCave     = {   0,  0, 0.0f, { 1, 1, 1 },                0.00f, 0.26f, 0.00f, 0.00f, 0.00f, 0.18f, 0.00f, 0.30f, 0.60f, 0.00f, 0.00f, { 0, 0, 0 },                0.20f, 0.00f, { 1.000f, 1.000f, 1.000f }, 1.00f, 1.00f };
// clang-format on

// Anchors in minutes since midnight, keyed to the area lighting templates
// rather than the five gameplay time-of-day buckets. "Morning" starts at
// 04:00 and "twilight" runs until 19:59, yet the common outdoor templates
// are still nocturnal at 04:30 and essentially nocturnal again by 19:30,
// so a bucket-keyed preset would put sunrise shadows on a dark map and
// sunset shadows on a night one. Night holds through the small hours: the
// windows go cool on their own after midnight, while lamps, Centers, and
// fireflies stay.
typedef struct RemasterAnchor {
    float minutes;
    const RemasterPreset *preset;
} RemasterAnchor;

static const RemasterAnchor sAnchors[] = {
    { 4 * 60.0f, &sPresetNight },
    { 5 * 60.0f, &sPresetPreDawn },
    { 6 * 60.0f, &sPresetMorning },
    { 9 * 60.0f + 30.0f, &sPresetDay },
    { 16 * 60.0f, &sPresetDay },
    { 17 * 60.0f + 45.0f, &sPresetTwilight },
    { 18 * 60.0f + 45.0f, &sPresetPostDusk },
    { 19 * 60.0f + 30.0f, &sPresetNight },
};

static float RemasterLerp(float a, float b, float t)
{
    return a + (b - a) * t;
}

static void RemasterPresetLerp(RemasterPreset *out, const RemasterPreset *a, const RemasterPreset *b, float t)
{
    int i;

    out->azimuthDeg = RemasterLerp(a->azimuthDeg, b->azimuthDeg, t);
    out->elevationDeg = RemasterLerp(a->elevationDeg, b->elevationDeg, t);
    out->penumbraUnits = RemasterLerp(a->penumbraUnits, b->penumbraUnits, t);
    out->shadow = RemasterLerp(a->shadow, b->shadow, t);
    out->aoMax = RemasterLerp(a->aoMax, b->aoMax, t);
    out->cloudMax = RemasterLerp(a->cloudMax, b->cloudMax, t);
    out->dapple = RemasterLerp(a->dapple, b->dapple, t);
    out->caustic = RemasterLerp(a->caustic, b->caustic, t);
    out->glint = RemasterLerp(a->glint, b->glint, t);
    out->foam = RemasterLerp(a->foam, b->foam, t);
    out->emissive = RemasterLerp(a->emissive, b->emissive, t);
    out->pointLights = RemasterLerp(a->pointLights, b->pointLights, t);
    out->dof = RemasterLerp(a->dof, b->dof, t);
    out->hazeMax = RemasterLerp(a->hazeMax, b->hazeMax, t);
    out->motes = RemasterLerp(a->motes, b->motes, t);
    out->fireflies = RemasterLerp(a->fireflies, b->fireflies, t);
    out->saturation = RemasterLerp(a->saturation, b->saturation, t);
    out->contrast = RemasterLerp(a->contrast, b->contrast, t);
    for (i = 0; i < 3; i++) {
        out->shadowTint[i] = RemasterLerp(a->shadowTint[i], b->shadowTint[i], t);
        out->haze[i] = RemasterLerp(a->haze[i], b->haze[i], t);
        out->whiteBalance[i] = RemasterLerp(a->whiteBalance[i], b->whiteBalance[i], t);
    }
}

static void RemasterPresetForMinutes(RemasterPreset *out, float minutes)
{
    int i;
    int count = (int)(sizeof(sAnchors) / sizeof(sAnchors[0]));

    if (minutes <= sAnchors[0].minutes || minutes >= sAnchors[count - 1].minutes) {
        *out = sPresetNight;
        return;
    }

    for (i = 0; i + 1 < count; i++) {
        if (minutes < sAnchors[i + 1].minutes) {
            float t = (minutes - sAnchors[i].minutes) / (sAnchors[i + 1].minutes - sAnchors[i].minutes);
            // Smoothstep, so the sun eases into each anchor instead of
            // changing direction at a visible corner.
            t = t * t * (3.0f - 2.0f * t);
            RemasterPresetLerp(out, sAnchors[i].preset, sAnchors[i + 1].preset, t);
            return;
        }
    }

    *out = sPresetNight;
}

// Seamless boundaries shouldn't change the whole screen in one frame.
// Entering the forest halves the clouds and switches dapples on, and a
// weather boundary moves saturation, shadow and haze at once, all over
// ground that was already visible. Blend from the preset the previous
// map and weather produced over about two seconds instead. Doors snap:
// they already fade, and an interior has no sun to blend toward.
static RemasterPreset sBlendFrom;
static RemasterPreset sBlendShown;
static int sBlendMap = -1;
static int sBlendKind = 0;
static u16 sBlendWeather = 0;
static BOOL sBlendOutdoors = FALSE;
static BOOL sBlendValid = FALSE;
static int sBlendTicks = 0; // sixtieths into the current blend; 120 ends it

static void RemasterBlendPreset(RemasterPreset *preset, int mapHeaderID, u16 weather, int baseKind, BOOL outdoors)
{
    if (!sBlendValid || outdoors != sBlendOutdoors) {
        sBlendTicks = 120;
    } else if (mapHeaderID != sBlendMap || weather != sBlendWeather || baseKind != sBlendKind) {
        sBlendFrom = sBlendShown; // what the last frame actually showed
        sBlendTicks = 0;
    }
    sBlendMap = mapHeaderID;
    sBlendWeather = weather;
    sBlendKind = baseKind;
    sBlendOutdoors = outdoors;
    sBlendValid = TRUE;

    if (sBlendTicks < 120) {
        float t = (float)sBlendTicks / 120.0f;
        t = t * t * (3.0f - 2.0f * t);
        RemasterPresetLerp(preset, &sBlendFrom, preset, t);
        sBlendTicks += SIM_Config_prj_GetConfig()->enable60fps ? 1 : 2;
    }
    sBlendShown = *preset;
}

// MapHeader_IsOutdoors answers a gameplay question, not a visual one.
// Sinnoh files its lakes, its forests, and Floaroma Meadow under
// MAP_TYPE_CAVE to get the escape-rope and encounter rules right, and taken
// literally that puts Eterna Forest indoors: no sun, no dapples, no
// fireflies. These maps are open to the sky, so the remaster treats them
// that way.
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

// A sun doesn't make sense in the Distortion World, and neither does a
// tilt-shift diorama of a place with no consistent down. The custom
// Arc 1 rift maps aren't all reached through the stock dynamic-features
// path, so they're listed by name as well as caught by the field's own
// Distortion World check.
static BOOL RemasterIsDistortionWorld(int mapHeaderID)
{
    switch (mapHeaderID) {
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
        return TRUE;
    default:
        return FALSE;
    }
}

// Only listed maps get a biome, and only outdoors, so a Snowpoint house
// never picks up snow sparkle and the inside of Iron Island never looks
// like a coastline.
static int RemasterBiome(int mapHeaderID, BOOL outdoors)
{
    if (!outdoors) {
        return REMASTER_BIOME_NORMAL;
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
        return REMASTER_BIOME_FOREST;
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
        return REMASTER_BIOME_COAST;
    case MAP_HEADER_SNOWPOINT_CITY:
    case MAP_HEADER_LAKE_ACUITY:
    case MAP_HEADER_LAKE_ACUITY_LOW_WATER:
    case MAP_HEADER_ACUITY_LAKEFRONT:
    case MAP_HEADER_MT_CORONET_OUTSIDE_NORTH:
    case MAP_HEADER_MT_CORONET_OUTSIDE_SOUTH:
    case MAP_HEADER_ROUTE_216:
    case MAP_HEADER_ROUTE_217:
        return REMASTER_BIOME_SNOW;
    default:
        return REMASTER_BIOME_NORMAL;
    }
}

// Weather the stock game already draws itself can pick base kind 0, which
// would otherwise read as a clear night. Route 217 is the sharp case: it
// opts out of the SDL3 pass on purpose so Indra's lantern cuts through the
// blizzard, and fireflies in that blizzard would undo the whole point.
static BOOL RemasterAmbientBlocked(int mapHeaderID, int biome, u16 weather, int baseKind)
{
    if (biome == REMASTER_BIOME_SNOW || mapHeaderID == MAP_HEADER_ROUTE_228
        || mapHeaderID == MAP_HEADER_SPEAR_PILLAR || mapHeaderID == MAP_HEADER_SPEAR_PILLAR_DISTORTED
        || mapHeaderID == MAP_HEADER_SPEAR_PILLAR_DIALGA || mapHeaderID == MAP_HEADER_SPEAR_PILLAR_PALKIA
        || mapHeaderID == MAP_HEADER_HALL_OF_ORIGIN) {
        return TRUE;
    }

    // A bespoke aura is already the ambient effect. Everspring's fairy
    // spores don't need fireflies on top, the rift coast doesn't need
    // pollen, and Stark Mountain's heat haze doesn't need either. Kind 4
    // is the exception: canopy shafts are what dapples replaced.
    if (baseKind != 0 && baseKind != 4) {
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

// Weather modifies the interpolated preset instead of replacing it, so a
// rainy twilight is still a twilight. The stock weather pass already fogs
// by screen distance and darkens rain, which is why fog and rain also take
// most of the remaster's own haze away rather than stacking a second
// atmosphere on the first. Answers whether water should carry rain rings.
static BOOL RemasterApplyWeather(RemasterPreset *preset, int mapHeaderID, int biome, u16 weather, int baseKind)
{
    BOOL rain = FALSE;

    // Dapples belong to a canopy and nowhere else. Eterna Forest takes
    // them at full strength even though it has a modeled canopy: its shot
    // scenes are open clearings where cast shadow is sparse, and a third
    // of the effect measured under ten levels anywhere in the frame, which
    // is no canopy read at all. The forest still halves cloud shadow and
    // eases cast shadow, because the canopy is shaping that light already.
    if (biome == REMASTER_BIOME_FOREST) {
        preset->cloudMax *= 0.5f;
        preset->shadow *= 0.8f;
    } else {
        preset->dapple = 0.0f;
    }

    if (biome == REMASTER_BIOME_SNOW) {
        // Slate shadows on snow are the best thing about a snow map, but
        // the day saturation turns the snow itself violet.
        preset->saturation *= 0.96f;
    }

    switch (weather) {
    case OVERWORLD_WEATHER_CLOUDY:
        preset->shadow *= 0.35f;
        if (preset->cloudMax > 0.0f) {
            preset->cloudMax = preset->cloudMax * 1.7f;
            if (preset->cloudMax > 0.24f) {
                preset->cloudMax = 0.24f;
            }
        }
        preset->dapple = 0.0f;
        preset->glint = 0.0f;
        preset->caustic *= 0.4f;
        break;
    case OVERWORLD_WEATHER_RAINING:
    case OVERWORLD_WEATHER_HEAVY_RAIN:
    case OVERWORLD_WEATHER_THUNDERSTORM:
        preset->shadow *= 0.15f;
        preset->cloudMax = 0.0f;
        preset->dapple = 0.0f;
        preset->motes = 0.0f;
        preset->fireflies = 0.0f;
        preset->glint *= 0.15f;
        preset->caustic *= 0.15f;
        preset->hazeMax *= 0.5f;
        rain = TRUE;
        break;
    case OVERWORLD_WEATHER_FOG:
    case OVERWORLD_WEATHER_DEEP_FOG:
    case OVERWORLD_WEATHER_RIFT_MIST:
        preset->shadow *= weather == OVERWORLD_WEATHER_DEEP_FOG ? 0.04f : 0.08f;
        preset->cloudMax = 0.0f;
        preset->dapple = 0.0f;
        preset->glint = 0.0f;
        preset->caustic *= 0.2f;
        preset->motes = 0.0f;
        preset->fireflies = 0.0f;
        preset->hazeMax = 0.0f;
        preset->dof *= 0.5f;
        break;
    case OVERWORLD_WEATHER_SNOWING:
    case OVERWORLD_WEATHER_HEAVY_SNOW:
    case OVERWORLD_WEATHER_BLIZZARD:
    case OVERWORLD_WEATHER_HAILING:
        // Faint shadows survive falling snow, which keeps Route 217's
        // blizzard readable without cleaning it up.
        preset->shadow *= 0.45f;
        preset->cloudMax = 0.0f;
        preset->dapple = 0.0f;
        preset->motes = 0.0f;
        preset->fireflies = 0.0f;
        preset->glint *= 0.3f;
        preset->caustic *= 0.3f;
        preset->hazeMax *= 0.5f;
        break;
    case OVERWORLD_WEATHER_SANDSTORM:
    case OVERWORLD_WEATHER_SLOW_ASHFALL:
        preset->shadow *= weather == OVERWORLD_WEATHER_SANDSTORM ? 0.25f : 0.5f;
        preset->cloudMax = 0.0f;
        preset->dapple = 0.0f;
        preset->glint = 0.0f;
        preset->caustic *= 0.2f;
        preset->motes = 0.0f;
        preset->fireflies = 0.0f;
        preset->hazeMax = 0.0f;
        break;
    case OVERWORLD_WEATHER_DARK_FLASH:
        preset->shadow = 0.0f;
        preset->cloudMax = 0.0f;
        preset->dapple = 0.0f;
        preset->motes = 0.0f;
        preset->fireflies = 0.0f;
        preset->hazeMax = 0.0f;
        break;
    default:
        break;
    }

    // Route 215's saved weather is only cloudy; its light rain streaks come
    // from the bespoke kind 8 mood. The floodwater should still ring.
    if (mapHeaderID == MAP_HEADER_ROUTE_215 && baseKind == 8) {
        rain = TRUE;
        preset->cloudMax = 0.0f;
    }

    if (RemasterAmbientBlocked(mapHeaderID, biome, weather, baseKind)) {
        preset->motes = 0.0f;
        preset->fireflies = 0.0f;
        if (baseKind != 4) {
            preset->dapple = 0.0f;
        }
    }

    return rain;
}

// The bespoke water colours arrive as a small capped tint on the material
// mask, instead of reviving the colour-mask pass that used to melt these
// routes' roofs and roads.
static BOOL RemasterHasDarkNightWater(int mapHeaderID)
{
    switch (mapHeaderID) {
    case MAP_HEADER_VERITY_BLUFFS:
    case MAP_HEADER_ETERNA_FOREST:
    case MAP_HEADER_VALLEY_WINDWORKS_OUTSIDE:
    case MAP_HEADER_CANALAVE_CITY:
    case MAP_HEADER_JUBILIFE_CITY:
    case MAP_HEADER_TWINLEAF_TOWN:
    case MAP_HEADER_SANDGEM_TOWN:
    case MAP_HEADER_FLOAROMA_TOWN:
    case MAP_HEADER_ETERNA_CITY:
        return TRUE;
    default:
        return FALSE;
    }
}

static void RemasterWaterTint(SIM_RemasterFrame *frame, int mapHeaderID)
{
    frame->waterTintAmt = 0.0f;
    frame->waterTint[0] = frame->waterTint[1] = frame->waterTint[2] = 1.0f;

    if (mapHeaderID == MAP_HEADER_ROUTE_218) {
        frame->waterTint[0] = 0.45f;
        frame->waterTint[1] = 0.85f;
        frame->waterTint[2] = 0.85f;
        frame->waterTintAmt = 0.08f;
    } else if (mapHeaderID == MAP_HEADER_ROUTE_223 || mapHeaderID == MAP_HEADER_ROUTE_222) {
        frame->waterTint[0] = 0.55f;
        frame->waterTint[1] = 0.40f;
        frame->waterTint[2] = 0.90f;
        frame->waterTintAmt = mapHeaderID == MAP_HEADER_ROUTE_223 ? 0.12f : 0.07f;
    } else if (frame->pointLights > 0.0f && RemasterHasDarkNightWater(mapHeaderID)) {
        // Once the lamps are lit the river goes dark with the land, or it
        // glows brighter than the windows it should be reflecting.
        frame->waterTint[0] = 0.07f;
        frame->waterTint[1] = 0.15f;
        frame->waterTint[2] = 0.20f;
        // The forest and the Windworks valley have few lamps, so their water goes darker still.
        frame->waterTintAmt = (mapHeaderID == MAP_HEADER_ETERNA_FOREST || mapHeaderID == MAP_HEADER_VALLEY_WINDWORKS_OUTSIDE ? 0.52f : 0.26f) * (frame->pointLights < 1.0f ? frame->pointLights : 1.0f);
    }
}

// Pokemon Center and Mart entrances. Streetlamps don't come through here:
// the renderer clusters LAMP-class vertices itself, which covers lamps
// baked into custom chunk models as well as stock props. Entrances are the
// opposite problem. A Center's lit glass shares the pcloof atlas with its
// roof, so no material class can find the door, but the loaded props know
// exactly where the building is.
//
// The custom cities never baked these buildings into their chunks, either.
// Jubilife's Center is still prop model 4 in map_data_015 and its Mart
// model 5 in map_data_016, Canalave's are models 4 and 5 in 048 and 049,
// and Snowpoint uses the snowy 450 and 451, so one prop scan covers every
// Center and Mart in Sinnoh and no warp-event fallback is needed.
#define REMASTER_PROP_POKEMON_CENTER      4
#define REMASTER_PROP_POKE_MART           5
#define REMASTER_PROP_POKEMON_CENTER_SNOW 450
#define REMASTER_PROP_POKE_MART_SNOW      451
#define REMASTER_MAX_ENTRANCES            16

typedef struct RemasterEntrance {
    float x, y, z; // building origin, world units
    float distanceSq;
    BOOL center;
} RemasterEntrance;

typedef struct RemasterEntranceScan {
    RemasterEntrance entrances[REMASTER_MAX_ENTRANCES];
    int count;
    float targetX, targetZ;
} RemasterEntranceScan;

static void RemasterCollectEntrance(void *userData, int modelID, const VecFx32 *worldPosition)
{
    RemasterEntranceScan *scan = (RemasterEntranceScan *)userData;
    RemasterEntrance candidate;
    float dx, dz;
    int i, farthest;

    if (modelID != REMASTER_PROP_POKEMON_CENTER && modelID != REMASTER_PROP_POKE_MART
        && modelID != REMASTER_PROP_POKEMON_CENTER_SNOW && modelID != REMASTER_PROP_POKE_MART_SNOW) {
        return;
    }

    candidate.x = (float)worldPosition->x / 4096.0f;
    candidate.y = (float)worldPosition->y / 4096.0f;
    candidate.z = (float)worldPosition->z / 4096.0f;
    candidate.center = modelID == REMASTER_PROP_POKEMON_CENTER || modelID == REMASTER_PROP_POKEMON_CENTER_SNOW;
    dx = candidate.x - scan->targetX;
    dz = candidate.z - scan->targetZ;
    candidate.distanceSq = dx * dx + dz * dz;

    // The same building shouldn't light the street twice if a chunk ever
    // appears in two loaded slots.
    for (i = 0; i < scan->count; i++) {
        if (scan->entrances[i].center == candidate.center
            && scan->entrances[i].x == candidate.x
            && scan->entrances[i].z == candidate.z) {
            return;
        }
    }
    if (scan->count < REMASTER_MAX_ENTRANCES) {
        scan->entrances[scan->count++] = candidate;
        return;
    }
    // Full: keep the nearest buildings rather than whichever chunks the
    // scan happened to visit first, or a dense city could drop the
    // Center in front of the player for one two routes away.
    farthest = 0;
    for (i = 1; i < scan->count; i++) {
        if (scan->entrances[i].distanceSq > scan->entrances[farthest].distanceSq) {
            farthest = i;
        }
    }
    if (candidate.distanceSq < scan->entrances[farthest].distanceSq) {
        scan->entrances[farthest] = candidate;
    }
}

static int RemasterEntranceCompare(const void *a, const void *b)
{
    float da = ((const RemasterEntrance *)a)->distanceSq;
    float db = ((const RemasterEntrance *)b)->distanceSq;
    return da < db ? -1 : (da > db ? 1 : 0);
}

static void RemasterAddEntranceLights(SIM_RemasterFrame *frame, FieldSystem *fieldSystem)
{
    RemasterEntranceScan scan;
    int i;

    memset(&scan, 0, sizeof(scan));
    scan.targetX = frame->target[0];
    scan.targetZ = frame->target[2];

    if (fieldSystem->landDataMan != NULL) {
        LandDataManager_ForEachLoadedProp(fieldSystem->landDataMan, RemasterCollectEntrance, &scan);
    }
    // Dynamic props draw with no chunk offset. No Center arrives this way
    // today, but scanning them costs nothing and keeps a scripted building
    // from being the one dark entrance in Sinnoh.
    if (fieldSystem->mapPropManager != NULL) {
        MapPropManager *manager = fieldSystem->mapPropManager;
        for (i = 0; i < manager->activeCount; i++) {
            const MapProp *prop = &manager->loadedProps[manager->activeIndices[i]];
            if (!prop->hidden) {
                RemasterCollectEntrance(&scan, prop->modelID, &prop->position);
            }
        }
    }

    qsort(scan.entrances, (size_t)scan.count, sizeof(scan.entrances[0]), RemasterEntranceCompare);

    frame->numLights = 0;
    frame->numEmissiveBoxes = 0;
    for (i = 0; i < scan.count && frame->numLights + 2 <= SIM_REMASTER_MAX_GAME_LIGHTS; i++) {
        const RemasterEntrance *entrance = &scan.entrances[i];
        SIM_RemasterLight *pool = &frame->lights[frame->numLights++];
        SIM_RemasterLight *sign = &frame->lights[frame->numLights++];
        SIM_RemasterEmissiveBox *doorGlass = NULL;

        // Chunk props always draw with an identity rotation, so every
        // entrance faces south and these offsets don't need a facing. The
        // stock door prop sits at the Center's origin plus 17 units of Z
        // and at a Mart's minus 8 of X and plus 6 of Z; the pool stands a
        // tile in front of that glass, high enough to wrap onto a sprite
        // walking through it, and the accent sits at the roof sign.
        //
        // The pool can't make the door itself glow, since brightness
        // without a halo still reads as flat art. Each entrance therefore
        // also gets an emissive box on the glass, and a Center gets a
        // second one over its roof sign; the shader's colour gates keep
        // the walls and the dark roof out of both.
        if (frame->numEmissiveBoxes < SIM_REMASTER_MAX_EMISSIVE_BOXES) {
            doorGlass = &frame->emissiveBoxes[frame->numEmissiveBoxes++];
            doorGlass->halfExtents[0] = 14.0f;
            doorGlass->halfExtents[1] = 16.0f;
            doorGlass->halfExtents[2] = 6.0f;
            doorGlass->kind = 0;
            doorGlass->gain = 0.85f;
        }
        if (entrance->center) {
            pool->pos[0] = entrance->x;
            pool->pos[1] = entrance->y + 20.0f;
            pool->pos[2] = entrance->z + 33.0f;
            sign->pos[0] = entrance->x;
            sign->pos[1] = entrance->y + 54.0f;
            sign->pos[2] = entrance->z + 20.0f;
            sign->color[0] = 1.0f;
            sign->color[1] = 0.25f;
            sign->color[2] = 0.18f;
            if (doorGlass != NULL) {
                doorGlass->centre[0] = entrance->x;
                doorGlass->centre[1] = entrance->y + 16.0f;
                doorGlass->centre[2] = entrance->z + 17.0f;
            }
            if (frame->numEmissiveBoxes < SIM_REMASTER_MAX_EMISSIVE_BOXES) {
                // The sign stripes run most of the roof's front slope, so
                // this box is generous sideways on purpose. Only the
                // bright red passes the gate; the roof's dark red can't.
                SIM_RemasterEmissiveBox *roofSign = &frame->emissiveBoxes[frame->numEmissiveBoxes++];
                roofSign->centre[0] = entrance->x;
                roofSign->centre[1] = entrance->y + 48.0f;
                roofSign->centre[2] = entrance->z + 16.0f;
                roofSign->halfExtents[0] = 44.0f;
                roofSign->halfExtents[1] = 16.0f;
                roofSign->halfExtents[2] = 16.0f;
                roofSign->kind = 1;
                roofSign->gain = 1.0f;
            }
        } else {
            pool->pos[0] = entrance->x - 8.0f;
            pool->pos[1] = entrance->y + 20.0f;
            pool->pos[2] = entrance->z + 22.0f;
            sign->pos[0] = entrance->x;
            sign->pos[1] = entrance->y + 42.0f;
            sign->pos[2] = entrance->z + 12.0f;
            sign->color[0] = 0.25f;
            sign->color[1] = 0.45f;
            sign->color[2] = 1.0f;
            if (doorGlass != NULL) {
                doorGlass->centre[0] = entrance->x - 8.0f;
                doorGlass->centre[1] = entrance->y + 16.0f;
                doorGlass->centre[2] = entrance->z + 6.0f;
            }
        }

        // Six tiles each way turned the plaza in front of the Center into
        // a broad wash with no edge to it, especially once the streetlamps
        // stacked on top. Four and a half tiles at the same intensity,
        // with the renderer's steeper falloff, puts a pool at the door
        // that has visibly ended a couple of tiles out.
        pool->color[0] = 1.0f;
        pool->color[1] = 0.74f;
        pool->color[2] = 0.44f;
        pool->radius = 4.5f * REMASTER_TILE_UNITS;
        pool->intensity = 0.42f;
        sign->radius = 2.0f * REMASTER_TILE_UNITS;
        sign->intensity = 0.10f;
    }
}

// Effect time comes from field frames, not a wall clock, so a headless
// shot repeats exactly and a paused field freezes its water with it. The
// counter runs in sixtieths whichever logic rate the player picked. No
// effect period divides the wrap, so the wrap itself is a visible reset
// of clouds, caustics and fireflies; 32768 seconds puts it nine hours of
// continuous field time away, and float spacing there is still under
// four milliseconds, which every frequency in the shaders tolerates.
// (4096 seconds put that reset 68 minutes into a normal sitting.)
static float RemasterAnimSeconds(void)
{
    static u32 sTicks60 = 0;
    float seconds = (float)(sTicks60 % (u32)(REMASTER_ANIM_WRAP_SECONDS * 60)) / 60.0f;

    sTicks60 += SIM_Config_prj_GetConfig()->enable60fps ? 1 : 2;
    return seconds;
}

// The player's torso projected exactly the way the occluder cutout does it
// in fieldmap.c, because the tilt-shift focus has to follow the player the
// camera actually framed. Camera distance varies a lot by map, and horizon
// zones push the player well below centre, so a fixed focus line would blur
// the ground the player is standing on.
static float RemasterFocusScreenY(FieldSystem *fieldSystem, const MtxFx43 *view, const MtxFx44 *proj)
{
    const VecFx32 *pos;
    float px, py, pz, vx, vy, vz, cy, cw, ndcY;

    if (fieldSystem->playerAvatar == NULL) {
        return 0.52f;
    }
    pos = PlayerAvatar_GetPos(fieldSystem->playerAvatar);
    if (pos == NULL) {
        return 0.52f;
    }

    px = (float)pos->x / 4096.0f;
    py = (float)(pos->y + 10 * FX32_ONE) / 4096.0f;
    pz = (float)pos->z / 4096.0f;
    vx = px * ((float)view->_00 / 4096.0f) + py * ((float)view->_10 / 4096.0f)
        + pz * ((float)view->_20 / 4096.0f) + ((float)view->_30 / 4096.0f);
    vy = px * ((float)view->_01 / 4096.0f) + py * ((float)view->_11 / 4096.0f)
        + pz * ((float)view->_21 / 4096.0f) + ((float)view->_31 / 4096.0f);
    vz = px * ((float)view->_02 / 4096.0f) + py * ((float)view->_12 / 4096.0f)
        + pz * ((float)view->_22 / 4096.0f) + ((float)view->_32 / 4096.0f);
    cy = vx * ((float)proj->_01 / 4096.0f) + vy * ((float)proj->_11 / 4096.0f)
        + vz * ((float)proj->_21 / 4096.0f) + ((float)proj->_31 / 4096.0f);
    cw = vx * ((float)proj->_03 / 4096.0f) + vy * ((float)proj->_13 / 4096.0f)
        + vz * ((float)proj->_23 / 4096.0f) + ((float)proj->_33 / 4096.0f);

    if (cw <= 0.01f) {
        return 0.52f;
    }

    // NDC +1 is the top of the scene half; the frame wants 0 there. A
    // player the camera isn't framing at all -- cinematic moves offset
    // the target by tiles -- shouldn't pin the focus to an edge and blur
    // the subject, so offscreen falls back to the neutral line.
    ndcY = cy / cw;
    if (ndcY < -1.0f || ndcY > 1.0f) {
        return 0.52f;
    }
    return 0.5f - 0.5f * ndcY;
}

static FxRemasterShadowFrame sShadowFrame;
static float sTestSunY = -1.0f;
void FxRemaster_SetTestSunY(float y) { sTestSunY = y; }
static BOOL sShadowFrameValid = FALSE;

BOOL FxRemaster_CurrentShadowFrame(FxRemasterShadowFrame *out)
{
    if (!sShadowFrameValid) {
        return FALSE;
    }
    *out = sShadowFrame;
    if (sTestSunY >= 0.0f) {
        out->sunDir[1] = sTestSunY;
    }
    return TRUE;
}

BOOL FxRemaster_BeginFieldFrame(FieldSystem *fieldSystem, BOOL inDistortionWorld)
{
    sShadowFrameValid = FALSE;
    SIM_RemasterFrame frame;
    RemasterPreset preset;
    const MtxFx43 *view;
    const MtxFx44 *proj;
    const VecFx32 *camPos;
    const VecFx32 *target;
    int mapHeaderID, biome, baseKind, i;
    float baseIntensity, azimuth, elevation;
    u16 weather;
    BOOL outdoors;

    if (fieldSystem == NULL || fieldSystem->location == NULL || fieldSystem->saveData == NULL) {
        return FALSE;
    }

    mapHeaderID = fieldSystem->location->mapHeaderID;
    weather = FieldOverworldState_GetWeather(SaveData_GetFieldOverworldState(fieldSystem->saveData));

    view = NNS_G3dGlbGetCameraMtx();
    proj = NNS_G3dGlbGetProjectionMtx();
    camPos = NNS_G3dGlbGetCameraPos();
    target = NNS_G3dGlbGetCameraTarget();

    // Whether a frame will actually render here, which is narrower than
    // the config flag: the Distortion World never arms, and the backend
    // has no scene passes under GL or above internal scale 6. Arbitration
    // keys on this, so those paths keep the colour-mask water and canopy
    // shafts instead of losing them to a replacement that isn't running.
    BOOL eligible = SIM_Config_prj_RemasteredGraphics() && SIM_Remaster_CanRender()
        && !inDistortionWorld && mapHeaderID >= 0 && mapHeaderID < MAP_HEADER_COUNT
        && mapHeaderID != MAP_HEADER_NOTHING && mapHeaderID != MAP_HEADER_EVERYWHERE
        && !RemasterIsDistortionWorld(mapHeaderID)
        && view != NULL && proj != NULL && camPos != NULL && target != NULL;

    // Sync even when the remaster is off. This is what makes Continue, a
    // Distortion World zone change, Defog, and an Options toggle all land
    // on the next field frame instead of waiting for a map change, and it
    // costs a couple of comparisons when nothing moved. Note this also
    // means FX-opted-in headless shots now get the weather a Continue
    // load always should have had; default goldens don't move, because
    // both passes stay blocked there.
    FxWeather_SyncMap(mapHeaderID, weather, eligible);

    if (!eligible) {
        return FALSE;
    }

    outdoors = RemasterIsOutdoors(mapHeaderID);
    biome = RemasterBiome(mapHeaderID, outdoors);
    FxWeather_GetBaseMood(&baseKind, &baseIntensity);
    // A bespoke aura only provides ambience while the weather pass runs.
    // With Weather FX off, its kind shouldn't also take the motes,
    // fireflies and rain rings' cause away.
    if (!FxWeather_WeatherFxEnabled()) {
        baseKind = 0;
    }
    (void)baseIntensity;

    memset(&frame, 0, sizeof(frame));
    frame.active = 1;
    frame.outdoors = outdoors ? 1 : 0;
    frame.biome = biome;

    if (outdoors) {
        RemasterPresetForMinutes(&preset, (float)GetSecondsSinceMidnight() / 60.0f);
        frame.rain = RemasterApplyWeather(&preset, mapHeaderID, biome, weather, baseKind) ? 1 : 0;
    } else {
        // The Underground is a cave with furniture. Everything filed as a
        // cave that isn't open to the sky takes the cave preset, Old
        // Chateau and the ironworks included; dust and contact shading suit
        // them better than an interior grade would.
        u32 mapType = MapHeader_GetMapType((enum MapHeaderID)mapHeaderID);
        preset = (mapType == MAP_TYPE_CAVE || mapType == MAP_TYPE_UNDERGROUND) ? sPresetCave : sPresetIndoor;
        frame.rain = 0;
    }

    RemasterBlendPreset(&preset, mapHeaderID, weather, baseKind, outdoors);

    // MTX_LookAt puts right, up, and back in the view matrix columns. The
    // matrix is authoritative for the stock camera, the Gen 5 camera,
    // scenic zones, roll, history lag, and target offsets alike, and the
    // Camera struct's angle fields aren't.
    frame.right[0] = (float)view->_00 / 4096.0f;
    frame.right[1] = (float)view->_10 / 4096.0f;
    frame.right[2] = (float)view->_20 / 4096.0f;
    frame.up[0] = (float)view->_01 / 4096.0f;
    frame.up[1] = (float)view->_11 / 4096.0f;
    frame.up[2] = (float)view->_21 / 4096.0f;
    frame.back[0] = (float)view->_02 / 4096.0f;
    frame.back[1] = (float)view->_12 / 4096.0f;
    frame.back[2] = (float)view->_22 / 4096.0f;
    frame.camPos[0] = (float)camPos->x / 4096.0f;
    frame.camPos[1] = (float)camPos->y / 4096.0f;
    frame.camPos[2] = (float)camPos->z / 4096.0f;
    frame.target[0] = (float)target->x / 4096.0f;
    frame.target[1] = (float)target->y / 4096.0f;
    frame.target[2] = (float)target->z / 4096.0f;

    // MtxFx44 memory order, _00 through _33. This is the unbiased field
    // projection; the billboard pass later adds its depth bias to a copy,
    // which moves clip Z only and leaves captured position true.
    {
        const fx32 projWords[16] = {
            proj->_00,
            proj->_01,
            proj->_02,
            proj->_03,
            proj->_10,
            proj->_11,
            proj->_12,
            proj->_13,
            proj->_20,
            proj->_21,
            proj->_22,
            proj->_23,
            proj->_30,
            proj->_31,
            proj->_32,
            proj->_33,
        };
        for (i = 0; i < 16; i++) {
            frame.proj[i] = (float)projWords[i] / 4096.0f;
        }
    }

    // Azimuth 0 is north (-Z) and positive angles run toward east (+X), so
    // a northeastern morning sun throws shadows diagonally toward the
    // camera. Indoors shadow is 0 and the direction is straight up, which
    // is unit length and keeps shader math honest without implying a sun.
    azimuth = preset.azimuthDeg * (REMASTER_PI / 180.0f);
    elevation = preset.elevationDeg * (REMASTER_PI / 180.0f);
    frame.sunDir[0] = cosf(elevation) * sinf(azimuth);
    frame.sunDir[1] = sinf(elevation);
    frame.sunDir[2] = -cosf(elevation) * cosf(azimuth);
    if (!outdoors) {
        frame.sunDir[0] = 0.0f;
        frame.sunDir[1] = 1.0f;
        frame.sunDir[2] = 0.0f;
    }

    frame.penumbraUnits = preset.penumbraUnits;
    frame.shadow = preset.shadow;
    frame.aoMax = preset.aoMax;
    frame.cloudMax = preset.cloudMax;
    frame.dapple = preset.dapple;
    frame.caustic = preset.caustic;
    frame.glint = preset.glint;
    frame.foam = preset.foam;
    frame.emissive = preset.emissive;
    frame.pointLights = preset.pointLights;
    frame.dof = preset.dof;
    frame.hazeMax = preset.hazeMax;
    frame.motes = preset.motes;
    frame.fireflies = preset.fireflies;
    frame.saturation = preset.saturation;
    frame.contrast = preset.contrast;
    for (i = 0; i < 3; i++) {
        frame.shadowTint[i] = preset.shadowTint[i];
        frame.haze[i] = preset.haze[i];
        frame.whiteBalance[i] = preset.whiteBalance[i];
    }
    RemasterWaterTint(&frame, mapHeaderID);

    frame.animSeconds = RemasterAnimSeconds();
    frame.focusScreenY = RemasterFocusScreenY(fieldSystem, view, proj);

    // Entrances only matter once the lamps are on, and the scan walks every
    // loaded chunk's props, so daytime frames don't pay for it.
    if (outdoors && frame.pointLights > 0.0f) {
        RemasterAddEntranceLights(&frame, fieldSystem);
    }

    SIM_Remaster_SetFieldFrame(&frame);
    if (outdoors && frame.shadow > 0.001f) {
        memcpy(sShadowFrame.sunDir, frame.sunDir, sizeof(sShadowFrame.sunDir));
        memcpy(sShadowFrame.target, frame.target, sizeof(sShadowFrame.target));
        memcpy(sShadowFrame.back, frame.back, sizeof(sShadowFrame.back));
        sShadowFrame.penumbraUnits = frame.penumbraUnits > 0.0f ? frame.penumbraUnits : 2.0f;
        sShadowFrameValid = TRUE;
    }
    return TRUE;
}

void FxRemaster_EndFieldDraws(void)
{
    sShadowFrameValid = FALSE;
    SIM_Remaster_EndFieldDraws();
}

void FxRemaster_OnFieldExit(void)
{
    // The renderer consumes a frame once in G3EndFrame and clears it, so a
    // normal exit has nothing to clean up. This covers the field that tears
    // down between arming a frame and finishing its draws, which needs the
    // stored frame dropped too, not just capture disarmed. The preset
    // blend resets with it, so the next field doesn't fade in from a map
    // the player left through a battle or a menu.
    sShadowFrameValid = FALSE;
    SIM_Remaster_CancelFieldFrame();
    sBlendValid = FALSE;
}

// Exact texture-name material classes.
//
// This table came from the real asset sets, not from guessing at names:
// 87 map texture sets and 72 prop texture sets hold 2,430 unique texture
// names between them, and every name below is one of them. Material light
// masks from the NSBMD models did most of the sorting, because Platinum
// already marks its windows with Light 2 and its lamp heads, glass doors,
// and signs with Light 3; the fldtanime entry list found the animated
// water, and the custom-map tools name their own emissive materials.
//
// No substring matching anywhere, and no colour heuristic behind it.
// searock is boulders, beach and seaside3 are sand and cliff, dun_mag and
// lavafall are lava, sp_ice and c09_ice are ice, tv_01 through tv_16 are
// the Jubilife TV station's floors and walls rather than televisions, and
// ec_glow is one atlas that carries lamp pools, shard glow, and contact
// shadows at once. Mixed building atlases stay class 0 for a related
// reason: pcwall, pcloof, fact_win, and
// r215_crate put lit glass and plain wall in the same texture, and calling
// the whole texture a window would stop the building receiving shadows or
// contact shading at all. Dedicated textures only.
//
// bf_lake earns its place as Battle Frontier water. The Distortion World
// reuses it as lakebed, but that place never arms a remaster frame, so the
// classification can't reach it.
//
// The first screenshot round re-sorted the shoreline names by their actual
// pixels rather than their names, because the shore foam mixes toward
// near-white and anything misfiled there glows. ef_bank and vb_bank are
// deep royal-blue depth contours, the eddies are plunge-pool water,
// lakep.1 and bf_lakep.1 are animated blue water overlays, and my_sea is
// the shaded contact ring under the Canalave yacht, so all of those are
// water now; foam, ripple and surf textures stay shore. hamabe and
// asahamabe are mostly cream sand with a water gradient, and r215_shore is
// wet mud and grass overhang with a few foam texels, so they aren't listed
// at all. Neither is ev_window: despite the name it's the 15x15
// rose-window pavement medallion under the Route 218 fountain, and as a
// window the whole plaza took no shadow, no contact shading and almost no
// lamplight, which left the middle of the frame looking unlit.
typedef struct RemasterTextureClass {
    const char *name;
    int materialClass;
} RemasterTextureClass;

// Sorted by name for bsearch. Keep it that way when adding a texture.
static const RemasterTextureClass sTextureClasses[] = {
    { "area4_gate_a", SIM_REMASTER_MAT_SCREEN },
    { "asasea", SIM_REMASTER_MAT_WATER },
    { "atr_glass", SIM_REMASTER_MAT_WINDOW },
    { "atr_skylight", SIM_REMASTER_MAT_WINDOW },
    { "azt_win01", SIM_REMASTER_MAT_WINDOW },
    { "azt_win02", SIM_REMASTER_MAT_WINDOW },
    { "b2_sea_zanami", SIM_REMASTER_MAT_SHORE },
    { "b2_tw_win", SIM_REMASTER_MAT_WINDOW },
    { "b_tower1_mado", SIM_REMASTER_MAT_WINDOW },
    { "b_tower2_mado", SIM_REMASTER_MAT_WINDOW },
    { "bf_lake", SIM_REMASTER_MAT_WATER },
    { "bf_lakep.1", SIM_REMASTER_MAT_WATER },
    { "bf_light", SIM_REMASTER_MAT_LAMP },
    { "bf_light2", SIM_REMASTER_MAT_LAMP },
    { "c1_b01_4", SIM_REMASTER_MAT_WINDOW },
    { "c1_b03_3", SIM_REMASTER_MAT_WINDOW },
    { "c1_fun2", SIM_REMASTER_MAT_WATER },
    { "c1_lamp01", SIM_REMASTER_MAT_LAMP },
    { "c1_lamp02", SIM_REMASTER_MAT_LAMP },
    { "c1_o02b", SIM_REMASTER_MAT_LAMP },
    { "c1_s01_c", SIM_REMASTER_MAT_WINDOW },
    { "c1_s02_3.1", SIM_REMASTER_MAT_SCREEN },
    { "c1_s03_c", SIM_REMASTER_MAT_SCREEN },
    { "c1_s03_d", SIM_REMASTER_MAT_WINDOW },
    { "c2_light_a", SIM_REMASTER_MAT_LAMP },
    { "c5_door_s", SIM_REMASTER_MAT_SCREEN },
    { "c5_light", SIM_REMASTER_MAT_LAMP },
    { "c5_s03_b", SIM_REMASTER_MAT_SCREEN },
    { "cb_lantern", SIM_REMASTER_MAT_LAMP },
    { "cn_beacon", SIM_REMASTER_MAT_LAMP },
    { "cn_darklamp", SIM_REMASTER_MAT_LAMP },
    { "cn_lamp", SIM_REMASTER_MAT_LAMP },
    { "ct_h_mado", SIM_REMASTER_MAT_WINDOW },
    { "cvn_cabin", SIM_REMASTER_MAT_WINDOW },
    { "cvn_foam", SIM_REMASTER_MAT_SHORE },
    { "cvn_lamp", SIM_REMASTER_MAT_LAMP },
    { "cvn_water", SIM_REMASTER_MAT_WATER },
    { "cvn_win", SIM_REMASTER_MAT_WINDOW },
    { "cvp_foam", SIM_REMASTER_MAT_SHORE },
    { "cvp_lamp", SIM_REMASTER_MAT_LAMP },
    { "cvp_water", SIM_REMASTER_MAT_WATER },
    { "cvs_foam", SIM_REMASTER_MAT_SHORE },
    { "cvs_lamp", SIM_REMASTER_MAT_LAMP },
    { "cvs_water", SIM_REMASTER_MAT_WATER },
    { "cvs_win", SIM_REMASTER_MAT_WINDOW },
    { "d32_s01e", SIM_REMASTER_MAT_SCREEN },
    { "d32_s02c", SIM_REMASTER_MAT_SCREEN },
    { "d32_s03c", SIM_REMASTER_MAT_SCREEN },
    { "d32_s04b", SIM_REMASTER_MAT_SCREEN },
    { "d32_s04d", SIM_REMASTER_MAT_SCREEN },
    { "d32_s06d", SIM_REMASTER_MAT_SCREEN },
    { "door_wi01", SIM_REMASTER_MAT_SCREEN },
    { "dun_sea", SIM_REMASTER_MAT_WATER },
    { "ec_light", SIM_REMASTER_MAT_LAMP },
    { "ef_bank", SIM_REMASTER_MAT_WATER },
    { "ef_brink", SIM_REMASTER_MAT_FALLS },
    { "ef_eddy", SIM_REMASTER_MAT_WATER },
    { "ef_falls", SIM_REMASTER_MAT_FALLS },
    { "ef_foam", SIM_REMASTER_MAT_SHORE },
    { "ef_ripple", SIM_REMASTER_MAT_SHORE },
    { "ef_stream", SIM_REMASTER_MAT_WATER },
    { "etn_foam", SIM_REMASTER_MAT_SHORE },
    { "etn_lamp", SIM_REMASTER_MAT_LAMP },
    { "etn_water", SIM_REMASTER_MAT_WATER },
    { "etn_win", SIM_REMASTER_MAT_WINDOW },
    { "ev_crystal", SIM_REMASTER_MAT_SCREEN },
    { "ev_eddy", SIM_REMASTER_MAT_WATER },
    { "ev_falls", SIM_REMASTER_MAT_FALLS },
    { "ev_flame", SIM_REMASTER_MAT_LAMP },
    { "ev_foam", SIM_REMASTER_MAT_SHORE },
    { "ev_o01", SIM_REMASTER_MAT_SCREEN },
    { "ev_ripple", SIM_REMASTER_MAT_SHORE },
    { "ev_water", SIM_REMASTER_MAT_WATER },
    { "flo_foam", SIM_REMASTER_MAT_SHORE },
    { "flo_lamp", SIM_REMASTER_MAT_LAMP },
    { "flo_water", SIM_REMASTER_MAT_WATER },
    { "flo_win", SIM_REMASTER_MAT_WINDOW },
    { "g_demo_d1", SIM_REMASTER_MAT_SCREEN },
    { "g_demo_d2", SIM_REMASTER_MAT_SCREEN },
    { "g_demo_dp", SIM_REMASTER_MAT_SCREEN },
    { "g_demo_p1", SIM_REMASTER_MAT_SCREEN },
    { "g_demo_p2", SIM_REMASTER_MAT_SCREEN },
    { "game_king", SIM_REMASTER_MAT_SCREEN },
    { "gate_3", SIM_REMASTER_MAT_SCREEN },
    { "gnd_foam", SIM_REMASTER_MAT_SHORE },
    { "gnd_lamp", SIM_REMASTER_MAT_LAMP },
    { "gnd_water", SIM_REMASTER_MAT_WATER },
    { "gnd_win", SIM_REMASTER_MAT_WINDOW },
    { "gym8_sparc", SIM_REMASTER_MAT_SCREEN },
    { "gym_door00", SIM_REMASTER_MAT_SCREEN },
    { "gymc", SIM_REMASTER_MAT_SCREEN },
    { "h_mado", SIM_REMASTER_MAT_WINDOW },
    { "h_mado2", SIM_REMASTER_MAT_WINDOW },
    { "hh_lantern", SIM_REMASTER_MAT_LAMP },
    { "jb_glass", SIM_REMASTER_MAT_WINDOW },
    { "jb_lamp", SIM_REMASTER_MAT_LAMP },
    { "jb_neon", SIM_REMASTER_MAT_SCREEN },
    { "jcn_foam", SIM_REMASTER_MAT_SHORE },
    { "jcn_lamp", SIM_REMASTER_MAT_LAMP },
    { "jcn_screen", SIM_REMASTER_MAT_DISPLAY },
    { "jcn_water", SIM_REMASTER_MAT_WATER },
    { "jcn_win", SIM_REMASTER_MAT_WINDOW },
    { "ko_light", SIM_REMASTER_MAT_LAMP },
    { "l_lake", SIM_REMASTER_MAT_WATER },
    { "lake", SIM_REMASTER_MAT_WATER },
    { "lakep.1", SIM_REMASTER_MAT_WATER },
    { "light.1", SIM_REMASTER_MAT_LAMP },
    { "light.2", SIM_REMASTER_MAT_LAMP },
    { "light.3", SIM_REMASTER_MAT_LAMP },
    { "lv_flame", SIM_REMASTER_MAT_LAMP },
    { "m_bf04_mado01", SIM_REMASTER_MAT_WINDOW },
    { "m_bf04_mado02", SIM_REMASTER_MAT_WINDOW },
    { "m_bf05_light03", SIM_REMASTER_MAT_SCREEN },
    { "m_depanel01", SIM_REMASTER_MAT_SCREEN },
    { "m_depanel02", SIM_REMASTER_MAT_SCREEN },
    { "m_depanel03", SIM_REMASTER_MAT_SCREEN },
    { "m_depanel03gray", SIM_REMASTER_MAT_SCREEN },
    { "m_depanel04", SIM_REMASTER_MAT_SCREEN },
    { "m_depanel05", SIM_REMASTER_MAT_SCREEN },
    { "m_depanel06", SIM_REMASTER_MAT_SCREEN },
    { "mc_gamen.1", SIM_REMASTER_MAT_SCREEN },
    { "mechLight", SIM_REMASTER_MAT_SCREEN },
    { "mechLight2", SIM_REMASTER_MAT_SCREEN },
    { "my_glass", SIM_REMASTER_MAT_WINDOW },
    { "my_radar", SIM_REMASTER_MAT_SCREEN },
    { "my_sea", SIM_REMASTER_MAT_WATER },
    { "my_sign_1f_dn", SIM_REMASTER_MAT_SCREEN },
    { "my_sign_2f_dn", SIM_REMASTER_MAT_SCREEN },
    { "my_sign_2f_up", SIM_REMASTER_MAT_SCREEN },
    { "my_sign_3f_up", SIM_REMASTER_MAT_SCREEN },
    { "my_swell", SIM_REMASTER_MAT_WATER },
    { "neon3", SIM_REMASTER_MAT_SCREEN },
    { "numa_a", SIM_REMASTER_MAT_PUDDLE },
    { "numa_a2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_b", SIM_REMASTER_MAT_PUDDLE },
    { "numa_b2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_c", SIM_REMASTER_MAT_PUDDLE },
    { "numa_c2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_d", SIM_REMASTER_MAT_PUDDLE },
    { "numa_d2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_e", SIM_REMASTER_MAT_PUDDLE },
    { "numa_e2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_f1b", SIM_REMASTER_MAT_PUDDLE },
    { "numa_f1c", SIM_REMASTER_MAT_PUDDLE },
    { "numa_f1de", SIM_REMASTER_MAT_PUDDLE },
    { "numa_f2b", SIM_REMASTER_MAT_PUDDLE },
    { "numa_f2c.1", SIM_REMASTER_MAT_PUDDLE },
    { "numa_f2de", SIM_REMASTER_MAT_PUDDLE },
    { "numa_ka", SIM_REMASTER_MAT_PUDDLE },
    { "numa_ka2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_kb", SIM_REMASTER_MAT_PUDDLE },
    { "numa_kb2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_kc", SIM_REMASTER_MAT_PUDDLE },
    { "numa_kc2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_kd", SIM_REMASTER_MAT_PUDDLE },
    { "numa_kd2", SIM_REMASTER_MAT_PUDDLE },
    { "numa_ke", SIM_REMASTER_MAT_PUDDLE },
    { "numa_ke2", SIM_REMASTER_MAT_PUDDLE },
    { "p_screen", SIM_REMASTER_MAT_SCREEN },
    { "park_mark", SIM_REMASTER_MAT_SCREEN },
    { "pc.1", SIM_REMASTER_MAT_SCREEN },
    { "pc.2", SIM_REMASTER_MAT_SCREEN },
    { "pc_door01", SIM_REMASTER_MAT_SCREEN },
    { "pc_moni.1", SIM_REMASTER_MAT_SCREEN },
    { "pc_moni.2", SIM_REMASTER_MAT_SCREEN },
    { "pc_moni.3", SIM_REMASTER_MAT_SCREEN },
    { "pc_moni.4", SIM_REMASTER_MAT_SCREEN },
    { "pool_w", SIM_REMASTER_MAT_WATER },
    { "pool_w2", SIM_REMASTER_MAT_WATER },
    { "puddle", SIM_REMASTER_MAT_PUDDLE },
    { "puddle_b", SIM_REMASTER_MAT_PUDDLE },
    { "puddle_x", SIM_REMASTER_MAT_PUDDLE },
    { "puddleb_x", SIM_REMASTER_MAT_PUDDLE },
    { "puddlep", SIM_REMASTER_MAT_PUDDLE },
    { "puddlep_dun", SIM_REMASTER_MAT_PUDDLE },
    { "puddlep_x", SIM_REMASTER_MAT_PUDDLE },
    { "puddlep_x2", SIM_REMASTER_MAT_PUDDLE },
    { "r202_brook", SIM_REMASTER_MAT_WATER },
    { "r202_lantern", SIM_REMASTER_MAT_LAMP },
    { "r206_cy6", SIM_REMASTER_MAT_LAMP },
    { "r206_cy7", SIM_REMASTER_MAT_LAMP },
    { "r223_foam", SIM_REMASTER_MAT_SHORE },
    { "rd_lamp", SIM_REMASTER_MAT_LAMP },
    { "sa_flame", SIM_REMASTER_MAT_LAMP },
    { "sa_window", SIM_REMASTER_MAT_WINDOW },
    { "sea", SIM_REMASTER_MAT_WATER },
    { "sitenLight", SIM_REMASTER_MAT_SCREEN },
    { "sol_candle", SIM_REMASTER_MAT_LAMP },
    { "sp_lantern", SIM_REMASTER_MAT_LAMP },
    { "ss_glow", SIM_REMASTER_MAT_LAMP },
    { "t4_s01_b", SIM_REMASTER_MAT_SCREEN },
    { "taki", SIM_REMASTER_MAT_FALLS },
    { "taki_top", SIM_REMASTER_MAT_FALLS },
    { "tetsu_mado", SIM_REMASTER_MAT_WINDOW },
    { "tv.1", SIM_REMASTER_MAT_SCREEN },
    { "tv.2", SIM_REMASTER_MAT_SCREEN },
    { "tv01.1", SIM_REMASTER_MAT_SCREEN },
    { "tv01.2", SIM_REMASTER_MAT_SCREEN },
    { "vb_bank", SIM_REMASTER_MAT_WATER },
    { "vb_brook", SIM_REMASTER_MAT_WATER },
    { "vb_eddy", SIM_REMASTER_MAT_WATER },
    { "vb_falls", SIM_REMASTER_MAT_FALLS },
    { "vb_foam", SIM_REMASTER_MAT_SHORE },
    { "vb_lamp", SIM_REMASTER_MAT_LAMP },
    { "vb_ripple", SIM_REMASTER_MAT_SHORE },
    { "vb_stream", SIM_REMASTER_MAT_WATER },
    { "vb_surf", SIM_REMASTER_MAT_SHORE },
    { "vb_waterfall", SIM_REMASTER_MAT_FALLS },
    { "vs_lamp", SIM_REMASTER_MAT_LAMP },
    { "vs_mega_glow", SIM_REMASTER_MAT_SCREEN },
    { "vs_neon", SIM_REMASTER_MAT_SCREEN },
    { "wifi_mark", SIM_REMASTER_MAT_SCREEN },
    { "win03", SIM_REMASTER_MAT_WINDOW },
    { "win_jpn01", SIM_REMASTER_MAT_WINDOW },
    { "win_sch1", SIM_REMASTER_MAT_WINDOW },
    { "win_sch2", SIM_REMASTER_MAT_WINDOW },
    { "window01", SIM_REMASTER_MAT_WINDOW },
    { "window02", SIM_REMASTER_MAT_WINDOW },
    { "wtk_kabe_garasu", SIM_REMASTER_MAT_WINDOW },
    { "wtk_kabe_garasu2", SIM_REMASTER_MAT_WINDOW },
    { "wtk_kabe_garasu3", SIM_REMASTER_MAT_WINDOW },
    { "ww_i_lamp", SIM_REMASTER_MAT_LAMP },
    { "ww_i_window", SIM_REMASTER_MAT_WINDOW },
    { "ww_lamp", SIM_REMASTER_MAT_LAMP },
    { "ww_oblend", SIM_REMASTER_MAT_WATER },
    { "ww_ofallfoam", SIM_REMASTER_MAT_SHORE },
    { "ww_ofalls", SIM_REMASTER_MAT_FALLS },
    { "ww_ofoam", SIM_REMASTER_MAT_SHORE },
    { "ww_oriver", SIM_REMASTER_MAT_WATER },
    { "ww_oriverin", SIM_REMASTER_MAT_WATER },
    { "ww_ostill", SIM_REMASTER_MAT_WATER },
    { "ww_sglass", SIM_REMASTER_MAT_WINDOW },
    { "ww_swin", SIM_REMASTER_MAT_WINDOW },
    { "ww_swin2", SIM_REMASTER_MAT_WINDOW },
    { "ww_wlamp", SIM_REMASTER_MAT_LAMP },
};

static int RemasterTextureClassCompare(const void *key, const void *entry)
{
    return strcmp((const char *)key, ((const RemasterTextureClass *)entry)->name);
}

int FxRemaster_TextureClass(const char *name)
{
    const RemasterTextureClass *entry;

    if (name == NULL || name[0] == 0) {
        return SIM_REMASTER_MAT_NONE;
    }

    entry = (const RemasterTextureClass *)bsearch(name, sTextureClasses, sizeof(sTextureClasses) / sizeof(sTextureClasses[0]), sizeof(sTextureClasses[0]), RemasterTextureClassCompare);
    return entry != NULL ? entry->materialClass : SIM_REMASTER_MAT_NONE;
}
