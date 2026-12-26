# macOS (Apple silicon) build

Private fork of [cybervisi0n/pokeplatinum](https://github.com/cybervisi0n/pokeplatinum) (`pc_port`) with a macOS target.
AI-assisted; not for upstream (that project does not accept AI-written pull requests). Do not publish builds: they contain the game's assets.

## Build

```sh
brew install sdl3 nasm ninja arm-none-eabi-gcc gcc@14 libpng pkg-config
tools/macos/build.sh release
open "build_macos_release/Dazzling Platinum.app"
```

The game files are built from this source tree (no ROM needed). The app keeps its own files in
`~/Library/Application Support/Dazzling Platinum`: `save.bin` (your 512 KB raw save),
`sim_config.ini` (window, scale, keys), `sim_config_prj.ini` (gameplay & Metal FX), `log.txt`.

The iOS build is described in `docs/ios.md`.

## Controls (defaults, `sim_config.ini`)

| DS | Key |
|---|---|
| D-pad | Arrow keys |
| A / B | Z / X |
| X / Y | C / V |
| L / R | Q / E |
| Start / Select | Return / Right Shift |
| Touch screen | Mouse on the bottom screen |
| Fast-forward: hold for up to 4x (`SIM_FAST_FORWARD_SPEED=<1.5–16>` changes it) | Space |
| Frame cap on/off (uncapped) | Tab (classic layout) |
| Wide layout: toggle sub-screen panel | Tab or P (also click the tab handle at the right edge; click the chevron handle on the open panel to close) |
| Settings and debug menu | ` (grave accent) |
| Export the save (.sav) | Cmd+E (or Export save… in the ` menu) |
| Import a save (.sav or DeSmuME .dsv), then restart | Cmd+I (or Import save… in the ` menu) |
| Pause / resume (stops the sound too) | F8 (fn+F8 on a Mac keyboard, where F8 is the media play key) |
| Mark this moment | Cmd+B, or F9 |
| Rage Shake / Report bug | Cmd+Shift+B |
| Quit | Cmd+Q |

While fast-forwarding, a badge in the top-right corner shows the speed (`MAX` when the frame cap is off); while paused it shows PAUSED.

**Mark this moment.** See a bug, press Cmd+B or F9, and keep playing. The game leaves a folder in `marks/` beside your save with the picture you saw, a save an agent can load to stand where you stood, the state in plain JSON, the last minute of input and the log, and a short message says where it went. A battle, cutscene or menu cannot be saved as it stands, so those marks carry the last moment you could walk freely and say how much earlier that was. Your own save is never touched, nothing is deleted by itself and nothing is sent anywhere. The grave-accent menu has the same button, a box for a sentence about the last mark, and the count and size of your marks. `MarkMoments=false` in `sim_config.ini` turns it off. Agents open a mark with `python3 tools/dazzling/mark.py open last`.

### Rage Shake / Report Bug

Press **Cmd+Shift+B** on macOS (or **shake the iPhone** on iOS) to capture a mark and send a playtest bug report straight to GitHub Issues. A short dialog lets you add your name and a note; when configured, the app zips the mark archive and uploads it to the Cloudflare Worker relay, which attaches the archive to the `playtest-marks` Release and files a GitHub Issue.

- **Relay & build setup:** see `tools/rage_shake/worker/README.md` to deploy the Worker and stamp a built `.app`/`.ipa` with `tools/rage_shake/configure_playtest_build.py` (no tokens are ever committed to git).
- **Reproduce any filed issue:**
  ```sh
  python3 tools/dazzling/mark.py open --issue <N> --replay
  ```

## Renderer (SDL GPU / OpenGL)

The simulator has two render backends. The SDL3 GPU backend (Metal on
macOS, Vulkan elsewhere) is the default. OpenGL is the fallback: set
`Renderer=gl` in `sim_config.ini` under `[General]`, or pick "OpenGL" in
the config window (grave-accent menu, restart to apply). `SIM_RENDERER=gl`
still wins over the config key when set, and a requested GPU backend with
no creatable GPU device falls back to OpenGL with a log line. The GPU
backend is pixel-near-identical to OpenGL (a few pixels differ at sharp
3D edges from driver bilinear rounding; the scenario suite records the
allowances as `tolerance_gpu`).

Row-based effects are on by default: background waves such as
Extrasensory and Acid Armor displace the background a scanline at a
time, and the circle wipes around the Town Map and encounters open as
circles, both at their original cadence. `RowEffects=false` under
`[General]` in `sim_config.ini` (or `SIM_ROW_EFFECTS=0`) keeps the old
one-line rendering for comparison.

`CorrectedLighting=true` in `sim_config.ini` under `[General]` reads
model normals and light directions with their sign, the way the DS
packed them. The default keeps the older unsigned reading, because the
scenes were tuned around how it looks; the corrected one changes how
brightly a lot of 3D is lit. It takes effect on the next start, and
`SIM_CORRECTED_LIGHTING=1` or `=0` wins over the config key.

The ordinary field camera skips terrain blocks it and the shadows can't
reach, which leaves the picture alone while saving most of the field's CPU
time. Scenic and scripted cameras always draw everything, and
`FieldTerrainCulling=false` in `sim_config_prj.ini` (or
`SIM_FIELD_TERRAIN_CULL=0`) turns the culling off outright.

**Saves.** The game keeps its save in `~/Library/Application Support/Pokemon Platinum/save.bin`, a raw image of the cartridge's
512 KB flash: the same format as a `.sav` from DeSmuME (File > Export/Import Backup Memory), melonDS or a cartridge dump, so an
exported save opens in those emulators and theirs open here. Import also reads DeSmuME/OpenEmu `.dsv` files (OpenEmu keeps them in
`~/Library/Application Support/OpenEmu/DeSmuME/Battery Saves`). Before an import the current save is copied to `save-backups/` in
that folder; the game restarts to load the imported one.

A game controller is supported by the port (not tested on macOS yet).

## What the macOS target changes

- `meson/native_macos_port.ini`, `meson/cross_pcport_macos.ini`: the port builds natively with clang, configured as the `linux`
  target plus `SDK_BUILD_MACOS` (the host machine says x86_64 only to satisfy meson's nasm check, as the NX build does).
- `tools/macos/trainer_ai_macho.sh`: Apple's assembler cannot fold the trainer AI script's label arithmetic; it is assembled as ELF
  with arm-none-eabi-as and its bytes wrapped in a Mach-O object.
- `lib/ppwlobby`: libc++ needs `const` map keys in allocators and allocator equality; pointer-to-`u32` casts go through `uintptr_t`;
  C++14 on macOS.
- `tools/nitroarc`, `tools/scripts/copy_pc_files.sh`: clang warning order; macOS `cp` has no `-u`.
- `tools/macos/gen_order.py` + `-order_file` link flag (meson.build): the simulator's hardware registers and memory
  (libntr `sim_vars.c`) are laid out in definition order, as GNU ld does. Apple's ld sorted them by name, which broke every
  32-bit store the SDK makes across two 16-bit registers: `G2_SetBlendAlpha` writes BLDCNT and BLDALPHA together, so the alpha
  blend coefficients were lost and blended graphics drew black (the ESRB/copyright text, the Game Freak logo, the intro's
  forest fade). The fog density table read and other multi-register accesses depend on it too.
- `tools/macos/patches/*.patch` (applied by `build.sh` to the subprojects, pinned in `REVISIONS`):
  - libntr: OpenGL 4.1 core (macOS's maximum): context version, `#version 410` shaders, no KHR_debug; the four palette RAM
    arrays in one struct (HW_PLTT spans BG+OBJ palettes and relied on GNU ld keeping them adjacent; with Apple's ld a palette clear
    wiped the heap table); `HW_DB_BG_VRAM_SIZE` / `HW_DB_OBJ_VRAM_END` sized to their arrays; X/Y/debug buttons set released after
    `HW_MAIN_MEM_SYSTEM` is cleared (they read as held, so the first X press did nothing); no empty placeholder archives.
    Renderer fixes (not macOS-specific): translucent 3D draw calls, deferred to the end of the frame, now apply their own
    cull mode and depth test (they inherited the frame's last state, usually cull-all, so particles such as the title glows,
    Chimchar's flames and Turtwig's leaves were never drawn) and leave the depth buffer alone like the DS; translucent 3D pixels
    blend with a 2nd-target layer below whatever BLDCNT's mode is (the DS's 3D special case); the backdrop colour uniform is set
    with `glUniform4fv`; frame pacing sleeps in ≤2 ms slices against a running deadline (macOS timer coalescing held a
    background window at ~26 fps) and Space fast-forwards at up to 4x instead of uncapped.
  - libntrwifi: no `SOCK_NONBLOCK` on macOS (`fcntl(O_NONBLOCK)`).
  - libntrdwc: no `wctype_t` typedef on macOS.
- Debug automation (any PC build, off unless set): `SIM_DEBUG_KEYS="<frame>:<keys>[/<hold>],…"` (keys `A B X Y L R START SELECT UP
  DOWN LEFT RIGHT`, `T<x>;<y>` touches the bottom screen), `SIM_DEBUG_SHOT_DIR` + `SIM_DEBUG_SHOT_EVERY` (BMP screenshots),
  `SIM_DEBUG_EXIT_FRAME` (also prints the fps since frame 100), `SIM_DEBUG_FAST=1` (no frame cap), `SIM_DEBUG_FF_HOLD=1` (as if
  Space were held), `SIM_DEBUG_DUMP_FRAME=<n>` (2D display/blend registers and BG palette).

## Editing maps while the game runs

`python3 tools/dazzling/live.py run` builds the map data and starts the game
from the build folder with live reload on, playing on a copy of your save so
a half-finished map can't harm the original. Add `--map MAP_HEADER_X --at x,z`
to land somewhere specific. In another terminal, `live.py watch` rebuilds just
the data whenever a source file changes; the game notices within a second,
shows what's new without losing your place, and toasts what changed or what
went wrong. `live.py build` does one round by hand, and Cmd+R (Ctrl+R off the
Mac) or the backtick menu's Reload Map button reloads at once.

It covers map models, collision and heights, textures, props, lighting,
events, encounters, scripts, text and the camera zones in
`field_camera_zones.c`. C code still needs a normal build, and the tool says
so when it sees some. On a Mac the tool runs the build folder's `main` rather
than the app bundle, because the bundle's copies sit under its signature;
your bundled app is untouched. The setting is `LiveReload` in
`sim_config_prj.ini`, off by default, and `SIM_LIVE_RELOAD=1` wins over it.

## Tested (M-series Mac, macOS 27)

Boot, intro, title, new game (Rowan's touch-screen tutorial, naming), overworld (Twinleaf, houses, Route 201) with movement and
events, start menu, saving and Continue, the starter briefcase and the first rival battle (moves, animations, touch-screen menus).
Save import/export checked both ways with DeSmuME (an exported save loads in DeSmuME; a DeSmuME .dsv loads here).
Not yet tested: audio by ear, a controller, Wi-Fi features, long play sessions.
