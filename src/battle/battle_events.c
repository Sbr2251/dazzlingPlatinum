// Battle event stream, fast-mode helpers and replay (docs/battle_engine.md).
// Server-side only: events derive from BattleContext snapshots and Emit*
// chokepoints, never from presentation, so normal/fast streams match.
#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include "battle/battle_events.h"
#include "battle/battle_system.h"
#include "battle/battle_lib.h"
#include "constants/battle.h"
#include "constants/battle/moves.h"
#include "port/sim_config_prj.h"
#include "battle/battle_controller_player.h"

#define MAX_EV 4096
#define EV_LEN 512
static char sQueue[MAX_EV][EV_LEN];
static int sHead, sTail, sCount, sSeq, sTurn, sStarted, sEnded;
static int sPrevHP[MAX_BATTLERS], sPrevSpecies[MAX_BATTLERS], sPrevForm[MAX_BATTLERS];
static int sPrevStatus[MAX_BATTLERS], sPrevStage[MAX_BATTLERS][NUM_BOOSTABLE_STATS];
static int sPrevFainted[MAX_BATTLERS], sPrevMega[MAX_BATTLERS];
static unsigned sPrevWeather;
static FILE *sFile, *sRecord;
static char sReplayPath[512];
static void FlushPendingRecord(BattleContext *ctx);
static int sPendRecMove[MAX_BATTLERS]; static int sPendRecSet[MAX_BATTLERS];
static char sExpected[256][EV_LEN]; static int sExpectedCount, sActualCount;
static char sActualTypes[256][64];
static int sFast = -1;
static int sFastForce = -1;
void BattleEvents_SetFastEnabled(int on) { sFastForce = on; }
#define MAX_HIST 1024
static char sHistory[MAX_HIST][EV_LEN]; static int sHistHead, sHistCount;
static char sDecisionLog[128][256]; static int sDecisionLogCount;
int BattleEvents_HistoryCount(void) { return sHistCount; }
const char *BattleEvents_HistoryLine(int index) { if (index < 0 || index >= sHistCount) return ""; return sHistory[(sHistHead + index) % MAX_HIST]; }
void BattleEvents_ClearHistory(void) { sHistHead = sHistCount = 0; sDecisionLogCount = 0; }
int BattleEvents_SaveHistory(const char *path) { FILE *f = fopen(path, "w"); if (!f) return 0; for (int i = 0; i < sHistCount; i++) { fputs(BattleEvents_HistoryLine(i), f); fputc('\n', f); } fclose(f); return 1; }
int BattleEvents_SaveReplay(const char *path) { FILE *f = fopen(path, "w"); if (!f) return 0; fprintf(f, "{\"v\":1,\"kind\":\"record_header\",\"seed\":\"%s\",\"battle_seed\":%u}\n", getenv("SIM_SEED") ? getenv("SIM_SEED") : "", BattleEvents_GetSeedOverride()); for (int i = 0; i < sDecisionLogCount; i++) { fputs(sDecisionLog[i], f); fputc('\n', f); } for (int i = 0; i < sHistCount; i++) { fputs(BattleEvents_HistoryLine(i), f); fputc('\n', f); } fclose(f); return 1; }
static unsigned sSeedOverride = 0;
void BattleEvents_SetSeedOverride(unsigned int s) { sSeedOverride = s; }
unsigned int BattleEvents_GetSeedOverride(void) { if (!sSeedOverride) { const char *e = getenv("SIM_BATTLE_SEED"); if (e && e[0]) sSeedOverride = (unsigned)strtoul(e, NULL, 0); } return sSeedOverride; }

int BattleEvents_FastEnabled(void) {
    if (sFastForce >= 0) return sFastForce;
    if (sFast < 0) { const char *e = getenv("SIM_BATTLE_FAST"); sFast = (e && e[0] == '1') ? 1 : 0; }
    if (sFast) return 1;
#ifdef SDK_PORT
    { SIM_Config_prj_type *cfg = SIM_Config_prj_GetConfig(); if (cfg && cfg->battleInstantAnimations) return 1; }
#endif
    return 0;
}
#define MAX_DEC 64
static BattleDecision sDec[MAX_DEC]; static int sDecHead, sDecCount;
static void LoadReplay(void) {
    const char *p = getenv("SIM_BATTLE_REPLAY"); if (!p || !p[0]) return;
    snprintf(sReplayPath, sizeof(sReplayPath), "%s", p);
    FILE *f = fopen(p, "r"); if (!f) return;
    char line[EV_LEN];
    while (fgets(line, sizeof(line), f) && sExpectedCount < 256) {
        if (strstr(line, "\"kind\":\"decision\"")) { BattleDecision d; memset(&d, 0, sizeof(d)); d.target = -1; d.moveSlot = -1;
            const char *q; long v;
            q=strstr(line,"\"battler\":"); if(q) d.battler=atoi(q+10);
            q=strstr(line,"\"action\":\""); if(q){ if(strncmp(q+10,"switch",6)==0)d.action=1; else if(strncmp(q+10,"item",4)==0)d.action=2; else if(strncmp(q+10,"run",3)==0)d.action=3; }
            q=strstr(line,"\"move_id\":"); if(q) d.moveId=atoi(q+10);
            q=strstr(line,"\"move_slot\":"); if(q) d.moveSlot=atoi(q+12);
            q=strstr(line,"\"target\":"); if(q) d.target=atoi(q+9);
            q=strstr(line,"\"party_slot\":"); if(q) d.partySlot=atoi(q+13);
            q=strstr(line,"\"item_id\":"); if(q) d.itemId=atoi(q+10);
            if(strstr(line,"\"mega\":true")) d.mega=1;
            BattleDecisions_Push(&d); continue; }
        if (strstr(line, "\"kind\":\"record_header\"")) continue;
        // keep only the type for verdict comparison
        const char *t = strstr(line, "\"type\":\""); if (!t) continue;
        snprintf(sExpected[sExpectedCount], EV_LEN, "%s", line); sExpectedCount++;
    }
    fclose(f);
}
static void EmitRaw(const char *line) {
    if (sHistCount < MAX_HIST) { snprintf(sHistory[(sHistHead + sHistCount) % MAX_HIST], EV_LEN, "%s", line); sHistCount++; } else { snprintf(sHistory[sHistHead], EV_LEN, "%s", line); sHistHead = (sHistHead + 1) % MAX_HIST; }
    if (sCount < MAX_EV) { snprintf(sQueue[sTail], EV_LEN, "%s", line); sTail = (sTail + 1) % MAX_EV; sCount++; }
    if (sFile) { fputs(line, sFile); fputc('\n', sFile); fflush(sFile); }
    if (sRecord) { fputs(line, sRecord); fputc('\n', sRecord); fflush(sRecord); }
    if (sReplayPath[0] && sActualCount < 256) {
        const char *t = strstr(line, "\"type\":\""); char ty[64] = "";
        if (t) { int i = 0; t += 8; while (t[i] && t[i] != '"' && i < 63) { ty[i] = t[i]; i++; } ty[i] = 0; }
        snprintf(sActualTypes[sActualCount], 64, "%s", ty); sActualCount++;
    }
}
static void Emit(BattleContext *ctx, const char *fmt, ...) {
    char body[EV_LEN - 64], line[EV_LEN]; va_list ap; va_start(ap, fmt);
    vsnprintf(body, sizeof(body), fmt, ap); va_end(ap);
    snprintf(line, sizeof(line), "{\"v\":1,\"seq\":%d,\"turn\":%d,%s}", sSeq++, ctx ? ctx->totalTurns : sTurn, body);
    EmitRaw(line);
}
// A new battle (BattleSys_New): forget the last battle's started/ended state and per-battler
// snapshots, or a second battle in the same process emits no battle_start / battle_end and
// diffs its stats against the last battle's. Pending events and seq numbers carry over.
void BattleEvents_BeginBattle(void) {
    sTurn = sStarted = sEnded = 0; sPrevWeather = 0; sExpectedCount = sActualCount = 0;
    memset(sPrevHP, 0, sizeof(sPrevHP)); memset(sPrevSpecies, 0, sizeof(sPrevSpecies)); memset(sPrevForm, 0, sizeof(sPrevForm));
    memset(sPrevStatus, 0, sizeof(sPrevStatus)); memset(sPrevStage, 0, sizeof(sPrevStage));
    memset(sPrevFainted, 0, sizeof(sPrevFainted)); memset(sPrevMega, 0, sizeof(sPrevMega));
    memset(sPendRecSet, 0, sizeof(sPendRecSet));
}
void BattleEvents_Reset(void) { sHead = sTail = sCount = sSeq = sTurn = sStarted = sEnded = 0; sPrevWeather = 0; sExpectedCount = sActualCount = 0; }

static void StartIfNeeded(BattleSystem *sys, BattleContext *ctx) {
    if (sStarted || !ctx) return;
    int any = 0; for (int i = 0; i < MAX_BATTLERS; i++) if (ctx->battleMons[i].species) any = 1;
    if (!any) return;
    sStarted = 1; LoadReplay();
    const char *ef = getenv("SIM_BATTLE_EVENTS");
    if (ef && ef[0] && !sFile) sFile = fopen(ef, "a");
    const char *rf = getenv("SIM_BATTLE_RECORD");
    if (rf && rf[0] && !sRecord) { sRecord = fopen(rf, "w"); if (sRecord) { fprintf(sRecord, "{\"v\":1,\"kind\":\"record_header\",\"seed\":\"%s\",\"battle_seed\":%u,\"battle_type\":%u}\n", getenv("SIM_SEED") ? getenv("SIM_SEED") : "", BattleEvents_GetSeedOverride(), (unsigned)BattleSystem_GetBattleType(sys)); fflush(sRecord); } }
    char b[EV_LEN] = ""; int off = 0;
    off += snprintf(b + off, sizeof(b) - off, "\"type\":\"battle_start\",\"battle_type\":%u,\"max_battlers\":%d,\"battlers\":[", (unsigned)BattleSystem_GetBattleType(sys), BattleSystem_GetMaxBattlers(sys));
    int first = 1;
    for (int i = 0; i < MAX_BATTLERS; i++) { BattleMon *m = &ctx->battleMons[i]; if (!m->species) continue;
        off += snprintf(b + off, sizeof(b) - off, "%s{\"battler\":%d,\"species_id\":%d,\"level\":%d,\"hp\":%d,\"max_hp\":%d,\"held_item_id\":%d}", first ? "" : ",", i, m->species, m->level, m->curHP, (int)m->maxHP, m->heldItem); first = 0; }
    snprintf(b + off, sizeof(b) - off, "]"); Emit(ctx, "%s", b);
    for (int i = 0; i < MAX_BATTLERS; i++) { BattleMon *m = &ctx->battleMons[i]; sPrevHP[i] = m->curHP; sPrevSpecies[i] = m->species; sPrevForm[i] = m->formNum; sPrevStatus[i] = (int)m->status; sPrevFainted[i] = (m->species && m->curHP <= 0); sPrevMega[i] = ctx->megaEvolutionTriggered[i]; for (int s = 0; s < NUM_BOOSTABLE_STATS; s++) sPrevStage[i][s] = m->statBoosts[s]; }
    sPrevWeather = ctx->fieldConditionsMask;
    // Totem: opponent lead with aura is flagged via totem tracking in this build; emit for battler 1 if present at start is engine-sim's Totem flag - conservative: no false positive here, totem_aura emitted on mega-like trigger below if species changes? (documented as best-effort)
}

void BattleEvents_Poll(BattleSystem *sys) {
    if (!sys) { if (sFile) { fclose(sFile); sFile = NULL; } if (sRecord) { fclose(sRecord); sRecord = NULL; } sStarted = 0; return; }
    BattleContext *ctx = BattleSystem_GetBattleContext(sys); if (!ctx) return;
    StartIfNeeded(sys, ctx); if (!sStarted) return;
    if (ctx->command != BATTLE_CONTROL_COMMAND_SELECTION_INPUT) FlushPendingRecord(ctx);
    if (ctx->totalTurns != sTurn) { sTurn = ctx->totalTurns; Emit(ctx, "\"type\":\"turn_start\""); }
    if (ctx->fieldConditionsMask != sPrevWeather) { Emit(ctx, "\"type\":\"weather\",\"weather\":%u,\"mask\":%u", ctx->fieldConditionsMask, ctx->fieldConditionsMask); sPrevWeather = ctx->fieldConditionsMask; }
    for (int i = 0; i < MAX_BATTLERS; i++) { BattleMon *m = &ctx->battleMons[i]; if (!m->species && !sPrevSpecies[i]) continue;
        if (sPrevSpecies[i] && m->species && m->species != sPrevSpecies[i]) Emit(ctx, "\"type\":\"switch\",\"battler\":%d,\"species_id\":%d,\"out_species_id\":%d,\"party_slot\":%d", i, m->species, sPrevSpecies[i], ctx->selectedPartySlot[i]);
        else if (!sPrevSpecies[i] && m->species) Emit(ctx, "\"type\":\"send_out\",\"battler\":%d,\"species_id\":%d", i, m->species);
        int speciesChanged = (m->species && sPrevSpecies[i] && m->species != sPrevSpecies[i]) || (!sPrevSpecies[i] && m->species);
        if (!speciesChanged && m->species && sPrevHP[i] >= 0 && m->curHP != sPrevHP[i]) {
            if (m->curHP < sPrevHP[i]) { const char *eff = (ctx->moveStatusFlags & MOVE_STATUS_SUPER_EFFECTIVE) ? "super" : (ctx->moveStatusFlags & MOVE_STATUS_NOT_VERY_EFFECTIVE) ? "not_very" : (ctx->moveStatusFlags & MOVE_STATUS_INEFFECTIVE) ? "immune" : "normal"; Emit(ctx, "\"type\":\"damage\",\"battler\":%d,\"attacker\":%d,\"amount\":%d,\"hp_after\":%d,\"max_hp\":%d,\"critical\":%s,\"effectiveness\":\"%s\"", i, ctx->attacker, sPrevHP[i] - m->curHP, m->curHP, (int)m->maxHP, (ctx->moveStatusFlags & MOVE_STATUS_CRITICAL_HIT) || ctx->criticalMul > 1 ? "true" : "false", eff); }
            else Emit(ctx, "\"type\":\"heal\",\"battler\":%d,\"amount\":%d,\"hp_after\":%d,\"max_hp\":%d", i, m->curHP - sPrevHP[i], m->curHP, (int)m->maxHP);
        }
        if (m->species && !sPrevFainted[i] && m->curHP <= 0) Emit(ctx, "\"type\":\"faint\",\"battler\":%d", i);
        if ((int)m->status != sPrevStatus[i] && m->status) Emit(ctx, "\"type\":\"status\",\"battler\":%d,\"status\":%u", i, (unsigned)m->status);
        for (int s = 0; s < NUM_BOOSTABLE_STATS; s++) if (m->statBoosts[s] != sPrevStage[i][s]) Emit(ctx, "\"type\":\"stat_stage\",\"battler\":%d,\"stat\":%d,\"stage\":%d,\"delta\":%d", i, s, m->statBoosts[s], m->statBoosts[s] - sPrevStage[i][s]);
        if (ctx->megaEvolutionTriggered[i] && !sPrevMega[i]) Emit(ctx, "\"type\":\"mega_evolution\",\"battler\":%d,\"species_id\":%d,\"form\":%d", i, m->species, m->formNum);
        // ability announced rising edge packed: use ability field change as proxy
        sPrevHP[i] = m->curHP; sPrevSpecies[i] = m->species; sPrevForm[i] = m->formNum; sPrevStatus[i] = (int)m->status; sPrevFainted[i] = (m->species && m->curHP <= 0); sPrevMega[i] = ctx->megaEvolutionTriggered[i];
        for (int s = 0; s < NUM_BOOSTABLE_STATS; s++) sPrevStage[i][s] = m->statBoosts[s];
    }
    if (!sEnded && ctx->battleEndFlag) { sEnded = 1; sDecHead = sDecCount = 0; /* a decision this battle never used must not steer the next one */ Emit(ctx, "\"type\":\"battle_end\",\"result\":\"end\",\"turns\":%d", ctx->totalTurns);
        if (sReplayPath[0]) { int ok = (sActualCount == sExpectedCount);
            if (ok) for (int ei = 0; ei < sExpectedCount; ei++) { const char *tp = strstr(sExpected[ei], "\"type\":\""); char et[64] = ""; if (tp) { int ii = 0; tp += 8; while (tp[ii] && tp[ii] != '"' && ii < 63) { et[ii] = tp[ii]; ii++; } et[ii] = 0; } if (strcmp(et, sActualTypes[ei]) != 0) { ok = 0; break; } }
            // simple verdict: counts equal is the documented v1 check
            char v[128]; snprintf(v, sizeof(v), "{\"v\":1,\"seq\":%d,\"turn\":%d,\"type\":\"replay_verdict\",\"ok\":%s}", sSeq++, ctx->totalTurns, ok ? "true" : "false"); EmitRaw(v);
            fprintf(stderr, ok ? "BATTLE_REPLAY_OK\n" : "BATTLE_REPLAY_MISMATCH actual=%d expected=%d\n", sActualCount, sExpectedCount); }
        if (sFile) { fclose(sFile); sFile = NULL; } if (sRecord) { fclose(sRecord); sRecord = NULL; } }
}
void BattleEvents_OnMoveUsed(BattleSystem *sys, BattleContext *ctx) { (void)sys; if (!ctx || !sStarted) return; Emit(ctx, "\"type\":\"move_used\",\"battler\":%d,\"move_id\":%d,\"target\":%d", ctx->attacker, (int)ctx->moveCur, ctx->defender); if (ctx->moveStatusFlags) Emit(ctx, "\"type\":\"hit\",\"battler\":%d,\"target\":%d,\"move_id\":%d", ctx->attacker, ctx->defender, (int)ctx->moveCur); }
static void FlushPendingRecord(BattleContext *ctx) { if (!ctx) return; for (int b = 0; b < MAX_BATTLERS; b++) { if (!sPendRecSet[b]) continue; sPendRecSet[b] = 0; int tgt = ctx->battlerActions[b][1];
    // write with final target
    if (sDecisionLogCount < 128) { snprintf(sDecisionLog[sDecisionLogCount], 256, "{\"v\":1,\"kind\":\"decision\",\"battler\":%d,\"action\":\"move\",\"move_id\":%d,\"move_slot\":%d,\"party_slot\":0,\"item_id\":0,\"target\":%d,\"mega\":%s}", b, sPendRecMove[b], sPendRecMove[b] - 1, tgt, ctx->megaEvolutionTriggered[b] ? "true" : "false"); sDecisionLogCount++; }
    if (sRecord) { fprintf(sRecord, "{\"v\":1,\"kind\":\"decision\",\"battler\":%d,\"action\":\"move\",\"move_id\":%d,\"move_slot\":%d,\"party_slot\":0,\"item_id\":0,\"target\":%d,\"mega\":%s}\n", b, sPendRecMove[b], sPendRecMove[b] - 1, tgt, ctx->megaEvolutionTriggered[b] ? "true" : "false"); fflush(sRecord); } } }
static void RecordDecision(BattleContext *ctx, int battler, const char *action, int moveId, int partySlot, int itemId) { if (sDecisionLogCount < 128) { snprintf(sDecisionLog[sDecisionLogCount], 256, "{\"v\":1,\"kind\":\"decision\",\"battler\":%d,\"action\":\"%s\",\"move_id\":%d,\"move_slot\":%d,\"party_slot\":%d,\"item_id\":%d,\"target\":%d,\"mega\":%s}", battler, action, moveId, moveId-1, partySlot, itemId, ctx ? ctx->defender : -1, (ctx && ctx->megaEvolutionTriggered[battler]) ? "true" : "false"); sDecisionLogCount++; } if (sRecord) { fprintf(sRecord, "{\"v\":1,\"kind\":\"decision\",\"battler\":%d,\"action\":\"%s\",\"move_id\":%d,\"move_slot\":%d,\"party_slot\":%d,\"item_id\":%d,\"target\":%d,\"mega\":%s}\n", battler, action, moveId, moveId-1, partySlot, itemId, ctx ? ctx->defender : -1, (ctx && ctx->megaEvolutionTriggered[battler]) ? "true" : "false"); fflush(sRecord); } }
void BattleEvents_OnSelectedMove(BattleSystem *sys, int battler, int command) { (void)sys; BattleContext *ctx = sys ? BattleSystem_GetBattleContext(sys) : NULL; if (!ctx || !sStarted) return; { sPendRecSet[battler] = 1; sPendRecMove[battler] = command; } Emit(ctx, "\"type\":\"move_chosen\",\"battler\":%d,\"move_id\":%d,\"target\":%d,\"mega\":%s", battler, command, ctx->defender, ctx->megaEvolutionTriggered[battler] ? "true" : "false"); if (sRecord) { /* decisions also in stream via EmitRaw record mirror */ } }
void BattleEvents_OnSelectedCommand(BattleSystem *sys, int battler, int command) { (void)sys; BattleContext *ctx = sys ? BattleSystem_GetBattleContext(sys) : NULL; if (!ctx || !sStarted) return; Emit(ctx, "\"type\":\"move_chosen\",\"battler\":%d,\"move_id\":0,\"command\":%d,\"target\":%d,\"mega\":false", battler, command, ctx->defender); }
void BattleEvents_OnBagItem(BattleSystem *sys, int battler, int itemId) { BattleContext *ctx = sys ? BattleSystem_GetBattleContext(sys) : NULL; if (!ctx || !sStarted) return; RecordDecision(ctx, battler, "item", 0, 0, itemId); BattleDecisions_MarkDone(battler, BATTLE_DECISION_ITEM); Emit(ctx, "\"type\":\"item\",\"battler\":%d,\"item_id\":%d", battler, itemId); }
void BattleEvents_OnPartyResult(BattleSystem *sys, int battler, int command) { BattleContext *ctx = sys ? BattleSystem_GetBattleContext(sys) : NULL; if (!ctx || !sStarted) return; RecordDecision(ctx, battler, "switch", 0, command-1, 0); BattleDecisions_MarkDone(battler, BATTLE_DECISION_SWITCH); Emit(ctx, "\"type\":\"switch\",\"battler\":%d,\"species_id\":%d,\"party_slot\":%d", battler, ctx->battleMons[battler].species, command); }

int BattleEvents_TakePending(char *out, unsigned long cap) {
    if (!cap) return 0; unsigned long len = 0; out[0] = 0;
    len += snprintf(out + len, cap - len, "[");
    int first = 1, emitted = 0;
    for (int k = 0; k < sCount; k++) { const char *tmp = sQueue[(sHead + k) % MAX_EV];
        unsigned long need = strlen(tmp) + (first ? 0 : 1);
        if (len + need + 2 >= cap) break;
        len += snprintf(out + len, cap - len, "%s%s", first ? "" : ",", tmp); first = 0; emitted++; }
    snprintf(out + len, cap - len, "]");
    sHead = (sHead + emitted) % MAX_EV; sCount -= emitted; return 1;
}

// --- Decision queue ---
// Consumed decisions are only marked done (Peek skips them) and nothing removed them, so after
// MAX_DEC decisions in one process every new one was dropped: the command menu waited forever
// for a decision that never came (suite cases timing out late in a long-lived worker process and
// passing when rerun alone, soak battles stuck at the menu). Push drops the done entries first.
static void BattleDecisions_Compact(void) {
    int n = 0;
    for (int k = 0; k < sDecCount; k++) {
        BattleDecision d = sDec[(sDecHead + k) % MAX_DEC];
        if (!d.done) sDec[(sDecHead + n++) % MAX_DEC] = d;
    }
    sDecCount = n;
}
void BattleDecisions_Push(const BattleDecision *d) { BattleDecisions_Compact(); if (sDecCount < MAX_DEC) { sDec[(sDecHead + sDecCount) % MAX_DEC] = *d; sDecCount++; } }
int BattleDecisions_Peek(int battler, BattleDecision *out) { for (int k = 0; k < sDecCount; k++) { BattleDecision *d = &sDec[(sDecHead + k) % MAX_DEC]; if (d->battler == battler && !d->done) { *out = *d; return 1; } } return 0; }
int BattleDecisions_PeekAction(int battler, int action, BattleDecision *out) { for (int k = 0; k < sDecCount; k++) { BattleDecision *d = &sDec[(sDecHead + k) % MAX_DEC]; if (d->battler == battler && d->action == action && !d->done) { *out = *d; return 1; } } return 0; }
void BattleDecisions_MarkDone(int battler, int action) { for (int k = 0; k < sDecCount; k++) { BattleDecision *d = &sDec[(sDecHead + k) % MAX_DEC]; if (d->battler == battler && !d->done && d->action == action) { d->done = 1; return; } } }
void BattleDecisions_Complete(int battler) { for (int k = 0; k < sDecCount; k++) if (sDec[(sDecHead + k) % MAX_DEC].battler == battler) { for (int j = k; j + 1 < sDecCount; j++) sDec[(sDecHead + j) % MAX_DEC] = sDec[(sDecHead + j + 1) % MAX_DEC]; sDecCount--; return; } }
int BattleDecisions_Count(int battler) { int n = 0; for (int k = 0; k < sDecCount; k++) { BattleDecision *d = &sDec[(sDecHead + k) % MAX_DEC]; if (d->battler == battler && !d->done) n++; } return n; }
void BattleDecisions_Clear(int battler) { for (int k = 0; k < sDecCount; k++) { BattleDecision *d = &sDec[(sDecHead + k) % MAX_DEC]; if (d->battler == battler) d->done = 1; } BattleDecisions_Compact(); }
