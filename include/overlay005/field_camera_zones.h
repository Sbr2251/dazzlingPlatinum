#ifndef POKEPLATINUM_OV5_FIELD_CAMERA_ZONES_H
#define POKEPLATINUM_OV5_FIELD_CAMERA_ZONES_H

#include <nitro/fx/fx.h>
#include <nitro/types.h>

#include "field/field_system_decl.h"

// Data-driven camera tilt/FOV/horizon zones. The zone table lives in field_camera_zones.c.
//
// FieldCameraZones_Reset must be called whenever a fresh field camera is
// created (FieldCamera_Create does this), so the tracked offsets start at zero
// and match the active base camera exactly.
//
// FieldCameraZones_Update is called once per rendered field frame, before the
// view matrix is computed. It eases the camera pitch/yaw/distance/FOV/clip/target
// offsets toward the target implied by the player's continuous position.
void FieldCameraZones_Reset(void);
void FieldCameraZones_Update(FieldSystem *fieldSystem);

// TRUE while any scenic offset is applied or still easing back to zero.
BOOL FieldCameraZones_IsActive(void);

// Returns 0..FX32_ONE indicating how active a horizon-exposing skybox zone is.
fx32 FieldCameraZones_GetHorizonBlend(void);

// When a north-facing horizon camera zone is active, writes the world Z cutoff
// behind which map chunks are completely behind the camera and returns TRUE.
BOOL FieldCameraZones_GetHorizonCullZ(fx32 *outCullZ);

// Live reload: the build writes fielddata/camera_zones.dat by compiling
// the table above (tools/dazzling/camera_zones_dat.py), and the game keeps
// using the compiled table until a reload installs a parsed file. Parsing
// checks the whole file and changes nothing; installing takes ownership
// and frees the table it replaces. The digest covers the canonical record
// encoding, so a test can prove the file and the compiled table agree.
typedef struct CameraZoneData CameraZoneData;
CameraZoneData *FieldCameraZones_ParseData(const u8 *bytes, u32 size, char *error, u32 errorSize);
void FieldCameraZones_FreeData(CameraZoneData *data);
void FieldCameraZones_InstallData(CameraZoneData *data);
u32 FieldCameraZones_DataCount(const CameraZoneData *data);
u32 FieldCameraZones_DataDigest(const CameraZoneData *data);
// TRUE when installing data would change what this map's camera does.
BOOL FieldCameraZones_DataChangesMap(const CameraZoneData *data, int mapHeaderID);
u32 FieldCameraZones_CompiledCount(void);
u32 FieldCameraZones_CompiledDigest(void);
u32 FieldCameraZones_CurrentCount(void);
u32 FieldCameraZones_CurrentDigest(void);
BOOL FieldCameraZones_UsingDataFile(void);

#endif // POKEPLATINUM_OV5_FIELD_CAMERA_ZONES_H
