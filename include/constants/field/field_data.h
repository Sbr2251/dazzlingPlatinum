#ifndef POKEPLATINUM_CONSTANTS_FIELD_FIELD_DATA_H
#define POKEPLATINUM_CONSTANTS_FIELD_FIELD_DATA_H

// Destination buffers for a map's zone events and init scripts. The packer
// and the runtime both check against these, so they live in one place.
#define ZONE_EVENTS_BUFFER_SIZE 3072
#define INIT_SCRIPTS_BUFFER_SIZE 256

#define FIELD_MAP_PROP_FILE_SIZE 48
#ifdef SDK_PORT
#define FIELD_MAX_LOADED_MAP_PROPS 128
// Must match DEFAULT_MAP_MODEL_BUFFER_SIZE in tools/scripts/compress_land_data.py.
#define FIELD_MAP_MODEL_FILE_SIZE 0x60000
#else
#define FIELD_MAX_LOADED_MAP_PROPS 32
#define FIELD_MAP_MODEL_FILE_SIZE 0xF000
#endif

#endif // POKEPLATINUM_CONSTANTS_FIELD_FIELD_DATA_H
