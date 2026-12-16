# Garius's overworld sprite

Garius wears his dark chestnut fringe over his left eye, a maroon hooded jacket over a cream shirt, slate trousers and light sneakers. The tan satchel belonged to his father Elias. Its strap runs from his right shoulder to his left hip. Separate profiles keep the satchel on that hip as he turns.

## Scale and movement

Garius stands 28 pixels tall and reaches 29 pixels in stride, matching the new protagonists and Nate's overworld height in Black 2. The planted foot stays on row 30 of each 32×32 cell. The head rises one pixel during the stride, the arms swing opposite the legs and the strap stays fixed on the torso.

The game uses `OBJ_EVENT_GFX_GARIUS` for the rival's map events and Distortion World scenes. The texture contains 16 frames in four groups facing up, down, left and right. Each group has a standing pose, a step, the standing pose again and the other step. All frames share a 16-entry BGR555 palette with transparent index 0.

## Rebuilding

Edit the pixel layers in `tools/garius_sprite/gen_garius.py`. From the repository root, run

```sh
python3 tools/garius_sprite/gen_garius.py
python3 tools/garius_sprite/gen_garius.py --check
python3 tools/garius_sprite/design_sheet.py
```

The first command writes both the game texture in `res/graphics/field_sprites/npc/garius.png` and its copy in this directory. The last command requires Pillow and renders `garius_sheet.png` with the walking frames, palette and comparisons against both protagonists and Barry.
