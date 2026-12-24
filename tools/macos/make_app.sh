#!/bin/bash
# macOS: wrap the built game in "Dazzling Platinum.app" (called by tools/scripts/copy_pc_files.sh after it has laid the game files out next to main).
# The app holds main, its SDL libraries (Frameworks) and the game files (Resources/game). At launch it runs from
# ~/Library/Application Support/Dazzling Platinum (macOS), where the game files are linked in and its own files go:
# save.bin, sim_config.ini, sim_config_prj.ini, imgui.ini.
# usage: make_app.sh <build dir> <filesys.csv>
set -e
BUILDDIR=$(cd "$1" && pwd)
CSV=$2
APP="$BUILDDIR/Dazzling Platinum.app"
ROOT=$(cd "$BUILDDIR/.." && pwd)

rm -rf "$APP.tmp"
mkdir -p "$APP.tmp/Contents/MacOS" "$APP.tmp/Contents/Frameworks" "$APP.tmp/Contents/Resources/game"
C="$APP.tmp/Contents"

# The game files, exactly as copy_pc_files.sh placed them (filesys.csv targets), and the files it adds
grep -v '^#' "$CSV" | grep -v '^Source File' | grep -v '^[[:space:]]*$' | cut -d, -f2 | while read -r dest; do
  dest=${dest%$'\r'}
  mkdir -p "$(dirname "$C/Resources/game$dest")"
  cp "$BUILDDIR$dest" "$C/Resources/game$dest"
done
for f in header.bin firmware.bin language.csv; do cp "$BUILDDIR/$f" "$C/Resources/game/$f"; done
# Battle Lab specs (debug GUI): copied next to the game files at build time
[ -d "$BUILDDIR/battle_specs" ] && cp -R "$BUILDDIR/battle_specs" "$C/Resources/game/battle_specs"
# Texture pack (docs/texture_pack.md): ship the demo pack; the launcher links it into the data folder as ./TexturePack
[ -d "$ROOT/tools/texpack/demo/TexturePack" ] && cp -R "$ROOT/tools/texpack/demo/TexturePack" "$C/Resources/game/TexturePack"
# BDSP 3D battle arenas (docs/bdsp_battle_scene/PLAN.md): binary .b3d biome clearings
GEN5_DIR="${GEN5_ASSETS_DIR:-}"
if [ -z "$GEN5_DIR" ] && [ -f "$HOME/dz-team/gen5-assets/manifest.json" ]; then
  GEN5_DIR="$HOME/dz-team/gen5-assets"
fi
if [ -n "$GEN5_DIR" ] && [ -f "$GEN5_DIR/manifest.json" ] && [ -f "$GEN5_DIR/stages/plain_route.glb" ]; then
  mkdir -p "$C/Resources/game/gen5_assets"
  cp -RL "$GEN5_DIR/." "$C/Resources/game/gen5_assets/"
  if [ -d "$C/Resources/game/gen5_assets/trainers" ]; then
    python3 "$ROOT/tools/gen5_extract/pack_player.py" "$C/Resources/game/gen5_assets/trainers"
  fi
fi
# BDSP HD battle HUD font assets (OFL)
[ -d "$ROOT/res/hudhd" ] && cp -R "$ROOT/res/hudhd" "$C/Resources/game/hudhd"
# Native streamed custom BGM tracks (macOS/iOS SDL3 AudioStream)
[ -d "$ROOT/res/sound/stream" ] && cp -R "$ROOT/res/sound/stream" "$C/Resources/game/bgm_stream"
# Following Pokemon archive (optional; built from user HGSS ROM + Gen 5 icons)
if [ -f "$ROOT/tools/follow_mon/build_follow_mon.py" ]; then
  python3 "$ROOT/tools/follow_mon/build_follow_mon.py" --optional --if-stale --out "$BUILDDIR/follow_mon.narc"
fi
if [ -f "$BUILDDIR/follow_mon.narc" ]; then
  cp "$BUILDDIR/follow_mon.narc" "$C/Resources/game/follow_mon.narc"
fi

# The executable and the SDL3 it links (Homebrew), relinked to the bundle's copy
cp "$BUILDDIR/main" "$C/MacOS/pokeplatinum"
sdl3=$(otool -L "$C/MacOS/pokeplatinum" | awk '/libSDL3/ { print $1 }')
if [ -n "$sdl3" ] && [ -f "$sdl3" ]; then
  cp -L "$sdl3" "$C/Frameworks/libSDL3.0.dylib"
  install_name_tool -change "$sdl3" "@executable_path/../Frameworks/libSDL3.0.dylib" "$C/MacOS/pokeplatinum"
  install_name_tool -id "@executable_path/../Frameworks/libSDL3.0.dylib" "$C/Frameworks/libSDL3.0.dylib"
fi
chmod u+w "$C/Frameworks/"*.dylib 2>/dev/null || true

# Launcher: run from the per-user data folder with the game files linked in
cat > "$C/MacOS/launch" <<'LAUNCH'
#!/bin/bash
here=$(cd "$(dirname "$0")" && pwd)
game="$here/../Resources/game"
data="$HOME/Library/Application Support/Dazzling Platinum"
mkdir -p "$data"
for f in "$game"/*; do
  n=$(basename "$f")
  if [ "$n" = "firmware.bin" ]; then
    # firmware.bin is opened "rb+" by DWC/NVRAM; keep a writable local copy in Application Support
    # rather than a symlink into the .app bundle (which macOS TCC blocks writing under ~/Documents).
    if [ -L "$data/$n" ] || [ ! -f "$data/$n" ]; then
      rm -f "$data/$n"
      cp "$f" "$data/$n"
      chmod u+w "$data/$n"
    fi
  else
    # point every game entry at this app's copy (a rebuilt app replaces the old links); the game's own files are left alone
    ln -sfn "$f" "$data/$n"
  fi
done
cd "$data"
export DYLD_FALLBACK_LIBRARY_PATH="$here/../Frameworks:${DYLD_FALLBACK_LIBRARY_PATH}"
exec "$here/pokeplatinum" "$@" >> "$data/log.txt" 2>&1
LAUNCH
chmod +x "$C/MacOS/launch"

# Icon, Info.plist
icon_png="$ROOT/tools/macos/app.png"
if [ -f "$icon_png" ]; then
  set_dir="$BUILDDIR/app.iconset"; rm -rf "$set_dir"; mkdir -p "$set_dir"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$icon_png" --out "$set_dir/icon_${s}x${s}.png" >/dev/null 2>&1 || true
    d=$((s * 2)); sips -z $d $d "$icon_png" --out "$set_dir/icon_${s}x${s}@2x.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$set_dir" -o "$C/Resources/app.icns" 2>/dev/null || true
  rm -rf "$set_dir"
fi
cat > "$C/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Dazzling Platinum</string>
  <key>CFBundleDisplayName</key><string>Pokémon Dazzling Platinum</string>
  <key>CFBundleIdentifier</key><string>local.dazzlingplatinum.macos</string>
  <key>CFBundleExecutable</key><string>launch</string>
  <key>CFBundleIconFile</key><string>app.icns</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppSleepDisabled</key><true/>
  <key>LSApplicationCategoryType</key><string>public.app-category.games</string>
</dict>
</plist>
PLIST

# Ad-hoc signature, so Apple silicon runs the relinked binary and libraries
codesign --force --sign - "$C/Frameworks/"*.dylib >/dev/null 2>&1 || true
codesign --force --sign - "$C/MacOS/pokeplatinum" >/dev/null 2>&1 || true
codesign --force --sign - "$APP.tmp" >/dev/null 2>&1 || true

rm -rf "$APP"
mv "$APP.tmp" "$APP"
echo "app: $APP"
