#ifndef POKEPLATINUM_OV5_FIELD_SKYBOX_H
#define POKEPLATINUM_OV5_FIELD_SKYBOX_H

#include "field/field_system_decl.h"

// Renders a time-of-day Gen 4/5 pixel-banded sky dome, drifting flat-shaded
// clouds, sun/moon/stars, live Aurora Borealis (Snowpoint), and horizon sea
// extension behind the 3D field scene whenever a horizon-exposing camera zone
// is active or the Gen 5 outdoor camera tilts flatter than -35 degrees.
void FieldSkybox_Draw(FieldSystem *fieldSystem);
void FieldSkybox_Render(FieldSystem *fieldSystem);

#endif // POKEPLATINUM_OV5_FIELD_SKYBOX_H
