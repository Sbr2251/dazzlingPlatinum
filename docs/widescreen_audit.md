# Widescreen audit: January 2, 2027

**Scope:** native port, wide layout. Source baseline `eb7eb311e5`; move-learning change on `jan2/wide-move-learning`. This is a conversion backlog and a set of regression checks, not certification of all screens. Counts are source sites, not a count of distinct screens or player-visible failures.

## Why the fifth move was missed

The battle HUD owned the Yes/No prompt, not the next screen. Accepting it started `Task_ForgetMove`, which opened a special mode of the battle Party app. `BattleSystem_EnterSubMenu` explicitly reset the canvas and switched to the dual-screen compositor. A screenshot of the prompt, a check of the top-level app, or even a passing Party golden cannot catch that transition. The game still reports `app=battle` throughout.

In wide mode the picker and its confirmation now run inside BATTLE on a 342×192 main canvas. Both contest variants use the same path. The classic mode still uses BattleParty. This is **not** a change to field TM teaching, evolution or Move Reminder: those request `SUMMARY_MODE_SELECT_MOVE` instead.

## What was seen in the running app

Native SDL3 GPU, Linux Vulkan software driver, 1024×576 wide output. Isolated copies of a Jubilife story save and the checked-in test fixture. Each classification below combines a settled screenshot with `wide_layout`. Width describes the logical 2D layer, not the display resolution. A 256-wide overlay over a wide 3D field is not by itself a defect.

| Path | Observed result | Follow-up |
|---|---|---|
| Battle → Yes → pick move → review → Back → pick another → confirm | Before: dual screen. After: wide 342 throughout selection and review. Prinplup reached 19 and learned BubbleBeam in Growl's slot. | Keep a real EXP regression, not an admin win. |
| Trainer battle → three successive offers → new opponent | HM protected; contest comparison and review worked. After all three, HP boxes and platforms were visible and Fight showed Sleep Powder in the second slot. | Inspect both first return and next command. A first implementation restored width but broke sprite mapping and platform colours. |
| Battle → Bag | Dual screen, 256 per screen | Port pockets, item selection, targets and PP together. |
| Battle → Pokémon | Dual screen, 256 per screen | Include forced replacement, switch confirmation, move detail and item targeting. A mandatory switch must not be cancellable. |
| Field → Pokédex | Dual screen, 256 per screen | Relocate search and input before hiding the sub screen. |
| Field → Party → actions → Summary | Three centered 256 px views in MENU_SINGLE | Convert as a unit, including page selection, touch and nested returns. Single-screen is not the same as full-width. |
| Field → Routes, Bag, Trainer Card, Options | MENU_SINGLE, 342 px each | These entry views are wide; test children independently. |
| Field → Save | FIELD, 342 px; closing restores the field canvas | Keep the existing save/restore guard, including Distortion World. |
| Battle commands | BATTLE, 342 px with HUD enabled | With HUD off, the picker still uses 342 then restores 256. Classic was also exercised independently without invoking the wide picker. |

## Next cases to reproduce and prioritize

1. **Input or return-path risks, source evidence only:** Underground mining draws on main but reads sub touch; Vs. Recorder appears to leave its parent in BATTLE after playback; check whether the aura menu can open in Distortion World and reset its pre-existing wide canvas/scroll. Do not mark these as live failures until reproduced.
2. **Frequent confirmed layout gaps:** field Party and Summary, battle Party and Bag, then Pokédex. Preserve gamepad and touch parity, including forced, decline, and child-return paths. Check the same workflow from a field item, a level-up, an evolution, the PC and a facility.
3. **Other source-led checks:** PC storage, Canalave library TV and boat scenes, title, Hall of Fame, credits, Frontier, contests and minigames. Distinguish a blank second screen from a second screen that owns essential input. Keep dormant and unreachable features separate.

## Repeatable gate

- `python3 tools/dazzling/test/static_checks.py` runs the transition scanner. It tracks **123 application templates, 188 launches, 7 dispatchers, 27 template references, 31 execution sites, 108 scene/canvas/input controls, 11 battle submenu calls and 61 nested mode/page definitions or requests**. Some identical sites share a row with a count. **85 template definitions** have no proven wide entry or exemption. They are review work, not 85 confirmed broken screens.
- `python3 tools/dazzling/test/test_wide_transitions.py --print-inventory` shows source facts. Review the diff against `tools/dazzling/test/wide_transitions.json`; don't regenerate approval automatically. The gate fails on missing, stale or changed routes and specifically protects the branch ahead of the classic picker. It covers nested battle Bag/Party, field Party, Summary and direct move-selection assignments. Extend those families as other apps are converted.
- On a native GPU build with packaged resources, run `python3 tools/dazzling/test/test_wide_learn_move.py --build-dir build_macos --out /tmp/dz-chooser` and `python3 tools/dazzling/test/test_wide_repeat_learn.py build_macos --out /tmp/dz-repeat`. The live tests are separate from the no-build static gate. Rebuild the message archive as well as the executable when text changes.
- For each conversion: capture entry, submode, review, cancel, confirm and parent restoration. Verify `scene`, `canvas_width`, `dual_screen`, `panel_open` and `main_touch`; compare pixels as well. A width assertion cannot detect missing labels, damaged palettes or a displaced hit region. `main_tap` exercises the game hit test after coordinate mapping, not a physical touch panel.

## Limits

The scanner is source-based, not a complete call graph. It cannot discover every state inside arbitrary tasks, generated code or opaque function pointers. A listed template may have both native and legacy modes. The live runs did not validate Apple Metal, actual iOS touches, external Gen 5 stage assets, link/recorded battles or every mode in the inventory. The [full source appendices](https://artifacts.internalmeta.com/a/1221925460781763) describe the **pre-fix baseline** and should be read as hypotheses where not confirmed by the live table above.

[12 live views](https://artifacts.internalmeta.com/a/1753673969807098) · [Move learning before and after](https://artifacts.internalmeta.com/a/30823636837236284) · [Repeated offers and battle restoration](https://artifacts.internalmeta.com/a/3747295355439885)
