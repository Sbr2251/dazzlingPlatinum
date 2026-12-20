#!/bin/bash
# One-time prerequisite install for the Windows x64 build. Run inside the
# MSYS2 UCRT64 shell (not the MSYS or MINGW64 shells):
#   tools/windows/setup_msys2.sh
# Everything lands in the MSYS2 installation (/ucrt64); nothing is vendored
# into the repo. Re-running is harmless (pacman skips installed packages).
set -euo pipefail
if [ "${MSYSTEM:-}" != "UCRT64" ]; then
  echo "error: run this from the MSYS2 UCRT64 shell (MSYSTEM is '${MSYSTEM:-unset}')" >&2
  exit 1
fi
pacman -S --needed --noconfirm \
  git make flex bison \
  mingw-w64-ucrt-x86_64-glslang \
  mingw-w64-ucrt-x86_64-spirv-cross \
  mingw-w64-ucrt-x86_64-gcc \
  mingw-w64-ucrt-x86_64-sdl3 \
  mingw-w64-ucrt-x86_64-enet \
  mingw-w64-ucrt-x86_64-libpng \
  mingw-w64-ucrt-x86_64-nasm \
  mingw-w64-ucrt-x86_64-ninja \
  mingw-w64-ucrt-x86_64-pkgconf \
  mingw-w64-ucrt-x86_64-python \
  mingw-w64-ucrt-x86_64-arm-none-eabi-gcc
echo "UCRT64 prerequisites installed. Build with: tools/windows/build.sh dev"
