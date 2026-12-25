#include "narc.h"

#include <nitro.h>
#include <string.h>

#include "heap.h"

// Mapping of NARC indices to filesystem paths.
static const char *sNarcPaths[] = {
    [NARC_INDEX_BATTLE__SKILL__WAZA_SEQ] = "battle/skill/waza_seq.narc",
    [NARC_INDEX_BATTLE__SKILL__SUB_SEQ] = "battle/skill/sub_seq.narc",
    [NARC_INDEX_POKETOOL__PERSONAL__PL_PERSONAL] = "poketool/personal/pl_personal.narc",
    [NARC_INDEX_POKETOOL__PERSONAL__PL_GROWTBL] = "poketool/personal/pl_growtbl.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__PL_POKEGRA] = "poketool/pokegra/pl_pokegra.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__HEIGHT] = "poketool/pokegra/height.narc",
    [NARC_INDEX_POKETOOL__TRGRA__TRBGRA] = "poketool/trgra/trbgra.narc",
    [NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_BG] = "battle/graphic/pl_batt_bg.narc",
    [NARC_INDEX_WAZAEFFECT__WE] = "wazaeffect/we.arc",
    [NARC_INDEX_POKETOOL__WAZA__PL_WAZA_TBL] = "poketool/waza/pl_waza_tbl.narc",
    [NARC_INDEX_FIELDDATA__SCRIPT__SCR_SEQ] = "fielddata/script/scr_seq.narc",
    [NARC_INDEX_MSGDATA__SCENARIO__SCR_MSG] = "msgdata/scenario/scr_msg.narc",
    [NARC_INDEX_GRAPHIC__POKETCH] = "graphic/poketch.narc",
    [NARC_INDEX_GRAPHIC__PL_BAG_GRA] = "graphic/pl_bag_gra.narc",
    [NARC_INDEX_GRAPHIC__PL_FONT] = "graphic/pl_font.narc",
    [NARC_INDEX_ITEMTOOL__ITEMDATA__PL_ITEM_DATA] = "itemtool/itemdata/pl_item_data.narc",
    [NARC_INDEX_ITEMTOOL__ITEMDATA__ITEM_ICON] = "itemtool/itemdata/item_icon.narc",
    [NARC_INDEX_GRAPHIC__TMAP_GRA] = "graphic/tmap_gra.narc",
    [NARC_INDEX_GRAPHIC__BOX] = "graphic/box.narc",
    [NARC_INDEX_POKETOOL__ICONGRA__PL_POKE_ICON] = "poketool/icongra/pl_poke_icon.narc",
    [NARC_INDEX_GRAPHIC__PL_PLIST_GRA] = "graphic/pl_plist_gra.narc",
    [NARC_INDEX_WAZAEFFECT__EFFECTCLACT__WECHAR] = "wazaeffect/effectclact/wechar.narc",
    [NARC_INDEX_WAZAEFFECT__EFFECTCLACT__WEPLTT] = "wazaeffect/effectclact/wepltt.narc",
    [NARC_INDEX_WAZAEFFECT__EFFECTCLACT__WECELL] = "wazaeffect/effectclact/wecell.narc",
    [NARC_INDEX_WAZAEFFECT__EFFECTCLACT__WECELLANM] = "wazaeffect/effectclact/wecellanm.narc",
    [NARC_INDEX_GRAPHIC__IMAGECLIP] = "graphic/imageclip.narc",
    [NARC_INDEX_MSGDATA__PL_MSG] = "msgdata/pl_msg.narc",
    [NARC_INDEX_BATTLE__GRAPHIC__PL_BATT_OBJ] = "battle/graphic/pl_batt_obj.narc",
    [NARC_INDEX_DATA__UNDERG_RADAR] = "data/underg_radar.narc",
    [NARC_INDEX_WAZAEFFECT__EFFECTDATA__WAZA_PARTICLE] = "wazaeffect/effectdata/waza_particle.narc",
    [NARC_INDEX_BATTLE__SKILL__BE_SEQ] = "battle/skill/be_seq.narc",
    [NARC_INDEX_DATA__NAMEIN] = "data/namein.narc",
    [NARC_INDEX_FIELDDATA__EVENTDATA__ZONE_EVENT] = "fielddata/eventdata/zone_event.narc",
    [NARC_INDEX_POKETOOL__PERSONAL__WOTBL] = "poketool/personal/wotbl2.narc",
    [NARC_INDEX_POKETOOL__PERSONAL__EVO] = "poketool/personal/evo.narc",
    [NARC_INDEX_GRAPHIC__FONTOAM] = "graphic/fontoam.narc",
    [NARC_INDEX_GRAPHIC__FIELD_BOARD] = "graphic/field_board.narc",
    [NARC_INDEX_FIELDDATA__ENCOUNTDATA__D_ENC_DATA] = "fielddata/encountdata/d_enc_data.narc",
    [NARC_INDEX_GRAPHIC__PL_WINFRAME] = "graphic/pl_winframe.narc",
    [NARC_INDEX_GRAPHIC__PL_PST_GRA] = "graphic/pl_pst_gra.narc",
    [NARC_INDEX_FIELDDATA__BUILD_MODEL__BUILD_MODEL] = "fielddata/build_model/build_model.narc",
    [NARC_INDEX_FIELDDATA__MAPMATRIX__MAP_MATRIX] = "fielddata/mapmatrix/map_matrix.narc",
    [NARC_INDEX_FIELDDATA__AREADATA__AREA_DATA] = "fielddata/areadata/area_data.narc",
    [NARC_INDEX_FIELDDATA__AREADATA__AREA_BUILD_MODEL__AREA_BUILD] = "fielddata/areadata/area_build_model/area_build.narc",
    [NARC_INDEX_FIELDDATA__AREADATA__AREA_MAP_TEX__MAP_TEX_SET] = "fielddata/areadata/area_map_tex/map_tex_set.narc",
    [NARC_INDEX_CONTEST__GRAPHIC__CONTEST_BG] = "contest/graphic/contest_bg.narc",
    [NARC_INDEX_CONTEST__GRAPHIC__CONTEST_OBJ] = "contest/graphic/contest_obj.narc",
    [NARC_INDEX_DATA__UGEFFECT_OBJ_GRAPHIC] = "data/ugeffect_obj_graphic.narc",
    [NARC_INDEX_DEMO__TITLE__TITLEDEMO] = "demo/title/titledemo.narc",
    [NARC_INDEX_FIELDDATA__AREADATA__AREA_MOVE_MODEL__MOVE_MODEL_LIST] = "fielddata/areadata/area_move_model/move_model_list.narc",
    [NARC_INDEX_DATA__UG_TRAP] = "data/ug_trap.narc",
    [NARC_INDEX_GRAPHIC__TRAINER_CASE] = "graphic/trainer_case.narc",
    [NARC_INDEX_DATA__UG_FOSSIL] = "data/ug_fossil.narc",
    [NARC_INDEX_GRAPHIC__NTAG_GRA] = "graphic/ntag_gra.narc",
    [NARC_INDEX_DATA__TRADELIST] = "data/tradelist.narc",
    [NARC_INDEX_DATA__UG_PARTS] = "data/ug_parts.narc",
    [NARC_INDEX_GRAPHIC__OPENING] = "graphic/opening.narc",
    [NARC_INDEX_POKETOOL__TRAINER__TRDATA] = "poketool/trainer/trdata.narc",
    [NARC_INDEX_POKETOOL__TRAINER__TRPOKE] = "poketool/trainer/trpoke.narc",
    [NARC_INDEX_POKETOOL__TRMSG__TRTBL] = "poketool/trmsg/trtbl.narc",
    [NARC_INDEX_POKETOOL__TRGRA__TRFGRA] = "poketool/trgra/trfgra.narc",
    [NARC_INDEX_PARTICLEDATA__PARTICLEDATA] = "particledata/particledata.narc",
    [NARC_INDEX_GRAPHIC__SHOP_GRA] = "graphic/shop_gra.narc",
    [NARC_INDEX_WAZAEFFECT__WE_SUB] = "wazaeffect/we_sub.narc",
    [NARC_INDEX_DATA__UG_ANIM] = "data/ug_anim.narc",
    [NARC_INDEX_DATA__WEATHER_SYS] = "data/weather_sys.narc",
    [NARC_INDEX_GRAPHIC__MENU_GRA] = "graphic/menu_gra.narc",
    [NARC_INDEX_FIELDDATA__LAND_DATA__LAND_DATA] = "fielddata/land_data/land_data.narc",
    [NARC_INDEX_ITEMTOOL__ITEMDATA__NUTS_DATA] = "itemtool/itemdata/nuts_data.narc",
    [NARC_INDEX_RESOURCE__ENG__ZUKAN__ZUKAN] = "resource/eng/zukan/zukan.narc",
    [NARC_INDEX_POKETOOL__POKEFOOT__POKEFOOT] = "poketool/pokefoot/pokefoot.narc",
    [NARC_INDEX_FIELDDATA__AREADATA__AREA_BUILD_MODEL__AREABM_TEXSET] = "fielddata/areadata/area_build_model/areabm_texset.narc",
    [NARC_INDEX_BATTLE__GRAPHIC__PL_B_PLIST_GRA] = "battle/graphic/pl_b_plist_gra.narc",
    [NARC_INDEX_GRAPHIC__CONFIG_GRA] = "graphic/config_gra.narc",
    [NARC_INDEX_GRAPHIC__UNIONROOM] = "graphic/unionroom.narc",
    [NARC_INDEX_APPLICATION__ZUKANLIST__ZKN_DATA__ZUKAN_DATA] = "application/zukanlist/zkn_data/zukan_data.narc",
    [NARC_INDEX_GRAPHIC__PMSI] = "graphic/pmsi.narc",
    [NARC_INDEX_BATTLE__GRAPHIC__B_BAG_GRA] = "battle/graphic/b_bag_gra.narc",
    [NARC_INDEX_GRAPHIC__OEKAKI] = "graphic/oekaki.narc",
    [NARC_INDEX_GRAPHIC__MAIL_GRA] = "graphic/mail_gra.narc",
    [NARC_INDEX_GRAPHIC__F_NOTE_GRA] = "graphic/f_note_gra.narc",
    [NARC_INDEX_DATA__MMODEL__MMODEL] = "data/mmodel/mmodel.narc",
    [NARC_INDEX_GRAPHIC__EV_POKESELECT] = "graphic/ev_pokeselect.narc",
    [NARC_INDEX_GRAPHIC__PORU_GRA] = "graphic/poru_gra.narc",
    [NARC_INDEX_GRAPHIC__TOUCH_SUBWINDOW] = "graphic/touch_subwindow.narc",
    [NARC_INDEX_GRAPHIC__FLD_COMACT] = "graphic/fld_comact.narc",
    [NARC_INDEX_GRAPHIC__RECORD] = "graphic/record.narc",
    [NARC_INDEX_GRAPHIC__PORUDEMO] = "graphic/porudemo.narc",
    [NARC_INDEX_GRAPHIC__PORUACT] = "graphic/poruact.narc",
    [NARC_INDEX_GRAPHIC__PL_WIFINOTE] = "graphic/pl_wifinote.narc",
    [NARC_INDEX_CONTEST__DATA__CONTEST_DATA] = "contest/data/contest_data.narc",
    [NARC_INDEX_APPLICATION__CUSTOM_BALL__DATA__CB_DATA] = "application/custom_ball/data/cb_data.narc",
    [NARC_INDEX_DATA__WIFIP2PMATCH] = "data/wifip2pmatch.narc",
    [NARC_INDEX_GRAPHIC__DEMO_TRADE] = "graphic/demo_trade.narc",
    [NARC_INDEX_POKEANIME__PL_POKE_ANM] = "pokeanime/pl_poke_anm.narc",
    [NARC_INDEX_GRAPHIC__MYSIGN] = "graphic/mysign.narc",
    [NARC_INDEX_FIELDDATA__MM_LIST__MOVE_MODEL_LIST] = "fielddata/mm_list/move_model_list.narc",
    [NARC_INDEX_DATA__FIELD_CUTIN] = "data/field_cutin.narc",
    [NARC_INDEX_DATA__DEMO_CLIMAX] = "data/demo_climax.narc",
    [NARC_INDEX_WAZAEFFECT__EFFECTDATA__BALL_PARTICLE] = "wazaeffect/effectdata/ball_particle.narc",
    [NARC_INDEX_WAZAEFFECT__PT_DEBUG__DEBUG_PARTICLE] = "wazaeffect/pt_debug/debug_particle.narc",
    [NARC_INDEX_GRAPHIC__DENDOU_PC] = "graphic/dendou_pc.narc",
    [NARC_INDEX_APPLICATION__WIFI_EARTH__WIFI_EARTH_PLACE] = "application/wifi_earth/wifi_earth_place.narc",
    [NARC_INDEX_BATTLE__TR_AI__TR_AI_SEQ] = "battle/tr_ai/tr_ai_seq.narc",
    [NARC_INDEX_GRAPHIC__WORLDTRADE] = "graphic/worldtrade.narc",
    [NARC_INDEX_GRAPHIC__DENDOU_DEMO] = "graphic/dendou_demo.narc",
    [NARC_INDEX_ARC__ENCDATA_EX] = "arc/encdata_ex.narc",
    [NARC_INDEX_DATA__MMODEL__FLDEFF] = "data/mmodel/fldeff.narc",
    [NARC_INDEX_BATTLE__GRAPHIC__VS_DEMO_GRA] = "battle/graphic/vs_demo_gra.narc",
    [NARC_INDEX_POKETOOL__PL_POKEZUKAN] = "poketool/pl_pokezukan.narc",
    [NARC_INDEX_ARC__BM_ANIME] = "arc/bm_anime.narc",
    [NARC_INDEX_ARC__BM_ANIME_LIST] = "arc/bm_anime_list.narc",
    [NARC_INDEX_GRAPHIC__FIELD_ENCOUNTEFFECT] = "graphic/field_encounteffect.narc",
    [NARC_INDEX_GRAPHIC__WAZA_OSHIE_GRA] = "graphic/waza_oshie_gra.narc",
    [NARC_INDEX_POKETOOL__POKEANM__PL_POKEANM] = "poketool/pokeanm/pl_pokeanm.narc",
    [NARC_INDEX_FIELDDATA__POKEMON_TRADE__FLD_TRADE] = "fielddata/pokemon_trade/fld_trade.narc",
    [NARC_INDEX_GRAPHIC__MYSTERY] = "graphic/mystery.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__PL_OTHERPOKE] = "poketool/pokegra/pl_otherpoke.narc",
    [NARC_INDEX_DEMO__EGG__DATA__EGG_DATA] = "demo/egg/data/egg_data.narc",
    [NARC_INDEX_DEMO__EGG__DATA__PARTICLE__EGG_DEMO_PARTICLE] = "demo/egg/data/particle/egg_demo_particle.narc",
    [NARC_INDEX_ARC__SHIP_DEMO] = "arc/ship_demo.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__HEIGHT_O] = "poketool/pokegra/height_o.narc",
    [NARC_INDEX_GRAPHIC__NUTMIXER] = "graphic/nutmixer.narc",
    [NARC_INDEX_GRAPHIC__BTOWER] = "graphic/btower.narc",
    [NARC_INDEX_DEMO__SHINKA__DATA__PARTICLE__SHINKA_DEMO_PARTICLE] = "demo/shinka/data/particle/shinka_demo_particle.narc",
    [NARC_INDEX_DEMO__INTRO__INTRO] = "demo/intro/intro.narc",
    [NARC_INDEX_ARC__TV] = "arc/tv.narc",
    [NARC_INDEX_GRAPHIC__ENDING] = "graphic/ending.narc",
    [NARC_INDEX_DEMO__TITLE__OP_DEMO] = "demo/title/op_demo.narc",
    [NARC_INDEX_APPLICATION__WIFI_EARTH__WIFI_EARTH] = "application/wifi_earth/wifi_earth.narc",
    [NARC_INDEX_GRAPHIC__RANKING] = "graphic/ranking.narc",
    [NARC_INDEX_ARC__PPARK] = "arc/ppark.narc",
    [NARC_INDEX_DEMO__SYOUJYOU__SYOUJYOU] = "demo/syoujyou/syoujyou.narc",
    [NARC_INDEX_DATA__SLOT] = "data/slot.narc",
    [NARC_INDEX_BATTLE__B_TOWER__BTDTR] = "battle/b_tower/btdtr.narc",
    [NARC_INDEX_BATTLE__B_TOWER__BTDPM] = "battle/b_tower/btdpm.narc",
    [NARC_INDEX_DEMO__INTRO__INTRO_TV] = "demo/intro/intro_tv.narc",
    [NARC_INDEX_POKETOOL__TRMSG__TRTBLOFS] = "poketool/trmsg/trtblofs.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__POKE_YOFS] = "poketool/pokegra/poke_yofs.narc",
    [NARC_INDEX_APPLICATION__ZUKANLIST__ZKN_DATA__ZUKAN_ENC_DIAMOND] = "application/zukanlist/zkn_data/zukan_enc_diamond.narc",
    [NARC_INDEX_APPLICATION__ZUKANLIST__ZKN_DATA__ZUKAN_ENC_PEARL] = "application/zukanlist/zkn_data/zukan_enc_pearl.narc",
    [NARC_INDEX_GRAPHIC__HIDEN_EFFECT] = "graphic/hiden_effect.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__POKE_SHADOW] = "poketool/pokegra/poke_shadow.narc",
    [NARC_INDEX_FIELDDATA__ENCOUNTDATA__P_ENC_DATA] = "fielddata/encountdata/p_enc_data.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__POKE_SHADOW_OFX] = "poketool/pokegra/poke_shadow_ofx.narc",
    [NARC_INDEX_POKETOOL__SHINZUKAN] = "poketool/shinzukan.narc",
    [NARC_INDEX_GRAPHIC__WIFI2DCHAR] = "graphic/wifi2dchar.narc",
    [NARC_INDEX_POKETOOL__POKE_EDIT__PL_POKE_DATA] = "poketool/poke_edit/pl_poke_data.narc",
    [NARC_INDEX_DEBUG__CB_EDIT__D_TEST] = "debug/cb_edit/d_test.narc",
    [NARC_INDEX_FRONTIER__SCRIPT__FR_SCRIPT] = "frontier/script/fr_script.narc",
    [NARC_INDEX_FRONTIER_BACKGROUNDS] = "resource/eng/frontier_graphic/frontier_bg.narc",
    [NARC_INDEX_RESOURCE__ENG__FRONTIER_GRAPHIC__FRONTIER_OBJ] = "resource/eng/frontier_graphic/frontier_obj.narc",
    [NARC_INDEX_APPLICATION__CUSTOM_BALL__EDIT__PL_CB_DATA] = "application/custom_ball/edit/pl_cb_data.narc",
    [NARC_INDEX_GRAPHIC__WIFI_UNIONOBJ] = "graphic/wifi_unionobj.narc",
    [NARC_INDEX_DATA__GURU2] = "data/guru2.narc",
    [NARC_INDEX_DATA__FLDTANIME] = "data/fldtanime.narc",
    [NARC_INDEX_ARC__SHIP_DEMO_PL] = "arc/ship_demo_pl.narc",
    [NARC_INDEX_PARTICLEDATA__PL_FRONTIER__FRONTIER_PARTICLE] = "particledata/pl_frontier/frontier_particle.narc",
    [NARC_INDEX_GRAPHIC__BUCKET] = "graphic/bucket.narc",
    [NARC_INDEX_ARC__CODEIN_GRA] = "arc/codein_gra.narc",
    [NARC_INDEX_ARC__AREA_WIN_GRA] = "arc/area_win_gra.narc",
    [NARC_INDEX_FIELDDATA__ENCOUNTDATA__PL_ENC_DATA] = "fielddata/encountdata/pl_enc_data.narc",
    [NARC_INDEX_RESOURCE__ENG__BATT_REC__BATT_REC_GRA] = "resource/eng/batt_rec/batt_rec_gra.narc",
    [NARC_INDEX_GRAPHIC__WORLDTIMER] = "graphic/worldtimer.narc",
    [NARC_INDEX_ARC__MANENE] = "arc/manene.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__POKEGRA] = "poketool/pokegra/pokegra.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__OTHERPOKE] = "poketool/pokegra/otherpoke.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__DP_HEIGHT] = "poketool/pokegra/dp_height.narc",
    [NARC_INDEX_POKETOOL__POKEGRA__DP_HEIGHT_O] = "poketool/pokegra/dp_height_o.narc",
    [NARC_INDEX_GRAPHIC__LOBBY_NEWS] = "graphic/lobby_news.narc",
    [NARC_INDEX_ARC__EMAIL_GRA] = "arc/email_gra.narc",
    [NARC_INDEX_RESOURCE__ENG__WIFI_LOBBY_MINIGAME__WLMNGM_TOOL] = "resource/eng/wifi_lobby_minigame/wlmngm_tool.narc",
    [NARC_INDEX_ARC__DEMO_TENGAN_GRA] = "arc/demo_tengan_gra.narc",
    [NARC_INDEX_APPLICATION__BALLOON__GRAPHIC__BALLOON_GRA] = "application/balloon/graphic/balloon_gra.narc",
    [NARC_INDEX_APPLICATION__WIFI_LOBBY__MAP_CONV__WFLBY_MAP] = "application/wifi_lobby/map_conv/wflby_map.narc",
    [NARC_INDEX_GRAPHIC__WIFI_LOBBY] = "graphic/wifi_lobby.narc",
    [NARC_INDEX_DATA__AREALIGHT] = "data/arealight.narc",
    [NARC_INDEX_DATA__UGROUNDEFFECT] = "data/ugroundeffect.narc",
    [NARC_INDEX_BATTLE__B_PL_TOWER__PL_BTDTR] = "battle/b_pl_tower/pl_btdtr.narc",
    [NARC_INDEX_BATTLE__B_PL_TOWER__PL_BTDPM] = "battle/b_pl_tower/pl_btdpm.narc",
    [NARC_INDEX_BATTLE__B_PL_STAGE__PL_BSDPM] = "battle/b_pl_stage/pl_bsdpm.narc",
    [NARC_INDEX_FIELDDATA__TORNWORLD__TW_ARC] = "fielddata/tornworld/tw_arc.narc",
    [NARC_INDEX_FIELDDATA__TORNWORLD__TW_ARC_ATTR] = "fielddata/tornworld/tw_arc_attr.narc",
    [NARC_INDEX_DATA__TW_ARC_ETC] = "data/tw_arc_etc.narc",
    [NARC_INDEX_SCRATCH_OFF_CARDS] = "resource/eng/scratch/scratch.narc",
    [NARC_INDEX_PARTICLEDATA__PL_POKELIST__POKELIST_PARTICLE] = "particledata/pl_pokelist/pokelist_particle.narc",
    [NARC_INDEX_GRAPHIC__WIFI_LOBBY_OTHER] = "graphic/wifi_lobby_other.narc",
    [NARC_INDEX_GRAPHIC__FOOTPRINT_BOARD] = "graphic/footprint_board.narc",
    [NARC_INDEX_APPLICATION__ZUKANLIST__ZKN_DATA__ZUKAN_ENC_PLATINUM] = "application/zukanlist/zkn_data/zukan_enc_platinum.narc",
    [NARC_INDEX_APPLICATION__BUCKET__BALLSLOW_DATA] = "application/bucket/ballslow_data.narc",
    [NARC_INDEX_PARTICLEDATA__PL_ETC__PL_ETC_PARTICLE] = "particledata/pl_etc/pl_etc_particle.narc",
    [NARC_INDEX_RESOURCE__ENG__PMS_AIKOTOBA__PMS_AIKOTOBA] = "resource/eng/pms_aikotoba/pms_aikotoba.narc",
    [NARC_INDEX_GRAPHIC__UNIONOBJ2D_ONLYFRONT] = "graphic/unionobj2d_onlyfront.narc",
    [NARC_INDEX_GRAPHIC__LIBRARY_TV] = "graphic/library_tv.narc",
    [NARC_INDEX_APPLICATION__ZUKANLIST__ZKN_DATA__ZUKAN_DATA_GIRA] = "application/zukanlist/zkn_data/zukan_data_gira.narc",
    [NARC_INDEX_BATTLE__GRAPHIC__BATTLE_STAGE] = "battle/graphic/battle_stage.narc",
    [NARC_INDEX_BATTLE__GRAPHIC__MON_STREAM] = "battle/graphic/mon_stream.narc",
};

#ifdef SDK_PORT
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>

#include "port/archive_members.h"
#include "port/live_reload.h"
#include "port/narc_resident.h"
#include "port/sim_config_prj.h"

/*
 * Resident archives: opening an archive maps it (or reads an owned copy on
 * Windows, and for the reloadable debug archives everywhere), parses the
 * member table once, and keeps that generation for the process. Handles and
 * in-flight index-pair reads pin the generation they started with, so a
 * reload can publish fresh bytes without pulling them out from under anyone.
 *
 * Bad content stops here rather than becoming an out-of-range copy. The
 * checked APIs log the archive, member and range and return failure without
 * touching the destination. The unchecked APIs have no way to say no, so
 * they turn the same failure into a controlled content error in every build,
 * release included.
 */

static NarcResidentIndex *sResidentEntries[sizeof(sNarcPaths) / sizeof(sNarcPaths[0])];

// The debug reload archives read an owned copy from their first load on every
// platform. A rebuild that truncates one of them in place would otherwise
// fault the next touch of a mapping, well before anyone presses reload.
// Every other archive keeps the mapping fast path where the platform has one,
// unless live reload is on: then the whole map generation reads owned copies
// too, for the same reason and at a cost only that setting pays. The build
// also replaces laid-out files by rename (tools/scripts/copy_pc_files.sh),
// so even a mapping keeps the bytes it started with.
static unsigned char sResidentSnapshots[sizeof(sNarcPaths) / sizeof(sNarcPaths[0])] = {
    [NARC_INDEX_FIELDDATA__SCRIPT__SCR_SEQ] = 1,
    [NARC_INDEX_MSGDATA__PL_MSG] = 1,
};
static NarcResidentCache sResidentCache;
static pthread_once_t sResidentCacheOnce = PTHREAD_ONCE_INIT;

static void InitResidentCache(void)
{
    const char *forceHeap = getenv("SIM_NARC_FORCE_HEAP");
    if (SIM_Config_prj_LiveReload()) {
        int count;
        const int *ids = LiveReload_ArchiveIDs(&count);
        for (int i = 0; i < count; i++) {
            sResidentSnapshots[ids[i]] = 1;
        }
    }
    NarcResidentCache_Init(&sResidentCache, sNarcPaths, sResidentSnapshots, sResidentEntries,
        sizeof(sResidentEntries) / sizeof(sResidentEntries[0]),
        forceHeap != NULL && forceHeap[0] == '1');
}

static NarcResidentCache *ResidentCache(void)
{
    pthread_once(&sResidentCacheOnce, InitResidentCache);
    return &sResidentCache;
}

NarcResidentCache *NARC_ResidentCache(void)
{
    return ResidentCache();
}

const char *NARC_Path(enum NarcID narcID)
{
    return narcID >= 0 && (size_t)narcID < sizeof(sNarcPaths) / sizeof(sNarcPaths[0])
        ? sNarcPaths[narcID] : NULL;
}

static __attribute__((noreturn)) void NARC_ContentError(const char *error)
{
    fprintf(stderr, "[narc] content error: %s\n", error);
    fflush(stderr);
    abort();
}

static BOOL NARC_LogFailure(const char *error)
{
    fprintf(stderr, "[narc] %s\n", error);
    return FALSE;
}

static NarcResidentIndex *AcquireOrDie(enum NarcID narcID)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = NarcResidentCache_Acquire(ResidentCache(), narcID, error, sizeof(error));
    if (index == NULL) {
        NARC_ContentError(error);
    }
    return index;
}

static NarcResidentIndex *HandleIndex(const NARC *narc, char *error, size_t errorSize)
{
    if (narc == NULL || narc->residentIndex == NULL) {
        snprintf(error, errorSize, "archive handle is not open");
        return NULL;
    }
    return (NarcResidentIndex *)(uintptr_t)narc->residentIndex;
}

static void *AllocReadPinned(NarcResidentIndex *index, long long memberIndex, enum HeapID heapID,
    long long offset, long long bytesToRead, BOOL allocAtEnd, u32 *wholeSize, BOOL checked, BOOL *ok)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    uint32_t size, whole;
    void *dest;

    *ok = FALSE;
    if (!NarcResident_MemberRange(index, memberIndex, offset, bytesToRead, 1, &size, NULL, error, sizeof(error))
        || !NarcResident_MemberSize(index, memberIndex, &whole, error, sizeof(error))) {
        if (checked) {
            NARC_LogFailure(error);
            return NULL;
        }
        NARC_ContentError(error);
    }
    if (wholeSize != NULL) {
        *wholeSize = whole;
    }
    // An empty member still gets a buffer the caller can free.
    dest = allocAtEnd ? Heap_AllocAtEnd(heapID, size != 0 ? size : 1)
                      : Heap_Alloc(heapID, size != 0 ? size : 1);
    if (dest == NULL) {
        return NULL;
    }
    if (!NarcResident_ReadMember(index, memberIndex, offset, bytesToRead, 1, dest, size,
            NULL, NULL, error, sizeof(error))) {
        Heap_Free(dest);
        NARC_ContentError(error);
    }
    *ok = TRUE;
    return dest;
}

BOOL NARC_TryReadMemberByIndexPair(void *dest, u32 destCapacity, enum NarcID narcID, int memberIndex,
    int offset, int bytesToRead)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = NarcResidentCache_Acquire(ResidentCache(), narcID, error, sizeof(error));
    BOOL ok;

    if (index == NULL) {
        return NARC_LogFailure(error);
    }
    ok = NarcResident_ReadMember(index, memberIndex, offset, bytesToRead, 1, dest, destCapacity,
        NULL, NULL, error, sizeof(error)) != 0;
    NarcResident_Release(index);
    return ok ? TRUE : NARC_LogFailure(error);
}

BOOL NARC_TryReadWholeMemberByIndexPair(void *dest, u32 destCapacity, enum NarcID narcID, int memberIndex)
{
    return NARC_TryReadMemberByIndexPair(dest, destCapacity, narcID, memberIndex, 0, 0);
}

BOOL NARC_TryGetMemberSizeByIndexPair(enum NarcID narcID, int memberIndex, u32 *size)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = NarcResidentCache_Acquire(ResidentCache(), narcID, error, sizeof(error));
    BOOL ok;

    if (index == NULL) {
        return NARC_LogFailure(error);
    }
    ok = NarcResident_MemberSize(index, memberIndex, size, error, sizeof(error)) != 0;
    NarcResident_Release(index);
    return ok ? TRUE : NARC_LogFailure(error);
}

BOOL NARC_TryGetFileCountByIndexPair(enum NarcID narcID, u32 *count)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = NarcResidentCache_Acquire(ResidentCache(), narcID, error, sizeof(error));

    if (index == NULL) {
        return NARC_LogFailure(error);
    }
    *count = index->memberCount;
    NarcResident_Release(index);
    return TRUE;
}

BOOL NARC_TryAllocAndReadWholeMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID,
    void **dest, u32 *size)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index;
    BOOL ok = FALSE;

    *dest = NULL;
    *size = 0;
    index = NarcResidentCache_Acquire(ResidentCache(), narcID, error, sizeof(error));
    if (index == NULL) {
        return NARC_LogFailure(error);
    }
    *dest = AllocReadPinned(index, memberIndex, heapID, 0, 0, FALSE, size, TRUE, &ok);
    NarcResident_Release(index);
    if (*dest == NULL) {
        *size = 0;
        return FALSE;
    }
    return ok;
}

void NARC_ReadWholeMemberByIndexPairWithCapacity(void *dest, u32 destCapacity, enum NarcID narcID, int memberIndex)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = AcquireOrDie(narcID);
    int ok = NarcResident_ReadMember(index, memberIndex, 0, 0, 1, dest, destCapacity,
        NULL, NULL, error, sizeof(error));
    NarcResident_Release(index);
    if (!ok) {
        NARC_ContentError(error);
    }
}

void NARC_ReadWholeMemberByIndexPair(void *dest, enum NarcID narcID, int memberIndex)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = AcquireOrDie(narcID);
    int ok = NarcResident_ReadMember(index, memberIndex, 0, 0, 1, dest, -1, NULL, NULL, error, sizeof(error));
    NarcResident_Release(index);
    if (!ok) {
        NARC_ContentError(error);
    }
}

void *NARC_AllocAndReadWholeMemberWithSize(enum NarcID narcID, int memberIndex, enum HeapID heapID,
    BOOL allocAtEnd, u32 *size)
{
    NarcResidentIndex *index = AcquireOrDie(narcID);
    BOOL ok;
    void *dest = AllocReadPinned(index, memberIndex, heapID, 0, 0, allocAtEnd, size, FALSE, &ok);
    NarcResident_Release(index);
    return dest;
}

void *NARC_AllocAndReadWholeMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID)
{
    return NARC_AllocAndReadWholeMemberWithSize(narcID, memberIndex, heapID, FALSE, NULL);
}

void *NARC_AllocAtEndAndReadWholeMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID)
{
    return NARC_AllocAndReadWholeMemberWithSize(narcID, memberIndex, heapID, TRUE, NULL);
}

void NARC_ReadFromMemberByIndexPair(void *dest, enum NarcID narcID, int memberIndex, int offset, int bytesToRead)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = AcquireOrDie(narcID);
    int ok = NarcResident_ReadMember(index, memberIndex, offset, bytesToRead, 1, dest, -1,
        NULL, NULL, error, sizeof(error));
    NarcResident_Release(index);
    if (!ok) {
        NARC_ContentError(error);
    }
}

static void *AllocFromMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID,
    int offset, int bytesToRead, BOOL allocAtEnd)
{
    NarcResidentIndex *index = AcquireOrDie(narcID);
    BOOL ok;
    void *dest = AllocReadPinned(index, memberIndex, heapID, offset, bytesToRead, allocAtEnd, NULL, FALSE, &ok);
    NarcResident_Release(index);
    return dest;
}

void *NARC_AllocAndReadFromMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID, int offset, int bytesToRead)
{
    return AllocFromMemberByIndexPair(narcID, memberIndex, heapID, offset, bytesToRead, FALSE);
}

void *NARC_AllocAtEndAndReadFromMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID, int offset, int bytesToRead)
{
    return AllocFromMemberByIndexPair(narcID, memberIndex, heapID, offset, bytesToRead, TRUE);
}

u32 NARC_GetMemberSizeByIndexPair(enum NarcID narcID, int memberIndex)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = AcquireOrDie(narcID);
    uint32_t size = 0;
    int ok = NarcResident_MemberSize(index, memberIndex, &size, error, sizeof(error));
    NarcResident_Release(index);
    if (!ok) {
        NARC_ContentError(error);
    }
    return size;
}

u16 NARC_GetMemberCountByIndexPair(enum NarcID narcID)
{
    u32 count;
    // An archive that can't be read has no valid members.
    return NARC_TryGetFileCountByIndexPair(narcID, &count) ? (u16)count : 0;
}

NARC *NARC_ctor(enum NarcID narcID, enum HeapID heapID)
{
    NARC *narc = Heap_Alloc(heapID, sizeof(*narc));
    if (narc != NULL) {
        // The handle owns this pin until NARC_dtor, so it reads one consistent
        // generation even when a reload publishes another one meanwhile.
        NarcResidentIndex *index = AcquireOrDie(narcID);
        memset(narc, 0, sizeof(*narc));
        narc->fatbStart = index->fatbStart;
        narc->fimgStart = index->fimgStart;
        narc->residentIndex = index;
        narc->numFiles = (u16)index->memberCount;
    }
    return narc;
}

void NARC_dtor(NARC *narc)
{
    if (narc == NULL) {
        return;
    }
    NarcResident_Release((NarcResidentIndex *)(uintptr_t)narc->residentIndex);
    Heap_Free(narc);
}

BOOL NARC_ReadMemberAt(const NARC *narc, u32 memberIndex, u32 offset, u32 size, void *dest)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));

    if (index == NULL
        || !NarcResident_ReadMember(index, memberIndex, offset, size, 0, dest, size,
               NULL, NULL, error, sizeof(error))) {
        return NARC_LogFailure(error);
    }
    return TRUE;
}

BOOL NARC_TryReadWholeMember(NARC *narc, u32 memberIndex, void *dest, u32 destCapacity)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));
    uint32_t end;

    if (index == NULL
        || !NarcResident_ReadMember(index, memberIndex, 0, 0, 1, dest, destCapacity,
               NULL, &end, error, sizeof(error))) {
        return NARC_LogFailure(error);
    }
    narc->cursor = end;
    return TRUE;
}

BOOL NARC_TryReadFile(NARC *narc, u32 bytesToRead, void *dest, u32 destCapacity)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));

    if (index == NULL
        || !NarcResident_ReadStream(index, narc->cursor, bytesToRead, dest, destCapacity,
               error, sizeof(error))) {
        return NARC_LogFailure(error);
    }
    narc->cursor += bytesToRead;
    return TRUE;
}

BOOL NARC_TrySeek(NARC *narc, u32 offset)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));
    uint32_t cursor;

    if (index == NULL || !NarcResident_Seek(index, narc->cursor, offset, &cursor, error, sizeof(error))) {
        return NARC_LogFailure(error);
    }
    narc->cursor = cursor;
    return TRUE;
}

void *NARC_AllocAndReadWholeMember(NARC *narc, u32 memberIndex, enum HeapID heapID)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));
    uint32_t end;
    BOOL ok;
    void *dest;

    if (index == NULL) {
        NARC_ContentError(error);
    }
    if (!NarcResident_MemberRange(index, memberIndex, 0, 0, 1, NULL, &end, error, sizeof(error))) {
        NARC_ContentError(error);
    }
    dest = AllocReadPinned(index, memberIndex, heapID, 0, 0, FALSE, NULL, FALSE, &ok);
    narc->cursor = end;
    return dest;
}

void NARC_ReadWholeMember(NARC *narc, u32 memberIndex, void *dest)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));
    uint32_t end;

    if (index == NULL
        || !NarcResident_ReadMember(index, memberIndex, 0, 0, 1, dest, -1, NULL, &end, error, sizeof(error))) {
        NARC_ContentError(error);
    }
    narc->cursor = end;
}

u32 NARC_GetMemberSize(NARC *narc, u32 memberIndex)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));
    uint32_t size = 0;

    if (index == NULL || !NarcResident_MemberSize(index, memberIndex, &size, error, sizeof(error))) {
        NARC_ContentError(error);
    }
    return size;
}

void NARC_ReadFromMember(NARC *narc, u32 memberIndex, u32 offset, u32 bytesToRead, void *dest)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));
    uint32_t end;

    // This API always took an exact count: zero bytes reads nothing here,
    // unlike the index-pair form, where zero means the rest of the member.
    if (index == NULL
        || !NarcResident_ReadMember(index, memberIndex, offset, bytesToRead, 0, dest, -1,
               NULL, &end, error, sizeof(error))) {
        NARC_ContentError(error);
    }
    narc->cursor = end;
}

/*
 * The cursor is a validated archive stream, not a member reader. The land
 * loader positions it with a member read and then walks terrain, props, the
 * model and collision in sequence, so the stream is bounded by the whole
 * archive rather than by whichever member the cursor came from.
 */
void NARC_ReadFile(NARC *narc, u32 bytesToRead, void *dest)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));

    if (index == NULL
        || !NarcResident_ReadStream(index, narc->cursor, bytesToRead, dest, -1, error, sizeof(error))) {
        NARC_ContentError(error);
    }
    narc->cursor += bytesToRead;
}

void NARC_Seek(NARC *narc, u32 offset)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));
    uint32_t cursor;

    if (index == NULL || !NarcResident_Seek(index, narc->cursor, offset, &cursor, error, sizeof(error))) {
        NARC_ContentError(error);
    }
    narc->cursor = cursor;
}

u32 NARC_GetCursor(const NARC *narc)
{
    return narc->cursor;
}

void NARC_SetCursor(NARC *narc, u32 offset)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));

    if (index == NULL || !NarcResident_CheckCursor(index, offset, error, sizeof(error))) {
        NARC_ContentError(error);
    }
    narc->cursor = offset;
}

u16 NARC_GetFileCount(NARC *narc)
{
    return narc->numFiles;
}

BOOL NARC_MemberView(const NARC *narc, u32 memberIndex, const u8 **bytes, u32 *size)
{
    char error[NARC_RESIDENT_ERROR_SIZE];
    NarcResidentIndex *index = HandleIndex(narc, error, sizeof(error));
    if (index == NULL || !NarcResident_MemberView(index, memberIndex, bytes, size, error, sizeof(error))) {
        return NARC_LogFailure(error);
    }
    return TRUE;
}

BOOL NARC_ReloadDebugScriptArchives(u32 scriptMember, u32 textBank, u32 *scriptBytes, u32 *textBytes)
{
    char error[NARC_RESIDENT_ERROR_SIZE];

    if (!NarcResidentCache_ReloadPair(ResidentCache(),
            NARC_INDEX_FIELDDATA__SCRIPT__SCR_SEQ, scriptMember, ScriptMember_Validate,
            NARC_INDEX_MSGDATA__PL_MSG, textBank, MessageMember_Validate,
            scriptBytes, textBytes, error, sizeof(error))) {
        return NARC_LogFailure(error);
    }
    return TRUE;
}
#else
static void ReadFromNarcMemberByPathAndIndex(void *dest, const char *path, int memberIndex, int offset, int bytesToRead);

static void ReadFromNarcMemberByPathAndIndex(void *dest, const char *path, int memberIndex, int offset, int bytesToRead)
{
    FSFile file;
    u32 btafStart = 0;
    u32 btnfStart = 0;
    u32 gmifStart = 0;
    u32 chunkSize = 0;
    u32 fileStart = 0;
    u32 fileEnd = 0;
    u16 fileCount = 0;

    FS_InitFile(&file);
    FS_OpenFile(&file, path);
    FS_SeekFile(&file, 12, FS_SEEK_SET);
    FS_ReadFile(&file, &btafStart, 2);

    btnfStart = btafStart;

    FS_SeekFile(&file, btnfStart + 4, FS_SEEK_SET);
    FS_ReadFile(&file, &btafStart, 4);
    FS_ReadFile(&file, &fileCount, 2);

    GF_ASSERT(fileCount > memberIndex);

    gmifStart = btnfStart + btafStart;

    FS_SeekFile(&file, gmifStart + 4, FS_SEEK_SET);
    FS_ReadFile(&file, &btafStart, 4);

    chunkSize = gmifStart + btafStart;

    FS_SeekFile(&file, btnfStart + 12 + memberIndex * 8, FS_SEEK_SET);
    FS_ReadFile(&file, &fileStart, 4);
    FS_ReadFile(&file, &fileEnd, 4);
    FS_SeekFile(&file, chunkSize + 8 + fileStart + offset, FS_SEEK_SET);

    if (bytesToRead) {
        btafStart = bytesToRead;
    } else {
        btafStart = fileEnd - fileStart;
    }

    GF_ASSERT(btafStart != 0);

    FS_ReadFile(&file, dest, btafStart);
    FS_CloseFile(&file);
}

static void *AllocAndReadFromNarcMemberByPathAndIndex(const char *path, int memberIndex, enum HeapID heapID, int offset, int bytesToRead, BOOL allocAtEnd)
{
    FSFile file;
    u32 btafStart = 0;
    u32 btnfStart = 0;
    u32 gmifStart = 0;
    u32 chunkSize = 0;
    u32 fileStart = 0;
    u32 fileEnd = 0;
    void *dest;
    u16 fileCount = 0;

    FS_InitFile(&file);
    FS_OpenFile(&file, path);
    FS_SeekFile(&file, 12, FS_SEEK_SET);
    FS_ReadFile(&file, &btafStart, 2);

    btnfStart = btafStart;

    FS_SeekFile(&file, btnfStart + 4, FS_SEEK_SET);
    FS_ReadFile(&file, &btafStart, 4);
    FS_ReadFile(&file, &fileCount, 2);

    GF_ASSERT(fileCount > memberIndex);

    gmifStart = btnfStart + btafStart;

    FS_SeekFile(&file, gmifStart + 4, FS_SEEK_SET);
    FS_ReadFile(&file, &btafStart, 4);

    chunkSize = gmifStart + btafStart;

    FS_SeekFile(&file, btnfStart + 12 + memberIndex * 8, FS_SEEK_SET);
    FS_ReadFile(&file, &fileStart, 4);
    FS_ReadFile(&file, &fileEnd, 4);
    FS_SeekFile(&file, chunkSize + 8 + fileStart + offset, FS_SEEK_SET);

    if (bytesToRead) {
        btafStart = bytesToRead;
    } else {
        btafStart = fileEnd - fileStart;
    }

    GF_ASSERT(btafStart != 0);

    if (allocAtEnd == 0) {
        dest = Heap_Alloc(heapID, btafStart);
    } else {
        dest = Heap_AllocAtEnd(heapID, btafStart);
    }

    FS_ReadFile(&file, dest, btafStart);
    FS_CloseFile(&file);

    return dest;
}

void NARC_ReadWholeMemberByIndexPair(void *dest, enum NarcID narcID, int memberIndex)
{
    ReadFromNarcMemberByPathAndIndex(dest, sNarcPaths[narcID], memberIndex, 0, 0);
}

void *NARC_AllocAndReadWholeMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID)
{
    return AllocAndReadFromNarcMemberByPathAndIndex(sNarcPaths[narcID], memberIndex, heapID, 0, 0, FALSE);
}

void *NARC_AllocAtEndAndReadWholeMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID)
{
    return AllocAndReadFromNarcMemberByPathAndIndex(sNarcPaths[narcID], memberIndex, heapID, 0, 0, TRUE);
}

void NARC_ReadFromMemberByIndexPair(void *dest, enum NarcID narcID, int memberIndex, int offset, int bytesToRead)
{
    ReadFromNarcMemberByPathAndIndex(dest, sNarcPaths[narcID], memberIndex, offset, bytesToRead);
}

void *NARC_AllocAndReadFromMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID, int offset, int bytesToRead)
{
    return AllocAndReadFromNarcMemberByPathAndIndex(sNarcPaths[narcID], memberIndex, heapID, offset, bytesToRead, FALSE);
}

void *NARC_AllocAtEndAndReadFromMemberByIndexPair(enum NarcID narcID, int memberIndex, enum HeapID heapID, int offset, int bytesToRead)
{
    return AllocAndReadFromNarcMemberByPathAndIndex(sNarcPaths[narcID], memberIndex, heapID, offset, bytesToRead, TRUE);
}

u32 NARC_GetMemberSizeByIndexPair(enum NarcID narcID, int memberIndex)
{
    FSFile file;
    u32 chunkSize = 0;
    u32 btafStart = 0;
    u32 btnfStart = 0;
    u32 gmifStart = 0;
    u32 fileStart = 0;
    u32 fileEnd = 0;
    u16 fileCount = 0;

    FS_InitFile(&file);
    FS_OpenFile(&file, sNarcPaths[narcID]);
    FS_SeekFile(&file, 12, FS_SEEK_SET);
    FS_ReadFile(&file, &chunkSize, 2);

    btafStart = chunkSize;

    FS_SeekFile(&file, btafStart + 4, FS_SEEK_SET);
    FS_ReadFile(&file, &chunkSize, 4);
    FS_ReadFile(&file, &fileCount, 2);

    GF_ASSERT(fileCount > memberIndex);

    btnfStart = btafStart + chunkSize;

    FS_SeekFile(&file, btnfStart + 4, FS_SEEK_SET);
    FS_ReadFile(&file, &chunkSize, 4);

    gmifStart = btnfStart + chunkSize;

    FS_SeekFile(&file, btafStart + 12 + memberIndex * 8, FS_SEEK_SET);
    FS_ReadFile(&file, &fileStart, 4);
    FS_ReadFile(&file, &fileEnd, 4);
    FS_SeekFile(&file, gmifStart + 8 + fileStart, FS_SEEK_SET);

    chunkSize = fileEnd - fileStart;

    GF_ASSERT(chunkSize != 0);
    // Bug: file is never closed!
    #ifdef SDK_PORT
    FS_CloseFile(&file);
    #endif

    return chunkSize;
}

NARC *NARC_ctor(enum NarcID narcID, enum HeapID heapID)
{
    NARC *narc = Heap_Alloc(heapID, sizeof(NARC));

    if (narc) {
        u32 btnfStart;
        u32 chunkSize;

        narc->fatbStart = 0;

        FS_InitFile(&narc->file);
        FS_OpenFile(&narc->file, sNarcPaths[narcID]);
        FS_SeekFile(&narc->file, 12, FS_SEEK_SET);
        FS_ReadFile(&narc->file, &(narc->fatbStart), 2);
        FS_SeekFile(&narc->file, narc->fatbStart + 4, FS_SEEK_SET);
        FS_ReadFile(&narc->file, &chunkSize, 4);
        FS_ReadFile(&narc->file, &(narc->numFiles), 2);

        btnfStart = narc->fatbStart + chunkSize;

        FS_SeekFile(&narc->file, btnfStart + 4, FS_SEEK_SET);
        FS_ReadFile(&narc->file, &chunkSize, 4);

        narc->fimgStart = btnfStart + chunkSize;
    }

    return narc;
}

void NARC_dtor(NARC *param0)
{
    FS_CloseFile(&(param0->file));
    Heap_Free(param0);
}

void *NARC_AllocAndReadWholeMember(NARC *narc, u32 memberIndex, enum HeapID heapID)
{
    u32 fileStart;
    u32 fileEnd;
    void *dest;

    GF_ASSERT(narc->numFiles > memberIndex);

    FS_SeekFile(&narc->file, narc->fatbStart + 12 + memberIndex * 8, FS_SEEK_SET);
    FS_ReadFile(&narc->file, &fileStart, 4);
    FS_ReadFile(&narc->file, &fileEnd, 4);
    FS_SeekFile(&narc->file, narc->fimgStart + 8 + fileStart, FS_SEEK_SET);

    dest = Heap_Alloc(heapID, fileEnd - fileStart);

    if (dest) {
        FS_ReadFile(&narc->file, dest, fileEnd - fileStart);
    }

    return dest;
}

void NARC_ReadWholeMember(NARC *narc, u32 memberIndex, void *dest)
{
    u32 fileStart;
    u32 fileEnd;

    GF_ASSERT(narc->numFiles > memberIndex);

    FS_SeekFile(&narc->file, narc->fatbStart + 12 + memberIndex * 8, FS_SEEK_SET);
    FS_ReadFile(&narc->file, &fileStart, 4);
    FS_ReadFile(&narc->file, &fileEnd, 4);
    FS_SeekFile(&narc->file, narc->fimgStart + 8 + fileStart, FS_SEEK_SET);
    FS_ReadFile(&narc->file, dest, fileEnd - fileStart);
}

u32 NARC_GetMemberSize(NARC *narc, u32 memberIndex)
{
    u32 fileStart;
    u32 fileEnd;

    GF_ASSERT(narc->numFiles > memberIndex);

    FS_SeekFile(&narc->file, narc->fatbStart + 12 + memberIndex * 8, FS_SEEK_SET);
    FS_ReadFile(&narc->file, &fileStart, 4);
    FS_ReadFile(&narc->file, &fileEnd, 4);

    return fileEnd - fileStart;
}

void NARC_ReadFromMember(NARC *narc, u32 memberIndex, u32 offset, u32 bytesToRead, void *dest)
{
    u32 fileStart;

    GF_ASSERT(narc->numFiles > memberIndex);

    FS_SeekFile(&narc->file, narc->fatbStart + 12 + memberIndex * 8, FS_SEEK_SET);
    FS_ReadFile(&narc->file, &fileStart, 4);
    FS_SeekFile(&narc->file, narc->fimgStart + 8 + fileStart + offset, FS_SEEK_SET);
    FS_ReadFile(&narc->file, dest, bytesToRead);
}

void NARC_ReadFile(NARC *narc, u32 bytesToRead, void *dest)
{
    FS_ReadFile(&narc->file, dest, bytesToRead);
}

void NARC_Seek(NARC *narc, u32 offset)
{
    FS_SeekFile(&narc->file, offset, FS_SEEK_CUR);
}

u32 NARC_GetCursor(const NARC *narc)
{
    return narc->file.prop.file.pos;
}

void NARC_SetCursor(NARC *narc, u32 offset)
{
    FS_SeekFile(&narc->file, offset, FS_SEEK_SET);
}

u16 NARC_GetFileCount(NARC *narc)
{
    return narc->numFiles;
}

BOOL NARC_MemberView(const NARC *narc, u32 memberIndex, const u8 **bytes, u32 *size)
{
    (void)narc; (void)memberIndex; *bytes = NULL; *size = 0; return FALSE;
}

BOOL NARC_ReloadDebugScriptArchives(u32 scriptMember, u32 textBank, u32 *scriptBytes, u32 *textBytes)
{
    (void)scriptMember; (void)textBank; (void)scriptBytes; (void)textBytes;
    return FALSE; // the resident cache only exists on the port
}

u16 NARC_GetMemberCountByIndexPair(enum NarcID narcID)
{
    FSFile file;
    u16 fatbStart = 0;
    u16 fileCount = 0;
    FS_InitFile(&file);
    FS_OpenFile(&file, sNarcPaths[narcID]);
    FS_SeekFile(&file, 12, FS_SEEK_SET);
    FS_ReadFile(&file, &fatbStart, 2);
    FS_SeekFile(&file, fatbStart + 8, FS_SEEK_SET);
    FS_ReadFile(&file, &fileCount, 2);
    FS_CloseFile(&file);
    return fileCount;
}

#endif // SDK_PORT
