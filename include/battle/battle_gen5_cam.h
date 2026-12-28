#ifndef POKEPLATINUM_BATTLE_GEN5_CAM_H
#define POKEPLATINUM_BATTLE_GEN5_CAM_H

#include "battle/battle_system.h"
#include "port/sim_battle3d.h"

void BattleGen5Cam_Reset(void);
void BattleGen5Cam_NotifyAttack(int attacker, int defender, int moveId, int effectChance);
void BattleGen5Cam_NotifySubAnim(int battler);
void BattleGen5Cam_NotifyHit(int battler);
void BattleGen5Cam_NotifyFaint(int battler);
void BattleGen5Cam_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame, int playerGender, int enemyTrainerClass);

// Mega Evolution runs on the display task's clock. Pass battler = -1 to release
// the camera. The front view is temporary and never changes the battler's side.
void BattleGen5Cam_SetMegaShot(int battler, int frame, int burstFrame, int returnFrame, int endFrame);
BOOL BattleGen5Cam_GetMegaFront(int battler);
float BattleGen5Cam_GetMegaWidth(int battler);
// Signed full-length ticks from the shell breaking, or -10000 outside the shot.
int BattleGen5Cam_GetMegaReveal(int battler);
// Last rendered projection, in normalized 256 x 192 coordinates even on wide screens.
BOOL BattleGen5Cam_GetMegaAnchor(int battler, int *x, int *y, int *topY, int *groundY);
BOOL BattleGen5Cam_GetMegaHand(int battler, int *x, int *y);

BOOL BattleGen5Cam_IsIntroActive(void);

// Gen 5 parity contract: script-driven send-out choreography.
// The legacy 2D tasks call Begin* when their script command starts and then
// wait on the Is* queries instead of running their own 2D throw timeline.
// Every Is* query reports TRUE when the Gen 5 timeline is not ticking (no
// Gen 5 frame submitted lately) or the battler has no send-out, so a legacy
// task can never deadlock on it.
void BattleGen5Cam_BeginTrainerEncounter(void);
void BattleGen5Cam_BeginSendOut(int battler, int ballType, BOOL fromTrainer);
BOOL BattleGen5Cam_IsBallOpened(int battler);   // burst started: unhide/pop the mon, play SE_DP_SLOT01
BOOL BattleGen5Cam_IsMonLanded(int battler);    // mon on its mat
BOOL BattleGen5Cam_IsSendOutDone(int battler);  // camera settled: next script command may run

// TRUE while the stage is ticking the Gen 5 timeline (a Gen 5 frame was submitted lately).
// The legacy tasks take the script-driven path only when this holds.
BOOL BattleGen5Cam_IsDriving(void);
// The healthbox of this battler may slide in (landing + HUD delay; after the settle swoop for the player)
BOOL BattleGen5Cam_IsHealthBoxReady(int battler);
// The player's battle-start party tray may slide in (PLAYER_APPROACH has started)
BOOL BattleGen5Cam_IsPlayerTrayCue(void);
// Hold a begun send-out before its throw starts (the send-out message is still printing)
void BattleGen5Cam_SetSendOutHeld(int battler, BOOL held);
// The ball has left the trainer's hand (throw sound)
BOOL BattleGen5Cam_IsBallReleased(int battler);
// TRUE from the move / hit / faint camera leaving home until its ease back home has finished
// (Worker E keeps the healthboxes hidden meanwhile)
BOOL BattleGen5Cam_IsCameraAwayFromHome(void);
// The command / move menu opened or closed: the camera eases to the command pose (battle.gif
// 470-520) as it opens and back to CAMERA_DEFAULT when it closes
void BattleGen5Cam_NotifyMenu(BOOL open);
// A legacy 2D animation aimed at the default pose starts (the capture ball): the camera stays at
// CAMERA_DEFAULT until the next command menu
void BattleGen5Cam_HoldDefaultRest(void);
// Layout A (battle_gen5_layout.h): the NDC x lens shift that puts battle.gif's 4:3 frame in
// SCENE at this display aspect (SIM_Battle3DFrame.camShiftX); 0 on a 4:3 display
float BattleGen5Cam_LayoutShiftX(float aspect);
// Black 2's sprite origin in the battler's stream canvas (texels, gen5_anchor.py's table), set by
// the stage every frame; v <= 0: none (the stream's own placement)
void BattleGen5Cam_SetMcssAnchor(int battler, int u, int v);
// The battler whose command menu opens (doubles: which command_zoom_double pose)
void BattleGen5Cam_SetMenuBattler(int battler);
// The hit flicker of this battler is running (NotifyHit): the stage keeps the sprite and reports
// the frames the legacy flicker hides it (drawn as a black blink, as battle.gif f699-f705)
BOOL BattleGen5Cam_IsHitBlinking(int battler);
void BattleGen5Cam_SetBlinkHidden(int battler, BOOL hidden);

// Legacy 2D move effects on the Gen 5 billboards. The stage reports each battler's billboard
// geometry (the renderer's footRow and spriteScale) and its species y offset; GetLegacyRemap
// gives this frame's NDC map from the legacy DS positions to the Gen 5 projection, a 2x3
// matrix (a, b, tx, c, d, ty: x' = a x + b y + tx, y' = c x + d y + ty), or FALSE (doubles,
// not driving) for no remap. With both battlers in view it is a similarity (no stretch).
void BattleGen5Cam_SetSpriteRef(int battler, int footRow, float spriteScale, int yOffset);
void BattleGen5Cam_SetSpriteBounds(int battler, int topRow, int bottomRow);
BOOL BattleGen5Cam_GetLegacyRemap(float out[6]);
BOOL BattleGen5Cam_GetLegacyRemapForProjection(float out[6], BOOL isPersp);
// 2D pixel affine map (a, b, tx, c, d, ty) from legacy 256x192 DS sprite coords to live 2D screen
// coords (342x192 in wide mode, 256x192 in 4:3) for battle-anim OAM effect sprites.
BOOL BattleGen5Cam_GetSprite2DRemap(float out[6]);

// The legacy sprite's offset from its resting place (DS pixels), reported every frame: during
// move animations it moves the battler's billboard by as much (lunges, recoils, shakes, dodges).
void BattleGen5Cam_SetLegacyOffset(int battler, int dx, int dy);

// Flying / floating species hover (Platinum's per-species sprite altitude, PokemonSprite
// MON_SPRITE_SHADOW_HEIGHT): the stage reports each battler's altitude in sprite pixels and
// the billboard is raised by it, at the billboard's scale. The ground shadow stays on the pad.
void BattleGen5Cam_SetElevation(int battler, int heightPx);
float BattleGen5Cam_GetElevation(int battler);

// A battle animation's OAM copy of a battler on its billboard: a copy made at legacy screen
// pixel A over the battler's sprite, now at L, has its centre at (x, y) + move * (L - A), in
// main-screen 2D pixels (the wide 2D canvas when it is on), its pixels drawn scale (scaleX,
// scaleY) 2D pixels each. Singles only. SetCopyFrame reports the stream region the copy holds
// (BattleStage_GetStreamCopyTiles): its centre in canvas texels and canvas texels per pixel.
typedef struct BattleGen5CopyMap {
    BOOL valid;
    float x, y; // where the copy's centre goes
    float scaleX, scaleY; // 2D pixels per copy pixel
    float moveX, moveY; // 2D pixels per legacy pixel of movement
} BattleGen5CopyMap;
BOOL BattleGen5Cam_GetCopyMap(int battler, BattleGen5CopyMap *out);
void BattleGen5Cam_SetCopyFrame(int battler, float centreU, float centreV, float step);

// Read-only snapshot of the timeline for the headless "inspect gen5" request (test suite)
typedef struct BattleGen5CamDebug {
    BOOL initialized;
    int phase; // Gen5Phase: 0 idle, 1 trainer appear, 2 wild appear, 3 intro, 4 move attack, 5 faint
    float phaseTime;
    float totalTime;
    BOOL isDoubles;
    BOOL isTrainerBattle;
    BOOL revealActive;
    BOOL moving; // a camera ease is running
    BOOL awayFromHome;
    BOOL homing;
    BOOL menuOpen;
    BOOL moveCamOnTarget;
    float restZoom; // always 1 (layout A has no resting zoom; kept for the report format)
    float restBlend; // 0 = an intro / move / faint shot, 1 = settled at a resting view
    float restFit[4]; // always (1, 0, 0, 0): no per-matchup resting framing
    float restFitCost;
    float swayWeight; // 0..1, the idle sway at the command pose
    BOOL commandPose; // the camera is at the command-menu pose
    float eye[3];
    float tgt[3];
    float fov;
    int moveAttacker;
    int moveDefender;
    int faintSlot;
    BOOL remapValid;
    float remap[4];
    BattleGen5CopyMap copyMap[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL spriteRefValid[SIM_BATTLE3D_MAX_BATTLERS];
    float footRow[SIM_BATTLE3D_MAX_BATTLERS];
    float spriteScale[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL sendOutActive[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL sendOutLanded[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL sendOutDone[SIM_BATTLE3D_MAX_BATTLERS];
    // Black 2's MCSS model (UpdateMcss): flat DS px per texel (0: depth), depth world units per
    // texel, the origin texel (0, 0: none, the stream's own placement)
    float mcssFlatPx[SIM_BATTLE3D_MAX_BATTLERS];
    float mcssTexelWorld[SIM_BATTLE3D_MAX_BATTLERS];
    float mcssAnchor[SIM_BATTLE3D_MAX_BATTLERS][2];
} BattleGen5CamDebug;
void BattleGen5Cam_GetDebug(BattleGen5CamDebug *out);

#endif // POKEPLATINUM_BATTLE_GEN5_CAM_H
