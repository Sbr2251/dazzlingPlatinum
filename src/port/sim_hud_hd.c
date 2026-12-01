// Game-side bridge to the HD battle HUD renderer (BDSP parity).
// The contract is subprojects/libntr/include/simulator/sim_hud_hd.h; the
// renderer symbols are weak so the game links and runs (drawing nothing)
// before/without the GPU implementation.

#include "port/sim_hud_hd.h"

#ifdef SDK_PORT
__attribute__((weak)) void SIM_HudHD_Submit(const SIM_HudHD_Frame *frame)
{
    (void)frame;
}

__attribute__((weak)) int SIM_HudHD_IsSupported(void)
{
    return 0;
}
#endif

BOOL GameHudHD_IsSupported(void)
{
#ifdef SDK_PORT
    return SIM_HudHD_IsSupported() ? TRUE : FALSE;
#else
    return FALSE;
#endif
}

#ifdef SDK_PORT
extern unsigned long long SIM_Headless_FrameCount(void) __attribute__((weak));
static SIM_HudHD_Frame sLastFrame;
static unsigned long long sLastFrameNum;
static BOOL sHaveLastFrame;
#endif

BOOL GameHudHD_GetLastFrame(SIM_HudHD_Frame *out, unsigned long long *frameNum)
{
#ifdef SDK_PORT
    if (!sHaveLastFrame || out == NULL) {
        return FALSE;
    }
    *out = sLastFrame;
    if (frameNum != NULL) {
        *frameNum = sLastFrameNum;
    }
    return TRUE;
#else
    (void)out;
    (void)frameNum;
    return FALSE;
#endif
}

void GameHudHD_Submit(const SIM_HudHD_Frame *frame)
{
#ifdef SDK_PORT
    if (frame != NULL) {
        sLastFrame = *frame;
        sLastFrameNum = SIM_Headless_FrameCount != NULL ? SIM_Headless_FrameCount() : 0;
        sHaveLastFrame = TRUE;
        SIM_HudHD_Submit(frame);
    }
#else
    (void)frame;
#endif
}
