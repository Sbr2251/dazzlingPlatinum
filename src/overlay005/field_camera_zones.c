#include "overlay005/field_camera_zones.h"

#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/field/map.h"

#include "field/field_system.h"

#include "camera.h"
#include "field_task.h"
#include "player_avatar.h"

#ifdef SDK_PORT
#include "port/sim_config_prj.h"
#endif

#define F32_DEG_TO_IDX(__deg) ((s32)(s16)FX_DEG_TO_IDX(FX32_CONST(__deg)))

// Each frame the current offset moves 1/EASE_DIVISOR of the way to the target.
#define EASE_DIVISOR 6

// Safe clamping bounds for zone-adjusted cameras (prevents Gen 5 base + zone
// deltas from overshooting past horizon or flipping behind target).
#define CAMERA_ZONE_MIN_PITCH_IDX (-F32_DEG_TO_IDX(75.0))
#define CAMERA_ZONE_MAX_PITCH_IDX (-F32_DEG_TO_IDX(6.0))
#define CAMERA_ZONE_MIN_DIST      FX32_CONST(92.0)
#define CAMERA_ZONE_MAX_DIST      FX32_CONST(1800.0)
#define CAMERA_ZONE_MIN_FOV_IDX   F32_DEG_TO_IDX(4.0)
#define CAMERA_ZONE_MAX_FOV_IDX   F32_DEG_TO_IDX(22.0)

enum CameraZoneAxis {
    CAMERA_ZONE_AXIS_X = 0,
    CAMERA_ZONE_AXIS_Z,
};

// A camera zone is an axis-aligned box of absolute map tiles (inclusive) on a
// single map header. Inside the box the zone weight is 1; it falls off
// linearly to 0 over fadeTiles tiles outside the box. The weight is also
// scaled by the player's progress along the given axis, from progressStart
// (weight 0) to progressEnd (weight 1). Both may run in either direction.
//
// When multiple zones overlap and their weights sum above 1, they cross-fade
// via weighted average so adjacent zones (e.g. Overlook -> Bridge) transition
// smoothly without overshooting.
//
// At full weight the camera offsets are applied relative to the active base
// camera and clamped to safe final pitch/distance/FOV bounds:
//   pitchDelta     : angle index units (positive = flatter / lower horizon)
//   yawDelta       : angle index units (positive = rotate camera east around target)
//   distanceDelta  : fx32 world units (negative = closer)
//   fovDelta       : angle index units (positive = wider vertical half-FOV)
//   nearDelta      : fx32 world units (negative = closer near clip)
//   farDelta       : fx32 world units (positive = farther far clip)
//   targetOffsetX  : fx32 world units (positive = look further east ahead)
//   targetOffsetY  : fx32 world units (positive = look higher above player feet)
//   targetOffsetZ  : fx32 world units (negative = look further north ahead)
//   horizonWeight  : 0 or FX32_ONE (enables skybox/horizon backdrop)
//   gen5Only       : TRUE to gate behind SIM_Config_prj_Gen5FieldCamera()
typedef struct CameraZone {
    u16 mapHeaderID;
    u8 axis;
    u8 fadeTiles;
    s16 x0, z0, x1, z1;
    s16 progressStart;
    s16 progressEnd;
    s32 pitchDelta;
    s32 yawDelta;
    fx32 distanceDelta;
    s32 fovDelta;
    fx32 nearDelta;
    fx32 farDelta;
    fx32 targetOffsetX;
    fx32 targetOffsetY;
    fx32 targetOffsetZ;
    fx32 horizonWeight;
    BOOL gen5Only;
} CameraZone;

// Stock CAMERA_TYPE_DEFAULT (field_camera.c):
//   pitch -59.0515 deg, distance 666.922, fovY 8.0914 deg (half-FOV),
//   nearClip 150, farClip 900.
// Gen 5 CAMERA_TYPE_DEFAULT:
//   pitch -44.0 deg, distance 385.0, fovY 14.3 deg (half-FOV),
//   nearClip 35, farClip 1700.
// Stock CAMERA_TYPE_ZOOMED_IN (Lake Verity):
//   pitch -54.657 deg, distance 515.456.
static const CameraZone sCameraZones[] = {
    {
        // Lake Verity castle open staircase, see tools/lake_verity/layout.py
        // Always active (classic + Gen 5) so Lake Verity golden tests stay identical.
        .mapHeaderID = MAP_HEADER_LAKE_VERITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 2,
        .x0 = 23,
        .z0 = 29,
        .x1 = 24,
        .z1 = 37,
        .progressStart = 37,
        .progressEnd = 30,
        .pitchDelta = F32_DEG_TO_IDX(10.656982421875),
        .distanceDelta = FX32_CONST(-55.4560546875),
        .gen5Only = FALSE,
    },
    {
        // Route 218 Zone A: East Overlook Grand Reveal (h = 2.0 terrace, x=107..115, z=745..754).
        // Ascending the East Grand Staircase opens the live skybox horizon (-39 deg pitch,
        // +24 dist, +1.2 deg FOV) and orbits the camera slightly east (+5 deg yaw) so it
        // glances northwest across the moonlit lagoon toward the Gardevoir Fountain and
        // northern waterfalls. With fadeTiles=4, weight hits 0 cleanly at x=119 and z=758,
        // well before the East Jubilife Gate warps at (121, 758..759).
        .mapHeaderID = MAP_HEADER_ROUTE_218,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 4,
        .x0 = 107,
        .z0 = 745,
        .x1 = 115,
        .z1 = 754,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(11.0),
        .yawDelta = F32_DEG_TO_IDX(5.0),
        .distanceDelta = FX32_CONST(24.0),
        .fovDelta = F32_DEG_TO_IDX(1.2),
        .nearDelta = 0,
        .farDelta = FX32_CONST(600.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-10.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Route 218 Zone B1: East Sweeping Moonbridge Crossing (x=101..106, z=750..754).
        // Smoothly cross-fades from the East Overlook into an arched-bridge sweep
        // (-40 deg pitch, +6 deg yaw looking northwest toward the Sanctuary Island,
        // +28 dist, +1.2 deg FOV) with continuous horizonWeight=FX32_ONE.
        .mapHeaderID = MAP_HEADER_ROUTE_218,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 3,
        .x0 = 101,
        .z0 = 750,
        .x1 = 106,
        .z1 = 754,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(10.0),
        .yawDelta = F32_DEG_TO_IDX(6.0),
        .distanceDelta = FX32_CONST(28.0),
        .fovDelta = F32_DEG_TO_IDX(1.2),
        .nearDelta = 0,
        .farDelta = FX32_CONST(600.0),
        .targetOffsetY = FX32_CONST(12.0),
        .targetOffsetZ = FX32_CONST(-12.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Route 218 Zone C: Central Gardevoir Fountain Sanctuary Hero Reveal (x=88..100, z=746..758).
        // Stepping onto the raised octagonal plaza centers yaw (0 deg), glides gently in
        // (-28 dist -> 387u), and flattens pitch (+13 deg -> -37 deg grounded hero angle)
        // to frame the Gardevoir Fountain (93..95, 750..752), Rift Conduit Crystal, and
        // northern waterfalls. Weighted cross-fade with Zones B1/B2 keeps sumWeight >= 1
        // and horizonWeight locked at FX32_ONE across both moonbridge transitions.
        .mapHeaderID = MAP_HEADER_ROUTE_218,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 3,
        .x0 = 88,
        .z0 = 746,
        .x1 = 100,
        .z1 = 758,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(13.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(-28.0),
        .fovDelta = F32_DEG_TO_IDX(1.6),
        .nearDelta = 0,
        .farDelta = FX32_CONST(700.0),
        .targetOffsetY = FX32_CONST(16.0),
        .targetOffsetZ = FX32_CONST(-14.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Route 218 Zone B2: West Arched Moonbridge Crossing (x=82..86, z=750..754).
        // Symmetric return sweep across the west bridge (-41.5 deg pitch, -5 deg yaw
        // orbiting camera west to look northeast back toward the Sanctuary Island while
        // turning away from the x=64 western edge). With fadeTiles=3, weight hits 0
        // cleanly at x=79, well before the West Canalave Gate warps at (70, 754..755).
        .mapHeaderID = MAP_HEADER_ROUTE_218,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 3,
        .x0 = 82,
        .z0 = 750,
        .x1 = 86,
        .z1 = 754,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(8.5),
        .yawDelta = -F32_DEG_TO_IDX(5.0),
        .distanceDelta = FX32_CONST(18.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .nearDelta = 0,
        .farDelta = FX32_CONST(500.0),
        .targetOffsetY = FX32_CONST(8.0),
        .targetOffsetZ = FX32_CONST(-10.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Pull back from the benches to frame the yacht, the boarding gate
        // and the ramp leading up to the rival bridge in a single view.
        .mapHeaderID = MAP_HEADER_CANALAVE_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 48,
        .z0 = 701,
        .x1 = 53,
        .z1 = 707,
        .progressStart = 709,
        .progressEnd = 704,
        .pitchDelta = F32_DEG_TO_IDX(14.0),
        .yawDelta = F32_DEG_TO_IDX(2.5),
        .distanceDelta = FX32_CONST(115.0),
        .fovDelta = F32_DEG_TO_IDX(4.0),
        .nearDelta = FX32_CONST(-12.0),
        .farDelta = FX32_CONST(1100.0),
        .targetOffsetY = FX32_CONST(46.0),
        .targetOffsetZ = FX32_CONST(-24.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Frame the climbing street from the bay. Ease back overhead as the
        // player reaches the houses so the lower roofs never hide the path.
        .mapHeaderID = MAP_HEADER_CANALAVE_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 6,
        .x0 = 42,
        .z0 = 686,
        .x1 = 56,
        .z1 = 702,
        .progressStart = 702,
        .progressEnd = 695,
        .pitchDelta = F32_DEG_TO_IDX(12.0),
        .yawDelta = F32_DEG_TO_IDX(1.5),
        .distanceDelta = FX32_CONST(75.0),
        .fovDelta = F32_DEG_TO_IDX(4.0),
        .nearDelta = FX32_CONST(-12.0),
        .farDelta = FX32_CONST(1200.0),
        .targetOffsetY = FX32_CONST(54.0),
        .targetOffsetZ = FX32_CONST(-24.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Look down a little more at the south rail so the wheelhouse
        // stays below the player's feet. Blend out before the gangway.
        .mapHeaderID = MAP_HEADER_CANALAVE_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 3,
        .x0 = 45,
        .z0 = 692,
        .x1 = 55,
        .z1 = 694,
        .progressStart = 692,
        .progressEnd = 693,
        .pitchDelta = -F32_DEG_TO_IDX(15.0),
        .yawDelta = F32_DEG_TO_IDX(1.5),
        .distanceDelta = FX32_CONST(75.0),
        .fovDelta = F32_DEG_TO_IDX(4.0),
        .nearDelta = FX32_CONST(-12.0),
        .farDelta = FX32_CONST(1200.0),
        .targetOffsetY = FX32_CONST(54.0),
        .targetOffsetZ = FX32_CONST(-24.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Mistral cutaway decks (1F-3F): widen the orthographic frame slightly
        // so both port and starboard railings, hull ends, and flanking ocean
        // sit cleanly in view across the central promenade.
        .mapHeaderID = MAP_HEADER_CANALAVE_YACHT_1F,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 31,
        .z1 = 31,
        .progressStart = 0,
        .progressEnd = 0,
        .fovDelta = F32_DEG_TO_IDX(0.55),
        .gen5Only = FALSE,
    },
    {
        .mapHeaderID = MAP_HEADER_CANALAVE_YACHT_2F,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 31,
        .z1 = 31,
        .progressStart = 0,
        .progressEnd = 0,
        .fovDelta = F32_DEG_TO_IDX(0.55),
        .gen5Only = FALSE,
    },
    {
        .mapHeaderID = MAP_HEADER_CANALAVE_YACHT_3F,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 31,
        .z1 = 31,
        .progressStart = 0,
        .progressEnd = 0,
        .fovDelta = F32_DEG_TO_IDX(0.55),
        .gen5Only = FALSE,
    },
    {
        // Canalave City Zone B2: West Library Bridge Approach (x=33..42, z=700..707).
        // Smoothly eases the camera back from the bridge span as the player descends
        // onto the West Library Terrace.
        .mapHeaderID = MAP_HEADER_CANALAVE_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 2,
        .x0 = 33,
        .z0 = 700,
        .x1 = 42,
        .z1 = 707,
        .progressStart = 709,
        .progressEnd = 703,
        .pitchDelta = F32_DEG_TO_IDX(12.0),
        .yawDelta = F32_DEG_TO_IDX(-3.0),
        .distanceDelta = FX32_CONST(-85.0),
        .fovDelta = F32_DEG_TO_IDX(2.0),
        .nearDelta = FX32_CONST(-12.0),
        .farDelta = FX32_CONST(1100.0),
        .targetOffsetY = FX32_CONST(5.0),
        .targetOffsetZ = FX32_CONST(-4.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Canalave City Zone C: Mid-town Garius Canal Bridge (x=44..50, z=722..726).
        // Driftveil/Skyarrow-style dynamic yaw sweep across the moored canal boats,
        // Gym Forge, and towering Skybridge as the player crosses the drawbridge.
        .mapHeaderID = MAP_HEADER_CANALAVE_CITY,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 2,
        .x0 = 44,
        .z0 = 722,
        .x1 = 50,
        .z1 = 726,
        .progressStart = 50,
        .progressEnd = 44,
        .pitchDelta = F32_DEG_TO_IDX(12.0),
        .yawDelta = F32_DEG_TO_IDX(7.0),
        .distanceDelta = FX32_CONST(-85.0),
        .fovDelta = F32_DEG_TO_IDX(2.0),
        .nearDelta = FX32_CONST(-12.0),
        .farDelta = FX32_CONST(500.0),
        .targetOffsetY = FX32_CONST(8.0),
        .targetOffsetZ = 0,
        .horizonWeight = 0,
        .gen5Only = TRUE,
    },
    {
        // Canalave City Zone D: South-to-North "Harbor Reveal" (x=40..61, z=732..750).
        // Walking north from South Canalave (z=749) toward the mid-town canal and
        // Garius Drawbridge (z=733) gently tilts the camera upward so the Twin-Tower
        // Skybridge rises above the town rooftops ahead.
        .mapHeaderID = MAP_HEADER_CANALAVE_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 3,
        .x0 = 40,
        .z0 = 732,
        .x1 = 61,
        .z1 = 750,
        .progressStart = 749,
        .progressEnd = 733,
        .pitchDelta = F32_DEG_TO_IDX(11.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(-45.0),
        .fovDelta = F32_DEG_TO_IDX(1.8),
        .nearDelta = 0,
        .farDelta = FX32_CONST(700.0),
        .targetOffsetY = FX32_CONST(8.0),
        .targetOffsetZ = 0,
        .horizonWeight = 0,
        .gen5Only = TRUE,
    },
    {
        // Snowpoint City: Grand Temple Avenue & Aurora Glacier Overlook.
        // Walking north from Snowpoint Gym plaza (z=216) up toward Snowpoint Temple
        // (z=198) smoothly lowers the camera toward -8 deg, revealing the
        // mountain range and live Aurora Borealis across the Arctic night sky.
        .mapHeaderID = MAP_HEADER_SNOWPOINT_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 3,
        .x0 = 359,
        .z0 = 197,
        .x1 = 375,
        .z1 = 216,
        .progressStart = 217,
        .progressEnd = 207,
        .pitchDelta = F32_DEG_TO_IDX(38.5),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(-245.0),
        .fovDelta = F32_DEG_TO_IDX(5.0),
        .nearDelta = FX32_CONST(-20.0),
        .farDelta = FX32_CONST(1100.0),
        .targetOffsetY = FX32_CONST(22.0),
        .targetOffsetZ = FX32_CONST(-8.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Sunyshore City: Solar Observatory Pier & Pokemon League Falls Overlook.
        // Walking north onto the pier (z=743 -> 740) lowers pitch to -8 deg and pulls
        // distance to 135 (keeping the camera north of Sunyshore's elevated blue skywalk
        // at z=748..751 so it never cuts across the foreground). Stepping south off the
        // pier (z=741 -> 743) glides smoothly back up to the -46.5 deg town view.
        .mapHeaderID = MAP_HEADER_SUNYSHORE_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 2,
        .x0 = 852,
        .z0 = 737,
        .x1 = 861,
        .z1 = 742,
        .progressStart = 743,
        .progressEnd = 740,
        .pitchDelta = F32_DEG_TO_IDX(38.5),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(-325.0),
        .fovDelta = F32_DEG_TO_IDX(5.0),
        .nearDelta = FX32_CONST(-22.0),
        .farDelta = FX32_CONST(1100.0),
        .targetOffsetY = FX32_CONST(20.0),
        .targetOffsetZ = FX32_CONST(-22.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Jubilife City: Metropolitan Central Boulevard & Skyline Vista.
        // Walking north past the South Intersection (z=780) toward Central Plaza
        // and Jubilife TV (z=756..744) gently tilts the Gen 5 camera toward -30.5 deg
        // so the overhead LED archways, glass skyline, and skybox frame the avenue.
        .mapHeaderID = MAP_HEADER_JUBILIFE_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 3,
        .x0 = 165,
        .z0 = 743,
        .x1 = 181,
        .z1 = 782,
        .progressStart = 782,
        .progressEnd = 758,
        .pitchDelta = F32_DEG_TO_IDX(16.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(-105.0),
        .fovDelta = F32_DEG_TO_IDX(2.5),
        .nearDelta = FX32_CONST(-20.0),
        .farDelta = FX32_CONST(600.0),
        .targetOffsetY = FX32_CONST(12.0),
        .targetOffsetZ = FX32_CONST(-6.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Hearthome City: Grand Contest Promenade & Cathedral-Parkland Skyline.
        // Walking north from the Upper Boulevard (z=703) under the Contest Hall
        // Triumphal Archway (z=696) lifts the view to reveal the wrought-iron
        // floral pergola, Contest Hall facade, twin bell spires, and live skybox.
        .mapHeaderID = MAP_HEADER_HEARTHOME_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 3,
        .x0 = 473,
        .z0 = 690,
        .x1 = 486,
        .z1 = 702,
        .progressStart = 703,
        .progressEnd = 694,
        .pitchDelta = F32_DEG_TO_IDX(30.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(-115.0),
        .fovDelta = F32_DEG_TO_IDX(4.5),
        .nearDelta = FX32_CONST(-20.0),
        .farDelta = FX32_CONST(1200.0),
        .targetOffsetY = FX32_CONST(18.0),
        .targetOffsetZ = FX32_CONST(-8.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Veilstone City Zone A: Meteor Shrine Sanctuary (SE crater terrace).
        // Walking east through the Basalt-and-Starlight Gateway Arch (x=720) into
        // the Fallen Star sanctuary gently lowers pitch and pans slightly east,
        // framing the glowing Mega Starlight monoliths, craters, and skybox.
        .mapHeaderID = MAP_HEADER_VEILSTONE_CITY,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 3,
        .x0 = 721,
        .z0 = 614,
        .x1 = 734,
        .z1 = 635,
        .progressStart = 719,
        .progressEnd = 726,
        .pitchDelta = F32_DEG_TO_IDX(16.0),
        .yawDelta = F32_DEG_TO_IDX(6.0),
        .distanceDelta = FX32_CONST(-65.0),
        .fovDelta = F32_DEG_TO_IDX(2.5),
        .nearDelta = FX32_CONST(-20.0),
        .farDelta = FX32_CONST(600.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-4.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Veilstone City Zone B: Department Store & Galactic Quarry Overlook Terrace.
        // Walking north onto the Department Store terrace (z=603..606) dips pitch
        // to showcase the towering Galactic HQ mesa, carved basalt quarry buttresses,
        // floodlight towers, and live skybox above the northern cliff skyline.
        .mapHeaderID = MAP_HEADER_VEILSTONE_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 3,
        .x0 = 696,
        .z0 = 599,
        .x1 = 720,
        .z1 = 607,
        .progressStart = 610,
        .progressEnd = 603,
        .pitchDelta = F32_DEG_TO_IDX(22.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(-80.0),
        .fovDelta = F32_DEG_TO_IDX(3.2),
        .nearDelta = FX32_CONST(-20.0),
        .farDelta = FX32_CONST(800.0),
        .targetOffsetY = FX32_CONST(14.0),
        .targetOffsetZ = FX32_CONST(-8.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Solaceon Town Zone A: Frontier Main Street & Ranch Panorama.
        // Gentle Black 2 Lentimas/Driftveil scenic tilt (-41 deg pitch, +35 dist,
        // 14 deg half-FOV) so the Windmill, Water Tower, Welcome Archways, and
        // Moomoo Saloon rooflines frame cleanly in 16:9 while keeping the player
        // unobstructed under both arches. With fadeTiles=4, weight hits 0 cleanly
        // at z=640 (Route 210 South seam), z=670..671 (Route 209 seam), and x=589
        // (before Solaceon Ruins at x>=590, which stays 100% stock untouched).
        .mapHeaderID = MAP_HEADER_SOLACEON_TOWN,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 550,
        .z0 = 644,
        .x1 = 585,
        .z1 = 666,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(5.5),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(35.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .nearDelta = 0,
        .farDelta = FX32_CONST(450.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-12.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Solaceon Town Zone B: Mustang Corral Overlook (west boardwalk).
        // Nested strictly inside Zone A's full-weight core (fade support x=552..561,
        // z=646..659). Because ComputeTarget normalizes overlapping zones via
        // weighted average (wA*A + wB*B)/(wA + wB) with wA=1 throughout Zone B,
        // matching Zone A's distance/FOV/clip/target/horizon prevents any zoom or
        // horizon dip while pitchDelta=+9.5 and yawDelta=-8.0 blend smoothly to
        // effective +7.5 deg pitch (-39 deg final) and -4.0 deg westward glance
        // toward the Day-Care Barn, Spinning Windmill, and Mustang Corral.
        .mapHeaderID = MAP_HEADER_SOLACEON_TOWN,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 3,
        .x0 = 555,
        .z0 = 649,
        .x1 = 558,
        .z1 = 656,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(9.5),
        .yawDelta = -F32_DEG_TO_IDX(8.0),
        .distanceDelta = FX32_CONST(35.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .nearDelta = 0,
        .farDelta = FX32_CONST(450.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-12.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Twinleaf Town: Hometown Plaza.
        // Chunk (3,27) -> tiles (96..127, 864..895). Fades to 0 at z=867 before
        // the north Route 201 exit seam at z=864.
        .mapHeaderID = MAP_HEADER_TWINLEAF_TOWN,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 102,
        .z0 = 871,
        .x1 = 121,
        .z1 = 889,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(5.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(15.0),
        .fovDelta = F32_DEG_TO_IDX(0.7),
        .nearDelta = 0,
        .farDelta = FX32_CONST(400.0),
        .targetOffsetY = FX32_CONST(8.0),
        .targetOffsetZ = FX32_CONST(-8.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Sandgem Town: Rowan's Lab & Coastal Breeze Plaza.
        // Chunk (5,26) -> tiles (160..191, 832..863). Fades to 0 cleanly before
        // Route 202 (z=832), Route 201 (x=160), and Route 219 (z=863) seams.
        .mapHeaderID = MAP_HEADER_SANDGEM_TOWN,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 167,
        .z0 = 839,
        .x1 = 185,
        .z1 = 856,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(6.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(15.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .nearDelta = 0,
        .farDelta = FX32_CONST(450.0),
        .targetOffsetY = FX32_CONST(8.0),
        .targetOffsetZ = FX32_CONST(-8.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Floaroma Town: Floral Meadow & Central Square.
        // Chunks (5,19)-(5,20) -> tiles (160..191, 608..671). Fades to 0 cleanly
        // before Fuego Ironworks (z=608), Route 205 (x=191), and Route 204 (z=671).
        .mapHeaderID = MAP_HEADER_FLOAROMA_TOWN,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 166,
        .z0 = 620,
        .x1 = 184,
        .z1 = 662,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(7.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(20.0),
        .fovDelta = F32_DEG_TO_IDX(1.2),
        .nearDelta = 0,
        .farDelta = FX32_CONST(500.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-10.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Oreburgh City: Coal Mine & Smelter Terrace.
        // Chunks (8,23)-(9,23) -> tiles (256..319, 736..767). Fades to 0 cleanly
        // before Route 203 (x=256) and Route 207 (z=736) seams.
        .mapHeaderID = MAP_HEADER_OREBURGH_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 276,
        .z0 = 746,
        .x1 = 312,
        .z1 = 762,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(6.5),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(20.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .nearDelta = 0,
        .farDelta = FX32_CONST(500.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-10.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Eterna City: Ancient Statue & Galactic Plaza.
        // Chunks (9,16)-(10,16) -> tiles (288..351, 512..543). Fades to 0 cleanly
        // before Route 205 (x=288) and Route 211 (x=351) seams.
        .mapHeaderID = MAP_HEADER_ETERNA_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 296,
        .z0 = 518,
        .x1 = 342,
        .z1 = 538,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(8.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(20.0),
        .fovDelta = F32_DEG_TO_IDX(1.2),
        .nearDelta = 0,
        .farDelta = FX32_CONST(550.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-10.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Celestic Town: Shrine Crater & Ruins Overlook.
        // Chunk (14,16) -> tiles (448..479, 512..543). Fades to 0 cleanly before
        // Route 211 East (x=448) and Route 210 North (x=479) seams.
        .mapHeaderID = MAP_HEADER_CELESTIC_TOWN,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 455,
        .z0 = 518,
        .x1 = 472,
        .z1 = 537,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(7.5),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(15.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .nearDelta = 0,
        .farDelta = FX32_CONST(500.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-8.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Pastoria City: Great Marsh Boardwalk & Fountain Plaza.
        // Chunks (18,25)-(19,26) -> tiles (576..639, 800..863). Fades to 0 cleanly
        // before Route 212 South (x=576) and Route 213 (x=639) seams.
        .mapHeaderID = MAP_HEADER_PASTORIA_CITY,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 584,
        .z0 = 810,
        .x1 = 631,
        .z1 = 853,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(7.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(25.0),
        .fovDelta = F32_DEG_TO_IDX(1.2),
        .nearDelta = 0,
        .farDelta = FX32_CONST(550.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-10.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Route 202 Zone A: Alice's clearing and the southern trail.
        //
        // The three Route 202 zones share one x envelope (165..186, which
        // covers the west corridor, bridge, trainers, and both exits while
        // easing the far east and west grass back toward base) and use the
        // same 5-tile fade. Their z cores meet exactly one fade apart, so
        // each cross-fade is a partition of unity: the weights leaving one
        // zone are the weights entering the next, their sum never passes
        // the x envelope, and ComputeTarget therefore never normalizes or
        // dips toward base between beats. All three keep yaw at 0, since
        // the trail runs north-south and the brook is already symmetrical
        // around the bridge; the reveal comes from pitch, distance, FOV,
        // and a small target shift instead of a sideways swing.
        //
        // Zone A is deliberately the quietest beat, with no target shift.
        // At the northernmost catching-lesson trigger (180, 825) it puts
        // Alice's waiting tile almost exactly where the old single zone did,
        // while the plain base camera would leave her at the very edge of
        // a 16:9 frame. FieldCameraZones_Update then holds the camera for
        // the whole scene, as it does for trainer approaches. Southward the zone
        // reaches 0 at z=830, so the Sandgem seam (z=831/832) is pure base.
        .mapHeaderID = MAP_HEADER_ROUTE_202,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 5,
        .x0 = 165,
        .z0 = 818,
        .x1 = 186,
        .z1 = 825,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(4.5),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(12.0),
        .fovDelta = F32_DEG_TO_IDX(0.6),
        .nearDelta = 0,
        .farDelta = 0,
        .targetOffsetY = 0,
        .targetOffsetZ = 0,
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Route 202 Zone B: Blossom Brook reveal (bridge x=173..176,
        // z=810..812, centre near (175, 811)).
        //
        // The reveal builds over the full z=818..813 cross-fade on the way
        // past the wayside and finishes at the south landing, so the
        // camera is settled for the whole crossing rather than still moving
        // on the bridge. Against the actual Gen 5 base in field_camera.c
        // (-50 deg, 415 distance, 13.3 deg half-FOV) this is -42.5 deg,
        // 441, and 14.4 deg, looking half a tile north. That opens up the
        // side-pool, east channel, north blossoms, and the exit beyond
        // them without going anywhere near the flat hero angles used on
        // Route 218, which keeps foreground trees and the bridge lanterns
        // from swallowing much more of the trail than they do today.
        .mapHeaderID = MAP_HEADER_ROUTE_202,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 5,
        .x0 = 165,
        .z0 = 810,
        .x1 = 186,
        .z1 = 813,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(7.5),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(26.0),
        .fovDelta = F32_DEG_TO_IDX(1.1),
        .nearDelta = 0,
        .farDelta = 0,
        .targetOffsetY = FX32_CONST(8.0),
        .targetOffsetZ = FX32_CONST(-8.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Route 202 Zone C: the Jubilife exit at the north end.
        //
        // Slightly wider than Alice's beat but quieter than the brook: the
        // extra width comes mostly from distance and FOV, not pitch, and
        // the z=810..805 cross-fade lands on a short full-weight plateau
        // around the Jubilife signpost (176, 804). fadeTiles alone can't
        // do this, because its fade is symmetrical and a 5-tile fade north
        // of z=803 would still be pulling on the camera inside Jubilife.
        // The progress gate (801..804) only shapes that northern side --
        // it is already 1 throughout the cross-fade and the plateau -- and
        // brings the target to exactly 0 at z=801, a tile before the seam
        // (z=800/799) and well before the city-entry cinematic snapshots
        // the camera. Jubilife's own zone has no weight this far south.
        .mapHeaderID = MAP_HEADER_ROUTE_202,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 5,
        .x0 = 165,
        .z0 = 803,
        .x1 = 186,
        .z1 = 805,
        .progressStart = 801,
        .progressEnd = 804,
        .pitchDelta = F32_DEG_TO_IDX(5.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(20.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .nearDelta = 0,
        .farDelta = 0,
        .targetOffsetY = FX32_CONST(6.0),
        .targetOffsetZ = FX32_CONST(-6.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Verity Bluffs Zone 1: Sea Overlook panoramic sweep overlooking western ocean & Canalave Pier.
        // Fades to 0 at z >= 672 (Canalave seam).
        .mapHeaderID = MAP_HEADER_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 39,
        .z0 = 650,
        .x1 = 58,
        .z1 = 667,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(5.5),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(18.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Verity Bluffs Zone 2: the crest and the high bridge. Low enough to
        // see the river fall from the top of the bluff, under the bridge and
        // out to sea.
        .mapHeaderID = MAP_HEADER_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 5,
        .x0 = 71,
        .z0 = 644,
        .x1 = 88,
        .z1 = 663,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(11.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(95.0),
        .fovDelta = F32_DEG_TO_IDX(1.4),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-22.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // The way down from the bridge: far enough back that the cove comes
        // into view before the last flight.
        .mapHeaderID = MAP_HEADER_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 5,
        .x0 = 93,
        .z0 = 649,
        .x1 = 99,
        .z1 = 663,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(7.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(55.0),
        .fovDelta = F32_DEG_TO_IDX(1.1),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Zone 3: the cove, cottage above and beach below.
        .mapHeaderID = MAP_HEADER_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 5,
        .x0 = 104,
        .z0 = 651,
        .x1 = 118,
        .z1 = 662,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(6.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(30.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Zone 4: Windmill Hill. The higher you climb, the lower the camera
        // sinks and the further it looks up the hill, so the mill grows from
        // a roof above the path to the whole skyline at the top.
        .mapHeaderID = MAP_HEADER_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 5,
        .x0 = 129,
        .z0 = 646,
        .x1 = 147,
        .z1 = 658,
        .progressStart = 662,
        .progressEnd = 653,
        .pitchDelta = F32_DEG_TO_IDX(12.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(92.0),
        .fovDelta = F32_DEG_TO_IDX(1.5),
        .targetOffsetY = FX32_CONST(50.0),
        .targetOffsetZ = FX32_CONST(-26.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Zone 4b: coming round the last bend, the camera leads the player
        // toward the mill so it's whole in view before they reach it.
        .mapHeaderID = MAP_HEADER_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 5,
        .x0 = 122,
        .z0 = 644,
        .x1 = 132,
        .z1 = 651,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(13.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(110.0),
        .fovDelta = F32_DEG_TO_IDX(1.7),
        .targetOffsetX = FX32_CONST(110.0),
        .targetOffsetY = FX32_CONST(56.0),
        .targetOffsetZ = FX32_CONST(-34.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Zone 4c: the end of the summit. The mill stays in the middle of the
        // picture while the player walks past it.
        .mapHeaderID = MAP_HEADER_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 5,
        .x0 = 143,
        .z0 = 644,
        .x1 = 147,
        .z1 = 656,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(12.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(92.0),
        .fovDelta = F32_DEG_TO_IDX(1.5),
        .targetOffsetX = FX32_CONST(-110.0),
        .targetOffsetY = FX32_CONST(50.0),
        .targetOffsetZ = FX32_CONST(-26.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Zone 5: the gate to Floaroma. Its doorway faces west, so the camera
        // swings round to look into it.
        .mapHeaderID = MAP_HEADER_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 4,
        .x0 = 148,
        .z0 = 654,
        .x1 = 153,
        .z1 = 667,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(6.0),
        .yawDelta = F32_DEG_TO_IDX(-15.0),
        .distanceDelta = FX32_CONST(24.0),
        .fovDelta = F32_DEG_TO_IDX(0.8),
        .targetOffsetX = FX32_CONST(-46.0),
        .horizonWeight = FX32_ONE,
        .gen5Only = TRUE,
    },
    {
        // Eterna Forest: the hollow, from the planks over it and from the
        // floor under them. Far enough back that the bridge, the falls and
        // the great tree's roots are in view from the hollow's mouth.
        .mapHeaderID = MAP_HEADER_ETERNA_FOREST,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 6,
        .x0 = 40,
        .z0 = 45,
        .x1 = 52,
        .z1 = 66,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(7.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(130.0),
        .fovDelta = F32_DEG_TO_IDX(1.6),
        .targetOffsetY = FX32_CONST(34.0),
        .targetOffsetZ = FX32_CONST(-36.0),
        .horizonWeight = 0,
        .gen5Only = TRUE,
    },
    {
        // The chasm: low and far back, so the root arches stand over the
        // whole length of the bridge.
        .mapHeaderID = MAP_HEADER_ETERNA_FOREST,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 5,
        .x0 = 62,
        .z0 = 34,
        .x1 = 78,
        .z1 = 48,
        .progressStart = 82,
        .progressEnd = 77,
        .pitchDelta = F32_DEG_TO_IDX(9.0),
        .yawDelta = F32_DEG_TO_IDX(0.0),
        .distanceDelta = FX32_CONST(120.0),
        .fovDelta = F32_DEG_TO_IDX(1.8),
        .targetOffsetX = FX32_CONST(0.0),
        .targetOffsetY = FX32_CONST(26.0),
        .targetOffsetZ = FX32_CONST(-26.0),
        .horizonWeight = 0,
        .gen5Only = TRUE,
    },
    {
        // The way out: a fallen trunk that opens to the west, so the camera
        // swings round to look into it.
        .mapHeaderID = MAP_HEADER_ETERNA_FOREST,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 4,
        .x0 = 81,
        .z0 = 34,
        .x1 = 88,
        .z1 = 38,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(6.0),
        .yawDelta = F32_DEG_TO_IDX(-32.0),
        .distanceDelta = FX32_CONST(30.0),
        .fovDelta = F32_DEG_TO_IDX(0.8),
        .targetOffsetX = FX32_CONST(24.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-30.0),
        .horizonWeight = 0,
        .gen5Only = TRUE,
    },
    {
        // Old Chateau, the hall: nothing lies south of the door, so the camera looks into the house
        // instead. The same goes for every room below.
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 14,
        .progressEnd = 26,
        .pitchDelta = F32_DEG_TO_IDX(0.0),
        .distanceDelta = FX32_CONST(20.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(14.0),
        .targetOffsetZ = FX32_CONST(-62.0),
        .gen5Only = FALSE,
    },
    {
        // Old Chateau
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU_DINING_AREA,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 5,
        .progressEnd = 12,
        .pitchDelta = F32_DEG_TO_IDX(-1.0),
        .distanceDelta = FX32_CONST(40.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(8.0),
        .targetOffsetZ = FX32_CONST(-54.0),
        .gen5Only = FALSE,
    },
    {
        // Old Chateau
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU_SIDE_ROOMS,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 5,
        .progressEnd = 13,
        .pitchDelta = F32_DEG_TO_IDX(0.0),
        .distanceDelta = FX32_CONST(20.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(4.0),
        .targetOffsetZ = FX32_CONST(-54.0),
        .gen5Only = FALSE,
    },
    {
        // Old Chateau
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU_CORRIDOR,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 2,
        .progressEnd = 6,
        .pitchDelta = F32_DEG_TO_IDX(1.0),
        .distanceDelta = FX32_CONST(0.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-34.0),
        .gen5Only = FALSE,
    },
    {
        // Old Chateau
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU_BACK_WEST_ROOM,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 3,
        .progressEnd = 9,
        .pitchDelta = F32_DEG_TO_IDX(2.0),
        .distanceDelta = FX32_CONST(-70.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-44.0),
        .gen5Only = FALSE,
    },
    {
        // Old Chateau
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_WEST_ROOM,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 3,
        .progressEnd = 9,
        .pitchDelta = F32_DEG_TO_IDX(2.0),
        .distanceDelta = FX32_CONST(-70.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-44.0),
        .gen5Only = FALSE,
    },
    {
        // Old Chateau
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_ROOM,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 3,
        .progressEnd = 9,
        .pitchDelta = F32_DEG_TO_IDX(2.0),
        .distanceDelta = FX32_CONST(-70.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-44.0),
        .gen5Only = FALSE,
    },
    {
        // Old Chateau
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU_BACK_MIDDLE_EAST_ROOM,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 3,
        .progressEnd = 9,
        .pitchDelta = F32_DEG_TO_IDX(2.0),
        .distanceDelta = FX32_CONST(-70.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-44.0),
        .gen5Only = FALSE,
    },
    {
        // Old Chateau
        .mapHeaderID = MAP_HEADER_OLD_CHATEAU_BACK_EAST_ROOM,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 63,
        .z1 = 31,
        .progressStart = 3,
        .progressEnd = 9,
        .pitchDelta = F32_DEG_TO_IDX(2.0),
        .distanceDelta = FX32_CONST(-70.0),
        .fovDelta = F32_DEG_TO_IDX(0.0),
        .targetOffsetY = FX32_CONST(10.0),
        .targetOffsetZ = FX32_CONST(-44.0),
        .gen5Only = FALSE,
    },
    {
        // Canalave North Spiral Tower (Black 2 circular tower interior):
        // Tight grounded 3D perspective camera staying cleanly INSIDE the R=14.85 cylinder wall.
        .mapHeaderID = MAP_HEADER_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 0,
        .x0 = 0,
        .z0 = 0,
        .x1 = 31,
        .z1 = 31,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(2.0),
        .yawDelta = 0,
        .distanceDelta = FX32_CONST(-175.0),
        .fovDelta = F32_DEG_TO_IDX(1.6),
        .nearDelta = FX32_CONST(-25.0),
        .targetOffsetY = FX32_CONST(4.0),
        .horizonWeight = 0,
        .gen5Only = FALSE,
    },
    {
        // Canalave North Spiral Tower — East Circular Stairway Ascent:
        // Orbits camera INWARD (+32 deg yaw -> camera stays 5+ tiles INSIDE central atrium looking outward at curved east wall!).
        .mapHeaderID = MAP_HEADER_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 6,
        .x0 = 21,
        .z0 = 7,
        .x1 = 31,
        .z1 = 25,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(3.0),
        .yawDelta = F32_DEG_TO_IDX(32.0),
        .distanceDelta = FX32_CONST(-180.0),
        .fovDelta = F32_DEG_TO_IDX(1.8),
        .nearDelta = FX32_CONST(-25.0),
        .targetOffsetY = FX32_CONST(5.0),
        .horizonWeight = 0,
        .gen5Only = FALSE,
    },
    {
        // Canalave North Spiral Tower — West High Observation Balcony:
        // Orbits camera INWARD (-32 deg yaw -> camera stays 5+ tiles INSIDE central atrium looking outward at west gallery!).
        .mapHeaderID = MAP_HEADER_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS,
        .axis = CAMERA_ZONE_AXIS_X,
        .fadeTiles = 6,
        .x0 = 0,
        .z0 = 7,
        .x1 = 10,
        .z1 = 25,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(3.0),
        .yawDelta = F32_DEG_TO_IDX(-32.0),
        .distanceDelta = FX32_CONST(-180.0),
        .fovDelta = F32_DEG_TO_IDX(1.8),
        .nearDelta = FX32_CONST(-25.0),
        .targetOffsetY = FX32_CONST(5.0),
        .horizonWeight = 0,
        .gen5Only = FALSE,
    },
    {
        // Valley Windworks: the climb. Pulled back and a little flatter, so the next terrace and its turbine are always in view.
        .mapHeaderID = MAP_HEADER_VALLEY_WINDWORKS_OUTSIDE,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 4,
        .x0 = 224,
        .z0 = 608,
        .x1 = 287,
        .z1 = 671,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(4.0),
        .distanceDelta = FX32_CONST(70.0),
        .fovDelta = F32_DEG_TO_IDX(0.8),
        .targetOffsetY = FX32_CONST(6.0),
        .targetOffsetZ = FX32_CONST(-20.0),
        .gen5Only = TRUE,
    },
    {
        // Valley Windworks: the forecourt, and the stairs below it: far back and low, so the whole station stands in view.
        .mapHeaderID = MAP_HEADER_VALLEY_WINDWORKS_OUTSIDE,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 6,
        .x0 = 264,
        .z0 = 615,
        .x1 = 283,
        .z1 = 626,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(9.0),
        .distanceDelta = FX32_CONST(130.0),
        .fovDelta = F32_DEG_TO_IDX(1.6),
        .targetOffsetY = FX32_CONST(18.0),
        .targetOffsetZ = FX32_CONST(-64.0),
        .gen5Only = TRUE,
    },
    {
        // Valley Windworks, inside: the bay and the pit. Nothing lies south of the door, so the camera looks north over
        // the great turbine.
        .mapHeaderID = MAP_HEADER_VALLEY_WINDWORKS_BUILDING,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 3,
        .x0 = 4,
        .z0 = 16,
        .x1 = 28,
        .z1 = 30,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(-5.0),
        .distanceDelta = FX32_CONST(30.0),
        .fovDelta = F32_DEG_TO_IDX(0.8),
        .targetOffsetY = FX32_CONST(-8.0),
        .targetOffsetZ = FX32_CONST(-34.0),
        .gen5Only = TRUE,
    },
    {
        // Valley Windworks, inside: the high catwalk over the pit.
        .mapHeaderID = MAP_HEADER_VALLEY_WINDWORKS_BUILDING,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 2,
        .x0 = 4,
        .z0 = 11,
        .x1 = 28,
        .z1 = 13,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(-4.0),
        .distanceDelta = FX32_CONST(35.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .targetOffsetY = FX32_CONST(-6.0),
        .targetOffsetZ = FX32_CONST(-10.0),
        .gen5Only = TRUE,
    },
    {
        // Valley Windworks, inside: the service deck under the high catwalk, seen from steeply above.
        .mapHeaderID = MAP_HEADER_VALLEY_WINDWORKS_BUILDING,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 2,
        .x0 = 11,
        .z0 = 8,
        .x1 = 21,
        .z1 = 10,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(-15.0),
        .distanceDelta = FX32_CONST(15.0),
        .fovDelta = F32_DEG_TO_IDX(0.5),
        .targetOffsetY = FX32_CONST(0.0),
        .targetOffsetZ = FX32_CONST(-8.0),
        .gen5Only = TRUE,
    },
    {
        // Valley Windworks, inside: the control room, pulled back so the hall below stays in view.
        .mapHeaderID = MAP_HEADER_VALLEY_WINDWORKS_BUILDING,
        .axis = CAMERA_ZONE_AXIS_Z,
        .fadeTiles = 2,
        .x0 = 9,
        .z0 = 2,
        .x1 = 28,
        .z1 = 7,
        .progressStart = 0,
        .progressEnd = 0,
        .pitchDelta = F32_DEG_TO_IDX(-6.0),
        .distanceDelta = FX32_CONST(45.0),
        .fovDelta = F32_DEG_TO_IDX(1.0),
        .targetOffsetY = FX32_CONST(-10.0),
        .targetOffsetZ = FX32_CONST(20.0),
        .gen5Only = TRUE,
    },
};

// A reload can install a parsed camera_zones.dat; until then, and only
// then, the compiled table above is the one the camera reads. The offsets
// the camera has applied stay put across an install, so the ordinary
// easing carries the view from the old zones to the new ones.
struct CameraZoneData {
    CameraZone *zones;
    u32 count;
    u32 digest;
};

static CameraZoneData *sInstalledZones;

static const CameraZone *ActiveZones(u32 *count)
{
    if (sInstalledZones != NULL) {
        *count = sInstalledZones->count;
        return sInstalledZones->zones;
    }
    *count = NELEMS(sCameraZones);
    return sCameraZones;
}

typedef struct CameraZoneTargets {
    s64 pitch;
    s64 yaw;
    fx32 distance;
    s64 fov;
    fx32 nearDelta;
    fx32 farDelta;
    fx32 targetY;
    fx32 targetX;
    fx32 targetZ;
    fx32 horizonBlend;
} CameraZoneTargets;

typedef struct CameraZoneState {
    s32 curPitch; // angle index * FX32_ONE
    s32 curYaw; // angle index * FX32_ONE
    fx32 curDistance;
    s32 curFov; // angle index * FX32_ONE
    fx32 curNearDelta;
    fx32 curFarDelta;
    fx32 curTargetY;
    fx32 curTargetX;
    fx32 curTargetZ;
    fx32 curHorizonBlend;

    s32 appliedPitch;
    s32 appliedYaw;
    fx32 appliedDistance;
    s32 appliedFov;
    fx32 appliedNearDelta;
    fx32 appliedFarDelta;
    fx32 appliedTargetY;
    fx32 appliedTargetX;
    fx32 appliedTargetZ;

    s32 basePitch; // signed angle index (-32768..32767)
    fx32 baseDistance;
    s32 baseFov;
    fx32 baseNearClip;
    fx32 baseFarClip;
    fx32 lastCamZ;
    BOOL baseCaptured;
    BOOL snap;
} CameraZoneState;

static CameraZoneState sZoneState;

// Converts a map object world position to a continuous tile coordinate in
// fx32, with tile centres at whole numbers (inverse of MAP_OBJECT_COORD_TO_FX32).
static fx32 WorldPosToTileCoord(fx32 pos)
{
    return (pos - (MAP_OBJECT_TILE_SIZE >> 1)) / 16;
}

static fx32 BoxAxisWeight(fx32 coord, s16 min, s16 max, u8 fadeTiles)
{
    fx32 outside;

    if (coord < min * FX32_ONE) {
        outside = min * FX32_ONE - coord;
    } else if (coord > max * FX32_ONE) {
        outside = coord - max * FX32_ONE;
    } else {
        return FX32_ONE;
    }

    if (fadeTiles == 0 || outside >= fadeTiles * FX32_ONE) {
        return 0;
    }

    return FX32_ONE - outside / fadeTiles;
}

static fx32 ZoneProgress(fx32 coord, s16 start, s16 end)
{
    fx32 progress;

    if (start == end) {
        return FX32_ONE;
    }

    progress = (coord - start * FX32_ONE) / (end - start);

    if (progress < 0) {
        return 0;
    }

    if (progress > FX32_ONE) {
        return FX32_ONE;
    }

    return progress;
}

static void ComputeTarget(FieldSystem *fieldSystem, CameraZoneTargets *out)
{
    int i;
    const VecFx32 *pos;
    fx32 tileX, tileZ, weight;
    s64 sumWeight = 0;
    s64 sumPitch = 0, sumYaw = 0, sumDist = 0, sumFov = 0;
    s64 sumNear = 0, sumFar = 0, sumTargetX = 0, sumTargetY = 0, sumTargetZ = 0, sumHorizon = 0;
    BOOL gen5Enabled = FALSE;

    memset(out, 0, sizeof(*out));

    if (fieldSystem->playerAvatar == NULL || fieldSystem->location == NULL) {
        return;
    }

#ifdef SDK_PORT
    gen5Enabled = SIM_Config_prj_Gen5FieldCamera();
#endif

    pos = PlayerAvatar_GetPos(fieldSystem->playerAvatar);
    tileX = WorldPosToTileCoord(pos->x);
    tileZ = WorldPosToTileCoord(pos->z);

    u32 zoneCount;
    const CameraZone *zones = ActiveZones(&zoneCount);

    for (i = 0; i < (int)zoneCount; i++) {
        const CameraZone *zone = &zones[i];

        if (zone->gen5Only && !gen5Enabled) {
            continue;
        }

        if (zone->mapHeaderID != fieldSystem->location->mapHeaderID) {
            continue;
        }

        weight = FX_Mul(
            BoxAxisWeight(tileX, zone->x0, zone->x1, zone->fadeTiles),
            BoxAxisWeight(tileZ, zone->z0, zone->z1, zone->fadeTiles));

        if (weight == 0) {
            continue;
        }

        if (zone->axis == CAMERA_ZONE_AXIS_X) {
            weight = FX_Mul(weight, ZoneProgress(tileX, zone->progressStart, zone->progressEnd));
        } else {
            weight = FX_Mul(weight, ZoneProgress(tileZ, zone->progressStart, zone->progressEnd));
        }

        if (weight == 0) {
            continue;
        }

        sumWeight += weight;
        sumPitch += (s64)weight * zone->pitchDelta;
        sumYaw += (s64)weight * zone->yawDelta;
        sumDist += ((s64)weight * zone->distanceDelta) >> FX32_SHIFT;
        sumFov += (s64)weight * zone->fovDelta;
        sumNear += ((s64)weight * zone->nearDelta) >> FX32_SHIFT;
        sumFar += ((s64)weight * zone->farDelta) >> FX32_SHIFT;
        sumTargetX += ((s64)weight * zone->targetOffsetX) >> FX32_SHIFT;
        sumTargetY += ((s64)weight * zone->targetOffsetY) >> FX32_SHIFT;
        sumTargetZ += ((s64)weight * zone->targetOffsetZ) >> FX32_SHIFT;
        sumHorizon += ((s64)weight * zone->horizonWeight) >> FX32_SHIFT;
    }

    if (sumWeight > FX32_ONE) {
        // Normalize overlapping zones so adjacent boxes cross-fade cleanly without overshoot.
        out->pitch = (sumPitch * FX32_ONE) / sumWeight;
        out->yaw = (sumYaw * FX32_ONE) / sumWeight;
        out->distance = (fx32)((sumDist * FX32_ONE) / sumWeight);
        out->fov = (sumFov * FX32_ONE) / sumWeight;
        out->nearDelta = (fx32)((sumNear * FX32_ONE) / sumWeight);
        out->farDelta = (fx32)((sumFar * FX32_ONE) / sumWeight);
        out->targetX = (fx32)((sumTargetX * FX32_ONE) / sumWeight);
        out->targetY = (fx32)((sumTargetY * FX32_ONE) / sumWeight);
        out->targetZ = (fx32)((sumTargetZ * FX32_ONE) / sumWeight);
        out->horizonBlend = (fx32)((sumHorizon * FX32_ONE) / sumWeight);
    } else {
        out->pitch = sumPitch;
        out->yaw = sumYaw;
        out->distance = (fx32)sumDist;
        out->fov = sumFov;
        out->nearDelta = (fx32)sumNear;
        out->farDelta = (fx32)sumFar;
        out->targetX = (fx32)sumTargetX;
        out->targetY = (fx32)sumTargetY;
        out->targetZ = (fx32)sumTargetZ;
        out->horizonBlend = (fx32)sumHorizon;
    }

    // Clamp zone-induced targets relative to the active base camera so that
    // flatter/closer Gen 5 base presets never overshoot past -6 deg pitch or
    // below 130 world units distance.
    if (sZoneState.baseCaptured) {
        if (out->pitch != 0) {
            s64 minPitchDelta = (s64)(CAMERA_ZONE_MIN_PITCH_IDX - sZoneState.basePitch) * FX32_ONE;
            s64 maxPitchDelta = (s64)(CAMERA_ZONE_MAX_PITCH_IDX - sZoneState.basePitch) * FX32_ONE;
            if (out->pitch < minPitchDelta) {
                out->pitch = minPitchDelta;
            } else if (out->pitch > maxPitchDelta) {
                out->pitch = maxPitchDelta;
            }
        }

        if (out->distance != 0) {
            fx32 minDistDelta = CAMERA_ZONE_MIN_DIST - sZoneState.baseDistance;
            fx32 maxDistDelta = CAMERA_ZONE_MAX_DIST - sZoneState.baseDistance;
            if (out->distance < minDistDelta) {
                out->distance = minDistDelta;
            } else if (out->distance > maxDistDelta) {
                out->distance = maxDistDelta;
            }
        }

        if (out->fov != 0) {
            s64 minFovDelta = (s64)(CAMERA_ZONE_MIN_FOV_IDX - sZoneState.baseFov) * FX32_ONE;
            s64 maxFovDelta = (s64)(CAMERA_ZONE_MAX_FOV_IDX - sZoneState.baseFov) * FX32_ONE;
            if (out->fov < minFovDelta) {
                out->fov = minFovDelta;
            } else if (out->fov > maxFovDelta) {
                out->fov = maxFovDelta;
            }
        }
    }
}

static s32 EaseToward(s32 cur, s32 target)
{
    s32 step = (target - cur) / EASE_DIVISOR;

    if (step == 0) {
        return target;
    }

    return cur + step;
}

void FieldCameraZones_Reset(void)
{
    memset(&sZoneState, 0, sizeof(sZoneState));
    sZoneState.snap = TRUE;
}

BOOL FieldCameraZones_IsActive(void)
{
    return sZoneState.curPitch != 0 || sZoneState.curYaw != 0 || sZoneState.curDistance != 0
        || sZoneState.curFov != 0 || sZoneState.curNearDelta != 0 || sZoneState.curFarDelta != 0
        || sZoneState.curTargetX != 0 || sZoneState.curTargetY != 0 || sZoneState.curTargetZ != 0
        || sZoneState.curHorizonBlend != 0
        || sZoneState.appliedPitch != 0 || sZoneState.appliedYaw != 0 || sZoneState.appliedDistance != 0
        || sZoneState.appliedFov != 0 || sZoneState.appliedNearDelta != 0 || sZoneState.appliedFarDelta != 0
        || sZoneState.appliedTargetX != 0 || sZoneState.appliedTargetY != 0 || sZoneState.appliedTargetZ != 0;
}

fx32 FieldCameraZones_GetHorizonBlend(void)
{
    return sZoneState.curHorizonBlend;
}

BOOL FieldCameraZones_GetHorizonCullZ(fx32 *outCullZ)
{
    if (!sZoneState.baseCaptured || sZoneState.curHorizonBlend < ((FX32_ONE * 3) / 4)) {
        return FALSE;
    }
    if ((sZoneState.basePitch + sZoneState.appliedPitch) <= -F32_DEG_TO_IDX(20.0)) {
        return FALSE;
    }
    if (outCullZ != NULL) {
        // Cull any chunk whose northernmost edge is at least 2 tiles south (behind) the camera plane.
        *outCullZ = sZoneState.lastCamZ + FX32_CONST(32.0);
    }
    return TRUE;
}

void FieldCameraZones_Update(FieldSystem *fieldSystem)
{
    CameraZoneTargets target;
    s32 newPitch, newYaw, newFov;

    if (fieldSystem->camera == NULL) {
        return;
    }

    if (!sZoneState.baseCaptured) {
        s32 rawPitch = (s32)fieldSystem->camera->angle.x;
        if (rawPitch >= 32768) {
            rawPitch -= 65536;
        }
        sZoneState.basePitch = rawPitch;
        sZoneState.baseDistance = fieldSystem->camera->distance;
        sZoneState.baseFov = (s32)fieldSystem->camera->fovY;
        sZoneState.baseNearClip = fieldSystem->camera->perspective.nearClip;
        sZoneState.baseFarClip = fieldSystem->camera->perspective.farClip;
        sZoneState.baseCaptured = TRUE;
    }

    // Hold the camera still while a script, menu or map change is running.
    // The first frame after a camera reset always snaps to the target so that
    // returning from an app or save-load mid-zone does not visibly ease.
    if (sZoneState.snap == FALSE && FieldSystem_IsRunningTask(fieldSystem) == TRUE) {
        return;
    }

    ComputeTarget(fieldSystem, &target);

    if (sZoneState.snap == TRUE) {
        sZoneState.curPitch = (s32)target.pitch;
        sZoneState.curYaw = (s32)target.yaw;
        sZoneState.curDistance = target.distance;
        sZoneState.curFov = (s32)target.fov;
        sZoneState.curNearDelta = target.nearDelta;
        sZoneState.curFarDelta = target.farDelta;
        sZoneState.curTargetX = target.targetX;
        sZoneState.curTargetY = target.targetY;
        sZoneState.curTargetZ = target.targetZ;
        sZoneState.curHorizonBlend = target.horizonBlend;
        sZoneState.snap = FALSE;
    } else {
        sZoneState.curPitch = EaseToward(sZoneState.curPitch, (s32)target.pitch);
        sZoneState.curYaw = EaseToward(sZoneState.curYaw, (s32)target.yaw);
        sZoneState.curDistance = EaseToward(sZoneState.curDistance, target.distance);
        sZoneState.curFov = EaseToward(sZoneState.curFov, (s32)target.fov);
        sZoneState.curNearDelta = EaseToward(sZoneState.curNearDelta, target.nearDelta);
        sZoneState.curFarDelta = EaseToward(sZoneState.curFarDelta, target.farDelta);
        sZoneState.curTargetX = EaseToward(sZoneState.curTargetX, target.targetX);
        sZoneState.curTargetY = EaseToward(sZoneState.curTargetY, target.targetY);
        sZoneState.curTargetZ = EaseToward(sZoneState.curTargetZ, target.targetZ);
        sZoneState.curHorizonBlend = EaseToward(sZoneState.curHorizonBlend, target.horizonBlend);
    }

    newPitch = sZoneState.curPitch / FX32_ONE;
    newYaw = sZoneState.curYaw / FX32_ONE;

    if (newPitch != sZoneState.appliedPitch || newYaw != sZoneState.appliedYaw) {
        CameraAngle delta;

        memset(&delta, 0, sizeof(delta));
        delta.x = (u16)(newPitch - sZoneState.appliedPitch);
        delta.y = (u16)(newYaw - sZoneState.appliedYaw);
        Camera_AdjustAngleAroundTarget(&delta, fieldSystem->camera);
        sZoneState.appliedPitch = newPitch;
        sZoneState.appliedYaw = newYaw;
    }

    if (sZoneState.curDistance != sZoneState.appliedDistance) {
        Camera_AdjustDistance(sZoneState.curDistance - sZoneState.appliedDistance, fieldSystem->camera);
        sZoneState.appliedDistance = sZoneState.curDistance;
    }

    newFov = sZoneState.curFov / FX32_ONE;

    if (newFov != sZoneState.appliedFov) {
        Camera_AdjustFOV((u16)(newFov - sZoneState.appliedFov), fieldSystem->camera);
        sZoneState.appliedFov = newFov;
    }

    if (sZoneState.curNearDelta != sZoneState.appliedNearDelta || sZoneState.curFarDelta != sZoneState.appliedFarDelta) {
        fx32 newNear = sZoneState.baseNearClip + sZoneState.curNearDelta;
        fx32 newFar = sZoneState.baseFarClip + sZoneState.curFarDelta;

        if (newNear < FX32_CONST(16.0)) {
            newNear = FX32_CONST(16.0);
        }
        if (newFar > FX32_CONST(2800.0)) {
            newFar = FX32_CONST(2800.0);
        }
        if (newFar < newNear + FX32_CONST(100.0)) {
            newFar = newNear + FX32_CONST(100.0);
        }
        // Keep 2 * near * far safely inside fx32 range for MTX_PerspectiveW.
        if ((s64)(newNear >> FX32_SHIFT) * (s64)(newFar >> FX32_SHIFT) > 220000) {
            newNear = FX32_ONE * (fx32)(220000 / (newFar >> FX32_SHIFT));
            if (newNear < FX32_CONST(16.0)) {
                newNear = FX32_CONST(16.0);
            }
        }

        Camera_SetClipping(newNear, newFar, fieldSystem->camera);
        sZoneState.appliedNearDelta = sZoneState.curNearDelta;
        sZoneState.appliedFarDelta = sZoneState.curFarDelta;
    }

    if (sZoneState.curTargetX != sZoneState.appliedTargetX || sZoneState.curTargetY != sZoneState.appliedTargetY || sZoneState.curTargetZ != sZoneState.appliedTargetZ) {
        VecFx32 moveDelta;
        moveDelta.x = sZoneState.curTargetX - sZoneState.appliedTargetX;
        moveDelta.y = sZoneState.curTargetY - sZoneState.appliedTargetY;
        moveDelta.z = sZoneState.curTargetZ - sZoneState.appliedTargetZ;
        Camera_Move(&moveDelta, fieldSystem->camera);
        sZoneState.appliedTargetX = sZoneState.curTargetX;
        sZoneState.appliedTargetY = sZoneState.curTargetY;
        sZoneState.appliedTargetZ = sZoneState.curTargetZ;
    }

    sZoneState.lastCamZ = Camera_GetPosition(fieldSystem->camera).z;
}

// ---------------------------------------------------------- live reload data
//
// tools/dazzling/camera_zones_dat.py documents the file and writes it by
// compiling the table at the top of this file, so the two can't drift in
// what a zone means. This reader still trusts nothing: every length, the
// checksum and every value is checked before a table exists to install,
// because the camera arithmetic multiplies these numbers together each
// frame and a forged one could overflow it.

#define CAMERA_ZONES_DATA_VERSION 1
#define CAMERA_ZONES_HEADER_SIZE 24
#define CAMERA_ZONES_RECORD_SIZE 60
#define CAMERA_ZONES_MAX_COUNT 4096

static u32 ZoneRead16(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8);
}

static u32 ZoneRead32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static u32 ZoneHashBytes(u32 hash, const u8 *bytes, u32 count)
{
    for (u32 i = 0; i < count; i++) {
        hash ^= bytes[i];
        hash *= 16777619u;
    }
    return hash;
}

// The canonical record the data file holds. Hashing the compiled table and
// a parsed one through this same encoding is what lets a test compare them.
static void ZoneEncode(const CameraZone *zone, u8 out[CAMERA_ZONES_RECORD_SIZE])
{
    u32 at = 0;
#define PUT8(v) do { out[at++] = (u8)(v); } while (0)
#define PUT16(v) do { u32 x = (u32)(v); PUT8(x); PUT8(x >> 8); } while (0)
#define PUT32(v) do { u32 x = (u32)(v); PUT8(x); PUT8(x >> 8); PUT8(x >> 16); PUT8(x >> 24); } while (0)
    PUT16(zone->mapHeaderID);
    PUT8(zone->axis);
    PUT8(zone->fadeTiles);
    PUT16((u16)zone->x0);
    PUT16((u16)zone->z0);
    PUT16((u16)zone->x1);
    PUT16((u16)zone->z1);
    PUT16((u16)zone->progressStart);
    PUT16((u16)zone->progressEnd);
    PUT32(zone->pitchDelta);
    PUT32(zone->yawDelta);
    PUT32(zone->distanceDelta);
    PUT32(zone->fovDelta);
    PUT32(zone->nearDelta);
    PUT32(zone->farDelta);
    PUT32(zone->targetOffsetX);
    PUT32(zone->targetOffsetY);
    PUT32(zone->targetOffsetZ);
    PUT32(zone->horizonWeight);
    PUT8(zone->gen5Only ? 1 : 0);
    PUT8(0);
    PUT8(0);
    PUT8(0);
#undef PUT8
#undef PUT16
#undef PUT32
}

static u32 ZonesDigest(const CameraZone *zones, u32 count)
{
    u32 hash = 2166136261u;
    for (u32 i = 0; i < count; i++) {
        u8 record[CAMERA_ZONES_RECORD_SIZE];
        ZoneEncode(&zones[i], record);
        hash = ZoneHashBytes(hash, record, sizeof(record));
    }
    return hash;
}

static BOOL ZoneFail(char *error, u32 errorSize, const char *what, long long a, long long b)
{
    if (error != NULL && errorSize != 0) {
        snprintf(error, errorSize, "camera_zones.dat: %s (%lld, %lld); rebuild it with tools/dazzling/live.py build",
            what, a, b);
    }
    return FALSE;
}

static BOOL ZoneInRange(s32 value, s32 lo, s32 hi)
{
    return value >= lo && value <= hi;
}

CameraZoneData *FieldCameraZones_ParseData(const u8 *bytes, u32 size, char *error, u32 errorSize)
{
    if (size < CAMERA_ZONES_HEADER_SIZE || memcmp(bytes, "DPCZ", 4) != 0) {
        ZoneFail(error, errorSize, "not a DPCZ camera file, its size is", size, 0);
        return NULL;
    }
    u32 version = ZoneRead32(bytes + 4);
    u32 recordSize = ZoneRead32(bytes + 8);
    u32 count = ZoneRead32(bytes + 12);
    u32 mapHeaders = ZoneRead32(bytes + 16);
    u32 checksum = ZoneRead32(bytes + 20);
    if (version != CAMERA_ZONES_DATA_VERSION || recordSize != CAMERA_ZONES_RECORD_SIZE) {
        ZoneFail(error, errorSize, "version and record size aren't the ones this game reads", version, recordSize);
        return NULL;
    }
    if (count > CAMERA_ZONES_MAX_COUNT
        || (u64)size != (u64)CAMERA_ZONES_HEADER_SIZE + (u64)count * CAMERA_ZONES_RECORD_SIZE) {
        ZoneFail(error, errorSize, "zone count doesn't fit the file size", count, size);
        return NULL;
    }
    // A table written against more maps than this binary knows names maps
    // it has no headers for. Adding a map needs a full build, and this is
    // where that shows up instead of as a camera that never fires.
    if (mapHeaders != (u32)MAP_HEADER_COUNT) {
        ZoneFail(error, errorSize, "written for a different number of maps than this game has, a full build is needed",
            mapHeaders, MAP_HEADER_COUNT);
        return NULL;
    }
    if (ZoneHashBytes(2166136261u, bytes + CAMERA_ZONES_HEADER_SIZE, size - CAMERA_ZONES_HEADER_SIZE) != checksum) {
        ZoneFail(error, errorSize, "checksum doesn't match its records, so the file is torn or edited by hand", checksum, size);
        return NULL;
    }

    CameraZoneData *data = calloc(1, sizeof(*data));
    if (data == NULL) {
        return NULL;
    }
    data->zones = count != 0 ? calloc(count, sizeof(*data->zones)) : NULL;
    if (count != 0 && data->zones == NULL) {
        free(data);
        return NULL;
    }
    data->count = count;

    for (u32 i = 0; i < count; i++) {
        const u8 *r = bytes + CAMERA_ZONES_HEADER_SIZE + i * CAMERA_ZONES_RECORD_SIZE;
        CameraZone *z = &data->zones[i];
        z->mapHeaderID = (u16)ZoneRead16(r);
        z->axis = r[2];
        z->fadeTiles = r[3];
        z->x0 = (s16)ZoneRead16(r + 4);
        z->z0 = (s16)ZoneRead16(r + 6);
        z->x1 = (s16)ZoneRead16(r + 8);
        z->z1 = (s16)ZoneRead16(r + 10);
        z->progressStart = (s16)ZoneRead16(r + 12);
        z->progressEnd = (s16)ZoneRead16(r + 14);
        z->pitchDelta = (s32)ZoneRead32(r + 16);
        z->yawDelta = (s32)ZoneRead32(r + 20);
        z->distanceDelta = (s32)ZoneRead32(r + 24);
        z->fovDelta = (s32)ZoneRead32(r + 28);
        z->nearDelta = (s32)ZoneRead32(r + 32);
        z->farDelta = (s32)ZoneRead32(r + 36);
        z->targetOffsetX = (s32)ZoneRead32(r + 40);
        z->targetOffsetY = (s32)ZoneRead32(r + 44);
        z->targetOffsetZ = (s32)ZoneRead32(r + 48);
        z->horizonWeight = (s32)ZoneRead32(r + 52);
        z->gen5Only = r[56] != 0;

        // Bounds are far wider than any real zone and exist so the weighted
        // sums in ComputeTarget stay inside their types. A zone outside
        // them is a typo, and naming it beats a camera somewhere strange.
        const s32 tileLo = -2048, tileHi = 8192;
        const s32 fxHi = 4000 * FX32_ONE, targetHi = 2000 * FX32_ONE;
        if (z->mapHeaderID >= MAP_HEADER_COUNT || z->axis > CAMERA_ZONE_AXIS_Z
            || r[56] > 1 || r[57] != 0 || r[58] != 0 || r[59] != 0
            || z->x0 > z->x1 || z->z0 > z->z1
            || !ZoneInRange(z->x0, tileLo, tileHi) || !ZoneInRange(z->x1, tileLo, tileHi)
            || !ZoneInRange(z->z0, tileLo, tileHi) || !ZoneInRange(z->z1, tileLo, tileHi)
            || !ZoneInRange(z->progressStart, tileLo, tileHi)
            || !ZoneInRange(z->progressEnd, tileLo, tileHi)
            || !ZoneInRange(z->pitchDelta, -32768, 32768)
            || !ZoneInRange(z->yawDelta, -32768, 32768)
            || !ZoneInRange(z->fovDelta, -32768, 32768)
            || !ZoneInRange(z->distanceDelta, -fxHi, fxHi)
            || !ZoneInRange(z->nearDelta, -fxHi, fxHi)
            || !ZoneInRange(z->farDelta, -fxHi, fxHi)
            || !ZoneInRange(z->targetOffsetX, -targetHi, targetHi)
            || !ZoneInRange(z->targetOffsetY, -targetHi, targetHi)
            || !ZoneInRange(z->targetOffsetZ, -targetHi, targetHi)
            || !ZoneInRange(z->horizonWeight, 0, FX32_ONE)) {
            ZoneFail(error, errorSize, "zone has a value outside what the camera can use (zone, map)",
                i, z->mapHeaderID);
            FieldCameraZones_FreeData(data);
            return NULL;
        }
    }
    data->digest = ZonesDigest(data->zones, count);
    if (data->digest != checksum) {
        // The file's checksum already matched its bytes, so this can only
        // be the writer and this reader disagreeing about the record.
        ZoneFail(error, errorSize, "records don't round-trip through this reader", data->digest, checksum);
        FieldCameraZones_FreeData(data);
        return NULL;
    }
    return data;
}

void FieldCameraZones_FreeData(CameraZoneData *data)
{
    if (data != NULL) {
        free(data->zones);
        free(data);
    }
}

void FieldCameraZones_InstallData(CameraZoneData *data)
{
    CameraZoneData *old = sInstalledZones;
    sInstalledZones = data;
    FieldCameraZones_FreeData(old);
}

u32 FieldCameraZones_DataCount(const CameraZoneData *data)
{
    return data != NULL ? data->count : 0;
}

u32 FieldCameraZones_DataDigest(const CameraZoneData *data)
{
    return data != NULL ? data->digest : 0;
}

BOOL FieldCameraZones_DataChangesMap(const CameraZoneData *data, int mapHeaderID)
{
    u32 currentCount;
    const CameraZone *current = ActiveZones(&currentCount);
    u32 a = 0, b = 0;

    // Order matters to the weighted sum only through rounding, so compare
    // this map's zones in the order each table lists them.
    while (TRUE) {
        while (a < currentCount && current[a].mapHeaderID != mapHeaderID) a++;
        while (data != NULL && b < data->count && data->zones[b].mapHeaderID != mapHeaderID) b++;
        BOOL haveA = a < currentCount;
        BOOL haveB = data != NULL && b < data->count;
        if (!haveA || !haveB) {
            return haveA != haveB;
        }
        u8 ra[CAMERA_ZONES_RECORD_SIZE], rb[CAMERA_ZONES_RECORD_SIZE];
        ZoneEncode(&current[a], ra);
        ZoneEncode(&data->zones[b], rb);
        if (memcmp(ra, rb, sizeof(ra)) != 0) {
            return TRUE;
        }
        a++;
        b++;
    }
}

u32 FieldCameraZones_CompiledCount(void)
{
    return NELEMS(sCameraZones);
}

u32 FieldCameraZones_CompiledDigest(void)
{
    return ZonesDigest(sCameraZones, NELEMS(sCameraZones));
}

u32 FieldCameraZones_CurrentCount(void)
{
    u32 count;
    (void)ActiveZones(&count);
    return count;
}

u32 FieldCameraZones_CurrentDigest(void)
{
    u32 count;
    const CameraZone *zones = ActiveZones(&count);
    return ZonesDigest(zones, count);
}

BOOL FieldCameraZones_UsingDataFile(void)
{
    return sInstalledZones != NULL;
}
