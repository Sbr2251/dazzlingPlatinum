#ifndef POKEPLATINUM_TERRAIN_BOUNDS_H
#define POKEPLATINUM_TERRAIN_BOUNDS_H

#include <nitro/types.h>

/*
 * Verified bounds for terrain models that are simple enough to prove.
 *
 * The header box is not that proof: 292 of the 636 simple models protrude from it by
 * a little, because the builder rounds the origin and the span separately.
 * This parser instead accepts only one identity node, a material and shape
 * list with no other scene commands, and display lists with no matrix
 * commands, then decodes every vertex it will draw. Anything else answers
 * FALSE and the caller draws it, which is also what a changed or malformed
 * asset gets until it passes this same check.
 *
 * Bounds are model-local world units. The caster bounds also cover the
 * upright proxy the remaster can build from a pitched card, over every
 * triangle that could qualify on geometry alone.
 */

typedef struct TerrainBounds {
    double lo[3];
    double hi[3];
    double casterLo[3];
    double casterHi[3];
    double headerLo[3];
    double headerHi[3];
    u32 vertices;
    u32 cardTriangles;
} TerrainBounds;

BOOL TerrainBounds_Compute(const u8 *model, u32 size, TerrainBounds *out);

#endif
