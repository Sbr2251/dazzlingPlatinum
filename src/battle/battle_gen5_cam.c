#include "battle/battle_gen5_cam.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "constants/battle.h"
#include "constants/battle/battle_anim.h"
#include "constants/battle/moves.h"
#include "constants/moves.h"

#include "battle/battle_gen5_throw.h"
#include "battle/battle_gen5_throw_data.h"
#include "battle/battle_gen5_move_cam_table.h"
#include "battle/battle_hud.h"

#include "move_table.h"
#include "pokemon_sprite_stream.h"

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
// Doubles keep the legacy Gen 5 home pose (their pads and scales were tuned for it)
static const float kCamDoublesPos[3] = { 8.60f, 5.05f, 19.20f };
static const float kCamDoublesTgt[3] = { 1.35f, 1.85f, -1.50f };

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
// pokebw2 DEFAULT_POSITION_SINGLE[0] (0.5, 0.4, 7.0): the player mon's spot in battle.gif. The
// singles spot is further back and left on the same mat (PLAYER_SPOT_D*, see kSinglePlayerPos), and
// every player-side shot of the intro moves with it, so the send-out looks as in the GIF.
#define PLAYER_SPOT_DX (-3.0f)
#define PLAYER_SPOT_DZ (-2.5f)
static const float kCamPlayerWidePos[3] = { 17.18f + PLAYER_SPOT_DX, 7.88f, 33.95f + PLAYER_SPOT_DZ };
static const float kCamPlayerWideTgt[3] = { 6.76f + PLAYER_SPOT_DX, 4.83f, 17.15f + PLAYER_SPOT_DZ };
// Doubles (a late fallback send-out) keep the GIF's
static const float kCamDoublesWidePos[3] = { 17.18f, 7.88f, 33.95f };
static const float kCamDoublesWideTgt[3] = { 6.76f, 4.83f, 17.15f };
// Sprite scale multipliers while the camera is on the wide shot: BW2 shrinks its ortho sprites
// less than perspective does for the near mon (Chimchar fills ~0.27 of the screen height at GIF
// 420) and more for the far one (Starly ~0.09)
#define WIDE_PLAYER_SCALE_MUL 1.45f
#define WIDE_ENEMY_SCALE_MUL 0.77f

// pokebw2 view_multi_cell_sprite.c DEFAULT_POSITION_SINGLE / DEFAULT_POSITION_TRAINER[1]. The
// player's spot is moved back and left on its mat (centre (0, 5.45), radius 5.48: still 2.7 from
// the centre): BW draws its back sprites above and smaller than a perspective billboard at
// (0.5, 0.4, 7.0) (battle.gif 456-520: Chimchar's feet at the strip, 0.37 of the screen tall), and
// the wide screen's bottom-left corner is where BW's composition puts it (StepRestFraming).
static const float kSinglePlayerPos[3] = { 0.50f + PLAYER_SPOT_DX, 0.40f, 7.00f + PLAYER_SPOT_DZ };
static const float kSingleEnemyPos[3] = { 0.30f, 0.40f, -10.00f };
static const float kTrainerEnemyPos[3] = { 0.00f, 0.40f, -12.00f };
// Billboard scales giving the GIF's home sizes: the enemy mon at 1.1 DS pixels per sprite pixel
// (DEFAULT_SCALE_SINGLE[1]), the player's back sprite at 2 (BW2 back sprites are doubled), the
// opponent trainer at 1.0 (GIF 200: the Youngster's 56-pixel figure is 56 DS pixels tall)
#define SINGLE_PLAYER_MON_SCALE 1.28f
// Resting view (command menu, idle drift, messages at home) zooms out 30%: the vertical field of view
// grows so tan(fov/2) is 1.3x. Intro/send-out shots, the move close-up and move animations keep the
// battle.gif framing (zoom 1) so their 2D effects stay aligned.
#define GEN5_REST_ZOOM 1.3f
// The singles idle drift plays this share of the pokebw2 idle tracks' offsets from home
#define IDLE_DRIFT_AMPLITUDE 0.25f
#define GEN5_REST_ZOOM_TAU_IN 0.10f  // s, back to 1 when a move starts / the camera leaves home
#define GEN5_REST_ZOOM_TAU_OUT 0.22f // s, out to GEN5_REST_ZOOM
#define SINGLE_ENEMY_MON_SCALE 1.74f
#define OPP_TRAINER_SCALE 1.19f
// World units per pixel of the 80-pixel trainer layout (the renderer's 4.9 * scale / 80)
#define OPP_TRAINER_UNITS_PER_PX (4.9f * OPP_TRAINER_SCALE / 80.0f)

// Legacy Gen 5 singles positions (doubles keep their own table)
static const float kDoublePos[4][3] = {
    { -1.6875f, 0.15f, 6.375f }, // Player Left
    { 2.4250f, 0.15f, -10.375f }, // Enemy Right
    { 2.5000f, 0.15f, 7.625f }, // Player Right
    { -2.2000f, 0.15f, -11.5625f }, // Enemy Left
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
static const float kPlayerOpenPos[3] = { 0.50f + PLAYER_SPOT_DX, 4.80f, 7.00f + PLAYER_SPOT_DZ };
// The player ball's arc in the wide shot (a quadratic Bezier from above the trainer's head)
static const float kPlayerBallP0[3] = { 0.79f + PLAYER_SPOT_DX, 5.75f, 15.93f + PLAYER_SPOT_DZ };
static const float kPlayerBallP1[3] = { -0.62f + PLAYER_SPOT_DX, 7.82f, 11.54f + PLAYER_SPOT_DZ };
// Height of the visible mon's centre above its feet at the materialize point (world units at
// the home scale; GIF 294 / 420 the white mon is centred on the open point)
#define OPP_MON_CENTER_ABOVE_FEET 1.60f
#define PLAYER_MON_CENTER_ABOVE_FEET 1.40f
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
} Gen5SpriteRef;

// The stream region an OAM copy of a battler holds (BattleGen5Cam_SetCopyFrame): its centre in
// canvas texels and canvas texels per copy pixel
typedef struct Gen5CopyFrame {
    BOOL valid;
    float centreU, centreV;
    float step;
} Gen5CopyFrame;

// Adaptive resting framing (StepRestFraming). A resting pose is the home (or idle drift) pose at
// the same view direction (no yaw, no pitch: the BW angle) with a zoom, where the player's pad and
// the foe's pad land on screen (canvas pixels from where the base pose puts them; RestPose turns
// them into a camera translation along its right / up and a lens shift) and a scale of the
// player's billboard, fitted to the battlers' opaque sprite cells and the fixed HUD.
enum {
    REST_PRM_ZOOM = 0,
    REST_PRM_PX, // the player's pad, canvas px right of the base pose's (negative: further left)
    REST_PRM_PY, // ... and down
    REST_PRM_FX, // the foe's pad, canvas px right
    REST_PRM_FY, // ... and down
    REST_PRM_SCALE, // the player's billboard scale
    REST_PRM_COUNT
};

// Opaque-cell shapes kept per battler, one per foot row its idle animation stands it on
#define REST_MAX_SHAPES 6

typedef struct Gen5RestSprite {
    BOOL valid;
    // The renderer's 16 x 12 opaque cells over the sprite canvas while settled, per foot row (the
    // canvas row on the pad: the frame's opaque bottom): the union of the frames' cells and the
    // union of their top halves (the suite's top half: the upper half of a frame's occupied rows)
    unsigned short shapes[REST_MAX_SHAPES][12];
    unsigned short tops[REST_MAX_SHAPES][12];
    unsigned short firstTopRows[REST_MAX_SHAPES]; // the rows of the first frame's top half
    BOOL animated[REST_MAX_SHAPES]; // a frame's top half took other rows (a bob, a squash)
    int shapeFootRow[REST_MAX_SHAPES];
    int numShapes;
    int texW, texH;
    float spriteScale;
    int elevPx;
} Gen5RestSprite;

typedef struct Gen5RestFraming {
    float blend; // 0 = the shot as posed (intro, move camera), 1 = the fitted resting view
    float cur[REST_PRM_COUNT]; // eased toward fit
    float fit[REST_PRM_COUNT]; // the last solve
    BOOL haveCur;
    BOOL solved;
    BOOL needFull; // a battler changed: search the whole box again (else refine the last fit)
    float waitCells; // s at rest with a battler on screen whose cells have not come yet
    BOOL holdDefault; // a legacy 2D animation aimed at the default rest pose runs (the capture ball)
    float fitCost;
    float fitOcc; // the fit's weighted player-over-foe occlusion (RestEvalPose)
    BOOL easing; // the view is still easing to the fit
    u32 sig; // inputs of the last solve
    Gen5RestSprite sprite[2];
} Gen5RestFraming;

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
    BOOL playerTrainerGone;
    BOOL settleStarted;

    // Menu / idle drift
    BOOL menuOpen;
    BOOL menuClosePending;
    float menuCloseTimer;
    int idleTrack;
    int idleSeg;
    float idleTimer;
    float idleScale; // the running segment's share of its keyframe offset (IdleDriftScale)
    BOOL idleSegDrift; // the running segment leaves home (else it lands home)
    float idleKfEye[3], idleKfTgt[3]; // its keyframe, before the scale
    BOOL idleReplan; // the resting fit changed: check the running segment again

    // The resting framing applied this frame (StepRestFraming): its zoom (1 = the battle.gif
    // field of view), lens shift and the player's billboard scale
    float restZoom;
    float restShift[2];
    float restPlayerScale;
    // The resting framing around camera moves: it is allowed once the first intro has reached
    // the settle swoop, while the camera is at (or easing to) home or on the idle drift; a move
    // between a shot and home carries the framing's blend along its own ease (restFollow*)
    BOOL firstIntroDone;
    BOOL restShot; // the camera's pose (or the one it eases to) is home or an idle drift pose
    BOOL restFollow;
    float restFollowFrom, restFollowTo;
    float moveEaseNow; // the running camera ease's eased progress this frame
    BOOL moveEnded; // the camera ease finished this frame

    // Adaptive resting framing (StepRestFraming): the resting view fitted to this matchup
    Gen5RestFraming rest;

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
    float remap[6]; // a, b, tx, c, d, ty in NDC: x' = a x + b y + tx, y' = c x + d y + ty
    BattleGen5CopyMap copyMap[SIM_BATTLE3D_MAX_BATTLERS];
    Gen5CopyFrame copyFrame[SIM_BATTLE3D_MAX_BATTLERS];
    float legacyOffset[SIM_BATTLE3D_MAX_BATTLERS][2]; // the legacy sprite's move-animation offset, DS px
} Gen5CamState;

static Gen5CamState sG5;
static BOOL sRestSceneValid; // sRestScene holds the scene of the last resting fit (IdleDriftScale)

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
static float ElevationWorld(int battler, BOOL isPlayer, float modelScale)
{
    const Gen5SpriteRef *ref;
    float spriteScale, sc;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS || sG5ElevPx[battler] <= 0) {
        return 0.0f;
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
    if (sG5.isDoubles) {
        return ElevationWorld(battler, ((battler & 1) == 0), (battler & 1) ? 1.04f : 0.96f);
    }
    return (battler & 1) ? ElevationWorld(battler, FALSE, SINGLE_ENEMY_MON_SCALE * sG5.scaleMul[1])
                         : ElevationWorld(battler, TRUE, SINGLE_PLAYER_MON_SCALE * sG5.scaleMul[0] * sG5.restPlayerScale);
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
    if (eye == kCamPlayerWidePos || eye == kCamDoublesWidePos) {
        mul[0] = WIDE_PLAYER_SCALE_MUL;
        mul[1] = WIDE_ENEMY_SCALE_MUL;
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

// The resting framing may apply once the camera is home: singles, after the first intro's shots
static BOOL RestAllowedAt(BOOL restShot)
{
    return (!sG5.isDoubles && sG5.firstIntroDone && restShot) ? TRUE : FALSE;
}

static void CamSetImmediate(const float eye[3], const float tgt[3])
{
    sG5.restShot = (eye == HomePos()) ? TRUE : FALSE;
    sG5.restFollow = FALSE;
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
    // A move home (the settle swoop, back from the close-up) eases the resting framing in along
    // its own curve and a move to a shot eases it out, so the camera ends exactly on the pose
    sG5.restShot = (eye == HomePos()) ? TRUE : FALSE;
    sG5.restFollow = TRUE;
    sG5.restFollowFrom = sG5.rest.blend;
    sG5.restFollowTo = RestAllowedAt(sG5.restShot) ? 1.0f : 0.0f;
}

// An idle drift move: the resting framing stays on
static void CamMoveToDrift(const float eye[3], const float tgt[3], float durationSec)
{
    CamMoveToEase(eye, tgt, durationSec, GEN5_EASE_SMOOTH);
    sG5.restShot = TRUE;
    sG5.restFollow = FALSE;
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

static BOOL IsIntroDone(void)
{
    return sG5.playerThrowDone && (!sG5.isTrainerBattle || sG5.enemySendOutDone);
}

void BattleGen5Cam_Reset(void)
{
    memset(&sG5, 0, sizeof(sG5));
    sRestSceneValid = FALSE;
    sG5.fov = 26.0f;
    sG5.remapAnchor = -1;
    sG5.oppIntroT = -1.0f;
    sG5.restZoom = 1.0f;
    sG5.restPlayerScale = 1.0f;
    CamSetImmediate(HomePos(), HomeTgt());
    {
        const char *env = getenv("DZ_GEN5_TIMING");
        sG5.timingLog = (env != NULL && env[0] == '1') ? 1 : 0;
    }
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
        // Doubles keep the legacy framing of the attacker
        sG5.awayFromHome = TRUE;
        if (IsPlayerBattler(attacker)) {
            CamMoveTo(kCamSinglePlayerPos, kCamSinglePlayerTgt, 0.22f);
        } else {
            CamMoveTo(kCamSingleEnemyPos, kCamSingleEnemyTgt, 0.22f);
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
        sG5.rest.holdDefault = FALSE;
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
// default resting pose lines up with: the adaptive framing eases back to it until the next command
// menu (the mon broke free) or the end of the battle
void BattleGen5Cam_HoldDefaultRest(void)
{
    if (sG5.initialized) {
        sG5.rest.holdDefault = TRUE;
    }
}

static float IdleDriftScale(const float fromEye[3], const float fromTgt[3], const float kfEye[3], const float kfTgt[3], BOOL path);

// The running drift segment's pose at share sc of its keyframe offset
static void IdleDriftPose(float sc, float eye[3], float tgt[3])
{
    int k;
    for (k = 0; k < 3; ++k) {
        eye[k] = HomePos()[k] + (sG5.idleKfEye[k] - HomePos()[k]) * sc;
        tgt[k] = HomeTgt()[k] + (sG5.idleKfTgt[k] - HomeTgt()[k]) * sc;
    }
}

// pokebw2 idle_camera_1..6.s sweeping battle poses (only while the menu is open). In singles each
// segment's offset from home is scaled down (IdleDriftScale) until the way there keeps the foe
// clear of the player's back sprite and of the HUD under the resting framing.
static void StepIdleCameraDrift(void)
{
    // Track 0 (idle_camera_1): high right -> low behind the player mon -> default
    // Track 1 (idle_camera_2): right pan -> wide left sweep -> default
    // Track 2 (idle_camera_3): low left behind player -> sweeping right -> default
    // Track 3 (idle_camera_4): high panoramic -> low forward push -> default
    static const float kIdleEyes[4][3][3] = {
        { { 10.20f, 5.55f, 18.60f }, { 6.90f, 4.75f, 20.20f }, { 8.60f, 5.05f, 19.20f } },
        { { 9.80f, 5.35f, 18.40f }, { 7.10f, 4.65f, 19.80f }, { 8.60f, 5.05f, 19.20f } },
        { { 7.20f, 4.65f, 19.60f }, { 10.00f, 5.10f, 18.50f }, { 8.60f, 5.05f, 19.20f } },
        { { 9.10f, 5.85f, 18.80f }, { 8.20f, 4.60f, 19.70f }, { 8.60f, 5.05f, 19.20f } },
    };
    static const float kIdleTgts[4][3][3] = {
        { { 2.20f, 1.95f, -1.50f }, { 0.85f, 1.70f, -0.80f }, { 1.35f, 1.85f, -1.50f } },
        { { 2.10f, 1.90f, -1.50f }, { 0.75f, 1.65f, -1.50f }, { 1.35f, 1.85f, -1.50f } },
        { { 0.80f, 1.65f, -1.50f }, { 2.10f, 1.75f, -1.50f }, { 1.35f, 1.85f, -1.50f } },
        { { 1.60f, 2.15f, -1.50f }, { 1.25f, 1.70f, -1.10f }, { 1.35f, 1.85f, -1.50f } },
    };
    static const float kIdleDurs[4][3] = {
        { 1.80f, 6.50f, 1.20f },
        { 1.40f, 6.20f, 1.20f },
        { 1.80f, 5.80f, 1.20f },
        { 1.50f, 3.60f, 1.20f },
    };

    if (sG5.menuClosePending) {
        sG5.menuCloseTimer += sG5.dt;
        if (sG5.menuCloseTimer >= 0.20f) {
            sG5.menuClosePending = FALSE;
            sG5.menuOpen = FALSE;
            sG5.idleTimer = 0.0f;
            sG5.idleSeg = 0;
            sG5.idleSegDrift = FALSE;
            // G17: an action was picked, ease home from wherever the drift was
            CamMoveToEase(HomePos(), HomeTgt(), 0.35f, GEN5_EASE_SMOOTH);
        }
    }

    if (!sG5.menuOpen) {
        return;
    }

    if (sG5.idleReplan) {
        // A new resting fit (the sprites' idle frames grew it, mostly in the first seconds) under a
        // segment planned with the old one: lower its share if the old one now hides the foe,
        // easing there over what is left of the segment
        sG5.idleReplan = FALSE;
        if (sG5.idleSegDrift && sG5.idleScale > 0.0f) {
            float sc = IdleDriftScale(sG5.eye, sG5.tgt, sG5.idleKfEye, sG5.idleKfTgt, FALSE);
            if (sc < sG5.idleScale - 0.01f) {
                float eye[3], tgt[3], left = sG5.moving ? sG5.moveDur - sG5.moveElapsed : 0.0f;
                IdleDriftPose(sc, eye, tgt);
                CamMoveToDrift(eye, tgt, left > 0.6f ? left : 0.6f);
                sG5.idleScale = sc;
            }
        }
    }

    sG5.idleTimer += sG5.dt;
    if (!sG5.moving && sG5.idleTimer >= 0.85f) {
        int tr = sG5.idleTrack & 3;
        int sg = sG5.idleSeg % 3;
        // The tables are around the legacy home pose; singles shift them onto the BW2 home and
        // play them small (IDLE_DRIFT_AMPLITUDE): gentle sways and pans around the resting view
        float eye[3], tgt[3];
        float amp = sG5.isDoubles ? 1.0f : IDLE_DRIFT_AMPLITUDE;
        int k;
        for (k = 0; k < 3; ++k) {
            eye[k] = HomePos()[k] + (kIdleEyes[tr][sg][k] - kCamDoublesPos[k]) * amp;
            tgt[k] = HomeTgt()[k] + (kIdleTgts[tr][sg][k] - kCamDoublesTgt[k]) * amp;
        }
        if (sg == 2) {
            // the last segment of each track lands exactly home
            Vec3Copy(eye, HomePos());
            Vec3Copy(tgt, HomeTgt());
            sG5.idleScale = 1.0f;
            sG5.idleSegDrift = FALSE;
        } else {
            Vec3Copy(sG5.idleKfEye, eye);
            Vec3Copy(sG5.idleKfTgt, tgt);
            sG5.idleScale = IdleDriftScale(sG5.eye, sG5.tgt, eye, tgt, TRUE);
            sG5.idleSegDrift = TRUE;
            IdleDriftPose(sG5.idleScale, eye, tgt);
        }
        CamMoveToDrift(eye, tgt, kIdleDurs[tr][sg]);
        sG5.idleTimer = 0.0f;
        sG5.idleSeg++;
        if (sG5.idleSeg >= 3) {
            sG5.idleSeg = 0;
            sG5.idleTrack = (sG5.idleTrack + 1) & 3;
        }
    }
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

static void BattlerBase(int battler, float out[3])
{
    if (sG5.isDoubles) {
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
            // G15: a swoop from the wide shot home, no shake. It lands on the resting view.
            sG5.firstIntroDone = TRUE;
            CamMoveToEase(HomePos(), HomeTgt(), SETTLE_DUR, GEN5_EASE_SMOOTH);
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
    const Gen5SendOut *plSo = NULL;

    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        const Gen5SendOut *so = &sG5.sendOut[i];
        if (!so->active || !so->fromTrainer || !so->scripted) {
            continue;
        }
        if (IsPlayerBattler(i)) {
            if (plSo == NULL) plSo = so;
        } else if (oppSo == NULL) {
            oppSo = so;
        }
    }

    // Opponent trainer
    if (sG5.isTrainerBattle && !sG5.oppTrainerGone && (sG5.revealActive || sG5.revealT > 0.0f)) {
        SIM_Battle3DActor *tr = &frame->actors[2];
        const Gen5IntroSchedule *intro = IntroSchedule(sG5.enemyTrainerClass);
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
        if (oppSo != NULL && oppSo->started) {
            const Gen5ThrowSchedule *s = FrontThrowSchedule(sG5.enemyTrainerClass);
            float fade = Ramp(oppSo->t, OPP_TRAINER_FADE_AT, OPP_TRAINER_FADE_AT + OPP_TRAINER_FADE_DUR);
            // The send-out pose (front_throw_NNN.png: the idle frame today)
            if (FrontThrowStripExists(sG5.enemyTrainerClass)) {
                tr->strip = 2;
                tr->frameIndex = TickFrameAt(s->durations, s->numFrames, oppSo->t, FALSE);
            }
            // Fades out in place as a whitish ghost, no slide
            tr->alpha = 1.0f - fade;
            tr->whiteAmount = (fade > 0.0f) ? 0.5f * Clamp01(fade * 3.0f) : 0.0f;
            if (fade >= 1.0f) {
                sG5.oppTrainerGone = TRUE;
                tr->visible = 0;
            }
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

typedef struct Gen5Projector {
    float eye[3];
    float right[3];
    float up[3];
    float fwd[3];
    float bbUp[3]; // the renderer's cylindrical billboard up
    float fx, fy; // NDC per unit of view-space x / y at depth 1
    float shift[2]; // the lens shift added to the NDC (SIM_Battle3DFrame.camShift)
} Gen5Projector;

// fx_battle_gen5.cpp Mat4LookAtRH + Mat4PerspectiveRH_ZO_DepthRemap (no roll)
static void ProjectorSetup(Gen5Projector *p, const float eye[3], const float tgt[3], float fovDeg, float aspect)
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
    p->fx = p->fy / (aspect > 0.25f ? aspect : 0.25f);
    p->shift[0] = 0.0f;
    p->shift[1] = 0.0f;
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
    *nx = vx * p->fx / vz + p->shift[0];
    *ny = vy * p->fy / vz + p->shift[1];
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

// The world point of a battler's billboard (fx_battle_gen5.cpp's mon billboard: feet on the pad
// at footRow, quadH tall) under the texel (col, row) of its 128x96 stream canvas. quadH and
// spriteScale are returned for the copy and offset scales.
static void BillboardCanvasPoint(const Gen5Projector *p, BOOL isPlayer, float modelScale, const Gen5SpriteRef *ref,
    float col, float row, float out[3], float *outQuadH, float *outSpriteScale)
{
    const float *pad = isPlayer ? kSinglePlayerPos : kSingleEnemyPos;
    float footRow = 84.0f, spriteScale = isPlayer ? 1.75f : 1.0f;
    float sc, quadH, footDrop, above, side;

    if (ref != NULL && ref->valid) {
        footRow = ref->footRow;
        spriteScale = ref->spriteScale;
    }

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
        out[1] += BattleGen5Cam_GetElevation(0);
    }
    out[2] = pad[2] + p->bbUp[2] * above + p->right[2] * side;

    if (outQuadH != NULL) {
        *outQuadH = quadH;
    }
    if (outSpriteScale != NULL) {
        *outSpriteScale = spriteScale;
    }
}

// The same under the point (frameX, frameY) of its legacy 80x80 frame. The stream canvas holds
// the classic frame drawn at the member's scale about the feet: frame (40, 80) is canvas
// (MON_STREAM_ANCHOR_U, MON_STREAM_GROUND_V), a frame pixel 1 / spriteScale texels.
static void BillboardPoint(const Gen5Projector *p, BOOL isPlayer, float modelScale, const Gen5SpriteRef *ref,
    float frameX, float frameY, float out[3], float *outQuadH, float *outSpriteScale)
{
    float spriteScale = (ref != NULL && ref->valid) ? ref->spriteScale : (isPlayer ? 1.75f : 1.0f);
    float col = (float)MON_STREAM_ANCHOR_U + (frameX - 40.0f) / spriteScale;
    float row = (float)MON_STREAM_GROUND_V + (frameY - 80.0f) / spriteScale;

    BillboardCanvasPoint(p, isPlayer, modelScale, ref, col, row, out, outQuadH, outSpriteScale);
}

// The billboard point of a battler's particle position: where it is in the legacy sprite's frame
static void LegacyRefPoint(const Gen5Projector *p, BOOL isPlayer, float modelScale, const Gen5SpriteRef *ref, float out[3])
{
    int yOffset = (ref != NULL && ref->valid) ? ref->yOffset : 0;
    float frameX, frameY;

    if (isPlayer) {
        frameX = LEGACY_PARTICLE_PLAYER_X - BATTLER_POS_SOLO_PLAYER_X + 40.0f;
        frameY = LEGACY_PARTICLE_PLAYER_Y - (float)(BATTLER_POS_SOLO_PLAYER_Y + yOffset) + 40.0f;
    } else {
        frameX = LEGACY_PARTICLE_ENEMY_X - BATTLER_POS_SOLO_ENEMY_X + 40.0f;
        frameY = LEGACY_PARTICLE_ENEMY_Y - (float)(BATTLER_POS_SOLO_ENEMY_Y + yOffset) + 40.0f;
    }

    BillboardPoint(p, isPlayer, modelScale, ref, frameX, frameY, out, NULL, NULL);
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
    float quadH, spriteScale, w[3], nx, ny, depth, qx, qy, step;

    map->valid = FALSE;

    if (cf->valid) {
        BillboardCanvasPoint(p, isPlayer, modelScale, ref, cf->centreU, cf->centreV, w, &quadH, &spriteScale);
        step = cf->step;
    } else {
        BillboardPoint(p, isPlayer, modelScale, ref, 40.0f, 40.0f, w, &quadH, &spriteScale);
        step = 1.0f / spriteScale;
    }

    if (!ProjectorPoint(p, w, &nx, &ny, &depth)) {
        return;
    }

    // 2D pixels per canvas texel (quadH / 96 world units both ways)
    qy = quadH * p->fy / depth;
    qx = (quadH / 96.0f) * p->fx / depth * (width2D * 0.5f);

    map->x = (nx + 1.0f) * 0.5f * width2D;
    map->y = (1.0f - ny) * 0.5f * 192.0f;
    map->scaleX = qx * step;
    map->scaleY = qy * step;
    map->moveX = qx / spriteScale;
    map->moveY = qy / spriteScale;
    map->valid = (map->scaleX > 0.05f && map->scaleX < 8.0f && map->scaleY > 0.05f && map->scaleY < 8.0f) ? TRUE : FALSE;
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
    float m[6];
    float scaleP = SINGLE_PLAYER_MON_SCALE * sG5.scaleMul[0] * sG5.restPlayerScale;
    float scaleE = SINGLE_ENEMY_MON_SCALE * sG5.scaleMul[1];
    float aspect = (frame->camAspect > 0.25f) ? frame->camAspect : 0.25f;
    BOOL okP, okE;

    sG5.remapValid = FALSE;
    sG5.copyMap[0].valid = FALSE;
    sG5.copyMap[1].valid = FALSE;

    // Doubles keep the legacy positions
    if (sG5.isDoubles) {
        return;
    }

    ProjectorSetup(&now, frame->camEye, frame->camTarget, frame->camFovDeg, frame->camAspect);
    now.shift[0] = frame->camShift[0];
    now.shift[1] = frame->camShift[1];
    {
        int i;
        for (i = 0; i < 2; ++i) {
            BOOL isPlayer = frame->battlers[i].isPlayer ? TRUE : FALSE;
            UpdateCopyMap(&now, i, isPlayer, isPlayer ? scaleP : scaleE, BattleHud_IsWidePixelMode() ? 342.0f : 256.0f);
        }
    }
    LegacyRefPoint(&now, TRUE, scaleP, &sG5.spriteRef[0], refP);
    LegacyRefPoint(&now, FALSE, scaleE, &sG5.spriteRef[1], refE);
    okP = ProjectorPoint(&now, refP, &pX, &pY, &pD);
    okE = ProjectorPoint(&now, refE, &eX, &eY, &eD);

    if (okP && okE && pD >= REMAP_MIN_FIT_DEPTH && eD >= REMAP_MIN_FIT_DEPTH && !(sG5.moveCamOnTarget && sG5.awayFromHome)) {
        // Both battlers well in view: the similarity through both battlers' particle positions,
        // for an effect that crosses the field (the foe's attack at home). It maps both exactly
        // with no stretch (a per-axis fit stretched the effects ~1.8x vertically at the resting
        // view); its rotation follows the line between the two pads.
        const float lP[2] = { LEGACY_PLAYER_NDC_X, LEGACY_PLAYER_NDC_Y };
        const float lE[2] = { LEGACY_ENEMY_NDC_X, LEGACY_ENEMY_NDC_Y };
        const float vP[2] = { pX, pY };
        const float vE[2] = { eX, eY };

        SimilarityFit(aspect, lP, lE, vP, vE, m);
        int anchor = sG5.remapAnchor;

        if (anchor >= 0 && anchor < 2 && sG5.copyMap[anchor].valid) {
            // An effect centred on one battler (a status move on its user, a secondary
            // animation): no rotation, the battler's own billboard scale, exact at its particle
            // position. The similarity's rotation (~20 degrees at the resting view, from the
            // steeper line between the Gen 5 pads) tilts swords, rings and glints visibly.
            const float *la = IsPlayerBattler(anchor) ? lP : lE;
            const float *va = IsPlayerBattler(anchor) ? vP : vE;
            float unit = sG5.copyMap[anchor].moveY / 96.0f; // display units per legacy pixel

            m[0] = unit * 128.0f / aspect;
            m[1] = 0.0f;
            m[2] = va[0] - m[0] * la[0];
            m[3] = 0.0f;
            m[4] = unit * 96.0f;
            m[5] = va[1] - m[4] * la[1];
        }
    } else {
        // The move close-up on the target (the attacker is beside or behind the camera): a
        // similarity about the target at its billboard's own scale, so the effect lands on it
        // in proportion to it. The switch from the fit happens as the move starts, before its
        // effects.
        BOOL onPlayer = (sG5.moveCamOnTarget && sG5.moveDefender >= 0 && IsPlayerBattler(sG5.moveDefender)) ? TRUE : FALSE;
        float fX = onPlayer ? pX : eX, fY = onPlayer ? pY : eY, fD = onPlayer ? pD : eD;
        float lX = onPlayer ? LEGACY_PLAYER_NDC_X : LEGACY_ENEMY_NDC_X;
        float lY = onPlayer ? LEGACY_PLAYER_NDC_Y : LEGACY_ENEMY_NDC_Y;
        float quadH, spriteScale, unit, w[3];

        if (onPlayer ? !okP : !okE) {
            return;
        }

        // A legacy pixel is a frame pixel of the copy: 1 / spriteScale canvas texels of quadH / 96
        BillboardPoint(&now, onPlayer, onPlayer ? scaleP : scaleE, &sG5.spriteRef[onPlayer ? 0 : 1], 40.0f, 40.0f, w, &quadH, &spriteScale);
        unit = quadH / 96.0f / spriteScale / fD;
        m[0] = unit * now.fx * 128.0f;
        m[1] = 0.0f;
        m[3] = 0.0f;
        m[4] = unit * now.fy * 96.0f;
        m[2] = fX - m[0] * lX;
        m[5] = fY - m[4] * lY;
    }

    if (!(m[0] > 0.05f && m[0] < 8.0f && m[4] > 0.05f && m[4] < 8.0f && fabsf(m[1]) < 8.0f && fabsf(m[3]) < 8.0f
            && fabsf(m[2]) < 16.0f && fabsf(m[5]) < 16.0f)) {
        return;
    }

    memcpy(sG5.remap, m, sizeof(sG5.remap));
    sG5.remapValid = TRUE;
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

    ProjectorSetup(&now, frame->camEye, frame->camTarget, frame->camFovDeg, frame->camAspect);

    for (i = 0; i < 2; ++i) {
        SIM_Battle3DBattler *b = &frame->battlers[i];
        float dx = sG5.legacyOffset[i][0], dy = sG5.legacyOffset[i][1];
        float quadH, spriteScale, unit, w[3];
        BOOL isPlayer = b->isPlayer ? TRUE : FALSE;

        if ((dx == 0.0f && dy == 0.0f) || !b->visible) {
            continue;
        }

        BillboardPoint(&now, isPlayer, b->modelScale > 0.01f ? b->modelScale : 1.0f, &sG5.spriteRef[i], 40.0f, 40.0f, w,
            &quadH, &spriteScale);
        unit = quadH / 96.0f / spriteScale;
        b->worldX += (now.right[0] * dx - now.bbUp[0] * dy) * unit;
        b->worldY += (now.right[1] * dx - now.bbUp[1] * dy) * unit;
        b->worldZ += (now.right[2] * dx - now.bbUp[2] * dy) * unit;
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

BOOL BattleGen5Cam_GetCopyMap(int battler, BattleGen5CopyMap *out)
{
    if (battler < 0 || battler >= 2 || !sG5.copyMap[battler].valid || sG5.isDoubles || !BattleGen5Cam_IsDriving()) {
        return FALSE;
    }

    *out = sG5.copyMap[battler];
    return TRUE;
}

BOOL BattleGen5Cam_GetLegacyRemap(float out[6])
{
    if (!sG5.remapValid || !BattleGen5Cam_IsDriving()) {
        return FALSE;
    }

    memcpy(out, sG5.remap, sizeof(sG5.remap));
    return TRUE;
}

// ---- Adaptive resting framing ----
//
// The resting view (command menu, messages at home, the idle drift) is fitted to each matchup
// once the battlers have settled (after the intro, a switch, a form change): a small search over
// the zoom, a target shift along the camera's right / up, a yaw of the eye about the target and
// (when the foe would stay behind the player) a raise of the eye finds the pose closest to the
// default rest (CAMERA_DEFAULT at GEN5_REST_ZOOM) where
//   - the foe is clear of every HUD element (the healthboxes, the HD buttons / party strip or the
//     pixel command menu, and the text strip),
//   - the top half of the player's back sprite is clear of them too,
//   - neither sprite crosses the side edges (the player may leave through the bottom),
//   - the player's back sprite, drawn in front, leaves the foe in view (REST_OCC_*).
// When nothing satisfies all of it (huge foes) the least covered pose wins, the foe's upper rows
// weighted most. The sprites are the renderer's opaque cells (SIM_Battle3D_GetGen5Debug: 16 x 12
// over the sprite canvas) placed with the renderer's own billboard and projection, as the test
// suite measures them (src/port/headless_inspect_gen5.c). The fit eases in with the resting zoom
// and rides on top of the idle drift, whose segments are scaled down to poses that keep the foe in
// view (IdleDriftScale); the intro / send-out shots and the move close-up keep the
// battle.gif framing (blend 0).

#define REST_CANVAS_H 192.0f
#define REST_WIDE_W 342.0f
// Clearance kept around the HUD (canvas pixels): the healthboxes bob a pixel, the sprite cells
// are coarse, and the idle drift moves the view a little
#define REST_HUD_MARGIN 2.0f
#define REST_CELLS_WAIT 0.25f // s, the longest a fit waits for a battler's first drawn cells
#define REST_FIT_TAU 0.15f // s, the ease from one fit to the next (a new animation frame, a switch at rest)

// The BW composition on the wide screen (owner request 2026-12-06: the player's mon almost in the
// bottom-left corner, the BW camera angle; battle.gif 456-520): CAMERA_DEFAULT's view direction
// and field of view, the player's spot moved REST_PLAYER_X canvas px left of where CAMERA_DEFAULT
// puts it (its feet at x ~45 of 342, y ~170: just under the text strip's top) and the foe's
// REST_FOE_X left (x ~200: clear of the player's healthbox and the HD buttons). A camera
// translation along its right gives the parallax between the two, a lens shift the rest. The
// player's billboard is drawn at REST_PLAYER_SCALE: with the spot's depth, battle.gif's back
// sprite size (Chimchar 0.37 of the screen tall, 1.8x Starly).
#define REST_PLAYER_X (-32.0f)
#define REST_PLAYER_Y 0.0f
#define REST_FOE_X (-28.0f)
#define REST_FOE_Y 0.0f
#define REST_PLAYER_SCALE 0.92f
// The search box around it (canvas px from the default composition; the player's scale)
#define REST_ZOOM_MAX 1.15f // only for a foe too big for the free space
#define REST_PX_LEFT 110.0f // the player slides further into the corner (a big back sprite)
#define REST_PX_RIGHT 30.0f
#define REST_PY_UP 60.0f // up: a small back sprite would sit under the text strip
#define REST_PY_DOWN 50.0f
#define REST_FX_RANGE 30.0f
#define REST_FY_UP 25.0f
#define REST_FY_DOWN 30.0f
#define REST_SCALE_MIN 0.60f // a huge back sprite shrinks before it hides the foe
#define REST_SCALE_MAX 1.0f // a small one may grow to the perspective size
// The player's back sprite may leave through the bottom and, up to this share of it, the left
#define REST_PLAYER_LEFT_FREE 0.30f
// ... and the text strip may cover this share of its top half (the suite allows half)
#define REST_PLAYER_STRIP_FREE 0.33f
// Player-over-foe occlusion (RestCellOcclusion: the foe's cells under the player's, every frame's,
// the foe's upper half weighted double): the resting fit pays REST_OCC_LOW_WEIGHT per unit above
// REST_OCC_FREE, below the foe's HUD coverage (100 per unit: the suite fails 3% of the foe under
// the HUD but only 10% behind the player), and REST_OCC_HIGH_WEIGHT more per unit above
// REST_OCC_HIGH: a foe mostly hidden costs more than any HUD trade, a huge back sprite that only
// brushes the foe isn't traded for a foe under the healthboxes. The idle drift keeps it under
// REST_DRIFT_OCC_MAX (or the fit's own, when nothing clears it).
#define REST_OCC_FREE 0.01f
#define REST_OCC_HIGH 0.08f
#define REST_OCC_LOW_WEIGHT 60.0f
#define REST_OCC_HIGH_WEIGHT 600.0f
#define REST_DRIFT_OCC_MAX 0.04f
// The HUD / edge cost the idle drift may add to the fit's (RestEvalPose, ~1 per % covered)
#define REST_DRIFT_HUD_SLACK 1.0f

typedef struct Gen5HudRect {
    float x, y, w, h;
    int rightAnchored; // x is measured on the 342-wide canvas from its right edge
} Gen5HudRect;

// The HUD at the command menu, in the 342 x 192 wide canvas (inspect gen5 rects; the healthboxes
// as their opaque parts). Platinum healthboxes: the player's top-right (it bobs 20-22), the
// foe's top-left; the BW2 text strip rows 18-23.
static const Gen5HudRect kRestHudCommon[] = {
    { 231.0f, 20.0f, 111.0f, 44.0f, 1 }, // healthbox 0 (player), body
    { 214.0f, 34.0f, 17.0f, 16.0f, 1 }, // healthbox 0, the pointer on its left
    { 0.0f, 18.0f, 117.0f, 33.0f, 0 }, // healthbox 1 (foe), body
    { 117.0f, 30.0f, 6.0f, 16.0f, 0 }, // healthbox 1, the pointer on its right
    { 123.0f, 38.0f, 5.0f, 8.0f, 0 },
};
#define REST_HUD_STRIP_Y 144.0f
// HD HUD (fx_hudhd): the party strip over the command buttons
static const Gen5HudRect kRestHudHD[] = {
    { 244.0f, 68.0f, 92.0f, 12.0f, 1 },
    { 248.0f, 74.0f, 86.0f, 112.0f, 1 },
};
// ... and in a trainer battle the foe's party strip under its healthbox
static const Gen5HudRect kRestHudHDTrainer[] = {
    { 6.0f, 54.0f, 90.0f, 12.0f, 0 },
};
// Pixel HUD: the command menu window
static const Gen5HudRect kRestHudPixel[] = {
    { 248.0f, 88.0f, 94.0f, 104.0f, 1 },
};

#define REST_MAX_HUD 8

typedef struct Gen5RestGrid {
    unsigned short occ[12];
    unsigned char runs[12][8][2]; // the occupied columns of each row as runs [first, last + 1)
    int numRuns[12];
    int rows[12], numRows;
} Gen5RestGrid;

typedef struct Gen5RestShape {
    float footFrac; // the billboard's bottom edge is this share of its height below the feet
    Gen5RestGrid all; // every frame's cells
    Gen5RestGrid top; // every frame's top half
} Gen5RestShape;

typedef struct Gen5RestScene {
    float canvasW;
    float aspect;
    int numHud;
    float hud[REST_MAX_HUD][4]; // x0, y0, x1, y1 grown by the margin
    float stripY;
    // Per battler (0 player, 1 foe): the pad, the altitude and the billboard size at scale 1
    BOOL have[2];
    float base[2][3];
    float elev[2];
    float quadW[2], quadH[2];
    int numShapes[2];
    Gen5RestShape shape[2][REST_MAX_SHAPES];
} Gen5RestScene;

// The scene of the last fit (StepRestFraming), for the idle drift's checks (IdleDriftScale)
static Gen5RestScene sRestScene;

static const float kRestDefault[REST_PRM_COUNT] = { 1.0f, REST_PLAYER_X, REST_PLAYER_Y, REST_FOE_X, REST_FOE_Y, REST_PLAYER_SCALE };

static float RestDefault(int k)
{
    return kRestDefault[k];
}

static int PopCount16(unsigned v)
{
    int n = 0;
    while (v) {
        v &= v - 1;
        n++;
    }
    return n;
}

static float FovForZoom(float fovDeg, float zoom);

// The camera of a resting pose, each part scaled by blend: the base pose's view direction kept,
// the field of view widened by the zoom, and the eye and target moved along the camera's right /
// up (tr) with a lens shift (shift, NDC) such that the player's pad moves (PX, PY) canvas pixels
// and the foe's (FX, FY) from where the base pose (at that zoom) puts them. The translation moves
// the near pad more than the far one (parallax); the shift moves both alike.
static void RestPose(const float baseEye[3], const float baseTgt[3], const float prm[REST_PRM_COUNT], float blend,
    float aspect, float eye[3], float tgt[3], float *zoom, float shift[2], float *playerScale)
{
    Gen5Projector p;
    float canvasW = REST_CANVAS_H * (aspect > 0.25f ? aspect : 0.25f);
    float zP = 0.0f, zF = 0.0f, inv, nPx, nPy, nFx, nFy, tx, ty;
    int k;

    *zoom = 1.0f + (prm[REST_PRM_ZOOM] - 1.0f) * blend;
    *playerScale = 1.0f + (prm[REST_PRM_SCALE] - 1.0f) * blend;
    ProjectorSetup(&p, baseEye, baseTgt, FovForZoom(26.0f, *zoom), aspect);
    for (k = 0; k < 3; ++k) {
        zP += (kSinglePlayerPos[k] - baseEye[k]) * p.fwd[k];
        zF += (kSingleEnemyPos[k] - baseEye[k]) * p.fwd[k];
    }
    zP = zP > 1.0f ? zP : 1.0f;
    zF = zF > zP + 1.0f ? zF : zP + 1.0f;
    inv = 1.0f / zP - 1.0f / zF;
    nPx = prm[REST_PRM_PX] * blend * 2.0f / canvasW;
    nFx = prm[REST_PRM_FX] * blend * 2.0f / canvasW;
    nPy = -prm[REST_PRM_PY] * blend * 2.0f / REST_CANVAS_H;
    nFy = -prm[REST_PRM_FY] * blend * 2.0f / REST_CANVAS_H;
    // a point at depth z moves by -t * f / z + shift
    tx = -(nPx - nFx) / (p.fx * inv);
    ty = -(nPy - nFy) / (p.fy * inv);
    shift[0] = nFx + tx * p.fx / zF;
    shift[1] = nFy + ty * p.fy / zF;
    for (k = 0; k < 3; ++k) {
        float d = p.right[k] * tx + p.up[k] * ty;
        eye[k] = baseEye[k] + d;
        tgt[k] = baseTgt[k] + d;
    }
}

static float FovForZoom(float fovDeg, float zoom)
{
    float halfRad = fovDeg * 0.5f * (PI_F / 180.0f);
    return 2.0f * atanf(tanf(halfRad) * zoom) * (180.0f / PI_F);
}

static void RestSceneHud(Gen5RestScene *sc, const Gen5HudRect *r, int n)
{
    int i;
    for (i = 0; i < n && sc->numHud < REST_MAX_HUD; ++i) {
        float x = r[i].rightAnchored ? r[i].x - (REST_WIDE_W - sc->canvasW) : r[i].x;
        float *o = sc->hud[sc->numHud++];
        o[0] = x - REST_HUD_MARGIN;
        o[1] = r[i].y - REST_HUD_MARGIN;
        o[2] = x + r[i].w + REST_HUD_MARGIN;
        o[3] = r[i].y + r[i].h + REST_HUD_MARGIN;
    }
}

static void RestGridSetup(Gen5RestGrid *g, const unsigned short occ[12])
{
    int r;

    memset(g, 0, sizeof(*g));
    memcpy(g->occ, occ, sizeof(g->occ));
    for (r = 0; r < 12; ++r) {
        int c = 0;
        if (occ[r]) {
            g->rows[g->numRows++] = r;
        }
        while (c < 16 && g->numRuns[r] < 8) {
            int c0;
            while (c < 16 && !(occ[r] >> c & 1)) {
                c++;
            }
            if (c >= 16) {
                break;
            }
            c0 = c;
            while (c < 16 && (occ[r] >> c & 1)) {
                c++;
            }
            g->runs[r][g->numRuns[r]][0] = (unsigned char)c0;
            g->runs[r][g->numRuns[r]][1] = (unsigned char)c;
            g->numRuns[r]++;
        }
    }
}

static BOOL RestSceneSetup(Gen5RestScene *sc, const SIM_Battle3DFrame *frame)
{
    int i;

    memset(sc, 0, sizeof(*sc));
    sc->aspect = (frame->camAspect > 0.25f) ? frame->camAspect : 0.25f;
    sc->canvasW = REST_CANVAS_H * sc->aspect;
    RestSceneHud(sc, kRestHudCommon, (int)NELEMS(kRestHudCommon));
    if (BattleHud_IsHdMode()) {
        RestSceneHud(sc, kRestHudHD, (int)NELEMS(kRestHudHD));
        if (sG5.isTrainerBattle) {
            RestSceneHud(sc, kRestHudHDTrainer, (int)NELEMS(kRestHudHDTrainer));
        }
    } else {
        RestSceneHud(sc, kRestHudPixel, (int)NELEMS(kRestHudPixel));
    }
    sc->stripY = REST_HUD_STRIP_Y - REST_HUD_MARGIN;

    for (i = 0; i < 2; ++i) {
        const Gen5RestSprite *rs = &sG5.rest.sprite[i];
        BOOL isPlayer = (i == 0) ? TRUE : FALSE;
        const float *pad = isPlayer ? kSinglePlayerPos : kSingleEnemyPos;
        float modelScale = isPlayer ? SINGLE_PLAYER_MON_SCALE : SINGLE_ENEMY_MON_SCALE;
        float s = rs->spriteScale < 0.75f ? 0.75f : (rs->spriteScale > 1.25f ? 1.25f : rs->spriteScale);
        int n, footRow;

        if (!rs->valid || rs->texW <= 0 || rs->texH <= 0) {
            continue;
        }
        // fx_battle_gen5.cpp's mon billboard at the resting scale (scaleMul 1, the player's
        // billboard scale 1: RestEvalPose scales it)
        sc->quadH[i] = 4.45f * modelScale * (isPlayer ? 1.06f : 0.94f) * s;
        sc->quadW[i] = sc->quadH[i] * (float)rs->texW / (float)rs->texH;
        sc->base[i][0] = pad[0];
        sc->base[i][1] = pad[1];
        sc->base[i][2] = pad[2];
        sc->elev[i] = ElevationWorld(i, isPlayer, modelScale);
        for (n = 0; n < rs->numShapes; ++n) {
            Gen5RestShape *sh = &sc->shape[i][sc->numShapes[i]];
            footRow = rs->shapeFootRow[n] < 1 ? 1 : (rs->shapeFootRow[n] > rs->texH ? rs->texH : rs->shapeFootRow[n]);
            sh->footFrac = 1.0f - (float)footRow / (float)rs->texH;
            RestGridSetup(&sh->all, rs->shapes[n]);
            {
                // An idle animation moves the top half by a cell now and then (a bob, a squash, a wing
                // beat) and its first such frame may come only at the command menu: for an animated
                // sprite keep a cell of room above and below
                unsigned short top[12];
                int r;
                for (r = 0; r < 12; ++r) {
                    top[r] = rs->tops[n][r];
                    if (rs->animated[n]) {
                        top[r] |= (r > 0 ? rs->tops[n][r - 1] : 0) | (r < 11 ? rs->tops[n][r + 1] : 0);
                    }
                }
                RestGridSetup(&sh->top, top);
            }
            if (sh->all.numRows > 0) {
                sc->numShapes[i]++;
            }
        }
        if (sc->numShapes[i] == 0) {
            continue;
        }
        sc->have[i] = TRUE;
    }
    return (sc->have[0] || sc->have[1]) ? TRUE : FALSE;
}

// The screen bounding box (canvas pixels) of a battler's billboard quad under a camera, the
// billboard at scale sc1
static BOOL RestQuadRect(const Gen5RestScene *sc, const Gen5Projector *p, int i, const Gen5RestShape *sh, float sc1, float out[4])
{
    float baseY = sc->base[i][1] + sc->elev[i] * sc1 - sh->footFrac * sc->quadH[i] * sc1;
    int u, v;
    out[0] = out[1] = 1e9f;
    out[2] = out[3] = -1e9f;
    for (u = 0; u < 2; ++u) {
        for (v = 0; v < 2; ++v) {
            float side = ((float)u - 0.5f) * sc->quadW[i] * sc1;
            float hgt = (float)(1 - v) * sc->quadH[i] * sc1;
            float w[3], nx, ny, depth, x, y;
            int k;
            for (k = 0; k < 3; ++k) {
                w[k] = (k == 1 ? baseY : sc->base[i][k]) + p->right[k] * side + p->bbUp[k] * hgt;
            }
            if (!ProjectorPoint(p, w, &nx, &ny, &depth)) {
                return FALSE;
            }
            x = (nx + 1.0f) * 0.5f * sc->canvasW;
            y = (1.0f - ny) * 0.5f * REST_CANVAS_H;
            out[0] = x < out[0] ? x : out[0];
            out[1] = y < out[1] ? y : out[1];
            out[2] = x > out[2] ? x : out[2];
            out[3] = y > out[3] ? y : out[3];
        }
    }
    return TRUE;
}

static float Overlap1D(float a0, float a1, float b0, float b1)
{
    float lo = a0 > b0 ? a0 : b0, hi = a1 < b1 ? a1 : b1;
    return hi > lo ? hi - lo : 0.0f;
}

// Covered fraction of a grid of a battler's cells by the HUD; rows in the upper third weigh
// rowWeight. outEdge: the share outside the view (bottomFree: not counting below it; outLeft,
// when given: the share left of it, not counted in outEdge)
static float RestCoverage(const Gen5RestScene *sc, const Gen5RestGrid *sh, const float q[4], float rowWeight,
    BOOL withStrip, float *outStrip, float *outEdge, BOOL bottomFree, float *outLeft)
{
    float cw = (q[2] - q[0]) / 16.0f, ch = (q[3] - q[1]) / 12.0f;
    float covered = 0.0f, total = 0.0f, strip = 0.0f, edge = 0.0f, left = 0.0f;
    float viewX0 = outLeft != NULL ? -1e9f : 0.0f;
    int ri, k, c;

    for (ri = 0; ri < sh->numRows; ++ri) {
        int r = sh->rows[ri];
        unsigned bits = sh->occ[r];
        float y0 = q[1] + (float)r * ch, y1 = y0 + ch;
        float wgt = (ri * 3 < sh->numRows) ? rowWeight : 1.0f;
        float rowArea = cw * ch * (float)PopCount16(bits);
        float rowCover = 0.0f, rowStrip = 0.0f, rowIn = 0.0f, rowLeft = 0.0f;
        float vy = Overlap1D(y0, y1, 0.0f, bottomFree ? 1e9f : REST_CANVAS_H);

        // A run of cells: its x overlap with a rect is the sum of its cells' overlaps
        for (c = 0; c < sh->numRuns[r]; ++c) {
            float x0 = q[0] + (float)sh->runs[r][c][0] * cw;
            float x1 = q[0] + (float)sh->runs[r][c][1] * cw;
            for (k = 0; k < sc->numHud; ++k) {
                const float *h = sc->hud[k];
                float oy = Overlap1D(y0, y1, h[1], h[3]);
                if (oy > 0.0f) {
                    rowCover += Overlap1D(x0, x1, h[0], h[2]) * oy;
                }
            }
            rowIn += Overlap1D(x0, x1, viewX0, sc->canvasW) * vy;
            rowLeft += Overlap1D(x0, x1, -1e9f, 0.0f) * ch;
        }
        if (withStrip) {
            rowStrip = rowArea / ch * Overlap1D(y0, y1, sc->stripY, 1e9f);
        }
        covered += wgt * (rowCover + rowStrip);
        strip += wgt * rowStrip;
        edge += wgt * (rowArea - rowIn);
        left += wgt * rowLeft;
        total += wgt * rowArea;
    }
    if (outLeft != NULL) {
        *outLeft = total > 1e-4f ? left / total : 0.0f;
    }
    if (total <= 1e-4f) {
        *outStrip = 0.0f;
        *outEdge = 0.0f;
        return 0.0f;
    }
    *outStrip = strip / total;
    *outEdge = edge / total;
    return covered / total;
}

// The foe's opaque cells (q1, its grid) under the player's (q0): the covered share of the foe,
// the upper half of its rows weighted double (the face reads first)
static float RestCellOcclusion(const Gen5RestGrid *foe, const float q1[4], const Gen5RestGrid *pl, const float q0[4])
{
    float cw1 = (q1[2] - q1[0]) / 16.0f, ch1 = (q1[3] - q1[1]) / 12.0f;
    float cw0 = (q0[2] - q0[0]) / 16.0f, ch0 = (q0[3] - q0[1]) / 12.0f;
    float covered = 0.0f, total = 0.0f;
    int ri, rj, a, b;

    for (ri = 0; ri < foe->numRows; ++ri) {
        int r = foe->rows[ri];
        float y0 = q1[1] + (float)r * ch1, y1 = y0 + ch1;
        float wgt = (ri * 2 < foe->numRows) ? 2.0f : 1.0f;
        float rowCover = 0.0f;
        total += wgt * cw1 * ch1 * (float)PopCount16(foe->occ[r]);
        for (rj = 0; rj < pl->numRows; ++rj) {
            int r0 = pl->rows[rj];
            float oy = Overlap1D(y0, y1, q0[1] + (float)r0 * ch0, q0[1] + (float)(r0 + 1) * ch0);
            if (oy <= 0.0f) {
                continue;
            }
            for (a = 0; a < foe->numRuns[r]; ++a) {
                float x0 = q1[0] + (float)foe->runs[r][a][0] * cw1, x1 = q1[0] + (float)foe->runs[r][a][1] * cw1;
                for (b = 0; b < pl->numRuns[r0]; ++b) {
                    rowCover += oy * Overlap1D(x0, x1, q0[0] + (float)pl->runs[r0][b][0] * cw0, q0[0] + (float)pl->runs[r0][b][1] * cw0);
                }
            }
        }
        covered += wgt * rowCover;
    }
    return total > 1e-4f ? covered / total : 0.0f;
}

// A resting pose (base pose + prm) as the player sees it: the HUD / edge cost of the foe and of
// the player's top half (each battler's worst foot row) and the worst player-over-foe occlusion.
// FALSE when a sprite is behind the near plane.
static BOOL sRestDebugLog; // DZ_GEN5_TIMING: RestEvalPose logs its parts

static BOOL RestEvalPose(const Gen5RestScene *sc, const float baseEye[3], const float baseTgt[3], const float prm[REST_PRM_COUNT],
    float *outHud, float *outOcc)
{
    float eye[3], tgt[3], zoom, shift[2], k, strip, edge, hud = 0.0f, occ = 0.0f;
    float q0[REST_MAX_SHAPES][4], q1[REST_MAX_SHAPES][4];
    Gen5Projector p;
    int n, m;

    RestPose(baseEye, baseTgt, prm, 1.0f, sc->aspect, eye, tgt, &zoom, shift, &k);
    ProjectorSetup(&p, eye, tgt, FovForZoom(26.0f, zoom), sc->aspect);
    p.shift[0] = shift[0];
    p.shift[1] = shift[1];

    if (sc->have[1]) {
        float worst = 0.0f;
        for (n = 0; n < sc->numShapes[1]; ++n) {
            const Gen5RestShape *sh = &sc->shape[1][n];
            float c;
            if (!RestQuadRect(sc, &p, 1, sh, 1.0f, q1[n])) {
                return FALSE;
            }
            c = 100.0f * RestCoverage(sc, &sh->all, q1[n], 2.0f, TRUE, &strip, &edge, FALSE, NULL);
            if (sRestDebugLog) {
                fprintf(stderr, "[gen5-timing]   foe shape %d rect (%.0f,%.0f)-(%.0f,%.0f) cover %.2f strip %.3f edge %.3f\n", n, q1[n][0],
                    q1[n][1], q1[n][2], q1[n][3], c, strip, edge);
            }
            c += 200.0f * strip + 200.0f * edge;
            worst = c > worst ? c : worst;
        }
        hud += worst;
    }
    if (sc->have[0]) {
        float worst = 0.0f;
        for (n = 0; n < sc->numShapes[0]; ++n) {
            const Gen5RestShape *sh = &sc->shape[0][n];
            float edgeAll, left, c;
            if (!RestQuadRect(sc, &p, 0, sh, k, q0[n])) {
                return FALSE;
            }
            c = RestCoverage(sc, &sh->top, q0[n], 1.0f, TRUE, &strip, &edge, TRUE, NULL);
            // the text strip may cover the bottom of the top half (BW crops back sprites at the
            // bottom): up to REST_PLAYER_STRIP_FREE of it
            c = 100.0f * (c - strip) + 100.0f * (strip > REST_PLAYER_STRIP_FREE ? strip - REST_PLAYER_STRIP_FREE : 0.0f);
            // the whole back sprite stays inside the right side and the top; the bottom may crop
            // it, and the left up to REST_PLAYER_LEFT_FREE of it (BW crops big back sprites)
            (void)RestCoverage(sc, &sh->all, q0[n], 1.0f, FALSE, &strip, &edgeAll, TRUE, &left);
            if (sRestDebugLog) {
                fprintf(stderr, "[gen5-timing]   player shape %d rect (%.0f,%.0f)-(%.0f,%.0f) top cover %.2f edge %.3f left %.3f\n", n,
                    q0[n][0], q0[n][1], q0[n][2], q0[n][3], c, edgeAll, left);
            }
            c += 200.0f * edgeAll;
            if (left > REST_PLAYER_LEFT_FREE) {
                c += 100.0f * (left - REST_PLAYER_LEFT_FREE);
            }
            worst = c > worst ? c : worst;
        }
        hud += worst;
    }
    if (sc->have[0] && sc->have[1]) {
        // the player's back sprite is drawn in front of the foe: its cells hide the foe's
        for (n = 0; n < sc->numShapes[1]; ++n) {
            for (m = 0; m < sc->numShapes[0]; ++m) {
                float o;
                if (Overlap1D(q1[n][0], q1[n][2], q0[m][0], q0[m][2]) <= 0.0f
                    || Overlap1D(q1[n][1], q1[n][3], q0[m][1], q0[m][3]) <= 0.0f) {
                    continue;
                }
                o = RestCellOcclusion(&sc->shape[1][n].all, q1[n], &sc->shape[0][m].all, q0[m]);
                occ = o > occ ? o : occ;
            }
        }
    }
    *outHud = hud;
    *outOcc = occ;
    return TRUE;
}

// The cost of a resting pose: HUD coverage of the foe and of the player's top half, the strip on
// the foe, the sprites out of the view and the player's back sprite over the foe, all far above
// the distance from the default composition (the pads' moves on screen, the zoom and the
// player's scale)
static float RestCostOcc(const Gen5RestScene *sc, const float prm[REST_PRM_COUNT], float *outOcc)
{
    float hud, occ, cost, d[REST_PRM_COUNT];
    int k;

    if (!RestEvalPose(sc, HomePos(), HomeTgt(), prm, &hud, &occ)) {
        if (outOcc != NULL) {
            *outOcc = 1.0f;
        }
        return 1e9f;
    }
    cost = hud + (occ > REST_OCC_FREE ? REST_OCC_LOW_WEIGHT * (occ - REST_OCC_FREE) : 0.0f)
        + (occ > REST_OCC_HIGH ? REST_OCC_HIGH_WEIGHT * (occ - REST_OCC_HIGH) : 0.0f);
    for (k = 0; k < REST_PRM_COUNT; ++k) {
        d[k] = prm[k] - RestDefault(k);
    }
    // the player further into the corner costs less than toward the middle
    cost += (d[REST_PRM_PX] < 0.0f ? 0.0005f : 0.002f) * d[REST_PRM_PX] * d[REST_PRM_PX]
        + 0.0008f * d[REST_PRM_PY] * d[REST_PRM_PY]
        + 0.0015f * (d[REST_PRM_FX] * d[REST_PRM_FX] + d[REST_PRM_FY] * d[REST_PRM_FY])
        + 300.0f * d[REST_PRM_ZOOM] * d[REST_PRM_ZOOM] + 60.0f * d[REST_PRM_SCALE] * d[REST_PRM_SCALE];
    if (outOcc != NULL) {
        *outOcc = occ;
    }
    return cost;
}

static const float kRestLo[REST_PRM_COUNT] = { 1.0f, REST_PLAYER_X - REST_PX_LEFT, REST_PLAYER_Y - REST_PY_UP,
    REST_FOE_X - REST_FX_RANGE, REST_FOE_Y - REST_FY_UP, REST_SCALE_MIN };
static const float kRestHi[REST_PRM_COUNT] = { REST_ZOOM_MAX, REST_PLAYER_X + REST_PX_RIGHT, REST_PLAYER_Y + REST_PY_DOWN,
    REST_FOE_X + REST_FX_RANGE, REST_FOE_Y + REST_FY_DOWN, REST_SCALE_MAX };

static void RestClampPrm(float prm[REST_PRM_COUNT])
{
    int k;
    for (k = 0; k < REST_PRM_COUNT; ++k) {
        prm[k] = prm[k] < kRestLo[k] ? kRestLo[k] : (prm[k] > kRestHi[k] ? kRestHi[k] : prm[k]);
    }
}

// The default composition when it clears everything; else a coarse grid over the search box
// (full; else from the last fit), then a few rounds of local refinement at halving steps
static void RestSolve(const Gen5RestScene *sc, BOOL full, float out[REST_PRM_COUNT], float *outCost, float *outOcc)
{
    static const int kSteps[REST_PRM_COUNT] = { 2, 6, 5, 5, 4, 4 };
    float best[REST_PRM_COUNT], bestCost, bestOcc, step[REST_PRM_COUNT];
    int k, round;

    for (k = 0; k < REST_PRM_COUNT; ++k) {
        best[k] = RestDefault(k);
    }
    bestCost = RestCostOcc(sc, best, &bestOcc);
    if (bestCost <= 1e-4f) {
        // the default composition clears every HUD element and the foe: nothing beats it
        memcpy(out, best, sizeof(best));
        *outCost = bestCost;
        *outOcc = bestOcc;
        return;
    }
    if (!full) {
        // Refine the last fit (out): a new frame of an idle animation rarely moves it far
        float o, c = RestCostOcc(sc, out, &o);
        if (c < bestCost) {
            bestCost = c;
            bestOcc = o;
            memcpy(best, out, sizeof(best));
        }
    }

    if (full) {
        int idx[REST_PRM_COUNT], total = 1, n;
        for (k = 0; k < REST_PRM_COUNT; ++k) {
            total *= kSteps[k];
        }
        for (n = 0; n < total; ++n) {
            float prm[REST_PRM_COUNT], c, o;
            int m = n;
            for (k = 0; k < REST_PRM_COUNT; ++k) {
                idx[k] = m % kSteps[k];
                m /= kSteps[k];
                prm[k] = kRestLo[k] + (kRestHi[k] - kRestLo[k]) * (float)idx[k] / (float)(kSteps[k] - 1);
            }
            c = RestCostOcc(sc, prm, &o);
            if (c < bestCost) {
                bestCost = c;
                bestOcc = o;
                memcpy(best, prm, sizeof(best));
            }
        }
    }

    for (k = 0; k < REST_PRM_COUNT; ++k) {
        step[k] = (kRestHi[k] - kRestLo[k]) / (float)(kSteps[k] - 1) * 0.5f;
    }
    for (round = 0; round < 5; ++round) {
        float centre[REST_PRM_COUNT];
        int n, combos = 1;
        for (k = 0; k < REST_PRM_COUNT; ++k) {
            combos *= 3;
        }
        memcpy(centre, best, sizeof(centre));
        for (n = 0; n < combos; ++n) {
            float prm[REST_PRM_COUNT], c, o;
            int m = n;
            for (k = 0; k < REST_PRM_COUNT; ++k) {
                prm[k] = centre[k] + (float)(m % 3 - 1) * step[k];
                m /= 3;
            }
            RestClampPrm(prm);
            c = RestCostOcc(sc, prm, &o);
            if (c < bestCost) {
                bestCost = c;
                bestOcc = o;
                memcpy(best, prm, sizeof(best));
            }
        }
        for (k = 0; k < REST_PRM_COUNT; ++k) {
            step[k] *= 0.5f;
        }
    }

    memcpy(out, best, sizeof(best));
    *outCost = bestCost;
    *outOcc = bestOcc;
}

// Keeps each battler's sprite cells while the view is settled: the union of the renderer's cells
// (and of their top halves) per foot row since the battler last changed (a send-out, a faint,
// another sprite size, scale or altitude)
static void RestTrackSprites(const SIM_Battle3DFrame *frame, BOOL settled)
{
    SIM_Battle3DGen5Debug rd;
    BOOL haveRender;
    unsigned short top[12], topRows;
    int i, r, n, rows, half;

    haveRender = SIM_Battle3D_GetGen5Debug(&rd) ? TRUE : FALSE;
    for (i = 0; i < 2; ++i) {
        Gen5RestSprite *rs = &sG5.rest.sprite[i];
        const SIM_Battle3DBattler *b = &frame->battlers[i];
        const SIM_Battle3DGen5DebugBattler *db = &rd.battlers[i];
        float spriteScale = sG5.spriteRef[i].valid ? sG5.spriteRef[i].spriteScale : ((i == 0) ? 1.75f : 1.0f);
        BOOL any = FALSE;

        // A send-out (until it lands) or a faint starts a new battler; a hidden one (Fly, Dig) keeps
        // its cells
        if ((sG5.sendOut[i].active && !sG5.sendOut[i].landed) || sG5.faintProgress[i] > 0.0f) {
            rs->valid = FALSE;
            continue;
        }
        if (!b->visible || b->alpha <= 0.05f) {
            continue;
        }
        if (!settled || !haveRender || !db->drawn || db->texW <= 0 || db->texH <= 0) {
            continue;
        }
        for (r = 0; r < 12; ++r) {
            any = any || db->occ[r] != 0;
        }
        if (!any) {
            continue;
        }
        if (!rs->valid || rs->texW != db->texW || rs->texH != db->texH
            || fabsf(rs->spriteScale - spriteScale) > 0.01f || rs->elevPx != sG5ElevPx[i]) {
            memset(rs, 0, sizeof(*rs));
            rs->valid = TRUE;
            sG5.rest.needFull = TRUE;
            rs->texW = db->texW;
            rs->texH = db->texH;
            rs->spriteScale = spriteScale;
            rs->elevPx = sG5ElevPx[i];
        }
        // The frame's top half: the upper half of its occupied rows
        memset(top, 0, sizeof(top));
        for (r = 0, rows = 0; r < 12; ++r) {
            rows += db->occ[r] ? 1 : 0;
        }
        for (r = 0, half = (rows + 1) / 2, topRows = 0; r < 12 && half > 0; ++r) {
            if (db->occ[r]) {
                top[r] = db->occ[r];
                topRows |= (unsigned short)(1u << r);
                half--;
            }
        }
        // Its foot row's shape, else a new one, else the nearest foot row's
        for (n = 0; n < rs->numShapes && rs->shapeFootRow[n] != db->footRow; ++n) {
        }
        if (n == rs->numShapes) {
            if (rs->numShapes < REST_MAX_SHAPES) {
                rs->firstTopRows[rs->numShapes] = topRows;
                rs->shapeFootRow[rs->numShapes++] = db->footRow;
            } else {
                int k, bestD = 1 << 30;
                for (k = 0; k < rs->numShapes; ++k) {
                    int dd = abs(rs->shapeFootRow[k] - db->footRow);
                    if (dd < bestD) {
                        bestD = dd;
                        n = k;
                    }
                }
            }
        }
        if (rs->firstTopRows[n] != topRows) {
            rs->animated[n] = TRUE;
        }
        for (r = 0; r < 12; ++r) {
            rs->shapes[n][r] |= db->occ[r];
            rs->tops[n][r] |= top[r];
        }
    }
}

static u32 RestSignature(const SIM_Battle3DFrame *frame)
{
    u32 h = 2166136261u;
    int i, r, n;
#define REST_HASH(v)              \
    do {                          \
        h ^= (u32)(v);            \
        h *= 16777619u;           \
    } while (0)
    REST_HASH(BattleHud_IsHdMode());
    REST_HASH(sG5.isTrainerBattle);
    REST_HASH((int)(frame->camAspect * 1000.0f));
    for (i = 0; i < 2; ++i) {
        const Gen5RestSprite *rs = &sG5.rest.sprite[i];
        REST_HASH(rs->valid);
        if (!rs->valid) {
            continue;
        }
        REST_HASH(rs->numShapes);
        for (n = 0; n < rs->numShapes; ++n) {
            REST_HASH(rs->shapeFootRow[n]);
            REST_HASH(rs->animated[n]);
            for (r = 0; r < 12; ++r) {
                REST_HASH(rs->shapes[n][r]);
                REST_HASH(rs->tops[n][r]);
            }
        }
        REST_HASH(rs->texW);
        REST_HASH(rs->texH);
        REST_HASH((int)(rs->spriteScale * 1000.0f));
        REST_HASH(rs->elevPx);
    }
#undef REST_HASH
    return h;
}

// Every battler on screen has its cells (a fit for one of them only would frame the other badly)
static BOOL RestSpritesReady(const SIM_Battle3DFrame *frame)
{
    int i;
    for (i = 0; i < 2; ++i) {
        const SIM_Battle3DBattler *b = &frame->battlers[i];
        if (b->visible && b->alpha > 0.05f && !sG5.rest.sprite[i].valid) {
            return FALSE;
        }
    }
    return TRUE;
}

// How much of an idle drift segment's offset from home (kfEye / kfTgt) to play, from the current
// pose (fromEye / fromTgt): the largest share whose way there (path; else only the pose it
// reaches), under the resting fit, keeps the
// player's back sprite off the foe (REST_DRIFT_OCC_MAX, or no worse than the fit itself) and the
// HUD / edge cost within REST_DRIFT_HUD_SLACK of the fit's. Doubles, and singles before their
// first fit, play the full drift.
static float IdleDriftScale(const float fromEye[3], const float fromTgt[3], const float kfEye[3], const float kfTgt[3], BOOL path)
{
    static const float kScales[] = { 1.0f, 0.8f, 0.65f, 0.5f, 0.35f, 0.2f, 0.1f };
    static const float kPath[] = { 0.25f, 0.5f, 0.75f, 1.0f };
    const Gen5RestFraming *rf = &sG5.rest;
    float hud0, occ0, occMax, hudMax;
    int i, j, k;

    if (sG5.isDoubles || !sRestSceneValid || !rf->solved || rf->holdDefault) {
        return 1.0f;
    }
    if (!RestEvalPose(&sRestScene, HomePos(), HomeTgt(), rf->fit, &hud0, &occ0)) {
        return 1.0f;
    }
    occMax = occ0 > REST_DRIFT_OCC_MAX ? occ0 : REST_DRIFT_OCC_MAX;
    hudMax = hud0 + REST_DRIFT_HUD_SLACK;
    for (i = 0; i < (int)NELEMS(kScales); ++i) {
        BOOL ok = TRUE;
        float eye[3], tgt[3];
        for (k = 0; k < 3; ++k) {
            eye[k] = HomePos()[k] + (kfEye[k] - HomePos()[k]) * kScales[i];
            tgt[k] = HomeTgt()[k] + (kfTgt[k] - HomeTgt()[k]) * kScales[i];
        }
        for (j = path ? 0 : (int)NELEMS(kPath) - 1; j < (int)NELEMS(kPath) && ok; ++j) {
            float e[3], t[3], hud, occ;
            Vec3Lerp(e, fromEye, eye, kPath[j]);
            Vec3Lerp(t, fromTgt, tgt, kPath[j]);
            ok = RestEvalPose(&sRestScene, e, t, rf->fit, &hud, &occ) && occ <= occMax && hud <= hudMax;
        }
        if (ok) {
            return kScales[i];
        }
        if (sG5.timingLog) {
            float hud, occ;
            RestEvalPose(&sRestScene, eye, tgt, rf->fit, &hud, &occ);
            fprintf(stderr, "[gen5-timing] idle tr=%d sg=%d scale %.2f rejected: end occ %.3f (max %.3f) hud %.2f (max %.2f)\n",
                sG5.idleTrack, sG5.idleSeg, kScales[i], occ, occMax, hud, hudMax);
        }
    }
    return 0.0f;
}

// Would the ease from the current resting pose (from) to a new fit (to), about this frame's
// camera, put the foe behind the player's back sprite on the way (and not at its end)?
static BOOL RestEaseHidesFoe(const Gen5RestScene *sc, const float baseEye[3], const float baseTgt[3],
    const float from[REST_PRM_COUNT], const float to[REST_PRM_COUNT])
{
    float hud, occEnd, lim;
    int j, k;

    if (!RestEvalPose(sc, baseEye, baseTgt, to, &hud, &occEnd)) {
        return FALSE;
    }
    lim = (occEnd > REST_OCC_HIGH ? occEnd : REST_OCC_HIGH) + 0.02f;
    for (j = 1; j < 8; ++j) {
        float prm[REST_PRM_COUNT], occ;
        for (k = 0; k < REST_PRM_COUNT; ++k) {
            prm[k] = from[k] + (to[k] - from[k]) * (float)j / 8.0f;
        }
        if (RestEvalPose(sc, baseEye, baseTgt, prm, &hud, &occ) && occ > lim) {
            return TRUE;
        }
    }
    return FALSE;
}

// Eases the resting framing in (rest) or out, refits it when the settled sprites change, and
// applies it to this frame's camera
static void StepRestFraming(SIM_Battle3DFrame *frame, BOOL rest)
{
    Gen5RestFraming *rf = &sG5.rest;
    float goal = rest ? 1.0f : 0.0f;
    float tau = rest ? GEN5_REST_ZOOM_TAU_OUT : GEN5_REST_ZOOM_TAU_IN;
    float a = 1.0f - expf(-sG5.dt / tau);
    float eye[3], tgt[3], zoom, shift[2], playerScale;
    BOOL sendOutRunning = FALSE, easing = FALSE;
    int k;

    for (k = 0; k < SIM_BATTLE3D_MAX_BATTLERS; ++k) {
        sendOutRunning = sendOutRunning || (sG5.sendOut[k].active && !sG5.sendOut[k].landed);
    }
    if (!rf->haveCur) {
        for (k = 0; k < REST_PRM_COUNT; ++k) {
            rf->cur[k] = rf->fit[k] = RestDefault(k);
        }
        rf->haveCur = TRUE;
    }

    // The cells are gathered from the landing on (the intro's last shots show the idle animation
    // too), outside move animations
    RestTrackSprites(frame, !frame->moveAnimActive && sG5.phase != GEN5_PHASE_FAINT);
    // A battler the renderer never draws (no sprite) must not hold the fit back for long
    // (a send-out keeps the last fit until its battler has landed: the player's settle swoop starts
    // SETTLE_DELAY later and lands on the new fit)
    rf->waitCells = (rest && !sendOutRunning && !RestSpritesReady(frame)) ? rf->waitCells + sG5.dt : 0.0f;
    if (rest && !sendOutRunning && (RestSpritesReady(frame) || rf->waitCells > REST_CELLS_WAIT)) {
        u32 sig = RestSignature(frame);
        if (!rf->solved || sig != rf->sig) {
            Gen5RestScene *sc = &sRestScene;
            rf->sig = sig;
            sRestSceneValid = RestSceneSetup(sc, frame);
            sG5.idleReplan = TRUE;
            if (sRestSceneValid) {
                clock_t c0 = clock();
                float o = 1.0f, c = rf->solved && !rf->needFull ? RestCostOcc(sc, rf->fit, &o) : 1e9f;
                if (c <= rf->fitCost + 0.01f) {
                    // a new frame of the idle animation that the fit already clears
                    rf->fitCost = c;
                    rf->fitOcc = o;
                } else {
                    BOOL full = !rf->solved || rf->needFull;
                    float prevOcc = rf->fitOcc;
                    RestSolve(sc, full, rf->fit, &rf->fitCost, &rf->fitOcc);
                    if (!full && rf->fitOcc > REST_OCC_FREE && rf->fitOcc > prevOcc + 0.005f) {
                        // the refined fit puts more of the foe behind the player (a new frame grew
                        // one of them): search the whole box again, keep the cheaper
                        float prm[REST_PRM_COUNT], pc, po;
                        RestSolve(sc, TRUE, prm, &pc, &po);
                        if (pc < rf->fitCost) {
                            memcpy(rf->fit, prm, sizeof(prm));
                            rf->fitCost = pc;
                            rf->fitOcc = po;
                        }
                    }
                }
                rf->needFull = FALSE;
                rf->solved = TRUE;
                if (rf->blend > 0.5f && !rf->holdDefault && RestEaseHidesFoe(sc, frame->camEye, frame->camTarget, rf->cur, rf->fit)) {
                    // the ease to the new fit would swing the foe behind the player's back sprite
                    // (a yaw to the other side): cut to it
                    memcpy(rf->cur, rf->fit, sizeof(rf->cur));
                }
                if (sG5.timingLog) {
                    float h0 = 0.0f, o0 = 0.0f, h1 = 0.0f, o1 = 0.0f;
                    sRestDebugLog = TRUE;
                    fprintf(stderr, "[gen5-timing]  default:\n");
                    RestEvalPose(sc, HomePos(), HomeTgt(), kRestDefault, &h0, &o0);
                    fprintf(stderr, "[gen5-timing]  fit:\n");
                    RestEvalPose(sc, HomePos(), HomeTgt(), rf->fit, &h1, &o1);
                    sRestDebugLog = FALSE;
                    fprintf(stderr, "[gen5-timing] vb=%u rest_fit zoom=%.3f player=(%.1f,%.1f) foe=(%.1f,%.1f) scale=%.2f occ=%.3f cost=%.3f hud=%.2f (default hud=%.2f occ=%.3f) (%.1f ms)\n",
                        (unsigned)gSystem.vblankCounter, rf->fit[0], rf->fit[1], rf->fit[2], rf->fit[3], rf->fit[4], rf->fit[5],
                        rf->fitOcc, rf->fitCost, h1, h0, o0, (double)(clock() - c0) * 1000.0 / CLOCKS_PER_SEC);
                }
            }
        }
    }

    if (rf->blend <= 0.0f) {
        // Out of the resting view: the next rest eases in straight to the fit
        memcpy(rf->cur, rf->fit, sizeof(rf->cur));
    }
    if (sG5.restFollow && (sG5.moving || sG5.moveEnded)) {
        // A camera move between a shot and home carries the framing along its own ease, so the
        // settle swoop and the way back from the close-up end exactly on the resting view
        rf->blend = sG5.restFollowFrom + (sG5.restFollowTo - sG5.restFollowFrom) * sG5.moveEaseNow;
        if (!sG5.moving) {
            sG5.restFollow = FALSE;
        }
    } else {
        rf->blend += (goal - rf->blend) * a;
    }
    if (fabsf(goal - rf->blend) < 0.001f) {
        rf->blend = goal;
    }
    rf->blend = Clamp01(rf->blend);
    if (rf->blend > 0.0f) {
        float b = 1.0f - expf(-sG5.dt / REST_FIT_TAU);
        for (k = 0; k < REST_PRM_COUNT; ++k) {
            // The capture ball (a legacy 2D sprite) is aimed at the foe where CAMERA_DEFAULT at
            // GEN5_REST_ZOOM puts it; the player keeps its place in the composition
            float goalPrm = rf->fit[k];
            if (rf->holdDefault && (k == REST_PRM_ZOOM || k == REST_PRM_FX || k == REST_PRM_FY)) {
                goalPrm = (k == REST_PRM_ZOOM) ? GEN5_REST_ZOOM : 0.0f;
            }
            rf->cur[k] += (goalPrm - rf->cur[k]) * b;
            // still easing to a new fit (a switch-in, a new idle frame): a camera move
            if (fabsf(goalPrm - rf->cur[k]) > (k == REST_PRM_ZOOM || k == REST_PRM_SCALE ? 0.01f : 2.0f)) {
                easing = TRUE;
            }
        }
    }
    rf->easing = easing;

    RestPose(frame->camEye, frame->camTarget, rf->cur, rf->blend, frame->camAspect, eye, tgt, &zoom, shift, &playerScale);
    Vec3Copy(frame->camEye, eye);
    Vec3Copy(frame->camTarget, tgt);
    sG5.restZoom = zoom;
    sG5.restShift[0] = shift[0];
    sG5.restShift[1] = shift[1];
    frame->camShift[0] = shift[0];
    frame->camShift[1] = shift[1];
    if (zoom != 1.0f) {
        frame->camFovDeg = FovForZoom(sG5.fov, zoom);
    }
    // The player's billboard (and its altitude) at the framing's scale, on its pad
    sG5.restPlayerScale = playerScale;
    if (!sG5.isDoubles && playerScale != 1.0f) {
        for (k = 0; k < SIM_BATTLE3D_MAX_BATTLERS; ++k) {
            SIM_Battle3DBattler *b = &frame->battlers[k];
            if (b->isPlayer) {
                float ms = b->modelScale * playerScale;
                b->worldY += ElevationWorld(k, TRUE, ms) - ElevationWorld(k, TRUE, b->modelScale);
                b->modelScale = ms;
            }
        }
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
    }
    sG5.playerGender = playerGender;
    sG5.enemyTrainerClass = enemyTrainerClass;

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
        } else {
            b->worldX = kDoublePos[i][0];
            b->worldY = kDoublePos[i][1];
            b->worldZ = kDoublePos[i][2];
            b->modelScale = b->isPlayer ? 0.96f : 1.04f;
        }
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
    frame->camShift[0] = 0.0f;
    frame->camShift[1] = 0.0f;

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
            sG5.firstIntroDone = TRUE;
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
                    CamMoveToEase(sG5.isDoubles ? kCamDoublesWidePos : kCamPlayerWidePos,
                        sG5.isDoubles ? kCamDoublesWideTgt : kCamPlayerWideTgt, 0.30f, GEN5_EASE_SMOOTH);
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
            if (!sG5.firstIntroDone && !sG5.moving) {
                // an intro without a settle swoop (no player send-out shot)
                sG5.firstIntroDone = TRUE;
                sG5.restShot = CamIsHome();
            }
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
    sG5.moveEnded = FALSE;
    if (sG5.moving) {
        sG5.moveElapsed += sG5.dt;
        float u = Clamp01(sG5.moveElapsed / sG5.moveDur);
        float e = (sG5.moveEase == GEN5_EASE_SMOOTH) ? SmoothStep(u) : BrakeEase(u);
        sG5.moveEaseNow = e;
        sG5.moveEnded = (u >= 1.0f) ? TRUE : FALSE;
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

    frame->camEye[0] = sG5.eye[0] + shakeX;
    frame->camEye[1] = sG5.eye[1] + shakeY;
    frame->camEye[2] = sG5.eye[2];
    frame->camTarget[0] = sG5.tgt[0] + shakeX;
    frame->camTarget[1] = sG5.tgt[1] + shakeY;
    frame->camTarget[2] = sG5.tgt[2];
    frame->camFovDeg = sG5.fov;

    // The resting view holds whenever the camera is home after the first intro: the command
    // menu, messages, the idle drift, a send-out at home (a switch), and every move animation
    // that keeps the camera home (status and user- or field-centred moves, the foe's moves,
    // secondary animations, a faint). The intro's shots and the move close-up leave it.
    StepRestFraming(frame, RestAllowedAt(sG5.restShot));

    ApplyLegacyOffsets(frame);
    UpdateLegacyRemap(frame);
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
    return (sG5.awayFromHome && BattleGen5Cam_IsDriving()) ? TRUE : FALSE;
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
    out->restZoom = sG5.restZoom;
    out->restBlend = sG5.rest.blend;
    memcpy(out->restFit, sG5.rest.fit, sizeof(out->restFit));
    out->restFitCost = sG5.rest.fitCost;
    out->restShift[0] = sG5.restShift[0];
    out->restShift[1] = sG5.restShift[1];
    out->restPlayerScale = sG5.restPlayerScale;
    out->restEasing = sG5.rest.easing;
    out->restFitOcc = sG5.rest.fitOcc;
    out->idleTrack = sG5.idleTrack;
    out->idleSeg = sG5.idleSeg;
    out->idleScale = sG5.idleScale;
    Vec3Copy(out->eye, sG5.eye);
    Vec3Copy(out->tgt, sG5.tgt);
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
    }
}
