#ifndef POKEPLATINUM_BATTLE_GEN5_DIALOGUE_H
#define POKEPLATINUM_BATTLE_GEN5_DIALOGUE_H

#include "battle/battle_system.h"
#include "bg_window.h"
#include "port/sim_hud_hd.h"
#include "string_gf.h"

// Gen 5 BW2 Battle Dialogue Box controller (owned by Lane 1: dialogue).
// Captures BattleMessage_Print text, syncs live typewriter/page/wait state to
// the real TextPrinter, suppresses ONLY the battle message window when Gen 5
// mode is active, and fills frame->dialogue every battle frame.
void BattleGen5Dialogue_Reset(void);
void BattleGen5Dialogue_Suspend(void);
void BattleGen5Dialogue_Resume(void);
void BattleGen5Dialogue_OnMessagePrint(BattleSystem *battleSys, const String *msg, u8 printerId, int textSpeed);
void BattleGen5Dialogue_FillFrame(BattleSystem *battleSys, SIM_HudHD_Frame *frame);
BOOL BattleGen5Dialogue_IsActive(void);
BOOL BattleGen5Dialogue_ShouldSuppressWindow(const Window *window);

#endif // POKEPLATINUM_BATTLE_GEN5_DIALOGUE_H
