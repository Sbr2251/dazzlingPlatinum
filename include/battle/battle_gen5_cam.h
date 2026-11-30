#ifndef POKEPLATINUM_BATTLE_GEN5_CAM_H
#define POKEPLATINUM_BATTLE_GEN5_CAM_H

#include "battle/battle_system.h"
#include "port/sim_battle3d.h"

void BattleGen5Cam_Reset(void);
void BattleGen5Cam_NotifyAttack(int attacker, int defender, int moveId);
void BattleGen5Cam_NotifyHit(int battler);
void BattleGen5Cam_NotifyFaint(int battler);
void BattleGen5Cam_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame, int playerGender, int enemyTrainerClass);

BOOL BattleGen5Cam_IsIntroActive(void);

#endif // POKEPLATINUM_BATTLE_GEN5_CAM_H
