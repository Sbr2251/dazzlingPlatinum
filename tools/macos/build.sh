#!/bin/bash
# Build the macOS (Apple silicon) PC port from a fresh clone: fetch the subprojects, pin them to the revisions the macOS patches
# were made against, apply the patches, build enet, configure, compile, and wrap the result in "Dazzling Platinum.app".
#   tools/macos/build.sh [dev|release|asan]   # dev (default) → build_macos, release → build_macos_release, asan → build_macos_asan
# Needs: Xcode command line tools; Homebrew sdl3, nasm, ninja, arm-none-eabi-gcc, gcc@14, libpng, pkg-config, python3.
# Optional: Homebrew ccache (auto-enabled when present; disable with NO_CCACHE=1).
# The game's own files are built from this source tree (no ROM needed).
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT=$PWD
VARIANT=${1:-dev}
case "$VARIANT" in
  dev)     BUILD=${BUILD:-build_macos} ;;
  release) BUILD=${BUILD:-build_macos_release} ;;
  asan)    BUILD=${BUILD:-build_macos_asan} ;;
  *) echo "usage: $0 [dev|release|asan]" >&2; exit 2 ;;
esac
DEPS=${DEPS:-$ROOT/../pokeplatinum-macos-deps}
JOBS=${JOBS:-$(sysctl -n hw.ncpu 2>/dev/null || echo 8)}
MESON="python3 $ROOT/subprojects/meson-1.12.0/meson.py"

# Auto-enable Homebrew ccache (cross-worktree hits via CCACHE_BASEDIR + CCACHE_NOHASHDIR)
if [ "${NO_CCACHE:-0}" != "1" ]; then
  for ccache_dir in /opt/homebrew/opt/ccache/libexec /usr/local/opt/ccache/libexec; do
    if [ -d "$ccache_dir" ]; then
      export PATH="$ccache_dir:$PATH"
      export CCACHE_BASEDIR="$ROOT"
      export CCACHE_NOHASHDIR=1
      export CCACHE_SLOPPINESS=pch_defines,time_macros,include_file_mtime,include_file_ctime
      break
    fi
  done
fi

[ -d subprojects/meson-1.12.0 ] || git clone -q --depth=1 -b 1.12.0 https://github.com/mesonbuild/meson subprojects/meson-1.12.0

# enet (Homebrew's formula may be unavailable): a static build from source
if [ ! -f "$DEPS/prefix/lib/libenet.a" ]; then
  mkdir -p "$DEPS/prefix/lib" "$DEPS/prefix/include"
  [ -d "$DEPS/enet" ] || git clone -q --depth 1 https://github.com/lsalzman/enet.git "$DEPS/enet"
  ( cd "$DEPS/enet" && for f in callbacks compress host list packet peer protocol unix; do
      cc -O2 -c -Iinclude -DHAS_SOCKLEN_T=1 -DHAS_FCNTL=1 -DHAS_POLL=1 -DHAS_GETADDRINFO=1 -DHAS_GETNAMEINFO=1 -DHAS_MSGHDR_FLAGS=1 $f.c -o "$DEPS/$f.o"; done )
  ar rcs "$DEPS/prefix/lib/libenet.a" "$DEPS"/*.o
  cp -R "$DEPS/enet/include/enet" "$DEPS/prefix/include/"
fi

# Subprojects at the patched revisions, patches applied once (skip download if already present)
need_subproj=0
while read -r name rev; do
  [ -n "$name" ] || continue
  [ -d "subprojects/$name/.git" ] || need_subproj=1
done < tools/macos/patches/REVISIONS
if [ "$need_subproj" = "1" ]; then
  $MESON subprojects download >/dev/null
fi
while read -r name rev; do
  [ -n "$name" ] || continue
  d=subprojects/$name
  # Skip the checkout when HEAD already contains the pinned rev (e.g. a team/<agent>
  # branch whose baseline commit includes the patch): resetting it would detach the branch
  if [ "$(git -C "$d" rev-parse HEAD)" != "$rev" ] && ! git -C "$d" merge-base --is-ancestor "$rev" HEAD 2>/dev/null; then
    git -C "$d" fetch -q --depth 1 origin "$rev" && git -C "$d" checkout -q "$rev"
  fi
  if [ "$name" = libntr ]; then
    bash tools/scripts/upgrade_trainer_g2.sh
  fi
  if git -C "$d" apply --check "$ROOT/tools/macos/patches/$name.patch" 2>/dev/null; then
    git -C "$d" apply "$ROOT/tools/macos/patches/$name.patch"
    echo "patched $name"
  elif ! git -C "$d" apply --reverse --check "$ROOT/tools/macos/patches/$name.patch" 2>/dev/null; then
    echo "ERROR: $d does not match tools/macos/patches/$name.patch" >&2
    exit 1
  fi
done < tools/macos/patches/REVISIONS

# Ensure packaging helper is executable (Windows commits may clear +x)
[ -x tools/scripts/copy_pc_files.sh ] || chmod +x tools/scripts/copy_pc_files.sh

# Only rewrite native_macos_port.ini when the deps prefix actually differs (avoids bumping mtime / forcing Meson reconfigure)
if ! grep -Fq "$DEPS/prefix" meson/native_macos_port.ini; then
  sed -i '' "s|/[^']*/pokeplatinum-macos-deps/prefix|$DEPS/prefix|g" meson/native_macos_port.ini
fi

export LIBRARY_PATH="/opt/homebrew/lib:$DEPS/prefix/lib" CPATH="/opt/homebrew/include:$DEPS/prefix/include"
# A build dir configured before the 'ios' build_target choice existed crashes meson's regenerate
# ("Unhandled python exception" at get_option('build_target')): recreate it once
if [ -f "$BUILD/build.ninja" ] && ! grep -q '"ios"' "$BUILD/meson-info/intro-buildoptions.json" 2>/dev/null; then
  echo "$BUILD predates the iOS build target; recreating it"
  rm -rf "$BUILD"
fi
if [ ! -f "$BUILD/build.ninja" ]; then
  mkdir -p "$BUILD"
  printf "[constants]\nroot = '%s'\n" "$ROOT" > "$BUILD/root.ini"
  $MESON setup -Dbuild_target=linux -Dbuild_variant="$VARIANT" \
    --native-file=meson/native_macos_port.ini --native-file="$BUILD/root.ini" \
    --cross-file=meson/cross_pcport_macos.ini --cross-file="$BUILD/root.ini" -- "$BUILD"
else
  # Only reconfigure when the requested build_variant actually changed
  cur_variant=$(python3 -c 'import json,sys; opts=json.load(open(sys.argv[1])); print(next((o["value"] for o in opts if o["name"]=="build_variant"), ""))' "$BUILD/meson-info/intro-buildoptions.json" 2>/dev/null || true)
  if [ "$cur_variant" != "$VARIANT" ]; then
    $MESON configure "$BUILD" -Dbuild_variant="$VARIANT"
  fi
fi
ninja -j"$JOBS" -C "$BUILD"
ls -d "$BUILD/Dazzling Platinum.app"
