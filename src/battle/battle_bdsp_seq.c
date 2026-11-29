#include "battle/battle_bdsp_seq.h"

void BattleBdspSeq_Reset(void) {}
void BattleBdspSeq_StartMove(BattleSystem *battleSys, u16 moveId, int attacker, int defender, const SIM_Battle3DFrame *frame)
{
    (void)battleSys; (void)moveId; (void)attacker; (void)defender; (void)frame;
}
void BattleBdspSeq_NotifyHit(int defender) { (void)defender; }
void BattleBdspSeq_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame, float dt)
{
    (void)battleSys; (void)frame; (void)dt;
}
BOOL BattleBdspSeq_IsActive(void) { return FALSE; }
BOOL BattleBdspSeq_SampleCamera(float outEye[3], float outTarget[3], float *outFov, float outShake[3])
{
    (void)outEye; (void)outTarget; (void)outFov; (void)outShake;
    return FALSE;
}
int BattleBdspSeq_GetHudHideMask(void) { return 0; }
