#ifndef FX_REMASTER_H
#define FX_REMASTER_H

#include <nitro/types.h>

#include "field/field_system_decl.h"

// HD-2D remaster, game side. The game owns what the scene is -- the clock,
// the biome, the weather, the camera, which textures are water -- and the
// SDL GPU backend owns how that looks. Everything here feeds
// <simulator/sim_remaster.h>; when nothing arms a field frame, the backend
// takes the exact stock path, which is what keeps battles, the title, and
// menus untouched without any of them knowing this lane exists.

// Arms capture for the field draws that follow, if the remaster is on and
// this map gets one. Call it after the camera view matrix is computed and
// before the first draw, then tag each draw group and finish with
// FxRemaster_EndFieldDraws. Answers FALSE when nothing was armed, in which
// case the caller shouldn't tag anything either.
BOOL FxRemaster_BeginFieldFrame(FieldSystem *fieldSystem, BOOL inDistortionWorld);
void FxRemaster_EndFieldDraws(void);

// The sun the current field frame armed, for terrain culling. Answers
// FALSE indoors, without a shadow, and whenever the remaster is not
// actually rendering this frame. Directions and positions are world units;
// penumbra is the shadow filter width the lighting pass will use.
typedef struct FxRemasterShadowFrame {
    float sunDir[3];
    float target[3];
    float back[3];
    float penumbraUnits;
} FxRemasterShadowFrame;
BOOL FxRemaster_CurrentShadowFrame(FxRemasterShadowFrame *out);
void FxRemaster_SetTestSunY(float y); // headless tests; negative restores

// Field teardown: drop any tag or capture a half-finished draw left behind,
// so the next application can't inherit the field's sun.
void FxRemaster_OnFieldExit(void);

// Exact texture-name material class, SIM_REMASTER_MAT_NONE for anything
// not in the table. Easy3D registers every uploaded texture through this,
// including class 0, so reused VRAM can't keep a stale class.
int FxRemaster_TextureClass(const char *name);

#endif
