#include "battle/battle_gen5_cam.h"

#include <math.h>
#include <string.h>

#include "battle/battle_hud.h"

// Exact pokebw2 view_camera.c & view_multi_cell_sprite.c coordinates & choreography
// (matched frame-for-frame to ~/Downloads/battle.gif / smoldice/platinum-reforged-anvil).

#define GEN5_DT (1.0f / 60.0f)

// pokebw2 view_camera.c CAMERA_DEFAULT_POS / TARGET (FOV = 26.0 deg)
static const float kCamDefaultPos[3] = { 8.60f, 5.05f, 19.20f };
static const float kCamDefaultTgt[3] = { 1.35f, 1.85f, -1.50f };

// pokebw2 move_effect_battle_view_effect_vm.c sCameraPositionSingle / TargetSingle
static const float kCamSinglePlayerPos[3] = { 5.7905f, 5.95f, 19.7976f };
static const float kCamSinglePlayerTgt[3] = { -0.9094f, 1.85f, 2.4976f };
static const float kCamSingleEnemyPos[3]  = { 6.5986f, 6.95f, 6.9045f };
static const float kCamSingleEnemyTgt[3]  = { -0.1013f, 2.85f, -10.3955f };

// pokebw2 command_zoom_single.s
static const float kCamCmdSinglePos[3] = { 8.40f, 4.95f, 19.00f };
static const float kCamCmdSingleTgt[3] = { 1.40f, 1.80f, -1.50f };

// pokebw2 player_trainer_appear.s over-the-shoulder Dawn/Lucas throw framing!
// Places Dawn in the bottom-left foreground facing the far circular pad (exact battle.gif framing).
static const float kCamPlayerThrowPos[3] = { 11.60f, 4.55f, 23.60f };
static const float kCamPlayerThrowTgt[3] = { -2.10f, 1.75f, -0.20f };

// pokebw2 trainer_appear.s dramatic silhouette close-up on opponent trainer
static const float kCamTrainerIntroStartPos[3] = { -2.60f, 3.60f, -2.50f };
static const float kCamTrainerIntroStartTgt[3] = { 0.00f, 2.00f, -13.00f };

// pokebw2 view_multi_cell_sprite.c exact world coordinates!
static const float kSinglePlayerPos[3] = { 0.00f, 0.15f, 5.45f };
static const float kSingleEnemyPos[3]  = { 0.00f, 0.15f, -12.55f };

static const float kDoublePos[4][3] = {
    { -1.6875f, 0.15f,   6.375f }, // Player Left
    {  2.4250f, 0.15f, -10.375f }, // Enemy Right
    {  2.5000f, 0.15f,   7.625f }, // Player Right
    { -2.2000f, 0.15f, -11.5625f }, // Enemy Left
};

static const float kTrainerEnemyPos[3] = { 0.00f, 0.15f, -13.05f };
static const float kTrainerPlayerThrowPos[3] = { 0.10f, 0.25f, 8.20f };

typedef enum Gen5Phase {
    GEN5_PHASE_IDLE = 0,
    GEN5_PHASE_TRAINER_APPEAR,
    GEN5_PHASE_WILD_APPEAR,
    GEN5_PHASE_ENEMY_SENDOUT,
    GEN5_PHASE_PLAYER_THROW,
    GEN5_PHASE_MOVE_ATTACK,
    GEN5_PHASE_FAINT,
} Gen5Phase;

typedef struct Gen5CamState {
    BOOL initialized;
    Gen5Phase phase;
    float phaseTime;
    float totalTime;

    // Live camera state (pokebw2 BattleViewCamera)
    float eye[3];
    float tgt[3];
    float fov;

    // Interpolation segment
    float fromEye[3], toEye[3];
    float fromTgt[3], toTgt[3];
    float moveDur;
    float moveElapsed;
    BOOL moving;

    // Camera shake
    float shakeAmp;
    float shakeDur;
    float shakeElapsed;
    int shakeAxis; // 0=vertical thud, 1=horizontal hit

    // Battle progress edge detectors
    BOOL isTrainerBattle;
    BOOL enemyEverVisible;
    BOOL playerEverVisible;
    BOOL enemySendOutDone;
    BOOL playerThrowDone;
    int playerGender;
    int enemyTrainerClass;

    // Idle camera drift state (idle_camera_1..6.s)
    int idleTrack;
    int idleSeg;
    float idleTimer;

    // Move / faint state
    int moveAttacker;
    int moveDefender;
    int faintSlot;
    float hitFlash[SIM_BATTLE3D_MAX_BATTLERS];
    float faintProgress[SIM_BATTLE3D_MAX_BATTLERS];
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

static void CamMoveTo(const float eye[3], const float tgt[3], float durationSec)
{
    Vec3Copy(sG5.fromEye, sG5.eye);
    Vec3Copy(sG5.fromTgt, sG5.tgt);
    Vec3Copy(sG5.toEye, eye);
    Vec3Copy(sG5.toTgt, tgt);
    sG5.moveDur = (durationSec > 0.016f) ? durationSec : 0.016f;
    sG5.moveElapsed = 0.0f;
    sG5.moving = TRUE;
}

static void CamTriggerShake(int axis, float amp, float durSec)
{
    sG5.shakeAxis = axis;
    sG5.shakeAmp = amp;
    sG5.shakeDur = durSec;
    sG5.shakeElapsed = 0.0f;
}

void BattleGen5Cam_Reset(void)
{
    memset(&sG5, 0, sizeof(sG5));
    sG5.fov = 26.0f;
    CamSetImmediate(kCamDefaultPos, kCamDefaultTgt);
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
    sG5.phase = GEN5_PHASE_MOVE_ATTACK;
    sG5.phaseTime = 0.0f;
    // Frame the attacker cleanly just like pokebw2's move attack zoom!
    if (attacker == 0 || attacker == 2) {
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
    // Pan quickly onto defender and kick a crisp horizontal hit shake!
    if (battler == 1 || battler == 3) {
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
        CamTriggerShake(0, 0.28f, 0.22f);
    }
}

// Exact pokebw2 idle_camera_1..6.s sweeping battle poses!
static void StepIdleCameraDrift(BOOL menuOpen)
{
    // Keyframes straight from pokebw2 idle_camera_1..6.s (converted from fx32 -> world meters):
    // Track 0 (idle_camera_1): high right -> low behind Chimchar -> default
    // Track 1 (idle_camera_2): right pan -> wide left sweep -> default
    // Track 2 (idle_camera_3): low left behind player -> sweeping right -> default
    // Track 3 (idle_camera_4): high panoramic -> low forward push -> default
    static const float kIdleEyes[4][3][3] = {
        { { 10.20f, 5.55f, 18.60f }, {  6.90f, 4.75f, 20.20f }, {  8.60f, 5.05f, 19.20f } },
        { {  9.80f, 5.35f, 18.40f }, {  7.10f, 4.65f, 19.80f }, {  8.60f, 5.05f, 19.20f } },
        { {  7.20f, 4.65f, 19.60f }, { 10.00f, 5.10f, 18.50f }, {  8.60f, 5.05f, 19.20f } },
        { {  9.10f, 5.85f, 18.80f }, {  8.20f, 4.60f, 19.70f }, {  8.60f, 5.05f, 19.20f } },
    };
    static const float kIdleTgts[4][3][3] = {
        { {  2.20f, 1.95f, -1.50f }, {  0.85f, 1.70f, -0.80f }, {  1.35f, 1.85f, -1.50f } },
        { {  2.10f, 1.90f, -1.50f }, {  0.75f, 1.65f, -1.50f }, {  1.35f, 1.85f, -1.50f } },
        { {  0.80f, 1.65f, -1.50f }, {  2.10f, 1.75f, -1.50f }, {  1.35f, 1.85f, -1.50f } },
        { {  1.60f, 2.15f, -1.50f }, {  1.25f, 1.70f, -1.10f }, {  1.35f, 1.85f, -1.50f } },
    };
    static const float kIdleDurs[4][3] = {
        { 1.80f, 6.50f, 1.20f },
        { 1.40f, 6.20f, 1.20f },
        { 1.80f, 5.80f, 1.20f },
        { 1.50f, 3.60f, 1.20f },
    };

    if (!menuOpen && !sG5.moving) {
        return;
    }

    sG5.idleTimer += GEN5_DT;
    if (!sG5.moving && sG5.idleTimer >= 0.85f) {
        int tr = sG5.idleTrack & 3;
        int sg = sG5.idleSeg % 3;
        CamMoveTo(kIdleEyes[tr][sg], kIdleTgts[tr][sg], kIdleDurs[tr][sg]);
        sG5.idleTimer = 0.0f;
        sG5.idleSeg++;
        if (sG5.idleSeg >= 3) {
            sG5.idleSeg = 0;
            sG5.idleTrack = (sG5.idleTrack + 1) & 3;
        }
    }
}

void BattleGen5Cam_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame,
                          int playerGender, int enemyTrainerClass)
{
    int i;
    BOOL isDoubles = FALSE;
    BOOL anyEnemyVis = FALSE;
    BOOL anyPlayerVis = FALSE;
    BOOL menuOpen = FALSE;

    if (frame == NULL) {
        return;
    }

    if (battleSys != NULL) {
        u32 btype = BattleSystem_GetBattleType(battleSys);
        isDoubles = ((btype & BATTLE_TYPE_DOUBLES) != 0) ? TRUE : FALSE;
        sG5.isTrainerBattle = ((btype & BATTLE_TYPE_TRAINER) != 0) ? TRUE : FALSE;
        menuOpen = (!frame->moveAnimActive && sG5.playerThrowDone) ? TRUE : FALSE;
    }
    sG5.playerGender = playerGender;
    sG5.enemyTrainerClass = enemyTrainerClass;

    // 1. Place all battlers on exact pokebw2 circular-pad coordinates!
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        SIM_Battle3DBattler *b = &frame->battlers[i];
        if (!isDoubles) {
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

        if (b->visible && b->alpha > 0.05f) {
            if (b->isPlayer) anyPlayerVis = TRUE;
            else anyEnemyVis = TRUE;
        }
    }

    // Clear actors & burst cleanly each frame before choreography populates them
    memset(frame->actors, 0, sizeof(frame->actors));
    memset(&frame->burst, 0, sizeof(frame->burst));

    // 2. First frame initialization: start exact pokebw2 Trainer Appear or Wild Appear!
    if (!sG5.initialized) {
        sG5.initialized = TRUE;
        sG5.fov = 26.0f;
        sG5.totalTime = 0.0f;
        if (sG5.isTrainerBattle && !anyEnemyVis) {
            sG5.phase = GEN5_PHASE_TRAINER_APPEAR;
            sG5.phaseTime = 0.0f;
            CamSetImmediate(kCamTrainerIntroStartPos, kCamTrainerIntroStartTgt);
            CamMoveTo(kCamSingleEnemyPos, kCamSingleEnemyTgt, 0.50f);
        } else if (!sG5.isTrainerBattle) {
            sG5.phase = GEN5_PHASE_WILD_APPEAR;
            sG5.phaseTime = 0.0f;
            CamSetImmediate(kCamSingleEnemyPos, kCamSingleEnemyTgt);
        } else {
            // Joined mid-battle (e.g. direct battle test): settle cleanly on default pose!
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.enemyEverVisible = anyEnemyVis;
            sG5.playerEverVisible = anyPlayerVis;
            sG5.enemySendOutDone = anyEnemyVis;
            sG5.playerThrowDone = anyPlayerVis;
            CamSetImmediate(kCamDefaultPos, kCamDefaultTgt);
        }
    }

    sG5.totalTime += GEN5_DT;
    sG5.phaseTime += GEN5_DT;

    // 3. Detect live battle state transitions (enemy send-out & player Dawn/Lucas Poké Ball throw!)
    if (anyEnemyVis && !sG5.enemyEverVisible) {
        sG5.enemyEverVisible = TRUE;
        if (sG5.isTrainerBattle && !sG5.enemySendOutDone) {
            sG5.phase = GEN5_PHASE_ENEMY_SENDOUT;
            sG5.phaseTime = 0.0f;
            CamMoveTo(kCamDefaultPos, kCamDefaultTgt, 0.35f);
        }
    }
    if (anyPlayerVis && !sG5.playerEverVisible) {
        sG5.playerEverVisible = TRUE;
        if (!sG5.playerThrowDone) {
            sG5.phase = GEN5_PHASE_PLAYER_THROW;
            sG5.phaseTime = 0.0f;
            // pokebw2 player_trainer_appear.s: 28-frame sweep behind Dawn/Lucas!
            CamMoveTo(kCamPlayerThrowPos, kCamPlayerThrowTgt, 0.45f);
        }
    }

    // 4. Execute active BW2 choreography phase!
    switch (sG5.phase) {
    case GEN5_PHASE_TRAINER_APPEAR: {
        // trainer_appear.s: silhouette-black opponent on far circular pad -> pull back -> fade to color!
        SIM_Battle3DActor *tr = &frame->actors[2];
        tr->visible = 1;
        tr->kind = SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER;
        tr->trainerClass = sG5.enemyTrainerClass;
        tr->worldX = kTrainerEnemyPos[0];
        tr->worldY = kTrainerEnemyPos[1];
        tr->worldZ = kTrainerEnemyPos[2];
        tr->scale = 1.05f;
        tr->alpha = 1.0f;

        if (sG5.phaseTime < 0.33f) {
            tr->silhouetteAmount = 1.0f; // pure black silhouette during close-up sweep!
            tr->frameIndex = 0;
        } else if (sG5.phaseTime < 0.72f) {
            if (sG5.phaseTime < 0.36f) {
                CamMoveTo(kCamDefaultPos, kCamDefaultTgt, 0.50f);
            }
            tr->silhouetteAmount = 1.0f - Clamp01((sG5.phaseTime - 0.38f) / 0.28f);
            tr->frameIndex = 0;
        } else {
            tr->silhouetteAmount = 0.0f;
            tr->frameIndex = (int)((sG5.phaseTime - 0.72f) * 8.0f);
        }
        break;
    }

    case GEN5_PHASE_WILD_APPEAR: {
        // wild_appear.s: wild mon starts silhouette-black -> reveals -> pulls back to CAMERA_DEFAULT!
        float sil = 1.0f - Clamp01((sG5.phaseTime - 0.30f) / 0.28f);
        for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
            if (!frame->battlers[i].isPlayer && frame->battlers[i].visible) {
                frame->battlers[i].silhouetteAmount = sil;
            }
        }
        if (sG5.phaseTime >= 0.45f && sG5.phaseTime < 0.48f) {
            CamMoveTo(kCamDefaultPos, kCamDefaultTgt, 0.40f);
        }
        if (sG5.phaseTime >= 1.05f) {
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
        }
        break;
    }

    case GEN5_PHASE_ENEMY_SENDOUT: {
        // enemy_send_out.s (matches sendout_sheet.png frames 1-8!):
        // 0.00..0.35s: Enemy trainer shrinks 0.8x, slides off right, fades out; Poké Ball arcs in!
        // 0.35..0.72s: Golden-white radial starburst bursts at enemy pad + Starly pops out pure white at y=+3.5!
        // 0.72..0.95s: Starly drops onto circular pad with landing thud camera micro-bounce!
        const float t = sG5.phaseTime;
        const float ex = isDoubles ? kDoublePos[1][0] : kSingleEnemyPos[0];
        const float ez = isDoubles ? kDoublePos[1][2] : kSingleEnemyPos[2];

        if (t < 0.36f) {
            float p = Clamp01(t / 0.36f);
            SIM_Battle3DActor *tr = &frame->actors[2];
            tr->visible = 1;
            tr->kind = SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER;
            tr->trainerClass = sG5.enemyTrainerClass;
            tr->worldX = kTrainerEnemyPos[0] + p * 3.8f;
            tr->worldY = kTrainerEnemyPos[1] + p * 0.4f;
            tr->worldZ = kTrainerEnemyPos[2];
            tr->scale = 1.05f * (1.0f - 0.20f * p);
            tr->alpha = 1.0f - p;

            // Spinning Poké Ball arcing into position above far pad!
            SIM_Battle3DActor *ball = &frame->actors[1];
            ball->visible = 1;
            ball->kind = SIM_BATTLE3D_ACTOR_POKEBALL;
            ball->worldX = ex + (1.0f - p) * 1.4f;
            ball->worldY = 1.6f + sinf(p * 3.14159265f) * 3.6f + p * 1.4f;
            ball->worldZ = ez - (1.0f - p) * 1.6f;
            ball->scale = 1.05f;
            ball->alpha = 1.0f;
            ball->frameIndex = (int)(t * 24.0f);

            // Hide enemy mon until burst!
            for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
                if (!frame->battlers[i].isPlayer) frame->battlers[i].alpha = 0.0f;
            }
        } else if (t < 0.96f) {
            float bp = Clamp01((t - 0.36f) / 0.36f);
            if (bp < 1.0f) {
                frame->burst.active = 1;
                frame->burst.worldX = ex;
                frame->burst.worldY = 2.6f;
                frame->burst.worldZ = ez;
                frame->burst.progress = bp;
                frame->burst.radius = 1.15f;
                frame->burst.color[0] = 1.0f;
                frame->burst.color[1] = 0.95f;
                frame->burst.color[2] = 0.72f;
            }
            float pop = Clamp01((t - 0.36f) / 0.24f);
            float drop = Clamp01((t - 0.62f) / 0.20f);
            float liftY = (1.0f - drop * drop) * 2.4f;
            for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
                if (!frame->battlers[i].isPlayer && frame->battlers[i].visible) {
                    frame->battlers[i].worldY += liftY;
                    frame->battlers[i].modelScale *= (0.15f + 0.95f * BrakeEase(pop)) * (1.0f - 0.08f * drop);
                    frame->battlers[i].flashAmount = 1.0f - Clamp01((t - 0.42f) / 0.26f);
                    frame->battlers[i].alpha = 1.0f;
                }
            }
            if (t >= 0.81f && t < 0.84f) {
                CamTriggerShake(0, 0.22f, 0.14f);
            }
        } else {
            sG5.enemySendOutDone = TRUE;
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
        }
        break;
    }

    case GEN5_PHASE_PLAYER_THROW: {
        // player_trainer_appear.s + player_send_out.s (matches sendout_sheet.png frames 9-16 FRAME-FOR-FRAME!):
        // 0.00..0.46s: Camera sweeps behind Dawn/Lucas holding Poké Ball in bottom-left foreground; enemy shrinks 0.65x for depth!
        // 0.46..1.05s: Dawn/Lucas plays ALL 5 throw frames (0->1->2->3->4), slides left & fades out;
        //              Spinning Poké Ball arcs from Dawn's hand across sky onto near circular pad!
        // 1.05..1.48s: Golden-white radial starburst bursts at near pad + Chimchar pops in pure white & drops onto pad!
        // 1.48..1.72s: Camera pulls smoothly back to CAMERA_DEFAULT (6.7, 6.7, 17.3) with both Pokémon at 1.0x!
        const float t = sG5.phaseTime;
        const float px = isDoubles ? kDoublePos[0][0] : kSinglePlayerPos[0];
        const float pz = isDoubles ? kDoublePos[0][2] : kSinglePlayerPos[2];

        // Scale enemy slightly down while over Dawn's shoulder for exact BW2 perspective!
        float enemyShrink = (t < 1.42f) ? (1.0f - 0.30f * Clamp01(t / 0.35f))
                                        : (0.70f + 0.30f * Clamp01((t - 1.42f) / 0.24f));
        for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
            if (!frame->battlers[i].isPlayer && frame->battlers[i].visible) {
                frame->battlers[i].modelScale *= enemyShrink;
            }
        }

        // Dawn / Lucas animated 5-frame back-throw actor!
        if (t < 1.10f) {
            SIM_Battle3DActor *pl = &frame->actors[0];
            pl->visible = 1;
            pl->kind = (sG5.playerGender == 1) ? SIM_BATTLE3D_ACTOR_TRAINER_DAWN
                                               : SIM_BATTLE3D_ACTOR_TRAINER_LUCAS;
            float slideIn = BrakeEase(Clamp01(t / 0.34f));
            float slideOut = Clamp01((t - 0.88f) / 0.26f);
            pl->worldX = -(1.0f - slideIn) * 0.42f - slideOut * 0.68f;
            pl->worldY = 0.0f;
            pl->worldZ = 0.0f;
            pl->scale = 1.0f;
            pl->alpha = slideIn * (1.0f - slideOut);

            // Exact 5-frame throw sequence from back_player_{f,m}.png!
            if (t < 0.46f)      pl->frameIndex = 0; // Holding Poké Ball at hip
            else if (t < 0.56f) pl->frameIndex = 1; // Pulling arm back
            else if (t < 0.66f) pl->frameIndex = 2; // High wind-up backswing
            else if (t < 0.78f) pl->frameIndex = 3; // Arm thrust forward (RELEASE!)
            else                pl->frameIndex = 4; // Follow-through sliding off left!
        }

        // Spinning Poké Ball parabolic arc from Dawn's throwing hand to near circular pad!
        if (t >= 0.68f && t < 1.08f) {
            float bp = Clamp01((t - 0.68f) / 0.40f);
            SIM_Battle3DActor *ball = &frame->actors[1];
            ball->visible = 1;
            ball->kind = SIM_BATTLE3D_ACTOR_POKEBALL;
            float sx = -3.80f;
            float sy = 1.65f;
            float sz = 11.40f;
            ball->worldX = sx + (px - sx) * bp;
            ball->worldZ = sz + (pz - sz) * bp;
            ball->worldY = sy + (2.3f - sy) * bp + sinf(bp * 3.14159265f) * 3.6f;
            ball->scale = 1.15f - 0.25f * bp;
            ball->alpha = 1.0f;
            ball->frameIndex = (int)((t - 0.68f) * 28.0f);
        }

        // Hide player Pokémon until starburst!
        if (t < 1.06f) {
            for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
                if (frame->battlers[i].isPlayer) frame->battlers[i].alpha = 0.0f;
            }
        } else {
            // BW2 golden-white radial starburst + 8 sparkle orbs!
            float burstP = Clamp01((t - 1.06f) / 0.36f);
            if (burstP < 1.0f) {
                frame->burst.active = 1;
                frame->burst.worldX = px;
                frame->burst.worldY = 2.4f;
                frame->burst.worldZ = pz;
                frame->burst.progress = burstP;
                frame->burst.radius = 1.30f;
                frame->burst.color[0] = 1.0f;
                frame->burst.color[1] = 0.95f;
                frame->burst.color[2] = 0.72f;
            }
            float pop = Clamp01((t - 1.06f) / 0.22f);
            float drop = Clamp01((t - 1.28f) / 0.16f);
            float liftY = (1.0f - drop * drop) * 2.2f;
            for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
                if (frame->battlers[i].isPlayer && frame->battlers[i].visible) {
                    frame->battlers[i].worldY += liftY;
                    frame->battlers[i].modelScale *= (0.15f + 0.95f * BrakeEase(pop)) * (1.0f - 0.08f * drop);
                    frame->battlers[i].flashAmount = 1.0f - Clamp01((t - 1.10f) / 0.24f);
                    frame->battlers[i].alpha = 1.0f;
                }
            }
            if (t >= 1.43f && t < 1.46f) {
                CamTriggerShake(0, 0.24f, 0.14f);
                // Pull smoothly back to CAMERA_DEFAULT (6.7, 6.7, 17.3)!
                CamMoveTo(kCamDefaultPos, kCamDefaultTgt, 0.26f);
            }
        }

        if (t >= 1.72f) {
            sG5.playerThrowDone = TRUE;
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
            sG5.idleTimer = 0.0f;
        }
        break;
    }

    case GEN5_PHASE_MOVE_ATTACK: {
        // Hold attacker/defender framing during move animation, then smoothly pull back to CAMERA_DEFAULT!
        if (!frame->moveAnimActive && sG5.phaseTime >= 0.45f) {
            CamMoveTo(kCamDefaultPos, kCamDefaultTgt, 0.30f);
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
            sG5.idleTimer = 0.0f;
        }
        break;
    }

    case GEN5_PHASE_FAINT: {
        if (sG5.phaseTime >= 0.65f) {
            CamMoveTo(kCamDefaultPos, kCamDefaultTgt, 0.28f);
            sG5.phase = GEN5_PHASE_IDLE;
            sG5.phaseTime = 0.0f;
        }
        break;
    }

    case GEN5_PHASE_IDLE:
    default: {
        // Keep opponent trainer visible if battle is a trainer battle & enemy not yet sent out!
        if (sG5.isTrainerBattle && !sG5.enemyEverVisible) {
            SIM_Battle3DActor *tr = &frame->actors[2];
            tr->visible = 1;
            tr->kind = SIM_BATTLE3D_ACTOR_OPPONENT_TRAINER;
            tr->trainerClass = sG5.enemyTrainerClass;
            tr->worldX = kTrainerEnemyPos[0];
            tr->worldY = kTrainerEnemyPos[1];
            tr->worldZ = kTrainerEnemyPos[2];
            tr->scale = 1.05f;
            tr->alpha = 1.0f;
            tr->frameIndex = (int)(sG5.totalTime * 6.0f);
        } else {
            StepIdleCameraDrift(menuOpen);
        }
        break;
    }
    }

    // 5. Apply hit-flash decay & faint drop/fade across all battlers
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; ++i) {
        if (sG5.hitFlash[i] > 0.0f) {
            sG5.hitFlash[i] = Clamp01(sG5.hitFlash[i] - GEN5_DT * 3.8f);
            frame->battlers[i].hitFlash = sG5.hitFlash[i];
            // Classic BW2 hit blink!
            if (((int)(sG5.hitFlash[i] * 18.0f) & 1) != 0 && sG5.hitFlash[i] > 0.2f) {
                frame->battlers[i].alpha *= 0.25f;
            }
        }
        if (sG5.faintProgress[i] > 0.0f) {
            sG5.faintProgress[i] = Clamp01(sG5.faintProgress[i] + GEN5_DT * 1.9f);
            frame->battlers[i].worldY -= sG5.faintProgress[i] * 4.5f;
            frame->battlers[i].alpha *= (1.0f - sG5.faintProgress[i]);
            if (sG5.faintProgress[i] >= 1.0f && !frame->battlers[i].visible) {
                sG5.faintProgress[i] = 0.0f;
            }
        }
    }

    // 6. Advance camera interpolation & shake (exact pokebw2 BattleViewCamera_Update)
    if (sG5.moving) {
        sG5.moveElapsed += GEN5_DT;
        float u = Clamp01(sG5.moveElapsed / sG5.moveDur);
        float e = (sG5.phase == GEN5_PHASE_IDLE) ? SmoothStep(u) : BrakeEase(u);
        Vec3Lerp(sG5.eye, sG5.fromEye, sG5.toEye, e);
        Vec3Lerp(sG5.tgt, sG5.fromTgt, sG5.toTgt, e);
        if (u >= 1.0f) {
            sG5.moving = FALSE;
        }
    }

    float shakeX = 0.0f, shakeY = 0.0f;
    if (sG5.shakeDur > 0.0f && sG5.shakeElapsed < sG5.shakeDur) {
        sG5.shakeElapsed += GEN5_DT;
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
    if (sG5.phase == GEN5_PHASE_TRAINER_APPEAR ||
        sG5.phase == GEN5_PHASE_WILD_APPEAR ||
        sG5.phase == GEN5_PHASE_ENEMY_SENDOUT ||
        sG5.phase == GEN5_PHASE_PLAYER_THROW) {
        return TRUE;
    }
    // Keep legacy 2D trainers & intro balls suppressed throughout the opening send-out handoff
    // until both sides have entered the field!
    if (!sG5.playerThrowDone || (sG5.isTrainerBattle && !sG5.enemySendOutDone)) {
        return TRUE;
    }
    return FALSE;
}

// ---- Gen 5 parity contract stubs (worker A replaces these) ----
void BattleGen5Cam_BeginTrainerEncounter(void)
{
}

void BattleGen5Cam_BeginSendOut(int battler, int ballType, BOOL fromTrainer)
{
    (void)battler;
    (void)ballType;
    (void)fromTrainer;
}

BOOL BattleGen5Cam_IsBallOpened(int battler)
{
    (void)battler;
    return TRUE;
}

BOOL BattleGen5Cam_IsMonLanded(int battler)
{
    (void)battler;
    return TRUE;
}

BOOL BattleGen5Cam_IsSendOutDone(int battler)
{
    (void)battler;
    return TRUE;
}
