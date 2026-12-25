#ifndef POKEPLATINUM_OV5_FIELD_CAMERA_H
#define POKEPLATINUM_OV5_FIELD_CAMERA_H

#include <nitro/fx/fx.h>

#include "constants/fieldmap.h"

#include "field/field_system_decl.h"

void FieldCamera_Create(const VecFx32 *_target, FieldSystem *fieldSystem, enum CameraType configID, BOOL withHistory);
void FieldCamera_Delete(FieldSystem *fieldSystem);

// TRUE only while the camera still matches the one this map created, down
// to its clipping and aspect, and still tracks the target it was given.
// Scenic zones, cinematics, script cameras, doors, encounter effects and
// the binoculars all move at least one of those, so terrain culling can
// ask this instead of trying to classify every camera path.
BOOL FieldCamera_IsBaseCamera(const FieldSystem *fieldSystem);

#endif // POKEPLATINUM_OV5_FIELD_CAMERA_H
