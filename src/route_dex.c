// Route Dex backend: the generated route table, the progress block in the save, and the
// visited / wild-encounter bookkeeping (see include/route_dex.h for the contract).
//
// Route table: include/generated/route_dex_table.h, written by tools/route_dex/gen_route_dex.py
// from res/field/maps/*/encounters.json (the species rules and the browse order are documented
// there). static_checks.py flags the header when it is stale.
//
// Save storage. The progress does NOT live in a new SaveTableEntry. The normal block (0xCF2C
// bytes, 13 sectors' worth) and the box block (0x121E4, 19) fill all SAVE_PAGE_MAX (32) sectors of
// a save half: SaveBlockInfo_Init asserts totalSectors <= 32, so the normal block can grow by at
// most 212 bytes, and the progress needs far more. Worse, the box block is stored right after the
// normal block (flash offset = body offset 0xCF2C, not sector aligned) and each block's footer
// sits at its end, so any growth moves the normal footer and the whole box block: every existing
// save, and every save exported to an emulator or a cartridge, would fail SaveBlockFooter_Validate
// and load as "no save". Like the rest of the hack (the Pokedex keeps species 505+ in spare bits,
// story state in spare vars/flags) the vanilla layout is left untouched. The block
// lives in a page of the 512 KB flash that nothing uses: the extra-save area holds the Hall of
// Fame (pages 32-34), the Battle Hall records (35) and the battle videos (36-43), mirrored at
// +64 (96-107); pages 44-63 / 108-127 are free. Route Dex uses page 63 with a copy in page 127,
// each with a counter and a CRC (the newer valid copy wins), plus the owner's trainer ID so that
// a main save replaced by another game never shows someone else's progress.
// It is loaded with the main save (SaveData_Init / SaveData_Load), cleared for a new game
// (SaveData_Clear), and written inside the same save transaction as the normal block
// (SaveDataState_End), so it is exactly as current as the save it belongs to. Export, import and
// the save switcher copy the whole 512 KB image, so they carry it; a DS or an emulator ignores
// the page. An older save has no valid copy there and loads with an empty block.
//
// Per map header ID, one u32 word: bits 0-23 the encountered tiles (bit = the tile's save bit,
// fixed per species by tools/route_dex/route_dex_bits.json), bit 24 visited, bits 25-29 the
// filled count last shown by the route-entry banner plus one (0 = never shown).
#include "route_dex.h"

#include <stddef.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/savedata/save_table.h"
#include "constants/fieldmap.h"
#include "generated/species.h"

#include "alpha_pokemon.h"
#include "field_battle_data_transfer.h"
#include "math_util.h"
#include "party.h"
#include "pokedex.h"
#include "pokemon.h"
#include "save_player.h"
#include "savedata.h"
#include "savedata/save_table.h"
#include "trainer_info.h"

typedef struct RouteDexTableTile {
    u16 species;
    u8 timeMark;
    u8 bit;
} RouteDexTableTile;

typedef struct RouteDexTableRoute {
    u16 mapHeaderID;
    u16 firstTile;
    u8 numTiles;
} RouteDexTableRoute;

#include "generated/route_dex_table.h"

#define RD_SAVE_MAGIC        0x58454452 // "RDEX"
#define RD_SAVE_VERSION      1
#define RD_SAVE_SLOTS        1008 // map header IDs
#define RD_SAVE_PAGE_PRIMARY (SAVE_PAGE_MAX + 31) // flash page 63
#define RD_SAVE_PAGE_BACKUP  (RD_SAVE_PAGE_PRIMARY + 64) // flash page 127
#define RD_WORD_VISITED      (1u << 24)
#define RD_WORD_SHOWN_SHIFT  25
#define RD_WORD_SHOWN_MASK   (0x1Fu << RD_WORD_SHOWN_SHIFT)

typedef struct RouteDexSave {
    u32 magic;
    u16 version;
    u16 numSlots;
    u32 ownerID;
    u32 counter;
    u32 words[RD_SAVE_SLOTS];
    u16 reserved;
    u16 checksum; // CRC16 of everything before it
} RouteDexSave;

typedef char RouteDexSaveFitsPage[(sizeof(RouteDexSave) <= SAVE_SECTOR_SIZE) ? 1 : -1];
typedef char RouteDexSaveLayout[(sizeof(RouteDexSave) == SAVE_LAYOUT_ROUTE_DEX_SIZE && RD_SAVE_PAGE_PRIMARY == SAVE_LAYOUT_ROUTE_DEX_PAGE && RD_SAVE_PAGE_BACKUP == SAVE_LAYOUT_ROUTE_DEX_PAGE + BACKUP_SECTOR_START && offsetof(RouteDexSave, words) == 16 && offsetof(RouteDexSave, checksum) == 4050) ? 1 : -1];
typedef char RouteDexSlotsCoverMaps[(MAP_HEADER_COUNT <= RD_SAVE_SLOTS) ? 1 : -1];
typedef char RouteDexTilesFit[(ROUTE_DEX_TABLE_MAX_TILES <= ROUTE_DEX_MAX_SPECIES) ? 1 : -1];
typedef char RouteDexMaskFits[(ROUTE_DEX_MAX_SPECIES <= 24) ? 1 : -1];

static RouteDexSave sRouteDexSave;

// ------------------------------------------------------------------ route table

int RouteDex_NumRoutes(void)
{
    return ROUTE_DEX_TABLE_NUM_ROUTES;
}

u16 RouteDex_RouteMapHeader(int routeIndex)
{
    if (routeIndex < 0 || routeIndex >= ROUTE_DEX_TABLE_NUM_ROUTES) {
        return 0;
    }

    return sRouteDexRoutes[routeIndex].mapHeaderID;
}

int RouteDex_RouteIndex(u16 mapHeaderID)
{
    for (int i = 0; i < ROUTE_DEX_TABLE_NUM_ROUTES; i++) {
        if (sRouteDexRoutes[i].mapHeaderID == mapHeaderID) {
            return i;
        }
    }

    return -1;
}

static const RouteDexTableRoute *FindRoute(u16 mapHeaderID)
{
    int index = RouteDex_RouteIndex(mapHeaderID);
    return index >= 0 ? &sRouteDexRoutes[index] : NULL;
}

// ------------------------------------------------------------------ progress words

static u32 *Word(SaveData *saveData, u16 mapHeaderID)
{
    (void)saveData; // one save per process: the block belongs to SaveData_Ptr()'s save
    return mapHeaderID < RD_SAVE_SLOTS ? &sRouteDexSave.words[mapHeaderID] : NULL;
}

void RouteDex_MarkVisited(SaveData *saveData, u16 mapHeaderID)
{
    u32 *word = Word(saveData, mapHeaderID);

    if (word != NULL && FindRoute(mapHeaderID) != NULL) {
        *word |= RD_WORD_VISITED;
    }
}

BOOL RouteDex_IsVisited(SaveData *saveData, u16 mapHeaderID)
{
    u32 *word = Word(saveData, mapHeaderID);
    return word != NULL && FindRoute(mapHeaderID) != NULL && (*word & RD_WORD_VISITED) != 0;
}

void RouteDex_RecordWildEncounter(SaveData *saveData, u16 mapHeaderID, u16 species)
{
    const RouteDexTableRoute *route = FindRoute(mapHeaderID);
    u32 *word = Word(saveData, mapHeaderID);

    if (route == NULL || word == NULL) {
        return;
    }

    for (int i = 0; i < route->numTiles; i++) {
        const RouteDexTableTile *tile = &sRouteDexTiles[route->firstTile + i];

        if (tile->species == species) {
            *word |= (1u << tile->bit) | RD_WORD_VISITED;
            return;
        }
    }
}

BOOL RouteDex_FillCard(SaveData *saveData, u16 mapHeaderID, RouteDexCard *out)
{
    const RouteDexTableRoute *route = FindRoute(mapHeaderID);
    u32 *word = Word(saveData, mapHeaderID);

    memset(out, 0, sizeof(*out));
    out->mapHeaderID = mapHeaderID;

    if (route == NULL || word == NULL) {
        return FALSE;
    }

    const Pokedex *pokedex = SaveData_GetPokedex(saveData);

    out->visited = (*word & RD_WORD_VISITED) != 0;
    out->numTiles = route->numTiles;

    for (int i = 0; i < route->numTiles; i++) {
        const RouteDexTableTile *tile = &sRouteDexTiles[route->firstTile + i];
        RouteDexTile *dst = &out->tiles[i];

        dst->species = tile->species;
        dst->timeMark = tile->timeMark;

        if (*word & (1u << tile->bit)) {
            dst->state = ROUTE_DEX_TILE_FILLED;
            out->numFilled++;
        } else if (Pokedex_HasSeenSpecies(pokedex, tile->species)) {
            dst->state = ROUTE_DEX_TILE_HOLLOW;
        } else {
            dst->state = ROUTE_DEX_TILE_DARK;
        }
    }

    return TRUE;
}

static int NumFilled(const RouteDexTableRoute *route, u32 word)
{
    int filled = 0;

    for (int i = 0; i < route->numTiles; i++) {
        if (word & (1u << sRouteDexTiles[route->firstTile + i].bit)) {
            filled++;
        }
    }

    return filled;
}

BOOL RouteDex_ShouldShowOnEntry(SaveData *saveData, u16 mapHeaderID)
{
    const RouteDexTableRoute *route = FindRoute(mapHeaderID);
    u32 *word = Word(saveData, mapHeaderID);

    if (route == NULL || word == NULL) {
        return FALSE;
    }

    u32 shown = (*word & RD_WORD_SHOWN_MASK) >> RD_WORD_SHOWN_SHIFT;
    return shown == 0 || (int)shown - 1 != NumFilled(route, *word);
}

void RouteDex_MarkShownOnEntry(SaveData *saveData, u16 mapHeaderID)
{
    const RouteDexTableRoute *route = FindRoute(mapHeaderID);
    u32 *word = Word(saveData, mapHeaderID);

    if (route == NULL || word == NULL) {
        return;
    }

    u32 shown = (u32)NumFilled(route, *word) + 1;
    *word = (*word & ~RD_WORD_SHOWN_MASK) | (shown << RD_WORD_SHOWN_SHIFT);
}

int RouteDex_NumVisited(SaveData *saveData)
{
    int visited = 0;

    for (int i = 0; i < ROUTE_DEX_TABLE_NUM_ROUTES; i++) {
        if (RouteDex_IsVisited(saveData, sRouteDexRoutes[i].mapHeaderID)) {
            visited++;
        }
    }

    return visited;
}

// ------------------------------------------------------------------ wild encounter hook

void RouteDex_OnBattleStart(SaveData *saveData, u16 mapHeaderID, const struct FieldBattleDTO *dto)
{
    const u32 notWild = BATTLE_TYPE_TRAINER | BATTLE_TYPE_LINK | BATTLE_TYPE_FRONTIER
        | BATTLE_TYPE_PAL_PARK | BATTLE_TYPE_CATCH_TUTORIAL | BATTLE_TYPE_DEBUG;
    static const int enemies[] = { BATTLER_ENEMY_1, BATTLER_ENEMY_2 };

    if (dto == NULL || (dto->battleType & notWild) != 0 || FindRoute(mapHeaderID) == NULL) {
        return;
    }

    // Alphas never show on a card and never fill one in. The card itself comes only from
    // encounters.json (route_dex_table.h), so a pool species the route doesn't list was
    // already safe -- but one it does list, like a Route 218 Mawile, would have filled its
    // tile off the Alpha battle. This hook runs before the BattleSystem exists, so it reads
    // BATTLE_STATUS_ALPHA off the DTO instead of calling AlphaBattle_IsActive.
    if (dto->battleStatusMask & BATTLE_STATUS_ALPHA) {
        return;
    }

    // A wild party holds only the battlers (one, or two in a double)
    for (int e = 0; e < (int)NELEMS(enemies); e++) {
        const Party *party = dto->parties[enemies[e]];
        int count = party != NULL ? Party_GetCurrentCount(party) : 0;

        for (int slot = 0; slot < count; slot++) {
            Pokemon *mon = Party_GetPokemonBySlotIndex(party, slot);
            u16 species = (u16)Pokemon_GetValue(mon, MON_DATA_SPECIES, NULL);

            if (species != SPECIES_NONE && species != SPECIES_EGG) {
                RouteDex_RecordWildEncounter(saveData, mapHeaderID, species);
            }
        }
    }
}

// ------------------------------------------------------------------ save block

static u32 OwnerID(SaveData *saveData)
{
    return TrainerInfo_ID(SaveData_GetTrainerInfo(saveData));
}

static u16 Checksum(const RouteDexSave *block)
{
    return CalcCRC16Checksum(block, offsetof(RouteDexSave, checksum));
}

static BOOL ReadCopy(int page, RouteDexSave *dst)
{
    if (!SaveData_CardLoad(page * SAVE_SECTOR_SIZE, dst, sizeof(*dst))) {
        return FALSE;
    }

    return dst->magic == RD_SAVE_MAGIC && dst->version == RD_SAVE_VERSION
        && dst->numSlots == RD_SAVE_SLOTS && dst->checksum == Checksum(dst);
}

void RouteDex_SaveData_Clear(void)
{
    memset(&sRouteDexSave, 0, sizeof(sRouteDexSave));
}

void RouteDex_SaveData_Load(SaveData *saveData)
{
    static RouteDexSave copies[2];
    BOOL valid[2];
    u32 owner = OwnerID(saveData);

    valid[0] = ReadCopy(RD_SAVE_PAGE_PRIMARY, &copies[0]) && copies[0].ownerID == owner;
    valid[1] = ReadCopy(RD_SAVE_PAGE_BACKUP, &copies[1]) && copies[1].ownerID == owner;

    RouteDex_SaveData_Clear();

    if (valid[0] && (!valid[1] || (s32)(copies[0].counter - copies[1].counter) >= 0)) {
        sRouteDexSave = copies[0];
    } else if (valid[1]) {
        sRouteDexSave = copies[1];
    }
}

static void RouteDex_MakeSaveCopy(SaveData *saveData, RouteDexSave *copy)
{
    *copy = sRouteDexSave;
    copy->magic = RD_SAVE_MAGIC;
    copy->version = RD_SAVE_VERSION;
    copy->numSlots = RD_SAVE_SLOTS;
    copy->ownerID = OwnerID(saveData);
    copy->counter++;
    copy->reserved = 0;
    copy->checksum = Checksum(copy);
}

BOOL RouteDex_SaveData_Write(SaveData *saveData)
{
    RouteDex_MakeSaveCopy(saveData, &sRouteDexSave);

    BOOL ok = SaveData_CardSave(RD_SAVE_PAGE_PRIMARY * SAVE_SECTOR_SIZE, &sRouteDexSave, sizeof(sRouteDexSave));
    ok &= SaveData_CardSave(RD_SAVE_PAGE_BACKUP * SAVE_SECTOR_SIZE, &sRouteDexSave, sizeof(sRouteDexSave));
    return ok;
}

void RouteDex_SaveData_WriteImage(SaveData *saveData, u8 *image, u32 imageSize)
{
    RouteDexSave copy;
    RouteDex_MakeSaveCopy(saveData, &copy);
    if ((u32)(RD_SAVE_PAGE_BACKUP * SAVE_SECTOR_SIZE) + sizeof(copy) <= imageSize) {
        memcpy(image + RD_SAVE_PAGE_PRIMARY * SAVE_SECTOR_SIZE, &copy, sizeof(copy));
        memcpy(image + RD_SAVE_PAGE_BACKUP * SAVE_SECTOR_SIZE, &copy, sizeof(copy));
    }
}
