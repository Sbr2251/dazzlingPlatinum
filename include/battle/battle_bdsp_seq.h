#ifndef POKEPLATINUM_BATTLE_BDSP_SEQ_H
#define POKEPLATINUM_BATTLE_BDSP_SEQ_H

#include "battle/battle_system.h"
#include "port/sim_battle3d.h"

void BattleBdspSeq_Reset(void);
void BattleBdspSeq_StartMove(BattleSystem *battleSys, u16 moveId, int attacker, int defender, const SIM_Battle3DFrame *frame);
void BattleBdspSeq_NotifyHit(int defender);
void BattleBdspSeq_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame, float dt);

BOOL BattleBdspSeq_IsActive(void);
BOOL BattleBdspSeq_SampleCamera(float outEye[3], float outTarget[3], float *outFov, float outShake[3]);
// Returns bitmask of HP cards to HIDE during active move sequence (0 = show all normally; bit i hides card i).
int BattleBdspSeq_GetHudHideMask(void);

#endif // POKEPLATINUM_BATTLE_BDSP_SEQ_H
