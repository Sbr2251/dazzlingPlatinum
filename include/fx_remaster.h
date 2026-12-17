#ifndef FX_REMASTER_H
#define FX_REMASTER_H

#include <nitro/types.h>

// fx_remaster lane (HD-2D remaster renderer). The game decides what the
// scene is -- time of day, biome, outdoors/indoors, current weather -- and
// hands a SIM_RemasterState preset to the simulator (simulator/sim_remaster.h);
// the SDL GPU backend decides how that looks.
//
// Called on map change (FieldMapChange_UpdateGameData), on Continue (which
// skips UpdateGameData) and once per field frame (FieldMap_Main), so a zone
// crossing, a weather change or a time-of-day rollover reaches the renderer on
// the frame it happens. Repeated calls with unchanged inputs are no-ops.
// timeOfDay is an enum TimeOfDay (GetTimeOfDay()); weather an
// OVERWORLD_WEATHER_* value.
void FxRemaster_Update(int mapHeaderID, int timeOfDay, u16 weather);

// Effective switch (RemasteredGraphics ini key / SIM_FX_REMASTER env).
BOOL FxRemaster_Enabled(void);

#endif
