#include "battle/battle_bdsp_cam.h"
#include "battle/battle_bdsp_capture.h"
#include "battle/battle_bdsp_seq.h"
#include "battle/battle_bdsp_trainer.h"

#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/moves.h"
#include "move_table.h"

#include "battle/battle_context.h"
#include "battle/battle_hud.h"
#include "battle/battle_system.h"

extern void BattleStageCamera_GetBdspDeltas(float *yawDeg, float *pitchDeg, float *distScale, float *fovScale, float *shakeX, float *shakeY, int *isIdle);

#ifdef SDK_PORT
extern const char *SIM_Platform_WritableDir(void) __attribute__((weak));
extern const char *SIM_Platform_DataDir(void) __attribute__((weak));
#endif

#define BDSP_CAM_DT                      (1.0f / 60.0f)
#define BDSP_CAM_MAX_KEYS                32
#define BDSP_CAM_MAX_FILE_BYTES          (256u * 1024u)
#define BDSP_CAM_MIN_EYE_Y               0.45f
#define BDSP_CAM_MIN_FOV                 22.0f
#define BDSP_CAM_MAX_FOV                 52.0f
#define BDSP_CAM_MAX_RADIUS_XZ           8.795f

#define BDSP_CAM_INTRO_WILD_CRY_DUR      1.15f
#define BDSP_CAM_INTRO_WILD_TOTAL_DUR    2.00f
#define BDSP_CAM_INTRO_TRAINER_SWEEP_DUR 1.10f
#define BDSP_CAM_INTRO_TRAINER_TOTAL_DUR 2.10f
#define BDSP_CAM_THROW_BEAT1_DUR         0.52f
#define BDSP_CAM_THROW_RELEASE_T         0.35f
#define BDSP_CAM_THROW_BURST_T           0.85f
#define BDSP_CAM_THROW_TOTAL_DUR         1.35f
#define BDSP_CAM_CAP_THROW_DUR           0.45f
#define BDSP_CAM_CAP_DROP_DUR            0.58f
#define BDSP_CAM_CAP_CAUGHT_LIFT_DUR     0.45f

enum BdspCamClipId {
    CAM_CLIP_INTRO_WILD = 0,
    CAM_CLIP_THROW_CUT,
    CAM_CLIP_WAIT_IDLE_0,
    CAM_CLIP_WAIT_IDLE_1,
    CAM_CLIP_WAIT_IDLE_2,
    CAM_CLIP_ATTACK_PLAYER,
    CAM_CLIP_ATTACK_ENEMY,
    CAM_CLIP_HIT_PLAYER,
    CAM_CLIP_HIT_ENEMY,
    CAM_CLIP_FAINT_CUT,
    CAM_CLIP_COUNT
};

static const char *const sClipNames[CAM_CLIP_COUNT] = {
    "intro_wild",
    "throw_cut",
    "wait_idle_0",
    "wait_idle_1",
    "wait_idle_2",
    "attack_player",
    "attack_enemy",
    "hit_player",
    "hit_enemy",
    "faint_cut",
};

enum BdspCamMode {
    CAM_MODE_UNINIT = 0,
    CAM_MODE_INTRO,
    CAM_MODE_THROW,
    CAM_MODE_IDLE,
    CAM_MODE_ATTACK,
    CAM_MODE_HIT,
    CAM_MODE_FAINT,
    CAM_MODE_SPECIAL_2SHOT,
    CAM_MODE_RETURN_HOME,
    CAM_MODE_CAPTURE
};

typedef struct BdspCamPose {
    float eye[3];
    float target[3];
    float fov;
} BdspCamPose;

typedef struct BdspCamKey {
    float t;
    float eye[3];
    float target[3];
    float fov;
} BdspCamKey;

typedef struct BdspCamClip {
    BOOL loaded;
    BOOL loop;
    float duration;
    int numKeys;
    BdspCamKey keys[BDSP_CAM_MAX_KEYS];
} BdspCamClip;

typedef struct BdspCamBank {
    BOOL attempted;
    BOOL loadedFromJson;
    BdspCamPose home;
    BdspCamClip clips[CAM_CLIP_COUNT];
} BdspCamBank;

typedef struct BdspCamState {
    int mode;
    int activeClip;
    float clipTime;
    int idleCycleIdx;
    int idlePassDir; // +1 forward, -1 reverse for smooth ping-pong
    BOOL isTrainerBattle;
    BOOL playerSeenVisible;
    BOOL throwTriggered;
    BOOL pendingAttack;
    int pendingAttacker;
    int pendingAttackDefender;
    u16 pendingMove;
    BOOL pendingHit;
    int pendingDefender;
    BOOL pendingFaint;
    int pendingFaintBattler;
    BOOL faintIsPlayer;
    BOOL specialAtkIsPlayer;
    BOOL specialIsDoubles;
    int specialAttacker;
    int specialDefender;
    float specialAtkPos[2];
    float specialDefPos[2];
    BOOL specialAwaitHit;
    float specialHoldTime;
    int capturePhase;
    float capturePhaseTime;
    float captureBallPos[3];
    float captureMonPos[3];
    BOOL captureHasBallPos;
    BOOL captureHasMonPos;
    BOOL hasLastPose;
    BOOL wasSeqCam;
    BdspCamPose seqEntryFrom;
    BOOL hasSeqEntryFrom;
    BdspCamPose lastPose;
    BdspCamPose blendFrom;
    float blendTime;
    float blendDur;
    u32 frameCount;
} BdspCamState;

static BdspCamBank sBank;
static BdspCamState sCam;

static float Clampf(float v, float lo, float hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static float Smoothstep01(float u)
{
    u = Clampf(u, 0.0f, 1.0f);
    return u * u * (3.0f - 2.0f * u);
}

static void LerpPose(const BdspCamPose *a, const BdspCamPose *b, float u, BdspCamPose *out)
{
    float s = Smoothstep01(u);
    float inv = 1.0f - s;
    int i;

    for (i = 0; i < 3; i++) {
        out->eye[i] = a->eye[i] * inv + b->eye[i] * s;
        out->target[i] = a->target[i] * inv + b->target[i] * s;
    }
    out->fov = a->fov * inv + b->fov * s;
}

static void ClampPose(BdspCamPose *p)
{
    int i;
    float r;

    for (i = 0; i < 3; i++) {
        if (!isfinite(p->eye[i]) || !isfinite(p->target[i])) {
            *p = sBank.home;
            return;
        }
    }
    if (!isfinite(p->fov)) {
        p->fov = sBank.home.fov;
    }

    r = sqrtf(p->eye[0] * p->eye[0] + p->eye[2] * p->eye[2]);
    if (r > BDSP_CAM_MAX_RADIUS_XZ && r > 0.001f) {
        float scale = BDSP_CAM_MAX_RADIUS_XZ / r;
        p->eye[0] *= scale;
        p->eye[2] *= scale;
    }

    if (p->eye[1] < BDSP_CAM_MIN_EYE_Y) {
        p->eye[1] = BDSP_CAM_MIN_EYE_Y;
    }

    p->fov = Clampf(p->fov, BDSP_CAM_MIN_FOV, BDSP_CAM_MAX_FOV);
}

static void SetKey(BdspCamClip *c, int idx, float t, float ex, float ey, float ez, float tx, float ty, float tz, float fov)
{
    if (idx < 0 || idx >= BDSP_CAM_MAX_KEYS) {
        return;
    }
    c->keys[idx].t = t;
    c->keys[idx].eye[0] = ex;
    c->keys[idx].eye[1] = ey;
    c->keys[idx].eye[2] = ez;
    c->keys[idx].target[0] = tx;
    c->keys[idx].target[1] = ty;
    c->keys[idx].target[2] = tz;
    c->keys[idx].fov = fov;
    if (idx + 1 > c->numKeys) {
        c->numKeys = idx + 1;
    }
}

// Switch-accurate Singles foreground HOME camera framing (matches ref_switch_infernape_garchomp.png):
// pulled closer and slightly lower behind the player Pokemon's right shoulder (r ~ 6.50m <= 8.75m)
// so the player Pokemon & flame sit prominently in the left foreground while the enemy Pokemon +
// standing opponent trainer sit cleanly centered-right with zero HP card or action button overlap.
static void ApplySinglesHomeAndIdlePoses(void)
{
    int id;
    BdspCamClip *c;

    // Slightly wider right-shoulder framing (r=7.18m <= 8.75m) matching Switch ref_switch_infernape_garchomp.png:
    // frames player Pokemon & flame cleanly on left, enemy centered-right, and standing opponent trainer
    // completely unobstructed on open floor to the enemy's right.
    sBank.home.eye[0] = -3.15f;
    sBank.home.eye[1] = 1.78f;
    sBank.home.eye[2] = 6.45f;
    sBank.home.target[0] = 0.74f;
    sBank.home.target[1] = 0.98f;
    sBank.home.target[2] = -0.58f;
    sBank.home.fov = 34.5f;

    for (id = CAM_CLIP_WAIT_IDLE_0; id <= CAM_CLIP_WAIT_IDLE_2; id++) {
        c = &sBank.clips[id];
        memset(c, 0, sizeof(*c));
        c->loaded = TRUE;
        c->loop = TRUE;
        c->duration = 10.0f;
        SetKey(c, 0,  0.00f, -3.24f, 1.77f, 6.39f, 0.76f, 0.97f, -0.60f, 34.3f);
        SetKey(c, 1,  5.00f, -3.06f, 1.80f, 6.51f, 0.72f, 0.99f, -0.56f, 34.7f);
        SetKey(c, 2, 10.00f, -3.24f, 1.77f, 6.39f, 0.76f, 0.97f, -0.60f, 34.3f);
    }

    // Align Singles intro/throw/attack/hit clip terminal return keys onto sBank.home (Opus P1-4: zero bounce!).
    static const int kReturnClips[] = {
        CAM_CLIP_INTRO_WILD, CAM_CLIP_THROW_CUT,
        CAM_CLIP_ATTACK_PLAYER, CAM_CLIP_ATTACK_ENEMY,
        CAM_CLIP_HIT_PLAYER, CAM_CLIP_HIT_ENEMY
    };
    for (int i = 0; i < (int)(sizeof(kReturnClips) / sizeof(kReturnClips[0])); i++) {
        c = &sBank.clips[kReturnClips[i]];
        if (c->loaded && c->numKeys >= 2) {
            BdspCamKey *last = &c->keys[c->numKeys - 1];
            last->eye[0] = sBank.home.eye[0];
            last->eye[1] = sBank.home.eye[1];
            last->eye[2] = sBank.home.eye[2];
            last->target[0] = sBank.home.target[0];
            last->target[1] = sBank.home.target[1];
            last->target[2] = sBank.home.target[2];
            last->fov = sBank.home.fov;
        }
    }
}

// Built-in clean procedural fallback clips used only when battle_cameras.json is absent.
static void PopulateFallbackBank(void)
{
    BdspCamClip *c;

    memset(&sBank.clips, 0, sizeof(sBank.clips));

    // intro_wild (ee300 fallback: low-angle wild cry reveal -> wide HOME, r <= 8.80m)
    c = &sBank.clips[CAM_CLIP_INTRO_WILD];
    c->loaded = TRUE;
    c->loop = FALSE;
    c->duration = BDSP_CAM_INTRO_WILD_TOTAL_DUR;
    SetKey(c, 0, 0.00f,  0.35f, 0.88f, 0.85f,  2.25f, 0.72f, -2.08f, 32.5f);
    SetKey(c, 1, 1.15f, -0.55f, 1.18f, 2.05f,  2.05f, 0.85f, -1.95f, 34.0f);
    SetKey(c, 2, 2.00f, -2.62f, 1.75f, 5.95f,  0.52f, 1.00f, -0.62f, 34.0f);

    // throw_cut (ee400 fallback: front-right 3/4 throw close-up -> arc/burst -> HOME, r <= 8.80m)
    c = &sBank.clips[CAM_CLIP_THROW_CUT];
    c->loaded = TRUE;
    c->loop = FALSE;
    c->duration = BDSP_CAM_THROW_TOTAL_DUR;
    SetKey(c, 0, 0.00f, -1.55f, 1.42f, 4.65f, -3.65f, 1.10f,  3.65f, 34.5f);
    SetKey(c, 1, 0.35f, -1.68f, 1.48f, 4.92f, -3.42f, 1.15f,  3.42f, 34.5f);
    SetKey(c, 2, 0.52f, -2.30f, 1.70f, 5.75f, -2.80f, 1.14f,  2.80f, 35.2f);
    SetKey(c, 3, 0.85f, -3.15f, 2.18f, 7.05f, -1.05f, 1.18f,  0.95f, 36.8f);
    SetKey(c, 4, 1.35f, -2.62f, 1.75f, 5.95f,  0.52f, 1.00f, -0.62f, 34.0f);

    // attack_player (r <= 9.13m: gentle push-in keeping BOTH battlers cleanly composed)
    c = &sBank.clips[CAM_CLIP_ATTACK_PLAYER];
    c->loaded = TRUE;
    c->loop = FALSE;
    c->duration = 1.95f;
    SetKey(c, 0, 0.00f, -3.70f, 2.42f, 8.00f, 0.25f, 1.38f, -1.35f, 36.5f);
    SetKey(c, 1, 0.65f, -3.45f, 2.32f, 7.55f, 0.55f, 1.32f, -1.55f, 35.2f);
    SetKey(c, 2, 1.40f, -3.15f, 2.35f, 7.65f, 0.85f, 1.32f, -1.80f, 35.5f);
    SetKey(c, 3, 1.95f, -3.45f, 2.52f, 8.45f, 0.60f, 1.45f, -2.00f, 38.0f);

    // attack_enemy (r <= 9.13m: gentle counter-angle keeping enemy attack & player clearly visible)
    c = &sBank.clips[CAM_CLIP_ATTACK_ENEMY];
    c->loaded = TRUE;
    c->loop = FALSE;
    c->duration = 1.65f;
    SetKey(c, 0, 0.00f, -3.05f, 2.38f, 7.85f, 0.85f, 1.30f, -1.75f, 35.8f);
    SetKey(c, 1, 0.60f, -3.30f, 2.32f, 7.75f, 0.40f, 1.30f, -1.15f, 35.5f);
    SetKey(c, 2, 1.15f, -3.85f, 2.40f, 8.20f, -0.15f, 1.34f, -0.55f, 36.2f);
    SetKey(c, 3, 1.65f, -3.45f, 2.52f, 8.45f, 0.60f, 1.45f, -2.00f, 38.0f);

    // hit_player & hit_enemy (r <= 9.13m: subtle composed emphasis without teleport jumps)
    c = &sBank.clips[CAM_CLIP_HIT_PLAYER];
    c->loaded = TRUE;
    c->loop = FALSE;
    c->duration = 0.85f;
    SetKey(c, 0, 0.00f, -3.90f, 2.38f, 8.05f, -0.25f, 1.32f, -0.45f, 35.8f);
    SetKey(c, 1, 0.40f, -3.80f, 2.42f, 8.20f,  0.05f, 1.36f, -0.95f, 36.5f);
    SetKey(c, 2, 0.85f, -3.45f, 2.52f, 8.45f,  0.60f, 1.45f, -2.00f, 38.0f);

    c = &sBank.clips[CAM_CLIP_HIT_ENEMY];
    c->loaded = TRUE;
    c->loop = FALSE;
    c->duration = 0.85f;
    SetKey(c, 0, 0.00f, -3.10f, 2.35f, 7.55f,  0.95f, 1.30f, -1.85f, 35.0f);
    SetKey(c, 1, 0.40f, -3.30f, 2.44f, 8.05f,  0.80f, 1.38f, -1.92f, 36.5f);
    SetKey(c, 2, 0.85f, -3.45f, 2.52f, 8.45f,  0.60f, 1.45f, -2.00f, 38.0f);

    // faint_cut
    c = &sBank.clips[CAM_CLIP_FAINT_CUT];
    c->loaded = TRUE;
    c->loop = FALSE;
    c->duration = 1.4f;
    SetKey(c, 0, 0.00f, -0.25f, 1.45f, 2.50f, 2.30f, 0.95f, -2.10f, 30.0f);
    SetKey(c, 1, 0.55f, -0.95f, 2.15f, 4.10f, 2.15f, 0.72f, -2.10f, 32.5f);
    SetKey(c, 2, 1.05f, -2.10f, 2.55f, 6.20f, 1.45f, 0.95f, -2.05f, 35.5f);
    SetKey(c, 3, 1.40f, -3.05f, 2.68f, 7.80f, 0.85f, 1.30f, -2.00f, 37.2f);
}

// --- Minimal, zero-dependency, allocation-free JSON scanner for battle_cameras.json ---

typedef struct JsonCursor {
    const char *p;
    const char *end;
} JsonCursor;

static void JsonSkipWs(JsonCursor *c)
{
    while (c->p < c->end && (*c->p == ' ' || *c->p == '\t' || *c->p == '\r' || *c->p == '\n')) {
        c->p++;
    }
}

static BOOL JsonConsumeChar(JsonCursor *c, char ch)
{
    JsonSkipWs(c);
    if (c->p < c->end && *c->p == ch) {
        c->p++;
        return TRUE;
    }
    return FALSE;
}

static BOOL JsonParseString(JsonCursor *c, char *buf, size_t bufSize)
{
    size_t len = 0;

    JsonSkipWs(c);
    if (c->p >= c->end || *c->p != '"') {
        return FALSE;
    }
    c->p++;

    while (c->p < c->end && *c->p != '"') {
        char ch = *c->p++;
        if (ch == '\\' && c->p < c->end) {
            ch = *c->p++;
        }
        if (buf != NULL && len + 1 < bufSize) {
            buf[len++] = ch;
        }
    }
    if (c->p >= c->end || *c->p != '"') {
        return FALSE;
    }
    c->p++;
    if (buf != NULL && bufSize > 0) {
        buf[len] = '\0';
    }
    return TRUE;
}

static BOOL JsonParseFloat(JsonCursor *c, float *out)
{
    char *next = NULL;
    float val;

    JsonSkipWs(c);
    if (c->p >= c->end) {
        return FALSE;
    }
    val = strtof(c->p, &next);
    if (next == c->p) {
        return FALSE;
    }
    c->p = next;
    *out = val;
    return TRUE;
}

static BOOL JsonParseBool(JsonCursor *c, BOOL *out)
{
    JsonSkipWs(c);
    if (c->end - c->p >= 4 && memcmp(c->p, "true", 4) == 0) {
        c->p += 4;
        *out = TRUE;
        return TRUE;
    }
    if (c->end - c->p >= 5 && memcmp(c->p, "false", 5) == 0) {
        c->p += 5;
        *out = FALSE;
        return TRUE;
    }
    return FALSE;
}

static BOOL JsonParseVec3(JsonCursor *c, float out[3])
{
    if (!JsonConsumeChar(c, '[')) {
        return FALSE;
    }
    if (!JsonParseFloat(c, &out[0]) || !JsonConsumeChar(c, ',')
        || !JsonParseFloat(c, &out[1]) || !JsonConsumeChar(c, ',')
        || !JsonParseFloat(c, &out[2]) || !JsonConsumeChar(c, ']')) {
        return FALSE;
    }
    return TRUE;
}

static BOOL JsonSkipValue(JsonCursor *c)
{
    JsonSkipWs(c);
    if (c->p >= c->end) {
        return FALSE;
    }

    if (*c->p == '"') {
        return JsonParseString(c, NULL, 0);
    }
    if (*c->p == '{') {
        c->p++;
        if (JsonConsumeChar(c, '}')) {
            return TRUE;
        }
        while (c->p < c->end) {
            if (!JsonParseString(c, NULL, 0) || !JsonConsumeChar(c, ':') || !JsonSkipValue(c)) {
                return FALSE;
            }
            if (JsonConsumeChar(c, ',')) {
                continue;
            }
            return JsonConsumeChar(c, '}');
        }
        return FALSE;
    }
    if (*c->p == '[') {
        c->p++;
        if (JsonConsumeChar(c, ']')) {
            return TRUE;
        }
        while (c->p < c->end) {
            if (!JsonSkipValue(c)) {
                return FALSE;
            }
            if (JsonConsumeChar(c, ',')) {
                continue;
            }
            return JsonConsumeChar(c, ']');
        }
        return FALSE;
    }

    // Number, boolean, or null literal
    while (c->p < c->end && *c->p != ',' && *c->p != '}' && *c->p != ']'
        && *c->p != ' ' && *c->p != '\t' && *c->p != '\r' && *c->p != '\n') {
        c->p++;
    }
    return TRUE;
}

static BOOL JsonParsePoseObj(JsonCursor *c, BdspCamPose *pose)
{
    char key[32];

    if (!JsonConsumeChar(c, '{')) {
        return FALSE;
    }
    if (JsonConsumeChar(c, '}')) {
        return TRUE;
    }
    while (c->p < c->end) {
        if (!JsonParseString(c, key, sizeof(key)) || !JsonConsumeChar(c, ':')) {
            return FALSE;
        }
        if (strcmp(key, "eye") == 0) {
            if (!JsonParseVec3(c, pose->eye)) {
                return FALSE;
            }
        } else if (strcmp(key, "target") == 0) {
            if (!JsonParseVec3(c, pose->target)) {
                return FALSE;
            }
        } else if (strcmp(key, "fov") == 0) {
            if (!JsonParseFloat(c, &pose->fov)) {
                return FALSE;
            }
        } else {
            if (!JsonSkipValue(c)) {
                return FALSE;
            }
        }
        if (JsonConsumeChar(c, ',')) {
            continue;
        }
        return JsonConsumeChar(c, '}');
    }
    return FALSE;
}

static BOOL JsonParseKeyObj(JsonCursor *c, BdspCamKey *out)
{
    char key[32];

    memset(out, 0, sizeof(*out));
    out->fov = 38.0f;

    if (!JsonConsumeChar(c, '{')) {
        return FALSE;
    }
    if (JsonConsumeChar(c, '}')) {
        return TRUE;
    }
    while (c->p < c->end) {
        if (!JsonParseString(c, key, sizeof(key)) || !JsonConsumeChar(c, ':')) {
            return FALSE;
        }
        if (strcmp(key, "t") == 0) {
            if (!JsonParseFloat(c, &out->t)) {
                return FALSE;
            }
        } else if (strcmp(key, "eye") == 0) {
            if (!JsonParseVec3(c, out->eye)) {
                return FALSE;
            }
        } else if (strcmp(key, "target") == 0) {
            if (!JsonParseVec3(c, out->target)) {
                return FALSE;
            }
        } else if (strcmp(key, "fov") == 0) {
            if (!JsonParseFloat(c, &out->fov)) {
                return FALSE;
            }
        } else {
            if (!JsonSkipValue(c)) {
                return FALSE;
            }
        }
        if (JsonConsumeChar(c, ',')) {
            continue;
        }
        return JsonConsumeChar(c, '}');
    }
    return FALSE;
}

static BOOL JsonParseClipObj(JsonCursor *c, BdspCamClip *clip)
{
    char key[32];
    BdspCamClip parsed;

    memset(&parsed, 0, sizeof(parsed));
    if (!JsonConsumeChar(c, '{')) {
        return FALSE;
    }
    if (JsonConsumeChar(c, '}')) {
        return TRUE;
    }
    while (c->p < c->end) {
        if (!JsonParseString(c, key, sizeof(key)) || !JsonConsumeChar(c, ':')) {
            return FALSE;
        }
        if (strcmp(key, "duration") == 0) {
            if (!JsonParseFloat(c, &parsed.duration)) {
                return FALSE;
            }
        } else if (strcmp(key, "loop") == 0) {
            if (!JsonParseBool(c, &parsed.loop)) {
                return FALSE;
            }
        } else if (strcmp(key, "keys") == 0) {
            if (!JsonConsumeChar(c, '[')) {
                return FALSE;
            }
            if (!JsonConsumeChar(c, ']')) {
                while (c->p < c->end) {
                    BdspCamKey k;
                    if (!JsonParseKeyObj(c, &k)) {
                        return FALSE;
                    }
                    if (parsed.numKeys < BDSP_CAM_MAX_KEYS) {
                        parsed.keys[parsed.numKeys++] = k;
                    }
                    if (JsonConsumeChar(c, ',')) {
                        continue;
                    }
                    if (!JsonConsumeChar(c, ']')) {
                        return FALSE;
                    }
                    break;
                }
            }
        } else {
            if (!JsonSkipValue(c)) {
                return FALSE;
            }
        }
        if (JsonConsumeChar(c, ',')) {
            continue;
        }
        if (!JsonConsumeChar(c, '}')) {
            return FALSE;
        }
        break;
    }

    if (parsed.numKeys >= 2 && parsed.duration > 0.05f) {
        parsed.loaded = TRUE;
        *clip = parsed;
    }
    return TRUE;
}

static int FindClipIdByName(const char *name)
{
    int i;

    for (i = 0; i < CAM_CLIP_COUNT; i++) {
        if (strcmp(name, sClipNames[i]) == 0) {
            return i;
        }
    }
    return -1;
}

static BOOL ParseCameraBankJson(const char *data, size_t size)
{
    JsonCursor cur;
    char key[48];
    int parsedCount = 0;

    cur.p = data;
    cur.end = data + size;

    if (!JsonConsumeChar(&cur, '{')) {
        return FALSE;
    }
    if (JsonConsumeChar(&cur, '}')) {
        return FALSE;
    }

    while (cur.p < cur.end) {
        if (!JsonParseString(&cur, key, sizeof(key)) || !JsonConsumeChar(&cur, ':')) {
            return FALSE;
        }
        if (strcmp(key, "home") == 0) {
            if (!JsonParsePoseObj(&cur, &sBank.home)) {
                return FALSE;
            }
            ClampPose(&sBank.home);
        } else if (strcmp(key, "clips") == 0) {
            char cname[48];
            if (!JsonConsumeChar(&cur, '{')) {
                return FALSE;
            }
            if (!JsonConsumeChar(&cur, '}')) {
                while (cur.p < cur.end) {
                    int cid;
                    if (!JsonParseString(&cur, cname, sizeof(cname)) || !JsonConsumeChar(&cur, ':')) {
                        return FALSE;
                    }
                    cid = FindClipIdByName(cname);
                    if (cid >= 0) {
                        if (!JsonParseClipObj(&cur, &sBank.clips[cid])) {
                            return FALSE;
                        }
                        if (sBank.clips[cid].loaded) {
                            parsedCount++;
                        }
                    } else {
                        if (!JsonSkipValue(&cur)) {
                            return FALSE;
                        }
                    }
                    if (JsonConsumeChar(&cur, ',')) {
                        continue;
                    }
                    if (!JsonConsumeChar(&cur, '}')) {
                        return FALSE;
                    }
                    break;
                }
            }
        } else {
            if (!JsonSkipValue(&cur)) {
                return FALSE;
            }
        }

        if (JsonConsumeChar(&cur, ',')) {
            continue;
        }
        if (!JsonConsumeChar(&cur, '}')) {
            return FALSE;
        }
        break;
    }

    return parsedCount > 0;
}

static BOOL TryLoadJsonFile(const char *path)
{
    FILE *fp;
    long sz;
    char *buf;
    size_t nread;
    BOOL ok;

    if (path == NULL || path[0] == '\0') {
        return FALSE;
    }

    fp = fopen(path, "rb");
    if (fp == NULL) {
        return FALSE;
    }

    if (fseek(fp, 0, SEEK_END) != 0) {
        fclose(fp);
        return FALSE;
    }
    sz = ftell(fp);
    if (sz <= 2 || (unsigned long)sz > BDSP_CAM_MAX_FILE_BYTES) {
        fclose(fp);
        return FALSE;
    }
    rewind(fp);

    buf = (char *)malloc((size_t)sz + 1u);
    if (buf == NULL) {
        fclose(fp);
        return FALSE;
    }

    nread = fread(buf, 1, (size_t)sz, fp);
    fclose(fp);
    buf[nread] = '\0';

    ok = ParseCameraBankJson(buf, nread);
    free(buf);
    return ok;
}

static void ExpandTildePath(const char *src, char *dst, size_t dstSize)
{
    if (src == NULL || src[0] == '\0' || dstSize == 0) {
        if (dstSize > 0) {
            dst[0] = '\0';
        }
        return;
    }

    if (src[0] == '~' && (src[1] == '/' || src[1] == '\0')) {
        const char *home = getenv("HOME");
        if (home != NULL && home[0] != '\0') {
            snprintf(dst, dstSize, "%s%s", home, src + 1);
            return;
        }
    }
    snprintf(dst, dstSize, "%s", src);
}

static void EnsureCameraBankLoaded(void)
{
    char base[512];
    char path[640];
    const char *envDir;

    if (sBank.attempted) {
        return;
    }
    sBank.attempted = TRUE;
    PopulateFallbackBank();

#ifdef SDK_PORT
    // 1. SIM_BDSP_ASSETS_DIR/cameras/battle_cameras.json
    envDir = getenv("SIM_BDSP_ASSETS_DIR");
    if (!sBank.loadedFromJson && envDir != NULL && envDir[0] != '\0') {
        ExpandTildePath(envDir, base, sizeof(base));
        snprintf(path, sizeof(path), "%s/cameras/battle_cameras.json", base);
        if (TryLoadJsonFile(path)) {
            sBank.loadedFromJson = TRUE;
        }
    }

    // 2. <WritableDir>/bdsp_assets/cameras/battle_cameras.json
    if (!sBank.loadedFromJson && SIM_Platform_WritableDir != NULL) {
        const char *wdir = SIM_Platform_WritableDir();
        if (wdir != NULL && wdir[0] != '\0') {
            snprintf(path, sizeof(path), "%s/bdsp_assets/cameras/battle_cameras.json", wdir);
            if (TryLoadJsonFile(path)) {
                sBank.loadedFromJson = TRUE;
            }
        }
    }

    // 3. <DataDir>/bdsp_assets/cameras/battle_cameras.json
    if (!sBank.loadedFromJson && SIM_Platform_DataDir != NULL) {
        const char *ddir = SIM_Platform_DataDir();
        if (ddir != NULL && ddir[0] != '\0') {
            snprintf(path, sizeof(path), "%s/bdsp_assets/cameras/battle_cameras.json", ddir);
            if (TryLoadJsonFile(path)) {
                sBank.loadedFromJson = TRUE;
            }
        }
    }
#else
    (void)base;
    (void)path;
    (void)envDir;
#endif

    // Keep Switch-accurate Singles foreground HOME & calm idle breathing active
    // regardless of legacy battle_cameras.json HOME entries, while preserving all
    // attack/hit/faint clips loaded from JSON.
    ApplySinglesHomeAndIdlePoses();
}

static void SampleClip(int clipId, float t, BdspCamPose *out)
{
    const BdspCamClip *c;
    int i;

    if (clipId < 0 || clipId >= CAM_CLIP_COUNT || !sBank.clips[clipId].loaded || sBank.clips[clipId].numKeys <= 0) {
        *out = sBank.home;
        return;
    }

    c = &sBank.clips[clipId];
    if (c->numKeys == 1 || t <= c->keys[0].t) {
        memcpy(out->eye, c->keys[0].eye, sizeof(out->eye));
        memcpy(out->target, c->keys[0].target, sizeof(out->target));
        out->fov = c->keys[0].fov;
        return;
    }
    if (t >= c->keys[c->numKeys - 1].t) {
        const BdspCamKey *last = &c->keys[c->numKeys - 1];
        memcpy(out->eye, last->eye, sizeof(out->eye));
        memcpy(out->target, last->target, sizeof(out->target));
        out->fov = last->fov;
        return;
    }

    for (i = 0; i < c->numKeys - 1; i++) {
        const BdspCamKey *k0 = &c->keys[i];
        const BdspCamKey *k1 = &c->keys[i + 1];
        if (t >= k0->t && t <= k1->t) {
            float dt = k1->t - k0->t;
            float u = (dt > 0.0001f) ? (t - k0->t) / dt : 0.0f;
            BdspCamPose p0, p1;
            memcpy(p0.eye, k0->eye, sizeof(p0.eye));
            memcpy(p0.target, k0->target, sizeof(p0.target));
            p0.fov = k0->fov;
            memcpy(p1.eye, k1->eye, sizeof(p1.eye));
            memcpy(p1.target, k1->target, sizeof(p1.target));
            p1.fov = k1->fov;
            LerpPose(&p0, &p1, u, out);
            return;
        }
    }

    *out = sBank.home;
}

static BOOL IsPlayerBattler(BattleSystem *battleSys, int battler)
{
    int btype;

    if (battleSys == NULL || battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return (battler == 0);
    }

    btype = BattleSystem_GetBattlerType(battleSys, battler);
    return btype == BATTLER_TYPE_SOLO_PLAYER
        || btype == BATTLER_TYPE_PLAYER_SIDE_SLOT_1
        || btype == BATTLER_TYPE_PLAYER_SIDE_SLOT_2;
}

static void StartBlend(float duration)
{
    if (sCam.hasLastPose) {
        sCam.blendFrom = sCam.lastPose;
    } else {
        sCam.blendFrom = sBank.home;
    }
    sCam.blendTime = 0.0f;
    sCam.blendDur = duration;
}

static void TransitionToMode(int mode, int clipId, float blendDur)
{
    StartBlend(blendDur);
    sCam.mode = mode;
    sCam.activeClip = clipId;
    sCam.clipTime = 0.0f;
}

void BattleBdspCam_Reset(void)
{
    memset(&sCam, 0, sizeof(sCam));
    sCam.mode = CAM_MODE_UNINIT;
    sCam.activeClip = CAM_CLIP_WAIT_IDLE_0;
    sCam.idlePassDir = 1;
}

void BattleBdspCam_NotifyIntroStart(BOOL isTrainerBattle)
{
    EnsureCameraBankLoaded();
    sCam.isTrainerBattle = isTrainerBattle;
    // Do not rewind an already-running intro sweep when trainer enter fires mid-intro.
    if (sCam.mode == CAM_MODE_INTRO && sCam.clipTime > 0.0f) {
        return;
    }
    sCam.mode = CAM_MODE_INTRO;
    sCam.activeClip = CAM_CLIP_INTRO_WILD;
    sCam.clipTime = 0.0f;
    sCam.blendTime = 0.0f;
    sCam.blendDur = 0.0f;
    sCam.hasLastPose = FALSE;
}

void BattleBdspCam_NotifyTrainerThrow(void)
{
    EnsureCameraBankLoaded();
    sCam.throwTriggered = TRUE;
    // Crisp BDSP ee400 film cut straight onto the Beat 1 front-3/4 throw close-up on Lucas/Dawn.
    TransitionToMode(CAM_MODE_THROW, CAM_CLIP_THROW_CUT, 0.0f);
}

void BattleBdspCam_NotifyCapturePhase(int phase, const float ballWorldPos[3])
{
    if (!SIM_Battle3D_ModelsEnabled()) {
        return;
    }
    EnsureCameraBankLoaded();

    if (phase <= BDSP_CAM_CAP_NONE) {
        if (sCam.mode == CAM_MODE_CAPTURE) {
            TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, 0.38f);
            sCam.idleCycleIdx = 0;
            sCam.idlePassDir = 1;
        }
        sCam.capturePhase = BDSP_CAM_CAP_NONE;
        sCam.capturePhaseTime = 0.0f;
        sCam.captureHasBallPos = FALSE;
        sCam.captureHasMonPos = FALSE;
        return;
    }

    if (phase == BDSP_CAM_CAP_BREAKOUT) {
        // BDSP ee010 breakout: crisp cut back to HOME as the wild Pokemon bursts free!
        if (sCam.mode == CAM_MODE_CAPTURE) {
            TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, 0.0f);
            sCam.idleCycleIdx = 0;
            sCam.idlePassDir = 1;
        }
        sCam.capturePhase = BDSP_CAM_CAP_BREAKOUT;
        sCam.capturePhaseTime = 0.0f;
        return;
    }

    if (ballWorldPos != NULL
        && isfinite(ballWorldPos[0]) && isfinite(ballWorldPos[1]) && isfinite(ballWorldPos[2])) {
        sCam.captureBallPos[0] = ballWorldPos[0];
        sCam.captureBallPos[1] = ballWorldPos[1];
        sCam.captureBallPos[2] = ballWorldPos[2];
        sCam.captureHasBallPos = TRUE;

        // Anchor the steady ground mark once the ball reaches the wild Pokemon (before wobble dx shifts it).
        if ((phase == BDSP_CAM_CAP_ABSORB || phase == BDSP_CAM_CAP_DROP)
            || (!sCam.captureHasMonPos && (phase == BDSP_CAM_CAP_SHAKES || phase == BDSP_CAM_CAP_CAUGHT))) {
            sCam.captureMonPos[0] = ballWorldPos[0];
            sCam.captureMonPos[1] = 0.0f;
            sCam.captureMonPos[2] = ballWorldPos[2];
            sCam.captureHasMonPos = TRUE;
        }
    }

    if (sCam.mode == CAM_MODE_FAINT) {
        return;
    }
    if (sCam.mode != CAM_MODE_CAPTURE) {
        sCam.wasSeqCam = FALSE;
        TransitionToMode(CAM_MODE_CAPTURE, CAM_CLIP_WAIT_IDLE_0, 0.22f);
        sCam.capturePhase = phase;
        sCam.capturePhaseTime = 0.0f;
    } else if (sCam.capturePhase != phase) {
        float subBlend = (phase == BDSP_CAM_CAP_ABSORB) ? 0.20f : 0.14f;
        StartBlend(subBlend);
        sCam.capturePhase = phase;
        sCam.capturePhaseTime = 0.0f;
    }
}

void BattleBdspCam_NotifyAttack(int attacker, int defender, u16 move)
{
    sCam.pendingAttack = TRUE;
    sCam.pendingAttacker = attacker;
    sCam.pendingAttackDefender = defender;
    sCam.pendingMove = move;
}

void BattleBdspCam_NotifyHit(int defender)
{
    sCam.pendingHit = TRUE;
    sCam.pendingDefender = defender;
    sCam.pendingAttack = FALSE;
}

void BattleBdspCam_NotifyFaint(int battler)
{
    sCam.pendingFaint = TRUE;
    sCam.pendingFaintBattler = battler;
    sCam.pendingHit = FALSE;
    sCam.pendingAttack = FALSE;
}

// Wave 4 BDSP Doubles elevated diagonal HOME camera (matches ref_bdsp_doubles.jpg):
// frames all 4 battlers + both standing opponent trainers with generous meadow breathing room
// and zero overlap with bottom-left/top-right HP cards or right-hand action buttons.
static void GetDoublesHomePose(BdspCamPose *out)
{
    out->eye[0] = -3.75f;
    out->eye[1] = 3.15f;
    out->eye[2] = 7.85f;
    out->target[0] = 0.50f;
    out->target[1] = 0.62f;
    out->target[2] = -0.35f;
    out->fov = 34.5f;
}

static void SampleDoublesIdlePose(float t, BdspCamPose *out)
{
    float phase = t * (2.0f * 3.14159265f / 10.0f);
    float s = sinf(phase);
    float c = cosf(phase);

    GetDoublesHomePose(out);
    out->eye[0] += 0.16f * s;
    out->eye[1] += 0.04f * c;
    out->eye[2] += 0.10f * c;
    out->target[0] -= 0.04f * s;
    out->target[1] += 0.015f * c;
    out->target[2] += 0.03f * s;
    out->fov += 0.25f * s;
}

// BDSP ee300 wild encounter intro: low-angle close-up on the wild Pokemon as it slides in
// and roars its encounter cry (0.00..1.15s), sweeping smoothly back to wide HOME (1.15..2.00s).
static void SampleWildIntroPose(float t, const BdspCamPose *homePose, BdspCamPose *out)
{
    BdspCamPose pCryStart;
    BdspCamPose pCryEnd;

    pCryStart.eye[0] = 0.35f;
    pCryStart.eye[1] = 0.88f;
    pCryStart.eye[2] = 0.85f;
    pCryStart.target[0] = 2.25f;
    pCryStart.target[1] = 0.72f;
    pCryStart.target[2] = -2.08f;
    pCryStart.fov = 32.5f;

    pCryEnd.eye[0] = -0.55f;
    pCryEnd.eye[1] = 1.18f;
    pCryEnd.eye[2] = 2.05f;
    pCryEnd.target[0] = 2.05f;
    pCryEnd.target[1] = 0.85f;
    pCryEnd.target[2] = -1.95f;
    pCryEnd.fov = 34.0f;

    if (t <= BDSP_CAM_INTRO_WILD_CRY_DUR) {
        float u = Clampf(t / BDSP_CAM_INTRO_WILD_CRY_DUR, 0.0f, 1.0f);
        LerpPose(&pCryStart, &pCryEnd, u, out);
    } else {
        float u = Clampf((t - BDSP_CAM_INTRO_WILD_CRY_DUR)
            / (BDSP_CAM_INTRO_WILD_TOTAL_DUR - BDSP_CAM_INTRO_WILD_CRY_DUR), 0.0f, 1.0f);
        LerpPose(&pCryEnd, homePose, u, out);
    }
}

// BDSP ee310 trainer establishing intro: frames opposing trainer(s) standing on their marks
// before their send-out throw (0.00..1.10s), then sweeps cleanly to HOME (1.10..2.10s).
static void SampleTrainerIntroPose(float t, BOOL isDoubles, const BdspCamPose *homePose, BdspCamPose *out)
{
    BdspCamPose pStart;
    BdspCamPose pMid;

    if (isDoubles) {
        // Frames both 2v2 opponent trainers ((+1.80,-3.90) & (+4.15,-2.85)) symmetrically at NDC x ~ -0.40 / +0.38
        // as well as single-trainer doubles centered at (+2.90,-3.50).
        pStart.eye[0] = -0.10f;
        pStart.eye[1] = 1.55f;
        pStart.eye[2] = 1.55f;
        pStart.target[0] = 2.85f;
        pStart.target[1] = 1.08f;
        pStart.target[2] = -3.20f;
        pStart.fov = 35.0f;

        pMid.eye[0] = -0.95f;
        pMid.eye[1] = 1.85f;
        pMid.eye[2] = 2.85f;
        pMid.target[0] = 2.40f;
        pMid.target[1] = 1.02f;
        pMid.target[2] = -2.75f;
        pMid.fov = 35.2f;
    } else {
        // Crisp 1v1 medium-wide hero shot framing the opponent trainer at (+4.30, 0, -3.65).
        pStart.eye[0] = 0.85f;
        pStart.eye[1] = 1.38f;
        pStart.eye[2] = -0.05f;
        pStart.target[0] = 3.95f;
        pStart.target[1] = 1.05f;
        pStart.target[2] = -3.35f;
        pStart.fov = 33.0f;

        pMid.eye[0] = 0.15f;
        pMid.eye[1] = 1.65f;
        pMid.eye[2] = 1.25f;
        pMid.target[0] = 3.40f;
        pMid.target[1] = 1.12f;
        pMid.target[2] = -3.00f;
        pMid.fov = 34.5f;
    }

    if (t <= BDSP_CAM_INTRO_TRAINER_SWEEP_DUR) {
        float u = Clampf(t / BDSP_CAM_INTRO_TRAINER_SWEEP_DUR, 0.0f, 1.0f);
        LerpPose(&pStart, &pMid, u, out);
    } else {
        float u = Clampf((t - BDSP_CAM_INTRO_TRAINER_SWEEP_DUR)
            / (BDSP_CAM_INTRO_TRAINER_TOTAL_DUR - BDSP_CAM_INTRO_TRAINER_SWEEP_DUR), 0.0f, 1.0f);
        LerpPose(&pMid, homePose, u, out);
    }
}

// BDSP ee400 2-beat over-the-shoulder / front-right 3/4 player Poke Ball throw cinematic:
//   Beat 1 (0.00..0.52s): Medium close-up on Lucas/Dawn at (-4.05, 0, +4.10) drawing back and
//                         whipping the Poke Ball forward at tick 21 (0.35s).
//   Beat 2 (0.52..1.35s): Smooth ease-out pan tracking the glowing ball arc ribbon to the
//                         landing burst & Pokemon send-out cry, settling seamlessly into HOME.
static void SampleThrowCinematicPose(float t, BOOL isDoubles, const BdspCamPose *homePose, BdspCamPose *out)
{
    BdspCamPose b1Start;
    BdspCamPose b1Rel;
    BdspCamPose b1End;
    BdspCamPose b2Burst;

    // Beat 1: front-right 3/4 medium close-up framing Lucas/Dawn in the left third,
    // throwing LHand sweeping across center-right with zero body/wall clipping.
    b1Start.eye[0] = -1.55f;
    b1Start.eye[1] = 1.42f;
    b1Start.eye[2] = 4.65f;
    b1Start.target[0] = -3.65f;
    b1Start.target[1] = 1.10f;
    b1Start.target[2] = 3.65f;
    b1Start.fov = 34.5f;

    b1Rel.eye[0] = -1.68f;
    b1Rel.eye[1] = 1.48f;
    b1Rel.eye[2] = 4.92f;
    b1Rel.target[0] = -3.42f;
    b1Rel.target[1] = 1.15f;
    b1Rel.target[2] = 3.42f;
    b1Rel.fov = 34.5f;

    b1End.eye[0] = -2.30f;
    b1End.eye[1] = 1.70f;
    b1End.eye[2] = 5.75f;
    b1End.target[0] = -2.80f;
    b1End.target[1] = 1.14f;
    b1End.target[2] = 2.80f;
    b1End.fov = 35.2f;

    // Beat 2: pull back & up around Lucas's right side to frame the ribbon burst & Pokemon cry.
    if (isDoubles) {
        b2Burst.eye[0] = -3.45f;
        b2Burst.eye[1] = 2.55f;
        b2Burst.eye[2] = 7.25f;
        b2Burst.target[0] = -0.65f;
        b2Burst.target[1] = 0.92f;
        b2Burst.target[2] = 0.85f;
        b2Burst.fov = 35.5f;
    } else {
        b2Burst.eye[0] = -3.15f;
        b2Burst.eye[1] = 2.18f;
        b2Burst.eye[2] = 7.05f;
        b2Burst.target[0] = -1.05f;
        b2Burst.target[1] = 1.18f;
        b2Burst.target[2] = 0.95f;
        b2Burst.fov = 36.8f;
    }

    if (t <= BDSP_CAM_THROW_RELEASE_T) {
        float u = Clampf(t / BDSP_CAM_THROW_RELEASE_T, 0.0f, 1.0f);
        LerpPose(&b1Start, &b1Rel, u, out);
    } else if (t <= BDSP_CAM_THROW_BEAT1_DUR) {
        float u = Clampf((t - BDSP_CAM_THROW_RELEASE_T)
            / (BDSP_CAM_THROW_BEAT1_DUR - BDSP_CAM_THROW_RELEASE_T), 0.0f, 1.0f);
        LerpPose(&b1Rel, &b1End, u, out);
    } else if (t <= BDSP_CAM_THROW_BURST_T) {
        float u = Clampf((t - BDSP_CAM_THROW_BEAT1_DUR)
            / (BDSP_CAM_THROW_BURST_T - BDSP_CAM_THROW_BEAT1_DUR), 0.0f, 1.0f);
        LerpPose(&b1End, &b2Burst, u, out);
    } else {
        float u = Clampf((t - BDSP_CAM_THROW_BURST_T)
            / (BDSP_CAM_THROW_TOTAL_DUR - BDSP_CAM_THROW_BURST_T), 0.0f, 1.0f);
        LerpPose(&b2Burst, homePose, u, out);
    }
}

// BDSP ee010 dramatic wild Poke Ball capture camera choreography:
//   THROW  (1): Smooth push-in tracking the arcing ball toward the wild Pokemon.
//   ABSORB (2): Medium close-up framing the hovering open ball & crimson absorb beam.
//   DROP   (3): Swoops down with the bouncing ball into the exact ee010 low-angle close-up.
//   SHAKES (4): Low-angle suspenseful close-up (eye ~2.35m front-left, y=0.72m, target y=0.28m, fov=30 deg).
//   CAUGHT (5): Celebratory pull-back & upward lift framing the golden catch stars burst.
static void SampleCapturePose(int phase, float phaseTime, const float ballPos[3], const float monPos[3],
    const BdspCamPose *homePose, BdspCamPose *out)
{
    float toPX = -2.15f - monPos[0];
    float toPZ = 2.25f - monPos[2];
    float toPLen = sqrtf(toPX * toPX + toPZ * toPZ);
    float viewLeftX, viewLeftZ;
    BdspCamPose pAbsorb;
    BdspCamPose pWobble;
    BdspCamPose pCaught;

    if (toPLen > 0.05f) {
        toPX /= toPLen;
        toPZ /= toPLen;
    } else {
        toPX = -0.715f;
        toPZ = 0.699f;
    }
    // Looking from player toward mon (dir = -toP), viewer-left in RH Y-up is (-toP.z, 0, toP.x).
    viewLeftX = -toPZ;
    viewLeftZ = toPX;

    pAbsorb.eye[0] = monPos[0] + toPX * 3.15f + viewLeftX * 1.15f;
    pAbsorb.eye[1] = 1.48f;
    pAbsorb.eye[2] = monPos[2] + toPZ * 3.15f + viewLeftZ * 1.15f;
    pAbsorb.target[0] = monPos[0];
    pAbsorb.target[1] = monPos[1] + 1.00f;
    pAbsorb.target[2] = monPos[2];
    pAbsorb.fov = 33.5f;

    // Exact BDSP ee010 low-angle wobble close-up: dist = sqrt(2.15^2 + 0.95^2) = 2.35m, y = 0.72m, fov = 30 deg.
    pWobble.eye[0] = monPos[0] + toPX * 2.15f + viewLeftX * 0.95f;
    pWobble.eye[1] = 0.72f;
    pWobble.eye[2] = monPos[2] + toPZ * 2.15f + viewLeftZ * 0.95f;
    pWobble.target[0] = monPos[0];
    pWobble.target[1] = monPos[1] + 0.28f;
    pWobble.target[2] = monPos[2];
    pWobble.fov = 30.0f;

    // Celebratory upward lift & pull-back framing the golden catch stars bursting above the sealed ball.
    pCaught.eye[0] = monPos[0] + toPX * 2.85f + viewLeftX * 1.05f;
    pCaught.eye[1] = 1.18f;
    pCaught.eye[2] = monPos[2] + toPZ * 2.85f + viewLeftZ * 1.05f;
    pCaught.target[0] = monPos[0];
    pCaught.target[1] = monPos[1] + 0.56f;
    pCaught.target[2] = monPos[2];
    pCaught.fov = 33.0f;

    switch (phase) {
    case BDSP_CAM_CAP_THROW: {
        float u = Clampf(phaseTime / BDSP_CAM_CAP_THROW_DUR, 0.0f, 1.0f);
        float s = Smoothstep01(u);
        LerpPose(homePose, &pAbsorb, 0.25f + 0.65f * u, out);
        // Track the parabolic ball flight smoothly without overshooting skyward.
        out->target[0] = out->target[0] * 0.55f + ballPos[0] * 0.45f;
        out->target[1] = out->target[1] * 0.55f + Clampf(ballPos[1], 0.50f, 2.35f) * 0.45f;
        out->target[2] = out->target[2] * 0.55f + ballPos[2] * 0.45f;
        out->fov = 36.5f - 2.5f * s;
        break;
    }

    case BDSP_CAM_CAP_ABSORB: {
        float u = Clampf(phaseTime / 0.35f, 0.0f, 1.0f);
        float s = Smoothstep01(u);
        *out = pAbsorb;
        out->eye[0] -= toPX * (0.22f * s);
        out->eye[2] -= toPZ * (0.22f * s);
        out->eye[1] -= 0.06f * s;
        out->fov = 33.5f - 1.0f * s;
        break;
    }

    case BDSP_CAM_CAP_DROP: {
        float u = Clampf(phaseTime / BDSP_CAM_CAP_DROP_DUR, 0.0f, 1.0f);
        LerpPose(&pAbsorb, &pWobble, u, out);
        out->target[1] = out->target[1] * 0.65f + Clampf(ballPos[1] + 0.10f, 0.25f, 1.50f) * 0.35f;
        break;
    }

    case BDSP_CAM_CAP_SHAKES: {
        float u = Clampf(phaseTime / 3.00f, 0.0f, 1.0f);
        float s = Smoothstep01(u);
        float dx = Clampf(ballPos[0] - monPos[0], -0.25f, 0.25f);
        float dz = Clampf(ballPos[2] - monPos[2], -0.25f, 0.25f);
        *out = pWobble;
        // Subtle suspenseful push-in during wobbles + gentle 35% lateral follow.
        out->eye[0] -= toPX * (0.14f * s);
        out->eye[2] -= toPZ * (0.14f * s);
        out->target[0] = monPos[0] + dx * 0.35f;
        out->target[2] = monPos[2] + dz * 0.35f;
        out->fov = 30.0f - 1.5f * s;
        break;
    }

    case BDSP_CAM_CAP_CAUGHT: {
        float u = Clampf(phaseTime / BDSP_CAM_CAP_CAUGHT_LIFT_DUR, 0.0f, 1.0f);
        LerpPose(&pWobble, &pCaught, u, out);
        break;
    }

    default:
        *out = *homePose;
        break;
    }
}

// Mirror enemy-anchored faint pose onto the player battler (-2.15, 0, 2.25) when player faints.
static void AdaptFaintPoseForPlayer(BdspCamPose *p)
{
    float u = Clampf(sCam.clipTime / 1.4f, 0.0f, 1.0f);
    BdspCamPose pStart, pEnd;

    pStart.eye[0] = -4.65f;
    pStart.eye[1] = 1.55f;
    pStart.eye[2] = 5.95f;
    pStart.target[0] = -2.05f;
    pStart.target[1] = 0.95f;
    pStart.target[2] = 2.10f;
    pStart.fov = 30.5f;

    pEnd.eye[0] = -3.75f;
    pEnd.eye[1] = 2.68f;
    pEnd.eye[2] = 8.40f;
    pEnd.target[0] = -0.20f;
    pEnd.target[1] = 1.30f;
    pEnd.target[2] = -0.80f;
    pEnd.fov = 37.2f;

    LerpPose(&pStart, &pEnd, u, p);
}

// Authentic BDSP ew053 2-shot Special Move camera:
//   Shot 1 (0.00..1.00s): steady front-3/4 close-up of attacker in the left third breathing/firing diagonally right.
//   Shot 2 (1.00..2.15s): crisp film cut to front-3/4 close-up of defender receiving the torrent (holds up to 1.5s for late hits).
// All camera eyes lie inside r <= 4.3m of the arena center clearing.
#define BDSP_SPECIAL_SHOT1_DUR 1.00f
#define BDSP_SPECIAL_TOTAL_DUR 2.15f
#define BDSP_SPECIAL_HOLD_MAX  1.50f

static BOOL IsSpecial2ShotEligible(u16 move)
{
    u32 moveClass;
    u32 moveRange;
    if (move == MOVE_NONE || move == MOVE_FUTURE_SIGHT || move == MOVE_DOOM_DESIRE) {
        return FALSE;
    }
    moveClass = MoveTable_LoadParam(move, MOVEATTRIBUTE_CLASS);
    if (moveClass != CLASS_SPECIAL) {
        return FALSE;
    }
    moveRange = MoveTable_LoadParam(move, MOVEATTRIBUTE_RANGE);
    if (moveRange == RANGE_ADJACENT_OPPONENTS || moveRange == RANGE_ALL_ADJACENT
        || moveRange == RANGE_USER || moveRange == RANGE_USER_SIDE
        || moveRange == RANGE_FIELD || moveRange == RANGE_OPPONENT_SIDE) {
        return FALSE;
    }
    return TRUE;
}

static void SampleSpecial2ShotPose(BOOL atkIsPlayer, float t, BdspCamPose *out)
{
    BdspCamPose p0, p1;
    if (t < BDSP_SPECIAL_SHOT1_DUR) {
        float u = Clampf(t / BDSP_SPECIAL_SHOT1_DUR, 0.0f, 1.0f);
        if (atkIsPlayer) {
            // Front-3/4 of Player (-2.15, 0, +2.25): attacker remains cleanly inside left third (NDC x ~ -0.45..-0.65)
            // for the entire Shot 1 pan while the flame cone roars diagonally across the screen!
            p0.eye[0] =  1.05f; p0.eye[1] = 1.78f; p0.eye[2] =  3.95f;
            p0.target[0] = -1.25f; p0.target[1] = 1.22f; p0.target[2] =  1.45f; p0.fov = 38.0f;
            p1.eye[0] =  1.25f; p1.eye[1] = 1.74f; p1.eye[2] =  3.65f;
            p1.target[0] = -1.00f; p1.target[1] = 1.18f; p1.target[2] =  1.20f; p1.fov = 38.8f;
        } else {
            // Symmetric mirror for Enemy (+2.35, 0, -2.15): attacker stays cleanly inside left third throughout Shot 1!
            p0.eye[0] = -0.85f; p0.eye[1] = 1.78f; p0.eye[2] = -3.85f;
            p0.target[0] =  1.45f; p0.target[1] = 1.18f; p0.target[2] = -1.35f; p0.fov = 38.0f;
            p1.eye[0] = -1.05f; p1.eye[1] = 1.74f; p1.eye[2] = -3.55f;
            p1.target[0] =  1.20f; p1.target[1] = 1.14f; p1.target[2] = -1.10f; p1.fov = 38.8f;
        }
        LerpPose(&p0, &p1, u, out);
    } else {
        float u = Clampf((t - BDSP_SPECIAL_SHOT1_DUR) / (BDSP_SPECIAL_TOTAL_DUR - BDSP_SPECIAL_SHOT1_DUR), 0.0f, 1.0f);
        if (atkIsPlayer) {
            p0.eye[0] = -0.55f; p0.eye[1] = 1.72f; p0.eye[2] =  1.85f;
            p0.target[0] =  1.85f; p0.target[1] = 0.92f; p0.target[2] = -1.80f; p0.fov = 36.5f;
            p1.eye[0] = -1.05f; p1.eye[1] = 1.78f; p1.eye[2] =  2.20f;
            p1.target[0] =  1.95f; p1.target[1] = 0.96f; p1.target[2] = -1.90f; p1.fov = 37.5f;
        } else {
            p0.eye[0] =  0.75f; p0.eye[1] = 1.72f; p0.eye[2] = -1.75f;
            p0.target[0] = -1.65f; p0.target[1] = 0.96f; p0.target[2] =  1.90f; p0.fov = 36.5f;
            p1.eye[0] =  1.25f; p1.eye[1] = 1.78f; p1.eye[2] = -2.10f;
            p1.target[0] = -1.75f; p1.target[1] = 1.00f; p1.target[2] =  2.00f; p1.fov = 37.5f;
        }
        LerpPose(&p0, &p1, u, out);
    }
}

static void SampleDoublesSpecial2ShotPose(const float atkPos[2], const float defPos[2], float t, BdspCamPose *out)
{
    BdspCamPose p0, p1;
    float dx = defPos[0] - atkPos[0];
    float dz = defPos[1] - atkPos[1];
    float len = sqrtf(dx * dx + dz * dz);
    float fwdX, fwdZ;
    float rightX, rightZ;

    if (len > 0.05f) {
        fwdX = dx / len;
        fwdZ = dz / len;
    } else {
        fwdX = 0.7071f;
        fwdZ = -0.7071f;
    }
    // Right-handed Y-up: right = cross(fwd, up) = (-fwdZ, 0, fwdX)
    rightX = -fwdZ;
    rightZ = fwdX;

    if (t < BDSP_SPECIAL_SHOT1_DUR) {
        float u = Clampf(t / BDSP_SPECIAL_SHOT1_DUR, 0.0f, 1.0f);
        p0.eye[0] = atkPos[0] + fwdX * 1.10f + rightX * 3.45f;
        p0.eye[1] = 1.78f;
        p0.eye[2] = atkPos[1] + fwdZ * 1.10f + rightZ * 3.45f;
        p0.target[0] = atkPos[0] + fwdX * 1.20f + rightX * 0.06f;
        p0.target[1] = 1.18f;
        p0.target[2] = atkPos[1] + fwdZ * 1.20f + rightZ * 0.06f;
        p0.fov = 38.0f;

        p1.eye[0] = atkPos[0] + fwdX * 1.45f + rightX * 3.38f;
        p1.eye[1] = 1.74f;
        p1.eye[2] = atkPos[1] + fwdZ * 1.45f + rightZ * 3.38f;
        p1.target[0] = atkPos[0] + fwdX * 1.56f + rightX * 0.05f;
        p1.target[1] = 1.14f;
        p1.target[2] = atkPos[1] + fwdZ * 1.56f + rightZ * 0.05f;
        p1.fov = 38.8f;
        LerpPose(&p0, &p1, u, out);
    } else {
        float u = Clampf((t - BDSP_SPECIAL_SHOT1_DUR) / (BDSP_SPECIAL_TOTAL_DUR - BDSP_SPECIAL_SHOT1_DUR), 0.0f, 1.0f);
        float back0 = fminf(4.75f, fmaxf(2.40f, len - 1.65f));
        float back1 = fminf(5.25f, fmaxf(2.70f, len - 1.45f));
        p0.eye[0] = defPos[0] - fwdX * back0 + rightX * 0.85f;
        p0.eye[1] = 1.72f;
        p0.eye[2] = defPos[1] - fwdZ * back0 + rightZ * 0.85f;
        p0.target[0] = defPos[0] - fwdX * 0.55f - rightX * 0.08f;
        p0.target[1] = 0.94f;
        p0.target[2] = defPos[1] - fwdZ * 0.55f - rightZ * 0.08f;
        p0.fov = 36.5f;

        p1.eye[0] = defPos[0] - fwdX * back1 + rightX * 0.75f;
        p1.eye[1] = 1.78f;
        p1.eye[2] = defPos[1] - fwdZ * back1 + rightZ * 0.75f;
        p1.target[0] = defPos[0] - fwdX * 0.45f - rightX * 0.08f;
        p1.target[1] = 0.98f;
        p1.target[2] = defPos[1] - fwdZ * 0.45f - rightZ * 0.08f;
        p1.fov = 37.5f;
        LerpPose(&p0, &p1, u, out);
    }
}

BOOL BattleBdspCam_IsCloseUpActive(void)
{
    return (sCam.mode == CAM_MODE_SPECIAL_2SHOT
            || sCam.mode == CAM_MODE_FAINT
            || sCam.mode == CAM_MODE_CAPTURE
            || BattleBdspSeq_HasActiveCamera())
        ? TRUE
        : FALSE;
}

static void MaybeDumpCamera(const BdspCamPose *pose)
{
#ifdef SDK_PORT
    static FILE *sDumpFp = NULL;
    static BOOL sDumpChecked = FALSE;

    if (!sDumpChecked) {
        const char *path = getenv("SIM_BDSP_CAM_DUMP");
        sDumpChecked = TRUE;
        if (path != NULL && path[0] != '\0') {
            sDumpFp = fopen(path, "w");
        }
    }
    if (sDumpFp != NULL && (sCam.frameCount % 5u == 0u || sCam.clipTime < 0.02f || (sCam.mode == CAM_MODE_CAPTURE && sCam.capturePhaseTime < 0.02f))) {
        fprintf(sDumpFp,
            "frame=%u mode=%d clip=%s t=%.3f cap=%d eye=(%.3f,%.3f,%.3f) trg=(%.3f,%.3f,%.3f) fov=%.2f json=%d\n",
            (unsigned)sCam.frameCount,
            sCam.mode,
            (sCam.activeClip >= 0 && sCam.activeClip < CAM_CLIP_COUNT) ? sClipNames[sCam.activeClip] : "none",
            (sCam.mode == CAM_MODE_CAPTURE) ? sCam.capturePhaseTime : sCam.clipTime,
            sCam.capturePhase,
            pose->eye[0], pose->eye[1], pose->eye[2],
            pose->target[0], pose->target[1], pose->target[2],
            pose->fov,
            sBank.loadedFromJson ? 1 : 0);
        fflush(sDumpFp);
    }
#else
    (void)pose;
#endif
}

void BattleBdspCam_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame)
{
    BdspCamPose rawPose;
    BdspCamPose outPose;
    BdspCamPose activeHome;
    BOOL isDoubles;
    BOOL playerVisible = FALSE;
    BOOL anyVisible = FALSE;
    BOOL menuVisible;
    float shakeX = 0.0f;
    float shakeY = 0.0f;
    float dummyYaw = 0.0f;
    float dummyPitch = 0.0f;
    float dummyDist = 1.0f;
    float dummyFov = 1.0f;
    int dummyIdle = 1;
    int i;

    if (battleSys == NULL || frame == NULL) {
        return;
    }

    // Gate strictly on BDSP 3D models mode so legacy/models-off goldens remain 100% byte-identical.
    if (!SIM_Battle3D_ModelsEnabled()) {
        return;
    }

    EnsureCameraBankLoaded();
    isDoubles = ((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) != 0) ? TRUE : FALSE;
    if (isDoubles) {
        GetDoublesHomePose(&activeHome);
    } else {
        activeHome = sBank.home;
    }
    ClampPose(&activeHome);

    // Respect BattleStage suppression during legacy DS move animations (alpha <= 0.5f).
    if (frame->alpha <= 0.5f) {
        sCam.frameCount++;
        return;
    }

    // Auto-start intro choreography on the first active battle frame after Reset().
    if (sCam.mode == CAM_MODE_UNINIT) {
        BOOL isTrainer = (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_TRAINER) != 0;
        BattleBdspCam_NotifyIntroStart(isTrainer);
    }

    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
        if (frame->battlers[i].visible) {
            anyVisible = TRUE;
            if (frame->battlers[i].isPlayer) {
                playerVisible = TRUE;
            }
        }
    }
    for (i = 0; i < SIM_BATTLE3D_MAX_ACTORS; i++) {
        if (frame->actors[i].visible) {
            anyVisible = TRUE;
        }
    }
    if (BattleBdspTrainer_IsIntroActive()) {
        anyVisible = TRUE;
    }
    menuVisible = BattleHud_IsWindowVisible();

    // Safety guard: never remain in CAM_MODE_CAPTURE once BattleBdspCapture is inactive.
    if (sCam.mode == CAM_MODE_CAPTURE && !BattleBdspCapture_IsActive()) {
        float exitBlend = (sCam.capturePhase == BDSP_CAM_CAP_BREAKOUT) ? 0.0f : 0.35f;
        TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, exitBlend);
        sCam.idleCycleIdx = 0;
        sCam.idlePassDir = 1;
        sCam.capturePhase = BDSP_CAM_CAP_NONE;
    }

    // Consume queued event notifications with priority: Faint > Capture > Seq > Hit > Attack,
    // clearing superseded lower-priority flags so stale events never overwrite a higher cut.
    if (sCam.pendingFaint) {
        sCam.pendingFaint = FALSE;
        sCam.pendingHit = FALSE;
        sCam.pendingAttack = FALSE;
        sCam.wasSeqCam = FALSE;
        sCam.faintIsPlayer = IsPlayerBattler(battleSys, sCam.pendingFaintBattler);
        TransitionToMode(CAM_MODE_FAINT, CAM_CLIP_FAINT_CUT, 0.18f);
    } else if (sCam.mode == CAM_MODE_CAPTURE) {
        sCam.pendingAttack = FALSE;
        sCam.pendingHit = FALSE;
    } else if (BattleBdspSeq_HasActiveCamera() && sCam.mode != CAM_MODE_FAINT && sCam.mode != CAM_MODE_THROW && sCam.mode != CAM_MODE_INTRO) {
        // Active BDSP ewNNN sequence owns attack/hit framing; clear superseded triggers so
        // exiting the sequence returns cleanly to HOME idle instead of playing a stale clip.
        sCam.pendingAttack = FALSE;
        sCam.pendingHit = FALSE;
        if (sCam.mode != CAM_MODE_IDLE) {
            sCam.mode = CAM_MODE_IDLE;
            sCam.activeClip = CAM_CLIP_WAIT_IDLE_0;
            sCam.clipTime = 0.0f;
            sCam.blendDur = 0.0f;
            sCam.blendTime = 0.0f;
        }
    } else if (sCam.pendingHit) {
        BOOL defIsPlayer = IsPlayerBattler(battleSys, sCam.pendingDefender);
        BOOL matchesSpecialDef = sCam.specialIsDoubles
            ? (sCam.pendingDefender == sCam.specialDefender)
            : (defIsPlayer != sCam.specialAtkIsPlayer);
        sCam.pendingHit = FALSE;
        sCam.pendingAttack = FALSE;
        if (sCam.mode == CAM_MODE_SPECIAL_2SHOT && matchesSpecialDef) {
            // Matching defender hit: Shot 2 already frames the defender (clear await-hit hold cleanly).
            sCam.specialAwaitHit = FALSE;
            if (sCam.clipTime < BDSP_SPECIAL_SHOT1_DUR) {
                sCam.clipTime = BDSP_SPECIAL_SHOT1_DUR;
            }
        } else {
            TransitionToMode(CAM_MODE_HIT, defIsPlayer ? CAM_CLIP_HIT_PLAYER : CAM_CLIP_HIT_ENEMY, 0.35f);
        }
    } else if (sCam.pendingAttack) {
        int atk = sCam.pendingAttacker;
        BOOL atkIsPlayer = IsPlayerBattler(battleSys, atk);
        u16 move = sCam.pendingMove;
        sCam.pendingAttack = FALSE;
        if (IsSpecial2ShotEligible(move)) {
            if (!isDoubles) {
                sCam.specialAtkIsPlayer = atkIsPlayer;
                sCam.specialIsDoubles = FALSE;
                sCam.specialAttacker = atk;
                sCam.specialDefender = -1;
                sCam.specialAwaitHit = TRUE;
                sCam.specialHoldTime = 0.0f;
                TransitionToMode(CAM_MODE_SPECIAL_2SHOT, CAM_CLIP_ATTACK_PLAYER, 0.0f);
            } else {
                BattleContext *ctx = BattleSystem_GetBattleContext(battleSys);
                int def = (sCam.pendingAttackDefender >= 0 && sCam.pendingAttackDefender < SIM_BATTLE3D_MAX_BATTLERS)
                    ? sCam.pendingAttackDefender
                    : ((ctx != NULL) ? (int)ctx->defender : -1);
                if (atk >= 0 && atk < SIM_BATTLE3D_MAX_BATTLERS
                    && def >= 0 && def < SIM_BATTLE3D_MAX_BATTLERS
                    && atk != def
                    && frame->battlers[atk].visible && frame->battlers[def].visible) {
                    sCam.specialAtkIsPlayer = atkIsPlayer;
                    sCam.specialIsDoubles = TRUE;
                    sCam.specialAttacker = atk;
                    sCam.specialDefender = def;
                    sCam.specialAtkPos[0] = frame->battlers[atk].worldX;
                    sCam.specialAtkPos[1] = frame->battlers[atk].worldZ;
                    sCam.specialDefPos[0] = frame->battlers[def].worldX;
                    sCam.specialDefPos[1] = frame->battlers[def].worldZ;
                    sCam.specialAwaitHit = TRUE;
                    sCam.specialHoldTime = 0.0f;
                    TransitionToMode(CAM_MODE_SPECIAL_2SHOT, CAM_CLIP_ATTACK_PLAYER, 0.0f);
                } else {
                    TransitionToMode(CAM_MODE_ATTACK, atkIsPlayer ? CAM_CLIP_ATTACK_PLAYER : CAM_CLIP_ATTACK_ENEMY, 0.45f);
                }
            }
        } else {
            TransitionToMode(CAM_MODE_ATTACK, atkIsPlayer ? CAM_CLIP_ATTACK_PLAYER : CAM_CLIP_ATTACK_ENEMY, 0.45f);
        }
    }

    // If player's Pokemon just appeared during intro without an explicit throw cut,
    // settle cleanly to idle/home so command selection opens on a composed view.
    if (playerVisible && !sCam.playerSeenVisible) {
        sCam.playerSeenVisible = TRUE;
        if (sCam.mode == CAM_MODE_INTRO && !sCam.throwTriggered) {
            TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, 0.65f);
            sCam.idleCycleIdx = 0;
            sCam.idlePassDir = 1;
        }
    }

    // Never linger past menuVisible: instant clean settle to HOME for THROW (e.g. player mashes A),
    // and crisp short settle for INTRO or SPECIAL_2SHOT.
    if (menuVisible) {
        if (sCam.mode == CAM_MODE_THROW) {
            TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, 0.0f);
            sCam.idleCycleIdx = 0;
            sCam.idlePassDir = 1;
        } else if (sCam.mode == CAM_MODE_INTRO || sCam.mode == CAM_MODE_SPECIAL_2SHOT) {
            TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, 0.20f);
            sCam.idleCycleIdx = 0;
            sCam.idlePassDir = 1;
        }
    }

    // Evaluate active mode pose and step deterministic 1/60s clock.
    switch (sCam.mode) {
    case CAM_MODE_INTRO: {
        float introDur;
        if (sCam.isTrainerBattle) {
            SampleTrainerIntroPose(sCam.clipTime, isDoubles, &activeHome, &rawPose);
            introDur = BDSP_CAM_INTRO_TRAINER_TOTAL_DUR;
        } else {
            SampleWildIntroPose(sCam.clipTime, &activeHome, &rawPose);
            introDur = BDSP_CAM_INTRO_WILD_TOTAL_DUR;
        }
        // Hold opening frame until the battle scene actually reveals a battler/trainer
        // so the intro sweep plays on-screen rather than behind the black battle wipe.
        if (anyVisible) {
            sCam.clipTime += BDSP_CAM_DT;
        }
        if (sCam.clipTime >= introDur) {
            TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, 0.30f);
            sCam.idleCycleIdx = 0;
            sCam.idlePassDir = 1;
        }
        break;
    }

    case CAM_MODE_THROW: {
        SampleThrowCinematicPose(sCam.clipTime, isDoubles, &activeHome, &rawPose);
        sCam.clipTime += BDSP_CAM_DT;
        if (sCam.clipTime >= BDSP_CAM_THROW_TOTAL_DUR) {
            TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, 0.25f);
            sCam.idleCycleIdx = 0;
            sCam.idlePassDir = 1;
        }
        break;
    }

    case CAM_MODE_CAPTURE: {
        float liveBall[3];
        int livePhase = sCam.capturePhase;
        float monAnchor[3] = { 2.35f, 0.0f, -2.15f };
        if (BattleBdspCapture_GetBallWorldPos(liveBall, &livePhase)
            && isfinite(liveBall[0]) && isfinite(liveBall[1]) && isfinite(liveBall[2])) {
            sCam.captureBallPos[0] = liveBall[0];
            sCam.captureBallPos[1] = liveBall[1];
            sCam.captureBallPos[2] = liveBall[2];
            sCam.captureHasBallPos = TRUE;
        }
        if (sCam.captureHasMonPos) {
            monAnchor[0] = sCam.captureMonPos[0];
            monAnchor[1] = sCam.captureMonPos[1];
            monAnchor[2] = sCam.captureMonPos[2];
        } else {
            for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
                if (frame->battlers[i].visible && !frame->battlers[i].isPlayer
                    && (fabsf(frame->battlers[i].worldX) > 0.01f || fabsf(frame->battlers[i].worldZ) > 0.01f)) {
                    monAnchor[0] = frame->battlers[i].worldX;
                    monAnchor[1] = frame->battlers[i].worldY;
                    monAnchor[2] = frame->battlers[i].worldZ;
                    sCam.captureMonPos[0] = monAnchor[0];
                    sCam.captureMonPos[1] = monAnchor[1];
                    sCam.captureMonPos[2] = monAnchor[2];
                    sCam.captureHasMonPos = TRUE;
                    break;
                }
            }
        }
        SampleCapturePose(sCam.capturePhase, sCam.capturePhaseTime,
            sCam.captureHasBallPos ? sCam.captureBallPos : monAnchor,
            monAnchor, &activeHome, &rawPose);
        sCam.capturePhaseTime += BDSP_CAM_DT;
        sCam.clipTime += BDSP_CAM_DT;
        break;
    }

    case CAM_MODE_ATTACK: {
        const BdspCamClip *c = &sBank.clips[sCam.activeClip];
        SampleClip(sCam.activeClip, sCam.clipTime, &rawPose);
        sCam.clipTime += BDSP_CAM_DT;
        if (sCam.clipTime >= c->duration) {
            TransitionToMode(CAM_MODE_RETURN_HOME, CAM_CLIP_WAIT_IDLE_0, 0.55f);
        }
        break;
    }

    case CAM_MODE_HIT: {
        const BdspCamClip *c = &sBank.clips[sCam.activeClip];
        SampleClip(sCam.activeClip, sCam.clipTime, &rawPose);
        sCam.clipTime += BDSP_CAM_DT;
        if (sCam.clipTime >= c->duration) {
            TransitionToMode(CAM_MODE_RETURN_HOME, CAM_CLIP_WAIT_IDLE_0, 0.50f);
        }
        break;
    }

    case CAM_MODE_FAINT: {
        const BdspCamClip *c = &sBank.clips[CAM_CLIP_FAINT_CUT];
        if (sCam.faintIsPlayer) {
            AdaptFaintPoseForPlayer(&rawPose);
        } else {
            SampleClip(CAM_CLIP_FAINT_CUT, sCam.clipTime, &rawPose);
        }
        sCam.clipTime += BDSP_CAM_DT;
        if (sCam.clipTime >= c->duration) {
            TransitionToMode(CAM_MODE_RETURN_HOME, CAM_CLIP_WAIT_IDLE_0, 0.60f);
        }
        break;
    }

    case CAM_MODE_SPECIAL_2SHOT: {
        if (sCam.specialIsDoubles) {
            SampleDoublesSpecial2ShotPose(sCam.specialAtkPos, sCam.specialDefPos, sCam.clipTime, &rawPose);
        } else {
            SampleSpecial2ShotPose(sCam.specialAtkIsPlayer, sCam.clipTime, &rawPose);
        }
        if (sCam.clipTime < BDSP_SPECIAL_TOTAL_DUR) {
            sCam.clipTime += BDSP_CAM_DT;
        } else if (sCam.specialAwaitHit && sCam.specialHoldTime < BDSP_SPECIAL_HOLD_MAX) {
            sCam.specialHoldTime += BDSP_CAM_DT;
        } else {
            // Clean BDSP cut back to steady HOME idle (matches ew053 CameraResetFieldAll).
            sCam.specialAwaitHit = FALSE;
            TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, 0.0f);
            sCam.idleCycleIdx = 0;
            sCam.idlePassDir = 1;
        }
        break;
    }

    case CAM_MODE_RETURN_HOME: {
        rawPose = activeHome;
        sCam.clipTime += BDSP_CAM_DT;
        if (sCam.clipTime >= sCam.blendDur) {
            int nextIdle = CAM_CLIP_WAIT_IDLE_0 + (sCam.idleCycleIdx % 3);
            TransitionToMode(CAM_MODE_IDLE, nextIdle, 0.70f);
        }
        break;
    }

    case CAM_MODE_IDLE:
    default: {
        if (isDoubles) {
            sCam.activeClip = CAM_CLIP_WAIT_IDLE_0;
            SampleDoublesIdlePose(sCam.clipTime, &rawPose);
            sCam.clipTime += BDSP_CAM_DT;
            if (sCam.clipTime >= 3600.0f) {
                sCam.clipTime -= 3600.0f;
            }
        } else {
            int clipId = CAM_CLIP_WAIT_IDLE_0 + (sCam.idleCycleIdx % 3);
            const BdspCamClip *c = &sBank.clips[clipId];
            float dur = (c->duration > 0.5f) ? c->duration : 5.0f;
            float sampleT = (sCam.idlePassDir > 0) ? sCam.clipTime : (dur - sCam.clipTime);

            sCam.activeClip = clipId;
            SampleClip(clipId, sampleT, &rawPose);
            sCam.clipTime += BDSP_CAM_DT;

            if (sCam.clipTime >= dur) {
                sCam.clipTime = 0.0f;
                sCam.idlePassDir = (sCam.idlePassDir > 0) ? -1 : 1;
            }
        }
        break;
    }
    }

    // In doubles, keep attack/hit closeups slightly wider toward Doubles HOME so all 4 slots stay framed.
    if (isDoubles && (sCam.mode == CAM_MODE_ATTACK || sCam.mode == CAM_MODE_HIT)) {
        BdspCamPose widened;
        LerpPose(&rawPose, &activeHome, 0.55f, &widened);
        rawPose = widened;
    }

    // Apply smooth cross-fade blend from previous pose when transitioning between modes/clips.
    if (sCam.blendDur > 0.001f && sCam.blendTime < sCam.blendDur) {
        float u = sCam.blendTime / sCam.blendDur;
        LerpPose(&sCam.blendFrom, &rawPose, u, &outPose);
        sCam.blendTime += BDSP_CAM_DT;
    } else {
        outPose = rawPose;
    }

    // Wave 6/10: Let active BDSP ewNNN sequence drive camera + pans + smooth/cut resets + shake cleanly
    // (preserving CAM_MODE_FAINT & CAM_MODE_CAPTURE priority and CAM_MODE_SPECIAL_2SHOT fallback).
    {
        float seqEye[3], seqTrg[3], seqFov = 36.0f, seqShake[3] = { 0.0f, 0.0f, 0.0f };
        if (sCam.mode != CAM_MODE_FAINT && sCam.mode != CAM_MODE_CAPTURE
            && sCam.mode != CAM_MODE_THROW && sCam.mode != CAM_MODE_INTRO
            && BattleBdspSeq_SampleCamera(seqEye, seqTrg, &seqFov, seqShake)) {
            float entryBlend = BattleBdspSeq_GetCamEntryBlend();
            BdspCamPose seqPose;
            seqPose.eye[0] = seqEye[0];
            seqPose.eye[1] = seqEye[1];
            seqPose.eye[2] = seqEye[2];
            seqPose.target[0] = seqTrg[0];
            seqPose.target[1] = seqTrg[1];
            seqPose.target[2] = seqTrg[2];
            seqPose.fov = seqFov;
            if (!sCam.wasSeqCam) {
                sCam.seqEntryFrom = outPose;
                sCam.hasSeqEntryFrom = TRUE;
            }
            if (entryBlend < 0.999f) {
                const BdspCamPose *entryFrom = sCam.hasSeqEntryFrom ? &sCam.seqEntryFrom : &activeHome;
                LerpPose(entryFrom, &seqPose, entryBlend, &outPose);
            } else {
                outPose = seqPose;
            }
            sCam.wasSeqCam = TRUE;
        } else {
            if (sCam.wasSeqCam) {
                sCam.wasSeqCam = FALSE;
                sCam.hasSeqEntryFrom = FALSE;
                if (sCam.mode != CAM_MODE_FAINT && sCam.mode != CAM_MODE_CAPTURE
                    && sCam.mode != CAM_MODE_THROW && sCam.mode != CAM_MODE_INTRO) {
                    float resetBlend = BattleBdspSeq_GetResetBlendDur();
                    TransitionToMode(CAM_MODE_IDLE, CAM_CLIP_WAIT_IDLE_0, resetBlend);
                    if (resetBlend > 0.001f) {
                        outPose = sCam.blendFrom;
                    }
                }
                sCam.idleCycleIdx = 0;
                sCam.idlePassDir = 1;
            }
            if (sCam.mode != CAM_MODE_FAINT && sCam.mode != CAM_MODE_CAPTURE
                && sCam.mode != CAM_MODE_THROW && sCam.mode != CAM_MODE_INTRO) {
                float panEye[3], panTrg[3], panFov = 0.0f;
                if (BattleBdspSeq_SampleHomePan(panEye, panTrg, &panFov)) {
                    outPose.eye[0] += panEye[0];
                    outPose.eye[1] += panEye[1];
                    outPose.eye[2] += panEye[2];
                    outPose.target[0] += panTrg[0];
                    outPose.target[1] += panTrg[1];
                    outPose.target[2] += panTrg[2];
                    if (panFov > 1.0f) {
                        outPose.fov = panFov;
                    }
                    sCam.wasSeqCam = TRUE;
                }
            }
            BattleBdspSeq_SampleShake(seqShake);
        }

        if (seqShake[0] != 0.0f || seqShake[1] != 0.0f || seqShake[2] != 0.0f) {
            float ox = outPose.eye[0] - outPose.target[0];
            float oz = outPose.eye[2] - outPose.target[2];
            float rx = oz;
            float rz = -ox;
            float rlen = sqrtf(rx * rx + rz * rz);
            if (rlen > 0.0001f) {
                rx /= rlen;
                rz /= rlen;
                outPose.eye[0] += rx * seqShake[0];
                outPose.eye[2] += rz * seqShake[0];
                outPose.target[0] += rx * seqShake[0];
                outPose.target[2] += rz * seqShake[0];
            }
            outPose.eye[1] += seqShake[1];
            outPose.target[1] += seqShake[1];
        }
    }

    // Preserve any active battle impact shake from BattleStageCamera.
    BattleStageCamera_GetBdspDeltas(&dummyYaw, &dummyPitch, &dummyDist, &dummyFov, &shakeX, &shakeY, &dummyIdle);
    if (shakeX != 0.0f || shakeY != 0.0f) {
        float ox = outPose.eye[0] - outPose.target[0];
        float oz = outPose.eye[2] - outPose.target[2];
        float rx = oz;
        float rz = -ox;
        float rlen = sqrtf(rx * rx + rz * rz);
        float sx = shakeX * 0.008f;
        float sy = shakeY * 0.008f;
        if (rlen > 0.0001f) {
            rx /= rlen;
            rz /= rlen;
            outPose.eye[0] += rx * sx;
            outPose.eye[2] += rz * sx;
            outPose.target[0] += rx * sx;
            outPose.target[2] += rz * sx;
        }
        outPose.eye[1] += sy;
        outPose.target[1] += sy;
    }

    // Enforce unified safe arena clearance (r <= 8.80m, y >= 0.45m, fov in [22, 52]) for ALL
    // camera modes (including BDSP ewNNN sequences) across all 8 core + 19 specialized arenas.
    ClampPose(&outPose);

    frame->camEye[0] = outPose.eye[0];
    frame->camEye[1] = outPose.eye[1];
    frame->camEye[2] = outPose.eye[2];
    frame->camTarget[0] = outPose.target[0];
    frame->camTarget[1] = outPose.target[1];
    frame->camTarget[2] = outPose.target[2];
    frame->camFovDeg = outPose.fov;

    sCam.lastPose = outPose;
    sCam.hasLastPose = TRUE;
    MaybeDumpCamera(&outPose);
    sCam.frameCount++;
}
