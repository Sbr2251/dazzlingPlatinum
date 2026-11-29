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
#define BDSP_SEQ_MAX_SHAKES     12
#define BDSP_SEQ_MAX_BG_TINTS   10
#define BDSP_SEQ_MAX_BLURS      8
#define BDSP_SEQ_MAX_SHADERS    10
#define BDSP_SEQ_MAX_GAUGES     8
#define BDSP_SEQ_MAX_PARTICLES  16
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
} SeqCamShot;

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

typedef struct SeqMoveData {
    BOOL loaded;
    float duration;
    int numCamShots;
    SeqCamShot camShots[BDSP_SEQ_MAX_CAM_SHOTS];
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
    float camShake[3];
    float bgTintColor[3];
    float bgTintAmount;
    float radialBlurAmount;
    float shaderColor[2][3]; // [0]=attacker, [1]=defender
    float shaderAmount[2];
    int hudHideMask;
    int activeShurikenCount;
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
        } else {
            if (!JSkip(c)) return FALSE;
        }
        if (JConsume(c, ',')) continue;
        return JConsume(c, '}');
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

static void ProjectShotToWorld(const SeqCamShot *shot, float outEye[3], float outTrg[3], float *outFov)
{
    float ax, ay, az;
    float fx, fz;
    float rx = sSeq.right[0];
    float rz = sSeq.right[1];
    float hScale = 1.0f;
    float dScale, yScale;
    float ex, ey, ez, tx, ty, tz;
    float r;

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

    // Model-height framing adjustment (matching BDSP CameraMoveRelativePoke isScale)
    // so tall models (Snorlax, Steelix, Infernape crown) never clip the top viewport edge.
    dScale = Clampf(1.0f + (hScale - 1.0f) * 0.72f, 0.95f, 1.42f);
    yScale = Clampf(0.55f + 0.45f * hScale, 0.90f, 1.38f);

    ex = ax + (shot->relEye[0] * dScale) * rx + (shot->relEye[2] * dScale) * fx;
    ey = ay + shot->relEye[1] * yScale;
    ez = az + (shot->relEye[0] * dScale) * rz + (shot->relEye[2] * dScale) * fz;

    tx = ax + shot->relTrg[0] * rx + shot->relTrg[2] * fx;
    ty = ay + shot->relTrg[1] * yScale;
    tz = az + shot->relTrg[0] * rz + shot->relTrg[2] * fz;

    // Enforce safe arena clearance: r <= 8.8m, y >= 0.45m
    r = sqrtf(ex * ex + ez * ez);
    if (r > BDSP_SEQ_MAX_ARENA_R && r > 0.001f) {
        float sc = BDSP_SEQ_MAX_ARENA_R / r;
        ex *= sc;
        ez *= sc;
    }
    if (ey < BDSP_SEQ_MIN_EYE_Y) {
        ey = BDSP_SEQ_MIN_EYE_Y;
    }
    if (ty < 0.25f) {
        ty = 0.25f;
    }

    // Prevent degenerate eye == target
    if (sqrtf((ex - tx) * (ex - tx) + (ey - ty) * (ey - ty) + (ez - tz) * (ez - tz)) < 0.5f) {
        ex += fx * 2.0f;
        ez += fz * 2.0f;
        ey = fmaxf(ey, 1.25f);
    }

    outEye[0] = ex;
    outEye[1] = ey;
    outEye[2] = ez;
    outTrg[0] = tx;
    outTrg[1] = ty;
    outTrg[2] = tz;
    *outFov = Clampf(shot->fov > 1.0f ? shot->fov : 36.0f, BDSP_SEQ_MIN_FOV, BDSP_SEQ_MAX_FOV);
}

static void EvalSequenceAt(const SeqMoveData *m, float t)
{
    int i;
    int activeShot = -1;

    sSeq.hasCam = FALSE;
    sSeq.camShake[0] = sSeq.camShake[1] = sSeq.camShake[2] = 0.0f;
    sSeq.bgTintColor[0] = sSeq.bgTintColor[1] = sSeq.bgTintColor[2] = 0.0f;
    sSeq.bgTintAmount = 0.0f;
    sSeq.radialBlurAmount = 0.0f;
    for (i = 0; i < 2; i++) {
        sSeq.shaderColor[i][0] = sSeq.shaderColor[i][1] = sSeq.shaderColor[i][2] = 0.0f;
        sSeq.shaderAmount[i] = 0.0f;
    }
    sSeq.hudHideMask = 0;

    // 1. Camera shots
    for (i = 0; i < m->numCamShots; i++) {
        if (m->camShots[i].startT <= t + 0.001f) {
            activeShot = i;
        }
    }
    if (activeShot >= 0) {
        const SeqCamShot *cur = &m->camShots[activeShot];
        BOOL isReset = (cur->pokeRef == -1 && cur->fov <= 1.0f) ? TRUE : FALSE;
        if (!isReset) {
            float e1[3], t1[3], f1;
            ProjectShotToWorld(cur, e1, t1, &f1);
            if (activeShot > 0 && cur->endT > cur->startT + 0.01f
                && m->camShots[activeShot - 1].pokeRef == cur->pokeRef
                && !(m->camShots[activeShot - 1].pokeRef == -1 && m->camShots[activeShot - 1].fov <= 1.0f)) {
                float e0[3], t0[3], f0;
                float u = Smoothstep01((t - cur->startT) / (cur->endT - cur->startT));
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
            }
            sSeq.hasCam = TRUE;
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
        int slot = (sc->target == 0) ? 0 : 1;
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
            "move=%u t=%.3f/%.3f cam=%d eye=(%.2f,%.2f,%.2f) fov=%.1f shk=(%.3f,%.3f) bg=(%.2f,%.2f,%.2f;%.2f) blur=%.2f shd1=%.2f hudMask=0x%x shuriken=%d\n",
            (unsigned)sSeq.moveId, sSeq.time, sSeq.duration, sSeq.hasCam ? 1 : 0,
            sSeq.camEye[0], sSeq.camEye[1], sSeq.camEye[2], sSeq.camFov,
            sSeq.camShake[0], sSeq.camShake[1],
            sSeq.bgTintColor[0], sSeq.bgTintColor[1], sSeq.bgTintColor[2], sSeq.bgTintAmount,
            sSeq.radialBlurAmount, sSeq.shaderAmount[1], sSeq.hudHideMask, sSeq.activeShurikenCount);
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
        sSeq.hasCam = FALSE;
        sSeq.hudHideMask = 0;
        sSeq.active = FALSE;
    }
}

void BattleBdspSeq_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame, float dt)
{
    const SeqMoveData *m;

    (void)battleSys;

    if (frame != NULL) {
        frame->bgTintColor[0] = 0.0f;
        frame->bgTintColor[1] = 0.0f;
        frame->bgTintColor[2] = 0.0f;
        frame->bgTintAmount = 0.0f;
        frame->radialBlurAmount = 0.0f;
        memset(frame->shuriken, 0, sizeof(frame->shuriken));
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

        if (sSeq.attacker >= 0 && sSeq.attacker < SIM_BATTLE3D_MAX_BATTLERS && frame->battlers[sSeq.attacker].visible) {
            liveAtkPos[0] = frame->battlers[sSeq.attacker].worldX + frame->battlers[sSeq.attacker].lungeOffset[0];
            liveAtkPos[1] = frame->battlers[sSeq.attacker].worldY + frame->battlers[sSeq.attacker].lungeOffset[1];
            liveAtkPos[2] = frame->battlers[sSeq.attacker].worldZ + frame->battlers[sSeq.attacker].lungeOffset[2];
        }
        if (sSeq.defender >= 0 && sSeq.defender < SIM_BATTLE3D_MAX_BATTLERS && frame->battlers[sSeq.defender].visible) {
            liveDefPos[0] = frame->battlers[sSeq.defender].worldX + frame->battlers[sSeq.defender].lungeOffset[0];
            liveDefPos[1] = frame->battlers[sSeq.defender].worldY + frame->battlers[sSeq.defender].lungeOffset[1];
            liveDefPos[2] = frame->battlers[sSeq.defender].worldZ + frame->battlers[sSeq.defender].lungeOffset[2];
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
    return (m->numBgTints > 0 || m->numBlurs > 0 || m->numCamShots > 0) ? TRUE : FALSE;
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
        lp[0] = p->p0[0] + (p->p1[0] - p->p0[0]) * u;
        lp[1] = p->p0[1] + (p->p1[1] - p->p0[1]) * u;
        lp[2] = p->p0[2] + (p->p1[2] - p->p0[2]) * u;

        if (p->trg == 0) {
            attachBattler = (atkBattler >= 0 && atkBattler < SIM_BATTLE3D_MAX_BATTLERS) ? atkBattler : -1;
            basisFwdX = fwdX;
            basisFwdZ = fwdZ;
            basisRightX = rightX;
            basisRightZ = rightZ;
            dirX = dirA2D[0];
            dirY = dirA2D[1];
            dirZ = dirA2D[2];
            wx = lp[0] * basisRightX + lp[2] * basisFwdX;
            wy = lp[1];
            wz = lp[0] * basisRightZ + lp[2] * basisFwdZ;
            if (attachBattler < 0) {
                wx += ax;
                wy += ay;
                wz += az;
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
            wx = lp[0] * basisRightX + lp[2] * basisFwdX;
            wy = lp[1];
            wz = lp[0] * basisRightZ + lp[2] * basisFwdZ;
            if (attachBattler < 0 && defPos != NULL) {
                wx += defPos[0];
                wy += defPos[1];
                wz += defPos[2];
            }
        } else {
            float midX = (defPos != NULL) ? (0.5f * (ax + defPos[0])) : ax;
            float midZ = (defPos != NULL) ? (0.5f * (az + defPos[2])) : az;
            attachBattler = -1;
            basisFwdX = fwdX;
            basisFwdZ = fwdZ;
            basisRightX = rightX;
            basisRightZ = rightZ;
            dirX = dirA2D[0];
            dirY = dirA2D[1];
            dirZ = dirA2D[2];
            wx = midX + lp[0] * basisRightX + lp[2] * basisFwdX;
            wy = lp[1];
            wz = midZ + lp[0] * basisRightZ + lp[2] * basisFwdZ;
        }

        slot = &frame->shuriken[outCount++];
        slot->active = 1;
        snprintf(slot->prefab, sizeof(slot->prefab), "%s", p->prefab);
        slot->elapsed = fmaxf(0.0f, elapsed - p->t0);
        slot->duration = dur;
        slot->worldPos[0] = wx;
        slot->worldPos[1] = wy;
        slot->worldPos[2] = wz;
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
