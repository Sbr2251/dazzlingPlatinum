#include "battle/battle_gen5_cam.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/battle/battle_anim.h"
#include "constants/battle/moves.h"
#include "constants/moves.h"

#include "battle/battle_gen5_layout.h"
#include "battle/battle_gen5_throw.h"
#include "battle/battle_gen5_throw_data.h"
#include "battle/battle_gen5_move_cam_table.h"
#include "battle/battle_hud.h"

#include "alpha_pokemon.h"
#include "move_table.h"
#include "pokemon_sprite_stream.h"
#include "port/mega_cinematic.h"

#include "system.h"

// Gen 5 battle camera and intro choreography (pokebw2 view_camera.c coordinates).
//
// The intro is one script-driven timeline matched to battle.gif (30 ms per GIF frame):
//   scene reveal + trainer silhouette   <- first Gen 5 frame of a trainer battle
//   opponent throw / ball / burst / mon <- ThrowPokeball ENEMY (BattleGen5Cam_BeginSendOut)
//   PLAYER_APPROACH pan                 <- enemy mon landed (trainer battle) or ThrowPokeball PLAYER (wild)
//   player throw / ball / burst / mon   <- ThrowPokeball PLAYER (after "Go! X!" has printed)
//   settle swoop home, then the idle drift at the command menu.
// The legacy 2D tasks wait on BattleGen5Cam_Is* instead of their own 2D timeline.
//
// Timebase: the stage calls BattleGen5Cam_Update once per drawn battle frame. The step is
// measured from gSystem.vblankCounter (one count per 60 Hz vblank in both the 30 Hz and
// the 60 Hz main loop), so one second of Gen 5 time is one second of real time whatever
// rate the stage draws at.

#define GEN5_VBLANK_HZ 60.0f
#define GEN5_MAX_STEP_VBLANKS 4
// Is* queries stop blocking when no Gen 5 frame was submitted for this many vblanks
#define GEN5_STALL_VBLANKS 30

#define PI_F 3.14159265f

// Camera poses. FOV 26 deg vertical. battle.gif is 4:3; the wide layout keeps the vertical
// framing and shows more at the sides. Every pose below was checked by projecting the stage's
// mats (radius 5.48 at z = 5.45 / -12.72) and the battler anchors against the GIF frames.
//
// Home: pokebw2 view_camera.c CAMERA_DEFAULT_POS / TARGET (6.7, 6.7, 17.3) -> (0, 2.6, 0). It puts
// the enemy mat at x 0.45-1.04, y 0.42-0.58 and the player mat's far edge at y 0.745: GIF 461-528
// (and the whole opponent intro, GIF 158-326) within a pixel or two.
static const float kCamDefaultPos[3] = { 6.70f, 6.70f, 17.30f };
static const float kCamDefaultTgt[3] = { 0.00f, 2.60f, 0.00f };
// Doubles: Black 2 uses CAMERA_DEFAULT too (view_camera.c), and command_zoom_double_first /
// _second at the command menu of the left / right battler
static const float kCamDoublesPos[3] = { 6.70f, 6.70f, 17.30f };
static const float kCamDoublesTgt[3] = { 0.00f, 2.60f, 0.00f };
// Doubles command poses: gentle shift on the active left (0) or right (1) battler while keeping
// both player sprites cleanly framed in the lower-left (x ~4..210, y ~68..150, clear of the
// stacked right healthboxes at x=208..341) and both foes cleanly above y=78.
static const float kCamCommandDoublePos[2][3] = {
    { 6.30f, 5.40f, 17.30f },
    { 7.30f, 5.40f, 17.30f },
};
static const float kCamCommandDoubleTgt[2][3] = {
    { -0.35f, 1.15f, 0.0f },
    { 0.65f, 1.15f, 0.0f },
};
// pokebw2 command_zoom_single.s: the command-menu camera (battle.gif 470-520), eased in over 7
// frames as the menu opens, sprites at scale 1. Lower and to the left of CAMERA_DEFAULT: the
// player's back sprite grows and is cropped by the text strip, the foe sits top right.
static const float kCamCommandPos[3] = { 0x5b33 / 4096.0f, 0x5333 / 4096.0f, 0x114cd / 4096.0f };
static const float kCamCommandTgt[3] = { -0x1000 / 4096.0f, 0x119a / 4096.0f, 0.0f };
#define COMMAND_CAM_IN_DUR (7.0f / 60.0f)
#define COMMAND_CAM_OUT_DUR 0.35f
// Sway weight time constant once the command pose is reached (s)
#define IDLE_SWAY_TAU 0.8f

// pokebw2 move_effect_battle_view_effect_vm.c sCameraPositionSingle / TargetSingle: the move
// camera on a battler. [1] (on the enemy) is the GIF's Scratch close-up on Starly (GIF 663-678).
static const float kCamSinglePlayerPos[3] = { 5.7905f, 5.95f, 19.7976f };
static const float kCamSinglePlayerTgt[3] = { -0.9094f, 1.85f, 2.4976f };
static const float kCamSingleEnemyPos[3] = { 6.5986f, 6.95f, 6.9045f };
static const float kCamSingleEnemyTgt[3] = { -0.1013f, 2.85f, -10.3955f };

// Scene reveal (battle.gif f134-f158): a fast swoop from high-left with a rolled horizon onto a
// close-up of the opponent trainer (f148: feet at (0.37, 0.95), 2.4x his home size), then a
// pull-back to home by f158.
static const float kCamRevealStartPos[3] = { -7.50f, 8.60f, 6.50f };
static const float kCamRevealStartTgt[3] = { 13.50f, 0.60f, -6.50f };
static const float kCamTrainerCloseupPos[3] = { 4.20f, 4.60f, -0.60f };
static const float kCamTrainerCloseupTgt[3] = { -1.13f, 2.01f, -19.88f };

// The player's send-out (GIF 346-444): one low, wide shot from behind the player mat, held from
// the end of the pan through the throw, the burst and the drop (enemy mat x 0.65-1.0,
// y 0.47-0.54; player mat x 0.26-0.78, y 0.59-0.75).
// pokebw2 player_trainer_appear.s: CameraMove 2 (by) eye (0xa000, 0x1000, 0x10000), target
// (0x6000, 0x2000, 0x10000) from CAMERA_DEFAULT
static const float kCamPlayerWidePos[3] = { 6.70f + 0xa000 / 4096.0f, 6.70f + 0x1000 / 4096.0f, 17.30f + 0x10000 / 4096.0f };
static const float kCamPlayerWideTgt[3] = { 0.00f + 0x6000 / 4096.0f, 2.60f + 0x2000 / 4096.0f, 0.00f + 0x10000 / 4096.0f };
// Sprite scale multipliers while the camera is on the wide shot: BW2 shrinks its ortho sprites
// less than perspective does for the near mon (Chimchar fills ~0.27 of the screen height at GIF
// 420) and more for the far one (Starly ~0.09)
// These are Black 2's MultiCellSprite scale offsets (MultiCellSpriteScale): player_send_out.s
// leaves the player's mon at 0x800 and player_trainer_appear.s takes the foe's side to 0x800 as
// the camera goes behind the player; command_zoom_single.s and the idle cameras put both back at
// 0x1000. They travel with the camera pose (PoseMul).
#define WIDE_PLAYER_SCALE_MUL 0.5f
#define WIDE_ENEMY_SCALE_MUL 0.5f
#define COMMAND_PLAYER_SCALE_MUL 1.0f
#define COMMAND_ENEMY_SCALE_MUL 1.0f

// ---- Black 2's MultiCellSprite (MCSS) model (pokebw2 src/pml/pml_multi_cell_sprite.c,
// src/battle/view/view_multi_cell_sprite.c) ----
// FLAT (the default, BattleViewMultiCellSprite_Create flat = TRUE; every camera script's
// MultiCellSpriteCameraMode 0): the sprite's origin is projected and the sprite drawn
// orthographically at GetDefaultScaleImpl's flat scale / 16 DS pixels per sprite pixel: 32 / 16
// on the player's side, 16 / 16 on the foe's, times the scale offset.
#define MCSS_FLAT_PX_PLAYER (32.0f / 16.0f)
#define MCSS_FLAT_PX_ENEMY (16.0f / 16.0f)
// DEPTH (CameraMovePreset to a pose other than the default: the move camera): a camera-facing
// sprite in perspective, 1/16 world unit per sprite pixel (G3_Vtx 0x100 per cell pixel) times
// DEFAULT_SCALE_SINGLE / DOUBLE
#define MCSS_UNITS_PER_PIXEL (1.0f / 16.0f)
static const float kMcssScaleSingle[2] = { 0x1030 / 4096.0f, 0x11bf / 4096.0f };
static const float kMcssScaleDouble[4] = { 0x11b8 / 4096.0f, 0x118e / 4096.0f, 0xe6a / 4096.0f, 0x1320 / 4096.0f };
// view_camera.c GFL_G3DCameraCreate: perspective, sin/cos 0x399 / 0xf97 (fov 26 degrees),
// aspect FX32_CONST(1.35) on the 4:3 screen: x is squeezed by (4/3) / 1.35
#define BW2_PROJ_ASPECT 1.35f
#define BW2_PROJ_X_SCALE ((4.0f / 3.0f) / BW2_PROJ_ASPECT)

// pokebw2 view_multi_cell_sprite.c DEFAULT_POSITION_SINGLE / DEFAULT_POSITION_TRAINER[1]
static const float kSinglePlayerPos[3] = { 0x800 / 4096.0f, 0x666 / 4096.0f, 0x7000 / 4096.0f };
static const float kSingleEnemyPos[3] = { 0x4cd / 4096.0f, 0x666 / 4096.0f, -0xa000 / 4096.0f };
static const float kTrainerEnemyPos[3] = { 0.00f, 0.40f, -12.00f };
// modelScale for the renderer's perspective quad (4.45 * scale * (1.06 player, 0.94 foe) *
// clamp(spriteScale, 0.75, 1.25) world units for the 96 canvas rows): Black 2's DEPTH size,
// 96 * DEFAULT_SCALE_SINGLE / 16, so the ground shadows and a battler without the MCSS model keep
// Black 2's size. The stream texel is one Black 2 sprite pixel (backs clamp to 1.25, fronts 1).
// The opponent trainer is at 1.0 DS px per pixel (GIF 200).
#define SINGLE_PLAYER_MON_SCALE (96.0f * (0x1030 / 4096.0f) / 16.0f / (4.45f * 1.06f * 1.25f))
#define SINGLE_ENEMY_MON_SCALE (96.0f * (0x11bf / 4096.0f) / 16.0f / (4.45f * 0.94f * 1.0f))
#define OPP_TRAINER_SCALE 1.19f
// An Alpha is bigger than its species, as in Legends: it towers over the player's Pokemon and
// over the ordinary ally it summons beside itself. Only enemy slot 1 is the Alpha.
#define ALPHA_MON_SCALE 1.24f

static float AlphaScaleMul(BattleSystem *battleSys, int battler)
{
    return (battleSys != NULL && AlphaBattle_IsActive(battleSys) && battler == BATTLER_ENEMY_1)
        ? ALPHA_MON_SCALE
        : 1.0f;
}

// World units per pixel of the 80-pixel trainer layout (the renderer's 4.9 * scale / 80)
#define OPP_TRAINER_UNITS_PER_PX (4.9f * OPP_TRAINER_SCALE / 80.0f)

// Legacy Gen 5 singles positions (doubles keep their own table)
// pokebw2 DEFAULT_POSITION_DOUBLE (PLAYER_1, ENEMY_1, PLAYER_2, ENEMY_2)
static const float kDoublePos[4][3] = {
    { -0x1b00 / 4096.0f, 0x666 / 4096.0f, 0x6600 / 4096.0f }, // Player Left
    { 0x26cd / 4096.0f, 0x666 / 4096.0f, -0xa600 / 4096.0f }, // Enemy Right
    { 0x2800 / 4096.0f, 0x666 / 4096.0f, 0x7a00 / 4096.0f }, // Player Right
    { -0x2333 / 4096.0f, 0x666 / 4096.0f, -0xb900 / 4096.0f }, // Enemy Left
};

// ---- Reference timeline (seconds; one GIF frame = 0.03 s) ----
// Scene reveal, from the first Gen 5 frame (GIF f134)
#define REVEAL_WHITE_DUR 0.28f // f134-f143 white dissolves (1.0 on the very first Gen 5 frame)
// Negative turns the image clockwise: the GIF horizon dips to the right
#define REVEAL_ROLL_DEG (-12.0f)
#define REVEAL_SWOOP_DELAY 0.12f // the camera drifts at the start pose while the white clears
#define REVEAL_SWOOP_DUR 0.44f // f138-f152 swoop onto the silhouette (it enters from the left at f146)
#define REVEAL_PULLBACK_AT 0.56f
#define REVEAL_PULLBACK_DUR 0.30f // f152-f162 pull back home
#define SILHOUETTE_BLACK_END 0.80f // black until f161
#define SILHOUETTE_COLOR_AT 1.05f // dark tint, then full colour by f169

// Opponent trainer encounter animation (front_intro_NNN.png): starts as the silhouette tint
// ends; the Youngster's arm comes up from GIF 168 (intro frame 1, 6 ticks in), so frame 0 at f165
#define OPP_INTRO_AT 1.03f

// Send-out, from the throw start (opponent f250; player: tick 0 of the back throw).
// Opponent (GIF 250-274): no throw pose. The ball pops in over his cap (throw_schedule.json
// ball_spawn) at f256, drifts to the open point above the mon's pad by ~f263 and hangs there;
// the trainer alpha-fades in place f256-f264; the ball opens at f274.
#define OPP_BALL_SPAWN 0.18f
#define OPP_BALL_RISE 0.25f
#define OPP_BALL_OPEN 0.72f
#define OPP_TRAINER_FADE_AT 0.18f
#define OPP_TRAINER_FADE_DUR 0.27f
// Player (GIF 364-400): the ball leaves at the release frame (back_throw frame 3, tick 30), shows
// above the trainer's head at f369, arcs over to (0.34, 0.27) by f376 and down to the open point
// (0.48, 0.38) by f386, hangs, and opens at f402. The trainer fades out f384-f392.
#define PLAYER_BALL_SHOW 0.13f // after release
#define PLAYER_BALL_ARC 0.65f // after release: the arc ends at the open point
#define PLAYER_BALL_OPEN 1.13f // after release
#define PLAYER_TRAINER_FADE_AT 0.62f // after release
#define PLAYER_TRAINER_FADE_DUR 0.27f

// Burst and materialize, from the ball opening
#define BURST_DUR 0.72f
#define PUFF_END 0.15f
#define RAY_START 0.05f
#define RAY_END 0.60f
#define ORB_START 0.05f
#define ORB_END 0.70f
#define MAT_APPEAR 0.22f // the white silhouette shows through the rays (f280 / f408)
#define MAT_WHITE_HOLD 0.55f
#define MAT_WHITE_END 0.80f // white -> colour by f300 / f427
#define MAT_HALO_END 0.90f
#define MAT_DROP_START 1.00f
#define MAT_DROP_END 1.22f // lands f312 / f440
#define MAT_SETTLE_END 1.34f

// After landing
#define OPP_HUD_DELAY 0.22f // HUD slides in f320-f324
// The opponent drops a little sooner than the player (lands f312 = open + 1.17 s; player open + 1.23 s)
#define OPP_MAT_SHIFT (-0.05f)
// ... and the player lands f440 = open (f402) + 1.14 s
#define PLAYER_MAT_SHIFT (-0.08f)
#define OPP_DONE_DELAY 0.30f // wild / no approach: the next command may run
#define APPROACH_DELAY 0.40f // PLAYER_APPROACH starts f326
#define SETTLE_DELAY 0.18f // the wide shot holds f440-f446
#define SETTLE_DUR 0.33f // swoop home f446-f457
#define PLAYER_HUD_DELAY 0.36f // player HUD slides in f452-f456 (the slide itself takes ~2 frames)

// PLAYER_APPROACH, from its start (f326)
#define APPROACH_CAM_DUR 0.60f
#define APPROACH_TRAY_AT 0.06f // player tray in from the right, f328
#define APPROACH_TRAINER_IN 0.25f
#define APPROACH_TRAINER_DUR 0.30f // trainer in from the left, f332-f340
#define APPROACH_DONE 0.72f // "Go! X!" may print (f350)
#define APPROACH_HOLD_WILD 0.25f // wild: the approach is started by the throw itself

// Move camera (G18)
#define MOVE_CAM_IN_DUR 0.28f // f651-f663 (faster: the Platinum effect starts with the move)
#define MOVE_CAM_HOLD_TARGET 0.95f // the close-up holds at least until f680
#define MOVE_CAM_HOLD_HOME 0.30f
#define MOVE_CAM_OUT_DUR 0.36f // f681-f693
// The hit flicker window (6 toggles of 3 frames, with margin)
#define HIT_BLINK_DUR 0.90f

// Open points (ball open / burst centre / materialize centre), world. GIF: the opponent's at
// (0.73, 0.18) of the home shot, the player's at (0.48, 0.38) of the wide shot.
static const float kOppOpenPos[3] = { 0.30f, 4.70f, -10.00f };
static const float kPlayerOpenPos[3] = { 0.50f, 4.80f, 7.00f };
// The player ball's arc in the wide shot (a quadratic Bezier from above the trainer's head)
static const float kPlayerBallP0[3] = { 0.79f, 5.75f, 15.93f };
static const float kPlayerBallP1[3] = { -0.62f, 7.82f, 11.54f };
// Height of the visible mon's centre above its feet at the materialize point (world units at
// the home scale; GIF 294 / 420 the white mon is centred on the open point)
#define OPP_MON_CENTER_ABOVE_FEET 1.57f
#define PLAYER_MON_CENTER_ABOVE_FEET 1.064f
// Thrown ball sprite: DS pixels per art pixel (constant screen size; GIF ~9 px balls)
#define BALL_SCREEN_SCALE 0.75f
// Burst radius as a fraction of the screen height (the rays reach ~0.4 of it: down to the mat)
#define OPP_BURST_SCREEN_RADIUS 0.058f
// The player's is bigger on screen (GIF 404-416: the rays reach the bottom edge)
#define PLAYER_BURST_SCREEN_RADIUS 0.10f

// Player trainer overlay: the back strip's origin in DS screen pixels of the 4:3 picture and its
// size. GIF 350 (frame 0) and GIF 376 (frame 7 of the full strip) both put the origin at
// (43.5, 139) at 1.37 DS pixels per sprite pixel; it slides in from the left f332-f340.
#define PLAYER_TRAINER_X 43.5f
#define PLAYER_TRAINER_Y 139.0f
#define PLAYER_TRAINER_OFF_X (-70.0f)
#define PLAYER_TRAINER_SCALE 1.37f
// Doubles / escort send-out: compact left near-pad placement so the player trainer throws cleanly
// without clipping the left edge or the right partner slot.
#define PLAYER_TRAINER_DOUBLES_X 36.0f
#define PLAYER_TRAINER_DOUBLES_SCALE 1.25f
#define PLAYER_TRAINER_DOUBLES_FADE_AT 0.45f

typedef enum Gen5Phase {
    GEN5_PHASE_IDLE = 0,
    GEN5_PHASE_TRAINER_APPEAR,
    GEN5_PHASE_WILD_APPEAR,
    GEN5_PHASE_INTRO, // send-outs / approach running
    GEN5_PHASE_MOVE_ATTACK,
    GEN5_PHASE_FAINT,
} Gen5Phase;

typedef enum Gen5Ease {
    GEN5_EASE_BRAKE = 0,
    GEN5_EASE_SMOOTH,
} Gen5Ease;

typedef enum Gen5Approach {
    GEN5_APPROACH_NONE = 0,
    GEN5_APPROACH_RUNNING,
    GEN5_APPROACH_DONE,
} Gen5Approach;

typedef struct Gen5SendOut {
    BOOL active;
    BOOL scripted; // begun by the script (ThrowPokeball); FALSE = late fallback at the visible edge
    BOOL fromTrainer;
    BOOL waitApproach; // player: the throw starts once PLAYER_APPROACH is done
    BOOL held; // the send-out message is still printing
    BOOL started;
    int ballType;
    float t; // since the throw start
    float release;
    float open;
    BOOL opened;
    BOOL landed;
    BOOL done;
    float sinceLanded;
} Gen5SendOut;

// A battler's billboard geometry, from the stage (BattleGen5Cam_SetSpriteRef)
typedef struct Gen5SpriteRef {
    BOOL valid;
    float footRow; // canvas row standing on the pad (the renderer's footRow)
    float spriteScale; // the renderer's spriteScale (stream scale / 8)
    int yOffset; // the species y offset (the legacy sprite centre is this far below the position)
    BOOL boundsValid;
    int topRow; // topmost opaque canvas row (from BattleStageStream_GetOpaqueBounds)
    int bottomRow; // bottommost opaque canvas row
} Gen5SpriteRef;

// The stream region an OAM copy of a battler holds (BattleGen5Cam_SetCopyFrame): its centre in
// canvas texels and canvas texels per copy pixel
typedef struct Gen5CopyFrame {
    BOOL valid;
    float centreU, centreV;
    float step;
} Gen5CopyFrame;

// A battler drawn as Black 2's MultiCellSprite (UpdateMcss): flat (screen pixels per texel) or
// depth (world units per texel), with its origin texel on its position
typedef struct Gen5Mcss {
    BOOL valid;
    BOOL flat;
    float px; // flat: DS pixels per canvas texel
    float texelWorld; // depth: world units per canvas texel
    BOOL anchored; // Black 2's origin is known (gen5_anchor.py)
    float anchorU, anchorV; // the canvas texel on the position (else the centre column, footRow)
    float pos[3]; // the position: the pad (plus the Platinum elevation without an origin)
    float lastTexelWorld; // world units per texel last frame (the elevation's unit)
} Gen5Mcss;

typedef struct Gen5Projector {
    float eye[3];
    float right[3];
    float up[3];
    float fwd[3];
    float bbUp[3]; // the renderer's cylindrical billboard up
    float fx, fy; // NDC per unit of view-space x / y at depth 1
    float shiftX; // the lens shift added to NDC x (SIM_Battle3DFrame.camShiftX)
    float xScale; // Black 2's horizontal squeeze (SIM_Battle3DFrame.camProjXScale), in fx
    float tanHalf; // tan(fov / 2)
} Gen5Projector;

typedef struct Gen5MegaShot {
    BOOL active;
    int battler;
    int reveal; // full-length ticks since the burst, negative during the charge
    float progress; // 0 at home, 1 at the close-up
    float baseHeight, megaHeight; // lock the zoom across idle and cry animation frames
    BOOL hasAnchor, hasHand;
    int x, y, topY, groundY;
    int handX, handY;
    float target[3]; // actual override for inspect gen5
} Gen5MegaShot;

typedef struct Gen5CamState {
    BOOL initialized;
    Gen5Phase phase;
    float phaseTime;
    float totalTime;
    float dt;
    u32 lastVblank;
    BOOL haveVblank;
    u32 lastUpdateVblank;

    // Live camera state (pokebw2 BattleViewCamera)
    float eye[3];
    float tgt[3];
    float fov;

    // Interpolation segment
    float fromEye[3], toEye[3];
    float fromTgt[3], toTgt[3];
    float moveDur;
    float moveElapsed;
    Gen5Ease moveEase;
    BOOL moving;
    // Sprite scale multipliers that travel with the camera pose ([0] player side, [1] enemy)
    float scaleMul[2];
    float fromMul[2];
    float toMul[2];

    // Camera shake (moves only, never the intro)
    float shakeAmp;
    float shakeDur;
    float shakeElapsed;
    int shakeAxis; // 0=vertical thud, 1=horizontal hit

    BOOL isTrainerBattle;
    BOOL isDoubles;
    BOOL isOneVsTwo;
    float allySlide;
    BOOL everVisible[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL enemySendOutDone;
    BOOL playerThrowDone;
    int playerGender;
    int enemyTrainerClass;

    // Scene reveal / trainer intro
    BOOL revealActive;
    float revealT;
    BOOL revealPullback;
    BOOL revealSwoop;
    BOOL oppTrainerGone;
    float oppIntroT; // < 0 until the encounter animation starts

    // Send-outs and the player approach
    Gen5SendOut sendOut[SIM_BATTLE3D_MAX_BATTLERS];
    Gen5Approach approach;
    float approachT;
    float doublesPlayerInT;
    float doublesPlayerThrowT; // < 0 until the doubles player throw begins
    BOOL playerTrainerGone;
    BOOL settleStarted;

    // Menu / idle drift
    BOOL menuOpen;
    BOOL menuClosePending;
    float menuCloseTimer;
    float idleTimer;
    float swayTime;
    float swayWeight; // 0..1, the idle sway eases in at the command pose

    // 0..1: how far the camera has settled into a resting view (StepRestBlend)
    float restBlend;
    // Black 2's MCSS model this frame, per battler (UpdateMcss)
    Gen5Mcss mcss[SIM_BATTLE3D_MAX_BATTLERS];
    Gen5MegaShot mega;
    int menuBattler; // the battler whose command menu is open (doubles: which command pose)
    // The capture ball (a legacy 2D sprite aimed at the default pose) is flying: no command pose
    BOOL holdDefault;

    // Move / faint camera: away from home until the ease back home has finished
    BOOL awayFromHome;
    BOOL homing;

    // Move / faint state
    int moveAttacker;
    int moveDefender;
    int faintSlot;
    float hitFlash[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL blinkHidden[SIM_BATTLE3D_MAX_BATTLERS]; // the legacy hit flicker hid it this frame
    BOOL moveCamOnTarget; // the move camera went to the target close-up
    BOOL moveAtRest; // a status / user- or field-centred move: the resting view stays (MoveStaysAtRest)
    int remapAnchor; // the battler a centred effect is remapped about (UpdateLegacyRemap), -1 for none
    float faintProgress[SIM_BATTLE3D_MAX_BATTLERS];

    // Optional timing log (DZ_GEN5_TIMING=1): one stderr line per timeline event
    int timingLog;

    // Legacy 2D move effects -> Gen 5 billboards (BattleGen5Cam_GetLegacyRemap)
    Gen5SpriteRef spriteRef[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL remapValid;
    float remap[6]; // a, b, tx, c, d, ty in NDC (ORTHO): x' = a x + b y + tx, y' = c x + d y + ty
    float remapPersp[6]; // same for PERSPECTIVE particle systems (WORLD_POS_TYPE_NORMAL persp NDC)
    BOOL sprite2DRemapValid;
    float sprite2DRemap[6]; // a, b, tx, c, d, ty in 2D screen pixels for OAM effect sprites
    BattleGen5CopyMap copyMap[SIM_BATTLE3D_MAX_BATTLERS];
    Gen5CopyFrame copyFrame[SIM_BATTLE3D_MAX_BATTLERS];
    BOOL lastProjValid;
    Gen5Projector lastProj;
    float lastWidth2D;
    float lastModelScale[SIM_BATTLE3D_MAX_BATTLERS];
    float legacyOffset[SIM_BATTLE3D_MAX_BATTLERS][2]; // the legacy sprite's move-animation offset, DS px
} Gen5CamState;

static Gen5CamState sG5;

// ---- Species elevation (BattleGen5Cam_SetElevation) ----
// Kept apart from sG5: the stage sets it every frame before BattleGen5Cam_Update.
static int sG5ElevPx[SIM_BATTLE3D_MAX_BATTLERS];

void BattleGen5Cam_SetElevation(int battler, int heightPx)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }
    sG5ElevPx[battler] = heightPx > 0 ? heightPx : 0;
}

// The altitude in world units at the billboard's scale: the renderer's mon quad is quadH tall
// for 96 canvas rows, one canvas row per sprite pixel (fx_battle_gen5.cpp pass 3a)
// Black 2's sprite origin in the stream canvas (BattleGen5Cam_SetMcssAnchor), set by the stage
// every frame before BattleGen5Cam_Update; v <= 0: none
static float sG5AnchorU[SIM_BATTLE3D_MAX_BATTLERS];
static float sG5AnchorV[SIM_BATTLE3D_MAX_BATTLERS];

void BattleGen5Cam_SetMcssAnchor(int battler, int u, int v)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }
    sG5AnchorU[battler] = (float)u;
    sG5AnchorV[battler] = (float)v;
}

void BattleGen5Cam_SetMenuBattler(int battler)
{
    sG5.menuBattler = battler;
}

static float ElevationWorld(int battler, BOOL isPlayer, float modelScale)
{
    const Gen5SpriteRef *ref;
    float spriteScale, sc;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS || sG5ElevPx[battler] <= 0) {
        return 0.0f;
    }
    // Black 2's origin already holds the hover (a flier's art stands above it)
    if (sG5AnchorV[battler] > 0.0f) {
        return 0.0f;
    }
    // Drawn as an MCSS: the elevation is in canvas texels of its size
    if (sG5.mcss[battler].valid && sG5.mcss[battler].lastTexelWorld > 0.0f) {
        return (float)sG5ElevPx[battler] * sG5.mcss[battler].lastTexelWorld;
    }
    ref = &sG5.spriteRef[battler];
    spriteScale = ref->valid ? ref->spriteScale : (isPlayer ? 1.75f : 1.0f);
    spriteScale = spriteScale < 0.75f ? 0.75f : (spriteScale > 1.25f ? 1.25f : spriteScale);
    sc = modelScale * (isPlayer ? 1.06f : 0.94f);
    return (float)sG5ElevPx[battler] * 4.45f * sc * spriteScale / 96.0f;
}

float BattleGen5Cam_GetElevation(int battler)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return 0.0f;
    }
    if (sG5.isDoubles && !(sG5.isOneVsTwo && battler == 0)) {
        return ElevationWorld(battler, ((battler & 1) == 0), (battler & 1) ? 1.04f : 0.96f);
    }
    return (battler & 1) ? ElevationWorld(battler, FALSE, SINGLE_ENEMY_MON_SCALE * sG5.scaleMul[1])
                         : ElevationWorld(battler, TRUE, SINGLE_PLAYER_MON_SCALE * sG5.scaleMul[0]);
}

static float Clamp01(float x)
{
    return x < 0.0f ? 0.0f : (x > 1.0f ? 1.0f : x);
}

static float SmoothStep(float t)
{
    t = Clamp01(t);
    return t * t * (3.0f - 2.0f * t);
}

// pokebw2 brake deceleration ease (fast start, gentle smooth landing)
static float BrakeEase(float t)
{
    t = Clamp01(t);
    float inv = 1.0f - t;
    return 1.0f - inv * inv * inv;
}

static float Ramp(float t, float a, float b)
{
    return Clamp01((t - a) / (b - a));
}

static void Vec3Copy(float dst[3], const float src[3])
{
    dst[0] = src[0];
    dst[1] = src[1];
    dst[2] = src[2];
}

static void Vec3Lerp(float out[3], const float a[3], const float b[3], float t)
{
    out[0] = a[0] + (b[0] - a[0]) * t;
    out[1] = a[1] + (b[1] - a[1]) * t;
    out[2] = a[2] + (b[2] - a[2]) * t;
}

static void TimingLog(const char *event, int battler)
{
    if (sG5.timingLog) {
        fprintf(stderr, "[gen5-timing] vb=%u t=%.3f %s battler=%d\n", (unsigned)gSystem.vblankCounter, sG5.totalTime, event, battler);
    }
}

static void PoseMul(const float eye[3], float mul[2])
{
    if (eye == kCamPlayerWidePos) {
        mul[0] = WIDE_PLAYER_SCALE_MUL;
        mul[1] = WIDE_ENEMY_SCALE_MUL;
    } else if (eye == kCamCommandPos) {
        mul[0] = COMMAND_PLAYER_SCALE_MUL;
        mul[1] = COMMAND_ENEMY_SCALE_MUL;
    } else {
        mul[0] = 1.0f;
        mul[1] = 1.0f;
    }
}

static const float *HomePos(void)
{
    return sG5.isDoubles ? kCamDoublesPos : kCamDefaultPos;
}

static const float *HomeTgt(void)
{
    return sG5.isDoubles ? kCamDoublesTgt : kCamDefaultTgt;
}

static void CamSetImmediate(const float eye[3], const float tgt[3])
{
    PoseMul(eye, sG5.scaleMul);
    sG5.fromMul[0] = sG5.toMul[0] = sG5.scaleMul[0];
    sG5.fromMul[1] = sG5.toMul[1] = sG5.scaleMul[1];
    Vec3Copy(sG5.eye, eye);
    Vec3Copy(sG5.tgt, tgt);
    Vec3Copy(sG5.fromEye, eye);
    Vec3Copy(sG5.toEye, eye);
    Vec3Copy(sG5.fromTgt, tgt);
    Vec3Copy(sG5.toTgt, tgt);
    sG5.moving = FALSE;
    sG5.moveDur = 0.0f;
    sG5.moveElapsed = 0.0f;
}

static void CamMoveToEase(const float eye[3], const float tgt[3], float durationSec, Gen5Ease ease)
{
    Vec3Copy(sG5.fromEye, sG5.eye);
    Vec3Copy(sG5.fromTgt, sG5.tgt);
    Vec3Copy(sG5.toEye, eye);
    Vec3Copy(sG5.toTgt, tgt);
    sG5.fromMul[0] = sG5.scaleMul[0];
    sG5.fromMul[1] = sG5.scaleMul[1];
    PoseMul(eye, sG5.toMul);
    sG5.moveDur = (durationSec > 0.016f) ? durationSec : 0.016f;
    sG5.moveElapsed = 0.0f;
    sG5.moveEase = ease;
    sG5.moving = TRUE;
}

static void CamMoveTo(const float eye[3], const float tgt[3], float durationSec)
{
    CamMoveToEase(eye, tgt, durationSec, GEN5_EASE_BRAKE);
}

static void CamTriggerShake(int axis, float amp, float durSec)
{
    sG5.shakeAxis = axis;
    sG5.shakeAmp = amp;
    sG5.shakeDur = durSec;
    sG5.shakeElapsed = 0.0f;
}

static BOOL IsPlayerBattler(int battler)
{
    return (battler & 1) == 0;
}

void BattleGen5Cam_SetMegaShot(int battler, int frame, int burstFrame, int returnFrame, int endFrame)
{
    Gen5MegaShot *shot = &sG5.mega;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS || returnFrame >= endFrame) {
        memset(shot, 0, sizeof(*shot));
        return;
    }
    if (!shot->active || shot->battler != battler || frame == 0) {
        memset(shot, 0, sizeof(*shot));
        shot->active = TRUE;
        shot->battler = battler;
    }
    shot->reveal = frame - burstFrame;
    shot->progress = frame >= returnFrame
        ? 1.0f - Ramp(frame, returnFrame, endFrame)
        : Ramp(frame, 0, IsPlayerBattler(battler) ? 54 : 12);
}

static BOOL IsMegaSubject(int battler)
{
    return sG5.mega.active && sG5.mega.battler == battler;
}

BOOL BattleGen5Cam_GetMegaFront(int battler)
{
    return IsMegaSubject(battler) && IsPlayerBattler(battler) && sG5.mega.progress >= 0.5f;
}

float BattleGen5Cam_GetMegaWidth(int battler)
{
    if (!IsMegaSubject(battler) || !IsPlayerBattler(battler)) {
        return 1.0f;
    }
    // Pass edge-on exactly as the presentation changes faces, in both directions.
    return 0.05f + 0.95f * SmoothStep(fabsf(sG5.mega.progress - 0.5f) * 4.5f);
}

int BattleGen5Cam_GetMegaReveal(int battler)
{
    return IsMegaSubject(battler) ? sG5.mega.reveal : -10000;
}

BOOL BattleGen5Cam_GetMegaAnchor(int battler, int *x, int *y, int *topY, int *groundY)
{
    if (!IsMegaSubject(battler) || !sG5.mega.hasAnchor || !BattleGen5Cam_IsDriving()) {
        return FALSE;
    }
    *x = sG5.mega.x;
    *y = sG5.mega.y;
    *topY = sG5.mega.topY;
    *groundY = sG5.mega.groundY;
    return TRUE;
}

BOOL BattleGen5Cam_GetMegaHand(int battler, int *x, int *y)
{
    if (!IsMegaSubject(battler) || !sG5.mega.hasHand || !BattleGen5Cam_IsDriving()) {
        return FALSE;
    }
    *x = sG5.mega.handX;
    *y = sG5.mega.handY;
    return TRUE;
}

static BOOL IsIntroDone(void)
{
    return sG5.playerThrowDone && (!sG5.isTrainerBattle || sG5.enemySendOutDone);
}

void BattleGen5Cam_Reset(void)
{
    MegaCinematic_Clear();
    memset(&sG5, 0, sizeof(sG5));
    sG5.fov = 26.0f;
    sG5.remapAnchor = -1;
    sG5.oppIntroT = -1.0f;
    sG5.doublesPlayerThrowT = -1.0f;
    CamSetImmediate(HomePos(), HomeTgt());
    {
        const char *env = getenv("DZ_GEN5_TIMING");
        sG5.timingLog = (env != NULL && env[0] == '1') ? 1 : 0;
    }
}

// Layout A: the NDC x lens shift that centres battle.gif's 4:3 frame on SCENE
// (battle_gen5_layout.h) at this display aspect; 0 on a 4:3 display
float BattleGen5Cam_LayoutShiftX(float aspect)
{
    float sceneX;

    if (aspect < 1.34f) {
        return 0.0f;
    }
    sceneX = sG5.isDoubles ? (float)GEN5_LAYOUT_SCENE_X_DOUBLES : (float)GEN5_LAYOUT_SCENE_X;
    return 2.0f * (sceneX + 0.5f * (float)GEN5_LAYOUT_SCENE_W) / (float)GEN5_LAYOUT_CANVAS_W - 1.0f;
}

static BOOL CamIsHome(void)
{
    const float *h = HomePos(), *ht = HomeTgt();
    int k;
    if (sG5.moving) {
        return FALSE;
    }
    for (k = 0; k < 3; ++k) {
        if (fabsf(sG5.eye[k] - h[k]) > 0.01f || fabsf(sG5.tgt[k] - ht[k]) > 0.01f) {
            return FALSE;
        }
    }
    return TRUE;
}

// A move whose animation is centred on the user or the field (owner request 2026-11-30): every
// status move (Growl, Leer, Swords Dance, Harden, ...) and the moves that hit around the user or
// the whole field (Earthquake, Explosion, Surf, ...). These keep the resting view: no close-up and
// the resting zoom, with the legacy effect remapped onto the billboards there.
static BOOL MoveIsUserOrFieldCentred(int moveId)
{
    u32 range;

    if (MoveTable_LoadParam(moveId, MOVEATTRIBUTE_CLASS) == CLASS_STATUS) {
        return TRUE;
    }
    range = MoveTable_LoadParam(moveId, MOVEATTRIBUTE_RANGE);
    return (range & (RANGE_ALL_ADJACENT | RANGE_USER | RANGE_USER_SIDE | RANGE_FIELD | RANGE_OPPONENT_SIDE)) != 0 ? TRUE : FALSE;
}

// A damaging move whose strike puts an effect on the attacker or the field: an emitter on the
// attacker or travelling from it (Energy Ball, Flamethrower, Hydro Pump...), a copy of it, or an
// emitter placed on the field that crosses the screen (Air Cutter, Heat Wave, Silver Wind...)
// (battle_gen5_move_cam_table.h, tools/battle_stage/gen5_move_cam.py). In the target close-up the
// attacker is beside or behind the camera and the field is mostly out of view, so these keep the
// resting view, where the effect crosses the field between the two billboards as on the DS.
static BOOL MoveInList(const u16 *list, int count, int moveId)
{
    int i;

    for (i = 0; i < count; i++) {
        if (list[i] == moveId) {
            return TRUE;
        }
    }
    return FALSE;
}

static BOOL MoveHasUserEffects(int moveId)
{
    return MoveInList(sGen5MovesWithUserEffects, (int)NELEMS(sGen5MovesWithUserEffects), moveId);
}

// A status move whose effects all play on its user (Growl's notes, Teeter Dance, Magic Coat...)
static BOOL MoveIsUserOnlyStatus(int moveId)
{
    return MoveTable_LoadParam(moveId, MOVEATTRIBUTE_CLASS) == CLASS_STATUS
        && MoveInList(sGen5MovesWithUserOnlyEffects, (int)NELEMS(sGen5MovesWithUserOnlyEffects), moveId);
}

// The first turn of a charge move (Solar Beam's gathering light, Skull Bash's tuck, Fly's take-off,
// Dig's burrow, Focus Punch's focus, Bide's storing, Future Sight's foresight...): the animation
// plays its even-effect-chance branch (JumpIfEffectChanceOdd), all of it on the attacker. The
// strike sets the effect chance to 1 (subscript_charge_move_cleanup.s).
static BOOL IsChargeTurn(int moveId, int effectChance)
{
    switch (moveId) {
    case MOVE_SOLAR_BEAM:
    case MOVE_SKULL_BASH:
    case MOVE_SKY_ATTACK:
    case MOVE_RAZOR_WIND:
    case MOVE_FOCUS_PUNCH:
    case MOVE_FLY:
    case MOVE_DIG:
    case MOVE_DIVE:
    case MOVE_BOUNCE:
    case MOVE_SHADOW_FORCE:
    case MOVE_BIDE:
    case MOVE_FUTURE_SIGHT:
        return (effectChance & 1) == 0 ? TRUE : FALSE;
    default:
        return FALSE;
    }
}

// The battler the legacy effect is remapped about at the resting view (UpdateLegacyRemap), or -1
// for the similarity through both battlers. An effect on one battler keeps that battler's billboard
// scale with no rotation; anything that involves both (a projectile, a beam, a field effect) takes
// the similarity, exact at both battlers.
static int MoveRemapAnchor(int attacker, int defender, int moveId, BOOL chargeTurn)
{
    u32 range;

    if (chargeTurn) {
        return attacker;
    }
    range = MoveTable_LoadParam(moveId, MOVEATTRIBUTE_RANGE);
    if ((range & (RANGE_USER | RANGE_USER_SIDE)) || MoveIsUserOnlyStatus(moveId)) {
        return attacker;
    }
    if (MoveHasUserEffects(moveId) || (range & RANGE_FIELD) || defender < 0 || defender == attacker) {
        return -1;
    }
    return defender;
}

// Whether a move keeps the resting view (see above), and the remap anchor there
static BOOL MoveStaysAtRest(int attacker, int defender, int moveId, int effectChance, int *anchor)
{
    BOOL chargeTurn;

    *anchor = -1;
    if (moveId <= MOVE_NONE || moveId >= MAX_MOVES) {
        return FALSE;
    }
    chargeTurn = IsChargeTurn(moveId, effectChance);
    *anchor = MoveRemapAnchor(attacker, defender, moveId, chargeTurn);
    // Effects on the attacker or the field only matter for the player's close-up: the foe's
    // damaging moves stay home at zoom 1 either way (battle.gif's Quick Attack)
    return (chargeTurn || MoveIsUserOrFieldCentred(moveId) || (IsPlayerBattler(attacker) && MoveHasUserEffects(moveId))) ? TRUE : FALSE;
}

// G18 move camera (battle.gif 520-718). The player's Scratch on Starly: the camera eases onto
// pokebw2's close-up of the target (sCameraPositionSingle[1]) as the textbox goes (f649-f663),
// holds through the effect, and eases home (f681-f693) before the healthboxes come back. The
// foe's Quick Attack on Chimchar: the camera stays home. So: the player's physical or special
// move on the foe goes to the target close-up; anything else stays (or eases back) home, and a
// move that stays at rest (MoveStaysAtRest: status, user- or field-centred, effects on the
// attacker, a charge turn) also keeps the resting zoom.
void BattleGen5Cam_NotifyAttack(int attacker, int defender, int moveId, int effectChance)
{
    int anchor = -1;

    if (!sG5.initialized) {
        return;
    }
    sG5.moveAtRest = (!sG5.isDoubles && MoveStaysAtRest(attacker, defender, moveId, effectChance, &anchor)) ? TRUE : FALSE;
    sG5.remapAnchor = sG5.isDoubles ? -1 : anchor;
    sG5.moveAttacker = attacker;
    sG5.moveDefender = defender;
    sG5.enemySendOutDone = TRUE;
    sG5.playerThrowDone = TRUE;
    sG5.menuOpen = FALSE;
    sG5.menuClosePending = FALSE;
    sG5.phase = GEN5_PHASE_MOVE_ATTACK;
    sG5.phaseTime = 0.0f;
    sG5.homing = FALSE;
    sG5.moveCamOnTarget = FALSE;

    if (sG5.isDoubles) {
        // Doubles keep the legacy framing of the attacker. Match singles' smooth ease
        // (MOVE_CAM_IN_DUR, GEN5_EASE_SMOOTH) so initial camera velocity stays gentle
        // while LoadParticleResource renders temporary OAM battler copies at priority
        // 1100 (before SysTask_DrawSprites at priority 60000).
        sG5.awayFromHome = TRUE;
        if (IsPlayerBattler(attacker)) {
            CamMoveToEase(kCamSinglePlayerPos, kCamSinglePlayerTgt, MOVE_CAM_IN_DUR, GEN5_EASE_SMOOTH);
        } else {
            CamMoveToEase(kCamSingleEnemyPos, kCamSingleEnemyTgt, MOVE_CAM_IN_DUR, GEN5_EASE_SMOOTH);
        }
        return;
    }

    if (!sG5.moveAtRest && IsPlayerBattler(attacker) && defender >= 0 && defender != attacker && !IsPlayerBattler(defender)) {
        sG5.awayFromHome = TRUE;
        sG5.moveCamOnTarget = TRUE;
        CamMoveToEase(kCamSingleEnemyPos, kCamSingleEnemyTgt, MOVE_CAM_IN_DUR, GEN5_EASE_SMOOTH);
        TimingLog("move_cam_target", defender);
    } else if (!CamIsHome()) {
        sG5.awayFromHome = TRUE;
        sG5.homing = TRUE;
        CamMoveToEase(HomePos(), HomeTgt(), 0.30f, GEN5_EASE_SMOOTH);
    } else {
        sG5.awayFromHome = FALSE;
    }
}

// A secondary animation (stat change, status condition, weather, ...): its effects centre on
// its battler, so the legacy remap takes that battler's scale with no rotation
void BattleGen5Cam_NotifySubAnim(int battler)
{
    if (!sG5.initialized) {
        return;
    }
    sG5.remapAnchor = battler;
}

// The hit flicker (Task_FlickerBattler, after the move animation, HP bar draining): battle.gif
// blinks the target black in place with the camera already home (f699-f705). No camera move.
void BattleGen5Cam_NotifyHit(int battler)
{
    if (!sG5.initialized) {
        return;
    }
    if (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) {
        sG5.hitFlash[battler] = 1.0f;
    }
}

BOOL BattleGen5Cam_IsHitBlinking(int battler)
{
    return (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS && sG5.initialized && sG5.hitFlash[battler] > 0.0f) ? TRUE : FALSE;
}

void BattleGen5Cam_SetBlinkHidden(int battler, BOOL hidden)
{
    if (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) {
        sG5.blinkHidden[battler] = hidden;
    }
}

void BattleGen5Cam_NotifyFaint(int battler)
{
    if (!sG5.initialized) {
        return;
    }
    if (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) {
        sG5.faintSlot = battler;
        sG5.moveAtRest = FALSE;
        sG5.faintProgress[battler] = 0.01f;
        sG5.enemySendOutDone = TRUE;
        sG5.playerThrowDone = TRUE;
        sG5.phase = GEN5_PHASE_FAINT;
        sG5.phaseTime = 0.0f;
        sG5.awayFromHome = TRUE;
        sG5.homing = FALSE;
        CamTriggerShake(0, 0.28f, 0.22f);
    }
}

void BattleGen5Cam_NotifyMenu(BOOL open)
{
    if (open) {
        sG5.holdDefault = FALSE;
        sG5.menuOpen = TRUE;
        sG5.menuClosePending = FALSE;
        sG5.menuCloseTimer = 0.0f;
    } else if (sG5.menuOpen) {
        // A short grace so the command -> move menu hand-off does not ease home in between
        sG5.menuClosePending = TRUE;
        sG5.menuCloseTimer = 0.0f;
    }
}

// The capture ball (BattleScript_CatchMonTask) flies to the foe's legacy 2D position, which the
// default pose lines up with: the camera stays there (no command pose) until the next command
// menu (the mon broke free) or the end of the battle
void BattleGen5Cam_HoldDefaultRest(void)
{
    if (!sG5.initialized) {
        return;
    }
    sG5.holdDefault = TRUE;
    if (!sG5.isDoubles && sG5.phase == GEN5_PHASE_IDLE && !CamIsHome()) {
        CamMoveToEase(HomePos(), HomeTgt(), 0.20f, GEN5_EASE_SMOOTH);
    }
}

static BOOL CamIsAt(const float eye[3], const float tgt[3])
{
    int k;
    for (k = 0; k < 3; ++k) {
        if (fabsf(sG5.eye[k] - eye[k]) > 0.01f || fabsf(sG5.tgt[k] - tgt[k]) > 0.01f) {
            return FALSE;
        }
    }
    return TRUE;
}

// The command menu (battle.gif 470-520, pokebw2 command_zoom_single.s): the camera eases to the
// command pose in 7 frames as the menu opens and holds it. The GIF holds it perfectly still (its
// arena does not move between 473 and 529), so the idle "drift" is only a very gentle sway of a
// pixel or so (sG5.swayWeight / IdleSway), not pokebw2's sweeping idle_camera_N tracks. When an
// action is picked the camera eases back to CAMERA_DEFAULT for the messages (G17, GIF 560).
static void StepIdleCameraDrift(void)
{
    const int side = (sG5.menuBattler == 2) ? 1 : 0; // doubles: the left (0) or right (2) battler
    const float *cmdPos = sG5.isDoubles ? kCamCommandDoublePos[side] : kCamCommandPos;
    const float *cmdTgt = sG5.isDoubles ? kCamCommandDoubleTgt[side] : kCamCommandTgt;

    if (sG5.menuClosePending) {
        sG5.menuCloseTimer += sG5.dt;
        if (sG5.menuCloseTimer >= 0.20f) {
            sG5.menuClosePending = FALSE;
            sG5.menuOpen = FALSE;
            sG5.idleTimer = 0.0f;
            if (!CamIsHome() || sG5.moving) {
                CamMoveToEase(HomePos(), HomeTgt(), COMMAND_CAM_OUT_DUR, GEN5_EASE_SMOOTH);
            }
        }
    }

    if (!sG5.menuOpen || sG5.holdDefault) {
        return;
    }

    sG5.idleTimer += sG5.dt;
    if (!CamIsAt(cmdPos, cmdTgt) && !(sG5.moving && sG5.toEye[0] == cmdPos[0] && sG5.toTgt[1] == cmdTgt[1])) {
        CamMoveToEase(cmdPos, cmdTgt, COMMAND_CAM_IN_DUR, GEN5_EASE_SMOOTH);
    }
}

// The sway's offsets of the eye and the target (world units), weighted in once the camera sits
// at the command pose: two slow incommensurate sines, about a DS pixel at the foe and two at the
// player's back sprite
static void IdleSway(float eyeOff[3], float tgtOff[3])
{
    float t = sG5.swayTime;
    float w = sG5.swayWeight;

    eyeOff[0] = w * 0.10f * sinf(t * (2.0f * PI_F / 9.0f));
    eyeOff[1] = w * 0.05f * sinf(t * (2.0f * PI_F / 6.5f) + 1.3f);
    eyeOff[2] = 0.0f;
    tgtOff[0] = w * 0.04f * sinf(t * (2.0f * PI_F / 7.7f) + 0.6f);
    tgtOff[1] = w * 0.02f * sinf(t * (2.0f * PI_F / 5.3f) + 2.1f);
    tgtOff[2] = 0.0f;
}

// ---- Send-out timeline ----

// Frame index at time t of a tick schedule (1/60 s per tick); the last frame holds unless looping
static int TickFrameAt(const unsigned char *ticks, int n, float t, BOOL loop)
{
    int i, total = 0;
    float tk = t * 60.0f;

    if (n <= 0 || tk < 0.0f) {
        return 0;
    }
    for (i = 0; i < n; ++i) {
        total += ticks[i];
    }
    if (loop && total > 0) {
        tk = fmodf(tk, (float)total);
    }
    for (i = 0; i < n; ++i) {
        if (tk < (float)ticks[i]) {
            return i;
        }
        tk -= (float)ticks[i];
    }
    return n - 1;
}

static const Gen5ThrowSchedule *FrontThrowSchedule(int trainerClass)
{
    int i;
    for (i = 0; i < (int)(sizeof(sGen5FrontThrowSchedules) / sizeof(sGen5FrontThrowSchedules[0])); ++i) {
        if (sGen5FrontThrowSchedules[i].numFrames > 0 && sGen5FrontThrowSchedules[i].trainerClass == trainerClass) {
            return &sGen5FrontThrowSchedules[i];
        }
    }
    return &sGen5FrontThrowDefault;
}

static BOOL TrainerAssetExists(const char *fmt, int trainerClass, int *cacheClass, BOOL *cacheExists)
{
    if (trainerClass != *cacheClass) {
        char rel[64];
        snprintf(rel, sizeof(rel), fmt, trainerClass);
        *cacheClass = trainerClass;
        *cacheExists = SIM_Battle3D_Gen5AssetExists(rel) ? TRUE : FALSE;
    }
    return *cacheExists;
}

static BOOL FrontThrowStripExists(int trainerClass)
{
    static int sClass = -2;
    static BOOL sExists = FALSE;
    return TrainerAssetExists("trainers/front_throw_%03d.png", trainerClass, &sClass, &sExists);
}

// The encounter animation of this class (front_intro_NNN.png), or NULL
static const Gen5IntroSchedule *IntroSchedule(int trainerClass)
{
    static int sClass = -2;
    static BOOL sExists = FALSE;
    int i;

    if (!TrainerAssetExists("trainers/front_intro_%03d.png", trainerClass, &sClass, &sExists)) {
        return NULL;
    }
    for (i = 0; sGen5TrainerIntroSchedules[i].trainerClass >= 0; ++i) {
        if (sGen5TrainerIntroSchedules[i].trainerClass == trainerClass && sGen5TrainerIntroSchedules[i].numFrames > 0) {
            return &sGen5TrainerIntroSchedules[i];
        }
    }
    return NULL;
}

static float BackThrowReleaseTime(void)
{
    return (float)GEN5_BACK_THROW_RELEASE_TICKS / 60.0f;
}

static int BallSpinFrame(int ballType, float t)
{
    if (ballType < 0 || ballType >= GEN5_BALL_TYPE_COUNT) {
        ballType = 4;
    }
    return TickFrameAt(sGen5BallSpinFrameTicks[ballType], 8, t, TRUE);
}

static void SendOutSetup(int battler, Gen5SendOut *so, int ballType, BOOL fromTrainer, BOOL scripted)
{
    memset(so, 0, sizeof(*so));
    so->active = TRUE;
    so->scripted = scripted;
    so->fromTrainer = fromTrainer;
    so->ballType = ballType;
    if (IsPlayerBattler(battler)) {
        so->release = fromTrainer ? BackThrowReleaseTime() : 0.0f;
        so->open = so->release + PLAYER_BALL_OPEN;
    } else {
        so->release = fromTrainer ? OPP_BALL_SPAWN : 0.0f;
        so->open = so->release + (OPP_BALL_OPEN - OPP_BALL_SPAWN);
    }
}

static void StartApproach(void)
{
    if (sG5.approach != GEN5_APPROACH_NONE) {
        return;
    }
    sG5.approach = GEN5_APPROACH_RUNNING;
    sG5.approachT = 0.0f;
    sG5.phase = GEN5_PHASE_INTRO;
    CamMoveToEase(kCamPlayerWidePos, kCamPlayerWideTgt, APPROACH_CAM_DUR, GEN5_EASE_SMOOTH);
    TimingLog("approach_start", 0);
}

// Exact pad midpoints of kDoublePos for 1v2 Alpha / Totem battles (doubles camera!)
static const float kOneVsTwoPlayerPos[3] = { 0.40f, 0x666 / 4096.0f, 6.80f };
static const float kOneVsTwoEnemyPos[3]  = { 0.11f, 0x666 / 4096.0f, -10.95f };

static void BattlerBase(int battler, float out[3])
{
    if (sG5.isOneVsTwo) {
        int slot = battler & 3;
        if (slot == 0) {
            Vec3Copy(out, kOneVsTwoPlayerPos);
        } else if (slot == 1) {
            Vec3Lerp(out, kOneVsTwoEnemyPos, kDoublePos[1], sG5.allySlide);
        } else {
            Vec3Copy(out, kDoublePos[slot]);
        }
    } else if (sG5.isDoubles) {
        Vec3Copy(out, kDoublePos[battler & 3]);
    } else {
        Vec3Copy(out, IsPlayerBattler(battler) ? kSinglePlayerPos : kSingleEnemyPos);
    }
}

// The ball open / burst / materialize point of this battler
static void OpenPoint(int battler, float out[3])
{
    const float *ref = IsPlayerBattler(battler) ? kPlayerOpenPos : kOppOpenPos;
    BattlerBase(battler, out);
    out[1] = ref[1];
}

static int BallActorSlot(int battler)
{
    // actors[0] = player trainer, [2] = opponent trainer, balls in 1, 3, 4, 5
    static const int kSlots[4] = { 1, 3, 4, 5 };
    return kSlots[battler & 3];
}

// The camera's horizontal right vector (for screen-relative offsets)
static void CamRight(float out[3])
{
    float fx = sG5.tgt[0] - sG5.eye[0];
    float fz = sG5.tgt[2] - sG5.eye[2];
    float l = sqrtf(fx * fx + fz * fz);
    if (l < 1e-4f) {
        out[0] = 1.0f;
        out[1] = 0.0f;
        out[2] = 0.0f;
        return;
    }
    out[0] = -fz / l;
    out[1] = 0.0f;
    out[2] = fx / l;
}

// Where the opponent's ball pops in: throw_schedule.json ball_spawn in the trainer's 80x80 frame
static void OppBallSpawnPoint(float out[3])
{
    const int cls = sG5.enemyTrainerClass;
    float spawnX = 24.0f, spawnY = 27.0f, r[3];
    if (cls >= 0 && cls < GEN5_TRAINER_THROW_DATA_COUNT) {
        spawnX = (float)sGen5TrainerThrowData[cls].ballSpawnX;
        spawnY = (float)sGen5TrainerThrowData[cls].ballSpawnY;
    }
    CamRight(r);
    out[0] = kTrainerEnemyPos[0] + r[0] * (spawnX - 40.0f) * OPP_TRAINER_UNITS_PER_PX;
    out[1] = kTrainerEnemyPos[1] + (80.0f - spawnY) * OPP_TRAINER_UNITS_PER_PX;
    out[2] = kTrainerEnemyPos[2] + r[2] * (spawnX - 40.0f) * OPP_TRAINER_UNITS_PER_PX;
}

// Advance one send-out and write its ball / battler / burst into the frame
static void StepSendOut(int battler, Gen5SendOut *so, SIM_Battle3DFrame *frame)
{
    SIM_Battle3DBattler *b = &frame->battlers[battler];
    const BOOL isPlayer = IsPlayerBattler(battler);
    float base[3], open[3];
    float t;

    BattlerBase(battler, base);
    OpenPoint(battler, open);

    if (so->held) {
        b->alpha = 0.0f;
        return;
    }

    if (so->waitApproach) {
        if (sG5.approach == GEN5_APPROACH_DONE && sG5.approachT >= APPROACH_DONE + APPROACH_HOLD_WILD) {
            so->waitApproach = FALSE;
        } else {
            b->alpha = 0.0f;
            return;
        }
    }

    if (!so->started) {
        so->started = TRUE;
        TimingLog(isPlayer ? "player_throw_start" : "opp_throw_start", battler);
    } else {
        so->t += sG5.dt;
    }
    t = so->t;

    // The ball
    if (t >= so->release && t < so->open && so->fromTrainer) {
        SIM_Battle3DActor *ball = &frame->actors[BallActorSlot(battler)];
        BOOL show = TRUE;
        float p[3];

        if (isPlayer && !sG5.isDoubles) {
            // Over the trainer's head, a short arc to the open point above the mat, then it hangs
            const float u = Ramp(t, so->release + PLAYER_BALL_SHOW, so->release + PLAYER_BALL_ARC);
            const float w0 = (1.0f - u) * (1.0f - u), w1 = 2.0f * u * (1.0f - u), w2 = u * u;
            int k;
            show = (t >= so->release + PLAYER_BALL_SHOW) ? TRUE : FALSE;
            for (k = 0; k < 3; ++k) {
                p[k] = w0 * kPlayerBallP0[k] + w1 * kPlayerBallP1[k] + w2 * open[k];
            }
        } else if (isPlayer) {
            float from[3] = { base[0] - 1.5f, 2.0f, base[2] + 4.0f };
            const float u = Ramp(t, so->release, so->release + PLAYER_BALL_ARC);
            Vec3Lerp(p, from, open, BrakeEase(u));
            p[1] += sinf(u * PI_F) * 1.5f;
        } else {
            // Pops in over the trainer's cap, drifts to the open point and hangs there
            float from[3];
            OppBallSpawnPoint(from);
            Vec3Lerp(p, from, open, BrakeEase(Ramp(t, so->release, so->release + OPP_BALL_RISE)));
        }
        if (show) {
            ball->visible = 1;
            ball->kind = SIM_BATTLE3D_ACTOR_POKEBALL;
            ball->worldX = p[0];
            ball->worldY = p[1];
            ball->worldZ = p[2];
            ball->scale = BALL_SCREEN_SCALE;
            ball->alpha = 1.0f;
            ball->ballType = so->ballType;
            // Platinum's ball-throw spin with its per-ball timings (ui/balls/index.json)
            ball->frameIndex = BallSpinFrame(so->ballType, t - so->release);
        }
    }

    if (t < so->open) {
        b->alpha = 0.0f;
        return;
    }

    if (!so->opened) {
        so->opened = TRUE;
        TimingLog(isPlayer ? "player_ball_open" : "opp_ball_open", battler);
    }

    {
        const float tb = t - so->open;

        // Burst: puff, ray streaks white -> gold, glow core, drifting orbs (constant screen size)
        if (tb < BURST_DUR) {
            SIM_Battle3DBurst *bu = &frame->burst;
            bu->active = 1;
            bu->style = 1;
            bu->seed = battler * 7 + 3;
            bu->worldX = open[0];
            bu->worldY = open[1];
            bu->worldZ = open[2];
            bu->radius = isPlayer ? PLAYER_BURST_SCREEN_RADIUS : OPP_BURST_SCREEN_RADIUS;
            bu->progress = Clamp01(tb / BURST_DUR);
            bu->puffProgress = Clamp01(tb / PUFF_END);
            bu->rayProgress = Ramp(tb, RAY_START, RAY_END);
            bu->orbProgress = Ramp(tb, ORB_START, ORB_END);
            bu->glowAmount = (tb < 0.08f) ? tb / 0.08f : (1.0f - Ramp(tb, 0.30f, BURST_DUR - 0.02f));
            bu->color[0] = 1.0f;
            bu->color[1] = 1.0f;
            bu->color[2] = 1.0f;
            bu->colorEnd[0] = 1.0f;
            bu->colorEnd[1] = 0.82f;
            bu->colorEnd[2] = 0.35f;
        }

        // Materialize: full size, white with a gold halo, in mid-air; colour; drop to the mat
        if (tb < MAT_APPEAR) {
            b->alpha = 0.0f;
            return;
        }

        {
            const float centre = isPlayer ? PLAYER_MON_CENTER_ABOVE_FEET * sG5.scaleMul[0] : OPP_MON_CENTER_ABOVE_FEET * sG5.scaleMul[1];
            // b->worldY already holds the hover height: the drop lands there
            const float elev = ElevationWorld(battler, isPlayer, b->modelScale);
            const float lift = (open[1] - centre - base[1] - elev) > 0.0f ? (open[1] - centre - base[1] - elev) : 0.0f;
            const float dropShift = isPlayer ? PLAYER_MAT_SHIFT : OPP_MAT_SHIFT;
            float y;
            if (tb < MAT_DROP_START + dropShift) {
                y = lift;
            } else if (tb < MAT_DROP_END + dropShift) {
                float u = Ramp(tb, MAT_DROP_START + dropShift, MAT_DROP_END + dropShift);
                y = lift * (1.0f - u * u);
            } else if (tb < MAT_SETTLE_END + dropShift) {
                float u = Ramp(tb, MAT_DROP_END + dropShift, MAT_SETTLE_END + dropShift);
                y = 0.10f * sinf(u * PI_F);
            } else {
                y = 0.0f;
            }
            b->worldY += y;
            b->whiteAmount = 1.0f - Ramp(tb, MAT_WHITE_HOLD, MAT_WHITE_END);
            b->haloAmount = 1.0f - Ramp(tb, MAT_WHITE_HOLD, MAT_HALO_END);
            b->alpha = 1.0f;
        }

        if (tb >= MAT_DROP_END + (isPlayer ? PLAYER_MAT_SHIFT : OPP_MAT_SHIFT)) {
            if (!so->landed) {
                so->landed = TRUE;
                so->sinceLanded = 0.0f;
                TimingLog(isPlayer ? "player_landed" : "opp_landed", battler);
            } else {
                so->sinceLanded += sG5.dt;
            }
        }
    }

    if (!so->landed) {
        return;
    }

    if (isPlayer) {
        if (!sG5.settleStarted && so->sinceLanded >= SETTLE_DELAY) {
            sG5.settleStarted = TRUE;
            // G15: a swoop from the wide shot home, no shake. Black 2's CameraMove brakes into the
            // pose (recall_camera_default.s: 20 frames, 18 of them braking): fast start, soft landing
            CamMoveToEase(HomePos(), HomeTgt(), SETTLE_DUR, GEN5_EASE_BRAKE);
            TimingLog("settle_start", battler);
        }
        if (!so->done && so->sinceLanded >= SETTLE_DELAY + SETTLE_DUR) {
            so->done = TRUE;
            TimingLog("player_sendout_done", battler);
        }
    } else {
        const BOOL drivesApproach = (sG5.isTrainerBattle && so->scripted && !sG5.isDoubles) ? TRUE : FALSE;
        // Trainer singles: the camera pans to the player right after the enemy HUD is in
        if (drivesApproach && so->sinceLanded >= APPROACH_DELAY) {
            StartApproach();
        }
        if (!so->done) {
            if (drivesApproach) {
                so->done = (sG5.approach == GEN5_APPROACH_DONE) ? TRUE : FALSE;
            } else {
                so->done = (so->sinceLanded >= OPP_DONE_DELAY) ? TRUE : FALSE;
            }
            if (so->done) {
                TimingLog("opp_sendout_done", battler);
            }
        }
    }
}

// The opponent trainer (silhouette, encounter animation, idle send-out pose, fade in place) and
// the player trainer (slides in during the approach, holds, full back throw, fades in place)
static void StepTrainerActors(SIM_Battle3DFrame *frame)
{
    int i;
    const Gen5SendOut *oppSo = NULL;
    const Gen5SendOut *oppFallbackSo = NULL;
    const Gen5SendOut *plSo = NULL;
    const Gen5SendOut *plFallbackSo = NULL;

    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        const Gen5SendOut *so = &sG5.sendOut[i];
        if (!so->active) {
            continue;
        }
        if (IsPlayerBattler(i)) {
            if (so->fromTrainer && so->scripted && plSo == NULL) {
                plSo = so;
            } else if (so->started && plFallbackSo == NULL) {
                plFallbackSo = so;
            }
        } else {
            if (so->fromTrainer && so->scripted && oppSo == NULL) {
                oppSo = so;
            } else if (so->started && oppFallbackSo == NULL) {
                oppFallbackSo = so;
            }
        }
    }

    // Opponent trainer
    if (sG5.isTrainerBattle && !sG5.oppTrainerGone && (sG5.revealActive || sG5.revealT > 0.0f)) {
        SIM_Battle3DActor *tr = &frame->actors[2];
        const Gen5IntroSchedule *intro = IntroSchedule(sG5.enemyTrainerClass);
        const Gen5SendOut *fadeSo = (oppSo != NULL && oppSo->started) ? oppSo : oppFallbackSo;
        tr->visible = 1;
        tr->kind = SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER;
        tr->trainerClass = sG5.enemyTrainerClass;
        tr->worldX = kTrainerEnemyPos[0];
        tr->worldY = kTrainerEnemyPos[1];
        tr->worldZ = kTrainerEnemyPos[2];
        tr->scale = OPP_TRAINER_SCALE;
        tr->alpha = 1.0f;
        tr->frameIndex = 0;
        tr->strip = 0;
        if (sG5.revealT < SILHOUETTE_COLOR_AT) {
            tr->silhouetteAmount = 1.0f - Ramp(sG5.revealT, SILHOUETTE_BLACK_END, SILHOUETTE_COLOR_AT);
        }
        // Encounter animation: once, as the colour returns (GIF 165-201), then its last frame holds
        if (sG5.oppIntroT < 0.0f) {
            if (sG5.revealT >= OPP_INTRO_AT) {
                sG5.oppIntroT = 0.0f;
                TimingLog("opp_intro_start", 1);
            }
        } else {
            sG5.oppIntroT += sG5.dt;
        }
        if (intro != NULL) {
            tr->strip = 1;
            tr->frameIndex = TickFrameAt(intro->durations, intro->numFrames, sG5.oppIntroT, FALSE);
        }
        if (fadeSo != NULL) {
            const float fadeStart = (fadeSo == oppSo) ? OPP_TRAINER_FADE_AT : 0.0f;
            float fade = Ramp(fadeSo->t, fadeStart, fadeStart + OPP_TRAINER_FADE_DUR);
            // The send-out pose (front_throw_NNN.png: the idle frame today)
            if (fadeSo == oppSo && FrontThrowStripExists(sG5.enemyTrainerClass)) {
                const Gen5ThrowSchedule *s = FrontThrowSchedule(sG5.enemyTrainerClass);
                tr->strip = 2;
                tr->frameIndex = TickFrameAt(s->durations, s->numFrames, fadeSo->t, FALSE);
            }
            // Fades out in place as a whitish ghost, no slide
            tr->alpha = 1.0f - fade;
            tr->whiteAmount = (fade > 0.0f) ? 0.5f * Clamp01(fade * 3.0f) : 0.0f;
            if (fade >= 1.0f) {
                sG5.oppTrainerGone = TRUE;
                tr->visible = 0;
            }
        } else if (sG5.enemySendOutDone) {
            sG5.oppTrainerGone = TRUE;
            tr->visible = 0;
        }
    }

    // Player trainer
    if (!sG5.playerTrainerGone && !sG5.isDoubles && sG5.approach != GEN5_APPROACH_NONE) {
        SIM_Battle3DActor *pl = &frame->actors[0];
        float slide = BrakeEase(Ramp(sG5.approachT, APPROACH_TRAINER_IN, APPROACH_TRAINER_IN + APPROACH_TRAINER_DUR));
        pl->visible = 1;
        pl->kind = (sG5.playerGender == 1) ? SIM_BATTLE3D_ACTOR_TRAINER_DAWN : SIM_BATTLE3D_ACTOR_TRAINER_LUCAS;
        pl->worldX = PLAYER_TRAINER_OFF_X + (PLAYER_TRAINER_X - PLAYER_TRAINER_OFF_X) * slide;
        pl->worldY = PLAYER_TRAINER_Y;
        pl->worldZ = 0.0f;
        pl->scale = PLAYER_TRAINER_SCALE;
        pl->alpha = 1.0f;
        pl->frameIndex = 0;
        pl->strip = 2;
        if (plSo != NULL && plSo->started && !plSo->waitApproach) {
            const float fadeStart = plSo->release + PLAYER_TRAINER_FADE_AT;
            float fade = Ramp(plSo->t, fadeStart, fadeStart + PLAYER_TRAINER_FADE_DUR);
            // Platinum's 9-step back throw (the renderer maps it onto the legacy 5-frame strip
            // when back_throw_player_*.png is missing)
            pl->frameIndex = TickFrameAt(sGen5BackThrowFrameTicks, GEN5_BACK_THROW_FRAME_COUNT, plSo->t, FALSE);
            // G14: fade out in place while the ball flies, no slide-out
            pl->alpha = 1.0f - fade;
            pl->whiteAmount = (fade > 0.0f) ? 0.5f * Clamp01(fade * 3.0f) : 0.0f;
            if (fade >= 1.0f) {
                sG5.playerTrainerGone = TRUE;
                pl->visible = 0;
            }
        }
    } else if (!sG5.playerTrainerGone && sG5.isDoubles) {
        // Doubles & escort (2v2 / 1v2) send-out: render the player trainer back sprite at the
        // left near-pad offset, play the back throw as the player's mon materializes, and fade
        // out cleanly. Note: partner back strips (e.g. trainers/back_throw_cheryl.png) exist in
        // gen5_assets/trainers/throw_schedule.json, but SIM_Battle3DActorKind / fx_battle_gen5.cpp
        // currently only expose TRAINER_DAWN and TRAINER_LUCAS for foreground back-throw actors.
        if (sG5.playerThrowDone) {
            sG5.playerTrainerGone = TRUE;
        } else if ((sG5.phase == GEN5_PHASE_INTRO && sG5.enemySendOutDone) || plFallbackSo != NULL) {
            SIM_Battle3DActor *pl = &frame->actors[0];
            float slide;
            sG5.doublesPlayerInT += sG5.dt;
            slide = BrakeEase(Ramp(sG5.doublesPlayerInT, 0.0f, APPROACH_TRAINER_DUR));
            pl->visible = 1;
            pl->kind = (sG5.playerGender == 1) ? SIM_BATTLE3D_ACTOR_TRAINER_DAWN : SIM_BATTLE3D_ACTOR_TRAINER_LUCAS;
            pl->worldX = PLAYER_TRAINER_OFF_X + (PLAYER_TRAINER_DOUBLES_X - PLAYER_TRAINER_OFF_X) * slide;
            pl->worldY = PLAYER_TRAINER_Y;
            pl->worldZ = 0.0f;
            pl->scale = PLAYER_TRAINER_DOUBLES_SCALE;
            pl->alpha = 1.0f;
            pl->frameIndex = 0;
            pl->strip = 2;
            if (plFallbackSo != NULL) {
                float fade;
                if (sG5.doublesPlayerThrowT < 0.0f) {
                    sG5.doublesPlayerThrowT = 0.0f;
                } else {
                    sG5.doublesPlayerThrowT += sG5.dt;
                }
                fade = Ramp(sG5.doublesPlayerThrowT, PLAYER_TRAINER_DOUBLES_FADE_AT,
                    PLAYER_TRAINER_DOUBLES_FADE_AT + PLAYER_TRAINER_FADE_DUR);
                pl->frameIndex = TickFrameAt(sGen5BackThrowFrameTicks, GEN5_BACK_THROW_FRAME_COUNT,
                    sG5.doublesPlayerThrowT, FALSE);
                pl->alpha = 1.0f - fade;
                pl->whiteAmount = (fade > 0.0f) ? 0.5f * Clamp01(fade * 3.0f) : 0.0f;
                if (fade >= 1.0f) {
                    sG5.playerTrainerGone = TRUE;
                    pl->visible = 0;
                }
            }
        }
    }
}

static void StepSceneReveal(SIM_Battle3DFrame *frame)
{
    float t;

    if (!sG5.revealActive) {
        return;
    }
    sG5.revealT += sG5.dt;
    t = sG5.revealT;

    frame->screenWhite = 1.0f - SmoothStep(t / REVEAL_WHITE_DUR);
    if (sG5.isTrainerBattle) {
        frame->camRollDeg = REVEAL_ROLL_DEG * (1.0f - SmoothStep((t - REVEAL_SWOOP_DELAY) / REVEAL_SWOOP_DUR));
        if (!sG5.revealSwoop && t >= REVEAL_SWOOP_DELAY) {
            sG5.revealSwoop = TRUE;
            CamMoveToEase(kCamTrainerCloseupPos, kCamTrainerCloseupTgt, REVEAL_SWOOP_DUR, GEN5_EASE_SMOOTH);
        }
        if (!sG5.revealPullback && t >= REVEAL_PULLBACK_AT) {
            sG5.revealPullback = TRUE;
            CamMoveToEase(HomePos(), HomeTgt(), REVEAL_PULLBACK_DUR, GEN5_EASE_BRAKE);
            TimingLog("reveal_pullback", 1);
        }
    }
    if (t >= SILHOUETTE_COLOR_AT && t >= REVEAL_WHITE_DUR) {
        sG5.revealActive = FALSE;
        frame->screenWhite = 0.0f;
        frame->camRollDeg = 0.0f;
        if (!sG5.revealPullback && sG5.isTrainerBattle) {
            sG5.revealPullback = TRUE;
            CamSetImmediate(HomePos(), HomeTgt());
        }
        TimingLog("reveal_done", 1);
    }
}

static void StartReveal(void)
{
    sG5.revealActive = TRUE;
    sG5.revealT = 0.0f;
    sG5.oppIntroT = -1.0f;
    sG5.revealPullback = FALSE;
    if (sG5.isTrainerBattle) {
        sG5.phase = GEN5_PHASE_TRAINER_APPEAR;
        CamSetImmediate(kCamRevealStartPos, kCamRevealStartTgt);
        sG5.revealSwoop = FALSE;
    }
    sG5.phaseTime = 0.0f;
    TimingLog("reveal_start", 1);
}

// ---- Legacy 2D move effects on the Gen 5 billboards ----
//
// The Platinum move animations (SPL particles) are placed in DS screen space around the legacy
// battlers: their emitters start at the particle battler positions (battle_anim_util.c,
// LEGACY_PARTICLE_* below), drawn over the legacy 80x80 sprites at BATTLER_POS + the species y
// offset. Their clip space is x = px / 128 - 1, y = 1 - py / 96, the same NDC the Gen 5 scene
// uses (both draw into the DS-shaped Scene3D target that the wide layout stretches to the
// display). Each frame this builds a per-axis map, NDC' = s * NDC + t, that takes each
// battler's particle position to the same point of the sprite on its Gen 5 billboard, as
// projected this frame (same eye, target, fov with the resting zoom, and aspect as the
// renderer). With both battlers in view it is the exact fit through both; on the move close-up
// it is a similarity about the target at the target's own billboard scale.
// battle_stage_camera.c applies it to the particle projection every frame, so the effects
// follow the camera through its eases. The OAM copies of battlers get the matching map
// (BattleGen5Cam_GetCopyMap, BattleStage_DrawAnimSpriteManager).

// fx_battle_gen5.cpp Mat4LookAtRH + Mat4PerspectiveRH_ZO_DepthRemap (no roll)
static void ProjectorSetup(Gen5Projector *p, const float eye[3], const float tgt[3], float fovDeg, float aspect, float shiftX,
    float xScale)
{
    float f[3] = { tgt[0] - eye[0], tgt[1] - eye[1], tgt[2] - eye[2] };
    float fl = sqrtf(f[0] * f[0] + f[1] * f[1] + f[2] * f[2]);
    float rx, rz, rl, ul, t;

    if (fl < 1e-5f) {
        f[0] = 0.0f;
        f[1] = 0.0f;
        f[2] = -1.0f;
        fl = 1.0f;
    }
    f[0] /= fl;
    f[1] /= fl;
    f[2] /= fl;
    rx = -f[2];
    rz = f[0];
    rl = sqrtf(rx * rx + rz * rz);
    if (rl < 1e-5f) {
        rx = 1.0f;
        rz = 0.0f;
        rl = 1.0f;
    }
    rx /= rl;
    rz /= rl;

    Vec3Copy(p->eye, eye);
    Vec3Copy(p->fwd, f);
    p->right[0] = rx;
    p->right[1] = 0.0f;
    p->right[2] = rz;
    p->up[0] = -rz * f[1];
    p->up[1] = rz * f[0] - rx * f[2];
    p->up[2] = rx * f[1];

    p->bbUp[0] = p->up[0] * 0.15f;
    p->bbUp[1] = 0.85f + p->up[1] * 0.15f;
    p->bbUp[2] = p->up[2] * 0.15f;
    ul = sqrtf(p->bbUp[0] * p->bbUp[0] + p->bbUp[1] * p->bbUp[1] + p->bbUp[2] * p->bbUp[2]);
    if (ul > 1e-4f) {
        p->bbUp[0] /= ul;
        p->bbUp[1] /= ul;
        p->bbUp[2] /= ul;
    }

    t = tanf(fovDeg * 0.5f * (PI_F / 180.0f));
    p->fy = 1.0f / t;
    p->xScale = (xScale > 0.5f && xScale < 1.5f) ? xScale : 1.0f;
    p->fx = p->fy / (aspect > 0.25f ? aspect : 0.25f) * p->xScale;
    p->shiftX = shiftX;
    p->tanHalf = t;
}

static BOOL ProjectorPoint(const Gen5Projector *p, const float w[3], float *nx, float *ny, float *depth)
{
    float d[3] = { w[0] - p->eye[0], w[1] - p->eye[1], w[2] - p->eye[2] };
    float vx = d[0] * p->right[0] + d[1] * p->right[1] + d[2] * p->right[2];
    float vy = d[0] * p->up[0] + d[1] * p->up[1] + d[2] * p->up[2];
    float vz = d[0] * p->fwd[0] + d[1] * p->fwd[1] + d[2] * p->fwd[2];

    if (vz < 1.0f) { // the near plane
        return FALSE;
    }
    *nx = vx * p->fx / vz + p->shiftX;
    *ny = vy * p->fy / vz;
    *depth = vz;
    return TRUE;
}

// The particles' battler positions (battle_anim_util.c, WORLD_POS_TYPE_NORMAL, orthographic) in
// legacy screen pixels: the particle camera is 4 units from the plane with a 45 degree half
// fov, so 24 pixels per unit about the screen centre (128, 96)
#define LEGACY_PARTICLE_PLAYER_X (128.0f - 2.5f * 24.0f)
#define LEGACY_PARTICLE_PLAYER_Y (96.0f + 1.5625f * 24.0f)
#define LEGACY_PARTICLE_ENEMY_X (128.0f + 2.5f * 24.0f)
#define LEGACY_PARTICLE_ENEMY_Y (96.0f - 0.75f * 24.0f)
#define LEGACY_PLAYER_NDC_X (LEGACY_PARTICLE_PLAYER_X / 128.0f - 1.0f)
#define LEGACY_PLAYER_NDC_Y (1.0f - LEGACY_PARTICLE_PLAYER_Y / 96.0f)
#define LEGACY_ENEMY_NDC_X (LEGACY_PARTICLE_ENEMY_X / 128.0f - 1.0f)
#define LEGACY_ENEMY_NDC_Y (1.0f - LEGACY_PARTICLE_ENEMY_Y / 96.0f)
// Perspective projection of WORLD_POS_TYPE_NORMAL through ParticleSystem's default camera
// (eye=(0,0,4), target=(0,0,0), halfFov=45 deg, aspect=4/3):
//   player (-2.3477, -1.334, +0.0156), d=3.9844 -> NDC (-0.44192, -0.33481)
//   enemy  (+2.6992, +1.0742, -1.2812), d=5.2812 -> NDC (+0.38332, +0.20340)
#define LEGACY_PLAYER_PERSP_NDC_X (-0.44192f)
#define LEGACY_PLAYER_PERSP_NDC_Y (-0.33481f)
#define LEGACY_ENEMY_PERSP_NDC_X  (0.38332f)
#define LEGACY_ENEMY_PERSP_NDC_Y  (0.20340f)

// The world point of a battler's sprite under the texel (col, row) of its 128x96 stream canvas,
// as fx_battle_gen5.cpp draws it. As Black 2's MCSS (UpdateMcss): in the image plane, its origin
// texel on its position, flat (flatPx DS pixels per texel at the position's depth) or depth
// (texelWorld per texel). Else the legacy billboard (feet on the pad at footRow, quadH tall,
// cylindrical up). quadH (96 texels' height in world units) and spriteScale are returned for the
// copy and offset scales; texelX is a texel's width in world units.
static void BillboardCanvasPointX(const Gen5Projector *p, int battler, BOOL isPlayer, float modelScale, const Gen5SpriteRef *ref,
    float col, float row, float out[3], float *outQuadH, float *outSpriteScale, float *outTexelX)
{
    const int slot = (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) ? battler : (isPlayer ? 0 : 1);
    const Gen5Mcss *mc = &sG5.mcss[slot];
    float pad[3];
    float footRow = 84.0f, spriteScale = isPlayer ? 1.75f : 1.0f;
    float sc, quadH, footDrop, above, side;

    if (ref != NULL && ref->valid) {
        footRow = ref->footRow;
        spriteScale = ref->spriteScale;
    }

    if (mc->valid) {
        float tw = mc->texelWorld, tx;
        float aU = mc->anchored ? mc->anchorU : 64.0f;
        float aV = mc->anchored ? mc->anchorV : footRow;
        if (mc->flat) {
            const float d[3] = { mc->pos[0] - p->eye[0], mc->pos[1] - p->eye[1], mc->pos[2] - p->eye[2] };
            float depth = d[0] * p->fwd[0] + d[1] * p->fwd[1] + d[2] * p->fwd[2];
            depth = depth > 1.0f ? depth : 1.0f;
            tw = mc->px * 2.0f * depth * p->tanHalf / 192.0f;
            tx = tw / p->xScale;
        } else {
            tx = tw;
        }
        for (int k = 0; k < 3; ++k) {
            out[k] = mc->pos[k] + p->right[k] * (col - aU) * tx + p->up[k] * (aV - row) * tw;
        }
        if (outQuadH != NULL) {
            *outQuadH = tw * 96.0f;
        }
        if (outSpriteScale != NULL) {
            *outSpriteScale = spriteScale;
        }
        if (outTexelX != NULL) {
            *outTexelX = tx;
        }
        return;
    }

    BattlerBase(slot, pad);
    sc = modelScale * (isPlayer ? 1.06f : 0.94f);
    quadH = 4.45f * sc * (spriteScale < 0.75f ? 0.75f : (spriteScale > 1.25f ? 1.25f : spriteScale));
    footDrop = (1.0f - footRow / 96.0f) * quadH;
    above = quadH * (1.0f - row / 96.0f);
    side = (col - 64.0f) * quadH / 96.0f; // quadW / 128 per canvas column

    out[0] = pad[0] + p->bbUp[0] * above + p->right[0] * side;
    out[1] = pad[1] - footDrop + p->bbUp[1] * above + p->right[1] * side;
    // A hovering player mon is drawn raised (Platinum's back sprites carry no 2D altitude, so the
    // legacy positions don't include it); the foe's legacy positions already include its height
    if (isPlayer) {
        out[1] += BattleGen5Cam_GetElevation(slot);
    }
    out[2] = pad[2] + p->bbUp[2] * above + p->right[2] * side;

    if (outQuadH != NULL) {
        *outQuadH = quadH;
    }
    if (outSpriteScale != NULL) {
        *outSpriteScale = spriteScale;
    }
    if (outTexelX != NULL) {
        *outTexelX = quadH / 96.0f;
    }
}

static void BillboardCanvasPoint(const Gen5Projector *p, int battler, BOOL isPlayer, float modelScale, const Gen5SpriteRef *ref,
    float col, float row, float out[3], float *outQuadH, float *outSpriteScale)
{
    BillboardCanvasPointX(p, battler, isPlayer, modelScale, ref, col, row, out, outQuadH, outSpriteScale, NULL);
}

// The same under the point (frameX, frameY) of its legacy 80x80 frame. The stream canvas holds
// the classic frame drawn at the member's scale about the feet: frame (40, 80) is canvas
// (MON_STREAM_ANCHOR_U, MON_STREAM_GROUND_V), a frame pixel 1 / spriteScale texels.
static void BillboardPoint(const Gen5Projector *p, int battler, BOOL isPlayer, float modelScale, const Gen5SpriteRef *ref,
    float frameX, float frameY, float out[3], float *outQuadH, float *outSpriteScale)
{
    float spriteScale = (ref != NULL && ref->valid) ? ref->spriteScale : (isPlayer ? 1.75f : 1.0f);
    float col = (float)MON_STREAM_ANCHOR_U + (frameX - 40.0f) / spriteScale;
    float row = (float)MON_STREAM_GROUND_V + (frameY - 80.0f) / spriteScale;

    BillboardCanvasPoint(p, battler, isPlayer, modelScale, ref, col, row, out, outQuadH, outSpriteScale);
}

// The billboard point of a battler's visual torso center (matching UpdateCopyMap) so particle
// effects authored at WORLD_POS_TYPE_NORMAL land on the Gen 5 sprite's body rather than its feet.
static void LegacyRefPoint(const Gen5Projector *p, int battler, BOOL isPlayer, float modelScale, const Gen5SpriteRef *ref, float out[3])
{
    const Gen5CopyFrame *cf = (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) ? &sG5.copyFrame[battler] : NULL;

    if (cf != NULL && cf->valid) {
        BillboardCanvasPoint(p, battler, isPlayer, modelScale, ref, cf->centreU, cf->centreV, out, NULL, NULL);
    } else {
        float spriteScale0 = (ref != NULL && ref->valid) ? ref->spriteScale : (isPlayer ? 1.75f : 1.0f);
        BillboardCanvasPoint(p, battler, isPlayer, modelScale, ref, (float)MON_STREAM_ANCHOR_U,
            (float)MON_STREAM_GROUND_V - 40.0f / spriteScale0, out, NULL, NULL);
    }
}

// The least view depth of a battler for the two-battler fit at the current camera
#define REMAP_MIN_FIT_DEPTH 4.0f

// A battle animation's OAM copy of a battler onto the battler's billboard. The copy is 80x80
// pixels of the Gen 5 stream: the region BattleStage_GetStreamCopyTiles cut around the pose
// (copyFrame: its centre texel and texels per copy pixel), or else the legacy frame at the
// stream's scale (BattleStage_GetStreamFrameTiles). The copy's centre goes to the billboard
// point of its centre texel, drawn at the billboard's size; it moves by the billboard's size of
// a legacy pixel per legacy pixel the animation moves it.
static void UpdateCopyMap(const Gen5Projector *p, int battler, BOOL isPlayer, float modelScale, float width2D)
{
    BattleGen5CopyMap *map = &sG5.copyMap[battler];
    const Gen5SpriteRef *ref = &sG5.spriteRef[battler];
    const Gen5CopyFrame *cf = &sG5.copyFrame[battler];
    float quadH, spriteScale, texelX, w[3], nx, ny, depth, qx, qy, step;

    map->valid = FALSE;

    if (cf->valid) {
        BillboardCanvasPointX(p, battler, isPlayer, modelScale, ref, cf->centreU, cf->centreV, w, &quadH, &spriteScale, &texelX);
        step = cf->step;
    } else {
        float spriteScale0 = (ref != NULL && ref->valid) ? ref->spriteScale : (isPlayer ? 1.75f : 1.0f);
        BillboardCanvasPointX(p, battler, isPlayer, modelScale, ref, (float)MON_STREAM_ANCHOR_U, (float)MON_STREAM_GROUND_V - 40.0f / spriteScale0,
            w, &quadH, &spriteScale, &texelX);
        step = 1.0f / spriteScale;
    }

    if (!ProjectorPoint(p, w, &nx, &ny, &depth)) {
        // Battler is behind the near plane (e.g. near player slot during a doubles foe
        // move close-up): park any temporary OAM copy off-screen so it never falls back
        // to its legacy 2D DS position on screen.
        if (sG5.isDoubles) {
            map->x = -256.0f;
            map->y = -256.0f;
            map->scaleX = 0.05f;
            map->scaleY = 0.05f;
            map->moveX = 0.0f;
            map->moveY = 0.0f;
            map->valid = TRUE;
        }
        return;
    }

    // 2D pixels per canvas texel (quadH / 96 world units tall, texelX wide)
    qy = quadH * p->fy / depth;
    qx = texelX * p->fx / depth * (width2D * 0.5f);

    map->x = (nx + 1.0f) * 0.5f * width2D;
    map->y = (1.0f - ny) * 0.5f * 192.0f;
    map->scaleX = qx * step;
    map->scaleY = qy * step;
    map->moveX = qx / spriteScale;
    map->moveY = qy / spriteScale;
    map->valid = (map->scaleX > 0.05f && map->scaleX < 8.0f && map->scaleY > 0.05f && map->scaleY < 8.0f) ? TRUE : FALSE;
    if (!map->valid && sG5.isDoubles) {
        map->x = -256.0f;
        map->y = -256.0f;
        map->scaleX = 0.05f;
        map->scaleY = 0.05f;
        map->moveX = 0.0f;
        map->moveY = 0.0f;
        map->valid = TRUE;
    }
}

// The 2D similarity (uniform scale, rotation, translation) through two point pairs, from legacy
// NDC to this frame's NDC. It is fitted in square pixels: legacy DS pixels (NDC * (128, 96)) to
// display units (NDC * (aspect, 1)), so an effect keeps its shape on the wide display.
static void SimilarityFit(float aspect, const float l0[2], const float l1[2], const float v0[2], const float v1[2], float out[6])
{
    float u0x = l0[0] * 128.0f, u0y = l0[1] * 96.0f;
    float u1x = l1[0] * 128.0f, u1y = l1[1] * 96.0f;
    float w0x = v0[0] * aspect, w0y = v0[1];
    float w1x = v1[0] * aspect, w1y = v1[1];
    float dux = u1x - u0x, duy = u1y - u0y;
    float dwx = w1x - w0x, dwy = w1y - w0y;
    float den = dux * dux + duy * duy;
    float cr, ci, dx, dy;

    if (den < 1e-6f) {
        den = 1e-6f;
    }
    // c = dw / du (complex), d = w0 - c u0
    cr = (dwx * dux + dwy * duy) / den;
    ci = (dwy * dux - dwx * duy) / den;
    dx = w0x - (cr * u0x - ci * u0y);
    dy = w0y - (ci * u0x + cr * u0y);

    out[0] = cr * 128.0f / aspect;
    out[1] = -ci * 96.0f / aspect;
    out[2] = dx / aspect;
    out[3] = ci * 128.0f;
    out[4] = cr * 96.0f;
    out[5] = dy;
}

static void UpdateLegacyRemap(const SIM_Battle3DFrame *frame)
{
    Gen5Projector now;
    float refP[3], refE[3];
    float pX, pY, pD, eX, eY, eD;
    float m[6], mp[6], ms[6];
    float scaleP = SINGLE_PLAYER_MON_SCALE * sG5.scaleMul[0];
    float scaleE = SINGLE_ENEMY_MON_SCALE * sG5.scaleMul[1];
    float aspect = (frame->camAspect > 0.25f) ? frame->camAspect : 0.25f;
    float width2D = BattleHud_IsWidePixelMode() ? 342.0f : 256.0f;
    BOOL okP, okE;
    BOOL have2D = FALSE;

    sG5.remapValid = FALSE;
    sG5.sprite2DRemapValid = FALSE;
    {
        int i;
        for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
            sG5.copyMap[i].valid = FALSE;
        }
    }

    ProjectorSetup(&now, frame->camEye, frame->camTarget, frame->camFovDeg, frame->camAspect, frame->camShiftX,
        frame->camProjXScale);
    sG5.lastProj = now;
    sG5.lastWidth2D = width2D;
    sG5.lastProjValid = TRUE;
    {
        int i;
        int n = sG5.isDoubles ? SIM_BATTLE3D_MAX_BATTLERS : 2;
        for (i = 0; i < n; ++i) {
            BOOL isPlayer = frame->battlers[i].isPlayer ? TRUE : FALSE;
            float sc = sG5.isDoubles
                ? (frame->battlers[i].modelScale > 0.01f ? frame->battlers[i].modelScale : (isPlayer ? 0.96f : 1.04f))
                : (isPlayer ? scaleP : scaleE);
            sG5.lastModelScale[i] = sc;
            UpdateCopyMap(&now, i, isPlayer, sc, width2D);
        }
    }

    // Doubles keep legacy particle/effect positions; OAM battler copies are mapped above so
    // LoadParticleResource and move-copy animations never double-ghost at legacy DS coords.
    if (sG5.isDoubles) {
        return;
    }
    LegacyRefPoint(&now, 0, TRUE, scaleP, &sG5.spriteRef[0], refP);
    LegacyRefPoint(&now, 1, FALSE, scaleE, &sG5.spriteRef[1], refE);
    okP = ProjectorPoint(&now, refP, &pX, &pY, &pD);
    okE = ProjectorPoint(&now, refE, &eX, &eY, &eD);

    if (okP && okE && pD >= REMAP_MIN_FIT_DEPTH && eD >= REMAP_MIN_FIT_DEPTH && !(sG5.moveCamOnTarget && sG5.awayFromHome)) {
        const float lP[2] = { LEGACY_PLAYER_NDC_X, LEGACY_PLAYER_NDC_Y };
        const float lE[2] = { LEGACY_ENEMY_NDC_X, LEGACY_ENEMY_NDC_Y };
        const float lPp[2] = { LEGACY_PLAYER_PERSP_NDC_X, LEGACY_PLAYER_PERSP_NDC_Y };
        const float lEp[2] = { LEGACY_ENEMY_PERSP_NDC_X, LEGACY_ENEMY_PERSP_NDC_Y };
        const float vP[2] = { pX, pY };
        const float vE[2] = { eX, eY };
        int anchor = sG5.remapAnchor;

        SimilarityFit(aspect, lP, lE, vP, vE, m);
        SimilarityFit(aspect, lPp, lEp, vP, vE, mp);

        if (anchor >= 0 && anchor < 2 && sG5.copyMap[anchor].valid) {
            const float *la = IsPlayerBattler(anchor) ? lP : lE;
            const float *lap = IsPlayerBattler(anchor) ? lPp : lEp;
            const float *va = IsPlayerBattler(anchor) ? vP : vE;
            float unit = sG5.copyMap[anchor].moveY / 96.0f; // display units per legacy pixel

            m[0] = unit * 128.0f / aspect;
            m[1] = 0.0f;
            m[2] = va[0] - m[0] * la[0];
            m[3] = 0.0f;
            m[4] = unit * 96.0f;
            m[5] = va[1] - m[4] * la[1];

            mp[0] = m[0];
            mp[1] = 0.0f;
            mp[2] = va[0] - mp[0] * lap[0];
            mp[3] = 0.0f;
            mp[4] = m[4];
            mp[5] = va[1] - mp[4] * lap[1];

            // 2D effect sprite map anchored on this battler's legacy sprite center (no rotation)
            {
                float lx = IsPlayerBattler(anchor) ? (float)BATTLER_POS_SOLO_PLAYER_X : (float)BATTLER_POS_SOLO_ENEMY_X;
                float ly = IsPlayerBattler(anchor) ? (float)BATTLER_POS_SOLO_PLAYER_Y : (float)BATTLER_POS_SOLO_ENEMY_Y;
                float sx = sG5.copyMap[anchor].moveX;
                float sy = sG5.copyMap[anchor].moveY;
                ms[0] = sx;
                ms[1] = 0.0f;
                ms[2] = sG5.copyMap[anchor].x - sx * lx;
                ms[3] = 0.0f;
                ms[4] = sy;
                ms[5] = sG5.copyMap[anchor].y - sy * ly;
                have2D = TRUE;
            }
        } else if (sG5.copyMap[0].valid && sG5.copyMap[1].valid) {
            // Two-battler 2D pixel affine (no rotation, exact at both solo sprite centers)
            float dxL = (float)(BATTLER_POS_SOLO_ENEMY_X - BATTLER_POS_SOLO_PLAYER_X);
            float dyL = (float)(BATTLER_POS_SOLO_ENEMY_Y - BATTLER_POS_SOLO_PLAYER_Y);
            float sx = (sG5.copyMap[1].x - sG5.copyMap[0].x) / dxL;
            float sy = (sG5.copyMap[1].y - sG5.copyMap[0].y) / dyL;
            ms[0] = sx;
            ms[1] = 0.0f;
            ms[2] = sG5.copyMap[0].x - sx * (float)BATTLER_POS_SOLO_PLAYER_X;
            ms[3] = 0.0f;
            ms[4] = sy;
            ms[5] = sG5.copyMap[0].y - sy * (float)BATTLER_POS_SOLO_PLAYER_Y;
            have2D = TRUE;
        }
    } else {
        BOOL onPlayer = (sG5.moveCamOnTarget && sG5.moveDefender >= 0 && IsPlayerBattler(sG5.moveDefender)) ? TRUE : FALSE;
        int tgtIdx = onPlayer ? 0 : 1;
        float fX = onPlayer ? pX : eX, fY = onPlayer ? pY : eY, fD = onPlayer ? pD : eD;
        float lX = onPlayer ? LEGACY_PLAYER_NDC_X : LEGACY_ENEMY_NDC_X;
        float lY = onPlayer ? LEGACY_PLAYER_NDC_Y : LEGACY_ENEMY_NDC_Y;
        float lXp = onPlayer ? LEGACY_PLAYER_PERSP_NDC_X : LEGACY_ENEMY_PERSP_NDC_X;
        float lYp = onPlayer ? LEGACY_PLAYER_PERSP_NDC_Y : LEGACY_ENEMY_PERSP_NDC_Y;
        float quadH, spriteScale, unit, w[3];

        if (onPlayer ? !okP : !okE) {
            return;
        }

        BillboardPoint(&now, tgtIdx, onPlayer, onPlayer ? scaleP : scaleE, &sG5.spriteRef[tgtIdx], 40.0f, 40.0f, w, &quadH, &spriteScale);
        unit = quadH / 96.0f / spriteScale / fD;
        m[0] = unit * now.fx * 128.0f;
        m[1] = 0.0f;
        m[3] = 0.0f;
        m[4] = unit * now.fy * 96.0f;
        m[2] = fX - m[0] * lX;
        m[5] = fY - m[4] * lY;

        mp[0] = m[0];
        mp[1] = 0.0f;
        mp[3] = 0.0f;
        mp[4] = m[4];
        mp[2] = fX - mp[0] * lXp;
        mp[5] = fY - mp[4] * lYp;

        if (sG5.copyMap[tgtIdx].valid) {
            float lx = onPlayer ? (float)BATTLER_POS_SOLO_PLAYER_X : (float)BATTLER_POS_SOLO_ENEMY_X;
            float ly = onPlayer ? (float)BATTLER_POS_SOLO_PLAYER_Y : (float)BATTLER_POS_SOLO_ENEMY_Y;
            float sx = sG5.copyMap[tgtIdx].moveX;
            float sy = sG5.copyMap[tgtIdx].moveY;
            ms[0] = sx;
            ms[1] = 0.0f;
            ms[2] = sG5.copyMap[tgtIdx].x - sx * lx;
            ms[3] = 0.0f;
            ms[4] = sy;
            ms[5] = sG5.copyMap[tgtIdx].y - sy * ly;
            have2D = TRUE;
        }
    }

    if (!(m[0] > 0.05f && m[0] < 8.0f && m[4] > 0.05f && m[4] < 8.0f && fabsf(m[1]) < 8.0f && fabsf(m[3]) < 8.0f
            && fabsf(m[2]) < 16.0f && fabsf(m[5]) < 16.0f)) {
        return;
    }

    memcpy(sG5.remap, m, sizeof(sG5.remap));
    memcpy(sG5.remapPersp, mp, sizeof(sG5.remapPersp));
    sG5.remapValid = TRUE;

    if (have2D && ms[0] > 0.05f && ms[0] < 8.0f && ms[4] > 0.05f && ms[4] < 8.0f) {
        memcpy(sG5.sprite2DRemap, ms, sizeof(sG5.sprite2DRemap));
        sG5.sprite2DRemapValid = TRUE;
    }
}

// The camera is a temporary override on the submitted frame. Neither an interrupted
// sweep nor an A/B skip can leave the ordinary move/menu camera on the reverse side.
static void ComposeMegaShot(BattleSystem *battleSys, SIM_Battle3DFrame *frame)
{
    Gen5MegaShot *shot = &sG5.mega;
    const int slot = shot->battler;
    const BOOL friendly = IsPlayerBattler(slot);
    float t = SmoothStep(shot->progress);
    float charge = SmoothStep(Ramp(shot->reveal, -133, -20));
    float pullback = SmoothStep(Ramp(shot->reveal, 2, 55));
    float pad[3], aim[3], toward[3];
    float r, yaw, turn;

    BattlerBase(slot, pad);
    for (int i = 0; i < 3; ++i) {
        toward[i] = frame->camEye[i] - frame->camTarget[i];
    }
    // Interpolate the arm in polar coordinates. A straight eye-to-eye lerp
    // would run through the near pad halfway around the player's shot.
    r = sqrtf(toward[0] * toward[0] + toward[2] * toward[2]);
    yaw = atan2f(toward[0], toward[2]);
    turn = (friendly ? -184.0f : 12.0f) - charge * 9.0f + pullback * 4.0f;
    turn = (turn * (PI_F / 180.0f) - yaw) * t;
    yaw += turn;
    r += ((17.5f - 1.6f * charge + 3.2f * pullback) - r) * t;
    // Hold the feet around row 164 as the camera pulls out for the emblem.
    aim[0] = pad[0];
    aim[1] = pad[1] + 0.164f * r;
    aim[2] = pad[2];
    Vec3Lerp(frame->camTarget, frame->camTarget, aim, t);
    if (friendly) {
        // Orbit the target around its pad too, otherwise a doubles slot
        // near the edge can leave the screen as the camera swings past.
        float dx = frame->camTarget[0] - pad[0];
        float dz = frame->camTarget[2] - pad[2];
        frame->camTarget[0] = pad[0] + cosf(turn) * dx + sinf(turn) * dz;
        frame->camTarget[2] = pad[2] - sinf(turn) * dx + cosf(turn) * dz;
    }
    frame->camEye[0] = frame->camTarget[0] + sinf(yaw) * r;
    frame->camEye[1] = frame->camTarget[1] + toward[1] + (0.155f * r - toward[1]) * t;
    frame->camEye[2] = frame->camTarget[2] + cosf(yaw) * r;
    frame->camShiftX += ((friendly ? 0.10f : 0.0f) - frame->camShiftX) * t;
    Vec3Copy(shot->target, frame->camTarget);

    // Keep the upload alive but hide the art (including the shadow) under
    // the opaque shell. A larger Mega form can extend beyond the old one.
    if (shot->reveal >= -57 && shot->reveal < 0) {
        frame->battlers[slot].alpha = 0;
    }

    // Keep an enemy's partner dimly in the edge of the shot. Fade out the
    // opposite team and any back-facing partner before crossing their plane.
    for (int i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        if (i != slot) {
            SIM_Battle3DBattler *b = &frame->battlers[i];
            if (!friendly && !b->isPlayer) {
                b->silhouetteAmount = 0.62f * t;
            } else {
                b->alpha *= 1.0f - SmoothStep(shot->progress * 2.3f);
            }
        }
    }

    shot->hasHand = FALSE;
    if (friendly && shot->progress > 0.4f) {
        static int cachedClass = -2;
        static BOOL exists;
        int cls = sG5.playerGender;
        if (slot == BATTLER_PLAYER_2 && battleSys != NULL
            && (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_2vs2)) {
            cls = BattleSystem_GetTrainer(battleSys, slot)->header.trainerType;
        }
        if (TrainerAssetExists("trainers/front_%03d.png", cls, &cachedClass, &exists)) {
            // The front actor is a depth-sorted world billboard. Lucas/Dawn
            // back actors are foreground throw overlays and cannot stand here.
            SIM_Battle3DActor *tr = &frame->actors[0];
            tr->visible = 1;
            tr->kind = SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER;
            tr->trainerClass = cls;
            tr->worldX = pad[0] + 5.0f;
            tr->worldY = pad[1];
            tr->worldZ = pad[2] + 5.6f;
            tr->scale = 0.98f;
            tr->alpha = SmoothStep(Ramp(shot->progress, 0.4f, 0.66f));
            tr->silhouetteAmount = 0.18f;
        }
    }
}

// Lock the zoom once for each front view. Recomputing it on every pose
// would scale down a raised wing or an open jaw in the middle of a cry.
static void SizeMegaSprite(int i, Gen5Mcss *mc, BOOL visible)
{
    Gen5MegaShot *shot = &sG5.mega;
    const Gen5SpriteRef *ref = &sG5.spriteRef[i];
    float *height = shot->reveal >= 0 ? &shot->megaHeight : &shot->baseHeight;
    float weight = SmoothStep(shot->progress);
    float pullback = SmoothStep(Ramp(shot->reveal, 2, 55));
    float size, px;

    if (IsPlayerBattler(i) && !BattleGen5Cam_GetMegaFront(i)) {
        return;
    }
    if (*height < 1.0f && ref->boundsValid && visible) {
        *height = (float)(ref->bottomRow - ref->topRow + 1);
    }
    size = 112.0f + 12.0f * SmoothStep(Ramp(shot->reveal, -133, -56)) - 16.0f * pullback;
    px = size / (*height > 44.0f ? *height : 44.0f);
    mc->px += (px - mc->px) * weight;
}

// Record points after UpdateMcss has placed and sized the live sprite. Keep
// the shell stationary while the sprite is hidden and its art is reloaded.
static void ProjectMegaShot(const SIM_Battle3DFrame *frame)
{
    Gen5MegaShot *shot = &sG5.mega;
    const int slot = shot->battler;
    const Gen5Projector *p = &sG5.lastProj;
    const Gen5SpriteRef *ref = &sG5.spriteRef[slot];
    const SIM_Battle3DBattler *b = &frame->battlers[slot];
    const SIM_Battle3DActor *tr = &frame->actors[0];
    float point[3], x, y, depth;

    if (b->visible && b->alpha > 0.0f && ref->boundsValid) {
        BattlerBase(slot, point);
        if (ProjectorPoint(p, point, &x, &y, &depth)) {
            shot->groundY = (int)roundf((1.0f - y) * 96.0f);
        }
        BillboardCanvasPoint(p, slot, b->isPlayer, b->modelScale, ref, 64.0f, ref->topRow, point, NULL, NULL);
        if (ProjectorPoint(p, point, &x, &y, &depth)) {
            float topY = (1.0f - y) * 96.0f;
            shot->hasAnchor = TRUE;
            shot->x = (int)roundf((1.0f + x) * 128.0f);
            shot->topY = (int)roundf(topY);
            shot->y = (int)roundf(topY + 0.5f * (ref->bottomRow - ref->topRow + 1) * b->flatPx);
        }
    }
    if (b->isPlayer && tr->visible && tr->kind == SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER) {
        // Hand in the 80x80 player front images. Partner poses use a
        // conservative wrist position close to the centre of the torso.
        float dx = tr->trainerClass == 0 ? 16.0f : tr->trainerClass == 1 ? 9.0f : 5.0f;
        float dy = tr->trainerClass == 0 ? 35.0f : 40.0f;
        float unit = 4.9f * tr->scale / 80.0f;
        const float feet[3] = { tr->worldX, tr->worldY, tr->worldZ };
        for (int k = 0; k < 3; ++k) {
            point[k] = feet[k] + unit * (p->right[k] * dx + p->bbUp[k] * dy);
        }
        if (ProjectorPoint(p, point, &x, &y, &depth)) {
            shot->hasHand = TRUE;
            shot->handX = (int)roundf((1.0f + x) * 128.0f);
            shot->handY = (int)roundf((1.0f - y) * 96.0f);
        }
    }
}

// Black 2's MultiCellSprite model for this frame (pokebw2 view_multi_cell_sprite.c,
// pml_multi_cell_sprite.c): every battler is flat (screen pixels per texel: 2 on the player's side,
// 1 on the foe's, times the scale offset) except while a move camera holds a preset pose other
// than the default (the target close-up), where Black 2 clears the flat flag: depth, 1/16 world
// unit per pixel times DEFAULT_SCALE_*. The origin texel (gen5_anchor.py) stands on the position.
static void UpdateMcss(BattleSystem *battleSys, SIM_Battle3DFrame *frame)
{
    Gen5Projector now;
    BOOL depthMode = (sG5.awayFromHome
                         && (sG5.moveCamOnTarget || (sG5.isDoubles && (sG5.phase == GEN5_PHASE_MOVE_ATTACK || sG5.homing))))
        ? TRUE
        : FALSE;
    int i;

    ProjectorSetup(&now, frame->camEye, frame->camTarget, frame->camFovDeg, frame->camAspect, frame->camShiftX,
        frame->camProjXScale);

    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        SIM_Battle3DBattler *b = &frame->battlers[i];
        Gen5Mcss *mc = &sG5.mcss[i];
        BOOL isPlayer = b->isPlayer ? TRUE : FALSE;
        // The MCSS sizes the sprite the renderer actually draws (flatPx / texelWorld replace
        // modelScale there), so the Alpha's bulk has to land here as well as on modelScale.
        // Folding it into offset keeps the flat and depth sizes, lastTexelWorld (next frame's
        // hover height), the tall-sprite sink below and every billboard point (move effects,
        // lunges) in agreement, and the origin stays on the pad, so it grows upward.
        BOOL soloPlayer = (sG5.isOneVsTwo && i == 0) ? TRUE : FALSE;
        float offset = ((sG5.isDoubles && !soloPlayer) ? 1.0f : sG5.scaleMul[isPlayer ? 0 : 1]) * AlphaScaleMul(battleSys, i);
        float scaleDepth = (sG5.isDoubles && !soloPlayer) ? kMcssScaleDouble[i & 3] : kMcssScaleSingle[isPlayer ? 0 : 1];

        mc->valid = TRUE;
        mc->flat = depthMode ? FALSE : TRUE;
        mc->px = (isPlayer ? ((sG5.isDoubles && !soloPlayer) ? 1.80f : MCSS_FLAT_PX_PLAYER) : MCSS_FLAT_PX_ENEMY) * offset;
        if (IsMegaSubject(i)) {
            mc->flat = TRUE;
            SizeMegaSprite(i, mc, b->visible);
        }
        mc->texelWorld = scaleDepth * MCSS_UNITS_PER_PIXEL * offset;
        mc->anchored = sG5AnchorV[i] > 0.0f ? TRUE : FALSE;
        mc->anchorU = sG5AnchorU[i];
        mc->anchorV = sG5AnchorV[i];
        mc->pos[0] = b->worldX;
        mc->pos[1] = b->worldY;
        mc->pos[2] = b->worldZ;
        if (mc->flat) {
            const float d[3] = { b->worldX - now.eye[0], b->worldY - now.eye[1], b->worldZ - now.eye[2] };
            float depth = d[0] * now.fwd[0] + d[1] * now.fwd[1] + d[2] * now.fwd[2];
            depth = depth > 1.0f ? depth : 1.0f;
            mc->lastTexelWorld = mc->px * 2.0f * depth * now.tanHalf / 192.0f;
            // For tall unshrunk singles sprites (e.g. 92-row Mega Barbaracle at full 2.0x or
            // hovering 90-row Mega Dragonite), keep the sprite at full size with zero shrinking
            // and simply lower its vertical anchor slightly so its head/wings never clip y < 2.
            if ((!sG5.isDoubles || soloPlayer) && sG5.spriteRef[i].boundsValid) {
                float pX, pY, pD;
                if (ProjectorPoint(&now, mc->pos, &pX, &pY, &pD) && pD > 1.0f) {
                    float footScreenY = (1.0f - pY) * 96.0f;
                    float anchorV = mc->anchored ? mc->anchorV : sG5.spriteRef[i].footRow;
                    float abovePx = (anchorV - (float)sG5.spriteRef[i].topRow) * mc->px;
                    float topScreenY = footScreenY - abovePx;
                    if (topScreenY < 2.0f) {
                        float sinkPx = 2.0f - topScreenY;
                        if (sinkPx > 28.0f) {
                            sinkPx = 28.0f;
                        }
                        {
                            float worldPerPx = 2.0f * depth * now.tanHalf / 192.0f;
                            b->worldX -= now.up[0] * sinkPx * worldPerPx;
                            b->worldY -= now.up[1] * sinkPx * worldPerPx;
                            b->worldZ -= now.up[2] * sinkPx * worldPerPx;
                            mc->pos[0] = b->worldX;
                            mc->pos[1] = b->worldY;
                            mc->pos[2] = b->worldZ;
                        }
                    }
                }
            }
            b->flatPx = mc->px;
            b->texelWorld = 0.0f;
        } else {
            mc->lastTexelWorld = mc->texelWorld;
            b->flatPx = 0.0f;
            b->texelWorld = mc->texelWorld;
        }
        b->anchorU = mc->anchored ? mc->anchorU : 0.0f;
        b->anchorV = mc->anchored ? mc->anchorV : 0.0f;
    }
}

// Legacy move-animation offsets on the billboards (Func_MoveBattler lunges, recoils, shakes,
// dodges): the legacy sprite's offset from its resting place, in legacy pixels, moves the
// billboard by as many of its own legacy pixels (a frame pixel: quadH / 96 / spriteScale world
// units) along the camera's right and the billboard's up. Singles, during move animations only.
static void ApplyLegacyOffsets(SIM_Battle3DFrame *frame)
{
    Gen5Projector now;
    int i;

    if (sG5.isDoubles || !frame->moveAnimActive) {
        return;
    }

    ProjectorSetup(&now, frame->camEye, frame->camTarget, frame->camFovDeg, frame->camAspect, frame->camShiftX,
        frame->camProjXScale);

    for (i = 0; i < 2; ++i) {
        SIM_Battle3DBattler *b = &frame->battlers[i];
        float dx = sG5.legacyOffset[i][0], dy = sG5.legacyOffset[i][1];
        float quadH, spriteScale, unit, w[3];
        BOOL isPlayer = b->isPlayer ? TRUE : FALSE;

        if ((dx == 0.0f && dy == 0.0f) || !b->visible) {
            continue;
        }

        BillboardPoint(&now, i, isPlayer, b->modelScale > 0.01f ? b->modelScale : 1.0f, &sG5.spriteRef[i], 40.0f, 40.0f, w,
            &quadH, &spriteScale);
        unit = quadH / 96.0f / spriteScale;
        {
            // an MCSS stands in the image plane: its up is the camera's
            const float *up = sG5.mcss[i].valid ? now.up : now.bbUp;
            float ux = (sG5.mcss[i].valid && sG5.mcss[i].flat) ? unit / now.xScale : unit;
            b->worldX += now.right[0] * dx * ux - up[0] * dy * unit;
            b->worldY += now.right[1] * dx * ux - up[1] * dy * unit;
            b->worldZ += now.right[2] * dx * ux - up[2] * dy * unit;
        }
    }
}

void BattleGen5Cam_SetLegacyOffset(int battler, int dx, int dy)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }

    // A legacy move moves a battler by tens of pixels; anything wider is not an offset
    if (dx < -96 || dx > 96 || dy < -96 || dy > 96) {
        dx = 0;
        dy = 0;
    }
    sG5.legacyOffset[battler][0] = (float)dx;
    sG5.legacyOffset[battler][1] = (float)dy;
}

void BattleGen5Cam_SetCopyFrame(int battler, float centreU, float centreV, float step)
{
    Gen5CopyFrame *cf;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }

    cf = &sG5.copyFrame[battler];
    cf->valid = (step > 0.05f) ? TRUE : FALSE;
    cf->centreU = centreU;
    cf->centreV = centreV;
    cf->step = step;

    if (sG5.lastProjValid && (sG5.isDoubles || battler < 2)) {
        UpdateCopyMap(&sG5.lastProj, battler, IsPlayerBattler(battler),
            sG5.lastModelScale[battler], sG5.lastWidth2D);
    }
}

void BattleGen5Cam_SetSpriteRef(int battler, int footRow, float spriteScale, int yOffset)
{
    Gen5SpriteRef *ref;
    float scale;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }

    ref = &sG5.spriteRef[battler];
    scale = (spriteScale > 0.05f) ? spriteScale : 1.0f;
    ref->valid = TRUE;
    ref->footRow = (float)(footRow > 0 ? footRow : 84);
    ref->spriteScale = scale;
    ref->yOffset = yOffset;
}

void BattleGen5Cam_SetSpriteBounds(int battler, int topRow, int bottomRow)
{
    Gen5SpriteRef *ref;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }
    ref = &sG5.spriteRef[battler];
    if (bottomRow > topRow && topRow >= 0) {
        ref->topRow = topRow;
        ref->bottomRow = bottomRow;
        ref->boundsValid = TRUE;
    }
}

BOOL BattleGen5Cam_GetCopyMap(int battler, BattleGen5CopyMap *out)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS || !sG5.copyMap[battler].valid || !BattleGen5Cam_IsDriving()) {
        return FALSE;
    }

    *out = sG5.copyMap[battler];
    return TRUE;
}

BOOL BattleGen5Cam_GetLegacyRemapForProjection(float out[6], BOOL isPersp)
{
    if (!sG5.remapValid || !BattleGen5Cam_IsDriving()) {
        return FALSE;
    }

    memcpy(out, isPersp ? sG5.remapPersp : sG5.remap, sizeof(sG5.remap));
    return TRUE;
}

BOOL BattleGen5Cam_GetLegacyRemap(float out[6])
{
    return BattleGen5Cam_GetLegacyRemapForProjection(out, FALSE);
}

BOOL BattleGen5Cam_GetSprite2DRemap(float out[6])
{
    if (!sG5.sprite2DRemapValid || !BattleGen5Cam_IsDriving()) {
        return FALSE;
    }

    memcpy(out, sG5.sprite2DRemap, sizeof(sG5.sprite2DRemap));
    return TRUE;
}

// ---- Resting view (layout A) ----
//
// battle.gif / Black 2 framing, reproduced pixel for pixel in SCENE (battle_gen5_layout.h): no
// resting zoom and no per-matchup framing. Messages at home use CAMERA_DEFAULT (GIF 458-469,
// 560); the command menu eases to pokebw2's command_zoom_single pose (GIF 470-520) with a very
// gentle sway (StepIdleCameraDrift). The blend only reports how far the camera has settled at
// rest (inspect gen5 rest_blend): 1 at the resting views, 0 in the intro, move and faint shots.
#define GEN5_REST_TAU_IN 0.10f // s, out of the resting view (a move starts, the camera leaves home)
#define GEN5_REST_TAU_OUT 0.22f // s, into it

static void StepRestBlend(BOOL rest)
{
    float goal = rest ? 1.0f : 0.0f;
    float a = 1.0f - expf(-sG5.dt / (rest ? GEN5_REST_TAU_OUT : GEN5_REST_TAU_IN));

    sG5.restBlend += (goal - sG5.restBlend) * a;
    if (fabsf(goal - sG5.restBlend) < 0.001f) {
        sG5.restBlend = goal;
    }
}

void BattleGen5Cam_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame,
    int playerGender, int enemyTrainerClass)
{
    int i;
    BOOL anyEnemyVis = FALSE;
    BOOL anyPlayerVis = FALSE;
    BOOL visible[SIM_BATTLE3D_MAX_BATTLERS];

    if (frame == NULL) {
        return;
    }

    // Real-time step from the vblank counter (G2)
    {
        u32 now = gSystem.vblankCounter;
        u32 steps = 1;
        if (sG5.haveVblank) {
            steps = now - sG5.lastVblank;
            if (steps > GEN5_MAX_STEP_VBLANKS) {
                steps = GEN5_MAX_STEP_VBLANKS;
            }
        }
        sG5.haveVblank = TRUE;
        sG5.lastVblank = now;
        sG5.lastUpdateVblank = now;
        sG5.dt = (float)steps / GEN5_VBLANK_HZ;
    }

    if (battleSys != NULL) {
        u32 btype = BattleSystem_GetBattleType(battleSys);
        sG5.isDoubles = ((btype & BATTLE_TYPE_DOUBLES) != 0) ? TRUE : FALSE;
        sG5.isTrainerBattle = ((btype & BATTLE_TYPE_TRAINER) != 0) ? TRUE : FALSE;
        sG5.isOneVsTwo = (sG5.isDoubles && (BattleSystem_GetBattleStatusMask(battleSys) & (BATTLE_STATUS_ALPHA | BATTLE_STATUS_TOTEM)) != 0) ? TRUE : FALSE;
    }
    sG5.playerGender = playerGender;
    sG5.enemyTrainerClass = enemyTrainerClass;

    {
        BOOL allyVis = (frame->battlers[3].visible && frame->battlers[3].alpha > 0.05f) ? TRUE : FALSE;
        float targetSlide = (sG5.isOneVsTwo && allyVis) ? 1.0f : 0.0f;
        if (!sG5.initialized) {
            sG5.allySlide = targetSlide;
        } else {
            float step = sG5.dt * 5.0f;
            if (sG5.allySlide < targetSlide) {
                sG5.allySlide += step;
                if (sG5.allySlide > targetSlide) {
                    sG5.allySlide = targetSlide;
                }
            } else if (sG5.allySlide > targetSlide) {
                sG5.allySlide -= step;
                if (sG5.allySlide < targetSlide) {
                    sG5.allySlide = targetSlide;
                }
            }
            sG5.allySlide = Clamp01(sG5.allySlide);
        }
    }

    // 1. Place all battlers on the pokebw2 pad coordinates
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        SIM_Battle3DBattler *b = &frame->battlers[i];
        if (!sG5.isDoubles) {
            if (b->isPlayer) {
                b->worldX = kSinglePlayerPos[0];
                b->worldY = kSinglePlayerPos[1];
                b->worldZ = kSinglePlayerPos[2];
                b->modelScale = SINGLE_PLAYER_MON_SCALE * sG5.scaleMul[0];
            } else {
                b->worldX = kSingleEnemyPos[0];
                b->worldY = kSingleEnemyPos[1];
                b->worldZ = kSingleEnemyPos[2];
                b->modelScale = SINGLE_ENEMY_MON_SCALE * sG5.scaleMul[1];
            }
        } else if (sG5.isOneVsTwo) {
            float pos[3];
            BattlerBase(i, pos);
            b->worldX = pos[0];
            b->worldY = pos[1];
            b->worldZ = pos[2];
            if (i == 0) {
                b->modelScale = SINGLE_PLAYER_MON_SCALE * sG5.scaleMul[0];
            } else {
                b->modelScale = b->isPlayer ? 0.96f : 1.04f;
            }
        } else {
            b->worldX = kDoublePos[i][0];
            b->worldY = kDoublePos[i][1];
            b->worldZ = kDoublePos[i][2];
            b->modelScale = b->isPlayer ? 0.96f : 1.04f;
        }
        // The Alpha (enemy slot 1 alone, never the ally it summons) stands 1.24x its species'
        // size. modelScale carries its shadow and the fallback quad, and UpdateMcss folds the
        // same factor into the size the renderer draws. Scaling before the elevation means a
        // flying Alpha hovers in proportion too, instead of sinking into its own pad.
        b->modelScale *= AlphaScaleMul(battleSys, i);
        // Flying and floating species hover above their pad (the shadow stays on it)
        b->worldY += ElevationWorld(i, b->isPlayer ? TRUE : FALSE, b->modelScale);
        b->silhouetteAmount = 0.0f;
        b->flashAmount = 0.0f;
        b->whiteAmount = 0.0f;
        b->haloAmount = 0.0f;
        // The hit flicker blinks the target black (the stage keeps it visible meanwhile)
        if (sG5.blinkHidden[i]) {
            b->silhouetteAmount = 1.0f;
        }

        visible[i] = (b->visible && b->alpha > 0.05f) ? TRUE : FALSE;
        if (visible[i]) {
            if (b->isPlayer) anyPlayerVis = TRUE;
            else anyEnemyVis = TRUE;
        }
    }

    // Clear actors & burst each frame before the choreography fills them
    memset(frame->actors, 0, sizeof(frame->actors));
    memset(&frame->burst, 0, sizeof(frame->burst));
    frame->camRollDeg = 0.0f;
    frame->screenWhite = 0.0f;

    // 2. First frame: the scene reveal (trainer appear or wild appear)
    if (!sG5.initialized) {
        sG5.initialized = TRUE;
        sG5.fov = 26.0f;
        sG5.totalTime = 0.0f;
        sG5.dt = 0.0f;
        if (sG5.isTrainerBattle && !anyEnemyVis) {
            StartReveal();
        } else if (!sG5.isTrainerBattle && !anyPlayerVis) {
            sG5.phase = GEN5_PHASE_WILD_APPEAR;
            sG5.enemySendOutDone = TRUE;
            CamSetImmediate(kCamSingleEnemyPos, kCamSingleEnemyTgt);
            StartReveal();
        } else {
            // Joined mid-battle (e.g. a direct battle test): settle on the default pose
            sG5.phase = GEN5_PHASE_IDLE;
            for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
                sG5.everVisible[i] = visible[i];
            }
            sG5.enemySendOutDone = anyEnemyVis;
            sG5.playerThrowDone = anyPlayerVis;
            CamSetImmediate(HomePos(), HomeTgt());
        }
    }

    sG5.totalTime += sG5.dt;
    sG5.phaseTime += sG5.dt;

    StepSceneReveal(frame);

    // 3. Late fallback: a battler became visible during the intro without a script-driven
    //    send-out (doubles, a legacy path): materialize it from the open point.
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        if (visible[i] && !sG5.everVisible[i]) {
            sG5.everVisible[i] = TRUE;
            if (!sG5.sendOut[i].active && !IsIntroDone()
                && (IsPlayerBattler(i) || sG5.isTrainerBattle)) {
                SendOutSetup(i, &sG5.sendOut[i], 0, FALSE, FALSE);
                sG5.sendOut[i].started = TRUE;
                sG5.sendOut[i].t = sG5.sendOut[i].open;
                if (sG5.phase == GEN5_PHASE_IDLE || sG5.phase == GEN5_PHASE_TRAINER_APPEAR) {
                    sG5.phase = GEN5_PHASE_INTRO;
                }
                if (IsPlayerBattler(i) && sG5.approach == GEN5_APPROACH_NONE) {
                    sG5.settleStarted = FALSE;
                    CamMoveToEase(kCamPlayerWidePos, kCamPlayerWideTgt, 0.30f, GEN5_EASE_SMOOTH);
                }
                TimingLog("fallback_sendout", i);
            }
        }
    }

    // 4. PLAYER_APPROACH
    if (sG5.approach != GEN5_APPROACH_NONE) {
        sG5.approachT += sG5.dt;
        if (sG5.approach == GEN5_APPROACH_RUNNING && sG5.approachT >= APPROACH_DONE) {
            sG5.approach = GEN5_APPROACH_DONE;
            TimingLog("approach_done", 0);
        }
    }

    // 5. Send-outs
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        Gen5SendOut *so = &sG5.sendOut[i];
        if (so->active) {
            StepSendOut(i, so, frame);
        }
    }

    // Guard: before its send-out an opponent mon stays hidden during a trainer intro
    if (sG5.isTrainerBattle && !sG5.enemySendOutDone) {
        for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
            if (!IsPlayerBattler(i) && !sG5.sendOut[i].active) {
                frame->battlers[i].alpha = 0.0f;
            }
        }
    }

    // Intro progress flags
    {
        BOOL anyEnemySo = FALSE, enemyDone = TRUE, anyPlayerSo = FALSE, playerDone = TRUE;
        for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
            const Gen5SendOut *so = &sG5.sendOut[i];
            if (!so->active) {
                continue;
            }
            if (IsPlayerBattler(i)) {
                anyPlayerSo = TRUE;
                playerDone = playerDone && so->done;
            } else {
                anyEnemySo = TRUE;
                enemyDone = enemyDone && so->done;
            }
        }
        if (anyEnemySo && enemyDone && !sG5.enemySendOutDone) {
            sG5.enemySendOutDone = TRUE;
        }
        if (anyPlayerSo && playerDone && !sG5.playerThrowDone) {
            sG5.playerThrowDone = TRUE;
        }
    }

    StepTrainerActors(frame);

    // 6. Phase-level camera work
    switch (sG5.phase) {
    case GEN5_PHASE_TRAINER_APPEAR:
        if (!sG5.revealActive) {
            sG5.phase = GEN5_PHASE_INTRO;
        }
        break;

    case GEN5_PHASE_WILD_APPEAR: {
        // wild_appear.s: the wild mon starts as a black silhouette, then pulls back to CAMERA_DEFAULT
        float sil = 1.0f - Ramp(sG5.phaseTime, SILHOUETTE_BLACK_END, SILHOUETTE_COLOR_AT);
        for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
            if (!frame->battlers[i].isPlayer && frame->battlers[i].visible) {
                frame->battlers[i].silhouetteAmount = sil;
            }
        }
        if (sG5.phaseTime >= 0.45f && sG5.phaseTime - sG5.dt < 0.45f) {
            CamMoveToEase(HomePos(), HomeTgt(), 0.40f, GEN5_EASE_SMOOTH);
        }
        if (sG5.phaseTime >= 1.05f) {
            sG5.phase = GEN5_PHASE_INTRO;
            sG5.phaseTime = 0.0f;
        }
        break;
    }

    case GEN5_PHASE_INTRO:
        if (IsIntroDone()) {
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
            sG5.idleTimer = 0.0f;
        }
        break;

    case GEN5_PHASE_MOVE_ATTACK:
        // Hold the close-up during the move animation, then ease home (f681-f693)
        if (!frame->moveAnimActive && sG5.phaseTime >= (sG5.moveCamOnTarget ? MOVE_CAM_HOLD_TARGET : MOVE_CAM_HOLD_HOME)) {
            if (sG5.awayFromHome) {
                CamMoveToEase(HomePos(), HomeTgt(), sG5.moveCamOnTarget ? MOVE_CAM_OUT_DUR : 0.30f, GEN5_EASE_SMOOTH);
                sG5.homing = TRUE;
            }
            sG5.moveAtRest = FALSE;
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
            sG5.idleTimer = 0.0f;
        }
        break;

    case GEN5_PHASE_FAINT:
        if (sG5.phaseTime >= 0.65f) {
            CamMoveTo(HomePos(), HomeTgt(), 0.28f);
            sG5.homing = TRUE;
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
        }
        break;

    case GEN5_PHASE_IDLE:
    default:
        if (IsIntroDone()) {
            StepIdleCameraDrift();
        }
        break;
    }

    // 7. Hit-flash decay & faint drop/fade
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        if (sG5.hitFlash[i] > 0.0f) {
            sG5.hitFlash[i] = Clamp01(sG5.hitFlash[i] - sG5.dt / HIT_BLINK_DUR);
        }
        if (sG5.faintProgress[i] > 0.0f) {
            sG5.faintProgress[i] = Clamp01(sG5.faintProgress[i] + sG5.dt * 1.9f);
            frame->battlers[i].worldY -= sG5.faintProgress[i] * 4.5f;
            frame->battlers[i].alpha *= (1.0f - sG5.faintProgress[i]);
            if (sG5.faintProgress[i] >= 1.0f && !frame->battlers[i].visible) {
                sG5.faintProgress[i] = 0.0f;
            }
        }
    }

    // 8. Camera interpolation & shake (pokebw2 BattleViewCamera_Update)
    if (sG5.moving) {
        sG5.moveElapsed += sG5.dt;
        float u = Clamp01(sG5.moveElapsed / sG5.moveDur);
        float e = (sG5.moveEase == GEN5_EASE_SMOOTH) ? SmoothStep(u) : BrakeEase(u);
        Vec3Lerp(sG5.eye, sG5.fromEye, sG5.toEye, e);
        Vec3Lerp(sG5.tgt, sG5.fromTgt, sG5.toTgt, e);
        sG5.scaleMul[0] = sG5.fromMul[0] + (sG5.toMul[0] - sG5.fromMul[0]) * e;
        sG5.scaleMul[1] = sG5.fromMul[1] + (sG5.toMul[1] - sG5.fromMul[1]) * e;
        if (u >= 1.0f) {
            sG5.moving = FALSE;
            if (sG5.homing) {
                sG5.homing = FALSE;
                sG5.awayFromHome = FALSE;
            }
        }
    }

    float shakeX = 0.0f, shakeY = 0.0f;
    if (sG5.shakeDur > 0.0f && sG5.shakeElapsed < sG5.shakeDur) {
        sG5.shakeElapsed += sG5.dt;
        float rem = 1.0f - Clamp01(sG5.shakeElapsed / sG5.shakeDur);
        float osc = sinf(sG5.shakeElapsed * 52.0f) * sG5.shakeAmp * rem;
        if (sG5.shakeAxis == 1) shakeX = osc;
        else shakeY = osc;
    }

    // The idle sway at the command pose (it eases in once the camera has arrived, and out as the
    // camera leaves, so the 7-frame ease in and the ease home stay clean)
    float swayEye[3], swayTgt[3];
    {
        BOOL swayOn = (sG5.menuOpen && !sG5.menuClosePending && !sG5.moving && !sG5.isDoubles && !sG5.holdDefault
                          && sG5.phase == GEN5_PHASE_IDLE && CamIsAt(kCamCommandPos, kCamCommandTgt))
            ? TRUE
            : FALSE;
        float goal = swayOn ? 1.0f : 0.0f;
        float tau = swayOn ? IDLE_SWAY_TAU : 0.08f;
        sG5.swayWeight += (goal - sG5.swayWeight) * (1.0f - expf(-sG5.dt / tau));
        if (sG5.swayWeight < 0.001f) {
            sG5.swayWeight = 0.0f;
            sG5.swayTime = 0.0f;
        } else {
            sG5.swayTime += sG5.dt;
        }
        IdleSway(swayEye, swayTgt);
    }

    frame->camEye[0] = sG5.eye[0] + shakeX + swayEye[0];
    frame->camEye[1] = sG5.eye[1] + shakeY + swayEye[1];
    frame->camEye[2] = sG5.eye[2] + swayEye[2];
    frame->camTarget[0] = sG5.tgt[0] + shakeX + swayTgt[0];
    frame->camTarget[1] = sG5.tgt[1] + shakeY + swayTgt[1];
    frame->camTarget[2] = sG5.tgt[2] + swayTgt[2];
    frame->camFovDeg = sG5.fov;
    // Layout A (battle_gen5_layout.h): an off-centre projection puts battle.gif's 4:3 frame
    // (this camera at the vertical FOV, 4:3 wide) in SCENE, x [0, 256) of the wide canvas; the
    // extra width extends to the right under the command panel. Every shot carries it, so the
    // intro, the swoop, the move camera and the resting views all compose in SCENE.
    frame->camShiftX = BattleGen5Cam_LayoutShiftX(frame->camAspect);
    frame->camProjXScale = BW2_PROJ_X_SCALE;

    {
        BOOL introShot = (sG5.phase == GEN5_PHASE_TRAINER_APPEAR || sG5.phase == GEN5_PHASE_WILD_APPEAR
                             || sG5.phase == GEN5_PHASE_INTRO)
            ? TRUE
            : FALSE;
        // A status / user- or field-centred move keeps the resting view through its animation
        // (and its ease home from the idle drift), as does a secondary animation at home (stat
        // changes, status conditions, weather) outside a move's own camera
        BOOL restHold = (sG5.phase == GEN5_PHASE_MOVE_ATTACK) ? sG5.moveAtRest
                                                               : (!sG5.awayFromHome && sG5.phase == GEN5_PHASE_IDLE);
        BOOL rest = (!introShot && !sG5.isDoubles && (restHold || (!sG5.awayFromHome && !frame->moveAnimActive))) ? TRUE : FALSE;
        StepRestBlend(rest);
    }

    if (sG5.mega.active) {
        ComposeMegaShot(battleSys, frame);
    }
    UpdateMcss(battleSys, frame);
    if (!sG5.mega.active) {
        ApplyLegacyOffsets(frame);
    }
    UpdateLegacyRemap(frame);
    if (sG5.mega.active) {
        ProjectMegaShot(frame);
    }
}

BOOL BattleGen5Cam_IsIntroActive(void)
{
    if (!sG5.initialized) {
        return FALSE;
    }
    if (sG5.phase == GEN5_PHASE_TRAINER_APPEAR || sG5.phase == GEN5_PHASE_WILD_APPEAR || sG5.phase == GEN5_PHASE_INTRO) {
        return TRUE;
    }
    // Keep the legacy 2D trainers & intro balls hidden until both sides have entered the field
    return IsIntroDone() ? FALSE : TRUE;
}

// ---- Gen 5 parity contract: script-driven send-out ----

BOOL BattleGen5Cam_IsDriving(void)
{
    if (!sG5.initialized || !sG5.haveVblank) {
        return FALSE;
    }
    return (gSystem.vblankCounter - sG5.lastUpdateVblank) <= GEN5_STALL_VBLANKS ? TRUE : FALSE;
}

static const Gen5SendOut *ScriptedSendOut(int battler)
{
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS || !BattleGen5Cam_IsDriving()) {
        return NULL;
    }
    if (!sG5.sendOut[battler].active || !sG5.sendOut[battler].scripted) {
        return NULL;
    }
    return &sG5.sendOut[battler];
}

void BattleGen5Cam_BeginTrainerEncounter(void)
{
    // The reveal starts on the first Gen 5 frame of a trainer battle; SetTrainerEncounter runs
    // in the same script frame. A late call only starts a reveal that never got going.
    if (sG5.initialized && sG5.isTrainerBattle && !sG5.revealActive && sG5.revealT <= 0.0f && !sG5.enemySendOutDone) {
        StartReveal();
    }
}

void BattleGen5Cam_BeginSendOut(int battler, int ballType, BOOL fromTrainer)
{
    Gen5SendOut *so;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }
    so = &sG5.sendOut[battler];
    SendOutSetup(battler, so, ballType, fromTrainer, TRUE);
    if (sG5.phase != GEN5_PHASE_MOVE_ATTACK && sG5.phase != GEN5_PHASE_FAINT) {
        sG5.phase = GEN5_PHASE_INTRO;
    }
    // The silhouette reveal is over once the opponent throws
    if (!IsPlayerBattler(battler) && sG5.revealActive && sG5.revealT < SILHOUETTE_COLOR_AT) {
        sG5.revealT = SILHOUETTE_COLOR_AT;
    }
    if (IsPlayerBattler(battler)) {
        sG5.playerThrowDone = FALSE;
        sG5.settleStarted = FALSE;
        if (!sG5.isDoubles && fromTrainer) {
            sG5.playerTrainerGone = FALSE;
            if (sG5.approach == GEN5_APPROACH_NONE) {
                // Wild (or no enemy-driven approach): the throw pans over to the player first
                StartApproach();
                so->waitApproach = TRUE;
            } else if (sG5.approach == GEN5_APPROACH_RUNNING) {
                so->waitApproach = TRUE;
            }
        }
    }
    TimingLog("begin_sendout", battler);
}

BOOL BattleGen5Cam_IsBallOpened(int battler)
{
    const Gen5SendOut *so = ScriptedSendOut(battler);
    return (so == NULL || so->opened) ? TRUE : FALSE;
}

BOOL BattleGen5Cam_IsMonLanded(int battler)
{
    const Gen5SendOut *so = ScriptedSendOut(battler);
    return (so == NULL || so->landed) ? TRUE : FALSE;
}

BOOL BattleGen5Cam_IsHealthBoxReady(int battler)
{
    const Gen5SendOut *so = ScriptedSendOut(battler);
    if (so == NULL) {
        return TRUE;
    }
    if (!so->landed) {
        return FALSE;
    }
    return so->sinceLanded >= (IsPlayerBattler(battler) ? PLAYER_HUD_DELAY : OPP_HUD_DELAY) ? TRUE : FALSE;
}

BOOL BattleGen5Cam_IsSendOutDone(int battler)
{
    const Gen5SendOut *so = ScriptedSendOut(battler);
    return (so == NULL || so->done) ? TRUE : FALSE;
}

BOOL BattleGen5Cam_IsPlayerTrayCue(void)
{
    if (!BattleGen5Cam_IsDriving()) {
        return TRUE;
    }
    return (sG5.approach != GEN5_APPROACH_NONE && sG5.approachT >= APPROACH_TRAY_AT) ? TRUE : FALSE;
}

void BattleGen5Cam_SetSendOutHeld(int battler, BOOL held)
{
    if (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS && sG5.sendOut[battler].active) {
        sG5.sendOut[battler].held = held;
        if (!held) {
            TimingLog("sendout_release_hold", battler);
        }
    }
}

BOOL BattleGen5Cam_IsBallReleased(int battler)
{
    const Gen5SendOut *so = ScriptedSendOut(battler);
    return (so == NULL || (so->started && !so->held && !so->waitApproach && so->t >= so->release)) ? TRUE : FALSE;
}

BOOL BattleGen5Cam_IsCameraAwayFromHome(void)
{
    // Stall guard: a camera that is not ticking can never get home
    return ((sG5.awayFromHome || (sG5.mega.active && sG5.mega.progress > 0.0f)) && BattleGen5Cam_IsDriving()) ? TRUE : FALSE;
}

void BattleGen5Cam_GetDebug(BattleGen5CamDebug *out)
{
    int i;

    if (out == NULL) {
        return;
    }
    memset(out, 0, sizeof(*out));
    out->initialized = sG5.initialized;
    out->phase = (int)sG5.phase;
    out->phaseTime = sG5.phaseTime;
    out->totalTime = sG5.totalTime;
    out->isDoubles = sG5.isDoubles;
    out->isTrainerBattle = sG5.isTrainerBattle;
    out->revealActive = sG5.revealActive;
    out->moving = sG5.moving;
    out->awayFromHome = sG5.awayFromHome;
    out->homing = sG5.homing;
    out->menuOpen = sG5.menuOpen;
    out->moveCamOnTarget = sG5.moveCamOnTarget;
    out->restZoom = 1.0f;
    out->restBlend = sG5.restBlend;
    out->restFit[0] = 1.0f;
    out->swayWeight = sG5.swayWeight;
    out->commandPose = (!sG5.isDoubles && CamIsAt(kCamCommandPos, kCamCommandTgt)) ? TRUE : FALSE;
    Vec3Copy(out->eye, sG5.eye);
    Vec3Copy(out->tgt, sG5.tgt);
    if (sG5.mega.active && sG5.mega.progress > 0.0f && sG5.lastProjValid) {
        out->awayFromHome = TRUE;
        out->moving = sG5.mega.progress < 1.0f || sG5.mega.reveal < 55;
        out->homing = sG5.mega.progress < 1.0f && sG5.mega.reveal > 0;
        Vec3Copy(out->eye, sG5.lastProj.eye);
        Vec3Copy(out->tgt, sG5.mega.target);
    }
    out->fov = sG5.fov;
    out->moveAttacker = sG5.moveAttacker;
    out->moveDefender = sG5.moveDefender;
    out->faintSlot = sG5.faintSlot;
    out->remapValid = sG5.remapValid;
    memcpy(out->remap, sG5.remap, sizeof(out->remap));
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
        out->copyMap[i] = sG5.copyMap[i];
        out->spriteRefValid[i] = sG5.spriteRef[i].valid;
        out->footRow[i] = sG5.spriteRef[i].footRow;
        out->spriteScale[i] = sG5.spriteRef[i].spriteScale;
        out->sendOutActive[i] = sG5.sendOut[i].active;
        out->sendOutLanded[i] = sG5.sendOut[i].landed;
        out->sendOutDone[i] = sG5.sendOut[i].done;
        out->mcssFlatPx[i] = (sG5.mcss[i].valid && sG5.mcss[i].flat) ? sG5.mcss[i].px : 0.0f;
        out->mcssTexelWorld[i] = (sG5.mcss[i].valid && !sG5.mcss[i].flat) ? sG5.mcss[i].texelWorld : 0.0f;
        out->mcssAnchor[i][0] = sG5.mcss[i].anchored ? sG5.mcss[i].anchorU : 0.0f;
        out->mcssAnchor[i][1] = sG5.mcss[i].anchored ? sG5.mcss[i].anchorV : 0.0f;
    }
}
