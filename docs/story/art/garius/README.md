# Garius: overworld walker (design)

Garius, the rival, has walked around as Barry's stock sprite until now. This is his own walker.

- `garius.png`: the sheet (32x512, 16 frames up/down/left/right x stand/step A/stand/step B, 4-bit, 16
  colours snapped to BGR555, index 0 transparent): the same format as every field sprite in
  `res/graphics/field_sprites/`.
- `garius_sheet.png`: design sheet: all frames at 6x, next to Barry, Darren (stock Lucas) and Cyrus, at
  real size on grass and paving, the walk cycle and the palette.

## Design

Built to read apart from everyone he shares a screen with: Barry (spiky blond, orange/white stripes,
green scarf), Darren (red beret, navy/white), Cyrus (blue spikes, grey), Eclipse (violet/black).

- **Silhouette:** dark chestnut hair, smooth and heavy, swept across to his left; a long fringe falls
  over his left eye (the grief he doesn't talk about). One mass where Barry has spikes, a bare head where
  Darren has a beret.
- **Colour:** a deep maroon zip jacket worn open, hood down, over a plain cream tee. Maroon is his, and
  it can drift to violet for the optional Arc 3 Eclipse look (`docs/story/artwork.md`).
- **Signature:** his late father Elias's tan leather field satchel, across the chest from his right
  shoulder, the bag on his left hip: the strap crosses the tee from the front and the back, and the bag
  is in full view side-on.
- Slate trousers, cream-grey sneakers.
- Proportions match the stock boys (School Kid M, Ace Trainer M): head at most 17 px wide with the ears
  showing and an 11 px chin; one clustered highlight on the hair, a toothed dark band at the nape.

## How it is made

`tools/garius_sprite/gen_garius.py` (pure Python): the stock Ace Trainer (male) walker supplies the body
and the walk cycle; its colours are remapped onto Garius's palette, the stock head is cleared, and the
hand-drawn grids in the script (head per direction, the tee and strap panel, hood, satchel) are painted
on, following the step bob. Right is the mirror of left, as in every stock walker.

```sh
python3 tools/garius_sprite/gen_garius.py            # writes garius.png
python3 tools/garius_sprite/gen_garius.py --check    # fails if garius.png is stale
~/.venvs/desmume/bin/python tools/garius_sprite/design_sheet.py   # garius_sheet.png (PIL)
```

## In game & follow-ups

- Registered as `OBJ_EVENT_GFX_GARIUS` (`res/graphics/field_sprites/npc/garius.png`, `garius_nsbtx`) and
  wired to Garius's map `events.json` entries and the Arc 1 Distortion World seams objects.
- Follow-ups: the trainer battle sprite and the Arc 3 Eclipse variant.
