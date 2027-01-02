#ifndef POKEPLATINUM_BATTLE_BATTLE_LEARN_MOVE_WIDE_H
#define POKEPLATINUM_BATTLE_BATTLE_LEARN_MOVE_WIDE_H

#include <nitro/types.h>

#include "struct_decls/battle_system.h"

// The in-battle move learning screen for the native wide layout. Classic
// keeps the sub-engine BattleParty app; in wide mode Task_ForgetMove runs
// this screen instead, so the choice never drops the battle to the
// side-by-side MENU scene. The result keeps BattleParty's contract: a
// move slot of 0..3 forgets that known move, and 4 declines (the incoming
// move was confirmed, or the player backed out of the list), which
// battle_script.c answers with its own give-up prompt.

typedef struct BattleLearnMoveWide BattleLearnMoveWide;

enum BattleLearnMoveWideScreen {
    BATTLE_LEARN_MOVE_WIDE_INACTIVE = 0,
    BATTLE_LEARN_MOVE_WIDE_SELECT, // the five moves beside the comparison cards
    BATTLE_LEARN_MOVE_WIDE_REVIEW, // the chosen move, with confirm and back
};

enum BattleLearnMoveWideFocus {
    // Select: the four known moves, the incoming move, then the contest
    // toggle. Review: confirm, back, then the contest toggle.
    BATTLE_LEARN_MOVE_WIDE_FOCUS_MOVE_1 = 0,
    BATTLE_LEARN_MOVE_WIDE_FOCUS_MOVE_2,
    BATTLE_LEARN_MOVE_WIDE_FOCUS_MOVE_3,
    BATTLE_LEARN_MOVE_WIDE_FOCUS_MOVE_4,
    BATTLE_LEARN_MOVE_WIDE_FOCUS_MOVE_TO_LEARN,
    BATTLE_LEARN_MOVE_WIDE_FOCUS_CONTEST,
    BATTLE_LEARN_MOVE_WIDE_FOCUS_CONFIRM = 0,
    BATTLE_LEARN_MOVE_WIDE_FOCUS_BACK = 1,
    BATTLE_LEARN_MOVE_WIDE_FOCUS_REVIEW_CONTEST = 2,
};

// A read-only snapshot for headless probes, so a scenario can wait for the
// screen and check where the player stands instead of counting frames.
typedef struct BattleLearnMoveWideState {
    BOOL active;
    u8 screen; // enum BattleLearnMoveWideScreen
    u8 focus; // enum BattleLearnMoveWideFocus, for the screen above
    u8 selectedMoveSlot; // 0..3 known, 4 the incoming move
    u8 comparisonMoveSlot; // the known move the top select card shows
    BOOL contest; // the cards show contest stats rather than battle stats
    BOOL contestUnlocked; // the contest toggle is on screen
    BOOL hmBlocked; // confirm was pressed on an HM and the screen stayed put
    u16 moveToLearn;
    u8 partySlot;
} BattleLearnMoveWideState;

BattleLearnMoveWide *BattleLearnMoveWide_Start(BattleSystem *battleSys, int battler, int partySlot, u16 moveToLearn);
BOOL BattleLearnMoveWide_IsDone(const BattleLearnMoveWide *screen);
// 0..3 forgets that known move; 4 declines. Only meaningful once done.
int BattleLearnMoveWide_Result(const BattleLearnMoveWide *screen);
void BattleLearnMoveWide_Free(BattleLearnMoveWide *screen);

BOOL BattleLearnMoveWide_IsActive(void);
void BattleLearnMoveWide_GetState(BattleLearnMoveWideState *outState);

#endif // POKEPLATINUM_BATTLE_BATTLE_LEARN_MOVE_WIDE_H
