#include "battle/battle_bdsp_seq.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/battle.h"

#include "battle/battle_context.h"
#include "battle/battle_hud.h"
#include "battle/battle_system.h"

#ifdef SDK_PORT
extern const char *SIM_Platform_WritableDir(void) __attribute__((weak));
extern const char *SIM_Platform_DataDir(void) __attribute__((weak));
#endif

#define BDSP_SEQ_MAX_MOVES      468
#define BDSP_SEQ_MAX_CAM_SHOTS  16
#define BDSP_SEQ_MAX_CAM_PANS   12
#define BDSP_SEQ_MAX_CAM_RESETS 8
#define BDSP_SEQ_MAX_SHAKES     12
#define BDSP_SEQ_MAX_BG_TINTS   10
#define BDSP_SEQ_MAX_BLURS      8
#define BDSP_SEQ_MAX_SHADERS    10
#define BDSP_SEQ_MAX_GAUGES     8
#define BDSP_SEQ_MAX_PARTICLES  16
#define BDSP_SEQ_MAX_VIS_CUES   16
#define BDSP_SEQ_MAX_POKE_MOVES 16
#define BDSP_SEQ_MAX_POKE_MOTS  16
#define BDSP_SEQ_MAX_POKE_SHKS  12
#define BDSP_SEQ_MAX_FILE_BYTES (8u * 1024u * 1024u)

#define BDSP_SEQ_MAX_ARENA_R    8.80f
#define BDSP_SEQ_MIN_EYE_Y      0.45f
#define BDSP_SEQ_MIN_FOV        22.0f
#define BDSP_SEQ_MAX_FOV        50.0f

typedef struct SeqCamShot {
    float startT;
    float endT;
    int pokeRef; // 0 = attacker, 1 = defender, -1 = field / reset
    float relEye[3];
    float relTrg[3];
    float fov;
    int move;    // BDSP easing flag (0=linear/cut, >0=smooth ease)
    int node;    // BDSP locator node (0=feet, 2=mouth, 5=center)
} SeqCamShot;

typedef struct SeqCamPan {
    float t0;
    float t1;
    float pos[3];
    float trg[3];
    int rel;     // 1 = relative offset pan, 0 = absolute field-anchored
    float fov;   // >0 = FOV override, 0 = keep current
    int move;    // BDSP easing flag
} SeqCamPan;

typedef struct SeqCamReset {
    float t;
    float t1;
    int move;    // 0 = crisp cut to HOME, >0 = smooth return to HOME
} SeqCamReset;

typedef struct SeqShake {
    float startT;
    float endT;
    float amp;
} SeqShake;

typedef struct SeqBgTint {
    float startT;
    float endT;
    float r, g, b, alpha;
} SeqBgTint;

typedef struct SeqRadialBlur {
    float startT;
    float endT;
    float strength;
} SeqRadialBlur;

typedef struct SeqShaderCol {
    float startT;
    float endT;
    int target; // 0 = attacker, 1 = defender
    float r, g, b, alpha;
} SeqShaderCol;

typedef struct SeqGauge {
    float t;
    int mode; // 0 = hideAll, 1 = showDefOnly, 2 = showAll
} SeqGauge;

typedef struct SeqParticle {
    float t0;
    float t1;
    char prefab[48];
    int trg;     // 0 = attacker, 1 = defender, 2 = field/origin
    int node;    // 0 = feet/origin, 2 = mouth/jaw, 5 = center/chest
    float p0[3]; // relative offset in meters at t0
    float p1[3]; // relative offset in meters at t1
    float sc;    // ParticleScale scalar
} SeqParticle;

typedef struct SeqVisCue {
    float t;
    int trg; // 0 = attacker, 1 = defender, 2 = other battlers
    int vis; // 0 = hide, 1 = show
} SeqVisCue;

typedef struct SeqPokeMove {
    float t0;
    float t1;
    int trg;    // 0 = attacker, 1 = defender
    int posTrg; // reference battler (usually == trg)
    float ofs[3];
    int reset;  // 1 = PokemonMoveReset
} SeqPokeMove;

typedef struct SeqPokeMotion {
    float t;
    int trg;    // 0 = attacker, 1 = defender
    int motion; // >=0 = BDSP motion id, -1 = speed cue only
    float speed;// >=0 = PokemonSetMotionSpeed value, <0 = motion cue only
} SeqPokeMotion;

typedef struct SeqPokeShake {
    float t0;
    float t1;
    int trg;    // 0 = attacker, 1 = defender
    int axis;   // 0=X, 1=Y, 2=Z, 3=XZ
    float srate;
    float erate;
} SeqPokeShake;

typedef struct SeqMoveData {
    BOOL loaded;
    float duration;
    int numCamShots;
    SeqCamShot camShots[BDSP_SEQ_MAX_CAM_SHOTS];
    int numCamPans;
    SeqCamPan camPans[BDSP_SEQ_MAX_CAM_PANS];
    int numCamResets;
    SeqCamReset camResets[BDSP_SEQ_MAX_CAM_RESETS];
    int numShakes;
    SeqShake shakes[BDSP_SEQ_MAX_SHAKES];
    int numBgTints;
    SeqBgTint bgTints[BDSP_SEQ_MAX_BG_TINTS];
    int numBlurs;
    SeqRadialBlur blurs[BDSP_SEQ_MAX_BLURS];
    int numShaders;
    SeqShaderCol shaders[BDSP_SEQ_MAX_SHADERS];
    int numGauges;
    SeqGauge gauges[BDSP_SEQ_MAX_GAUGES];
    int numParticles;
    SeqParticle particles[BDSP_SEQ_MAX_PARTICLES];
    int numVisCues;
    SeqVisCue visCues[BDSP_SEQ_MAX_VIS_CUES];
    int numPokeMoves;
    SeqPokeMove pokeMoves[BDSP_SEQ_MAX_POKE_MOVES];
    int numPokeMotions;
    SeqPokeMotion pokeMotions[BDSP_SEQ_MAX_POKE_MOTS];
    int numPokeShakes;
    SeqPokeShake pokeShakes[BDSP_SEQ_MAX_POKE_SHKS];
} SeqMoveData;

typedef struct SeqBank {
    BOOL attempted;
    BOOL loaded;
    int moveCount;
    SeqMoveData moves[BDSP_SEQ_MAX_MOVES];
} SeqBank;

typedef struct SeqPlayerState {
    BOOL active;
    u16 moveId;
    int attacker;
    int defender;
    BOOL isDoubles;
    BOOL hitReceived;
    int hitMask;
    BOOL hasGaugeOverride;
    float time;
    float vfxTime;
    float duration;
    float atkPos[3];
    float defPos[3];
    float atkHeightScale;
    float defHeightScale;
    float fwd[2];   // normalized XZ attacker -> defender
    float right[2]; // RH Y-up cross(fwd, up) = (-fwdZ, fwdX)

    // Sampled outputs for the current frame
    BOOL hasCam;
    float camEye[3];
    float camTrg[3];
    float camFov;
    float camEntryBlend;
    float camResetBlendDur;
    BOOL hasHomePan;
    float homePanEyeOfs[3];
    float homePanTrgOfs[3];
    float homePanFov;
    float camShake[3];
    float bgTintColor[3];
    float bgTintAmount;
    float radialBlurAmount;
    float shaderColor[2][3]; // [0]=attacker, [1]=defender
    float shaderAmount[2];
    int hudHideMask;
    int activeShurikenCount;
    // Wave 10 choreography outputs
    BOOL visHidden[2];       // [0]=attacker, [1]=defender
    BOOL visHiddenOther;     // other battlers (Doubles bystanders)
    BOOL hasPokeMoveTrack[2];// TRUE if current move has pokeMoves for slot
    float pokeOffset[2][3];  // world-space seqOffset (pokeMoves + pokeShakes)
    float seqAnimSpeed[2];   // <0 = normal 1.0, >=0 = speed multiplier
    int seqMotionState[2];   // -1 = none, else SIM_Battle3DAnimState
    float seqMotionStartT[2];
    int seqMotionNonce[2];
    int seqMotionLastIdx[2];
    u32 frameIdx;
} SeqPlayerState;

static SeqBank sBank;
static SeqPlayerState sSeq;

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

static float SpanEnvelope(float t, float startT, float endT, float rampIn, float rampOut)
{
    float dur = endT - startT;
    float w = 1.0f;

    if (t < startT || t > endT || dur <= 0.001f) {
        return 0.0f;
    }
    if (rampIn > 0.001f) {
        float ri = (rampIn > dur * 0.45f) ? (dur * 0.45f) : rampIn;
        if (t - startT < ri) {
            w = fminf(w, Smoothstep01((t - startT) / ri));
        }
    }
    if (rampOut > 0.001f) {
        float ro = (rampOut > dur * 0.45f) ? (dur * 0.45f) : rampOut;
        if (endT - t < ro) {
            w = fminf(w, Smoothstep01((endT - t) / ro));
        }
    }
    return w;
}

// --- Compact zero-dependency JSON parser for sequences/waza_sequences.json ---

typedef struct SeqJsonCur {
    const char *p;
    const char *end;
} SeqJsonCur;

static void JSkipWs(SeqJsonCur *c)
{
    while (c->p < c->end && (*c->p == ' ' || *c->p == '\t' || *c->p == '\r' || *c->p == '\n')) {
        c->p++;
    }
}

static BOOL JConsume(SeqJsonCur *c, char ch)
{
    JSkipWs(c);
    if (c->p < c->end && *c->p == ch) {
        c->p++;
        return TRUE;
    }
    return FALSE;
}

static BOOL JString(SeqJsonCur *c, char *buf, size_t bufSize)
{
    size_t len = 0;

    JSkipWs(c);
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

static BOOL JFloat(SeqJsonCur *c, float *out)
{
    char *next = NULL;
    float v;

    JSkipWs(c);
    if (c->p >= c->end) {
        return FALSE;
    }
    v = strtof(c->p, &next);
    if (next == c->p) {
        return FALSE;
    }
    c->p = next;
    *out = isfinite(v) ? v : 0.0f;
    return TRUE;
}

static BOOL JInt(SeqJsonCur *c, int *out)
{
    float v = 0.0f;
    if (!JFloat(c, &v)) {
        return FALSE;
    }
    *out = (int)lrintf(v);
    return TRUE;
}

static BOOL JVec3(SeqJsonCur *c, float out[3])
{
    if (!JConsume(c, '[')) {
        return FALSE;
    }
    if (!JFloat(c, &out[0]) || !JConsume(c, ',')
        || !JFloat(c, &out[1]) || !JConsume(c, ',')
        || !JFloat(c, &out[2]) || !JConsume(c, ']')) {
        return FALSE;
    }
    return TRUE;
}

static BOOL JSkipDepth(SeqJsonCur *c, int depth)
{
    if (depth > 64) {
        return FALSE;
    }
    JSkipWs(c);
    if (c->p >= c->end) {
        return FALSE;
    }
    if (*c->p == '"') {
        return JString(c, NULL, 0);
    }
    if (*c->p == '{') {
        c->p++;
        if (JConsume(c, '}')) {
            return TRUE;
        }
        while (c->p < c->end) {
            if (!JString(c, NULL, 0) || !JConsume(c, ':') || !JSkipDepth(c, depth + 1)) {
                return FALSE;
            }
            if (JConsume(c, ',')) {
                continue;
            }
            return JConsume(c, '}');
        }
        return FALSE;
    }
    if (*c->p == '[') {
        c->p++;
        if (JConsume(c, ']')) {
            return TRUE;
        }
        while (c->p < c->end) {
            if (!JSkipDepth(c, depth + 1)) {
                return FALSE;
            }
            if (JConsume(c, ',')) {
                continue;
            }
            return JConsume(c, ']');
        }
        return FALSE;
    }
    while (c->p < c->end && *c->p != ',' && *c->p != '}' && *c->p != ']'
        && *c->p != ' ' && *c->p != '\t' && *c->p != '\r' && *c->p != '\n') {
        c->p++;
    }
    return TRUE;
}


static BOOL JSkip(SeqJsonCur *c) { return JSkipDepth(c, 0); }
static BOOL ParseCamShotObj(SeqJsonCur *c, SeqCamShot *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    out->fov = 36.0f;
    out->node = 5;
    if (!JConsume(c, '{')) {
        return FALSE;
    }
    if (JConsume(c, '}')) {
        return TRUE;
    }
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) {
            return FALSE;
        }
        if (strcmp(key, "startT") == 0) {
            if (!JFloat(c, &out->startT)) return FALSE;
        } else if (strcmp(key, "endT") == 0) {
            if (!JFloat(c, &out->endT)) return FALSE;
        } else if (strcmp(key, "pokeRef") == 0) {
            if (!JInt(c, &out->pokeRef)) return FALSE;
        } else if (strcmp(key, "relEye") == 0) {
            if (!JVec3(c, out->relEye)) return FALSE;
        } else if (strcmp(key, "relTrg") == 0) {
            if (!JVec3(c, out->relTrg)) return FALSE;
        } else if (strcmp(key, "fov") == 0) {
            if (!JFloat(c, &out->fov)) return FALSE;
        } else if (strcmp(key, "move") == 0) {
            if (!JInt(c, &out->move)) return FALSE;
        } else if (strcmp(key, "node") == 0) {
            if (!JInt(c, &out->node)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        return JConsume(c, '}');
    }
    return FALSE;
}

static BOOL ParseCamPanObj(SeqJsonCur *c, SeqCamPan *out)
{
    char key[24];
    int k;

    memset(out, 0, sizeof(*out));
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "t0") == 0) {
            if (!JFloat(c, &out->t0)) return FALSE;
        } else if (strcmp(key, "t1") == 0) {
            if (!JFloat(c, &out->t1)) return FALSE;
        } else if (strcmp(key, "pos") == 0) {
            if (!JVec3(c, out->pos)) return FALSE;
        } else if (strcmp(key, "trg") == 0) {
            if (!JVec3(c, out->trg)) return FALSE;
        } else if (strcmp(key, "rel") == 0) {
            if (!JInt(c, &out->rel)) return FALSE;
        } else if (strcmp(key, "fov") == 0) {
            if (!JFloat(c, &out->fov)) return FALSE;
        } else if (strcmp(key, "move") == 0) {
            if (!JInt(c, &out->move)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        if (!JConsume(c, '}')) return FALSE;
        out->t0 = Clampf(out->t0, 0.0f, 10.0f);
        out->t1 = Clampf(out->t1, out->t0, 12.0f);
        out->rel = (out->rel != 0) ? 1 : 0;
        for (k = 0; k < 3; k++) {
            out->pos[k] = Clampf(out->pos[k], -10.0f, 10.0f);
            out->trg[k] = Clampf(out->trg[k], -10.0f, 10.0f);
        }
        if (out->fov > 1.0f) {
            out->fov = Clampf(out->fov, BDSP_SEQ_MIN_FOV, BDSP_SEQ_MAX_FOV);
        } else {
            out->fov = 0.0f;
        }
        return TRUE;
    }
    return FALSE;
}

static BOOL ParseCamResetObj(SeqJsonCur *c, SeqCamReset *out)
{
    char key[24];
    BOOL hasT1 = FALSE;

    memset(out, 0, sizeof(*out));
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "t") == 0) {
            if (!JFloat(c, &out->t)) return FALSE;
        } else if (strcmp(key, "t1") == 0) {
            if (!JFloat(c, &out->t1)) return FALSE;
            hasT1 = TRUE;
        } else if (strcmp(key, "move") == 0) {
            if (!JInt(c, &out->move)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        if (!JConsume(c, '}')) return FALSE;
        out->t = Clampf(out->t, 0.0f, 10.0f);
        out->t1 = hasT1 ? Clampf(out->t1, out->t, 12.0f) : out->t;
        return TRUE;
    }
    return FALSE;
}

static BOOL ParseVisCueObj(SeqJsonCur *c, SeqVisCue *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    out->vis = 1;
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "t") == 0) {
            if (!JFloat(c, &out->t)) return FALSE;
        } else if (strcmp(key, "trg") == 0) {
            if (!JInt(c, &out->trg)) return FALSE;
        } else if (strcmp(key, "vis") == 0) {
            if (!JInt(c, &out->vis)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        if (!JConsume(c, '}')) return FALSE;
        out->t = Clampf(out->t, 0.0f, 10.0f);
        if (out->trg < 0 || out->trg > 2) out->trg = 2;
        out->vis = (out->vis != 0) ? 1 : 0;
        return TRUE;
    }
    return FALSE;
}

static BOOL ParsePokeMoveObj(SeqJsonCur *c, SeqPokeMove *out)
{
    char key[24];
    BOOL hasPosTrg = FALSE;
    int k;

    memset(out, 0, sizeof(*out));
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "t0") == 0) {
            if (!JFloat(c, &out->t0)) return FALSE;
        } else if (strcmp(key, "t1") == 0) {
            if (!JFloat(c, &out->t1)) return FALSE;
        } else if (strcmp(key, "trg") == 0) {
            if (!JInt(c, &out->trg)) return FALSE;
        } else if (strcmp(key, "posTrg") == 0) {
            if (!JInt(c, &out->posTrg)) return FALSE;
            hasPosTrg = TRUE;
        } else if (strcmp(key, "ofs") == 0) {
            if (!JVec3(c, out->ofs)) return FALSE;
        } else if (strcmp(key, "reset") == 0) {
            if (!JInt(c, &out->reset)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        if (!JConsume(c, '}')) return FALSE;
        out->t0 = Clampf(out->t0, 0.0f, 10.0f);
        out->t1 = Clampf(out->t1, out->t0, 12.0f);
        out->trg = (out->trg == 1) ? 1 : 0;
        out->posTrg = hasPosTrg ? ((out->posTrg == 1) ? 1 : 0) : out->trg;
        out->reset = (out->reset != 0) ? 1 : 0;
        for (k = 0; k < 3; k++) {
            out->ofs[k] = Clampf(out->ofs[k], -4.0f, 4.0f);
        }
        out->ofs[1] = Clampf(out->ofs[1], -0.25f, 3.5f);
        return TRUE;
    }
    return FALSE;
}

static BOOL ParsePokeMotionObj(SeqJsonCur *c, SeqPokeMotion *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    out->motion = -1;
    out->speed = -1.0f;
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "t") == 0) {
            if (!JFloat(c, &out->t)) return FALSE;
        } else if (strcmp(key, "trg") == 0) {
            if (!JInt(c, &out->trg)) return FALSE;
        } else if (strcmp(key, "motion") == 0) {
            if (!JInt(c, &out->motion)) return FALSE;
        } else if (strcmp(key, "speed") == 0) {
            if (!JFloat(c, &out->speed)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        if (!JConsume(c, '}')) return FALSE;
        out->t = Clampf(out->t, 0.0f, 10.0f);
        out->trg = (out->trg == 1) ? 1 : 0;
        if (out->speed >= 0.0f) {
            out->speed = Clampf(out->speed, 0.0f, 2.5f);
        }
        return TRUE;
    }
    return FALSE;
}

static BOOL ParsePokeShakeObj(SeqJsonCur *c, SeqPokeShake *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    out->trg = 1;
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "t0") == 0) {
            if (!JFloat(c, &out->t0)) return FALSE;
        } else if (strcmp(key, "t1") == 0) {
            if (!JFloat(c, &out->t1)) return FALSE;
        } else if (strcmp(key, "trg") == 0) {
            if (!JInt(c, &out->trg)) return FALSE;
        } else if (strcmp(key, "axis") == 0) {
            if (!JInt(c, &out->axis)) return FALSE;
        } else if (strcmp(key, "srate") == 0) {
            if (!JFloat(c, &out->srate)) return FALSE;
        } else if (strcmp(key, "erate") == 0) {
            if (!JFloat(c, &out->erate)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        if (!JConsume(c, '}')) return FALSE;
        out->t0 = Clampf(out->t0, 0.0f, 10.0f);
        out->t1 = Clampf(out->t1, out->t0 + 0.05f, 12.0f);
        out->trg = (out->trg == 1) ? 1 : 0;
        if (out->axis < 0 || out->axis > 3) out->axis = 0;
        out->srate = Clampf(fabsf(out->srate), 0.0f, 50.0f);
        out->erate = Clampf(fabsf(out->erate), 0.0f, 50.0f);
        return TRUE;
    }
    return FALSE;
}

static BOOL ParseShakeObj(SeqJsonCur *c, SeqShake *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "startT") == 0) {
            if (!JFloat(c, &out->startT)) return FALSE;
        } else if (strcmp(key, "endT") == 0) {
            if (!JFloat(c, &out->endT)) return FALSE;
        } else if (strcmp(key, "amp") == 0) {
            if (!JFloat(c, &out->amp)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        return JConsume(c, '}');
    }
    return FALSE;
}

static BOOL ParseBgTintObj(SeqJsonCur *c, SeqBgTint *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "startT") == 0) {
            if (!JFloat(c, &out->startT)) return FALSE;
        } else if (strcmp(key, "endT") == 0) {
            if (!JFloat(c, &out->endT)) return FALSE;
        } else if (strcmp(key, "r") == 0) {
            if (!JFloat(c, &out->r)) return FALSE;
        } else if (strcmp(key, "g") == 0) {
            if (!JFloat(c, &out->g)) return FALSE;
        } else if (strcmp(key, "b") == 0) {
            if (!JFloat(c, &out->b)) return FALSE;
        } else if (strcmp(key, "alpha") == 0) {
            if (!JFloat(c, &out->alpha)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        return JConsume(c, '}');
    }
    return FALSE;
}

static BOOL ParseBlurObj(SeqJsonCur *c, SeqRadialBlur *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "startT") == 0) {
            if (!JFloat(c, &out->startT)) return FALSE;
        } else if (strcmp(key, "endT") == 0) {
            if (!JFloat(c, &out->endT)) return FALSE;
        } else if (strcmp(key, "strength") == 0) {
            if (!JFloat(c, &out->strength)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        return JConsume(c, '}');
    }
    return FALSE;
}

static BOOL ParseShaderObj(SeqJsonCur *c, SeqShaderCol *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "startT") == 0) {
            if (!JFloat(c, &out->startT)) return FALSE;
        } else if (strcmp(key, "endT") == 0) {
            if (!JFloat(c, &out->endT)) return FALSE;
        } else if (strcmp(key, "target") == 0) {
            if (!JInt(c, &out->target)) return FALSE;
        } else if (strcmp(key, "r") == 0) {
            if (!JFloat(c, &out->r)) return FALSE;
        } else if (strcmp(key, "g") == 0) {
            if (!JFloat(c, &out->g)) return FALSE;
        } else if (strcmp(key, "b") == 0) {
            if (!JFloat(c, &out->b)) return FALSE;
        } else if (strcmp(key, "alpha") == 0) {
            if (!JFloat(c, &out->alpha)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        return JConsume(c, '}');
    }
    return FALSE;
}

static BOOL ParseGaugeObj(SeqJsonCur *c, SeqGauge *out)
{
    char key[24];

    memset(out, 0, sizeof(*out));
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "t") == 0) {
            if (!JFloat(c, &out->t)) return FALSE;
        } else if (strcmp(key, "mode") == 0) {
            if (!JInt(c, &out->mode)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        return JConsume(c, '}');
    }
    return FALSE;
}

static BOOL ParseParticleObj(SeqJsonCur *c, SeqParticle *out)
{
    char key[24];
    int k;

    memset(out, 0, sizeof(*out));
    out->trg = 0;
    out->node = 5;
    out->sc = 1.0f;

    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) return TRUE;
    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "t0") == 0) {
            if (!JFloat(c, &out->t0)) return FALSE;
        } else if (strcmp(key, "t1") == 0) {
            if (!JFloat(c, &out->t1)) return FALSE;
        } else if (strcmp(key, "prefab") == 0) {
            if (!JString(c, out->prefab, sizeof(out->prefab))) return FALSE;
        } else if (strcmp(key, "trg") == 0) {
            if (!JInt(c, &out->trg)) return FALSE;
        } else if (strcmp(key, "node") == 0) {
            if (!JInt(c, &out->node)) return FALSE;
        } else if (strcmp(key, "p0") == 0) {
            if (!JVec3(c, out->p0)) return FALSE;
        } else if (strcmp(key, "p1") == 0) {
            if (!JVec3(c, out->p1)) return FALSE;
        } else if (strcmp(key, "sc") == 0) {
            if (!JFloat(c, &out->sc)) return FALSE;
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        if (!JConsume(c, '}')) return FALSE;
        out->t0 = Clampf(out->t0, 0.0f, 10.0f);
        out->t1 = Clampf(out->t1, out->t0 + 0.05f, 12.0f);
        out->sc = Clampf(out->sc, 0.2f, 4.0f);
        for (k = 0; k < 3; k++) {
            out->p0[k] = Clampf(out->p0[k], -12.0f, 12.0f);
            out->p1[k] = Clampf(out->p1[k], -12.0f, 12.0f);
        }
        return TRUE;
    }
    return FALSE;
}

static BOOL ParseMoveObj(SeqJsonCur *c, SeqMoveData *m)
{
    char key[24];

    memset(m, 0, sizeof(*m));
    m->duration = 1.5f;
    if (!JConsume(c, '{')) return FALSE;
    if (JConsume(c, '}')) {
        m->loaded = TRUE;
        return TRUE;
    }

    while (c->p < c->end) {
        if (!JString(c, key, sizeof(key)) || !JConsume(c, ':')) return FALSE;
        if (strcmp(key, "duration") == 0) {
            if (!JFloat(c, &m->duration)) return FALSE;
            m->duration = Clampf(m->duration, 0.5f, 4.5f);
        } else if (strcmp(key, "camShots") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqCamShot item;
                    if (!ParseCamShotObj(c, &item)) return FALSE;
                    if (m->numCamShots < BDSP_SEQ_MAX_CAM_SHOTS) {
                        m->camShots[m->numCamShots++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "shakes") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqShake item;
                    if (!ParseShakeObj(c, &item)) return FALSE;
                    if (m->numShakes < BDSP_SEQ_MAX_SHAKES) {
                        m->shakes[m->numShakes++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "bgTints") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqBgTint item;
                    if (!ParseBgTintObj(c, &item)) return FALSE;
                    if (m->numBgTints < BDSP_SEQ_MAX_BG_TINTS) {
                        m->bgTints[m->numBgTints++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "radialBlurs") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqRadialBlur item;
                    if (!ParseBlurObj(c, &item)) return FALSE;
                    if (m->numBlurs < BDSP_SEQ_MAX_BLURS) {
                        m->blurs[m->numBlurs++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "shaderCols") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqShaderCol item;
                    if (!ParseShaderObj(c, &item)) return FALSE;
                    if (m->numShaders < BDSP_SEQ_MAX_SHADERS) {
                        m->shaders[m->numShaders++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "gauges") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqGauge item;
                    if (!ParseGaugeObj(c, &item)) return FALSE;
                    if (m->numGauges < BDSP_SEQ_MAX_GAUGES) {
                        m->gauges[m->numGauges++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "particles") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqParticle item;
                    if (!ParseParticleObj(c, &item)) return FALSE;
                    if (item.prefab[0] != '\0' && m->numParticles < BDSP_SEQ_MAX_PARTICLES) {
                        m->particles[m->numParticles++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "camPans") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqCamPan item;
                    if (!ParseCamPanObj(c, &item)) return FALSE;
                    if (m->numCamPans < BDSP_SEQ_MAX_CAM_PANS) {
                        m->camPans[m->numCamPans++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "camResets") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqCamReset item;
                    if (!ParseCamResetObj(c, &item)) return FALSE;
                    if (m->numCamResets < BDSP_SEQ_MAX_CAM_RESETS) {
                        m->camResets[m->numCamResets++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "visCues") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqVisCue item;
                    if (!ParseVisCueObj(c, &item)) return FALSE;
                    if (m->numVisCues < BDSP_SEQ_MAX_VIS_CUES) {
                        m->visCues[m->numVisCues++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "pokeMoves") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqPokeMove item;
                    if (!ParsePokeMoveObj(c, &item)) return FALSE;
                    if (m->numPokeMoves < BDSP_SEQ_MAX_POKE_MOVES) {
                        m->pokeMoves[m->numPokeMoves++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "pokeMotions") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqPokeMotion item;
                    if (!ParsePokeMotionObj(c, &item)) return FALSE;
                    if (m->numPokeMotions < BDSP_SEQ_MAX_POKE_MOTS) {
                        m->pokeMotions[m->numPokeMotions++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else if (strcmp(key, "pokeShakes") == 0) {
            if (!JConsume(c, '[')) return FALSE;
            if (!JConsume(c, ']')) {
                while (c->p < c->end) {
                    SeqPokeShake item;
                    if (!ParsePokeShakeObj(c, &item)) return FALSE;
                    if (m->numPokeShakes < BDSP_SEQ_MAX_POKE_SHKS) {
                        m->pokeShakes[m->numPokeShakes++] = item;
                    }
                    if (JConsume(c, ',')) continue;
                    if (!JConsume(c, ']')) return FALSE;
                    break;
                }
            }
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        if (!JConsume(c, '}')) return FALSE;
        break;
    }

    m->loaded = TRUE;
    return TRUE;
}

static BOOL ParseSequencesJson(const char *data, size_t size)
{
    SeqJsonCur cur;
    char key[32];
    int count = 0;

    cur.p = data;
    cur.end = data + size;

    if (!JConsume(&cur, '{')) return FALSE;
    if (JConsume(&cur, '}')) return FALSE;

    while (cur.p < cur.end) {
        if (!JString(&cur, key, sizeof(key)) || !JConsume(&cur, ':')) return FALSE;
        if (strcmp(key, "moves") == 0) {
            memset(sBank.moves, 0, sizeof(sBank.moves));
            char mkey[16];
            if (!JConsume(&cur, '{')) return FALSE;
            if (!JConsume(&cur, '}')) {
                while (cur.p < cur.end) {
                    int mid;
                    if (!JString(&cur, mkey, sizeof(mkey)) || !JConsume(&cur, ':')) return FALSE;
                    mid = atoi(mkey);
                    if (mid > 0 && mid < BDSP_SEQ_MAX_MOVES) {
                        if (!ParseMoveObj(&cur, &sBank.moves[mid])) return FALSE;
                        count++;
                    } else {
                        if (!JSkip(&cur)) return FALSE;
                    }
                    if (JConsume(&cur, ',')) continue;
                    if (!JConsume(&cur, '}')) return FALSE;
                    break;
                }
            }
        } else {
            if (!JSkip(&cur)) return FALSE;
        }
        if (JConsume(&cur, ',')) continue;
        if (!JConsume(&cur, '}')) return FALSE;
        break;
    }

    sBank.moveCount = count;
    return (count > 0) ? TRUE : FALSE;
}

static BOOL TryLoadSeqFile(const char *path)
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
    if (sz <= 2 || (unsigned long)sz > BDSP_SEQ_MAX_FILE_BYTES) {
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

    ok = ParseSequencesJson(buf, nread);
    free(buf);
    return ok;
}

static void ExpandTilde(const char *src, char *dst, size_t dstSize)
{
    if (src == NULL || src[0] == '\0' || dstSize == 0) {
        if (dstSize > 0) dst[0] = '\0';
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

static void EnsureSeqBankLoaded(void)
{
    char base[512];
    char path[640];
    const char *envDir;

    if (sBank.attempted) {
        return;
    }
    sBank.attempted = TRUE;
    sBank.loaded = FALSE;

#ifdef SDK_PORT
    envDir = getenv("SIM_BDSP_ASSETS_DIR");
    if (envDir != NULL && envDir[0] != '\0') {
        ExpandTilde(envDir, base, sizeof(base));
        snprintf(path, sizeof(path), "%s/sequences/waza_sequences.json", base);
        if (TryLoadSeqFile(path)) {
            sBank.loaded = TRUE;
            return;
        }
    }

    if (SIM_Platform_WritableDir != NULL) {
        const char *wdir = SIM_Platform_WritableDir();
        if (wdir != NULL && wdir[0] != '\0') {
            snprintf(path, sizeof(path), "%s/bdsp_assets/sequences/waza_sequences.json", wdir);
            if (TryLoadSeqFile(path)) {
                sBank.loaded = TRUE;
                return;
            }
        }
    }

    if (SIM_Platform_DataDir != NULL) {
        const char *ddir = SIM_Platform_DataDir();
        if (ddir != NULL && ddir[0] != '\0') {
            snprintf(path, sizeof(path), "%s/bdsp_assets/sequences/waza_sequences.json", ddir);
            if (TryLoadSeqFile(path)) {
                sBank.loaded = TRUE;
                return;
            }
        }
    }
#else
    (void)base;
    (void)path;
    (void)envDir;
#endif
}

// --- Sequence evaluation ---

static int ResolveSeqDefender(BattleSystem *battleSys, const SIM_Battle3DFrame *frame, int attacker, int hintDefender)
{
    int maxBattlers = (battleSys != NULL) ? BattleSystem_GetMaxBattlers(battleSys) : 2;
    BattleContext *ctx = (battleSys != NULL) ? BattleSystem_GetBattleContext(battleSys) : NULL;
    int i;

    if (maxBattlers > SIM_BATTLE3D_MAX_BATTLERS) {
        maxBattlers = SIM_BATTLE3D_MAX_BATTLERS;
    }
    if (hintDefender == attacker) {
        return attacker;
    }
    if (hintDefender >= 0 && hintDefender < maxBattlers && frame != NULL && frame->battlers[hintDefender].visible) {
        return hintDefender;
    }
    if (ctx != NULL && ctx->attacker == attacker
        && ctx->defender >= 0 && ctx->defender < maxBattlers
        && ctx->defender != attacker && frame != NULL && frame->battlers[ctx->defender].visible) {
        return ctx->defender;
    }
    if (frame != NULL && attacker >= 0 && attacker < maxBattlers) {
        for (i = 0; i < maxBattlers; i++) {
            if (i != attacker && frame->battlers[i].visible
                && frame->battlers[i].isPlayer != frame->battlers[attacker].isPlayer) {
                return i;
            }
        }
    }
    return (hintDefender >= 0 && hintDefender < SIM_BATTLE3D_MAX_BATTLERS) ? hintDefender : (attacker ^ 1);
}

static float GetBattlerHeightScale(const SIM_Battle3DBattler *b)
{
    float bmin[3], bmax[3];

    if (b == NULL || !b->visible || b->species <= 0) {
        return 1.0f;
    }
    if (SIM_Battle3D_GetModelBBox(b->species, b->form, b->isShiny, bmin, bmax)) {
        float sc = (b->modelScale > 0.05f) ? b->modelScale : 1.0f;
        float h = (bmax[1] - bmin[1]) * sc;
        if (isfinite(h) && h > 0.25f) {
            return Clampf(h / 1.25f, 0.90f, 1.55f);
        }
    }
    return 1.0f;
}

static int MapBdspMotionToAnimState(int motion)
{
    if (motion == 0 || motion == 8) {
        return SIM_BATTLE3D_ANIM_IDLE;
    }
    if (motion == 16) {
        return SIM_BATTLE3D_ANIM_HIT;
    }
    if (motion == 12 || motion == 13) {
        return SIM_BATTLE3D_ANIM_CRY;
    }
    if (motion == 30 || motion == 32 || motion == 33 || motion == 34 || motion == 36 || motion == 37) {
        return SIM_BATTLE3D_ANIM_ATTACK_PHYS;
    }
    return SIM_BATTLE3D_ANIM_ATTACK_SPEC;
}

static void ClampCameraEyeTarget(float eye[3], float trg[3], float fx, float fz)
{
    float r = sqrtf(eye[0] * eye[0] + eye[2] * eye[2]);
    if (r > BDSP_SEQ_MAX_ARENA_R && r > 0.001f) {
        float sc = BDSP_SEQ_MAX_ARENA_R / r;
        eye[0] *= sc;
        eye[2] *= sc;
    }
    if (eye[1] < BDSP_SEQ_MIN_EYE_Y) {
        eye[1] = BDSP_SEQ_MIN_EYE_Y;
    }
    if (trg[1] < 0.25f) {
        trg[1] = 0.25f;
    }
    if (sqrtf((eye[0] - trg[0]) * (eye[0] - trg[0])
              + (eye[1] - trg[1]) * (eye[1] - trg[1])
              + (eye[2] - trg[2]) * (eye[2] - trg[2])) < 0.5f) {
        eye[0] += fx * 2.0f;
        eye[2] += fz * 2.0f;
        eye[1] = fmaxf(eye[1], 1.25f);
    }
}

static void ProjectShotToWorld(const SeqCamShot *shot, float outEye[3], float outTrg[3], float *outFov)
{
    float ax, ay, az;
    float fx, fz;
    float rx = sSeq.right[0];
    float rz = sSeq.right[1];
    float hScale = 1.0f;
    float dScale, yScale;

    if (shot->pokeRef == 0) {
        ax = sSeq.atkPos[0];
        ay = sSeq.atkPos[1];
        az = sSeq.atkPos[2];
        fx = sSeq.fwd[0];
        fz = sSeq.fwd[1];
        hScale = sSeq.atkHeightScale;
    } else if (shot->pokeRef == 1) {
        ax = sSeq.defPos[0];
        ay = sSeq.defPos[1];
        az = sSeq.defPos[2];
        // Defender faces attacker; preserve +atkRight for 180-degree cinematic continuity
        fx = -sSeq.fwd[0];
        fz = -sSeq.fwd[1];
        hScale = sSeq.defHeightScale;
    } else {
        // Field-anchored shot centered on clearing midpoint
        ax = 0.5f * (sSeq.atkPos[0] + sSeq.defPos[0]);
        ay = 0.0f;
        az = 0.5f * (sSeq.atkPos[2] + sSeq.defPos[2]);
        fx = sSeq.fwd[0];
        fz = sSeq.fwd[1];
    }

    // Model-height framing adjustment (matching BDSP CameraMoveRelativePoke isScale + node)
    dScale = Clampf(1.0f + (hScale - 1.0f) * 0.72f, 0.95f, 1.42f);
    if (shot->node == 0) {
        yScale = Clampf(0.85f + 0.15f * hScale, 0.90f, 1.15f);
    } else if (shot->node == 2) {
        yScale = Clampf(0.62f + 0.38f * hScale, 0.92f, 1.38f);
    } else {
        yScale = Clampf(0.55f + 0.45f * hScale, 0.90f, 1.38f);
    }

    outEye[0] = ax + (shot->relEye[0] * dScale) * rx + (shot->relEye[2] * dScale) * fx;
    outEye[1] = ay + shot->relEye[1] * yScale;
    outEye[2] = az + (shot->relEye[0] * dScale) * rz + (shot->relEye[2] * dScale) * fz;

    outTrg[0] = ax + shot->relTrg[0] * rx + shot->relTrg[2] * fx;
    outTrg[1] = ay + shot->relTrg[1] * yScale;
    outTrg[2] = az + shot->relTrg[0] * rz + shot->relTrg[2] * fz;

    ClampCameraEyeTarget(outEye, outTrg, fx, fz);
    *outFov = Clampf(shot->fov > 1.0f ? shot->fov : 36.0f, BDSP_SEQ_MIN_FOV, BDSP_SEQ_MAX_FOV);
}

static void ProjectAbsPanToWorld(const SeqCamPan *pan, float outEye[3], float outTrg[3], float *outFov)
{
    float ax = 0.5f * (sSeq.atkPos[0] + sSeq.defPos[0]);
    float az = 0.5f * (sSeq.atkPos[2] + sSeq.defPos[2]);
    float fx = sSeq.fwd[0];
    float fz = sSeq.fwd[1];
    float rx = sSeq.right[0];
    float rz = sSeq.right[1];

    outEye[0] = ax + pan->pos[0] * rx + pan->pos[2] * fx;
    outEye[1] = pan->pos[1];
    outEye[2] = az + pan->pos[0] * rz + pan->pos[2] * fz;

    outTrg[0] = ax + pan->trg[0] * rx + pan->trg[2] * fx;
    outTrg[1] = pan->trg[1];
    outTrg[2] = az + pan->trg[0] * rz + pan->trg[2] * fz;

    ClampCameraEyeTarget(outEye, outTrg, fx, fz);
    *outFov = Clampf(pan->fov > 1.0f ? pan->fov : 36.0f, BDSP_SEQ_MIN_FOV, BDSP_SEQ_MAX_FOV);
}

static void EvalSequenceAt(const SeqMoveData *m, float t)
{
    int i, slot;
    int activeShot = -1;
    int activeAbsPan = -1;
    int activeReset = -1;
    float shotT = -1.0f;
    float absPanT = -1.0f;
    float resetT = -1.0f;
    float baseT = -1.0f;

    sSeq.hasCam = FALSE;
    sSeq.camEntryBlend = 1.0f;
    sSeq.camResetBlendDur = 0.18f;
    sSeq.hasHomePan = FALSE;
    sSeq.homePanEyeOfs[0] = sSeq.homePanEyeOfs[1] = sSeq.homePanEyeOfs[2] = 0.0f;
    sSeq.homePanTrgOfs[0] = sSeq.homePanTrgOfs[1] = sSeq.homePanTrgOfs[2] = 0.0f;
    sSeq.homePanFov = 0.0f;
    sSeq.camShake[0] = sSeq.camShake[1] = sSeq.camShake[2] = 0.0f;
    sSeq.bgTintColor[0] = sSeq.bgTintColor[1] = sSeq.bgTintColor[2] = 0.0f;
    sSeq.bgTintAmount = 0.0f;
    sSeq.radialBlurAmount = 0.0f;
    for (i = 0; i < 2; i++) {
        sSeq.shaderColor[i][0] = sSeq.shaderColor[i][1] = sSeq.shaderColor[i][2] = 0.0f;
        sSeq.shaderAmount[i] = 0.0f;
        sSeq.visHidden[i] = FALSE;
        sSeq.pokeOffset[i][0] = sSeq.pokeOffset[i][1] = sSeq.pokeOffset[i][2] = 0.0f;
        sSeq.seqAnimSpeed[i] = -1.0f;
    }
    sSeq.visHiddenOther = FALSE;
    sSeq.hudHideMask = 0;

    // 1. Camera shots, absolute pans, resets, and cumulative relative pans
    for (i = 0; i < m->numCamShots; i++) {
        if (m->camShots[i].startT <= t + 0.001f) {
            activeShot = i;
            shotT = m->camShots[i].startT;
        }
    }
    for (i = 0; i < m->numCamPans; i++) {
        if (m->camPans[i].rel == 0 && m->camPans[i].t0 <= t + 0.001f) {
            activeAbsPan = i;
            absPanT = m->camPans[i].t0;
        }
    }
    for (i = 0; i < m->numCamResets; i++) {
        if (m->camResets[i].t <= t + 0.001f) {
            activeReset = i;
            resetT = m->camResets[i].t;
        }
    }

    if (activeReset >= 0 && resetT >= shotT - 0.001f && resetT >= absPanT - 0.001f) {
        const SeqCamReset *rst = &m->camResets[activeReset];
        sSeq.hasCam = FALSE;
        if (rst->move > 0 || rst->t1 > rst->t + 0.01f) {
            float dur = rst->t1 - rst->t;
            sSeq.camResetBlendDur = (dur > 0.08f) ? Clampf(dur, 0.12f, 0.55f) : 0.28f;
        } else {
            sSeq.camResetBlendDur = 0.0f;
        }
        baseT = resetT;
    } else if (activeAbsPan >= 0 && absPanT > shotT) {
        const SeqCamPan *pan = &m->camPans[activeAbsPan];
        float e1[3], t1[3], f1;
        ProjectAbsPanToWorld(pan, e1, t1, &f1);
        memcpy(sSeq.camEye, e1, sizeof(sSeq.camEye));
        memcpy(sSeq.camTrg, t1, sizeof(sSeq.camTrg));
        sSeq.camFov = (pan->fov > 1.0f) ? f1 : 35.0f;
        if (pan->t1 > pan->t0 + 0.01f) {
            float rawU = Clampf((t - pan->t0) / (pan->t1 - pan->t0), 0.0f, 1.0f);
            sSeq.camEntryBlend = (pan->move > 0) ? Smoothstep01(rawU) : rawU;
        }
        sSeq.hasCam = TRUE;
        baseT = absPanT;
    } else if (activeShot >= 0) {
        const SeqCamShot *cur = &m->camShots[activeShot];
        BOOL isLegacyReset = (cur->pokeRef == -1 && cur->fov <= 1.0f) ? TRUE : FALSE;
        if (!isLegacyReset) {
            float e1[3], t1[3], f1;
            ProjectShotToWorld(cur, e1, t1, &f1);
            if (activeShot > 0 && cur->endT > cur->startT + 0.01f
                && !(activeReset >= 0 && resetT >= m->camShots[activeShot - 1].startT && resetT < cur->startT)
                && !(m->camShots[activeShot - 1].pokeRef == -1 && m->camShots[activeShot - 1].fov <= 1.0f)) {
                float e0[3], t0[3], f0;
                float rawU = Clampf((t - cur->startT) / (cur->endT - cur->startT), 0.0f, 1.0f);
                float u = (cur->move > 0) ? Smoothstep01(rawU) : rawU;
                float inv = 1.0f - u;
                ProjectShotToWorld(&m->camShots[activeShot - 1], e0, t0, &f0);
                for (i = 0; i < 3; i++) {
                    sSeq.camEye[i] = e0[i] * inv + e1[i] * u;
                    sSeq.camTrg[i] = t0[i] * inv + t1[i] * u;
                }
                sSeq.camFov = f0 * inv + f1 * u;
            } else {
                memcpy(sSeq.camEye, e1, sizeof(sSeq.camEye));
                memcpy(sSeq.camTrg, t1, sizeof(sSeq.camTrg));
                sSeq.camFov = f1;
                if (activeShot == 0 && cur->endT > cur->startT + 0.01f) {
                    float rawU = Clampf((t - cur->startT) / (cur->endT - cur->startT), 0.0f, 1.0f);
                    sSeq.camEntryBlend = (cur->move > 0) ? Smoothstep01(rawU) : rawU;
                }
            }
            sSeq.hasCam = TRUE;
            baseT = cur->startT;
        }
    }

    // Accumulate relative CameraMovePosition pans (e.g. Earthquake 4-beat lateral pans or Blizzard HOME pan)
    if (m->numCamPans > 0) {
        float accPos[3] = { 0.0f, 0.0f, 0.0f };
        float accTrg[3] = { 0.0f, 0.0f, 0.0f };
        float panFov = 0.0f;
        BOOL anyRelPan = FALSE;
        float minStart = (baseT >= 0.0f) ? (baseT - 0.005f) : -1.0f;

        for (i = 0; i < m->numCamPans; i++) {
            const SeqCamPan *pan = &m->camPans[i];
            if (pan->rel == 0 || pan->t0 > t + 0.001f || pan->t0 < minStart) {
                continue;
            }
            if (activeReset >= 0 && resetT >= baseT - 0.001f && pan->t0 < resetT) {
                continue;
            }
            float rawU = (pan->t1 > pan->t0 + 0.005f)
                ? Clampf((t - pan->t0) / (pan->t1 - pan->t0), 0.0f, 1.0f)
                : 1.0f;
            float e = (pan->move > 0) ? Smoothstep01(rawU) : rawU;
            accPos[0] += pan->pos[0] * e;
            accPos[1] += pan->pos[1] * e;
            accPos[2] += pan->pos[2] * e;
            accTrg[0] += pan->trg[0] * e;
            accTrg[1] += pan->trg[1] * e;
            accTrg[2] += pan->trg[2] * e;
            if (pan->fov > 1.0f) {
                float curF = (panFov > 1.0f) ? panFov : (sSeq.hasCam ? sSeq.camFov : 36.0f);
                panFov = curF + (pan->fov - curF) * e;
            }
            anyRelPan = TRUE;
        }

        if (anyRelPan) {
            float rx = sSeq.right[0], rz = sSeq.right[1];
            float fx = sSeq.fwd[0], fz = sSeq.fwd[1];
            float wEye[3] = {
                accPos[0] * rx + accPos[2] * fx,
                accPos[1],
                accPos[0] * rz + accPos[2] * fz,
            };
            float wTrg[3] = {
                accTrg[0] * rx + accTrg[2] * fx,
                accTrg[1],
                accTrg[0] * rz + accTrg[2] * fz,
            };

            if (sSeq.hasCam) {
                for (i = 0; i < 3; i++) {
                    sSeq.camEye[i] += wEye[i];
                    sSeq.camTrg[i] += wTrg[i];
                }
                if (panFov > 1.0f) {
                    sSeq.camFov = Clampf(panFov, BDSP_SEQ_MIN_FOV, BDSP_SEQ_MAX_FOV);
                }
                ClampCameraEyeTarget(sSeq.camEye, sSeq.camTrg, fx, fz);
            } else if (!(activeReset >= 0 && resetT >= baseT - 0.001f)) {
                memcpy(sSeq.homePanEyeOfs, wEye, sizeof(wEye));
                memcpy(sSeq.homePanTrgOfs, wTrg, sizeof(wTrg));
                sSeq.homePanFov = panFov;
                sSeq.hasHomePan = TRUE;
            }
        }
    }

    // 2. Camera shakes (accumulate max active envelope)
    {
        float maxAmp = 0.0f;
        for (i = 0; i < m->numShakes; i++) {
            const SeqShake *sh = &m->shakes[i];
            if (t >= sh->startT && t <= sh->endT) {
                float env = SpanEnvelope(t, sh->startT, sh->endT, 0.04f, 0.12f);
                float a = sh->amp * env;
                if (a > maxAmp) {
                    maxAmp = a;
                }
            }
        }
        if (maxAmp > 0.001f) {
            sSeq.camShake[0] = maxAmp * sinf(t * 58.0f);
            sSeq.camShake[1] = maxAmp * 0.85f * cosf(t * 73.0f);
            sSeq.camShake[2] = maxAmp * 0.30f * sinf(t * 43.0f);
        }
    }

    // 3. Backdrop tint (EffSpBackColSet)
    for (i = 0; i < m->numBgTints; i++) {
        const SeqBgTint *bt = &m->bgTints[i];
        if (t >= bt->startT && t <= bt->endT) {
            float env = SpanEnvelope(t, bt->startT, bt->endT, 0.14f, 0.18f);
            float amt = bt->alpha * env;
            if (amt > sSeq.bgTintAmount) {
                sSeq.bgTintColor[0] = bt->r;
                sSeq.bgTintColor[1] = bt->g;
                sSeq.bgTintColor[2] = bt->b;
                sSeq.bgTintAmount = amt;
            }
        }
    }

    // 4. Radial blur (PostEffectRadialBlurSet)
    for (i = 0; i < m->numBlurs; i++) {
        const SeqRadialBlur *rb = &m->blurs[i];
        if (t >= rb->startT && t <= rb->endT) {
            float env = SpanEnvelope(t, rb->startT, rb->endT, 0.05f, 0.12f);
            float s = rb->strength * env;
            if (s > sSeq.radialBlurAmount) {
                sSeq.radialBlurAmount = s;
            }
        }
    }

    // 5. PokemonShaderCol per target (0=attacker, 1=defender)
    for (i = 0; i < m->numShaders; i++) {
        const SeqShaderCol *sc = &m->shaders[i];
        slot = (sc->target == 0) ? 0 : 1;
        if (t >= sc->startT && t <= sc->endT) {
            float env = SpanEnvelope(t, sc->startT, sc->endT, 0.06f, 0.14f);
            float a = sc->alpha * env;
            if (a > sSeq.shaderAmount[slot]) {
                sSeq.shaderColor[slot][0] = sc->r;
                sSeq.shaderColor[slot][1] = sc->g;
                sSeq.shaderColor[slot][2] = sc->b;
                sSeq.shaderAmount[slot] = a;
            }
        }
    }

    // 6. GaugeDispAll / GaugeDisp HUD hide mask
    sSeq.hasGaugeOverride = FALSE;
    if (m->numGauges > 0) {
        int mode = 2; // showAll default
        BOOL anyFired = FALSE;
        for (i = 0; i < m->numGauges; i++) {
            if (m->gauges[i].t <= t + 0.001f) {
                mode = m->gauges[i].mode;
                anyFired = TRUE;
            }
        }
        sSeq.hasGaugeOverride = anyFired;
        if (sSeq.hitReceived && mode == 0) {
            mode = 1;
        }
        if (mode == 0) {
            sSeq.hudHideMask = 0xF;
        } else if (mode == 1) {
            int revealMask = sSeq.hitMask;
            if (sSeq.defender >= 0 && sSeq.defender < SIM_BATTLE3D_MAX_BATTLERS) {
                revealMask |= (1 << sSeq.defender);
            }
            sSeq.hudHideMask = 0xF & ~revealMask;
        } else {
            sSeq.hudHideMask = 0;
        }
    }

    // 7. Wave 10: PokemonVisible / PokemonVisibleOther Shot-1/Shot-2 isolation cues
    for (i = 0; i < m->numVisCues; i++) {
        const SeqVisCue *vc = &m->visCues[i];
        if (vc->t > t + 0.001f) {
            break;
        }
        if (vc->trg == 0) {
            sSeq.visHidden[0] = (vc->vis == 0) ? TRUE : FALSE;
        } else if (vc->trg == 1) {
            sSeq.visHidden[1] = (vc->vis == 0) ? TRUE : FALSE;
        } else {
            sSeq.visHiddenOther = (vc->vis == 0) ? TRUE : FALSE;
        }
    }

    // 8. Wave 10: PokemonMoveRelativePoke / PokemonMoveReset dash & recoil offsets
    for (slot = 0; slot < 2; slot++) {
        float curOfs[3] = { 0.0f, 0.0f, 0.0f };
        for (i = 0; i < m->numPokeMoves; i++) {
            const SeqPokeMove *pm = &m->pokeMoves[i];
            float dstOfs[3] = { 0.0f, 0.0f, 0.0f };
            if (pm->trg != slot || pm->t0 > t + 0.001f) {
                continue;
            }
            if (!pm->reset) {
                float bFwdX = (pm->posTrg == 0) ? sSeq.fwd[0] : -sSeq.fwd[0];
                float bFwdZ = (pm->posTrg == 0) ? sSeq.fwd[1] : -sSeq.fwd[1];
                float bRightX = (pm->posTrg == 0) ? sSeq.right[0] : -sSeq.right[0];
                float bRightZ = (pm->posTrg == 0) ? sSeq.right[1] : -sSeq.right[1];
                dstOfs[0] = pm->ofs[0] * bRightX + pm->ofs[2] * bFwdX;
                dstOfs[1] = pm->ofs[1];
                dstOfs[2] = pm->ofs[0] * bRightZ + pm->ofs[2] * bFwdZ;
                if (pm->posTrg != slot) {
                    const float *otherPos = (pm->posTrg == 0) ? sSeq.atkPos : sSeq.defPos;
                    const float *selfPos = (slot == 0) ? sSeq.atkPos : sSeq.defPos;
                    float xz;
                    dstOfs[0] += (otherPos[0] - selfPos[0]);
                    dstOfs[2] += (otherPos[2] - selfPos[2]);
                    xz = sqrtf(dstOfs[0] * dstOfs[0] + dstOfs[2] * dstOfs[2]);
                    if (xz > 4.0f && xz > 0.001f) {
                        float sc = 4.0f / xz;
                        dstOfs[0] *= sc;
                        dstOfs[2] *= sc;
                    }
                }
            }
            if (t < pm->t1 && pm->t1 > pm->t0 + 0.005f) {
                float u = Smoothstep01((t - pm->t0) / (pm->t1 - pm->t0));
                curOfs[0] += (dstOfs[0] - curOfs[0]) * u;
                curOfs[1] += (dstOfs[1] - curOfs[1]) * u;
                curOfs[2] += (dstOfs[2] - curOfs[2]) * u;
            } else {
                curOfs[0] = dstOfs[0];
                curOfs[1] = dstOfs[1];
                curOfs[2] = dstOfs[2];
            }
        }
        sSeq.pokeOffset[slot][0] = curOfs[0];
        sSeq.pokeOffset[slot][1] = curOfs[1];
        sSeq.pokeOffset[slot][2] = curOfs[2];
    }

    // 9. Wave 10: PokemonSpMoveShake per-battler impact tremor
    for (slot = 0; slot < 2; slot++) {
        float bestAmp = 0.0f;
        int bestAxis = 0;
        float bestPhaseT = 0.0f;
        for (i = 0; i < m->numPokeShakes; i++) {
            const SeqPokeShake *ps = &m->pokeShakes[i];
            if (ps->trg != slot || t < ps->t0 || t > ps->t1) {
                continue;
            }
            float dur = fmaxf(ps->t1 - ps->t0, 0.05f);
            float u = Clampf((t - ps->t0) / dur, 0.0f, 1.0f);
            float rate = ps->srate + (ps->erate - ps->srate) * u;
            float env = SpanEnvelope(t, ps->t0, ps->t1, 0.03f, 0.08f);
            float amp = Clampf(rate * 0.032f, 0.03f, 0.24f) * env;
            if (amp > bestAmp) {
                bestAmp = amp;
                bestAxis = ps->axis;
                bestPhaseT = t - ps->t0;
            }
        }
        if (bestAmp > 0.001f) {
            float osc = sinf(bestPhaseT * 68.0f) * bestAmp;
            if (bestAxis == 0) {
                sSeq.pokeOffset[slot][0] += sSeq.right[0] * osc;
                sSeq.pokeOffset[slot][2] += sSeq.right[1] * osc;
            } else if (bestAxis == 1) {
                sSeq.pokeOffset[slot][1] += fabsf(osc);
            } else if (bestAxis == 2) {
                sSeq.pokeOffset[slot][0] += sSeq.fwd[0] * osc;
                sSeq.pokeOffset[slot][2] += sSeq.fwd[1] * osc;
            } else {
                float osc2 = cosf(bestPhaseT * 53.0f) * bestAmp * 0.7f;
                sSeq.pokeOffset[slot][0] += sSeq.right[0] * osc + sSeq.fwd[0] * osc2;
                sSeq.pokeOffset[slot][2] += sSeq.right[1] * osc + sSeq.fwd[1] * osc2;
            }
        }
    }

    // 10. Wave 10: PokemonAttackMotion / PokemonMotion / PokemonSetMotionSpeed
    for (slot = 0; slot < 2; slot++) {
        int latestMotIdx = -1;
        for (i = 0; i < m->numPokeMotions; i++) {
            const SeqPokeMotion *pm = &m->pokeMotions[i];
            if (pm->trg != slot || pm->t > t + 0.001f) {
                continue;
            }
            if (pm->speed >= 0.0f) {
                sSeq.seqAnimSpeed[slot] = pm->speed;
            }
            if (pm->motion >= 0) {
                latestMotIdx = i;
            }
        }
        if (latestMotIdx >= 0 && latestMotIdx != sSeq.seqMotionLastIdx[slot]) {
            const SeqPokeMotion *pm = &m->pokeMotions[latestMotIdx];
            sSeq.seqMotionLastIdx[slot] = latestMotIdx;
            sSeq.seqMotionState[slot] = MapBdspMotionToAnimState(pm->motion);
            sSeq.seqMotionStartT[slot] = pm->t;
            sSeq.seqMotionNonce[slot]++;
        }
    }
}

static void MaybeDumpSeq(void)
{
#ifdef SDK_PORT
    static FILE *sDump = NULL;
    static BOOL sChecked = FALSE;

    if (!sChecked) {
        const char *p = getenv("SIM_BDSP_SEQ_DUMP");
        sChecked = TRUE;
        if (p != NULL && p[0] != '\0') {
            sDump = fopen(p, "w");
        }
    }
    if (sDump != NULL && sSeq.active && (sSeq.frameIdx % 4u == 0u || sSeq.time < 0.02f)) {
        fprintf(sDump,
            "move=%u t=%.3f/%.3f cam=%d eye=(%.2f,%.2f,%.2f) fov=%.1f shk=(%.3f,%.3f) bg=(%.2f,%.2f,%.2f;%.2f) blur=%.2f shd1=%.2f hudMask=0x%x shuriken=%d hid=(%d,%d,%d) atkOfs=(%.2f,%.2f,%.2f) defOfs=(%.2f,%.2f,%.2f) spd=(%.2f,%.2f)\n",
            (unsigned)sSeq.moveId, sSeq.time, sSeq.duration, sSeq.hasCam ? 1 : 0,
            sSeq.camEye[0], sSeq.camEye[1], sSeq.camEye[2], sSeq.camFov,
            sSeq.camShake[0], sSeq.camShake[1],
            sSeq.bgTintColor[0], sSeq.bgTintColor[1], sSeq.bgTintColor[2], sSeq.bgTintAmount,
            sSeq.radialBlurAmount, sSeq.shaderAmount[1], sSeq.hudHideMask, sSeq.activeShurikenCount,
            sSeq.visHidden[0] ? 1 : 0, sSeq.visHidden[1] ? 1 : 0, sSeq.visHiddenOther ? 1 : 0,
            sSeq.pokeOffset[0][0], sSeq.pokeOffset[0][1], sSeq.pokeOffset[0][2],
            sSeq.pokeOffset[1][0], sSeq.pokeOffset[1][1], sSeq.pokeOffset[1][2],
            sSeq.seqAnimSpeed[0], sSeq.seqAnimSpeed[1]);
        fflush(sDump);
    }
#endif
}

// --- Public API ---

void BattleBdspSeq_Reset(void)
{
    memset(&sSeq, 0, sizeof(sSeq));
    sSeq.attacker = -1;
    sSeq.defender = -1;
    sSeq.camEntryBlend = 1.0f;
    sSeq.camResetBlendDur = 0.18f;
    sSeq.seqAnimSpeed[0] = -1.0f;
    sSeq.seqAnimSpeed[1] = -1.0f;
    sSeq.seqMotionState[0] = -1;
    sSeq.seqMotionState[1] = -1;
    sSeq.seqMotionLastIdx[0] = -1;
    sSeq.seqMotionLastIdx[1] = -1;
}

void BattleBdspSeq_StartMove(BattleSystem *battleSys, u16 moveId, int attacker, int defender, const SIM_Battle3DFrame *frame)
{
    const SeqMoveData *m;
    int resolvedDef;
    float dx, dz, len;

    if (!SIM_Battle3D_ModelsEnabled() || frame == NULL) {
        return;
    }

    EnsureSeqBankLoaded();
    if (!sBank.loaded || moveId == 0 || moveId >= BDSP_SEQ_MAX_MOVES || !sBank.moves[moveId].loaded) {
        BattleBdspSeq_Reset();
        return;
    }

    if (attacker < 0 || attacker >= SIM_BATTLE3D_MAX_BATTLERS) {
        BattleBdspSeq_Reset();
        return;
    }

    m = &sBank.moves[moveId];
    resolvedDef = ResolveSeqDefender(battleSys, frame, attacker, defender);

    memset(&sSeq, 0, sizeof(sSeq));
    sSeq.active = TRUE;
    sSeq.moveId = moveId;
    sSeq.attacker = attacker;
    sSeq.defender = resolvedDef;
    sSeq.isDoubles = (battleSys != NULL && (BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) != 0) ? TRUE : FALSE;
    sSeq.time = 0.0f;
    sSeq.duration = m->duration;
    sSeq.camEntryBlend = 1.0f;
    sSeq.camResetBlendDur = 0.18f;
    sSeq.seqAnimSpeed[0] = -1.0f;
    sSeq.seqAnimSpeed[1] = -1.0f;
    sSeq.seqMotionState[0] = -1;
    sSeq.seqMotionState[1] = -1;
    sSeq.seqMotionLastIdx[0] = -1;
    sSeq.seqMotionLastIdx[1] = -1;
    {
        int k;
        for (k = 0; k < m->numPokeMoves; k++) {
            if (m->pokeMoves[k].trg == 0 && !m->pokeMoves[k].reset) {
                sSeq.hasPokeMoveTrack[0] = TRUE;
            } else if (m->pokeMoves[k].trg == 1 && !m->pokeMoves[k].reset) {
                sSeq.hasPokeMoveTrack[1] = TRUE;
            }
        }
    }

    sSeq.atkPos[0] = frame->battlers[attacker].worldX;
    sSeq.atkPos[1] = 0.0f;
    sSeq.atkPos[2] = frame->battlers[attacker].worldZ;
    sSeq.atkHeightScale = GetBattlerHeightScale(&frame->battlers[attacker]);

    if (resolvedDef >= 0 && resolvedDef < SIM_BATTLE3D_MAX_BATTLERS && resolvedDef != attacker) {
        sSeq.defPos[0] = frame->battlers[resolvedDef].worldX;
        sSeq.defPos[1] = 0.0f;
        sSeq.defPos[2] = frame->battlers[resolvedDef].worldZ;
        sSeq.defHeightScale = GetBattlerHeightScale(&frame->battlers[resolvedDef]);
        dx = sSeq.defPos[0] - sSeq.atkPos[0];
        dz = sSeq.defPos[2] - sSeq.atkPos[2];
    } else {
        sSeq.defPos[0] = sSeq.atkPos[0];
        sSeq.defPos[1] = 0.0f;
        sSeq.defPos[2] = sSeq.atkPos[2];
        sSeq.defHeightScale = sSeq.atkHeightScale;
        dx = frame->battlers[attacker].isPlayer ? 4.5f : -4.5f;
        dz = frame->battlers[attacker].isPlayer ? -4.4f : 4.4f;
    }

    len = sqrtf(dx * dx + dz * dz);
    if (len > 0.05f) {
        sSeq.fwd[0] = dx / len;
        sSeq.fwd[1] = dz / len;
    } else {
        sSeq.fwd[0] = 0.7071f;
        sSeq.fwd[1] = -0.7071f;
    }
    // RH Y-up: right = cross(fwd, up) = (-fwdZ, 0, fwdX)
    sSeq.right[0] = -sSeq.fwd[1];
    sSeq.right[1] = sSeq.fwd[0];

    EvalSequenceAt(m, 0.0f);
}

void BattleBdspSeq_NotifyHit(int defender)
{
    const SeqMoveData *m;
    int i;

    if (!sSeq.active || sSeq.moveId == 0 || sSeq.moveId >= BDSP_SEQ_MAX_MOVES) {
        return;
    }
    if (defender >= 0 && defender < SIM_BATTLE3D_MAX_BATTLERS) {
        sSeq.hitMask |= (1 << defender);
    }
    if (defender >= 0 && defender != sSeq.defender && sSeq.attacker != sSeq.defender) {
        // Multi-target spread hit: reveal this hit slot cleanly too
        sSeq.hitReceived = TRUE;
        return;
    }

    sSeq.hitReceived = TRUE;
    m = &sBank.moves[sSeq.moveId];

    // If still on an attacker-focused shot when the hit arrives, jump cleanly to the defender shot
    for (i = 0; i < m->numCamShots; i++) {
        if (m->camShots[i].pokeRef == 1) {
            if (sSeq.time < m->camShots[i].startT) {
                sSeq.time = m->camShots[i].startT;
            }
            break;
        }
    }
}

void BattleBdspSeq_NotifyFaint(int battler)
{
    (void)battler;
    if (sSeq.active) {
        BattleBdspSeq_Reset();
    }
}

void BattleBdspSeq_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame, float dt)
{
    const SeqMoveData *m;
    int b;

    (void)battleSys;

    if (frame != NULL) {
        frame->bgTintColor[0] = 0.0f;
        frame->bgTintColor[1] = 0.0f;
        frame->bgTintColor[2] = 0.0f;
        frame->bgTintAmount = 0.0f;
        frame->radialBlurAmount = 0.0f;
        memset(frame->shuriken, 0, sizeof(frame->shuriken));
        for (b = 0; b < SIM_BATTLE3D_MAX_BATTLERS; b++) {
            frame->battlers[b].seqHidden = 0;
            frame->battlers[b].seqOffset[0] = 0.0f;
            frame->battlers[b].seqOffset[1] = 0.0f;
            frame->battlers[b].seqOffset[2] = 0.0f;
            frame->battlers[b].seqAnimSpeed = -1.0f;
        }
    }
    sSeq.activeShurikenCount = 0;

    if (!sSeq.active || !SIM_Battle3D_ModelsEnabled()) {
        return;
    }

    // Stop cleanly if the command menu opens so selection never keeps stale move effects
    if (BattleHud_IsWindowVisible()) {
        BattleBdspSeq_Reset();
        return;
    }

    if (sSeq.moveId == 0 || sSeq.moveId >= BDSP_SEQ_MAX_MOVES || !sBank.moves[sSeq.moveId].loaded) {
        BattleBdspSeq_Reset();
        return;
    }

    if (sSeq.time >= sSeq.duration) {
        BattleBdspSeq_Reset();
        return;
    }

    m = &sBank.moves[sSeq.moveId];
    EvalSequenceAt(m, sSeq.time);

    if (frame != NULL) {
        float liveAtkPos[3] = { sSeq.atkPos[0], sSeq.atkPos[1], sSeq.atkPos[2] };
        float liveDefPos[3] = { sSeq.defPos[0], sSeq.defPos[1], sSeq.defPos[2] };

        frame->bgTintColor[0] = sSeq.bgTintColor[0];
        frame->bgTintColor[1] = sSeq.bgTintColor[1];
        frame->bgTintColor[2] = sSeq.bgTintColor[2];
        frame->bgTintAmount = sSeq.bgTintAmount;
        frame->radialBlurAmount = sSeq.radialBlurAmount;

        // Wave 10: Apply visCues, pokeMoves+pokeShakes, and pokeMotions to active non-fainted battlers.
        for (b = 0; b < SIM_BATTLE3D_MAX_BATTLERS; b++) {
            SIM_Battle3DBattler *dst = &frame->battlers[b];
            int slot = -1;
            if (!dst->visible || dst->animState == SIM_BATTLE3D_ANIM_FAINT) {
                continue;
            }
            if (b == sSeq.attacker) {
                slot = 0;
            } else if ((b == sSeq.defender && sSeq.defender != sSeq.attacker)
                       || (sSeq.isDoubles && ((sSeq.hitMask & (1 << b)) != 0))) {
                slot = 1;
            } else {
                dst->seqHidden = sSeq.visHiddenOther ? 1 : 0;
                continue;
            }

            dst->seqHidden = sSeq.visHidden[slot] ? 1 : 0;
            dst->seqOffset[0] = sSeq.pokeOffset[slot][0];
            dst->seqOffset[1] = sSeq.pokeOffset[slot][1];
            dst->seqOffset[2] = sSeq.pokeOffset[slot][2];
            dst->seqAnimSpeed = sSeq.seqAnimSpeed[slot];
            if (sSeq.seqMotionState[slot] >= 0) {
                dst->animState = sSeq.seqMotionState[slot];
                dst->animTime = fmaxf(0.0f, sSeq.time - sSeq.seqMotionStartT[slot]);
                dst->animNonce = dst->animNonce + 1000 + sSeq.seqMotionNonce[slot];
            }
        }

        if (sSeq.attacker >= 0 && sSeq.attacker < SIM_BATTLE3D_MAX_BATTLERS && frame->battlers[sSeq.attacker].visible) {
            liveAtkPos[0] = frame->battlers[sSeq.attacker].worldX + frame->battlers[sSeq.attacker].lungeOffset[0] + frame->battlers[sSeq.attacker].seqOffset[0];
            liveAtkPos[1] = frame->battlers[sSeq.attacker].worldY + frame->battlers[sSeq.attacker].lungeOffset[1] + frame->battlers[sSeq.attacker].seqOffset[1];
            liveAtkPos[2] = frame->battlers[sSeq.attacker].worldZ + frame->battlers[sSeq.attacker].lungeOffset[2] + frame->battlers[sSeq.attacker].seqOffset[2];
        }
        if (sSeq.defender >= 0 && sSeq.defender < SIM_BATTLE3D_MAX_BATTLERS && frame->battlers[sSeq.defender].visible) {
            liveDefPos[0] = frame->battlers[sSeq.defender].worldX + frame->battlers[sSeq.defender].lungeOffset[0] + frame->battlers[sSeq.defender].seqOffset[0];
            liveDefPos[1] = frame->battlers[sSeq.defender].worldY + frame->battlers[sSeq.defender].lungeOffset[1] + frame->battlers[sSeq.defender].seqOffset[1];
            liveDefPos[2] = frame->battlers[sSeq.defender].worldZ + frame->battlers[sSeq.defender].lungeOffset[2] + frame->battlers[sSeq.defender].seqOffset[2];
        }
        sSeq.activeShurikenCount = BattleBdspSeq_FillShuriken(
            (int)sSeq.moveId, sSeq.vfxTime, sSeq.attacker, sSeq.defender,
            liveAtkPos, liveDefPos, frame);
    }

    MaybeDumpSeq();

    float stepDt = (dt > 0.0f) ? dt : (1.0f / 60.0f);
    sSeq.time += stepDt;
    sSeq.vfxTime += stepDt;
    sSeq.frameIdx++;
    if (sSeq.time >= sSeq.duration) {
        BattleBdspSeq_Reset();
    }
}

BOOL BattleBdspSeq_IsActive(void)
{
    return sSeq.active;
}

BOOL BattleBdspSeq_HasActiveCamera(void)
{
    return (sSeq.active && sSeq.hasCam) ? TRUE : FALSE;
}

float BattleBdspSeq_GetCamEntryBlend(void)
{
    return (sSeq.active && sSeq.hasCam) ? sSeq.camEntryBlend : 1.0f;
}

float BattleBdspSeq_GetResetBlendDur(void)
{
    return sSeq.camResetBlendDur;
}

BOOL BattleBdspSeq_SampleHomePan(float outEyeOfs[3], float outTrgOfs[3], float *outFov)
{
    if (!sSeq.active || sSeq.hasCam || !sSeq.hasHomePan) {
        return FALSE;
    }
    if (outEyeOfs != NULL) {
        outEyeOfs[0] = sSeq.homePanEyeOfs[0];
        outEyeOfs[1] = sSeq.homePanEyeOfs[1];
        outEyeOfs[2] = sSeq.homePanEyeOfs[2];
    }
    if (outTrgOfs != NULL) {
        outTrgOfs[0] = sSeq.homePanTrgOfs[0];
        outTrgOfs[1] = sSeq.homePanTrgOfs[1];
        outTrgOfs[2] = sSeq.homePanTrgOfs[2];
    }
    if (outFov != NULL) {
        *outFov = sSeq.homePanFov;
    }
    return TRUE;
}

BOOL BattleBdspSeq_HasPokeMoveOverride(int battler)
{
    if (!sSeq.active || battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return FALSE;
    }
    if (battler == sSeq.attacker) {
        return sSeq.hasPokeMoveTrack[0];
    }
    if (battler == sSeq.defender && sSeq.defender != sSeq.attacker) {
        return sSeq.hasPokeMoveTrack[1];
    }
    return FALSE;
}

BOOL BattleBdspSeq_SampleCamera(float outEye[3], float outTarget[3], float *outFov, float outShake[3])
{
    if (!sSeq.active || !sSeq.hasCam) {
        return FALSE;
    }
    if (outEye != NULL) {
        outEye[0] = sSeq.camEye[0];
        outEye[1] = sSeq.camEye[1];
        outEye[2] = sSeq.camEye[2];
    }
    if (outTarget != NULL) {
        outTarget[0] = sSeq.camTrg[0];
        outTarget[1] = sSeq.camTrg[1];
        outTarget[2] = sSeq.camTrg[2];
    }
    if (outFov != NULL) {
        *outFov = sSeq.camFov;
    }
    if (outShake != NULL) {
        outShake[0] = sSeq.camShake[0];
        outShake[1] = sSeq.camShake[1];
        outShake[2] = sSeq.camShake[2];
    }
    return TRUE;
}

void BattleBdspSeq_SampleShake(float outShake[3])
{
    if (outShake == NULL) {
        return;
    }
    if (sSeq.active) {
        outShake[0] = sSeq.camShake[0];
        outShake[1] = sSeq.camShake[1];
        outShake[2] = sSeq.camShake[2];
    } else {
        outShake[0] = outShake[1] = outShake[2] = 0.0f;
    }
}

BOOL BattleBdspSeq_SampleShaderTint(int battler, float outColor[3], float *outAmount)
{
    int slot = -1;

    if (!sSeq.active || battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return FALSE;
    }
    if (battler == sSeq.defender) {
        slot = 1;
    } else if (battler == sSeq.attacker) {
        slot = 0;
    } else {
        return FALSE;
    }

    if (sSeq.shaderAmount[slot] <= 0.005f) {
        return FALSE;
    }
    if (outColor != NULL) {
        outColor[0] = sSeq.shaderColor[slot][0];
        outColor[1] = sSeq.shaderColor[slot][1];
        outColor[2] = sSeq.shaderColor[slot][2];
    }
    if (outAmount != NULL) {
        *outAmount = sSeq.shaderAmount[slot];
    }
    return TRUE;
}

int BattleBdspSeq_GetHudHideMask(void)
{
    return sSeq.active ? sSeq.hudHideMask : 0;
}

float BattleBdspSeq_GetDefenderCutTime(u16 moveId)
{
    const SeqMoveData *m;
    int i;

    if (!SIM_Battle3D_ModelsEnabled()) {
        return -1.0f;
    }
    EnsureSeqBankLoaded();
    if (!sBank.loaded || moveId == 0 || moveId >= BDSP_SEQ_MAX_MOVES || !sBank.moves[moveId].loaded) {
        return -1.0f;
    }
    m = &sBank.moves[moveId];
    for (i = 0; i < m->numCamShots; i++) {
        if (m->camShots[i].pokeRef == 1) {
            return m->camShots[i].startT;
        }
    }
    return -1.0f;
}

BOOL BattleBdspSeq_HasGaugeOverride(void)
{
    return (sSeq.active && sSeq.hasGaugeOverride) ? TRUE : FALSE;
}

BOOL BattleBdspSeq_HasBackdropOverride(void)
{
    const SeqMoveData *m;
    if (!sSeq.active || sSeq.moveId == 0 || sSeq.moveId >= BDSP_SEQ_MAX_MOVES) {
        return FALSE;
    }
    m = &sBank.moves[sSeq.moveId];
    return (m->numBgTints > 0 || m->numBlurs > 0 || m->numCamShots > 0 || m->numCamPans > 0) ? TRUE : FALSE;
}

int BattleBdspSeq_FillShuriken(int moveId, float elapsed, int atkBattler, int defBattler,
                               const float atkPos[3], const float defPos[3],
                               SIM_Battle3DFrame *frame)
{
    const SeqMoveData *m;
    float ax, ay, az, dx, dy, dz;
    float xzLen, len3;
    float fwdX, fwdZ, rightX, rightZ;
    float dirA2D[3];
    int i;
    int outCount = 0;

    if (frame == NULL) {
        return 0;
    }
    memset(frame->shuriken, 0, sizeof(frame->shuriken));

    if (!SIM_Battle3D_ModelsEnabled()) {
        return 0;
    }
    EnsureSeqBankLoaded();
    if (!sBank.loaded || moveId <= 0 || moveId >= BDSP_SEQ_MAX_MOVES) {
        return 0;
    }
    m = &sBank.moves[moveId];
    if (!m->loaded || m->numParticles <= 0) {
        return 0;
    }

    ax = (atkPos != NULL) ? atkPos[0] : 0.0f;
    ay = (atkPos != NULL) ? atkPos[1] : 0.0f;
    az = (atkPos != NULL) ? atkPos[2] : 0.0f;

    if (defPos != NULL) {
        dx = defPos[0] - ax;
        dy = defPos[1] - ay;
        dz = defPos[2] - az;
    } else {
        dx = 0.7071f;
        dy = 0.0f;
        dz = -0.7071f;
    }

    xzLen = sqrtf(dx * dx + dz * dz);
    if (xzLen > 0.05f) {
        fwdX = dx / xzLen;
        fwdZ = dz / xzLen;
    } else if (atkBattler >= 0 && atkBattler < SIM_BATTLE3D_MAX_BATTLERS && frame->battlers[atkBattler].visible) {
        fwdX = frame->battlers[atkBattler].isPlayer ? 0.7071f : -0.7071f;
        fwdZ = frame->battlers[atkBattler].isPlayer ? -0.7071f : 0.7071f;
    } else {
        fwdX = 0.7071f;
        fwdZ = -0.7071f;
    }
    // RH Y-up: right = cross(fwd, up) = (-fwdZ, 0, fwdX)
    rightX = -fwdZ;
    rightZ = fwdX;

    len3 = sqrtf(dx * dx + dy * dy + dz * dz);
    if (len3 > 0.05f) {
        dirA2D[0] = dx / len3;
        dirA2D[1] = dy / len3;
        dirA2D[2] = dz / len3;
    } else {
        dirA2D[0] = fwdX;
        dirA2D[1] = 0.0f;
        dirA2D[2] = fwdZ;
    }

    for (i = 0; i < m->numParticles && outCount < SIM_BATTLE3D_MAX_SHURIKEN; i++) {
        const SeqParticle *p = &m->particles[i];
        float dur;
        float u;
        float lp[3];
        int attachBattler;
        float basisFwdX, basisFwdZ, basisRightX, basisRightZ;
        float wx, wy, wz;
        float dirX, dirY, dirZ;
        struct SIM_Battle3DShuriken *slot;

        if (p->prefab[0] == '\0') {
            continue;
        }
        if (elapsed < p->t0 - 0.001f || elapsed > p->t1) {
            continue;
        }

        dur = fmaxf(p->t1 - p->t0, 0.05f);
        u = Clampf((elapsed - p->t0) / dur, 0.0f, 1.0f);
        float baseX = 0.0f, baseY = 0.0f, baseZ = 0.0f;
        float startP[3], endP[3];

        if (p->trg == 0) {
            attachBattler = (atkBattler >= 0 && atkBattler < SIM_BATTLE3D_MAX_BATTLERS) ? atkBattler : -1;
            basisFwdX = fwdX;
            basisFwdZ = fwdZ;
            basisRightX = rightX;
            basisRightZ = rightZ;
            dirX = dirA2D[0];
            dirY = dirA2D[1];
            dirZ = dirA2D[2];
            if (attachBattler < 0) {
                baseX = ax;
                baseY = ay;
                baseZ = az;
            }
        } else if (p->trg == 1) {
            attachBattler = (defBattler >= 0 && defBattler < SIM_BATTLE3D_MAX_BATTLERS) ? defBattler : -1;
            basisFwdX = -fwdX;
            basisFwdZ = -fwdZ;
            basisRightX = -rightX;
            basisRightZ = -rightZ;
            dirX = -dirA2D[0];
            dirY = -dirA2D[1];
            dirZ = -dirA2D[2];
            if (attachBattler < 0 && defPos != NULL) {
                baseX = defPos[0];
                baseY = defPos[1];
                baseZ = defPos[2];
            }
        } else {
            attachBattler = -1;
            basisFwdX = fwdX;
            basisFwdZ = fwdZ;
            basisRightX = rightX;
            basisRightZ = rightZ;
            dirX = dirA2D[0];
            dirY = dirA2D[1];
            dirZ = dirA2D[2];
            baseX = (defPos != NULL) ? (0.5f * (ax + defPos[0])) : ax;
            baseY = 0.0f;
            baseZ = (defPos != NULL) ? (0.5f * (az + defPos[2])) : az;
        }

        startP[0] = baseX + p->p0[0] * basisRightX + p->p0[2] * basisFwdX;
        startP[1] = baseY + p->p0[1];
        startP[2] = baseZ + p->p0[0] * basisRightZ + p->p0[2] * basisFwdZ;
        endP[0] = baseX + p->p1[0] * basisRightX + p->p1[2] * basisFwdX;
        endP[1] = baseY + p->p1[1];
        endP[2] = baseZ + p->p1[0] * basisRightZ + p->p1[2] * basisFwdZ;

        wx = startP[0] + (endP[0] - startP[0]) * u;
        wy = startP[1] + (endP[1] - startP[1]) * u;
        wz = startP[2] + (endP[2] - startP[2]) * u;
        (void)lp;

        slot = &frame->shuriken[outCount++];
        slot->active = 1;
        snprintf(slot->prefab, sizeof(slot->prefab), "%s", p->prefab);
        slot->elapsed = fmaxf(0.0f, elapsed - p->t0);
        slot->duration = dur;
        slot->worldPos[0] = wx;
        slot->worldPos[1] = wy;
        slot->worldPos[2] = wz;
        slot->startPos[0] = startP[0];
        slot->startPos[1] = startP[1];
        slot->startPos[2] = startP[2];
        slot->endPos[0] = endP[0];
        slot->endPos[1] = endP[1];
        slot->endPos[2] = endP[2];
        slot->dir[0] = dirX;
        slot->dir[1] = dirY;
        slot->dir[2] = dirZ;
        slot->scale = Clampf(p->sc, 0.2f, 4.0f);
        slot->attachBattler = attachBattler;
        slot->attachNode = p->node;
    }

    return outCount;
}

BOOL BattleBdspSeq_MoveHasParticles(u16 moveId)
{
    if (!SIM_Battle3D_ModelsEnabled() || moveId == 0 || moveId >= BDSP_SEQ_MAX_MOVES) {
        return FALSE;
    }
    EnsureSeqBankLoaded();
    if (!sBank.loaded || !sBank.moves[moveId].loaded) {
        return FALSE;
    }
    return (sBank.moves[moveId].numParticles > 0) ? TRUE : FALSE;
}

BOOL BattleBdspSeq_HasActiveShuriken(void)
{
    return (sSeq.active && sSeq.activeShurikenCount > 0) ? TRUE : FALSE;
}

BOOL BattleBdspSeq_CurrentMoveHasParticles(void)
{
    if (!sSeq.active || sSeq.moveId == 0 || sSeq.moveId >= BDSP_SEQ_MAX_MOVES) {
        return FALSE;
    }
    return (sBank.loaded && sBank.moves[sSeq.moveId].loaded && sBank.moves[sSeq.moveId].numParticles > 0)
        ? TRUE
        : FALSE;
}
