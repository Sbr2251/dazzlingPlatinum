#ifndef POKEPLATINUM_BATTLE_BDSP_CAPTURE_H
#define POKEPLATINUM_BATTLE_BDSP_CAPTURE_H

#include "battle/battle_system.h"
#include "port/sim_battle3d.h"

enum BdspCapturePhase {
    BDSP_CAP_PHASE_IDLE = 0,
    BDSP_CAP_PHASE_THROW,
    BDSP_CAP_PHASE_ABSORB,
    BDSP_CAP_PHASE_DROP,
    BDSP_CAP_PHASE_SHAKES,
    BDSP_CAP_PHASE_CAUGHT,
    BDSP_CAP_PHASE_BREAKOUT,
};

void BattleBdspCapture_Reset(void);
void BattleBdspCapture_Start(BattleSystem *battleSys, int targetBattler, int ballItemId, int shakes, BOOL caught);
void BattleBdspCapture_NotifyOpen(BattleSystem *battleSys, int targetBattler, int ballItemId);
void BattleBdspCapture_End(void);
BOOL BattleBdspCapture_IsActive(void);
BOOL BattleBdspCapture_OwnsBreakout(int battler);
BOOL BattleBdspCapture_GetBallWorldPos(float outPos[3], int *outPhase);
void BattleBdspCapture_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame);

#endif // POKEPLATINUM_BATTLE_BDSP_CAPTURE_H
