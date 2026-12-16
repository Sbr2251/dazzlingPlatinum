// Production puzzle table for MAP_HEADER_DISTORTION_WORLD_ARC1_SEAMS (Arc 1 opening DW puzzle).
//
// West wall (x=11, z=13..22, y=5..2): player steps onto the wall at (11,2,13),
// climbs at z=14 over the boulder wall at z=15..16, crosses the upper ridge
// (y=4, z=14..17), descends at z=17 to the fork at (11,2,19). Two glowing
// land-rock barriers plug the lower path at (11,2,20..21): puzzle group 0
// starts ON (ghost-prop group 2 visible, tiles BLOCKED, over clean normal
// wall stone). The upper branch leads to a single blue SET sigil at (11,4,20)
// that sets the group to 0, so the barriers dissolve and the tiles underneath
// become SOLID (walkable) once the fade-out timer expires.
//
// Chasm lips on the ground floor are explicit VOID overrides with fallScriptId 2
// (DistortionWorldArc1Seams_Fall), so a lip fall is seen by the engine step hook
// and restores the entry checkpoint snapshot.

#include "generated/vars_flags.h"

#include "location.h"
#include "overlay009/dw_puzzle.h"

static const DwPuzzleTile sArc1SeamsBarrierTiles[] = {
    { 11, 2, 20, 0, DW_PUZZLE_SURFACE_WEST_WALL, 0, 0 },
    { 11, 2, 21, 0, DW_PUZZLE_SURFACE_WEST_WALL, 0, 0 },
};

static const DwPuzzleGroup sArc1SeamsGroups[] = {
    // Barrier, not a bridge: visible rocks block the path until the blue rune
    // dissolves them (the Route 214 stone-block pattern). Ghost-prop group 2
    // holds two kind-23 land rocks at (11,3,21)/(11,3,22); that tile offset is
    // what puts the mesh on wall tiles (11,2,20)/(11,2,21) -- see the placement
    // math in tools/distortion_world/arc1_seams.json. Fade timings 0 = engine
    // defaults (33 out, 3 in): the tiles stay BLOCKED while the rocks fade, then
    // turn SOLID, so collision never disagrees with what is drawn.
    // tiles, count, ghost group, fadeOut, fadeInLead, onState, offState, initialOn, fallScriptId
    { sArc1SeamsBarrierTiles, 2, 2, 0, 0, DW_PUZZLE_TILE_BLOCKED, DW_PUZZLE_TILE_SOLID, 1, 0 },
};

static const DwPuzzleSigil sArc1SeamsSigils[] = {
    // x, y, z, kind, targetGroup, setValue (0 = dissolve the barrier), surface
    { 11, 4, 20, DW_PUZZLE_SIGIL_SET, 0, 0, DW_PUZZLE_SURFACE_WEST_WALL },
};

static const DwPuzzleCheckpoint sArc1SeamsCheckpoints[] = {
    { 20, 1, 12, -1, DW_PUZZLE_SURFACE_GROUND, { 0, 0 } },
};

// Chasm lips (coord events in events.json): step = fall.
static const DwPuzzleTile sArc1SeamsTiles[] = {
    { 16, 1, 13, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 17, 1, 13, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 18, 1, 13, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 19, 1, 13, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 20, 1, 13, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 21, 1, 13, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 15, 1, 11, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 16, 1, 11, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 17, 1, 11, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 18, 1, 11, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 19, 1, 11, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 20, 1, 11, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 21, 1, 11, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 12, 1, 15, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 13, 1, 15, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 14, 1, 15, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
    { 15, 1, 15, DW_PUZZLE_TILE_VOID, DW_PUZZLE_SURFACE_GROUND, 2, 0 },
};

const DwPuzzleTable gDwPuzzleArc1SeamsTable = {
    MAP_HEADER_DISTORTION_WORLD_ARC1_SEAMS,
    0, 0,                  // matches any VAR_ARC2_PROGRESS
    2, VAR_MAP_LOCAL_0x03, // fallScriptId (DistortionWorldArc1Seams_Fall), fallVar (frame fall)
    1, 1, 0, 0, 1, 17,     // group/sigil/rune/current/checkpoint/tile counts
    0, 0,                  // testOnly (production), padding
    sArc1SeamsGroups, sArc1SeamsSigils, NULL, NULL, sArc1SeamsCheckpoints, sArc1SeamsTiles,
};
