#include "battle/battle_bdsp_vfx.h"

#include <math.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/battle/condition.h"
#include "constants/battle/moves.h"
#include "constants/items.h"
#include "constants/moves.h"
#include "generated/abilities.h"
#include "generated/move_attributes.h"
#include "generated/move_classes.h"
#include "generated/move_ranges.h"
#include "generated/pokemon_types.h"

#include "battle/battle_bdsp_capture.h"
#include "battle/battle_bdsp_seq.h"
#include "battle/battle_context.h"
#include "battle/battle_lib.h"
#include "battle/battle_system.h"
#include "move_table.h"

#define BDSP_VFX_DT          (1.0f / 60.0f)
#define BDSP_VFX_PI          3.14159265358979323846f
#define BDSP_VFX_POOL_SIZE   8
#define BDSP_VFX_PENDING_MAX 4

#define BDSP_LUNGE_FRAC      0.22f
#define BDSP_LUNGE_FWD_DUR   0.28f
#define BDSP_LUNGE_HOLD_DUR  0.10f
#define BDSP_LUNGE_BACK_DUR  0.30f
#define BDSP_LUNGE_TOTAL_DUR (BDSP_LUNGE_FWD_DUR + BDSP_LUNGE_HOLD_DUR + BDSP_LUNGE_BACK_DUR)

#define BDSP_KNOCK_OUT_DUR   0.07f
#define BDSP_KNOCK_BACK_DUR  0.21f
#define BDSP_KNOCK_TOTAL_DUR (BDSP_KNOCK_OUT_DUR + BDSP_KNOCK_BACK_DUR)
#define BDSP_KNOCK_DIST      0.34f

#define BDSP_HIT_FLASH_PEAK  0.85f
#define BDSP_HIT_FLASH_DUR   0.28f

// Wave 3: BDSP PokemonShaderCol elemental hit tint envelope (~0.65s total).
#define BDSP_HIT_TINT_RAMP_DUR  0.08f
#define BDSP_HIT_TINT_HOLD_DUR  0.15f
#define BDSP_HIT_TINT_DECAY_DUR 0.42f
#define BDSP_HIT_TINT_TOTAL_DUR (BDSP_HIT_TINT_RAMP_DUR + BDSP_HIT_TINT_HOLD_DUR + BDSP_HIT_TINT_DECAY_DUR)

// Elemental hit tint colors (BDSP PokemonShaderCol) for defender glow on hit.
static const float sHitTintColors[NUM_POKEMON_TYPES][3] = {
    [TYPE_NORMAL]   = { 1.00f, 0.92f, 0.76f }, // warm impact glow
    [TYPE_FIGHTING] = { 0.96f, 0.24f, 0.16f }, // blazing crimson
    [TYPE_FLYING]   = { 0.70f, 0.90f, 1.00f }, // crisp sky cyan
    [TYPE_POISON]   = { 0.76f, 0.22f, 0.94f }, // royal venom purple
    [TYPE_GROUND]   = { 0.90f, 0.66f, 0.28f }, // earth ochre
    [TYPE_ROCK]     = { 0.82f, 0.62f, 0.34f }, // stone bronze
    [TYPE_BUG]      = { 0.62f, 0.90f, 0.18f }, // vibrant lime
    [TYPE_GHOST]    = { 0.54f, 0.28f, 0.92f }, // spectral purple
    [TYPE_STEEL]    = { 0.74f, 0.84f, 0.96f }, // metallic silver-blue
    [TYPE_MYSTERY]  = { 0.40f, 0.84f, 0.76f }, // mystic teal
    [TYPE_FIRE]     = { 1.00f, 0.45f, 0.08f }, // BDSP ew053 blazing orange-red
    [TYPE_WATER]    = { 0.18f, 0.68f, 1.00f }, // vivid aqua blue
    [TYPE_GRASS]    = { 0.24f, 0.90f, 0.34f }, // luminous emerald
    [TYPE_ELECTRIC] = { 1.00f, 0.92f, 0.14f }, // bright electric yellow
    [TYPE_PSYCHIC]  = { 1.00f, 0.32f, 0.72f }, // radiant magenta
    [TYPE_ICE]      = { 0.38f, 0.90f, 1.00f }, // icy cyan
    [TYPE_DRAGON]   = { 0.46f, 0.36f, 1.00f }, // royal dragon indigo
    [TYPE_DARK]     = { 0.42f, 0.22f, 0.64f }, // obsidian shadow violet
    [TYPE_FAIRY]    = { 1.00f, 0.56f, 0.86f }, // fairy pink
};

// Full 19-type BDSP elemental color palette matching generated/pokemon_types.txt.
static const float sTypeColors[NUM_POKEMON_TYPES][3] = {
    [TYPE_NORMAL]   = { 0.96f, 0.93f, 0.84f }, // warm-white
    [TYPE_FIGHTING] = { 0.92f, 0.24f, 0.20f }, // crimson
    [TYPE_FLYING]   = { 0.72f, 0.88f, 1.00f }, // sky-white
    [TYPE_POISON]   = { 0.72f, 0.28f, 0.86f }, // violet
    [TYPE_GROUND]   = { 0.88f, 0.68f, 0.32f }, // ochre
    [TYPE_ROCK]     = { 0.78f, 0.62f, 0.36f }, // bronze
    [TYPE_BUG]      = { 0.64f, 0.86f, 0.20f }, // lime
    [TYPE_GHOST]    = { 0.48f, 0.34f, 0.78f }, // indigo
    [TYPE_STEEL]    = { 0.72f, 0.80f, 0.90f }, // silver-blue
    [TYPE_MYSTERY]  = { 0.45f, 0.78f, 0.72f }, // mystic teal
    [TYPE_FIRE]     = { 1.00f, 0.48f, 0.12f }, // orange-gold
    [TYPE_WATER]    = { 0.20f, 0.66f, 1.00f }, // cyan-blue
    [TYPE_GRASS]    = { 0.28f, 0.86f, 0.36f }, // emerald
    [TYPE_ELECTRIC] = { 1.00f, 0.88f, 0.16f }, // bright yellow
    [TYPE_PSYCHIC]  = { 1.00f, 0.34f, 0.68f }, // magenta
    [TYPE_ICE]      = { 0.56f, 0.92f, 1.00f }, // frost-blue
    [TYPE_DRAGON]   = { 0.46f, 0.38f, 1.00f }, // royal-violet
    [TYPE_DARK]     = { 0.38f, 0.26f, 0.46f }, // obsidian-purple
    [TYPE_FAIRY]    = { 1.00f, 0.60f, 0.84f }, // fairy pink
};

typedef struct BdspPendingAttack {
    int attacker;
    int defender;
    u16 move;
    u32 moveClass;
    int moveType;
    u32 moveRange;
    u32 moveFlags;
} BdspPendingAttack;

typedef struct BdspVfxItem {
    BOOL active;
    int kind;
    int moveType;
    int targetBattler; // -1 if none
    int trackBattler;  // -1 if static world coords, else follows battler pos
    float trackYOffset;
    float delay;
    float elapsed;
    float duration;
    float src[3];
    float dst[3];
    float color[3];
    float scale;
} BdspVfxItem;

typedef struct BdspBattlerVfxState {
    BOOL lungeActive;
    BOOL isKnockback;
    float lungeTime;
    float lungeVec[3];

    BOOL hitFlashActive;
    float hitFlashTime;

    BOOL hitTintActive;
    float hitTintDelay;
    float hitTintTime;
    float hitTintColor[3];
    float hitTintPeak;

    BOOL pendingHit;
    BOOL pendingShiny;

    BOOL sparkled;
    int sparkledSpecies;
    int sparkledPartySlot;

    int lastAttacker;
    int lastMoveType;
    BOOL lastMoveContact;
} BdspBattlerVfxState;

typedef struct BdspVfxSystem {
    BdspBattlerVfxState battlers[SIM_BATTLE3D_MAX_BATTLERS];
    BdspVfxItem pool[BDSP_VFX_POOL_SIZE];
    BdspPendingAttack pendingAttacks[BDSP_VFX_PENDING_MAX];
    int pendingAttackCount;
} BdspVfxSystem;

static BdspVfxSystem sVfx;

static void GetTypeColor(int moveType, float outColor[3])
{
    if (moveType < 0 || moveType >= NUM_POKEMON_TYPES) {
        moveType = TYPE_NORMAL;
    }
    outColor[0] = sTypeColors[moveType][0];
    outColor[1] = sTypeColors[moveType][1];
    outColor[2] = sTypeColors[moveType][2];
}

// Resolve effective runtime move type for variable-type moves and abilities
// (Normalize, Weather Ball, Hidden Power, Judgment, Natural Gift, Pixilate)
// so both 3D move VFX and elemental hitTintColor match the real battle element.
static int ResolveEffectiveMoveType(BattleSystem *battleSys, BattleContext *ctx,
                                    int attacker, u16 move, int baseType)
{
    int type = (baseType >= 0 && baseType < NUM_POKEMON_TYPES) ? baseType : TYPE_NORMAL;
    int ability;

    if (ctx == NULL || attacker < 0 || attacker >= SIM_BATTLE3D_MAX_BATTLERS) {
        return type;
    }

    ability = Battler_Ability(ctx, attacker);
    if (ability == ABILITY_NORMALIZE) {
        return TYPE_NORMAL;
    }

    // Prefer authoritative battleCtx->moveType when already computed by the battle script
    // (critical for Natural Gift if the held Berry was consumed before animation starts).
    if (ctx->attacker == attacker && ctx->moveCur == move
        && ctx->moveType > TYPE_NORMAL && ctx->moveType < NUM_POKEMON_TYPES) {
        type = ctx->moveType;
    } else {
        switch (move) {
        case MOVE_WEATHER_BALL:
            if (battleSys != NULL
                && BattleSystem_CountAbility(battleSys, ctx, COUNT_ALIVE_BATTLERS, 0, ABILITY_CLOUD_NINE) == 0
                && BattleSystem_CountAbility(battleSys, ctx, COUNT_ALIVE_BATTLERS, 0, ABILITY_AIR_LOCK) == 0
                && (ctx->fieldConditionsMask & FIELD_CONDITION_WEATHER)) {
                if (ctx->fieldConditionsMask & FIELD_CONDITION_RAINING) {
                    type = TYPE_WATER;
                }
                if (ctx->fieldConditionsMask & FIELD_CONDITION_SANDSTORM) {
                    type = TYPE_ROCK;
                }
                if (ctx->fieldConditionsMask & FIELD_CONDITION_SUNNY) {
                    type = TYPE_FIRE;
                }
                if (ctx->fieldConditionsMask & FIELD_CONDITION_HAILING) {
                    type = TYPE_ICE;
                }
            }
            break;

        case MOVE_HIDDEN_POWER: {
            int hpBits = (ctx->battleMons[attacker].hpIV & 1)
                | ((ctx->battleMons[attacker].attackIV & 1) << 1)
                | ((ctx->battleMons[attacker].defenseIV & 1) << 2)
                | ((ctx->battleMons[attacker].speedIV & 1) << 3)
                | ((ctx->battleMons[attacker].spAttackIV & 1) << 4)
                | ((ctx->battleMons[attacker].spDefenseIV & 1) << 5);
            type = (hpBits * 15 / 63) + 1;
            if (type >= TYPE_MYSTERY) {
                type++;
            }
            break;
        }

        case MOVE_JUDGMENT:
            switch (Battler_HeldItemEffect(ctx, attacker)) {
            case HOLD_EFFECT_ARCEUS_FIGHTING: type = TYPE_FIGHTING; break;
            case HOLD_EFFECT_ARCEUS_FLYING:   type = TYPE_FLYING;   break;
            case HOLD_EFFECT_ARCEUS_POISON:   type = TYPE_POISON;   break;
            case HOLD_EFFECT_ARCEUS_GROUND:   type = TYPE_GROUND;   break;
            case HOLD_EFFECT_ARCEUS_ROCK:     type = TYPE_ROCK;     break;
            case HOLD_EFFECT_ARCEUS_BUG:      type = TYPE_BUG;      break;
            case HOLD_EFFECT_ARCEUS_GHOST:    type = TYPE_GHOST;    break;
            case HOLD_EFFECT_ARCEUS_STEEL:    type = TYPE_STEEL;    break;
            case HOLD_EFFECT_ARCEUS_FIRE:     type = TYPE_FIRE;     break;
            case HOLD_EFFECT_ARCEUS_WATER:    type = TYPE_WATER;    break;
            case HOLD_EFFECT_ARCEUS_GRASS:    type = TYPE_GRASS;    break;
            case HOLD_EFFECT_ARCEUS_ELECTRIC: type = TYPE_ELECTRIC; break;
            case HOLD_EFFECT_ARCEUS_PSYCHIC:  type = TYPE_PSYCHIC;  break;
            case HOLD_EFFECT_ARCEUS_ICE:      type = TYPE_ICE;      break;
            case HOLD_EFFECT_ARCEUS_DRAGON:   type = TYPE_DRAGON;   break;
            case HOLD_EFFECT_ARCEUS_DARK:     type = TYPE_DARK;     break;
            default:                          type = TYPE_NORMAL;   break;
            }
            break;

        case MOVE_NATURAL_GIFT:
            if (Battler_NaturalGiftPower(ctx, attacker) > 0) {
                type = Battler_NaturalGiftType(ctx, attacker);
            }
            break;

        default:
            break;
        }
    }

    type = Move_AbilityAdjustedType(ability, move, type);
    if (type < 0 || type >= NUM_POKEMON_TYPES) {
        type = TYPE_NORMAL;
    }
    return type;
}

static void TriggerElementalHitTint(int battler, int moveType, float delay)
{
    BdspBattlerVfxState *bs;
    int t;

    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }
    t = (moveType >= 0 && moveType < NUM_POKEMON_TYPES) ? moveType : TYPE_NORMAL;
    bs = &sVfx.battlers[battler];
    bs->hitTintActive = TRUE;
    bs->hitTintDelay = (delay > 0.0f) ? delay : 0.0f;
    bs->hitTintTime = 0.0f;
    bs->hitTintColor[0] = sHitTintColors[t][0];
    bs->hitTintColor[1] = sHitTintColors[t][1];
    bs->hitTintColor[2] = sHitTintColors[t][2];
    bs->hitTintPeak = (t == TYPE_NORMAL) ? 0.50f : 0.88f;
}

static int MapStatusCondition(u32 status)
{
    if (status & MON_CONDITION_ANY_POISON) {
        return 1; // PSN / TOX
    }
    if (status & MON_CONDITION_BURN) {
        return 2; // BRN
    }
    if (status & MON_CONDITION_PARALYSIS) {
        return 3; // PAR
    }
    if (status & MON_CONDITION_SLEEP) {
        return 4; // SLP
    }
    if (status & MON_CONDITION_FREEZE) {
        return 5; // FRZ
    }
    return 0;
}

static BOOL IsSelfOrAllyRange(u32 range)
{
    switch (range) {
    case RANGE_USER:
    case RANGE_USER_SIDE:
    case RANGE_FIELD:
    case RANGE_ALLY:
    case RANGE_USER_OR_ALLY:
    case RANGE_ALL:
        return TRUE;
    default:
        return FALSE;
    }
}

static int AllocVfxSlot(void)
{
    int i;
    int oldestIdx = 0;
    float bestProgress = -1.0f;

    for (i = 0; i < BDSP_VFX_POOL_SIZE; i++) {
        if (!sVfx.pool[i].active) {
            return i;
        }
    }

    // Pool full: evict the furthest-along non-shiny slot.
    for (i = 0; i < BDSP_VFX_POOL_SIZE; i++) {
        float prog = (sVfx.pool[i].duration > 0.001f)
            ? (sVfx.pool[i].elapsed / sVfx.pool[i].duration)
            : 1.0f;
        if (sVfx.pool[i].kind == SIM_BATTLE3D_VFX_SHINY_SPARKLE) {
            prog -= 2.0f;
        }
        if (prog > bestProgress) {
            bestProgress = prog;
            oldestIdx = i;
        }
    }
    return oldestIdx;
}

static void SpawnVfx(int kind, int moveType, int targetBattler, int trackBattler, float trackYOffset,
                     float delay, float duration, const float src[3], const float dst[3],
                     const float color[3], float scale)
{
    int idx = AllocVfxSlot();
    BdspVfxItem *it = &sVfx.pool[idx];

    memset(it, 0, sizeof(*it));
    it->active = TRUE;
    it->kind = kind;
    it->moveType = moveType;
    it->targetBattler = targetBattler;
    it->trackBattler = trackBattler;
    it->trackYOffset = trackYOffset;
    it->delay = delay;
    it->elapsed = 0.0f;
    it->duration = (duration > BDSP_VFX_DT) ? duration : BDSP_VFX_DT;
    it->src[0] = src[0];
    it->src[1] = src[1];
    it->src[2] = src[2];
    it->dst[0] = dst[0];
    it->dst[1] = dst[1];
    it->dst[2] = dst[2];
    it->color[0] = color[0];
    it->color[1] = color[1];
    it->color[2] = color[2];
    it->scale = (fabsf(scale) > 0.01f) ? scale : 1.0f;
}

static BOOL HasRecentImpactForBattler(int battler)
{
    int i;
    for (i = 0; i < BDSP_VFX_POOL_SIZE; i++) {
        const BdspVfxItem *it = &sVfx.pool[i];
        if (!it->active || it->kind != SIM_BATTLE3D_VFX_IMPACT) {
            continue;
        }
        if (it->targetBattler == battler) {
            if (it->delay > 0.0f || it->elapsed < it->duration * 0.90f) {
                return TRUE;
            }
        }
    }
    return FALSE;
}

static int ResolveDefender(const SIM_Battle3DFrame *frame, const BattleContext *ctx,
                           int maxBattlers, int attacker, int hintDefender)
{
    int i;

    // Respect explicit self-targets (e.g. Focus Punch tightening focus, Swords Dance, Recover).
    if (hintDefender == attacker) {
        return attacker;
    }

    // Prefer the explicit command defender (MoveAnimation.defender) when valid and visible.
    if (hintDefender >= 0 && hintDefender < maxBattlers
        && frame->battlers[hintDefender].visible) {
        return hintDefender;
    }

    if (ctx != NULL && ctx->attacker == attacker
        && ctx->defender >= 0 && ctx->defender < maxBattlers
        && ctx->defender != attacker && frame->battlers[ctx->defender].visible) {
        return ctx->defender;
    }

    for (i = 0; i < maxBattlers; i++) {
        if (i != attacker && frame->battlers[i].visible
            && frame->battlers[i].isPlayer != frame->battlers[attacker].isPlayer) {
            return i;
        }
    }

    if (hintDefender >= 0 && hintDefender < SIM_BATTLE3D_MAX_BATTLERS) {
        return hintDefender;
    }
    return attacker ^ 1;
}

static void ProcessAttack(BattleSystem *battleSys, const SIM_Battle3DFrame *frame,
                          BattleContext *ctx, int maxBattlers, const BdspPendingAttack *pa)
{
    int attacker = pa->attacker;
    int defender;
    int moveType;
    const SIM_Battle3DBattler *atkB;
    const SIM_Battle3DBattler *defB;
    float color[3];
    float src[3];
    float dst[3];

    if (attacker < 0 || attacker >= maxBattlers) {
        return;
    }

    defender = ResolveDefender(frame, ctx, maxBattlers, attacker, pa->defender);
    if (defender < 0 || defender >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }

    atkB = &frame->battlers[attacker];
    defB = &frame->battlers[defender];
    moveType = ResolveEffectiveMoveType(battleSys, ctx, attacker, pa->move, pa->moveType);
    GetTypeColor(moveType, color);

    // Explicit self-targeted cue (e.g. Focus Punch tightening focus or self-buff):
    // play a rising self-aura on the attacker and never invent an enemy lunge.
    if (defender == attacker) {
        float pos[3] = { atkB->worldX, atkB->worldY, atkB->worldZ };
        SpawnVfx(SIM_BATTLE3D_VFX_STAT_UP, moveType, attacker, attacker, 0.0f,
                 0.0f, 0.80f, pos, pos, color, 1.10f);
        return;
    }

    src[0] = atkB->worldX;
    src[1] = atkB->worldY + 0.90f;
    src[2] = atkB->worldZ;

    dst[0] = defB->worldX;
    dst[1] = defB->worldY + 0.80f;
    dst[2] = defB->worldZ;

    if (pa->moveClass != CLASS_STATUS) {
        BOOL isContact = (pa->moveClass == CLASS_PHYSICAL && (pa->moveFlags & MOVE_FLAG_MAKES_CONTACT)) ? TRUE : FALSE;
        sVfx.battlers[defender].lastAttacker = attacker;
        sVfx.battlers[defender].lastMoveType = moveType;
        sVfx.battlers[defender].lastMoveContact = isContact;
        if (pa->moveRange == RANGE_ADJACENT_OPPONENTS || pa->moveRange == RANGE_ALL_ADJACENT) {
            int j;
            for (j = 0; j < maxBattlers; j++) {
                if (j == attacker || !frame->battlers[j].visible) {
                    continue;
                }
                if (pa->moveRange == RANGE_ADJACENT_OPPONENTS
                    && frame->battlers[j].isPlayer == atkB->isPlayer) {
                    continue;
                }
                sVfx.battlers[j].lastAttacker = attacker;
                sVfx.battlers[j].lastMoveType = moveType;
                sVfx.battlers[j].lastMoveContact = isContact;
            }
        }
    }

    if (pa->moveClass == CLASS_PHYSICAL && (pa->moveFlags & MOVE_FLAG_MAKES_CONTACT)) {
        // Contact physical move: toned lunge (~22% of gap so it blends cleanly with 2D dxPx),
        // BDSP speed-lines + kicked-up ground dust behind attacker, and cartoon starburst hit-mark on defender.
        BdspBattlerVfxState *abs = &sVfx.battlers[attacker];
        float footSrc[3] = { atkB->worldX, atkB->worldY, atkB->worldZ };
        abs->lungeActive = TRUE;
        abs->isKnockback = FALSE;
        abs->lungeTime = 0.0f;
        abs->lungeVec[0] = (defB->worldX - atkB->worldX) * BDSP_LUNGE_FRAC;
        abs->lungeVec[1] = 0.0f;
        abs->lungeVec[2] = (defB->worldZ - atkB->worldZ) * BDSP_LUNGE_FRAC;

        // Wave 9: When real BDSP Shuriken particles drive this move, let them lead without double-VFX clutter.
        if (!BattleBdspSeq_MoveHasParticles(pa->move)) {
            // Attacker rush speed-lines + ground dust puff (moveType >= 100 signals BDSP contact VFX).
            SpawnVfx(SIM_BATTLE3D_VFX_PROJECTILE, 100 + moveType, defender, -1, 0.0f,
                     0.02f, 0.42f, footSrc, dst, color, 1.15f);
            // Cartoon starburst hit-mark timed to lunge arrival at the defender.
            SpawnVfx(SIM_BATTLE3D_VFX_IMPACT, 100 + moveType, defender, -1, 0.0f,
                     0.22f, 0.46f, src, dst, color, 1.18f);
        }
    } else if (pa->moveClass == CLASS_PHYSICAL
               && (pa->moveRange == RANGE_ALL_ADJACENT || pa->moveRange == RANGE_ADJACENT_OPPONENTS)) {
        // Non-contact spread physical moves (Earthquake, Rock Slide): impact bursts on targets, no lunge.
        if (!BattleBdspSeq_MoveHasParticles(pa->move)) {
            int j;
            BOOL spawnedAny = FALSE;
            for (j = 0; j < maxBattlers; j++) {
                if (j == attacker || !frame->battlers[j].visible) {
                    continue;
                }
                if (pa->moveRange == RANGE_ADJACENT_OPPONENTS
                    && frame->battlers[j].isPlayer == atkB->isPlayer) {
                    continue;
                }
                float tpos[3] = {
                    frame->battlers[j].worldX,
                    frame->battlers[j].worldY + 0.80f,
                    frame->battlers[j].worldZ
                };
                SpawnVfx(SIM_BATTLE3D_VFX_IMPACT, moveType, j, -1, 0.0f,
                         0.18f, 0.48f, tpos, tpos, color, 1.25f);
                spawnedAny = TRUE;
            }
            if (!spawnedAny) {
                SpawnVfx(SIM_BATTLE3D_VFX_IMPACT, moveType, defender, -1, 0.0f,
                         0.18f, 0.48f, dst, dst, color, 1.25f);
            }
        }
    } else if (pa->moveClass == CLASS_PHYSICAL) {
        // Non-contact targeted physical moves (Bullet Seed, Rock Blast, Stone Edge):
        // crisp discrete 0.42s projectile (negative scale signals discrete orb mode) + arrival impact.
        if (!BattleBdspSeq_MoveHasParticles(pa->move)) {
            SpawnVfx(SIM_BATTLE3D_VFX_PROJECTILE, moveType, defender, -1, 0.0f,
                     0.02f, 0.42f, src, dst, color, -1.05f);
            SpawnVfx(SIM_BATTLE3D_VFX_IMPACT, moveType, defender, -1, 0.0f,
                     0.40f, 0.42f, src, dst, color, 1.18f);
        }
    } else if (pa->moveClass == CLASS_SPECIAL) {
        // Special moves (Flamethrower, Ice Beam, Hydro Pump, Thunderbolt):
        // Preserve Flamethrower's signature stream 100% intact; for other moves with real BDSP
        // Shuriken particles, let Shuriken lead cleanly without duplicate generic beams/impacts.
        BOOL hasSeqParticles = BattleBdspSeq_MoveHasParticles(pa->move);
        if (!hasSeqParticles || pa->move == MOVE_FLAMETHROWER) {
            float seqCut = BattleBdspSeq_GetDefenderCutTime(pa->move);
            float impactDelay = (seqCut > 0.35f && seqCut < 2.20f) ? seqCut : 1.05f;
            float projDur = (seqCut > 0.35f && seqCut < 2.20f) ? (seqCut + 0.90f) : 1.90f;
            SpawnVfx(SIM_BATTLE3D_VFX_PROJECTILE, moveType, defender, -1, 0.0f,
                     0.12f, projDur, src, dst, color, 1.15f);
            if (!hasSeqParticles) {
                SpawnVfx(SIM_BATTLE3D_VFX_IMPACT, moveType, defender, -1, 0.0f,
                         impactDelay, 0.90f, src, dst, color, 1.25f);
            }
        }
    } else {
        // CLASS_STATUS: rising aura rings on self/ally recipient or falling rings on opponent.
        BOOL sameSide = (defB->isPlayer == atkB->isPlayer);
        if (IsSelfOrAllyRange(pa->moveRange) || sameSide) {
            int recipient = (sameSide && defender != attacker) ? defender : attacker;
            const SIM_Battle3DBattler *recB = &frame->battlers[recipient];
            float pos[3] = { recB->worldX, recB->worldY, recB->worldZ };
            SpawnVfx(SIM_BATTLE3D_VFX_STAT_UP, moveType, recipient, recipient, 0.0f,
                     0.0f, 0.80f, pos, pos, color, 1.10f);
        } else {
            float pos[3] = { defB->worldX, defB->worldY, defB->worldZ };
            SpawnVfx(SIM_BATTLE3D_VFX_STAT_DOWN, moveType, defender, defender, 0.0f,
                     0.0f, 0.80f, pos, pos, color, 1.10f);
        }
    }
}

static void ProcessHit(const SIM_Battle3DFrame *frame, int maxBattlers, int defender)
{
    BdspBattlerVfxState *bs;
    const SIM_Battle3DBattler *defB;
    int attacker;
    float dx, dz, len;

    if (defender < 0 || defender >= maxBattlers) {
        return;
    }

    bs = &sVfx.battlers[defender];
    defB = &frame->battlers[defender];

    // Crisp white hit-flash (0.85 -> 0.0 over 0.28s) + elemental PokemonShaderCol hit tint (~0.65s).
    bs->hitFlashActive = TRUE;
    bs->hitFlashTime = 0.0f;
    TriggerElementalHitTint(defender, bs->lastMoveType, 0.0f);

    // Brief crisp knockback jolt away from the attacker.
    attacker = bs->lastAttacker;
    if (attacker < 0 || attacker >= maxBattlers || attacker == defender) {
        attacker = defender ^ 1;
    }
    if (attacker >= 0 && attacker < maxBattlers && attacker != defender) {
        dx = defB->worldX - frame->battlers[attacker].worldX;
        dz = defB->worldZ - frame->battlers[attacker].worldZ;
    } else {
        dx = defB->isPlayer ? -1.0f : 1.0f;
        dz = defB->isPlayer ? 1.0f : -1.0f;
    }
    len = sqrtf(dx * dx + dz * dz);
    if (len > 0.001f) {
        dx /= len;
        dz /= len;
    } else {
        dx = defB->isPlayer ? -0.7071f : 0.7071f;
        dz = defB->isPlayer ? 0.7071f : -0.7071f;
    }

    if (!bs->lungeActive || bs->isKnockback) {
        bs->lungeActive = TRUE;
        bs->isKnockback = TRUE;
        bs->lungeTime = 0.0f;
        bs->lungeVec[0] = dx * BDSP_KNOCK_DIST;
        bs->lungeVec[1] = 0.0f;
        bs->lungeVec[2] = dz * BDSP_KNOCK_DIST;
    }

    // Ensure multi-hit or delayed hits also get a crisp impact flash if no recent impact played
    // and no real BDSP Shuriken sequence is already driving the move VFX.
    if (defB->visible && !HasRecentImpactForBattler(defender)
        && !BattleBdspSeq_HasActiveShuriken() && !BattleBdspSeq_CurrentMoveHasParticles()) {
        float color[3];
        float pos[3] = { defB->worldX, defB->worldY + 0.80f, defB->worldZ };
        int mt = bs->lastMoveContact ? (100 + bs->lastMoveType) : bs->lastMoveType;
        GetTypeColor(bs->lastMoveType, color);
        SpawnVfx(SIM_BATTLE3D_VFX_IMPACT, mt, defender, -1, 0.0f,
                 0.0f, 0.42f, pos, pos, color, 1.05f);
    }
}

void BattleBdspVfx_Reset(void)
{
    int i;
    memset(&sVfx, 0, sizeof(sVfx));
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
        sVfx.battlers[i].sparkledPartySlot = -1;
        sVfx.battlers[i].lastAttacker = -1;
        sVfx.battlers[i].lastMoveType = TYPE_NORMAL;
    }
}

void BattleBdspVfx_DiscardPending(void)
{
    int i;

    sVfx.pendingAttackCount = 0;
    for (i = 0; i < SIM_BATTLE3D_MAX_BATTLERS; i++) {
        BdspBattlerVfxState *bs = &sVfx.battlers[i];
        bs->pendingHit = FALSE;
        if (bs->lungeActive) {
            float totalDur = bs->isKnockback ? BDSP_KNOCK_TOTAL_DUR : BDSP_LUNGE_TOTAL_DUR;
            bs->lungeTime += BDSP_VFX_DT;
            if (bs->lungeTime >= totalDur) {
                bs->lungeActive = FALSE;
            }
        }
        if (bs->hitFlashActive) {
            bs->hitFlashTime += BDSP_VFX_DT;
            if (bs->hitFlashTime >= BDSP_HIT_FLASH_DUR) {
                bs->hitFlashActive = FALSE;
            }
        }
        if (bs->hitTintActive) {
            if (bs->hitTintDelay > 0.0f) {
                bs->hitTintDelay -= BDSP_VFX_DT;
            } else {
                bs->hitTintTime += BDSP_VFX_DT;
                if (bs->hitTintTime >= BDSP_HIT_TINT_TOTAL_DUR) {
                    bs->hitTintActive = FALSE;
                }
            }
        }
    }
    for (i = 0; i < BDSP_VFX_POOL_SIZE; i++) {
        BdspVfxItem *it = &sVfx.pool[i];
        if (!it->active) {
            continue;
        }
        if (it->delay > 0.0f) {
            it->delay -= BDSP_VFX_DT;
        } else {
            it->elapsed += BDSP_VFX_DT;
            if (it->elapsed >= it->duration) {
                it->active = FALSE;
            }
        }
    }
}

void BattleBdspVfx_NotifyAttack(int attacker, int defender, u16 move)
{
    BdspPendingAttack *pa;

    if (!SIM_Battle3D_ModelsEnabled()) {
        return;
    }
    if (attacker < 0 || attacker >= SIM_BATTLE3D_MAX_BATTLERS || move == MOVE_NONE) {
        return;
    }
    if (sVfx.pendingAttackCount >= BDSP_VFX_PENDING_MAX) {
        memmove(&sVfx.pendingAttacks[0], &sVfx.pendingAttacks[1],
                sizeof(sVfx.pendingAttacks[0]) * (BDSP_VFX_PENDING_MAX - 1));
        sVfx.pendingAttackCount = BDSP_VFX_PENDING_MAX - 1;
    }

    pa = &sVfx.pendingAttacks[sVfx.pendingAttackCount++];
    pa->attacker = attacker;
    pa->defender = defender;
    pa->move = move;
    pa->moveClass = MoveTable_LoadParam(move, MOVEATTRIBUTE_CLASS);
    pa->moveType = (int)MoveTable_LoadParam(move, MOVEATTRIBUTE_TYPE);
    pa->moveRange = MoveTable_LoadParam(move, MOVEATTRIBUTE_RANGE);
    pa->moveFlags = MoveTable_LoadParam(move, MOVEATTRIBUTE_FLAGS);
}

void BattleBdspVfx_NotifyHit(int defender)
{
    if (!SIM_Battle3D_ModelsEnabled()) {
        return;
    }
    if (defender < 0 || defender >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }
    sVfx.battlers[defender].pendingHit = TRUE;
}

void BattleBdspVfx_NotifyShiny(int battler)
{
    if (!SIM_Battle3D_ModelsEnabled()) {
        return;
    }
    if (battler < 0 || battler >= SIM_BATTLE3D_MAX_BATTLERS) {
        return;
    }
    sVfx.battlers[battler].pendingShiny = TRUE;
}

void BattleBdspVfx_Update(BattleSystem *battleSys, SIM_Battle3DFrame *frame)
{
    BattleContext *ctx;
    int maxBattlers;
    int i;

    if (!SIM_Battle3D_ModelsEnabled()) {
        return;
    }
    if (battleSys == NULL || frame == NULL || !frame->active) {
        return;
    }

    ctx = BattleSystem_GetBattleContext(battleSys);
    maxBattlers = BattleSystem_GetMaxBattlers(battleSys);
    if (maxBattlers < 0) {
        maxBattlers = 0;
    } else if (maxBattlers > SIM_BATTLE3D_MAX_BATTLERS) {
        maxBattlers = SIM_BATTLE3D_MAX_BATTLERS;
    }

    // 1. Drain pending attacks.
    for (i = 0; i < sVfx.pendingAttackCount; i++) {
        ProcessAttack(battleSys, frame, ctx, maxBattlers, &sVfx.pendingAttacks[i]);
    }
    sVfx.pendingAttackCount = 0;

    // 2. Drain pending hits and trigger shiny sparkles once per (slot, species, selectedPartySlot).
    for (i = 0; i < maxBattlers; i++) {
        BdspBattlerVfxState *bs = &sVfx.battlers[i];
        const SIM_Battle3DBattler *b = &frame->battlers[i];
        BOOL nowVisible = (b->visible != 0 && b->species > 0);
        BOOL nowShiny = (b->isShiny != 0);
        int curPartySlot = (ctx != NULL) ? (int)ctx->selectedPartySlot[i] : -1;
        BOOL suppressShinyEdge;

        if (bs->pendingHit) {
            bs->pendingHit = FALSE;
            ProcessHit(frame, maxBattlers, i);
        }

        if (b->species > 0
            && (b->species != bs->sparkledSpecies
                || (curPartySlot >= 0 && bs->sparkledPartySlot >= 0 && curPartySlot != bs->sparkledPartySlot))) {
            bs->sparkled = FALSE;
            bs->sparkledSpecies = b->species;
            bs->sparkledPartySlot = curPartySlot;
            bs->lastMoveType = TYPE_NORMAL;
            bs->lastAttacker = -1;
            bs->hitTintActive = FALSE;
            bs->hitTintDelay = 0.0f;
        }

        // Ignore visibility edges during capture (breakout) or hit-flicker so shiny sparkles never replay.
        suppressShinyEdge = BattleBdspCapture_IsActive() || bs->hitFlashActive;
        if (nowVisible && (bs->pendingShiny || (nowShiny && !bs->sparkled && !suppressShinyEdge))) {
            static const float kShinyGold[3] = { 1.00f, 0.88f, 0.30f };
            float pos[3] = { b->worldX, b->worldY + 0.85f, b->worldZ };
            SpawnVfx(SIM_BATTLE3D_VFX_SHINY_SPARKLE, TYPE_ELECTRIC, i, i, 0.85f,
                     0.0f, 1.15f, pos, pos, kShinyGold, 1.20f);
            bs->pendingShiny = FALSE;
            bs->sparkled = TRUE;
            bs->sparkledSpecies = b->species;
            bs->sparkledPartySlot = curPartySlot;
        }
    }

    // 3. Advance per-battler contact lunge, knockback jolt, hit-flash, and live status.
    for (i = 0; i < maxBattlers; i++) {
        BdspBattlerVfxState *bs = &sVfx.battlers[i];
        SIM_Battle3DBattler *b = &frame->battlers[i];

        b->hitFlash = 0.0f;
        b->hitTintColor[0] = 0.0f;
        b->hitTintColor[1] = 0.0f;
        b->hitTintColor[2] = 0.0f;
        b->hitTintAmount = 0.0f;
        b->lungeOffset[0] = 0.0f;
        b->lungeOffset[1] = 0.0f;
        b->lungeOffset[2] = 0.0f;
        b->statusCondition = 0;

        if (!b->visible || b->animState == SIM_BATTLE3D_ANIM_FAINT) {
            bs->lungeActive = FALSE;
            bs->hitFlashActive = FALSE;
            bs->hitTintActive = FALSE;
            bs->hitTintDelay = 0.0f;
            if (!b->visible) {
                bs->lastMoveType = TYPE_NORMAL;
                bs->lastAttacker = -1;
            }
            if (!b->visible) {
                continue;
            }
        }

        if (bs->lungeActive) {
            float t = bs->lungeTime;
            if (!bs->isKnockback) {
                float ease = 0.0f;
                float hop = 0.0f;
                if (t < BDSP_LUNGE_FWD_DUR) {
                    float u = t / BDSP_LUNGE_FWD_DUR;
                    float inv = 1.0f - u;
                    ease = 1.0f - inv * inv * inv;
                    hop = sinf(u * BDSP_VFX_PI) * 0.16f;
                } else if (t < BDSP_LUNGE_FWD_DUR + BDSP_LUNGE_HOLD_DUR) {
                    float u = (t - BDSP_LUNGE_FWD_DUR) / BDSP_LUNGE_HOLD_DUR;
                    // Brief impact hit-stop hold with subtle contact tension.
                    ease = 1.0f - 0.06f * sinf(u * BDSP_VFX_PI);
                    hop = 0.0f;
                } else if (t < BDSP_LUNGE_TOTAL_DUR) {
                    float u = (t - (BDSP_LUNGE_FWD_DUR + BDSP_LUNGE_HOLD_DUR)) / BDSP_LUNGE_BACK_DUR;
                    float inv = 1.0f - u;
                    ease = inv * inv * (3.0f - 2.0f * inv);
                    hop = sinf(u * BDSP_VFX_PI) * 0.06f;
                } else {
                    bs->lungeActive = FALSE;
                }
                if (bs->lungeActive) {
                    b->lungeOffset[0] = bs->lungeVec[0] * ease;
                    b->lungeOffset[1] = hop;
                    b->lungeOffset[2] = bs->lungeVec[2] * ease;
                }
            } else {
                float ease = 0.0f;
                if (t < BDSP_KNOCK_OUT_DUR) {
                    float u = t / BDSP_KNOCK_OUT_DUR;
                    float inv = 1.0f - u;
                    ease = 1.0f - inv * inv;
                } else if (t < BDSP_KNOCK_TOTAL_DUR) {
                    float u = (t - BDSP_KNOCK_OUT_DUR) / BDSP_KNOCK_BACK_DUR;
                    float inv = 1.0f - u;
                    ease = inv * inv;
                } else {
                    bs->lungeActive = FALSE;
                }
                if (bs->lungeActive) {
                    b->lungeOffset[0] = bs->lungeVec[0] * ease;
                    b->lungeOffset[1] = 0.0f;
                    b->lungeOffset[2] = bs->lungeVec[2] * ease;
                }
            }
            bs->lungeTime += BDSP_VFX_DT;
        }

        if (bs->hitFlashActive) {
            float u = bs->hitFlashTime / BDSP_HIT_FLASH_DUR;
            if (u >= 1.0f) {
                bs->hitFlashActive = FALSE;
                b->hitFlash = 0.0f;
            } else {
                float inv = 1.0f - u;
                b->hitFlash = BDSP_HIT_FLASH_PEAK * inv * inv;
                bs->hitFlashTime += BDSP_VFX_DT;
            }
        }

        if (bs->hitTintActive) {
            if (bs->hitTintDelay > 0.0f) {
                bs->hitTintDelay -= BDSP_VFX_DT;
            } else {
                float t = bs->hitTintTime;
                float amt = 0.0f;
                if (t < BDSP_HIT_TINT_RAMP_DUR) {
                    float u = t / BDSP_HIT_TINT_RAMP_DUR;
                    amt = bs->hitTintPeak * (u * u * (3.0f - 2.0f * u));
                } else if (t < BDSP_HIT_TINT_RAMP_DUR + BDSP_HIT_TINT_HOLD_DUR) {
                    amt = bs->hitTintPeak;
                } else if (t < BDSP_HIT_TINT_TOTAL_DUR) {
                    float u = (t - (BDSP_HIT_TINT_RAMP_DUR + BDSP_HIT_TINT_HOLD_DUR)) / BDSP_HIT_TINT_DECAY_DUR;
                    float inv = 1.0f - u;
                    amt = bs->hitTintPeak * inv * inv;
                } else {
                    bs->hitTintActive = FALSE;
                }
                if (bs->hitTintActive && amt > 0.001f) {
                    b->hitTintColor[0] = bs->hitTintColor[0];
                    b->hitTintColor[1] = bs->hitTintColor[1];
                    b->hitTintColor[2] = bs->hitTintColor[2];
                    b->hitTintAmount = amt;
                }
                bs->hitTintTime += BDSP_VFX_DT;
            }
        }

        // Wave 6: Respect active BDSP ewNNN sequence PokemonShaderCol tint cues cleanly.
        {
            float seqTintCol[3];
            float seqTintAmt = 0.0f;
            if (BattleBdspSeq_SampleShaderTint(i, seqTintCol, &seqTintAmt)
                && seqTintAmt > b->hitTintAmount) {
                b->hitTintColor[0] = seqTintCol[0];
                b->hitTintColor[1] = seqTintCol[1];
                b->hitTintColor[2] = seqTintCol[2];
                b->hitTintAmount = seqTintAmt;
            }
        }

        if (ctx != NULL) {
            b->statusCondition = MapStatusCondition(ctx->battleMons[i].status);
        }
    }

    // 4. Advance VFX pool and pack into available frame->vfx[] slots without
    // overwriting any slot already populated by BattleBdspCapture_Update.
    for (i = 0; i < BDSP_VFX_POOL_SIZE; i++) {
        BdspVfxItem *it = &sVfx.pool[i];
        int slot;
        float prog;

        if (!it->active) {
            continue;
        }

        if (it->delay > 0.0f) {
            it->delay -= BDSP_VFX_DT;
            continue;
        }

        prog = it->elapsed / it->duration;
        if (prog >= 1.0f) {
            it->active = FALSE;
            continue;
        }

        if (it->trackBattler >= 0 && it->trackBattler < maxBattlers
            && frame->battlers[it->trackBattler].visible) {
            const SIM_Battle3DBattler *tb = &frame->battlers[it->trackBattler];
            float tx = tb->worldX + tb->lungeOffset[0];
            float ty = tb->worldY + tb->lungeOffset[1] + it->trackYOffset;
            float tz = tb->worldZ + tb->lungeOffset[2];
            it->src[0] = it->dst[0] = tx;
            it->src[1] = it->dst[1] = ty;
            it->src[2] = it->dst[2] = tz;
        }

        for (slot = 0; slot < SIM_BATTLE3D_MAX_VFX; slot++) {
            if (!frame->vfx[slot].active) {
                SIM_Battle3DVfx *out = &frame->vfx[slot];
                out->active = 1;
                out->kind = it->kind;
                out->moveType = it->moveType;
                out->progress = prog;
                out->src[0] = it->src[0];
                out->src[1] = it->src[1];
                out->src[2] = it->src[2];
                out->dst[0] = it->dst[0];
                out->dst[1] = it->dst[1];
                out->dst[2] = it->dst[2];
                out->color[0] = it->color[0];
                out->color[1] = it->color[1];
                out->color[2] = it->color[2];
                out->scale = it->scale;
                break;
            }
        }

        it->elapsed += BDSP_VFX_DT;
    }
}
