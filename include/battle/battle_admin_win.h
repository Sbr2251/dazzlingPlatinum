#ifndef POKEPLATINUM_BATTLE_BATTLE_ADMIN_WIN_H
#define POKEPLATINUM_BATTLE_BATTLE_ADMIN_WIN_H

// Admin "Win Current Battle" (the Application window's button, next to
// Jump to Map). Forward declarations only: the C++ GUI and the battle
// sub-menu tasks include this header.
//
// The request lives on the live BattleContext, so it cannot outlive the
// battle it was made in. BattleContext_Main consumes it only at a server
// boundary where no battle script, script task or player menu is running;
// until then the menu tasks close themselves through their own cancel and
// Run paths. The win itself is the normal one: subscript_admin_win records
// BATTLE_RESULT_WIN and BattleControllerPlayer_HandleResult runs
// subscript_battle_won, then EndFight and the usual teardown.
typedef struct BattleSystem BattleSystem;

#ifdef __cplusplus
extern "C" {
#endif

// Why the button is or is not usable right now. The GUI shows the reason
// instead of leaving a dead button unexplained.
enum BattleAdminWinStatus {
    BATTLE_ADMIN_WIN_NO_BATTLE = 0, // no battle, or it has not initialized yet
    BATTLE_ADMIN_WIN_AVAILABLE,     // a local battle the player can win now
    BATTLE_ADMIN_WIN_PENDING,       // requested; the battle is winding down to a safe boundary
    BATTLE_ADMIN_WIN_FINISHED,      // a result already exists (won, lost, caught, fled)
    BATTLE_ADMIN_WIN_LINK,          // a network battle: never touch the other players
    BATTLE_ADMIN_WIN_PLAYBACK,      // a Vs. Recorder playback
    BATTLE_ADMIN_WIN_NO_WINNER,     // Safari Zone, Pal Park or the catch tutorial
};

enum BattleAdminWinStatus BattleAdminWin_GetStatus(BattleSystem *battleSys);

// Queue the win on this battle. Returns the status after the attempt, so a
// refused request says why and changes nothing.
enum BattleAdminWinStatus BattleAdminWin_Request(BattleSystem *battleSys);

// True while a queued win is waiting for a safe boundary. The player menu
// tasks poll this so they can close through their own cleanup paths.
int BattleAdminWin_IsPending(BattleSystem *battleSys);

#ifdef __cplusplus
}
#endif

#endif
