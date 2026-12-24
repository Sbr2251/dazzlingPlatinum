#include "vars_flags.h"

#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>

#include "constants/savedata/save_table.h"

#include "savedata.h"

#ifdef SDK_PORT
#include <simulator/sim_headless.h>
#endif

#define GET_FLAG_BIT(flagID) (1 << (flagID % 8))

// TODO: where are these flags used, if ever?
static u8 sUnknownFlags[NUM_UNKNOWN_FLAGS / 8] = {};

int VarsFlags_SaveSize(void)
{
    return sizeof(VarsFlags);
}

void VarsFlags_Init(VarsFlags *varsFlags)
{
    memset(varsFlags, 0, sizeof(VarsFlags));
}

VarsFlags *SaveData_GetVarsFlags(SaveData *saveData)
{
    return SaveData_SaveTable(saveData, SAVE_TABLE_ENTRY_VARS_FLAGS);
}

BOOL VarsFlags_CheckFlag(VarsFlags *varsFlags, u16 flagID)
{
    u8 *flagChunk = VarsFlags_GetFlagChunk(varsFlags, flagID);
    return flagChunk && *flagChunk & GET_FLAG_BIT(flagID);
}

void VarsFlags_SetFlag(VarsFlags *varsFlags, u16 flagID)
{
    u8 *flagChunk = VarsFlags_GetFlagChunk(varsFlags, flagID);
    if (flagChunk) {
        *flagChunk |= GET_FLAG_BIT(flagID);
    }
}

void VarsFlags_ClearFlag(VarsFlags *varsFlags, u16 flagID)
{
    u8 *flagChunk = VarsFlags_GetFlagChunk(varsFlags, flagID);
    if (flagChunk) {
        *flagChunk &= 0xFF ^ GET_FLAG_BIT(flagID);
    }
}

BOOL VarsFlags_FlagIDValid(u16 flagID)
{
    return flagID < NUM_FLAGS
        || (flagID >= VARS_START && flagID - VARS_START < NUM_UNKNOWN_FLAGS);
}

BOOL VarsFlags_VarIDValid(u16 varID)
{
    return varID >= VARS_START && varID < VARS_END;
}

static jmp_buf *sScriptGuard;
void VarsFlags_InvalidID(const char *kind, unsigned long id)
{
    char message[224];
    snprintf(message, sizeof(message),
             "Invalid %s id %lu: it has no storage, so nothing was read or written.",
             kind, id);
    fprintf(stderr, "%s\n", message);
    fflush(stderr);
#ifndef PM_RELEASE_BUILD
#ifdef SDK_PORT
    SIM_Headless_AssertFail(__FILE__, __LINE__, message);
#endif
    abort();
#else
    // No writable dummy: unwind to the script executor, which stops the script. Operands
    // resolve before a command's side effects or callback scheduling, so nothing ran.
    if (sScriptGuard) {
        longjmp(*sScriptGuard, 1);
    }
    // Outside a script the caller handles NULL and does nothing.
#endif
}

void *VarsFlags_ScriptGuardSet(void *guard) { void *old = sScriptGuard; sScriptGuard = guard; return old; }

// Flag 0 means no flag and keeps its NULL chunk, which every caller here already handles.
// The declaration list runs well past the saved array, and the transient flags share their
// numbers with the first variables, so anything in the gaps stops the game instead of landing
// in a neighbouring entry.
u8 *VarsFlags_GetFlagChunk(VarsFlags *varsFlags, u16 flagID)
{
    if (flagID == 0) {
        return NULL;
    } else if (flagID < NUM_FLAGS) {
        return &varsFlags->flags[flagID / 8];
    } else if (flagID >= VARS_START && flagID - VARS_START < NUM_UNKNOWN_FLAGS) {
        return &(sUnknownFlags[(flagID - VARS_START) / 8]);
    } else {
        VarsFlags_InvalidID("flag", flagID);
        return NULL;
    }
}

// Callers dereference this without checking, so an id outside the saved variables stops the
// game here rather than becoming a NULL or a walk into the flags that follow the variables.
u16 *VarsFlags_GetVarAddress(VarsFlags *varsFlags, u16 varID)
{
    if (!VarsFlags_VarIDValid(varID)) {
        VarsFlags_InvalidID("variable", varID);
        return NULL;
    }
    return &varsFlags->vars[varID - VARS_START];
}
