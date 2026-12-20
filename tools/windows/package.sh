#!/bin/bash
# Stage the relocatable Windows release folder from a finished build dir:
# the executable, the full generated game data, support files, and every
# runtime DLL the executable (transitively) imports, so the folder runs from
# Explorer on a machine without MSYS2 on PATH, from any working directory.
#   tools/windows/package.sh [build_dir] [out_dir]
# Defaults: build_win64_release -> build_win64_release/package
# Saves/config/logs do NOT live here; they go to the per-user folder
# (%APPDATA%\Dazzling Platinum), so the package folder may be read-only.
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT=$PWD
BUILD=${1:-build_win64_release}
OUT=${2:-$BUILD/package}
[ -f "$BUILD/main.exe" ] || { echo "error: $BUILD/main.exe not found; build first (tools/windows/build.sh release)" >&2; exit 1; }
[ -f "$BUILD/header.bin" ] || { echo "error: $BUILD/header.bin not found; the build did not lay out game data" >&2; exit 1; }

rm -rf "$OUT"
mkdir -p "$OUT"
cp "$BUILD/main.exe" "$OUT/Dazzling Platinum.exe"
# The full generated game data: every filesys.csv target, exactly as
# copy_pc_files.sh laid it out in the build dir (battle/, msgdata/, data/,
# ... at the package root, mirroring the macOS bundle's Resources/game).
grep -v '^#' platinum.us/filesys.csv | grep -v '^Source File' | grep -v '^[[:space:]]*$' | cut -d, -f2 | while read -r dest; do
  dest=${dest%$'\r'}
  [ -n "$dest" ] || continue
  mkdir -p "$(dirname "$OUT$dest")"
  cp "$BUILD$dest" "$OUT$dest"
done
for f in header.bin firmware.bin language.csv follow_mon.narc; do
  [ -f "$BUILD/$f" ] && cp "$BUILD/$f" "$OUT/$f"
done
[ -d "$BUILD/battle_specs" ] && cp -R "$BUILD/battle_specs" "$OUT/battle_specs"
[ -d "$ROOT/tools/texpack/demo/TexturePack" ] && cp -R "$ROOT/tools/texpack/demo/TexturePack" "$OUT/TexturePack"
[ -d "$ROOT/res/hudhd" ] && cp -R "$ROOT/res/hudhd" "$OUT/hudhd"
# Optional Gen 5 assets, same opt-in as the macOS bundle (never required).
GEN5_DIR=${GEN5_ASSETS_DIR:-}
if [ -z "$GEN5_DIR" ] && [ -f "$HOME/dz-team/gen5-assets/manifest.json" ]; then
  GEN5_DIR="$HOME/dz-team/gen5-assets"
fi
if [ -n "$GEN5_DIR" ] && [ -d "$GEN5_DIR" ]; then
  mkdir -p "$OUT/gen5_assets"
  cp -RL "$GEN5_DIR/." "$OUT/gen5_assets/"
fi

# Runtime DLL closure (transitive imports, system DLLs skipped).
tools/windows/copy_dlls.sh "$OUT/Dazzling Platinum.exe" "$OUT" "$BUILD"

echo "Package staged in $OUT"
ls "$OUT"
