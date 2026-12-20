# Windows x64 build

Native Windows x64 build of Dazzling Platinum (MSYS2 UCRT64 + MinGW-w64 GCC,
SDL3). Extract the release folder anywhere, double-click
**`Dazzling Platinum.exe`**, and play — no development tools needed to run it.
Do not publish builds: they contain the game's assets.

## Playing

- Game data is read from the folder the `.exe` is in, so the folder can live
  anywhere (including a read-only location, a path with spaces, or a shortcut
  launched from another working directory).
- Your own files go to **`%APPDATA%\Dazzling Platinum`**:
  `save.bin` (your 512 KB raw save), `save.bin.bak` (previous save),
  `sim_config.ini`, `sim_config_prj.ini`, `log.txt`, `firmware.bin`,
  `save-backups\`, `Saves\`, `Import\`, `Export\`, `Screenshots\`.
  If a `save.bin`/`sim_config.ini` sits beside the `.exe` and none exists in
  the per-user folder yet, it is copied there once on first launch.
- A console window opens with the game; it shows log output. Closing the game
  window quits. The executable is unsigned, so Windows SmartScreen may warn
  on first launch ("More info" → "Run anyway").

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
| Wide layout: toggle sub-screen panel | Tab or P |
| Settings and debug menu | ` (grave accent) |
| Export the save (.sav) | Ctrl+E (or Export save… in the ` menu) |
| Import a save (.sav or DeSmuME .dsv), then restart | Ctrl+I (or Import save… in the ` menu) |
| Pause / resume (stops the sound too) | F8 |
| Quit | Alt+F4 or close the window |

A game controller is supported through SDL (Xbox/XInput and generic pads).

**Saves.** `save.bin` is a raw image of the cartridge's 512 KB flash: the
same format as a `.sav` from DeSmuME (File > Export/Import Backup Memory),
melonDS, or a cartridge dump, so saves move both ways. Import also reads
DeSmuME `.dsv` files. Before an import the current save is copied to
`save-backups\`; the game restarts to load the imported one. Every in-game
save is written atomically (temporary file, flush, replace) with the
previous save kept as `save.bin.bak`, so a crash mid-save leaves either the
old or the new complete save.

## Renderer (SDL GPU / Vulkan, OpenGL fallback)

The SDL3 GPU backend is the default; on Windows it runs on **Vulkan** and
carries the wide layout and the HD-2D GPU effects. If no Vulkan device can
be created (old iGPU, VM, remote desktop), the game falls back to
**OpenGL** and logs that it did — under OpenGL the wide layout and GPU-only
effects are unavailable and the classic layout is used instead. The actual
backend is always named in the console/log output; a silent fallback counts
as OpenGL. Force a backend with `Renderer=gl` (or `gpu`) under `[General]`
in `sim_config.ini`, the config window (grave-accent menu, restart to
apply), or `SIM_RENDERER=gl`/`gpu` in the environment (environment wins).

## Building

Prerequisites: [MSYS2](https://www.msys2.org) with the **UCRT64** shell
(not MSYS, not MINGW64). Then, in the UCRT64 shell:

```sh
tools/windows/setup_msys2.sh   # pacman packages: gcc, sdl3, enet, libpng,
                               # nasm, ninja, pkgconf, python, arm-none-eabi-gcc
tools/windows/build.sh dev     # -> build_win64/main.exe (+ DLLs beside it)
tools/windows/build.sh release # -> build_win64_release/ + package/ folder
```

`make windows` / `make windows-release` do the same. The game files are
built from this source tree (no ROM needed). The first build downloads the
SDK subprojects, pins them to the revisions in
`tools/macos/patches/REVISIONS` (plus a pinned libvct), and applies the
macOS patches followed by the Windows patch layer in
`tools/windows/patches/`. Re-running is incremental; delete
`build_win64`/`build_win64_release` for a clean build.

The release package (`build_win64_release/package/`) is the relocatable
folder described above: `Dazzling Platinum.exe`, the full generated game
data, support files, and every runtime DLL it imports. It runs without
MSYS2 on `PATH`.

## Tests

```sh
python3 tools/dazzling/test/static_checks.py
python3 tools/dazzling/test/test_runner.py
python3 tools/dazzling/test/run.py --game build_win64/main.exe \
    --tier smoke --compare-backends -j 2 --json-report windows-smoke.json
```

Headless notes: the runner talks to the game over stdin/stdout pipes. On
Windows an `import_save` restart is exit-code 75 plus a runner respawn (the
POSIX build re-execs with the same pipes). Windows screenshot goldens live
in `references/<dir>_win/` when recorded; otherwise the base references and
their tolerances apply.

## Troubleshooting

- **"MSYSTEM is not UCRT64"** — open the *MSYS2 UCRT64* terminal, not MSYS
  or MINGW64, and re-run setup/build there.
- **DLL not found when double-clicking** — use the release `package/`
  folder (or a dev build dir after `build.sh`, which stages DLLs beside
  `main.exe`); don't copy the `.exe` out on its own.
- **Black window / no wide layout** — check the console log for the actual
  renderer. No Vulkan device means OpenGL fallback (classic layout).
  Update GPU drivers, or set `Renderer=gl` explicitly.
- **Save not where you expect** — saves live in
  `%APPDATA%\Dazzling Platinum`, not beside the `.exe`. `SIM_SAVE_PATH`,
  `SIM_DATA_DIR`, and `SIM_WRITABLE_DIR` override the locations for
  tests/tools.
- **Antivirus/SmartScreen** — the build is unsigned; that warning is
  expected for a locally built executable.
