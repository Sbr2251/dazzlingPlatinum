#ifndef POKEPLATINUM_BATTLE_BDSP_CAM_H
#define POKEPLATINUM_BATTLE_BDSP_CAM_H

#include "battle/battle_system.h"
#include "port/sim_battle3d.h"

// Capture camera phases (mirrors BdspCapturePhase in battle_bdsp_capture.h).
enum BdspCamCapturePhase {
    BDSP_CAM_CAP_NONE = 0,
    BDSP_CAM_CAP_THROW = 1,
    BDSP_CAM_CAP_ABSORB = 2,
    BDSP_CAM_CAP_DROP = 3,
    BDSP_CAM_CAP_SHAKES = 4,
    BDSP_CAM_CAP_CAUGHT = 5,
    BDSP_CAM_CAP_BREAKOUT = 6
};

// BDSP camera choreography controller (intro pan, send-out cut, idle drift/orbit,
// capture ee010 close-up, attack/hit cuts), backed by extracted BDSP camera curves
// in <bdsp_assets>/cameras/ with smooth procedural choreography. Owned by the camera lane.
void BattleBdspCam_Reset(void);
void BattleBdspCam_NotifyIntroStart(BOOL isTrainerBattle);
void BattleBdspCam_NotifyTrainerThrow(void);
void BattleBdspCam_NotifyCapturePhase(int phase, const float ballWorldPos[3]);
void BattleBdspCam_NotifyAttack(int attacker, int defender, u16 move);
void BattleBdspCam_NotifyHit(int defender);
void BattleBdspCam_NotifyFaint(int battler);

// Adjusts frame->camEye, frame->camTarget, and frame->camFovDeg in place
// (deterministic 1/60s stepping; respects BattleStage suppression and headless gate).
void BattleBdspCam_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame);

// TRUE while the camera is in a close-up cut (2-shot special move or faint cut)
// where persistent background opponent trainers should smoothly fade out.
BOOL BattleBdspCam_IsCloseUpActive(void);

#endif // POKEPLATINUM_BATTLE_BDSP_CAM_H
