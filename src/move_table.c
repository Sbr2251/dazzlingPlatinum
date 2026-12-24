#include "move_table.h"

#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/moves.h"

#include "narc.h"

#include "res/moves/move_trait_table.h"

static void LoadMoveEntry(int move, MoveTable *entry);

void MoveTable_Load(void *buf)
{
    // Every move is its own archive member, so the table reads record by
    // record with the record size as the buffer capacity, rather than
    // leaning on the record size matching the archive padding.
    MoveTable *table = buf;

    for (int move = 0; move < MAX_MOVES; move++) {
        LoadMoveEntry(move, &table[move]);
    }
}

u32 MoveTable_Traits(int move)
{
    if (move < 0 || move >= MAX_MOVES) {
        return 0;
    }
    return sMoveTraitTable[move];
}

u32 MoveTable_LoadParam(int move, enum MoveAttribute param)
{
    MoveTable moveData;

    LoadMoveEntry(move, &moveData);
    return MoveTable_Get(&moveData, param);
}

u8 MoveTable_CalcMaxPP(u16 move, u8 ppUps)
{
    if (ppUps > 3) {
        ppUps = 3;
    }

    u8 pp = MoveTable_LoadParam(move, MOVEATTRIBUTE_PP);
    pp += (pp * 20 * ppUps) / 100;

    return pp;
}

u32 MoveTable_Get(MoveTable *entry, enum MoveAttribute param)
{
    u32 result;

    switch (param) {
    case MOVEATTRIBUTE_EFFECT:
        result = entry->effect;
        break;
    case MOVEATTRIBUTE_CLASS:
        result = entry->class;
        break;
    case MOVEATTRIBUTE_POWER:
        result = entry->power;
        break;
    case MOVEATTRIBUTE_TYPE:
        result = entry->type;
        break;
    case MOVEATTRIBUTE_ACCURACY:
        result = entry->accuracy;
        break;
    case MOVEATTRIBUTE_PP:
        result = entry->pp;
        break;
    case MOVEATTRIBUTE_EFFECT_CHANCE:
        result = entry->effectChance;
        break;
    case MOVEATTRIBUTE_RANGE:
        result = entry->range;
        break;
    case MOVEATTRIBUTE_PRIORTY:
        result = entry->priority;
        break;
    case MOVEATTRIBUTE_FLAGS:
        result = entry->flags;
        break;
    case MOVEATTRIBUTE_CONTEST_EFFECT:
        result = entry->contest.effect;
        break;
    case MOVEATTRIBUTE_CONTEST_TYPE:
        result = entry->contest.type;
        break;
    }

    return result;
}

static void LoadMoveEntry(int move, MoveTable *entry)
{
    u32 size = NARC_GetMemberSizeByIndexPair(NARC_INDEX_POKETOOL__WAZA__PL_WAZA_TBL, move);

    if (size != sizeof(*entry)) {
        fprintf(stderr, "[narc] content error: move %d record holds %u bytes, not %zu\n",
            move, size, sizeof(*entry));
        abort();
    }
    NARC_ReadWholeMemberByIndexPairWithCapacity(entry, sizeof(*entry),
        NARC_INDEX_POKETOOL__WAZA__PL_WAZA_TBL, move);
}
