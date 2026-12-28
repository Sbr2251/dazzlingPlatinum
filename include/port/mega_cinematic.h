#ifndef POKEPLATINUM_PORT_MEGA_CINEMATIC_H
#define POKEPLATINUM_PORT_MEGA_CINEMATIC_H

#ifdef __cplusplus
extern "C" {
#endif

// Positions are projected into the full view, normalized to 256 by 192.
// Time is in 60 Hz ticks relative to the first glint.
void MegaCinematic_Draw(int time, int x, int y, int top, int ground, int sourceX, int sourceY);
void MegaCinematic_Clear(void);
int MegaCinematic_Active(void);

#ifdef __cplusplus
}
#endif
#endif
