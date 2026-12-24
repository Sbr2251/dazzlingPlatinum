#ifndef POKEPLATINUM_FIELD_DATA_LOAD_H
#define POKEPLATINUM_FIELD_DATA_LOAD_H

#include "field_data_validate.h"
#include "narc.h"

// Reads and validates one land member's header, leaving the archive cursor
// just past it. The streaming loader and the separate terrain reader share
// this, so neither can accept a member the other would refuse.
void FieldData_LoadLandHeader(NARC *landDataNARC, int landDataID, FieldDataLandSections *sections);

#endif
