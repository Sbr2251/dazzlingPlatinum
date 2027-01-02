#!/bin/bash
# The four G2 files were added by the shared SDK patch, so git apply cannot
# update a populated SDK in place. Upgrade only the exact previous versions.
set -euo pipefail
patch=$PWD/tools/macos/patches/libntr.patch
sdk=$PWD/subprojects/libntr
src=libraries/sim/src
files=("$src/gpu/shaders/g2.frag" "$src/render_gpu/generated/g2.frag.h"
       "$src/render_gpu/sim_render_gpu_g2.cpp" "$src/render_gpu/sim_render_gpu_g2.hpp")
old=(3e5bd58c6b13758fba8505202df1f9e6c80ea434 bc2fc3e08b1d4a896f0c9a67ce84ad57d5733db2
     2b514873184803d83c9693fe1e220774b015b974 7ea0ad0b54ec38ff93286a89d27e7d1d21976d29)
[ -f "$sdk/${files[2]}" ] || exit 0
grep -q SIM_G2_SetTrainer "$sdk/${files[2]}" && exit 0

include=()
for i in "${!files[@]}"; do
    file=$sdk/${files[i]}
    if [ ! -f "$file" ] || [ -L "$file" ] || [ "$(tr -d '\r' < "$file" | git hash-object --stdin)" != "${old[i]}" ]; then
        echo "Cannot upgrade modified G2 files in $sdk. Preserve your SDK edits and reapply the shared patch." >&2
        exit 1
    fi
    include+=("--include=${files[i]}")
done

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
(cd "$tmp" && git apply "${include[@]}" "$patch")
for path in "${files[@]}"; do
    cp "$tmp/$path" "$sdk/$path"
done
