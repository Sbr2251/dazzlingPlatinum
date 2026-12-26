#ifndef POKEPLATINUM_PORT_LIVE_RELOAD_H
#define POKEPLATINUM_PORT_LIVE_RELOAD_H

#include <nitro/types.h>
#include <stddef.h>

#include "field/field_system_decl.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Live reload for maps and cameras (docs/headless_protocol.md, "Live
 * reload for maps and cameras"). The archives a map is made of, the camera
 * table's data file and the prop material shapes move as one generation:
 * a reload reads and checks every changed file first, then publishes them
 * all, or none of them with a message that says why. When the current map
 * or a loaded neighbour is affected, the field rebuilds in place the way
 * it does after a battle, so the player keeps their place.
 *
 * Everything here runs on the game thread except LiveReload_Request, which
 * the debug GUI and Cmd+R call from the render thread; that one only sets
 * a flag the game thread picks up at the next good moment.
 */

// The NARC ids in the generation, for the resident cache's snapshot rule.
const int *LiveReload_ArchiveIDs(int *count);

// Once per field-system frame. Polls about once a second while LiveReload
// is on and the run isn't lockstep, applies a pending reload as soon as
// the player is free, and does nothing at all otherwise.
void LiveReload_FieldFrame(FieldSystem *fieldSystem);

// Ask for a reload now (debug GUI button, Cmd+R / Ctrl+R). Safe from any
// thread; the work happens on the game thread.
void LiveReload_Request(void);

// The lockstep command. Runs the reload synchronously when the player is
// free, or queues it and says what it's waiting for. Writes the whole
// JSON reply, status requests included.
void LiveReload_Command(const char *line, char *reply, size_t cap);

// The last thing a reload did, in the words the toast used, for the GUI.
void LiveReload_LastMessage(char *out, size_t cap);

// The prop material shapes a reload published, or NULL before the first
// one. MapPropMaterialShape_Load reads the disk only when this is NULL, so
// a rebuild can't pick up a file that changed after it was checked.
const u8 *LiveReload_MaterialShapeBytes(u32 *size);

#ifdef __cplusplus
}
#endif

#endif // POKEPLATINUM_PORT_LIVE_RELOAD_H
