#include "field_script_context.h"

#include <nitro.h>
#include <setjmp.h>
#include "vars_flags.h"
#include "field/field_system.h"
#include "map_object.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum FieldScriptState {
    SCRIPT_STATE_STOPPED,
    SCRIPT_STATE_RUNNING,
    SCRIPT_STATE_WAITING,
};

void ScriptContext_Init(ScriptContext *ctx, const ScrCmdFunc *cmdTable, u32 cmdTableSize)
{
    ctx->state = SCRIPT_STATE_STOPPED;
    ctx->scriptPtr = NULL;
    ctx->stackPointer = 0;
    ctx->shouldResume = NULL;
    ctx->cmdTable = cmdTable;
    ctx->cmdTableSize = cmdTableSize;

    u32 i;
    for (i = 0; i < NELEMS(ctx->data); i++) {
        ctx->data[i] = 0;
    }

    for (i = 0; i < NELEMS(ctx->stack); i++) {
        ctx->stack[i] = NULL;
    }

    ctx->task = NULL;
    ctx->scripts = NULL;
    ctx->scriptArchiveId = 0;
}

BOOL ScriptContext_Start(ScriptContext *ctx, const u8 *ptr)
{
    ctx->scriptPtr = ptr;
    ctx->state = SCRIPT_STATE_RUNNING;

    return TRUE;
}

// Debug-suite script coverage: with SIM_SCRIPT_COVERAGE=<file>, append one
// "<archive id> <offset>" line per script start (called by script_manager
// after it jumps to the entry offset, so the offset is the entry's, not the
// buffer base). The runner's coverage.py maps those to file:label.
// Off unless the env var is set.
void ScriptContext_LogCoverage(ScriptContext *ctx)
{
    static const char *coveragePath = NULL;
    static BOOL coverageChecked = FALSE;
    if (coverageChecked == FALSE) {
        coveragePath = getenv("SIM_SCRIPT_COVERAGE");
        coverageChecked = TRUE;
    }
    if (coveragePath != NULL && ctx->scripts != NULL && ctx->scriptPtr >= ctx->scripts) {
        FILE *coverageFile = fopen(coveragePath, "a");
        if (coverageFile != NULL) {
            fprintf(coverageFile, "%u %u\n", ctx->scriptArchiveId, (u32)(ctx->scriptPtr - ctx->scripts));
            fclose(coverageFile);
        }
    }
}

void ScriptContext_Pause(ScriptContext *ctx, ShouldResumeScriptFunc shouldResume)
{
    ctx->state = SCRIPT_STATE_WAITING;
    ctx->shouldResume = shouldResume;
}

void ScriptContext_Stop(ScriptContext *ctx)
{
    ctx->state = SCRIPT_STATE_STOPPED;
    ctx->scriptPtr = NULL;
}

void ScriptContext_SetTask(ScriptContext *ctx, FieldTask *task)
{
    ctx->task = task;
}

static BOOL ScriptContext_RunInner(ScriptContext *ctx);
BOOL ScriptContext_Run(ScriptContext *ctx)
{
    jmp_buf guard;
    void *old = VarsFlags_ScriptGuardSet(&guard);
    if (setjmp(guard)) {
        VarsFlags_ScriptGuardSet(old);
        ctx->state = SCRIPT_STATE_STOPPED;
        if (ctx->fieldSystem && ctx->fieldSystem->mapObjMan) MapObjectMan_UnpauseAllMovement(ctx->fieldSystem->mapObjMan); // the bad operation didn't run; control returns
        return FALSE;
    }
    BOOL result = ScriptContext_RunInner(ctx);
    VarsFlags_ScriptGuardSet(old);
    return result;
}

static BOOL ScriptContext_RunInner(ScriptContext *ctx)
{
    if (ctx->state == SCRIPT_STATE_STOPPED) {
        return FALSE;
    }

    switch (ctx->state) {
    case SCRIPT_STATE_STOPPED:
        // this branch is never taken due to the above check
        return FALSE;

    case SCRIPT_STATE_WAITING:
        if (ctx->shouldResume != NULL) {
            if (ctx->shouldResume(ctx) == TRUE) {
                ctx->state = SCRIPT_STATE_RUNNING;
            }
            return TRUE;
        }
        ctx->state = SCRIPT_STATE_RUNNING;
        // fallthrough

    case SCRIPT_STATE_RUNNING:
        while (TRUE) {
            if (ctx->scriptPtr == NULL) {
                ctx->state = SCRIPT_STATE_STOPPED;
                return FALSE;
            }
            u16 cmdCode = ScriptContext_ReadHalfWord(ctx);
            if (cmdCode >= ctx->cmdTableSize) {
                GF_ASSERT(FALSE);
                ctx->state = SCRIPT_STATE_STOPPED;
                return FALSE;
            }
            if (ctx->cmdTable[cmdCode](ctx) == TRUE) {
                break;
            }
        }
    }

    return TRUE;
}

static BOOL ScriptContext_Push(ScriptContext *ctx, const u8 *ptr)
{
    if (ctx->stackPointer + 1 >= SNELEMS(ctx->stack)) {
        return TRUE;
    }

    ctx->stack[ctx->stackPointer] = ptr;
    ctx->stackPointer++;

    return FALSE;
}

static const u8 *ScriptContext_Pop(ScriptContext *ctx)
{
    if (ctx->stackPointer == 0) {
        return NULL;
    }

    return ctx->stack[--ctx->stackPointer];
}

void ScriptContext_Jump(ScriptContext *ctx, const u8 *ptr)
{
    ctx->scriptPtr = ptr;
}

void ScriptContext_Call(ScriptContext *ctx, const u8 *ptr)
{
    ScriptContext_Push(ctx, ctx->scriptPtr);
    ctx->scriptPtr = ptr;
}

void ScriptContext_Return(ScriptContext *ctx)
{
    ctx->scriptPtr = ScriptContext_Pop(ctx);
}

u16 ScriptContext_ReadHalfWord(ScriptContext *ctx)
{
    u16 value = ScriptContext_ReadByte(ctx);
    value += ScriptContext_ReadByte(ctx) << 8;

    return value;
}

u32 ScriptContext_ReadWord(ScriptContext *ctx)
{
    u8 byte0 = ScriptContext_ReadByte(ctx);
    u8 byte1 = ScriptContext_ReadByte(ctx);
    u8 byte2 = ScriptContext_ReadByte(ctx);
    u8 byte3 = ScriptContext_ReadByte(ctx);
    u32 value = 0;

    value += byte3;
    value <<= 8;
    value += byte2;
    value <<= 8;
    value += byte1;
    value <<= 8;
    value += byte0;

    return value;
}
