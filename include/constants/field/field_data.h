#ifndef POKEPLATINUM_CONSTANTS_FIELD_FIELD_DATA_H
#define POKEPLATINUM_CONSTANTS_FIELD_FIELD_DATA_H

// Destination buffers for a map's zone events and init scripts. The packer
// and the runtime both check against these, so they live in one place.
#define ZONE_EVENTS_BUFFER_SIZE 3072
#define INIT_SCRIPTS_BUFFER_SIZE 256

#endif // POKEPLATINUM_CONSTANTS_FIELD_FIELD_DATA_H
