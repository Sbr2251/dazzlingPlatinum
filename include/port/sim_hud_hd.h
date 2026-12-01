#ifndef PORT_SIM_HUD_HD_H
#define PORT_SIM_HUD_HD_H

#include <nitro/types.h>

#ifdef SDK_PORT
#include <simulator/sim_hud_hd.h>
#else
typedef struct SIM_HudHD_Frame SIM_HudHD_Frame;
#endif

// Game-side facade over the HD battle HUD renderer (weak; see sim_hud_hd.c).
BOOL GameHudHD_IsSupported(void);
void GameHudHD_Submit(const SIM_HudHD_Frame *frame);
// Read-only (headless "inspect gen5"): the last frame passed to GameHudHD_Submit and the rendered
// frame counter it was submitted on; FALSE before the first submit
BOOL GameHudHD_GetLastFrame(SIM_HudHD_Frame *out, unsigned long long *frameNum);

#endif // PORT_SIM_HUD_HD_H
