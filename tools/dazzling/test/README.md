# Dazzling Platinum test suite (debug-suite)

Three pieces, all under `tools/dazzling/test/` unless noted. The game side of
the headless/lockstep protocol is owned by debug-headless (see BRIEF.md,
"Shared interface"); this suite develops against that protocol as specified.
Until it lands, `fake_game.py` implements the protocol for the runner's own
unit tests.

## One command each

```sh
# static checks (no game build, ~seconds)
python3 tools/dazzling/test/static_checks.py

# scenario suite (auto-detects build_macos/main)
python3 tools/dazzling/test/run.py -j 4

# high-signal pre-submit gate (static checks + curated scenario smoke tier)
python3 tools/dazzling/test/gate.py --tier smoke
# changed-path selection; also supports --full, --release-game PATH,
# --compare-backends, --json-report PATH, and --skip-{static,patches,battle}
python3 tools/dazzling/test/gate.py --changed

# sanitizer gate (ASan + UBSan across the whole suite): builds the `asan`
# variant in `build_asan` (configure it once; see the header of the script
# and docs/headless_protocol.md "Sanitizer build") and runs the scenario
# suite, the battle tests, and short soaks under it. Exits non-zero on any
# sanitizer report. UBSan suppressions for the NNS allocator's own
# 4-byte-aligned block headers live in `ubsan_suppressions.txt` (see its
# header); misalignment in game code still reports.
bash tools/dazzling/test/sanitize.sh

# random-input soak (overworld + menus) against any headless build:
#   LP_NUM_THREADS=2 python3 tools/dazzling/test/soak.py --game build_asan/main --frames 6000 --seed 7

# (re)record reference screenshots
python3 tools/dazzling/test/run.py --record --filter title
```

Runner unit tests (mock game, no build): `python3 tools/dazzling/test/test_runner.py`

`run.py --tier smoke` selects ten fast, high-signal scenarios spanning title,
save/reload, Lake Verity field, trainer battle and HUD, Bag, Totem capture,
touchpad classic, fog, and the wide field panel. `--tier fast` selects core
and smoke coverage; `--tier full` is the backward-compatible default. Use a
repeatable `--tag battle --tag visual` to select the union of inferred or
explicit JSON `"tags"`. `--json-report PATH` records per-scenario timing,
skips, failure step, stderr tail, and image-diff diagnostics. On displayless
Linux the runner selects SDL's `offscreen` driver automatically.

## Scenario format: JSON

JSON was picked over YAML: stdlib-only (no PyYAML on CI runners), and the
runner, the fake game and the protocol all already speak JSON.

```json
{
  "name": "core_save_and_reload",
  "_note": "free-form comment, ignored",
  "requires_exists": ["~/Downloads/.../A1-02.sav"],
  "start": {
    "save": "~/Downloads/.../A1-02.sav",
    "warp": {"map": "MAP_HEADER_ROUTE_201", "x": 10, "z": 12, "dir": "DIR_NORTH"},
    "vars": {"VAR_X": 1},
    "flags": {"FLAG_X": true},
    "items": [{"item": "ITEM_POTION", "qty": 3}]
  },
  "steps": [
    {"press": "UP", "frames": 10},
    {"hold": ["A", "UP"], "frames": 30},
    {"step": 60},
    {"touch": [120, 90], "frames": 5},
    {"talk": "LOCALID_X"},
    {"wait_until": {"app": "field"}, "timeout_frames": 1200},
    {"screenshot": "shot", "reference": "../references/x.bmp", "tolerance": 0.01},
    {"assert": {"player.map": "MAP_HEADER_TWINLEAF_TOWN"}}
  ],
  "assertions": [{"player.map": "MAP_HEADER_TWINLEAF_TOWN"}]
}
```

- `env`: extra environment variables for the game process (merged over the runner environment), e.g. `{"SIM_FX_CINE": "1"}` to enable a feature that is off by default in headless runs.
- `start`: a save (`import_save`), or nothing (new game / title), plus
  optional `warp`/`vars`/`flags`/`items` applied after loading.
- Steps: `press`/`hold` (key or list, held `frames`), `step` (frames),
  `touch`, `talk` (localid or `{"object": N}`), `warp`, `set_var`,
  `set_flag`, `give_item`, `set_party` (`{"slot": 0, "species": ..., "level": N}`),
  `import_save`, `save` (in-game save from the field, as the start menu's SAVE),
  `restart` (restart the game on its own save.bin), `inspect` (`{"what": ..., "assert": ...}`;
  other keys are passed to the target, e.g. `route_dex`'s `"map"`), `wait_until`, `screenshot`, `assert`,
  and `press_until` (press periodically while polling a state condition -
  use this to finish dialogue instead of fixed press counts, which race
  message timing). A scenario with `"known_issue": "..."` or
  `"pending_step3": "..."` is reported as a SKIP with that text.

- Playing steps (`docs/headless_protocol.md`), for walks and story beats a
  fixed press count can't express. They call the same `repro_lib` verbs as
  `debug_repl.py do`, so a scenario and a shell session walk in one way:

  ```json
  {"changes": {}},
  {"go": {"x": 174, "z": 796}},
  {"go": "LOCALID_COUNTERPART"},
  {"go": {"warp": 2, "keep_going": true}},
  {"go": {"map": "MAP_HEADER_JUBILIFE_CITY", "avoid": false}},
  {"until": {"map": "MAP_HEADER_JUBILIFE_CITY"}, "timeout_frames": 600},
  {"until": "player_free", "max": 600},
  {"expect_changes": {"vars": {"VAR_ARC2_PROGRESS": [29, 31]},
                      "items": {"ITEM_TM86": 1}, "result": "won",
                      "texts": ["forest has been"], "map": "MAP_HEADER_ETERNA_CITY_GYM"}}
  ```

  `go` asks the running game for a route and walks it with real keys,
  replanning around people and newly loaded chunks; it fails with the
  game's own reason when there's no way, and `"expect_reason": "script"`
  (or `battle`, `wall`, `other_map`) asserts an early stop instead.
  `until` is checked by the game every frame, so it stops on the first
  frame where the condition holds rather than up to ten frames later;
  `"keys"` holds keys while waiting and `"expect_timeout": true` asserts
  it never held. `changes` starts recording (`{"everything": true}` keeps
  counters and scratch), and `expect_changes` checks the report and ends
  it. Its keys are `vars` (a value or a `[from, to]` pair), `absent_vars`,
  `flags`, `items`, `money`, `badges`, `battles`, `result`, `texts` and
  `map`. A variable that never changed fails by name, with what the report
  does hold, because that's how a story that didn't advance should look.
- Assertions map dotted state paths (`player.map`, `party.0.level`) to
  expected values, or use `{"path": ..., "op": eq|ne|gt|ge|lt|le|contains|in,
  "value": ...}`. `wait_until` takes the same shape and steps 10 frames at a
  time until it holds or `timeout_frames` runs out.
- Screenshots compare against `reference` (BMP; PNG via `sips` on macOS)
  with `tolerance` = allowed fraction of differing pixels. `--record`
  writes references instead of comparing. `optional_reference: true` skips
  a missing reference (used until a reference is recorded on the real build).
- Per-scenario environment and config: `"env": {"SIM_HIRESTEXT": "1"}` sets
  process env for that scenario (e.g. `SIM_2D_UPSCALE=Sharp`, `SIM_RENDERER`);
  `"config": {"ScreenLayout": "Horizontal", "SwapScreens": "true"}` writes
  those keys under `[General]` in the run dir's `sim_config.ini`, and
  `"config_prj"` does the same for `sim_config_prj.ini` (the
  inih parser needs the section header; a scenario without `config` keeps
  the historical bare `InternalResolutionScale=2` line). A screenshot step
  may also carry `"tolerance_gpu"` (used in place of `tolerance` for the
  `gpu` run under `--compare-backends`, e.g. for the capture readback).
- `"timeout": 1200` raises the per-scenario wall-clock timeout floor
  (default 600s, from `--timeout`); long scenarios declare what they need.
- `{"reload_config": {"InternalResolutionScale": "4"}}` changes the config
  mid-run: it rewrites `sim_config.ini` and re-imports the scenario's
  `start.save` (import_save restarts the process, so the new config is read
  at startup). The scenario must re-establish its position afterwards, as
  after `start`. There is no live set-config headless command; this is the
  only runtime config change the protocol supports.
- `requires_exists`: if a listed path is missing the scenario is a SKIP,
  not a failure. The 18 test saves and the Mega save live in
  `~/Downloads` (BRIEF.md), not the repo, so those scenarios are local-only
  and skip in CI.
- Frame counts are rendered frames (per debug-headless's docs/headless_protocol.md), not the DS vblank counter used by the old SIM_DEBUG_* numbers. The runner sets `SIM_HEADLESS=1 SIM_CONTROL=stdio SIM_FIXED_RTC=
  2026-01-01T12:00:00 SIM_SEED=12345`, a private `SIM_SAVE_PATH` per
  scenario (parallel-safe), and `SIM_SCRIPT_COVERAGE=<workdir>/coverage.txt`.
- On failure it prints the step index and step, the assertion/wait failure,
  the last state (truncated), the last screenshot path, and the per-scenario
  workdir (game stderr log + coverage log are kept there).

State paths (step 3, `docs/headless_protocol.md`): top-level `map` plus
`player.x/z/dir` are normalized to `player.map/x/z/dir`; `battle.waiting` /
`battle.battlers[]` and `party[]` are as the engine sends them; `run.py`
adds `in_battle`. Short presses (1-2 frames) don't register in menus:
use ~10-frame presses.

## Script coverage

`src/field_script_context.c` (hook behind `SIM_SCRIPT_COVERAGE=<file>`, off
otherwise; loaders in `src/script_manager.c` record the scr_seq archive id)
appends `"<archive id> <offset>"` per script start. Map a run's logs to
labels and get a reached-story-labels report:

```sh
python3 tools/dazzling/test/coverage.py /path/to/coverage.txt
```

## Static checks

`static_checks.py` checks, each failure line naming check, file and line:
`script_targets` (folds in `tools/dazzling/check_script_targets.py`),
`text_labels`, `event_scripts`, `json_data`, `curly`, `waitfanfare`.
The curly check is baselined (`curly_baseline.json`): vanilla pret banks
use U+2019 as the in-game apostrophe glyph, so pre-existing files are
grandfathered by count and any new file or increased count fails. Only
regenerate the baseline after reviewing the diff:
`python3 tools/dazzling/test/static_checks.py --write-curly-baseline`.

## Golden-image (visual) regression tests

Scenarios named `visual_*` in `scenarios/` are exact-pixel golden tests:
every screenshot uses `tolerance: 0.0`, `crop` (top screen `[0,0,512,384]`,
bottom screen `[0,384,512,384]`) so references in `references/visual/` are
one 512x384 BMP (~577 KB) instead of the full 512x768 frame. Recording a
crop stores the cropped image; comparison crops only the actual frame
(legacy full-size references are cropped on the fly as a fallback). Battle
scenarios start from `tools/battle/specs/visual_*.json` (plus the shared
`mega_infernape_vs_garchomp.json` / `totem_battle.json`) via the new
`start_battle` / `battle_decide` / `battle_event` step types, and screenshot
at a fixed rendered-frame offset after a decision, so the frame is a pure
function of save + seed + spec + decisions (`docs/headless_protocol.md`).

Coverage: Intimidate stat drop, Swords Dance stat raise, Growl enemy stat
drop, Thunder Wave status, super-effective Flamethrower hit, Mega Evolution
('reacting' text + cinematic flash), Totem aura flare-up + persistent
aura, double-battle target select (bottom-screen battler buttons), wild
battle opening, and overworld frames on 6 story-save maps (Lake
Verity, Twinleaf, Jubilife, Oreburgh City, Eterna Forest, Solaceon).
Plus the migration-coverage set (workstream 1d'): Totem Mamoswine display
capture (3 frames in the motion-blur/flash window), HiResText dialogue,
Upscale2DFilter=Sharp overworld, the three screen layouts plus swapped
vertical/horizontal, the Distortion World, the Pokedex / party / bag /
town-map menus (start menu X, DOWN to the item, A; town map via Bag ->
touch the key-item wheel icon -> USE), and an internal-resolution change
at runtime (2 -> 4 via `reload_config`; the overworld is 2D, so both
references are expected pixel-identical).

Battle screenshots are **event-anchored**, not fixed-frame (fps60 changed
presentation timing and moved every fixed offset): each waits for an engine
event via `wait_battle_event` (`stat_stage`, `status`, `damage`,
`move_chosen` with `mega:true`, `mega_evolution`, the Totem aura's first
`stat_stage` boost, `battle_start` for the wild opening) and then takes a
short fixed settle (30-400 rendered frames) into the animation. References
are per-platform: Linux `references/visual/`, macOS `references/visual_mac/`
(picked automatically on darwin); both sets verified 3x in a row.

```sh
python3 tools/dazzling/test/run.py --game build_macos/main -j 2 --filter visual   # check
python3 tools/dazzling/test/run.py --game build_macos/main -j 2 --record --filter visual  # re-record all
python3 tools/dazzling/test/run.py --game build_macos/main --update --filter visual_intimidate  # accept new reference(s) after reviewing a diff
python3 tools/dazzling/test/run.py --game build_macos/main --compare-renderers --filter visual_intimidate  # CPU vs GPU 2D
python3 tools/dazzling/test/run.py --game build_macos/main -j 2 --compare-backends --filter visual_totem  # SIM_RENDERER=gl vs =gpu, same references (gpu run uses tolerance_gpu)
python3 tools/dazzling/test/run.py --game build_macos/main -j 2 --compare-backends --compare-renderers --filter visual  # four runs: gl/gpu x CPU/GPU 2D
```

- On mismatch the failure prints `expected:` / `actual:` / `diff:` BMP
  paths, exact `diff_bbox` / `max_delta`, and a `contact_png` containing
  expected | actual | diff with dark dividers. The contact sheet is readable
  in one image-tool call and uses a pure-stdlib PNG encoder. Review it, then accept deliberately with
  `--update --filter <name>` (never blanket-`--record` a red suite).
- `--compare-renderers` runs each selected scenario twice,
  `SIM_G2_GPU=0` and `=1`, against the same references: real game scenes
  covering text/affine BGs, OBJ + windows, blending/translucency and the
  3D battle stage (depth-equal/decal stat-effect quads, toon sprites).
  Caveat on this devserver: Mesa llvmpipe rejects `g2gpu_fragment.glsl`
  (`uint packed` - `packed` is reserved), so the GPU path fails to compile
  and falls back; a true GPU-vs-CPU pixel proof needs the g2gaps shader
  fix or the owner's Mac (Apple GL 4.1). The mode is ready for the scenes
  lane g2gaps names in its status file.
- Re-record responsibility when visuals change intentionally:
  **capture** (battle animation/particle changes) - battle `visual_*`;
  **g2gaps** (2D renderer features: mosaic, WIN1, affine windows, OBJ
  extended palettes) - all `visual_*`, via `--compare-renderers`;
  **hiresui** (UI/textbox/menu art) - double target-select, Mega and
  menu-adjacent frames; **fps60** (frame pacing/animation timing) - any
  frame-offset screenshot may land on a different animation phase.
- Timing notes: stat/status animation frames are fixed offsets measured
  on the current build (e.g. Intimidate at 660 rendered frames after
  `start_battle`). The Mega scenario ends on the cinematic frame and reads
  no state afterwards.

### Per-platform references (macOS)
3D rasterization differs by a few pixels between Apple's OpenGL and Mesa llvmpipe, so golden images are per platform:
Linux uses `references/<dir>/`, macOS uses `references/<dir>_mac/` (e.g. `references/visual_mac/`). Record the Mac set on a
Mac with `run.py --update --filter visual_`; Linux CI keeps using the base set.

## Rendering-work regression test

`perf_render_work` measures how much rendering the game submits in seven fixed
lockstep windows, and it compares the totals exactly with
`render_work_baseline.json`. The windows are a cold warp into Eterna Forest,
walks in the forest, in Jubilife City and in the Jubilife Pokemon Center, the
Bag, a battle command screen, and Flamethrower. Work counts don't depend on
how fast the machine is, so they can be exact in a way a frame time can't.
Elapsed time appears in the report as context, and nothing gates on it.

```sh
# the test itself (Linux needs the lavapipe environment the GPU build uses)
LP_NUM_THREADS=2 python3 tools/dazzling/test/run.py --game build_linux_dev/main \
    -j 1 --timeout 2400 --filter perf_render_work --work-root /tmp/dz-perf

# the one command that re-records the budget after a deliberate change
LP_NUM_THREADS=2 python3 tools/dazzling/test/run.py --game build_linux_dev/main \
    -j 1 --timeout 2400 --filter perf_render_work --work-root /tmp/dz-perf \
    --update-render-work \
    --render-work-explanation "Terrain culling skips off-screen land blocks. I checked all seven window screenshots and states, and the field goldens."
```

The paired attribution test drives the same two real frames with no
intermediate query, a perf query and a state-with-perf query, because late GPU
passes and the audio gauge have to belong to the right frame whether or not
anyone asks:

```sh
LP_NUM_THREADS=2 python3 tools/dazzling/test/test_perf_attribution.py \
    --game build_linux_dev/main --work-root /tmp/dz-perf-attribution
```

The gated counters are 3D draw calls and vertices, flush attempts (empty
flushes included), texture cache-miss uploads, the sprite entries the GPU 2D
path prepares, and the SDL GPU render and copy passes the frame emitted. The
protocol's 2D "passes" is a fixed nine per engine submission and its upload
bytes are the nominal VRAM size, so neither measures device traffic and both
stay informational in the report. Each window also has to start and end in
the expected scene, commit exactly its declared frames, and produce nonzero
work where the scene should. A menu that never opened, or a window that
quietly ran the wrong backend, therefore fails instead of passing with
smaller numbers.

The scenario pins the whole profile, because counts from another profile
aren't comparable: the checked-in fixture save and battle spec, the runner's
fixed seed and noon clock, SDL GPU with GPU 2D, wide layout at 640x360 and
internal scale 1, and explicit `sim_config.ini`, `sim_config_prj.ini` and
`SIM_FX_*` values for the shipping effects. Scale 1 keeps lavapipe runs to a
few minutes, and it doesn't change how many draws or passes the game submits.
Gen 5 battles, texture packs and the HD battle HUD stay off, since their
assets aren't present in every build and a missing asset shouldn't decide
the counts. A `render_work` scenario also drops inherited `SIM_*` variables,
so an export in the shell that launched the suite can't change the scene.

Lower counts fail just as higher ones do. Culling that drops visible terrain
looks exactly like an improvement in these numbers, so a deliberate change
in either direction needs the update command above, together with a look at
`render_work.json` in the workdir: it holds every window's counts, state,
renderer diagnostics and screenshot path, and `--json-report` carries the
same report. Say what changed and how you checked the scenes in the
explanation, which the baseline keeps. Never edit the counts by hand, and
don't re-record a failure you can't explain.

Baselines are per calibrated platform and named device, and Linux on
lavapipe is the calibrated one today. The runner checks the effective SDL GPU
driver and device in every window, so another Vulkan card on Linux can
neither pass against the lavapipe reference nor replace it with an update. `gate.py --changed` adds the `perf` tag for renderer, field, battle
and menu changes, including the shipped macOS and Windows libntr patches,
which are how a simulator-only change reaches the outer repo. The test runs
where it matters rather than in the smoke tier. On a platform with no baseline the scenario still runs every window and
checks the scenes, frames and nonzero work, but it reports its counts as
informational instead of comparing them with another platform's numbers.
When the game doesn't run the pinned GPU profile at all there, the scenario
skips as unsupported; the GL and CPU-2D legs of `--compare-backends` and
`--compare-renderers` skip the same way. On a calibrated platform a missing
GPU is a failure, because the gate has to produce a verdict. To calibrate a
new platform, run the update command there after checking the screenshots,
and the baseline gains that platform's profile without touching the others.

These counts say nothing about frame time, battery use or how Metal behaves.
They answer one question: did the game start submitting more, or less,
rendering work than it used to in the same scenes?

## Gen 5 battle suite (`gen5_suite.py`)

Edge-case suite for the Gen 5 (BW2-style) 3D battle mode: sprites covered by the HUD, move
animations, stat changes / status / weather, every species and the battle flows. It drives spec
battles (`start_battle` from `fixtures/fixture_field.sav`) in lockstep and reads the read-only
`{"cmd":"inspect","what":"gen5"}` diagnostics every 4 frames.

```sh
python3 tools/dazzling/test/gen5_suite.py --tier smoke            # ~2 min at -j 3: 16 moves, 6 species pairs, stats, 5 flows x 2 HUDs
python3 tools/dazzling/test/gen5_suite.py --tier full -j 8        # every move player->foe, a stratified third foe->player, species + forms, stats, all flows
python3 tools/dazzling/test/gen5_suite.py --tier all -j 8         # as full, with every move foe->player too
python3 tools/dazzling/test/gen5_suite.py --tier full --layers moves --filter thunder   # one layer / a substring of case ids
python3 tools/dazzling/test/gen5_suite.py --tier full --list      # list the cases
python3 tools/dazzling/test/gen5_suite.py --tier full --update --rerun-failed        # rerun crashed / stuck cases into the same report
python3 tools/dazzling/test/gen5_suite.py --tier full --update --layers species --hud hd   # add the HD HUD species sweep
```

Defaults are the owner's settings: `ScreenLayout=wide`, `SIM_RENDERER=gpu`, `SIM_FX_BATTLEHUD=1`,
`InternalResolutionScale=4` (`--scale`) and interactive FX (`SIM_HEADLESS_INTERACTIVE_FX=1`,
`--no-interactive-fx` to drop it). The move/stat/species layers run in the pixel HUD (`--hud hd`
for the HD HUD, `SIM_FX_HUDHD=1`); the flows always run in both. The report goes to
`--out` (default `/tmp/dz/gen5-suite-report/index.html`, plus `results.json`); capture BMPs are
deleted at the end of each case (`--keep-bmp` keeps them), only report PNGs stay. Exit status
is 1 when any case fails.

Layers (`tools/dazzling/test/gen5/`: `driver.py` sessions and the battle loop, `checks.py`
layout rules, `cases.py` cases and per-case checks, `report.py` evidence images and HTML,
`img.py` stdlib BMP/PNG helpers):

- **Layout / occlusion** (every sample of every case; `checks.layout_violations`): the foe sprite
  covered by any HUD element (healthboxes, text strip, pixel command/move menu, HD buttons / move
  cards / party strips, party trays, key hints) by more than 3%; the top half of the player's back sprite by
  more than 3% (any element but the text strip and the key hints, which the compact HUD's
  reference puts over the player's back sprite; a healthbox over it is only a warning,
  `player_top_healthbox`: the owner accepts a box over a big back sprite, as in Black 2); the text strip over the top 25% of the player's
  back sprite (its head) by more than 3% (layout A: the strip crops it from below, as in
  battle.gif); healthboxes overlapping; the text strip over the foe at all; sprites out of the
  view at rest (the player may leave through the bottom and the left edge); and (layout A's
  compact HUD, singles and doubles) every HUD element in its region: the text strip and the corner
  menus in the bottom band (y >= 144, `hud_outside_band`), the healthboxes, party trays, HD party
  strips and key hints above it (bottom <= 146, the command grid's top; `hud_in_band`;
  `include/battle/battle_gen5_layout.h`). Coverage counts covered sprite pixels: the
  renderer's 16x12 opaque-cell grid of each sprite against the HUD element's opaque parts
  (healthboxes: opaque runs per 8x8 tile row read back from OBJ VRAM). A violation at rest (camera home, resting
  zoom, no animation) is a fail; during the intro, a send-out or a camera move it is a
  `_transition` warning. The first sample of each (rule, pair) is screenshotted and drawn with the
  rects. The driver holds every command menu 48 frames before deciding, so the menu, the HUD and
  the resting camera are checked as a player sees them.
- **Moves** (`MoveCase`): player -> foe packs up to 4 test moves into one wild battle (Mew vs a
  Blissey that splashes; set-ups for Dream Eater, Snore, Spit Up...; a foe move for Counter,
  Mirror Coat, Snatch, Feint...; held items for Fling, Thief...); foe -> player runs each move
  from a weak foe against a splashing Blissey (the full tier takes a stratified third of the moves,
  one per class x range stratum first; `--tier all` takes every move). Per move: the animation starts and ends (no crash,
  no softlock); the effect samples (particle centroids from every active emitter, the centres of
  the battler copies drawn on the billboards) sit near the user or the target as the move's range
  says (`effect_misplaced` / `effect_misses_target` / `effect_not_on_user`; field moves skipped).
  Only samples on the screen are judged: sweeps such as Icy Wind leave the screen on the DS too.
  An effect with no sample on the screen or near a battler fails (`effect_offscreen`). A battler
  also covers its ground shadow: a hovering foe's DS particle position is on the ground under
  its sprite;
  at the next command menu the camera is home, the healthboxes, the strip and the menu are back,
  nothing from the animation is still drawn, and both battlers are drawn. A move that never plays
  its animation (it failed) is listed as "not exercised", not judged.
- **Stats / status / weather**: Growl, Leer, Tail Whip, Screech, Charm, String Shot, Sand-Attack,
  Fake Tears, Scary Face, Sweet Scent, Harden, Swords Dance, Agility, Double Team, Tail Glow,
  Amnesia, Growth, Minimize used 3-4 times in both directions (stages to +-3 and beyond),
  Intimidate on both sides, the X items; burn, poison, toxic, paralysis, sleep, confusion and
  freeze in both directions; Rain Dance, Sunny Day, Sandstorm, Hail and battle-start field rain.
  Checks the `stat_stage` / `status` / `weather` events land on the right battler and the
  stat-change / condition animations play on that battler's sprite.
- **Species** (`SpeciesCase`): every species as the foe and as the player (pairs), plus a set of
  forms. At the settled command menu: both sprites drawn and sized, the player's send-out landed,
  the shadow centre on the pad, and floaters (Platinum `addl_y_offset` >= 8) actually off the
  ground (`floater_grounded`: world elevation at the ground value 0.40 and less than half the
  expected visible lift). The report has the per-species elevation table (for verifying the flying
  elevation fix) and a gallery of every rest frame.
- **Flows** (both HUDs): wild run, trainer battle with two KOs / foe switch-in / battle end /
  level-up, double trainer battle (legacy path), catches with six ball types (a ball sprite must be
  seen at the foe), faint and forced switch, Roar and Whirlwind, U-turn and Baton Pass, and a lost
  battle followed by another (`flow_lose_then_battle`: an Explosion loss, then the field must be
  back at the same spot, drawn and `field_ready`, and the next battle in the same process must run;
  a case's `run_pre` hook runs such earlier battles, and its battle is not retried in a fresh
  process), the first A press of a wild and of a trainer battle (`flow_first_press_*`: pressed
  while the first message prints at slow text speed, the rest of the page must print at full
  speed; read from `inspect gen5` `text`), and START at a doubles command menu
  (`flow_double_hp_toggle`: the HP-number toggle used to segfault), and more than 64 decisions in
  one game process (`flow_decision_budget`: a 70-turn battle, then the next battle must still be
  decided; the decision queue used to fill up and drop every later decision, so cases late in a
  long-lived worker process timed out and passed when rerun alone), and a decision the move menu
  rejects (`flow_rejected_decision`: an empty slot; it used to be injected again after the alert,
  forever). Spec battles with a `seed`
  build their mons and run the battle on an LCRNG sequence seeded from the spec, so the same spec
  is the same battle in any process (the field's sequence is put back afterwards). Safari Zone,
  Pal Park and tag battles are listed as skipped: `start_battle` cannot reach them.

**Settings matrix.** One suite run is one cell: `--text-speed slow|mid|fast`,
`--battle-scene on|off` and `--battle-style shift|set` (per-battle Options: spec keys
`text_speed`, `battle_scene`, `battle_style`; the save is untouched), `--prj KEY=VAL`
(`sim_config_prj.ini` keys, e.g. `--prj 60Fps=false` for the 30 Hz loop), `--env KEY=VAL`
(e.g. `SIM_DEBUG_FF_HOLD=1`; headless already runs uncapped, so it changes nothing) and
`--scale 1`. The cell is appended to the settings label (`pixel-x4-speed_slow`).

```sh
python3 tools/dazzling/test/gen5_suite.py --tier full --layers flows,moves --move-limit 4 --battle-scene off
python3 tools/dazzling/test/gen5_suite.py --tier full --layers flows --prj 60Fps=false --text-speed slow
```

**Battle soak** (`battle_soak.py`): random spec battles (wild / trainer / double, random species,
moves, held items, bag, Options), mashed with random buttons and touches until each returns to
the field. It records crashes (stderr kept), hangs (a `sample` of the process), softlocks (no
battle event and no screen or state change for `--softlock-frames` frames) and stuck white or
black screens in `<out>/events.jsonl`, each with a `replay.json` (spec plus every frame-advancing
input) that `--replay <dir>` plays back in a fresh game.

```sh
python3 tools/dazzling/test/battle_soak.py --minutes 60 --seed 1 --hud hd --out /tmp/dz/soak1
python3 tools/dazzling/test/battle_soak.py --replay /tmp/dz/soak1/crash_0003
```

**Determinism under load** (`gen5_determinism.py`): N identical `-j 1` suite runs at once; every
case must end after exactly the same number of frames in every copy (lockstep must not depend on
wall-clock time or thread scheduling). Frame budgets (`max_frames`, `idle_limit`) are
load-independent; the wall-clock reply and scenario timeouts in `run.py` scale with the load
average (`load_factor()`, up to 8x; `DZ_TEST_TIMEOUT_SCALE` overrides), and a really hung game
is still caught by the game-side watchdog.

```sh
python3 tools/dazzling/test/gen5_determinism.py --copies 6 -- --tier full --layers species,moves --species-limit 16 --move-limit 8
```

`inspect gen5` (`src/port/headless_inspect_gen5.c`), all rects `[x, y, w, h]` in the 342x192 wide
canvas: `battlers[]` (`visible`, `rect` = the opaque sprite pixels as the renderer drew them,
`quad`, `occ` (16x12 opaque cells over the quad), `shadow`, `pad`, `elev`, `foot_drop`, `send_out`), `hud` (`healthboxes[]` with opaque `parts` from the OAM
pixels, `strip` with `alpha`, pixel `menu`, `trays[]`, the last HD HUD frame), `cam` (`phase`,
`at_home`, `rest_zoom` (always 1), `rest_blend` (0-1: how far the camera has settled into a resting view), `rest_fit` (always 1, 0, 0, 0), `command_pose` (at the command-menu camera), `sway` (the idle sway's weight), `close_up`, attacker/defender, the legacy remap), `text` (active text
printers `[id, chars printed, render state, waiting for a button]`) and `anim` (move id,
attacker, defender, every active particle emitter projected through the remapped particle
camera, the battler copies through `BattleGen5Cam_GetCopyMap`, the animation's effect sprites).
`{"cmd":"inspect","what":"gen5oam"}` lists the visible main-screen OBJs. The renderer side is
`SIM_Battle3D_GetGen5Debug` (libntr `fx_battle_gen5_debug.cpp`); the getters are
`BattleGen5Cam_GetDebug`, `ParticleSystem_DebugGetEmitters`,
`BattleAnimSystem_DebugGetPokemonSpriteCopies`, `BattleTextbox_GetStripDebug`,
`BattleHud_GetWindowDebug` and `GameHudHD_GetLastFrame`. None of them change game state.

## Route Dex

`{"cmd":"inspect","what":"route_dex"}` (optionally `"map": "MAP_HEADER_..."`) returns the Route
Dex card of the current map: `has_card`, `route_index`, `num_routes`, `visited_count`, `visited`,
`should_show_on_entry`, `num_tiles`, `num_filled` and `tiles[]` (`name`, `state`
DARK/HOLLOW/FILLED, `time` ANY/DAY/NIGHT). Scenarios: `scenarios/route_dex/` (run with
`--scenarios-dir tools/dazzling/test/scenarios/route_dex`; they use the story saves in
`~/dz-team.noindex/parity-hudgame/.parity-out/saves/` and skip without them). Generator self-test:
`python3 tools/route_dex/gen_route_dex.py --test`.
