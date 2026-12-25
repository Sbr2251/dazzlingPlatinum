#include "savedata.h"

#ifdef SDK_PORT
#include <SDL3/SDL.h>
#endif

#include <nitro.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "constants/heap.h"

#include "savedata/save_table.h"

#include "heap.h"
#include "inlines.h"
#include "math_util.h"
#include "route_dex.h"
#include "savedata_misc.h"
#include "system.h"
#include "unk_0209A74C.h"
#include "unk_0209AA74.h"

#ifdef SDK_PORT
#include "port/savedata_upgrade.h"
#include <simulator/sim_headless.h>
// Instant save: bracket a whole top-level save in one flash transaction, so
// the many chunk writes below are serialized in memory and flushed once,
// atomically (see sim_save_flash.cpp). Nested brackets coalesce to the
// outermost commit. Default (and only) PC behaviour; DS builds unchanged.
#define SAVE_TXN_BEGIN()    SIM_SaveFlash_Begin()
#define SAVE_TXN_COMMIT()   ((void)SIM_SaveFlash_Commit())
#define SAVE_TXN_ROLLBACK() SIM_SaveFlash_Rollback()
#else
#define SAVE_TXN_BEGIN()    ((void)0)
#define SAVE_TXN_COMMIT()   ((void)0)
#define SAVE_TXN_ROLLBACK() ((void)0)
#endif

static void SaveData_CheckLayout(const SaveData *saveData);
static void SaveData_CheckLayoutDimensions(void);
static void SaveTable_Clear(SaveDataBody *body, const SavePageInfo *pageInfo);
static void SavePageInfo_Init(SavePageInfo *pageInfo);
static void SaveBlockInfo_Init(SaveBlockInfo *blockInfo, const SavePageInfo *pageInfo);
static BOOL SaveDataState_Save(SaveData *saveData);
static BOOL SaveDataState_Load(SaveData *saveData);
static int SaveData_LoadCheck(SaveData *saveData);
static void SaveDataExtra_LoadCheck(SaveData *saveData, int *frontierResult, int *videoResult);
static void SaveDataState_Init(SaveData *saveData, SaveDataState *state, int blockID);
static int SaveDataState_Main(SaveData *saveData, SaveDataState *state);
static void SaveDataState_End(SaveData *saveData, SaveDataState *state, int saveResult);
static void SaveDataState_Cancel(SaveData *saveData, SaveDataState *state);
static BOOL SaveBlockFooter_Erase(const SaveData *saveData, int blockID, int sectorID);
static s32 SaveData_CardSave_Init(u32 address, void *data, u32 size);
static BOOL SaveData_CardSave_Main(s32 lockID, BOOL lockFlag, BOOL *result);
static void SaveData_CardSave_Error(s32 lockID, int errorID);
static void SaveDataExtra_SaveKey(SaveData *saveData, int extraSaveID, u32 *returnKey, u32 *oldKey, u8 *keyFlag);
static void SaveDataExtra_SetSaveKey(SaveData *saveData, int extraSaveID, u32 newKey, u32 oldKey, u8 keyFlag);

static SaveData *sSaveDataPtr = NULL;
static BOOL sSaveComplete;

SaveData *SaveData_Init(void)
{
    SaveData *saveData = Heap_Alloc(HEAP_ID_SAVE, sizeof(SaveData));
    ;

    MI_CpuClearFast(saveData, sizeof(SaveData));

    sSaveDataPtr = saveData;

    saveData->backupExists = SaveData_CardBackupType();
    saveData->dataExists = FALSE;
    saveData->isNewGameData = TRUE;
    saveData->fullSaveRequired = TRUE;

    SaveData_CheckLayoutDimensions();
    SavePageInfo_Init(saveData->pageInfo);
    SaveBlockInfo_Init(saveData->blockInfo, saveData->pageInfo);
    SaveData_CheckLayout(saveData);

    MI_CpuClearFast(saveData->blockCounters, sizeof(saveData->blockCounters));

    int loadResult = SaveData_LoadCheck(saveData);

    saveData->loadCheckStatus = 0;

    switch (loadResult) {
    case LOAD_RESULT_OK:
        saveData->fullSaveRequired = FALSE;
    case LOAD_RESULT_CORRUPT:
        SaveDataState_Load(saveData);
        RouteDex_SaveData_Load(saveData);

        saveData->dataExists = TRUE;
        saveData->isNewGameData = FALSE;

        if (loadResult == LOAD_RESULT_CORRUPT) {
            saveData->loadCheckStatus |= NORMAL_LOAD_CORRUPT;
        }

        int frontierResult, videoResult;

        SaveDataExtra_LoadCheck(saveData, &frontierResult, &videoResult);

        if (frontierResult == LOAD_RESULT_ERROR) {
            saveData->loadCheckStatus |= FRONTIER_LOAD_ERROR;
        } else if (frontierResult == LOAD_RESULT_CORRUPT) {
            saveData->loadCheckStatus |= FRONTIER_LOAD_CORRUPT;
        }

        if (videoResult == LOAD_RESULT_ERROR) {
            saveData->loadCheckStatus |= VIDEO_LOAD_ERROR;
        } else if (videoResult == LOAD_RESULT_CORRUPT) {
            saveData->loadCheckStatus |= VIDEO_LOAD_CORRUPT;
        }
        break;
    case LOAD_RESULT_ERROR:
        saveData->loadCheckStatus |= NORMAL_LOAD_ERROR;
    case LOAD_RESULT_EMPTY:
        #ifdef SDK_PORT
        // Attempt SaveData upgrade
        BOOL upgraded = PCPORT_ProcessSaveDataUpgrades();
        if(upgraded) {
            OS_ResetSystem(0);
        }
        #endif
        SaveData_Clear(saveData);
        break;
    }

    return saveData;
}

SaveData *SaveData_Ptr(void)
{
    GF_ASSERT(sSaveDataPtr != NULL);
    return sSaveDataPtr;
}

void *SaveData_SaveTable(SaveData *saveData, int saveTableID)
{
    GF_ASSERT(saveTableID < SAVE_TABLE_ENTRY_MAX);
    return &(saveData->body.data[saveData->pageInfo[saveTableID].location]);
}

const void *SaveData_SaveTableConst(const SaveData *saveData, int saveTableID)
{
    return SaveData_SaveTable(saveData, saveTableID);
}

BOOL SaveData_Erase(SaveData *saveData)
{
    SaveData_CheckLayout(saveData);
    SAVE_TXN_BEGIN();
    u8 *saveBuffer = Heap_AllocAtEnd(HEAP_ID_APPLICATION, SAVE_SECTOR_SIZE);

    SleepLock(SLEEP_TYPE_SAVE_DATA);

    SaveBlockFooter_Erase(saveData, SAVE_BLOCK_ID_NORMAL, !saveData->blockOffsets[SAVE_BLOCK_ID_NORMAL]);
    SaveBlockFooter_Erase(saveData, SAVE_BLOCK_ID_BOXES, !saveData->blockOffsets[SAVE_BLOCK_ID_BOXES]);
    SaveBlockFooter_Erase(saveData, SAVE_BLOCK_ID_NORMAL, saveData->blockOffsets[SAVE_BLOCK_ID_NORMAL]);
    SaveBlockFooter_Erase(saveData, SAVE_BLOCK_ID_BOXES, saveData->blockOffsets[SAVE_BLOCK_ID_BOXES]);

    MI_CpuFillFast(saveBuffer, 0xffffffff, SAVE_SECTOR_SIZE);

    for (int i = 0; i < SAVE_PAGE_MAX * SECTOR_ID_MAX; i++) {
        SaveData_CardSave(SAVE_SECTOR_SIZE * (i + PRIMARY_SECTOR_START), saveBuffer, SAVE_SECTOR_SIZE);
        SaveData_CardSave(SAVE_SECTOR_SIZE * (i + BACKUP_SECTOR_START), saveBuffer, SAVE_SECTOR_SIZE);
    }

    Heap_Free(saveBuffer);
    SaveData_Clear(saveData);

    saveData->dataExists = FALSE;
    SleepUnlock(SLEEP_TYPE_SAVE_DATA);
    SAVE_TXN_COMMIT();

    return TRUE;
}

BOOL SaveData_Load(SaveData *saveData)
{
    SaveData_CheckLayout(saveData);
    if (!saveData->backupExists) {
        return FALSE;
    }

    BOOL loadSucceeded = SaveDataState_Load(saveData);

    if (loadSucceeded) {
        saveData->dataExists = TRUE;
        saveData->isNewGameData = FALSE;
        RouteDex_SaveData_Load(saveData);

        int frontierResult, videoResult;
        SaveDataExtra_LoadCheck(saveData, &frontierResult, &videoResult);
        return TRUE;
    }

    return FALSE;
}

int SaveData_Save(SaveData *saveData)
{
    SaveData_CheckLayout(saveData);
    if (!saveData->backupExists) {
        return SAVE_RESULT_CORRUPT;
    }

    SAVE_TXN_BEGIN();
    if (saveData->isNewGameData) {
        SleepLock(SLEEP_TYPE_SAVE_DATA);

        SaveBlockFooter_Erase(saveData, SAVE_BLOCK_ID_NORMAL, !saveData->blockOffsets[SAVE_BLOCK_ID_NORMAL]);
        SaveBlockFooter_Erase(saveData, SAVE_BLOCK_ID_BOXES, !saveData->blockOffsets[SAVE_BLOCK_ID_BOXES]);
        SaveBlockFooter_Erase(saveData, SAVE_BLOCK_ID_NORMAL, saveData->blockOffsets[SAVE_BLOCK_ID_NORMAL]);
        SaveBlockFooter_Erase(saveData, SAVE_BLOCK_ID_BOXES, saveData->blockOffsets[SAVE_BLOCK_ID_BOXES]);

        SleepUnlock(SLEEP_TYPE_SAVE_DATA);
    }

    int saveResult = SaveDataState_Save(saveData);

    if (saveResult == SAVE_RESULT_OK) {
        saveData->dataExists = TRUE;
        saveData->isNewGameData = FALSE;
        SAVE_TXN_COMMIT();
    } else {
        SAVE_TXN_ROLLBACK();
    }

    return saveResult;
}

int SaveData_SaveBlock(SaveData *saveData, int saveBlockID)
{
    SaveData_CheckLayout(saveData);
    GF_ASSERT(saveBlockID < SAVE_BLOCK_ID_MAX);
    GF_ASSERT(saveData->isNewGameData == FALSE);
    GF_ASSERT(saveData->dataExists == TRUE);

    SAVE_TXN_BEGIN();
    SaveData_SaveStateInit(saveData, saveBlockID);

    int saveResult;
    do {
        saveResult = SaveData_SaveStateMain(saveData);
    } while (saveResult == SAVE_RESULT_PROCEED || saveResult == SAVE_RESULT_PROCEED_FINAL);

    if (saveResult == SAVE_RESULT_OK) {
        SAVE_TXN_COMMIT();
    } else {
        SAVE_TXN_ROLLBACK();
    }
    return saveResult;
}

void SaveData_Clear(SaveData *saveData)
{
    saveData->isNewGameData = TRUE;
    saveData->fullSaveRequired = TRUE;

    SaveTable_Clear(&saveData->body, saveData->pageInfo);
    RouteDex_SaveData_Clear();
}

BOOL SaveData_BackupExists(const SaveData *saveData)
{
    return saveData->backupExists;
}

u32 SaveData_LoadCheckStatus(const SaveData *saveData)
{
    return saveData->loadCheckStatus;
}

BOOL SaveData_DataExists(const SaveData *saveData)
{
    return saveData->dataExists;
}

BOOL SaveData_IsNewGameData(const SaveData *saveData)
{
    return saveData->isNewGameData;
}

BOOL SaveData_MiscSaveBlock_InitFlag(SaveData *saveData)
{
    return MiscSaveBlock_InitFlag(SaveData_MiscSaveBlock(saveData));
}

static void SaveData_MiscSaveBlock_SetInitFlag(SaveData *saveData)
{
    MiscSaveBlock_SetInitFlag(SaveData_MiscSaveBlock(saveData));
}

BOOL SaveData_OverwriteCheck(const SaveData *saveData)
{
#ifdef SDK_PORT
    (void)saveData;
    return FALSE;
#else
    return SaveData_IsNewGameData(saveData) && SaveData_DataExists(saveData);
#endif
}

BOOL SaveData_FullSaveRequired(const SaveData *saveData)
{
    return saveData->fullSaveRequired;
}

void SaveData_SetFullSaveRequired(void)
{
    sSaveDataPtr->fullSaveRequired = TRUE;
}

void SaveData_SaveStateInit(SaveData *saveData, int blockID)
{
    SaveDataState_Init(saveData, &saveData->state, blockID);
}

int SaveData_SaveStateMain(SaveData *saveData)
{
    int saveResult = SaveDataState_Main(saveData, &saveData->state);

    if (saveResult != SAVE_RESULT_PROCEED && saveResult != SAVE_RESULT_PROCEED_FINAL) {
        SaveDataState_End(saveData, &saveData->state, saveResult);
    }

    return saveResult;
}

void SaveData_SaveStateCancel(SaveData *saveData)
{
    SaveDataState_Cancel(saveData, &saveData->state);
}

static void SaveData_CheckInfoInit(SaveCheckInfo *checkInfo)
{
    checkInfo->valid = FALSE;
    checkInfo->globalCounter = 0;
    checkInfo->blockCounter = 0;
}

u16 SaveData_CalculateChecksum(const SaveData *saveData, const void *startAddress, u32 size)
{
    return CalcCRC16Checksum(startAddress, size);
}

static u16 SaveData_CalculateFooterChecksum(const SaveData *saveData, void *startAddress, u32 size)
{
    return CalcCRC16Checksum(startAddress, size - sizeof(SaveBlockFooter));
}

static u32 SaveData_SaveOffset(int sectorID, const SaveBlockInfo *blockInfo)
{
    u32 offset;

    if (sectorID == SECTOR_ID_PRIMARY) {
        offset = PRIMARY_SECTOR_START * SAVE_SECTOR_SIZE;
    } else {
        offset = BACKUP_SECTOR_START * SAVE_SECTOR_SIZE;
    }

    offset += blockInfo->offset;
    return offset;
}

#ifdef SDK_PORT
static SaveBlockFooter *SaveBlockFooter_Ptr(SaveData *saveData, u64 bodyAddress, int blockID)
#else
static SaveBlockFooter *SaveBlockFooter_Ptr(SaveData *saveData, u32 bodyAddress, int blockID)
#endif
{
    #ifdef SDK_PORT
    u64 footerAddress;
    #else
    u32 footerAddress;
    #endif
    const SaveBlockInfo *blockInfo = &saveData->blockInfo[blockID];

    footerAddress = bodyAddress + blockInfo->offset;
    GF_ASSERT(blockInfo->size);

    footerAddress += blockInfo->size;
    footerAddress -= sizeof(SaveBlockFooter);

    return (SaveBlockFooter *)footerAddress;
}

#ifdef SDK_PORT
static BOOL SaveBlockFooter_Validate(SaveData *saveData, u64 bodyAddress, int blockID)
#else
static BOOL SaveBlockFooter_Validate(SaveData *saveData, u32 bodyAddress, int blockID)
#endif
{
    const SaveBlockInfo *blockInfo = &saveData->blockInfo[blockID];
    SaveBlockFooter *footer = SaveBlockFooter_Ptr(saveData, bodyAddress, blockID);
    #ifdef SDK_PORT
    u64 startAddress = bodyAddress + blockInfo->offset;
    #else
    u32 startAddress = bodyAddress + blockInfo->offset;
    #endif

    if (footer->size != blockInfo->size) {
        return FALSE;
    }

    if (footer->signature != SECTOR_SIGNATURE) {
        return FALSE;
    }

    if (footer->saveBlockID != blockID) {
        return FALSE;
    }

    if (footer->checksum != SaveData_CalculateFooterChecksum(saveData, (void*)startAddress, blockInfo->size)) {
        return FALSE;
    }

    return TRUE;
}

#ifdef SDK_PORT
static void SaveBlockFooter_CheckInfo(SaveCheckInfo *checkInfo, SaveData *saveData, u64 bodyAddress, int blockID)
#else
static void SaveBlockFooter_CheckInfo(SaveCheckInfo *checkInfo, SaveData *saveData, u32 bodyAddress, int blockID)
#endif
{
    SaveBlockFooter *footer = SaveBlockFooter_Ptr(saveData, bodyAddress, blockID);

    checkInfo->valid = SaveBlockFooter_Validate(saveData, bodyAddress, blockID);
    checkInfo->globalCounter = footer->saveCounter;
    checkInfo->blockCounter = footer->blockCounter;
}

#ifdef SDK_PORT
static void SaveBlockFooter_Set(SaveData *saveData, u64 bodyAddress, int blockID)
#else
static void SaveBlockFooter_Set(SaveData *saveData, u32 bodyAddress, int blockID)
#endif
{
    const SaveBlockInfo *blockInfo = &saveData->blockInfo[blockID];
    SaveBlockFooter *footer = SaveBlockFooter_Ptr(saveData, bodyAddress, blockID);
    #ifdef SDK_PORT
    u64 startAddress = bodyAddress + blockInfo->offset;
    #else
    u32 startAddress = bodyAddress + blockInfo->offset;
    #endif

    footer->saveCounter = saveData->globalCounter;
    footer->blockCounter = saveData->blockCounters[blockID];
    footer->size = blockInfo->size;
    footer->signature = SECTOR_SIGNATURE;
    footer->saveBlockID = blockID;
    footer->checksum = SaveData_CalculateFooterChecksum(saveData, (void*)startAddress, blockInfo->size);
}

static int SaveCheckInfo_CompareCounters(u32 counter1, u32 counter2)
{
    if (counter1 == 0xffffffff && counter2 == 0) {
        return -1;
    } else if (counter1 == 0 && counter2 == 0xffffffff) {
        return 1;
    } else if (counter1 > counter2) {
        return 1;
    } else if (counter1 < counter2) {
        return -1;
    }

    return 0;
}

static int SaveCheckInfo_CompareSectors(const SaveCheckInfo *checkInfo1, const SaveCheckInfo *checkInfo2, int *currentSector, int *staleSector)
{
    int globalDiff = SaveCheckInfo_CompareCounters(checkInfo1->globalCounter, checkInfo2->globalCounter);
    int blockDiff = SaveCheckInfo_CompareCounters(checkInfo1->blockCounter, checkInfo2->blockCounter);

    if (checkInfo1->valid && checkInfo2->valid) {
        if (globalDiff > 0) {
            GF_ASSERT(blockDiff > 0);
            *currentSector = SECTOR_ID_PRIMARY;
            *staleSector = SECTOR_ID_BACKUP;
        } else if (globalDiff < 0) {
            GF_ASSERT(blockDiff < 0);
            *currentSector = SECTOR_ID_BACKUP;
            *staleSector = SECTOR_ID_PRIMARY;
        } else if (blockDiff > 0) {
            *currentSector = SECTOR_ID_PRIMARY;
            *staleSector = SECTOR_ID_BACKUP;
        } else if (blockDiff < 0) {
            *currentSector = SECTOR_ID_BACKUP;
            *staleSector = SECTOR_ID_PRIMARY;
        } else {
            *currentSector = SECTOR_ID_PRIMARY;
            *staleSector = SECTOR_ID_BACKUP;
        }

        return SECTOR_RESULT_VALID;

    } else if (checkInfo1->valid && !checkInfo2->valid) {
        *currentSector = SECTOR_ID_PRIMARY;
        *staleSector = SECTOR_ID_ERROR;
        return SECTOR_RESULT_PARTIAL_VALID;
    } else if (!checkInfo1->valid && checkInfo2->valid) {
        *currentSector = SECTOR_ID_BACKUP;
        *staleSector = SECTOR_ID_ERROR;
        return SECTOR_RESULT_PARTIAL_VALID;
    } else {
        *currentSector = SECTOR_ID_ERROR;
        *staleSector = SECTOR_ID_ERROR;
        return SECTOR_RESULT_INVALID;
    }
}

static void SaveData_SetBlockCheckInfo(SaveData *saveData, const SaveCheckInfo *normalCheck, const SaveCheckInfo *boxCheck, int normalOffset, int boxOffset)
{
    saveData->globalCounter = normalCheck[normalOffset].globalCounter;
    saveData->blockCounters[SAVE_BLOCK_ID_NORMAL] = normalCheck[normalOffset].blockCounter;
    saveData->blockCounters[SAVE_BLOCK_ID_BOXES] = boxCheck[boxOffset].blockCounter;
    saveData->blockOffsets[SAVE_BLOCK_ID_NORMAL] = normalOffset;
    saveData->blockOffsets[SAVE_BLOCK_ID_BOXES] = boxOffset;
}

static int SaveData_LoadCheck(SaveData *saveData)
{
    u8 *primaryBuffer = Heap_AllocAtEnd(HEAP_ID_APPLICATION, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX);
    u8 *backupBuffer = Heap_AllocAtEnd(HEAP_ID_APPLICATION, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX);

    SaveCheckInfo normalInfo[SECTOR_ID_MAX];
    SaveCheckInfo boxInfo[SECTOR_ID_MAX];

    if (SaveData_CardLoad(PRIMARY_SECTOR_START * SAVE_SECTOR_SIZE, primaryBuffer, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX)) {
        #ifdef SDK_PORT
        SaveBlockFooter_CheckInfo(&normalInfo[SECTOR_ID_PRIMARY], saveData, (u64)primaryBuffer, SAVE_BLOCK_ID_NORMAL);
        SaveBlockFooter_CheckInfo(&boxInfo[SECTOR_ID_PRIMARY], saveData, (u64)primaryBuffer, SAVE_BLOCK_ID_BOXES);
        #else
        SaveBlockFooter_CheckInfo(&normalInfo[SECTOR_ID_PRIMARY], saveData, (u32)primaryBuffer, SAVE_BLOCK_ID_NORMAL);
        SaveBlockFooter_CheckInfo(&boxInfo[SECTOR_ID_PRIMARY], saveData, (u32)primaryBuffer, SAVE_BLOCK_ID_BOXES);
        #endif
    } else {
        SaveData_CheckInfoInit(&normalInfo[SECTOR_ID_PRIMARY]);
        SaveData_CheckInfoInit(&boxInfo[SECTOR_ID_PRIMARY]);
    }

    if (SaveData_CardLoad(BACKUP_SECTOR_START * SAVE_SECTOR_SIZE, backupBuffer, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX)) {
        #ifdef SDK_PORT
        SaveBlockFooter_CheckInfo(&normalInfo[SECTOR_ID_BACKUP], saveData, (u64)backupBuffer, SAVE_BLOCK_ID_NORMAL);
        SaveBlockFooter_CheckInfo(&boxInfo[SECTOR_ID_BACKUP], saveData, (u64)backupBuffer, SAVE_BLOCK_ID_BOXES);
        #else
        SaveBlockFooter_CheckInfo(&normalInfo[SECTOR_ID_BACKUP], saveData, (u32)backupBuffer, SAVE_BLOCK_ID_NORMAL);
        SaveBlockFooter_CheckInfo(&boxInfo[SECTOR_ID_BACKUP], saveData, (u32)backupBuffer, SAVE_BLOCK_ID_BOXES);
        #endif
    } else {
        SaveData_CheckInfoInit(&normalInfo[SECTOR_ID_BACKUP]);
        SaveData_CheckInfoInit(&boxInfo[SECTOR_ID_BACKUP]);
    }

    Heap_Free(primaryBuffer);
    Heap_Free(backupBuffer);

    int currNormalSector, currBoxSector, staleNormalSector, staleBoxSector;
    int normalResult = SaveCheckInfo_CompareSectors(&normalInfo[SECTOR_ID_PRIMARY], &normalInfo[SECTOR_ID_BACKUP], &currNormalSector, &staleNormalSector);
    int boxResult = SaveCheckInfo_CompareSectors(&boxInfo[SECTOR_ID_PRIMARY], &boxInfo[SECTOR_ID_BACKUP], &currBoxSector, &staleBoxSector);

    if (normalResult == SECTOR_RESULT_INVALID && boxResult == SECTOR_RESULT_INVALID) {
        return LOAD_RESULT_EMPTY;
    }

    if (normalResult == SECTOR_RESULT_INVALID || boxResult == SECTOR_RESULT_INVALID) {
        return LOAD_RESULT_ERROR;
    }

    if (normalResult == SECTOR_RESULT_VALID && boxResult == SECTOR_RESULT_VALID) {
        if (normalInfo[currNormalSector].globalCounter == boxInfo[currBoxSector].globalCounter) {
            SaveData_SetBlockCheckInfo(saveData, normalInfo, boxInfo, currNormalSector, currBoxSector);
            return LOAD_RESULT_OK;
        } else {
            SaveData_SetBlockCheckInfo(saveData, normalInfo, boxInfo, staleNormalSector, currBoxSector);
            return LOAD_RESULT_CORRUPT;
        }
    }

    if (normalResult == SECTOR_RESULT_PARTIAL_VALID && boxResult == SECTOR_RESULT_VALID) {
        if (normalInfo[currNormalSector].globalCounter == boxInfo[currBoxSector].globalCounter) {
            SaveData_SetBlockCheckInfo(saveData, normalInfo, boxInfo, currNormalSector, currBoxSector);
            return LOAD_RESULT_CORRUPT;
        } else if (normalInfo[currNormalSector].globalCounter == boxInfo[staleBoxSector].globalCounter) {
            SaveData_SetBlockCheckInfo(saveData, normalInfo, boxInfo, currNormalSector, staleBoxSector);
            return LOAD_RESULT_CORRUPT;
        }

        return LOAD_RESULT_ERROR;
    }

    if (normalResult == SECTOR_RESULT_VALID && boxResult == SECTOR_RESULT_PARTIAL_VALID) {
        if (normalInfo[currNormalSector].globalCounter == boxInfo[currBoxSector].globalCounter) {
            SaveData_SetBlockCheckInfo(saveData, normalInfo, boxInfo, currNormalSector, currBoxSector);
            return LOAD_RESULT_OK;
        } else {
            SaveData_SetBlockCheckInfo(saveData, normalInfo, boxInfo, staleNormalSector, currBoxSector);
            return LOAD_RESULT_CORRUPT;
        }
    }

    if (normalResult == SECTOR_RESULT_PARTIAL_VALID
        && boxResult == SECTOR_RESULT_PARTIAL_VALID
        && currNormalSector == currBoxSector) {
        GF_ASSERT(normalInfo[currNormalSector].globalCounter == boxInfo[currBoxSector].globalCounter);
        SaveData_SetBlockCheckInfo(saveData, normalInfo, boxInfo, currNormalSector, currBoxSector);
        return LOAD_RESULT_OK;
    } else {
        GF_ASSERT(normalInfo[currNormalSector].globalCounter == boxInfo[currBoxSector].globalCounter);
        SaveData_SetBlockCheckInfo(saveData, normalInfo, boxInfo, currNormalSector, currBoxSector);
        return LOAD_RESULT_CORRUPT;
    }
}

static void SaveDataExtra_LoadCheck(SaveData *saveData, int *frontierResult, int *videoResult)
{
    int loadResult;
    MiscSaveBlock *miscSave = SaveData_MiscSaveBlock(saveData);

    *frontierResult = LOAD_RESULT_OK;
    *videoResult = LOAD_RESULT_OK;

    if (SaveData_MiscSaveBlock_InitFlag(saveData) == FALSE) {
        return;
    }

    BOOL isOld;
    u32 currKey, oldKey;
    u8 loadFlag;

    MiscSaveBlock_ExtraSaveKey(miscSave, EXTRA_SAVE_TABLE_ENTRY_FRONTIER, &currKey, &oldKey, &loadFlag);

    void *saveBuffer;
    if (currKey != EXTRA_SAVE_TABLE_ENTRY_NONE || oldKey != EXTRA_SAVE_TABLE_ENTRY_NONE) {
        saveBuffer = SaveDataExtra_Mirror(saveData, HEAP_ID_APPLICATION, EXTRA_SAVE_TABLE_ENTRY_FRONTIER, &loadResult, &isOld);
        Heap_Free(saveBuffer);

        if (loadResult == LOAD_RESULT_CORRUPT) {
            *frontierResult = LOAD_RESULT_ERROR;
        } else if (loadResult == LOAD_RESULT_OK && isOld == TRUE) {
            *frontierResult = LOAD_RESULT_CORRUPT;
        }
    }

    for (int i = EXTRA_SAVE_TABLE_ENTRY_MY_RECORDINGS; i <= EXTRA_SAVE_TABLE_ENTRY_DL_RECORDINGS_2; i++) {
        MiscSaveBlock_ExtraSaveKey(miscSave, i, &currKey, &oldKey, &loadFlag);

        if (currKey != EXTRA_SAVE_TABLE_ENTRY_NONE || oldKey != EXTRA_SAVE_TABLE_ENTRY_NONE) {
            saveBuffer = SaveDataExtra_Mirror(saveData, HEAP_ID_APPLICATION, i, &loadResult, &isOld);
            Heap_Free(saveBuffer);

            if (loadResult == LOAD_RESULT_CORRUPT) {
                *videoResult = LOAD_RESULT_ERROR;
            } else if (loadResult == LOAD_RESULT_OK && isOld == TRUE) {
                if (*videoResult != LOAD_RESULT_ERROR) {
                    *videoResult = LOAD_RESULT_CORRUPT;
                }
            }
        }
    }
}

static BOOL SaveBlock_Load(int sectorID, const SaveBlockInfo *blockInfo, u8 *blockOffset)
{
    u32 saveOffset = SaveData_SaveOffset(sectorID, blockInfo);
    blockOffset += blockInfo->offset;

    return SaveData_CardLoad(saveOffset, blockOffset, blockInfo->size);
}

static BOOL SaveDataState_Load(SaveData *saveData)
{
    int i;

    for (i = 0; i < SAVE_BLOCK_ID_MAX; i++) {
        if (SaveBlock_Load(saveData->blockOffsets[i], &saveData->blockInfo[i], saveData->body.data) == FALSE) {
            return FALSE;
        }

        #ifdef SDK_PORT
        if (SaveBlockFooter_Validate(saveData, (u64)saveData->body.data, i) == FALSE) {
            return FALSE;
        }
        #else
        if (SaveBlockFooter_Validate(saveData, (u32)saveData->body.data, i) == FALSE) {
            return FALSE;
        }
        #endif
    }

    for (i = 0; i < SAVE_TABLE_ENTRY_MAX; i++) {
        saveData->pageInfo[i].checksum = CalcCRC16Checksum(SaveData_SaveTable(saveData, i), saveData->pageInfo[i].size);
    }

    return TRUE;
}

static s32 SaveDataState_InitBlock(SaveData *saveData, int blockID, u8 sectorID)
{
    const SaveBlockInfo *blockInfo = &saveData->blockInfo[blockID];

    #ifdef SDK_PORT
    SaveBlockFooter_Set(saveData, (u64)saveData->body.data, blockID);
    #else
    SaveBlockFooter_Set(saveData, (u32)saveData->body.data, blockID);
    #endif

    u32 saveOffset = SaveData_SaveOffset(sectorID, blockInfo);
    u8 *bodyOffset = saveData->body.data + blockInfo->offset;

    return SaveData_CardSave_Init(saveOffset, bodyOffset, blockInfo->size - sizeof(SaveBlockFooter));
}

static s32 SaveDataState_InitFooter(SaveData *saveData, int blockID, u8 sectorID)
{
    const SaveBlockInfo *blockInfo = &saveData->blockInfo[blockID];

    u32 saveOffset = SaveData_SaveOffset(sectorID, blockInfo) + blockInfo->size - sizeof(SaveBlockFooter);
    u8 *bodyOffset = saveData->body.data + blockInfo->offset + blockInfo->size - sizeof(SaveBlockFooter);

    return SaveData_CardSave_Init(saveOffset, bodyOffset, sizeof(SaveBlockFooter));
}

static s32 SaveDataState_InitFooter_Secondary(SaveData *saveData, int blockID, u8 sectorID)
{
    const SaveBlockInfo *blockInfo = &saveData->blockInfo[blockID];

    u32 saveOffset = SaveData_SaveOffset(sectorID, blockInfo) + blockInfo->size - sizeof(SaveBlockFooter) + SECONDARY_FOOTER_SIZE;
    u8 *bodyOffset = saveData->body.data + blockInfo->offset + blockInfo->size - sizeof(SaveBlockFooter) + SECONDARY_FOOTER_SIZE;

    return SaveData_CardSave_Init(saveOffset, bodyOffset, SECONDARY_FOOTER_SIZE);
}

static void SaveDataState_Init(SaveData *saveData, SaveDataState *state, int blockID)
{
    SAVE_TXN_BEGIN();
    for (int i = 0; i < SAVE_BLOCK_ID_MAX; i++) {
        state->blockCounterBackup[i] = saveData->blockCounters[i];
        saveData->blockCounters[i]++;
    }

    state->mainSequence = 0;
    state->fullSaveMode = FALSE;
    state->locked = FALSE;

    if (blockID == SAVE_BLOCK_ID_MAX) {
        if (saveData->fullSaveRequired) {
            state->fullSaveMode = TRUE;
            state->globalCounterBackup = saveData->globalCounter;
            saveData->globalCounter++;

            state->startBlock = SAVE_BLOCK_ID_NORMAL;
            state->currentBlock = SAVE_BLOCK_ID_NORMAL;
            state->endBlock = SAVE_BLOCK_ID_MAX;
        } else {
            state->startBlock = SAVE_BLOCK_ID_NORMAL;
            state->currentBlock = SAVE_BLOCK_ID_NORMAL;
            state->endBlock = SAVE_BLOCK_ID_NORMAL + 1;
        }
    } else {
        state->startBlock = blockID;
        state->currentBlock = blockID;
        state->endBlock = blockID + 1;
    }

    SleepLock(SLEEP_TYPE_SAVE_DATA);
}

static int SaveDataState_Main(SaveData *saveData, SaveDataState *state)
{
    BOOL saveResult;

    switch (state->mainSequence) {
    case 0:
        state->lockID = SaveDataState_InitBlock(saveData, state->currentBlock, !saveData->blockOffsets[state->currentBlock]);
        state->locked = TRUE;
        state->mainSequence++;
    case 1:
        if (SaveData_CardSave_Main(state->lockID, state->locked, &saveResult) == FALSE) {
            break;
        }

        state->locked = FALSE;

        if (!saveResult) {
            return SAVE_RESULT_CORRUPT;
        }

        state->mainSequence++;
    case 2:
        state->lockID = SaveDataState_InitFooter_Secondary(saveData, state->currentBlock, !saveData->blockOffsets[state->currentBlock]);
        state->locked = TRUE;
        state->mainSequence++;
    case 3:
        if (SaveData_CardSave_Main(state->lockID, state->locked, &saveResult) == FALSE) {
            break;
        }

        state->locked = FALSE;

        if (!saveResult) {
            return SAVE_RESULT_CORRUPT;
        }

        state->mainSequence++;

        if (state->currentBlock + 1 == state->endBlock) {
            return SAVE_RESULT_PROCEED_FINAL;
        }
    case 4:
        state->lockID = SaveDataState_InitFooter(saveData, state->currentBlock, !saveData->blockOffsets[state->currentBlock]);
        state->locked = TRUE;
        state->mainSequence++;
    case 5:
        if (SaveData_CardSave_Main(state->lockID, state->locked, &saveResult) == FALSE) {
            break;
        }

        state->locked = FALSE;

        if (!saveResult) {
            return SAVE_RESULT_CORRUPT;
        }

        state->currentBlock++;

        if (state->currentBlock == state->endBlock) {
            return SAVE_RESULT_OK;
        }

        state->mainSequence = 0;
        break;
    }

    return 0;
}

static void SaveDataState_End(SaveData *saveData, SaveDataState *state, int saveResult)
{
    int i;

    // Route Dex progress (outside the vanilla blocks, see route_dex.c) goes with the normal block
    if (saveResult != SAVE_RESULT_CORRUPT && state->startBlock == SAVE_BLOCK_ID_NORMAL) {
        RouteDex_SaveData_Write(saveData);
    }

    if (saveResult == SAVE_RESULT_CORRUPT) {
        SAVE_TXN_ROLLBACK();
    } else {
        SAVE_TXN_COMMIT();
    }

    if (saveResult == SAVE_RESULT_CORRUPT) {
        if (state->fullSaveMode) {
            saveData->globalCounter = state->globalCounterBackup;
        }

        for (i = 0; i < SAVE_BLOCK_ID_MAX; i++) {
            saveData->blockCounters[i] = state->blockCounterBackup[i];
        }
    } else {
        for (i = state->startBlock; i < state->endBlock; i++) {
            saveData->blockOffsets[i] = !saveData->blockOffsets[i];
        }

        saveData->dataExists = TRUE;
        saveData->isNewGameData = FALSE;
        saveData->fullSaveRequired = FALSE;
    }

    SleepUnlock(SLEEP_TYPE_SAVE_DATA);
}

static void SaveDataState_Cancel(SaveData *saveData, SaveDataState *state)
{
    int i;

    if (state->fullSaveMode) {
        saveData->globalCounter = state->globalCounterBackup;
    }

    for (i = 0; i < SAVE_BLOCK_ID_MAX; i++) {
        saveData->blockCounters[i] = state->blockCounterBackup[i];
    }

    if (!CARD_TryWaitBackupAsync()) {
        CARD_CancelBackupAsync();
    }

    if (state->locked) {
        CARD_UnlockBackup(state->lockID);
        OS_ReleaseLockID(state->lockID);
        state->locked = FALSE;
    }

    SAVE_TXN_ROLLBACK();
    SleepUnlock(SLEEP_TYPE_SAVE_DATA);
}

BOOL SaveDataState_Save(SaveData *saveData)
{
    SaveDataState state;
    SaveDataState_Init(saveData, &state, SAVE_BLOCK_ID_MAX);

    int saveResult;

    do {
        saveResult = SaveDataState_Main(saveData, &state);
    } while (saveResult == SAVE_RESULT_PROCEED || saveResult == SAVE_RESULT_PROCEED_FINAL);

    SaveDataState_End(saveData, &state, saveResult);
    return saveResult;
}

// The bytes SaveData_Save would write, built without saving. SaveData_Save
// itself is no use here: it advances the counters and flips the block
// offsets even before it knows the write worked, it rewrites the footers
// inside the live body, and the simulator's rollback for a failed
// transaction forgets the loaded flash image altogether. This takes the
// same decisions on a private copy instead.
//
// The caller fills image with the current 512 KB flash and copy with a
// copy of the save data whose field snapshot is already recorded. Keeping
// the rest of the flash matters: an ordinary save writes only the normal
// block, so the boxes, the frontier and video extra saves and the older
// half all have to come along exactly as they are. A new game erases every
// footer first, as SaveData_Save does, so an older game in the file cannot
// win the counter comparison on load.
BOOL SaveData_BuildImageCopy(SaveData *copy, u8 *image, u32 imageSize)
{
    if (copy == NULL || image == NULL || !copy->backupExists
        || imageSize < (u32)(BACKUP_SECTOR_START * SAVE_SECTOR_SIZE + SAVE_SECTOR_SIZE * SAVE_PAGE_MAX)) {
        return FALSE;
    }

    if (copy->isNewGameData) {
        for (int block = 0; block < SAVE_BLOCK_ID_MAX; block++) {
            const SaveBlockInfo *info = &copy->blockInfo[block];
            for (int sector = 0; sector < SECTOR_ID_MAX; sector++) {
                u32 offset = SaveData_SaveOffset(sector, info) + info->size - sizeof(SaveBlockFooter);
                memset(image + offset, 0xff, sizeof(SaveBlockFooter));
            }
        }
    }

    // SaveDataState_Init for a whole save, minus the transaction and the
    // sleep lock: every block counter moves, the global one only for a
    // full save, and a full save is the only one that writes the boxes.
    for (int i = 0; i < SAVE_BLOCK_ID_MAX; i++) {
        copy->blockCounters[i]++;
    }
    int endBlock = SAVE_BLOCK_ID_NORMAL + 1;
    if (copy->fullSaveRequired) {
        copy->globalCounter++;
        endBlock = SAVE_BLOCK_ID_MAX;
    }

    for (int block = SAVE_BLOCK_ID_NORMAL; block < endBlock; block++) {
        const SaveBlockInfo *info = &copy->blockInfo[block];
        if (info->size == 0) {
            return FALSE;
        }
#ifdef SDK_PORT
        SaveBlockFooter_Set(copy, (u64)copy->body.data, block);
#else
        SaveBlockFooter_Set(copy, (u32)copy->body.data, block);
#endif
        // The block, its secondary footer and its footer are one run of
        // body bytes; the card path writes them in three pieces only so a
        // torn write cannot validate.
        memcpy(image + SaveData_SaveOffset(!copy->blockOffsets[block], info),
               copy->body.data + info->offset, info->size);
    }

    // SaveDataState_End writes the Route Dex with the normal block.
    RouteDex_SaveData_WriteImage(copy, image, imageSize);
    return TRUE;
}

static BOOL SaveBlockFooter_Erase(const SaveData *saveData, int blockID, int sectorID)
{
    SaveBlockFooter footer;
    const SaveBlockInfo *blockInfo = &saveData->blockInfo[blockID];

    MI_CpuFill8(&footer, 0xff, sizeof(SaveBlockFooter));
    u32 saveOffset = SaveData_SaveOffset(sectorID, blockInfo) + blockInfo->size - sizeof(SaveBlockFooter);

    return SaveData_CardSave(saveOffset, &footer, sizeof(SaveBlockFooter));
}

static void SaveData_LayoutMismatch(const char *what, long entry, unsigned long expected, unsigned long actual)
{
    char message[256];
    snprintf(message, sizeof(message),
             "Save layout mismatch: %s %ld is %lu, but existing saves use %lu.",
             what, entry, actual, expected);
    fprintf(stderr, "%s\n", message);
    fflush(stderr);
    // A drifted layout must never read or write a save, in any build: it could take a good
    // save for a new game and save over it.
#ifdef SDK_PORT
    SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "pokeplatinum",
        "This build's save layout doesn't match existing saves, so the game has stopped without touching your save.", NULL);
    SIM_Headless_AssertFail(__FILE__, __LINE__, message);
#endif
    exit(1);
}

// Compares the layout this build computes with gSaveLayout, which describes the saves players
// already have. A mismatch stops the game here: reading on would take a good save for a corrupt
// or empty one, and writing on would move footers over live data.
static void SaveData_CheckLayoutDimensions(void)
{
    if (SAVE_SECTOR_SIZE != 0x1000 || SAVE_PAGE_MAX != 32 || BACKUP_SECTOR_START != 64
        || sizeof(SaveDataBody) != SAVE_SECTOR_SIZE * SAVE_PAGE_MAX) {
        SaveData_LayoutMismatch("flash geometry", 0, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX, sizeof(SaveDataBody));
    }
    if (gSaveTableSize != 38 || gSaveLayoutSize != 38 || SAVE_TABLE_ENTRY_MAX != 38
        || gSaveTableSize > SAVE_TABLE_ENTRY_MAX) {
        SaveData_LayoutMismatch("entry count", 0, 38, gSaveTableSize);
    }
    if (gExtraSaveTableSize != 6 || gExtraSaveLayoutSize != 6 || EXTRA_SAVE_TABLE_ENTRY_MAX != 6) {
        SaveData_LayoutMismatch("extra entry count", 0, 6, gExtraSaveTableSize);
    }
}

static void SaveData_CheckLayout(const SaveData *saveData)
{
    static BOOL checked = FALSE;
    u32 offset = 0;
    int i;

    if (checked) {
        return;
    }

    if (SAVE_SECTOR_SIZE != 0x1000 || SAVE_PAGE_MAX != 32 || BACKUP_SECTOR_START != 64
        || sizeof(SaveDataBody) != SAVE_SECTOR_SIZE * SAVE_PAGE_MAX) {
        SaveData_LayoutMismatch("flash geometry", 0, SAVE_SECTOR_SIZE * SAVE_PAGE_MAX, sizeof(SaveDataBody));
    }
    if (gSaveTableSize != gSaveLayoutSize || gSaveLayoutSize != 38 || SAVE_TABLE_ENTRY_MAX != 38) {
        SaveData_LayoutMismatch("entry count", 0, 38, gSaveTableSize);
    }

    for (i = 0; i < gSaveLayoutSize; i++) {
        const SaveLayoutEntry *want = &gSaveLayout[i];
        const SaveTableEntry *entry = &gSaveTable[i];
        const SavePageInfo *page = &saveData->pageInfo[i];
        int rawSize = entry->sizeFunc();
        u32 span = want->rawSize + 4 - (want->rawSize % 4) + 4;

        if (want->dataID != i || entry->dataID != i || page->pageID != i) {
            SaveData_LayoutMismatch("entry order", i, i, entry->dataID);
        }
        if (entry->blockID != want->blockID || page->blockID != want->blockID) {
            SaveData_LayoutMismatch("entry block", i, want->blockID, entry->blockID);
        }
        if (rawSize < 0 || (u32)rawSize != want->rawSize) {
            SaveData_LayoutMismatch("entry raw size", i, want->rawSize, (unsigned long)rawSize);
        }
        if (span != want->span || page->size != want->span
            || SaveTableEntry_BodySize(i) < 0 || (u32)SaveTableEntry_BodySize(i) != want->span) {
            SaveData_LayoutMismatch("entry packed span", i, want->span, page->size);
        }
        if (want->offset != offset || page->location != want->offset) {
            SaveData_LayoutMismatch("entry offset", i, want->offset, page->location);
        }
        offset += want->span;
        if (i + 1 < gSaveLayoutSize && want->blockID != gSaveLayout[i + 1].blockID) {
            offset += sizeof(SaveBlockFooter);
        }
    }

    {
        const SaveBlockInfo *normal = &saveData->blockInfo[SAVE_BLOCK_ID_NORMAL];
        const SaveBlockInfo *boxes = &saveData->blockInfo[SAVE_BLOCK_ID_BOXES];

        if (offset != SAVE_LAYOUT_BOXES_FOOTER_OFFSET
            || normal->offset != SAVE_LAYOUT_NORMAL_OFFSET || normal->size != SAVE_LAYOUT_NORMAL_SIZE
            || normal->sectorStartPos != 0 || normal->sectorsInUse != 13
            || normal->offset + normal->size - sizeof(SaveBlockFooter) != SAVE_LAYOUT_NORMAL_FOOTER_OFFSET) {
            SaveData_LayoutMismatch("normal block", SAVE_BLOCK_ID_NORMAL, SAVE_LAYOUT_NORMAL_SIZE, normal->size);
        }
        if (boxes->offset != SAVE_LAYOUT_BOXES_OFFSET || boxes->size != SAVE_LAYOUT_BOXES_SIZE
            || boxes->sectorStartPos != 13 || boxes->sectorsInUse != 19
            || boxes->offset + boxes->size - sizeof(SaveBlockFooter) != SAVE_LAYOUT_BOXES_FOOTER_OFFSET
            || boxes->offset + boxes->size > SAVE_SECTOR_SIZE * SAVE_PAGE_MAX) {
            SaveData_LayoutMismatch("boxes block", SAVE_BLOCK_ID_BOXES, SAVE_LAYOUT_BOXES_SIZE, boxes->size);
        }
    }

    if (gExtraSaveTableSize != gExtraSaveLayoutSize || gExtraSaveLayoutSize != EXTRA_SAVE_TABLE_ENTRY_MAX) {
        SaveData_LayoutMismatch("extra entry count", 0, EXTRA_SAVE_TABLE_ENTRY_MAX, gExtraSaveTableSize);
    }
    for (i = 0; i < gExtraSaveLayoutSize; i++) {
        const SaveLayoutExtra *want = &gExtraSaveLayout[i];
        const SaveTableEntry *entry = &gExtraSaveTable[i];
        int rawSize = entry->sizeFunc();
        u32 end = want->page * SAVE_SECTOR_SIZE + want->rawSize + sizeof(SaveCheckFooter);
        u32 reservedEnd = (want->page + want->pageCount) * SAVE_SECTOR_SIZE;

        if (want->dataID != i || entry->dataID != i || entry->blockID != want->page) {
            SaveData_LayoutMismatch("extra entry page", i, want->page, entry->blockID);
        }
        if (rawSize < 0 || (u32)rawSize != want->rawSize) {
            SaveData_LayoutMismatch("extra entry raw size", i, want->rawSize, (unsigned long)rawSize);
        }
        // The footer sits right after the raw bytes, so the whole extent, in both halves, has to
        // stay inside the pages this entry owns and short of the pages nothing may write.
        if (end > reservedEnd || want->page + want->pageCount > SAVE_LAYOUT_RESERVED_PAGE_START
            || (i + 1 < gExtraSaveLayoutSize && want->page + want->pageCount > gExtraSaveLayout[i + 1].page)
            || BACKUP_SECTOR_START * SAVE_SECTOR_SIZE + end > 0x80000) {
            SaveData_LayoutMismatch("extra entry extent", i, reservedEnd, end);
        }
    }
    if (SAVE_LAYOUT_RESERVED_PAGE_START != 44 || SAVE_LAYOUT_RESERVED_PAGE_END != 63
        || SAVE_LAYOUT_ROUTE_DEX_PAGE != 63 || SAVE_LAYOUT_ROUTE_DEX_SIZE > SAVE_SECTOR_SIZE
        || SAVE_LAYOUT_ROUTE_DEX_PAGE + BACKUP_SECTOR_START != 127) {
        SaveData_LayoutMismatch("reserved pages", 0, 63, SAVE_LAYOUT_ROUTE_DEX_PAGE);
    }

    checked = TRUE;
}

int SaveTableEntry_BodySize(int saveTableID)
{
    const SaveTableEntry *saveTable = gSaveTable;

    GF_ASSERT(saveTableID < gSaveTableSize);
    int size = saveTable[saveTableID].sizeFunc();

    size += 4 - (size % 4);
    size += 4;

    return size;
}

static void SavePageInfo_Init(SavePageInfo *pageInfo)
{
    const SaveTableEntry *saveTable = gSaveTable;
    int i, totalSize = 0;

    GF_ASSERT(gSaveTableSize == SAVE_TABLE_ENTRY_MAX);

    for (i = 0; i < gSaveTableSize; i++) {
        GF_ASSERT(saveTable[i].dataID == i);

        pageInfo[i].pageID = saveTable[i].dataID;
        pageInfo[i].size = SaveTableEntry_BodySize(i);
        pageInfo[i].location = totalSize;
        pageInfo[i].checksum = 0;
        pageInfo[i].blockID = saveTable[i].blockID;

        totalSize += pageInfo[i].size;

        if ((i == gSaveTableSize - 1) || (saveTable[i].blockID != saveTable[i + 1].blockID)) {
            totalSize += sizeof(SaveBlockFooter);
        }
    }

    GF_ASSERT(totalSize <= SAVE_SECTOR_SIZE * SAVE_PAGE_MAX);
}

static void SaveBlockInfo_Init(SaveBlockInfo *blockInfo, const SavePageInfo *pageInfo)
{
    int totalSectors = 0, blockOffset = 0, i, page = 0;

    for (i = 0; i < SAVE_BLOCK_ID_MAX; i++) {
        blockInfo[i].saveBlockID = i;
        blockInfo[i].size = 0;

        while (page < gSaveTableSize && pageInfo[page].blockID == i) {
            blockInfo[i].size += pageInfo[page].size;
            page++;
        }

        blockInfo[i].size += sizeof(SaveBlockFooter);
        blockInfo[i].sectorStartPos = totalSectors;
        blockInfo[i].offset = blockOffset;
        blockInfo[i].sectorsInUse = (blockInfo[i].size + SAVE_SECTOR_SIZE - 1) / SAVE_SECTOR_SIZE;

        totalSectors += blockInfo[i].sectorsInUse;
        blockOffset += blockInfo[i].size;
    }

    GF_ASSERT(totalSectors == blockInfo[SAVE_BLOCK_ID_MAX - 1].sectorStartPos + blockInfo[SAVE_BLOCK_ID_MAX - 1].sectorsInUse);
    GF_ASSERT(totalSectors <= SAVE_PAGE_MAX);
}

static void SaveTable_Clear(SaveDataBody *body, const SavePageInfo *pageInfo)
{
    const SaveTableEntry *saveTable = gSaveTable;
    MI_CpuClearFast(body->data, sizeof(body->data));

    int i, size;
    void *page;
    u32 location;

    for (i = 0; i < gSaveTableSize; i++) {
        location = pageInfo[i].location;
        page = &body->data[location];
        size = pageInfo[i].size;
        MI_CpuClearFast(page, size);
        saveTable[i].initFunc(page);
    }
}

void SaveDataExtra_Init(SaveData *saveData)
{
    const SaveTableEntry *extraTable = gExtraSaveTable;

    if (SaveData_MiscSaveBlock_InitFlag(saveData) == TRUE) {
        return;
    }

    int i, loadResult;
    void *extraData;

    for (i = 0; i < gExtraSaveTableSize; i++) {
        if (extraTable[i].dataID == EXTRA_SAVE_TABLE_ENTRY_HALL_OF_FAME) {
            continue;
        }

        extraData = SaveDataExtra_Get(saveData, HEAP_ID_APPLICATION, extraTable[i].dataID, &loadResult);

        GF_ASSERT(extraData != NULL);
        MI_CpuClear8(extraData, extraTable[i].sizeFunc());

        extraTable[i].initFunc(extraData);

        SaveDataExtra_Save(saveData, extraTable[i].dataID, extraData);
        Heap_Free(extraData);
    }

    SaveData_MiscSaveBlock_SetInitFlag(saveData);
}

static void SaveCheckFooter_Set(const SaveData *saveData, void *saveBody, int extraSaveID, u32 size)
{
    SaveCheckFooter *footer = (SaveCheckFooter *)(saveBody + size);

    footer->signature = SECTOR_SIGNATURE;
    footer->saveCounter = saveData->sectorCounter + 1;
    footer->size = size;
    footer->id = extraSaveID;
    footer->checksum = CalcCRC16Checksum(saveBody, size + sizeof(SaveCheckFooter) - 2);
}

static BOOL SaveCheckFooter_Validate(const SaveData *saveData, void *saveBody, int extraSaveID, u32 size)
{
    SaveCheckFooter *footer = (SaveCheckFooter *)(saveBody + size);

    if (footer->signature != SECTOR_SIGNATURE) {
        return FALSE;
    }

    if (footer->size != size) {
        return FALSE;
    }

    if (footer->id != extraSaveID) {
        return FALSE;
    }

    if (footer->checksum != CalcCRC16Checksum(saveBody, size + sizeof(SaveCheckFooter) - 2)) {
        return FALSE;
    }

    return TRUE;
}

static u32 SaveCheckFooter_SaveCounter(void *saveBody, u32 size)
{
    return ((SaveCheckFooter *)(saveBody + size))->saveCounter;
}

int SaveDataExtra_Save(const SaveData *saveData, int extraSaveID, void *data)
{
    SaveData_CheckLayout(saveData);
    SAVE_TXN_BEGIN();
    SleepLock(SLEEP_TYPE_SAVE_DATA);
    GF_ASSERT(extraSaveID < gExtraSaveTableSize);

    const SaveTableEntry *saveTable = &gExtraSaveTable[extraSaveID];
    GF_ASSERT(saveTable->dataID == extraSaveID);

    u32 size = saveTable->sizeFunc() + sizeof(SaveCheckFooter);
    BOOL saveResult;

    if (saveData->sectorSwitch == SECTOR_ID_BACKUP) {
        SaveCheckFooter_Set(saveData, data, extraSaveID, saveTable->sizeFunc());
        saveResult = SaveData_CardSave((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, data, size);

        GF_ASSERT(SaveCheckFooter_Validate(saveData, data, extraSaveID, saveTable->sizeFunc()) == TRUE);
        SaveCheckFooter_Set(saveData, data, extraSaveID, saveTable->sizeFunc());

        saveResult |= SaveData_CardSave((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, data, size);
        GF_ASSERT(SaveCheckFooter_Validate(saveData, data, extraSaveID, saveTable->sizeFunc()) == TRUE);
    } else {
        SaveCheckFooter_Set(saveData, data, extraSaveID, saveTable->sizeFunc());
        saveResult = SaveData_CardSave((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, data, size);

        GF_ASSERT(SaveCheckFooter_Validate(saveData, data, extraSaveID, saveTable->sizeFunc()) == TRUE);
        SaveCheckFooter_Set(saveData, data, extraSaveID, saveTable->sizeFunc());

        saveResult |= SaveData_CardSave((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, data, size);
        GF_ASSERT(SaveCheckFooter_Validate(saveData, data, extraSaveID, saveTable->sizeFunc()) == TRUE);
    }

    if (saveResult == TRUE) {
        SleepUnlock(SLEEP_TYPE_SAVE_DATA);
        SAVE_TXN_COMMIT();
        return SAVE_RESULT_OK;
    } else {
        SleepUnlock(SLEEP_TYPE_SAVE_DATA);
        SAVE_TXN_ROLLBACK();
        return SAVE_RESULT_CORRUPT;
    }
}

int SaveDataExtra_SaveMirror(SaveData *saveData, int extraSaveID, void *data)
{
    SaveData_CheckLayout(saveData);
    SAVE_TXN_BEGIN();
    SleepLock(SLEEP_TYPE_SAVE_DATA);
    GF_ASSERT(extraSaveID < gExtraSaveTableSize);

    const SaveTableEntry *saveTable = &gExtraSaveTable[extraSaveID];
    GF_ASSERT(saveTable->dataID == extraSaveID);

    u32 size = saveTable->sizeFunc() + sizeof(SaveCheckFooter);

    u32 currKey, oldKey, newKey;
    u8 keyFlag;
    SaveDataExtra_SaveKey(saveData, extraSaveID, &currKey, &oldKey, &keyFlag);

    do {
        newKey = ARNG_Next(currKey);
    } while (newKey == EXTRA_SAVE_TABLE_ENTRY_NONE);

    SaveDataExtra_SetSaveKey(saveData, extraSaveID, newKey, currKey, keyFlag ^ 1);

    *((u32 *)data) = newKey;

    BOOL saveResult;

    if (keyFlag == 1) {
        SaveCheckFooter_Set(saveData, data, extraSaveID, saveTable->sizeFunc());
        saveResult = SaveData_CardSave((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, data, size);
        GF_ASSERT(SaveCheckFooter_Validate(saveData, data, extraSaveID, saveTable->sizeFunc()) == TRUE);
    } else {
        SaveCheckFooter_Set(saveData, data, extraSaveID, saveTable->sizeFunc());
        saveResult = SaveData_CardSave((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, data, size);
        GF_ASSERT(SaveCheckFooter_Validate(saveData, data, extraSaveID, saveTable->sizeFunc()) == TRUE);
    }

    if (saveResult == TRUE) {
        SleepUnlock(SLEEP_TYPE_SAVE_DATA);
        SAVE_TXN_COMMIT();
        return SAVE_RESULT_OK;
    } else {
        SleepUnlock(SLEEP_TYPE_SAVE_DATA);
        SAVE_TXN_ROLLBACK();
        return SAVE_RESULT_CORRUPT;
    }
}

void *SaveDataExtra_Get(SaveData *saveData, enum HeapID heapID, int extraSaveID, int *loadResult)
{
    SaveData_CheckLayout(saveData);
    GF_ASSERT(extraSaveID < gExtraSaveTableSize);

    const SaveTableEntry *saveTable = &gExtraSaveTable[extraSaveID];
    GF_ASSERT(saveTable->dataID == extraSaveID);

    u32 size = saveTable->sizeFunc() + sizeof(SaveCheckFooter);
    void *ret = Heap_Alloc(heapID, size);

    SaveData_CardLoad((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);

    BOOL primaryResult = SaveCheckFooter_Validate(saveData, ret, extraSaveID, saveTable->sizeFunc());
    u32 primaryCounter = SaveCheckFooter_SaveCounter(ret, saveTable->sizeFunc());

    SaveData_CardLoad((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);

    BOOL backupResult = SaveCheckFooter_Validate(saveData, ret, extraSaveID, saveTable->sizeFunc());
    u32 backupCounter = SaveCheckFooter_SaveCounter(ret, saveTable->sizeFunc());

    *loadResult = LOAD_RESULT_OK;

    if (primaryResult == TRUE && backupResult == FALSE) {
        saveData->sectorSwitch = SECTOR_ID_PRIMARY;
        saveData->sectorCounter = primaryCounter;
        SaveData_CardLoad((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
        return ret;
    }

    if (primaryResult == FALSE && backupResult == TRUE) {
        saveData->sectorSwitch = SECTOR_ID_BACKUP;
        saveData->sectorCounter = backupCounter;
        SaveData_CardLoad((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
        return ret;
    }

    if (primaryResult == TRUE && backupResult == TRUE) {
        if (SaveCheckInfo_CompareCounters(primaryCounter, backupCounter) != -1) {
            saveData->sectorSwitch = SECTOR_ID_PRIMARY;
            saveData->sectorCounter = primaryCounter;
            SaveData_CardLoad((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
            return ret;
        } else {
            saveData->sectorSwitch = SECTOR_ID_BACKUP;
            saveData->sectorCounter = backupCounter;
            SaveData_CardLoad((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
            return ret;
        }
    }

    *loadResult = LOAD_RESULT_CORRUPT;

    saveData->sectorSwitch = 0;
    saveData->sectorCounter = 0;

    return ret;
}

void *SaveDataExtra_Mirror(SaveData *saveData, enum HeapID heapID, int extraSaveID, int *loadResult, BOOL *isOld)
{
    SaveData_CheckLayout(saveData);
    const SaveTableEntry *saveTable;
    void *ret;
    u32 size;
    BOOL primaryResult, backupResult;
    MiscSaveBlock *miscSave = SaveData_MiscSaveBlock(saveData);

    GF_ASSERT(extraSaveID < gExtraSaveTableSize);
    GF_ASSERT(extraSaveID != EXTRA_SAVE_TABLE_ENTRY_HALL_OF_FAME);

    saveTable = &gExtraSaveTable[extraSaveID];
    GF_ASSERT(saveTable->dataID == extraSaveID);

    size = saveTable->sizeFunc() + sizeof(SaveCheckFooter);
    ret = Heap_Alloc(heapID, size);

    u32 primaryKey, backupKey, currKey, oldKey;
    u8 keyFlag;

    SaveDataExtra_SaveKey(saveData, extraSaveID, &currKey, &oldKey, &keyFlag);

    SaveData_CardLoad((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
    primaryResult = SaveCheckFooter_Validate(saveData, ret, extraSaveID, saveTable->sizeFunc());

    MI_CpuCopy8(ret, &primaryKey, sizeof(u32));

    SaveData_CardLoad((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
    backupResult = SaveCheckFooter_Validate(saveData, ret, extraSaveID, saveTable->sizeFunc());

    MI_CpuCopy8(ret, &backupKey, sizeof(u32));

    *loadResult = LOAD_RESULT_OK;
    *isOld = FALSE;

    if (primaryResult == TRUE
        && backupResult == FALSE
        && currKey == primaryKey) {

        if (keyFlag == 1) {
            SaveDataExtra_SetSaveKey(saveData, extraSaveID, oldKey, oldKey, 0);
            *isOld = TRUE;
        }

        SaveData_CardLoad((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
        return ret;
    }

    if (primaryResult == FALSE
        && backupResult == TRUE
        && currKey == backupKey) {

        if (keyFlag == 0) {
            SaveDataExtra_SetSaveKey(saveData, extraSaveID, oldKey, oldKey, 1);
            *isOld = TRUE;
        }

        SaveData_CardLoad((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
        return ret;
    }

    if (primaryResult == TRUE && backupResult == TRUE) {
        if (keyFlag == 0) {
            if (currKey == primaryKey) {
                SaveData_CardLoad((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
                return ret;
            } else if (oldKey == backupKey) {
                SaveDataExtra_SetSaveKey(saveData, extraSaveID, oldKey, oldKey, keyFlag ^ 1);
                *isOld = TRUE;
                SaveData_CardLoad((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
                return ret;
            }
        } else {
            if (currKey == backupKey) {
                SaveData_CardLoad((BACKUP_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
                return ret;
            } else if (oldKey == primaryKey) {
                SaveDataExtra_SetSaveKey(saveData, extraSaveID, oldKey, oldKey, keyFlag ^ 1);
                *isOld = TRUE;
                SaveData_CardLoad((PRIMARY_SECTOR_START + saveTable->blockID) * SAVE_SECTOR_SIZE, ret, size);
                return ret;
            }
        }
    }

    *loadResult = LOAD_RESULT_CORRUPT;
    MiscSaveBlock_SetExtraSaveKey(miscSave, saveTable->dataID, EXTRA_SAVE_TABLE_ENTRY_NONE, EXTRA_SAVE_TABLE_ENTRY_NONE, 0);

    return ret;
}

static void SaveDataExtra_SaveKey(SaveData *saveData, int extraSaveID, u32 *returnKey, u32 *oldKey, u8 *keyFlag)
{
    MiscSaveBlock_ExtraSaveKey(SaveData_MiscSaveBlock(saveData), extraSaveID, returnKey, oldKey, keyFlag);
}

static void SaveDataExtra_SetSaveKey(SaveData *saveData, int extraSaveID, u32 newKey, u32 oldKey, u8 keyFlag)
{
    MiscSaveBlock_SetExtraSaveKey(SaveData_MiscSaveBlock(saveData), extraSaveID, newKey, oldKey, keyFlag);
}

BOOL SaveData_CardBackupType(void)
{
    s32 lockID = OS_GetLockID();
    GF_ASSERT(lockID != OS_LOCK_ID_ERROR);

    CARD_LockBackup(lockID);

    BOOL result;

    if (CARD_IdentifyBackup(CARD_BACKUP_TYPE_FLASH_4MBITS)) {
        result = CARD_BACKUP_TYPE_FLASH_4MBITS;
    } else if (CARD_IdentifyBackup(CARD_BACKUP_TYPE_FLASH_2MBITS)) {
        result = CARD_BACKUP_TYPE_FLASH_2MBITS;
    } else {
        result = CARD_BACKUP_TYPE_NOT_USE;
    }

    CARD_UnlockBackup(lockID);
    OS_ReleaseLockID(lockID);

    return result != CARD_BACKUP_TYPE_NOT_USE;
}

BOOL SaveData_CardSave(u32 address, void *data, u32 size)
{
    s32 lockID = SaveData_CardSave_Init(address, data, size);
    BOOL result;

    while (SaveData_CardSave_Main(lockID, TRUE, &result) == FALSE) {
        (void)0;
    }

    return result;
}

BOOL SaveData_CardLoad(u32 address, void *data, u32 size)
{
    s32 lockID = OS_GetLockID();
    GF_ASSERT(lockID != OS_LOCK_ID_ERROR);

    CARD_LockBackup(lockID);
    CARD_ReadFlashAsync(address, data, size, NULL, NULL);

    BOOL result = CARD_WaitBackupAsync();

    CARD_UnlockBackup(lockID);
    OS_ReleaseLockID(lockID);

    if (!result) {
        Heap_Free(sSaveDataPtr);
        sub_0209A74C(HEAP_ID_SAVE);
    }

    return result;
}

static void CB_SaveComplete(void *unused)
{
    sSaveComplete = TRUE;
}

static s32 SaveData_CardSave_Init(u32 address, void *data, u32 size)
{
    s32 lockID = OS_GetLockID();
    GF_ASSERT(lockID != OS_LOCK_ID_ERROR);

    CARD_LockBackup(lockID);

    u32 buffer;
    BOOL readResult = CARD_ReadFlash(0, &buffer, sizeof(buffer));

    if (!readResult) {
        SaveData_CardSave_Error(lockID, SAVE_ERROR_DISABLE_READ);
    }

    sSaveComplete = FALSE;
    CARD_WriteAndVerifyFlashAsync(address, data, size, CB_SaveComplete, NULL);

    return lockID;
}

static BOOL SaveData_CardSave_Main(s32 lockID, BOOL lockFlag, BOOL *result)
{
    if (sSaveComplete == TRUE) {
        if (!lockFlag) {
            return TRUE;
        }

        CARD_UnlockBackup(lockID);
        OS_ReleaseLockID(lockID);

        switch (CARD_GetResultCode()) {
        case CARD_RESULT_SUCCESS:
            *result = TRUE;
            break;
        default:
            GF_ASSERT(FALSE);
        case CARD_RESULT_TIMEOUT:
            *result = FALSE;
            SaveData_CardSave_Error(lockID, SAVE_ERROR_DISABLE_WRITE);
        case CARD_RESULT_NO_RESPONSE:
            *result = FALSE;
            SaveData_CardSave_Error(lockID, SAVE_ERROR_DISABLE_READ);
            break;
        }

        return TRUE;
    }

    return FALSE;
}

static void SaveData_CardSave_Error(s32 lockID, int errorID)
{
    CARD_UnlockBackup(lockID);
    OS_ReleaseLockID(lockID);

    Heap_Free(sSaveDataPtr);
    sub_0209AA74(HEAP_ID_SAVE, errorID);
}

BOOL SaveData_Checksum(int saveTableID)
{
    SaveData *saveData = SaveData_Ptr();
    void *table = SaveData_SaveTable(saveData, saveTableID);
    int size = SaveTableEntry_BodySize(saveTableID) - 4;

    u16 checkResult = CalcCRC16Checksum(table, size);

    int halfSize = size / 2;
    u16 *halfTable = table;

    if (halfTable[halfSize] == checkResult) {
        return TRUE;
    }

    u32 address = (u32)&halfTable[halfSize];
    GF_ASSERT(FALSE);

    return FALSE;
}

void SaveData_SetChecksum(int saveTableID)
{
    SaveData *saveData = SaveData_Ptr();
    void *table = SaveData_SaveTable(saveData, saveTableID);

    int size = SaveTableEntry_BodySize(saveTableID) - 4;
    int halfSize = size / 2;
    u16 *halfTable = table;

    u16 checksum = CalcCRC16Checksum(table, size);

    halfTable[halfSize] = checksum;

    u32 address = (u32)&halfTable[halfSize];
}
