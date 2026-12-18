#ifndef FX_WEATHER_H
#define FX_WEATHER_H
#include <nitro/types.h>
// fx_weather lane: tells the simulator the active field weather/mood on
// map change so the GPU backend can run its weather/water post passes.
void FxWeather_OnMapChange(int mapHeaderID, u16 weather);
BOOL FxWeather_WeatherFxEnabled(void);
BOOL FxWeather_WaterReflectionsEnabled(void);

// Reconciles the recorded mood with the map and weather the field is
// actually drawing, then reapplies the weather/water arbitration if a
// feature gate moved. Map changes are not the only way the field arrives
// somewhere: Continue skips FieldMapChange_UpdateGameData, Distortion
// World zone changes take their own path, Defog and Flash clear the
// weather mid-map, and the Options toggles land without any map change at
// all. Calling this once per field frame covers all four.
// remasterActive is whether a remaster frame will actually render here,
// not the config flag: arbitration only suppresses the older passes
// when their replacement is running.
void FxWeather_SyncMap(int mapHeaderID, u16 weather, BOOL remasterActive);

// The mood FxWeather_OnMapChange recorded for the current map, whether or
// not the weather pass is running. The remaster needs it to tell a real
// storm from clear skies, including in a headless shot that asked for
// SIM_FX_REMASTER=1 but never for the weather pass.
void FxWeather_GetBaseMood(int *kind, float *intensity);
#endif
