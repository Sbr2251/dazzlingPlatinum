#include "port/savedata_upgrade.h"

#include <stdlib.h>
#include <stdio.h>
#include <SDL3/SDL.h>

#include <nitro/card/backup.h>

#include "constants/savedata/savedata.h"
#include "constants/savedata/save_table.h"
#include "math_util.h"
#include "pc_boxes.h"
#include "savedata.h"
#include "savedata/save_table.h"
#include "struct_defs/battle_recording.h"
#include "system_data.h"

#include "savedata_structs_v0.h"

#define SAVE_FLASH_SIZE (512*1024)


u32 v0BlockSizes[] = {
    104, 44, 1424, 1908, 940, 280, 160, 804, 488, 2176, 1932,
    5120, 2484, 32, 2100, 1120, 800, 264, 1120, 1568, 444, 368,
    1004, 5672, 14, 340, 248, 3016, 3744, 2240, 4088, 4904,
    1672, 40, 8, 64, 8, 74192
};

u32 v1BlockSizes[] = {
    92, 44, 1424, 1908, 940, 280, 160, 804, 480, 2176, 1932,
    5120, 2484, 32, 2100, 1120, 800, 264, 1120, 1568, 444, 368,
    1004, 5672, 14, 340, 248, 3016, 3744, 2240, 4088, 4904,
    1672, 40, 8, 64, 8, 74184,
};

// Raw sizes only, as they were written by the old build and as this build writes them. The save
// itself lays entries out by their packed span, so the offsets below come from EntrySpan and
// never from these numbers directly.
typedef char OldSaveCheck_Tables[(sizeof(v0BlockSizes) / sizeof(v0BlockSizes[0]) == 38
    && sizeof(v1BlockSizes) / sizeof(v1BlockSizes[0]) == 38) ? 1 : -1];
typedef char OldSaveCheck_BoxNames[(sizeof(((PCBoxes_v0 *)0)->names) == 720
    && sizeof(((PCBoxes *)0)->names) == 720
    && sizeof(((PCBoxes_v0 *)0)->names) == sizeof(((PCBoxes *)0)->names)) ? 1 : -1];
typedef char OldSaveCheck_BoxParts[(sizeof(((PCBoxes_v0 *)0)->boxMons) == sizeof(((PCBoxes *)0)->boxMons)
    && sizeof(((PCBoxes_v0 *)0)->wallpapers) == sizeof(((PCBoxes *)0)->wallpapers)
    && sizeof(PCBoxes_v0) == 74192 && sizeof(PCBoxes) == 74184) ? 1 : -1];
typedef char OldSaveCheck_Converted[(sizeof(SystemData_v0) == 104 && sizeof(SystemData) == 92
    && sizeof(Daycare_v0) == 488 && sizeof(Daycare) == 480
    && sizeof(BattleRecording_v0) == 7512 && sizeof(BattleRecording) == 7504) ? 1 : -1];

#define OLD_NORMAL_FOOTER 0xCF2C
#define OLD_NORMAL_SIZE   0xCF40
#define OLD_BOXES_OFFSET  0xCF40
#define OLD_BOXES_FOOTER  0x1F118
#define OLD_BOXES_SIZE    0x121EC
#define SAVE_HALF_SIZE    (SAVE_SECTOR_SIZE * BACKUP_SECTOR_START)

static u32 EntrySpan(u32 rawSize) {
    return rawSize + 4 - (rawSize % 4) + 4;
}

static BOOL RangeFits(u32 offset, u32 size) {
    return offset <= SAVE_HALF_SIZE && size <= SAVE_HALF_SIZE - offset;
}

static BOOL BlockFooterMatches(const u8 *savePtr, u32 offset, u32 size, u8 blockID) {
    const SaveBlockFooter *footer = (const SaveBlockFooter *)(savePtr + offset + size - sizeof(SaveBlockFooter));
    return footer->signature == SECTOR_SIGNATURE && footer->size == size && footer->saveBlockID == blockID
        && footer->checksum == CalcCRC16Checksum(savePtr + offset, size - sizeof(SaveBlockFooter));
}

static BOOL RecordingPresent(const u8 *savePtr, int index) {
    static const int videoPages[] = {36, 38, 40, 42};
    const SaveCheckFooter *footer = (const SaveCheckFooter *)(savePtr + videoPages[index] * SAVE_SECTOR_SIZE + sizeof(BattleRecording_v0));
    return footer->signature == SECTOR_SIGNATURE;
}

// TRUE for a half this build can convert, FALSE for a half with no old save in it. A half that
// claims to be an old save but does not check out sets *invalid, and the caller then writes
// nothing at all rather than converting the other half over it.
static BOOL CheckOldSaveRegion(const u8 *savePtr, BOOL *invalid) {
    const SaveBlockFooter *normal = (const SaveBlockFooter *)(savePtr + OLD_NORMAL_FOOTER);
    const SaveBlockFooter *boxes = (const SaveBlockFooter *)(savePtr + OLD_BOXES_FOOTER);
    u32 oldOffset = 0;
    u32 newOffset = 0;
    int i;

    *invalid = FALSE;
    if (normal->signature != SECTOR_SIGNATURE && boxes->signature != SECTOR_SIGNATURE) {
        return FALSE;
    }
    if (!BlockFooterMatches(savePtr, 0, OLD_NORMAL_SIZE, SAVE_BLOCK_ID_NORMAL)
        || !BlockFooterMatches(savePtr, OLD_BOXES_OFFSET, OLD_BOXES_SIZE, SAVE_BLOCK_ID_BOXES)) {
        *invalid = TRUE;
        return FALSE;
    }

    for (i = 0; i < 38; i++) {
        if (v1BlockSizes[i] != gSaveLayout[i].rawSize || EntrySpan(v1BlockSizes[i]) != gSaveLayout[i].span
            || !RangeFits(oldOffset, EntrySpan(v0BlockSizes[i]))
            || !RangeFits(newOffset, EntrySpan(v1BlockSizes[i]))) {
            *invalid = TRUE;
            return FALSE;
        }
        oldOffset += EntrySpan(v0BlockSizes[i]);
        newOffset += EntrySpan(v1BlockSizes[i]);
        if (i == SAVE_TABLE_ENTRY_PC_BOXES - 1) {
            if (oldOffset != OLD_NORMAL_FOOTER || newOffset != SAVE_LAYOUT_NORMAL_FOOTER_OFFSET) {
                *invalid = TRUE;
                return FALSE;
            }
            oldOffset += sizeof(SaveBlockFooter);
            newOffset += sizeof(SaveBlockFooter);
        }
    }
    if (oldOffset != OLD_BOXES_FOOTER || newOffset != SAVE_LAYOUT_BOXES_FOOTER_OFFSET) {
        *invalid = TRUE;
        return FALSE;
    }

    for (i = 0; i < 4; i++) {
        static const int videoPages[] = {36, 38, 40, 42};
        u32 offset = videoPages[i] * SAVE_SECTOR_SIZE;
        const SaveCheckFooter *footer = (const SaveCheckFooter *)(savePtr + offset + sizeof(BattleRecording_v0));

        if (!RangeFits(offset, sizeof(BattleRecording_v0) + sizeof(SaveCheckFooter))) {
            *invalid = TRUE;
            return FALSE;
        }
        if (footer->signature == SECTOR_SIGNATURE
            && (footer->size != sizeof(BattleRecording_v0)
                || footer->id != EXTRA_SAVE_TABLE_ENTRY_MY_RECORDINGS + i
                || footer->checksum != CalcCRC16Checksum(savePtr + offset, sizeof(BattleRecording_v0) + sizeof(SaveCheckFooter) - 2))) {
            *invalid = TRUE;
            return FALSE;
        }
    }
    return TRUE;
}

static void UpgradeSaveFile(u8 * savePtr) {
    u8 * oldSaveData = malloc(sizeof(u8) * SAVE_SECTOR_SIZE * BACKUP_SECTOR_START);
    memcpy(oldSaveData, savePtr, SAVE_SECTOR_SIZE * BACKUP_SECTOR_START);

    u32 newSaveDataOffset = 0;
    u32 oldSaveDataOffset = 0;

    // Padding in the new layout has nothing to inherit from the old one, where the same bytes
    // held shifted entry data. Everything outside the two blocks stays as it is.
    memset(savePtr, 0, SAVE_LAYOUT_BOXES_OFFSET + SAVE_LAYOUT_BOXES_SIZE);

    
    for(int block = 0; block < SAVE_TABLE_ENTRY_PC_BOXES; block++) {
        if(v0BlockSizes[block] == v1BlockSizes[block]) {
            // Old save struct and new save struct are the same size, so the whole packed
            // span carries over, including the checksum word some entries keep in the padding.
            memcpy(savePtr + newSaveDataOffset, oldSaveData + oldSaveDataOffset, EntrySpan(v0BlockSizes[block]));
            
        } else {
            // Perform struct conversion based on the block number
            if(block == 0) {
                // Convert SystemData_v0 to SystemData
                SystemData_v0 * oldSystemData = (SystemData_v0*)(oldSaveData + oldSaveDataOffset);
                SystemData * newSystemData = (SystemData *)(savePtr + newSaveDataOffset);

                newSystemData->rtcOffset = oldSystemData->rtcOffset;
                memcpy(newSystemData->macAddress, oldSystemData->macAddress, sizeof(newSystemData->macAddress));
                newSystemData->ownerBirthMonth = oldSystemData->ownerBirthMonth;
                newSystemData->ownerBirthDayOfMonth = oldSystemData->ownerBirthDayOfMonth;
                newSystemData->gameTime.canary = oldSystemData->gameTime.canary;
                newSystemData->gameTime.date.year = oldSystemData->gameTime.date.year;
                newSystemData->gameTime.date.month = oldSystemData->gameTime.date.month;
                newSystemData->gameTime.date.day = oldSystemData->gameTime.date.day;
                newSystemData->gameTime.date.week = oldSystemData->gameTime.date.week;
                newSystemData->gameTime.time.hour = oldSystemData->gameTime.time.hour;
                newSystemData->gameTime.time.minute = oldSystemData->gameTime.time.minute;
                newSystemData->gameTime.time.second = oldSystemData->gameTime.time.second;
                newSystemData->gameTime.day = oldSystemData->gameTime.day;
                newSystemData->gameTime.startTimestamp = oldSystemData->gameTime.startTimestamp;
                newSystemData->gameTime.firstCompletionTimestamp = oldSystemData->gameTime.firstCompletionTimestamp;
                newSystemData->gameTime.penaltyInMinutes = oldSystemData->gameTime.penaltyInMinutes;
                newSystemData->isMysteryGiftUnlocked = oldSystemData->isMysteryGiftUnlocked;
                newSystemData->dwcProfileId = oldSystemData->dwcProfileId;
            } else if(block == 8) {
                // Convert Daycare save
                Daycare_v0 * oldDaycare = (Daycare_v0 *)(oldSaveData + oldSaveDataOffset);
                Daycare * newDaycare = (Daycare *)(savePtr + newSaveDataOffset);

                memcpy(&newDaycare->mons[0].boxMon, &oldDaycare->mons[0].boxMon, sizeof(BoxPokemon));
                memcpy(&newDaycare->mons[0].daycareMail, &oldDaycare->mons[0].daycareMail, sizeof(DaycareMail));
                newDaycare->mons[0].steps = oldDaycare->mons[0].steps; 
                memcpy(&newDaycare->mons[1].boxMon, &oldDaycare->mons[1].boxMon, sizeof(BoxPokemon));
                memcpy(&newDaycare->mons[1].daycareMail, &oldDaycare->mons[1].daycareMail, sizeof(DaycareMail));
                newDaycare->mons[1].steps = oldDaycare->mons[1].steps; 
                newDaycare->offspringPersonality = oldDaycare->offspringPersonality;
                newDaycare->stepCounter = oldDaycare->stepCounter;
            } else {
                // Should not get here
                printf("FATAL: unexpected save data struct size mismatch\n");
            }
        }

        oldSaveDataOffset += EntrySpan(v0BlockSizes[block]);
        newSaveDataOffset += EntrySpan(v1BlockSizes[block]);
    }

    // Add Footer for first 36 blocks
    SaveBlockFooter *newFooter = (SaveBlockFooter*)(savePtr + 0xcf18);
    SaveBlockFooter *oldFooter = (SaveBlockFooter*)(oldSaveData + 0xcf2c);

    newFooter->saveBlockID = oldFooter->saveBlockID;
    newFooter->saveCounter = oldFooter->saveCounter;
    newFooter->blockCounter = oldFooter->blockCounter;
    newFooter->size = 0xcf2c;
    newFooter->signature = SECTOR_SIGNATURE;

    // Get checksum
    newFooter->checksum = CalcCRC16Checksum(savePtr, 53016);

    // Load Boxes block
    PCBoxes_v0 * oldBoxes = (PCBoxes_v0 *)(oldSaveData + 0xCF40);
    PCBoxes * newBoxes = (PCBoxes *)(savePtr + 0xCF2C);

    newBoxes->currentBoxID = oldBoxes->currentBoxID;
    memcpy(newBoxes->boxMons, oldBoxes->boxMons, sizeof(BoxPokemon) * MAX_PC_BOXES * MAX_MONS_PER_BOX);
    memcpy(newBoxes->names, oldBoxes->names, sizeof(newBoxes->names));
    memcpy(newBoxes->wallpapers, oldBoxes->wallpapers, sizeof(oldBoxes->wallpapers));
    newBoxes->unlockedWallpapers = oldBoxes->unlockedWallpapers;

    // Make the PC Boxes footer
    newFooter = (SaveBlockFooter*)(savePtr + 0x1F0FC);
    oldFooter = (SaveBlockFooter*)(oldSaveData + 0x1F118);

    newFooter->saveBlockID = oldFooter->saveBlockID;
    newFooter->saveCounter = oldFooter->saveCounter;
    newFooter->blockCounter = oldFooter->blockCounter;
    newFooter->size = 0x121e4;
    newFooter->signature = SECTOR_SIGNATURE;
    newFooter->checksum = CalcCRC16Checksum(savePtr + 0xCF2C, 74192);

    // Convert Battle Videos
    const int NumVideoPages = 4;
    const int videoPages[] = {36, 38, 40, 42};

    for(int i=0; i < NumVideoPages; i++) {
        u32 offset = videoPages[i] * 0x1000;
        if(!RecordingPresent(oldSaveData, i)) {
            continue;
        }
        memset(savePtr + offset, 0, sizeof(BattleRecording_v0) + sizeof(SaveCheckFooter));
        BattleRecording_v0 * oldRecording = (BattleRecording_v0*)(oldSaveData + offset);
        BattleRecording * newRecording = (BattleRecording *)(savePtr + offset);

        newRecording->unk_00 = oldRecording->unk_00;
        memcpy(&newRecording->unk_04, &oldRecording->unk_04, sizeof(UnkStruct_02030A80));

        memcpy(newRecording->unk_84.unk_00, oldRecording->unk_84.unk_00, sizeof(newRecording->unk_84.unk_00));
        memcpy(newRecording->unk_84.unk_18, oldRecording->unk_84.unk_18, sizeof(newRecording->unk_84.unk_18));
        newRecording->unk_84.unk_24 = oldRecording->unk_84.unk_24;
        newRecording->unk_84.unk_26 = oldRecording->unk_84.unk_26;
        newRecording->unk_84.unk_27 = oldRecording->unk_84.unk_27;
        memcpy(&newRecording->unk_84.battleRegulation, &oldRecording->unk_84.battleRegulation, sizeof(BattleRegulation));
        newRecording->unk_84.unk_48 = oldRecording->unk_84.unk_48;
        memcpy(newRecording->unk_84.unk_4A, oldRecording->unk_84.unk_4A, sizeof(newRecording->unk_84.unk_4A));
        newRecording->unk_84.unk_58 = oldRecording->unk_84.unk_58;
        newRecording->unk_84.unk_60.unk_00 = CalcCRC16Checksum(&newRecording->unk_84, sizeof(UnkStruct_0202F41C) - (sizeof(UnkStruct_0202F298_sub1)) - (sizeof(u64)));
        newRecording->unk_84.unk_60.unk_02 = oldRecording->unk_84.unk_60.unk_02;
        
        memcpy(&newRecording->unk_E8, &oldRecording->unk_E8, sizeof(UnkStruct_0202F298));


        SaveCheckFooter * newVideoFooter = (SaveCheckFooter *)((uPtr)newRecording + sizeof(BattleRecording));
        SaveCheckFooter * oldVideoFooter = (SaveCheckFooter *)((uPtr)oldRecording + sizeof(BattleRecording_v0));

        newVideoFooter->signature = oldVideoFooter->signature;
        newVideoFooter->saveCounter = oldVideoFooter->saveCounter;
        newVideoFooter->size = sizeof(BattleRecording);
        newVideoFooter->id = oldVideoFooter->id;
        newVideoFooter->checksum = CalcCRC16Checksum(newRecording, sizeof(BattleRecording) + sizeof(SaveCheckFooter) - 2);
    }

    // Copy hall of fame and battle frontier
    memcpy(savePtr + (0x1000 * 32), oldSaveData + (0x1000 * 32), 0x1000 * 4);


    free(oldSaveData);
}

static void ProcessSaveRegion(u8 * savePtr) {
    UpgradeSaveFile(savePtr);
}



BOOL PCPORT_ProcessSaveDataUpgrades() {
    // Read entire save file from CARD
    u8 * saveBuf = malloc(sizeof(u8) * SAVE_FLASH_SIZE);
    memset(saveBuf, 0, SAVE_FLASH_SIZE);

    CARD_ReadBackup(0, saveBuf, SAVE_FLASH_SIZE);

    // Check both halves before anything is written, the backup included. An empty save must not
    // overwrite the backup of a real one, and a half that does not check out stops the whole
    // conversion.
    BOOL mainInvalid, backupInvalid;
    BOOL mainPresent = CheckOldSaveRegion(saveBuf + (SAVE_SECTOR_SIZE * PRIMARY_SECTOR_START), &mainInvalid);
    BOOL backupPresent = CheckOldSaveRegion(saveBuf + (SAVE_SECTOR_SIZE * BACKUP_SECTOR_START), &backupInvalid);
    if(mainInvalid || backupInvalid) {
        printf("Old save data did not pass its layout and checksum checks, so it was left exactly as it is.\n");
        free(saveBuf);
        return FALSE;
    }
    if(!mainPresent && !backupPresent) {
        free(saveBuf);
        return FALSE;
    }

    // Backup old save (next to the save file; SIM_SAVE_PATH-aware)
    #ifdef SDK_BUILD_PROSPERO
    const char * bakPath = "/app0/save.bin.bak";
    #else
    static char sBakPath[1024];
    snprintf(sBakPath, sizeof(sBakPath), "%s.bak", SIM_GetSaveBinPath());
    const char * bakPath = sBakPath;
    #endif

    FILE * bakFile = fopen(bakPath, "wb");
    if(bakFile) {
        fwrite(saveBuf, 1, sizeof(u8) * SAVE_FLASH_SIZE, bakFile);
        fclose(bakFile);
    }

    if(mainPresent) {
        ProcessSaveRegion(saveBuf + (SAVE_SECTOR_SIZE * PRIMARY_SECTOR_START));
    }
    if(backupPresent) {
        ProcessSaveRegion(saveBuf + (SAVE_SECTOR_SIZE * BACKUP_SECTOR_START));
    }

    // Write new save to CARD
    CARD_WriteBackup(0, saveBuf, SAVE_FLASH_SIZE);

    SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_INFORMATION, "pokeplatinum", "Save data has been upgraded to the new format. It is now fully compatible with emulators and real hardware. The game will now soft reset.", NULL);

    free(saveBuf);

    return TRUE;
}