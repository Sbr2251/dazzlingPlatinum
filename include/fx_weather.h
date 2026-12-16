#ifndef FX_WEATHER_H
#define FX_WEATHER_H
#include <nitro/types.h>
// fx_weather lane: tells the simulator the active field weather/mood on
// map change so the GPU backend can run its weather/water post passes.
void FxWeather_OnMapChange(int mapHeaderID, u16 weather);
// HD-2D remaster (fx_remaster lane): pushes the time-of-day / biome /
// outdoors preset for a map, and re-arbitrates the ambient weather pass
// (night fireflies kind 9, forest dapples kind 4) under whatever stronger
// weather FxWeather_OnMapChange last recorded. Called from
// FxWeather_OnMapChange itself and once per field frame, so a time-of-day
// rollover updates the grade live on the map the player is standing on.
void FxWeather_UpdateRemaster(int mapHeaderID, int timeOfDay);
BOOL FxWeather_WeatherFxEnabled(void);
BOOL FxWeather_WaterReflectionsEnabled(void);
#endif
