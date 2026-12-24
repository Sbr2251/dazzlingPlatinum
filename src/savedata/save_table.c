#include "savedata/save_table.h"

#include <nitro.h>
#include <stddef.h>
#include <string.h>

#include "bag.h"
#include "ball_seal_info.h"
#include "battle_frontier_save.h"
#include "battle_hall_win_records.h"
#include "battle_regulation.h"
#include "chatot_cry.h"
#include "daycare_save.h"
#include "easy_chat_words.h"
#include "field_overworld_state.h"
#include "game_records.h"
#include "global_trade.h"
#include "hall_of_fame_entries.h"
#include "journal.h"
#include "link_contest_records.h"
#include "mail.h"
#include "mystery_gift.h"
#include "pal_pad.h"
#include "pal_park_transfers.h"
#include "party.h"
#include "pc_boxes.h"
#include "poffin.h"
#include "pokedex.h"
#include "poketch.h"
#include "rankings.h"
#include "record_mixed_rng.h"
#include "ribbon_save_data.h"
#include "save_player.h"
#include "savedata.h"
#include "savedata_misc.h"
#include "special_encounter.h"
#include "system_data.h"
#include "trainer_case_save_data.h"
#include "underground.h"
#include "unk_020298BC.h"
#include "unk_0202E2CC.h"
#include "unk_0202F1D4.h"
#include "unk_02030CE8.h"
#include "vars_flags.h"
#include "wifi_history_save_data.h"
#include "wifi_list.h"
#include "struct_defs/wi_fi_list.h"
#include "wifi_plaza_question_data.h"

// An existing save is these structs exactly as the compiler lays them out, so a size or offset
// that moves breaks the build here rather than making old saves look corrupt at run time. The
// runtime check in savedata.c then covers what the compiler cannot see: which entry goes where,
// the padding between entries, both footers and the extra pages.
typedef char SaveLayoutCheck_System[(sizeof(SystemData) == 92) ? 1 : -1];
typedef char SaveLayoutCheck_Player[(sizeof(PlayerSave) == 44) ? 1 : -1];
typedef char SaveLayoutCheck_PartyEntry[(sizeof(Party) == 1424) ? 1 : -1];
typedef char SaveLayoutCheck_BagEntry[(sizeof(Bag) == 1908) ? 1 : -1];
typedef char SaveLayoutCheck_VarsFlagsEntry[(sizeof(VarsFlags) == 940) ? 1 : -1];
typedef char SaveLayoutCheck_Poketch[(sizeof(Poketch) == 280) ? 1 : -1];
typedef char SaveLayoutCheck_FieldPlayer[(sizeof(FieldOverworldState) == 160) ? 1 : -1];
typedef char SaveLayoutCheck_PokedexEntry[(sizeof(Pokedex) == 804) ? 1 : -1];
typedef char SaveLayoutCheck_DaycareEntry[(sizeof(Daycare) == 480) ? 1 : -1];
typedef char SaveLayoutCheck_PalPad[(sizeof(PalPad) * PAL_PAD_ENTRIES == 2176) ? 1 : -1];
typedef char SaveLayoutCheck_Misc[(sizeof(MiscSaveBlock) == 1932) ? 1 : -1];
typedef char SaveLayoutCheck_FieldObjects[(sizeof(FieldOverworldSave) == 5120) ? 1 : -1];
typedef char SaveLayoutCheck_Underground[(sizeof(Underground) == 2484) ? 1 : -1];
typedef char SaveLayoutCheck_Regulation[(sizeof(BattleRegulationData) == 32) ? 1 : -1];
typedef char SaveLayoutCheck_ImageClips[(sizeof(ImageClips) == 2100) ? 1 : -1];
typedef char SaveLayoutCheck_Mailbox[(sizeof(Mailbox) == 1120) ? 1 : -1];
typedef char SaveLayoutCheck_Poffins[(sizeof(PoffinCase) == 800) ? 1 : -1];
typedef char SaveLayoutCheck_MixedRNG[(sizeof(RecordMixedRNG) * RECORD_MIXED_RNG_MAX == 264) ? 1 : -1];
typedef char SaveLayoutCheck_Journal[(sizeof(JournalEntry) * MAX_JOURNAL_ENTRIES == 1120) ? 1 : -1];
typedef char SaveLayoutCheck_TrainerCase[(sizeof(TrainerCaseSaveData) == 1568) ? 1 : -1];
typedef char SaveLayoutCheck_GameRecordsEntry[(sizeof(GameRecords) == 444) ? 1 : -1];
typedef char SaveLayoutCheck_SealCaseEntry[(sizeof(SealCase) == 368) ? 1 : -1];
typedef char SaveLayoutCheck_Chatot[(sizeof(ChatotCry) == 1004) ? 1 : -1];
typedef char SaveLayoutCheck_Frontier[(sizeof(BattleFrontierSave) == 5672) ? 1 : -1];
typedef char SaveLayoutCheck_Ribbons[(RIBBONS_SAVE_SIZE == 14) ? 1 : -1];
typedef char SaveLayoutCheck_Encounters[(sizeof(SpecialEncounter) == 340) ? 1 : -1];
typedef char SaveLayoutCheck_GlobalTrade[(sizeof(GlobalTrade) == 248) ? 1 : -1];
typedef char SaveLayoutCheck_TVBroadcast[(sizeof(TVBroadcast) == 3016) ? 1 : -1];
typedef char SaveLayoutCheck_Rankings[(sizeof(Rankings) == 3744) ? 1 : -1];
typedef char SaveLayoutCheck_WiFiList[(sizeof(WiFiList) == 2240) ? 1 : -1];
typedef char SaveLayoutCheck_WiFiHistory[(sizeof(WiFiHistory) == 4088) ? 1 : -1];
typedef char SaveLayoutCheck_MysteryGift[(sizeof(MysteryGift) == 4904) ? 1 : -1];
typedef char SaveLayoutCheck_PalPark[(sizeof(MigratedPokemon) == 1672) ? 1 : -1];
typedef char SaveLayoutCheck_LinkContest[(sizeof(LinkContestRecords) == 40) ? 1 : -1];
typedef char SaveLayoutCheck_EasyChat[(sizeof(UnlockedEasyChatWords) == 8) ? 1 : -1];
typedef char SaveLayoutCheck_Email[(sizeof(UnkStruct_02030CEC) == 64) ? 1 : -1];
typedef char SaveLayoutCheck_WiFiPlaza[(sizeof(WiFiPlazaQuestion) == 8) ? 1 : -1];
typedef char SaveLayoutCheck_PCBoxesEntry[(sizeof(PCBoxes) == 74184) ? 1 : -1];
typedef char SaveLayoutCheck_HallOfFameEntry[(sizeof(HallOfFame) == 10928) ? 1 : -1];
typedef char SaveLayoutCheck_BattleHallEntry[(sizeof(BattleHallWinRecords) == 3732) ? 1 : -1];
typedef char SaveLayoutCheck_RecordingEntry[(sizeof(BattleRecording) == 7504) ? 1 : -1];
typedef char SaveLayoutCheck_SpeciesCount[(MAX_SPECIES == 621) ? 1 : -1];
typedef char SaveLayoutCheck_SealCount[(SEAL_ID_MAX == 81) ? 1 : -1];
typedef char SaveLayoutCheck_BlockFooter[(sizeof(SaveBlockFooter) == 20 && offsetof(SaveBlockFooter, saveCounter) == 0 && offsetof(SaveBlockFooter, blockCounter) == 4 && offsetof(SaveBlockFooter, size) == 8 && offsetof(SaveBlockFooter, signature) == 12 && offsetof(SaveBlockFooter, saveBlockID) == 16 && offsetof(SaveBlockFooter, checksum) == 18) ? 1 : -1];
typedef char SaveLayoutCheck_CheckFooter[(sizeof(SaveCheckFooter) == 16 && offsetof(SaveCheckFooter, signature) == 0 && offsetof(SaveCheckFooter, saveCounter) == 4 && offsetof(SaveCheckFooter, size) == 8 && offsetof(SaveCheckFooter, id) == 12 && offsetof(SaveCheckFooter, checksum) == 14) ? 1 : -1];
typedef char SaveLayoutCheck_SystemOffsets[(sizeof(GameTime) == 56 && offsetof(SystemData, gameTime) == 16 && offsetof(SystemData, dwcProfileId) == 76) ? 1 : -1];
typedef char SaveLayoutCheck_PlayerOffsets[(sizeof(TrainerInfo) == 32 && offsetof(PlayerSave, info) == 4 && offsetof(PlayerSave, coins) == 36 && offsetof(PlayerSave, playTime) == 38 && offsetof(TrainerInfo, id) == 16 && offsetof(TrainerInfo, money) == 20 && offsetof(TrainerInfo, badgeMask) == 26) ? 1 : -1];
typedef char SaveLayoutCheck_MonOffsets[(sizeof(BoxPokemon) == 136 && sizeof(PokemonDataBlock) == 32 && sizeof(Pokemon) == 236 && offsetof(BoxPokemon, dataBlocks) == 8 && offsetof(Pokemon, party) == 136 && offsetof(PartyPokemon, mail) == 20 && offsetof(PartyPokemon, ballCapsule) == 76 && offsetof(Party, pokemon) == 8) ? 1 : -1];
typedef char SaveLayoutCheck_BagOffsets[(offsetof(Bag, items) == 0 && offsetof(Bag, keyItems) == 660 && offsetof(Bag, tmHms) == 860 && offsetof(Bag, mail) == 1260 && offsetof(Bag, medicine) == 1308 && offsetof(Bag, berries) == 1468 && offsetof(Bag, pokeballs) == 1724 && offsetof(Bag, battleItems) == 1784 && offsetof(Bag, registeredItem) == 1904) ? 1 : -1];
typedef char SaveLayoutCheck_VarsFlagsOffsets[(offsetof(VarsFlags, vars) == 0 && offsetof(VarsFlags, flags) == 576) ? 1 : -1];
typedef char SaveLayoutCheck_FieldOffsets[(sizeof(Location) == 20 && offsetof(FieldOverworldState, player) == 0 && offsetof(FieldOverworldState, bgm) == 100 && offsetof(FieldOverworldState, mapHistory) == 108 && offsetof(FieldOverworldState, playerData) == 140 && offsetof(FieldOverworldState, poisonSteps) == 148) ? 1 : -1];
typedef char SaveLayoutCheck_PokedexOffsets[(offsetof(Pokedex, caughtPokemon) == 4 && offsetof(Pokedex, seenPokemon) == 68 && offsetof(Pokedex, recordedGenders) == 132 && offsetof(Pokedex, recordedLanguages) == 296 && offsetof(Pokedex, rotomFormsSeen) == 796) ? 1 : -1];
typedef char SaveLayoutCheck_DaycareOffsets[(sizeof(DaycareMon) == 236 && offsetof(Daycare, mons) == 0 && offsetof(Daycare, offspringPersonality) == 472 && offsetof(Daycare, stepCounter) == 476) ? 1 : -1];
typedef char SaveLayoutCheck_MiscOffsets[(offsetof(MiscSaveBlock, extraKey) == 1884) ? 1 : -1];
typedef char SaveLayoutCheck_ObjectOffsets[(sizeof(MapObjectSave) == 80 && offsetof(MapObjectSave, localID) == 8 && offsetof(MapObjectSave, mapID) == 16 && offsetof(MapObjectSave, graphicsID) == 18 && offsetof(MapObjectSave, flag) == 22 && offsetof(MapObjectSave, script) == 24 && offsetof(MapObjectSave, x) == 38 && offsetof(MapObjectSave, unk_2C) == 44) ? 1 : -1];
typedef char SaveLayoutCheck_RecordOffsets[(offsetof(GameRecords, recordsU16) == 284 && offsetof(GameRecords, seed) == 440) ? 1 : -1];
typedef char SaveLayoutCheck_SealOffsets[(sizeof(BallCapsule) == 24 && sizeof(SealCounts) == 80 && offsetof(SealCase, capsules) == 0 && offsetof(SealCase, seals) == 288) ? 1 : -1];
typedef char SaveLayoutCheck_BoxOffsets[(offsetof(PCBoxes, currentBoxID) == 0 && offsetof(PCBoxes, boxMons) == 4 && offsetof(PCBoxes, names) == 73444 && sizeof(((PCBoxes *)0)->names) == 720 && offsetof(PCBoxes, wallpapers) == 74164 && offsetof(PCBoxes, unlockedWallpapers) == 74182) ? 1 : -1];
typedef char SaveLayoutCheck_HallOffsets[(sizeof(HallOfFameEntry) == 364 && sizeof(HallOfFamePokemon) == 60 && offsetof(HallOfFame, entries) == 0 && offsetof(HallOfFame, nextEntryIndex) == 10920 && offsetof(HallOfFame, totalEntriesCount) == 10924) ? 1 : -1];
typedef char SaveLayoutCheck_BattleHallOffsets[(offsetof(BattleHallWinRecords, alwaysNegative1) == 0 && offsetof(BattleHallWinRecords, singleStreaks) == 4 && offsetof(BattleHallWinRecords, doubleStreaks) == 1246 && offsetof(BattleHallWinRecords, multiStreaks) == 2488 && offsetof(BattleHallWinRecords, unused) == 3730) ? 1 : -1];
typedef char SaveLayoutCheck_RecordingOffsets[(offsetof(BattleRecording, unk_00) == 0 && offsetof(BattleRecording, unk_04) == 4 && offsetof(BattleRecording, unk_84) == 132 && offsetof(BattleRecording, unk_E8) == 232) ? 1 : -1];

const SaveLayoutEntry gSaveLayout[] = {
    { SAVE_TABLE_ENTRY_SYSTEM, SAVE_BLOCK_ID_NORMAL, 0x00000, 92, 100 },
    { SAVE_TABLE_ENTRY_PLAYER, SAVE_BLOCK_ID_NORMAL, 0x00064, 44, 52 },
    { SAVE_TABLE_ENTRY_PARTY, SAVE_BLOCK_ID_NORMAL, 0x00098, 1424, 1432 },
    { SAVE_TABLE_ENTRY_BAG, SAVE_BLOCK_ID_NORMAL, 0x00630, 1908, 1916 },
    { SAVE_TABLE_ENTRY_VARS_FLAGS, SAVE_BLOCK_ID_NORMAL, 0x00DAC, 940, 948 },
    { SAVE_TABLE_ENTRY_POKETCH, SAVE_BLOCK_ID_NORMAL, 0x01160, 280, 288 },
    { SAVE_TABLE_ENTRY_FIELD_PLAYER_STATE, SAVE_BLOCK_ID_NORMAL, 0x01280, 160, 168 },
    { SAVE_TABLE_ENTRY_POKEDEX, SAVE_BLOCK_ID_NORMAL, 0x01328, 804, 812 },
    { SAVE_TABLE_ENTRY_DAYCARE, SAVE_BLOCK_ID_NORMAL, 0x01654, 480, 488 },
    { SAVE_TABLE_ENTRY_PAL_PAD, SAVE_BLOCK_ID_NORMAL, 0x0183C, 2176, 2184 },
    { SAVE_TABLE_ENTRY_MISC, SAVE_BLOCK_ID_NORMAL, 0x020C4, 1932, 1940 },
    { SAVE_TABLE_ENTRY_FIELD_OVERWORLD_STATE, SAVE_BLOCK_ID_NORMAL, 0x02858, 5120, 5128 },
    { SAVE_TABLE_ENTRY_UNDERGROUND, SAVE_BLOCK_ID_NORMAL, 0x03C60, 2484, 2492 },
    { SAVE_TABLE_ENTRY_REGULATION_BATTLES, SAVE_BLOCK_ID_NORMAL, 0x0461C, 32, 40 },
    { SAVE_TABLE_ENTRY_IMAGE_CLIPS, SAVE_BLOCK_ID_NORMAL, 0x04644, 2100, 2108 },
    { SAVE_TABLE_ENTRY_MAILBOX, SAVE_BLOCK_ID_NORMAL, 0x04E80, 1120, 1128 },
    { SAVE_TABLE_ENTRY_POFFINS, SAVE_BLOCK_ID_NORMAL, 0x052E8, 800, 808 },
    { SAVE_TABLE_ENTRY_RECORD_MIXED_RNG, SAVE_BLOCK_ID_NORMAL, 0x05610, 264, 272 },
    { SAVE_TABLE_ENTRY_JOURNAL, SAVE_BLOCK_ID_NORMAL, 0x05720, 1120, 1128 },
    { SAVE_TABLE_ENTRY_TRAINER_CASE, SAVE_BLOCK_ID_NORMAL, 0x05B88, 1568, 1576 },
    { SAVE_TABLE_ENTRY_GAME_RECORDS, SAVE_BLOCK_ID_NORMAL, 0x061B0, 444, 452 },
    { SAVE_TABLE_ENTRY_SEAL_CASE, SAVE_BLOCK_ID_NORMAL, 0x06374, 368, 376 },
    { SAVE_TABLE_ENTRY_CHATOT, SAVE_BLOCK_ID_NORMAL, 0x064EC, 1004, 1012 },
    { SAVE_TABLE_ENTRY_FRONTIER, SAVE_BLOCK_ID_NORMAL, 0x068E0, 5672, 5680 },
    { SAVE_TABLE_ENTRY_RIBBONS, SAVE_BLOCK_ID_NORMAL, 0x07F10, 14, 20 },
    { SAVE_TABLE_ENTRY_ENCOUNTERS, SAVE_BLOCK_ID_NORMAL, 0x07F24, 340, 348 },
    { SAVE_TABLE_ENTRY_GLOBAL_TRADE, SAVE_BLOCK_ID_NORMAL, 0x08080, 248, 256 },
    { SAVE_TABLE_ENTRY_TV_BROADCAST, SAVE_BLOCK_ID_NORMAL, 0x08180, 3016, 3024 },
    { SAVE_TABLE_ENTRY_RANKINGS, SAVE_BLOCK_ID_NORMAL, 0x08D50, 3744, 3752 },
    { SAVE_TABLE_ENTRY_WIFI_LIST, SAVE_BLOCK_ID_NORMAL, 0x09BF8, 2240, 2248 },
    { SAVE_TABLE_ENTRY_WIFI_HISTORY, SAVE_BLOCK_ID_NORMAL, 0x0A4C0, 4088, 4096 },
    { SAVE_TABLE_ENTRY_MYSTERY_GIFT, SAVE_BLOCK_ID_NORMAL, 0x0B4C0, 4904, 4912 },
    { SAVE_TABLE_ENTRY_PAL_PARK_TRANSFER, SAVE_BLOCK_ID_NORMAL, 0x0C7F0, 1672, 1680 },
    { SAVE_TABLE_ENTRY_LINK_CONTEST_RECORDS, SAVE_BLOCK_ID_NORMAL, 0x0CE80, 40, 48 },
    { SAVE_TABLE_ENTRY_UNLOCKED_EASY_CHAT_WORDS, SAVE_BLOCK_ID_NORMAL, 0x0CEB0, 8, 16 },
    { SAVE_TABLE_ENTRY_EMAIL, SAVE_BLOCK_ID_NORMAL, 0x0CEC0, 64, 72 },
    { SAVE_TABLE_ENTRY_WIFI_PLAZA_QUESTIONS, SAVE_BLOCK_ID_NORMAL, 0x0CF08, 8, 16 },
    { SAVE_TABLE_ENTRY_PC_BOXES, SAVE_BLOCK_ID_BOXES, 0x0CF2C, 74184, 74192 },
};

const int gSaveLayoutSize = NELEMS(gSaveLayout);

const SaveLayoutExtra gExtraSaveLayout[] = {
    { EXTRA_SAVE_TABLE_ENTRY_HALL_OF_FAME, 32, 10928, 3 },
    { EXTRA_SAVE_TABLE_ENTRY_FRONTIER, 35, 3732, 1 },
    { EXTRA_SAVE_TABLE_ENTRY_MY_RECORDINGS, 36, 7504, 2 },
    { EXTRA_SAVE_TABLE_ENTRY_DL_RECORDINGS_0, 38, 7504, 2 },
    { EXTRA_SAVE_TABLE_ENTRY_DL_RECORDINGS_1, 40, 7504, 2 },
    { EXTRA_SAVE_TABLE_ENTRY_DL_RECORDINGS_2, 42, 7504, 2 },
};

const int gExtraSaveLayoutSize = NELEMS(gExtraSaveLayout);

static int EasyChatWords_SaveSizeInt(void) { return (int)UnlockedEasyChatWords_SaveSize(); }
static int PCBoxes_SaveSizeInt(void) { return (int)PCBoxes_SaveSize(); }

const SaveTableEntry gSaveTable[] = {
    { SAVE_TABLE_ENTRY_SYSTEM, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)SystemData_SaveSize, (SaveEntryInitFunc)SystemData_Clear },
    { SAVE_TABLE_ENTRY_PLAYER, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Player_SaveSize, (SaveEntryInitFunc)Player_Init },
    { SAVE_TABLE_ENTRY_PARTY, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Party_SaveSize, (SaveEntryInitFunc)Party_Init },
    { SAVE_TABLE_ENTRY_BAG, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Bag_SaveSize, (SaveEntryInitFunc)Bag_Init },
    { SAVE_TABLE_ENTRY_VARS_FLAGS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)VarsFlags_SaveSize, (SaveEntryInitFunc)VarsFlags_Init },
    { SAVE_TABLE_ENTRY_POKETCH, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Poketch_SaveSize, (SaveEntryInitFunc)Poketch_Init },
    { SAVE_TABLE_ENTRY_FIELD_PLAYER_STATE, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)FieldOverworldState_Size, (SaveEntryInitFunc)FieldOverworldState_Init },
    { SAVE_TABLE_ENTRY_POKEDEX, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Pokedex_SaveSize, (SaveEntryInitFunc)Pokedex_Init },
    { SAVE_TABLE_ENTRY_DAYCARE, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Daycare_SaveSize, (SaveEntryInitFunc)Daycare_Init },
    { SAVE_TABLE_ENTRY_PAL_PAD, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)PalPad_SaveSize, (SaveEntryInitFunc)PalPad_Init },
    { SAVE_TABLE_ENTRY_MISC, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)MiscSaveBlock_SaveSize, (SaveEntryInitFunc)MiscSaveBlock_Init },
    { SAVE_TABLE_ENTRY_FIELD_OVERWORLD_STATE, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)FieldOverworldSave_Size, (SaveEntryInitFunc)FieldOverworldSave_Init },
    { SAVE_TABLE_ENTRY_UNDERGROUND, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Underground_SaveSize, (SaveEntryInitFunc)Underground_Init },
    { SAVE_TABLE_ENTRY_REGULATION_BATTLES, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)BattleRegulation_SaveSize, (SaveEntryInitFunc)RegulationBattles_Init },
    { SAVE_TABLE_ENTRY_IMAGE_CLIPS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)ImageClips_SaveSize, (SaveEntryInitFunc)ImageClips_Init },
    { SAVE_TABLE_ENTRY_MAILBOX, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Mailbox_SaveSize, (SaveEntryInitFunc)Mailbox_Init },
    { SAVE_TABLE_ENTRY_POFFINS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)PoffinCase_SaveSize, (SaveEntryInitFunc)PoffinCase_Init },
    { SAVE_TABLE_ENTRY_RECORD_MIXED_RNG, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)RecordMixedRNG_SaveSize, (SaveEntryInitFunc)RecordMixedRNG_Init },
    { SAVE_TABLE_ENTRY_JOURNAL, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Journal_SaveSize, (SaveEntryInitFunc)Journal_Init10 },
    { SAVE_TABLE_ENTRY_TRAINER_CASE, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)TrainerCaseSaveData_Size, (SaveEntryInitFunc)TrainerCaseSaveData_Init },
    { SAVE_TABLE_ENTRY_GAME_RECORDS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)GameRecords_SaveSize, (SaveEntryInitFunc)GameRecords_Init },
    { SAVE_TABLE_ENTRY_SEAL_CASE, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)SealCase_SaveSize, (SaveEntryInitFunc)SealCase_Init },
    { SAVE_TABLE_ENTRY_CHATOT, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)ChatotCry_SaveSize, (SaveEntryInitFunc)ChatotCry_Init },
    { SAVE_TABLE_ENTRY_FRONTIER, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)BattleFrontierSave_Size, (SaveEntryInitFunc)BattleFrontier_Init },
    { SAVE_TABLE_ENTRY_RIBBONS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Ribbons_SaveSize, (SaveEntryInitFunc)Ribbons_Init },
    { SAVE_TABLE_ENTRY_ENCOUNTERS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)SpecialEncounter_SaveSize, (SaveEntryInitFunc)SpecialEncounter_Init },
    { SAVE_TABLE_ENTRY_GLOBAL_TRADE, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)GlobalTrade_SaveSize, (SaveEntryInitFunc)GlobalTrade_Init },
    { SAVE_TABLE_ENTRY_TV_BROADCAST, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)TVBroadcast_SaveSize, (SaveEntryInitFunc)TVBroadcast_Init },
    { SAVE_TABLE_ENTRY_RANKINGS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Rankings_SaveSize, (SaveEntryInitFunc)Rankings_Init },
    { SAVE_TABLE_ENTRY_WIFI_LIST, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)WiFiList_SaveSize, (SaveEntryInitFunc)WiFiList_Init },
    { SAVE_TABLE_ENTRY_WIFI_HISTORY, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)WiFiHistory_SaveSize, (SaveEntryInitFunc)WiFiHistory_Init },
    { SAVE_TABLE_ENTRY_MYSTERY_GIFT, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)MysteryGift_SaveSize, (SaveEntryInitFunc)MysteryGift_Init },
    { SAVE_TABLE_ENTRY_PAL_PARK_TRANSFER, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)MigratedPokemon_SaveSize, (SaveEntryInitFunc)PalParkTransfer_Init },
    { SAVE_TABLE_ENTRY_LINK_CONTEST_RECORDS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)LinkContestRecords_SaveSize, (SaveEntryInitFunc)LinkContestRecords_Init },
    { SAVE_TABLE_ENTRY_UNLOCKED_EASY_CHAT_WORDS, SAVE_BLOCK_ID_NORMAL, EasyChatWords_SaveSizeInt, (SaveEntryInitFunc)UnlockedEasyChatWords_Init },
    { SAVE_TABLE_ENTRY_EMAIL, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)Email_SaveSize, (SaveEntryInitFunc)Email_Init },
    { SAVE_TABLE_ENTRY_WIFI_PLAZA_QUESTIONS, SAVE_BLOCK_ID_NORMAL, (SaveEntrySizeFunc)WiFiPlazaQuestion_SaveSize, (SaveEntryInitFunc)WiFiPlazaQuestion_Init },
    { SAVE_TABLE_ENTRY_PC_BOXES, SAVE_BLOCK_ID_BOXES, PCBoxes_SaveSizeInt, (SaveEntryInitFunc)PCBoxes_Init },
};

const int gSaveTableSize = NELEMS(gSaveTable);

// The tables and the arrays they fill have to agree before any code walks them: a row added
// here alone would write past pageInfo during setup, long before a runtime count check.
typedef char SaveLayoutCheck_TableCounts[(NELEMS(gSaveTable) == 38 && NELEMS(gSaveLayout) == 38
    && SAVE_TABLE_ENTRY_MAX == 38 && NELEMS(gSaveTable) <= SAVE_TABLE_ENTRY_MAX) ? 1 : -1];

TVBroadcast *SaveData_GetTVBroadcast(SaveData *saveData)
{
    SaveData_Checksum(SAVE_TABLE_ENTRY_TV_BROADCAST);
    return SaveData_SaveTable(saveData, SAVE_TABLE_ENTRY_TV_BROADCAST);
}

PCBoxes *SaveData_GetPCBoxes(SaveData *saveData)
{
    return SaveData_SaveTable(saveData, SAVE_TABLE_ENTRY_PC_BOXES);
}

MysteryGift *SaveData_GetMysteryGift(SaveData *saveData)
{
    SaveData_Checksum(SAVE_TABLE_ENTRY_MYSTERY_GIFT);
    return SaveData_SaveTable(saveData, SAVE_TABLE_ENTRY_MYSTERY_GIFT);
}

MigratedPokemon *SaveData_GetPalParkTransfer(SaveData *saveData)
{
    return SaveData_SaveTable(saveData, SAVE_TABLE_ENTRY_PAL_PARK_TRANSFER);
}

const SaveTableEntry gExtraSaveTable[] = {
    { EXTRA_SAVE_TABLE_ENTRY_HALL_OF_FAME, SAVE_PAGE_MAX, (SaveEntrySizeFunc)HallOfFame_SaveSize, (SaveEntryInitFunc)HallOfFame_Init },
    { EXTRA_SAVE_TABLE_ENTRY_FRONTIER, SAVE_PAGE_MAX + 3, (SaveEntrySizeFunc)BattleHallWinRecords_SaveSize, (SaveEntryInitFunc)BattleHallWinRecords_Init },
    { EXTRA_SAVE_TABLE_ENTRY_MY_RECORDINGS, SAVE_PAGE_MAX + 4, (SaveEntrySizeFunc)BattleRecording_SaveSize, (SaveEntryInitFunc)BattleRecording_Init },
    { EXTRA_SAVE_TABLE_ENTRY_DL_RECORDINGS_0, SAVE_PAGE_MAX + 6, (SaveEntrySizeFunc)BattleRecording_SaveSize, (SaveEntryInitFunc)BattleRecording_Init },
    { EXTRA_SAVE_TABLE_ENTRY_DL_RECORDINGS_1, SAVE_PAGE_MAX + 8, (SaveEntrySizeFunc)BattleRecording_SaveSize, (SaveEntryInitFunc)BattleRecording_Init },
    { EXTRA_SAVE_TABLE_ENTRY_DL_RECORDINGS_2, SAVE_PAGE_MAX + 10, (SaveEntrySizeFunc)BattleRecording_SaveSize, (SaveEntryInitFunc)BattleRecording_Init },
};

const int gExtraSaveTableSize = NELEMS(gExtraSaveTable);

typedef char SaveLayoutCheck_ExtraCounts[(NELEMS(gExtraSaveTable) == 6 && NELEMS(gExtraSaveLayout) == 6
    && EXTRA_SAVE_TABLE_ENTRY_MAX == 6 && NELEMS(gExtraSaveTable) <= EXTRA_SAVE_TABLE_ENTRY_MAX) ? 1 : -1];

HallOfFame *SaveData_HallOfFame(SaveData *saveData, enum HeapID heapID, int *resultCode)
{
    return SaveDataExtra_Get(saveData, heapID, EXTRA_SAVE_TABLE_ENTRY_HALL_OF_FAME, resultCode);
}

int SaveData_SaveHallOfFame(SaveData *saveData, HallOfFame *hof)
{
    return SaveDataExtra_Save(saveData, EXTRA_SAVE_TABLE_ENTRY_HALL_OF_FAME, hof);
}

BattleRecording *SaveData_GetBattleRecording(SaveData *saveData, enum HeapID heapID, int *resultCode, int recNum)
{
    BOOL tmp;
    return SaveDataExtra_Mirror(saveData, heapID, EXTRA_SAVE_TABLE_ENTRY_MY_RECORDINGS + recNum, resultCode, &tmp);
}

int SaveData_SaveBattleRecording(SaveData *saveData, BattleRecording *rec, int recNum)
{
    return SaveDataExtra_SaveMirror(saveData, EXTRA_SAVE_TABLE_ENTRY_MY_RECORDINGS + recNum, rec);
}

BattleHallWinRecords *SaveData_BattleHallWinRecords(SaveData *saveData, enum HeapID heapID, int *resultCode)
{
    BOOL tmp;
    return SaveDataExtra_Mirror(saveData, heapID, EXTRA_SAVE_TABLE_ENTRY_FRONTIER, resultCode, &tmp);
}

int SaveData_SaveBattleHallWinRecords(SaveData *saveData, BattleHallWinRecords *records)
{
    return SaveDataExtra_SaveMirror(saveData, EXTRA_SAVE_TABLE_ENTRY_FRONTIER, records);
}
