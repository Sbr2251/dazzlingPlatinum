#include <nitro.h>
#include <simulator/sim.h>
#include <simulator/sim_gui.hpp>
#include <simulator/imgui/imgui.hpp>

#include "sim_gui_prj.hpp"

#include "port/sim_config_prj.h"

namespace SIM::GUI {

static void ConfigCheckBox(const char * label, bool * configVar, bool& configChanged) {
    if(ImGui::Checkbox(label, configVar)) {
        configChanged = true;
    }
}

void ConfigPrjMain(bool * openState) {
    ImGui::Begin("pokeplatinum Config", openState);
    SIM_Config_prj_type * myConfig = SIM_Config_prj_GetConfig();
    bool configChanged = false;

    ConfigCheckBox("60 FPS", (bool*)&myConfig->enable60fps, configChanged);
    ConfigCheckBox("60 FPS Speed Fix", (bool*)&myConfig->enable60fpsSpeedFix, configChanged);
    ConfigCheckBox("Enable GF_Asserts", (bool*)&myConfig->enableAsserts, configChanged);
    ConfigCheckBox("DebugBreak on GF assertion fail", (bool*)&myConfig->breakDebuggerOnGfAssert, configChanged);
    ConfigCheckBox("Hi-res dialogue text (prototype)", (bool*)&myConfig->hiResText, configChanged);

    {
        bool gen5Camera = myConfig->gen5FieldCamera != FALSE;
        if (ImGui::Checkbox("Gen 5 Depth Camera", &gen5Camera)) {
            myConfig->gen5FieldCamera = gen5Camera ? TRUE : FALSE;
            configChanged = true;
        }

        static const char *const kLoadRadiusLabels[] = {
            "2x2 (Classic DS)",
            "3x3 (Wide)",
            "5x5 (Gen 5)",
        };
        static const int kLoadRadiusValues[] = { 2, 3, 5 };
        int radiusIdx = (myConfig->fieldLoadRadius <= 2) ? 0 : (myConfig->fieldLoadRadius <= 3 ? 1 : 2);
        if (ImGui::Combo("Field Load Radius", &radiusIdx, kLoadRadiusLabels, 3)) {
            myConfig->fieldLoadRadius = kLoadRadiusValues[radiusIdx];
            configChanged = true;
        }
    }

    if(configChanged) {
        SIM_Config_prj_SaveConfigFile(myConfig);
    }


    ImGui::End();
}
}