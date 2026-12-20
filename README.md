# Pokémon Dazzling Platinum (macOS, iOS & Windows)

Native macOS (Apple Silicon), iOS, and Windows x64 SDL3 port of Pokémon Dazzling Platinum, built directly from source.

## Quick Start

### macOS (Apple Silicon)

```sh
brew install sdl3 nasm ninja arm-none-eabi-gcc gcc@14 libpng pkg-config
tools/macos/build.sh release
open "build_macos_release/Dazzling Platinum.app"
```

See [`INSTALL.md`](INSTALL.md) and [`README_macOS.md`](README_macOS.md) for prerequisites, controls, saves, and headless test automation.

### iOS (iPhone, Landscape, Metal)

```sh
tools/ios/build.sh sim      # iOS Simulator
tools/ios/build.sh device   # Device .app + unsigned .ipa for Sideloadly
```

See [`docs/ios.md`](docs/ios.md) for full iOS build and sideload instructions.

### Windows x64

In the MSYS2 **UCRT64** shell:

```sh
tools/windows/setup_msys2.sh
tools/windows/build.sh release
# play: build_win64_release/package/Dazzling Platinum.exe
```

See [`README_windows.md`](README_windows.md) for controls, save locations
(`%APPDATA%\Dazzling Platinum`), renderer fallback, and troubleshooting.

### Static Checks & Headless Scenario Suite

```sh
python3 tools/dazzling/test/static_checks.py
python3 tools/dazzling/test/run.py -j 2
```

See [`CLAUDE.md`](CLAUDE.md) for repository layout and content authoring conventions, and [`CONTRIBUTING.md`](CONTRIBUTING.md) for development guidelines.
