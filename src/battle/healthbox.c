#include "battle/healthbox.h"
#include "battle/healthbox_gen5_art.h"
#include "battle/battle_gen5_layout.h"
#include "battle/battle_hud.h"
#include "battle/mega_evolution.h"
#include "port/sim_battle3d.h"

#include <nitro.h>
#include <stdlib.h>
#include <string.h>

#include "constants/battle.h"
#include "constants/graphics.h"
#include "constants/heap.h"
#include "constants/pokemon.h"
#include "constants/string.h"

#include "battle/battle_system.h"

#include "alpha_pokemon.h"
#include "assert.h"
#include "bg_window.h"
#include "font_special_chars.h"
#include "heap.h"
#include "math_util.h"
#include "message.h"
#include "narc.h"
#include "palette.h"
#include "pokemon.h"
#include "sprite.h"
#include "sprite_resource.h"
#include "sprite_system.h"
#include "string_gf.h"
#include "string_template.h"
#include "sys_task.h"
#include "sys_task_manager.h"
#include "text.h"
#include "unk_0208C098.h"

#include "res/graphics/battle/sprites.naix"
#include "res/text/bank/battle_strings.h"

#define HEALTHBOX_SCROLL_SPEED      24
#define HEALTHBOX_SCROLL_OUT_OFFSET 160

#define HEALTHBOX_X_OFFSET_SOLO_PLAYER   192
#define HEALTHBOX_Y_OFFSET_SOLO_PLAYER   116
#define HEALTHBOX_X_OFFSET_SOLO_ENEMY    58
#define HEALTHBOX_Y_OFFSET_SOLO_ENEMY    36
#define HEALTHBOX_X_OFFSET_PLAYER_SLOT_1 HEALTHBOX_X_OFFSET_SOLO_PLAYER
#define HEALTHBOX_Y_OFFSET_PLAYER_SLOT_1 HEALTHBOX_Y_OFFSET_SOLO_PLAYER - 13
#define HEALTHBOX_X_OFFSET_PLAYER_SLOT_2 HEALTHBOX_X_OFFSET_SOLO_PLAYER + 6
#define HEALTHBOX_Y_OFFSET_PLAYER_SLOT_2 HEALTHBOX_Y_OFFSET_SOLO_PLAYER + 16
#define HEALTHBOX_X_OFFSET_ENEMY_SLOT_1  HEALTHBOX_X_OFFSET_SOLO_ENEMY + 6
#define HEALTHBOX_Y_OFFSET_ENEMY_SLOT_1  HEALTHBOX_Y_OFFSET_SOLO_ENEMY - 20
#define HEALTHBOX_X_OFFSET_ENEMY_SLOT_2  HEALTHBOX_X_OFFSET_SOLO_ENEMY
#define HEALTHBOX_Y_OFFSET_ENEMY_SLOT_2  HEALTHBOX_Y_OFFSET_SOLO_ENEMY + 9

#define HEALTHBOX_WINDOW_BLOCK_SIZE 32

#define HEALTHBOX_NAME_BLOCK_COUNT_X    8
#define HEALTHBOX_NAME_BLOCK_COUNT_Y    2
#define HEALTHBOX_NAME_WINDOW_OFFSET    0
#define HEALTHBOX_NAME_BYTE_SIZE        (HEALTHBOX_NAME_BLOCK_COUNT_X * HEALTHBOX_NAME_BLOCK_COUNT_Y * HEALTHBOX_WINDOW_BLOCK_SIZE)
#define HEALTHBOX_NAME_BACKGROUND_COLOR 0xF
#define HEALTHBOX_NAME_TEXT_COLOR       TEXT_COLOR(14, 2, HEALTHBOX_NAME_BACKGROUND_COLOR)

#define HEALTHBOX_HP_CELL_COUNT  6
#define HEALTHBOX_EXP_CELL_COUNT 12

#ifdef SDK_PORT
#define VRAM_TRANSFER_DST(vram, transferTable, index_0, index_1, imgProxy) ( \
    (void *)((u64)vram + transferTable[index_0][index_1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]))
#else
#define VRAM_TRANSFER_DST(vram, transferTable, index_0, index_1, imgProxy) ( \
    (void *)((u32)vram + transferTable[index_0][index_1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]))
#endif

#define S32_MIN -2147483648

typedef struct VRAMTransfer {
    u16 pos;
    u16 size;
} VRAMTransfer;

typedef struct HealthboxLevelUpFlashState {
    HealthBox *healthbox;
    u8 *done;
    u8 state;
    u8 paletteOffset;
    s8 blendIntensity;
} HealthboxLevelUpFlashState;

enum HealthBoxPart {
    HEALTHBOX_PART_HP_H = 0,
    HEALTHBOX_PART_HP_P,
    HEALTHBOX_PART_HP_GREEN_FILL_0,
    HEALTHBOX_PART_HP_GREEN_FILL_1,
    HEALTHBOX_PART_HP_GREEN_FILL_2,
    HEALTHBOX_PART_HP_GREEN_FILL_3,
    HEALTHBOX_PART_HP_GREEN_FILL_4,
    HEALTHBOX_PART_HP_GREEN_FILL_5,
    HEALTHBOX_PART_HP_GREEN_FILL_6,
    HEALTHBOX_PART_HP_GREEN_FILL_7,
    HEALTHBOX_PART_HP_GREEN_FILL_8,
    HEALTHBOX_PART_HP_YELLOW_FILL_0,
    HEALTHBOX_PART_HP_YELLOW_FILL_1,
    HEALTHBOX_PART_HP_YELLOW_FILL_2,
    HEALTHBOX_PART_HP_YELLOW_FILL_3,
    HEALTHBOX_PART_HP_YELLOW_FILL_4,
    HEALTHBOX_PART_HP_YELLOW_FILL_5,
    HEALTHBOX_PART_HP_YELLOW_FILL_6,
    HEALTHBOX_PART_HP_YELLOW_FILL_7,
    HEALTHBOX_PART_HP_YELLOW_FILL_8,
    HEALTHBOX_PART_HP_RED_FILL_0,
    HEALTHBOX_PART_HP_RED_FILL_1,
    HEALTHBOX_PART_HP_RED_FILL_2,
    HEALTHBOX_PART_HP_RED_FILL_3,
    HEALTHBOX_PART_HP_RED_FILL_4,
    HEALTHBOX_PART_HP_RED_FILL_5,
    HEALTHBOX_PART_HP_RED_FILL_6,
    HEALTHBOX_PART_HP_RED_FILL_7,
    HEALTHBOX_PART_HP_RED_FILL_8,
    HEALTHBOX_PART_EXP_FILL_0,
    HEALTHBOX_PART_EXP_FILL_1,
    HEALTHBOX_PART_EXP_FILL_2,
    HEALTHBOX_PART_EXP_FILL_3,
    HEALTHBOX_PART_EXP_FILL_4,
    HEALTHBOX_PART_EXP_FILL_5,
    HEALTHBOX_PART_EXP_FILL_6,
    HEALTHBOX_PART_EXP_FILL_7,
    HEALTHBOX_PART_EXP_FILL_8,
    HEALTHBOX_PART_STATUS_HEALTHY_0,
    HEALTHBOX_PART_STATUS_HEALTHY_1,
    HEALTHBOX_PART_STATUS_HEALTHY_2,
    HEALTHBOX_PART_STATUS_PARALYSIS_0,
    HEALTHBOX_PART_STATUS_PARALYSIS_1,
    HEALTHBOX_PART_STATUS_PARALYSIS_2,
    HEALTHBOX_PART_STATUS_FREEZE_0,
    HEALTHBOX_PART_STATUS_FREEZE_1,
    HEALTHBOX_PART_STATUS_FREEZE_2,
    HEALTHBOX_PART_STATUS_SLEEP_0,
    HEALTHBOX_PART_STATUS_SLEEP_1,
    HEALTHBOX_PART_STATUS_SLEEP_2,
    HEALTHBOX_PART_STATUS_POISON_0,
    HEALTHBOX_PART_STATUS_POISON_1,
    HEALTHBOX_PART_STATUS_POISON_2,
    HEALTHBOX_PART_STATUS_BURN_0,
    HEALTHBOX_PART_STATUS_BURN_1,
    HEALTHBOX_PART_STATUS_BURN_2,
    HEALTHBOX_PART_EMPTY_0,
    HEALTHBOX_PART_EMPTY_1,
    HEALTHBOX_PART_EMPTY_2,
    HEALTHBOX_PART_CAUGHT_INDICATOR,
    HEALTHBOX_PART_LEVEL_FEMALE_TOP_0,
    HEALTHBOX_PART_LEVEL_FEMALE_TOP_1,
    HEALTHBOX_PART_LEVEL_MALE_TOP_0,
    HEALTHBOX_PART_LEVEL_MALE_TOP_1,
    HEALTHBOX_PART_LEVEL_GENDERLESS_TOP_0,
    HEALTHBOX_PART_LEVEL_GENDERLESS_TOP_1,
    HEALTHBOX_PART_HP_H_2,
    HEALTHBOX_PART_HP_P_2,
    HEALTHBOX_PART_BAR_END,
    HEALTHBOX_PART_SLASH,
    HEALTHBOX_PART_NUMBERS_LEFT,
    HEALTHBOX_PART_NUMBERS_RIGHT,
    HEALTHBOX_PART_LEVEL_FEMALE_BOTTOM_0,
    HEALTHBOX_PART_LEVEL_FEMALE_BOTTOM_1,
    HEALTHBOX_PART_LEVEL_MALE_BOTTOM_0,
    HEALTHBOX_PART_LEVEL_MALE_BOTTOM_1,
    HEALTHBOX_PART_LEVEL_GENDERLESS_BOTTOM_0,
    HEALTHBOX_PART_LEVEL_GENDERLESS_BOTTOM_1,
};

static s32 HealthBox_DrawGaugeWithStep(HealthBox *healthbox, enum HealthBoxGaugeType gaugeType, s32 step);
static s32 UpdateGauge(s32 max, s32 cur, s32 diff, s32 *temp, u8 size, u16 fillOffset, s32 step);
static u8 FillCells(s32 max, s32 cur, s32 diff, s32 *temp, u8 *cells, u8 cellNum);
static u32 CalcGaugeFill(s32 curVal, s32 diff, s32 maxVal, u8 gaugeSize);
static const u8 *GetHealthBoxPartsTile(enum HealthBoxPart part);
static void DrawGauge(HealthBox *healthbox, u8 gaugeType);
static void HealthBox_DrawBattlerName(HealthBox *healthbox);
static void HealthBox_DrawLevelText(HealthBox *healthbox);
static void HealthBox_DrawLevelNumber(HealthBox *healthbox);
static void HealthBox_DrawCurrentHP(HealthBox *healthbox, u32 hp);
static void HealthBox_DrawMaxHP(HealthBox *healthbox);
static void HealthBox_DrawCaughtIcon(HealthBox *healthbox);
static void HealthBox_DrawStatusIcon(HealthBox *healthbox, enum HealthBoxPart part);
static void HealthBox_DrawBallCount(HealthBox *healthbox, u32 flags);
static void HealthBox_DrawBallsLeftMessage(HealthBox *healthbox, u32 flags);
static void HealthBox_LoadMainPalette(SpriteSystem *spriteSys, SpriteManager *handler, NARC *narc, PaletteData *palette, int type);
static void Healthbox_DeleteArrowSprite(HealthBox *healthbox);
static void Healthbox_UnloadArrowSpriteObjects(HealthBox *healthbox);
static const SpriteTemplate *HealthBox_MainSpriteTemplate(u8 type);
static const SpriteTemplate *HealthBox_ArrowSpriteTemplate(u8 type);
static void Healthbox_Task_Scroll(SysTask *task, void *data);
static void Healthbox_Task_LevelUpFlashAnimation(SysTask *task, void *param1);
#ifdef SDK_BUILD_ARM
static
#endif
void Healthbox_StartBobAnimation(HealthBox *healthbox);
#ifdef SDK_BUILD_ARM
static
#endif
void Healthbox_StopBobAnimation(HealthBox *healthbox);
static void Healthbox_Task_Bob(SysTask *task, void *data);
static void HealthBox_EnableArrow(HealthBox *healthbox, BOOL enable);

ALIGN_4 static const s8 sArrowOffsetX[] = {
    [HEALTHBOX_TYPE_PLAYER_SOLO] = 72,
    [HEALTHBOX_TYPE_ENEMY_SOLO] = 0,
    [HEALTHBOX_TYPE_PLAYER_SLOT_1] = 72,
    [HEALTHBOX_TYPE_ENEMY_SLOT_1] = 0,
    [HEALTHBOX_TYPE_PLAYER_SLOT_2] = 72,
    [HEALTHBOX_TYPE_ENEMY_SLOT_2] = 0,
};

static const VRAMTransfer sBattlerNameVRAMTransfer[][4] = {
    [HEALTHBOX_TYPE_PLAYER_SOLO] = {
        { 19 * HEALTHBOX_WINDOW_BLOCK_SIZE, 5 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 27 * HEALTHBOX_WINDOW_BLOCK_SIZE, 5 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 80 * HEALTHBOX_WINDOW_BLOCK_SIZE, 3 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 88 * HEALTHBOX_WINDOW_BLOCK_SIZE, 3 * HEALTHBOX_WINDOW_BLOCK_SIZE },
    },
    [HEALTHBOX_TYPE_ENEMY_SOLO] = {
        { 17 * HEALTHBOX_WINDOW_BLOCK_SIZE, 7 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 25 * HEALTHBOX_WINDOW_BLOCK_SIZE, 7 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 80 * HEALTHBOX_WINDOW_BLOCK_SIZE, 1 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 88 * HEALTHBOX_WINDOW_BLOCK_SIZE, 1 * HEALTHBOX_WINDOW_BLOCK_SIZE },
    },
    [HEALTHBOX_TYPE_PLAYER_SLOT_1] = {
        { 18 * HEALTHBOX_WINDOW_BLOCK_SIZE, 6 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 26 * HEALTHBOX_WINDOW_BLOCK_SIZE, 6 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 80 * HEALTHBOX_WINDOW_BLOCK_SIZE, 2 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 88 * HEALTHBOX_WINDOW_BLOCK_SIZE, 2 * HEALTHBOX_WINDOW_BLOCK_SIZE },
    },
    [HEALTHBOX_TYPE_ENEMY_SLOT_1] = {
        { 17 * HEALTHBOX_WINDOW_BLOCK_SIZE, 7 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 25 * HEALTHBOX_WINDOW_BLOCK_SIZE, 7 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 80 * HEALTHBOX_WINDOW_BLOCK_SIZE, 1 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 88 * HEALTHBOX_WINDOW_BLOCK_SIZE, 1 * HEALTHBOX_WINDOW_BLOCK_SIZE },
    },
    [HEALTHBOX_TYPE_PLAYER_SLOT_2] = {
        { 18 * HEALTHBOX_WINDOW_BLOCK_SIZE, 6 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 26 * HEALTHBOX_WINDOW_BLOCK_SIZE, 6 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 80 * HEALTHBOX_WINDOW_BLOCK_SIZE, 2 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 88 * HEALTHBOX_WINDOW_BLOCK_SIZE, 2 * HEALTHBOX_WINDOW_BLOCK_SIZE },
    },
    [HEALTHBOX_TYPE_ENEMY_SLOT_2] = {
        { 17 * HEALTHBOX_WINDOW_BLOCK_SIZE, 7 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 25 * HEALTHBOX_WINDOW_BLOCK_SIZE, 7 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 80 * HEALTHBOX_WINDOW_BLOCK_SIZE, 1 * HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 88 * HEALTHBOX_WINDOW_BLOCK_SIZE, 1 * HEALTHBOX_WINDOW_BLOCK_SIZE },
    },
};

static const VRAMTransfer sLevelIconVRAMTransfer[][2] = {
    {
        { 0xA60, 0x40 },
        { 0xB60, 0x40 },
    },
    {
        { 0xA20, 0x40 },
        { 0xB20, 0x40 },
    },
    {
        { 0xA40, 0x40 },
        { 0xB40, 0x40 },
    },
    {
        { 0xA20, 0x40 },
        { 0xB20, 0x40 },
    },
    {
        { 0xA40, 0x40 },
        { 0xB40, 0x40 },
    },
    {
        { 0xA20, 0x40 },
        { 0xB20, 0x40 },
    },
};

static const VRAMTransfer sLevelNumberVRAMTransfer[][2] = {
    {
        { 0xAA0, 0x60 },
        { 0xBA0, 0x60 },
    },
    {
        { 0xA60, 0x60 },
        { 0xB60, 0x60 },
    },
    {
        { 0xA80, 0x60 },
        { 0xB80, 0x60 },
    },
    {
        { 0xA60, 0x60 },
        { 0xB60, 0x60 },
    },
    {
        { 0xA80, 0x60 },
        { 0xB80, 0x60 },
    },
    {
        { 0xA60, 0x60 },
        { 0xB60, 0x60 },
    },
};

static const VRAMTransfer sCurrentHPNumberVRAMTransfer[][2] = {
    {
        { 0x0, 0x0 },
        { 0xD00, 0x60 },
    },
    {
        { 0x620, 0x60 },
        { 0x0, 0x0 },
    },
    {
        { 0x0, 0x0 },
        { 0xC00, 0x60 },
    },
    {
        { 0x620, 0x60 },
        { 0x0, 0x0 },
    },
    {
        { 0x0, 0x0 },
        { 0xC00, 0x60 },
    },
    {
        { 0x620, 0x60 },
        { 0x0, 0x0 },
    },
};

static const VRAMTransfer sMaxHPNumberVRAMTransfer[] = {
    { 0xD80, 0x60 },
    { 0x6A0, 0x60 },
    { 0xC80, 0x60 },
    { 0x6A0, 0x60 },
    { 0xC80, 0x60 },
    { 0x6A0, 0x60 },
};

static const VRAMTransfer sHPGaugeVRAMTransfer[][2] = {
    {
        { 0x4E0, 0x0 },
        { 0xC20, 0xC0 },
    },
    {
        { 0x4E0, HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 0xC00, 0xA0 },
    },
    {
        { 0x4E0, 0x0 },
        { 0xC00, 0xC0 },
    },
    {
        { 0x4E0, HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 0xC00, 0xA0 },
    },
    {
        { 0x4E0, 0x0 },
        { 0xC00, 0xC0 },
    },
    {
        { 0x4E0, HEALTHBOX_WINDOW_BLOCK_SIZE },
        { 0xC00, 0xA0 },
    },
};

static const VRAMTransfer sCaughtIconVRAMTransfer[] = {
    { 0x460, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x420, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x440, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x420, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x440, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x420, HEALTHBOX_WINDOW_BLOCK_SIZE },
};

static const VRAMTransfer sStatusIconVRAMTransfer[] = {
    { 0x480, 0x60 },
    { 0x440, 0x60 },
    { 0x460, 0x60 },
    { 0x440, 0x60 },
    { 0x460, 0x60 },
    { 0x440, 0x60 },
};

static const VRAMTransfer sBallCountVRAMTransfer[4] = {
    { 0x240, 0xC0 },
    { 0x340, 0xC0 },
    { 0xA00, 0xE0 },
    { 0xB00, 0xE0 },
};

static const VRAMTransfer sBallsLeftVRAMTransfer[4] = {
    { 0x440, 0xC0 },
    { 0x540, 0xC0 },
    { 0xC00, 0xE0 },
    { 0xD00, 0xE0 },
};

static const VRAMTransfer sHPDisplayLeftVRAMTransfer[] = {
    { 0x0, 0x0 },
    { 0x0, 0x0 },
    { 0x4C0, 0x40 },
    { 0x0, 0x0 },
    { 0x4C0, 0x40 },
    { 0x0, 0x0 },
};

static const VRAMTransfer sHPDisplayRightVRAMTransfer[] = {
    { 0x0, 0x0 },
    { 0x0, 0x0 },
    { 0xCC0, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x0, 0x0 },
    { 0xCC0, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x0, 0x0 },
};

static const VRAMTransfer sHPDisplaySlashVRAMTransfer[] = {
    { 0x0, 0x0 },
    { 0x0, 0x0 },
    { 0xC60, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x0, 0x0 },
    { 0xC60, HEALTHBOX_WINDOW_BLOCK_SIZE },
    { 0x0, 0x0 },
};

#define HEALTHBOX_MAIN_PALETTE_RESID    20006
#define HEALTHBOX_EFFECTS_PALETTE_RESID 20007
#define HEALTHBOX_SAFARI_PALETTE_RESID  20008

static const SpriteTemplate sHealthBoxTemplate_SoloPlayer = {
    .x = HEALTHBOX_X_OFFSET_SOLO_PLAYER,
    .y = HEALTHBOX_Y_OFFSET_SOLO_PLAYER,
    .z = 0,
    .animIdx = 0,
    .priority = 23,
    .plttIdx = 0,
    .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    .resources = {
        healthbox_player_singles_NCGR_lz,
        HEALTHBOX_MAIN_PALETTE_RESID,
        healthbox_tall_cell_NCER_lz,
        misc_single_frame_anim_NANR_lz_6,
        SPRITE_RESOURCE_NONE,
        SPRITE_RESOURCE_NONE,
    },
    .bgPriority = 0,
    .vramTransfer = FALSE,
};

static const SpriteTemplate sHealthBoxTemplate_SoloEnemy = {
    .x = HEALTHBOX_X_OFFSET_SOLO_ENEMY,
    .y = HEALTHBOX_Y_OFFSET_SOLO_ENEMY,
    .z = 0,
    .animIdx = 0,
    .priority = 24,
    .plttIdx = 0,
    .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    .resources = {
        healthbox_enemy_NCGR_lz,
        HEALTHBOX_MAIN_PALETTE_RESID,
        healthbox_short_cell_NCER_lz,
        misc_single_frame_anim_NANR_lz_5,
        SPRITE_RESOURCE_NONE,
        SPRITE_RESOURCE_NONE,
    },
    .bgPriority = 0,
    .vramTransfer = FALSE,
};

static const SpriteTemplate sHealthBoxTemplate_PlayerSlot1 = {
    .x = HEALTHBOX_X_OFFSET_PLAYER_SLOT_1,
    .y = HEALTHBOX_Y_OFFSET_PLAYER_SLOT_1,
    .z = 0,
    .animIdx = 0,
    .priority = 28,
    .plttIdx = 0,
    .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    .resources = {
        healthbox_player_doubles_NCGR_lz,
        HEALTHBOX_MAIN_PALETTE_RESID,
        healthbox_short_cell_NCER_lz_3,
        misc_single_frame_anim_NANR_lz_9,
        SPRITE_RESOURCE_NONE,
        SPRITE_RESOURCE_NONE,
    },
    .bgPriority = 0,
    .vramTransfer = FALSE,
};

static const SpriteTemplate sHealthBoxTemplate_EnemySlot1 = {
    .x = HEALTHBOX_X_OFFSET_ENEMY_SLOT_1,
    .y = HEALTHBOX_Y_OFFSET_ENEMY_SLOT_1,
    .z = 0,
    .animIdx = 0,
    .priority = 25,
    .plttIdx = 0,
    .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    .resources = {
        healthbox_enemy_NCGR_lz_1,
        HEALTHBOX_MAIN_PALETTE_RESID,
        healthbox_short_cell_NCER_lz_1,
        misc_single_frame_anim_NANR_lz_7,
        SPRITE_RESOURCE_NONE,
        SPRITE_RESOURCE_NONE,
    },
    .bgPriority = 0,
    .vramTransfer = FALSE,
};

static const SpriteTemplate sHealthBoxTemplate_PlayerSlot2 = {
    .x = HEALTHBOX_X_OFFSET_PLAYER_SLOT_2,
    .y = HEALTHBOX_Y_OFFSET_PLAYER_SLOT_2,
    .z = 0,
    .animIdx = 0,
    .priority = 26,
    .plttIdx = 0,
    .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    .resources = {
        healthbox_player_doubles_NCGR_lz_1,
        HEALTHBOX_MAIN_PALETTE_RESID,
        healthbox_short_cell_NCER_lz_4,
        misc_single_frame_anim_NANR_lz_10,
        SPRITE_RESOURCE_NONE,
        SPRITE_RESOURCE_NONE,
    },
    .bgPriority = 0,
    .vramTransfer = FALSE,
};

static const SpriteTemplate sHealthBoxTemplate_EnemySlot2 = {
    .x = HEALTHBOX_X_OFFSET_ENEMY_SLOT_2,
    .y = HEALTHBOX_Y_OFFSET_ENEMY_SLOT_2,
    .z = 0,
    .animIdx = 0,
    .priority = 27,
    .plttIdx = 0,
    .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    .resources = {
        healthbox_enemy_NCGR_lz_2,
        HEALTHBOX_MAIN_PALETTE_RESID,
        healthbox_short_cell_NCER_lz_2,
        misc_single_frame_anim_NANR_lz_8,
        SPRITE_RESOURCE_NONE,
        SPRITE_RESOURCE_NONE,
    },
    .bgPriority = 0,
    .vramTransfer = FALSE,
};

static const SpriteTemplate sHealthBoxTemplate_Arrow = {
    .x = 0,
    .y = 0,
    .z = 0,
    .animIdx = 0,
    .priority = 17,
    .plttIdx = 0,
    .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    .resources = {
        healthbox_arrows_wide_NCGR_lz,
        HEALTHBOX_MAIN_PALETTE_RESID,
        healthbox_arrows_wide_cell_NCER_lz,
        healthbox_arrows_wide_anim_NANR_lz,
        SPRITE_RESOURCE_NONE,
        SPRITE_RESOURCE_NONE,
    },
    .bgPriority = 0,
    .vramTransfer = FALSE
};

static const SpriteTemplate sHealthBoxTemplate_NoPlayerMon = {
    .x = HEALTHBOX_X_OFFSET_SOLO_PLAYER,
    .y = HEALTHBOX_Y_OFFSET_SOLO_PLAYER,
    .z = 0,
    .animIdx = 0,
    .priority = 23,
    .plttIdx = 0,
    .vramType = NNS_G2D_VRAM_TYPE_2DMAIN,
    .resources = {
        healthbox_safari_NCGR_lz,
        HEALTHBOX_SAFARI_PALETTE_RESID,
        healthbox_safari_cell_NCER_lz,
        misc_single_frame_anim_NANR_lz_15,
        SPRITE_RESOURCE_NONE,
        SPRITE_RESOURCE_NONE,
    },
    .bgPriority = 0,
    .vramTransfer = FALSE,
};

#include "res/graphics/battle/healthbox/healthbox_parts.4bpp.h"

void HealthBox_LoadResources(SpriteSystem *spriteSys, SpriteManager *spriteMan, NARC *narc, PaletteData *palette, enum HealthBoxType healthboxType)
{
    const SpriteTemplate *template = HealthBox_MainSpriteTemplate(healthboxType);

    SpriteSystem_LoadCharResObjFromOpenNarc(spriteSys, spriteMan, narc, template->resources[SPRITE_RESOURCE_CHAR], TRUE, NNS_G2D_VRAM_TYPE_2DMAIN, template->resources[SPRITE_RESOURCE_CHAR]);
    SpriteSystem_LoadPaletteBufferFromOpenNarc(palette, PLTTBUF_MAIN_OBJ, spriteSys, spriteMan, narc, healthbox_primary_NCLR, FALSE, 1, NNS_G2D_VRAM_TYPE_2DMAIN, HEALTHBOX_MAIN_PALETTE_RESID);
    SpriteSystem_LoadCellResObjFromOpenNarc(spriteSys, spriteMan, narc, template->resources[SPRITE_RESOURCE_CELL], TRUE, template->resources[SPRITE_RESOURCE_CELL]);
    SpriteSystem_LoadAnimResObjFromOpenNarc(spriteSys, spriteMan, narc, template->resources[SPRITE_RESOURCE_ANIM], TRUE, template->resources[SPRITE_RESOURCE_ANIM]);
    SpriteSystem_LoadPaletteBufferFromOpenNarc(palette, PLTTBUF_MAIN_OBJ, spriteSys, spriteMan, narc, healthbox_primary_NCLR, FALSE, 1, NNS_G2D_VRAM_TYPE_2DMAIN, HEALTHBOX_EFFECTS_PALETTE_RESID);

    if (healthboxType == HEALTHBOX_TYPE_SAFARI_ZONE || healthboxType == HEALTHBOX_TYPE_PAL_PARK) {
        SpriteSystem_LoadPaletteBufferFromOpenNarc(palette, PLTTBUF_MAIN_OBJ, spriteSys, spriteMan, narc, healthbox_safari_NCLR, 0, 1, NNS_G2D_VRAM_TYPE_2DMAIN, HEALTHBOX_SAFARI_PALETTE_RESID);
    }
}

static void HealthBox_LoadMainPalette(SpriteSystem *spriteSys, SpriteManager *handler, NARC *narc, PaletteData *palette, int type)
{
    const SpriteTemplate *template = HealthBox_ArrowSpriteTemplate(type);

    if (template != NULL) {
        SpriteSystem_LoadCharResObjFromOpenNarc(spriteSys, handler, narc, template->resources[SPRITE_RESOURCE_CHAR], TRUE, NNS_G2D_VRAM_TYPE_2DMAIN, template->resources[SPRITE_RESOURCE_CHAR]);
        SpriteSystem_LoadPaletteBufferFromOpenNarc(palette, PLTTBUF_MAIN_OBJ, spriteSys, handler, narc, healthbox_primary_NCLR, FALSE, 1, NNS_G2D_VRAM_TYPE_2DMAIN, HEALTHBOX_MAIN_PALETTE_RESID);
        SpriteSystem_LoadCellResObjFromOpenNarc(spriteSys, handler, narc, template->resources[SPRITE_RESOURCE_CELL], TRUE, template->resources[SPRITE_RESOURCE_CELL]);
        SpriteSystem_LoadAnimResObjFromOpenNarc(spriteSys, handler, narc, template->resources[SPRITE_RESOURCE_ANIM], TRUE, template->resources[SPRITE_RESOURCE_ANIM]);
    }
}

static void HealthBox_ReplaceNibble(u8 *buf, int len, u8 from, u8 to)
{
    for (int i = 0; i < len; i++) {
        u8 lo = buf[i] & 0xF;
        u8 hi = buf[i] >> 4;
        if (lo == from) lo = to;
        if (hi == from) hi = to;
        buf[i] = (u8)(lo | (hi << 4));
    }
}

static void HealthBox_FillDiamondTiles(u8 *dst, int numTiles)
{
    for (int t = 0; t < numTiles; t++) {
        for (int py = 0; py < 8; py++) {
            for (int px = 0; px < 8; px += 2) {
                u8 c0, c1;
                if (py == 0) {
                    // Preserve crisp black outer top border of the Gen 5 pill (y=32)
                    c0 = c1 = 5;
                } else if (py == 1) {
                    // Preserve metallic silver top highlight bevel (y=33)
                    c0 = c1 = 4;
                } else {
                    c0 = ((px + py) & 1) == 0 ? 15 : 2;
                    c1 = ((px + 1 + py) & 1) == 0 ? 15 : 2;
                }
                dst[t * 32 + py * 4 + (px >> 1)] = (u8)(c0 | (c1 << 4));
            }
        }
    }
}

static void HealthBox_StampGen5TopEdge(u8 *tiles, int numTiles)
{
    for (int t = 0; t < numTiles; t++) {
        for (int b = 0; b < 4; b++) {
            tiles[t * 32 + 0 * 4 + b] = 0x55; // y=32 black outer pill border
            tiles[t * 32 + 1 * 4 + b] = 0x44; // y=33 metallic silver top bevel
        }
    }
}

static void HealthBox_FormatGen5ExpTile(u8 *dst, const u8 *src)
{
    // Restyle stock EXP gauge tile (y=48..55) to sit cleanly inside the Gen 5 dark pill (y=32..53):
    //   row 0 (y=48): dark charcoal separator below HP numbers (index 15)
    //   row 1 (y=49): black top border of EXP track (index 5)
    //   row 2 (y=50): cyan EXP fill (index 12) where filled, dark recessed track (index 3) where empty
    //   row 3 (y=51): black bottom border of EXP track (index 5)
    //   row 4 (y=52): dark bottom inner bevel of pill (index 3)
    //   row 5 (y=53): crisp black bottom outer border of pill (index 5)
    //   rows 6..7 (y=54..55): transparent (index 0)
    for (int b = 0; b < 4; b++) {
        dst[0 * 4 + b] = 0xFF;
        dst[1 * 4 + b] = 0x55;
        u8 s = src[2 * 4 + b];
        u8 lo = (s & 0xF) == 14 ? 3 : (s & 0xF);
        u8 hi = (s >> 4) == 14 ? 3 : (s >> 4);
        dst[2 * 4 + b] = (u8)(lo | (hi << 4));
        dst[3 * 4 + b] = 0x55;
        dst[4 * 4 + b] = 0x33;
        dst[5 * 4 + b] = 0x55;
        dst[6 * 4 + b] = 0x00;
        dst[7 * 4 + b] = 0x00;
    }
}

static void HealthBox_ApplyGen5Skin(HealthBox *healthbox, PaletteData *paletteData)
{
    const u8 *skin = NULL;
    NNSG2dImageProxy *imgProxy;
    NNSG2dImagePaletteProxy *palProxy;
    void *objCharPtr;

    if (!SIM_Battle3D_Gen5Enabled() || healthbox->mainSprite == NULL) {
        return;
    }

    switch (healthbox->type) {
    case HEALTHBOX_TYPE_ENEMY_SOLO:
    case HEALTHBOX_TYPE_ENEMY_SLOT_1:
    case HEALTHBOX_TYPE_ENEMY_SLOT_2:
        skin = sGen5HealthboxEnemyTiles;
        break;
    case HEALTHBOX_TYPE_PLAYER_SOLO:
        skin = sGen5HealthboxPlayerSinglesTiles;
        break;
    case HEALTHBOX_TYPE_PLAYER_SLOT_1:
    case HEALTHBOX_TYPE_PLAYER_SLOT_2:
        skin = sGen5HealthboxPlayerDoublesTiles;
        break;
    default:
        return;
    }

    objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);
    #ifdef SDK_PORT
    MI_CpuCopy16(skin, (void *)((u64)objCharPtr + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), 0x1000);
    #else
    MI_CpuCopy16(skin, (void *)((u32)objCharPtr + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), 0x1000);
    #endif

    if (paletteData != NULL) {
        palProxy = Sprite_GetPaletteProxy(healthbox->mainSprite->sprite);
        if (palProxy != NULL) {
            u32 palByteAddr = NNS_G2dGetImagePaletteLocation(palProxy, NNS_G2D_VRAM_TYPE_2DMAIN);
            PaletteData_LoadBuffer(paletteData, sGen5HealthboxPalette, PLTTBUF_MAIN_OBJ, (u16)(palByteAddr / 2), PALETTE_SIZE_BYTES);
        }
    }
}

static void HealthBox_BaseXY(u8 type, int *outX, int *outY)
{
    const SpriteTemplate *template = HealthBox_MainSpriteTemplate(type);

    if (SIM_Battle3D_Gen5Enabled()) {
        // Layout A (battle_gen5_layout.h): the foe box at the top left (its HP tail meets the
        // left edge), the player box right-aligned to the canvas edge directly above the
        // command grid in the bottom-right corner. Sprite positions are the art's centre: every
        // box is 128 wide; the foe and doubles boxes are 33 tall (centre 16 below the top), the
        // singles player box 42 (centre 21 below the top). The doubles boxes keep Platinum's
        // 6 px stagger.
        const int foeCx = GEN5_LAYOUT_FOE_BOX_X + 64;
        const int foeCy = GEN5_LAYOUT_FOE_BOX_Y + 16;
        const int playerCx = GEN5_LAYOUT_PLAYER_BOX_RIGHT + 1 - 64;
        const int playerCy = GEN5_LAYOUT_PLAYER_BOX_Y + 21;
        // Doubles: the foe pair hangs from the top left, 34 px apart (Platinum's 6 px
        // stagger). The player pair stands side by side in one row on the band, right-aligned:
        // the doubles foes reach down to y ~101 at the home pose (x 192..241) and sit at
        // x 258..303 at the first command pose, so a stacked pair would cover them.
        const int playerBottom = GEN5_LAYOUT_PLAYER_BOX_Y + 42; // first row of the gap above the band

        switch (type) {
        case HEALTHBOX_TYPE_PLAYER_SOLO:
        case HEALTHBOX_TYPE_SAFARI_ZONE:
        case HEALTHBOX_TYPE_PAL_PARK:
            *outX = playerCx;
            *outY = playerCy;
            return;
        case HEALTHBOX_TYPE_ENEMY_SOLO:
            *outX = foeCx;
            *outY = foeCy;
            return;
        case HEALTHBOX_TYPE_PLAYER_SLOT_1:
            *outX = playerCx - 4;
            *outY = playerBottom - 56 + 16;
            return;
        case HEALTHBOX_TYPE_PLAYER_SLOT_2:
            *outX = playerCx;
            *outY = playerBottom - 28 + 16;
            return;
        case HEALTHBOX_TYPE_ENEMY_SLOT_1:
            *outX = foeCx + 6;
            *outY = 4 + 16;
            return;
        case HEALTHBOX_TYPE_ENEMY_SLOT_2:
            *outX = foeCx;
            *outY = 32 + 16;
            return;
        default:
            break;
        }
    }

    if (SIM_Battle3D_IsEnabled()) {
        switch (type) {
        case HEALTHBOX_TYPE_PLAYER_SOLO:
        case HEALTHBOX_TYPE_SAFARI_ZONE:
        case HEALTHBOX_TYPE_PAL_PARK:
            // bdsp-fix: tucked into the corner (was 64,158) so it clears the
            // player's back sprite, which moved right (BdspSpriteOffset).
            *outX = 58;
            *outY = 164;
            return;
        case HEALTHBOX_TYPE_ENEMY_SOLO:
            *outX = 276;
            *outY = 22;
            return;
        case HEALTHBOX_TYPE_PLAYER_SLOT_1:
            *outX = 64;
            *outY = 132;
            return;
        case HEALTHBOX_TYPE_PLAYER_SLOT_2:
            *outX = 70;
            *outY = 160;
            return;
        case HEALTHBOX_TYPE_ENEMY_SLOT_1:
            *outX = 276;
            *outY = 16;
            return;
        case HEALTHBOX_TYPE_ENEMY_SLOT_2:
            *outX = 270;
            *outY = 46;
            return;
        default:
            break;
        }
    }

    if (BattleHud_IsWidePixelMode()) {
        switch (type) {
        case HEALTHBOX_TYPE_PLAYER_SOLO:
        case HEALTHBOX_TYPE_SAFARI_ZONE:
        case HEALTHBOX_TYPE_PAL_PARK:
            *outX = 278;
            *outY = 114;
            return;
        case HEALTHBOX_TYPE_ENEMY_SOLO:
            *outX = 58;
            *outY = 28;
            return;
        case HEALTHBOX_TYPE_PLAYER_SLOT_1:
            *outX = 278;
            *outY = 102;
            return;
        case HEALTHBOX_TYPE_PLAYER_SLOT_2:
            *outX = 284;
            *outY = 131;
            return;
        case HEALTHBOX_TYPE_ENEMY_SLOT_1:
            *outX = 64;
            *outY = 18;
            return;
        case HEALTHBOX_TYPE_ENEMY_SLOT_2:
            *outX = 58;
            *outY = 47;
            return;
        default:
            break;
        }
    }

    *outX = template->x;
    *outY = template->y;
}

ManagedSprite *HealthBox_DrawSprite(SpriteSystem *spriteSys, SpriteManager *handler, int type)
{
    const SpriteTemplate *template = HealthBox_MainSpriteTemplate(type);
    ManagedSprite *managedSprite = SpriteSystem_NewSprite(spriteSys, handler, template);
    int baseX, baseY;

    HealthBox_BaseXY((u8)type, &baseX, &baseY);
    Sprite_SetPositionXY(managedSprite->sprite, baseX, baseY);
    if (SIM_Battle3D_Gen5Enabled()) {
        ManagedSprite_SetExplicitOamMode(managedSprite, GX_OAM_MODE_XLU);
    }
    Sprite_TickFrame(managedSprite->sprite);
    return managedSprite;
}

void HealthBox_DrawInfo(HealthBox *healthbox, u32 hp, u32 flags)
{
    BOOL caughtSpecies = FALSE;

    GF_ASSERT(healthbox->mainSprite != NULL);

    u32 flagsCopy = flags;

    if (healthbox->type == HEALTHBOX_TYPE_SAFARI_ZONE) {
        flags &= HEALTHBOX_INFO_ALL_SAFARI;
    } else if (healthbox->type == HEALTHBOX_TYPE_PAL_PARK) {
        flags &= HEALTHBOX_INFO_ALL_PARK;
    } else {
        flags &= ~(HEALTHBOX_INFO_ALL_SAFARI | HEALTHBOX_INFO_ALL_PARK);
    }

    switch (healthbox->type) {
    case HEALTHBOX_TYPE_ENEMY_SOLO:
    case HEALTHBOX_TYPE_ENEMY_SLOT_1:
    case HEALTHBOX_TYPE_ENEMY_SLOT_2:
        // Never display current HP, max HP, or the EXP bar on an enemy healthbox
        flags &= ~HEALTHBOX_INFO_NOT_ON_ENEMY;
        caughtSpecies = TRUE;
        break;

    case HEALTHBOX_TYPE_PLAYER_SLOT_1:
    case HEALTHBOX_TYPE_PLAYER_SLOT_2:
        // Never display the EXP bar in doubles
        flags &= ~(HEALTHBOX_INFO_EXP_GAUGE | HEALTHBOX_INFO_CAUGHT_SPECIES);

        // Allow toggling between showing the HP bar and raw current/max numbers
        if (healthbox->numberMode == FALSE) {
            flags &= ~(HEALTHBOX_INFO_CURRENT_HP | HEALTHBOX_INFO_MAX_HP);
        } else {
            flags &= ~HEALTHBOX_INFO_HP_GAUGE;
        }
        break;

    case HEALTHBOX_TYPE_PLAYER_SOLO:
        // Never show the pokeball icon on a player's healthbox for a captured species
        flags &= ~HEALTHBOX_INFO_CAUGHT_SPECIES;
        break;

    case HEALTHBOX_TYPE_SAFARI_ZONE:
    case HEALTHBOX_TYPE_PAL_PARK:
        break;
    }

    if (BattleSystem_GetBattleType(healthbox->battleSys) & BATTLE_TYPE_TRAINER) {
        // Never show the pokeball icon on an enemy trainer's healthbox
        flags &= ~HEALTHBOX_INFO_CAUGHT_SPECIES;
    }

    if (flags & HEALTHBOX_INFO_HP_GAUGE) {
        HealthBox_CalcHP(healthbox, 0);
        HealthBox_DrawGaugeWithStep(healthbox, HEALTHBOX_GAUGE_HP, 0);
    }

    if (flags & HEALTHBOX_INFO_CURRENT_HP) {
        HealthBox_DrawCurrentHP(healthbox, hp);
    }

    if (flags & HEALTHBOX_INFO_MAX_HP) {
        HealthBox_DrawMaxHP(healthbox);
    }

    if ((flags & HEALTHBOX_INFO_LEVEL_TEXT) || (flags & HEALTHBOX_INFO_GENDER)) {
        HealthBox_DrawLevelText(healthbox);
    }

    if (flags & HEALTHBOX_INFO_LEVEL) {
        HealthBox_DrawLevelNumber(healthbox);
    }

    if (flags & HEALTHBOX_INFO_NAME) {
        HealthBox_DrawBattlerName(healthbox);
    }

    if (flags & HEALTHBOX_INFO_EXP_GAUGE) {
        HealthBox_CalcExp(healthbox, 0);
        HealthBox_DrawGaugeWithStep(healthbox, HEALTHBOX_GAUGE_EXP, 0);
    }

    if (flags & HEALTHBOX_INFO_CAUGHT_SPECIES) {
        HealthBox_DrawCaughtIcon(healthbox);
    }

    if (flags & HEALTHBOX_INFO_STATUS) {
        switch (healthbox->status) {
        default:
        case BATTLE_ANIMATION_NONE:
            HealthBox_DrawStatusIcon(healthbox, HEALTHBOX_PART_STATUS_HEALTHY_0);
            break;
        case BATTLE_ANIMATION_ASLEEP:
            HealthBox_DrawStatusIcon(healthbox, HEALTHBOX_PART_STATUS_SLEEP_0);
            break;
        case BATTLE_ANIMATION_POISONED:
            HealthBox_DrawStatusIcon(healthbox, HEALTHBOX_PART_STATUS_POISON_0);
            break;
        case BATTLE_ANIMATION_BURNED:
            HealthBox_DrawStatusIcon(healthbox, HEALTHBOX_PART_STATUS_BURN_0);
            break;
        case BATTLE_ANIMATION_FROZEN:
            HealthBox_DrawStatusIcon(healthbox, HEALTHBOX_PART_STATUS_FREEZE_0);
            break;
        case BATTLE_ANIMATION_PARALYZED:
            HealthBox_DrawStatusIcon(healthbox, HEALTHBOX_PART_STATUS_PARALYSIS_0);
            break;
        }
    }

    if (flags & (HEALTHBOX_INFO_COUNT_SAFARI_BALLS | HEALTHBOX_INFO_COUNT_PARK_BALLS)) {
        HealthBox_DrawBallCount(healthbox, flags);
    }

    if (flags & (HEALTHBOX_INFO_REMAINING_SAFARI_BALLS | HEALTHBOX_INFO_REMAINING_PARK_BALLS)) {
        HealthBox_DrawBallsLeftMessage(healthbox, flags);
    }
}

void Healthbox_DeleteMainSprite(HealthBox *healthbox)
{
    if (healthbox->bobbingAnimTask != NULL) {
        SysTask_Done(healthbox->bobbingAnimTask);
        healthbox->bobbingAnimTask = NULL;
    }

    if (healthbox->mainSprite == NULL) {
        return;
    }

    Sprite_DeleteAndFreeResources(healthbox->mainSprite);
    healthbox->mainSprite = NULL;
}

static void Healthbox_DeleteArrowSprite(HealthBox *healthbox)
{
    if (healthbox->arrowSprite == NULL) {
        return;
    }

    Sprite_DeleteAndFreeResources(healthbox->arrowSprite);
    healthbox->arrowSprite = NULL;
}

void Healthbox_UnloadMainSpriteObjects(HealthBox *healthbox)
{
    SpriteSystem *spriteSystem;
    SpriteManager *spriteManager;
    const SpriteTemplate *spriteTemplate = HealthBox_MainSpriteTemplate(healthbox->type);
    spriteSystem = BattleSystem_GetSpriteSystem(healthbox->battleSys);
    spriteManager = BattleSystem_GetSpriteManager(healthbox->battleSys);

    SpriteManager_UnloadCharObjById(spriteManager, spriteTemplate->resources[0]);
    SpriteManager_UnloadCellObjById(spriteManager, spriteTemplate->resources[2]);
    SpriteManager_UnloadAnimObjById(spriteManager, spriteTemplate->resources[3]);
}

static void Healthbox_UnloadArrowSpriteObjects(HealthBox *healthbox)
{
    SpriteSystem *spriteSystem;
    SpriteManager *spriteManager;
    const SpriteTemplate *spriteTemplate = HealthBox_ArrowSpriteTemplate(healthbox->type);

    if (spriteTemplate == NULL) {
        return;
    }

    spriteSystem = BattleSystem_GetSpriteSystem(healthbox->battleSys);
    spriteManager = BattleSystem_GetSpriteManager(healthbox->battleSys);

    SpriteManager_UnloadCharObjById(spriteManager, spriteTemplate->resources[0]);
    SpriteManager_UnloadCellObjById(spriteManager, spriteTemplate->resources[2]);
    SpriteManager_UnloadAnimObjById(spriteManager, spriteTemplate->resources[3]);
}

void Healthbox_CreateMainSprite(HealthBox *healthbox)
{
    NARC *narc = NARC_ctor(NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ, HEAP_ID_BATTLE);
    SpriteSystem *spriteSystem = BattleSystem_GetSpriteSystem(healthbox->battleSys);
    SpriteManager *spriteManager = BattleSystem_GetSpriteManager(healthbox->battleSys);
    PaletteData *paletteData = BattleSystem_GetPaletteData(healthbox->battleSys);
    const SpriteTemplate *spriteTemplate = HealthBox_MainSpriteTemplate(healthbox->type);

    HealthBox_LoadResources(spriteSystem, spriteManager, narc, paletteData, healthbox->type);
    healthbox->mainSprite = HealthBox_DrawSprite(spriteSystem, spriteManager, healthbox->type);
    HealthBox_ApplyGen5Skin(healthbox, paletteData);

    HealthBox_LoadMainPalette(spriteSystem, spriteManager, narc, paletteData, healthbox->type);
    if (SIM_Battle3D_Gen5Enabled()) {
        HealthBox_ApplyGen5Skin(healthbox, paletteData);
    }

    if (healthbox->arrowSprite != NULL) {
        int baseX, baseY;
        HealthBox_BaseXY(healthbox->type, &baseX, &baseY);
        Sprite_SetPositionXY(healthbox->arrowSprite->sprite, baseX - sArrowOffsetX[healthbox->type], baseY + 0);
    }

    NARC_dtor(narc);
}

void Healthbox_DestroySprites(HealthBox *healthbox)
{
    Healthbox_DeleteMainSprite(healthbox);
    Healthbox_UnloadMainSpriteObjects(healthbox);
    Healthbox_DeleteArrowSprite(healthbox);
    Healthbox_UnloadArrowSpriteObjects(healthbox);
}

void Healthbox_ToggleHPDisplayMode(HealthBox *healthbox)
{
    const u8 *tileNum;
    NNSG2dImageProxy *imgProxy;
    void *objCharPtr;

    switch (healthbox->type) {
    case HEALTHBOX_TYPE_PLAYER_SLOT_1:
    case HEALTHBOX_TYPE_PLAYER_SLOT_2:
        break;
    default:
        return;
    }

    healthbox->numberMode ^= 1;

    objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);

    if (healthbox->numberMode == 1) {
        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_NUMBERS_LEFT);
        #ifdef SDK_PORT
        MI_CpuCopy16(tileNum, (void *)((u64)objCharPtr + sHPDisplayLeftVRAMTransfer[healthbox->type].pos + HEALTHBOX_WINDOW_BLOCK_SIZE + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
        #else
        MI_CpuCopy16(tileNum, (void *)((u32)objCharPtr + sHPDisplayLeftVRAMTransfer[healthbox->type].pos + HEALTHBOX_WINDOW_BLOCK_SIZE + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
        #endif
        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_NUMBERS_RIGHT);
        #ifdef SDK_PORT
        MI_CpuCopy16(tileNum, (void *)((u64)objCharPtr + sHPDisplayRightVRAMTransfer[healthbox->type].pos + HEALTHBOX_WINDOW_BLOCK_SIZE + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
        #else
        MI_CpuCopy16(tileNum, (void *)((u32)objCharPtr + sHPDisplayRightVRAMTransfer[healthbox->type].pos + HEALTHBOX_WINDOW_BLOCK_SIZE + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
        #endif

        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_SLASH);
        #ifdef SDK_PORT
        MI_CpuCopy16(tileNum, (void *)((u64)objCharPtr + sHPDisplaySlashVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sHPDisplaySlashVRAMTransfer[healthbox->type].size);
        #else
        MI_CpuCopy16(tileNum, (void *)((u32)objCharPtr + sHPDisplaySlashVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sHPDisplaySlashVRAMTransfer[healthbox->type].size);
        #endif

        HealthBox_DrawInfo(healthbox, healthbox->curHP, HEALTHBOX_INFO_CURRENT_HP | HEALTHBOX_INFO_MAX_HP);
    } else {
        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_HP_H_2);
        #ifdef SDK_PORT
        MI_CpuCopy16(tileNum, (void *)((u64)objCharPtr + sHPDisplayLeftVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sHPDisplayLeftVRAMTransfer[healthbox->type].size);
        #else
        MI_CpuCopy16(tileNum, (void *)((u32)objCharPtr + sHPDisplayLeftVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sHPDisplayLeftVRAMTransfer[healthbox->type].size);
        #endif

        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_BAR_END);
        #ifdef SDK_PORT
        MI_CpuCopy16(tileNum, (void *)((u64)objCharPtr + sHPDisplayRightVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sHPDisplayRightVRAMTransfer[healthbox->type].size);
        #else
        MI_CpuCopy16(tileNum, (void *)((u32)objCharPtr + sHPDisplayRightVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sHPDisplayRightVRAMTransfer[healthbox->type].size);
        #endif
        
        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_STATUS_HEALTHY_0);
        #ifdef SDK_PORT
        MI_CpuCopy16(tileNum, (void *)((u64)objCharPtr + sHPDisplayRightVRAMTransfer[healthbox->type].pos + HEALTHBOX_WINDOW_BLOCK_SIZE + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
        #else
        MI_CpuCopy16(tileNum, (void *)((u32)objCharPtr + sHPDisplayRightVRAMTransfer[healthbox->type].pos + HEALTHBOX_WINDOW_BLOCK_SIZE + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
        #endif

        HealthBox_DrawInfo(healthbox, healthbox->curHP, HEALTHBOX_INFO_HP_GAUGE);
    }
}

void HealthBox_CalcHP(HealthBox *healthbox, int damage) // CLEANUP: all calls pass in damage from healthbox, pls fix.
{
    healthbox->hpTemp = S32_MIN;

    // bound the damage input to [0, maxHP]
    if (healthbox->curHP + damage < 0) {
        damage -= healthbox->curHP + damage;
    }
    if (healthbox->curHP + damage > healthbox->maxHP) {
        damage -= (healthbox->curHP + damage) - healthbox->maxHP;
    }

    // update cached values
    healthbox->damage = -damage;

    if (healthbox->curHP < 0) {
        healthbox->curHP = 0;
    }

    if (healthbox->curHP > healthbox->maxHP) {
        healthbox->curHP = healthbox->maxHP;
    }
}

// Fast pacing bounds a long HP bar at 36 advancing ticks. The step is a
// ceiling division of the change the gauge already clamped, in whichever
// units that gauge counts in: whole HP once the maximum reaches the bar's 48
// pixels, and 8-bit fractions of a point below that, where the step also
// never drops under the pixel rate the bar has always used. Small changes
// therefore take exactly as long as they did.
s32 HealthBox_FastHPGaugeStep(s32 maxHP, s32 clampedDamage)
{
    s64 change = clampedDamage < 0 ? -(s64)clampedDamage : (s64)clampedDamage;
    s64 step;

    if (maxHP < HEALTHBOX_HP_CELL_COUNT * HEALTHBOX_NAME_BLOCK_COUNT_X) {
        s64 pixelStep = (s64)maxHP * 0x100 / (HEALTHBOX_HP_CELL_COUNT * HEALTHBOX_NAME_BLOCK_COUNT_X);
        step = (change * 0x100 + 35) / 36;
        if (step < pixelStep) {
            step = pixelStep;
        }
    } else {
        step = (change + 35) / 36;
    }
    return step < 1 ? 1 : (s32)step;
}

s32 Healthbox_DrawHPBar(HealthBox *healthbox)
{
    return Healthbox_DrawHPBarWithStep(healthbox, 0);
}

s32 Healthbox_DrawHPBarWithStep(HealthBox *healthbox, s32 step)
{
    s32 result = HealthBox_DrawGaugeWithStep(healthbox, HEALTHBOX_GAUGE_HP, step);

    if (result == -1) {
        healthbox->curHP -= healthbox->damage;
        HealthBox_DrawInfo(healthbox, healthbox->curHP, HEALTHBOX_INFO_CURRENT_HP);
    } else {
        HealthBox_DrawInfo(healthbox, result, HEALTHBOX_INFO_CURRENT_HP);
    }

    return result;
}

void HealthBox_CalcExp(HealthBox *healthbox, int expReward)
{
    healthbox->expTemp = S32_MIN;

    if (healthbox->curExp + expReward < 0) {
        expReward -= healthbox->curExp + expReward;
    }

    if (healthbox->curExp + expReward > healthbox->maxExp) {
        expReward -= (healthbox->curExp + expReward) - healthbox->maxExp;
    }

    healthbox->expReward = -expReward;

    if (healthbox->curExp < 0) {
        healthbox->curExp = 0;
    }

    if (healthbox->curExp > healthbox->maxExp) {
        healthbox->curExp = healthbox->maxExp;
    }
}

s32 Healthbox_DrawExpBar(HealthBox *healthbox)
{
    s32 result = HealthBox_DrawGaugeWithStep(healthbox, HEALTHBOX_GAUGE_EXP, 0);

    if (result == -1) {
        healthbox->curExp -= healthbox->expReward;
    }

    return result;
}

void Healthbox_Activate(HealthBox *healthbox)
{
    if (healthbox->arrowSprite != NULL) {
        Sprite_SetAnimateFlag(healthbox->arrowSprite->sprite, TRUE);
        HealthBox_EnableArrow(healthbox, TRUE);
    }

    if ((BattleSystem_GetBattleType(healthbox->battleSys) & (BATTLE_TYPE_SAFARI | BATTLE_TYPE_PAL_PARK)) == FALSE) {
        Healthbox_StartBobAnimation(healthbox);
    }
}

void Healthbox_Deactivate(HealthBox *healthbox)
{
    if (healthbox->arrowSprite != NULL) {
        Sprite_SetAnimateFlag(healthbox->arrowSprite->sprite, FALSE);
        Sprite_SetAnimFrame(healthbox->arrowSprite->sprite, 0);
        HealthBox_EnableArrow(healthbox, FALSE);
    }

    Healthbox_StopBobAnimation(healthbox);
}

void Healthbox_SetExplicitPriority(HealthBox *healthbox, int priority)
{
    if (healthbox->mainSprite == NULL) {
        return;
    }

    ManagedSprite_SetExplicitPriority(healthbox->mainSprite, priority);

    if (healthbox->arrowSprite != NULL) {
        ManagedSprite_SetExplicitPriority(healthbox->arrowSprite, priority);
    }
}

/**
 * @brief Enable the extended arrow-graphic used by the healthbox for Pokemon battlers.
 *
 * @param battleSys
 * @param enable
 */
static void HealthBox_EnableArrow(HealthBox *battleSys, BOOL enable)
{
    if (battleSys->arrowSprite == NULL) {
        return;
    }

    // Safari battles don't get an arrow.
    if ((BattleSystem_GetBattleType(battleSys->battleSys) & (BATTLE_TYPE_SAFARI | BATTLE_TYPE_PAL_PARK))
        && enable == TRUE) {
        return;
    }

    ManagedSprite_SetDrawFlag(battleSys->arrowSprite, enable);
}

void HealthBox_Enable(HealthBox *healthbox, BOOL enable)
{
    healthbox->hdVisible = enable ? 1 : 0;

    if (healthbox->mainSprite == NULL) {
        return;
    }

    if (BattleHud_IsHdMode() && !SIM_Battle3D_Gen5Enabled()) {
        ManagedSprite_SetDrawFlag(healthbox->mainSprite, FALSE);
        HealthBox_EnableArrow(healthbox, FALSE);
        return;
    }

    ManagedSprite_SetDrawFlag(healthbox->mainSprite, enable);
    HealthBox_EnableArrow(healthbox, enable);
}

BOOL HealthBox_IsVisible(const HealthBox *healthbox)
{
    if (healthbox == NULL) {
        return FALSE;
    }
    if (BattleHud_IsHdMode() && !SIM_Battle3D_Gen5Enabled()) {
        return healthbox->hdVisible ? TRUE : FALSE;
    }
    if (healthbox->mainSprite == NULL) {
        return FALSE;
    }
    return ManagedSprite_GetDrawFlag(healthbox->mainSprite) ? TRUE : FALSE;
}

void HealthBox_OffsetPositionXY(HealthBox *healthbox, int x, int y)
{
    int baseX, baseY;

    GF_ASSERT(healthbox->mainSprite != NULL);
    HealthBox_BaseXY(healthbox->type, &baseX, &baseY);

    Sprite_SetPositionXY(healthbox->mainSprite->sprite, baseX + x, baseY + y);
    if (healthbox->arrowSprite != NULL) {
        Sprite_SetPositionXY(healthbox->arrowSprite->sprite,
            baseX + x - sArrowOffsetX[healthbox->type],
            baseY + y + 0);
    }
}

// How far a box slides in from / out to. Gen 5 layout A: the foe box slides in from the left
// edge; the player box slides in from the canvas's right edge, across the command panel, and
// leaves the canvas completely when it slides out (art left edge at the canvas edge).
static int HealthBox_ScrollOutDistance(u8 type)
{
    if (SIM_Battle3D_Gen5Enabled()) {
        switch (type) {
        case HEALTHBOX_TYPE_PLAYER_SLOT_1: // upper box of the stacked doubles pair (6 px stagger)
            return GEN5_LAYOUT_CANVAS_W - (GEN5_LAYOUT_PLAYER_BOX_RIGHT + 1 - 128 - 6);
        case HEALTHBOX_TYPE_PLAYER_SOLO:
        case HEALTHBOX_TYPE_PLAYER_SLOT_2:
        case HEALTHBOX_TYPE_SAFARI_ZONE:
        case HEALTHBOX_TYPE_PAL_PARK:
            return GEN5_LAYOUT_CANVAS_W - (GEN5_LAYOUT_PLAYER_BOX_RIGHT + 1 - 128);
        default:
            return 128;
        }
    }
    return (SIM_Battle3D_IsEnabled() || BattleHud_IsWidePixelMode()) ? 128 : HEALTHBOX_SCROLL_OUT_OFFSET;
}

void HealthBox_Scroll(HealthBox *healthbox, enum HealthBoxScrollDirection direction)
{
    BOOL bdsp3d = (SIM_Battle3D_IsEnabled() && !SIM_Battle3D_Gen5Enabled()) ? TRUE : FALSE;
    int scrollOut = HealthBox_ScrollOutDistance(healthbox->type);

    GF_ASSERT(healthbox != NULL);
    GF_ASSERT(healthbox->mainSprite != NULL);

    healthbox->doneScrolling = 0;
    healthbox->scrollDirection = direction;

    if (direction == HEALTHBOX_SCROLL_IN) {
        switch (healthbox->type) {
        case HEALTHBOX_TYPE_PLAYER_SOLO:
        case HEALTHBOX_TYPE_PLAYER_SLOT_1:
        case HEALTHBOX_TYPE_PLAYER_SLOT_2:
        case HEALTHBOX_TYPE_SAFARI_ZONE:
        case HEALTHBOX_TYPE_PAL_PARK:
            // Player-side healthbox (left corner in BDSP, right side in classic/wide)
            HealthBox_OffsetPositionXY(healthbox, bdsp3d ? -scrollOut : scrollOut, 0);
            break;

        default:
            // Enemy-side healthbox (right corner in BDSP, left side in classic/wide)
            HealthBox_OffsetPositionXY(healthbox, bdsp3d ? scrollOut : -scrollOut, 0);
            break;
        }
    } else {
        HealthBox_OffsetPositionXY(healthbox, 0, 0);
    }

    SysTask_Start(Healthbox_Task_Scroll, healthbox, 990);
}

/**
 * @brief Scroll the healthbox in or out by the configured scroll-speed value.
 *
 * @param task
 * @param data
 */
static void Healthbox_Task_Scroll(SysTask *task, void *data)
{
    HealthBox *healthbox = data;
    int done = 0;
    int baseX, baseY;
    BOOL bdsp3d = (SIM_Battle3D_IsEnabled() && !SIM_Battle3D_Gen5Enabled()) ? TRUE : FALSE;
    int scrollOut = HealthBox_ScrollOutDistance(healthbox->type);

    HealthBox_BaseXY(healthbox->type, &baseX, &baseY);

    s16 x, y;
    ManagedSprite_GetPositionXY(healthbox->mainSprite, &x, &y);

    // Determine new X and Y based on the type of healthbox
    switch (healthbox->type) {
    case HEALTHBOX_TYPE_PLAYER_SOLO:
    case HEALTHBOX_TYPE_PLAYER_SLOT_1:
    case HEALTHBOX_TYPE_PLAYER_SLOT_2:
    case HEALTHBOX_TYPE_SAFARI_ZONE:
    case HEALTHBOX_TYPE_PAL_PARK:
        // Player-side healthbox
        if (bdsp3d) {
            if (healthbox->scrollDirection == HEALTHBOX_SCROLL_IN) {
                x += HEALTHBOX_SCROLL_SPEED;

                if (x > baseX) {
                    x = baseX;
                    done++;
                }
            } else {
                x -= HEALTHBOX_SCROLL_SPEED;

                if (x < baseX - scrollOut) {
                    x = baseX - scrollOut;
                    done++;
                }
            }
        } else if (healthbox->scrollDirection == HEALTHBOX_SCROLL_IN) {
            x -= HEALTHBOX_SCROLL_SPEED;

            if (x < baseX) {
                x = baseX;
                done++;
            }
        } else {
            x += HEALTHBOX_SCROLL_SPEED;

            if (x > baseX + scrollOut) {
                x = baseX + scrollOut;
                done++;
            }
        }
        break;

    default:
        // Enemy-side healthbox
        if (bdsp3d) {
            if (healthbox->scrollDirection == HEALTHBOX_SCROLL_IN) {
                x -= HEALTHBOX_SCROLL_SPEED;

                if (x < baseX) {
                    x = baseX;
                    done++;
                }
            } else {
                x += HEALTHBOX_SCROLL_SPEED;

                if (x > baseX + scrollOut) {
                    x = baseX + scrollOut;
                    done++;
                }
            }
        } else if (healthbox->scrollDirection == HEALTHBOX_SCROLL_IN) {
            x += HEALTHBOX_SCROLL_SPEED;

            if (x > baseX) {
                x = baseX;
                done++;
            }
        } else {
            x -= HEALTHBOX_SCROLL_SPEED;

            int enemyStopX = SIM_Battle3D_Gen5Enabled() ? (baseX - scrollOut) : (baseX - HEALTHBOX_SCROLL_SPEED);
            if (x < enemyStopX) {
                x = enemyStopX;
                done++;
            }
        }
        break;
    }

    // Update positions of the sprites on the screen
    ManagedSprite_SetPositionXY(healthbox->mainSprite, x, y);
    if (healthbox->arrowSprite != NULL) {
        ManagedSprite_SetPositionXY(healthbox->arrowSprite, x - sArrowOffsetX[healthbox->type], y + 0);
    }

    // If the sprites are now in position, we're done
    if (done > 0) {
        healthbox->doneScrolling = TRUE;
        SysTask_Done(task);
    }
}

#define HEALTHBOX_MEGA_ICON_WIDTH  11
#define HEALTHBOX_MEGA_ICON_HEIGHT 15
#define HEALTHBOX_MEGA_ICON_Y      0
#define HEALTHBOX_MEGA_NAME_X      (HEALTHBOX_MEGA_ICON_WIDTH + 1)

// The Mega Evolution symbol, a rainbow DNA helix with a dark outline, in healthbox palette indices. 0 keeps the name
// background. Drawn after the official symbol, the same shape as the one in the Mega Evolution animation.
static const u8 sHealthboxMegaIcon[HEALTHBOX_MEGA_ICON_HEIGHT][HEALTHBOX_MEGA_ICON_WIDTH] = {
    { 0x0, 0x0, 0x0, 0x0, 0x0, 0x2, 0x2, 0x0, 0x0, 0x0, 0x0 },
    { 0x0, 0x0, 0x0, 0x2, 0x2, 0x8, 0x6, 0x2, 0x0, 0x0, 0x0 },
    { 0x0, 0x0, 0x2, 0x7, 0x8, 0x8, 0x6, 0x2, 0x0, 0x0, 0x0 },
    { 0x0, 0x2, 0x7, 0x8, 0x2, 0x8, 0x6, 0x2, 0x0, 0x0, 0x0 },
    { 0x2, 0x7, 0x7, 0x8, 0x8, 0x6, 0x6, 0x2, 0x0, 0x0, 0x0 },
    { 0x2, 0x7, 0x7, 0x2, 0x2, 0x6, 0xC, 0xC, 0x2, 0x0, 0x0 },
    { 0x2, 0x7, 0x8, 0x8, 0x2, 0x2, 0x2, 0xC, 0xB, 0x2, 0x0 },
    { 0x2, 0x7, 0x8, 0x8, 0x6, 0x6, 0xC, 0xB, 0xB, 0xD, 0x2 },
    { 0x0, 0x2, 0x8, 0x8, 0x2, 0x2, 0xC, 0xB, 0xB, 0xD, 0x2 },
    { 0x0, 0x0, 0x2, 0x6, 0x6, 0xC, 0x2, 0x2, 0x2, 0xD, 0x2 },
    { 0x0, 0x0, 0x0, 0x2, 0x6, 0xC, 0xC, 0xB, 0xD, 0xD, 0x2 },
    { 0x0, 0x0, 0x0, 0x0, 0x2, 0xC, 0x2, 0xB, 0xD, 0x2, 0x0 },
    { 0x0, 0x0, 0x0, 0x0, 0x2, 0xC, 0xB, 0xB, 0xD, 0x2, 0x0 },
    { 0x0, 0x0, 0x0, 0x0, 0x2, 0xC, 0xB, 0x2, 0x2, 0x0, 0x0 },
    { 0x0, 0x0, 0x0, 0x0, 0x0, 0x2, 0x2, 0x0, 0x0, 0x0, 0x0 },
};

#define HEALTHBOX_ALPHA_ICON_WIDTH  11
#define HEALTHBOX_ALPHA_ICON_HEIGHT 13
#define HEALTHBOX_ALPHA_ICON_Y      1
#define HEALTHBOX_ALPHA_NAME_X      (HEALTHBOX_ALPHA_ICON_WIDTH + 1)

// The Alpha emblem of Legends: Arceus / Z-A, a horned crimson head with glowing slanted eyes,
// in healthbox palette indices (sGen5HealthboxPalette): 0x0 keeps the name background, 0x5 is
// the near-black outline, 0x9 the deep crimson face, 0xA the bright crimson of the horns and
// brow, and 0xE the white of the eyes and fang. The eyes step down toward the nose, which is
// what sells the glower at this size.
static const u8 sHealthboxAlphaIcon[HEALTHBOX_ALPHA_ICON_HEIGHT][HEALTHBOX_ALPHA_ICON_WIDTH] = {
    { 0x5, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x5 },
    { 0x5, 0x5, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x5, 0x5 },
    { 0x5, 0xA, 0x5, 0x0, 0x0, 0x0, 0x0, 0x0, 0x5, 0xA, 0x5 },
    { 0x5, 0xA, 0xA, 0x5, 0x0, 0x0, 0x0, 0x5, 0xA, 0xA, 0x5 },
    { 0x0, 0x5, 0xA, 0x9, 0x5, 0x5, 0x5, 0x9, 0xA, 0x5, 0x0 },
    { 0x0, 0x0, 0x5, 0x9, 0x9, 0xA, 0x9, 0x9, 0x5, 0x0, 0x0 },
    { 0x0, 0x5, 0x9, 0x9, 0x9, 0x9, 0x9, 0x9, 0x9, 0x5, 0x0 },
    { 0x5, 0x9, 0xE, 0xE, 0x9, 0x5, 0x9, 0xE, 0xE, 0x9, 0x5 },
    { 0x5, 0x9, 0x9, 0x9, 0xE, 0x5, 0xE, 0x9, 0x9, 0x9, 0x5 },
    { 0x0, 0x5, 0x9, 0x9, 0x9, 0x9, 0x9, 0x9, 0x9, 0x5, 0x0 },
    { 0x0, 0x0, 0x5, 0x9, 0x5, 0xE, 0x5, 0x9, 0x5, 0x0, 0x0 },
    { 0x0, 0x0, 0x0, 0x5, 0x9, 0x9, 0x9, 0x5, 0x0, 0x0, 0x0 },
    { 0x0, 0x0, 0x0, 0x0, 0x5, 0x5, 0x5, 0x0, 0x0, 0x0, 0x0 },
};

// Stamp a palette-index icon onto the 4bpp name window, skipping transparent pixels and
// anything that would fall outside the window. xOffset lets the Alpha and Mega icons stack
// in front of the name, which a rogue Mega Alpha wears both of.
static void HealthBox_DrawNameIcon(u8 *pixels, const u8 *icon, int width, int height, int xOffset, int yOffset)
{
    for (int y = 0; y < height; y++) {
        int py = yOffset + y;

        if (py < 0 || py >= HEALTHBOX_NAME_BLOCK_COUNT_Y * 8) {
            continue;
        }

        for (int x = 0; x < width; x++) {
            int px = xOffset + x;
            u8 color = icon[y * width + x];

            if (color == 0 || px < 0 || px >= HEALTHBOX_NAME_BLOCK_COUNT_X * 8) {
                continue;
            }

            u8 *p = &pixels[((py / 8) * HEALTHBOX_NAME_BLOCK_COUNT_X + px / 8) * HEALTHBOX_WINDOW_BLOCK_SIZE + (py % 8) * 4 + (px % 8) / 2];

            if (px & 1) {
                *p = (*p & 0x0F) | (color << 4);
            } else {
                *p = (*p & 0xF0) | color;
            }
        }
    }
}

static void HealthBox_DrawMegaIcon(u8 *pixels, int xOffset)
{
    HealthBox_DrawNameIcon(pixels, &sHealthboxMegaIcon[0][0],
        HEALTHBOX_MEGA_ICON_WIDTH, HEALTHBOX_MEGA_ICON_HEIGHT, xOffset, HEALTHBOX_MEGA_ICON_Y);
}

static void HealthBox_DrawAlphaIcon(u8 *pixels, int xOffset)
{
    HealthBox_DrawNameIcon(pixels, &sHealthboxAlphaIcon[0][0],
        HEALTHBOX_ALPHA_ICON_WIDTH, HEALTHBOX_ALPHA_ICON_HEIGHT, xOffset, HEALTHBOX_ALPHA_ICON_Y);
}

/**
 * @brief Draw the battler's name onto the healthbox.
 *
 * @param healthbox
 */
static void HealthBox_DrawBattlerName(HealthBox *healthbox)
{
    BgConfig *bgl = BattleSystem_GetBgConfig(healthbox->battleSys);
    u8 *buf;
    NNSG2dImageProxy *imgProxy;
    Window window;
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(healthbox->battleSys);
    StringTemplate *strFormatter = BattleSystem_GetStringTemplate(healthbox->battleSys);

    String *nickname = String_Init(MON_NAME_LEN + 12, HEAP_ID_BATTLE); // TODO: not sure why there is a +12 here
    String *template = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_HealthBoxPokemonName);

    Pokemon *mon = BattleSystem_GetPartyPokemon(healthbox->battleSys, healthbox->battler, healthbox->selectedPartySlot);
    BoxPokemon *boxMon = Pokemon_GetBoxPokemon(mon);

    StringTemplate_SetNickname(strFormatter, 0, boxMon);
    StringTemplate_Format(strFormatter, nickname, template);

    BOOL gen5Skin = SIM_Battle3D_Gen5Enabled();
    u8 bgCol = gen5Skin ? 0 : HEALTHBOX_NAME_BACKGROUND_COLOR;
    TextColor txtCol = gen5Skin ? TEXT_COLOR(14, 5, 0) : HEALTHBOX_NAME_TEXT_COLOR;

    Window_AddToTopLeftCorner(bgl, &window, HEALTHBOX_NAME_BLOCK_COUNT_X, HEALTHBOX_NAME_BLOCK_COUNT_Y, HEALTHBOX_NAME_WINDOW_OFFSET, bgCol);

    // An Alpha gets the crimson Alpha emblem in front of its name, a Mega-evolved Pokemon the
    // Mega symbol, and a rogue Mega Alpha wears both, Alpha first. Only enemy slot 1 is the
    // Alpha: the ally it summons into slot 2 is an ordinary Pokemon and keeps a plain name.
    BOOL isAlpha = AlphaBattle_IsActive(healthbox->battleSys) && healthbox->battler == BATTLER_ENEMY_1;
    BOOL isMega = Pokemon_IsMegaEvolved(mon);
    int nameX = 0;
    int alphaX = 0;
    int megaX = 0;

    if (isAlpha) {
        alphaX = nameX;
        nameX += HEALTHBOX_ALPHA_NAME_X;
    }
    if (isMega) {
        megaX = nameX;
        nameX += HEALTHBOX_MEGA_NAME_X;
    }

    Text_AddPrinterWithParamsColorAndSpacing(&window, FONT_SYSTEM, nickname, nameX, 0, TEXT_SPEED_NO_TRANSFER, txtCol, 0, 0, NULL);
    buf = window.pixels;

    // The icons land after the text printer has run, so it can't paint over them.
    if (isAlpha) {
        HealthBox_DrawAlphaIcon(buf, alphaX);
    }
    if (isMega) {
        HealthBox_DrawMegaIcon(buf, megaX);
    }

    // copy the window's data into VRAM over the painted healthbox
    void *vram = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);
    u8 *hiHalf = buf;
    u8 *loHalf = &buf[HEALTHBOX_NAME_BLOCK_COUNT_X * HEALTHBOX_WINDOW_BLOCK_SIZE];

    MI_CpuCopy16(hiHalf,
        VRAM_TRANSFER_DST(vram, sBattlerNameVRAMTransfer, healthbox->type, 0, imgProxy),
        sBattlerNameVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16(loHalf,
        VRAM_TRANSFER_DST(vram, sBattlerNameVRAMTransfer, healthbox->type, 1, imgProxy),
        sBattlerNameVRAMTransfer[healthbox->type][1].size);
    MI_CpuCopy16(&hiHalf[sBattlerNameVRAMTransfer[healthbox->type][0].size],
        VRAM_TRANSFER_DST(vram, sBattlerNameVRAMTransfer, healthbox->type, 2, imgProxy),
        sBattlerNameVRAMTransfer[healthbox->type][2].size);
    MI_CpuCopy16(&loHalf[sBattlerNameVRAMTransfer[healthbox->type][1].size],
        VRAM_TRANSFER_DST(vram, sBattlerNameVRAMTransfer, healthbox->type, 3, imgProxy),
        sBattlerNameVRAMTransfer[healthbox->type][3].size);

    Window_Remove(&window);
    String_Free(nickname);
    String_Free(template);
}

static void HealthBox_DrawLevelText(HealthBox *healthbox)
{
    NNSG2dImageProxy *imgProxy;
    const u8 *tileNum1;
    const u8 *tileNum2;
    int part1, part2;

    if (healthbox->gender == GENDER_MALE) {
        part1 = HEALTHBOX_PART_LEVEL_MALE_BOTTOM_0;
        part2 = HEALTHBOX_PART_LEVEL_MALE_TOP_0;
    } else if (healthbox->gender == GENDER_FEMALE) {
        part1 = HEALTHBOX_PART_LEVEL_FEMALE_BOTTOM_0;
        part2 = HEALTHBOX_PART_LEVEL_FEMALE_TOP_0;
    } else {
        part1 = HEALTHBOX_PART_LEVEL_GENDERLESS_BOTTOM_0;
        part2 = HEALTHBOX_PART_LEVEL_GENDERLESS_TOP_0;
    }

    tileNum1 = GetHealthBoxPartsTile(part1);
    tileNum2 = GetHealthBoxPartsTile(part2);

    void *objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);

    if (SIM_Battle3D_Gen5Enabled()) {
        u8 tmpTop[0x40], tmpBot[0x40];
        MI_CpuCopy8(tileNum2, tmpTop, sizeof(tmpTop));
        MI_CpuCopy8(tileNum1, tmpBot, sizeof(tmpBot));
        HealthBox_ReplaceNibble(tmpTop, sizeof(tmpTop), 0xF, 0x0);
        HealthBox_ReplaceNibble(tmpBot, sizeof(tmpBot), 0xF, 0x0);
        HealthBox_ReplaceNibble(tmpTop, sizeof(tmpTop), 0x2, 0x5);
        HealthBox_ReplaceNibble(tmpBot, sizeof(tmpBot), 0x2, 0x5);
        // Black 2 signature gold Lv. (white pixels -> gold index 8)
        HealthBox_ReplaceNibble(tmpTop, sizeof(tmpTop), 0xE, 0x8);
        HealthBox_ReplaceNibble(tmpBot, sizeof(tmpBot), 0xE, 0x8);
        #ifdef SDK_PORT
        MI_CpuCopy16(tmpTop, (void *)((u64)objCharPtr + sLevelIconVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelIconVRAMTransfer[healthbox->type][0].size);
        MI_CpuCopy16(tmpBot, (void *)((u64)objCharPtr + sLevelIconVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelIconVRAMTransfer[healthbox->type][1].size);
        #else
        MI_CpuCopy16(tmpTop, (void *)((u32)objCharPtr + sLevelIconVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelIconVRAMTransfer[healthbox->type][0].size);
        MI_CpuCopy16(tmpBot, (void *)((u32)objCharPtr + sLevelIconVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelIconVRAMTransfer[healthbox->type][1].size);
        #endif
        return;
    }

    #ifdef SDK_PORT
    MI_CpuCopy16(tileNum2, (void *)((u64)objCharPtr + sLevelIconVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelIconVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16(tileNum1, (void *)((u64)objCharPtr + sLevelIconVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelIconVRAMTransfer[healthbox->type][1].size);
    #else
    MI_CpuCopy16(tileNum2, (void *)((u32)objCharPtr + sLevelIconVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelIconVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16(tileNum1, (void *)((u32)objCharPtr + sLevelIconVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelIconVRAMTransfer[healthbox->type][1].size);
    #endif
}

static void HealthBox_DrawLevelNumber(HealthBox *healthbox)
{
    NNSG2dImageProxy *imgProxy;
    int byteIdx, tileOffset, srcOffset;

    int size = 3 * HEALTHBOX_WINDOW_BLOCK_SIZE;
    u8 *levelTextBuf = Heap_Alloc(HEAP_ID_BATTLE, size);
    u8 *tileWorkBuf = Heap_Alloc(HEAP_ID_BATTLE, size * 2);

    MI_CpuFill8(levelTextBuf, 0xf | (0xf << 4), size);
    FontSpecialChars_DrawBattleScreenText(BattleSystem_GetSpecialCharsLevel(healthbox->battleSys), healthbox->level, 3, PADDING_MODE_NONE, levelTextBuf);
    if (SIM_Battle3D_Gen5Enabled()) {
        HealthBox_ReplaceNibble(levelTextBuf, size, 0xF, 0x0);
        HealthBox_ReplaceNibble(levelTextBuf, size, 0x2, 0x5);
    }

    void *objCharPtr = G2_GetOBJCharPtr();
    u8 *bottomBlock;

    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);

    #ifdef SDK_PORT
    MI_CpuCopy16((void *)((u64)objCharPtr + sLevelNumberVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), tileWorkBuf, sLevelNumberVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16((void *)((u64)objCharPtr + sLevelNumberVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), &tileWorkBuf[size], sLevelNumberVRAMTransfer[healthbox->type][1].size);
    #else
    MI_CpuCopy16((void *)((u32)objCharPtr + sLevelNumberVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), tileWorkBuf, sLevelNumberVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16((void *)((u32)objCharPtr + sLevelNumberVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), &tileWorkBuf[size], sLevelNumberVRAMTransfer[healthbox->type][1].size);
    #endif

    srcOffset = 0;

    for (tileOffset = 0; tileOffset < size; tileOffset += 32) {
        for (byteIdx = 0; byteIdx < 16; byteIdx++) {
            tileWorkBuf[tileOffset + 16 + byteIdx] = levelTextBuf[srcOffset];
            tileWorkBuf[tileOffset + byteIdx + size] = levelTextBuf[srcOffset + 16];
            srcOffset++;
        }

        srcOffset += 16;
    }

    bottomBlock = &tileWorkBuf[size];

    #ifdef SDK_PORT
    MI_CpuCopy16(tileWorkBuf, (void *)((u64)objCharPtr + sLevelNumberVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelNumberVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16(bottomBlock, (void *)((u64)objCharPtr + sLevelNumberVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelNumberVRAMTransfer[healthbox->type][1].size);
    #else
    MI_CpuCopy16(tileWorkBuf, (void *)((u32)objCharPtr + sLevelNumberVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelNumberVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16(bottomBlock, (void *)((u32)objCharPtr + sLevelNumberVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sLevelNumberVRAMTransfer[healthbox->type][1].size);
    #endif

    Heap_Free(levelTextBuf);
    Heap_Free(tileWorkBuf);
}

static void HealthBox_DrawCurrentHP(HealthBox *healthbox, u32 hp)
{
    u8 *currHPTextBuf = Heap_Alloc(HEAP_ID_BATTLE, 3 * HEALTHBOX_WINDOW_BLOCK_SIZE);
    NNSG2dImageProxy *imgProxy;

    MI_CpuFill8(currHPTextBuf, 0xf | (0xf << 4), 3 * HEALTHBOX_WINDOW_BLOCK_SIZE);
    FontSpecialChars_DrawBattleScreenText(BattleSystem_GetSpecialCharsHP(healthbox->battleSys), hp, 3, PADDING_MODE_SPACES, currHPTextBuf);

    void *objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);

    #ifdef SDK_PORT
    MI_CpuCopy16(currHPTextBuf, (void *)((u64)objCharPtr + sCurrentHPNumberVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sCurrentHPNumberVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16(&currHPTextBuf[sCurrentHPNumberVRAMTransfer[healthbox->type][0].size], (void *)((u64)objCharPtr + sCurrentHPNumberVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sCurrentHPNumberVRAMTransfer[healthbox->type][1].size);
    #else
    MI_CpuCopy16(currHPTextBuf, (void *)((u32)objCharPtr + sCurrentHPNumberVRAMTransfer[healthbox->type][0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sCurrentHPNumberVRAMTransfer[healthbox->type][0].size);
    MI_CpuCopy16(&currHPTextBuf[sCurrentHPNumberVRAMTransfer[healthbox->type][0].size], (void *)((u32)objCharPtr + sCurrentHPNumberVRAMTransfer[healthbox->type][1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sCurrentHPNumberVRAMTransfer[healthbox->type][1].size);
    #endif

    Heap_Free(currHPTextBuf);
}

static void HealthBox_DrawMaxHP(HealthBox *healthbox)
{
    u8 *maxHPTextBuf = Heap_Alloc(HEAP_ID_BATTLE, 3 * HEALTHBOX_WINDOW_BLOCK_SIZE);
    NNSG2dImageProxy *imgProxy;

    MI_CpuFill8(maxHPTextBuf, 0xf | (0xf << 4), 3 * HEALTHBOX_WINDOW_BLOCK_SIZE);
    FontSpecialChars_DrawBattleScreenText(BattleSystem_GetSpecialCharsHP(healthbox->battleSys), healthbox->maxHP, 3, PADDING_MODE_NONE, maxHPTextBuf);

    void *objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);

    #ifdef SDK_PORT
    MI_CpuCopy16(maxHPTextBuf, (void *)((u64)objCharPtr + sMaxHPNumberVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sMaxHPNumberVRAMTransfer[healthbox->type].size);
    #else
    MI_CpuCopy16(maxHPTextBuf, (void *)((u32)objCharPtr + sMaxHPNumberVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sMaxHPNumberVRAMTransfer[healthbox->type].size);
    #endif

    Heap_Free(maxHPTextBuf);
}

static void HealthBox_DrawCaughtIcon(HealthBox *healthbox)
{
    NNSG2dImageProxy *imgProxy;
    const u8 *tileNum;

    if (healthbox->caughtSpecies == TRUE) {
        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_CAUGHT_INDICATOR);
    } else {
        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_STATUS_HEALTHY_0);
    }

    void *objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);

    if (SIM_Battle3D_Gen5Enabled()) {
        u8 tileBuf[32];
        if (healthbox->caughtSpecies != TRUE) {
            HealthBox_FillDiamondTiles(tileBuf, 1);
        } else {
            MI_CpuCopy8(tileNum, tileBuf, sizeof(tileBuf));
            HealthBox_StampGen5TopEdge(tileBuf, 1);
        }
        #ifdef SDK_PORT
        MI_CpuCopy16(tileBuf, (void *)((u64)objCharPtr + sCaughtIconVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sCaughtIconVRAMTransfer[healthbox->type].size);
        #else
        MI_CpuCopy16(tileBuf, (void *)((u32)objCharPtr + sCaughtIconVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sCaughtIconVRAMTransfer[healthbox->type].size);
        #endif
        return;
    }

    #ifdef SDK_PORT
    MI_CpuCopy16(tileNum, (void *)((u64)objCharPtr + sCaughtIconVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sCaughtIconVRAMTransfer[healthbox->type].size);
    #else
    MI_CpuCopy16(tileNum, (void *)((u32)objCharPtr + sCaughtIconVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sCaughtIconVRAMTransfer[healthbox->type].size);
    #endif
}

static void HealthBox_DrawStatusIcon(HealthBox *healthbox, enum HealthBoxPart part)
{
    NNSG2dImageProxy *imgProxy;
    const u8 *tileNum = GetHealthBoxPartsTile(part);

    void *objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);

    if (SIM_Battle3D_Gen5Enabled()) {
        u8 statusTiles[0x60];
        if (part == HEALTHBOX_PART_STATUS_HEALTHY_0) {
            HealthBox_FillDiamondTiles(statusTiles, 3);
        } else {
            MI_CpuCopy8(tileNum, statusTiles, sizeof(statusTiles));
            HealthBox_StampGen5TopEdge(statusTiles, 3);
        }
        #ifdef SDK_PORT
        MI_CpuCopy16(statusTiles, (void *)((u64)objCharPtr + sStatusIconVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sStatusIconVRAMTransfer[healthbox->type].size);
        #else
        MI_CpuCopy16(statusTiles, (void *)((u32)objCharPtr + sStatusIconVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sStatusIconVRAMTransfer[healthbox->type].size);
        #endif
        return;
    }

    #ifdef SDK_PORT
    MI_CpuCopy16(tileNum, (void *)((u64)objCharPtr + sStatusIconVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sStatusIconVRAMTransfer[healthbox->type].size);
    #else
    MI_CpuCopy16(tileNum, (void *)((u32)objCharPtr + sStatusIconVRAMTransfer[healthbox->type].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sStatusIconVRAMTransfer[healthbox->type].size);
    #endif
}

static void HealthBox_DrawBallCount(HealthBox *healthbox, u32 flags)
{
    BgConfig *bgConfig = BattleSystem_GetBgConfig(healthbox->battleSys);
    u8 *topRow;
    NNSG2dImageProxy *imgProxy;
    Window window;
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(healthbox->battleSys);
    String *string;

    if (flags & (1 << 10)) {
        string = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_SafariBalls);
    } else {
        string = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_ParkBalls);
    }

    Window_AddToTopLeftCorner(bgConfig, &window, 13, 2, 0, 0xf);
    Text_AddPrinterWithParamsColorAndSpacing(&window, FONT_SYSTEM, string, 0, 0, TEXT_SPEED_NO_TRANSFER, HEALTHBOX_NAME_TEXT_COLOR, 0, 0, NULL);

    topRow = window.pixels;

    void *objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);
    u8 *bottomRow = &topRow[13 * HEALTHBOX_WINDOW_BLOCK_SIZE];

    #ifdef SDK_PORT
    MI_CpuCopy16(topRow, (void *)((u64)objCharPtr + sBallCountVRAMTransfer[0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallCountVRAMTransfer[0].size);
    MI_CpuCopy16(bottomRow, (void *)((u64)objCharPtr + sBallCountVRAMTransfer[1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallCountVRAMTransfer[1].size);

    MI_CpuCopy16(&topRow[sBallCountVRAMTransfer[0].size], (void *)((u64)objCharPtr + sBallCountVRAMTransfer[2].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallCountVRAMTransfer[2].size);
    MI_CpuCopy16(&bottomRow[sBallCountVRAMTransfer[1].size], (void *)((u64)objCharPtr + sBallCountVRAMTransfer[3].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallCountVRAMTransfer[3].size);
    #else
    MI_CpuCopy16(topRow, (void *)((u32)objCharPtr + sBallCountVRAMTransfer[0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallCountVRAMTransfer[0].size);
    MI_CpuCopy16(bottomRow, (void *)((u32)objCharPtr + sBallCountVRAMTransfer[1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallCountVRAMTransfer[1].size);

    MI_CpuCopy16(&topRow[sBallCountVRAMTransfer[0].size], (void *)((u32)objCharPtr + sBallCountVRAMTransfer[2].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallCountVRAMTransfer[2].size);
    MI_CpuCopy16(&bottomRow[sBallCountVRAMTransfer[1].size], (void *)((u32)objCharPtr + sBallCountVRAMTransfer[3].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallCountVRAMTransfer[3].size);
    #endif

    Window_Remove(&window);
    String_Free(string);
}

static void HealthBox_DrawBallsLeftMessage(HealthBox *healthbox, u32 flags)
{
    BgConfig *bgConfig = BattleSystem_GetBgConfig(healthbox->battleSys);
    u8 *topRow;
    NNSG2dImageProxy *imgProxy;
    Window window;
    MessageLoader *msgLoader = BattleSystem_GetMessageLoader(healthbox->battleSys);
    String *templateString;
    StringTemplate *strTemplate = BattleSystem_GetStringTemplate(healthbox->battleSys);

    String *string = String_Init(30, HEAP_ID_BATTLE);

    if (flags & (1 << 10)) {
        templateString = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_SafariBallsLeft);
    } else {
        templateString = MessageLoader_GetNewString(msgLoader, BattleStrings_Text_ParkBallsLeft);
    }

    StringTemplate_SetNumber(strTemplate, 0, healthbox->numSafariBalls, 2, PADDING_MODE_SPACES, CHARSET_MODE_EN);
    StringTemplate_Format(strTemplate, string, templateString);
    Window_AddToTopLeftCorner(bgConfig, &window, 13, 2, 0, 0xf);
    Text_AddPrinterWithParamsColorAndSpacing(&window, FONT_SYSTEM, string, 0, 0, TEXT_SPEED_NO_TRANSFER, TEXT_COLOR(14, 2, 15), 0, 0, NULL);

    topRow = window.pixels;

    void *objCharPtr = G2_GetOBJCharPtr();
    imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);
    u8 *bottomRow = &topRow[13 * HEALTHBOX_WINDOW_BLOCK_SIZE];

    #ifdef SDK_PORT
    MI_CpuCopy16(topRow, (void *)((u64)objCharPtr + sBallsLeftVRAMTransfer[0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallsLeftVRAMTransfer[0].size);
    MI_CpuCopy16(bottomRow, (void *)((u64)objCharPtr + sBallsLeftVRAMTransfer[1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallsLeftVRAMTransfer[1].size);
    MI_CpuCopy16(&topRow[sBallsLeftVRAMTransfer[0].size], (void *)((u64)objCharPtr + sBallsLeftVRAMTransfer[2].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallsLeftVRAMTransfer[2].size);
    MI_CpuCopy16(&bottomRow[sBallsLeftVRAMTransfer[1].size], (void *)((u64)objCharPtr + sBallsLeftVRAMTransfer[3].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallsLeftVRAMTransfer[3].size);
    #else
    MI_CpuCopy16(topRow, (void *)((u32)objCharPtr + sBallsLeftVRAMTransfer[0].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallsLeftVRAMTransfer[0].size);
    MI_CpuCopy16(bottomRow, (void *)((u32)objCharPtr + sBallsLeftVRAMTransfer[1].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallsLeftVRAMTransfer[1].size);
    MI_CpuCopy16(&topRow[sBallsLeftVRAMTransfer[0].size], (void *)((u32)objCharPtr + sBallsLeftVRAMTransfer[2].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallsLeftVRAMTransfer[2].size);
    MI_CpuCopy16(&bottomRow[sBallsLeftVRAMTransfer[1].size], (void *)((u32)objCharPtr + sBallsLeftVRAMTransfer[3].pos + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), sBallsLeftVRAMTransfer[3].size);
    #endif

    Window_Remove(&window);
    String_Free(string);
    String_Free(templateString);
}

static s32 HealthBox_DrawGaugeWithStep(HealthBox *healthbox, enum HealthBoxGaugeType gaugeType, s32 step)
{
    s32 result;
    s32 fillOffset;

    if (gaugeType == HEALTHBOX_GAUGE_HP) {
        result = UpdateGauge(healthbox->maxHP, healthbox->curHP, healthbox->damage, &healthbox->hpTemp, HEALTHBOX_HP_CELL_COUNT, 1, step);
    } else {
        fillOffset = CalcGaugeFill(healthbox->curExp, healthbox->expReward, healthbox->maxExp, HEALTHBOX_EXP_CELL_COUNT);

        if (fillOffset == 0) {
            fillOffset = 1;
        }

        fillOffset = abs(healthbox->expReward / fillOffset);
        result = UpdateGauge(healthbox->maxExp, healthbox->curExp, healthbox->expReward, &healthbox->expTemp, HEALTHBOX_EXP_CELL_COUNT, fillOffset, 0);
    }

    if (gaugeType != HEALTHBOX_GAUGE_HP || healthbox->numberMode != TRUE) {
        DrawGauge(healthbox, gaugeType);
    }

    if (result == -1) {
        if (gaugeType == HEALTHBOX_GAUGE_HP) {
            healthbox->hpTemp = 0;
        } else {
            healthbox->expTemp = 0;
        }
    }

    return result;
}

static void DrawGauge(HealthBox *healthbox, u8 gaugeType)
{
    u8 i;
    u8 cells[HEALTHBOX_EXP_CELL_COUNT];
    u8 part;
    u8 pixels;
    u8 level;
    const u8 *tileNum;
    void *objCharPtr = G2_GetOBJCharPtr();
    NNSG2dImageProxy *imgProxy = Sprite_GetImageProxy(healthbox->mainSprite->sprite);
    int numBlocks;

    switch (gaugeType) {
    case HEALTHBOX_GAUGE_HP:
        pixels = FillCells(healthbox->maxHP, healthbox->curHP, healthbox->damage, &healthbox->hpTemp, cells, HEALTHBOX_HP_CELL_COUNT);

        int barColor = App_BarColor(pixels, 8 * HEALTHBOX_HP_CELL_COUNT);

        switch (barColor) {
        case BARCOLOR_GREEN:
            part = HEALTHBOX_PART_HP_GREEN_FILL_0;
            break;
        case BARCOLOR_YELLOW:
            part = HEALTHBOX_PART_HP_YELLOW_FILL_0;
            break;
        case BARCOLOR_RED:
        default:
            part = HEALTHBOX_PART_HP_RED_FILL_0;
            break;
        }

        tileNum = GetHealthBoxPartsTile(part);
        numBlocks = sHPGaugeVRAMTransfer[healthbox->type][0].size / HEALTHBOX_WINDOW_BLOCK_SIZE;

        for (i = 0; i < HEALTHBOX_HP_CELL_COUNT; i++) {
            const u8 *srcTile = tileNum + (cells[i] << 5);
            u8 gen5Tile[HEALTHBOX_WINDOW_BLOCK_SIZE];
            if (SIM_Battle3D_Gen5Enabled()) {
                MI_CpuCopy8(srcTile, gen5Tile, sizeof(gen5Tile));
                HealthBox_StampGen5TopEdge(gen5Tile, 1);
                srcTile = gen5Tile;
            }
            if (i < numBlocks) {
                #ifdef SDK_PORT
                MI_CpuCopy16(srcTile, (void *)((u64)objCharPtr + sHPGaugeVRAMTransfer[healthbox->type][0].pos + (i * HEALTHBOX_WINDOW_BLOCK_SIZE) + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
                #else
                MI_CpuCopy16(srcTile, (void *)((u32)objCharPtr + sHPGaugeVRAMTransfer[healthbox->type][0].pos + (i * HEALTHBOX_WINDOW_BLOCK_SIZE) + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
                #endif
            } else {
                #ifdef SDK_PORT
                MI_CpuCopy16(srcTile, (void *)((u64)objCharPtr + sHPGaugeVRAMTransfer[healthbox->type][1].pos + ((i - numBlocks) * HEALTHBOX_WINDOW_BLOCK_SIZE) + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
                #else
                MI_CpuCopy16(srcTile, (void *)((u32)objCharPtr + sHPGaugeVRAMTransfer[healthbox->type][1].pos + ((i - numBlocks) * HEALTHBOX_WINDOW_BLOCK_SIZE) + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
                #endif
            }
        }
        break;
    case HEALTHBOX_GAUGE_EXP:
        FillCells(healthbox->maxExp, healthbox->curExp, healthbox->expReward, &healthbox->expTemp, cells, HEALTHBOX_EXP_CELL_COUNT);
        level = healthbox->level;

        if (level == MAX_POKEMON_LEVEL) {
            for (i = 0; i < HEALTHBOX_EXP_CELL_COUNT; i++) {
                cells[i] = 0;
            }
        }

        tileNum = GetHealthBoxPartsTile(HEALTHBOX_PART_EXP_FILL_0);

        for (i = 0; i < HEALTHBOX_EXP_CELL_COUNT; i++) {
            const u8 *srcTile = tileNum + (cells[i] << 5);
            u8 gen5ExpTile[HEALTHBOX_WINDOW_BLOCK_SIZE];
            if (SIM_Battle3D_Gen5Enabled()) {
                HealthBox_FormatGen5ExpTile(gen5ExpTile, srcTile);
                srcTile = gen5ExpTile;
            }
            if (i < 5) {
                #ifdef SDK_PORT
                MI_CpuCopy16(srcTile, (void *)((u64)objCharPtr + 1632 + (i * HEALTHBOX_WINDOW_BLOCK_SIZE) + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
                #else
                MI_CpuCopy16(srcTile, (void *)((u32)objCharPtr + 1632 + (i * HEALTHBOX_WINDOW_BLOCK_SIZE) + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
                #endif
            } else {
                #ifdef SDK_PORT
                MI_CpuCopy16(srcTile, (void *)((u64)objCharPtr + 3584 + ((i - 5) * HEALTHBOX_WINDOW_BLOCK_SIZE) + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
                #else
                MI_CpuCopy16(srcTile, (void *)((u32)objCharPtr + 3584 + ((i - 5) * HEALTHBOX_WINDOW_BLOCK_SIZE) + imgProxy->vramLocation.baseAddrOfVram[NNS_G2D_VRAM_TYPE_2DMAIN]), HEALTHBOX_WINDOW_BLOCK_SIZE);
                #endif
            }
        }
        break;
    }
}

/**
 * @brief Update the pixels of a gauge based on the calculated
 * change in the current value of a gauge.
 *
 * @param cur       Current value of the gauge
 * @param diff      Change to be applied to the current value
 * @param max       Max value of the gauge
 * @param size      Size of the gauge, in squares of fill
 * @param temp      Temporary value stored in the gauge
 * @return          Number of pixels to be filled
 */
static s32 UpdateGauge(s32 max, s32 cur, s32 diff, s32 *temp, u8 size, u16 fillOffset, s32 step)
{
    s32 updated, final, ratio;

    u8 corrected = size * HEALTHBOX_NAME_BLOCK_COUNT_X;

    if (*temp == S32_MIN) {
        if (max < corrected) {
            *temp = cur << 8;
        } else {
            *temp = cur;
        }
    }

    updated = cur - diff;

    if (updated < 0) {
        updated = 0;
    } else if (updated > max) {
        updated = max;
    }

    if (max < corrected) {
        if (updated == (*temp >> 8) && (*temp & 0xff) == 0) {
            return -1;
        }
    } else {
        if (updated == *temp) {
            return -1;
        }
    }

    if (max < corrected) {
        ratio = step > 0 ? step : max * 0x100 / corrected;

        if (diff < 0) {
            *temp += ratio;
            final = *temp >> 8;

            if (final >= updated) {
                *temp = updated << 8;
                final = updated;
            }
        } else {
            *temp -= ratio;
            final = *temp >> 8;

            if ((*temp & 0xff) > 0) {
                final++;
            }

            if (final <= updated) {
                *temp = updated << 8;
                final = updated;
            }
        }
    } else {
        if (diff < 0) {
            *temp += step > 0 ? step : fillOffset;

            if (*temp > updated) {
                *temp = updated;
            }
        } else {
            *temp -= step > 0 ? step : fillOffset;

            if (*temp < updated) {
                *temp = updated;
            }
        }

        final = *temp;
    }

    return final;
}

static u8 FillCells(s32 max, s32 cur, s32 diff, s32 *temp, u8 *cells, u8 cellNum)
{
    int cell;
    u32 offset, pixels, final;
    s32 updated = cur - diff;

    #ifdef SDK_PORT
    if(!temp || !cells) {
        return 0;
    }

    if(max == 0) {
        max = 1;
    }
    #endif

    if (updated < 0) {
        updated = 0;
    } else if (updated > max) {
        updated = max;
    }

    offset = 8 * cellNum;

    for (cell = 0; cell < cellNum; cell++) {
        cells[cell] = 0;
    }

    if (max < offset) {
        pixels = (*temp * offset / max) >> 8;
    } else {
        pixels = *temp * offset / max;
    }

    final = pixels;

    if (pixels == 0 && updated > 0) {
        cells[0] = 1;
        final = 1;
    } else {
        for (cell = 0; cell < cellNum; cell++) {
            if (pixels >= 8) {
                cells[cell] = 8;
                pixels -= 8;
            } else {
                cells[cell] = pixels;
                break;
            }
        }
    }

    return final;
}

/**
 * @brief Calculate the number of pixels that will need to be filled to account
 * for a change in the current value of a gauge.
 *
 * @param curVal    Current value of the gauge
 * @param diff      Change to be applied to the current value
 * @param maxVal    Max value of the gauge
 * @param gaugeSize Size of the gauge, in squares of fill
 * @return          Number of pixels to be filled
 */
static u32 CalcGaugeFill(s32 curVal, s32 diff, s32 maxVal, u8 gaugeSize)
{
    u8 gaugeSizePixels = gaugeSize * 8; // gauges have 8 pixels per "square" of fill
    s32 newVal = curVal - diff;

    if (newVal < 0) {
        newVal = 0;
    } else if (newVal > maxVal) {
        newVal = maxVal;
    }

    #ifdef SDK_PORT
    if(maxVal == 0) {
        maxVal = 1;
    }
    #endif

    s8 curPixels = curVal * gaugeSizePixels / maxVal;
    s8 newPixels = newVal * gaugeSizePixels / maxVal;

    return abs(curPixels - newPixels);
}

static const u8 *GetHealthBoxPartsTile(enum HealthBoxPart part)
{
    return &sHealthBoxPartsBitmap[part * TILE_SIZE_4BPP];
}

u8 HealthBox_Type(int battlerType, u32 battleType)
{
    switch (battlerType) {
    case BATTLER_TYPE_SOLO_PLAYER:
        if (battleType & BATTLE_TYPE_PAL_PARK) {
            return HEALTHBOX_TYPE_PAL_PARK;
        }

        if (battleType & BATTLE_TYPE_SAFARI) {
            return HEALTHBOX_TYPE_SAFARI_ZONE;
        }

        return HEALTHBOX_TYPE_PLAYER_SOLO;

    case BATTLER_TYPE_SOLO_ENEMY:
        return HEALTHBOX_TYPE_ENEMY_SOLO;

    case BATTLER_TYPE_PLAYER_SIDE_SLOT_1:
        return HEALTHBOX_TYPE_PLAYER_SLOT_1;

    case BATTLER_TYPE_ENEMY_SIDE_SLOT_1:
        return HEALTHBOX_TYPE_ENEMY_SLOT_1;

    case BATTLER_TYPE_PLAYER_SIDE_SLOT_2:
        return HEALTHBOX_TYPE_PLAYER_SLOT_2;

    case BATTLER_TYPE_ENEMY_SIDE_SLOT_2:
        return HEALTHBOX_TYPE_ENEMY_SLOT_2;

    default:
        GF_ASSERT(FALSE);
        return 0;
    }
}

/**
 * @brief Grab the sprite template that applies to a given healthbox type.
 *
 * @param type  The healthbox type. See enum HealthBoxType for accepted values.
 * @return      Address of the SpriteTemplate struct which applies to this
 *              healthbox type.
 */
static const SpriteTemplate *HealthBox_MainSpriteTemplate(u8 type)
{
    switch (type) {
    case HEALTHBOX_TYPE_PLAYER_SOLO:
        return &sHealthBoxTemplate_SoloPlayer;

    case HEALTHBOX_TYPE_ENEMY_SOLO:
        return &sHealthBoxTemplate_SoloEnemy;

    case HEALTHBOX_TYPE_PLAYER_SLOT_1:
        return &sHealthBoxTemplate_PlayerSlot1;

    case HEALTHBOX_TYPE_ENEMY_SLOT_1:
        return &sHealthBoxTemplate_EnemySlot1;

    case HEALTHBOX_TYPE_PLAYER_SLOT_2:
        return &sHealthBoxTemplate_PlayerSlot2;

    case HEALTHBOX_TYPE_ENEMY_SLOT_2:
        return &sHealthBoxTemplate_EnemySlot2;

    case HEALTHBOX_TYPE_SAFARI_ZONE:
    case HEALTHBOX_TYPE_PAL_PARK:
        return &sHealthBoxTemplate_NoPlayerMon;

    default:
        GF_ASSERT(FALSE);
        return NULL;
    }
}

static const SpriteTemplate *HealthBox_ArrowSpriteTemplate(u8 type)
{
    const SpriteTemplate *spriteTemplate;

    switch (type) {
    case HEALTHBOX_TYPE_PLAYER_SOLO:
    case HEALTHBOX_TYPE_PLAYER_SLOT_1:
    case HEALTHBOX_TYPE_PLAYER_SLOT_2:
    case HEALTHBOX_TYPE_SAFARI_ZONE:
    case HEALTHBOX_TYPE_PAL_PARK:
        spriteTemplate = &sHealthBoxTemplate_Arrow;
        break;
    case HEALTHBOX_TYPE_ENEMY_SOLO:
    case HEALTHBOX_TYPE_ENEMY_SLOT_1:
    case HEALTHBOX_TYPE_ENEMY_SLOT_2:
        return NULL;
    default:
        GF_ASSERT(FALSE);
        return NULL;
    }

    return spriteTemplate;
}

void Healthbox_StartLevelUpFlash(HealthBox *healthbox, u8 *doneFlag)
{
    HealthboxLevelUpFlashState *flashState;

    *doneFlag = 0;

    flashState = Heap_Alloc(HEAP_ID_BATTLE, sizeof(HealthboxLevelUpFlashState));
    MI_CpuClear8(flashState, sizeof(HealthboxLevelUpFlashState));

    flashState->healthbox = healthbox;
    flashState->done = doneFlag;

    SysTask_Start(Healthbox_Task_LevelUpFlashAnimation, flashState, 1000);
}

static void Healthbox_Task_LevelUpFlashAnimation(SysTask *task, void *param1)
{
    HealthboxLevelUpFlashState *flashState = param1;
    SpriteManager *spriteManager = BattleSystem_GetSpriteManager(flashState->healthbox->battleSys);
    int plttOffset;
    PaletteData *paletteData = BattleSystem_GetPaletteData(flashState->healthbox->battleSys);

    switch (flashState->state) {
    case 0:
        plttOffset = SpriteManager_FindPlttResourceOffset(spriteManager, 20007, NNS_G2D_VRAM_TYPE_2DMAIN);
        ManagedSprite_SetExplicitPalette(flashState->healthbox->mainSprite, plttOffset);
        flashState->paletteOffset = plttOffset;
        flashState->state++;
    case 1:
        flashState->blendIntensity += 2;

        if (flashState->blendIntensity >= 10) {
            flashState->blendIntensity = 10;
            flashState->state++;
        }

        PaletteData_Blend(paletteData, PLTTBUF_MAIN_OBJ, flashState->paletteOffset * PALETTE_SIZE, 16, flashState->blendIntensity, 0x73a5);
        break;
    case 2:
        flashState->blendIntensity -= 2;

        if (flashState->blendIntensity <= 0) {
            flashState->blendIntensity = 0;
            flashState->state++;
        }

        PaletteData_Blend(paletteData, PLTTBUF_MAIN_OBJ, flashState->paletteOffset * PALETTE_SIZE, 16, flashState->blendIntensity, 0x73a5);
        break;
    default:
        plttOffset = SpriteManager_FindPlttResourceOffset(spriteManager, HEALTHBOX_MAIN_PALETTE_RESID, NNS_G2D_VRAM_TYPE_2DMAIN);
        ManagedSprite_SetExplicitPalette(flashState->healthbox->mainSprite, plttOffset);

        *(flashState->done) = 1;

        Heap_Free(param1);
        SysTask_Done(task);

        return;
    }
}

void dummy_02268468(HealthBox *healthbox)
{
    return;
}

void dummy_0226846C(HealthBox *healthbox)
{
    return;
}

void Healthbox_StartBobAnimation(HealthBox *healthbox)
{
    if (healthbox->bobbingAnimTask != NULL) {
        return;
    }

    healthbox->degrees = 0;
    healthbox->bobbingAnimTask = SysTask_Start(Healthbox_Task_Bob, healthbox, 1010);
}

void Healthbox_StopBobAnimation(HealthBox *healthbox)
{
    if (healthbox->bobbingAnimTask != NULL) {
        SysTask_Done(healthbox->bobbingAnimTask);
        healthbox->bobbingAnimTask = NULL;
    }

    healthbox->degrees = 0;
    HealthBox_OffsetPositionXY(healthbox, 0, 0);
}

static void Healthbox_Task_Bob(SysTask *task, void *data)
{
    HealthBox *healthbox = data;
    int y;

    healthbox->degrees += 20;

    if (healthbox->degrees >= 360) {
        healthbox->degrees -= 360;
    }

    y = FX_Mul(CalcSineDegrees(healthbox->degrees), 0x1800) / FX32_ONE;
    HealthBox_OffsetPositionXY(healthbox, 0, y);
}
