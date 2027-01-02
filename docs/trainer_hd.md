# Double-resolution battle trainers

The SDL GPU renderer uses 160×160 front frames for Kahn, Cyrus and Cynthia in solo battles. The art occupies the same 80×80 space on the battlefield. OpenGL, other classes, back sprites and unsupported transforms use the original graphics. Set `SIM_TRAINER_HD=0` before launching to compare with the original art. The optional Gen 5 stage uses its own trainer strips when it replaces the 2D actors.

## Adding artwork

1. Keep `front.png`, `front_scan.png` and the animation files intact. Add an indexed `front_hd.png` beside them in `res/trainers/classes/<class>/`.
2. Stack 160×160 frames vertically in cell order without separator rows. Keep the first 16 colors in exactly the same order as the original. Index 0 is transparent. A trailing empty cell with no objects needs no artwork.
3. Add the class directory to `trainer_hd_inputs` in the root Meson build. The generator verifies dimensions and palette order and embeds the indices in the executable. There is no additional runtime asset directory.
4. Check the entrance, animation, ball throw, dialogue, and return to the field. Compare with the HD switch disabled and on OpenGL. Check both an ordinary window and a large window.

The game sends the current animation cell, position, OBJ priority and palette slot to the compositor. The compositor uses the live OBJ palette for fades and nearest sampling for the art. The layer is cleared when the trainer hides or is deleted. The ordinary sprite controller still owns frame timing.

Kahn has one pose. Cyrus has six nonempty cells and Cynthia has five. Repeated frames follow the existing animation data. The VS cut-ins and overworld sprites are independent.

## SDK

The shared libntr patch includes the revised G2 shader source and the generated SPIR-V and Metal header. Regenerate the header from `subprojects/libntr/libraries/sim` with the following command when changing the shader.

```sh
python3 tools/gpu_shaderc.py src/gpu/shaders/g2.frag -o src/render_gpu/generated/g2.frag.h
```

The platform build scripts recognize the previous four G2 files by their Git hashes. Locally modified files are left alone. Refresh an old SDK with the platform build script before using Ninja directly.
