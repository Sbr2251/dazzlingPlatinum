#include "battle/battle_gen5_cam.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/battle.h"

#include "battle/battle_gen5_throw.h"
#include "battle/battle_hud.h"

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

// pokebw2 view_camera.c CAMERA_DEFAULT_POS / TARGET (FOV = 26.0 deg)
static const float kCamDefaultPos[3] = { 8.60f, 5.05f, 19.20f };
static const float kCamDefaultTgt[3] = { 1.35f, 1.85f, -1.50f };

// pokebw2 move_effect_battle_view_effect_vm.c sCameraPositionSingle / TargetSingle
static const float kCamSinglePlayerPos[3] = { 5.7905f, 5.95f, 19.7976f };
static const float kCamSinglePlayerTgt[3] = { -0.9094f, 1.85f, 2.4976f };
static const float kCamSingleEnemyPos[3] = { 6.5986f, 6.95f, 6.9045f };
static const float kCamSingleEnemyTgt[3] = { -0.1013f, 2.85f, -10.3955f };

// Scene reveal (battle.gif f134-f158): a fast swoop from high-left with a rolled horizon
// onto a close-up of the opponent trainer, then a pull-back to the wide opponent framing.
static const float kCamRevealStartPos[3] = { -7.50f, 8.60f, 6.50f };
static const float kCamRevealStartTgt[3] = { 13.50f, 0.60f, -6.50f };
static const float kCamTrainerCloseupPos[3] = { -2.60f, 3.60f, -2.50f };
static const float kCamTrainerCloseupTgt[3] = { 0.00f, 2.00f, -13.00f };
// The wide opponent framing the opponent's send-out plays in (f160-f326)
static const float kCamOpponentWidePos[3] = { 8.60f, 5.05f, 19.20f };
static const float kCamOpponentWideTgt[3] = { 1.35f, 1.85f, -1.50f };

// PLAYER_APPROACH (f326-f346): a low, wide shot from behind the player mat
static const float kCamPlayerApproachPos[3] = { 12.40f, 3.90f, 25.20f };
static const float kCamPlayerApproachTgt[3] = { -1.60f, 1.95f, -1.20f };
// The throw shot (f366-f440, full1.png f376): a touch closer, the near mat centred
static const float kCamPlayerThrowPos[3] = { 11.20f, 4.15f, 23.20f };
static const float kCamPlayerThrowTgt[3] = { -2.10f, 1.95f, -0.40f };

// pokebw2 view_multi_cell_sprite.c world coordinates
static const float kSinglePlayerPos[3] = { 0.00f, 0.15f, 5.45f };
static const float kSingleEnemyPos[3] = { 0.00f, 0.15f, -12.55f };

static const float kDoublePos[4][3] = {
    { -1.6875f, 0.15f, 6.375f }, // Player Left
    { 2.4250f, 0.15f, -10.375f }, // Enemy Right
    { 2.5000f, 0.15f, 7.625f }, // Player Right
    { -2.2000f, 0.15f, -11.5625f }, // Enemy Left
};

static const float kTrainerEnemyPos[3] = { 0.00f, 0.15f, -13.05f };

// ---- Reference timeline (seconds; one GIF frame = 0.03 s) ----
// Scene reveal, from the first Gen 5 frame (GIF f134)
#define REVEAL_WHITE_DUR 0.35f // f134-f145 white dissolves (1.0 on the very first Gen 5 frame)
// Negative turns the image clockwise: the GIF horizon dips to the right
#define REVEAL_ROLL_DEG (-12.0f)
#define REVEAL_SWOOP_DUR 0.44f // f134-f148 swoop onto the silhouette (it enters from the left at f146)
#define REVEAL_PULLBACK_AT 0.44f
#define REVEAL_PULLBACK_DUR 0.36f // f149-f160 pull back to the wide shot
#define SILHOUETTE_BLACK_END 0.70f // black until f157
#define SILHOUETTE_COLOR_AT 0.92f // dark tint, then full colour by f164

// Send-out, from the throw start (opponent f250, player f360)
#define OPP_BALL_FLIGHT 0.47f // release f257 -> open f273
#define PLAYER_BALL_FLIGHT 0.87f // release f370 -> open f399
#define OPP_TRAINER_FADE_DELAY 0.03f
#define OPP_TRAINER_FADE_DUR 0.18f // f258-f264
#define PLAYER_TRAINER_FADE_AT 0.42f // after release: f384
#define PLAYER_TRAINER_FADE_DUR 0.24f // f384-f392
#define PLAYER_THROW_CUT_LEAD 0.14f // the camera cuts to the throw shot just before release (f365)

// Burst and materialize, from the ball opening
#define BURST_DUR 0.72f
#define PUFF_END 0.15f
#define RAY_START 0.05f
#define RAY_END 0.60f
#define ORB_START 0.05f
#define ORB_END 0.70f
#define MAT_APPEAR 0.22f // the white silhouette shows through the rays (f280 / f408)
#define MAT_WHITE_HOLD 0.42f
#define MAT_WHITE_END 0.75f // white -> colour over ~0.33 s
#define MAT_HALO_END 0.85f
#define MAT_DROP_START 1.00f
#define MAT_DROP_END 1.22f // lands f312 / f440
#define MAT_SETTLE_END 1.34f

// After landing
#define OPP_HUD_DELAY 0.22f // HUD slides in f320-f324
// The opponent drops a little sooner than the player (lands f312 = open + 1.17 s; player open + 1.23 s)
#define OPP_MAT_SHIFT (-0.05f)
#define OPP_DONE_DELAY 0.30f // wild / no approach: the next command may run
#define APPROACH_DELAY 0.40f // PLAYER_APPROACH starts f326
#define SETTLE_DELAY 0.18f // the wide shot holds f440-f446
#define SETTLE_DUR 0.33f // swoop home f446-f457
#define PLAYER_HUD_DELAY 0.36f // player HUD slides in f452-f456 (the slide itself takes ~2 frames)

// PLAYER_APPROACH, from its start (f326)
#define APPROACH_CAM_DUR 0.60f
#define APPROACH_TRAY_AT 0.06f // player tray in from the right, f328
#define APPROACH_TRAINER_IN 0.10f
#define APPROACH_TRAINER_DUR 0.30f // trainer in from the left, f332-f340
#define APPROACH_DONE 0.72f // "Go! X!" may print (f350)
#define APPROACH_HOLD_WILD 0.25f // wild: the approach is started by the throw itself

// Open-point heights (ball open / burst centre) and the materialize lift of the mon's feet
#define OPP_OPEN_Y 4.10f
#define PLAYER_OPEN_Y 3.70f
#define MON_CENTER_ABOVE_FEET 1.05f

// Player trainer overlay (NDC x offset of the bottom-left back sprite)
#define PLAYER_TRAINER_OFF_X (-0.80f)
#define PLAYER_TRAINER_APPROACH_X (-0.06f)
#define PLAYER_TRAINER_APPROACH_SCALE 1.08f
#define PLAYER_TRAINER_THROW_X 0.14f
#define PLAYER_TRAINER_THROW_SCALE 1.14f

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
    BOOL oppTrainerGone;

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

    // Move / faint camera: away from home until the ease back home has finished
    BOOL awayFromHome;
    BOOL homing;

    // Move / faint state
    int moveAttacker;
    int moveDefender;
    int faintSlot;
    float hitFlash[SIM_BATTLE3D_MAX_BATTLERS];
    float faintProgress[SIM_BATTLE3D_MAX_BATTLERS];

    // Optional timing log (DZ_GEN5_TIMING=1): one stderr line per timeline event
    int timingLog;
} Gen5CamState;

static Gen5CamState sG5;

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

static void CamSetImmediate(const float eye[3], const float tgt[3])
{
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

static BOOL IsIntroDone(void)
{
    return sG5.playerThrowDone && (!sG5.isTrainerBattle || sG5.enemySendOutDone);
}

void BattleGen5Cam_Reset(void)
{
    memset(&sG5, 0, sizeof(sG5));
    sG5.fov = 26.0f;
    CamSetImmediate(kCamDefaultPos, kCamDefaultTgt);
    {
        const char *env = getenv("DZ_GEN5_TIMING");
        sG5.timingLog = (env != NULL && env[0] == '1') ? 1 : 0;
    }
}

void BattleGen5Cam_NotifyAttack(int attacker, int defender, int moveId)
{
    (void)moveId;
    if (!sG5.initialized) {
        return;
    }
    sG5.moveAttacker = attacker;
    sG5.moveDefender = defender;
    sG5.enemySendOutDone = TRUE;
    sG5.playerThrowDone = TRUE;
    sG5.menuOpen = FALSE;
    sG5.menuClosePending = FALSE;
    sG5.phase = GEN5_PHASE_MOVE_ATTACK;
    sG5.phaseTime = 0.0f;
    sG5.awayFromHome = TRUE;
    sG5.homing = FALSE;
    // Frame the attacker cleanly just like pokebw2's move attack zoom
    if (IsPlayerBattler(attacker)) {
        CamMoveTo(kCamSinglePlayerPos, kCamSinglePlayerTgt, 0.22f);
    } else {
        CamMoveTo(kCamSingleEnemyPos, kCamSingleEnemyTgt, 0.22f);
    }
}

void BattleGen5Cam_NotifyHit(int battler)
{
    if (!sG5.initialized) {
        return;
    }
    if (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) {
        sG5.hitFlash[battler] = 1.0f;
    }
    sG5.awayFromHome = TRUE;
    sG5.homing = FALSE;
    if (sG5.phase == GEN5_PHASE_IDLE) {
        // A hit without a move camera (e.g. status damage) still returns home
        sG5.phase = GEN5_PHASE_MOVE_ATTACK;
        sG5.phaseTime = 0.0f;
    }
    // Pan quickly onto the defender and kick a crisp horizontal hit shake
    if (!IsPlayerBattler(battler)) {
        CamMoveTo(kCamSingleEnemyPos, kCamSingleEnemyTgt, 0.16f);
    } else {
        CamMoveTo(kCamSinglePlayerPos, kCamSinglePlayerTgt, 0.16f);
    }
    CamTriggerShake(1, 0.45f, 0.28f);
}

void BattleGen5Cam_NotifyFaint(int battler)
{
    if (!sG5.initialized) {
        return;
    }
    if (battler >= 0 && battler < SIM_BATTLE3D_MAX_BATTLERS) {
        sG5.faintSlot = battler;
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
        sG5.menuOpen = TRUE;
        sG5.menuClosePending = FALSE;
        sG5.menuCloseTimer = 0.0f;
    } else if (sG5.menuOpen) {
        // A short grace so the command -> move menu hand-off does not ease home in between
        sG5.menuClosePending = TRUE;
        sG5.menuCloseTimer = 0.0f;
    }
}

// pokebw2 idle_camera_1..6.s sweeping battle poses (only while the menu is open)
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
            // G17: an action was picked, ease home from wherever the drift was
            CamMoveToEase(kCamDefaultPos, kCamDefaultTgt, 0.35f, GEN5_EASE_SMOOTH);
        }
    }

    if (!sG5.menuOpen) {
        return;
    }

    sG5.idleTimer += sG5.dt;
    if (!sG5.moving && sG5.idleTimer >= 0.85f) {
        int tr = sG5.idleTrack & 3;
        int sg = sG5.idleSeg % 3;
        CamMoveToEase(kIdleEyes[tr][sg], kIdleTgts[tr][sg], kIdleDurs[tr][sg], GEN5_EASE_SMOOTH);
        sG5.idleTimer = 0.0f;
        sG5.idleSeg++;
        if (sG5.idleSeg >= 3) {
            sG5.idleSeg = 0;
            sG5.idleTrack = (sG5.idleTrack + 1) & 3;
        }
    }
}

// ---- Send-out timeline ----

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

static float ScheduleReleaseTime(const Gen5ThrowSchedule *s)
{
    int i;
    int ticks = 0;
    for (i = 0; i < s->release && i < s->numFrames; ++i) {
        ticks += s->durations[i];
    }
    return (float)ticks / 60.0f;
}

static int ScheduleFrameAt(const Gen5ThrowSchedule *s, float t)
{
    int i;
    float acc = 0.0f;
    if (t < 0.0f) {
        return 0;
    }
    for (i = 0; i < s->numFrames - 1; ++i) {
        acc += (float)s->durations[i] / 60.0f;
        if (t < acc) {
            return i;
        }
    }
    return s->numFrames > 0 ? s->numFrames - 1 : 0;
}

static BOOL FrontThrowStripExists(int trainerClass)
{
    static int sCachedClass = -2;
    static BOOL sCachedExists = FALSE;
    if (trainerClass != sCachedClass) {
        char rel[64];
        snprintf(rel, sizeof(rel), "trainers/front_throw_%03d.png", trainerClass);
        sCachedClass = trainerClass;
        sCachedExists = SIM_Battle3D_Gen5AssetExists(rel) ? TRUE : FALSE;
    }
    return sCachedExists;
}

static void SendOutSetup(int battler, Gen5SendOut *so, int ballType, BOOL fromTrainer, BOOL scripted)
{
    memset(so, 0, sizeof(*so));
    so->active = TRUE;
    so->scripted = scripted;
    so->fromTrainer = fromTrainer;
    so->ballType = ballType;
    if (IsPlayerBattler(battler)) {
        so->release = fromTrainer ? ScheduleReleaseTime(&sGen5BackThrowPlayer) : 0.0f;
        so->open = so->release + PLAYER_BALL_FLIGHT;
    } else {
        so->release = fromTrainer ? ScheduleReleaseTime(FrontThrowSchedule(sG5.enemyTrainerClass)) : 0.0f;
        so->open = so->release + OPP_BALL_FLIGHT;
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
    CamMoveToEase(kCamPlayerApproachPos, kCamPlayerApproachTgt, APPROACH_CAM_DUR, GEN5_EASE_BRAKE);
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

static int BallActorSlot(int battler)
{
    // actors[0] = player trainer, [2] = opponent trainer, balls in 1, 3, 4, 5
    static const int kSlots[4] = { 1, 3, 4, 5 };
    return kSlots[battler & 3];
}

// Advance one send-out and write its ball / battler / burst into the frame
static void StepSendOut(int battler, Gen5SendOut *so, SIM_Battle3DFrame *frame)
{
    SIM_Battle3DBattler *b = &frame->battlers[battler];
    const BOOL isPlayer = IsPlayerBattler(battler);
    const float openY = isPlayer ? PLAYER_OPEN_Y : OPP_OPEN_Y;
    float base[3];
    float t;

    BattlerBase(battler, base);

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

    // The player's throw: the camera cuts to the throw shot just before the release
    if (isPlayer && so->fromTrainer && !sG5.isDoubles) {
        const float cut = so->release - PLAYER_THROW_CUT_LEAD;
        if (t >= cut && t - sG5.dt < cut) {
            CamMoveToEase(kCamPlayerThrowPos, kCamPlayerThrowTgt, 0.08f, GEN5_EASE_SMOOTH);
        }
    }

    // The ball: from the hand, up above the head, to the open point
    if (t >= so->release && t < so->open) {
        SIM_Battle3DActor *ball = &frame->actors[BallActorSlot(battler)];
        float u = Ramp(t, so->release, so->open);
        float from[3], to[3];

        if (isPlayer) {
            // Out of the bottom-left foreground hand, a high arc to near the top of the screen
            from[0] = base[0] - 3.80f;
            from[1] = 1.65f;
            from[2] = base[2] + 5.95f;
            to[0] = base[0];
            to[1] = openY;
            to[2] = base[2];
            ball->worldY = from[1] + (to[1] - from[1]) * u + sinf(u * PI_F) * 5.20f;
            ball->scale = 1.15f - 0.25f * u;
        } else {
            // Leaves the raised hand, rises over the trainer's head, settles at the open point
            from[0] = base[0] - 0.55f;
            from[1] = 3.70f;
            from[2] = base[2] - 0.40f;
            to[0] = base[0] - 0.30f;
            to[1] = openY;
            to[2] = base[2] + 0.20f;
            ball->worldY = from[1] + (to[1] - from[1]) * u + sinf(u * PI_F) * 0.90f;
            ball->scale = 1.05f;
        }
        ball->visible = 1;
        ball->kind = SIM_BATTLE3D_ACTOR_POKEBALL;
        ball->worldX = from[0] + (to[0] - from[0]) * u;
        ball->worldZ = from[2] + (to[2] - from[2]) * u;
        ball->alpha = 1.0f;
        ball->ballType = so->ballType;
        // 8-frame spin, two turns per second
        ball->frameIndex = (int)((t - so->release) * 16.0f) & 7;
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

        // Burst: puff, ray streaks white -> gold, glow core, drifting orbs
        if (tb < BURST_DUR) {
            SIM_Battle3DBurst *bu = &frame->burst;
            bu->active = 1;
            bu->style = 1;
            bu->seed = battler * 7 + 3;
            bu->worldX = base[0] + (isPlayer ? 0.0f : -0.30f);
            bu->worldY = openY;
            bu->worldZ = base[2];
            bu->radius = isPlayer ? 1.30f : 1.15f;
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
            const float lift = openY - MON_CENTER_ABOVE_FEET - base[1];
            const float dropShift = isPlayer ? 0.0f : OPP_MAT_SHIFT;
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

        if (tb >= MAT_DROP_END + (isPlayer ? 0.0f : OPP_MAT_SHIFT)) {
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
            // G15: a longer swoop from the wide shot home, no shake
            CamMoveToEase(kCamDefaultPos, kCamDefaultTgt, SETTLE_DUR, GEN5_EASE_SMOOTH);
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

// The opponent trainer (silhouette intro, idle, throw, fade in place) and the player trainer
// (slide in during the approach, hold, 5-frame throw, fade in place)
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
        tr->visible = 1;
        tr->kind = SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER;
        tr->trainerClass = sG5.enemyTrainerClass;
        tr->worldX = kTrainerEnemyPos[0];
        tr->worldY = kTrainerEnemyPos[1];
        tr->worldZ = kTrainerEnemyPos[2];
        tr->scale = 1.05f;
        tr->alpha = 1.0f;
        tr->frameIndex = 0;
        if (sG5.revealT < SILHOUETTE_COLOR_AT) {
            tr->silhouetteAmount = 1.0f - Ramp(sG5.revealT, SILHOUETTE_BLACK_END, SILHOUETTE_COLOR_AT);
        }
        if (oppSo != NULL && oppSo->started) {
            const Gen5ThrowSchedule *s = FrontThrowSchedule(sG5.enemyTrainerClass);
            const float fadeStart = oppSo->release + OPP_TRAINER_FADE_DELAY;
            float fade = Ramp(oppSo->t, fadeStart, fadeStart + OPP_TRAINER_FADE_DUR);
            tr->frameIndex = FrontThrowStripExists(sG5.enemyTrainerClass) ? ScheduleFrameAt(s, oppSo->t) : 0;
            // G8 / G14: fade out in place as a whitish ghost, no slide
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
        pl->worldX = PLAYER_TRAINER_OFF_X + (PLAYER_TRAINER_APPROACH_X - PLAYER_TRAINER_OFF_X) * slide;
        pl->worldY = 0.0f;
        pl->worldZ = 0.0f;
        pl->scale = PLAYER_TRAINER_APPROACH_SCALE;
        pl->alpha = 1.0f;
        pl->frameIndex = 0;
        if (plSo != NULL && plSo->started && !plSo->waitApproach) {
            const float cut = plSo->release - PLAYER_THROW_CUT_LEAD;
            const float fadeStart = plSo->release + PLAYER_TRAINER_FADE_AT;
            float c = SmoothStep(Ramp(plSo->t, cut, cut + 0.08f));
            float fade = Ramp(plSo->t, fadeStart, fadeStart + PLAYER_TRAINER_FADE_DUR);
            pl->frameIndex = ScheduleFrameAt(&sGen5BackThrowPlayer, plSo->t);
            pl->worldX += (PLAYER_TRAINER_THROW_X - PLAYER_TRAINER_APPROACH_X) * c;
            pl->scale = PLAYER_TRAINER_APPROACH_SCALE + (PLAYER_TRAINER_THROW_SCALE - PLAYER_TRAINER_APPROACH_SCALE) * c;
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
        frame->camRollDeg = REVEAL_ROLL_DEG * (1.0f - SmoothStep(t / REVEAL_SWOOP_DUR));
        if (!sG5.revealPullback && t >= REVEAL_PULLBACK_AT) {
            sG5.revealPullback = TRUE;
            CamMoveToEase(kCamOpponentWidePos, kCamOpponentWideTgt, REVEAL_PULLBACK_DUR, GEN5_EASE_BRAKE);
            TimingLog("reveal_pullback", 1);
        }
    }
    if (t >= SILHOUETTE_COLOR_AT && t >= REVEAL_WHITE_DUR) {
        sG5.revealActive = FALSE;
        frame->screenWhite = 0.0f;
        frame->camRollDeg = 0.0f;
        if (!sG5.revealPullback && sG5.isTrainerBattle) {
            sG5.revealPullback = TRUE;
            CamSetImmediate(kCamOpponentWidePos, kCamOpponentWideTgt);
        }
        TimingLog("reveal_done", 1);
    }
}

static void StartReveal(void)
{
    sG5.revealActive = TRUE;
    sG5.revealT = 0.0f;
    sG5.revealPullback = FALSE;
    if (sG5.isTrainerBattle) {
        sG5.phase = GEN5_PHASE_TRAINER_APPEAR;
        CamSetImmediate(kCamRevealStartPos, kCamRevealStartTgt);
        CamMoveToEase(kCamTrainerCloseupPos, kCamTrainerCloseupTgt, REVEAL_SWOOP_DUR, GEN5_EASE_SMOOTH);
    }
    sG5.phaseTime = 0.0f;
    TimingLog("reveal_start", 1);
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
                b->modelScale = 1.012f;
            } else {
                b->worldX = kSingleEnemyPos[0];
                b->worldY = kSingleEnemyPos[1];
                b->worldZ = kSingleEnemyPos[2];
                b->modelScale = 1.109f;
            }
        } else {
            b->worldX = kDoublePos[i][0];
            b->worldY = kDoublePos[i][1];
            b->worldZ = kDoublePos[i][2];
            b->modelScale = b->isPlayer ? 0.96f : 1.04f;
        }
        b->silhouetteAmount = 0.0f;
        b->flashAmount = 0.0f;
        b->whiteAmount = 0.0f;
        b->haloAmount = 0.0f;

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
            CamSetImmediate(kCamDefaultPos, kCamDefaultTgt);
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
                    CamMoveToEase(kCamPlayerThrowPos, kCamPlayerThrowTgt, 0.30f, GEN5_EASE_SMOOTH);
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
            CamMoveToEase(kCamDefaultPos, kCamDefaultTgt, 0.40f, GEN5_EASE_SMOOTH);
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
        // Hold attacker/defender framing during the move animation, then pull back to CAMERA_DEFAULT
        if (!frame->moveAnimActive && sG5.phaseTime >= 0.45f) {
            CamMoveTo(kCamDefaultPos, kCamDefaultTgt, 0.30f);
            sG5.homing = TRUE;
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
            sG5.idleTimer = 0.0f;
        }
        break;

    case GEN5_PHASE_FAINT:
        if (sG5.phaseTime >= 0.65f) {
            CamMoveTo(kCamDefaultPos, kCamDefaultTgt, 0.28f);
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
            sG5.hitFlash[i] = Clamp01(sG5.hitFlash[i] - sG5.dt * 3.8f);
            frame->battlers[i].hitFlash = sG5.hitFlash[i];
            if (((int)(sG5.hitFlash[i] * 18.0f) & 1) != 0 && sG5.hitFlash[i] > 0.2f) {
                frame->battlers[i].alpha *= 0.25f;
            }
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
