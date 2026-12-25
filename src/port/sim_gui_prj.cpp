#include <nitro.h>
#include <stdio.h>
#include <simulator/sim.h>
#include <simulator/sim_gui.hpp>
#include <simulator/imgui/imgui.hpp>
#include "sim_gui_prj.hpp"
#include "port/debug_field.h"
#include "port/live_reload.h"
#include "port/sim_config_prj.h"

namespace SIM::GUI {

static bool sCreateMonOpen = false;
static bool sCreateItemOpen = false;
static bool sConfigPrjOpen = false;
static bool sCheatsOpen = false;
static bool sMapJumpOpen = false;
static bool sBattleEngineOpen = false;
static bool sBattleLabOpen = false;
static bool sMemoryOpen = false;

void PrjMain(bool * openState) {
    ImGui::Begin("pokeplatinum", openState);

    ImGui::Text("Git rev: %s", SIM_GetProjectGitHash());

    AppButton("Cheats", &sCheatsOpen, nullptr, CheatsMain);
    AppButton("Config", &sConfigPrjOpen, nullptr, ConfigPrjMain);
    AppButton("Gen Pokemon", &sCreateMonOpen, CreateMonInit, CreateMonMain);
    AppButton("Battle Engine", &sBattleEngineOpen, nullptr, BattleEngineMain);
    AppButton("Memory", &sMemoryOpen, nullptr, MemoryMain);
    AppButton("Gen Items", &sCreateItemOpen, CreateItemInit, CreateItemMain);

    if(DEBUG_GetFieldSystem() != nullptr) {
        AppButton("Jump to Map", &sMapJumpOpen, MapJumpInit, MapJumpMain);
    }

    // Battles launched without a field still have a live battle context.
    {
        BattleAdminWinStatus winStatus = DEBUG_WinCurrentBattleStatus();
        ImGui::BeginDisabled(winStatus != BATTLE_ADMIN_WIN_AVAILABLE);
        if (ImGui::Button("Win Current Battle", ImVec2(150, 22))) {
            winStatus = DEBUG_WinCurrentBattle();
        }
        ImGui::EndDisabled();
        switch (winStatus) {
        case BATTLE_ADMIN_WIN_AVAILABLE:
            break;
        case BATTLE_ADMIN_WIN_PENDING:
            ImGui::TextWrapped("Win queued. It lands as soon as the current move, animation or menu finishes, so close this menu if the game is paused.");
            break;
        case BATTLE_ADMIN_WIN_FINISHED:
            ImGui::TextDisabled("This battle already has a result.");
            break;
        case BATTLE_ADMIN_WIN_LINK:
            ImGui::TextDisabled("Not available in a network battle.");
            break;
        case BATTLE_ADMIN_WIN_PLAYBACK:
            ImGui::TextDisabled("Not available during a battle playback.");
            break;
        case BATTLE_ADMIN_WIN_NO_WINNER:
            ImGui::TextDisabled("Nobody wins this kind of encounter.");
            break;
        case BATTLE_ADMIN_WIN_NO_BATTLE:
        default:
            ImGui::TextDisabled("Not in a battle.");
            break;
        }
    }

    if (DEBUG_GetFieldSystem() != nullptr) {
        AppButton("Battle Lab", &sBattleLabOpen, nullptr, BattleLabMain);

        // Script hot-reload: after rebuilding the script/text targets with
        // ninja, re-read the current map's scripts and text bank from disk
        // without restarting. Refused while a script is running.
        static char sReloadMsg[256] = "";
        if (ImGui::Button("Reload Scripts", ImVec2(110, 20))) {
            DebugReloadResult r = DEBUG_ReloadMapScripts();
            if (r.scriptRunning) {
                snprintf(sReloadMsg, sizeof(sReloadMsg), "Reload deferred: a script is running.");
            } else if (r.ok) {
                snprintf(sReloadMsg, sizeof(sReloadMsg), "Reloaded map scripts (archive %u, %u bytes) and text bank %u (%u bytes).",
                         r.scriptArchive, r.scriptBytes, r.textBank, r.textBytes);
            } else {
                snprintf(sReloadMsg, sizeof(sReloadMsg), "Reload failed: script or text bank unreadable.");
            }
        }
        if (sReloadMsg[0]) ImGui::TextWrapped("%s", sReloadMsg);

        // Live reload: maps, cameras, scripts and text as one generation,
        // with the field rebuilt in place when this map is affected. The
        // button only asks; the game thread does it at the next good moment.
        if (ImGui::Button("Reload Map", ImVec2(110, 20))) {
            LiveReload_Request();
        }
        ImGui::SameLine();
        {
            bool live = SIM_Config_prj_GetConfig()->liveReload != FALSE;
            if (ImGui::Checkbox("Live reload", &live)) {
                SIM_Config_prj_GetConfig()->liveReload = live ? TRUE : FALSE;
                SIM_Config_prj_SaveConfigFile(SIM_Config_prj_GetConfig());
            }
        }
        ImGui::TextDisabled("Cmd+R (Ctrl+R elsewhere) does the same. tools/dazzling/live.py watch rebuilds the data for you.");
        {
            char liveMsg[512];
            LiveReload_LastMessage(liveMsg, sizeof(liveMsg));
            if (liveMsg[0]) ImGui::TextWrapped("%s", liveMsg);
        }
    }

    ImGui::End();
}
}