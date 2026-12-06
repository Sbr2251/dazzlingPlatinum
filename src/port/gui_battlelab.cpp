#include <nitro.h>
#include <simulator/sim.h>
#include <simulator/sim_gui.hpp>
#include <simulator/imgui/imgui.hpp>

#include <algorithm>
#include <ctype.h>
#include <dirent.h>
#include <stdio.h>
#include <string.h>
#include <string>
#include <vector>

#include "sim_gui_prj.hpp"

extern "C" {
#include "constants/species.h"
#include "generated/items.h"
#include "generated/moves.h"
#include "headless_names.h"
#include "pokemon_mega_data.h"
#include "port/headless_battle.h"
}

// Battle Lab:
//   - Custom Battle tab: pick any player/opponent species (all 608 incl. Gen 6),
//     level, form, shiny, held item (with 1-click Mega Stone / Start-as-Mega
//     shortcuts), and default or custom 4-move movesets; launches immediately
//     with your real party & bag backed up and restored after the battle.
//   - Preset Specs tab: launches any JSON spec in battle_specs/ (tools/battle/specs).
namespace SIM::GUI {

static char sBattleLabStatus[256] = "Configure a custom battle or pick a preset spec (must be in the field).";
static char sSpecDir[64] = "battle_specs";

static bool CaseInsensitiveContains(const char *haystack, const char *needle) {
    if (!needle || !needle[0]) return true;
    size_t nlen = strlen(needle);
    for (const char *p = haystack; *p; p++) {
        size_t i = 0;
        while (i < nlen && p[i] && tolower((unsigned char)p[i]) == tolower((unsigned char)needle[i])) {
            i++;
        }
        if (i == nlen) return true;
    }
    return false;
}

static std::string PrettyConst(const char *sym, const char *prefix) {
    if (!sym) return "None";
    size_t plen = strlen(prefix);
    const char *s = (strncmp(sym, prefix, plen) == 0) ? (sym + plen) : sym;
    std::string out;
    out.reserve(strlen(s));
    bool cap = true;
    for (const char *p = s; *p; p++) {
        if (*p == '_') {
            out.push_back(' ');
            cap = true;
        } else {
            out.push_back(cap ? (char)toupper((unsigned char)*p) : (char)tolower((unsigned char)*p));
            cap = false;
        }
    }
    return out;
}

static bool SpeciesHasMega(int speciesId) {
    for (int i = 0; i < sMegaEvolutionTableSize; i++) {
        if (sMegaEvolutionTable[i].baseSpecies == speciesId) return true;
    }
    return false;
}

struct LabMon {
    int speciesId;
    int level;
    int form;
    int heldItemId;
    bool shiny;
    bool useDefaultMoves;
    int moves[4];
    int speciesFilterMode; // 0 = All, 1 = Gen 6, 2 = Mega-capable
    char speciesSearch[48];
    char itemSearch[48];
    char moveSearch[4][48];
};

static LabMon MakeDefaultMon(int speciesId, int heldItemId = ITEM_NONE) {
    LabMon m = {};
    m.speciesId = speciesId;
    m.level = 50;
    m.form = 0;
    m.heldItemId = heldItemId;
    m.shiny = false;
    m.useDefaultMoves = true;
    m.moves[0] = MOVE_TACKLE;
    m.moves[1] = MOVE_NONE;
    m.moves[2] = MOVE_NONE;
    m.moves[3] = MOVE_NONE;
    m.speciesFilterMode = 0;
    return m;
}

static int sBattleMode = 0; // 0 = Wild, 1 = Trainer, 2 = Double
static bool sKeyStone = true;
static bool sInitialized = false;
static LabMon sPlayerMons[2];
static LabMon sOppMons[2];

// Sorted lookup views built once from kHeadless*
struct NamedId {
    int id;
    const char *sym;
    std::string label;
};

static std::vector<NamedId> sSpeciesList;
static std::vector<NamedId> sItemList;
static std::vector<NamedId> sMoveList;

static void EnsureInit() {
    if (sInitialized) return;
    sInitialized = true;

    sSpeciesList.clear();
    for (int i = 0; i < kHeadlessSpeciesCount; i++) {
        int id = kHeadlessSpecies[i].id;
        if (id <= 0 || id == SPECIES_EGG || id == SPECIES_BAD_EGG) continue;
        std::string lbl = "#" + std::to_string(id) + " " + PrettyConst(kHeadlessSpecies[i].name, "SPECIES_");
        sSpeciesList.push_back({id, kHeadlessSpecies[i].name, lbl});
    }
    std::sort(sSpeciesList.begin(), sSpeciesList.end(), [](const NamedId &a, const NamedId &b) { return a.id < b.id; });

    sItemList.clear();
    sItemList.push_back({ITEM_NONE, "ITEM_NONE", "None"});
    for (int i = 0; i < kHeadlessItemsCount; i++) {
        int id = kHeadlessItems[i].id;
        if (id <= 0 || id >= MAX_ITEMS) continue;
        sItemList.push_back({id, kHeadlessItems[i].name, PrettyConst(kHeadlessItems[i].name, "ITEM_")});
    }
    std::sort(sItemList.begin() + 1, sItemList.end(), [](const NamedId &a, const NamedId &b) { return a.label < b.label; });

    sMoveList.clear();
    sMoveList.push_back({MOVE_NONE, "MOVE_NONE", "(Empty)"});
    for (int i = 0; i < kHeadlessMovesCount; i++) {
        int id = kHeadlessMoves[i].id;
        if (id <= 0 || id >= MAX_MOVES) continue;
        sMoveList.push_back({id, kHeadlessMoves[i].name, PrettyConst(kHeadlessMoves[i].name, "MOVE_")});
    }
    std::sort(sMoveList.begin() + 1, sMoveList.end(), [](const NamedId &a, const NamedId &b) { return a.label < b.label; });

    // Fun defaults: Greninja (holding Greninjite) vs Dragonite (holding Dragoninite)
    sPlayerMons[0] = MakeDefaultMon(SPECIES_GRENINJA, ITEM_GRENINJITE);
    sPlayerMons[1] = MakeDefaultMon(SPECIES_TALONFLAME, ITEM_NONE);
    sOppMons[0] = MakeDefaultMon(SPECIES_DRAGONITE, ITEM_DRAGONINITE);
    sOppMons[1] = MakeDefaultMon(SPECIES_SYLVEON, ITEM_NONE);
}

static const NamedId *FindById(const std::vector<NamedId> &list, int id) {
    for (const auto &e : list) {
        if (e.id == id) return &e;
    }
    return list.empty() ? nullptr : &list[0];
}

static void DrawSearchableCombo(const char *label, int *currentId, const std::vector<NamedId> &list,
                                char *searchBuf, size_t searchCap, int speciesFilterMode = 0) {
    const NamedId *cur = FindById(list, *currentId);
    const char *preview = cur ? cur->label.c_str() : "None";
    if (ImGui::BeginCombo(label, preview)) {
        ImGui::InputTextWithHint("##search", "Filter...", searchBuf, searchCap);
        ImGui::Separator();
        for (const auto &entry : list) {
            if (speciesFilterMode == 1 && (entry.id < SPECIES_CHESPIN || entry.id > SPECIES_VOLCANION)) {
                continue;
            }
            if (speciesFilterMode == 2 && !SpeciesHasMega(entry.id)) {
                continue;
            }
            if (!CaseInsensitiveContains(entry.label.c_str(), searchBuf)
                && !CaseInsensitiveContains(entry.sym, searchBuf)) {
                continue;
            }
            bool selected = (entry.id == *currentId);
            if (ImGui::Selectable(entry.label.c_str(), selected)) {
                *currentId = entry.id;
            }
            if (selected) {
                ImGui::SetItemDefaultFocus();
            }
        }
        ImGui::EndCombo();
    }
}

static void DrawMonEditor(const char *header, int uid, LabMon &m, bool isOpponent) {
    ImGui::PushID(uid);
    if (ImGui::CollapsingHeader(header, ImGuiTreeNodeFlags_DefaultOpen)) {
        // Quick species filter pills
        ImGui::Text("Filter:");
        ImGui::SameLine();
        if (ImGui::RadioButton("All", m.speciesFilterMode == 0)) m.speciesFilterMode = 0;
        ImGui::SameLine();
        if (ImGui::RadioButton("Gen 6", m.speciesFilterMode == 1)) m.speciesFilterMode = 1;
        ImGui::SameLine();
        if (ImGui::RadioButton("Megas", m.speciesFilterMode == 2)) m.speciesFilterMode = 2;

        int prevSpecies = m.speciesId;
        DrawSearchableCombo("Species", &m.speciesId, sSpeciesList, m.speciesSearch, sizeof(m.speciesSearch), m.speciesFilterMode);
        if (m.speciesId != prevSpecies) {
            m.form = 0;
        }

        ImGui::PushItemWidth(90.0f);
        ImGui::InputInt("Level", &m.level);
        if (m.level < 1) m.level = 1;
        if (m.level > 100) m.level = 100;
        ImGui::SameLine();
        ImGui::InputInt("Form", &m.form);
        if (m.form < 0) m.form = 0;
        if (m.form > 28) m.form = 28;
        ImGui::PopItemWidth();
        ImGui::SameLine();
        ImGui::Checkbox("Shiny", &m.shiny);

        DrawSearchableCombo("Held Item", &m.heldItemId, sItemList, m.itemSearch, sizeof(m.itemSearch));

        // 1-click Mega Stone / Start-as-Mega buttons for Mega-capable species
        bool firstMegaBtn = true;
        for (int i = 0; i < sMegaEvolutionTableSize; i++) {
            const MegaEvolutionData &md = sMegaEvolutionTable[i];
            if (md.baseSpecies != m.speciesId) continue;
            const char *stoneSym = Headless_NameOf(kHeadlessItems, kHeadlessItemsCount, md.requiredItem);
            std::string stoneName = PrettyConst(stoneSym, "ITEM_");
            if (!firstMegaBtn) ImGui::SameLine();
            firstMegaBtn = false;
            std::string btnLabel = "Equip " + stoneName + "##eq" + std::to_string(i);
            if (ImGui::Button(btnLabel.c_str())) {
                m.heldItemId = md.requiredItem;
                m.form = 0;
            }
            if (isOpponent) {
                ImGui::SameLine();
                std::string megaBtn = "Start Mega (f" + std::to_string(md.megaForm) + ")##sm" + std::to_string(i);
                if (ImGui::Button(megaBtn.c_str())) {
                    m.form = md.megaForm;
                }
            }
        }

        ImGui::Checkbox("Use default level-up moves", &m.useDefaultMoves);
        if (!m.useDefaultMoves) {
            for (int k = 0; k < 4; k++) {
                ImGui::PushID(k);
                char mlbl[16];
                snprintf(mlbl, sizeof(mlbl), "Move %d", k + 1);
                DrawSearchableCombo(mlbl, &m.moves[k], sMoveList, m.moveSearch[k], sizeof(m.moveSearch[k]));
                ImGui::PopID();
            }
        }
    }
    ImGui::PopID();
}

static std::string SerializeMonJson(const LabMon &m) {
    const char *spSym = Headless_NameOf(kHeadlessSpecies, kHeadlessSpeciesCount, m.speciesId);
    if (!spSym) spSym = "SPECIES_BULBASAUR";
    std::string out = "{\"species\":\"";
    out += spSym;
    out += "\",\"level\":";
    out += std::to_string(m.level);
    if (m.form != 0) {
        out += ",\"form\":";
        out += std::to_string(m.form);
    }
    if (m.shiny) {
        out += ",\"shiny\":true";
    }
    if (m.heldItemId != ITEM_NONE) {
        const char *itSym = Headless_NameOf(kHeadlessItems, kHeadlessItemsCount, m.heldItemId);
        if (itSym) {
            out += ",\"held_item\":\"";
            out += itSym;
            out += "\"";
        }
    }
    if (!m.useDefaultMoves) {
        std::vector<const char *> chosen;
        for (int k = 0; k < 4; k++) {
            if (m.moves[k] != MOVE_NONE) {
                const char *mvSym = Headless_NameOf(kHeadlessMoves, kHeadlessMovesCount, m.moves[k]);
                if (mvSym) chosen.push_back(mvSym);
            }
        }
        if (!chosen.empty()) {
            out += ",\"moves\":[";
            for (size_t i = 0; i < chosen.size(); i++) {
                if (i > 0) out += ",";
                out += "\"";
                out += chosen[i];
                out += "\"";
            }
            out += "]";
        }
    }
    out += "}";
    return out;
}

static void StartCustomBattle() {
    const char *modeStr = (sBattleMode == 1) ? "trainer" : (sBattleMode == 2) ? "double" : "wild";
    int nSlots = (sBattleMode == 2) ? 2 : 1;

    std::string json = "{\"cmd\":\"start_battle\",\"battle_type\":\"";
    json += modeStr;
    json += "\",\"key_stone\":";
    json += sKeyStone ? "true" : "false";
    json += ",\"player\":[";
    for (int i = 0; i < nSlots; i++) {
        if (i > 0) json += ",";
        json += SerializeMonJson(sPlayerMons[i]);
    }
    json += "],\"opponent\":[";
    for (int i = 0; i < nSlots; i++) {
        if (i > 0) json += ",";
        json += SerializeMonJson(sOppMons[i]);
    }
    json += "]}";

    char reply[512];
    HeadlessBattle_Start(json.c_str(), reply, sizeof(reply));
    snprintf(sBattleLabStatus, sizeof(sBattleLabStatus), "Custom battle -> %s", reply);
}

static void StartSpec(const char *fileName) {
    char cmd[1024];
    char reply[512];
    snprintf(cmd, sizeof(cmd), "{\"cmd\":\"start_battle\",\"spec_path\":\"%s/%s\"}", sSpecDir, fileName);
    HeadlessBattle_Start(cmd, reply, sizeof(reply));
    snprintf(sBattleLabStatus, sizeof(sBattleLabStatus), "%s -> %s", fileName, reply);
}

void BattleLabMain(bool *openState) {
    EnsureInit();
    ImGui::SetNextWindowSize(ImVec2(460, 560), ImGuiCond_FirstUseEver);
    ImGui::Begin("Battle Lab", openState);
    ImGui::TextWrapped("%s", sBattleLabStatus);
    ImGui::Separator();

    if (ImGui::BeginTabBar("BattleLabTabs")) {
        if (ImGui::BeginTabItem("Custom Battle")) {
            ImGui::Text("Mode:");
            ImGui::SameLine();
            if (ImGui::RadioButton("Wild", sBattleMode == 0)) sBattleMode = 0;
            ImGui::SameLine();
            if (ImGui::RadioButton("Trainer", sBattleMode == 1)) sBattleMode = 1;
            ImGui::SameLine();
            if (ImGui::RadioButton("Double", sBattleMode == 2)) sBattleMode = 2;
            ImGui::SameLine();
            ImGui::Checkbox("Key Stone", &sKeyStone);

            if (ImGui::Button("Start Custom Battle", ImVec2(170, 26))) {
                StartCustomBattle();
            }
            ImGui::SameLine();
            if (ImGui::Button("Swap Sides", ImVec2(100, 26))) {
                std::swap(sPlayerMons[0], sOppMons[0]);
                std::swap(sPlayerMons[1], sOppMons[1]);
            }

            ImGui::Separator();
            DrawMonEditor("Player Pokemon 1", 100, sPlayerMons[0], false);
            if (sBattleMode == 2) {
                DrawMonEditor("Player Pokemon 2", 101, sPlayerMons[1], false);
            }
            DrawMonEditor("Opponent Pokemon 1", 200, sOppMons[0], true);
            if (sBattleMode == 2) {
                DrawMonEditor("Opponent Pokemon 2", 201, sOppMons[1], true);
            }

            ImGui::Separator();
            ImGui::TextWrapped("Party & bag are restored when the battle ends. To Mega Evolve, equip a Mega Stone, keep Key Stone checked, and press L (Q) on the move menu.");
            ImGui::EndTabItem();
        }

        if (ImGui::BeginTabItem("Preset Specs")) {
            DIR *dir = opendir(sSpecDir);
            if (dir == nullptr) {
                snprintf(sSpecDir, sizeof(sSpecDir), "tools/battle/specs");
                dir = opendir(sSpecDir);
            }
            if (dir == nullptr) {
                ImGui::Text("No battle_specs/ directory next to the game.");
                ImGui::Text("Build copies tools/battle/specs/*.json there.");
            } else {
                bool any = false;
                struct dirent *ent;
                while ((ent = readdir(dir)) != nullptr) {
                    const char *name = ent->d_name;
                    size_t len = strlen(name);
                    if (len < 6 || strcmp(name + len - 5, ".json") != 0) {
                        continue;
                    }
                    any = true;
                    if (ImGui::Button(name)) {
                        StartSpec(name);
                    }
                }
                closedir(dir);
                if (!any) {
                    ImGui::Text("battle_specs/ is empty.");
                }
            }
            ImGui::EndTabItem();
        }

        ImGui::EndTabBar();
    }

    ImGui::End();
}

}
