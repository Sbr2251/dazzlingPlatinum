# iOS build (iPhone, landscape)

GPU-only (Metal through SDL GPU) port of the Mac app. The OpenGL backend, glad and
ImGui's GL3 backend are compiled out on iOS; there is no `Renderer=gl` fallback.
Game data is read-only in the bundle (`game/`, laid out exactly as the
macOS app); everything written (save, configs, logs) goes to the app's writable
dir. Landscape only, full screen, status bar hidden. Saves can be shared through
the Files app (`UIFileSharingEnabled` + `LSSupportsOpeningDocumentsInPlace`).

## Build (on the Mac)

```sh
tools/ios/build.sh sim       # Simulator: build_ios_sim/"Dazzling Platinum.app" (ad-hoc signed)
tools/ios/build.sh device    # Device:     build_ios/"Dazzling Platinum.app" + build_ios/DazzlingPlatinum.ipa (unsigned)
```

Prerequisites: Xcode, Homebrew `ninja pkg-config arm-none-eabi-gcc python3`
(the macOS build's prerequisites cover the rest). First run builds the static
deps — SDL3 (the Homebrew `sdl3` version, else 3.4.16), zlib, libpng, enet —
into `~/Documents/pokeplatinum-ios-deps/{iphoneos,iphonesimulator}` via
`tools/ios/build_deps.sh`. Host tools (the game data generators) build for the
Mac with `meson/native_ios_host.ini`; the game cross-compiles with
`meson/cross_pcport_ios.ini` / `cross_pcport_ios_sim.ini` (`build_target=ios`).

## Simulator

```sh
tools/ios/sim_run.sh            # creates/boots dz-ios-build, installs, launches, screenshots
xcrun simctl shutdown <udid>    # when idle
```

## Device: sideload with Sideloadly

1. Take `build_ios/DazzlingPlatinum.ipa` (unsigned; do not unzip/re-sign by hand).
2. In Sideloadly: select the .ipa, your iPhone (USB/Wi-Fi) and your Apple ID,
   then Start. Sideloadly re-signs it with your free provisioning profile.
3. On the phone: Settings > General > VPN & Device Management > trust your
   developer certificate, then launch Dazzling Platinum (landscape).
Free profiles expire after 7 days; re-run Sideloadly to refresh (your save in
the app's Documents survives a refresh install over the top).

## Mark this moment

Open the menu and tap **Mark This Moment**, under Quick-Save, then keep playing. The game leaves a folder in `marks/` in Documents, so the Files app shows it: the picture you saw, a save an agent can load to stand where you stood, the state, the last minute of input and the log. The game is paused while the menu is open, and the picture holds the game rather than the menu. A battle, cutscene or menu cannot be saved as it stands, so those marks carry the last moment you could walk freely and say how much earlier that was. A box under the button takes a sentence about the last mark, whenever you feel like typing one. Your own save is never touched, nothing is deleted by itself and nothing is sent anywhere; `MarkMoments=false` in `sim_config.ini` turns it off.

## Rage Shake / Report Bug

**Shake the iPhone** (or press **Cmd+Shift+B** on macOS) to capture the current mark, enter a short note, and upload the zipped mark archive to the Cloudflare Worker relay, which automatically opens a GitHub Issue with the screenshot, metadata, and replayable save.

- **Relay & IPA stamping:** follow `tools/rage_shake/worker/README.md` to deploy the Worker and stamp `build_ios/DazzlingPlatinum.ipa` (or `.app`) with `tools/rage_shake/configure_playtest_build.py` before sideloading with Sideloadly (never commit tokens to git).
- **Reproduce a filed issue on macOS:**
  ```sh
  python3 tools/dazzling/mark.py open --issue <N> --replay
  ```

## Customize Touch Controls

Open the pause menu (**II** in the top-right) and tap **Customize Touch Controls...**:
- **Drag any button** (D-Pad, A/B/X/Y cluster, L/R shoulders, SEL/STA, FF, II, PNL) anywhere on screen; the selected control highlights in gold.
- Adjust **Selected Size** (`0.55x–1.80x`), **All Buttons Size** (`0.60x–1.50x`), and **Opacity** (`25%–100%`), or uncheck **Move & resize A/B/X/Y together** to position individual face buttons.
- Tap **Bar Top / Bar Bottom** if the toolbar overlaps a top-corner button you want to drag.
- Tap **Save & Done** to persist to `touchpad_layout.ini` in Documents (survives Sideloadly/AltStore updates), **Cancel** to revert, or **Reset Defaults**.

## Notes

- Bundle id `local.dazzlingplatinum.ios`, minimum iOS 17.0, arm64.
- iOS defaults are `ScreenLayout=wide` + `Renderer=gpu` (platform lane).
- The bundle layout is a flat `.app` with `game/` at the root (the platform
  path API probes `Resources/game`, then `game/`); iOS codesign rejects a
  top-level `Resources` directory, so do not move it.
- The game runs from the bundle data dir on iOS because `FS_OpenFile` opens
  game data relative to the working directory; writable files are routed to
  Documents by the platform path API.
- Sandoq VM quirk (not on real Macs): its simulator GPU reports no Metal GPU
  family, so SDL's `MTLGPUFamilyApple3` gate rejects it. For VM-only checks,
  that one check was relaxed in the VM's local SDL build; device/real-Mac
  builds pass the gate as-is.
- The macOS build (`tools/macos/build.sh`) shares the same Meson tree and data layout.
