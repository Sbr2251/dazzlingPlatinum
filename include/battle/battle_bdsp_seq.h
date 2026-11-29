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
BOOL BattleBdspSeq_HasGaugeOverride(void);
BOOL BattleBdspSeq_HasBackdropOverride(void);

// Helper queries for battle_bdsp_cam.c / battle_bdsp_vfx.c / battle_stage.c
BOOL BattleBdspSeq_HasActiveCamera(void);
float BattleBdspSeq_GetCamEntryBlend(void);
float BattleBdspSeq_GetResetBlendDur(void);
BOOL BattleBdspSeq_SampleHomePan(float outEyeOfs[3], float outTrgOfs[3], float *outFov);
BOOL BattleBdspSeq_HasPokeMoveOverride(int battler);
void BattleBdspSeq_SampleShake(float outShake[3]);
BOOL BattleBdspSeq_SampleShaderTint(int battler, float outColor[3], float *outAmount);
void BattleBdspSeq_NotifyFaint(int battler);
float BattleBdspSeq_GetDefenderCutTime(u16 moveId);

// Wave 9: Populate frame->shuriken[0..7] with active BDSP Unity Shuriken move VFX timelines.
int BattleBdspSeq_FillShuriken(int moveId, float elapsed, int atkBattler, int defBattler,
                               const float atkPos[3], const float defPos[3],
                               SIM_Battle3DFrame *frame);
BOOL BattleBdspSeq_MoveHasParticles(u16 moveId);
BOOL BattleBdspSeq_HasActiveShuriken(void);
BOOL BattleBdspSeq_CurrentMoveHasParticles(void);

#endif // POKEPLATINUM_BATTLE_BDSP_SEQ_H
