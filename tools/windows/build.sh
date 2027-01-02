#!/bin/bash
# Build the Windows x64 PC port from a fresh clone: fetch the subprojects, pin
# them to the revisions the macOS patches were made against, apply the macOS
# patches plus the Windows patch layer (tools/windows/patches/), configure,
# compile, and (for release) stage the relocatable package folder.
#   tools/windows/build.sh [dev|release]   # dev (default) -> build_win64,
#                                          # release -> build_win64_release + package
# Run inside the MSYS2 UCRT64 shell after tools/windows/setup_msys2.sh.
# The game's own files are built from this source tree (no ROM needed).
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT=$PWD
VARIANT=${1:-dev}
case "$VARIANT" in
  dev)     BUILD=${BUILD:-build_win64} ;;
  release) BUILD=${BUILD:-build_win64_release} ;;
  *) echo "usage: $0 [dev|release]" >&2; exit 2 ;;
esac
if [ "${MSYSTEM:-}" != "UCRT64" ] && [ -z "${WIN64_CROSS:-}" ]; then
  echo "error: run this from the MSYS2 UCRT64 shell (MSYSTEM is '${MSYSTEM:-unset}')" >&2
  exit 1
fi
# Prefer the UCRT64 python3 (meson must see a Windows build machine, not MSYS).
# Asset JSON is UTF-8 on every Windows system locale.
export PYTHONUTF8=1
PYTHON=${PYTHON:-python3}
MESON="$PYTHON $ROOT/subprojects/meson-1.12.0/meson.py"

[ -d subprojects/meson-1.12.0 ] || git clone -q --depth=1 -b 1.12.0 https://github.com/mesonbuild/meson subprojects/meson-1.12.0

# Subprojects at the patched revisions, patches applied once. The pin list is
# the macOS one plus libvct (unpinned upstream; pinned here so the Windows
# patch layer has a stable base). Windows patches apply after macOS patches.
# Windows msvcrt.locking times out if another checkout holds .wraplock for
# more than ten seconds. Serialise downloads, not the build itself.
$MESON subprojects download -j 1
apply_patch() { # <dir> <patch>
  local d=$1 patch=$2
  [ -f "$patch" ] || return 0
  # A stale meson wrap-hash file in the tree makes git apply fail on the
  # libntrsystem patch, which accidentally carries that file; drop it first.
  rm -f "$d/.meson-subproject-wrap-hash.txt"
  if git -C "$d" apply --check "$patch" 2>/dev/null; then
    git -C "$d" apply "$patch"
    echo "patched $d with $(basename "$(dirname "$patch")")/$(basename "$patch")"
  elif ! git -C "$d" apply --reverse --check "$patch" 2>/dev/null; then
    echo "ERROR: $d does not match $patch" >&2
    exit 1
  fi
}
while read -r name rev; do
  [ -n "$name" ] || continue
  d=subprojects/$name
  # Skip the checkout when HEAD already contains the pinned rev (e.g. a team
  # branch whose baseline commit includes the patches), as on macOS.
  if [ "$(git -C "$d" rev-parse HEAD)" != "$rev" ] && ! git -C "$d" merge-base --is-ancestor "$rev" HEAD 2>/dev/null; then
    git -C "$d" fetch -q --depth 1 origin "$rev" && git -C "$d" checkout -q "$rev"
  fi
  if [ "$name" = libntr ]; then
    bash tools/scripts/upgrade_trainer_g2.sh
  fi
  # The Windows layer modifies files created by the macOS layer. After
  # both are applied, the lower layer alone can no longer reverse cleanly.
  win_patch="$ROOT/tools/windows/patches/$name.patch"
  # A pre-existing SDK may have CRLF files from Git for Windows. Retry
  # only the read-only check with normalization, never the patch application.
  if [ -f "$win_patch" ] && {
    git -C "$d" apply --reverse --check "$win_patch" 2>/dev/null ||
      git -C "$d" -c core.autocrlf=true apply --reverse --check "$win_patch" 2>/dev/null
  }; then
    continue
  fi
  apply_patch "$d" "$ROOT/tools/macos/patches/$name.patch"
  apply_patch "$d" "$win_patch"
done <<EOF
$(cat tools/macos/patches/REVISIONS)
libvct a34ad47fc0d7d964483c287759b704b3b1f3b967
EOF

if [ ! -f "$BUILD/build.ninja" ]; then
  mkdir -p "$BUILD"
  # Forward slashes only: a Windows path with backslashes breaks the
  # single-quoted meson string in root.ini.
  printf "[constants]\nroot = '%s'\n" "$ROOT" > "$BUILD/root.ini"
  $MESON setup -Dbuild_target=win64 -Dbuild_variant="$VARIANT" \
    --native-file=meson/native_win64_port.ini --native-file="$BUILD/root.ini" \
    --cross-file=meson/cross_pcport_win64.ini --cross-file="$BUILD/root.ini" -- "$BUILD"
else
  $MESON configure "$BUILD" -Dbuild_variant="$VARIANT"
fi
ninja -j"${JOBS:-8}" -C "$BUILD"
# Stage runtime DLLs beside main.exe so the dev build runs in place
# (double-click / test runner) without MSYS2 on PATH.
tools/windows/copy_dlls.sh "$BUILD/main.exe" "$BUILD"
ls -l "$BUILD/main.exe"
if [ "$VARIANT" = release ]; then
  tools/windows/package.sh "$BUILD"
fi
