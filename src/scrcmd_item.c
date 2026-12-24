#include "scrcmd_item.h"

#include <nitro.h>
#include <string.h>

#include "constants/heap.h"

#include "field/field_system.h"

#include "bag.h"
#include "field_script_context.h"
#include "inlines.h"
#include "daycare_save.h"
#include "item.h"
#include "party.h"
#include "pc_boxes.h"
#include "pokemon.h"
#include "savedata/save_table.h"
#include "unk_0205DFC4.h"

BOOL ScrCmd_AddItem(ScriptContext *ctx)
{
    FieldSystem *fieldSystem = ctx->fieldSystem;
    u16 item = ScriptContext_GetVar(ctx);
    u16 count = ScriptContext_GetVar(ctx);
    u16 *destVar = ScriptContext_GetVarPointer(ctx);

    *destVar = Bag_TryAddItem(SaveData_GetBag(fieldSystem->saveData), item, count, HEAP_ID_FIELD1);
    return FALSE;
}

BOOL ScrCmd_RemoveItem(ScriptContext *ctx)
{
    FieldSystem *fieldSystem = ctx->fieldSystem;
    u16 item = ScriptContext_GetVar(ctx);
    u16 count = ScriptContext_GetVar(ctx);
    u16 *destVar = ScriptContext_GetVarPointer(ctx);

    *destVar = Bag_TryRemoveItem(SaveData_GetBag(fieldSystem->saveData), item, count, HEAP_ID_FIELD1);
    return FALSE;
}

BOOL ScrCmd_CanFitItem(ScriptContext *ctx)
{
    FieldSystem *fieldSystem = ctx->fieldSystem;
    u16 item = ScriptContext_GetVar(ctx);
    u16 count = ScriptContext_GetVar(ctx);
    u16 *destVar = ScriptContext_GetVarPointer(ctx);

    *destVar = Bag_CanFitItem(SaveData_GetBag(fieldSystem->saveData), item, count, HEAP_ID_FIELD1);
    return FALSE;
}

BOOL ScrCmd_CheckItem(ScriptContext *ctx)
{
    FieldSystem *fieldSystem = ctx->fieldSystem;
    u16 item = ScriptContext_GetVar(ctx);
    u16 count = ScriptContext_GetVar(ctx);
    u16 *destVar = ScriptContext_GetVarPointer(ctx);

    *destVar = Bag_CanRemoveItem(SaveData_GetBag(fieldSystem->saveData), item, count, HEAP_ID_FIELD2);
    return FALSE;
}

BOOL ScrCmd_GetItemQuantity(ScriptContext *ctx)
{
    FieldSystem *fieldSystem = ctx->fieldSystem;
    u16 item = ScriptContext_GetVar(ctx);
    u16 *destVar = ScriptContext_GetVarPointer(ctx);

    *destVar = Bag_GetItemQuantity(SaveData_GetBag(fieldSystem->saveData), item, HEAP_ID_FIELD2);
    return FALSE;
}

BOOL ScrCmd_IsItemTMHM(ScriptContext *ctx)
{
    FieldSystem *fieldSystem = ctx->fieldSystem;
    u16 item = ScriptContext_GetVar(ctx);
    u16 *destVar = ScriptContext_GetVarPointer(ctx);

    *destVar = Item_IsTMHM(item);
    return FALSE;
}

BOOL ScrCmd_GetItemPocket(ScriptContext *ctx)
{
    FieldSystem *fieldSystem = ctx->fieldSystem;
    u16 item = ScriptContext_GetVar(ctx);
    u16 *pocket = ScriptContext_GetVarPointer(ctx);

    *pocket = (u16)Item_LoadParam(item, ITEM_PARAM_FIELD_POCKET, HEAP_ID_FIELD2);
    return FALSE;
}

BOOL ScrCmd_Dummy081(ScriptContext *ctx)
{
    return FALSE;
}

BOOL ScrCmd_Dummy082(ScriptContext *ctx)
{
    return FALSE;
}

// A unique reward counts as owned wherever it is: in the bag, or held by a Pokemon in the
// party, a box or the daycare. Giving a second one because the first is held would duplicate it.
static BOOL ItemAlreadyOwned(SaveData *saveData, u16 item)
{
    Party *party = SaveData_GetParty(saveData);
    PCBoxes *boxes = SaveData_GetPCBoxes(saveData);
    Daycare *daycare = SaveData_GetDaycare(saveData);

    if (Bag_GetItemQuantity(SaveData_GetBag(saveData), item, HEAP_ID_FIELD1) > 0) {
        return TRUE;
    }
    for (int i = 0; i < Party_GetCurrentCount(party); i++) {
        if (Pokemon_GetValue(Party_GetPokemonBySlotIndex(party, i), MON_DATA_HELD_ITEM, NULL) == item) {
            return TRUE;
        }
    }
    for (int box = 0; box < MAX_PC_BOXES; box++) {
        for (int slot = 0; slot < MAX_MONS_PER_BOX; slot++) {
            if (PCBoxes_GetBoxMonData(boxes, box, slot, MON_DATA_HELD_ITEM, NULL) == item) {
                return TRUE;
            }
        }
    }
    for (int i = 0; i < NUM_DAYCARE_MONS; i++) {
        if (BoxPokemon_GetValue(DaycareMon_GetBoxMon(Daycare_GetDaycareMon(daycare, i)), MON_DATA_HELD_ITEM, NULL) == item) {
            return TRUE;
        }
    }
    return FALSE;
}

static int UniquePairNeeded(SaveData *saveData, u16 first, u16 second, u16 *items, u16 *counts)
{
    u16 wanted[2];
    int numItems = 0;

    wanted[0] = first;
    wanted[1] = second;
    for (int i = 0; i < 2; i++) {
        if (wanted[i] != ITEM_NONE && (i == 0 || wanted[i] != wanted[0])
            && ItemAlreadyOwned(saveData, wanted[i]) == FALSE) {
            items[numItems] = wanted[i];
            counts[numItems] = 1;
            numItems++;
        }
    }
    return numItems;
}

BOOL ScrCmd_CanFitUniqueItemPair(ScriptContext *ctx)
{
    SaveData *saveData = ctx->fieldSystem->saveData;
    u16 first = ScriptContext_GetVar(ctx);
    u16 second = ScriptContext_GetVar(ctx);
    u16 *destVar = ScriptContext_GetVarPointer(ctx);
    u16 items[2], counts[2];
    int numItems = UniquePairNeeded(saveData, first, second, items, counts);

    *destVar = Bag_CanFitItems(SaveData_GetBag(saveData), items, counts, numItems, HEAP_ID_FIELD1);
    return FALSE;
}

BOOL ScrCmd_AddUniqueItemPair(ScriptContext *ctx)
{
    SaveData *saveData = ctx->fieldSystem->saveData;
    u16 first = ScriptContext_GetVar(ctx);
    u16 second = ScriptContext_GetVar(ctx);
    u16 *destVar = ScriptContext_GetVarPointer(ctx);
    u16 items[2], counts[2];
    int numItems = UniquePairNeeded(saveData, first, second, items, counts);

    if (!Bag_TryAddItems(SaveData_GetBag(saveData), items, counts, numItems, HEAP_ID_FIELD1)) {
        *destVar = FALSE;
        return FALSE;
    }
    // TRUE plus a bit per item actually granted, so receipts don't announce preowned stones.
    *destVar = TRUE;
    for (int i = 0; i < numItems; i++) {
        *destVar |= items[i] == first ? 2 : 4;
    }
    return FALSE;
}
