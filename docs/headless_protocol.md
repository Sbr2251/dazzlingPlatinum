# Headless and lockstep protocol

Engine side: `debug-headless`. Runner side: `debug-suite`. This document describes exactly
what is implemented; it is updated in the same commits as the code.

Status: step 1 (headless + save path + fixed RTC/seed) implemented and verified on Linux
(devvm37887, Mesa llvmpipe). macOS verification is pending (lead runs it at integration);
all platform-specific code is guarded so the same paths build on macOS.

## Environment variables

| Variable | Effect |
|---|---|
| `SIM_HEADLESS=1` | No visible window (hidden window; on Linux with no `DISPLAY`, SDL's `offscreen` video driver via EGL surfaceless), SDL dummy audio driver, uncapped frame rate, vsync off. Rendering still happens, so screenshots work. |
| `SIM_SAVE_PATH=<file>` | The save file (`save.bin`) is read/written at this path instead of `./save.bin`. `save.bin.bak` is written next to it as `<file>.bak`, and import backups go in `save-backups/` next to it. Several instances can share one build directory with different save paths. |
| `SIM_FIXED_RTC=YYYY-MM-DDTHH:MM:SS` | The RTC starts at that instant and advances exactly 1/60 s per rendered frame (whole seconds = frame/60), never by wall clock. Applies with or without headless. |
| `SIM_SEED=<n>` | Seeds the game's RNGs (`MTRNG`/`LCRNG` in `InitRNG`) with `n` instead of the RTC/vblank-derived seed. Together with `SIM_FIXED_RTC` and identical inputs, runs are deterministic. |
| `SIM_CONTROL=stdio` | Lockstep protocol (step 2). Implies `SIM_HEADLESS=1`. |
| `SIM_RENDERER=gl\|gpu` | Render backend: SDL3 GPU (Metal/Vulkan; the default) or OpenGL. Env wins over the `Renderer` key in `sim_config.ini` `[General]`; a `gpu` request with no creatable GPU device falls back to `gl` with a log line. |
| `SIM_AUDIO_CAPTURE=<file.wav>` | Lockstep only: writes the mixed sound (32,728 Hz stereo) to a WAV file, one stereo sample per mix step. Same inputs give the same file, so two builds can be compared. |
| `SIM_WATCHDOG_SEC=<n>` | Watchdog timeout in seconds (step 4). On by default in headless mode. |

Existing `SIM_DEBUG_*` automation (keys, screenshots, exit frame, save import/export) keeps
working unchanged, including in headless mode.

## Determinism

With `SIM_HEADLESS=1 SIM_FIXED_RTC=... SIM_SEED=...`, the same save and the same inputs give
identical screenshots across runs. Verified on Linux: two runs importing the same test save
with the same `SIM_DEBUG_KEYS` script produced byte-identical BMP screenshots (md5 match).

### Lockstep guarantee (`SIM_CONTROL=stdio`)

In control mode, game state is a pure function of the save, `SIM_SEED`, `SIM_FIXED_RTC`,
and the command sequence: identical commands give byte-identical `state` replies and
screenshots regardless of the 2D renderer (`SIM_G2_GPU=0` or `1`), the render
backend (`SIM_RENDERER=gl` or `gpu`: state replies are identical, screenshots
differ only by the per-scenario `tolerance_gpu` allowances for 3D edges),
render speed, or machine load (including a second headless game running
alongside). Nothing that game
logic can observe advances at wall-clock rate in this mode:

- Sound: the SDL audio callback emits silence and advances nothing. The sequencer
  (`SND_SeqMain`/`SND_ExChannelMain`), envelopes, fades, cries, and channel sample
  progression advance in `SIM_Audio_LockstepFrame`, once per rendered frame at the
  interactive rate (44100 samples/s of simulated time, fractional accumulators), on
  the game thread. Before this, they advanced only in the SDL audio callback, so
  e.g. the title screen waited a render-speed-dependent number of frames for the
  Giratina cry and every later input landed at a different phase.
- `OS_GetTick` is derived from the rendered frame count
  (`frame * (OS_SYSTEM_CLOCK/64) / 60`), not `SDL_GetTicks`.
- OS alarms fire from the frame hook when the deterministic tick reaches them;
  no `SDL_AddTimer` is created in control mode.
- `import_save` is synchronous on the game thread, so the `execv` restart always
  happens at the next rendered frame instead of after a wall-clock-dependent
  number of the 30 post-import frames.

Outside control mode none of this changes: the audio callback, tick, alarms, and
the threaded save import behave exactly as in interactive play.

Verified on macOS (2026-11-11): `core_wild_battle_start_flee` state checkpoints
(225 state/screenshot samples through the battle) and boot screenshots are
byte-identical between `SIM_G2_GPU=0` and `SIM_G2_GPU=1`; both wild scenarios
pass 3x per renderer and once with another headless game running alongside.

Note on frame numbering: protocol and `SIM_HEADLESS_SHOT_AT` frames count rendered frames (`SIM_Headless_FrameCount`). The older `SIM_DEBUG_*` frame numbers use the DS vblank counter, which can run ahead of rendered frames at uncapped rates, so two runs shot at the same vblank number are not necessarily the same rendered frame.

Caveats:
- The simulator's random MAC address (`srand(time(NULL))` in `SIM_Config_LoadDefaults`) is
  not game-visible in single-player test scenarios.
- Rendering goes through the host GL or SDL GPU driver; pixel equality is guaranteed for the same
  machine/driver, not across different GPUs/drivers.

## Lockstep protocol (`SIM_CONTROL=stdio`)

Implemented (step 2). `SIM_CONTROL=stdio` implies `SIM_HEADLESS=1`.

- The game does not advance until told to. Control sits at the end of each rendered
  frame (inside `SIM_Render`, before the swap): when no frame budget remains, the game
  blocks reading stdin. The first rendered frame happens at boot; after that, frames
  run only in response to `step`/`press`/`touch` (and a short run after `import_save`
  so the restart can happen).
- Each command is one line of JSON on stdin. Each reply is one line of JSON on stdout.
  In this mode fd 1 is redirected to stderr, so all game `printf` output goes to stderr
  and stdout carries only replies. EOF on stdin quits the game (exit 0).
- Frames count *rendered* frames (`SIM_Headless_FrameCount`, also the `frame` field in
  replies), not the DS vblank counter. One rendered frame is exactly one `SIM_Render`
  call, which performs exactly one VBlank IRQ dispatch and one vblank-counter increment
  (the only increment site in the PC build is in `SIM_Render`), so vblank processing
  stays in lockstep with rendered frames: inputs applied for a step are sampled by the
  game on the first of those frames, and `step N` advances exactly N rendered frames
  and N vblanks.
- `step`/`press`/`touch` reply *after* their frames have run, with the new frame count.
  All other commands reply immediately. Every reply is an object with at least
  `{"ok":true,"frame":N}` or `{"ok":false,"error":"...","frame":N}`.

| Command | Effect |
|---|---|
| `{"cmd":"step","frames":N}` | Run N frames with no keys held. `frames` defaults to 1. |
| `{"cmd":"press","keys":["A","UP"],"frames":N}` | Hold the named keys (`A B X Y L R START SELECT UP DOWN LEFT RIGHT`) for N frames while stepping. |
| `{"cmd":"touch","x":X,"y":Y,"frames":N}` | Touch the bottom screen at DS coordinates (256x192) for N frames while stepping. The panel is pulsed on long touches (2 frames down, 14 frames up), so the game - which only sees a touch on the 0->1 edge - gets a fresh press every 16 frames for the whole command; a single held touch would register only on its first frame, before a touch-only battle menu (party SHIFT card, Use-next-Pokemon buttons) has finished opening. Short taps (<=10 frames) produce exactly one press, so chained menus are not double-tapped. |
| `{"cmd":"archive_probe","action":...}` | Production archive readers for tests (learnset level-up/reminder/inheritance, held message loader, species name, heap poison); throwaway state only. |
| `{"cmd":"reload_scripts"}` | Script hot-reload (debug): re-read the current map's scripts and text bank from disk (see "Script hot-reload" below). Errors when not in the field or while a script is running. |
| `{"cmd":"reload_map"}` | Live reload the whole map generation and show it in place (see "Live reload for maps and cameras" below). `"reenter":true` forces a real map re-entry; `"status":true` only reads the last result. |
| `{"cmd":"screenshot","path":"..."}` | Write the last rendered frame to a BMP at `path`. |
| `{"cmd":"main_tap","x":X,"y":Y}` | Queue one click on the main 2D canvas in logical pixels (0 ≤ x < canvas_width, 0 ≤ y < 192). Refuses hidden or disabled surfaces and pending clicks. Follow with `step` to process the click. Unlike `finger`, this tests the game's hit regions after window scaling. |
| `{"cmd":"wide_layout"}` | Read the active compositor `scene` (`field`, `battle`, `menu`, `menu_single` or `unknown`), `wide`, logical main 2D `canvas_width`, `main_touch`, `panel_open`, and `dual_screen` (wide layout displaying the two legacy screens side by side). Sample at a settled UI state, not mid-fade. A 256-wide layer may be intentional over a wide 3D scene. Battle move learning: `learn_active`, `learn_review`, `learn_slot` (0–3 known, 4 incoming, -1 inactive), `learn_focus` (cursor index), `learn_move` (incoming ID), `learn_hm_blocked`, `learn_contest`, `learn_contest_unlocked`. |
| `{"cmd":"state", ...}` | Game state (below; step 3 for the full fields). |
| `{"cmd":"import_save","path":"..."}` | Import a raw `.sav`/`.dsv`, reply, then restart the process (stdin/stdout survive `execv`, so the same client keeps working; the reply carries `"restarting":true`). |
| `{"cmd":"memory"}` | Heap peaks + VRAM usage (below). |
| `{"cmd":"perf"}` | Last-frame renderer telemetry and cumulative counters (below). Add `"reset":true` to return the current snapshot and then zero cumulative totals. |
| `{"cmd":"set_config", ...}` | Apply live-safe display/input settings without restarting (below). |
| `{"cmd":"finger","x":0.5,"y":0.5,"frames":N}` | A finger in normalised window coordinates, through the same path the iOS touch controls use, held for N frames. `touch` is the DS bottom screen; this is the window around it, so it can press the on-screen buttons. |
| `{"cmd":"panel","open":true}` | Open or close the side panel; without `open` it toggles. The reply carries `panel_open`. |
| `{"cmd":"quit"}` | Reply, then exit 0. |

### Performance telemetry

`{"cmd":"perf"}` replies immediately with `{"ok":true,"frame":N,"perf":{...}}`.
The same object can be embedded in a game-state reply with
`{"cmd":"state","perf":true}`, independently of the optional `memory` object.
Example (values abbreviated):

```json
{"ok":true,"frame":120,"perf":{
  "committed_frames":120,"cpu_frame_us":4100,"render_frame_us":3300,
  "renderer":"gpu","g2_gpu":true,"internal_scale":4,"wide":false,
  "g3":{"draws":48,"verts":912,"flushes":50,"tex_decodes":1,"tex_uploads":1,
        "total":{"draws":5200,"verts":99000,"flushes":5400,"tex_decodes":31,"tex_uploads":31}},
  "g2":{"passes":18,"vram_upload_bytes":1054720,"oam_sprites":24,
        "total":{"passes":2160,"vram_upload_bytes":126566400,"oam_sprites":2700}},
  "gpu":{"render_passes":27,"copy_passes":4,
         "total":{"render_passes":3200,"copy_passes":490}},
  "audio":{"active_channels":6}}}
```

`cpu_frame_us` and `render_frame_us` are the existing full-frame and render
measurements converted to microseconds. The top-level mode fields describe the
settings active when queried. Each renderer section reports the last completed
frame plus a `total` accumulated since process boot or the last reset. SDL GPU
pass counters are zero on the GL backend. `audio.active_channels` is a gauge,
not an accumulated value. `{"cmd":"perf","reset":true}` returns the
pre-reset snapshot; a following `perf` has zero totals until another frame runs.

Every control frame presents the completed frame on the SDL GPU backend and
settles its late counters, because control otherwise runs before the main loop
presents and the backend reports its render and copy passes only when
presentation ends the device frame. The lockstep audio gauge arrives in the
same gap and belongs to that same frame. The totals and the last-frame values
therefore hold exactly the frames `committed_frames` names, with no frame's
passes shifted into its neighbour, and neither a query nor a screenshot can
move them. `tools/dazzling/test/test_perf_attribution.py` runs the same two
real frames with no intermediate query, a perf query, and a state-with-perf
query, and it requires identical replies. The reset also clears the partial and latched
frames, so work from before it can't leak into the next window. Counters keep
the meanings their producers give them: `g3.flushes` includes empty flushes,
`g3.tex_uploads` counts texture cache misses, `g2.passes` is a fixed nine per
2D engine submission, and `g2.vram_upload_bytes` is the nominal VRAM size
rather than measured traffic. The scenario suite gates the truthful subset in
`tools/dazzling/test/README.md`, "Rendering-work regression test".

### Live configuration

`set_config` accepts any subset of these live-safe keys and returns exactly what
was applied in `{"ok":true,"frame":N,"applied":{...}}`:

| Key | Accepted values | Effect |
|---|---|---|
| `InternalResolutionScale` | integer 1..8 | Updates the 3D target after the current render. |
| `ScreenLayout` | `"vertical"`, `"horizontal"`, `"wide"` | Changes layout immediately. `wide` returns `ok:false` under the GL backend. |
| `SwapScreens` | boolean | Swaps main/sub placement. |
| `Upscale2DFilter` | `"Nearest"`, `"Sharp"`, `"Linear"`, or integer 0..2 | Changes the composite filter immediately. |
| `TouchControls` | `"auto"`, `"on"`, `"off"` | Changes the on-screen touch controls without reinitialising SDL. `SIM_TOUCHPAD` still has environment-variable precedence. |
| `G2Gpu` | boolean | Selects the GPU 2D compositor or CPU reference path for subsequent frames. |

For example:

```json
{"cmd":"set_config","InternalResolutionScale":4,"ScreenLayout":"wide","SwapScreens":false,"Upscale2DFilter":"Sharp","TouchControls":"on","G2Gpu":true}
```

Invalid values fail cleanly. Startup-only keys are not silently ignored;
for example `Renderer` returns `{"ok":false,"error":"Renderer requires restart",...}`.
The command changes the running configuration only and does not rewrite
`sim_config.ini`.

Example client: `tools/dazzling/headless_client.py`. For reusable headless repros and assertions (boot, warp, walk, screenshots, billboard/VRAM health checks), see `tools/dazzling/repro_lib.py` (`ReproSession`) and the overworld seam-crossing check in `tools/dazzling/test/check_seams.py`.

State (basic, step 2): without the game-side handler (step 3) `state` replies
`{"ok":true,"frame":N,"app":"unknown"}`. Step 3 replaces this with the full state.

## Game-side commands and state

Implemented (step 3) in `src/port/headless_game.c`. All return
`{"ok":true}` or `{"ok":false,"error":"..."}`.

| Command | Effect |
|---|---|
| `{"cmd":"warp","map":"MAP_HEADER_X","x":X,"z":Z,"dir":"DIR_NORTH"}` | Fly-style map change to that tile (`dir` optional, default `DIR_SOUTH`). Needs the field. Refused (`ok:false`) while a field task/script is running; retry after it finishes. |
| `{"cmd":"set_var","name":"VAR_X","value":V}` | Set a story var (field var pointer in the field, save vars otherwise). |
| `{"cmd":"set_flag","name":"FLAG_X","value":true}` | Set/clear a flag (same storage choice as `set_var`). |
| `{"cmd":"give_item","item":"ITEM_X","qty":N}` | Add items to the bag (`qty` defaults to 1). |
| `{"cmd":"remove_item","item":"ITEM_X","qty":N}` | Remove items from the bag; `ok:false` when they are not there. |
| `{"cmd":"objects"}` | Read-only list of the map objects that exist now: `{"ok":true,"objects":[{"localid":N,"name":"LOCALID_X","gfx":N,"x":X,"z":Z}]}`. Objects hidden by their `hidden_flag` (or removed by a script) are not created, so they are absent; the player is included (local id 255, no name). For visibility asserts in story tests. |
| `{"cmd":"save_objects_state"}` | Save-capacity diagnostics: eligible and capacity counts, and hashes of the object snapshot and the Underground entry behind it. |
| `{"cmd":"terrain_cull_state"}` | Last field frame terrain culling: whether the camera was eligible, and how many blocks were considered, drawn, culled, drawn as unverified fallbacks, or kept only for shadows. |
| `{"cmd":"spawn_map_objects","eligible":N,"border_clones":M,"follower":1}` / `{"cmd":"clear_spawned_map_objects"}` | Debug setup for save-capacity tests. Spawns invisible objects on the player tile, optionally flagged as real border clones or carrying the follower local id, and removes them again. |
| `{"cmd":"snapshot_field"}` | The field snapshot alone, for the save-capacity preflight test. It writes no save file.  |
| `{"cmd":"talk","localid":"LOCALID_X"}` or `{"cmd":"talk","object":N}` | Move the player to a free adjacent tile facing the object (matching its elevation), then start the object's script exactly as the A-button interaction does (`ScriptManager_Set`). Starting it directly, rather than pressing A, makes talk deterministic: a wandering NPC can step off the faced tile before a pressed A lands. Errors when no adjacent tile is free or a script is already running. The reply includes the object's and player's positions. |
| `{"cmd":"win_current_battle"}` | The Application window's **Win Current Battle** button. Queues the win on the live battle's context; the battle server takes it at the next point where no script, script task or player menu owns the screen, and the ending is the ordinary `subscript_battle_won` one. Replies `{"ok":true,"status":"pending"}` or `ok:false` with the reason (`no_battle`, `finished`, `link`, `playback`, `no_winner` for Safari/Pal Park/the catch tutorial). `state` carries the same status as `battle.admin_win`, plus `battle.command` and `battle.result_mask`, so a test can watch the request land. |
| `{"cmd":"sound","action":"cry","species":"SPECIES_X"}` | Sound commands for audio tests (`src/port/headless_sound.c`), meant to be paired with `SIM_AUDIO_CAPTURE`. Actions: `status`, `stop_all` (music and effects too, so a capture holds one sound on its own), `stop_cries`, `cry` (optional `form`, `mod` of `normal`/`echo`/`faint`/`pokedex`/`chorus`/`delayed`, `pan`, `volume`, `delay`) and `preload_pokedex`. A `normal` cry reports `started`, which is the player-heap allocation result; the moderated calls swallow it and report `started:null`. Every reply carries the same status: `players` (sequences NitroSystem holds per archive player, cries first), `ticks` and `player_status` from the sequencer's sixteen sequence-player slots, `channel_status`, `cry_playing`, `bgm` and `fanfare_pause`. |
| `{"cmd":"inspect","what":"objects\|billboards\|text\|ui\|weather\|camera"}` | Read-only subsystem diagnostics (`src/port/headless_inspect.c`). Returns `{"ok":true,"frame":N,"what":"...","data":{...}}` (see "Inspect diagnostics" below). |
| `{"cmd":"path", ...}` | A walkable route from the running game, or the reason there isn't one (see "Playing the game" below). Read-only. |
| `{"cmd":"changes","action":"begin"}` / `"report"` | Record what the game changes, then report it by name (below). Read-only, and nothing is recorded until `begin`. |
| `{"cmd":"heal_party"}` | Heal the whole party. Setup, not a Pokemon Center: no script runs and no time passes. |
| `{"cmd":"save"}` | Save in the game from the field, as the start menu's SAVE does without the dialogue. Refused while a field task runs, and when the map holds more objects than a save can. This is the one command here that writes `save.bin`. |
| `{"cmd":"set_party","slot":0,"species":"SPECIES_X","level":20,"item":"ITEM_X"}` | Put a new Pokemon in a party slot, or append one when the slot is the current count. `level` defaults to 50 and `item` to none; a slot that would leave a gap is refused. |
| `{"cmd":"set_weather","weather":N}` | Set the field weather by its numeric id, in the save's overworld state and on screen at once. |
| `{"cmd":"run_script","id":N}` | Start a field script by id, as a talk or a trigger would. Refused while a field task is already running. The id is the map's own script ordinal (or a common-script id), so it means something different on another map. |
| `{"cmd":"set_terrain_culling","enabled":true}` | Turn terrain culling on or off for the running configuration; `terrain_cull_state` reads what the last frame did with it. |
| `{"cmd":"swap_active_camera","swapped":true}` | Make a copy of the field camera the active one, the way a shop or a screen shake installs its own without touching the field's pointer. `swapped:false` puts the field's camera back. |
| `{"cmd":"set_shadow_sun","y_milli":N}` | Pin the shadow sun's height for pictures, in thousandths; a negative value (the default) gives it back to the time of day. |
| `{"cmd":"spawn_phenomenon","type":"grass"}` | Force a field phenomenon now: `grass`, `dust`, `water` or `shadow`, optionally at `"x"`/`"z"`. The reply is the state below. |
| `{"cmd":"phenomenon_state"}` | Whether a phenomenon is active, and its type, map, tile and steps left. |
| `{"cmd":"follower_state"}` | The following Pokemon: availability, species, shiny and large flags, tile, facing, mood, and whether it's hidden or waiting to emerge. |
| `{"cmd":"follower_talk"}` | Talk to the follower and return its emote, mood and message. Refused when it isn't out or is hidden. |
| `{"cmd":"set_follower","enabled":true}` | Turn the follower setting on or off for the running configuration. It doesn't rewrite the config file. |
| `{"cmd":"battle_decide","battler":0,"action":"move","move_index":0,"target":1}` | Queue one battle decision. Actions are `move` (by `move_index` or by `"move":"MOVE_X"`), `switch` (`party_slot`), `item` (`"item":"ITEM_X"`) and `run`; `"mega":true` rides along with a move. The reply says how many decisions that battler has queued. |
| `{"cmd":"battle_events"}` | The battle events recorded since the last call, as JSON. Reading them empties the queue. |
| `{"cmd":"start_battle","spec_path":"/abs/spec.json"}` | Build a battle from a JSON spec, or from an inline spec in the same command (`docs/battle_engine.md` owns the format). The party and bag come from the spec and the real ones return afterwards, so a loss doesn't black out. Needs `field_ready`. |

Names (`MAP_HEADER_*`, `VAR_*`, `FLAG_*`, `ITEM_*`, `SPECIES_*`, `DIR_*`,
`LOCALID_*`) are resolved from the build's generated data
(`generated/*.txt` enum sources, `res/field/maps/*/events.json`,
`include/constants/map_object.h`) by `tools/dazzling/gen_headless_names.py`,
which runs at build time and emits `headless_names.{h,c}`. Nothing is
hand-maintained. `LOCALID_*` ids are scoped to the current map.

`state` replies (step 3, full form):

```json
{"ok":true,"frame":N,"overlay":<FS overlay id>,
 "app":"field"|"battle"|"other",
 "map":"MAP_HEADER_X","map_id":N,"field_ready":true|false,
 "player":{"x":X,"z":Z,"dir":"DIR_NORTH"},
 "script":{"id":N,"offset":N} | null,
 "message_waiting":true|false,
 "signpost_active":true|false,
 "party":[{"species":"SPECIES_X","species_id":N,"level":N,"hp":N,"max_hp":N,"held_item":"ITEM_X","form":N,"moves":["MOVE_X",...]}],
 "battle":{"turn":N,"waiting":true|false,
           "battlers":[{"battler":N,"species":"SPECIES_X","species_id":N,"level":N,"hp":N,"max_hp":N,"held_item":"ITEM_X"}]},
 "vars":{"VAR_X":N},"flags":{"FLAG_X":true},"bag":{"ITEM_X":N}}
```

- `map`/`player`/`script` appear in the field; `battle` appears in battle
  (`waiting` = the action menu is waiting for input); `party` is always present
  once a save is loaded. `script.offset` is the byte offset of the running
  script's program counter in its script data, or -1.
- `field_ready` (field only): the field map is running and no field task (a
  script, the return from a battle, a warp) is active. `start_battle` is only
  accepted then; otherwise it fails with `field busy ...` and can be retried.
- `vars`, `flags`, `bag` appear only when requested:
  `{"cmd":"state","vars":["VAR_X"],"flags":["FLAG_X"],"bag":["ITEM_X"]}`.
  Unknown names report -1/false rather than failing the whole reply.
- `memory` appears in `state` when requested (`{"cmd":"state","memory":true}`),
  same shape as the standalone `memory` command:
  ```json
  {"memory":{"heaps":[{"id":5,"name":"BATTLE","size":2949120,"used":123456,"peak":234567,"peak_size":2949120,"blocks":42}],
             "vram":{"tex_kind":"lnk","tex_total":524288,"tex_free":400000,
                     "pltt_kind":"lnk","pltt_total":98304,"pltt_free":90000}}}
  ```
  `size` is the port-scaled (4x DS) heap size; `peak` is peak-ever used
  bytes since boot; `used` counts direct NNS-allocator allocations too.
  Only heaps with a live size or a recorded peak are listed. VRAM
  totals/free are -1 when unknown (frame managers, or before any manager
  is initialised). VRAM is not enlarged: sizes are DS hardware limits.
- `overlay` is the numeric FS overlay id (the application templates have no
  string names in the binary); `app` is the semantic classification.
- `talk`'s A press and `warp`'s map change take effect over the following
  frames; step and re-read `state` to observe the result.

## Playing the game: routes, waits and reports

Three commands answer the questions a tester used to answer with a polling
loop of their own: how do I get there, when has it happened, and what did
that change? They're in `src/port/headless_path.c` and
`src/port/headless_play.c`, and the verbs that drive them live in one place,
`tools/dazzling/repro_lib.py`, which `debug_repl.py do` and the scenario
runner both call. Nothing here writes to the game. Sampling runs only while
a command that needs it is active, so an ordinary game and a lockstep run
that never asks behave exactly as they did before, byte for byte.

### `path`: a route the game itself vouches for

```json
{"cmd":"path","x":174,"z":796}
{"cmd":"path","localid":"LOCALID_COUNTERPART"}
{"cmd":"path","warp":2}
{"cmd":"path","map":"MAP_HEADER_JUBILIFE_CITY"}
{"cmd":"path","map":"MAP_HEADER_JUBILIFE_CITY","x":174,"z":796}
{"cmd":"path","exits":true}
```

The search doesn't copy the movement rules. It places the player's own map
object on a candidate tile, asks `PlayerAvatar_CheckCollision`, and makes
the same height and bridge updates a real step makes, then it puts every
field back exactly as it found it before replying. People and objects in
the way, ledges in their one direction, stairs, slopes, a bridge you can
walk over or under, water while surfing, directional tiles and dynamic gym
furniture all behave here the way they behave under the player's feet,
because there's no second copy of those rules to drift away from the first.
A tile's height and bridge level are part of its identity, so Victory
Road's bridge and the cave floor underneath it are different places that
happen to share coordinates; `"bridge":true` or `false` names one of them
outright, and a person is only reached at their own level.

A route to someone ends on a tile you can talk from, which includes the far
side of a counter, and the reply's `face` is the key that turns you toward
them. Doors and warp tiles are never stepped on unless they're the target,
and an exit you have to press out of gets that press as its last step.
`exits` lists a map's doors, escalators, panels and exits with where each
one leads. A map on this matrix is walked to across the border; a tile on
another matrix answers `other_map` with the exit that leads there, when one
does.

Only loaded chunks are searched, since terrain the game hasn't loaded
reports no collision at all. A target beyond them returns the best partial
route toward the edge with `"found":false,"reason":"unloaded"`, and the
caller walks it, lets more ground load, and asks again. When there's no
way, the reply says how far the search got and what blocks it: `wall`,
`water`, `object`, `surrounded`, `outside`, `forced_tile` or `no_gap`.
The pool holds every chunk the game can load at once, every tile in them,
and each way of standing on one the search keeps apart, so open sea while
surfing can't drain it; a search that still runs out of room says
`search_limit` and admits it can't tell you whether there's a way, rather
than calling it a wall (`"node_limit"` shrinks the pool on purpose, which
is how the test proves it). Surfing is part of a node's identity, because
stepping onto a beach dismounts you: a route that cuts across one and back
into the sea isn't a route, and a partial route toward unloaded sea stays
on the water. When a whole map was asked for and the search closes without
a gap, the reply carries this map's exits, since a walled city's way on is
a gate building.

By preference a route avoids tall grass, trainers who can see you (by the
field's own sight search, so a beaten trainer and an interrupted sight
line don't count) and story trigger tiles that would fire right now.
`"avoid":[...]` picks which, and `"avoid":false` drops the preference. The
reply's `hazards` names what the route still crosses either way, because
sometimes the bridge a trainer watches is the only bridge.

```json
{"ok":true,"frame":341,"found":true,"complete":true,"map":"MAP_HEADER_ROUTE_202",
 "from":[174,814],"cost":4160,"visited":360,
 "steps":[["UP",174,813,"walk"],["UP",174,812,"walk"],...],
 "hazards":{"grass":[],"trainers":[{"tile":[174,808],"localid":2,
   "name":"LOCALID_YOUNGSTER_LOGAN"}],"triggers":[]},
 "step_count":10,"steps_truncated":false,"truncated":false}
```

A step is `[key, x, z, kind]`, where the kind is `walk`, `jump`, `door`,
`warp` or `exit`. The reply stays inside the 16 KB buffer: `steps_truncated`
says the route itself was cut, and a caller that sees it walks what it got
and asks again. Ice, spinners and bike slopes slide or throw the player, so
the search treats them as walls and says so when they were the only way on.
The Distortion World, Canalave's platforms, Sunyshore's gears, Veilstone's
punching bags, a lift room, changed gravity, cycling and walk-through-walls
all refuse with the reason rather than guessing. Eterna's flower clock sits
still between scripts and its dynamic collision is already part of the
game's answer, so it routes normally.

### `until`: stop on the frame it happens

`step`, `press` and `touch` take an `until`. The game checks it before the
first frame and after every frame, so the command stops on the first frame
where it holds, runs none at all when it already does, and never runs more
than `frames`. Without `until`, these commands behave exactly as they did.

```json
{"cmd":"step","frames":600,"until":{"map":"MAP_HEADER_JUBILIFE_CITY"}}
{"cmd":"press","keys":["UP"],"frames":300,
 "until":{"any":[{"tile":[174,796]},"in_battle","script_running"]}}
{"cmd":"step","frames":4000,"until":{"var":"VAR_ARC2_PROGRESS","op":">=","value":31}}
```

```json
{"ok":true,"frame":1234,"until":{"met":true,"frames":283,"reason":"met",
 "true_parts":["map=MAP_HEADER_JUBILIFE_CITY"],"truncated":false}}
```

`true_parts` names the parts that held, in the order they were written, so
a timeout still shows how close the game came. A `not` reports its leaf
with the negation attached, and only when the negation is what held.

The conditions are a small fixed set. Bare names: `script_finished`,
`script_running`, `player_free`, `message_waiting`, `in_battle`,
`battle_waiting` (the command menu is waiting). `player_free` is the game's
own "ready for the next input" check rather than `MapObject_IsMoving`,
because the grid tile changes when a step is queued, several frames before
the sprite arrives. Objects: `{"text_contains":"Alice"}`,
`{"map":"MAP_HEADER_X"}`, `{"tile":[x,z]}`, `{"area":[x0,z0,x1,z1]}`,
`{"var":"VAR_X","op":">=","value":31}`, `{"flag":"FLAG_X","value":true}`,
`{"item":"ITEM_X","value":1}` (at least that many, unless `op` says
otherwise), `{"object":"LOCALID_X"}`, `{"object_gone":"LOCALID_X"}` and
`{"music":"SEQ_ROAD_A_D"}`, joined with `all`, `any` and `not`. One
condition goes in one object, with `op` and `value` as its details.

Names are checked when the condition is armed, never during the wait. An
unknown condition, variable, flag, item, map, object or song refuses before
a single frame runs, with the closest valid name. `text_contains` looks at
what the game has drawn since the command began, plus the message that's
still open; a label drawn earlier lives in VRAM only, and this doesn't
pretend to read it back.

### `changes`: what that did

```json
{"cmd":"changes","action":"begin"}
{"cmd":"changes","action":"report"}
{"cmd":"changes","action":"begin","everything":true}
```

Recorders stack up to four deep, so the summary a whole `do` line prints
and the dialogue one verb inside it collected don't fight over one slot.
`peek` reports without ending the recording, and `cancel` drops it.
`begin` answers with an `id`, and `report`, `peek` and `cancel` take that
id: a report for an outer recording refuses while an inner one is open,
and an id that's already gone refuses too, so no verb can end a recording
some other verb began. The Python verbs unwind theirs in a `finally` and
look at what `begin` answered, because a verb that raises used to leak its
recorder until a long session reported "Changed: nothing" while things
were changing. A line that couldn't be recorded says that instead.

A report names story variables and flags with their old and new values,
items, money, badges, the party (identity before slot, so a reorder reads
as a move; level, HP, status, moves, species and held item ride along), the
place at both ends, people who appeared, left or moved, every text shown in
between, the music, and each battle with its kind, the trainer by name (`TRAINER_YOUNGSTER_LOGAN`, with the id beside it), turns, battlers
and result. Beating Gardenia reports `VAR_ARC2_PROGRESS 29 -> 31` beside
the badge, the TM and the battle, which is exactly the line whose absence
gives away a build where the win never advances the story.

Text is captured at the printer, the one place dialogue, signs, battle
messages, menus and shops all pass through, so a line that's drawn and gone
again between two commands still lands in the report. Identical lines fold
into a count, since a menu redraws its labels whenever the cursor moves.
Variables keep a trail of the values they took and flags keep their toggle
count, fed by hooks in the script variable commands and the flag setters
plus one sampling pass per frame for the C code that writes through a
pointer. A flag set and cleared again inside one step therefore reports
itself as undone instead of vanishing.

What changes by itself stays out: step counters, the VS Seeker battery,
daily random choices, map-local scratch a zone load just cleared, and
experience that didn't buy a level, status or move. `"everything":true`
keeps all of it. Story comes first in the reply and scenery last, and each
entry is checked against what remains of the 16 KB buffer, so a report that
has to be cut loses the people who wandered rather than the variable that
advanced. `truncated` and `omitted` say what went.

### One way to use them

`ReproSession` carries the verbs (`go`, `talk`, `read`, `fight`, `until`,
`choose`, `menu`, `save_game`, `shot`, `changes_begin`, `report`, `do`),
and each one says why it stopped. `go` walks with real key presses, replans
when someone steps into the way or more ground loads, and stops on a script
or a battle unless `keep_going` reads and fights through them. `read`
returns every line shown; `fight` wins outright, takes a move slot, a
`MOVE_` name or a list of them, or runs.

The same verbs play from a shell, on a persistent session:

```sh
tools/dazzling/debug_repl.py do mygame "go 170 827; talk LOCALID_COUNTERPART; read; fight; until map=MAP_HEADER_JUBILIFE_CITY max 600; shot after"
tools/dazzling/debug_repl.py do help
```

Every line ends with where the player is, what changed, what was said, and
why it stopped if it stopped early, so it reads fine without this document.
`do help` lists each verb with one example. Scenario files get `go`,
`changes`, `until` and `expect_changes` steps through the same functions;
`tools/dazzling/test/README.md` shows their shapes.

`tools/dazzling/test/test_play_commands.py` drives all of it in the real
game, and `static_checks.py --check protocol_docs` keeps this document's
command list honest.

### Inspect diagnostics (`inspect`)

`{"cmd":"inspect","what":"..."}` (`src/port/headless_inspect.c`) exposes read-only
subsystem snapshots for `objects`, `billboards`, `text`, `ui`, `weather`, and `camera`.
The simulator answers `{"cmd":"inspect","what":"render"}` itself, with the
effective renderer, SDL GPU driver and device (empty on GL), GPU 2D and wide
state, internal scale, frame and 3D sizes, and which post effects ran.

`{"cmd":"inspect","what":"billboards"}` returns up to 64 active billboards across
all active `BillboardList` registries (subject to the 16 KB reply buffer, setting
`truncated: true` if any billboards were omitted), plus aggregate counters across
every active billboard:

```json
{"ok":true,"frame":N,"what":"billboards","data":{
  "list_count":4,
  "billboards":[
    {"list":0,"pos_fx":[36700160,0,43909120],"visible":true,"draw":true,"anim":0,
     "state":3,"frame":0,"tex_idx":0,"pltt_idx":0,"tex_count":8,"tex_oob":false,
     "tex_addr":32768,"pltt_addr":4096,"vt":false}
  ],
  "active_lists":1,"count":12,"active":12,"visible":12,"drawn":12,
  "oob_count":0,"zero_tex_count":0,"truncated":false}}
```

Per-billboard fields:
- `list`: registry index of the owning `BillboardList`.
- `pos_fx`: `[x, y, z]` fixed-point world position.
- `visible`: `state != BILLBOARD_STATE_INACTIVE`; `draw`: billboard draw flag; `anim`: `animNum`.
- `state`: integer `BillboardState` (`0`=inactive, `1`=initialized, `2`=VRAM transfer, `3`=active).
- `frame`: integer frame index (`frameNum >> 12`).
- `tex_idx`, `pltt_idx`: texture and palette indices resolved via `BillboardGfxSequence_GetTexPlttIndexAt` at `frame` (`-1` when `gfxSequence` is empty/NULL).
- `tex_count`: `animTexture->dict.numEntry` (`0` when `animTexture` is NULL).
- `tex_oob`: `true` when `draw` is true, `animTexture` is non-NULL, `gfxSequence` is valid, and `tex_idx` is outside `[0, tex_count)`.
- `tex_addr`, `pltt_addr`: unsigned integer VRAM byte addresses from `NNS_GfdGetTexKeyAddr(texKey)` and `NNS_GfdGetPlttKeyAddr(plttKey)`.
- `vt`: `true` when `vramTransfer != NULL`.

Top-level health counters (counted over all active billboards, even when `truncated` is true):
- `oob_count`: number of billboards with `tex_oob == true`.
- `zero_tex_count`: number of drawn billboards whose `texKey == NNS_GFD_ALLOC_ERROR_TEXKEY` (0).

Helper library and regression check:
- `tools/dazzling/repro_lib.py` (`ReproSession`): stdlib-only context manager for headless boot, warp, walk, screenshots, `assert_billboards_healthy()`, and `assert_vram_healthy()`.
- `tools/dazzling/test/check_seams.py`: walks key overworld town/route seams (Route 209 <-> Solaceon Town Band B with city-entry cinematic, Solaceon Town <-> Route 210 South Band A, Route 201 <-> Sandgem Town, Route 202 <-> Jubilife City) and asserts billboard and VRAM health at every crossing.

## Script hot-reload (debug)

Resident archives stay in RAM for the life of the process, and the two debug
archives (`fielddata/script/scr_seq.narc`, `msgdata/pl_msg.narc`) read an
owned copy from their first load rather than mapping the file. That's what
makes an in-place rebuild safe: the running game never touches bytes the
build is rewriting, and a reload can swap in fresh copies when you're ready.
Every other archive keeps the mapping fast path where the platform has one.

1. Edit `res/field/maps/<map>/scripts.s` (and/or its text in `res/text/`).
2. Rebuild the script/text targets and the file-copy step that lays them
   out where the game reads them (`fielddata/script/scr_seq.narc`,
   `msgdata/pl_msg.narc` under the build root):
   `ninja -C build_linux pokeplatinum.us`
   (on the Mac build tree: the same target under `build_macos`; a plain
   incremental `ninja` does the same when only scripts/text changed).
3. Reload: press **Reload Scripts** in the backtick GUI's pokeplatinum
   window, or send `{"cmd":"reload_scripts"}` headless. Both go through the
   same path at a frame boundary, so they behave identically. The reply
   carries the map name/id, script archive id, text bank id and the fresh
   sizes, even when a size hasn't changed:
   `{"ok":true,"map":"MAP_HEADER_...","map_id":N,"script_archive":N,"text_bank":N,"script_bytes":N,"text_bytes":N}`.
   The next script that starts (talk, bg event, trainer sight) uses the
   rebuilt files.

The two archives move as one generation. The reload reads and validates both
candidates and the current map's members first, and only then publishes them
together, so a missing, truncated or half-built file fails with
`"reload failed: ..."` and leaves both archives on the generation they had.
Handles opened before the reload — an on-demand message loader, say — keep
reading the generation they pinned until they're freed.

The reload is refused while a script is running anywhere in the field task
chain, including below a child it called such as a map change
(`"a script is running; reload deferred until it finishes"`; the GUI shows
the same as a deferred message). It doesn't patch a live program counter,
and it doesn't reload object events either: new script *labels* are resolved
by their ordinal in the map's script file, so appending entries keeps
existing script ids valid, while a new object event for a new label wants
`reload_map` below, which re-enters the map for you.

`tools/dazzling/test/test_reload_scripts.py` drives this end to end, and
`test_narc_resident.py` covers the parser, pinning and concurrent reads
underneath it. `SIM_NARC_FORCE_HEAP=1` makes every archive read an owned copy,
which is the Windows backing, for checking that path elsewhere.

## Live reload for maps and cameras (debug)

`tools/dazzling/live.py` is the ordinary way in: `run` starts the game on a
copy of your save with live reload on, `build` rebuilds only the data, and
`watch` does that whenever a source changes. The game side is one
generation, staged and checked as a whole before anything is published:
land data (model, collision, heights, props), matrices, area data, map and
prop textures, prop models and material shapes, area lighting, texture and
prop animations, object events, encounters, preload lists, scripts, text,
and `fielddata/camera_zones.dat`. That camera file comes from compiling the
table slice of `src/overlay005/field_camera_zones.c` itself, so the table
stays in that file, comments and all, and can't drift from the data. The
game uses its compiled table until a reload installs the file.

A broken, missing, truncated or half-written file refuses the whole
generation with the file and the value that failed, and the running game
keeps its exact previous bytes. Handles opened earlier keep the generation
they pinned. Changing the number of header-indexed members (maps, events,
scripts and their neighbours) needs a full build, because the compiled map
headers no longer match; the refusal says so. The Distortion World's own
archives (`tw_arc`, `tw_arc_attr`, `tw_arc_etc`) aren't covered, and a
reload there is refused rather than half-done.

Showing the generation depends on what changed:

- A visual change to this map or a loaded neighbour finishes and restarts
  the field map the way the game already does after a battle, with the
  matrix refreshed between the two halves. The player, follower, people,
  music, weather and story state stay; if the player's tile became a wall
  or lost its ground, they move to the nearest walkable tile and the reply
  says so. Terrain skipping and preloaded neighbours read the new data,
  because the land manager is rebuilt too.
- This map's object events, or `"reenter":true`, use the ordinary
  map-change task into the same tile, because events only spawn on entry.
- Scripts, text, encounters, init scripts and camera-only changes need no
  rebuild. A far-away edit publishes quietly and says it changed elsewhere.

While a script, battle, menu, fade, map change or cutscene is running, the
reply is `"status":"deferred"` and the field frame applies the reload by
itself as soon as the player is free. Automatic polling never runs under
lockstep, so a run stays deterministic unless it sends the command. In a
window, `LiveReload` (off by default; `SIM_LIVE_RELOAD` wins) polls about
once a second and toasts the result; Cmd+R (Ctrl+R elsewhere) and the
backtick GUI's Reload Map button do it at once. While it's off, nothing is
polled.

The reply lists `archives` (path, changed members, member ids), `camera`
(count and digest beside the compiled table's), `changed` reasons,
`action` (`none`, `data`, `rebuild`, `reenter`), `player_moved`, `busy`,
`stage_ms`/`rebuild_ms`, the current map's `ids`, and live generations and
resident bytes. `tools/dazzling/test/test_live_reload.py` drives it end to
end.

## Asserts, crashes, watchdog

Implemented (step 4).

- `GF_ASSERT` carries file, line and the stringified expression
  (`include/global/assert.h`). It is keyed off `PM_KEEP_ASSERTS`: defined in
  dev/asan builds, absent in release, where `GF_ASSERT` compiles to nothing
  (the `build_variant` option from perf-game controls this; currently the
  port build defines it unconditionally).
- On PC builds, a failure (`src/error_handling.c`) behaves as follows:
  - Headless/control: always fails loudly - `GF_ASSERT <file>:<line>: <expr>`,
    a state dump and a symbolized backtrace (`backtrace()`/
    `backtrace_symbols_fd`; `-rdynamic` on Linux) to stderr, then exit 134.
    The interactive `EnableAsserts` config does not gate this.
  - Interactive with asserts enabled in the config: the same info is appended
    to `log.txt`, shown in an SDL message box, and the process exits 134
    instead of hanging silently. With asserts disabled in the config, the
    old behaviour (return and continue) is kept.
  - The simulator's own `SDK_ASSERT` (`SIM_handleAssertionFailure`) routes
    through the same reporter in headless mode.
- Best-effort signal handlers for SIGSEGV/SIGBUS/SIGABRT/SIGFPE are installed in
  headless/control mode: they print the signal, the frame count and a
  backtrace to stderr, then exit 134. (Not installed interactively, so macOS
  crash reports in `~/Library/Logs/DiagnosticReports` keep working there.)
- Watchdog: `SIM_WATCHDOG_SEC=<n>`; on by default in headless/control mode
  with n=30 (`SIM_WATCHDOG_SEC=0` disables). If no frame completes for n
  seconds it dumps state (via the `state` handler) plus a backtrace to
  stderr and exits 124. It never fires while lockstep control is blocked
  waiting for a command, so an idle client is not a freeze; if inputs are
  being sent (frames granted) and frames stop completing, it fires.

## Sanitizer build

Implemented (step 5): the `asan` build variant (`tools/macos/build.sh asan`, meson `-Dbuild_variant=asan`)
instruments the whole PC build (game, simulator and host tools) with ASan + UBSan.
It adds `-fsanitize=address,undefined -fno-omit-frame-pointer` to compile and
link. (On the Linux devserver the build also needed static sanitizer runtimes
and `-Wl,--allow-shlib-undefined`; those GNU-ld flags are not in meson.build,
because Apple ld rejects them.)

Build (Linux):
```sh
python3 subprojects/meson-1.12.0/meson.py setup -Dbuild_target=linux -Dbuild_variant=asan \
  -Ddefault_library=static --native-file=... --cross-file=meson/cross_pcport_linux.ini build_asan
ninja -C build_asan
ASAN_OPTIONS=detect_leaks=0 ./main   # plus SIM_* as usual
```
macOS (Apple silicon): `tools/macos/build.sh asan` configures `build_macos_asan`. The SDK marks
`sprintf` deprecated under `-fsanitize=address` and the host tools build with `-Werror`, so the
variant adds `-Wno-error=deprecated-declarations`. To skip the full asset build, copy an
up-to-date `build_macos_release`, run `meson configure <dir> -Dbuild_variant=asan` and
`ninja -C <dir> main`. Run the game tools with every report kept rather than the first one:
```sh
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:log_path=/tmp/asan/log
export UBSAN_OPTIONS=halt_on_error=0:print_stacktrace=1:suppressions=$PWD/tools/dazzling/test/ubsan_suppressions.txt:log_path=/tmp/asan/log
python3 tools/dazzling/test/gen5_suite.py --game build_macos_asan/main --tier smoke -j 2
```
(`atos` cannot symbolize from the sandboxed runs, so the frames carry function names without
lines; the UBSan header line still names the file and line.)

On this devserver the GCC 15 toolset lacks the 64-bit sanitizer runtime;
the build was linked against clang compiler-rt archives via `LIBRARY_PATH`
(scratch only, not part of the repo build). On macOS / perf-game's toolchain
the option works as-is.

Findings from running one test save (boot -> field -> warp -> talk) through
the ASan build are listed in the step-5 section of the status report; the
headline items are a simulator DMA register-block over-read at boot
(`mi_dma.c`, not fixed - needs the register layout work) and several build
tool over-reads (fixed).

## Mark this moment

The player presses Cmd+B on a Mac, F9 on any desktop (unless they bound
F9 to the pad themselves; F8 pauses, and the defaults leave F9 free), or
**Mark This Moment** in the iOS menu and the debug window, and keeps
playing. The game writes `marks/<date-time>/` beside the save file, which
is Application Support on a Mac and Documents on iOS, so the Files app
shows it. `{"cmd":"mark","dir":"/abs/folder","note":"..."}` does the same
in lockstep: `dir` is the mark folder itself and is optional, and the
reply waits for the worker, so every file is complete when it arrives.
`{"cmd":"rage_shake","dir":"/abs/folder","note":"...","author":"...","send":true}`
runs the same capture and, when `send` is true (default), zips the folder
and uploads it to `BugReportUrl` (`SIM_BUG_REPORT_URL` / `DZBugReportURL`),
returning `uploaded` and `message` alongside the mark reply fields.

```json
{"ok":true,"frame":1881,"dir":".../marks/2026-12-25_13-42-30","exact":false,
 "app":"menu","where":"MAP_HEADER_JUBILIFE_CITY (145, 760), in the bag","worker_ms":11.6}
```

| File | What it holds |
|---|---|
| `picture.png` | The frame the player saw. An interactive mark suppresses ImGui for that frame, so no toast, badge or menu is in it. |
| `save.sav` | A normal 512 KB save, when there is one to give. |
| `mark.json` | Version and both git revisions, platform, renderer, layout and the settings that change how things look or play, the game clock, the save said plainly, and the state: map, place, direction, application, running script, text on screen, party, bag, battle, and the story variables and flags that are set, by name. |
| `input.json` | Keys and touches for the last 3,600 frames the game advanced, one entry per frame. |
| `log.txt` | The last 200 lines of the game's log, when the platform writes one. |
| `note.txt` | The player's sentence, when they typed one in the menu or the debug window. |

**When the game cannot be saved.** A battle, a cutscene, a menu, a fade
or a map change has no honest save of its own, so the game keeps the last
moment the player could walk freely. It takes one when a field task, a
child application or a screen fade is about to start from a free field,
and one when the field becomes free again. `mark.json` then says
`"exact":false` with how many frames earlier the save is, where it stands
and why, in words. Before anyone has stood in the field there is no such
moment, so a title-screen mark carries the picture and the state with no
save, and it doesn't claim the party of a save nobody is playing.

**It doesn't change the game.** `SaveData_BuildImageCopy` builds the
flash image a save would write from private copies of the save data and
the flash, because `SaveData_Save` advances its own counters and offsets
and the simulator's transaction rollback forgets the loaded image. No
write reaches `save.bin` or its backup. `test_mark.py` runs one lockstep
script with marks and one without and requires identical state replies,
screenshots, random seed and real save afterwards; at a free moment the
mark's save is byte-identical to an in-game save on that frame. The one
deliberate difference is the Poketch save event, whose only listener is
the Dot Artist: running it would change the save data in memory.

**Cost.** The game thread reads the picture back, asks the game for its
state and copies the input ring; one worker thread writes everything, and
the folder takes its final name only once every file is complete. A folder
that cannot be written gives a clear toast and leaves nothing behind.
Every exit and restart path, and iOS backgrounding, waits up to ten
seconds for queued marks and notes, so marking a bug and quitting at once
keeps the mark. The next mark clears temp folders whose process is gone,
and leaves a live process's folder alone.
`mark.json` records the timings. On Linux software GL the readback is the
expensive part, around 5 ms of a 6 ms total, while a free-moment snapshot
costs a few tenths of a millisecond. The per-frame work otherwise is one
input sample and a few pointer checks. `MarkMoments=false` in
`sim_config.ini` turns the key, the buttons, the ring and the snapshots
off. Nothing is deleted by itself and nothing is sent anywhere; the debug
window shows how many marks there are and how large they are.

`tools/dazzling/mark.py` is the agent's side:

```sh
python3 tools/dazzling/mark.py list                     # the Mac's data folder; --dir elsewhere
python3 tools/dazzling/mark.py show last
python3 tools/dazzling/mark.py open last                # a persistent debug_repl session
python3 tools/dazzling/mark.py open last --replay       # and the recorded input since the save
python3 tools/dazzling/mark.py open last --window       # the real window, on a copy
```

A mark is named by its folder, by a date or part of one, or by `last`.
Opening one copies its save into a run folder with its clock, layout and
settings, boots it directly, and says where the session stands and what
to do next. Headless runs keep the app's effects off unless asked, so an
interactive mark gets that asking done for it. `--replay` loads the save,
feeds the recorded frames back in order, marks the result and compares
the two marks, because a replay that drifted should say so rather than
look like a reproduction. Main-screen clicks are recorded but not
replayed, since the protocol cannot inject those yet, and the report
counts them. A `press` may carry `"touch":true,"touch_x":X,"touch_y":Y`
so a recorded frame never has to choose between the keys and the panel.

`ReproSession(mark=<folder>)` in `tools/dazzling/repro_lib.py` starts a
test script from a mark, and `mark_moment(folder, note)` takes one.
`SIM_DEBUG_MARK_FRAME=<frame>[,<frame>]` is the key press without a
keyboard, which is how the tests exercise the toast and the picture.

`tools/dazzling/test/test_mark.py` covers the field, a step in progress, a
house, the Bag, a script, a battle, a map change, the Distortion World
cutscene, the title screen, a new game, two marks in one second and a
folder that cannot be written. The follower needs `follow_mon.narc`, so
the suite says plainly when a build hasn't got it (`--require-follower`
makes that fatal).
