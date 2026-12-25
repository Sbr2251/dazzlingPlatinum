#!/bin/bash
# Lay out built game data files next to `main` (and wrap into Dazzling Platinum.app on macOS).
# cp_u (copy only when newer) is GNU-only; macOS's cp has no -u.
# The copy lands beside its target and renames over it. A running game maps
# most archives, and truncating one in place can fault its next read; a
# rename leaves the mapping on the old bytes, which is also what live
# reload wants until it has checked the new generation.
cp_u() {
  if [ ! -e "$2" ] || [ "$1" -nt "$2" ]; then
    tmp="$2.live-tmp$$"
    cp "$1" "$tmp" && mv -f "$tmp" "$2"
  fi
}
BUILDDIR=$1
OUTPUTDIR=$BUILDDIR
mkdir -p "$OUTPUTDIR"

if [[ "$4" == "-win64" ]]; then
  set -e
  python3 "$(dirname "$0")/../windows/stage_data.py" "$2" "$BUILDDIR" "$OUTPUTDIR"
else
  cat "$2" | while read -r line; do
    line=${line%$'\r'} # tolerate a CRLF checkout of filesys.csv on Windows
    if [[ "$line" != "Source File,Target File" ]] && [[ -n "$line" ]]; then
      SourceFile=$(echo "$line" | cut -d, -f1)
      DestFile=$(echo "$line" | cut -d, -f2)
      mkdir -p "$(dirname "$OUTPUTDIR$DestFile")"
      cp_u "$BUILDDIR/$SourceFile" "$OUTPUTDIR$DestFile"
    fi
  done
fi
cp_u "$BUILDDIR/../res/pc_port/header.bin" "$OUTPUTDIR/header.bin"
cp_u "$BUILDDIR/../res/pc_port/dwc_nv.bin" "$OUTPUTDIR/firmware.bin"
cp_u "$BUILDDIR/../language.csv" "$OUTPUTDIR/language.csv"
if [ -d "$BUILDDIR/../res/sound/stream" ]; then
  rm -rf "$OUTPUTDIR/bgm_stream"
  cp -R "$BUILDDIR/../res/sound/stream" "$OUTPUTDIR/bgm_stream"
fi

# Optional Following Pokemon archive (built from user HGSS ROM + Gen 5 icons if ROM found)
if [ -f "$BUILDDIR/../tools/follow_mon/build_follow_mon.py" ]; then
  python3 "$BUILDDIR/../tools/follow_mon/build_follow_mon.py" --optional --if-stale --out "$OUTPUTDIR/follow_mon.narc"
fi

if [[ "$4" == "-ios" ]]; then
  : # iOS: files sit next to main in the build dir; tools/ios/make_app.sh packages the .app
elif [[ "$4" == "-win64" ]]; then
  # Windows: files sit next to main.exe in the build dir (runnable in place
  # from the UCRT64 shell); tools/windows/package.sh stages the relocatable
  # release folder with the runtime DLLs. Never run the macOS app bundler.
  :
else
  # macOS: wrap main, SDL3, and game files in "Dazzling Platinum.app"
  if [ -x "$BUILDDIR/../tools/macos/make_app.sh" ]; then
    "$BUILDDIR/../tools/macos/make_app.sh" "$OUTPUTDIR" "$2"
  fi
fi
