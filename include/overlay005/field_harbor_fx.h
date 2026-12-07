#ifndef POKEPLATINUM_OV5_FIELD_HARBOR_FX_H
#define POKEPLATINUM_OV5_FIELD_HARBOR_FX_H

#include "field/field_system_decl.h"

// Renders Canalave City's living Gen 5 harbor atmosphere effects in 3D world space:
//   - 6 gliding harbor seagulls circling Canalave Bay and the Garius Canal
//   - Rotating Iron Island Lighthouse golden volumetric beam (dusk & night)
//   - Eerie Darkrai Harbor Inn lantern pulse, Byron's Steel-Forge Gym rising
//     embers, and rippling canal water lantern reflections (dusk & night)
// Gated strictly on SDK_PORT + SIM_Config_prj_Gen5FieldCamera() + MAP_HEADER_CANALAVE_CITY.
void FieldHarborFx_Draw(FieldSystem *fieldSystem);

#endif // POKEPLATINUM_OV5_FIELD_HARBOR_FX_H
