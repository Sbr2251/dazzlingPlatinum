// Read-only Gen 5 battle diagnostics for the lockstep protocol: {"cmd":"inspect","what":"gen5"}.
// Used by the Gen 5 battle suite (tools/dazzling/test/gen5_suite.py) for its layout, occlusion,
// move-animation and species checks. Nothing here changes game state.
//
// Every rect is [x, y, w, h] in the wide battle 2D canvas (342 x 192, origin top-left), the space
// the pixel HUD, the HD HUD and the touch hit tests use; the Gen 5 3D view and the legacy 3D layer
// fill that canvas, so their NDC map onto it directly.
#include "port/headless_inspect_gen5.h"

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#ifdef SDK_PORT
#include <nitro.h>
#include <nnsys.h>

#include "constants/battle.h"
#include "constants/narc.h"

#include "battle/battle_gen5_cam.h"
#include "battle/battle_hud.h"
#include "battle/battle_system.h"
#include "battle/battle_textbox.h"
#include "battle/healthbox.h"
#include "battle/party_gauge.h"
#include "battle_anim/battle_anim_system.h"
#include "port/headless_game.h"
#include "port/sim_battle3d.h"
#include "port/sim_hud_hd.h"
#include "struct_defs/battler_data.h"

#include "particle_system.h"
#include "sprite.h"
#include "text.h"

#define CANVAS_W 342.0f
#define CANVAS_H 192.0f
#define MAX_DEBUG_EMITTERS 48

// The stage's battle pads (gen5-assets stages/*.glb: the mat discs, radius 5.48 at y 0.21,
// centred at z 5.45 for the player and z -12.72 for the foe). Doubles use the same pads.
#define PAD_RADIUS 5.479f
#define PAD_Y 0.212f
static const float kPadCentre[2][3] = { { 0.0f, PAD_Y, 5.449f }, { 0.0f, PAD_Y, -12.718f } };

typedef struct Gen5Out {
    char *buf;
    size_t cap;
    size_t len;
} Gen5Out;

typedef struct Rect {
    BOOL valid;
    float x0, y0, x1, y1;
} Rect;

static void Put(Gen5Out *out, const char *fmt, ...)
{
    va_list args;
    int n;
    if (out->cap == 0 || out->len >= out->cap - 1) {
        return;
    }
    va_start(args, fmt);
    n = vsnprintf(out->buf + out->len, out->cap - out->len, fmt, args);
    va_end(args);
    if (n > 0) {
        size_t room = out->cap - out->len;
        out->len += (size_t)n < room ? (size_t)n : room - 1;
    }
}

static const char *Bool(BOOL b)
{
    return b ? "true" : "false";
}

static void PutRect(Gen5Out *out, const char *key, Rect r)
{
    if (!r.valid) {
        Put(out, "\"%s\":null", key);
        return;
    }
    Put(out, "\"%s\":[%.1f,%.1f,%.1f,%.1f]", key, r.x0, r.y0, r.x1 - r.x0, r.y1 - r.y0);
}

static void Grow(Rect *r, float x0, float y0, float x1, float y1)
{
    if (!r->valid) {
        r->valid = TRUE;
        r->x0 = x0;
        r->y0 = y0;
        r->x1 = x1;
        r->y1 = y1;
        return;
    }
    r->x0 = x0 < r->x0 ? x0 : r->x0;
    r->y0 = y0 < r->y0 ? y0 : r->y0;
    r->x1 = x1 > r->x1 ? x1 : r->x1;
    r->y1 = y1 > r->y1 ? y1 : r->y1;
}

static float NdcToCanvasX(float x)
{
    return (x + 1.0f) * 0.5f * CANVAS_W;
}

static float NdcToCanvasY(float y)
{
    return (1.0f - y) * 0.5f * CANVAS_H;
}

static Rect NdcRect(const float r[4])
{
    Rect out = { FALSE, 0, 0, 0, 0 };
    if (r[0] > r[2] || r[1] > r[3]) {
        return out;
    }
    out.valid = TRUE;
    out.x0 = NdcToCanvasX(r[0]);
    out.x1 = NdcToCanvasX(r[2]);
    out.y0 = NdcToCanvasY(r[3]);
    out.y1 = NdcToCanvasY(r[1]);
    return out;
}

static BOOL Project(const float *m, const float p[3], float *cx, float *cy)
{
    float x = m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12];
    float y = m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13];
    float w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
    if (w <= 1e-4f) {
        return FALSE;
    }
    *cx = NdcToCanvasX(x / w);
    *cy = NdcToCanvasY(y / w);
    return TRUE;
}

// The ground disc of a pad, projected with the last Gen 5 render's view-projection
static Rect PadRect(const float *viewProj, int side)
{
    Rect r = { FALSE, 0, 0, 0, 0 };
    int i;
    for (i = 0; i < 24; i++) {
        float a = (float)i * (6.2831853f / 24.0f);
        float p[3] = { kPadCentre[side][0] + PAD_RADIUS * cosf(a), kPadCentre[side][1], kPadCentre[side][2] + PAD_RADIUS * sinf(a) };
        float x, y;
        if (Project(viewProj, p, &x, &y)) {
            Grow(&r, x, y, x, y);
        }
    }
    return r;
}

static const u8 kOamDims[3][4][2] = {
    { { 8, 8 }, { 16, 16 }, { 32, 32 }, { 64, 64 } }, // square
    { { 16, 8 }, { 32, 8 }, { 32, 16 }, { 64, 32 } }, // horizontal
    { { 8, 16 }, { 8, 32 }, { 16, 32 }, { 32, 64 } }, // vertical
};

// The screen rect of a cell sprite's current cell (its OAMs around the sprite position), in the
// sprite's surface pixels. Multi-cell sprites report their position only.
static Rect SpriteRect(const Sprite *sprite)
{
    Rect r = { FALSE, 0, 0, 0, 0 };
    const NNSG2dCellData *cell = NULL;
    float px, py, sx = 1.0f, sy = 1.0f;
    int i;

    if (sprite == NULL) {
        return r;
    }
    px = (float)sprite->position.x / FX32_ONE;
    py = (float)sprite->position.y / FX32_ONE;
    if (sprite->affineOverwriteMode != NNS_G2D_RND_AFFINE_OVERWRITE_NONE) {
        sx = (float)sprite->affineScale.x / FX32_ONE;
        sy = (float)sprite->affineScale.y / FX32_ONE;
    }
    if (sprite->type == CELL_ANIM_TYPE_CELL || sprite->type == CELL_ANIM_TYPE_VRAM_CELL) {
        const CellAnimationData *anim = (const CellAnimationData *)sprite->animData;
        cell = anim->anim.pCurrentCell;
    }
    if (cell == NULL || cell->pOamAttrArray == NULL) {
        Grow(&r, px, py, px, py);
        return r;
    }
    for (i = 0; i < cell->numOAMAttrs; i++) {
        const NNSG2dCellOAMAttrData *oam = &cell->pOamAttrArray[i];
        int shape = (oam->attr0 >> 14) & 3;
        int size = (oam->attr1 >> 14) & 3;
        int ox = oam->attr1 & 0x1FF;
        int oy = oam->attr0 & 0xFF;
        float w, h;

        if (shape > 2) {
            continue;
        }
        if (ox >= 256) {
            ox -= 512;
        }
        if (oy >= 128) {
            oy -= 256;
        }
        w = kOamDims[shape][size][0];
        h = kOamDims[shape][size][1];
        Grow(&r, px + sx * ox, py + sy * oy, px + sx * (ox + w), py + sy * (oy + h));
    }
    return r;
}

// Like SpriteRect, but only the opaque pixels (non-zero palette index) of the OAMs, read back
// from main OBJ VRAM (1D character mapping). Falls back to SpriteRect when the cell or its
// characters cannot be read.
#define MAX_PARTS 40

static Rect SpriteOpaqueRectParts(const Sprite *sprite, Rect *parts, int *numParts);

static Rect SpriteOpaqueRect(const Sprite *sprite)
{
    return SpriteOpaqueRectParts(sprite, NULL, NULL);
}

// parts (optional): one opaque rect per OAM, so overlaps can skip the transparent corners
static Rect SpriteOpaqueRectParts(const Sprite *sprite, Rect *parts, int *numParts)
{
    Rect r = { FALSE, 0, 0, 0, 0 };
    const NNSG2dCellData *cell = NULL;
    const u8 *vram = (const u8 *)HW_OBJ_VRAM;
    u32 mode, base, shift;
    float px, py;
    int i;

    if (numParts != NULL) {
        *numParts = 0;
    }
    if (sprite == NULL || !(sprite->type == CELL_ANIM_TYPE_CELL || sprite->type == CELL_ANIM_TYPE_VRAM_CELL)
        || sprite->affineOverwriteMode != NNS_G2D_RND_AFFINE_OVERWRITE_NONE) {
        return SpriteRect(sprite);
    }
    cell = ((const CellAnimationData *)sprite->animData)->anim.pCurrentCell;
    mode = (u32)GX_GetOBJVRamModeChar();
    if (cell == NULL || cell->pOamAttrArray == NULL || !(mode & REG_GX_DISPCNT_OBJMAP_CH_MASK)) {
        return SpriteRect(sprite);
    }
    shift = 5 + ((mode & REG_GX_DISPCNT_EXOBJ_CH_MASK) >> REG_GX_DISPCNT_EXOBJ_SHIFT);
    base = NNS_G2dGetImageLocation(&sprite->imageProxy, NNS_G2D_VRAM_TYPE_2DMAIN);
    if (base == NNS_G2D_VRAM_ADDR_NONE) {
        return SpriteRect(sprite);
    }
    px = (float)sprite->position.x / FX32_ONE;
    py = (float)sprite->position.y / FX32_ONE;
    for (i = 0; i < cell->numOAMAttrs; i++) {
        const NNSG2dCellOAMAttrData *oam = &cell->pOamAttrArray[i];
        int shape = (oam->attr0 >> 14) & 3;
        int size = (oam->attr1 >> 14) & 3;
        int ox = oam->attr1 & 0x1FF;
        int oy = oam->attr0 & 0xFF;
        BOOL is8bpp = (oam->attr0 >> 13) & 1;
        BOOL hflip = (oam->attr1 >> 12) & 1;
        BOOL vflip = (oam->attr1 >> 13) & 1;
        int w, h, tx, ty, x, y;
        signed char tb[8][8][4];
        u32 chr, tileBytes = is8bpp ? 64 : 32;

        if (shape > 2 || ((oam->attr0 >> 8) & 1)) {
            continue;
        }
        if (ox >= 256) {
            ox -= 512;
        }
        if (oy >= 128) {
            oy -= 256;
        }
        w = kOamDims[shape][size][0];
        h = kOamDims[shape][size][1];
        chr = base + ((u32)(oam->attr2 & 0x3FF) << shift);
        if (chr + (u32)(w / 8) * (u32)(h / 8) * tileBytes > HW_OBJ_VRAM_SIZE) {
            continue;
        }
        // per screen tile: the opaque pixel bounds inside it (-1 = transparent tile)
        memset(tb, -1, sizeof(tb));
        for (ty = 0; ty < h / 8; ty++) {
            for (tx = 0; tx < w / 8; tx++) {
                const u8 *tile = vram + chr + (u32)(ty * (w / 8) + tx) * tileBytes;
                for (y = 0; y < 8; y++) {
                    for (x = 0; x < 8; x++) {
                        int v = is8bpp ? tile[y * 8 + x] : ((tile[y * 4 + x / 2] >> ((x & 1) * 4)) & 0xF);
                        int sx, sy;
                        signed char *t;
                        if (v == 0) {
                            continue;
                        }
                        sx = tx * 8 + x;
                        sy = ty * 8 + y;
                        if (hflip) {
                            sx = w - 1 - sx;
                        }
                        if (vflip) {
                            sy = h - 1 - sy;
                        }
                        t = tb[sy / 8][sx / 8];
                        if (t[0] < 0) {
                            t[0] = t[2] = (signed char)sx;
                            t[1] = t[3] = (signed char)sy;
                        } else {
                            t[0] = sx < t[0] ? (signed char)sx : t[0];
                            t[1] = sy < t[1] ? (signed char)sy : t[1];
                            t[2] = sx > t[2] ? (signed char)sx : t[2];
                            t[3] = sy > t[3] ? (signed char)sy : t[3];
                        }
                    }
                }
            }
        }
        // one part per run of opaque tiles in a tile row
        for (ty = 0; ty < h / 8; ty++) {
            for (tx = 0; tx < w / 8;) {
                int ax0 = 999, ay0 = 999, ax1 = -1, ay1 = -1;
                if (tb[ty][tx][0] < 0) {
                    tx++;
                    continue;
                }
                while (tx < w / 8 && tb[ty][tx][0] >= 0) {
                    signed char *t = tb[ty][tx];
                    ax0 = t[0] < ax0 ? t[0] : ax0;
                    ay0 = t[1] < ay0 ? t[1] : ay0;
                    ax1 = t[2] > ax1 ? t[2] : ax1;
                    ay1 = t[3] > ay1 ? t[3] : ay1;
                    tx++;
                }
                Grow(&r, px + ox + ax0, py + oy + ay0, px + ox + ax1 + 1, py + oy + ay1 + 1);
                if (parts != NULL && numParts != NULL && *numParts < MAX_PARTS) {
                    Rect p = { TRUE, px + ox + ax0, py + oy + ay0, px + ox + ax1 + 1, py + oy + ay1 + 1 };
                    parts[(*numParts)++] = p;
                }
            }
        }
    }
    return r.valid ? r : SpriteRect(sprite);
}

static BOOL ManagedDrawn(const ManagedSprite *ms)
{
    return ms != NULL && ms->sprite != NULL && ms->sprite->draw;
}

static const char *PhaseName(int phase)
{
    static const char *names[] = { "idle", "trainer_appear", "wild_appear", "intro", "move", "faint" };
    return (phase >= 0 && phase < (int)NELEMS(names)) ? names[phase] : "?";
}

static void PutHdRect(Gen5Out *out, const SIM_HudHD_Rect *r)
{
    Put(out, "[%.1f,%.1f,%.1f,%.1f]", r->x, r->y, r->w, r->h);
}

static void WriteHud(Gen5Out *out, BattleSystem *battleSys, int maxBattlers)
{
    int i, fade, fadeMax, rowTop, rowBottom, tx, ty, tw, th, menu, sx, sy, sw, sh;
    BOOL message, menuRect, win;
    SIM_HudHD_Frame hd;
    unsigned long long hdFrame = 0;

    Put(out, "\"hud\":{\"healthboxes\":[");
    for (i = 0; i < maxBattlers; i++) {
        HealthBox *hb = BattleSystem_GetHealthBox(battleSys, i);
        Rect r = { FALSE, 0, 0, 0, 0 };
        Rect parts[MAX_PARTS];
        int numParts = 0, k;
        BOOL vis = FALSE;
        if (hb != NULL && hb->mainSprite != NULL) {
            vis = ManagedDrawn(hb->mainSprite);
            r = SpriteOpaqueRectParts(hb->mainSprite->sprite, parts, &numParts);
        }
        Put(out, "%s{\"b\":%d,\"visible\":%s,", i ? "," : "", i, Bool(vis));
        PutRect(out, "rect", r);
        Put(out, ",\"parts\":[");
        for (k = 0; k < numParts; k++) {
            Put(out, "%s[%.1f,%.1f,%.1f,%.1f]", k ? "," : "", parts[k].x0, parts[k].y0, parts[k].x1 - parts[k].x0, parts[k].y1 - parts[k].y0);
        }
        Put(out, "]");
        /* What the box claims, beside where it sits: a gauge that skipped its
           animation still has to agree with the rules state. */
        if (hb != NULL) {
            Put(out, ",\"type\":%d,\"hp\":%d,\"max_hp\":%d,\"damage\":%d,\"hp_temp\":%d,"
                     "\"exp\":%d,\"max_exp\":%d,\"exp_reward\":%d,\"exp_temp\":%d,\"level\":%d,"
                     "\"gender\":%d,\"status\":%d,\"caught\":%d,\"slot\":%d,\"safari_balls\":%d,"
                     "\"number_mode\":%s,\"task\":%s,\"state\":%d,\"command\":%d",
                hb->type, hb->curHP, hb->maxHP, hb->damage, hb->hpTemp,
                hb->curExp, hb->maxExp, hb->expReward, hb->expTemp, hb->level,
                hb->gender, hb->status, hb->caughtSpecies, hb->selectedPartySlot, hb->numSafariBalls,
                Bool(hb->numberMode), Bool(hb->task_10 != NULL), hb->state, hb->command);
        }
        Put(out, "}");
    }
    Put(out, "],");

    BattleTextbox_GetStripDebug(&fade, &fadeMax, &message, &menuRect, &rowTop, &rowBottom);
    // The strip's drawn body (layout A: SCENE only, y 147..188)
    BattleTextbox_GetStripRect(&sx, &sy, &sw, &sh);
    Put(out, "\"strip\":{\"gen5\":%s,\"visible\":%s,\"alpha\":%.2f,\"message\":%s,\"opaque\":%s,\"rect\":[%d,%d,%d,%d]},",
        Bool(BattleTextbox_IsGen5Strip()), Bool(fade > 0), fadeMax > 0 ? (float)fade / fadeMax : 0.0f, Bool(message), Bool(menuRect),
        sx, sy, sw, sh);

    // The pixel menu window is tile-aligned and may run 2 px past the 342 px canvas: clip it
    win = BattleHud_GetWindowDebug(&tx, &ty, &tw, &th, &menu);
    {
        int mx = tx * 8, mw = tw * 8;
        if (mx + mw > (int)CANVAS_W) {
            mw = (int)CANVAS_W - mx;
        }
        Put(out, "\"menu\":{\"visible\":%s,\"menu\":%d,\"rect\":[%d,%d,%d,%d]},", Bool(win), menu, mx, ty * 8, mw, th * 8);
    }
    // The compact corner HUD's key hints above the strip (BALL X, HP START; BACK B, MEGA L)
    {
        int hx, hy, hw, hh;
        BOOL hints = BattleHud_GetHintDebug(&hx, &hy, &hw, &hh);
        Put(out, "\"hints\":{\"visible\":%s,\"rect\":[%d,%d,%d,%d]},", Bool(hints), hx, hy, hw, hh);
    }

    Put(out, "\"trays\":[");
    for (i = 0; i < PARTY_GAUGE_COUNT; i++) {
        PartyGauge *gauge = BattleSystem_GetPartyGauge(battleSys, i);
        Rect r = { FALSE, 0, 0, 0, 0 };
        int k;
        if (gauge != NULL) {
            if (ManagedDrawn(gauge->arrow.managedSprite)) {
                Rect a = SpriteOpaqueRect(gauge->arrow.managedSprite->sprite);
                if (a.valid) {
                    Grow(&r, a.x0, a.y0, a.x1, a.y1);
                }
            }
            for (k = 0; k < MAX_PARTY_SIZE; k++) {
                if (ManagedDrawn(gauge->pokeballs[k].managedSprite)) {
                    Rect b = SpriteOpaqueRect(gauge->pokeballs[k].managedSprite->sprite);
                    if (b.valid) {
                        Grow(&r, b.x0, b.y0, b.x1, b.y1);
                    }
                }
            }
        }
        Put(out, "%s{\"side\":%d,\"visible\":%s,", i ? "," : "", i, Bool(r.valid));
        PutRect(out, "rect", r);
        Put(out, "}");
    }
    Put(out, "],");

    Put(out, "\"hd\":");
    if (!BattleHud_IsHdMode() || !GameHudHD_GetLastFrame(&hd, &hdFrame) || !hd.active) {
        Put(out, "{\"active\":false}");
    } else {
        Put(out, "{\"active\":true,\"frame\":%llu,\"buttons\":[", hdFrame);
        {
            int n = 0;
            for (i = 0; i < hd.numButtons && i < SIM_HUDHD_MAX_BUTTONS; i++) {
                if (!hd.buttons[i].visible) {
                    continue;
                }
                Put(out, "%s{\"style\":%d,\"selected\":%s,\"rect\":", n++ ? "," : "", hd.buttons[i].style, Bool(hd.buttons[i].selected));
                PutHdRect(out, &hd.buttons[i].rect);
                Put(out, "}");
            }
            Put(out, "],\"moves\":[");
            n = 0;
            for (i = 0; i < hd.numMoves && i < SIM_HUDHD_MAX_MOVES; i++) {
                if (!hd.moves[i].visible) {
                    continue;
                }
                Put(out, "%s{\"rect\":", n++ ? "," : "");
                PutHdRect(out, &hd.moves[i].rect);
                Put(out, "}");
            }
            Put(out, "],\"cards\":[");
            n = 0;
            for (i = 0; i < SIM_HUDHD_MAX_CARDS; i++) {
                if (!hd.cards[i].visible) {
                    continue;
                }
                Put(out, "%s{\"player\":%s,\"alpha\":%.2f,\"level\":%d,\"hp\":%d,\"max_hp\":%d,"
                         "\"hp_frac\":%.4f,\"exp_frac\":%.4f,\"show_exp\":%s,\"status\":%d,\"caught\":%s,\"rect\":",
                    n++ ? "," : "", Bool(hd.cards[i].isPlayer), hd.cards[i].alpha, hd.cards[i].level,
                    hd.cards[i].hp, hd.cards[i].maxHp, hd.cards[i].hpFrac, hd.cards[i].expFrac,
                    Bool(hd.cards[i].showExp), hd.cards[i].status, Bool(hd.cards[i].caught));
                PutHdRect(out, &hd.cards[i].rect);
                Put(out, "}");
            }
            Put(out, "],\"party\":[");
            n = 0;
            for (i = 0; i < 2; i++) {
                if (!hd.partyStrips[i].visible) {
                    continue;
                }
                Put(out, "%s{\"side\":%d,\"rect\":", n++ ? "," : "", i);
                PutHdRect(out, &hd.partyStrips[i].rect);
                Put(out, "}");
            }
            Put(out, "],\"dialogue\":{\"visible\":%s,\"rect\":", Bool(hd.dialogue.visible));
            PutHdRect(out, &hd.dialogue.rect);
            Put(out, "}}");
        }
    }
    Put(out, "}");
}

static void WriteAnim(Gen5Out *out, BattleSystem *battleSys)
{
    BattleAnimSystem *anim = BattleSystem_GetBattleAnimSystem(battleSys);
    static ParticleSystemDebugEmitter emitters[MAX_DEBUG_EMITTERS];
    ManagedSprite *copies[BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES];
    s8 copyBattlers[BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES];
    s16 copyAnchors[BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES][2];
    int i, n, nc;
    BOOL active = anim != NULL && BattleAnimSystem_IsMoveActive(anim);

    Put(out, "\"anim\":{\"active\":%s", Bool(active));
    if (anim != NULL && anim->context != NULL) {
        Put(out, ",\"arc\":%d,\"is_move\":%s,\"move\":%d,\"attacker\":%d,\"defender\":%d", (int)anim->moveArcID,
            Bool(anim->moveArcID == NARC_INDEX_WAZAEFFECT__WE), anim->context->move, anim->context->attacker, anim->context->defender);
    }
    Put(out, ",\"particle_systems\":%d,\"emitters\":[", ParticleSystem_GetActiveAmount());
    n = ParticleSystem_DebugGetEmitters(emitters, MAX_DEBUG_EMITTERS);
    for (i = 0; i < n; i++) {
        const ParticleSystemDebugEmitter *e = &emitters[i];
        Put(out, "%s{\"sys\":%d,\"n\":%d,\"hidden\":%s", i ? "," : "", e->system, e->particles, Bool(e->hidden));
        if (e->emitterValid) {
            Put(out, ",\"pos\":[%.1f,%.1f]", NdcToCanvasX(e->emitterX), NdcToCanvasY(e->emitterY));
        }
        if (e->projectedParticles > 0) {
            Put(out, ",\"c\":[%.1f,%.1f],\"bb\":[%.1f,%.1f,%.1f,%.1f]", NdcToCanvasX(e->centroidX), NdcToCanvasY(e->centroidY),
                NdcToCanvasX(e->minX), NdcToCanvasY(e->maxY), NdcToCanvasX(e->maxX) - NdcToCanvasX(e->minX),
                NdcToCanvasY(e->minY) - NdcToCanvasY(e->maxY));
        }
        Put(out, "}");
    }
    Put(out, "],\"copies\":[");
    nc = BattleAnimSystem_DebugGetPokemonSpriteCopies(copies, copyBattlers, copyAnchors, BATTLE_ANIM_SCRIPT_MAX_POKEMON_SPRITES);
    {
        int k = 0;
        for (i = 0; i < nc; i++) {
            BattleGen5CopyMap map;
            Rect r;
            if (!ManagedDrawn(copies[i])) {
                continue;
            }
            r = SpriteRect(copies[i]->sprite);
            if (copyBattlers[i] >= 0 && SIM_Battle3D_Gen5Enabled() && BattleGen5Cam_GetCopyMap(copyBattlers[i], &map) && r.valid) {
                // BattleStage_DrawAnimSpriteManager: drawn at map + scale * (legacy - anchor)
                r.x0 = map.x + map.scaleX * (r.x0 - copyAnchors[i][0]);
                r.x1 = map.x + map.scaleX * (r.x1 - copyAnchors[i][0]);
                r.y0 = map.y + map.scaleY * (r.y0 - copyAnchors[i][1]);
                r.y1 = map.y + map.scaleY * (r.y1 - copyAnchors[i][1]);
                Put(out, "%s{\"b\":%d,\"mapped\":true,", k++ ? "," : "", copyBattlers[i]);
            } else {
                Put(out, "%s{\"b\":%d,\"mapped\":false,", k++ ? "," : "", copyBattlers[i]);
            }
            PutRect(out, "rect", r);
            Put(out, "}");
        }
    }
    Put(out, "],\"sprites\":[");
    if (anim != NULL && active) {
        int k = 0;
        for (i = 0; i < BATTLE_ANIM_SCRIPT_MAX_SPRITES; i++) {
            Rect r;
            if (!ManagedDrawn(anim->sprites[i])) {
                continue;
            }
            r = SpriteOpaqueRect(anim->sprites[i]->sprite);
            Put(out, "%s{", k++ ? "," : "");
            PutRect(out, "rect", r);
            Put(out, "}");
        }
    }
    Put(out, "]}");
}

// {"cmd":"inspect","what":"gen5oam"}: the visible main-screen OBJs (hardware OAM) as
// [x, y, w, h, priority]; x is the raw 9-bit value (the wide canvas can exceed 256)
size_t HeadlessInspectGen5_WriteOam(char *buf, size_t cap)
{
    Gen5Out out = { buf, cap, 0 };
    const GXOamAttr *attrs = (const GXOamAttr *)HW_OAM;
    int i, n = 0;

    Put(&out, "{\"objs\":[");
    for (i = 0; i < 128; i++) {
        u16 a0 = attrs[i].attr0, a1 = attrs[i].attr1, a2 = attrs[i].attr2;
        int shape = (a0 >> 14) & 3, size = (a1 >> 14) & 3, w, h;
        BOOL affine = (a0 >> 8) & 1;
        if (!affine && ((a0 >> 9) & 1)) {
            continue; // disabled
        }
        if (shape > 2) {
            continue;
        }
        w = kOamDims[shape][size][0];
        h = kOamDims[shape][size][1];
        if (affine && ((a0 >> 9) & 1)) {
            w *= 2;
            h *= 2;
        }
        Put(&out, "%s[%d,%d,%d,%d,%d]", n++ ? "," : "", a1 & 0x1FF, a0 & 0xFF, w, h, (a2 >> 10) & 3);
    }
    Put(&out, "]}");
    return out.len;
}

size_t HeadlessInspectGen5_Write(char *buf, size_t cap)
{
    Gen5Out out = { buf, cap, 0 };
    BattleSystem *battleSys = Headless_GetBattleSystem();
    BattleGen5CamDebug cam;
    SIM_Battle3DGen5Debug rd;
    BOOL haveRender;
    int i, maxBattlers;

    if (cap > 0) {
        buf[0] = 0;
    }
    if (battleSys == NULL) {
        Put(&out, "{\"active\":false}");
        return out.len;
    }

    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers > SIM_BATTLE3D_MAX_BATTLERS) {
        maxBattlers = SIM_BATTLE3D_MAX_BATTLERS;
    }
    BattleGen5Cam_GetDebug(&cam);
    memset(&rd, 0, sizeof(rd));
    haveRender = SIM_Battle3D_GetGen5Debug(&rd) ? TRUE : FALSE;

    Put(&out, "{\"active\":true,\"canvas\":[%d,%d],\"gen5\":%s,\"hud_hd\":%s,\"doubles\":%s,\"battle_type\":%u,",
        (int)CANVAS_W, (int)CANVAS_H, Bool(SIM_Battle3D_Gen5Enabled()), Bool(BattleHud_IsHdMode()),
        Bool((BattleSystem_GetBattleType(battleSys) & BATTLE_TYPE_DOUBLES) != 0), (unsigned)BattleSystem_GetBattleType(battleSys));

    Put(&out, "\"cam\":{\"phase\":\"%s\",\"phase_t\":%.2f,\"t\":%.2f,\"at_home\":%s,\"away\":%s,\"homing\":%s,\"moving\":%s,"
              "\"menu_open\":%s,\"reveal\":%s,\"rest_zoom\":%.3f,\"rest_blend\":%.3f,\"rest_fit\":[%.3f,%.2f,%.2f,%.1f,%.2f],\"command_pose\":%s,\"sway\":%.2f,\"close_up\":%s,\"attacker\":%d,\"defender\":%d,\"faint\":%d,"
              "\"fov\":%.2f,\"eye\":[%.2f,%.2f,%.2f],\"tgt\":[%.2f,%.2f,%.2f]",
        PhaseName(cam.phase), cam.phaseTime, cam.totalTime,
        Bool(cam.initialized && cam.phase == 0 && !cam.awayFromHome && !cam.homing), Bool(cam.awayFromHome), Bool(cam.homing),
        Bool(cam.moving), Bool(cam.menuOpen), Bool(cam.revealActive), cam.restZoom, cam.restBlend, cam.restFit[0],
        cam.restFit[1], cam.restFit[2], cam.restFit[3], cam.restFitCost, Bool(cam.commandPose), cam.swayWeight, Bool(cam.moveCamOnTarget), cam.moveAttacker,
        cam.moveDefender, cam.faintSlot, cam.fov, cam.eye[0], cam.eye[1], cam.eye[2], cam.tgt[0], cam.tgt[1], cam.tgt[2]);
    if (cam.remapValid) {
        Put(&out, ",\"remap\":[%.4f,%.4f,%.4f,%.4f]", cam.remap[0], cam.remap[1], cam.remap[2], cam.remap[3]);
    } else {
        Put(&out, ",\"remap\":null");
    }
    Put(&out, "},\"render\":{\"valid\":%s,\"count\":%u},", Bool(haveRender), rd.renderCount);

    Put(&out, "\"battlers\":[");
    for (i = 0; i < maxBattlers; i++) {
        const SIM_Battle3DGen5DebugBattler *b = &rd.battlers[i];
        BOOL isPlayer = (BattleSystem_GetBattlerSide(battleSys, i) == 0) ? TRUE : FALSE;
        Rect pad = haveRender ? PadRect(rd.viewProj, isPlayer ? 0 : 1) : (Rect) { FALSE, 0, 0, 0, 0 };

        Put(&out, "%s{\"b\":%d,\"player\":%s,\"visible\":%s,", i ? "," : "", i, Bool(isPlayer), Bool(haveRender && b->drawn));
        PutRect(&out, "rect", haveRender && b->drawn ? NdcRect(b->opaque) : (Rect) { FALSE, 0, 0, 0, 0 });
        Put(&out, ",");
        PutRect(&out, "quad", haveRender && b->drawn ? NdcRect(b->quad) : (Rect) { FALSE, 0, 0, 0, 0 });
        Put(&out, ",");
        PutRect(&out, "shadow", haveRender && b->shadowDrawn ? NdcRect(b->shadow) : (Rect) { FALSE, 0, 0, 0, 0 });
        Put(&out, ",");
        PutRect(&out, "pad", pad);
        Put(&out, ",\"occ\":[%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u]", b->occ[0], b->occ[1], b->occ[2], b->occ[3], b->occ[4],
            b->occ[5], b->occ[6], b->occ[7], b->occ[8], b->occ[9], b->occ[10], b->occ[11]);
        Put(&out, ",\"elev\":%.3f,\"foot_drop\":%.3f,\"quad_h\":%.3f,\"foot_row\":%d,\"tex\":[%d,%d],"
                  "\"send_out\":{\"active\":%s,\"landed\":%s,\"done\":%s},"
                  "\"mcss\":{\"flat_px\":%.3f,\"texel_world\":%.4f,\"anchor\":[%.0f,%.0f]}}",
            b->worldY, b->footDrop, b->quadH, b->footRow, b->texW, b->texH,
            Bool(cam.sendOutActive[i]), Bool(cam.sendOutLanded[i]), Bool(cam.sendOutDone[i]),
            cam.mcssFlatPx[i], cam.mcssTexelWorld[i], cam.mcssAnchor[i][0], cam.mcssAnchor[i][1]);
    }
    Put(&out, "],");

    WriteHud(&out, battleSys, maxBattlers);
    Put(&out, ",");
    WriteAnim(&out, battleSys);
    // Active text printers [id, chars printed, render state, waiting for a button]: the
    // battle message printer, for the first-press check (a press while a message prints
    // must finish its page)
    Put(&out, ",\"text\":[");
    {
        int n = 0;
        for (i = 0; i < MAX_TEXT_PRINTERS; i++) {
            TextPrinterProgress p;
            if (Text_GetPrinterProgress((u8)i, NULL, &p)) {
                Put(&out, "%s[%d,%u,%d,%d]", n++ ? "," : "", i, (unsigned)p.charOffset, (int)p.state, (int)p.waitingInput);
            }
        }
    }
    Put(&out, "]}");
    return out.len;
}
#else
size_t HeadlessInspectGen5_WriteOam(char *buf, size_t cap)
{
    return HeadlessInspectGen5_Write(buf, cap);
}

size_t HeadlessInspectGen5_Write(char *buf, size_t cap)
{
    if (cap > 1) {
        snprintf(buf, cap, "{\"active\":false}");
        return strlen(buf);
    }
    return 0;
}
#endif
